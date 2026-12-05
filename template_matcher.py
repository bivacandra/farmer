"""
Template matcher module.
Handles empty vs occupied slot detection, whitelist/blacklist icon matching,
and confirmation dialog detection using OpenCV and PIL fallbacks.
"""

import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from PIL import Image

try:
    import cv2
    import numpy as np
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False


class TemplateMatcher:
    def __init__(self, config):
        self.config = config
        self.templates_dir = self.config.templates_dir
        self.whitelist_dir = self.config.whitelist_dir
        self.blacklist_dir = self.config.blacklist_dir

        # Cache of loaded templates (keyed cleanly with file mtime for auto-invalidation)
        self._cached_templates: Dict[str, Tuple[Tuple[int, int], Image.Image]] = {}
        self._cached_cv2: Dict[str, Tuple[Tuple[int, int], Any]] = {}
        self._cached_whitelist_entries: Dict[Tuple[str, int, int], Tuple[Tuple[int, int], Dict[str, Any]]] = {}
        self._cached_yellow_pts: Dict[str, Tuple[Tuple[int, int], Any]] = {}
        self._cached_dir_files: Dict[str, Tuple[int, List[Path]]] = {}

    def list_image_files(self, directory: Path) -> List[Path]:
        """Returns cached sorted list of .png/.jpg files in directory, invalidated by dir mtime."""
        try:
            dir_mtime = directory.stat().st_mtime_ns
            key = str(directory)
            cached = self._cached_dir_files.get(key)
            if cached and cached[0] == dir_mtime:
                return cached[1]
            files = sorted(list(directory.glob("*.png")) + list(directory.glob("*.jpg")))
            self._cached_dir_files[key] = (dir_mtime, files)
            return files
        except Exception:
            return list(directory.glob("*.png")) + list(directory.glob("*.jpg"))

    def _get_file_sig(self, path: Path) -> Optional[Tuple[int, int]]:
        try:
            st = path.stat()
            return (st.st_mtime_ns, st.st_size)
        except Exception:
            return None

    def _get_cached_pil(self, path: Path) -> Optional[Image.Image]:
        sig = self._get_file_sig(path)
        if sig is None:
            return None
        key = str(path)
        cached = self._cached_templates.get(key)
        if cached and cached[0] == sig:
            return cached[1]
        img = Image.open(path).convert("RGB")
        self._cached_templates[key] = (sig, img)
        return img

    def _get_cached_cv2(self, path: Path):
        if not HAS_CV2:
            return None
        sig = self._get_file_sig(path)
        if sig is None:
            return None
        key = str(path)
        cached = self._cached_cv2.get(key)
        if cached and cached[0] == sig:
            return cached[1]
        pil_img = self._get_cached_pil(path)
        if pil_img is None:
            return None
        arr = self._pil_to_cv2(pil_img)
        self._cached_cv2[key] = (sig, arr)
        return arr

    def _pil_to_cv2(self, pil_img: Image.Image):
        """Converts PIL RGB Image to OpenCV BGR numpy array."""
        if not HAS_CV2:
            return None
        rgb = pil_img if pil_img.mode == "RGB" else pil_img.convert("RGB")
        arr = np.asarray(rgb)
        return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)

    def is_slot_empty(self, slot_crop: Image.Image, threshold: float = None) -> bool:
        """
        FR-2: Deteksi Status Slot (Berisi vs Kosong)
        Determines whether an inventory or storage slot is empty or has an item.
        Uses texture variance and color standard deviation.
        """
        if threshold is None:
            threshold = float(self.config.get("rules", "empty_slot_threshold", 18.0))

        w, h = slot_crop.size
        margin_x = max(2, int(w * 0.20))
        margin_y = max(2, int(h * 0.20))
        inner = slot_crop.crop((margin_x, margin_y, w - margin_x, h - margin_y)).convert("RGB")

        if HAS_CV2:
            arr = np.asarray(inner)
            std_dev = float(np.std(arr))
            return bool(std_dev < threshold)
        else:
            from PIL import ImageStat
            stat = ImageStat.Stat(inner)
            avg_std = sum(stat.stddev) / 3.0
            return bool(avg_std < threshold)

    @staticmethod
    def _match_cv2_arrays(hay_cv, need_cv, threshold: float = 0.8) -> Optional[Tuple[int, int, float]]:
        if hay_cv is None or need_cv is None:
            return None
        if need_cv.shape[0] > hay_cv.shape[0] or need_cv.shape[1] > hay_cv.shape[1]:
            return None
        res = cv2.matchTemplate(hay_cv, need_cv, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(res)
        if max_val >= threshold:
            h, w = need_cv.shape[:2]
            return max_loc[0] + w // 2, max_loc[1] + h // 2, float(max_val)
        return None

    def match_template_in_image(
        self,
        haystack: Image.Image,
        needle: Image.Image,
        threshold: float = 0.8,
        step: int = 4
    ) -> Optional[Tuple[int, int, float]]:
        """
        Finds needle inside haystack.
        Returns (center_x, center_y, confidence) or None if below threshold.
        """
        if HAS_CV2:
            return self._match_cv2_arrays(self._pil_to_cv2(haystack), self._pil_to_cv2(needle), threshold)
        else:
            # PIL sliding difference fallback
            from PIL import ImageChops, ImageStat
            hw, hh = haystack.size
            nw, nh = needle.size
            if nw > hw or nh > hh:
                return None

            needle_rgb = needle.convert("RGB")
            best_score = 0.0
            best_pos = None

            for y in range(0, hh - nh + 1, max(1, step)):
                for x in range(0, hw - nw + 1, max(1, step)):
                    patch = haystack.crop((x, y, x + nw, y + nh)).convert("RGB")
                    diff = ImageChops.difference(patch, needle_rgb)
                    stat = ImageStat.Stat(diff)
                    mae = sum(stat.mean) / 3.0
                    score = max(0.0, 1.0 - (mae / 255.0))
                    if score > best_score:
                        best_score = score
                        best_pos = (x + nw // 2, y + nh // 2)

            if best_score >= threshold and best_pos:
                return best_pos[0], best_pos[1], best_score
            return None

    def _find_template_file(
        self,
        search_img: Image.Image,
        tpl_path: Path,
        threshold: float = 0.70,
        step: int = 4
    ) -> Optional[Tuple[int, int, float]]:
        """Finds template image file inside search_img using cached CV2 or PIL fallback."""
        if not tpl_path.exists() or search_img is None:
            return None
        try:
            if HAS_CV2:
                hay_cv = self._pil_to_cv2(search_img)
                need_cv = self._get_cached_cv2(tpl_path)
                return self._match_cv2_arrays(hay_cv, need_cv, threshold=threshold)
            needle = self._get_cached_pil(tpl_path)
            return self.match_template_in_image(search_img, needle, threshold=threshold, step=step) if needle else None
        except Exception as e:
            print(f"[TemplateMatcher] Error matching template {tpl_path.name}: {e}")
            return None

    def _verify_pil_bright_iou(
        self,
        haystack: Image.Image,
        needle: Image.Image,
        cx: int,
        cy: int,
        min_luma: int = 150,
        min_iou: float = 0.60
    ) -> bool:
        """Verifies bright text/border pixel overlap around a PIL match center."""
        nw, nh = needle.size
        x1 = max(0, cx - nw // 2)
        y1 = max(0, cy - nh // 2)
        patch = haystack.crop((x1, y1, x1 + nw, y1 + nh)).convert("RGB")
        n_rgb = needle.convert("RGB")
        p_pts = {(x, y) for y in range(nh) for x in range(nw) if min(patch.getpixel((x, y))) >= min_luma}
        n_pts = {(x, y) for y in range(nh) for x in range(nw) if min(n_rgb.getpixel((x, y))) >= min_luma}
        return self._match_pattern_iou(p_pts, n_pts) >= min_iou

    def detect_vendor_button(self, client_img: Image.Image, threshold: float = 0.70) -> Optional[Tuple[int, int, float]]:
        """Locates the 'Vendor' button inside the open Tantra Inventory window."""
        tpl_path = self.templates_dir / "btn_vendor.png"
        if not tpl_path.exists() or client_img is None:
            return None
        if HAS_CV2:
            return self._find_template_file(client_img, tpl_path, threshold=threshold)
        needle = self._get_cached_pil(tpl_path)
        if needle is None:
            return None
        res = self.match_template_in_image(client_img, needle, threshold=threshold, step=2)
        if res is None:
            return None
        if not self._verify_pil_bright_iou(client_img, needle, res[0], res[1], min_luma=175, min_iou=0.50):
            return None
        return res

    def _detect_tab_title_window(self, client_img: Image.Image, tpl_filename: str, threshold: float = 0.66) -> bool:
        """Detects an open in-game panel by matching its silver/white tab title bar."""
        tpl_path = self.templates_dir / tpl_filename
        if not tpl_path.exists() or client_img is None:
            return False
        if HAS_CV2:
            return self._find_template_file(client_img, tpl_path, threshold=threshold) is not None
        needle = self._get_cached_pil(tpl_path)
        if needle is None:
            return False
        res = self.match_template_in_image(client_img, needle, threshold=0.80, step=2)
        if res is None:
            return False
        return self._verify_pil_bright_iou(client_img, needle, res[0], res[1], min_luma=150, min_iou=0.55)

    def detect_vendor_window_open(self, client_img: Image.Image, threshold: float = 0.66) -> bool:
        """Checks whether the 'My personal store' (Vendor) window is currently open."""
        return self._detect_tab_title_window(client_img, "vendor_window_title.png", threshold=threshold)

    def detect_inventory_open(self, client_img: Image.Image, threshold: float = 0.66) -> bool:
        """Checks whether Inventory is open (Inventory header, Vendor button, or open Vendor panel)."""
        if client_img is None:
            return False
        if self._detect_tab_title_window(client_img, "inventory_window_title.png", threshold=threshold):
            return True
        if self.detect_vendor_button(client_img, threshold=0.70) is not None:
            return True
        return self.detect_vendor_window_open(client_img, threshold=threshold)

    def _find_verified_template(
        self,
        search_img: Image.Image,
        tpl_path: Path,
        threshold: float = 0.72,
        step: int = 2,
        min_luma: int = 160,
        min_iou: float = 0.45
    ) -> Optional[Tuple[int, int, float]]:
        """Finds template via CV2 or PIL + bright-pixel IoU verification (rejects flat dark background matches)."""
        res = self._find_template_file(search_img, tpl_path, threshold=threshold, step=step)
        if res is None:
            return None
        if not HAS_CV2:
            needle = self._get_cached_pil(tpl_path)
            if needle is None or not self._verify_pil_bright_iou(
                search_img, needle, res[0], res[1], min_luma=min_luma, min_iou=min_iou
            ):
                return None
        return res

    def detect_trade_window_header(
        self, client_img: Image.Image, threshold: float = 0.72
    ) -> Optional[Tuple[int, int, float]]:
        """Locates the 'Trade' title tab bar of the Tantra Trade window."""
        if client_img is None:
            return None
        return self._find_verified_template(
            client_img, self.templates_dir / "trade_window_title.png",
            threshold=threshold, step=2, min_luma=150, min_iou=0.45
        )

    def detect_trade_button(self, client_img: Image.Image, threshold: float = 0.70) -> Optional[Tuple[int, int, float]]:
        """
        Locates OUR right-side 'TRADE' button inside an open Trade window (next to Cancel),
        never clicking the opponent's left-side Trade button or the Inventory Trade button.
        """
        if client_img is None:
            return None
        trade_tpl = self.templates_dir / "btn_trade.png"
        if not trade_tpl.exists():
            return None

        cw, ch = client_img.size
        header = self.detect_trade_window_header(client_img, threshold=max(0.65, threshold - 0.05))
        if header is not None:
            hx, hy, _ = header
            rx1 = max(0, hx + 35)
            ry1 = max(0, hy + 100)
            rx2 = min(cw, hx + 260)
            ry2 = min(ch, hy + 200)
            if rx2 > rx1 + 40 and ry2 > ry1 + 15:
                roi = client_img.crop((rx1, ry1, rx2, ry2))
                hit = self._find_verified_template(roi, trade_tpl, threshold=threshold, step=2, min_luma=165, min_iou=0.42)
                if hit is not None:
                    return (rx1 + hit[0], ry1 + hit[1], hit[2])

        # Fallback: anchor off Trade window's Cancel button (excluding rightmost Inventory strip)
        cancel_tpl = self.templates_dir / "btn_trade_cancel.png"
        if cancel_tpl.exists():
            left_area = client_img.crop((0, 0, max(100, int(cw * 0.80)), ch))
            cancel_hit = self._find_verified_template(
                left_area, cancel_tpl, threshold=max(0.68, threshold - 0.03), step=2, min_luma=165, min_iou=0.42
            )
            if cancel_hit is not None:
                cx, cy, _ = cancel_hit
                bx1 = max(0, cx - 125)
                by1 = max(0, cy - 22)
                bx2 = max(bx1 + 10, cx - 30)
                by2 = min(ch, cy + 22)
                if bx2 > bx1 + 40 and by2 > by1 + 12:
                    roi = client_img.crop((bx1, by1, bx2, by2))
                    hit = self._find_verified_template(roi, trade_tpl, threshold=threshold, step=2, min_luma=165, min_iou=0.42)
                    if hit is not None:
                        return (bx1 + hit[0], by1 + hit[1], hit[2])
        return None

    def detect_trade_window_open(self, client_img: Image.Image, threshold: float = 0.68) -> bool:
        """Checks whether the Tantra Trade window is currently visible."""
        if client_img is None:
            return False
        if self.detect_trade_window_header(client_img, threshold=threshold) is not None:
            return True
        return self.detect_trade_button(client_img, threshold=threshold) is not None

    def detect_trade_dialog_ok(
        self, client_img: Image.Image, msg_kind: str = "any", threshold: float = 0.72
    ) -> Optional[Tuple[str, int, int, float]]:
        """
        Detects either incoming Trade Request ('requested a trade') or final 'Confirm the trade?'
        Message popup and locates its OK button, while strictly ignoring death respawn popups.
        Returns (kind, ok_x, ok_y, score) or None.
        """
        if client_img is None or self.detect_death_popup(client_img) is not None:
            return None

        cw, ch = client_img.size
        rx1, ry1 = max(0, int(cw * 0.12)), max(0, int(ch * 0.12))
        rx2, ry2 = min(cw, int(cw * 0.88)), min(ch, int(ch * 0.88))
        if rx2 <= rx1 + 40 or ry2 <= ry1 + 40:
            return None
        region = client_img.crop((rx1, ry1, rx2, ry2))

        prompts = []
        if msg_kind in ("any", "confirm"):
            prompts.append(("confirm", self.templates_dir / "trade_confirm_msg.png"))
        if msg_kind in ("any", "request"):
            prompts.append(("request", self.templates_dir / "trade_request_msg.png"))

        matched_prompt = None
        for kind, tpl_path in prompts:
            if not tpl_path.exists():
                continue
            hit = self._find_verified_template(
                region, tpl_path, threshold=max(0.68, threshold - 0.04), step=2, min_luma=165, min_iou=0.45
            )
            if hit is not None:
                matched_prompt = (kind, rx1 + hit[0], ry1 + hit[1], hit[2])
                break

        ok_candidates = [self.templates_dir / "trade_popup_ok.png", self.templates_dir / "btn_ok.png"]
        if matched_prompt is not None:
            kind, mx, my, p_score = matched_prompt
            bx1 = max(0, mx - 90)
            by1 = max(0, my + 20)
            bx2 = min(cw, mx + 220)
            by2 = min(ch, my + 125)
            btn_roi = client_img.crop((bx1, by1, bx2, by2))
            for ok_path in ok_candidates:
                if not ok_path.exists():
                    continue
                ok_hit = self._find_verified_template(
                    btn_roi, ok_path, threshold=threshold, step=2, min_luma=160, min_iou=0.40
                )
                if ok_hit is not None:
                    return (kind, bx1 + ok_hit[0], by1 + ok_hit[1], ok_hit[2])
            return (kind, mx + 45, my + 63, p_score)

        # Fallback only if request/confirm text templates are missing and user cropped custom trade_popup_ok
        if msg_kind in ("any", "request") and not (self.templates_dir / "trade_request_msg.png").exists():
            custom_ok = self.templates_dir / "trade_popup_ok.png"
            if custom_ok.exists():
                ok_hit = self._find_verified_template(region, custom_ok, threshold=threshold, step=2, min_luma=160, min_iou=0.40)
                if ok_hit is not None:
                    return ("request", rx1 + ok_hit[0], ry1 + ok_hit[1], ok_hit[2])
        return None

    def detect_trade_request_popup(
        self, client_img: Image.Image, threshold: float = 0.72
    ) -> Optional[Tuple[int, int, float]]:
        """Backwards-compatible helper returning (ok_x, ok_y, score) for incoming trade request popup."""
        hit = self.detect_trade_dialog_ok(client_img, msg_kind="request", threshold=threshold)
        if hit is not None:
            return (hit[1], hit[2], hit[3])
        return None

    def detect_sell_popup(self, client_img: Image.Image) -> bool:
        """
        FR-6: Detects if the sell confirmation dialog ('Message' / 'Will you sell') is visible.
        Checks for the OK button or the popup message title.
        """
        ok_btn_path = self.templates_dir / "btn_ok.png"
        msg_title_path = self.templates_dir / "popup_message_title.png"

        # Search in center region of the client window
        search_region = client_img.crop((200, 150, 824, 600))
        hay_cv = self._pil_to_cv2(search_region) if HAS_CV2 else None

        for path, thresh in ((ok_btn_path, 0.72), (msg_title_path, 0.70)):
            if not path.exists():
                continue
            if HAS_CV2:
                need_cv = self._get_cached_cv2(path)
                if self._match_cv2_arrays(hay_cv, need_cv, thresh) is not None:
                    return True
            else:
                needle = self._get_cached_pil(path)
                if needle and self.match_template_in_image(search_region, needle, threshold=thresh) is not None:
                    return True

        return False

    def detect_death_popup(self, client_img: Image.Image, threshold: float = 0.65) -> Optional[Tuple[int, int, float]]:
        """
        Detects character death respawn dialog:
        'If you click OK, you will respawn at the last saved location'.
        Checks popup_respawn_death.png and death_text_needle.png in templates_dir across full screen.
        Compatible with 800x600, 1024x768, and any dragged popup positions.
        Returns (center_x, center_y, confidence) or None.
        """
        search_region = client_img
        hay_cv = self._pil_to_cv2(search_region) if HAS_CV2 else None

        candidates = [
            self.templates_dir / "popup_respawn_death.png",
            self.templates_dir / "death_text_needle.png"
        ]

        for cand_path in candidates:
            if cand_path.exists():
                try:
                    if HAS_CV2:
                        need_cv = self._get_cached_cv2(cand_path)
                        res = self._match_cv2_arrays(hay_cv, need_cv, threshold=threshold)
                    else:
                        needle = self._get_cached_pil(cand_path)
                        res = self.match_template_in_image(search_region, needle, threshold=threshold) if needle else None
                    if res is not None:
                        return res
                except Exception as e:
                    print(f"[TemplateMatcher] Error matching death popup: {e}")

        return None

    def detect_storage_popup(self, client_img: Image.Image, threshold: float = 0.70) -> Optional[Tuple[str, int, int, float]]:
        """
        Detects modal popups (Notice, Quiz, Lucky Number, Raffle) blocking the storage window.
        Scans against all popup templates in config.storage_popups_dir.
        Returns (popup_name, center_x, center_y, confidence) or None.
        """
        popups_dir = getattr(self.config, "storage_popups_dir", self.config.assets_dir / "storage_popups")
        popup_files = list(popups_dir.glob("*.png")) + list(popups_dir.glob("*.jpg"))
        if not popup_files:
            return None

        # Search region: seluruh layar game Tantra agar popup tetap terdeteksi meski digeser ke mana saja
        search_region = client_img
        hay_cv = self._pil_to_cv2(search_region) if HAS_CV2 else None

        best_match = None
        best_conf = 0.0

        for p_file in popup_files:
            try:
                if HAS_CV2:
                    need_cv = self._get_cached_cv2(p_file)
                    res = self._match_cv2_arrays(hay_cv, need_cv, threshold=threshold)
                else:
                    needle = self._get_cached_pil(p_file)
                    res = self.match_template_in_image(search_region, needle, threshold=threshold) if needle else None
                if res is not None:
                    rx, ry, conf = res
                    if conf > best_conf:
                        best_conf = conf
                        best_match = (p_file.stem, rx, ry, conf)
            except Exception as e:
                print(f"[TemplateMatcher] Error checking popup template {p_file}: {e}")

        return best_match

    @staticmethod
    def calc_color_fidelity(slot_img: Image.Image, icon_img: Image.Image) -> float:
        """
        Calculates color fidelity (0.0 to 1.0) between slot image and template icon.
        Distinguishes between items that share the exact same 3D/2D shape but have
        different color palettes/tiers (e.g. Bronze vs Gold medals, Red vs Blue potions,
        different tier scrolls/ores).
        """
        from PIL import ImageStat
        w, h = slot_img.size
        icon_resized = icon_img.resize((w, h), Image.Resampling.BILINEAR)

        # Focus on center 75% where the item graphic resides (avoids slot borders)
        pad_w = max(1, int(w * 0.12))
        pad_h = max(1, int(h * 0.12))
        c_slot = slot_img.crop((pad_w, pad_h, max(pad_w + 1, w - pad_w), max(pad_h + 1, h - pad_h)))
        c_icon = icon_resized.crop((pad_w, pad_h, max(pad_w + 1, w - pad_w), max(pad_h + 1, h - pad_h)))

        st_slot = ImageStat.Stat(c_slot)
        st_icon = ImageStat.Stat(c_icon)

        ch_diffs = [abs(a - b) for a, b in zip(st_slot.mean[:3], st_icon.mean[:3])]
        avg_diff = sum(ch_diffs) / 3.0
        max_diff = max(ch_diffs)

        # 32-bin per channel histogram intersection
        hA = c_slot.histogram()
        hB = c_icon.histogram()
        sim_channels = []
        for c in range(3):
            rawA = [sum(hA[c * 256 + i * 8 : c * 256 + (i + 1) * 8]) for i in range(32)]
            rawB = [sum(hB[c * 256 + i * 8 : c * 256 + (i + 1) * 8]) for i in range(32)]
            sA = sum(rawA) or 1
            sB = sum(rawB) or 1
            sim_c = sum(min(a / sA, b / sB) for a, b in zip(rawA, rawB))
            sim_channels.append(sim_c)
        hist_sim = sum(sim_channels) / 3.0

        # Fidelity formula: drops sharply when color tone differs significantly
        fidelity = max(0.0, 1.0 - (avg_diff / 18.0))
        if max_diff > 22.0:
            fidelity *= max(0.0, 1.0 - (max_diff - 22.0) / 15.0)

        fidelity *= (0.5 + 0.5 * hist_sim)
        return float(fidelity)

    def _get_whitelist_icon_entry(self, icon_path: Path, sw_in: int, sh_in: int) -> Optional[Dict[str, Any]]:
        """Returns cached resized & cv2-converted icon variants for fast multi-slot whitelist matching."""
        sig = self._get_file_sig(icon_path)
        if sig is None:
            return None
        cache_key = (str(icon_path), sw_in, sh_in)
        cached = self._cached_whitelist_entries.get(cache_key)
        if cached and cached[0] == sig:
            return cached[1]

        icon_img = self._get_cached_pil(icon_path)
        if icon_img is None:
            return None
        iw, ih = icon_img.size
        if iw < 4 or ih < 4:
            return None

        inner_icon = icon_img.crop((2, 2, max(3, iw - 2), max(3, ih - 2))) if (iw >= 30 and ih >= 30) else icon_img
        iiw, iih = inner_icon.size
        icon_exact = inner_icon.resize((sw_in, sh_in), Image.Resampling.BILINEAR)

        entry: Dict[str, Any] = {
            "inner_icon": inner_icon,
            "icon_exact": icon_exact,
        }
        if HAS_CV2:
            target_w = max(10, sw_in - 4)
            target_h = max(10, sh_in - 4)
            icon_small = inner_icon.resize((target_w, target_h), Image.Resampling.BILINEAR)
            entry["cv_small"] = self._pil_to_cv2(icon_small)
            entry["cv_exact"] = self._pil_to_cv2(icon_exact)
            if iiw >= 10 and iih >= 10:
                pad = 2
                icon_needle = inner_icon.crop((pad, pad, max(pad + 4, iiw - pad), max(pad + 4, iih - pad)))
                entry["cv_needle"] = self._pil_to_cv2(icon_needle)
            else:
                entry["cv_needle"] = None

        self._cached_whitelist_entries[cache_key] = (sig, entry)
        return entry

    def match_item_in_whitelist(
        self,
        slot_crop: Image.Image,
        whitelist_dir: Optional[Path] = None,
        threshold: Optional[float] = None,
        excluded_names: Optional[set] = None
    ) -> Tuple[bool, Optional[str], float]:
        """
        Compares slot image against all icons in whitelist_dir (defaults to assets/merchant_blacklist/).
        Uses sliding window matching to tolerate 1-4px calibration shifts and jitter,
        combined with color fidelity weighting to distinguish recolored item variants.
        Optional excluded_names skips filenames explicitly disabled by the user.
        Returns (is_whitelisted, item_name, confidence).
        """
        target_dir = whitelist_dir if whitelist_dir is not None else self.whitelist_dir
        if threshold is None:
            threshold = float(self.config.get("rules", "sell_whitelist_match_threshold", 0.50))

        whitelist_files = self.list_image_files(target_dir)
        if excluded_names:
            whitelist_files = [p for p in whitelist_files if p.name not in excluded_names]
        if not whitelist_files:
            return False, None, 0.0

        best_score = 0.0
        best_name = None

        w, h = slot_crop.size
        inner_slot = slot_crop.crop((2, 2, max(3, w - 2), max(3, h - 2))).convert("RGB")
        sw_in, sh_in = inner_slot.size
        slot_cv = self._pil_to_cv2(inner_slot) if HAS_CV2 else None

        for icon_path in whitelist_files:
            icon_name = icon_path.stem
            try:
                entry = self._get_whitelist_icon_entry(icon_path, sw_in, sh_in)
                if entry is None:
                    continue

                if HAS_CV2 and slot_cv is not None:
                    scores = []
                    for key in ("cv_small", "cv_exact", "cv_needle"):
                        need_cv = entry.get(key)
                        if need_cv is not None and slot_cv.shape[0] >= need_cv.shape[0] and slot_cv.shape[1] >= need_cv.shape[1]:
                            res = cv2.matchTemplate(slot_cv, need_cv, cv2.TM_CCOEFF_NORMED)
                            if key == "cv_exact":
                                scores.append(float(res[0][0]))
                            else:
                                _, max_v, _, _ = cv2.minMaxLoc(res)
                                scores.append(float(max_v))

                    structural_score = max(scores) if scores else 0.0
                else:
                    from PIL import ImageChops, ImageStat
                    diff = ImageChops.difference(inner_slot, entry["icon_exact"])
                    stat = ImageStat.Stat(diff)
                    mae = sum(stat.mean) / 3.0
                    structural_score = max(0.0, 1.0 - (mae / 255.0))

                # Weight structural match score with color fidelity (rejects recolored items)
                color_fidelity = self.calc_color_fidelity(inner_slot, entry["inner_icon"])
                score = structural_score * color_fidelity

                if score > best_score:
                    best_score = score
                    best_name = icon_name
            except Exception as e:
                print(f"[TemplateMatcher] Error matching {icon_path}: {e}")

        # Toleransi: jika skor sama dengan threshold (misal 0.50 == 0.50) atau lebih -> Cocok (JANGAN dieksekusi)
        # Hanya dieksekusi jika skor benar-benar kurang dari threshold
        is_match = bool(round(best_score, 2) >= round(threshold, 2) or best_score >= (threshold - 1e-4))
        return is_match, best_name, float(best_score)

    # =========================================================================
    # NPC & Navigation Detection Methods
    # =========================================================================
    @staticmethod
    def _is_yellow_pixel(r: int, g: int, b: int) -> bool:
        """
        Detects yellow text pixels regardless of terrain blending, anti-aliasing, or lighting.
        Yellow color requires high Red & Green, and significantly lower Blue relative to both.
        """
        return bool(r > 160 and g > 160 and (r - b) > 40 and (g - b) > 40)

    def find_yellow_tag_clusters(self, client_img: Image.Image, min_pixels: int = 25) -> List[Dict]:
        """
        Fast C-accelerated scan for yellow text pixels (NPC names like Tradesman Abahan & Jeweler Ashuri).
        Uses PIL channel operations for ~10x speedup and line-based bounding box clustering.
        Returns a list of cluster dicts: {'x_mid', 'y_mid', 'x_min', 'x_max', 'y_min', 'y_max', 'count'}.
        """
        from PIL import ImageChops
        offset_x, offset_y = 50, 40
        w_img, h_img = client_img.size
        crop_w = max(10, w_img - 100)
        crop_h = max(10, h_img - 120)

        crop = client_img.crop((offset_x, offset_y, offset_x + crop_w, offset_y + crop_h)).convert("RGB")
        r, g, b = crop.split()

        # C-accelerated thresholding & difference mask:
        # (r > 160) & (g > 160) & ((r - b) > 40) & ((g - b) > 40)
        r_th = r.point(lambda p: 255 if p > 160 else 0)
        g_th = g.point(lambda p: 255 if p > 160 else 0)
        rg_mask = ImageChops.multiply(r_th, g_th)

        r_sub_b = ImageChops.subtract(r, b).point(lambda p: 255 if p > 40 else 0)
        g_sub_b = ImageChops.subtract(g, b).point(lambda p: 255 if p > 40 else 0)
        diff_mask = ImageChops.multiply(r_sub_b, g_sub_b)

        yellow_mask = ImageChops.multiply(rg_mask, diff_mask)
        raw_bytes = yellow_mask.tobytes()
        mw, mh = yellow_mask.size

        clusters = []
        for idx in range(len(raw_bytes)):
            if raw_bytes[idx]:
                x = (idx % mw) + offset_x
                y = (idx // mw) + offset_y
                matched = False
                for c in clusters:
                    # Text line clustering: vertical within 8px, horizontal within 24px of word bounding box
                    if abs(c["y_mid"] - y) <= 8 and (c["x_min"] - 24) <= x <= (c["x_max"] + 24):
                        c["pts"].append((x, y))
                        c["x_min"] = min(c["x_min"], x)
                        c["x_max"] = max(c["x_max"], x)
                        c["y_min"] = min(c["y_min"], y)
                        c["y_max"] = max(c["y_max"], y)
                        c["x_mid"] = (c["x_min"] + c["x_max"]) // 2
                        c["y_mid"] = (c["y_min"] + c["y_max"]) // 2
                        matched = True
                        break
                if not matched:
                    clusters.append({
                        "x_min": x, "x_max": x,
                        "y_min": y, "y_max": y,
                        "x_mid": x, "y_mid": y,
                        "pts": [(x, y)]
                    })

        valid_clusters = []
        for c in clusters:
            count = len(c["pts"])
            if count >= min_pixels:
                valid_clusters.append({
                    "x_mid": c["x_mid"],
                    "y_mid": c["y_mid"],
                    "x_min": c["x_min"],
                    "x_max": c["x_max"],
                    "y_min": c["y_min"],
                    "y_max": c["y_max"],
                    "count": count
                })

        # Sort clusters from top to bottom (ascending y)
        valid_clusters.sort(key=lambda item: item["y_mid"])
        return valid_clusters

    def _extract_yellow_points(self, img_crop: Image.Image) -> set:
        """Extracts relative (x, y) coordinates of yellow text pixels."""
        rgb = img_crop.convert("RGB")
        w, h = rgb.size
        pts = set()
        for y in range(h):
            for x in range(w):
                r, g, b = rgb.getpixel((x, y))
                if self._is_yellow_pixel(r, g, b):
                    pts.add((x, y))
        return pts

    def _match_pattern_iou(self, cand_pts: set, tmpl_pts: set) -> float:
        """Calculates IoU match score between candidate yellow points and template yellow points."""
        if not cand_pts or not tmpl_pts:
            return 0.0
        min_cx = min(p[0] for p in cand_pts)
        min_cy = min(p[1] for p in cand_pts)
        min_tx = min(p[0] for p in tmpl_pts)
        min_ty = min(p[1] for p in tmpl_pts)

        cand_norm = set((p[0] - min_cx, p[1] - min_cy) for p in cand_pts)
        tmpl_norm = set((p[0] - min_tx, p[1] - min_ty) for p in tmpl_pts)

        best_iou = 0.0
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                shifted_tmpl = set((p[0] + dx, p[1] + dy) for p in tmpl_norm)
                intersection = len(cand_norm.intersection(shifted_tmpl))
                union = len(cand_norm.union(shifted_tmpl))
                iou = intersection / union if union > 0 else 0.0
                if iou > best_iou:
                    best_iou = iou
        return best_iou

    def detect_npc_tag(self, client_img: Image.Image, target_npc: str = "ashuri", threshold: float = 0.50) -> Optional[Tuple[int, int, float]]:
        """
        Detects NPC yellow text tag ('ashuri' or 'abahan') using shape-accurate binary IoU matching.
        Strictly rejects unrelated NPCs like Craftsman Kirika (score ~0.18 < 0.50).
        Returns (center_x, center_y, confidence) or None if target is not visible.
        """
        target_lower = target_npc.lower()
        tpl_name = "npc_ashuri_exact.png" if "ashuri" in target_lower else "npc_abahan_exact.png"
        tpl_path = self.templates_dir / tpl_name

        if not tpl_path.exists():
            tpl_path = self.templates_dir / ("npc_ashuri_tag.png" if "ashuri" in target_lower else "npc_abahan_tag.png")

        if not tpl_path.exists():
            return None

        try:
            tmpl_img = Image.open(tpl_path)
            tmpl_pts = self._extract_yellow_points(tmpl_img)
            if not tmpl_pts:
                return None
        except Exception:
            return None

        clusters = self.find_yellow_tag_clusters(client_img, min_pixels=25)
        if not clusters:
            return None

        best_match = None
        best_score = 0.0

        w_img, h_img = client_img.size

        for c in clusters:
            pad = 3
            cx1 = max(0, c["x_min"] - pad)
            cy1 = max(0, c["y_min"] - pad)
            cx2 = min(w_img, c["x_max"] + pad)
            cy2 = min(h_img, c["y_max"] + pad)

            crop = client_img.crop((cx1, cy1, cx2, cy2))
            cand_pts = self._extract_yellow_points(crop)
            score = self._match_pattern_iou(cand_pts, tmpl_pts)

            if score > best_score:
                best_score = score
                best_match = (c["x_mid"], c["y_mid"], float(score))

        # Only accept if match score meets threshold (eliminates Kirika, other players/NPCs)
        if best_match and best_score >= threshold:
            return best_match

        return None

    def detect_conversation_dialog(self, client_img: Image.Image, threshold: float = 0.65) -> bool:
        """
        Checks if the NPC Conversation window is currently open.
        Looks for the 'Conversation' header at top-left (x: 10-200, y: 80-140).
        """
        conv_tpl = self.templates_dir / "dialog_conversation_title.png"
        if conv_tpl.exists():
            needle = Image.open(conv_tpl)
            search_region = client_img.crop((10, 70, 220, 150))
            res = self.match_template_in_image(search_region, needle, threshold=threshold)
            if res is not None:
                return True

        # Fallback: check for dark conversation box with orange options
        rgb_img = client_img.crop((10, 80, 350, 450)).convert("RGB")
        orange_count = 0
        w, h = rgb_img.size
        for y in range(h):
            for x in range(w):
                r, g, b = rgb_img.getpixel((x, y))
                if r > 180 and 80 < g < 180 and b < 60:
                    orange_count += 1
                    if orange_count > 60:
                        return True
        return False

    def detect_dialog_menu_option(self, client_img: Image.Image, option_type: str = "storage", threshold: float = 0.65) -> Optional[Tuple[int, int]]:
        """
        Finds the clickable coordinate for the dialog option:
        - option_type == 'storage': 'Store/Remove Items'
        - option_type == 'merchant': 'Buy/Sell Items'
        Returns (x, y) coordinates relative to client canvas, or None.
        """
        tpl_name = "dialog_store_menu.png" if option_type == "storage" else "dialog_merchant_menu.png"
        tpl_path = self.templates_dir / tpl_name

        search_crop = client_img.crop((50, 200, 300, 320))
        if tpl_path.exists():
            needle = Image.open(tpl_path)
            res = self.match_template_in_image(search_crop, needle, threshold=threshold)
            if res is not None:
                rx, ry, _ = res
                return rx + 50, ry + 200

        # Fallback: calculate based on orange text line 2 in conversation dialog
        rgb_crop = search_crop.convert("RGB")
        w, h = rgb_crop.size
        orange_pts = []
        for y in range(h):
            for x in range(w):
                r, g, b = rgb_crop.getpixel((x, y))
                if r > 180 and 80 < g < 180 and b < 60:
                    orange_pts.append((x + 50, y + 200))

        if not orange_pts:
            # Default fallback coordinates based on UI layout
            return (167, 270) if option_type == "storage" else (167, 242)

        # The action option is always in the lower group of orange text
        y_split = 255 if option_type == "storage" else 235
        line2_pts = [p for p in orange_pts if p[1] >= y_split]
        if line2_pts:
            avg_x = sum(p[0] for p in line2_pts) // len(line2_pts)
            avg_y = sum(p[1] for p in line2_pts) // len(line2_pts)
            return avg_x, avg_y

        return (167, 270) if option_type == "storage" else (167, 242)
