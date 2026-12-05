"""
Farmer Bot core automation module for Tantra Online.
Supports customizable bounding box areas for:
- Inventory (48 slots default, 6 cols x 8 rows)
- Storage (128 slots default, 16 cols x 8 rows)
- Merchant (drop target area)
Strictly enforces dropping ONLY on empty slots (never stacks).
"""

import threading
import time
from typing import Callable, Dict, List, Optional, Set, Tuple
from PIL import Image

from skill_controller import SkillController
from pot_controller import PotController


class FarmerBot:
    def __init__(self, window_manager, screen_capture, input_controller, template_matcher, ocr_engine, config):
        self.wm = window_manager
        self.screen = screen_capture
        self.input = input_controller
        self.matcher = template_matcher
        self.ocr = ocr_engine
        self.config = config
        self.skills = SkillController(self.input, self.screen, self.wm, self.config, template_matcher=self.matcher, logger=self.log)
        self.pots = PotController(self.input, self.screen, self.wm, self.config, logger=self.log)

        self.is_running = False
        self.is_paused = False
        self.session_start_time: float = 0.0
        self.session_items_transferred: int = 0
        self.session_items_sold: int = 0
        self.log_callback: Optional[Callable[[str], None]] = None
        self.on_death_callback: Optional[Callable[[], None]] = None
        self.on_exp_limit_callback: Optional[Callable[[float, float, str], None]] = None
        self._exp_lock = threading.Lock()
        self._exp_hit_count: int = 0
        self._exp_triggered: bool = False
        self._last_exp_guard_time: float = 0.0
        self.pots.on_exp_check_callback = self.check_exp_guard

        self._inv_action_lock = threading.Lock()
        self._last_tools_check_time: float = 0.0
        self._last_durability_check_time: float = 0.0
        self._last_arrow_check_time: float = 0.0
        self.last_durability_reading: Optional[Tuple[int, int]] = None
        self.last_inventory_empty: Optional[int] = None
        self.last_inventory_total: Optional[int] = None
        self.repair_count: int = 0
        self.arrow_expand_count: int = 0

    def reset_exp_guard(self) -> None:
        with self._exp_lock:
            self._exp_hit_count = 0
            self._exp_triggered = False
            self._last_exp_guard_time = 0.0

    def reset_combat_tool_timers(self) -> None:
        self._last_tools_check_time = 0.0
        self._last_durability_check_time = 0.0
        self._last_arrow_check_time = 0.0

    def check_exp_guard(self, client_img=None, force_enable: bool = False) -> bool:
        """
        Checks current EXP% against exp_guard.max_exp_pct (with 2-hit anti-glitch confirmation).
        Stops macro (and optionally closes game window) if limit is reached. Returns True when triggered.
        """
        with self._exp_lock:
            if self._exp_triggered:
                return True
            exp_cfg = self.config.get("exp_guard", {}) or {}
            if not force_enable and not exp_cfg.get("enabled", False):
                return False

            now = time.time()
            interval = max(0.5, float(exp_cfg.get("check_interval_sec", 2.0)))
            if now - self._last_exp_guard_time < interval:
                return False
            self._last_exp_guard_time = now

            exp_pct, source = self.pots.read_exp_percentage(
                client_img=client_img,
                ocr_engine=self.ocr,
                use_ocr=bool(exp_cfg.get("use_ocr_fallback", True))
            )
            if exp_pct is None:
                return False

            max_exp = float(exp_cfg.get("max_exp_pct", 90.0))
            if exp_pct >= max_exp:
                self._exp_hit_count += 1
                self.log(
                    f"⚠️ [EXP GUARD] Terdeteksi EXP {exp_pct:.2f}% >= batas {max_exp:.1f}% "
                    f"[{source}] (Konfirmasi {self._exp_hit_count}/2)"
                )
                if self._exp_hit_count < 2:
                    return False

                self._exp_triggered = True
                action = str(exp_cfg.get("action", "stop_and_close"))
                self.log(
                    f"🛑 [EXP GUARD TRIGGERED] EXP {exp_pct:.2f}% mencapai batas {max_exp:.1f}%! "
                    f"Aksi: {'Stop Makro & Tutup Game' if action == 'stop_and_close' else 'Stop Makro Saja'}."
                )
                self.is_running = False
                self.skills.stop()
                self.pots.stop()
                if self.on_exp_limit_callback:
                    self.on_exp_limit_callback(exp_pct, max_exp, action)
                elif action == "stop_and_close":
                    self.wm.close_window()
                return True
            else:
                self._exp_hit_count = 0
                return False

    def log(self, message: str) -> None:
        formatted = f"[FarmerBot] {message}"
        print(formatted)
        if self.log_callback:
            self.log_callback(formatted)

    def reset_session_stats(self) -> None:
        self.session_start_time = time.time()
        self.session_items_transferred = 0
        self.session_items_sold = 0

    def set_paused(self, paused: bool) -> bool:
        """Pauses or resumes FarmerBot along with SkillController and PotController."""
        if not self.is_running:
            self.is_paused = False
            return False
        self.is_paused = bool(paused)
        self.skills.is_paused = self.is_paused
        self.pots.is_paused = self.is_paused
        self.log("⏸️ Makro dijeda sementara (Pause)." if self.is_paused else "▶️ Makro dilanjutkan (Resume).")
        return self.is_paused

    def toggle_pause(self) -> bool:
        return self.set_paused(not self.is_paused)

    def _wait_if_paused(self) -> bool:
        """Blocks while paused; returns False if stopped during pause."""
        while self.is_paused and self.is_running:
            time.sleep(0.15)
        return self.is_running

    def stop(self) -> None:
        """Stops the current running macro execution."""
        self.is_running = False
        self.is_paused = False
        self.input.abort()
        self.skills.stop()
        self.pots.stop()
        self.log("Macro stopped by user.")

    # =========================================================================
    # Coordinate & Crop Helpers (Dynamic Bounding Boxes)
    # =========================================================================
    def get_inventory_slot_coords(self, col: int, row: int) -> Tuple[int, int]:
        """Returns (cx, cy) relative center for an inventory slot."""
        inv = self.config.get("inventory")
        x1 = inv.get("x1", 537)
        y1 = inv.get("y1", 280)
        x2 = inv.get("x2", 758)
        y2 = inv.get("y2", 430)
        cols = inv.get("cols", 6)
        rows = inv.get("rows", 4)

        cell_w = (x2 - x1) / max(1, cols)
        cell_h = (y2 - y1) / max(1, rows)

        cx = int(round(x1 + (col * cell_w) + (cell_w / 2)))
        cy = int(round(y1 + (row * cell_h) + (cell_h / 2)))
        return cx, cy

    def get_inventory_slot_crop(self, client_img: Image.Image, col: int, row: int) -> Image.Image:
        """Crops a specific inventory slot."""
        inv = self.config.get("inventory")
        x1 = inv.get("x1", 537)
        y1 = inv.get("y1", 280)
        x2 = inv.get("x2", 758)
        y2 = inv.get("y2", 430)
        cols = inv.get("cols", 6)
        rows = inv.get("rows", 4)

        cell_w = (x2 - x1) / max(1, cols)
        cell_h = (y2 - y1) / max(1, rows)

        sl = max(0, int(round(x1 + (col * cell_w))))
        st = max(0, int(round(y1 + (row * cell_h))))
        sr = min(client_img.width, int(round(x1 + ((col + 1) * cell_w))))
        sb = min(client_img.height, int(round(y1 + ((row + 1) * cell_h))))
        return client_img.crop((sl, st, sr, sb))

    def get_storage_slot_coords(self, col: int, row: int) -> Tuple[int, int]:
        """Returns (cx, cy) relative center for a storage slot."""
        store = self.config.get("storage")
        x1 = store.get("x1", 55)
        y1 = store.get("y1", 233)
        x2 = store.get("x2", 467)
        y2 = store.get("y2", 691)
        cols = store.get("cols", 10)
        rows = store.get("rows", 12)

        cell_w = (x2 - x1) / max(1, cols)
        cell_h = (y2 - y1) / max(1, rows)

        cx = int(x1 + (col * cell_w) + (cell_w / 2))
        cy = int(y1 + (row * cell_h) + (cell_h / 2))
        return cx, cy

    def get_storage_slot_crop(self, client_img: Image.Image, col: int, row: int) -> Image.Image:
        """Crops a specific storage slot."""
        store = self.config.get("storage")
        x1 = store.get("x1", 55)
        y1 = store.get("y1", 233)
        x2 = store.get("x2", 467)
        y2 = store.get("y2", 691)
        cols = store.get("cols", 10)
        rows = store.get("rows", 12)

        cell_w = (x2 - x1) / max(1, cols)
        cell_h = (y2 - y1) / max(1, rows)

        sl = max(0, int(x1 + (col * cell_w)))
        st = max(0, int(y1 + (row * cell_h)))
        sr = min(client_img.width, int(sl + cell_w))
        sb = min(client_img.height, int(st + cell_h))
        return client_img.crop((sl, st, sr, sb))

    def get_merchant_drop_coords(self) -> Tuple[int, int]:
        """Returns center coordinates of the merchant drop area."""
        merch = self.config.get("merchant")
        if "x1" in merch and "x2" in merch:
            cx = int((merch["x1"] + merch["x2"]) / 2)
            cy = int((merch["y1"] + merch["y2"]) / 2)
            return cx, cy
        return merch.get("drop_target_x", 505), merch.get("drop_target_y", 450)

    # =========================================================================
    # Empty Slot Scanners (Strict No-Stacking)
    # =========================================================================
    def find_empty_inventory_slot(self, client_img: Image.Image) -> Optional[Tuple[int, int]]:
        """
        Scans all 48 inventory slots to find the first strictly empty slot.
        Returns (col, row) or None if inventory is full.
        """
        inv = self.config.get("inventory")
        cols = inv.get("cols", 6)
        rows = inv.get("rows", 4)

        for r in range(rows):
            for c in range(cols):
                slot_crop = self.get_inventory_slot_crop(client_img, c, r)
                if self.matcher.is_slot_empty(slot_crop):
                    return c, r
        return None

    def find_empty_storage_slot(self, client_img: Image.Image, start_idx: int = 0) -> Optional[Tuple[int, int]]:
        """
        Scans storage slots starting at start_idx to find the first strictly empty slot.
        Returns (col, row) or None if storage is full.
        """
        store = self.config.get("storage")
        cols = store.get("cols", 10)
        rows = store.get("rows", 12)
        total = cols * rows
        start = max(0, min(start_idx, total))

        for idx in range(start, total):
            r, c = divmod(idx, cols)
            slot_crop = self.get_storage_slot_crop(client_img, c, r)
            if self.matcher.is_slot_empty(slot_crop):
                return c, r
        return None

    def update_inventory_slot_stats(self, client_img: Image.Image) -> Tuple[int, int]:
        """Counts empty inventory slots from client_img and stores (empty, total)."""
        inv = self.config.get("inventory", {}) or {}
        cols = int(inv.get("cols", 6))
        rows = int(inv.get("rows", 4))
        total = cols * rows
        empty_count = 0
        for r in range(rows):
            for c in range(cols):
                crop = self.get_inventory_slot_crop(client_img, c, r)
                if self.matcher.is_slot_empty(crop):
                    empty_count += 1
        self.last_inventory_empty = empty_count
        self.last_inventory_total = total
        return empty_count, total

    def scan_inventory_status(self, client_img: Image.Image) -> List[Dict]:
        """Scans and returns the status of every inventory slot."""
        inv = self.config.get("inventory")
        cols = inv.get("cols", 6)
        rows = inv.get("rows", 4)
        results = []
        empty_count = 0

        for r in range(rows):
            for c in range(cols):
                idx = (r * cols) + c + 1
                crop = self.get_inventory_slot_crop(client_img, c, r)
                is_empty = self.matcher.is_slot_empty(crop)
                if is_empty:
                    empty_count += 1
                results.append({
                    "col": c,
                    "row": r,
                    "index": idx,
                    "is_empty": is_empty,
                    "crop": crop
                })
        self.last_inventory_empty = empty_count
        self.last_inventory_total = cols * rows
        return results

    def scan_storage_status(self, client_img: Image.Image) -> List[Dict]:
        """Scans and returns the status of every storage slot."""
        store = self.config.get("storage")
        cols = store.get("cols", 10)
        rows = store.get("rows", 12)
        results = []

        for r in range(rows):
            for c in range(cols):
                idx = (r * cols) + c + 1
                crop = self.get_storage_slot_crop(client_img, c, r)
                is_empty = self.matcher.is_slot_empty(crop)
                results.append({
                    "col": c,
                    "row": r,
                    "index": idx,
                    "is_empty": is_empty,
                    "crop": crop
                })
        return results

    def capture_tooltip_for_slot(self, slot_x: int, slot_y: int) -> Image.Image:
        """Hover over slot and capture the appearing tooltip."""
        self.input.hover(slot_x, slot_y)
        client_img = self.screen.capture_client()

        x_min = max(0, slot_x - 300)
        y_min = max(0, slot_y - 250)
        x_max = min(client_img.width, slot_x + 300)
        y_max = min(client_img.height, slot_y + 250)
        return client_img.crop((x_min, y_min, x_max, y_max))

    # =========================================================================
    # HELPER: Tutup Objek / Popup yang Menutupi Storage (Notice, Quiz, Raffle)
    # =========================================================================
    def dismiss_storage_popup(self, manual: bool = False, client_img: Optional[Image.Image] = None) -> bool:
        """
        Menutup objek / popup modal (Notice, Lucky Number, Raffle, Quiz) yang menutupi Storage.
        Hanya bertindak jika terdeteksi popup dari template yang cocok (score >= threshold).
        Jika TIDAK ada popup yang cocok atau TIDAK ada template popup terdaftar,
        makro TIDAK AKAN mengklik atau menekan Esc agar jendela Storage tidak ikut tertutup!
        """
        if client_img is None:
            self.wm.activate_window()
            time.sleep(0.12)
            client_img = self.screen.capture_client()

        th = float(self.config.get("storage_popup", "match_threshold", 0.70))
        match = self.matcher.detect_storage_popup(client_img, threshold=th)

        if match:
            p_name, cx, cy, conf = match
            self.log(f"🛡️ [Popup Guard] Terdeteksi popup '{p_name}' di ({cx}, {cy}) [Score: {conf:.2f} >= Min:{th:.2f}].")
            self.log(f"🛡️ [Popup Guard] Mengklik judul popup ({cx}, {cy}) lalu menekan Esc 1x untuk menutup modal...")
            self.wm.activate_window()
            time.sleep(0.05)
            self.input.click(cx, cy)
            time.sleep(0.15)
            self.input.press_key("esc")
            time.sleep(0.25)
            self.log(f"🛡️ [Popup Guard] Popup '{p_name}' berhasil ditutup.")
            return True
        else:
            if manual:
                self.log(f"ℹ️ [Popup Guard] Tidak ada popup yang cocok terdeteksi di layar (Threshold: {th:.2f}). Esc tidak ditekan agar Storage tidak tertutup.")
            return False

    def _get_active_blacklist_icons(self, section_key: str, bl_dir) -> Tuple[bool, List, Set[str], int]:
        """Returns (blacklist_enabled, active_icons, disabled_names, total_icons_count) for a blacklist section."""
        cfg = self.config.get(section_key, {}) or {}
        blacklist_enabled = bool(cfg.get("blacklist_enabled", True))
        disabled_items = set(cfg.get("disabled_items", []) or [])
        all_icons = (
            self.matcher.list_image_files(bl_dir)
            if hasattr(self.matcher, "list_image_files")
            else list(bl_dir.glob("*.png")) + list(bl_dir.glob("*.jpg"))
        )
        active_icons = [p for p in all_icons if p.name not in disabled_items]
        return blacklist_enabled, active_icons, disabled_items, len(all_icons)

    # =========================================================================
    # TASK 1: Inventory ke Storage (Simpan ke Gudang dengan Filter Blacklist)
    # =========================================================================
    def run_inventory_to_storage(self) -> None:
        self.is_running = True
        self.input.reset_abort()
        self.log("Memulai tugas: Simpan Gudang...")

        self.wm.activate_window()
        time.sleep(0.3)
        self.reset_exp_guard()

        if self.config.get("storage_popup", "auto_dismiss", False):
            self.dismiss_storage_popup()

        inv = self.config.get("inventory")
        cols = inv.get("cols", 6)
        rows = inv.get("rows", 4)

        blacklist_enabled, blacklist_icons, disabled_items, total_bl_count = self._get_active_blacklist_icons(
            "storage_deposit", self.config.storage_blacklist_dir
        )
        if blacklist_enabled and blacklist_icons:
            self.log(f"[Blacklist Simpan Gudang] Memuat {len(blacklist_icons)}/{total_bl_count} item blacklist aktif: {[p.stem for p in blacklist_icons]}")
        elif blacklist_enabled and total_bl_count and not blacklist_icons:
            self.log("[Blacklist Simpan Gudang] Semua item blacklist dalam daftar sedang dinonaktifkan -> Semua item disimpan ke gudang.")

        transferred_count = 0
        next_storage_idx = 0

        try:
            for r in range(rows):
                for c in range(cols):
                    if not self._wait_if_paused():
                        self.log("Proses dihentikan.")
                        return

                    slot_idx = (r * cols) + c + 1
                    client_img = self.screen.capture_client()
                    slot_crop = self.get_inventory_slot_crop(client_img, c, r)

                    # 1. Lewati slot kosong
                    if self.matcher.is_slot_empty(slot_crop):
                        continue

                    slot_cx, slot_cy = self.get_inventory_slot_coords(c, r)

                    # 2. Cek BLACKLIST GUDANG (Item yang TIDAK dipindahkan dari inventory ke gudang)
                    is_blacklisted = False
                    bl_name = None
                    score = 0.0
                    th_store = float(self.config.get("rules", "storage_blacklist_match_threshold",
                                     self.config.get("rules", "sell_whitelist_match_threshold", 0.50)))
                    if blacklist_enabled and blacklist_icons:
                        is_blacklisted, bl_name, score = self.matcher.match_item_in_whitelist(
                            slot_crop,
                            whitelist_dir=self.config.storage_blacklist_dir,
                            threshold=th_store,
                            excluded_names=disabled_items
                        )
                        if round(score, 2) >= round(th_store, 2) or score >= (th_store - 1e-4):
                            is_blacklisted = True

                        status_str = "🛑 BLACKLIST GUDANG (TINGGAL DI TAS)" if is_blacklisted else "📦 PINDAH KE GUDANG"
                        self.log(f"Slot #{slot_idx} [B:{r+1}, K:{c+1}]: Match '{bl_name}'={score:.2f} (Min:{th_store:.2f}) -> {status_str}")

                    if is_blacklisted:
                        continue

                    # 3. Item bukan Blacklist: Pindahkan langsung ke slot kosong di gudang
                    fresh_screen = self.screen.capture_client()
                    empty_storage = self.find_empty_storage_slot(fresh_screen, start_idx=next_storage_idx)
                    if not empty_storage and next_storage_idx > 0:
                        empty_storage = self.find_empty_storage_slot(fresh_screen, start_idx=0)
                    if not empty_storage:
                        self.log("Gudang (Storage 120 slot) PENUH! Tidak ada slot kosong tersisa.")
                        return

                    target_store_c, target_store_r = empty_storage
                    dest_cx, dest_cy = self.get_storage_slot_coords(target_store_c, target_store_r)
                    store_cols = self.config.get("storage", "cols", 10)
                    dest_idx = (target_store_r * store_cols) + target_store_c + 1
                    next_storage_idx = dest_idx

                    self.log(f"Memindahkan Slot #{slot_idx} ke Storage Kosong #{dest_idx} [{target_store_r+1},{target_store_c+1}]...")
                    self.input.drag_and_drop(slot_cx, slot_cy, dest_cx, dest_cy)
                    transferred_count += 1
                    self.session_items_transferred += 1
                    time.sleep(self.config.get("delays", "post_action_delay_sec", 0.25))

            self.log(f"Selesai! Berhasil menyimpan {transferred_count} item ke Gudang.")

        except InterruptedError:
            self.log("Tugas dibatalkan oleh user.")
        except Exception as e:
            self.log(f"Error pada Simpan Gudang: {e}")
        finally:
            self.is_running = False

    # =========================================================================
    # TASK 2: Storage ke Inventory (Tarik ke Slot Kosong Tas - Ga Bisa Ditumpuk)
    # =========================================================================
    def run_storage_to_inventory(self, keep_running: bool = False) -> int:
        self.is_running = True
        self.input.reset_abort()
        self.log("Memulai tugas: Tarik Gudang (Wajib Drop di Slot Kosong)...")

        self.wm.activate_window()
        time.sleep(0.3)
        self.reset_exp_guard()

        if self.config.get("storage_popup", "auto_dismiss", False):
            self.dismiss_storage_popup()

        store = self.config.get("storage")
        cols = store.get("cols", 10)
        rows = store.get("rows", 12)

        blacklist_enabled, bl_icons, disabled_items, total_bl_count = self._get_active_blacklist_icons(
            "storage_withdraw", self.config.storage_withdraw_blacklist_dir
        )
        th_withdraw = float(self.config.get("rules", "storage_withdraw_blacklist_match_threshold", 0.50))
        if blacklist_enabled and bl_icons:
            self.log(f"[Blacklist Tarik Gudang] Memuat {len(bl_icons)}/{total_bl_count} item blacklist aktif: {[p.stem for p in bl_icons]} (Threshold: {th_withdraw})")
        elif blacklist_enabled and total_bl_count and not bl_icons:
            self.log("[Blacklist Tarik Gudang] Semua item blacklist dalam daftar sedang dinonaktifkan -> Semua item ditarik.")

        withdrawn_count = 0

        try:
            for r in range(rows):
                for c in range(cols):
                    if not self._wait_if_paused():
                        self.log("Proses dihentikan.")
                        return withdrawn_count

                    slot_idx = (r * cols) + c + 1
                    client_img = self.screen.capture_client()
                    slot_crop = self.get_storage_slot_crop(client_img, c, r)

                    # If storage slot is empty, continue
                    if self.matcher.is_slot_empty(slot_crop):
                        continue

                    # Cek BLACKLIST TARIK GUDANG (Item yang TIDAK ditarik dari storage ke tas)
                    if blacklist_enabled and bl_icons:
                        is_blacklisted, bl_name, score = self.matcher.match_item_in_whitelist(
                            slot_crop,
                            whitelist_dir=self.config.storage_withdraw_blacklist_dir,
                            threshold=th_withdraw,
                            excluded_names=disabled_items
                        )
                        if round(score, 2) >= round(th_withdraw, 2) or score >= (th_withdraw - 1e-4):
                            is_blacklisted = True

                        if is_blacklisted:
                            self.log(f"🛑 [Blacklist Tarik Gudang] Slot #{slot_idx} [B:{r+1}, K:{c+1}] cocok '{bl_name}' ({score:.2f}) -> Ditinggalkan di gudang.")
                            continue

                    # Find a STRICTLY EMPTY slot in inventory
                    empty_inv = self.find_empty_inventory_slot(client_img)
                    if not empty_inv:
                        self.log("Inventaris Tas PENUH! Tidak ada slot kosong tersisa. Penarikan dihentikan.")
                        return withdrawn_count

                    target_inv_c, target_inv_r = empty_inv
                    dest_cx, dest_cy = self.get_inventory_slot_coords(target_inv_c, target_inv_r)
                    dest_idx = (target_inv_r * self.config.get("inventory", "cols", 6)) + target_inv_c + 1

                    src_cx, src_cy = self.get_storage_slot_coords(c, r)

                    self.log(f"Menarik item Storage #{slot_idx} ke Tas Kosong #{dest_idx} [{target_inv_r+1},{target_inv_c+1}]...")
                    self.input.drag_and_drop(src_cx, src_cy, dest_cx, dest_cy)
                    withdrawn_count += 1
                    time.sleep(0.3)

            self.log(f"Selesai! Berhasil menarik {withdrawn_count} item ke Inventaris.")
            return withdrawn_count

        except InterruptedError:
            self.log("Tugas dibatalkan oleh user.")
            return withdrawn_count
        except Exception as e:
            self.log(f"Error pada Tarik Gudang: {e}")
            return withdrawn_count
        finally:
            if not keep_running:
                self.is_running = False

    # =========================================================================
    # =========================================================================
    # TASK 3: Inventory ke NPC Merchant (Jual Item kecuali Blacklist)
    # =========================================================================
    def run_inventory_to_npc(self, keep_running: bool = False) -> int:
        self.is_running = True
        self.input.reset_abort()
        self.log("Memulai tugas: Penjualan Item ke NPC Merchant (Filter Blacklist Toko)...")

        self.wm.activate_window()
        time.sleep(0.3)
        self.reset_exp_guard()

        drop_x, drop_y = self.get_merchant_drop_coords()

        inv = self.config.get("inventory")
        cols = inv.get("cols", 6)
        rows = inv.get("rows", 4)

        blacklist_enabled, bl_icons, disabled_items, total_bl_count = self._get_active_blacklist_icons(
            "merchant_blacklist", self.config.merchant_blacklist_dir
        )
        threshold = float(self.config.get("rules", "sell_whitelist_match_threshold", 0.50))
        if blacklist_enabled and bl_icons:
            self.log(f"[Blacklist Jual NPC] Memuat {len(bl_icons)}/{total_bl_count} item blacklist aktif: {[p.stem for p in bl_icons]} (Threshold: {threshold})")
        elif blacklist_enabled and total_bl_count and not bl_icons:
            self.log("[Blacklist Jual NPC] Semua item blacklist dalam daftar sedang dinonaktifkan -> Semua item dijual.")
        elif not blacklist_enabled:
            self.log("[Blacklist Jual NPC] Blacklist dinonaktifkan -> Semua item dijual.")
        sold_count = 0

        try:
            for r in range(rows):
                for c in range(cols):
                    if not self._wait_if_paused():
                        self.log("Proses dihentikan.")
                        return sold_count

                    slot_idx = (r * cols) + c + 1
                    client_img = self.screen.capture_client()
                    slot_crop = self.get_inventory_slot_crop(client_img, c, r)

                    # 1. Lewati slot kosong
                    if self.matcher.is_slot_empty(slot_crop):
                        continue

                    slot_cx, slot_cy = self.get_inventory_slot_coords(c, r)

                    # 2. Cek apakah item masuk BLACKLIST JUAL NPC (Item yang TIDAK dijual)
                    is_blacklisted = False
                    bl_name = None
                    if blacklist_enabled and bl_icons:
                        is_blacklisted, bl_name, score = self.matcher.match_item_in_whitelist(
                            slot_crop,
                            whitelist_dir=self.config.merchant_blacklist_dir,
                            threshold=threshold,
                            excluded_names=disabled_items
                        )
                        # Toleransi: jika skor sama dengan threshold (misal 0.70 == 0.70) atau lebih -> JANGAN DIJUAL
                        if round(score, 2) >= round(threshold, 2) or score >= (threshold - 1e-4):
                            is_blacklisted = True

                        status_str = "🛑 BLACKLIST (TIDAK DIJUAL)" if is_blacklisted else "💰 AKAN DIJUAL"
                        self.log(f"Slot #{slot_idx} [B:{r+1}, K:{c+1}]: Match '{bl_name}'={score:.2f} (Min:{threshold:.2f}) -> {status_str}")

                    if is_blacklisted:
                        continue

                    # 3. Item bukan Blacklist: Jual ke Merchant
                    self.log(f"Menjual Slot #{slot_idx} ke Toko Merchant...")
                    self.input.drag_and_drop(slot_cx, slot_cy, drop_x, drop_y)
                    if not self.is_running or not self._wait_if_paused():
                        self.log("Proses dihentikan sebelum konfirmasi Enter.")
                        return sold_count

                    # Tekan Enter untuk konfirmasi penjualan
                    time.sleep(0.2)
                    if not self.is_running or not self._wait_if_paused():
                        self.log("Proses dihentikan sebelum menekan Enter.")
                        return sold_count
                    self.log(f"Menekan Enter untuk konfirmasi penjualan Slot #{slot_idx}...")
                    self.input.press_key("enter")

                    # Tunggu sampai item di slot tas benar-benar terjual (slot menjadi kosong)
                    sell_timeout = float(self.config.get("delays", "sell_wait_timeout_sec", 2.0))
                    sell_post_delay = float(self.config.get("delays", "sell_post_delay_sec", 0.35))
                    start_wait = time.time()
                    slot_cleared = False

                    while (time.time() - start_wait) < sell_timeout:
                        if not self.is_running:
                            return sold_count
                        time.sleep(0.1)
                        check_img = self.screen.capture_client()
                        check_slot = self.get_inventory_slot_crop(check_img, c, r)
                        if self.matcher.is_slot_empty(check_slot):
                            slot_cleared = True
                            break

                    sold_count += 1
                    self.session_items_sold += 1
                    if slot_cleared:
                        elapsed = time.time() - start_wait
                        self.log(f"Slot #{slot_idx} terkonfirmasi terjual dalam {elapsed:.2f}s (slot telah kosong).")
                    else:
                        self.log(f"Perhatian: Timeout ({sell_timeout:.1f}s) menunggu slot #{slot_idx} kosong, lanjut...")

                    # Jeda stabilisasi kursor sebelum memproses slot berikutnya
                    time.sleep(sell_post_delay)

            self.log(f"Selesai! Total item berhasil dijual: {sold_count}.")
            return sold_count

        except InterruptedError:
            self.log("Tugas dibatalkan oleh user.")
            return sold_count
        except Exception as e:
            self.log(f"Error pada Penjualan ke NPC: {e}")
            return sold_count
        finally:
            if not keep_running:
                self.is_running = False

    # =========================================================================
    # TASK 4: Auto Hunt Loop (Continuous Inventory Monitor & Auto Deposit)
    # =========================================================================
    def run_hunt_auto_deposit(self) -> None:
        self.is_running = True
        self.input.reset_abort()
        interval = self.config.get("delays", "hunt_loop_interval_sec", 1.5)
        self.log(f"Memulai Mode AUTO HUNT: Monitoring tas aktif (Interval cek: {interval}s).")
        self.log("Macro akan otomatis memindahkan item drop selain Blacklist ke Gudang saat hunt.")
        self.log("Tekan F12 atau Esc kapan saja untuk menghentikan.")

        self.wm.activate_window()
        time.sleep(0.3)
        self.reset_exp_guard()

        inv = self.config.get("inventory")
        cols = inv.get("cols", 6)
        rows = inv.get("rows", 4)

        skill_cfg = self.config.get("auto_skill", {})
        if skill_cfg.get("enabled", True) and skill_cfg.get("sync_with_auto_hunt", True):
            self.skills.start()

        pot_cfg = self.config.get("auto_pot", {})
        if pot_cfg.get("enabled", True) and pot_cfg.get("sync_with_auto_hunt", True):
            self.pots.start()

        last_logged_slot_status = {}  # slot_idx -> (status_str, bl_name, rounded_score)

        try:
            while self.is_running:
                if not self._wait_if_paused():
                    return

                # Pastikan game Tantra berada di foreground sebelum capture agar tidak tertutup GUI atau window lain
                if not self.wm.is_foreground():
                    self.wm.activate_window()
                    time.sleep(0.15)

                # 1. Pindai tas secara pasif (screen capture tanpa gerak mouse)
                client_img = self.screen.capture_client()

                # 0. Safety Guard: Cek apakah karakter mati (muncul popup respawn)
                death_match = self.matcher.detect_death_popup(client_img)
                if death_match:
                    cx, cy, conf = death_match
                    self.log(f"🚨 [SAFETY STOP] KARAKTER MATI! Terdeteksi popup respawn di ({cx}, {cy}) [Match: {conf:.2f}].")
                    self.log("🛑 Karakter telah mati. Menghentikan seluruh proses makro untuk keamanan akun.")
                    self.is_running = False
                    self.skills.stop()
                    self.pots.stop()
                    if hasattr(self, 'on_death_callback') and self.on_death_callback:
                        self.on_death_callback()
                    return

                if self.check_exp_guard(client_img=client_img):
                    return

                # 0b. Popup Guard: Cek & tutup popup modal (Notice, Quiz, Raffle) yang menghalangi
                if self.config.get("storage_popup", "auto_dismiss", False):
                    if self.dismiss_storage_popup(client_img=client_img):
                        # Ambil tangkapan layar baru setelah popup ditutup
                        client_img = self.screen.capture_client()

                blacklist_enabled, blacklist_icons, disabled_items, _ = self._get_active_blacklist_icons(
                    "storage_deposit", self.config.storage_blacklist_dir
                )

                items_to_transfer = []
                hunt_empty_count = 0

                for r in range(rows):
                    for c in range(cols):
                        slot_crop = self.get_inventory_slot_crop(client_img, c, r)
                        slot_idx = (r * cols) + c + 1

                        if self.matcher.is_slot_empty(slot_crop):
                            hunt_empty_count += 1
                            # Slot kosong: bersihkan tracker agar jika nanti ada item baru masuk slot ini, langsung di-log
                            last_logged_slot_status.pop(slot_idx, None)
                            continue

                        # Cek apakah item masuk Blacklist Gudang
                        is_blacklisted = False
                        bl_name = None
                        sc = 0.0
                        th_hunt = float(self.config.get("rules", "storage_blacklist_match_threshold",
                                         self.config.get("rules", "sell_whitelist_match_threshold", 0.50)))
                        if blacklist_enabled and blacklist_icons:
                            is_blacklisted, bl_name, sc = self.matcher.match_item_in_whitelist(
                                slot_crop,
                                whitelist_dir=self.config.storage_blacklist_dir,
                                threshold=th_hunt,
                                excluded_names=disabled_items
                            )
                            if round(sc, 2) >= round(th_hunt, 2) or sc >= (th_hunt - 1e-4):
                                is_blacklisted = True

                            status_str = "🛑 BLACKLIST GUDANG (TINGGAL DI TAS)" if is_blacklisted else "📦 AKAN DIPINDAH"
                            cur_signature = (status_str, bl_name, round(sc, 2))

                            # Hanya log jika ada perubahan status/skor pada slot ini agar tidak spam loop setiap 1.5 detik
                            if last_logged_slot_status.get(slot_idx) != cur_signature:
                                last_logged_slot_status[slot_idx] = cur_signature
                                self.log(f"[Auto Hunt] Slot #{slot_idx} [B:{r+1}, K:{c+1}]: Match '{bl_name}'={sc:.2f} (Min:{th_hunt:.2f}) -> {status_str}")

                        if not is_blacklisted:
                            items_to_transfer.append((c, r, slot_idx, bl_name, sc, th_hunt))

                # 2. Jika ada item yang perlu dipindahkan ke storage
                self.last_inventory_empty = hunt_empty_count
                self.last_inventory_total = cols * rows

                if items_to_transfer:
                    if self.config.get("storage_popup", "auto_dismiss", False):
                        self.dismiss_storage_popup()

                    self.log(f"[Auto Hunt] Terdeteksi {len(items_to_transfer)} item untuk dipindahkan ke Gudang...")
                    self.wm.activate_window()
                    time.sleep(0.05)

                    next_storage_idx = 0
                    store_cols = self.config.get("storage", "cols", 10)
                    for c, r, slot_idx, bl_name, sc, th_hunt in items_to_transfer:
                        if not self._wait_if_paused():
                            return

                        fresh_screen = self.screen.capture_client()
                        empty_storage = self.find_empty_storage_slot(fresh_screen, start_idx=next_storage_idx)
                        if not empty_storage and next_storage_idx > 0:
                            empty_storage = self.find_empty_storage_slot(fresh_screen, start_idx=0)
                        if not empty_storage:
                            self.log("[Auto Hunt] Peringatan: Gudang (Storage 120 slot) PENUH!")
                            time.sleep(3.0)
                            break

                        target_store_c, target_store_r = empty_storage
                        dest_cx, dest_cy = self.get_storage_slot_coords(target_store_c, target_store_r)
                        slot_cx, slot_cy = self.get_inventory_slot_coords(c, r)
                        dest_idx = (target_store_r * store_cols) + target_store_c + 1
                        next_storage_idx = dest_idx

                        match_info = f" (Match '{bl_name}'={sc:.2f} < Min:{th_hunt:.2f})" if bl_name else ""
                        self.log(f"[Auto Hunt] Pindah Slot #{slot_idx}{match_info} -> Storage Kosong #{dest_idx} [{target_store_r+1},{target_store_c+1}]...")
                        self.input.drag_and_drop(slot_cx, slot_cy, dest_cx, dest_cy)
                        self.session_items_transferred += 1
                        hunt_empty_count += 1
                        self.last_inventory_empty = min(cols * rows, hunt_empty_count)
                        time.sleep(self.config.get("delays", "post_action_delay_sec", 0.15))

                # 2b. Maintenance berkala dalam 1x buka Inventory (Arrow Expand & Repair Durability)
                self.check_repair_and_arrow()

                # 3. Jeda interval sebelum pemindaian berikutnya
                sleep_start = time.time()
                last_passive_guard_check = time.time()
                while time.time() - sleep_start < interval:
                    if not self._wait_if_paused():
                        return
                    time.sleep(0.1)

                    # Pemeriksaan pasif responsif tiap ~1.5 detik (Safety Stop & Popup Guard)
                    # Tidak membatasi dengan is_foreground() agar tetap aktif saat remote desktop atau window berganti fokus
                    if time.time() - last_passive_guard_check >= 1.5:
                        last_passive_guard_check = time.time()
                        chk_img = self.screen.capture_client()
                        # Cek Safety Stop Kematian
                        d_match = self.matcher.detect_death_popup(chk_img)
                        if d_match:
                            cx, cy, conf = d_match
                            self.log(f"🚨 [SAFETY STOP] KARAKTER MATI! Terdeteksi popup respawn di ({cx}, {cy}) [Match: {conf:.2f}].")
                            self.log("🛑 Karakter telah mati. Menghentikan seluruh proses makro untuk keamanan akun.")
                            self.is_running = False
                            self.skills.stop()
                            self.pots.stop()
                            if hasattr(self, 'on_death_callback') and self.on_death_callback:
                                self.on_death_callback()
                            return
                        if self.check_exp_guard(client_img=chk_img):
                            return
                        # Cek Popup Guard
                        if self.config.get("storage_popup", "auto_dismiss", False):
                            self.dismiss_storage_popup(client_img=chk_img)

        except InterruptedError:
            self.log("Auto Hunt dibatalkan oleh user.")
        except Exception as e:
            self.log(f"Error pada Auto Hunt: {e}")
        finally:
            self.skills.stop()
            self.pots.stop()
            self.is_running = False
            self.log("Mode Auto Hunt berhenti.")

    # =========================================================================
    # TASK 5: Full Auto Storage to Merchant Loop (Navigasi + Interaksi NPC)
    # =========================================================================
    def auto_align_camera(self) -> bool:
        """
        Secara otomatis melakukan Zoom Out maksimal dan meluruskan sudut kamera
        antara Tradesman Abahan dan Jeweler Ashuri berbasis visual feedback.
        Mendukung Low-Spec Mode untuk device spesifikasi rendah (Core i3, RAM 4GB)
        agar terhindar dari frame-drop / motion-blur saat berputar.
        """
        self.log("🔭 [Auto Camera] Memulai auto-alignment kamera lurus...")
        self.wm.activate_window()
        time.sleep(0.2)

        nav_cfg = self.config.get("auto_nav", {})
        low_spec = bool(nav_cfg.get("low_spec_mode", False))

        # Validasi ketersediaan file template NPC
        tpl_ashuri = self.matcher.templates_dir / "npc_ashuri_exact.png"
        if not tpl_ashuri.exists() and not (self.matcher.templates_dir / "npc_ashuri_tag.png").exists():
            self.log("❌ [Auto Camera] Template 'npc_ashuri_exact.png' tidak ditemukan di assets/templates/!")
            self.log("💡 Pastikan Anda menjalankan installer TantraFarmer-Setup.exe atau mengekstrak file rilis ZIP secara lengkap.")
            return False

        # Pengaturan adaptif berdasarkan performa hardware
        if low_spec:
            self.log("🐢 [Auto Camera] Mode PC Low-Spec AKTIF (Jeda render diperpanjang untuk stabilitas).")
            zoom_clicks = 32
            post_zoom_settle = max(1.2, float(nav_cfg.get("post_zoom_settle_sec", 1.2)))
            rot_duration = 0.16
            settle_delay = max(0.22, float(nav_cfg.get("align_settle_delay", 0.22)))
            max_sweeps = max(35, int(nav_cfg.get("align_max_search_steps", 35)))
            match_threshold = float(nav_cfg.get("align_match_threshold", 0.38))
        else:
            zoom_clicks = 25
            post_zoom_settle = float(nav_cfg.get("post_zoom_settle_sec", 0.8))
            rot_duration = 0.22
            settle_delay = float(nav_cfg.get("align_settle_delay", 0.15))
            max_sweeps = int(nav_cfg.get("align_max_search_steps", 25))
            match_threshold = float(nav_cfg.get("align_match_threshold", 0.45))

        client_w = self.config.get("window", "client_width", 800)
        client_h = self.config.get("window", "client_height", 600)
        center_x = client_w // 2
        center_y = int(client_h * 0.45)

        # 1. Zoom out kamera hingga maksimal (Scroll Wheel KE BAWAH di Tantra)
        self.log(f"🔭 [Auto Camera] Memundurkan kamera (Full Zoom Out ke bawah {zoom_clicks} clicks)...")
        self.input.move_to(center_x, center_y)
        time.sleep(0.1)
        self.input.scroll_down(clicks=zoom_clicks)
        time.sleep(post_zoom_settle)

        # 2. Pindai sudut putaran kamera hingga tag Jeweler Ashuri terlihat
        found_tag = None
        for sweep in range(max_sweeps):
            if not self.is_running:
                return False

            client_img = self.screen.capture_client()
            found_tag = self.matcher.detect_npc_tag(client_img, target_npc="ashuri", threshold=match_threshold)
            if found_tag:
                self.log(f"🔭 [Auto Camera] Tag Jeweler Ashuri terverifikasi di ({found_tag[0]}, {found_tag[1]}) [IoU: {found_tag[2]:.2f}].")
                break

            self.log(f"🔭 [Auto Camera] Memutar pandangan ({sweep + 1}/{max_sweeps})...")
            self.input.hold_key("left", rot_duration)
            time.sleep(settle_delay)

        # Fallback Recovery: Jika belum ketemu, coba zoom ulang dan sweep ke arah sebaliknya atau putar halus
        if not found_tag:
            self.log("⚠️ [Auto Camera] Putaran pertama belum menemukan Ashuri. Mencoba kalibrasi ulang zoom & putar halus...")
            self.input.move_to(center_x, center_y)
            self.input.scroll_down(clicks=20)
            time.sleep(post_zoom_settle)

            for recovery_sweep in range(15):
                if not self.is_running:
                    return False
                client_img = self.screen.capture_client()
                found_tag = self.matcher.detect_npc_tag(client_img, target_npc="ashuri", threshold=match_threshold - 0.05)
                if found_tag:
                    self.log(f"🔭 [Auto Camera] Tag Jeweler Ashuri terverifikasi pada recovery sweep ({found_tag[0]}, {found_tag[1]}) [IoU: {found_tag[2]:.2f}].")
                    break
                self.input.hold_key("left", 0.18)
                time.sleep(settle_delay + 0.05)

        if not found_tag:
            self.log("⚠️ [Auto Camera] Gagal menemukan Jeweler Ashuri setelah putaran 360°. Melanjutkan dengan sudut saat ini.")
            return False

        # 3. Penyelarasan Presisi (Centering posisi X ke tengah layar ~375 - 410)
        target_min_x = 375
        target_max_x = 410
        fine_tap_dur = 0.05 if low_spec else 0.06
        fine_settle = settle_delay if low_spec else 0.12

        for adj in range(15):
            if not self.is_running:
                return False

            client_img = self.screen.capture_client()
            tag_pos = self.matcher.detect_npc_tag(client_img, target_npc="ashuri", threshold=match_threshold)
            if not tag_pos:
                break

            cur_x, cur_y, _ = tag_pos
            if target_min_x <= cur_x <= target_max_x:
                self.log(f"✅ [Auto Camera] Kamera terkunci sejajar lurus! (Posisi X: {cur_x} [Target: {target_min_x}-{target_max_x}]).")
                return True

            if cur_x > target_max_x:
                # Ashuri di sebelah kanan tengah -> tap Panah Kanan sedikit
                self.input.hold_key("right", fine_tap_dur)
            elif cur_x < target_min_x:
                # Ashuri di sebelah kiri tengah -> tap Panah Kiri sedikit
                self.input.hold_key("left", fine_tap_dur)

            time.sleep(fine_settle)

        self.log("✅ [Auto Camera] Penyelarasan sudut kamera selesai.")
        return True

    def interact_with_npc(self, npc_type: str = "storage") -> bool:
        """
        Mencari tag NPC, mengklik model karakter di bawah tag kuning (dengan Y offset),
        menunggu jendela Conversation muncul, lalu mengklik opsi menu aksi.
        - npc_type == 'storage': Tradesman Abahan -> 'Store/Remove Items'
        - npc_type == 'merchant': Jeweler Ashuri -> 'Buy/Sell Items'
        """
        npc_label = "Tradesman Abahan (Gudang)" if npc_type == "storage" else "Jeweler Ashuri (Pedagang)"
        target_key = "abahan" if npc_type == "storage" else "ashuri"
        self.log(f"🤝 [NPC Interact] Mencari {npc_label}...")

        # Validasi ketersediaan file template NPC
        tpl_name = "npc_ashuri_exact.png" if target_key == "ashuri" else "npc_abahan_exact.png"
        if not (self.matcher.templates_dir / tpl_name).exists() and not (self.matcher.templates_dir / f"npc_{target_key}_tag.png").exists():
            self.log(f"❌ [NPC Interact] Template '{tpl_name}' tidak ditemukan di assets/templates/!")
            self.log("💡 Pastikan Anda menjalankan installer TantraFarmer-Setup.exe atau mengekstrak file rilis ZIP secara lengkap.")
            return False

        nav_cfg = self.config.get("auto_nav", {})
        y_offset = int(nav_cfg.get("npc_click_y_offset", 50))
        dialog_wait = float(nav_cfg.get("dialog_wait_sec", 1.2))

        for attempt in range(1, 5):
            if not self.is_running:
                return False

            client_img = self.screen.capture_client()
            tag_match = self.matcher.detect_npc_tag(client_img, target_npc=target_key)

            if not tag_match:
                self.log(f"⚠️ [NPC Interact] Tag {target_key} belum terdeteksi (Percobaan {attempt}/4). Menunggu...")
                time.sleep(0.35)
                continue

            tag_x, tag_y, conf = tag_match
            self.log(f"🎯 [NPC Interact] Tag {npc_label} terverifikasi di ({tag_x}, {tag_y}) [IoU: {conf:.2f}].")
            
            # Posisi klik model karakter NPC: tepat di tengah horizontal bawah namanya
            body_x = tag_x
            body_y = tag_y + y_offset + (attempt - 1) * 6

            self.log(f"🖱️ [NPC Interact] Mengklik karakter {target_key} di ({body_x}, {body_y}) [Tengah Bawah Tag ({tag_x}, {tag_y}) Offset Y: +{body_y - tag_y}]...")
            self.input.click(body_x, body_y)

            # Tunggu jendela Conversation muncul
            start_wait = time.time()
            dialog_open = False
            while time.time() - start_wait < dialog_wait:
                if not self.is_running:
                    return False
                time.sleep(0.1)
                chk_img = self.screen.capture_client()
                if self.matcher.detect_conversation_dialog(chk_img):
                    dialog_open = True
                    break

            if dialog_open:
                self.log(f"💬 [NPC Interact] Jendela Conversation {target_key} terbuka!")
                time.sleep(0.2)
                # Cari dan klik menu aksi (Store/Remove Items atau Buy/Sell Items)
                chk_img = self.screen.capture_client()
                menu_pos = self.matcher.detect_dialog_menu_option(chk_img, option_type=npc_type)
                if menu_pos:
                    mx, my = menu_pos
                    menu_name = "Store/Remove Items" if npc_type == "storage" else "Buy/Sell Items"
                    self.log(f"🖱️ [NPC Interact] Mengklik opsi '{menu_name}' di ({mx}, {my})...")
                    self.input.click(mx, my)
                    time.sleep(0.5)
                    return True
                else:
                    self.log("⚠️ [NPC Interact] Gagal mendeteksi koordinat opsi menu dialog.")
            else:
                self.log(f"⚠️ [NPC Interact] Dialog belum muncul pada percobaan {attempt}/3. Mengulang klik...")

        self.log(f"❌ [NPC Interact] Gagal berinteraksi dengan {npc_label}.")
        return False

    def run_auto_storage_merchant_loop(self) -> None:
        """
        TASK 5: Full End-to-End Automation Loop:
        1. Auto-align camera straight between Tradesman Abahan and Jeweler Ashuri.
        2. Click Tradesman Abahan -> Open Storage.
        3. Withdraw items to inventory until full or storage empty.
        4. Close Storage window (Esc).
        5. Walk forward (hold 'W' for configured duration) to Jeweler Ashuri.
        6. Click Jeweler Ashuri -> Open Shop.
        7. Sell items from inventory (run_inventory_to_npc).
        8. Close Shop window (Esc).
        9. Walk backward (hold 'S' for configured duration) to Tradesman Abahan.
        10. Repeat until storage is completely empty or user stops (F12).
        """
        self.is_running = True
        self.input.reset_abort()

        nav_cfg = self.config.get("auto_nav", {})
        walk_to_merch = float(nav_cfg.get("walk_to_merchant_sec", 7.5))
        walk_to_store = float(nav_cfg.get("walk_to_storage_sec", 7.5))
        fwd_key = str(nav_cfg.get("forward_key", "w")).lower()
        bwd_key = str(nav_cfg.get("backward_key", "s")).lower()
        settle_delay = float(nav_cfg.get("post_walk_settle_sec", 0.5))
        do_align = bool(nav_cfg.get("auto_align_camera", True))

        self.log("🚀 ========================================================")
        self.log("🚀 MEMULAI OTOMASI PENUH: TARIK GUDANG & JUAL KE NPC LOOP")
        self.log(f"🚀 Durasi Jalan: Maju '{fwd_key}' = {walk_to_merch}s | Mundur '{bwd_key}' = {walk_to_store}s")
        self.log("🚀 Tekan F12 atau Esc kapan saja untuk menghentikan makro.")
        self.log("🚀 ========================================================")

        self.wm.activate_window()
        time.sleep(0.3)
        self.reset_exp_guard()

        # 0. Safety Guard & Auto Camera Alignment
        if do_align:
            self.auto_align_camera()

        cycle = 0
        total_withdrawn = 0
        total_sold = 0

        try:
            while self.is_running:
                cycle += 1
                self.log(f"\n🔄 === MEMULAI SIKLUS #{cycle} ===")

                # Safety check: kematian karakter
                client_img = self.screen.capture_client()
                if self.matcher.detect_death_popup(client_img):
                    self.log("🚨 [SAFETY STOP] KARAKTER MATI! Menghentikan makro.")
                    break

                # -------------------------------------------------------------
                # LANGKAH 1: Buka Gudang (Tradesman Abahan)
                # -------------------------------------------------------------
                self.log(f"[Siklus #{cycle}] Langkah 1: Berinteraksi dengan Tradesman Abahan (Gudang)...")
                if not self.interact_with_npc("storage"):
                    self.log(f"⚠️ [Siklus #{cycle}] Mencoba klik ulang dialog Gudang...")
                    time.sleep(0.5)
                    if not self.interact_with_npc("storage"):
                        self.log(f"❌ [Siklus #{cycle}] Tidak dapat membuka jendela Gudang. Menghentikan loop.")
                        break

                time.sleep(0.4)

                # -------------------------------------------------------------
                # LANGKAH 2: Tarik Barang dari Gudang ke Tas
                # -------------------------------------------------------------
                self.log(f"[Siklus #{cycle}] Langkah 2: Menarik barang dari Gudang ke Tas...")
                withdrawn = self.run_storage_to_inventory(keep_running=True)
                total_withdrawn += withdrawn
                self.log(f"[Siklus #{cycle}] Berhasil menarik {withdrawn} item (Total akumulasi: {total_withdrawn}).")

                # Tutup jendela Storage
                self.log(f"[Siklus #{cycle}] Menutup jendela Gudang (Tekan ESC)...")
                self.input.press_key("esc")
                time.sleep(0.35)

                if withdrawn == 0:
                    self.log("🏁 [Selesai] Tidak ada lagi item yang ditarik dari Gudang (Gudang telah kosong).")
                    self.log(f"🎉 Total seluruh siklus: {cycle} siklus, {total_withdrawn} item ditarik, {total_sold} item terjual.")
                    break

                if not self.is_running:
                    break

                # -------------------------------------------------------------
                # LANGKAH 3: Berjalan Maju ke Jeweler Ashuri
                # -------------------------------------------------------------
                self.log(f"[Siklus #{cycle}] Langkah 3: Berjalan maju ke Jeweler Ashuri (Tahan '{fwd_key}' {walk_to_merch}s)...")
                self.input.hold_key(fwd_key, walk_to_merch)
                time.sleep(settle_delay)

                if not self.is_running:
                    break

                # -------------------------------------------------------------
                # LANGKAH 4: Buka Toko (Jeweler Ashuri)
                # -------------------------------------------------------------
                self.log(f"[Siklus #{cycle}] Langkah 4: Berinteraksi dengan Jeweler Ashuri (Pedagang)...")
                if not self.interact_with_npc("merchant"):
                    self.log(f"⚠️ [Siklus #{cycle}] Mencoba klik ulang dialog Toko...")
                    time.sleep(0.5)
                    if not self.interact_with_npc("merchant"):
                        self.log(f"❌ [Siklus #{cycle}] Tidak dapat membuka Toko. Menghentikan loop.")
                        break

                time.sleep(0.4)

                # -------------------------------------------------------------
                # LANGKAH 5: Jual Barang dari Tas ke Pedagang
                # -------------------------------------------------------------
                self.log(f"[Siklus #{cycle}] Langkah 5: Menjual barang di Tas ke Toko...")
                sold = self.run_inventory_to_npc(keep_running=True)
                total_sold += sold
                self.log(f"[Siklus #{cycle}] Berhasil menjual {sold} item (Total akumulasi: {total_sold}).")

                # Tutup jendela Toko
                self.log(f"[Siklus #{cycle}] Menutup jendela Toko (Tekan ESC)...")
                self.input.press_key("esc")
                time.sleep(0.35)

                if not self.is_running:
                    break

                # -------------------------------------------------------------
                # LANGKAH 6: Berjalan Mundur kembali ke Tradesman Abahan
                # -------------------------------------------------------------
                self.log(f"[Siklus #{cycle}] Langkah 6: Berjalan mundur kembali ke Tradesman Abahan (Tahan '{bwd_key}' {walk_to_store}s)...")
                self.input.hold_key(bwd_key, walk_to_store)
                time.sleep(settle_delay)

                self.log(f"✅ [Siklus #{cycle}] Selesai satu siklus penuh bolak-balik!")
                time.sleep(0.5)

        except InterruptedError:
            self.log("🛑 Otomasi Loop dibatalkan oleh pengguna.")
        except Exception as e:
            self.log(f"❌ Error pada Otomasi Loop: {e}")
        finally:
            self.is_running = False
            # Pastikan tombol jalan terlepas
            try:
                self.input.key_up(fwd_key)
                self.input.key_up(bwd_key)
            except Exception:
                pass
            self.log(f"🏁 Otomasi Selesai. Total siklus: {cycle}, Ditarik: {total_withdrawn}, Terjual: {total_sold}.")

    # =========================================================================
    # TASK 6: Auto Vending (Pasang Item Tas ke Toko Personal Vendor)
    # =========================================================================
    def _wait_for_vending_prompt(self, timeout_sec: float = 0.45) -> bool:
        """Polls rapidly until Tantra's 'Message' prompt (amount or Rupiah) appears."""
        deadline = time.time() + timeout_sec
        while time.time() < deadline:
            if not self._wait_if_paused():
                return False
            img = self.screen.capture_client()
            if img is not None and self.matcher.detect_sell_popup(img):
                time.sleep(0.02)
                return True
            time.sleep(0.03)
        return True

    def _resolve_vendor_button_coords(self, client_img: Image.Image, v_cfg: dict) -> Optional[Tuple[int, int]]:
        """Resolves clickable center coordinates of the 'Vendor' button inside open Inventory."""
        vx = int(v_cfg.get("vendor_btn_x", 0) or 0)
        vy = int(v_cfg.get("vendor_btn_y", 0) or 0)
        if vx > 0 and vy > 0:
            return vx, vy

        matched = self.matcher.detect_vendor_button(client_img, threshold=0.68) if client_img is not None else None
        if matched is not None:
            return int(matched[0]), int(matched[1])

        if client_img is not None and self.matcher.detect_inventory_open(client_img):
            inv = self.config.get("inventory", {}) or {}
            inv_x2 = int(inv.get("x2", 240))
            inv_y1 = int(inv.get("y1", 289))
            return max(10, inv_x2 + 6), max(10, inv_y1 - 60)
        return None

    def _is_inventory_open_for_vending(self, client_img: Optional[Image.Image], v_cfg: dict) -> bool:
        """Double-checks Inventory visibility before pressing 'i' so an open Inventory is never toggled closed."""
        if client_img is None:
            return False
        if self.matcher.detect_inventory_open(client_img):
            return True
        vx = int(v_cfg.get("vendor_btn_x", 0) or 0)
        vy = int(v_cfg.get("vendor_btn_y", 0) or 0)
        if vx > 0 and vy > 0:
            rx1 = max(0, vx - 65)
            ry1 = max(0, vy - 35)
            rx2 = min(client_img.width, vx + 65)
            ry2 = min(client_img.height, vy + 35)
            if rx2 > rx1 and ry2 > ry1:
                roi = client_img.crop((rx1, ry1, rx2, ry2))
                if self.matcher.detect_vendor_button(roi, threshold=0.66) is not None:
                    return True
        return False

    def run_auto_vending(self) -> int:
        """
        Starts directly from clicking 'Vendor' (never presses 'i' to open Inventory — #50),
        then scans Inventory in row-major priority order across all 6 columns:
        - Non-SETA: max 12 slots across rows 1..2 (col 1..6 each).
        - SETA On: max 24 slots across rows 1..4 (col 1..6 each).
        Returns number of items placed in Vendor.
        """
        v_cfg = self.config.get("auto_vending", {}) or {}
        seta_on = bool(v_cfg.get("seta_enabled", False))
        max_slots = 24 if seta_on else 12
        threshold = float(v_cfg.get("match_threshold", 0.65))

        sp = max(1, min(10, int(self.config.get("delays", "speed_level", 5) or 5)))
        post_delay = float(self.config.get("delays", "post_action_delay_sec", max(0.02, 0.25 - (sp - 1) * 0.025)))
        prompt_timeout = max(0.25, 0.52 - (sp - 1) * 0.03)
        enter_hold = max(0.015, 0.045 - (sp - 1) * 0.0033)
        enter_post = max(0.015, 0.04 - (sp - 1) * 0.0028)

        items_meta = v_cfg.get("items", {}) or {}
        all_icons = (
            self.matcher.list_image_files(self.config.vending_items_dir)
            if hasattr(self.matcher, "list_image_files")
            else list(self.config.vending_items_dir.glob("*.png")) + list(self.config.vending_items_dir.glob("*.jpg"))
        )

        active_by_stem: Dict[str, Dict] = {}
        excluded_names: Set[str] = set()
        for p in all_icons:
            meta = items_meta.get(p.name, {})
            is_on = bool(meta.get("enabled", True))
            price = int(meta.get("price", 0) or 0)
            if is_on and price > 0:
                active_by_stem[p.stem] = meta
            else:
                excluded_names.add(p.name)

        if not active_by_stem:
            self.log("⚠️ [Auto Vending] Tidak ada item aktif dengan harga (> 0) yang terdaftar. Silakan atur item di tab Auto Vending.")
            return 0

        self.is_running = True
        self.input.reset_abort()
        self.log(
            f"🏪 Memulai AUTO VENDING ({len(active_by_stem)}/{len(all_icons)} item aktif | "
            f"Kuota: {max_slots} slot [{'SETA ON (4 Baris x 6 Kolom)' if seta_on else 'SETA OFF (Baris 1-2 x 6 Kolom)'}] | Speed: Lv.{sp})."
        )

        self.wm.activate_window()
        time.sleep(0.2)

        slots_filled = 0
        try:
            client_img = self.screen.capture_client(force_refresh=True)
            vendor_open = bool(client_img is not None and self.matcher.detect_vendor_window_open(client_img))
            if not vendor_open:
                btn_coords = self._resolve_vendor_button_coords(client_img, v_cfg)
                if btn_coords is None:
                    self.log(
                        "⚠️ [Auto Vending] Tombol Vendor / Inventory belum terlihat. "
                        "Silakan buka Inventory terlebih dahulu sebelum menjalankan Auto Vending."
                    )
                    return 0
                vx, vy = btn_coords
                self.log(f"🏪 [Auto Vending] Mengeklik tombol Vendor di ({vx}, {vy})...")
                self.input.click(vx, vy, fast=True)
                time.sleep(0.35)

                check_open = self.screen.capture_client(force_refresh=True)
                if check_open is not None and not self.matcher.detect_vendor_window_open(check_open):
                    time.sleep(0.25)

            inv = self.config.get("inventory", {}) or {}
            cols = max(6, int(inv.get("cols", 6) or 6))
            rows = int(inv.get("rows", 4) or 4)
            scan_rows = min(rows, 4) if seta_on else min(rows, 2)

            # Move cursor off Vendor button so no button tooltip obscures top-right column #6
            inv_x1 = int(inv.get("x1", 545))
            inv_y1 = int(inv.get("y1", 285))
            self.input.move_to(max(5, inv_x1 - 40), max(5, inv_y1 - 20), smooth=False)
            time.sleep(0.08)

            # Single fresh screenshot scan across priority rows (cols 1..6)
            scan_img = self.screen.capture_client(force_refresh=True)
            if scan_img is None:
                self.log("⚠️ [Auto Vending] Gagal menangkap layar Inventory.")
                return 0

            for r in range(scan_rows):
                for c in range(cols):
                    if not self._wait_if_paused():
                        self.log("🏪 [Auto Vending] Dihentikan oleh user.")
                        return slots_filled
                    if slots_filled >= max_slots:
                        self.log(f"🏁 [Auto Vending] Kuota maksimal {max_slots} slot Vendor tercapai!")
                        return slots_filled

                    slot_idx = (r * cols) + c + 1
                    slot_crop = self.get_inventory_slot_crop(scan_img, c, r)

                    if self.matcher.is_slot_empty(slot_crop):
                        continue

                    is_match, item_stem, score = self.matcher.match_item_in_whitelist(
                        slot_crop,
                        whitelist_dir=self.config.vending_items_dir,
                        threshold=threshold,
                        excluded_names=excluded_names
                    )
                    if round(score, 2) >= round(threshold, 2) or score >= (threshold - 1e-4):
                        if item_stem in active_by_stem:
                            is_match = True

                    if not is_match or item_stem not in active_by_stem:
                        self.log(f"⏭️ [Auto Vending] Slot #{slot_idx} [B:{r+1}, K:{c+1}]: Tidak cocok item terdaftar ({score:.2f}) -> Skip.")
                        continue

                    meta = active_by_stem[item_stem]
                    item_type = str(meta.get("item_type", "single")).lower()
                    qty = max(1, int(meta.get("qty", 1) or 1))
                    price = max(1, int(meta.get("price", 1) or 1))

                    slot_cx, slot_cy = self.get_inventory_slot_coords(c, r)
                    self.input.click(slot_cx, slot_cy, fast=True)

                    if not self._wait_for_vending_prompt(prompt_timeout):
                        self.log(f"⚠️ [Auto Vending] Slot #{slot_idx} [B:{r+1}, K:{c+1}] gagal membuka input harga -> Lanjut slot berikutnya.")
                        continue

                    if item_type == "bulk":
                        self.input.clear_and_type_number(qty)
                        self.input.press_key("enter", hold_sec=enter_hold, post_sec=enter_post)
                        if not self._wait_for_vending_prompt(prompt_timeout):
                            self.log(f"⚠️ [Auto Vending] Slot #{slot_idx} [B:{r+1}, K:{c+1}] timeout input harga Bulk -> Lanjut slot berikutnya.")
                            continue

                    self.input.clear_and_type_number(price)
                    self.input.press_key("enter", hold_sec=enter_hold, post_sec=enter_post)
                    slots_filled += 1

                    kind_str = f"Bulk x{qty}" if item_type == "bulk" else "Single"
                    price_str = f"{price:,}".replace(",", ".")
                    self.log(
                        f"✅ [Auto Vending] Slot #{slot_idx} [B:{r+1}, K:{c+1}]: '{item_stem}' ({kind_str}) "
                        f"@ {price_str} Rp -> Vendor {slots_filled}/{max_slots}"
                    )
                    if post_delay > 0:
                        time.sleep(post_delay)

            self.log(f"🏁 [Auto Vending] Selesai! {slots_filled}/{max_slots} slot Vendor berhasil diisi.")
        except InterruptedError:
            self.log("🛑 [Auto Vending] Dibatalkan oleh user.")
        except Exception as e:
            self.log(f"❌ [Auto Vending] Error: {e}")
        finally:
            self.is_running = False
        return slots_filled

    # =========================================================================
    # TASK 7 & 8: Auto Repair Durability (#38) & Auto Expand Arrow (#39)
    # =========================================================================
    def _pause_combat_controllers(self) -> Tuple[bool, bool]:
        prev_sk = bool(getattr(self.skills, "is_paused", False))
        prev_pot = bool(getattr(self.pots, "is_paused", False))
        if getattr(self.skills, "is_running", False):
            self.skills.is_paused = True
        if getattr(self.pots, "is_running", False):
            self.pots.is_paused = True
        return prev_sk, prev_pot

    def _restore_combat_controllers(self, prev_sk: bool, prev_pot: bool) -> None:
        if getattr(self.skills, "is_running", False):
            self.skills.is_paused = prev_sk
        if getattr(self.pots, "is_running", False):
            self.pots.is_paused = prev_pot

    def _ensure_inventory_open(self, inv_key: str = "i") -> Tuple[Optional[Image.Image], bool]:
        """Ensures Inventory is open; returns (client_img, opened_by_us)."""
        client_img = self.screen.capture_client()
        inv_open = bool(client_img is not None and self.matcher.detect_inventory_open(client_img))
        if inv_open:
            return client_img, False
        self.input.press_key(inv_key)
        time.sleep(0.35)
        return self.screen.capture_client(), True

    def _get_active_arrow_packs(self, arr_cfg: Dict) -> Tuple[List, List]:
        """Returns (all_icons, enabled_ordered_packs) from arrow_packs_dir."""
        arrow_dir = self.config.arrow_packs_dir
        all_icons = (
            self.matcher.list_image_files(arrow_dir)
            if hasattr(self.matcher, "list_image_files")
            else list(arrow_dir.glob("*.png")) + list(arrow_dir.glob("*.jpg"))
        )
        items_meta = arr_cfg.get("items", {}) or {}
        saved_order = list(arr_cfg.get("item_order", []) or [])
        file_map = {p.name: p for p in all_icons}
        ordered_packs = [file_map[n] for n in saved_order if n in file_map]
        seen = {p.name for p in ordered_packs}
        ordered_packs.extend(p for p in all_icons if p.name not in seen)
        active_packs = [p for p in ordered_packs if bool(items_meta.get(p.name, {}).get("enabled", True))]
        return all_icons, active_packs

    def _expand_arrow_in_inventory(
        self, client_img: Image.Image, arr_cfg: Dict, all_icons: List, active_packs: List, force: bool = False
    ) -> int:
        """Scans an already-open inventory screenshot and right-clicks one eligible arrow pack."""
        threshold = float(arr_cfg.get("match_threshold", 0.50))
        items_meta = arr_cfg.get("items", {}) or {}
        arrow_dir = self.config.arrow_packs_dir

        inv = self.config.get("inventory", {}) or {}
        cols = int(inv.get("cols", 6))
        rows = int(inv.get("rows", 4))

        empty_count = 0
        occupied = []
        for r in range(rows):
            for c in range(cols):
                crop = self.get_inventory_slot_crop(client_img, c, r)
                if self.matcher.is_slot_empty(crop):
                    empty_count += 1
                else:
                    occupied.append((c, r, (r * cols) + c + 1, crop))
        self.last_inventory_empty = empty_count
        self.last_inventory_total = cols * rows

        all_names = {p.name for p in all_icons}
        for pack_path in active_packs:
            default_sz = 3 if ("x3" in pack_path.stem.lower() or pack_path.stem.endswith("3")) else 10
            pack_size = max(1, int(items_meta.get(pack_path.name, {}).get("pack_size", default_sz) or default_sz))
            if empty_count < pack_size:
                if force:
                    self.log(f"ℹ️ [Auto Expand Arrow] Slot kosong {empty_count} < {pack_size} untuk '{pack_path.stem}' -> Skip.")
                continue

            excluded_others = all_names - {pack_path.name}
            for c, r, slot_idx, crop in occupied:
                is_match, _, score = self.matcher.match_item_in_whitelist(
                    crop,
                    whitelist_dir=arrow_dir,
                    threshold=threshold,
                    excluded_names=excluded_others
                )
                if round(score, 2) >= round(threshold, 2) or score >= (threshold - 1e-4):
                    is_match = True
                if is_match:
                    cx, cy = self.get_inventory_slot_coords(c, r)
                    self.input.right_click(cx, cy, fast=True)
                    time.sleep(0.30)
                    self.arrow_expand_count += 1
                    self.last_inventory_empty = max(0, empty_count - max(0, pack_size - 1))
                    self.log(
                        f"🏹 [Auto Expand Arrow] Slot #{slot_idx} '{pack_path.stem}' (Isi {pack_size}) "
                        f"diklik kanan (Slot kosong: {empty_count} >= {pack_size})."
                    )
                    return 1

        if force:
            self.log(f"ℹ️ [Auto Expand Arrow] Tidak ada arrow pack yang dieksekusi (Slot kosong: {empty_count}).")
        return 0

    def _capture_weapon_tooltip(self, dur_cfg: Dict) -> Optional[Image.Image]:
        """Hovers equipped weapon inside open Inventory and crops its durability tooltip."""
        wx = int(dur_cfg.get("weapon_x", 0) or 0)
        wy = int(dur_cfg.get("weapon_y", 0) or 0)
        if wx <= 0 or wy <= 0:
            inv = self.config.get("inventory", {}) or {}
            wx = int(inv.get("x1", 28)) + 19
            wy = max(12, int(inv.get("y1", 289)) - 163)

        hover_dur = max(0.35, float(self.config.get("delays", "hover_delay_sec", 0.35) or 0.35))
        self.input.hover(wx, wy, duration=hover_dur)
        shot = self.screen.capture_client()
        tooltip_img = None
        if shot is not None:
            tb = dur_cfg.get("tooltip_box", {}) or {}
            tx, ty, tw, th = int(tb.get("x", 0) or 0), int(tb.get("y", 0) or 0), int(tb.get("w", 0) or 0), int(tb.get("h", 0) or 0)
            if tw > 10 and th > 10:
                x1 = max(0, tx)
                y1 = max(0, ty)
                x2 = min(shot.width, tx + tw)
                y2 = min(shot.height, ty + th)
            else:
                inv = self.config.get("inventory", {}) or {}
                inv_x1 = int(inv.get("x1", wx))
                inv_x2 = int(inv.get("x2", wx + 200))
                x1 = max(0, min(wx - 35, inv_x1 - 20))
                y1 = max(0, wy + 15)
                x2 = min(shot.width, max(wx + 200, inv_x2 + 25))
                y2 = min(shot.height, wy + 225)
            if x2 > x1 and y2 > y1:
                tooltip_img = shot.crop((x1, y1, x2, y2))

        self.input.move_to(max(5, wx - 40), max(5, wy - 40), smooth=False)
        return tooltip_img

    def _evaluate_and_repair_durability(self, tooltip_img: Optional[Image.Image], dur_cfg: Dict) -> Optional[Dict[str, int]]:
        """Runs OCR on weapon tooltip crop and triggers repair key if durability <= threshold."""
        threshold = int(dur_cfg.get("threshold", 5) or 0)
        repair_key = str(dur_cfg.get("repair_key", "8")).strip().lower() or "8"
        dur = self.ocr.read_durability(tooltip_img) if tooltip_img is not None else None
        self.last_durability_reading = dur
        if dur is None:
            eng = getattr(self.ocr, "last_ocr_engine", "None")
            raw_snip = (getattr(self.ocr, "last_ocr_text", "") or "").replace("\n", " | ")[:120]
            self.log(f"⚠️ [Durability] Angka durability (X / Y) tidak terbaca (Engine: {eng}, Text: '{raw_snip}').")
            return None

        cur_d, max_d = dur
        self.log(f"🔧 [Durability] Senjata: {cur_d}/{max_d} (Batas Repair: <= {threshold})")
        if cur_d <= threshold:
            self.log(f"🛠️ [Auto Repair] Durability {cur_d}/{max_d} <= {threshold}! Menekan key '{repair_key.upper()}'...")
            self.input.press_key(repair_key)
            self.repair_count += 1
            return {"cur": cur_d, "max": max_d, "repaired": 1}
        return {"cur": cur_d, "max": max_d, "repaired": 0}

    def check_repair_and_arrow(
        self,
        force: bool = False,
        check_durability: Optional[bool] = None,
        check_arrow: Optional[bool] = None,
        standalone: bool = False
    ) -> Dict[str, object]:
        """
        Issue #38 & #39 combined pass: opens Inventory once using a unified check interval,
        expands arrow packs if enabled/eligible, checks weapon durability tooltip, closes Inventory,
        then triggers repair key if needed.
        """
        dur_cfg = self.config.get("durability_guard", {}) or {}
        arr_cfg = self.config.get("arrow_expand", {}) or {}

        do_dur = bool(dur_cfg.get("enabled", False)) if check_durability is None else bool(check_durability)
        do_arr = bool(arr_cfg.get("enabled", False)) if check_arrow is None else bool(check_arrow)
        if standalone and not do_dur and not do_arr:
            do_dur = True
            do_arr = True

        result: Dict[str, object] = {"durability": None, "expanded": 0}
        if not do_dur and not do_arr:
            return result

        raw_iv = dur_cfg.get("check_interval_sec", arr_cfg.get("check_interval_sec", 60.0))
        if raw_iv in (None, "", 0):
            raw_iv = arr_cfg.get("check_interval_sec", 60.0)
        interval = max(5.0, float(raw_iv or 60.0))

        if not force and (time.time() - self._last_tools_check_time) < interval:
            return result

        with self._inv_action_lock:
            now_ts = time.time()
            if not force and (now_ts - self._last_tools_check_time) < interval:
                return result

            all_icons, active_packs = self._get_active_arrow_packs(arr_cfg) if do_arr else ([], [])
            if do_arr and not active_packs and force and not do_dur:
                self.log("⚠️ [Auto Expand Arrow] Tidak ada item arrow pack yang aktif.")
                return result
            if do_arr and not active_packs and not do_dur:
                self._last_tools_check_time = now_ts
                self._last_arrow_check_time = now_ts
                return result

            self._last_tools_check_time = now_ts
            if do_dur:
                self._last_durability_check_time = now_ts
            if do_arr:
                self._last_arrow_check_time = now_ts

            inv_key = str(dur_cfg.get("inventory_key") or arr_cfg.get("inventory_key") or "i").strip().lower() or "i"
            close_after = bool(arr_cfg.get("close_after_expand", True))

            prev_sk, prev_pot = self._pause_combat_controllers()
            opened_by_us = False
            tooltip_img = None
            try:
                if force:
                    self.wm.activate_window()
                    time.sleep(0.2)
                client_img, opened_by_us = self._ensure_inventory_open(inv_key)
                if client_img is None:
                    return result

                if do_arr and active_packs:
                    result["expanded"] = self._expand_arrow_in_inventory(
                        client_img, arr_cfg, all_icons, active_packs, force=force
                    )
                else:
                    self.update_inventory_slot_stats(client_img)

                if do_dur:
                    tooltip_img = self._capture_weapon_tooltip(dur_cfg)
            except Exception as e:
                self.log(f"⚠️ [Repair & Arrow] Error saat memeriksa Inventory: {e}")
            finally:
                if opened_by_us and (do_dur or close_after):
                    try:
                        self.input.press_key(inv_key)
                        time.sleep(0.2)
                    except Exception:
                        pass
                self._restore_combat_controllers(prev_sk, prev_pot)

            if do_dur:
                result["durability"] = self._evaluate_and_repair_durability(tooltip_img, dur_cfg)

            return result

    def check_and_repair_durability(self, force: bool = False) -> Optional[Dict[str, int]]:
        """Checks weapon tooltip 'Durability: X / Y' and presses repair key if <= threshold."""
        res = self.check_repair_and_arrow(force=force, check_durability=True, check_arrow=False)
        return res.get("durability")  # type: ignore[return-value]

    def check_and_expand_arrow(self, force: bool = False) -> int:
        """Checks Inventory empty slots and right-clicks matching arrow pack."""
        res = self.check_repair_and_arrow(force=force, check_durability=False, check_arrow=True)
        return int(res.get("expanded", 0) or 0)

    # =========================================================================
    # TASK 8: Auto Receive Trade Event GM (Standby Buff + OK + Item + TRADE — #49)
    # =========================================================================
    def _get_active_trade_items(self, t_cfg: Dict) -> Tuple[List, Dict[str, Dict], Set[str]]:
        """Returns ordered trade item icons, active metadata by stem, and disabled filenames."""
        trade_dir = self.config.trade_items_dir
        raw_icons = (
            self.matcher.list_image_files(trade_dir)
            if hasattr(self.matcher, "list_image_files")
            else list(trade_dir.glob("*.png")) + list(trade_dir.glob("*.jpg"))
        )
        raw_by_name = {p.name: p for p in raw_icons}
        ordered = []
        for fname in (t_cfg.get("item_order", []) or []):
            if fname in raw_by_name and raw_by_name[fname] not in ordered:
                ordered.append(raw_by_name[fname])
        for p in raw_icons:
            if p not in ordered:
                ordered.append(p)

        items_meta = t_cfg.get("items", {}) or {}
        active_by_stem: Dict[str, Dict] = {}
        excluded_names: Set[str] = set()
        for p in ordered:
            meta = items_meta.get(p.name, {})
            if bool(meta.get("enabled", True)):
                active_by_stem[p.stem] = meta
            else:
                excluded_names.add(p.name)
        return ordered, active_by_stem, excluded_names

    def _place_trade_exchange_items(
        self, client_img: Image.Image, t_cfg: Dict, active_by_stem: Dict[str, Dict], excluded_names: Set[str]
    ) -> int:
        """Selects/moves configured exchange item(s) from Inventory into the open Trade window."""
        inv = self.config.get("inventory", {}) or {}
        cols = max(1, int(inv.get("cols", 6) or 6))
        rows = max(1, int(inv.get("rows", 4) or 4))
        item_thresh = float(t_cfg.get("item_match_threshold", 0.65) or 0.65)
        max_items = max(1, int(t_cfg.get("items_per_trade", 1) or 1))
        confirm_enter = bool(t_cfg.get("auto_confirm_qty_enter", False))

        placed = 0
        for r in range(rows):
            for c in range(cols):
                if not self.is_running or placed >= max_items:
                    return placed
                slot_crop = self.get_inventory_slot_crop(client_img, c, r)
                if self.matcher.is_slot_empty(slot_crop):
                    continue
                is_match, item_stem, score = self.matcher.match_item_in_whitelist(
                    slot_crop,
                    whitelist_dir=self.config.trade_items_dir,
                    threshold=item_thresh,
                    excluded_names=excluded_names
                )
                if round(score, 2) >= round(item_thresh, 2) or score >= (item_thresh - 1e-4):
                    if item_stem in active_by_stem:
                        is_match = True
                if not is_match or item_stem not in active_by_stem:
                    continue

                cx, cy = self.get_inventory_slot_coords(c, r)
                slot_idx = (r * cols) + c + 1
                self.log(f"🎒 [Auto Trade] Memilih item '{item_stem}' di Slot #{slot_idx} [B:{r+1}, K:{c+1}] ({score:.2f})...")
                self.input.click(cx, cy, fast=True)
                time.sleep(0.18)

                if confirm_enter:
                    self.input.press_key("enter")
                    time.sleep(0.15)
                placed += 1
        return placed

    def _resolve_trade_ok_coords(
        self, client_img: Image.Image, t_cfg: Dict, thresh: float, msg_kind: str = "request"
    ) -> Optional[Tuple[int, int]]:
        """Finds Trade Message popup OK button ('requested a trade' or 'Confirm the trade?')."""
        if client_img is None:
            return None
        if hasattr(self.matcher, "detect_trade_dialog_ok"):
            hit = self.matcher.detect_trade_dialog_ok(client_img, msg_kind=msg_kind, threshold=thresh)
            if hit is not None:
                return int(hit[1]), int(hit[2])
        elif msg_kind in ("any", "request"):
            hit = self.matcher.detect_trade_request_popup(client_img, threshold=thresh)
            if hit is not None:
                return int(hit[0]), int(hit[1])

        ox = int(t_cfg.get("ok_btn_x", 0) or 0)
        oy = int(t_cfg.get("ok_btn_y", 0) or 0)
        if ox > 0 and oy > 0 and self.matcher.detect_death_popup(client_img) is None:
            msg_tpl = self.matcher.templates_dir / "popup_message_title.png"
            if msg_tpl.exists() and self.matcher._find_template_file(client_img, msg_tpl, threshold=max(0.64, thresh - 0.05), step=2) is not None:
                return ox, oy
        return None

    def _resolve_trade_button_coords(
        self, client_img: Image.Image, t_cfg: Dict, thresh: float, ok_recently_clicked: bool = False
    ) -> Optional[Tuple[int, int]]:
        """Locates TRADE button in open Trade window via template match or calibrated fallback coords."""
        if client_img is None:
            return None
        hit = self.matcher.detect_trade_button(client_img, threshold=thresh)
        if hit is not None:
            return int(hit[0]), int(hit[1])

        tx = int(t_cfg.get("trade_btn_x", 0) or 0)
        ty = int(t_cfg.get("trade_btn_y", 0) or 0)
        if tx > 0 and ty > 0:
            title_tpl = self.matcher.templates_dir / "trade_window_title.png"
            title_open = title_tpl.exists() and self.matcher._detect_tab_title_window(client_img, "trade_window_title.png", threshold=max(0.62, thresh - 0.05))
            if title_open or ok_recently_clicked:
                return tx, ty
        return None

    def run_auto_trade(self) -> int:
        """
        Issue #49: Standby for GM Trade event -> anti-sit periodic buff -> detect Trade message popup 'OK' ->
        optionally pick exchange item(s) from Inventory -> click 'TRADE' -> wait completion.
        """
        t_cfg = self.config.get("auto_trade", {}) or {}
        mode = str(t_cfg.get("mode", "receive_only") or "receive_only").lower()
        anti_sit = bool(t_cfg.get("anti_sit_enabled", True))
        buff_key = str(t_cfg.get("buff_key", "1") or "").strip().lower()
        buff_interval = max(3.0, float(t_cfg.get("buff_interval_sec", 20.0) or 20.0))
        continuous = bool(t_cfg.get("continuous_loop", True))
        thresh = float(t_cfg.get("match_threshold", 0.70) or 0.70)

        all_icons, active_by_stem, excluded_names = self._get_active_trade_items(t_cfg)
        if mode == "exchange_item" and not active_by_stem:
            self.log("⚠️ [Auto Trade] Mode 'Tukar Item Event' aktif tetapi belum ada item aktif di daftar Trade. Tambahkan item dulu!")
            return 0

        self.is_running = True
        self.input.reset_abort()
        self.reset_exp_guard()
        mode_lbl = "Tukar Item Event" if mode == "exchange_item" else "Terima Item Saja"
        self.log(
            f"🤝 Memulai AUTO RECEIVE TRADE (Mode: {mode_lbl} | Anti-Duduk: "
            f"{f'ON ({buff_key.upper()} tiap {buff_interval:.0f}s)' if (anti_sit and buff_key) else 'OFF'} | "
            f"{'Berkelanjutan' if continuous else '1x Saja'})."
        )

        self.wm.activate_window()
        time.sleep(0.2)

        trades_done = 0
        trade_handled = False
        ok_clicked_at = 0.0
        confirm_clicked_at = 0.0
        last_buff_time = time.time() if (anti_sit and buff_key) else 0.0
        trade_tpl_exists = (
            (self.matcher.templates_dir / "btn_trade.png").exists()
            or (self.matcher.templates_dir / "trade_window_title.png").exists()
        )

        try:
            while self.is_running:
                if not self._wait_if_paused():
                    break

                client_img = self.screen.capture_client(force_refresh=True)
                if client_img is None:
                    time.sleep(0.25)
                    continue

                if self.matcher.detect_death_popup(client_img):
                    self.log("🛑 [Auto Trade] Popup mati terdeteksi! Menghentikan makro demi keamanan.")
                    self.is_running = False
                    if self.on_death_callback:
                        self.on_death_callback()
                    break

                if self.check_exp_guard(client_img=client_img):
                    break

                now = time.time()
                ok_recent = (ok_clicked_at > 0.0) and ((now - ok_clicked_at) <= 6.0)
                trade_open = self.matcher.detect_trade_window_open(client_img, threshold=max(0.60, thresh - 0.04))
                if not trade_open and ok_recent and not trade_tpl_exists and int(t_cfg.get("trade_btn_x", 0) or 0) > 0:
                    trade_open = True

                # Step 4 (#49): Wait & accept final 'Confirm the trade?' -> OK once Trade was clicked
                if trade_handled:
                    confirm_coords = self._resolve_trade_ok_coords(client_img, t_cfg, thresh, msg_kind="confirm")
                    if confirm_coords is not None:
                        if (now - confirm_clicked_at) >= 1.5:
                            cx, cy = confirm_coords
                            self.input.click(cx, cy, fast=True)
                            confirm_clicked_at = time.time()
                            self.log(f"✅ [Auto Trade] Popup 'Confirm the trade?' terdeteksi -> Klik OK di ({cx}, {cy})!")
                            time.sleep(0.35)
                        else:
                            time.sleep(0.2)
                        continue

                    if not trade_open:
                        trades_done += 1
                        trade_handled = False
                        confirm_clicked_at = 0.0
                        self.log(f"🎉 [Auto Trade] Trade #{trades_done} selesai!")
                        if not continuous:
                            return trades_done
                        continue

                    time.sleep(0.25)
                    continue

                if trade_open:
                    if mode == "exchange_item":
                        time.sleep(0.2)
                        fresh_img = self.screen.capture_client(force_refresh=True) or client_img
                        placed = self._place_trade_exchange_items(fresh_img, t_cfg, active_by_stem, excluded_names)
                        if placed <= 0:
                            self.log("⚠️ [Auto Trade] Item pertukaran tidak ditemukan di Inventory! Menghentikan untuk mencegah trade kosong.")
                            break
                        time.sleep(0.25)

                    t_btn = self._resolve_trade_button_coords(client_img, t_cfg, thresh, ok_recently_clicked=ok_recent)
                    if t_btn is not None:
                        tx, ty = t_btn
                        self.input.click(tx, ty, fast=True)
                        self.log(f"✅ [Auto Trade] Jendela Trade terbuka -> Klik TRADE di ({tx}, {ty}). Menunggu 'Confirm the trade?'...")
                        trade_handled = True
                        ok_clicked_at = 0.0
                        confirm_clicked_at = 0.0
                    else:
                        self.log("⚠️ [Auto Trade] Jendela Trade terbuka, tetapi tombol TRADE belum terdeteksi/terkalibrasi.")
                        time.sleep(0.5)
                    time.sleep(0.3)
                    continue

                # Step 2 (#49): Cek popup permintaan trade ('<Nama> requested a trade' -> 'OK')
                ok_coords = self._resolve_trade_ok_coords(client_img, t_cfg, thresh, msg_kind="request")
                if ok_coords is not None and (now - ok_clicked_at) >= 2.0:
                    ox, oy = ok_coords
                    self.input.click(ox, oy, fast=True)
                    ok_clicked_at = time.time()
                    self.log(f"🤝 [Auto Trade] Permintaan Trade terdeteksi -> Klik OK di ({ox}, {oy}).")
                    time.sleep(0.45)
                    continue

                # Step 1 (#49): Anti-duduk periodic buff skill while standby waiting for GM turn
                if anti_sit and buff_key and (now - last_buff_time) >= buff_interval:
                    self.input.press_key(buff_key)
                    last_buff_time = now
                    self.log(f"🛡️ [Auto Trade] Menekan buff '{buff_key.upper()}' (anti-duduk tiap {buff_interval:.0f}s).")

                time.sleep(0.25)

            return trades_done
        except InterruptedError:
            self.log("Auto Receive Trade dihentikan oleh user.")
            return trades_done
        except Exception as e:
            self.log(f"⚠️ Error pada Auto Receive Trade: {e}")
            return trades_done
        finally:
            self.is_running = False
