"""
Screen capture module.
Supports high-performance capture with mss, PIL.ImageGrab, and offline mock screenshots.
"""

import sys
import time
import threading
from pathlib import Path
from typing import Optional, Tuple
from PIL import Image

try:
    import mss
    HAS_MSS = True
except ImportError:
    HAS_MSS = False


class ScreenCapture:
    def __init__(self, window_manager, config):
        self.wm = window_manager
        self.config = config
        self._local = threading.local()
        self._mock_image: Optional[Image.Image] = None
        self._capture_lock = threading.RLock()
        self._last_bounds_update: float = 0.0
        self._last_client_img: Optional[Image.Image] = None
        self._last_client_time: float = 0.0
        self._last_client_rect: Optional[tuple] = None

    @property
    def sct(self):
        """Thread-local MSS instance (mss is not thread-safe)."""
        if not HAS_MSS:
            return None
        if not hasattr(self._local, "sct") or self._local.sct is None:
            self._local.sct = mss.mss()
        return self._local.sct

    def set_mock_image(self, image_or_path) -> None:
        """Sets a static image for testing and calibration without the game running."""
        if isinstance(image_or_path, (str, Path)):
            self._mock_image = Image.open(image_or_path).convert("RGB")
        elif isinstance(image_or_path, Image.Image):
            self._mock_image = image_or_path.convert("RGB")
        else:
            self._mock_image = None

    def clear_mock_image(self) -> None:
        self._mock_image = None

    def capture_client(self, max_age_sec: float = 0.04, force_refresh: bool = False) -> Image.Image:
        """
        Captures the game client area (1024x768).
        Returns a PIL Image. Thread-safe across multiple concurrent worker threads.
        Uses a short micro-cache (default 40ms) so multiple workers reading the same
        tick don't capture duplicate full frames, unless force_refresh=True or max_age_sec <= 0.
        """
        if self._mock_image is not None:
            return self._mock_image

        with self._capture_lock:
            now = time.time()
            if not self.wm.hwnd and sys.platform == "win32":
                self.wm.find_window()

            # Throttle window bounds check to avoid excessive OS Win32 queries
            if now - self._last_bounds_update >= 0.2 or force_refresh:
                self.wm.update_bounds()
                self._last_bounds_update = now

            rect = self.wm.client_rect
            if not rect:
                # Fallback to primary screen
                img = self._capture_region(0, 0, 1024, 768)
                self._last_client_img = None
                self._last_client_time = 0.0
                self._last_client_rect = None
                return img

            if (
                not force_refresh
                and max_age_sec > 0
                and self._last_client_img is not None
                and self._last_client_rect == rect
                and (now - self._last_client_time) <= max_age_sec
            ):
                return self._last_client_img

            left, top, width, height = rect
            img = self._capture_region(left, top, width, height)
            self._last_client_img = img
            self._last_client_time = time.time()
            self._last_client_rect = rect
            return img

    def capture_roi(self, rel_x: int, rel_y: int, width: int, height: int, max_age_sec: float = 0.04) -> Optional[Image.Image]:
        """
        Captures a sub-rectangle relative to the game client area.
        Falls back to cropping a fresh/cached full frame if mock image is active
        or a recent client capture already covers it.
        """
        if width <= 0 or height <= 0:
            return None

        if self._mock_image is not None:
            return self._mock_image.crop((rel_x, rel_y, rel_x + width, rel_y + height))

        with self._capture_lock:
            now = time.time()
            if not self.wm.hwnd and sys.platform == "win32":
                self.wm.find_window()

            if now - self._last_bounds_update >= 0.2:
                self.wm.update_bounds()
                self._last_bounds_update = now

            rect = self.wm.client_rect
            if not rect:
                return self._capture_region(max(0, rel_x), max(0, rel_y), width, height)

            if (
                max_age_sec > 0
                and self._last_client_img is not None
                and self._last_client_rect == rect
                and (now - self._last_client_time) <= max_age_sec
            ):
                return self._last_client_img.crop((rel_x, rel_y, rel_x + width, rel_y + height))

            left, top, c_w, c_h = rect
            x1 = max(0, rel_x)
            y1 = max(0, rel_y)
            x2 = min(c_w, rel_x + width)
            y2 = min(c_h, rel_y + height)
            if x2 <= x1 or y2 <= y1:
                return None
            return self._capture_region(left + x1, top + y1, x2 - x1, y2 - y1)

    def _capture_region(self, left: int, top: int, width: int, height: int) -> Image.Image:
        """Captures a specific screen region using thread-local MSS."""
        sct_instance = self.sct
        if sct_instance is not None:
            monitor = {"top": top, "left": left, "width": width, "height": height}
            sct_img = sct_instance.grab(monitor)
            # Convert mss BGRA image to PIL RGB Image
            img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
            return img
        else:
            from PIL import ImageGrab
            bbox = (left, top, left + width, top + height)
            return ImageGrab.grab(bbox=bbox)

    def crop_region(self, full_img: Image.Image, rel_rect: Tuple[int, int, int, int]) -> Image.Image:
        """
        Crops a region from the 1024x768 client image.
        rel_rect = (x, y, width, height)
        """
        x, y, w, h = rel_rect
        return full_img.crop((x, y, x + w, y + h))
