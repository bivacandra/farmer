"""
Auto Pot Controller for Tantra Online Macro.
Monitors Character HP and TP (MP) bars periodically via screen capture and color analysis.
Triggers potion hotkeys (e.g. F9 for HP, F10 for TP) when percentages fall below user-defined thresholds.
Thread-safe execution compatible with Auto Hunt and standalone modes.
"""

import threading
import time
from typing import Dict, Any, Callable, List, Optional, Tuple
from PIL import Image


DEFAULT_POT_CONFIG: Dict[str, Any] = {
    "enabled": True,
    "sync_with_auto_hunt": True,
    "check_interval_sec": 0.20,
    "hp": {
        "enabled": True,
        "threshold_pct": 50,
        "key": "f9",
        "cooldown_sec": 1.0,
        "box": {"x": 4, "y": 54, "w": 214, "h": 14}
    },
    "tp": {
        "enabled": True,
        "threshold_pct": 50,
        "key": "f10",
        "cooldown_sec": 1.0,
        "box": {"x": 4, "y": 69, "w": 214, "h": 14}
    },
    "protect": {
        "enabled": False,
        "threshold_pct": 30,
        "key": "1",
        "cooldown_sec": 10.0
    }
}


class PotController:
    def __init__(self, input_controller, screen_capture, window_manager, config, logger: Optional[Callable[[str], None]] = None):
        self.input = input_controller
        self.screen = screen_capture
        self.wm = window_manager
        self.config = config
        self.log_fn = logger or print

        self.is_running = False
        self.is_paused = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        # Runtime trackers
        self.last_hp_pot_time: float = 0.0
        self.last_tp_pot_time: float = 0.0
        self.last_protect_skill_time: float = 0.0
        self.hp_pot_count: int = 0
        self.tp_pot_count: int = 0
        self.protect_skill_count: int = 0
        self.current_hp_pct: Optional[float] = None
        self.current_tp_pct: Optional[float] = None
        self.current_exp_pct: Optional[float] = None
        self.current_exp_source: str = ""
        self.last_read_time: float = 0.0
        self._last_exp_check_time: float = 0.0
        self.on_exp_check_callback: Optional[Callable[[], None]] = None

    def log(self, text: str):
        if self.log_fn:
            self.log_fn(text)

    def get_pot_cfg(self) -> Dict[str, Any]:
        return self.config.get("auto_pot", DEFAULT_POT_CONFIG)

    @staticmethod
    def is_hp_pixel(r: int, g: int, b: int) -> bool:
        """
        Detects red HP bar pixels in Tantra Online HUD.
        Solid red or shaded red with strong red dominance over green and blue.
        """
        return r >= 110 and (r > g * 1.25) and (r > b * 1.25)

    @staticmethod
    def is_tp_pixel(r: int, g: int, b: int) -> bool:
        """
        Detects blue/cyan TP (Prana/Mana) bar pixels in Tantra Online HUD.
        Solid blue or cyan gradient with strong blue dominance over red.
        """
        return b >= 100 and (b > r * 1.25) and (b >= g * 0.95)

    @staticmethod
    def is_exp_green_pixel(r: int, g: int, b: int) -> bool:
        """Detects bright green EXP bar fill pixels along the bottom client edge."""
        return g >= 85 and (g > r * 1.35) and (g > b * 1.35) and r < 110 and b < 90

    @staticmethod
    def _is_exp_bar_row_pixel(r: int, g: int, b: int) -> bool:
        is_black = (r < 28 and g < 28 and b < 28)
        is_white = (min(r, g, b) >= 150 and (max(r, g, b) - min(r, g, b)) <= 85)
        return is_black or is_white or PotController.is_exp_green_pixel(r, g, b)

    @staticmethod
    def _locate_exp_bar_rows(img: Image.Image) -> List[int]:
        """Locates horizontal pixel rows belonging to the bottom EXP bar."""
        if img is None or img.width < 100 or img.height < 6:
            return []
        rgb = img if img.mode == "RGB" else img.convert("RGB")
        px = rgb.load()
        w, h = rgb.size
        start_y = max(0, h - 26)
        bar_rows: List[int] = []
        for y in range(start_y, h):
            sampled = 0
            valid = 0
            has_dark_or_green = False
            for x in range(0, w, 2):
                sampled += 1
                r, g, b = px[x, y]
                if PotController._is_exp_bar_row_pixel(r, g, b):
                    valid += 1
                    if (r < 28 and g < 28 and b < 28) or PotController.is_exp_green_pixel(r, g, b):
                        has_dark_or_green = True
            if sampled > 0 and has_dark_or_green and (valid / float(sampled)) >= 0.80:
                bar_rows.append(y)
        return bar_rows

    def calc_exp_bar_percentage(self, img: Image.Image, bar_rows: Optional[List[int]] = None) -> Optional[float]:
        """
        Measures the green EXP fill width across the bottom bar (0.0% to 100.0%).
        Finds the rightmost contiguous green pixel so centered white '%' text near 50% never truncates readings.
        """
        if img is None:
            return None
        rgb = img if img.mode == "RGB" else img.convert("RGB")
        rows = bar_rows if bar_rows is not None else self._locate_exp_bar_rows(rgb)
        if not rows:
            return None

        px = rgb.load()
        w = rgb.width
        green_cols = [x for x in range(w) if any(self.is_exp_green_pixel(*px[x, y]) for y in rows)]
        if not green_cols:
            return 0.0

        green_set = set(green_cols)
        max_x = -1
        for x in reversed(green_cols):
            if (x - 1 in green_set) or (x - 2 in green_set):
                max_x = x
                break
        if max_x < 0:
            return 0.0
        return max(0.0, min(100.0, ((max_x + 1) / float(w)) * 100.0))

    def read_exp_percentage(
        self,
        client_img: Optional[Image.Image] = None,
        ocr_engine=None,
        use_ocr: bool = True
    ) -> Tuple[Optional[float], str]:
        """
        Reads current EXP percentage using bottom green bar fill and optional bottom-center OCR verification.
        Returns (exp_pct, source_tag).
        """
        work_img = client_img
        if work_img is None:
            bounds = getattr(self.wm, "client_rect", None)
            if bounds and hasattr(self.screen, "capture_roi"):
                _, _, cw, ch = bounds
                if cw >= 200 and ch >= 100:
                    strip_h = min(26, ch)
                    work_img = self.screen.capture_roi(0, max(0, ch - strip_h), cw, strip_h)
            if work_img is None:
                work_img = self.screen.capture_client()

        if work_img is None:
            return None, "not_found"

        rgb = work_img if work_img.mode == "RGB" else work_img.convert("RGB")
        bar_rows = self._locate_exp_bar_rows(rgb)
        bar_pct = self.calc_exp_bar_percentage(rgb, bar_rows=bar_rows)
        if bar_pct is None:
            return None, "not_found"

        final_pct = bar_pct
        source = "Bar"

        if use_ocr and ocr_engine is not None and bar_rows:
            w, h = rgb.size
            cx = w // 2
            x1 = max(0, cx - 75)
            x2 = min(w, cx + 75)
            y1 = max(0, min(bar_rows) - 3)
            y2 = min(h, max(bar_rows) + 4)
            if x2 > x1 and y2 > y1:
                ocr_val = ocr_engine.read_exp_percentage(rgb.crop((x1, y1, x2, y2)))
                if ocr_val is not None and abs(ocr_val - bar_pct) <= 8.0:
                    final_pct = ocr_val
                    source = "OCR+Bar"

        with self._lock:
            self.current_exp_pct = final_pct
            self.current_exp_source = source
        return final_pct, source

    def calc_bar_percentage(self, img: Image.Image, box: Dict[str, int], is_filled_fn: Callable[[int, int, int], bool]) -> float:
        """
        Calculates fill percentage (0.0% to 100.0%) of a health or mana bar.
        Samples multiple vertical positions (top 15%, 25%, 35%, 80%) to be completely
        immune to font/text overlay (e.g. '56/56' or '34/34' centered on the bar).
        """
        x = int(box.get("x", 0))
        y = int(box.get("y", 0))
        w = int(box.get("w", 0))
        h = int(box.get("h", 0))

        if w <= 0 or h <= 0 or img is None:
            return 0.0

        img_w, img_h = img.size
        sample_ratios = [0.15, 0.25, 0.35, 0.80]
        sample_ys = [
            sy for sy in dict.fromkeys(y + max(0, min(h - 1, int(h * r))) for r in sample_ratios)
            if 0 <= sy < img_h
        ]
        if not sample_ys:
            return 0.0

        pixels = img.load()
        filled_cols = 0
        consecutive_empty = 0

        for col in range(w):
            cx = x + col
            col_filled = False
            if 0 <= cx < img_w:
                for sy in sample_ys:
                    px = pixels[cx, sy]
                    if is_filled_fn(px[0], px[1], px[2]):
                        col_filled = True
                        break
            if col_filled:
                filled_cols = col + 1
                consecutive_empty = 0
            else:
                consecutive_empty += 1
                # If 5 consecutive columns are empty, the filled portion has ended
                if consecutive_empty >= 5:
                    break

        pct = max(0.0, min(100.0, (filled_cols / float(w)) * 100.0))
        return pct

    def _read_hp_tp_from_cfg(
        self, cfg: Dict[str, Any], client_img: Optional[Image.Image] = None
    ) -> Tuple[Optional[float], Optional[float]]:
        """Reads HP and TP percentages using minimal ROI capture when client_img is omitted."""
        hp_box = cfg.get("hp", {}).get("box", DEFAULT_POT_CONFIG["hp"]["box"])
        tp_box = cfg.get("tp", {}).get("box", DEFAULT_POT_CONFIG["tp"]["box"])

        if client_img is None and hasattr(self.screen, "capture_roi"):
            hx, hy, hw, hh = int(hp_box.get("x", 0)), int(hp_box.get("y", 0)), int(hp_box.get("w", 0)), int(hp_box.get("h", 0))
            tx, ty, tw, th = int(tp_box.get("x", 0)), int(tp_box.get("y", 0)), int(tp_box.get("w", 0)), int(tp_box.get("h", 0))
            rx1 = max(0, min(hx, tx))
            ry1 = max(0, min(hy, ty))
            rx2 = max(hx + hw, tx + tw)
            ry2 = max(hy + hh, ty + th)
            if rx2 > rx1 and ry2 > ry1:
                roi_img = self.screen.capture_roi(rx1, ry1, rx2 - rx1, ry2 - ry1)
                if roi_img is not None:
                    hp_pct = self.calc_bar_percentage(
                        roi_img, {"x": hx - rx1, "y": hy - ry1, "w": hw, "h": hh}, self.is_hp_pixel
                    )
                    tp_pct = self.calc_bar_percentage(
                        roi_img, {"x": tx - rx1, "y": ty - ry1, "w": tw, "h": th}, self.is_tp_pixel
                    )
                    return hp_pct, tp_pct

        if client_img is None:
            client_img = self.screen.capture_client()
        if client_img is None:
            return None, None
        return (
            self.calc_bar_percentage(client_img, hp_box, self.is_hp_pixel),
            self.calc_bar_percentage(client_img, tp_box, self.is_tp_pixel),
        )

    def read_hp_percentage(self, client_img: Optional[Image.Image] = None) -> Optional[float]:
        if client_img is None:
            client_img = self.screen.capture_client()
        cfg = self.get_pot_cfg()
        box = cfg.get("hp", {}).get("box", DEFAULT_POT_CONFIG["hp"]["box"])
        return self.calc_bar_percentage(client_img, box, self.is_hp_pixel)

    def read_tp_percentage(self, client_img: Optional[Image.Image] = None) -> Optional[float]:
        if client_img is None:
            client_img = self.screen.capture_client()
        cfg = self.get_pot_cfg()
        box = cfg.get("tp", {}).get("box", DEFAULT_POT_CONFIG["tp"]["box"])
        return self.calc_bar_percentage(client_img, box, self.is_tp_pixel)

    def get_current_readings(self, client_img: Optional[Image.Image] = None) -> Tuple[Optional[float], Optional[float]]:
        """
        Captures client screen (or minimal HP/TP ROI) and returns (hp_percent, tp_percent).
        Updates runtime trackers for GUI consumption.
        """
        try:
            cfg = self.get_pot_cfg()
            hp, tp = self._read_hp_tp_from_cfg(cfg, client_img=client_img)
            with self._lock:
                self.current_hp_pct = hp
                self.current_tp_pct = tp
                self.last_read_time = time.time()
            return hp, tp
        except Exception as e:
            self.log(f"[Auto Pot] Gagal membaca HP/TP: {e}")
            return None, None

    @staticmethod
    def auto_detect_hud_bars(img: Image.Image) -> Tuple[Optional[Dict[str, int]], Optional[Dict[str, int]]]:
        """
        Attempts to automatically locate the HP and TP bar boxes from a screenshot.
        Constrains search to the player HUD region (top-left 320x130).
        """
        if img is None:
            return None, None

        max_w = min(img.width, 320)
        max_h = min(img.height, 130)

        # 1. Detect red horizontal segment for HP
        best_red_row = None
        best_red_span = (0, 0)
        for y in range(25, max_h - 20):
            red_cols = [
                x for x in range(3, max_w)
                if img.getpixel((x, y))[0] >= 120 and
                img.getpixel((x, y))[0] > img.getpixel((x, y))[1] * 1.3 and
                img.getpixel((x, y))[0] > img.getpixel((x, y))[2] * 1.3
            ]
            if len(red_cols) > 40:
                span_len = red_cols[-1] - red_cols[0] + 1
                if span_len > (best_red_span[1] - best_red_span[0]):
                    best_red_span = (red_cols[0], red_cols[-1])
                    best_red_row = y

        # 2. Detect blue horizontal segment for TP right below HP
        best_blue_row = None
        best_blue_span = (0, 0)
        start_y = (best_red_row + 8) if best_red_row else 40
        for y in range(start_y, min(max_h, start_y + 35)):
            blue_cols = [
                x for x in range(3, max_w)
                if img.getpixel((x, y))[2] >= 100 and
                img.getpixel((x, y))[2] > img.getpixel((x, y))[0] * 1.25 and
                img.getpixel((x, y))[2] >= img.getpixel((x, y))[1] * 0.95
            ]
            if len(blue_cols) > 40:
                span_len = blue_cols[-1] - blue_cols[0] + 1
                if span_len > (best_blue_span[1] - best_blue_span[0]):
                    best_blue_span = (blue_cols[0], blue_cols[-1])
                    best_blue_row = y

        hp_box = None
        if best_red_row and best_red_span[1] > best_red_span[0]:
            hp_w = best_red_span[1] - best_red_span[0] + 1
            hp_box = {"x": best_red_span[0], "y": max(0, best_red_row - 2), "w": hp_w, "h": 14}

        tp_box = None
        if best_blue_row and best_blue_span[1] > best_blue_span[0]:
            tp_w = best_blue_span[1] - best_blue_span[0] + 1
            tp_box = {"x": best_blue_span[0], "y": max(0, best_blue_row - 2), "w": tp_w, "h": 14}

        return hp_box, tp_box

    def reset_counts(self):
        with self._lock:
            self.hp_pot_count = 0
            self.tp_pot_count = 0
            self.protect_skill_count = 0

    def start(self):
        with self._lock:
            if self.is_running:
                return
            self.is_running = True
            self.is_paused = False
            self.last_hp_pot_time = 0.0
            self.last_tp_pot_time = 0.0
            self.last_protect_skill_time = 0.0
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()
            self.log("🧪 [Auto Pot] Pemantau HP, TP & Protect/Heal aktif dan berjalan...")

    def stop(self):
        with self._lock:
            self.is_running = False
            self.is_paused = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self.log("🧪 [Auto Pot] Berhenti.")

    def _loop(self):
        while self.is_running:
            try:
                if self.is_paused:
                    time.sleep(0.15)
                    continue

                cfg = self.get_pot_cfg()
                if not cfg.get("enabled", True):
                    time.sleep(0.5)
                    continue

                interval = float(cfg.get("check_interval_sec", 0.20))
                hp_cfg = cfg.get("hp", {})
                tp_cfg = cfg.get("tp", {})
                prot_cfg = cfg.get("protect", {})

                hp_pct, tp_pct = self._read_hp_tp_from_cfg(cfg)
                if hp_pct is None and tp_pct is None:
                    time.sleep(interval)
                    continue

                now = time.time()

                with self._lock:
                    self.current_hp_pct = hp_pct
                    self.current_tp_pct = tp_pct
                    self.last_read_time = now

                # 1. HP Auto Pot Check
                if hp_cfg.get("enabled", True) and hp_pct is not None:
                    hp_thresh = float(hp_cfg.get("threshold_pct", 50))
                    hp_cooldown = float(hp_cfg.get("cooldown_sec", 1.0))
                    hp_key = str(hp_cfg.get("key", "f9")).strip().lower()

                    # Safety: If HP is 0.0%, character might be dead or window minimized; do not spam
                    if 0.5 <= hp_pct <= hp_thresh:
                        if now - self.last_hp_pot_time >= hp_cooldown:
                            try:
                                self.input.press_key(hp_key)
                                self.last_hp_pot_time = now
                                with self._lock:
                                    self.hp_pot_count += 1
                                self.log(
                                    f"🧪 [Auto Pot] HP di bawah {hp_thresh:.0f}% ({hp_pct:.1f}%). "
                                    f"Menekan Pot HP '{hp_key.upper()}' (Total: {self.hp_pot_count})."
                                )
                            except Exception as e:
                                self.log(f"🧪 [Auto Pot] Error menekan Pot HP '{hp_key}': {e}")

                # 2. Protect / Emergency Heal Skill Trigger (Calibrated to same HP bar)
                if prot_cfg.get("enabled", False) and hp_pct is not None:
                    prot_thresh = float(prot_cfg.get("threshold_pct", 30))
                    prot_cooldown = float(prot_cfg.get("cooldown_sec", 10.0))
                    prot_key = str(prot_cfg.get("key", "1")).strip().lower()

                    if 0.5 <= hp_pct <= prot_thresh:
                        if now - self.last_protect_skill_time >= prot_cooldown:
                            try:
                                self.input.press_key(prot_key)
                                self.last_protect_skill_time = now
                                with self._lock:
                                    self.protect_skill_count += 1
                                self.log(
                                    f"🛡️ [Auto Pot - Protect/Heal] HP kritis di bawah {prot_thresh:.0f}% ({hp_pct:.1f}%). "
                                    f"Trigger Skill Protect/Heal '{prot_key.upper()}' (Total: {self.protect_skill_count})."
                                )
                            except Exception as e:
                                self.log(f"🛡️ [Auto Pot] Error menekan Skill Protect '{prot_key}': {e}")

                # 3. TP/MP Auto Pot Check
                if tp_cfg.get("enabled", True) and tp_pct is not None:
                    tp_thresh = float(tp_cfg.get("threshold_pct", 50))
                    tp_cooldown = float(tp_cfg.get("cooldown_sec", 1.0))
                    tp_key = str(tp_cfg.get("key", "f10")).strip().lower()

                    # Safety: If TP is 0.0%, character might be dead or window minimized; do not spam
                    if 0.5 <= tp_pct <= tp_thresh:
                        if now - self.last_tp_pot_time >= tp_cooldown:
                            try:
                                self.input.press_key(tp_key)
                                self.last_tp_pot_time = now
                                with self._lock:
                                    self.tp_pot_count += 1
                                self.log(
                                    f"🧪 [Auto Pot] TP di bawah {tp_thresh:.0f}% ({tp_pct:.1f}%). "
                                    f"Menekan Pot TP '{tp_key.upper()}' (Total: {self.tp_pot_count})."
                                )
                            except Exception as e:
                                self.log(f"🧪 [Auto Pot] Error menekan Pot TP '{tp_key}': {e}")

            except Exception as e:
                # Log non-fatal error and retry
                time.sleep(0.3)

            if self.on_exp_check_callback is not None:
                try:
                    exp_cfg = self.config.get("exp_guard", {}) or {}
                    if exp_cfg.get("enabled", False):
                        exp_iv = max(0.5, float(exp_cfg.get("check_interval_sec", 2.0)))
                        now_exp = time.time()
                        if now_exp - self._last_exp_check_time >= exp_iv:
                            self._last_exp_check_time = now_exp
                            self.on_exp_check_callback()
                except Exception:
                    pass

            time.sleep(interval)
