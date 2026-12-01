"""
Skill Controller for Tantra Online Macro.
Supports:
1. Smart Combo Mode (Cooldown-Aware Visual Execution):
   - Monitors skill slot graphics in real time.
   - Detects Active vs Cooldown states via visual similarity and brightness ratio.
   - Executes combos in sequence (1 -> 2 -> 3 -> 4), skips skills that are on cooldown,
     and restarts when the first skill comes off cooldown.
2. Timer Interval Mode (Legacy):
   - Triggers individual hotkeys (1-0, F1-F10, E/R/F) at configurable fixed second intervals.
Thread-safe execution compatible with Auto Hunt and standalone modes.
"""

import re
import threading
import time
from pathlib import Path
from typing import Dict, Any, Callable, List, Optional, Tuple
from PIL import Image, ImageChops, ImageStat

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

_SKILL_METRIC_TEMPLATE_CACHE: Dict[Tuple[int, int, int], Dict[str, Any]] = {}


DEFAULT_SKILL_CONFIG: Dict[str, Any] = {
    "enabled": False,
    "sync_with_auto_hunt": True,
    "mode": "smart_combo",  # "smart_combo" (visual cooldown) or "timer_interval" (legacy)
    "combo_check_interval_sec": 0.05,
    "quickslot_bar": {"x": 300, "y": 700, "w": 410, "h": 86, "cols": 10, "rows": 2, "orientation": "horizontal"},
    "combo_list": [],
    "target_monster": {
        "enabled": True,
        "area": {"x": 400, "y": 20, "w": 250, "h": 50},
        "min_red_pixels": 25
    },
    "hunt_keys": {
        "e": {"enabled": False, "interval": 1.5, "desc": "Target Monster (E)"},
        "r": {"enabled": False, "interval": 0.8, "desc": "Serang Monster (R)"},
        "f": {"enabled": False, "interval": 1.0, "desc": "Pick Loot Drop (F)"}
    },
    "buffs": {
        "enabled": True,
        "floating_area": {"x": 10, "y": 10, "w": 200, "h": 50},
        "check_interval_sec": 0.5,
        "list": []
    },
    "keys": {
        "1": {"enabled": False, "interval": 10.0},
        "2": {"enabled": False, "interval": 10.0},
        "3": {"enabled": False, "interval": 10.0},
        "4": {"enabled": False, "interval": 10.0},
        "5": {"enabled": False, "interval": 10.0},
        "6": {"enabled": False, "interval": 10.0},
        "7": {"enabled": False, "interval": 10.0},
        "8": {"enabled": False, "interval": 10.0},
        "9": {"enabled": False, "interval": 10.0},
        "0": {"enabled": False, "interval": 10.0},
        "e": {"enabled": False, "interval": 10.0},
        "r": {"enabled": False, "interval": 10.0},
        "f": {"enabled": False, "interval": 10.0},
        "f1": {"enabled": False, "interval": 10.0},
        "f2": {"enabled": False, "interval": 10.0},
        "f3": {"enabled": False, "interval": 10.0},
        "f4": {"enabled": False, "interval": 10.0},
        "f5": {"enabled": False, "interval": 10.0},
        "f6": {"enabled": False, "interval": 10.0},
        "f7": {"enabled": False, "interval": 10.0},
        "f8": {"enabled": False, "interval": 10.0},
        "f9": {"enabled": False, "interval": 10.0},
        "f10": {"enabled": False, "interval": 10.0},
    }
}


