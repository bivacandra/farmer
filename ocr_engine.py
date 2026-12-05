"""
OCR Engine module for Tantra tooltip reading.
Reads item names and 'Quantity XX' from tooltips using Tesseract OCR or EasyOCR.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional, Tuple
from PIL import Image, ImageOps

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

try:
    import pytesseract
    HAS_PYTESSERACT = True
except ImportError:
    HAS_PYTESSERACT = False

try:
    import easyocr
    HAS_EASYOCR = True
except ImportError:
    HAS_EASYOCR = False


class OCREngine:
    def __init__(self, config):
        self.config = config
        self._easyocr_reader = None
        self.has_tesseract_bin: bool = False
        self.last_ocr_engine: str = "None"
        self.last_ocr_text: str = ""
        self._init_ocr()

    def _init_ocr(self) -> None:
        """Configures Tesseract binary path on Windows if needed and checks availability."""
        self.has_tesseract_bin = False
        if not HAS_PYTESSERACT:
            return
        if sys.platform == "win32":
            common_paths = [
                r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
                os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
            ]
            for p in common_paths:
                if os.path.exists(p):
                    pytesseract.pytesseract.tesseract_cmd = p
                    self.has_tesseract_bin = True
                    return
        cmd = getattr(pytesseract.pytesseract, "tesseract_cmd", "tesseract")
        if os.path.exists(cmd) or shutil.which(str(cmd)) is not None:
            self.has_tesseract_bin = True

    @staticmethod
    def _mask_neutral_white(rgb: Image.Image, min_lo: int, max_chroma: int) -> Image.Image:
        """Isolates neutral bright white pixels as black glyphs on a white background."""
        if HAS_NUMPY:
            arr = np.asarray(rgb, dtype=np.int16)
            lo = arr.min(axis=2)
            hi = arr.max(axis=2)
            is_white = (lo >= min_lo) & ((hi - lo) <= max_chroma)
            return Image.fromarray(np.where(is_white, np.uint8(0), np.uint8(255)), mode="L")
        w, h = rgb.size
        mask = Image.new("L", (w, h), 255)
        spx, dpx = rgb.load(), mask.load()
        for y in range(h):
            for x in range(w):
                r, g, b = spx[x, y]
                lo, hi = min(r, g, b), max(r, g, b)
                if lo >= min_lo and (hi - lo) <= max_chroma:
                    dpx[x, y] = 0
        return mask

    @staticmethod
    def _adaptive_scale(w: int, h: int, target_scale: int, max_dim: int = 1150) -> int:
        """Caps upscale factor on large user-calibrated crops so OCR stays fast."""
        scale = max(1, int(target_scale))
        longest = max(1, w, h)
        while scale > 1 and (longest * scale) > max_dim:
            scale -= 1
        return scale

    def _preprocess_neutral_white(
        self, img: Image.Image, scale: int = 3, pad: int = 16, min_lo: int = 145, max_chroma: int = 80
    ) -> Image.Image:
        """Isolates neutral white/silver text onto a padded solid white background for OCR."""
        rgb = img.convert("RGB")
        w, h = rgb.size
        eff_scale = self._adaptive_scale(w, h, scale)
        mask = self._mask_neutral_white(rgb, min_lo=min_lo, max_chroma=max_chroma)
        up = mask.resize((max(1, w * eff_scale), max(1, h * eff_scale)), Image.Resampling.BICUBIC)
        if pad > 0:
            up = ImageOps.expand(up, border=pad, fill=255)
        return up

    def _preprocess_smooth_white(self, img: Image.Image, scale: int = 4, pad: int = 20) -> Image.Image:
        """
        Smoothly stretches neutral white/silver text brightness without hard binary chopping,
        preserving thin antialiased strokes like '/', '0', and small bitmap letters before upscaling.
        """
        rgb = img.convert("RGB")
        w, h = rgb.size
        eff_scale = self._adaptive_scale(w, h, scale)
        if HAS_NUMPY:
            arr = np.asarray(rgb, dtype=np.int16)
            lo = arr.min(axis=2)
            hi = arr.max(axis=2)
            chroma = hi - lo
            eff = lo - np.maximum(0, chroma - 35) * 2
            norm = np.clip((eff - 45) / 90.0, 0.0, 1.0)
            out = Image.fromarray(np.rint((1.0 - norm) * 255.0).astype(np.uint8), mode="L")
        else:
            out = Image.new("L", (w, h), 255)
            spx, dpx = rgb.load(), out.load()
            for y in range(h):
                for x in range(w):
                    r, g, b = spx[x, y]
                    lo, hi = min(r, g, b), max(r, g, b)
                    chroma = hi - lo
                    eff = lo - max(0, chroma - 35) * 2
                    if eff <= 45:
                        dpx[x, y] = 255
                    elif eff >= 135:
                        dpx[x, y] = 0
                    else:
                        norm = (eff - 45) / 90.0
                        dpx[x, y] = int(round((1.0 - norm) * 255))
        up = out.resize((max(1, w * eff_scale), max(1, h * eff_scale)), Image.Resampling.LANCZOS)
        if pad > 0:
            up = ImageOps.expand(up, border=pad, fill=255)
        return up

    def _read_batch_with_windows_ocr(self, imgs: list) -> list:
        """Runs Windows 10/11 built-in WinRT OCR over 1..N images in one PowerShell process."""
        if sys.platform != "win32" or not imgs:
            return []
        tmp_paths = []
        marker = "__TF_OCR_ITEM__"
        try:
            for im in imgs:
                if im is None:
                    continue
                with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
                    p = tf.name
                im.save(p)
                tmp_paths.append(p)
            if not tmp_paths:
                return []

            ps_script = (
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
                "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
                "$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]; "
                "$null = [Windows.Storage.FileAccessMode, Windows.Storage, ContentType=WindowsRuntime]; "
                "$null = [Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime]; "
                "$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]; "
                "$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime]; "
                "$null = [Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime]; "
                "$null = [Windows.Media.Ocr.OcrResult, Windows.Media.Ocr, ContentType=WindowsRuntime]; "
                "$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { "
                "$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and "
                "$_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]; "
                "function Await($WinRtTask, $ResultType) { "
                "$asTask = $asTaskGeneric.MakeGenericMethod($ResultType); "
                "$netTask = $asTask.Invoke($null, @($WinRtTask)); "
                "$netTask.Wait(-1) | Out-Null; $netTask.Result }; "
                "$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages(); "
                "if ($null -eq $engine) { "
                "$langs = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages; "
                "if ($langs.Count -gt 0) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($langs[0]) } }; "
                "if ($null -eq $engine) { [Console]::Error.WriteLine('NO_OCR_LANG'); exit 2 }; "
                "$paths = $env:OCR_IMG_PATHS -split '\\|'; "
                "foreach ($p in $paths) { "
                "if (-not $p) { continue }; "
                "Write-Output '" + marker + "'; "
                "$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($p)) ([Windows.Storage.StorageFile]); "
                "$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream]); "
                "$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder]); "
                "$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap]); "
                "$res = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult]); "
                "$res.Lines | ForEach-Object { Write-Output $_.Text }; "
                "$stream.Dispose() }"
            )
            env = dict(os.environ)
            env["OCR_IMG_PATHS"] = "|".join(tmp_paths)
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            proc = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15.0,
                creationflags=flags
            )
            if proc.returncode == 0 and marker in proc.stdout:
                chunks = proc.stdout.split(marker)
                results = [c.strip() for c in chunks[1:]]
                non_empty = [c for c in results if c]
                if non_empty:
                    self.last_ocr_engine = "WindowsOCR"
                elif self.last_ocr_engine == "None":
                    self.last_ocr_engine = "WindowsOCR_Empty"
                return results

            err_txt = (proc.stderr or "").strip()
            if "NO_OCR_LANG" in err_txt:
                self.last_ocr_engine = "WindowsOCR_NoLang"
                self.last_ocr_text = "Tidak ada Language Pack OCR Windows terpasang"
            elif err_txt:
                self.last_ocr_engine = "WindowsOCR_Err"
                self.last_ocr_text = err_txt[:120]
        except subprocess.TimeoutExpired:
            self.last_ocr_engine = "WindowsOCR_Timeout"
            self.last_ocr_text = "PowerShell WinRT OCR timeout (>15s)"
        except Exception as e:
            self.last_ocr_engine = "WindowsOCR_Err"
            self.last_ocr_text = str(e)[:120]
        finally:
            for p in tmp_paths:
                if p and os.path.exists(p):
                    try:
                        os.unlink(p)
                    except Exception:
                        pass
        return []

    def _read_with_windows_ocr(self, img: Image.Image) -> str:
        """Uses Windows 10/11 built-in WinRT Windows.Media.Ocr engine (zero external install)."""
        res = self._read_batch_with_windows_ocr([img])
        return res[0] if res else ""

    def _preprocess_tooltip(self, img: Image.Image) -> Image.Image:
        """
        Preprocesses game tooltip image:
        - Grayscale conversion
        - 2x upscale with bicubic interpolation
        - Thresholding white text on dark background
        - Invert to crisp black text on white background
        """
        w, h = img.size
        # 2x upscale for clearer OCR on small bitmap fonts
        upscaled = img.resize((w * 2, h * 2), Image.Resampling.BICUBIC)
        gray = upscaled.convert("L")

        # White text in Tantra tooltips has brightness >= 135 (antialiased font edges)
        threshold = 135
        table = [0 if i < threshold else 255 for i in range(256)]
        bw = gray.point(table, "1")

        # Invert to black text on white background
        inverted = ImageOps.invert(bw.convert("L"))
        return inverted

    def read_tooltip_text(self, tooltip_img: Image.Image, _preserve_diag: bool = False) -> str:
        """Performs OCR on a tooltip crop via Tesseract, EasyOCR, or Windows built-in WinRT OCR."""
        if not _preserve_diag:
            self.last_ocr_engine = "None"
            self.last_ocr_text = ""

        prep_img = self._preprocess_tooltip(tooltip_img)

        # 1. Try pytesseract with multi-PSM fallback (only if binary actually exists)
        if self.has_tesseract_bin and HAS_PYTESSERACT:
            best_text = ""
            for psm in [6, 11]:
                try:
                    text = pytesseract.image_to_string(prep_img, config=f"--psm {psm}")
                    if text.strip():
                        self.last_ocr_engine = "Tesseract"
                        self.last_ocr_text = text.strip()
                        if re.search(r"(?:[Qq0O]uant|Qty|[Dd]urab)", text, re.IGNORECASE):
                            return self.last_ocr_text
                        if not best_text:
                            best_text = self.last_ocr_text
                except Exception:
                    pass

            if best_text:
                return best_text

        # 2. Try EasyOCR fallback
        if HAS_EASYOCR:
            try:
                if self._easyocr_reader is None:
                    self._easyocr_reader = easyocr.Reader(["en"], gpu=False)
                import numpy as np
                results = self._easyocr_reader.readtext(np.array(prep_img))
                lines = [res[1] for res in results]
                if lines:
                    self.last_ocr_engine = "EasyOCR"
                    self.last_ocr_text = "\n".join(lines)
                    return self.last_ocr_text
            except Exception:
                pass

        # 3. Try built-in Windows 10/11 OCR (zero external setup required)
        if sys.platform == "win32":
            silver_up = self._preprocess_neutral_white(tooltip_img, scale=3, min_lo=82, max_chroma=48)
            white_up = self._preprocess_neutral_white(tooltip_img, scale=3)
            for win_txt in self._read_batch_with_windows_ocr([silver_up, white_up, ImageOps.expand(prep_img, border=16, fill=255)]):
                if win_txt:
                    self.last_ocr_text = win_txt
                    return win_txt

        return ""

    def parse_quantity(self, text: str) -> Optional[int]:
        """
        Extracts quantity integer from text like:
        'Quantity 100', 'Quantity: 100', 'Qty 100', 'Ouantity 100', 'Quantity IOO'.
        """
        # Primary match: handles Quantity, Quantlty, Ouantity, Qty followed by numbers/letter digits
        match = re.search(r'(?:[Qq0O]uant[a-z1lI]{1,5}|Qty)[^\d\n\w]*\s*([0-9OlI]+)', text, re.IGNORECASE)
        if match:
            raw_num = match.group(1).upper().replace('O', '0').replace('I', '1').replace('L', '1')
            try:
                return int(raw_num)
            except ValueError:
                pass

        # Secondary match: handles line breaks or extra spaces between Quantity and number
        match_nl = re.search(r'(?:[Qq0O]uant[a-z1lI]{1,5}|Qty)[\s\S]{1,20}?([0-9OlI]{1,3})', text, re.IGNORECASE)
        if match_nl:
            raw_num = match_nl.group(1).upper().replace('O', '0').replace('I', '1').replace('L', '1')
            try:
                return int(raw_num)
            except ValueError:
                pass

        return None

    def parse_item_name(self, text: str) -> Optional[str]:
        """
        Extracts the first non-empty line as the item name.
        """
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if lines:
            return lines[0]
        return None

    def read_slot_info(self, tooltip_img: Image.Image) -> Tuple[Optional[str], Optional[int]]:
        """
        Reads tooltip and returns (item_name, quantity).
        """
        raw_text = self.read_tooltip_text(tooltip_img)
        item_name = self.parse_item_name(raw_text)
        quantity = self.parse_quantity(raw_text)
        return item_name, quantity

    def read_exp_percentage(self, exp_center_img: Image.Image) -> Optional[float]:
        """
        Reads EXP percentage text (e.g. '1.66%' or '89.45%') from the bottom-center crop.
        Filters neutral bright white text against black bar background, upscales 3x, and parses '%'.
        """
        if exp_center_img is None or (not HAS_PYTESSERACT and not HAS_EASYOCR):
            return None

        try:
            rgb = exp_center_img.convert("RGB")
            w, h = rgb.size
            if w <= 0 or h <= 0:
                return None

            # Isolate crisp white EXP digits on pure black bar (black glyphs on white bg)
            mask = self._mask_neutral_white(rgb, min_lo=150, max_chroma=85)

            upscaled = mask.resize((w * 3, h * 3), Image.Resampling.BICUBIC)
            candidates = []

            if HAS_PYTESSERACT:
                for psm in (7, 6):
                    try:
                        txt = pytesseract.image_to_string(
                            upscaled,
                            config=f"--psm {psm} -c tessedit_char_whitelist=0123456789.%"
                        )
                        if txt.strip():
                            candidates.append(txt.strip())
                    except Exception:
                        pass

            if not candidates and HAS_EASYOCR:
                try:
                    if self._easyocr_reader is None:
                        self._easyocr_reader = easyocr.Reader(["en"], gpu=False)
                    import numpy as np
                    results = self._easyocr_reader.readtext(np.array(upscaled), allowlist="0123456789.%")
                    if results:
                        candidates.append(" ".join(res[1] for res in results))
                except Exception:
                    pass

            for raw in candidates:
                m = re.search(r'(\d{1,3}(?:\.\d{1,2})?)\s*%', raw) or re.search(r'(\d{1,3}\.\d{1,2})', raw)
                if m:
                    val = float(m.group(1))
                    if 0.0 <= val <= 100.0:
                        return val
        except Exception:
            pass

        return None

    @staticmethod
    def _clean_ocr_int(raw: str) -> Optional[int]:
        cleaned = raw.strip().upper().replace("O", "0").replace("I", "1").replace("L", "1")
        try:
            return int(cleaned)
        except ValueError:
            return None

    def parse_durability(self, text: str) -> Optional[Tuple[int, int]]:
        """
        Extracts (current, max) durability from weapon tooltip text, e.g.:
        'Durability: 0 / 40', 'Durability: 18/55', 'Durability 12 / 20'.
        """
        if not text:
            return None

        primary = re.search(
            r'(?:[Dd]urab[a-z1lI]{0,6}|Keawetan)[^\d\n]{0,6}([0-9OlI]{1,3})\s*/\s*([0-9OlI]{1,3})',
            text,
            re.IGNORECASE
        )
        if primary:
            cur_v = self._clean_ocr_int(primary.group(1))
            max_v = self._clean_ocr_int(primary.group(2))
            if cur_v is not None and max_v is not None and max_v > 0 and 0 <= cur_v <= max_v:
                return cur_v, max_v

        for m in re.finditer(r'([0-9OlI]{1,3})\s*/\s*([0-9OlI]{1,3})', text):
            cur_v = self._clean_ocr_int(m.group(1))
            max_v = self._clean_ocr_int(m.group(2))
            if cur_v is not None and max_v is not None and 5 <= max_v <= 250 and 0 <= cur_v <= max_v:
                return cur_v, max_v

        return None

    def read_durability(self, tooltip_img: Image.Image) -> Optional[Tuple[int, int]]:
        """Reads weapon tooltip image via OCR (Tesseract / EasyOCR / Windows OCR) and returns (cur, max)."""
        if tooltip_img is None:
            return None

        self.last_ocr_engine = "None"
        self.last_ocr_text = ""

        # If user selected the whole inventory box (#51), also prepare a middle band free of top gear & bottom grid noise
        candidates = [
            self._preprocess_neutral_white(tooltip_img, scale=3, min_lo=82, max_chroma=48),
            self._preprocess_smooth_white(tooltip_img, scale=4),
        ]
        if tooltip_img.height > 260:
            y_top = int(tooltip_img.height * 0.18)
            y_bot = int(tooltip_img.height * 0.78)
            if y_bot > y_top + 40:
                mid_band = tooltip_img.crop((0, y_top, tooltip_img.width, y_bot))
                candidates.insert(0, self._preprocess_neutral_white(mid_band, scale=3, min_lo=82, max_chroma=48))

        if self.has_tesseract_bin and HAS_PYTESSERACT:
            for cand_img in candidates:
                for psm in (6, 11):
                    try:
                        txt = pytesseract.image_to_string(cand_img, config=f"--psm {psm}")
                        if txt.strip():
                            self.last_ocr_engine = "Tesseract"
                            self.last_ocr_text = txt.strip()
                        parsed = self.parse_durability(txt)
                        if parsed is not None:
                            return parsed
                    except Exception:
                        pass

        if sys.platform == "win32":
            for win_txt in self._read_batch_with_windows_ocr(candidates):
                if win_txt:
                    self.last_ocr_text = win_txt
                    parsed = self.parse_durability(win_txt)
                    if parsed is not None:
                        return parsed

        # General tooltip fallback (preserves real engine/text diagnostics on failure)
        raw_text = self.read_tooltip_text(tooltip_img, _preserve_diag=True)
        parsed = self.parse_durability(raw_text)
        if parsed is not None:
            return parsed

        return None