def trim_slot_border(img: Image.Image, ratio: float = 0.16, min_size: int = 16) -> Image.Image:
    """
    Trims outer quickslot border/frame from a captured slot icon so it matches
    borderless floating buff icons cleanly.
    """
    if img is None:
        return img
    w, h = img.size
    if w <= min_size or h <= min_size:
        return img
    pad_x = min(max(2, int(round(w * ratio))), (w - min_size) // 2)
    pad_y = min(max(2, int(round(h * ratio))), (h - min_size) // 2)
    if (w - 2 * pad_x) >= min_size and (h - 2 * pad_y) >= min_size and pad_x > 0 and pad_y > 0:
        return img.crop((pad_x, pad_y, w - pad_x, h - pad_y))
    return img


def parse_slot_info(slot_str: str, hotkey_hint: str = "") -> Tuple[int, int]:
    """
    Parses slot descriptor into (group_idx, slot_pos):
    - group_idx 0: Number keys (1, 2, 3, 4, 5, 6, 7, 8, 9, 0) -> Atas (horizontal) / Kanan (vertical)
    - group_idx 1: Function keys (F1, F2, F3, F4, F5, F6, F7, F8, F9, F10) -> Bawah (horizontal) / Kiri (vertical)
    - slot_pos: 0..9
    """
    s = str(slot_str).lower().strip()
    h = str(hotkey_hint).lower().strip()

    # Function keys (F1 - F10): Baris Bawah (Horizontal) / Kolom Kiri (Vertical)
    if "bawah" in s or "kiri" in s or re.search(r"\bf\d+\b", s) or h.startswith("f"):
        group_idx = 1
        m = re.search(r"f(\d+)", s) or re.search(r"f(\d+)", h)
        if m:
            num = int(m.group(1))
            slot_pos = max(0, min(9, num - 1))
            return group_idx, slot_pos
        m = re.search(r"(\d+)", s)
        if m:
            num = int(m.group(1))
            slot_pos = max(0, min(9, num - 1))
            return group_idx, slot_pos
        return 1, 0

    # Number keys (1 - 0): Baris Atas (Horizontal) / Kolom Kanan (Vertical)
    group_idx = 0
    m = re.search(r"(\d+)", s)
    if m:
        num = int(m.group(1))
        if num == 0 or num == 10:
            slot_pos = 9
        else:
            slot_pos = max(0, min(9, num - 1))
        return group_idx, slot_pos

    # Fallback from hotkey hint
    if h in ["1", "2", "3", "4", "5", "6", "7", "8", "9"]:
        return 0, int(h) - 1
    elif h == "0":
        return 0, 9

    return 0, 0


class SkillController:
    def __init__(
        self,
        input_controller,
        screen_capture,
        window_manager,
        config,
        template_matcher=None,
        logger: Optional[Callable[[str], None]] = None
    ):
        self.input = input_controller
        self.screen = screen_capture
        self.wm = window_manager
        self.config = config
        self.matcher = template_matcher
        self.log_fn = logger or print

        self.is_running = False
        self.is_paused = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        # Runtime trackers for Legacy Timer Mode
        self.last_press_times: Dict[str, float] = {}
        self.counts: Dict[str, int] = {}
        self._init_trackers()

        # Runtime trackers for Smart Combo Mode
        self.combo_counts: Dict[str, int] = {}
        self.combo_status: Dict[str, Dict[str, Any]] = {}
        self.last_combo_cast_time: float = 0.0
        self.last_cast_times: Dict[str, float] = {}
        self.combo_step_index: int = 0
        self.current_combo_index: int = -1
        self._template_cache: Dict[str, Image.Image] = {}
        self._buff_cand_cache: Dict[Tuple[str, int, int], List[Tuple[int, int, Image.Image, Any]]] = {}

        # Runtime trackers for Basic Hunt Actions (E, R, F)
        self.last_hunt_press_times: Dict[str, float] = {}
        self.hunt_counts: Dict[str, int] = {}

        # Runtime trackers for Auto Buffs
        self.last_buff_cast_times: Dict[str, float] = {}
        self.buff_status: Dict[str, Dict[str, Any]] = {}

        # Runtime trackers for Target Monster Awareness
        self.has_target: bool = False
        self.last_target_log_time: float = 0.0

    def _init_trackers(self):
        keys = self.get_keys_config()
        for k in keys.keys():
            self.last_press_times[k] = 0.0
            self.counts[k] = 0

    def log(self, text: str):
        if self.log_fn:
            self.log_fn(text)

    def get_skill_cfg(self) -> Dict[str, Any]:
        return self.config.get("auto_skill", DEFAULT_SKILL_CONFIG)

    def get_keys_config(self) -> Dict[str, Dict[str, Any]]:
        cfg = self.get_skill_cfg()
        return cfg.get("keys", DEFAULT_SKILL_CONFIG["keys"])

    def get_combo_list(self) -> List[Dict[str, Any]]:
        cfg = self.get_skill_cfg()
        return cfg.get("combo_list", [])

    def set_key_param(self, key_name: str, enabled: Optional[bool] = None, interval: Optional[float] = None):
        if "auto_skill" not in self.config.data:
            self.config.data["auto_skill"] = dict(DEFAULT_SKILL_CONFIG)
        if "keys" not in self.config.data["auto_skill"]:
            self.config.data["auto_skill"]["keys"] = dict(DEFAULT_SKILL_CONFIG["keys"])
        if key_name not in self.config.data["auto_skill"]["keys"]:
            self.config.data["auto_skill"]["keys"][key_name] = {"enabled": False, "interval": 10.0}

        if enabled is not None:
            self.config.data["auto_skill"]["keys"][key_name]["enabled"] = enabled
        if interval is not None:
            self.config.data["auto_skill"]["keys"][key_name]["interval"] = max(0.1, float(interval))

    def get_skill_slot_box(self, skill_item: Dict[str, Any]) -> Optional[Dict[str, int]]:
        """
        Resolves the slot bounding box for a combo/buff skill item.
        First checks explicit 'slot_box' or 'box'. If not set, derives the box
        from slot descriptor ('slot_str' / 'slot_index') and 'quickslot_bar' calibration.
        Supports both orientations:
        - horizontal (10x2): Row 0 = Top (1 - 0), Row 1 = Bottom (F1 - F10)
        - vertical   (2x10): Col 0 = Left (F1 - F10), Col 1 = Right (1 - 0), top-to-bottom
        """
        if not skill_item:
            return None

        explicit_box = skill_item.get("slot_box") or skill_item.get("box")
        if explicit_box and explicit_box.get("w", 0) > 0 and explicit_box.get("h", 0) > 0:
            return {
                "x": int(explicit_box.get("x", 0)),
                "y": int(explicit_box.get("y", 0)),
                "w": int(explicit_box.get("w", 0)),
                "h": int(explicit_box.get("h", 0))
            }

        quickslot_bar = self.get_skill_cfg().get("quickslot_bar", {})
        if not quickslot_bar or "x" not in quickslot_bar or quickslot_bar.get("w", 0) <= 0:
            return None

        slot_str = str(skill_item.get("slot_str") or skill_item.get("slot_index", "") or "")
        hotkey = str(skill_item.get("hotkey", "")).strip().lower()

        group_idx, slot_pos = parse_slot_info(slot_str, hotkey)

        cols = max(1, int(quickslot_bar.get("cols", 10)))
        rows = max(1, int(quickslot_bar.get("rows", 2)))
        orientation = str(quickslot_bar.get("orientation", "")).lower().strip()
        if not orientation:
            orientation = "vertical" if (cols == 2 and rows == 10) else "horizontal"

        bar_x = int(quickslot_bar["x"])
        bar_y = int(quickslot_bar["y"])
        bar_w = int(quickslot_bar["w"])
        bar_h = int(quickslot_bar["h"])

        col_w = bar_w / float(cols)
        row_h = bar_h / float(rows)

        if orientation == "vertical":
            # Vertical bar: 1-0 on right column (col 1), F1-F10 on left column (col 0)
            col = 1 if group_idx == 0 else 0
            row = slot_pos
        else:
            # Horizontal bar: 1-0 on top row (row 0), F1-F10 on bottom row (row 1)
            row = group_idx
            col = slot_pos

        col_idx = max(0, min(cols - 1, col))
        row_idx = max(0, min(rows - 1, row))

        return {
            "x": int(bar_x + col_idx * col_w),
            "y": int(bar_y + row_idx * row_h),
            "w": max(1, int(col_w)),
            "h": max(1, int(row_h))
        }

    def get_skill_slot_crop(self, client_img: Image.Image, box_or_item: Any) -> Optional[Image.Image]:
        """
        Crops slot region from client screenshot.
        Accepts either a box dict {'x', 'y', 'w', 'h'} or a full skill_item dict.
        """
        if client_img is None or not box_or_item:
            return None

        if isinstance(box_or_item, dict) and "w" in box_or_item and "h" in box_or_item and "x" in box_or_item and "y" in box_or_item and "slot_index" not in box_or_item and "slot_str" not in box_or_item and "hotkey" not in box_or_item:
            box = box_or_item
        elif isinstance(box_or_item, dict):
            box = self.get_skill_slot_box(box_or_item)
        else:
            return None

        if not box:
            return None

        x = int(box.get("x", 0))
        y = int(box.get("y", 0))
        w = int(box.get("w", 0))
        h = int(box.get("h", 0))
        if w <= 0 or h <= 0:
            return None

        x2 = min(client_img.width, x + w)
        y2 = min(client_img.height, y + h)
        if x2 <= x or y2 <= y:
            return None
        return client_img.crop((x, y, x2, y2))

    def load_skill_template(self, tpl_path_or_filename: str) -> Optional[Image.Image]:
        """Loads and caches active skill template image."""
        if not tpl_path_or_filename:
            return None

        if tpl_path_or_filename in self._template_cache:
            return self._template_cache[tpl_path_or_filename]

        candidates = [
            Path(tpl_path_or_filename),
            Path(self.config.base_dir) / tpl_path_or_filename,
            self.config.skills_dir / tpl_path_or_filename
        ]

        for p in candidates:
            if p.is_file():
                try:
                    img = Image.open(p).convert("RGB")
                    self._template_cache[tpl_path_or_filename] = img
                    return img
                except Exception:
                    pass

        return None

    def is_skill_active(
        self,
        live_crop_or_client: Image.Image,
        template_or_item: Any,
        template_img: Optional[Image.Image] = None
    ) -> Any:
        """
        Determines whether a skill slot icon is ACTIVE (ready to cast) or on COOLDOWN.
        When on cooldown in Tantra, icons are shaded by a dark mask (brightness drops by ~70%).
        Supports two calling styles:
        1. (live_crop, template_img) -> returns (is_active, similarity_score, brightness_ratio)
        2. (client_img, skill_item, template_img=None) -> returns bool
        """
        if live_crop_or_client is None:
            return (False, 0.0, 0.0) if template_img is None and not isinstance(template_or_item, dict) else False

        # Style 2: client_img, skill_item
        if isinstance(template_or_item, dict):
            skill_item = template_or_item
            slot_crop = self.get_skill_slot_crop(live_crop_or_client, skill_item)
            if slot_crop is None:
                return False

            tpl = template_img
            if tpl is None:
                tpl_path = skill_item.get("template_path") or skill_item.get("icon_filename", "")
                tpl = self.load_skill_template(tpl_path)
            if tpl is None:
                return False

            sim_th = float(skill_item.get("similarity_threshold", 0.75))
            br_th = float(skill_item.get("brightness_ratio_threshold", 0.70))

            is_act, sim, br = self._calc_skill_active_metrics(slot_crop, tpl, sim_th, br_th)
            return is_act

        # Style 1: live_crop, template_img
        live_crop = live_crop_or_client
        tpl_img = template_or_item
        return self._calc_skill_active_metrics(live_crop, tpl_img, 0.75, 0.70)

    @staticmethod
    def _calc_skill_active_metrics(
        live_crop: Image.Image,
        template_img: Image.Image,
        similarity_threshold: float = 0.75,
        brightness_ratio_threshold: float = 0.70
    ) -> Tuple[bool, float, float]:
        if live_crop is None or template_img is None:
            return False, 0.0, 0.0

        lw, lh = live_crop.size
        tw, th = template_img.size
        if lw < 4 or lh < 4 or tw < 4 or th < 4:
            return False, 0.0, 0.0

        pad_w = max(1, int(lw * 0.1))
        pad_h = max(1, int(lh * 0.1))
        cx2 = max(pad_w + 1, lw - pad_w)
        cy2 = max(pad_h + 1, lh - pad_h)

        cache_key = (id(template_img), lw, lh)
        cached = _SKILL_METRIC_TEMPLATE_CACHE.get(cache_key)
        if cached is None or cached.get("tpl_ref") is not template_img:
            if len(_SKILL_METRIC_TEMPLATE_CACHE) >= 128:
                _SKILL_METRIC_TEMPLATE_CACHE.clear()
            t_rgb = (template_img if template_img.size == (lw, lh) else template_img.resize((lw, lh), Image.Resampling.BILINEAR)).convert("RGB")
            c_tpl = t_rgb.crop((pad_w, pad_h, cx2, cy2))
            b_tpl = sum(ImageStat.Stat(c_tpl).mean[:3]) / 3.0
            t_arr = np.asarray(t_rgb, dtype=np.int16) if HAS_NUMPY else None
            cached = {"tpl_ref": template_img, "t_rgb": t_rgb, "b_tpl": b_tpl, "t_arr": t_arr}
            _SKILL_METRIC_TEMPLATE_CACHE[cache_key] = cached

        b_tpl = cached["b_tpl"]
        live_rgb = live_crop if live_crop.mode == "RGB" else live_crop.convert("RGB")

        if HAS_NUMPY and cached["t_arr"] is not None:
            live_arr = np.asarray(live_rgb, dtype=np.int16)
            mae = float(np.abs(live_arr - cached["t_arr"]).mean())
            similarity = max(0.0, 1.0 - (mae / 255.0))
            b_live = float(live_arr[pad_h:cy2, pad_w:cx2].mean())
        else:
            diff = ImageChops.difference(live_rgb, cached["t_rgb"])
            stat_diff = ImageStat.Stat(diff)
            mae = sum(stat_diff.mean[:3]) / 3.0
            similarity = max(0.0, 1.0 - (mae / 255.0))
            c_live = live_rgb.crop((pad_w, pad_h, cx2, cy2))
            b_live = sum(ImageStat.Stat(c_live).mean[:3]) / 3.0

        brightness_ratio = (b_live / b_tpl) if b_tpl > 0 else 1.0

        # Active condition: High similarity AND brightness ratio >= threshold
        is_active = (similarity >= similarity_threshold) and (brightness_ratio >= brightness_ratio_threshold)
        return is_active, similarity, brightness_ratio

    def reset_counts(self):
        with self._lock:
            for k in self.counts:
                self.counts[k] = 0
            self.combo_counts.clear()

    def reset_timers(self):
        with self._lock:
            for k in self.last_press_times:
                self.last_press_times[k] = 0.0
            for k in self.counts:
                self.counts[k] = 0
            self.combo_counts.clear()
            self.combo_status.clear()
            self.last_cast_times.clear()
            self.combo_step_index = 0
            self.current_combo_index = -1
            self.last_hunt_press_times.clear()
            self.hunt_counts.clear()
            self.last_buff_cast_times.clear()
            self.buff_status.clear()
            self.has_target = False
            self.last_target_log_time = 0.0
        self.log("[Auto Skill] Status, Combo Rotasi, Buff, Target & Countdown di-reset.")

    def start(self):
        with self._lock:
            if self.is_running:
                return
            self.is_running = True
            self.is_paused = False
            self.input.reset_abort()
            for k in self.last_press_times:
                self.last_press_times[k] = 0.0
            self.combo_step_index = 0
            self.last_cast_times.clear()
            self.last_buff_cast_times.clear()
            self.last_hunt_press_times.clear()
            cfg = self.get_skill_cfg()
            mode = cfg.get("mode", "smart_combo")

        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        if mode == "smart_combo":
            self.log("⚡ [Auto Skill] Berjalan dalam Mode SMART COMBO (Rotasi Sekuensial, Buff & Hunting)...")
        else:
            self.log("⚡ [Auto Skill] Berjalan dalam Mode TIMER INTERVAL (Detik)...")

    def stop(self):
        with self._lock:
            self.is_running = False
            self.is_paused = False
            self.current_combo_index = -1
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self.log("⚡ [Auto Skill] Berhenti.")

    def _get_buff_scale_candidates(self, tpl_path: str, tpl_img: Image.Image) -> List[Tuple[int, int, Image.Image, Any]]:
        """Caches pre-trimmed & scaled buff candidates (plus OpenCV BGR arrays when available)."""
        tw, th = tpl_img.size
        cache_key = (tpl_path, tw, th)
        cached = self._buff_cand_cache.get(cache_key)
        if cached is not None:
            return cached

        base_inner = trim_slot_border(tpl_img, 0.16) if (tw >= 28 or th >= 28) else tpl_img
        iw, ih = base_inner.size
        has_fast_cv2 = bool(
            self.matcher and hasattr(self.matcher, "_pil_to_cv2") and hasattr(self.matcher, "_match_cv2_arrays")
        )

        cands: List[Tuple[int, int, Image.Image, Any]] = []
        for scale in (1.0, 0.90, 0.80, 0.72, 1.10):
            if scale == 1.0 and base_inner is tpl_img:
                continue
            nw = int(round(iw * scale))
            nh = int(round(ih * scale))
            if nw < 12 or nh < 12:
                continue
            cand = base_inner if (nw == iw and nh == ih) else base_inner.resize((nw, nh), Image.Resampling.BILINEAR)
            cand_cv = self.matcher._pil_to_cv2(cand) if has_fast_cv2 else None
            cands.append((nw, nh, cand, cand_cv))

        self._buff_cand_cache[cache_key] = cands
        return cands

    def _is_buff_in_crop(self, floating_crop: Image.Image, floating_cv: Any, buff_item: Dict[str, Any]) -> bool:
        """Fast buff matching using pre-cropped/pre-converted floating area."""
        tpl_path = buff_item.get("template_path") or buff_item.get("icon_filename", "")
        if not tpl_path:
            return False

        tpl_img = self.load_skill_template(tpl_path)
        if tpl_img is None or not self.matcher or not hasattr(self.matcher, "match_template_in_image"):
            return False

        threshold = float(buff_item.get("match_threshold", 0.68))
        fw_crop, fh_crop = floating_crop.size
        has_cv2_fast = (floating_cv is not None and hasattr(self.matcher, "_match_cv2_arrays"))

        # 1. Exact direct template match
        if has_cv2_fast:
            tw, th = tpl_img.size
            exact_key = (f"__exact__:{tpl_path}", tw, th)
            exact_entry = self._buff_cand_cache.get(exact_key)
            if exact_entry is None:
                exact_cv = self.matcher._pil_to_cv2(tpl_img)
                exact_entry = [(tw, th, tpl_img, exact_cv)]
                self._buff_cand_cache[exact_key] = exact_entry
            res = self.matcher._match_cv2_arrays(floating_cv, exact_entry[0][3], threshold)
        else:
            res = self.matcher.match_template_in_image(floating_crop, tpl_img, threshold=threshold)
        if res is not None:
            return True

        # 2. Fallback: border-trimmed + multi-scale cached candidates
        for nw, nh, cand, cand_cv in self._get_buff_scale_candidates(tpl_path, tpl_img):
            if nw > fw_crop or nh > fh_crop:
                continue
            if has_cv2_fast and cand_cv is not None:
                res = self.matcher._match_cv2_arrays(floating_cv, cand_cv, threshold)
            else:
                res = self.matcher.match_template_in_image(floating_crop, cand, threshold=threshold)
            if res is not None:
                cx, cy, _ = res
                if hasattr(self.matcher, "calc_color_fidelity"):
                    x1 = max(0, cx - nw // 2)
                    y1 = max(0, cy - nh // 2)
                    matched_patch = floating_crop.crop((x1, y1, min(fw_crop, x1 + nw), min(fh_crop, y1 + nh)))
                    if matched_patch.size[0] >= 8 and matched_patch.size[1] >= 8:
                        if self.matcher.calc_color_fidelity(matched_patch, cand) < 0.45:
                            continue
                return True

        return False

    def is_buff_present_in_floating_area(self, client_img: Image.Image, buff_item: Dict[str, Any]) -> bool:
        """Checks if a registered buff icon is currently active in the floating buff area."""
        if client_img is None or not buff_item:
            return False

        floating_area = self.get_skill_cfg().get("buffs", {}).get("floating_area", {})
        if not floating_area or floating_area.get("w", 0) <= 0 or floating_area.get("h", 0) <= 0:
            return False

        fx = int(floating_area.get("x", 0))
        fy = int(floating_area.get("y", 0))
        fw = int(floating_area.get("w", 0))
        fh = int(floating_area.get("h", 0))

        x2 = min(client_img.width, fx + fw)
        y2 = min(client_img.height, fy + fh)
        if x2 <= fx or y2 <= fy:
            return False

        floating_crop = client_img.crop((fx, fy, x2, y2))
        floating_cv = self.matcher._pil_to_cv2(floating_crop) if (self.matcher and hasattr(self.matcher, "_pil_to_cv2")) else None
        return self._is_buff_in_crop(floating_crop, floating_cv, buff_item)

    def has_target_monster(self, client_img: Optional[Image.Image], target_cfg: Optional[Dict[str, Any]] = None) -> bool:
        """
        Checks whether a monster is currently targeted in the calibrated target monster box.
        Detects the presence of monster HP bar (red/dark red pixels) and target frame characteristics.
        """
        if client_img is None:
            return False
        if target_cfg is None:
            target_cfg = self.get_skill_cfg().get("target_monster", {})

        if not target_cfg.get("enabled", True):
            return True

        area = target_cfg.get("area")
        if not area or "x" not in area:
            return True

        ax = int(area.get("x", 0))
        ay = int(area.get("y", 0))
        aw = int(area.get("w", 0))
        ah = int(area.get("h", 0))

        if aw <= 5 or ah <= 5:
            return True

        img_w, img_h = client_img.size
        x1 = max(0, min(ax, img_w - 1))
        y1 = max(0, min(ay, img_h - 1))
        x2 = max(x1 + 1, min(ax + aw, img_w))
        y2 = max(y1 + 1, min(ay + ah, img_h))

        crop = client_img.crop((x1, y1, x2, y2))
        cw, ch = crop.size
        if cw == 0 or ch == 0:
            return False

        crop_rgb = crop if crop.mode == "RGB" else crop.convert("RGB")
        min_red = int(target_cfg.get("min_red_pixels", 25))

        step_x = 1 if cw < 300 else 2
        step_y = 1 if ch < 100 else 2

        if HAS_NUMPY:
            arr = np.asarray(crop_rgb, dtype=np.int16)[::step_y, ::step_x]
            r = arr[:, :, 0]
            g = arr[:, :, 1]
            b = arr[:, :, 2]
            max_gb = np.maximum(g, b)
            red_mask = (r > 120) & (g < 70) & (b < 70) & ((r - max_gb) > 40)
            dark_red_mask = (~red_mask) & (r > 50) & (g < 30) & (b < 30) & ((r - max_gb) > 25)
            red_count = int(np.count_nonzero(red_mask))
            dark_red_count = int(np.count_nonzero(dark_red_mask))
            total_red = red_count + dark_red_count
            if total_red >= min_red or total_red >= 40:
                return True
            if red_count >= 15:
                gold_mask = (~red_mask) & (~dark_red_mask) & (r > 110) & (g > 90) & (b < 100) & ((r - b) > 35) & (np.abs(r - g) < 55)
                if int(np.count_nonzero(gold_mask)) >= 10:
                    return True
            return False

        red_count = 0
        dark_red_count = 0
        gold_border_count = 0
        pixels = crop_rgb.load()

        for y in range(0, ch, step_y):
            for x in range(0, cw, step_x):
                r, g, b = pixels[x, y][:3]
                if r > 120 and g < 70 and b < 70 and (r - max(g, b) > 40):
                    red_count += 1
                elif r > 50 and g < 30 and b < 30 and (r - max(g, b) > 25):
                    dark_red_count += 1
                elif r > 110 and g > 90 and b < 100 and (r - b > 35) and abs(r - g) < 55:
                    gold_border_count += 1

                if (red_count + dark_red_count) >= 40:
                    return True

        total_red = red_count + dark_red_count
        is_targeted = (total_red >= min_red) or (red_count >= 15 and gold_border_count >= 10)
        return is_targeted

    def _run_hunt_keys_tick(self, cfg: Dict[str, Any], has_target: bool = True):
        """Executes basic hunting keys (E: Target, R: Attack, F: Pick Loot) on their respective intervals."""
        hunt_cfg = cfg.get("hunt_keys", DEFAULT_SKILL_CONFIG.get("hunt_keys", {}))
        target_cfg = cfg.get("target_monster", DEFAULT_SKILL_CONFIG.get("target_monster", {}))
        require_target = target_cfg.get("enabled", True) and bool(target_cfg.get("area"))
        now = time.time()

        for key_name in ["e", "r", "f"]:
            if not self.is_running:
                break
            k_info = hunt_cfg.get(key_name, {})
            if not k_info.get("enabled", False):
                continue

            # If target monster is required and target is empty, hold R (Serang)
            if key_name == "r" and require_target and not has_target:
                continue

            interval = max(0.1, float(k_info.get("interval", 1.0)))
            last_t = self.last_hunt_press_times.get(key_name, 0.0)

            if now - last_t >= interval:
                try:
                    if self.wm and hasattr(self.wm, "is_foreground") and not self.wm.is_foreground():
                        self.wm.activate_window()
                        time.sleep(0.02)
                    self.input.press_key(key_name)
                    self.last_hunt_press_times[key_name] = now
                    with self._lock:
                        self.hunt_counts[key_name] = self.hunt_counts.get(key_name, 0) + 1
                    time.sleep(0.03)
                except Exception:
                    pass

    def _run_buff_tick(self, buffs_cfg: Dict[str, Any], client_img: Optional[Image.Image] = None):
        """Monitors floating buff area and recasts buffs that have disappeared."""
        if not self.screen:
            return
        buff_list = buffs_cfg.get("list", [])
        if not buff_list:
            return

        floating_crop: Optional[Image.Image] = None
        floating_cv: Any = None

        if client_img is None:
            floating_area = buffs_cfg.get("floating_area", {})
            fx = int(floating_area.get("x", 0))
            fy = int(floating_area.get("y", 0))
            fw = int(floating_area.get("w", 0))
            fh = int(floating_area.get("h", 0))
            if fw > 0 and fh > 0 and hasattr(self.screen, "capture_roi"):
                floating_crop = self.screen.capture_roi(fx, fy, fw, fh)
                if floating_crop is not None:
                    floating_cv = self.matcher._pil_to_cv2(floating_crop) if (self.matcher and hasattr(self.matcher, "_pil_to_cv2")) else None
                    client_img = None
                else:
                    client_img = self.screen.capture_client()
            else:
                client_img = self.screen.capture_client()

        if client_img is not None:
            floating_area = buffs_cfg.get("floating_area", {})
            fx = int(floating_area.get("x", 0))
            fy = int(floating_area.get("y", 0))
            fw = int(floating_area.get("w", 0))
            fh = int(floating_area.get("h", 0))
            if fw <= 0 or fh <= 0:
                return
            x2 = min(client_img.width, fx + fw)
            y2 = min(client_img.height, fy + fh)
            if x2 <= fx or y2 <= fy:
                return
            floating_crop = client_img.crop((fx, fy, x2, y2))
            floating_cv = self.matcher._pil_to_cv2(floating_crop) if (self.matcher and hasattr(self.matcher, "_pil_to_cv2")) else None

        if floating_crop is None:
            return

        now = time.time()

        for idx, buff_item in enumerate(buff_list):
            if not self.is_running or self.is_paused:
                break
            if not buff_item.get("enabled", True):
                continue

            buff_id = str(buff_item.get("id", f"buff_{idx+1}"))
            buff_name = buff_item.get("name", f"Buff #{idx+1}")
            hotkey = str(buff_item.get("hotkey", "")).strip().lower()
            tpl_path = buff_item.get("template_path") or buff_item.get("icon_filename", "")

            if not hotkey or not tpl_path:
                continue

            is_present = self._is_buff_in_crop(floating_crop, floating_cv, buff_item)

            with self._lock:
                self.buff_status[buff_id] = {
                    "is_active": is_present,
                    "name": buff_name,
                    "hotkey": hotkey
                }

            if not is_present:
                # Buff is EXPIRED / HILANG from floating area!
                last_cast = self.last_buff_cast_times.get(buff_id, 0.0)
                recast_cd = max(2.0, float(buff_item.get("recast_cooldown_sec", 5.0)))
                cast_delay = max(0.2, float(buff_item.get("cast_delay_sec", 1.0)))

                if now - last_cast >= recast_cd:
                    try:
                        self.log(f"🛡️ [Auto Buff] Buff '{buff_name}' [{hotkey.upper()}] hilang dari Floating Buff Area! Mentrigger recast...")
                        if self.wm and hasattr(self.wm, "is_foreground") and not self.wm.is_foreground():
                            self.wm.activate_window()
                            time.sleep(0.04)
                        self.input.hold_key(hotkey, 0.08)
                        self.last_buff_cast_times[buff_id] = time.time()
                        time.sleep(cast_delay)
                    except Exception as e:
                        self.log(f"🛡️ [Auto Buff] Error recast buff '{buff_name}': {e}")

    def _loop(self):
        last_hunt_tick = 0.0
        last_buff_tick = 0.0
        last_target_check = 0.0
        has_target_cached = True

        while self.is_running:
            try:
                if self.is_paused:
                    time.sleep(0.15)
                    continue

                cfg = self.get_skill_cfg()
                if not cfg.get("enabled", True):
                    time.sleep(0.3)
                    continue

                now = time.time()

                # 1. Target Monster Check (uses ROI capture when full frame isn't needed this tick)
                target_cfg = cfg.get("target_monster", DEFAULT_SKILL_CONFIG.get("target_monster", {}))
                require_target = target_cfg.get("enabled", True)
                area = target_cfg.get("area")
                mode = cfg.get("mode", "smart_combo")
                buffs_cfg = cfg.get("buffs", {})
                buff_interval = float(buffs_cfg.get("check_interval_sec", 0.5))
                need_full_frame = (mode == "smart_combo") or (buffs_cfg.get("enabled", True) and (now - last_buff_tick >= buff_interval))

                client_img = None
                if require_target and area and "x" in area and self.screen:
                    if now - last_target_check >= 0.15:
                        ax = int(area.get("x", 0))
                        ay = int(area.get("y", 0))
                        aw = int(area.get("w", 0))
                        ah = int(area.get("h", 0))
                        if not need_full_frame and aw > 5 and ah > 5 and hasattr(self.screen, "capture_roi"):
                            roi_img = self.screen.capture_roi(ax, ay, aw, ah)
                            if roi_img is not None:
                                roi_cfg = dict(target_cfg)
                                roi_cfg["area"] = {"x": 0, "y": 0, "w": roi_img.width, "h": roi_img.height}
                                has_target_cached = self.has_target_monster(roi_img, roi_cfg)
                            else:
                                client_img = self.screen.capture_client()
                                has_target_cached = self.has_target_monster(client_img, target_cfg)
                        else:
                            client_img = self.screen.capture_client()
                            has_target_cached = self.has_target_monster(client_img, target_cfg)
                        last_target_check = now
                        with self._lock:
                            self.has_target = has_target_cached
                else:
                    has_target_cached = True
                    with self._lock:
                        self.has_target = True

                # 2. Basic Hunt Keys (E: Target, R: Attack, F: Loot)
                if now - last_hunt_tick >= 0.05:
                    self._run_hunt_keys_tick(cfg, has_target=has_target_cached)
                    last_hunt_tick = now

                # 3. Auto Buff Check & Recast
                if buffs_cfg.get("enabled", True) and (now - last_buff_tick >= buff_interval):
                    self._run_buff_tick(buffs_cfg, client_img=client_img)
                    last_buff_tick = now

                # 4. If Target Monster is required and NO TARGET is present -> HOLD SKILLS!
                if require_target and area and "x" in area and not has_target_cached:
                    if now - self.last_target_log_time >= 5.0:
                        self.log("⏸️ [Target Monster] Target monster kosong / hilang. Menahan skill sampai target muncul...")
                        self.last_target_log_time = now
                    time.sleep(0.12)
                    continue

                # 5. Main Skill Execution (Smart Combo or Timer Interval)
                if mode == "smart_combo":
                    self._run_smart_combo_tick(cfg, client_img=client_img)
                else:
                    self._run_timer_interval_tick()

                time.sleep(0.04)

            except Exception as e:
                time.sleep(0.1)

    def _run_smart_combo_tick(self, cfg: Dict[str, Any], client_img: Optional[Image.Image] = None):
        """
        Executes one iteration of Smart Combo:
        Evaluates skills sequentially in combo order (1 -> 2 -> 3 -> 4).
        If a skill is active (not on cooldown), triggers hotkey and advances combo pointer.
        If a skill is on cooldown, skips it immediately to the next skill in sequence.
        """
        combo_list = cfg.get("combo_list", [])
        if not combo_list or not self.screen:
            time.sleep(0.2)
            return

        interval = float(cfg.get("combo_check_interval_sec", 0.05))

        if client_img is None:
            client_img = self.screen.capture_client()
        if client_img is None:
            time.sleep(interval)
            return

        n_skills = len(combo_list)
        if self.combo_step_index >= n_skills:
            self.combo_step_index = 0

        now = time.time()
        cast_executed = False

        # Evaluate skills in combo sequence starting from current combo_step_index
        for attempt in range(n_skills):
            if not self.is_running:
                break

            idx = (self.combo_step_index + attempt) % n_skills
            skill_item = combo_list[idx]

            if not skill_item.get("enabled", True):
                continue

            skill_id = str(skill_item.get("id", f"skill_{idx+1}"))
            hotkey = str(skill_item.get("hotkey", "1")).strip().lower()
            skill_name = skill_item.get("name", f"Skill #{idx+1} [{hotkey.upper()}]")
            tpl_path = skill_item.get("template_path") or skill_item.get("icon_filename", "")

            # If no icon configured, skip
            if not tpl_path:
                continue

            template_img = self.load_skill_template(tpl_path)
            if template_img is None:
                continue

            slot_crop = self.get_skill_slot_crop(client_img, skill_item)
            if slot_crop is None:
                continue

            sim_th = float(skill_item.get("similarity_threshold", 0.75))
            br_th = float(skill_item.get("brightness_ratio_threshold", 0.70))
            is_active, sim, b_ratio = self._calc_skill_active_metrics(slot_crop, template_img, sim_th, br_th)

            with self._lock:
                self.combo_status[skill_id] = {
                    "is_active": is_active,
                    "sim": sim,
                    "b_ratio": b_ratio,
                    "hotkey": hotkey,
                    "name": skill_name
                }

            cast_delay = max(0.05, float(skill_item.get("cast_delay_sec", 0.30)))
            last_cast = self.last_cast_times.get(skill_id, 0.0)

            # Per-skill debounce: cannot re-cast same skill within max(0.5s, cast_delay + 0.2s)
            min_cooldown = max(0.5, cast_delay + 0.2)
            if (now - last_cast) < min_cooldown:
                # Still in debounce window, check next skill in sequence
                continue

            if is_active:
                # Skill is READY to cast!
                try:
                    self.current_combo_index = idx

                    # Ensure game window is focused before sending key
                    if self.wm and hasattr(self.wm, "is_foreground") and not self.wm.is_foreground():
                        self.wm.activate_window()
                        time.sleep(0.04)

                    # Hold key for 80ms to guarantee DirectX engine registers key press
                    self.input.hold_key(hotkey, 0.08)
                    self.last_cast_times[skill_id] = time.time()

                    with self._lock:
                        self.combo_counts[skill_id] = self.combo_counts.get(skill_id, 0) + 1
                        total_c = self.combo_counts[skill_id]

                    self.log(
                        f"⚡ [Smart Combo] Eksekusi '{skill_name}' "
                        f"(Sim: {sim:.2f}, Bright: {b_ratio:.2f}) -> Total: {total_c}x. Delay {cast_delay:.2f}s."
                    )

                    # Advance combo pointer to next skill in sequence!
                    self.combo_step_index = (idx + 1) % n_skills
                    cast_executed = True
                    time.sleep(cast_delay)
                    break  # Skill cast, finish tick
                except Exception as e:
                    self.log(f"⚡ [Smart Combo] Error eksekusi hotkey {hotkey}: {e}")
                    break
            else:
                # Skill is on COOLDOWN -> skip immediately to next skill in sequence!
                pass

        if not cast_executed:
            self.current_combo_index = -1
            # All available combo skills are on cooldown, wait a brief tick before checking combo again
            time.sleep(interval)

    def _run_timer_interval_tick(self):
        """Legacy fixed-interval skill execution (excludes e/r/f which are strictly governed by hunt_keys)."""
        keys_cfg = self.get_keys_config()
        now = time.time()

        for key_name, info in keys_cfg.items():
            if not self.is_running:
                break
            # E, R, F are exclusively managed by Aksi Hunting Dasar (hunt_keys), never Timer Interval fallback
            if key_name.lower() in ("e", "r", "f"):
                continue
            if not info.get("enabled", False):
                continue

            interval = float(info.get("interval", 10.0))
            last_t = self.last_press_times.get(key_name, 0.0)

            if now - last_t >= interval:
                try:
                    self.input.press_key(key_name)
                    self.last_press_times[key_name] = now
                    with self._lock:
                        self.counts[key_name] = self.counts.get(key_name, 0) + 1
                    self.log(f"[Auto Skill Timer] Menekan '{key_name.upper()}' (Total: {self.counts[key_name]})")
                    time.sleep(0.06)
                except Exception as e:
                    self.log(f"[Auto Skill Timer] Error menekan {key_name}: {e}")

        time.sleep(0.05)
