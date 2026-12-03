"""
Modern GUI for Tantra Farmer Macro.
Includes:
1. Dashboard & Automation Runner
2. Visual Area Selection (Select Area for Inventory 48 slots, Storage 128 slots, and Merchant)
3. Slot Inspector (Visual 48/128 grid showing empty vs occupied slots with live test)
4. Whitelist Item Manager (FR-5)
5. Speed and Delay Configuration (NFR-1)
"""

import math
import os
import sys
import tempfile
import threading
import time
import webbrowser
import zipfile
from collections import deque
from pathlib import Path
from typing import Optional, Tuple, Dict, Any, List, Callable
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import customtkinter as ctk
from PIL import Image, ImageTk, ImageDraw

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

from config import Config, APP_VERSION
from updater import check_for_updates, download_update, apply_update_and_restart
from window_manager import WindowManager
from screen import ScreenCapture
from input_controller import InputController
from template_matcher import TemplateMatcher
from ocr_engine import OCREngine
from farmer_bot import FarmerBot
from area_selector import AreaSelectorWindow
from auth import verify_password, hash_password
from pot_controller import PotController, DEFAULT_POT_CONFIG
from skill_controller import SkillController, DEFAULT_SKILL_CONFIG, trim_slot_border, parse_slot_info

try:
    import keyboard
    HAS_KEYBOARD = True
except ImportError:
    HAS_KEYBOARD = False


# =============================================================================
# Modern Smooth Anti-Aliased Graphics Cache
# =============================================================================
_ROUNDED_IMAGE_CACHE = {}

def get_rounded_rect_image(width, height, radius, fill_color, bg_color, border_color=None, border_width=1):
    key = (width, height, radius, fill_color, bg_color, border_color, border_width)
    if key in _ROUNDED_IMAGE_CACHE:
        return _ROUNDED_IMAGE_CACHE[key]

    scale = 3
    sw, sh, sr = max(1, int(width * scale)), max(1, int(height * scale)), max(1, int(radius * scale))
    sbw = max(1, int(border_width * scale)) if border_color else 0

    img = Image.new("RGBA", (sw, sh), bg_color)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        [0, 0, sw - 1, sh - 1],
        radius=sr,
        fill=fill_color,
        outline=border_color if border_color else None,
        width=sbw
    )
    result = img.resize((width, height), Image.Resampling.LANCZOS)
    try:
        tk_img = ImageTk.PhotoImage(result)
        _ROUNDED_IMAGE_CACHE[key] = tk_img
        return tk_img
    except Exception:
        return None

def get_circle_image(size, fill_color, border_color=None, border_width=1):
    key = ("circle", size, fill_color, border_color, border_width)
    if key in _ROUNDED_IMAGE_CACHE:
        return _ROUNDED_IMAGE_CACHE[key]

    scale = 3
    s = max(1, int(size * scale))
    sbw = max(1, int(border_width * scale)) if border_color else 0

    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse(
        [0, 0, s - 1, s - 1],
        fill=fill_color,
        outline=border_color if border_color else None,
        width=sbw
    )
    result = img.resize((size, size), Image.Resampling.LANCZOS)
    try:
        tk_img = ImageTk.PhotoImage(result)
        _ROUNDED_IMAGE_CACHE[key] = tk_img
        return tk_img
    except Exception:
        return None


class ModernProgressBar(tk.Canvas):
    """
    Modern anti-aliased HUD Progress Bar with rounded pill ends,
    glowing fill, dark track, and centered bold text overlay.
    """
    def __init__(self, parent, width=280, height=22, bg="#0B0E14",
                 track_color="#0B0E14", fill_color="#2ea043",
                 border_color="#1F2937", text_color="#ffffff", **kwargs):
        super().__init__(parent, width=width, height=height, bg=bg, highlightthickness=0, bd=0, **kwargs)
        self.bar_width = width
        self.bar_height = height
        self.parent_bg = bg
        self.track_color = track_color
        self.fill_color = fill_color
        self.border_color = border_color
        self.text_color = text_color
        self._progress = 0.0
        self._overlay_text = "0.0%"
        self._is_hp = False
        self.bind("<Configure>", self._on_resize)
        self._draw_bar()

    def _on_resize(self, event):
        if event.width > 20 and event.height > 6:
            self.bar_width = event.width
            self.bar_height = event.height
            self._draw_bar()

    def set_value(self, pct: float, text: str = None, is_hp: bool = False):
        self._progress = max(0.0, min(100.0, float(pct)))
        self._is_hp = is_hp
        if text is not None:
            self._overlay_text = text
        else:
            self._overlay_text = f"{self._progress:.1f}%"
        self._draw_bar()

    def _draw_pill(self, x1, y1, x2, y2, fill, outline="", width=1):
        if x2 <= x1 + 2:
            return
        h = y2 - y1
        r = max(2, h // 2)
        if x2 - x1 < 2 * r:
            r = max(2, (x2 - x1) // 2)

        self.create_arc(x1, y1, x1 + 2*r, y1 + 2*r, start=90, extent=180, fill=fill, outline=outline, width=width)
        self.create_arc(x2 - 2*r, y1, x2, y1 + 2*r, start=270, extent=180, fill=fill, outline=outline, width=width)
        self.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline=outline, width=0)
        if outline:
            self.create_line(x1 + r, y1, x2 - r, y1, fill=outline, width=width)
            self.create_line(x1 + r, y2, x2 - r, y2, fill=outline, width=width)

    def _draw_bar(self):
        self.delete("all")
        w = max(20, self.bar_width)
        h = max(6, self.bar_height)

        # 1. Background Track
        track_img = get_rounded_rect_image(w, h, h // 2, self.track_color, self.parent_bg, border_color=self.border_color, border_width=1)
        if track_img:
            self.create_image(0, 0, anchor="nw", image=track_img)
        else:
            self._draw_pill(1, 1, w - 1, h - 1, fill=self.track_color, outline=self.border_color, width=1)

        # 2. Fill Bar
        if self._progress > 0.5:
            fill_w = max(h, int((w - 2) * (self._progress / 100.0)))
            fill_w = min(w - 2, fill_w)

            cur_fill = self.fill_color
            if self._is_hp:
                if self._progress <= 30.0:
                    cur_fill = "#f85149"  # Critical red
                elif self._progress <= 50.0:
                    cur_fill = "#d29922"  # Warning gold
                else:
                    cur_fill = "#2ea043"  # Healthy emerald

            fill_img = get_rounded_rect_image(fill_w, h - 2, (h - 2) // 2, cur_fill, self.track_color)
            if fill_img:
                self.create_image(1, 1, anchor="nw", image=fill_img)
            else:
                self._draw_pill(2, 2, fill_w, h - 2, fill=cur_fill, outline="")

        # 3. Text Overlay
        self.create_text(w // 2, h // 2, text=self._overlay_text, fill=self.text_color,
                         font=("Segoe UI", 9, "bold"))


class ModernSwitch(tk.Canvas):
    """
    Modern iOS / Fluent style Toggle Switch (44x22px).
    Features 3x supersampled anti-aliased pill track, smooth gliding animation (100ms),
    and zero pixel noise.
    """
    def __init__(self, parent, variable=None, command=None, bg="#131822",
                 on_color="#238636", off_color="#1F2937", knob_color="#ffffff", **kwargs):
        super().__init__(parent, width=44, height=22, bg=bg, highlightthickness=0, bd=0, **kwargs)
        self.variable = variable
        self.command = command
        self.bg_color = bg
        self.on_color = on_color
        self.off_color = off_color
        self.knob_color = knob_color

        self.sw_width = 44
        self.sw_height = 22
        self.knob_size = 16
        self.min_x = 11  # Left knob center
        self.max_x = 33  # Right knob center

        is_init_on = bool(self.variable.get()) if self.variable is not None else False
        self._current_x = self.max_x if is_init_on else self.min_x
        self._anim_timer = None

        # Build initial canvas elements
        self._track_item = self.create_image(0, 0, anchor="nw", tags="track")
        self._knob_item = self.create_image(self._current_x, self.sw_height // 2, anchor="center", tags="knob")

        self.bind("<Button-1>", self._on_click)
        self._update_graphics(animate=False)

        if self.variable is not None:
            try:
                self.variable.trace_add("write", lambda *args: self._on_variable_changed())
            except Exception:
                pass

    def _on_variable_changed(self):
        is_on = bool(self.variable.get()) if self.variable is not None else False
        target_x = self.max_x if is_on else self.min_x
        if target_x != self._current_x:
            self._update_graphics(animate=True)
        else:
            self._update_graphics(animate=False)

    def _on_click(self, event=None):
        if self.variable is not None:
            new_val = not bool(self.variable.get())
            self.variable.set(new_val)
        if self.command:
            try:
                self.command()
            except Exception:
                pass

    def _update_graphics(self, animate=True):
        is_on = bool(self.variable.get()) if self.variable is not None else False
        target_x = self.max_x if is_on else self.min_x
        track_color = self.on_color if is_on else self.off_color
        border_color = "#2ea043" if is_on else "#484f58"

        track_img = get_rounded_rect_image(
            self.sw_width, self.sw_height, self.sw_height // 2,
            track_color, self.bg_color, border_color=border_color, border_width=1
        )
        if track_img:
            self.itemconfig(self._track_item, image=track_img)

        knob_img = get_circle_image(self.knob_size, self.knob_color, border_color="#d0d7de", border_width=1)
        if knob_img:
            self.itemconfig(self._knob_item, image=knob_img)

        if not animate:
            if self._anim_timer:
                self.after_cancel(self._anim_timer)
                self._anim_timer = None
            self._current_x = target_x
            self.coords(self._knob_item, self._current_x, self.sw_height // 2)
        else:
            self._start_animation(target_x)

    def _start_animation(self, target_x):
        if self._anim_timer:
            self.after_cancel(self._anim_timer)
            self._anim_timer = None

        start_x = self._current_x
        total_steps = 7

        def step_anim(step=1):
            if step <= total_steps:
                t = step / total_steps
                ease = 1 - (1 - t) * (1 - t)
                curr = start_x + (target_x - start_x) * ease
                self._current_x = curr
                self.coords(self._knob_item, curr, self.sw_height // 2)
                self._anim_timer = self.after(14, lambda: step_anim(step + 1))
            else:
                self._current_x = target_x
                self.coords(self._knob_item, target_x, self.sw_height // 2)
                self._anim_timer = None

        step_anim(1)


class ModernButton(tk.Canvas):
    """
    Modern Anti-Aliased Rounded Button.
    Features smooth rounded corners (corner_radius), hover brightness shift,
    active pressed state, and crisp centered bold text.
    Drop-in compatible with tk.Button (supports config(state=...), config(text=...), cget).
    """
    def __init__(self, parent, text="", command=None, bg="#131822",
                 btn_bg="#238636", hover_bg="#2ea043", active_bg="#1f6feb",
                 fg="#ffffff", font=("Segoe UI", 9, "bold"),
                 corner_radius=6, height=32, width=None, padx=12, **kwargs):
        self.btn_text = text
        self.command = command
        self.parent_bg = bg
        self.normal_bg = btn_bg
        self.hover_bg = hover_bg
        self.active_bg = active_bg
        self.text_fg = fg
        self.text_font = font
        self.corner_radius = corner_radius
        self.btn_height = height
        self._state = tk.NORMAL

        if width is None:
            font_size = font[1] if len(font) > 1 and isinstance(font[1], int) else 9
            char_w = max(6, int(font_size * 0.75))
            calc_w = max(50, len(text) * char_w + padx * 2)
            self.btn_width = calc_w
        else:
            self.btn_width = width

        super().__init__(parent, width=self.btn_width, height=self.btn_height,
                         bg=self.parent_bg, highlightthickness=0, bd=0, **kwargs)

        self._current_state = "normal"
        self._render_images()

        self._bg_item = self.create_image(0, 0, anchor="nw", image=self._img_normal)
        self._txt_item = self.create_text(
            self.btn_width // 2, self.btn_height // 2,
            text=self.btn_text, fill=self.text_fg, font=self.text_font
        )

        self.bind("<Configure>", self._on_resize)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)

    def _render_images(self):
        w, h, r = self.btn_width, self.btn_height, self.corner_radius
        self._img_normal = get_rounded_rect_image(w, h, r, self.normal_bg, self.parent_bg)
        self._img_hover = get_rounded_rect_image(w, h, r, self.hover_bg, self.parent_bg)
        self._img_active = get_rounded_rect_image(w, h, r, self.active_bg, self.parent_bg)
        self._img_disabled = get_rounded_rect_image(w, h, r, "#1A2230", self.parent_bg, border_color="#1F2937")

    def _on_resize(self, event):
        if event.width > 20 and event.height > 10:
            if event.width != self.btn_width or event.height != self.btn_height:
                self.btn_width = event.width
                self.btn_height = event.height
                self._render_images()
                self._apply_current_state()
                self.coords(self._txt_item, self.btn_width // 2, self.btn_height // 2)

    def _apply_current_state(self):
        if self._state == tk.DISABLED:
            if self._img_disabled:
                self.itemconfig(self._bg_item, image=self._img_disabled)
            self.itemconfig(self._txt_item, fill="#6e7681")
        elif self._current_state == "hover":
            if self._img_hover:
                self.itemconfig(self._bg_item, image=self._img_hover)
            self.itemconfig(self._txt_item, fill=self.text_fg)
        elif self._current_state == "active":
            if self._img_active:
                self.itemconfig(self._bg_item, image=self._img_active)
            self.itemconfig(self._txt_item, fill=self.text_fg)
        else:
            if self._img_normal:
                self.itemconfig(self._bg_item, image=self._img_normal)
            self.itemconfig(self._txt_item, fill=self.text_fg)

    def _on_enter(self, e):
        if self._state != tk.DISABLED:
            self._current_state = "hover"
            self._apply_current_state()

    def _on_leave(self, e):
        if self._state != tk.DISABLED:
            self._current_state = "normal"
            self._apply_current_state()

    def _on_press(self, e):
        if self._state != tk.DISABLED:
            self._current_state = "active"
            self._apply_current_state()

    def _on_release(self, e):
        if self._state != tk.DISABLED:
            self._current_state = "hover"
            self._apply_current_state()
            if self.command:
                try:
                    self.command()
                except Exception:
                    pass

    def config(self, **kwargs):
        self.configure(**kwargs)

    def configure(self, **kwargs):
        if "text" in kwargs:
            self.btn_text = kwargs["text"]
            self.itemconfig(self._txt_item, text=self.btn_text)
        if "state" in kwargs:
            self._state = kwargs["state"]
            self._apply_current_state()
        if "bg" in kwargs:
            self.normal_bg = kwargs["bg"]
            self._render_images()
            self._apply_current_state()
        if "fg" in kwargs:
            self.text_fg = kwargs["fg"]
            self.itemconfig(self._txt_item, fill=self.text_fg)

    def cget(self, key):
        if key == "state":
            return self._state
        if key == "text":
            return self.btn_text
        return super().cget(key)


class FarmerGUI(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color="#0B0E14")
        self.config = Config("config.json")
        self.worker_thread = None
        self.current_running_task_name = ""
        self._pulse_timer = None
        self._pulse_state = 0
        self.current_tab = "dashboard"

        # Start in compact login mode
        self.title(f"🔐 Keamanan Akses - Tantra Farmer {APP_VERSION}")
        self.geometry("440x320")
        self.resizable(False, False)
        self._center_window(440, 320)
        self._enable_dark_title_bar()

        # Build Login UI
        self._build_login_screen()

    def _enable_dark_title_bar(self, target_win=None):
        """Forces Windows 10/11 DWM (Desktop Window Manager) to render the window title bar in dark mode."""
        if sys.platform != "win32":
            return
        try:
            import ctypes
            win = target_win if target_win is not None else self
            win.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
            if not hwnd:
                hwnd = win.winfo_id()

            # DWMWA_USE_IMMERSIVE_DARK_MODE: 20 (Windows 10 20H1+ and Windows 11), 19 (Windows 10 1809+)
            DWMWA_USE_IMMERSIVE_DARK_MODE = 20
            DWMWA_USE_IMMERSIVE_DARK_MODE_OLD = 19
            DWMWA_CAPTION_COLOR = 35
            DWMWA_TEXT_COLOR = 36

            value = ctypes.c_int(1)
            res = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(value), ctypes.sizeof(value)
            )
            if res != 0:
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE_OLD, ctypes.byref(value), ctypes.sizeof(value)
                )

            # Windows 11 build 22000+: set matching Obsidian background #0B0E14 (COLORREF 0x00BBGGRR) and text color
            caption_color = ctypes.c_int(0x00140E0B)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, DWMWA_CAPTION_COLOR, ctypes.byref(caption_color), ctypes.sizeof(caption_color)
            )
            text_color = ctypes.c_int(0x00F6F4F3)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, DWMWA_TEXT_COLOR, ctypes.byref(text_color), ctypes.sizeof(text_color)
            )
        except Exception:
            pass

    def show_toast(self, message: str, level: str = "success", duration_ms: int = 2500):
        """
        Displays a floating in-app notification banner at the bottom center of the window.
        Levels: 'success', 'info', 'warning', 'error'.
        """
        colors = {
            "success": ("#10B981", "✓", "#10B981"),
            "info": ("#3B82F6", "ℹ", "#3B82F6"),
            "warning": ("#F59E0B", "⚠️", "#F59E0B"),
            "error": ("#EF4444", "✕", "#EF4444")
        }
        border_col, icon, text_col = colors.get(level, ("#3B82F6", "ℹ", "#3B82F6"))

        toast = ctk.CTkFrame(
            self,
            fg_color="#131822",
            corner_radius=8,
            border_width=1,
            border_color=border_col
        )
        ctk.CTkLabel(toast, text=icon, font=("Segoe UI", 12, "bold"), text_color=text_col).pack(side=tk.LEFT, padx=(12, 6), pady=6)
        ctk.CTkLabel(toast, text=message, font=("Segoe UI", 11, "bold"), text_color="#F3F4F6").pack(side=tk.LEFT, padx=(0, 12), pady=6)

        toast.place(relx=0.5, rely=0.92, anchor=tk.CENTER)
        toast.lift()

        def _dismiss():
            try:
                toast.destroy()
            except Exception:
                pass

        self.after(duration_ms, _dismiss)

    def _bind_hover_effect(self, btn, normal_bg: str, hover_bg: str):
        """Binds mouse enter and leave events for subtle modern hover feedback."""
        def on_enter(e):
            try:
                if str(btn.cget("state")) != "disabled":
                    btn.config(bg=hover_bg)
            except Exception:
                pass

        def on_leave(e):
            try:
                if str(btn.cget("state")) != "disabled":
                    btn.config(bg=normal_bg)
            except Exception:
                pass

        btn.bind("<Enter>", on_enter)
        btn.bind("<Leave>", on_leave)

    def _center_window(self, width, height):
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = max(0, (sw - width) // 2)
        y = max(0, (sh - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _build_login_screen(self):
        self.configure(fg_color="#0B0E14")
        self.frame_login = ctk.CTkFrame(self, fg_color="#0B0E14", corner_radius=0)
        self.frame_login.pack(fill=tk.BOTH, expand=True, padx=20, pady=18)

        card = ctk.CTkFrame(
            self.frame_login,
            fg_color="#131822",
            corner_radius=12,
            border_width=1,
            border_color="#1F2937"
        )
        card.pack(fill=tk.BOTH, expand=True)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill=tk.BOTH, expand=True, padx=22, pady=18)

        ctk.CTkLabel(
            inner,
            text="🔒 TANTRA FARMER MACRO",
            font=("Segoe UI", 16, "bold"),
            text_color="#F3F4F6"
        ).pack(anchor=tk.CENTER, pady=(0, 2))

        ctk.CTkLabel(
            inner,
            text="Sistem Otomasi & Manajemen Inventaris",
            font=("Segoe UI", 11),
            text_color="#9CA3AF"
        ).pack(anchor=tk.CENTER, pady=(0, 14))

        ctk.CTkLabel(
            inner,
            text="Masukkan password akses untuk melanjutkan:",
            font=("Segoe UI", 11),
            text_color="#D1D5DB"
        ).pack(anchor=tk.W, pady=(0, 6))

        frame_input = ctk.CTkFrame(inner, fg_color="transparent")
        frame_input.pack(fill=tk.X, pady=(0, 6))

        self.var_login_pwd = tk.StringVar()
        self.show_login_pwd = False

        self.entry_login_pwd = ctk.CTkEntry(
            frame_input,
            textvariable=self.var_login_pwd,
            show="●",
            font=("Segoe UI", 13),
            fg_color="#0B0E14",
            border_color="#1F2937",
            border_width=1,
            text_color="#F3F4F6",
            corner_radius=8,
            height=36
        )
        self.entry_login_pwd.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        self.entry_login_pwd.bind("<Return>", lambda e: self._attempt_login())

        self.btn_eye = ctk.CTkButton(
            frame_input,
            text="👁",
            font=("Segoe UI", 13),
            fg_color="#1A2230",
            hover_color="#242F42",
            border_width=1,
            border_color="#1F2937",
            text_color="#D1D5DB",
            corner_radius=8,
            width=40,
            height=36,
            command=self._toggle_show_pwd
        )
        self.btn_eye.pack(side=tk.RIGHT)

        self.lbl_login_status = ctk.CTkLabel(
            inner,
            text="",
            font=("Segoe UI", 11, "bold"),
            text_color="#EF4444"
        )
        self.lbl_login_status.pack(anchor=tk.CENTER, pady=(2, 10))

        frame_btns = ctk.CTkFrame(inner, fg_color="transparent")
        frame_btns.pack(fill=tk.X, pady=(4, 0))

        ctk.CTkButton(
            frame_btns,
            text="Keluar",
            font=("Segoe UI", 12, "bold"),
            fg_color="#1A2230",
            hover_color="#242F42",
            border_width=1,
            border_color="#1F2937",
            text_color="#9CA3AF",
            corner_radius=8,
            height=36,
            width=96,
            command=self.destroy
        ).pack(side=tk.LEFT)

        ctk.CTkButton(
            frame_btns,
            text="Masuk",
            font=("Segoe UI", 12, "bold"),
            fg_color="#10B981",
            hover_color="#059669",
            text_color="#FFFFFF",
            corner_radius=8,
            height=36,
            width=120,
            command=self._attempt_login
        ).pack(side=tk.RIGHT)

        self.after(50, lambda: self.entry_login_pwd.focus_set())

    def _toggle_show_pwd(self):
        self.show_login_pwd = not self.show_login_pwd
        if self.show_login_pwd:
            self.entry_login_pwd.configure(show="")
            self.btn_eye.configure(text="🙈")
        else:
            self.entry_login_pwd.configure(show="●")
            self.btn_eye.configure(text="👁")

    def _attempt_login(self):
        entered = self.var_login_pwd.get()
        stored_hash = self.config.get("security", "password_hash", None)
        if verify_password(entered, stored_hash):
            self.lbl_login_status.configure(text="✓ Akses Diterima!", text_color="#10B981")
            self.after(50, self._unlock_app)
        else:
            self.lbl_login_status.configure(text="❌ Password salah! Akses ditolak.", text_color="#EF4444")
            self.entry_login_pwd.delete(0, tk.END)
            self.entry_login_pwd.focus_set()

    def _unlock_app(self):
        self.withdraw()
        self.frame_login.destroy()

        # Switch to main dashboard in a single hidden layout pass before mapping
        self.title(f"Tantra Farmer Macro {APP_VERSION}")
        self.is_compact_mode = bool(self.config.get("ui", "compact_mode", False))
        self.is_character_dead = False
        self.resizable(True, True)

        # Apply dark theme styling
        self._setup_styles()

        # Initialize core components
        self.wm = WindowManager(self.config)
        self.screen = ScreenCapture(self.wm, self.config)
        self.input = InputController(self.wm, self.config)
        self.matcher = TemplateMatcher(self.config)
        self.ocr = OCREngine(self.config)
        self.bot = FarmerBot(self.wm, self.screen, self.input, self.matcher, self.ocr, self.config)
        self.bot.log_callback = self.append_log
        self.bot.on_death_callback = self._on_character_death
        self.bot.on_exp_limit_callback = self._on_exp_limit_reached
        self.is_exp_limit_stopped = False

        # Initialize responsive collections for compact/normal mode
        self._mode_radiobuttons = []
        self._responsive_labels = []
        self._responsive_checkbuttons = []

        # Build ONLY essential frame + Dashboard immediately
        self._build_header()
        self._build_sidebar_and_content()
        self._build_footer()

        # Single geometry & compact/normal calculation before revealing window
        self._apply_compact_mode(self.is_compact_mode, log_switch=False, center_normal=True)
        self._enable_dark_title_bar()
        self.deiconify()

        # Start Dashboard live pot/session status loop and defer non-visual OS hooks
        self._start_pot_status_loop()
        self.after(200, self._setup_hotkeys)
        self.after(400, self._auto_detect_game_window)
        self.after(1200, lambda: self._check_update_in_background(silent=True))
        self.after(700, self._check_temp_environment)

    def _check_temp_environment(self):
        if not getattr(sys, "frozen", False):
            return

        exe_path = Path(sys.executable).resolve()
        path_str = str(exe_path).lower()
        temp_dir = os.environ.get("TEMP", "").lower()
        tmp_dir = os.environ.get("TMP", "").lower()

        is_in_temp = (
            (temp_dir and temp_dir in path_str)
            or (tmp_dir and tmp_dir in path_str)
            or "\\appdata\\local\\temp\\" in path_str
            or "temp1_" in path_str
        )

        if is_in_temp:
            messagebox.showwarning(
                "Peringatan: Jalankan dari Folder Ekstrak",
                "Aplikasi terdeteksi berjalan langsung dari dalam folder sementara atau preview ZIP.\n\n"
                "Agar pengaturan dan auto-update dapat tersimpan secara permanen,\n"
                "silakan ekstrak seluruh isi file ZIP ke folder tetap (seperti Desktop atau Folder Game) "
                "sebelum menjalankan makro."
            )

    def _auto_detect_game_window(self):
        found = self.wm.find_window()
        if found:
            origin_x, origin_y, w, h = self.wm.client_rect or (0, 0, 0, 0)
            self.append_log(f"Game terhubung: '{self.wm.window_title}' ({w}x{h})")
        else:
            self.append_log("Jendela game belum terdeteksi otomatis. Silakan buka game atau pilih jendela di tombol 'Cek Jendela Game'.")

    def _setup_styles(self):
        self.configure(fg_color="#0B0E14")
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        bg_main = "#0B0E14"
        bg_card = "#131822"
        fg_white = "#F3F4F6"
        accent_blue = "#3B82F6"

        style.configure("TNotebook", background=bg_main, borderwidth=0)
        style.configure("TNotebook.Tab", background="#1A2230", foreground=fg_white, padding=[12, 6], font=("Segoe UI", 10, "bold"))
        style.map("TNotebook.Tab", background=[("selected", accent_blue)], foreground=[("selected", "#ffffff")])

        style.configure("Card.TFrame", background=bg_card, relief="flat")
        style.configure("TLabel", background=bg_card, foreground=fg_white, font=("Segoe UI", 10))
        style.configure("Title.TLabel", background=bg_card, foreground="#3B82F6", font=("Segoe UI", 12, "bold"))

        # Dark Scrollbar Styling
        style.configure(
            "Vertical.TScrollbar",
            background="#1F2937",
            troughcolor="#0B0E14",
            bordercolor="#0B0E14",
            arrowcolor="#9CA3AF",
            relief="flat",
            borderwidth=0
        )
        style.map(
            "Vertical.TScrollbar",
            background=[("active", "#374151"), ("pressed", "#3B82F6")]
        )

        # Dark Combobox Styling
        style.configure(
            "TCombobox",
            background="#1A2230",
            fieldbackground="#0B0E14",
            foreground="#F3F4F6",
            darkcolor="#1F2937",
            lightcolor="#1F2937",
            bordercolor="#1F2937",
            arrowcolor="#9CA3AF",
            selectbackground="#3B82F6",
            selectforeground="#ffffff",
            relief="flat"
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", "#0B0E14")],
            foreground=[("readonly", "#F3F4F6")],
            background=[("active", "#242F42"), ("pressed", "#3B82F6")],
            arrowcolor=[("active", "#ffffff")]
        )
        self.option_add("*TCombobox*Listbox.background", "#131822")
        self.option_add("*TCombobox*Listbox.foreground", "#F3F4F6")
        self.option_add("*TCombobox*Listbox.selectBackground", "#3B82F6")
        self.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        self.option_add("*TCombobox*Listbox.font", ("Segoe UI", 9))

    def _create_scrollable_container(self, parent, bg="#131822"):
        """
        Creates a vertical scrollable container inside parent with mousewheel support.
        Returns (outer_container, scrollable_content_frame).
        """
        outer = tk.Frame(parent, bg=bg)
        outer.pack(fill=tk.BOTH, expand=True)

        canvas = tk.Canvas(outer, bg=bg, highlightthickness=0, bd=0)
        scrollbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview, style="Vertical.TScrollbar")
        inner = tk.Frame(canvas, bg=bg)

        inner_window = canvas.create_window((0, 0), window=inner, anchor="nw")

        def _on_inner_configure(event):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def _on_canvas_configure(event):
            canvas.itemconfig(inner_window, width=event.width)

        inner.bind("<Configure>", _on_inner_configure)
        canvas.bind("<Configure>", _on_canvas_configure)
        canvas.configure(yscrollcommand=scrollbar.set)

        def _on_mousewheel(event):
            if event.delta:
                canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        def _bind_mousewheel(event):
            canvas.bind_all("<MouseWheel>", _on_mousewheel)
            canvas.bind_all("<Button-4>", lambda e: canvas.yview_scroll(-1, "units"))
            canvas.bind_all("<Button-5>", lambda e: canvas.yview_scroll(1, "units"))

        def _unbind_mousewheel(event):
            canvas.unbind_all("<MouseWheel>")
            canvas.unbind_all("<Button-4>")
            canvas.unbind_all("<Button-5>")

        canvas.bind("<Enter>", _bind_mousewheel)
        canvas.bind("<Leave>", _unbind_mousewheel)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        return outer, inner

    def _on_global_mousewheel(self, event, delta_override: Optional[int] = None):
        """Routes mouse-wheel scrolling only to the hovered/mapped container and coalesces repaints."""
        try:
            delta = delta_override if delta_override is not None else getattr(event, "delta", 0)
            if not delta:
                return

            w = None
            try:
                x_root = getattr(event, "x_root", self.winfo_pointerx())
                y_root = getattr(event, "y_root", self.winfo_pointery())
                w = self.winfo_containing(x_root, y_root)
            except Exception:
                w = getattr(event, "widget", None)

            if w is None:
                return

            # Let scrollable tk.Text / Listbox widgets handle their own wheel when overflowing
            cur = w
            while cur is not None:
                if isinstance(cur, (tk.Text, tk.Listbox)):
                    lo, hi = cur.yview()
                    if lo > 0.0 or hi < 1.0:
                        steps = -3 if delta > 0 else 3
                        cur.yview_scroll(steps, "units")
                        return "break"
                cur = getattr(cur, "master", None)

            active_tab_frame = None
            if hasattr(self, "tab_map") and getattr(self, "current_tab", None) in self.tab_map:
                active_tab_frame = self.tab_map[self.current_tab][0]

            managed = set(getattr(self, "_managed_scrollables", ()))
            target_scroll = None
            cur = w
            while cur is not None:
                if cur in managed and cur.winfo_ismapped():
                    # Ignore scrollable containers from background (non-raised) stacked tabs
                    if active_tab_frame is not None and hasattr(self, "content_area"):
                        anc = cur
                        under_content = False
                        under_active = False
                        while anc is not None:
                            if anc is active_tab_frame:
                                under_active = True
                                break
                            if anc is self.content_area:
                                under_content = True
                                break
                            anc = getattr(anc, "master", None)
                        if under_content and not under_active:
                            cur = getattr(cur, "master", None)
                            continue
                    target_scroll = cur
                    break
                cur = getattr(cur, "master", None)

            if target_scroll is None:
                return

            canvas = getattr(target_scroll, "_parent_canvas", None)
            if canvas is None:
                return

            self._scroll_pending[canvas] = self._scroll_pending.get(canvas, 0) + delta
            if canvas not in self._scroll_timers:
                self._scroll_timers[canvas] = self.after(16, lambda c=canvas: self._flush_canvas_scroll(c))
            return "break"
        except Exception:
            return None

    def _flush_canvas_scroll(self, canvas):
        """Applies accumulated wheel delta at ~60Hz and flushes GDI repaint cleanly."""
        self._scroll_timers.pop(canvas, None)
        pending = self._scroll_pending.pop(canvas, 0)
        if not pending or not canvas.winfo_exists():
            return
        try:
            top_f, bot_f = canvas.yview()
            if (pending > 0 and top_f <= 0.0) or (pending < 0 and bot_f >= 1.0):
                return
            if bot_f - top_f >= 1.0:
                return
            steps = int(round(-pending / 12.0))
            if steps == 0:
                steps = -1 if pending > 0 else 1
            canvas.yview_scroll(steps, "units")
            canvas.update_idletasks()
        except Exception:
            pass

    def _stabilize_scrollable_frame(self, scroll):
        """Eliminates Windows Canvas tearing/ghosting and 14x bind_all scroll lag."""
        canvas = getattr(scroll, "_parent_canvas", None)
        if canvas is None:
            return scroll

        try:
            canvas.configure(yscrollincrement=4)
        except Exception:
            pass

        if not hasattr(self, "_managed_scrollables"):
            self._managed_scrollables = []
            self._scroll_pending = {}
            self._scroll_timers = {}
        else:
            self._managed_scrollables = [s for s in self._managed_scrollables if s.winfo_exists()]

        if scroll not in self._managed_scrollables:
            self._managed_scrollables.append(scroll)

        # Replace any newly added CTkScrollableFrame bind_all wheel hooks with our single coalesced router
        self.bind_all("<MouseWheel>", self._on_global_mousewheel)
        self.bind_all("<Button-4>", lambda e: self._on_global_mousewheel(e, delta_override=120))
        self.bind_all("<Button-5>", lambda e: self._on_global_mousewheel(e, delta_override=-120))

        sb = getattr(scroll, "_scrollbar", None)
        if sb is not None:
            def _safe_sb_yview(*args):
                try:
                    canvas.yview(*args)
                    canvas.update_idletasks()
                except Exception:
                    pass
            sb.configure(command=_safe_sb_yview)
        return scroll

    def _make_scroll_page(self, parent_tab):
        """Creates a Dashboard-matching Obsidian Dark scrollable container."""
        scroll = ctk.CTkScrollableFrame(
            parent_tab,
            fg_color="#0B0E14",
            scrollbar_fg_color="#0B0E14",
            scrollbar_button_color="#1F2937",
            scrollbar_button_hover_color="#374151",
            corner_radius=0
        )
        scroll.pack(fill=tk.BOTH, expand=True)
        self._stabilize_scrollable_frame(scroll)
        container = ctk.CTkFrame(scroll, fg_color="#0B0E14", corner_radius=0)
        container.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)
        return scroll, container

    def _make_obsidian_card(self, parent, title: str = "", title_color: str = "#F3F4F6",
                            padx: int = 12, pady: int = 10, fill=tk.X, expand: bool = False,
                            bottom_pad: int = 8):
        """Creates a Dashboard-style rounded card with 1px subtle Obsidian border."""
        card = ctk.CTkFrame(
            parent,
            fg_color="#131822",
            corner_radius=10,
            border_width=1,
            border_color="#1F2937"
        )
        card.pack(fill=fill, expand=expand, pady=(0, bottom_pad))
        inner = ctk.CTkFrame(card, fg_color="#131822", corner_radius=0)
        inner.pack(fill=tk.BOTH, expand=True, padx=padx, pady=pady)
        lbl_title = None
        if title:
            lbl_title = ctk.CTkLabel(
                inner,
                text=title,
                font=("Segoe UI", 11, "bold"),
                text_color=title_color,
                anchor=tk.W
            )
            lbl_title.pack(anchor=tk.W, pady=(0, 6))
        return card, inner, lbl_title

    def _make_obsidian_btn(self, parent, text: str, command=None, variant: str = "secondary",
                           height: int = 30, width: int = 0, font_size: int = 11, bold: bool = True):
        """Creates a sleek rounded CTkButton matching Dashboard button variants."""
        variants = {
            "primary": ("#3B82F6", "#2563EB", "#FFFFFF", 0, "#3B82F6"),
            "success": ("#10B981", "#059669", "#FFFFFF", 0, "#10B981"),
            "danger": ("#EF4444", "#DC2626", "#FFFFFF", 0, "#EF4444"),
            "warning": ("#D97706", "#B45309", "#FFFFFF", 0, "#D97706"),
            "purple": ("#8B5CF6", "#7C3AED", "#FFFFFF", 0, "#8B5CF6"),
            "secondary": ("#1A2230", "#242F42", "#D1D5DB", 1, "#1F2937"),
        }
        fg, hov, txt_c, bw, bc = variants.get(variant, variants["secondary"])
        weight = "bold" if bold else "normal"
        kwargs = {
            "text": text,
            "font": ("Segoe UI", font_size, weight),
            "fg_color": fg,
            "hover_color": hov,
            "text_color": txt_c,
            "border_width": bw,
            "border_color": bc,
            "corner_radius": 7,
            "height": height,
            "command": command,
        }
        if width > 0:
            kwargs["width"] = width
        return ctk.CTkButton(parent, **kwargs)

    def _make_obsidian_entry(self, parent, width: int = 72, textvariable=None,
                             show: Optional[str] = None, font_color: str = "#79C0FF", mono: bool = True):
        """Creates a sleek Obsidian rounded entry box."""
        kwargs = {
            "width": width,
            "height": 28,
            "corner_radius": 6,
            "border_width": 1,
            "fg_color": "#0B0E14",
            "border_color": "#1F2937",
            "text_color": font_color,
            "font": ("Consolas" if mono else "Segoe UI", 11, "bold" if mono else "normal"),
        }
        if textvariable is not None:
            kwargs["textvariable"] = textvariable
        if show is not None:
            kwargs["show"] = show
        return ctk.CTkEntry(parent, **kwargs)

    def _make_obsidian_switch(self, parent, variable, text: str = "", command=None,
                              text_color: str = "#F3F4F6", bold: bool = True):
        """Creates a modern Obsidian toggle switch."""
        return ctk.CTkSwitch(
            parent,
            text=text,
            variable=variable,
            command=command,
            switch_width=36,
            switch_height=18,
            fg_color="#374151",
            progress_color="#10B981",
            button_color="#F3F4F6",
            button_hover_color="#FFFFFF",
            text_color=text_color,
            font=("Segoe UI", 11, "bold" if bold else "normal"),
        )

    def _make_obsidian_combo(self, parent, values, variable=None, width: int = 120, height: int = 26, command=None):
        """Creates a sleek Obsidian rounded dropdown combobox."""
        kwargs = {
            "values": values,
            "width": width,
            "height": height,
            "corner_radius": 6,
            "border_width": 1,
            "fg_color": "#0B0E14",
            "border_color": "#1F2937",
            "button_color": "#1A2230",
            "button_hover_color": "#3B82F6",
            "dropdown_fg_color": "#131822",
            "dropdown_hover_color": "#1A2230",
            "dropdown_text_color": "#F3F4F6",
            "text_color": "#F3F4F6",
            "font": ("Segoe UI", 10, "bold"),
            "dropdown_font": ("Segoe UI", 10),
            "state": "readonly",
        }
        if variable is not None:
            kwargs["variable"] = variable
        if command is not None:
            kwargs["command"] = command
        return ctk.CTkComboBox(parent, **kwargs)

    def _build_header(self):
        self.header_frame = ctk.CTkFrame(self, fg_color="#0E121A", height=48, corner_radius=0)
        self.header_frame.pack(fill=tk.X)
        self.header_frame.pack_propagate(False)

        header_inner = ctk.CTkFrame(self.header_frame, fg_color="transparent", corner_radius=0)
        header_inner.pack(fill=tk.BOTH, expand=True, padx=12, pady=6)
        self.header_inner = header_inner

        self.title_lbl = ctk.CTkLabel(
            header_inner,
            text="⚡ Tantra Farmer",
            font=("Segoe UI", 14, "bold"),
            text_color="#F3F4F6"
        )
        self.title_lbl.pack(side=tk.LEFT)

        self.version_badge = ctk.CTkLabel(
            header_inner,
            text=f" {APP_VERSION} ",
            font=("Consolas", 10, "bold"),
            text_color="#10B981",
            fg_color="#0D2F26",
            corner_radius=6,
            height=22
        )
        if not self.is_compact_mode:
            self.version_badge.pack(side=tk.LEFT, padx=(8, 0))

        btn_compact_txt = "Normal" if self.is_compact_mode else "Compact"
        btn_compact_bg = "#3B82F6" if self.is_compact_mode else "#1A2230"
        btn_compact_hover = "#2563EB" if self.is_compact_mode else "#242F42"
        self.btn_toggle_compact = ctk.CTkButton(
            header_inner,
            text=btn_compact_txt,
            font=("Segoe UI", 11, "bold"),
            fg_color=btn_compact_bg,
            hover_color=btn_compact_hover,
            border_width=1,
            border_color="#1F2937",
            text_color="#FFFFFF" if self.is_compact_mode else "#D1D5DB",
            corner_radius=6,
            height=26,
            width=70,
            command=self.toggle_compact_mode
        )
        self.btn_toggle_compact.pack(side=tk.LEFT, padx=(8, 0))

        self.status_pill = ctk.CTkFrame(
            header_inner,
            fg_color="#131822",
            border_width=1,
            border_color="#1F2937",
            corner_radius=12,
            height=28
        )
        self.status_pill.pack(side=tk.RIGHT)

        self.status_dot = ctk.CTkLabel(
            self.status_pill,
            text="●",
            font=("Segoe UI", 11, "bold"),
            text_color="#10B981",
            width=12
        )
        self.status_dot.pack(side=tk.LEFT, padx=(8, 3), pady=2)

        start_hk = self.config.get("hotkeys", "start", "f11").upper()
        stop_hk = self.config.get("hotkeys", "stop", "f12").upper()
        self.status_badge = ctk.CTkLabel(
            self.status_pill,
            text=f"IDLE ({start_hk} | {stop_hk})",
            font=("Consolas", 10, "bold"),
            text_color="#9CA3AF"
        )
        self.status_badge.pack(side=tk.LEFT, padx=(0, 10), pady=2)

        ctk.CTkFrame(self, fg_color="#1F2937", height=1, corner_radius=0).pack(fill=tk.X)
        self._start_status_pulsing()

    def _set_header_status(self, text: str, dot_color: str, text_color: str = "#F3F4F6", pill_bg: str = "#131822", border_color: str = "#1F2937"):
        sig = (text, dot_color, text_color, pill_bg, border_color)
        if getattr(self, "_last_header_status_sig", None) == sig:
            return
        self._last_header_status_sig = sig
        if hasattr(self, "status_pill") and self.status_pill.winfo_exists():
            self.status_pill.configure(fg_color=pill_bg, border_color=border_color)
        if hasattr(self, "status_dot") and self.status_dot.winfo_exists():
            self.status_dot.configure(text_color=dot_color)
        if hasattr(self, "status_badge") and self.status_badge.winfo_exists():
            self.status_badge.configure(text=text, text_color=text_color)

    def _start_status_pulsing(self):
        self._pulse_state = 0
        self._pulse_status_loop()

    def _pulse_status_loop(self):
        if not hasattr(self, "status_badge") or not self.status_badge.winfo_exists():
            return

        if getattr(self, "is_character_dead", False):
            self._set_header_status("KARAKTER MATI", dot_color="#EF4444", text_color="#FFFFFF", pill_bg="#7F1D1D", border_color="#EF4444")
        elif getattr(self.bot, "is_running", False) and getattr(self.bot, "is_paused", False):
            mode = getattr(self, "current_running_task_name", "") or self.selected_mode.get()
            self._set_header_status(f"PAUSED ({mode})", dot_color="#F59E0B", text_color="#F59E0B", pill_bg="#2B210B", border_color="#F59E0B")
        elif getattr(self.bot, "is_running", False):
            mode = getattr(self, "current_running_task_name", "") or self.selected_mode.get()
            self._set_header_status(f"RUNNING ({mode})", dot_color="#10B981", text_color="#10B981", pill_bg="#0D2F26", border_color="#10B981")
        else:
            start_hk = self.config.get("hotkeys", "start", "f11").upper()
            stop_hk = self.config.get("hotkeys", "stop", "f12").upper()
            self._set_header_status(f"IDLE ({start_hk} | {stop_hk})", dot_color="#10B981", text_color="#9CA3AF", pill_bg="#131822", border_color="#1F2937")

        self.after(1000, self._pulse_status_loop)

    def toggle_compact_mode(self):
        self.is_compact_mode = not self.is_compact_mode
        self._apply_compact_mode(self.is_compact_mode, log_switch=True)
        self.config.set("ui", "compact_mode", self.is_compact_mode)
        self.config.save()

    def _apply_compact_mode(self, is_compact: bool, log_switch: bool = True, center_normal: bool = False):
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()

        if is_compact:
            self.minsize(460, 480)
            compact_w = 520
            compact_h = min(760, max(560, sh - 70))

            # Snap ke samping kanan jendela game Tantra jika ditemukan
            if hasattr(self, "wm") and self.wm.hwnd:
                self.wm.update_bounds()
                game_x, game_y, game_w, game_h = self.wm.client_rect or (0, 0, 800, 600)
                macro_x = min(sw - compact_w - 5, max(0, game_x + game_w + 2))
                macro_y = max(0, game_y)
            else:
                macro_x = max(0, sw - compact_w - 10)
                macro_y = 20

            self.geometry(f"{compact_w}x{compact_h}+{macro_x}+{macro_y}")
            if hasattr(self, "btn_toggle_compact"):
                self.btn_toggle_compact.configure(text="Normal", fg_color="#3B82F6", hover_color="#2563EB", text_color="#FFFFFF")
            if hasattr(self, "title_lbl"):
                self.title_lbl.configure(text="⚡ Tantra Farmer")
            if hasattr(self, "version_badge"):
                self.version_badge.pack_forget()

            if log_switch and hasattr(self, "txt_log"):
                self.append_log("Tampilan dialihkan ke Mode Compact (Lebar 520px - optimal layar 1366x768).")
        else:
            self.minsize(460, 480)
            norm_w = min(960, max(880, sw - 40))
            norm_h = min(780, max(620, sh - 80))
            if center_normal:
                cx = max(0, (sw - norm_w) // 2)
                cy = max(0, (sh - norm_h) // 2)
                self.geometry(f"{norm_w}x{norm_h}+{cx}+{cy}")
            else:
                self.geometry(f"{norm_w}x{norm_h}")
            if hasattr(self, "btn_toggle_compact"):
                self.btn_toggle_compact.configure(text="Compact", fg_color="#1A2230", hover_color="#242F42", text_color="#D1D5DB")
            if hasattr(self, "title_lbl"):
                self.title_lbl.configure(text="⚡ Tantra Farmer")
            if hasattr(self, "version_badge"):
                self.version_badge.pack(side=tk.LEFT, padx=(8, 0), after=self.title_lbl)

            if log_switch and hasattr(self, "txt_log"):
                self.append_log("Tampilan dialihkan ke Mode Normal.")

        if hasattr(self, "btn_update_pill") and self.btn_update_pill.winfo_exists():
            lat = getattr(self, "_latest_available_version", "")
            if lat:
                self.btn_update_pill.configure(text=f"☁️ {lat}" if is_compact else f"☁️ Update {lat}")

        # Pastikan seluruh panel (sidebar, footer, kontrol, mode, shortcut, log) tetap tampil di Compact & Normal
        if hasattr(self, "sidebar_frame") and hasattr(self, "content_area") and not self.sidebar_frame.winfo_ismapped():
            self.sidebar_frame.pack(side=tk.LEFT, fill=tk.Y, before=self.content_area)
        if hasattr(self, "sidebar_divider") and hasattr(self, "content_area") and not self.sidebar_divider.winfo_ismapped():
            self.sidebar_divider.pack(side=tk.LEFT, fill=tk.Y, before=self.content_area)
        if hasattr(self, "footer_frame") and not self.footer_frame.winfo_ismapped():
            self.footer_frame.pack(fill=tk.X, side=tk.BOTTOM)
        if hasattr(self, "lbl_compact_mode_hint"):
            self.lbl_compact_mode_hint.pack_forget()

        self._update_sidebar(is_compact)
        self._sync_dashboard_mode_cards()
        wrap_val = 380 if is_compact else 720
        if hasattr(self, "_dash_mode_descs"):
            desc_wrap = 340 if is_compact else 680
            for lbl_d in self._dash_mode_descs:
                try:
                    lbl_d.configure(wraplength=desc_wrap)
                except Exception:
                    pass
        if hasattr(self, "_responsive_labels"):
            for lbl, c_txt, n_txt in self._responsive_labels:
                try:
                    lbl.configure(text=c_txt if is_compact else n_txt, wraplength=wrap_val)
                except Exception:
                    pass

        if hasattr(self, "_responsive_checkbuttons"):
            for cb, c_txt, n_txt in self._responsive_checkbuttons:
                try:
                    cb.configure(text=c_txt if is_compact else n_txt, wraplength=wrap_val)
                except Exception:
                    pass

    def _update_tab_titles(self, is_compact: bool):
        self._update_sidebar(is_compact)
        self._sync_dashboard_mode_cards()

    def _build_sidebar_and_content(self):
        self.main_container = ctk.CTkFrame(self, fg_color="#0B0E14", corner_radius=0)
        self.main_container.pack(fill=tk.BOTH, expand=True)

        self.sidebar_frame = ctk.CTkFrame(self.main_container, fg_color="#0E121A", width=56, corner_radius=0)
        self.sidebar_frame.pack(side=tk.LEFT, fill=tk.Y)
        self.sidebar_frame.pack_propagate(False)

        self.sidebar_divider = ctk.CTkFrame(self.main_container, fg_color="#1F2937", width=1, corner_radius=0)
        self.sidebar_divider.pack(side=tk.LEFT, fill=tk.Y)

        self.content_area = ctk.CTkFrame(self.main_container, fg_color="#0B0E14", corner_radius=0)
        self.content_area.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.content_area.grid_rowconfigure(0, weight=1)
        self.content_area.grid_columnconfigure(0, weight=1)

        # Create tab frames inside content_area (all tabs use Obsidian #0B0E14)
        self.tab_dashboard = ctk.CTkFrame(self.content_area, fg_color="#0B0E14", corner_radius=0)
        self.tab_area = ctk.CTkFrame(self.content_area, fg_color="#0B0E14", corner_radius=0)
        self.tab_inspector = ctk.CTkFrame(self.content_area, fg_color="#0B0E14", corner_radius=0)
        self.tab_storage_whitelist = ctk.CTkFrame(self.content_area, fg_color="#0B0E14", corner_radius=0)
        self.tab_storage_withdraw_blacklist = ctk.CTkFrame(self.content_area, fg_color="#0B0E14", corner_radius=0)
        self.tab_whitelist = ctk.CTkFrame(self.content_area, fg_color="#0B0E14", corner_radius=0)
        self.tab_vending = ctk.CTkFrame(self.content_area, fg_color="#0B0E14", corner_radius=0)
        self.tab_skill = ctk.CTkFrame(self.content_area, fg_color="#0B0E14", corner_radius=0)
        self.tab_tools = ctk.CTkFrame(self.content_area, fg_color="#0B0E14", corner_radius=0)
        self.tab_pot = ctk.CTkFrame(self.content_area, fg_color="#0B0E14", corner_radius=0)
        self.tab_settings = ctk.CTkFrame(self.content_area, fg_color="#0B0E14", corner_radius=0)

        self.tab_map = {
            "dashboard": (self.tab_dashboard, "📊", "Dashboard"),
            "area": (self.tab_area, "🎯", "Kalibrasi Area"),
            "inspector": (self.tab_inspector, "🔍", "Deteksi Slot"),
            "storage_whitelist": (self.tab_storage_whitelist, "📥", "Blacklist Simpan"),
            "storage_withdraw_blacklist": (self.tab_storage_withdraw_blacklist, "📤", "Blacklist Tarik"),
            "whitelist": (self.tab_whitelist, "💰", "Blacklist Jual"),
            "vending": (self.tab_vending, "🏪", "Auto Vending"),
            "skill": (self.tab_skill, "⚡", "Auto Skill"),
            "tools": (self.tab_tools, "🔧", "Repair & Arrow"),
            "pot": (self.tab_pot, "🧪", "Auto Pot"),
            "settings": (self.tab_settings, "⚙️", "Pengaturan"),
        }

        self._tab_builders = {
            "dashboard": self._build_dashboard_tab,
            "pot": self._build_pot_tab,
            "skill": self._build_skill_tab,
            "tools": self._build_combat_tools_tab,
            "settings": self._build_settings_tab,
            "area": self._build_area_tab,
            "inspector": self._build_inspector_tab,
            "storage_whitelist": self._build_storage_whitelist_tab,
            "storage_withdraw_blacklist": self._build_storage_withdraw_blacklist_tab,
            "whitelist": self._build_whitelist_tab,
            "vending": self._build_vending_tab,
        }
        self._built_tabs = set()
        self._shortcut_hover_resetters = []

        # Stack all tabs in one grid cell once so switching uses instant tkraise() without re-layout
        for frame, _, _ in self.tab_map.values():
            frame.grid(row=0, column=0, sticky="nsew")
        self._active_tab_key = None

        # Build ONLY Dashboard immediately so login transition appears instantly (<200ms)
        self._ensure_tab_built("dashboard")

        # Build sidebar buttons
        self._build_sidebar_buttons()

        # Default active tab
        self.select_tab("dashboard")

        # Wait until Dashboard settles before silently pre-warming other tabs one by one
        deferred = [k for k in self._tab_builders.keys() if k != "dashboard"]
        self.after(800, lambda q=deferred: self._build_next_deferred_tab(q))

    def _ensure_tab_built(self, key: str):
        if key in getattr(self, "_built_tabs", ()):
            return
        builder = getattr(self, "_tab_builders", {}).get(key)
        if builder is None:
            return
        self._built_tabs.add(key)
        builder()

    def _build_next_deferred_tab(self, queue_keys: List[str]):
        if not queue_keys or not self.winfo_exists():
            return
        if getattr(getattr(self, "bot", None), "is_running", False):
            # Yield cleanly to running macro rather than creating widgets mid-combat
            self.after(500, lambda q=queue_keys: self._build_next_deferred_tab(q))
            return
        next_key = queue_keys.pop(0)
        try:
            self._ensure_tab_built(next_key)
        except Exception:
            pass
        if queue_keys:
            self.after(200, lambda q=queue_keys: self._build_next_deferred_tab(q))

    def _build_notebook(self):
        self._build_sidebar_and_content()

    def _bind_sidebar_tooltip(self, widget, text: str):
        tooltip_win = [None]

        def show_tip(event=None):
            if tooltip_win[0] is not None:
                return
            try:
                tw = tk.Toplevel(self)
                tw.wm_overrideredirect(True)
                tw.configure(bg="#1F2937")
                x = widget.winfo_rootx() + widget.winfo_width() + 6
                y = widget.winfo_rooty() + 4
                tw.wm_geometry(f"+{x}+{y}")
                lbl = tk.Label(
                    tw,
                    text=f" {text} ",
                    bg="#131822",
                    fg="#F3F4F6",
                    font=("Segoe UI", 9, "bold"),
                    padx=6,
                    pady=3
                )
                lbl.pack(padx=1, pady=1)
                tooltip_win[0] = tw
            except Exception:
                pass

        def hide_tip(event=None):
            if tooltip_win[0] is not None:
                try:
                    tooltip_win[0].destroy()
                except Exception:
                    pass
                tooltip_win[0] = None

        widget.bind("<Enter>", show_tip, add="+")
        widget.bind("<Leave>", hide_tip, add="+")

    def _build_sidebar_buttons(self):
        for widget in self.sidebar_frame.winfo_children():
            widget.destroy()

        self.sidebar_buttons = {}

        ctk.CTkLabel(
            self.sidebar_frame,
            text="•••",
            font=("Segoe UI", 10, "bold"),
            text_color="#4B5563",
            height=22
        ).pack(fill=tk.X, padx=6, pady=(6, 4))

        for key, (frame, icon, title) in self.tab_map.items():
            btn_container = ctk.CTkFrame(self.sidebar_frame, fg_color="transparent", height=37, corner_radius=0)
            btn_container.pack(fill=tk.X, padx=0, pady=1)
            btn_container.pack_propagate(False)

            indicator = ctk.CTkFrame(btn_container, fg_color="transparent", width=3, height=20, corner_radius=2)
            indicator.pack(side=tk.LEFT, padx=(3, 4), pady=8)

            btn = ctk.CTkButton(
                btn_container,
                text=icon,
                font=("Segoe UI", 16),
                fg_color="transparent",
                hover_color="#1A2230",
                text_color="#9CA3AF",
                corner_radius=8,
                width=40,
                height=34,
                command=lambda k=key: self.select_tab(k)
            )
            btn.pack(side=tk.LEFT, padx=(0, 6), pady=1)
            self._bind_sidebar_tooltip(btn, title)

            self.sidebar_buttons[key] = (btn_container, indicator, btn)

    def select_tab(self, key: str):
        if key not in self.tab_map:
            return
        prev_key = getattr(self, "_active_tab_key", None)
        if prev_key == key:
            return

        self._ensure_tab_built(key)
        if prev_key == "dashboard":
            for reset_fn in getattr(self, "_shortcut_hover_resetters", ()):
                try:
                    reset_fn()
                except Exception:
                    pass

        self.current_tab = key
        self._active_tab_key = key

        # Raise the pre-gridded tab frame immediately without pack_forget/pack re-layout lag
        self.tab_map[key][0].tkraise()

        if prev_key in self.sidebar_buttons:
            _, prev_ind, prev_btn = self.sidebar_buttons[prev_key]
            prev_ind.configure(fg_color="transparent")
            prev_btn.configure(fg_color="transparent", text_color="#9CA3AF")

        if key in self.sidebar_buttons:
            _, cur_ind, cur_btn = self.sidebar_buttons[key]
            cur_ind.configure(fg_color="#3B82F6")
            cur_btn.configure(fg_color="#1A2230", text_color="#F3F4F6")

    def _update_sidebar(self, is_compact: bool):
        if not hasattr(self, "sidebar_frame"):
            return
        self.sidebar_frame.configure(width=56)
        self.select_tab(getattr(self, "current_tab", "dashboard"))

    # =========================================================================
    # TAB 1: Dashboard (Obsidian Dark CustomTkinter Layout - Issue #31)
    # =========================================================================
    def _build_dashboard_tab(self):
        self.dash_scroll = ctk.CTkScrollableFrame(
            self.tab_dashboard,
            fg_color="#0B0E14",
            corner_radius=0,
            scrollbar_fg_color="#0B0E14",
            scrollbar_button_color="#1F2937",
            scrollbar_button_hover_color="#374151"
        )
        self.dash_scroll.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)
        self._stabilize_scrollable_frame(self.dash_scroll)

        container = ctk.CTkFrame(self.dash_scroll, fg_color="#0B0E14", corner_radius=0)
        container.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

        # ---------------------------------------------------------------------
        # 1. VITALS KARAKTER (2-COLUMN COCKPIT HUD - PALING ATAS)
        # ---------------------------------------------------------------------
        self.dash_vitals_card = ctk.CTkFrame(
            container,
            fg_color="#131822",
            corner_radius=10,
            border_width=1,
            border_color="#1F2937"
        )
        self.dash_vitals_card.pack(fill=tk.X, pady=(0, 6))

        vitals_inner = ctk.CTkFrame(self.dash_vitals_card, fg_color="transparent")
        vitals_inner.pack(fill=tk.X, padx=10, pady=7)

        vitals_head = ctk.CTkFrame(vitals_inner, fg_color="transparent")
        vitals_head.pack(fill=tk.X, pady=(0, 5))

        ctk.CTkLabel(
            vitals_head,
            text="❤️ VITALS KARAKTER",
            font=("Segoe UI", 11, "bold"),
            text_color="#F3F4F6",
            height=20
        ).pack(side=tk.LEFT)

        self.lbl_dash_vitals_status = ctk.CTkLabel(
            vitals_head,
            text="STANDBY",
            font=("Consolas", 9, "bold"),
            fg_color="#1A2230",
            text_color="#9CA3AF",
            corner_radius=5,
            height=20,
            padx=8
        )
        self.lbl_dash_vitals_status.pack(side=tk.RIGHT)

        vitals_bars = ctk.CTkFrame(vitals_inner, fg_color="transparent")
        vitals_bars.pack(fill=tk.X)
        vitals_bars.grid_columnconfigure(0, weight=1, uniform="vcol")
        vitals_bars.grid_columnconfigure(1, weight=1, uniform="vcol")

        # Left column: HP
        hp_col = ctk.CTkFrame(vitals_bars, fg_color="transparent")
        hp_col.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        hp_label_row = ctk.CTkFrame(hp_col, fg_color="transparent")
        hp_label_row.pack(fill=tk.X, pady=(0, 2))
        ctk.CTkLabel(hp_label_row, text="HP", font=("Segoe UI", 10, "bold"), text_color="#EF4444", height=16).pack(side=tk.LEFT)
        self.lbl_dash_hp_pct = ctk.CTkLabel(
            hp_label_row, text="100.0% [Standby]", font=("Consolas", 9, "bold"), text_color="#F3F4F6", height=16
        )
        self.lbl_dash_hp_pct.pack(side=tk.RIGHT)

        self.dash_bar_hp = ctk.CTkProgressBar(
            hp_col, height=8, corner_radius=4, fg_color="#1F2937", progress_color="#10B981"
        )
        self.dash_bar_hp.pack(fill=tk.X)
        self.dash_bar_hp.set(1.0)

        # Right column: TP / Mana
        tp_col = ctk.CTkFrame(vitals_bars, fg_color="transparent")
        tp_col.grid(row=0, column=1, sticky="ew")

        tp_label_row = ctk.CTkFrame(tp_col, fg_color="transparent")
        tp_label_row.pack(fill=tk.X, pady=(0, 2))
        ctk.CTkLabel(tp_label_row, text="TP", font=("Segoe UI", 10, "bold"), text_color="#3B82F6", height=16).pack(side=tk.LEFT)
        self.lbl_dash_tp_pct = ctk.CTkLabel(
            tp_label_row, text="100.0% [Standby]", font=("Consolas", 9, "bold"), text_color="#F3F4F6", height=16
        )
        self.lbl_dash_tp_pct.pack(side=tk.RIGHT)

        self.dash_bar_tp = ctk.CTkProgressBar(
            tp_col, height=8, corner_radius=4, fg_color="#1F2937", progress_color="#3B82F6"
        )
        self.dash_bar_tp.pack(fill=tk.X)
        self.dash_bar_tp.set(1.0)

        # Bottom slim row: EXP Guard Bar
        exp_col = ctk.CTkFrame(vitals_bars, fg_color="transparent")
        exp_col.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))

        exp_label_row = ctk.CTkFrame(exp_col, fg_color="transparent")
        exp_label_row.pack(fill=tk.X, pady=(0, 2))
        ctk.CTkLabel(exp_label_row, text="EXP", font=("Segoe UI", 10, "bold"), text_color="#10B981", height=16).pack(side=tk.LEFT)
        exp_cfg_init = self.config.get("exp_guard", {}) or {}
        init_exp_tag = f"[Guard: {float(exp_cfg_init.get('max_exp_pct', 90.0)):.0f}%]" if exp_cfg_init.get("enabled", False) else "[Guard: Off]"
        self.lbl_dash_exp_pct = ctk.CTkLabel(
            exp_label_row, text=f"Standby  {init_exp_tag}", font=("Consolas", 9, "bold"), text_color="#9CA3AF", height=16
        )
        self.lbl_dash_exp_pct.pack(side=tk.RIGHT)

        self.dash_bar_exp = ctk.CTkProgressBar(
            exp_col, height=6, corner_radius=3, fg_color="#1F2937", progress_color="#10B981"
        )
        self.dash_bar_exp.pack(fill=tk.X)
        self.dash_bar_exp.set(0.0)

        # Row 2: Weapon Durability & Empty Inventory Slots
        dur_col = ctk.CTkFrame(vitals_bars, fg_color="transparent")
        dur_col.grid(row=2, column=0, sticky="ew", padx=(0, 8), pady=(6, 0))
        ctk.CTkLabel(dur_col, text="🔧 Durability", font=("Segoe UI", 10, "bold"), text_color="#F59E0B", height=16).pack(side=tk.LEFT)
        dur_cfg_init = self.config.get("durability_guard", {}) or {}
        init_dur_thresh = int(dur_cfg_init.get("threshold", 5) or 0)
        init_dur_txt = f"Standby (-- | <={init_dur_thresh})" if dur_cfg_init.get("enabled", False) else "Standby (Off)"
        self.lbl_dash_durability = ctk.CTkLabel(
            dur_col, text=init_dur_txt, font=("Consolas", 9, "bold"), text_color="#9CA3AF", height=16
        )
        self.lbl_dash_durability.pack(side=tk.RIGHT)

        slot_col = ctk.CTkFrame(vitals_bars, fg_color="transparent")
        slot_col.grid(row=2, column=1, sticky="ew", pady=(6, 0))
        ctk.CTkLabel(slot_col, text="🎒 Slot Kosong", font=("Segoe UI", 10, "bold"), text_color="#34D399", height=16).pack(side=tk.LEFT)
        inv_init = self.config.get("inventory", {}) or {}
        init_tot_slots = int(inv_init.get("cols", 6)) * int(inv_init.get("rows", 4))
        self.lbl_dash_empty_slots = ctk.CTkLabel(
            slot_col, text=f"--/{init_tot_slots}", font=("Consolas", 9, "bold"), text_color="#9CA3AF", height=16
        )
        self.lbl_dash_empty_slots.pack(side=tk.RIGHT)

        # ---------------------------------------------------------------------
        # 2. KONTROL EKSEKUSI & WINDOW
        # ---------------------------------------------------------------------
        self.dash_ctrl_card = ctk.CTkFrame(
            container,
            fg_color="#131822",
            corner_radius=10,
            border_width=1,
            border_color="#1F2937"
        )
        self.dash_ctrl_card.pack(fill=tk.X, pady=(0, 6))

        ctrl_inner = ctk.CTkFrame(self.dash_ctrl_card, fg_color="transparent")
        ctrl_inner.pack(fill=tk.X, padx=10, pady=7)

        ctrl_head = ctk.CTkFrame(ctrl_inner, fg_color="transparent")
        ctrl_head.pack(fill=tk.X, pady=(0, 5))

        ctk.CTkLabel(
            ctrl_head,
            text="⚡ KONTROL EKSEKUSI",
            font=("Segoe UI", 11, "bold"),
            text_color="#F3F4F6",
            height=18
        ).pack(side=tk.LEFT)

        self.lbl_compact_mode_hint = ctk.CTkLabel(
            ctrl_head,
            text="Mode: Full Auto Loop",
            font=("Consolas", 9),
            text_color="#9CA3AF",
            height=18
        )

        act_row = ctk.CTkFrame(ctrl_inner, fg_color="transparent")
        act_row.pack(fill=tk.X)

        start_k = self.config.get("hotkeys", "start", "f11").upper()
        pause_k = self.config.get("hotkeys", "pause", "f6").upper()
        stop_k = self.config.get("hotkeys", "stop", "f12").upper()

        self.btn_start = ctk.CTkButton(
            act_row,
            text=f"▶ MULAI ({start_k})",
            font=("Segoe UI", 11, "bold"),
            fg_color="#10B981",
            hover_color="#059669",
            text_color="#FFFFFF",
            corner_radius=7,
            height=34,
            command=self.start_macro
        )
        self.btn_start.pack(side=tk.LEFT, padx=(0, 5), fill=tk.X, expand=True)

        self.btn_pause = ctk.CTkButton(
            act_row,
            text=f"⏸ JEDA ({pause_k})",
            font=("Segoe UI", 11, "bold"),
            fg_color="#1E293B",
            hover_color="#334155",
            text_color="#CBD5E1",
            corner_radius=7,
            height=34,
            state="disabled",
            command=self.toggle_pause_macro
        )
        self.btn_pause.pack(side=tk.LEFT, padx=(0, 5), fill=tk.X, expand=True)

        self.btn_stop = ctk.CTkButton(
            act_row,
            text=f"⏹ STOP ({stop_k})",
            font=("Segoe UI", 11, "bold"),
            fg_color="#EF4444",
            hover_color="#DC2626",
            text_color="#FFFFFF",
            corner_radius=7,
            height=34,
            command=self.stop_macro
        )
        self.btn_stop.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.dash_win_row = ctk.CTkFrame(ctrl_inner, fg_color="transparent")
        self.dash_win_row.pack(fill=tk.X, pady=(6, 0))

        self.btn_quick_setup = ctk.CTkButton(
            self.dash_win_row,
            text="✨ Setup Cepat",
            font=("Segoe UI", 10, "bold"),
            fg_color="#1D4ED8",
            hover_color="#2563EB",
            border_width=1,
            border_color="#3B82F6",
            text_color="#FFFFFF",
            corner_radius=6,
            height=26,
            command=self._run_quick_setup
        )
        self.btn_quick_setup.pack(side=tk.LEFT, padx=(0, 5), fill=tk.X, expand=True)

        self.btn_zeroin = ctk.CTkButton(
            self.dash_win_row,
            text="Reset (0,0)",
            font=("Segoe UI", 10, "bold"),
            fg_color="#1A2230",
            hover_color="#242F42",
            border_width=1,
            border_color="#1F2937",
            text_color="#D1D5DB",
            corner_radius=6,
            height=26,
            command=self.zeroin_game_window
        )
        self.btn_zeroin.pack(side=tk.LEFT, padx=(0, 5), fill=tk.X, expand=True)

        self.btn_snap = ctk.CTkButton(
            self.dash_win_row,
            text="Tempel",
            font=("Segoe UI", 10, "bold"),
            fg_color="#1A2230",
            hover_color="#242F42",
            border_width=1,
            border_color="#1F2937",
            text_color="#D1D5DB",
            corner_radius=6,
            height=26,
            command=self.snap_macro_beside_game
        )
        self.btn_snap.pack(side=tk.LEFT, padx=(0, 5), fill=tk.X, expand=True)

        self.btn_find_window = ctk.CTkButton(
            self.dash_win_row,
            text="Cek Game",
            font=("Segoe UI", 10, "bold"),
            fg_color="#1A2230",
            hover_color="#242F42",
            border_width=1,
            border_color="#1F2937",
            text_color="#D1D5DB",
            corner_radius=6,
            height=26,
            command=self.check_game_window
        )
        self.btn_find_window.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.lbl_dash_session_stats = ctk.CTkLabel(
            ctrl_inner,
            text="Sesi: 00:00:00  •  Pindah: 0  •  Jual: 0",
            font=("Consolas", 9),
            text_color="#6B7280",
            anchor=tk.W,
            height=16
        )
        self.lbl_dash_session_stats.pack(fill=tk.X, pady=(5, 0))

        # ---------------------------------------------------------------------
        # 3. PILIH MODE OPERASI (2-Column Compact Grid agar Muat 1 Layar)
        # ---------------------------------------------------------------------
        self.dash_mode_card = ctk.CTkFrame(
            container,
            fg_color="#131822",
            corner_radius=10,
            border_width=1,
            border_color="#1F2937"
        )
        self.dash_mode_card.pack(fill=tk.X, pady=(0, 6))

        mode_inner = ctk.CTkFrame(self.dash_mode_card, fg_color="transparent")
        mode_inner.pack(fill=tk.X, padx=10, pady=7)

        mode_head = ctk.CTkFrame(mode_inner, fg_color="transparent")
        mode_head.pack(fill=tk.X, pady=(0, 4))

        ctk.CTkLabel(
            mode_head,
            text="🎯 PILIH MODE OPERASI",
            font=("Segoe UI", 11, "bold"),
            text_color="#F3F4F6",
            height=18
        ).pack(side=tk.LEFT)

        self.lbl_dash_mode_desc = ctk.CTkLabel(
            mode_head,
            text="",
            font=("Segoe UI", 10),
            text_color="#60A5FA",
            anchor=tk.E,
            height=18
        )
        self.lbl_dash_mode_desc.pack(side=tk.RIGHT, padx=(8, 0))

        self.selected_mode = tk.StringVar(value="auto_storage_merchant_loop")

        modes = [
            ("Full Auto Loop", "Tarik barang dari Gudang lalu jual ke NPC Ashuri", "auto_storage_merchant_loop"),
            ("Auto Hunt Loop", "Pantau tas, simpan drop ke Gudang + Auto Skill", "hunt_auto_deposit"),
            ("Auto Skill Standalone", "Jalankan Auto Skill / Auto Buff tanpa pindah tas", "auto_skill_standalone"),
            ("Auto Pot Standalone", "Pantau bar HP & TP dan minum pot otomatis", "auto_pot_standalone"),
            ("Tas ➔ Gudang", "Pindahkan isi tas ke Gudang (kecuali Blacklist)", "inv_to_storage"),
            ("Gudang ➔ Tas", "Tarik item Gudang ke slot kosong tas", "storage_to_inv"),
            ("Tas ➔ NPC Merchant", "Jual isi tas ke toko NPC (kecuali Blacklist)", "inv_to_merchant"),
            ("EXP Guard Monitor", "Pantau bar EXP bawaan game & stop/tutup saat batas tercapai", "exp_guard_only"),
            ("Repair & Arrow Standalone", "Pantau repair senjata & expand arrow berkala (khusus Archer)", "repair_arrow_standalone"),
            ("Auto Vending", "Pasang item tas & harga toko personal Vendor otomatis", "auto_vending")
        ]

        self._mode_radiobuttons = []
        self._dash_mode_descs = []
        self._dash_mode_rows = {}
        self._dash_mode_titles = {val: title for title, _, val in modes}
        self._dash_mode_descs_map = {val: desc for _, desc, val in modes}

        def _on_select_dash_mode(val=None):
            if val is not None:
                self.selected_mode.set(val)
            self._sync_dashboard_mode_cards()

        mode_grid = ctk.CTkFrame(mode_inner, fg_color="transparent")
        mode_grid.pack(fill=tk.X)
        mode_grid.grid_columnconfigure(0, weight=1, uniform="mcol")
        mode_grid.grid_columnconfigure(1, weight=1, uniform="mcol")

        total_mode_rows = (len(modes) + 1) // 2
        for idx, (title, desc, val) in enumerate(modes):
            r_idx = idx // 2
            c_idx = idx % 2
            row_card = ctk.CTkFrame(
                mode_grid,
                fg_color="#161C28",
                corner_radius=6,
                border_width=1,
                border_color="#1F2937",
                height=32,
                cursor="hand2"
            )
            pad_r = (0, 6) if c_idx == 0 else (0, 0)
            pad_b = (0, 4) if r_idx < total_mode_rows - 1 else (0, 0)
            row_card.grid(row=r_idx, column=c_idx, sticky="ew", padx=pad_r, pady=pad_b)
            row_card.grid_propagate(False)

            rb = ctk.CTkRadioButton(
                row_card,
                text="",
                value=val,
                variable=self.selected_mode,
                width=18,
                radiobutton_width=14,
                radiobutton_height=14,
                border_width_unchecked=2,
                border_width_checked=4,
                fg_color="#3B82F6",
                hover_color="#60A5FA",
                border_color="#4B5563",
                command=lambda v=val: _on_select_dash_mode(v)
            )
            rb.pack(side=tk.LEFT, padx=(8, 4))
            self._mode_radiobuttons.append(rb)

            lbl_t = ctk.CTkLabel(
                row_card,
                text=title,
                font=("Segoe UI", 11, "bold"),
                text_color="#F3F4F6",
                anchor=tk.W,
                cursor="hand2"
            )
            lbl_t.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

            for w in (row_card, lbl_t):
                w.bind("<Button-1>", lambda e, v=val: _on_select_dash_mode(v))

            self._dash_mode_rows[val] = (row_card, lbl_t)

        self._sync_dashboard_mode_cards()

        # ---------------------------------------------------------------------
        # 4. SHORTCUT AKSI LANGSUNG (Grid 2x2 Obsidian Cards + Left Accent)
        # ---------------------------------------------------------------------
        self.dash_quick_card = ctk.CTkFrame(
            container,
            fg_color="#131822",
            corner_radius=10,
            border_width=1,
            border_color="#1F2937"
        )
        self.dash_quick_card.pack(fill=tk.X, pady=(0, 6))

        quick_inner = ctk.CTkFrame(self.dash_quick_card, fg_color="transparent")
        quick_inner.pack(fill=tk.X, padx=10, pady=7)

        ctk.CTkLabel(
            quick_inner,
            text="⚡ SHORTCUT AKSI LANGSUNG",
            font=("Segoe UI", 11, "bold"),
            text_color="#F3F4F6",
            height=18
        ).pack(anchor=tk.W, pady=(0, 5))

        q_grid = ctk.CTkFrame(quick_inner, fg_color="transparent")
        q_grid.pack(fill=tk.X)
        q_grid.grid_columnconfigure(0, weight=1, uniform="qcol")
        q_grid.grid_columnconfigure(1, weight=1, uniform="qcol")

        s2i_hk = self.config.get("hotkeys", "storage_to_inv", "f9").upper()
        i2n_hk = self.config.get("hotkeys", "inv_to_merchant", "f10").upper()
        i2s_hk = self.config.get("hotkeys", "inv_to_storage", "f8").upper()
        loop_hk = self.config.get("hotkeys", "auto_loop", "f7").upper()

        def _make_shortcut_card(row_idx, col_idx, label_text, hk_str, accent_color, task_name):
            sc = ctk.CTkFrame(
                q_grid,
                fg_color="#161C28",
                corner_radius=7,
                border_width=1,
                border_color="#1F2937",
                height=34,
                cursor="hand2"
            )
            pad_r = (0, 6) if col_idx == 0 else (0, 0)
            pad_b = (0, 5) if row_idx == 0 else (0, 0)
            sc.grid(row=row_idx, column=col_idx, sticky="ew", padx=pad_r, pady=pad_b)
            sc.grid_propagate(False)

            accent_bar = ctk.CTkFrame(sc, fg_color=accent_color, width=4, height=18, corner_radius=2)
            accent_bar.pack(side=tk.LEFT, padx=(8, 8), pady=7)

            lbl_name = ctk.CTkLabel(
                sc,
                text=label_text,
                font=("Segoe UI", 11, "bold"),
                text_color="#F3F4F6",
                cursor="hand2"
            )
            lbl_name.pack(side=tk.LEFT)

            hk_badge = ctk.CTkLabel(
                sc,
                text=f"[{hk_str}]",
                font=("Consolas", 9, "bold"),
                fg_color="#0B0E14",
                text_color="#9CA3AF",
                corner_radius=4,
                height=20,
                padx=6,
                cursor="hand2"
            )
            hk_badge.pack(side=tk.RIGHT, padx=(4, 8))

            hover_state = {"enter_timer": None, "leave_timer": None, "active": False}
            card_widgets = (sc, accent_bar, lbl_name, hk_badge)

            def _apply_hover(entering: bool):
                if hover_state["active"] == entering or not sc.winfo_exists():
                    return
                hover_state["active"] = entering
                if entering:
                    sc.configure(fg_color="#1E2636", border_color=accent_color)
                else:
                    sc.configure(fg_color="#161C28", border_color="#1F2937")

            def _reset_hover():
                if hover_state["enter_timer"] is not None:
                    self.after_cancel(hover_state["enter_timer"])
                    hover_state["enter_timer"] = None
                if hover_state["leave_timer"] is not None:
                    self.after_cancel(hover_state["leave_timer"])
                    hover_state["leave_timer"] = None
                _apply_hover(False)

            def _pointer_inside_card() -> bool:
                if not sc.winfo_exists() or not sc.winfo_ismapped():
                    return False
                px, py = sc.winfo_pointerx(), sc.winfo_pointery()
                rx, ry = sc.winfo_rootx(), sc.winfo_rooty()
                w, h = sc.winfo_width(), sc.winfo_height()
                if not (rx <= px < (rx + w) and ry <= py < (ry + h)):
                    return False
                try:
                    under = sc.winfo_containing(px, py)
                    cur = under
                    while cur is not None:
                        if cur is sc:
                            return True
                        cur = getattr(cur, "master", None)
                    return False
                except Exception:
                    return False

            def _verify_leave():
                hover_state["leave_timer"] = None
                if not _pointer_inside_card():
                    _apply_hover(False)

            def on_enter(e):
                if hover_state["leave_timer"] is not None:
                    self.after_cancel(hover_state["leave_timer"])
                    hover_state["leave_timer"] = None
                if hover_state["active"]:
                    return
                if hover_state["enter_timer"] is not None:
                    self.after_cancel(hover_state["enter_timer"])
                # Debounce hover redraw so fast wheel scrolling across cards causes zero repaints
                hover_state["enter_timer"] = self.after(45, lambda: (hover_state.__setitem__("enter_timer", None), _apply_hover(True)))

            def on_leave(e):
                if hover_state["enter_timer"] is not None:
                    self.after_cancel(hover_state["enter_timer"])
                    hover_state["enter_timer"] = None
                if not hover_state["active"]:
                    return
                if hover_state["leave_timer"] is not None:
                    self.after_cancel(hover_state["leave_timer"])
                # Check shortly after exit across all child widgets so hover never sticks
                hover_state["leave_timer"] = self.after(25, _verify_leave)

            def on_click(e):
                _reset_hover()
                self.run_specific_task(task_name)

            self._shortcut_hover_resetters.append(_reset_hover)
            for w in card_widgets:
                w.bind("<Enter>", on_enter)
                w.bind("<Leave>", on_leave)
                w.bind("<Button-1>", on_click)

            return hk_badge

        self.lbl_quick_loop_hk = _make_shortcut_card(0, 0, "Auto Loop", loop_hk, "#10B981", "auto_storage_merchant_loop")
        self.lbl_quick_s2i_hk = _make_shortcut_card(0, 1, "Tarik Storage", s2i_hk, "#3B82F6", "storage_to_inv")
        self.lbl_quick_i2n_hk = _make_shortcut_card(1, 0, "Jual ke NPC", i2n_hk, "#8B5CF6", "inv_to_merchant")
        self.lbl_quick_i2s_hk = _make_shortcut_card(1, 1, "Simpan Gudang", i2s_hk, "#F59E0B", "inv_to_storage")

        # ---------------------------------------------------------------------
        # 5. AKTIVITAS & RIWAYAT (Ringkas 1-Baris, Bisa Dibuka Jika Perlu)
        # ---------------------------------------------------------------------
        self.is_log_expanded = bool(self.config.get("ui", "show_activity_log", False))
        self.var_debug_log = tk.BooleanVar(value=bool(self.config.get("ui", "debug_log", False)))
        self._log_history = deque(maxlen=400)

        self.dash_log_card = ctk.CTkFrame(
            container,
            fg_color="#131822",
            corner_radius=10,
            border_width=1,
            border_color="#1F2937"
        )
        if self.is_log_expanded:
            self.dash_log_card.pack(fill=tk.BOTH, expand=True, pady=(0, 2))
        else:
            self.dash_log_card.pack(fill=tk.X, expand=False, pady=(0, 2))

        log_inner = ctk.CTkFrame(self.dash_log_card, fg_color="transparent")
        log_inner.pack(fill=tk.BOTH, expand=True, padx=10, pady=7)

        log_head = ctk.CTkFrame(log_inner, fg_color="transparent")
        log_head.pack(fill=tk.X, pady=(0, 4))

        ctk.CTkLabel(
            log_head,
            text="📋 AKTIVITAS",
            font=("Segoe UI", 11, "bold"),
            text_color="#F3F4F6",
            height=20
        ).pack(side=tk.LEFT)

        def clear_log():
            self._log_history.clear()
            self.txt_log.delete("1.0", tk.END)
            self._set_label_if_changed(
                "dash_last_activity",
                self.lbl_dash_last_activity,
                "Riwayat dibersihkan. Siap dijalankan.",
                "#9CA3AF"
            )

        self.btn_toggle_log = ctk.CTkButton(
            log_head,
            text="🔼 Tutup Riwayat" if self.is_log_expanded else "🔽 Lihat Riwayat",
            font=("Segoe UI", 10, "bold"),
            fg_color="#1A2230",
            hover_color="#242F42",
            border_width=1,
            border_color="#1F2937",
            text_color="#D1D5DB",
            corner_radius=6,
            height=22,
            width=102,
            command=self._toggle_activity_log
        )
        self.btn_toggle_log.pack(side=tk.RIGHT)

        self.btn_clear_log = ctk.CTkButton(
            log_head,
            text="Bersihkan",
            font=("Segoe UI", 10, "bold"),
            fg_color="#1A2230",
            hover_color="#242F42",
            border_width=1,
            border_color="#1F2937",
            text_color="#9CA3AF",
            corner_radius=6,
            height=22,
            width=72,
            command=clear_log
        )

        self.chk_debug_log = ctk.CTkCheckBox(
            log_head,
            text="Detail",
            variable=self.var_debug_log,
            font=("Segoe UI", 10),
            text_color="#9CA3AF",
            checkbox_width=14,
            checkbox_height=14,
            border_width=1,
            width=58,
            height=20,
            command=self._on_toggle_debug_log
        )

        # Ringkas status terbaru (selalu tampil rapi 1 baris)
        status_strip = ctk.CTkFrame(
            log_inner,
            fg_color="#0B0E14",
            corner_radius=6,
            border_width=1,
            border_color="#1F2937",
            height=28
        )
        status_strip.pack(fill=tk.X)
        status_strip.pack_propagate(False)

        self.lbl_dash_last_activity = ctk.CTkLabel(
            status_strip,
            text="Siap dijalankan.",
            font=("Segoe UI", 10),
            text_color="#93C5FD",
            anchor=tk.W
        )
        self.lbl_dash_last_activity.pack(fill=tk.X, padx=8, pady=4)

        self.log_box_frame = ctk.CTkFrame(
            log_inner,
            fg_color="#0B0E14",
            corner_radius=8,
            border_width=1,
            border_color="#1F2937"
        )

        self.txt_log = tk.Text(
            self.log_box_frame,
            bg="#0B0E14",
            fg="#93C5FD",
            insertbackground="#3B82F6",
            font=("Consolas", 9),
            wrap=tk.WORD,
            relief="flat",
            height=6,
            highlightthickness=0,
            bd=0,
            padx=8,
            pady=5
        )
        scrollbar = ctk.CTkScrollbar(
            self.log_box_frame,
            orientation="vertical",
            command=self.txt_log.yview,
            fg_color="transparent",
            button_color="#1F2937",
            button_hover_color="#374151"
        )
        self.txt_log.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 4), pady=4)
        self.txt_log.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(4, 0), pady=4)

        self._configure_log_tags()
        if self.is_log_expanded:
            self.btn_clear_log.pack(side=tk.RIGHT, padx=(0, 6))
            self.chk_debug_log.pack(side=tk.RIGHT, padx=(0, 6))
            self.log_box_frame.pack(fill=tk.BOTH, expand=True, pady=(5, 0))

    def _sync_dashboard_mode_cards(self):
        cur = self.selected_mode.get() if hasattr(self, "selected_mode") else ""
        if hasattr(self, "_dash_mode_rows"):
            for val, (card, lbl_t) in self._dash_mode_rows.items():
                if val == cur:
                    card.configure(fg_color="#1A2438", border_color="#3B82F6")
                    lbl_t.configure(text_color="#FFFFFF")
                else:
                    card.configure(fg_color="#161C28", border_color="#1F2937")
                    lbl_t.configure(text_color="#D1D5DB")
        if hasattr(self, "lbl_dash_mode_desc") and hasattr(self, "_dash_mode_descs_map"):
            desc_txt = self._dash_mode_descs_map.get(cur, "")
            max_len = 34 if getattr(self, "is_compact_mode", False) else 72
            if len(desc_txt) > max_len:
                desc_txt = desc_txt[:max_len - 3] + "..."
            self.lbl_dash_mode_desc.configure(text=desc_txt)
        if hasattr(self, "lbl_compact_mode_hint") and hasattr(self, "_dash_mode_titles"):
            short_title = self._dash_mode_titles.get(cur, cur)
            self.lbl_compact_mode_hint.configure(text=f"Mode: {short_title}")

    def _configure_log_tags(self):
        self.txt_log.tag_config("ts", foreground="#6B7280", font=("Consolas", 9))
        self.txt_log.tag_config("info", foreground="#93C5FD", font=("Consolas", 9))
        self.txt_log.tag_config("success", foreground="#10B981", font=("Consolas", 9, "bold"))
        self.txt_log.tag_config("warning", foreground="#F59E0B", font=("Consolas", 9, "bold"))
        self.txt_log.tag_config("danger", foreground="#EF4444", font=("Consolas", 9, "bold"))
        self.txt_log.tag_config("accent", foreground="#A78BFA", font=("Consolas", 9))

    # =========================================================================
    # TAB 2: Area Calibration (Select Area) - Obsidian Dark
    # =========================================================================
    def _build_area_tab(self):
        _, container = self._make_scroll_page(self.tab_area)

        wrap_val = 380 if self.is_compact_mode else 700
        desc_compact = "🎯 Kalibrasi Visual Area: Sesuaikan posisi Inventory, Storage, dan Merchant agar presisi."
        desc_normal = (
            "🎯 Kalibrasi Visual Area: Sesuaikan posisi koordinat Inventory, Storage, dan Merchant "
            "secara bebas agar makro beroperasi presisi pada resolusi layar apa pun."
        )
        desc = ctk.CTkLabel(
            container,
            text=desc_compact if self.is_compact_mode else desc_normal,
            font=("Segoe UI", 11),
            text_color="#9CA3AF",
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=wrap_val
        )
        desc.pack(fill=tk.X, pady=(0, 8))
        self._responsive_labels.append((desc, desc_compact, desc_normal))

        # Card 0: Window Positioning Helpers
        _, win_inner, _ = self._make_obsidian_card(
            container, "🖥️ POSISI WINDOW GAME & MAKRO", title_color="#F59E0B"
        )
        ctk.CTkLabel(
            win_inner,
            text="Posisikan game dan makro berdampingan rapi tanpa tumpang tindih:",
            font=("Segoe UI", 11),
            text_color="#9CA3AF",
            anchor=tk.W
        ).pack(anchor=tk.W, pady=(0, 8))

        wb_btns = ctk.CTkFrame(win_inner, fg_color="transparent")
        wb_btns.pack(fill=tk.X)

        self._make_obsidian_btn(
            wb_btns, "📍 Reset Posisi (0, 0)", command=self.zeroin_game_window, variant="primary", height=32
        ).pack(side=tk.LEFT, padx=(0, 6), fill=tk.X, expand=True)
        self._make_obsidian_btn(
            wb_btns, "🧲 Tempel ke Game", command=self.snap_macro_beside_game, variant="success", height=32
        ).pack(side=tk.LEFT, padx=(0, 6), fill=tk.X, expand=True)
        self._make_obsidian_btn(
            wb_btns, "🔍 Deteksi Game", command=self.check_game_window, variant="secondary", height=32
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Card 1: Inventory Area Box
        _, inv_inner, _ = self._make_obsidian_card(
            container, "🎒 AREA INVENTORY (TAS 24 SLOT • 6x4)", title_color="#60A5FA"
        )
        inv_row = ctk.CTkFrame(inv_inner, fg_color="transparent")
        inv_row.pack(fill=tk.X)

        inv_cfg = self.config.get("inventory")
        inv_box_pill = ctk.CTkFrame(inv_row, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937")
        inv_box_pill.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))
        self.lbl_inv_coords = ctk.CTkLabel(
            inv_box_pill,
            text=f"X=[{inv_cfg.get('x1', 537)}..{inv_cfg.get('x2', 758)}], Y=[{inv_cfg.get('y1', 280)}..{inv_cfg.get('y2', 430)}]\n"
                 f"Grid: {inv_cfg.get('cols', 6)}x{inv_cfg.get('rows', 4)} ({inv_cfg.get('cols', 6) * inv_cfg.get('rows', 4)} slot)",
            font=("Consolas", 11),
            text_color="#93C5FD",
            justify=tk.LEFT,
            anchor=tk.W
        )
        self.lbl_inv_coords.pack(fill=tk.BOTH, expand=True, padx=10, pady=6)

        self._make_obsidian_btn(
            inv_row,
            "🎯 Kalibrasi Area",
            command=lambda: self.launch_area_selector("Inventory (24 Slot)", 6, 4, "inventory"),
            variant="primary",
            height=36,
            width=140
        ).pack(side=tk.RIGHT)

        # Card 2: Storage Area Box
        _, store_inner, _ = self._make_obsidian_card(
            container, "🏛️ AREA STORAGE (GUDANG 120 SLOT • 10x12)", title_color="#60A5FA"
        )
        store_row = ctk.CTkFrame(store_inner, fg_color="transparent")
        store_row.pack(fill=tk.X)

        store_cfg = self.config.get("storage")
        store_box_pill = ctk.CTkFrame(store_row, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937")
        store_box_pill.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))
        self.lbl_store_coords = ctk.CTkLabel(
            store_box_pill,
            text=f"X=[{store_cfg.get('x1', 55)}..{store_cfg.get('x2', 467)}], Y=[{store_cfg.get('y1', 233)}..{store_cfg.get('y2', 691)}]\n"
                 f"Grid: {store_cfg.get('cols', 10)}x{store_cfg.get('rows', 12)} ({store_cfg.get('cols', 10) * store_cfg.get('rows', 12)} slot)",
            font=("Consolas", 11),
            text_color="#93C5FD",
            justify=tk.LEFT,
            anchor=tk.W
        )
        self.lbl_store_coords.pack(fill=tk.BOTH, expand=True, padx=10, pady=6)

        self._make_obsidian_btn(
            store_row,
            "🎯 Kalibrasi Area",
            command=lambda: self.launch_area_selector("Storage (120 Slot)", 10, 12, "storage"),
            variant="primary",
            height=36,
            width=140
        ).pack(side=tk.RIGHT)

        # Card 3: Merchant Area Box
        _, merch_inner, _ = self._make_obsidian_card(
            container, "🏪 AREA TOKO NPC MERCHANT (DROP JUAL)", title_color="#60A5FA"
        )
        merch_row = ctk.CTkFrame(merch_inner, fg_color="transparent")
        merch_row.pack(fill=tk.X)

        merch_cfg = self.config.get("merchant")
        merch_box_pill = ctk.CTkFrame(merch_row, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937")
        merch_box_pill.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))
        self.lbl_merch_coords = ctk.CTkLabel(
            merch_box_pill,
            text=f"Drop: X=[{merch_cfg.get('x1', 360)}..{merch_cfg.get('x2', 650)}]\n"
                 f"      Y=[{merch_cfg.get('y1', 250)}..{merch_cfg.get('y2', 650)}]",
            font=("Consolas", 11),
            text_color="#93C5FD",
            justify=tk.LEFT,
            anchor=tk.W
        )
        self.lbl_merch_coords.pack(fill=tk.BOTH, expand=True, padx=10, pady=6)

        self._make_obsidian_btn(
            merch_row,
            "🎯 Kalibrasi Area",
            command=lambda: self.launch_area_selector("Toko Merchant (Drop Area)", 1, 1, "merchant"),
            variant="primary",
            height=36,
            width=140
        ).pack(side=tk.RIGHT)

    def launch_area_selector(self, section_title: str, cols: int, rows: int, config_key: str):
        # Capture current game screen
        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()

        def on_saved(rect):
            x1, y1, x2, y2 = rect
            self.config.set(config_key, "x1", x1)
            self.config.set(config_key, "y1", y1)
            self.config.set(config_key, "x2", x2)
            self.config.set(config_key, "y2", y2)
            self.config.set(config_key, "cols", cols)
            self.config.set(config_key, "rows", rows)
            self.config.save()

            if config_key == "inventory":
                self.lbl_inv_coords.configure(text=f"X=[{x1}..{x2}], Y=[{y1}..{y2}]\nGrid: {cols}x{rows} ({cols * rows} slot)")
            elif config_key == "storage":
                self.lbl_store_coords.configure(text=f"X=[{x1}..{x2}], Y=[{y1}..{y2}]\nGrid: {cols}x{rows} ({cols * rows} slot)")
            elif config_key == "merchant":
                self.lbl_merch_coords.configure(text=f"Drop: X=[{x1}..{x2}]\n      Y=[{y1}..{y2}]")

            self.append_log(f"Area {section_title} berhasil diperbarui: [{x1},{y1}] s/d [{x2},{y2}].")
            self.show_toast(f"✓ Area {section_title} berhasil disimpan!", level="success")

        AreaSelectorWindow(self, section_title, cols, rows, client_img, on_saved)

    # =========================================================================
    # TAB 3: Visual Slot Inspector - Obsidian Dark
    # =========================================================================
    def _build_inspector_tab(self):
        container = ctk.CTkFrame(self.tab_inspector, fg_color="transparent")
        container.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

        # Control & Sensitivity Card
        _, top_inner, _ = self._make_obsidian_card(container, bottom_pad=8)

        top_row = ctk.CTkFrame(top_inner, fg_color="transparent")
        top_row.pack(fill=tk.X, pady=(0, 8))

        self._make_obsidian_btn(
            top_row, "🔍 Pindai Status Slot", command=self.run_slot_scan_inspector, variant="success", height=34, width=165
        ).pack(side=tk.LEFT, padx=(0, 10))

        self.lbl_scan_summary = ctk.CTkLabel(
            top_row,
            text="Klik tombol untuk memeriksa status slot Tas (24) dan Gudang (120).",
            font=("Segoe UI", 11),
            text_color="#D1D5DB",
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=260 if self.is_compact_mode else 540
        )
        self.lbl_scan_summary.pack(side=tk.LEFT, fill=tk.X, expand=True)

        thresh_frame = ctk.CTkFrame(top_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937")
        thresh_frame.pack(fill=tk.X)
        thresh_pad = ctk.CTkFrame(thresh_frame, fg_color="transparent")
        thresh_pad.pack(fill=tk.X, padx=10, pady=7)

        ctk.CTkLabel(
            thresh_pad,
            text="Sensitivitas Deteksi Kosong (StdDev):",
            font=("Segoe UI", 11),
            text_color="#D1D5DB"
        ).pack(side=tk.LEFT, padx=(0, 8))

        cur_thresh = self.config.get("rules", "empty_slot_threshold", 18.0)
        self.thresh_entry = self._make_obsidian_entry(thresh_pad, width=70)
        self.thresh_entry.insert(0, str(cur_thresh))
        self.thresh_entry.pack(side=tk.LEFT, padx=(0, 8))

        self._make_obsidian_btn(
            thresh_pad, "💾 Simpan", command=self.save_empty_threshold, variant="secondary", height=28, width=90
        ).pack(side=tk.LEFT)

        # Obsidian CTkTabview Preview Card
        _, grid_inner, _ = self._make_obsidian_card(container, padx=8, pady=8, fill=tk.BOTH, expand=True, bottom_pad=0)

        insp_tabs = ctk.CTkTabview(
            grid_inner,
            fg_color="#0E121A",
            border_width=1,
            border_color="#1F2937",
            corner_radius=8,
            segmented_button_fg_color="#0B0E14",
            segmented_button_selected_color="#3B82F6",
            segmented_button_selected_hover_color="#2563EB",
            segmented_button_unselected_color="#131822",
            segmented_button_unselected_hover_color="#1A2230",
            text_color="#F3F4F6"
        )
        insp_tabs.pack(fill=tk.BOTH, expand=True)

        t_inv = insp_tabs.add("🎒 Tas (24 Slot)")
        t_store = insp_tabs.add("🏛️ Gudang (120 Slot)")

        inv_scroll = ctk.CTkScrollableFrame(t_inv, fg_color="#0E121A", scrollbar_button_color="#1F2937", scrollbar_button_hover_color="#374151")
        inv_scroll.pack(fill=tk.BOTH, expand=True)
        self._stabilize_scrollable_frame(inv_scroll)
        self.frame_inv_grid = tk.Frame(inv_scroll, bg="#0E121A", padx=6, pady=6)
        self.frame_inv_grid.pack(anchor=tk.CENTER)

        store_scroll = ctk.CTkScrollableFrame(t_store, fg_color="#0E121A", scrollbar_button_color="#1F2937", scrollbar_button_hover_color="#374151")
        store_scroll.pack(fill=tk.BOTH, expand=True)
        self._stabilize_scrollable_frame(store_scroll)
        self.frame_store_grid = tk.Frame(store_scroll, bg="#0E121A", padx=6, pady=6)
        self.frame_store_grid.pack(anchor=tk.CENTER)

    def save_empty_threshold(self):
        try:
            val = float(self.thresh_entry.get().strip())
            self.config.set("rules", "empty_slot_threshold", val)
            self.config.save()
            self.show_toast(f"✓ Sensitivitas slot kosong disimpan: {val}", level="success")
        except Exception as e:
            messagebox.showerror("Error", f"Nilai tidak valid: {e}")

    def run_slot_scan_inspector(self):
        client_img = self.screen.capture_client()

        # 1. Scan Inventory
        inv_slots = self.bot.scan_inventory_status(client_img)
        inv_empty = sum(1 for s in inv_slots if s["is_empty"])
        inv_filled = len(inv_slots) - inv_empty

        # 2. Scan Storage
        store_slots = self.bot.scan_storage_status(client_img)
        store_empty = sum(1 for s in store_slots if s["is_empty"])
        store_filled = len(store_slots) - store_empty

        self.lbl_scan_summary.configure(
            text=f"🟢 Tas: {inv_empty} Kosong, {inv_filled} Berisi ({len(inv_slots)})  |  "
                 f"Gudang: {store_empty} Kosong, {store_filled} Berisi ({len(store_slots)})",
            text_color="#10B981"
        )

        # Render Inventory Grid (6 cols x 4 rows)
        for w in self.frame_inv_grid.winfo_children():
            w.destroy()

        for s in inv_slots:
            c = s["col"]
            r = s["row"]
            bg_col = "#0D2F26" if s["is_empty"] else "#45121B"
            border_col = "#10B981" if s["is_empty"] else "#EF4444"
            fg_col = "#6EE7B7" if s["is_empty"] else "#FCA5A5"
            txt_status = "KOSONG" if s["is_empty"] else "BERISI"

            cell = tk.Frame(
                self.frame_inv_grid, bg=bg_col, width=54, height=40,
                highlightthickness=1, highlightbackground=border_col, bd=0
            )
            cell.grid(row=r, column=c, padx=3, pady=3)
            cell.pack_propagate(False)

            tk.Label(cell, text=f"#{s['index']}", font=("Consolas", 8, "bold"), bg=bg_col, fg="#F3F4F6").pack(pady=(3, 0))
            tk.Label(cell, text=txt_status, font=("Segoe UI", 7, "bold"), bg=bg_col, fg=fg_col).pack()

        # Render Storage Grid (10 cols x 12 rows = 120 slots)
        for w in self.frame_store_grid.winfo_children():
            w.destroy()

        for s in store_slots:
            c = s["col"]
            r = s["row"]
            bg_col = "#0D2F26" if s["is_empty"] else "#45121B"
            border_col = "#10B981" if s["is_empty"] else "#EF4444"

            cell = tk.Frame(
                self.frame_store_grid, bg=bg_col, width=38, height=30,
                highlightthickness=1, highlightbackground=border_col, bd=0
            )
            cell.grid(row=r, column=c, padx=2, pady=2)
            cell.pack_propagate(False)

            tk.Label(cell, text=f"#{s['index']}", font=("Consolas", 7, "bold"), bg=bg_col, fg="#F3F4F6").pack(expand=True)

    # =========================================================================
    # TAB 4: Blacklist Gudang (Item Ditinggalkan di Tas) - Obsidian Dark
    # =========================================================================
    def _build_storage_whitelist_tab(self):
        _, container = self._make_scroll_page(self.tab_storage_whitelist)

        wrap_val = 380 if self.is_compact_mode else 720
        desc_compact = (
            "Aturan Tas ➔ Gudang:\n"
            "• 🚫 Blacklist: Item di daftar TIDAK dipindahkan (aman di tas).\n"
            "• ⚡ Item Lain: Dipindahkan otomatis ke slot kosong gudang."
        )
        desc_normal = (
            "Aturan Pemindahan Tas (Inventory) ke Gudang (Storage):\n"
            "• 🚫 BLACKLIST GUDANG: Item di daftar ini TIDAK AKAN dipindahkan ke gudang (tetap di tas, misal: Potion, Gear utama).\n"
            "• ⚡ SEMUA ITEM LAIN: Seluruh item selain Blacklist akan langsung dipindahkan ke slot kosong di gudang."
        )

        _, rule_inner, _ = self._make_obsidian_card(container, bottom_pad=8)

        desc = ctk.CTkLabel(
            rule_inner,
            text=desc_compact if self.is_compact_mode else desc_normal,
            font=("Segoe UI", 11),
            text_color="#9CA3AF",
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=wrap_val
        )
        desc.pack(fill=tk.X, pady=(0, 8))
        self._responsive_labels.append((desc, desc_compact, desc_normal))

        self.var_storage_blacklist_enabled = tk.BooleanVar(
            value=self.config.get("storage_deposit", "blacklist_enabled", True)
        )
        cb1_compact = "Aktifkan Blacklist Gudang (Jangan simpan item blacklist)"
        cb1_normal = "Aktifkan Blacklist Gudang (Jangan pindahkan item yang cocok dengan Ikon Blacklist)"

        sw_row1 = ctk.CTkFrame(rule_inner, fg_color="transparent")
        sw_row1.pack(fill=tk.X, pady=(2, 0))
        self.sw_storage_bl = self._make_obsidian_switch(
            sw_row1, variable=self.var_storage_blacklist_enabled, text="", command=self._on_toggle_storage_blacklist
        )
        self.sw_storage_bl.configure(width=44)
        self.sw_storage_bl.pack(side=tk.LEFT, padx=(0, 6))
        lbl_cb1 = ctk.CTkLabel(
            sw_row1,
            text=cb1_compact if self.is_compact_mode else cb1_normal,
            text_color="#F3F4F6",
            font=("Segoe UI", 11, "bold"),
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=wrap_val
        )
        lbl_cb1.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self._responsive_labels.append((lbl_cb1, cb1_compact, cb1_normal))

        # Filter Pop-up Penutup Storage Card (Issue #6)
        self.box_popup_frame, pop_inner, self.lbl_popup_card_title = self._make_obsidian_card(
            container, "🛡️ FILTER POP-UP PENUTUP STORAGE", title_color="#F59E0B", bottom_pad=8
        )

        self.var_auto_dismiss_popup = tk.BooleanVar(value=self.config.get("storage_popup", "auto_dismiss", True))
        cb2_compact = "🛡️ Tutup otomatis popup yang terdeteksi sebelum proses Storage"
        cb2_normal = "🛡️ Tutup Otomatis Popup yang terdeteksi sebelum proses Storage (Klik judul popup -> Esc 1x)"

        sw_row2 = ctk.CTkFrame(pop_inner, fg_color="transparent")
        sw_row2.pack(fill=tk.X, pady=(0, 8))
        self.sw_auto_dismiss = self._make_obsidian_switch(
            sw_row2, variable=self.var_auto_dismiss_popup, text="", command=self._on_toggle_auto_dismiss_popup
        )
        self.sw_auto_dismiss.configure(width=44)
        self.sw_auto_dismiss.pack(side=tk.LEFT, padx=(0, 6))
        lbl_cb2 = ctk.CTkLabel(
            sw_row2,
            text=cb2_compact if self.is_compact_mode else cb2_normal,
            text_color="#D1D5DB",
            font=("Segoe UI", 11),
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=wrap_val
        )
        lbl_cb2.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self._responsive_labels.append((lbl_cb2, cb2_compact, cb2_normal))

        pop_btn_bar = ctk.CTkFrame(pop_inner, fg_color="transparent")
        pop_btn_bar.pack(fill=tk.X, pady=(0, 8))

        self._make_obsidian_btn(
            pop_btn_bar, "✂️ Tangkap Judul Popup", command=self.crop_popup_header_dialog, variant="warning", height=30
        ).pack(side=tk.LEFT, padx=(0, 8))
        self._make_obsidian_btn(
            pop_btn_bar, "🔄 Refresh", command=self.refresh_storage_popup_view, variant="secondary", height=30, bold=False
        ).pack(side=tk.LEFT)

        self.storage_popup_frame = ctk.CTkFrame(
            pop_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937"
        )
        self.storage_popup_frame.pack(fill=tk.X)

        self.refresh_storage_popup_view()

        # Blacklist Gudang Box (Full Width)
        self.box_storage_frame, bl_inner, self.lbl_storage_card_title = self._make_obsidian_card(
            container, "🚫 Daftar Blacklist Simpan Gudang (Item Ditinggal di Tas)",
            title_color="#EF4444", fill=tk.BOTH, expand=True, bottom_pad=4
        )

        btn_bar = ctk.CTkFrame(bl_inner, fg_color="transparent")
        btn_bar.pack(fill=tk.X, pady=(0, 8))

        self._make_obsidian_btn(
            btn_bar, "✂️ Tangkap Ikon Tas",
            command=lambda: self.crop_icon_dialog(target="storage_blacklist"),
            variant="primary", height=30
        ).pack(side=tk.LEFT, padx=(0, 8))
        self._make_obsidian_btn(
            btn_bar, "🔄 Refresh", command=self.refresh_storage_blacklist_view, variant="secondary", height=30, bold=False
        ).pack(side=tk.LEFT)

        self.storage_blacklist_frame = ctk.CTkFrame(
            bl_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937"
        )
        self.storage_blacklist_frame.pack(fill=tk.BOTH, expand=True)

        self.refresh_storage_blacklist_view()

    def crop_popup_header_dialog(self):
        """Allows user to visually select and crop a popup header title from game screen."""
        if not self.wm.hwnd:
            self.wm.find_window()
        if not self.wm.hwnd and sys.platform == "win32":
            messagebox.showerror("Game Tidak Ditemukan", "Jendela game Tantra belum terdeteksi!\nBuka game atau pilih jendela di tombol 'Cek Window'.")
            return

        self.wm.activate_window()
        time.sleep(0.35)
        client_img = self.screen.capture_client()

        def on_saved(rect):
            x1, y1, x2, y2 = rect
            if x2 <= x1 or y2 <= y1:
                return

            crop = client_img.crop((x1, y1, x2, y2))

            dlg = ctk.CTkToplevel(self)
            dlg.title("Nama / Jenis Popup")
            dlg.geometry("390x170")
            dlg.configure(fg_color="#131822")
            dlg.resizable(False, False)
            self._enable_dark_title_bar(dlg)

            ctk.CTkLabel(
                dlg,
                text="Beri nama untuk popup ini (misal: Notice, Quiz, Raffle):",
                text_color="#F3F4F6",
                font=("Segoe UI", 11)
            ).pack(padx=16, pady=(16, 6), anchor=tk.W)

            e_name = self._make_obsidian_entry(dlg, width=356, font_color="#F3F4F6", mono=False)
            e_name.insert(0, "Notice")
            e_name.pack(padx=16, pady=4, anchor=tk.W)
            e_name.focus_set()

            def do_save_popup():
                name = e_name.get().strip() or "popup"
                dest_path = self._get_unique_save_path(self.config.storage_popups_dir, name, ".png")
                crop.save(dest_path)
                dlg.destroy()
                self.refresh_storage_popup_view()
                self.append_log(f"🛡️ Filter popup '{dest_path.name}' berhasil ditambahkan ke daftar.")
                self.show_toast(f"✓ Popup '{dest_path.name}' berhasil ditambahkan!", level="success")

            btn_box = ctk.CTkFrame(dlg, fg_color="transparent")
            btn_box.pack(padx=16, pady=12, fill=tk.X)
            self._make_obsidian_btn(btn_box, "Simpan", command=do_save_popup, variant="success", height=30, width=90).pack(side=tk.LEFT, padx=(0, 8))
            self._make_obsidian_btn(btn_box, "Batal", command=dlg.destroy, variant="secondary", height=30, width=80, bold=False).pack(side=tk.LEFT)

        AreaSelectorWindow(self, "Pilih Judul Popup Storage", 1, 1, client_img, on_saved)

    def refresh_storage_popup_view(self):
        if not hasattr(self, 'storage_popup_frame'):
            return

        for widget in self.storage_popup_frame.winfo_children():
            widget.destroy()

        pop_dir = self.config.storage_popups_dir
        popups = sorted(list(pop_dir.glob("*.png")) + list(pop_dir.glob("*.jpg")), key=lambda p: p.name.lower())

        if hasattr(self, 'lbl_popup_card_title'):
            self.lbl_popup_card_title.configure(text=f"🛡️ FILTER POP-UP PENUTUP STORAGE ({len(popups)} POP-UP)")

        if not popups:
            ctk.CTkLabel(
                self.storage_popup_frame,
                text="Belum ada filter popup terdaftar. Klik 'Tangkap Judul Popup' untuk menambahkan (Notice, Quiz, dsb).",
                text_color="#9CA3AF",
                font=("Segoe UI", 11),
                wraplength=360 if self.is_compact_mode else 620
            ).pack(pady=14, padx=10)
            return

        list_scroll = ctk.CTkScrollableFrame(
            self.storage_popup_frame,
            fg_color="transparent",
            height=96,
            scrollbar_button_color="#1F2937",
            scrollbar_button_hover_color="#374151"
        )
        list_scroll.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self._stabilize_scrollable_frame(list_scroll)

        self._popup_images = []
        for p in popups:
            row = ctk.CTkFrame(list_scroll, fg_color="#161C28", corner_radius=7, border_width=1, border_color="#1F2937")
            row.pack(fill=tk.X, padx=4, pady=2)
            rpad = ctk.CTkFrame(row, fg_color="transparent")
            rpad.pack(fill=tk.X, padx=8, pady=5)

            try:
                pil_img = Image.open(p)
                w, h = pil_img.size
                ratio = min(60 / w, 24 / h, 1.0)
                disp_w = max(10, int(w * ratio))
                disp_h = max(10, int(h * ratio))
                ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(disp_w, disp_h))
                self._popup_images.append(ctk_img)
                ctk.CTkLabel(rpad, image=ctk_img, text="").pack(side=tk.LEFT, padx=(0, 8))
            except Exception:
                pass

            ctk.CTkLabel(rpad, text=p.stem, font=("Segoe UI", 11, "bold"), text_color="#F3F4F6").pack(side=tk.LEFT)
            ctk.CTkLabel(
                rpad, text="Auto-Close", font=("Consolas", 9, "bold"),
                fg_color="#3B2F12", text_color="#F59E0B", corner_radius=5, height=20, padx=6
            ).pack(side=tk.LEFT, padx=(8, 0))

            self._make_obsidian_btn(
                rpad, "Hapus", command=lambda path=p: self.delete_storage_popup_template(path),
                variant="secondary", height=24, width=60, font_size=10, bold=False
            ).pack(side=tk.RIGHT)

    def delete_storage_popup_template(self, path: Path):
        if messagebox.askyesno("Konfirmasi", f"Hapus template popup '{path.name}' dari Filter Popup Storage?"):
            try:
                path.unlink()
                self.refresh_storage_popup_view()
            except Exception as e:
                messagebox.showerror("Error", f"Gagal menghapus: {e}")

    def _on_toggle_auto_dismiss_popup(self):
        val = self.var_auto_dismiss_popup.get()
        self.config.set("storage_popup", "auto_dismiss", val)
        self.config.save()
        self.show_toast(f"Tutup Otomatis Popup {'diaktifkan' if val else 'dinonaktifkan'}", "info")

    def _on_toggle_storage_blacklist(self):
        self._on_toggle_blacklist_master(
            "storage_deposit", self.var_storage_blacklist_enabled, "Blacklist Simpan Gudang"
        )

    def refresh_storage_blacklist_view(self):
        self._refresh_blacklist_view("storage_deposit")

    def delete_storage_blacklist_icon(self, path: Path):
        self._delete_blacklist_icon("storage_deposit", path)

    # =========================================================================
    # TAB 5: Blacklist Tarik Gudang (Storage -> Tas) - Obsidian Dark
    # =========================================================================
    def _build_storage_withdraw_blacklist_tab(self):
        _, container = self._make_scroll_page(self.tab_storage_withdraw_blacklist)

        wrap_val = 380 if self.is_compact_mode else 720
        desc_compact = (
            "Aturan Gudang ➔ Tas:\n"
            "• 🚫 Blacklist: Item di daftar TIDAK ditarik (tetap di gudang).\n"
            "• ⚡ Item Lain: Ditarik ke tas sampai penuh untuk dijual ke NPC."
        )
        desc_normal = (
            "Aturan Penarikan Gudang (Storage) ke Tas (Inventory):\n"
            "• 🚫 BLACKLIST TARIK GUDANG: Item di daftar ini TIDAK AKAN ditarik ke tas (tetap aman di gudang, misal: Ore, Potion cadangan, Equip simpanan).\n"
            "• ⚡ SEMUA ITEM LAIN: Seluruh item selain Blacklist akan ditarik ke slot tas kosong sampai tas penuh untuk dijual ke pedagang."
        )

        _, rule_inner, _ = self._make_obsidian_card(container, bottom_pad=8)

        desc = ctk.CTkLabel(
            rule_inner,
            text=desc_compact if self.is_compact_mode else desc_normal,
            font=("Segoe UI", 11),
            text_color="#9CA3AF",
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=wrap_val
        )
        desc.pack(fill=tk.X, pady=(0, 8))
        self._responsive_labels.append((desc, desc_compact, desc_normal))

        self.var_storage_withdraw_blacklist_enabled = tk.BooleanVar(
            value=self.config.get("storage_withdraw", "blacklist_enabled", True)
        )
        cb1_compact = "Aktifkan Blacklist Tarik (Jangan tarik item blacklist)"
        cb1_normal = "Aktifkan Blacklist Tarik Gudang (Jangan tarik item yang cocok dengan Ikon Blacklist)"

        sw_row_w = ctk.CTkFrame(rule_inner, fg_color="transparent")
        sw_row_w.pack(fill=tk.X, pady=(2, 0))
        self.sw_withdraw_bl = self._make_obsidian_switch(
            sw_row_w, variable=self.var_storage_withdraw_blacklist_enabled, text="", command=self._on_toggle_storage_withdraw_blacklist
        )
        self.sw_withdraw_bl.configure(width=44)
        self.sw_withdraw_bl.pack(side=tk.LEFT, padx=(0, 6))
        lbl_w = ctk.CTkLabel(
            sw_row_w,
            text=cb1_compact if self.is_compact_mode else cb1_normal,
            text_color="#F3F4F6",
            font=("Segoe UI", 11, "bold"),
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=wrap_val
        )
        lbl_w.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self._responsive_labels.append((lbl_w, cb1_compact, cb1_normal))

        quick_row = ctk.CTkFrame(rule_inner, fg_color="transparent")
        quick_row.pack(fill=tk.X, pady=(8, 0))
        ctk.CTkLabel(
            quick_row, text="⚡ Aksi Cepat:", font=("Segoe UI", 10, "bold"), text_color="#9CA3AF"
        ).pack(side=tk.LEFT, padx=(0, 8))
        self._make_obsidian_btn(
            quick_row, "📤 Tarik Gudang",
            command=lambda: self.run_specific_task("storage_to_inv"),
            variant="primary", height=28, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(
            quick_row, "💰 Jual ke NPC",
            command=lambda: self.run_specific_task("inv_to_merchant"),
            variant="purple", height=28, font_size=10
        ).pack(side=tk.LEFT)

        # Blacklist Tarik Gudang Box
        self.box_storage_withdraw_frame, wd_inner, self.lbl_storage_withdraw_title = self._make_obsidian_card(
            container, "🚫 Daftar Blacklist Tarik Gudang (Item Ditinggal di Gudang)",
            title_color="#EF4444", fill=tk.BOTH, expand=True, bottom_pad=4
        )

        btn_bar = ctk.CTkFrame(wd_inner, fg_color="transparent")
        btn_bar.pack(fill=tk.X, pady=(0, 8))

        self._make_obsidian_btn(
            btn_bar, "✂️ Ikon Gudang",
            command=lambda: self.crop_icon_dialog(target="storage_withdraw_blacklist", source_area="storage"),
            variant="primary", height=30
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(
            btn_bar, "✂️ Ikon Tas",
            command=lambda: self.crop_icon_dialog(target="storage_withdraw_blacklist", source_area="inventory"),
            variant="secondary", height=30
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(
            btn_bar, "➕ Gambar",
            command=lambda: self.add_whitelist_icon(target="storage_withdraw_blacklist"),
            variant="secondary", height=30
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(
            btn_bar, "🔄 Refresh", command=self.refresh_storage_withdraw_blacklist_view,
            variant="secondary", height=30, bold=False
        ).pack(side=tk.LEFT)

        self.storage_withdraw_blacklist_frame = ctk.CTkFrame(
            wd_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937"
        )
        self.storage_withdraw_blacklist_frame.pack(fill=tk.BOTH, expand=True)

        self.refresh_storage_withdraw_blacklist_view()

    def _on_toggle_storage_withdraw_blacklist(self):
        self._on_toggle_blacklist_master(
            "storage_withdraw", self.var_storage_withdraw_blacklist_enabled, "Blacklist Tarik Gudang"
        )

    def refresh_storage_withdraw_blacklist_view(self):
        self._refresh_blacklist_view("storage_withdraw")

    def delete_storage_withdraw_blacklist_icon(self, path: Path):
        self._delete_blacklist_icon("storage_withdraw", path)

    # =========================================================================
    # TAB 6: Blacklist Jual Merchant NPC - Obsidian Dark
    # =========================================================================
    def _build_whitelist_tab(self):
        _, container = self._make_scroll_page(self.tab_whitelist)

        wrap_val = 380 if self.is_compact_mode else 720
        desc_compact = (
            "Aturan Jual ke Merchant NPC:\n"
            "• 🚫 Blacklist: Item di daftar TIDAK dijual (aman di tas).\n"
            "• ⚡ Item Lain: Langsung dijual ke toko NPC."
        )
        desc_normal = (
            "Daftar item yang TIDAK BOLEH dijual ke Merchant NPC (Blacklist Toko):\n"
            "• 🚫 BLACKLIST JUAL NPC: Item di daftar ini TIDAK AKAN dijual (tetap aman di tas, misal: Potion, Gear utama).\n"
            "• ⚡ SEMUA ITEM LAIN: Seluruh item selain Blacklist akan langsung dijual ke toko dan dikonfirmasi dengan tombol Enter."
        )

        _, rule_inner, _ = self._make_obsidian_card(container, bottom_pad=8)

        desc = ctk.CTkLabel(
            rule_inner,
            text=desc_compact if self.is_compact_mode else desc_normal,
            font=("Segoe UI", 11),
            text_color="#9CA3AF",
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=wrap_val
        )
        desc.pack(fill=tk.X, pady=(0, 8))
        self._responsive_labels.append((desc, desc_compact, desc_normal))

        self.var_merchant_blacklist_enabled = tk.BooleanVar(
            value=self.config.get("merchant_blacklist", "blacklist_enabled", True)
        )
        cb_m_compact = "Aktifkan Blacklist Jual NPC (Jangan jual item blacklist)"
        cb_m_normal = "Aktifkan Blacklist Jual NPC (Jangan jual item yang cocok dengan Ikon Blacklist)"

        sw_row_m = ctk.CTkFrame(rule_inner, fg_color="transparent")
        sw_row_m.pack(fill=tk.X, pady=(2, 0))
        self.sw_merchant_bl = self._make_obsidian_switch(
            sw_row_m,
            variable=self.var_merchant_blacklist_enabled,
            text="",
            command=lambda: self._on_toggle_blacklist_master(
                "merchant_blacklist", self.var_merchant_blacklist_enabled, "Blacklist Jual NPC"
            )
        )
        self.sw_merchant_bl.configure(width=44)
        self.sw_merchant_bl.pack(side=tk.LEFT, padx=(0, 6))
        lbl_m = ctk.CTkLabel(
            sw_row_m,
            text=cb_m_compact if self.is_compact_mode else cb_m_normal,
            text_color="#F3F4F6",
            font=("Segoe UI", 11, "bold"),
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=wrap_val
        )
        lbl_m.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self._responsive_labels.append((lbl_m, cb_m_compact, cb_m_normal))

        self.box_merchant_frame, merch_inner, self.lbl_merchant_bl_title = self._make_obsidian_card(
            container, "🚫 Daftar Blacklist Jual NPC (Item Ditinggal di Tas)",
            title_color="#EF4444", fill=tk.BOTH, expand=True, bottom_pad=4
        )

        bar = ctk.CTkFrame(merch_inner, fg_color="transparent")
        bar.pack(fill=tk.X, pady=(0, 8))

        self._make_obsidian_btn(
            bar, "✂️ Tangkap Ikon Tas", command=lambda: self.crop_icon_dialog(target="merchant"),
            variant="primary", height=30
        ).pack(side=tk.LEFT, padx=(0, 8))
        self._make_obsidian_btn(
            bar, "🔄 Refresh", command=self.refresh_whitelist_view,
            variant="secondary", height=30, bold=False
        ).pack(side=tk.LEFT)

        self.whitelist_frame = ctk.CTkFrame(
            merch_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937"
        )
        self.whitelist_frame.pack(fill=tk.BOTH, expand=True)

        self.refresh_whitelist_view()

    def refresh_whitelist_view(self):
        self._refresh_blacklist_view("merchant_blacklist")

    def delete_whitelist_icon(self, path: Path):
        self._delete_blacklist_icon("merchant_blacklist", path)

    _BLACKLIST_UI_SPECS = {
        "storage_deposit": {
            "dir_attr": "storage_blacklist_dir",
            "frame_attr": "storage_blacklist_frame",
            "title_attr": "lbl_storage_card_title",
            "images_attr": "_storage_bl_images",
            "vars_attr": "_storage_bl_vars",
            "label": "Blacklist Simpan Gudang",
            "title_prefix": "🚫 Daftar Blacklist Simpan Gudang",
            "empty_text": "Belum ada item dalam Blacklist Gudang.\nItem di sini tidak akan dipindahkan ke gudang (tetap di tas).",
            "active_badge": "Aktif • Ditinggal di Tas",
            "inactive_badge": "Nonaktif • Ikut Disimpan",
            "active_fg": "#45121B",
            "active_tc": "#FCA5A5",
            "scroll_height": 220,
        },
        "storage_withdraw": {
            "dir_attr": "storage_withdraw_blacklist_dir",
            "frame_attr": "storage_withdraw_blacklist_frame",
            "title_attr": "lbl_storage_withdraw_title",
            "images_attr": "_storage_withdraw_bl_images",
            "vars_attr": "_storage_withdraw_bl_vars",
            "label": "Blacklist Tarik Gudang",
            "title_prefix": "🚫 Daftar Blacklist Tarik Gudang",
            "empty_text": "Belum ada item dalam Blacklist Tarik Gudang.\nItem di sini tidak akan ditarik dari gudang ke tas.",
            "active_badge": "Aktif • Tinggal di Gudang",
            "inactive_badge": "Nonaktif • Ikut Ditarik",
            "active_fg": "#3B2F12",
            "active_tc": "#F59E0B",
            "scroll_height": 290,
        },
        "merchant_blacklist": {
            "dir_attr": "merchant_blacklist_dir",
            "frame_attr": "whitelist_frame",
            "title_attr": "lbl_merchant_bl_title",
            "images_attr": "_icon_images",
            "vars_attr": "_merchant_bl_vars",
            "label": "Blacklist Jual NPC",
            "title_prefix": "🚫 Daftar Blacklist Jual NPC",
            "empty_text": "Belum ada item dalam Blacklist Jual NPC.\nItem di sini tidak akan dijual ke toko (tetap aman di tas).",
            "active_badge": "Aktif • Ditinggal di Tas",
            "inactive_badge": "Nonaktif • Ikut Dijual",
            "active_fg": "#45121B",
            "active_tc": "#FCA5A5",
            "scroll_height": 300,
        },
    }

    def _get_ordered_blacklist_icons(self, section_key: str, bl_dir: Path):
        """Returns blacklist icon Paths ordered by saved config item_order, then case-insensitive name."""
        alpha_icons = sorted(list(bl_dir.glob("*.png")) + list(bl_dir.glob("*.jpg")), key=lambda p: p.name.lower())
        file_map = {p.name: p for p in alpha_icons}
        saved_order = list(self.config.get(section_key, "item_order", []) or [])
        ordered = []
        seen = set()
        for name in saved_order:
            if name in file_map and name not in seen:
                ordered.append(file_map[name])
                seen.add(name)
        for p in alpha_icons:
            if p.name not in seen:
                ordered.append(p)
                seen.add(p.name)
        return ordered

    def _on_toggle_blacklist_master(self, section_key: str, var: tk.BooleanVar, label: str):
        val = bool(var.get())
        cfg = self.config.data.setdefault(section_key, {})
        cfg["blacklist_enabled"] = val
        self.config.save()
        self.append_log(f"{label} diatur ke: {'AKTIF' if val else 'NON-AKTIF'}")
        self.show_toast(f"{label} {'diaktifkan' if val else 'dinonaktifkan'}", "info")

    def _update_blacklist_title_count(self, section_key: str, icons, disabled_set):
        spec = self._BLACKLIST_UI_SPECS[section_key]
        active_cnt = sum(1 for p in icons if p.name not in disabled_set)
        title_lbl = getattr(self, spec["title_attr"], None)
        if title_lbl is not None:
            title_lbl.configure(text=f"{spec['title_prefix']} ({active_cnt}/{len(icons)} Item Aktif)")
        return active_cnt

    def _toggle_blacklist_item(self, section_key: str, filename: str, var_en: tk.BooleanVar, badge_wrap: ctk.CTkFrame, badge_lbl: ctk.CTkLabel, name_lbl: ctk.CTkLabel):
        spec = self._BLACKLIST_UI_SPECS[section_key]
        is_active = bool(var_en.get())
        cfg = self.config.data.setdefault(section_key, {})
        disabled_list = list(cfg.get("disabled_items", []) or [])

        if is_active:
            disabled_list = [x for x in disabled_list if x != filename]
            badge_wrap.configure(fg_color=spec["active_fg"])
            badge_lbl.configure(text=spec["active_badge"], text_color=spec["active_tc"])
            name_lbl.configure(text_color="#F3F4F6")
        else:
            if filename not in disabled_list:
                disabled_list.append(filename)
            badge_wrap.configure(fg_color="#1F2937")
            badge_lbl.configure(text=spec["inactive_badge"], text_color="#9CA3AF")
            name_lbl.configure(text_color="#9CA3AF")

        cfg["disabled_items"] = disabled_list
        self.config.save()

        bl_dir = getattr(self.config, spec["dir_attr"])
        icons = self._get_ordered_blacklist_icons(section_key, bl_dir)
        active_cnt = self._update_blacklist_title_count(section_key, icons, set(disabled_list))
        status_word = "diaktifkan" if is_active else "dinonaktifkan"
        self.append_log(f"[{spec['label']}] Item '{Path(filename).stem}' {status_word} ({active_cnt}/{len(icons)} aktif).")

    @staticmethod
    def _reorder_list_item(order: List[str], filename: str, direction: str) -> Optional[List[str]]:
        """Moves filename ('top', 'up', 'down') inside order list; returns new list or None if unchanged."""
        if filename not in order:
            return None
        idx = order.index(filename)
        if direction == "top":
            new_idx = 0
        elif direction == "up":
            new_idx = max(0, idx - 1)
        elif direction == "down":
            new_idx = min(len(order) - 1, idx + 1)
        else:
            return None
        if new_idx == idx:
            return None
        updated = list(order)
        updated.pop(idx)
        updated.insert(new_idx, filename)
        return updated

    def _move_blacklist_item(self, section_key: str, filename: str, direction: str):
        """Moves an item to top/up/down inside the blacklist ordering and persists to config."""
        spec = self._BLACKLIST_UI_SPECS[section_key]
        bl_dir = getattr(self.config, spec["dir_attr"])
        icons = self._get_ordered_blacklist_icons(section_key, bl_dir)
        updated = self._reorder_list_item([p.name for p in icons], filename, direction)
        if updated is None:
            return
        new_pos = updated.index(filename) + 1
        cfg = self.config.data.setdefault(section_key, {})
        cfg["item_order"] = updated
        self.config.save()
        self._refresh_blacklist_view(section_key)
        self.append_log(f"[{spec['label']}] Urutan '{Path(filename).stem}' dipindah ke posisi #{new_pos}.")

    def _delete_blacklist_icon(self, section_key: str, path: Path):
        spec = self._BLACKLIST_UI_SPECS[section_key]
        if messagebox.askyesno("Konfirmasi", f"Hapus '{path.name}' dari {spec['label']}?"):
            try:
                fname = path.name
                path.unlink()
                cfg = self.config.data.get(section_key, {})
                changed = False
                for list_key in ("disabled_items", "item_order"):
                    if list_key in cfg and isinstance(cfg[list_key], list):
                        cfg[list_key] = [x for x in cfg[list_key] if x != fname]
                        changed = True
                if changed:
                    self.config.save()
                self._refresh_blacklist_view(section_key)
            except Exception as e:
                messagebox.showerror("Error", f"Gagal menghapus: {e}")

    def _refresh_blacklist_view(self, section_key: str):
        spec = self._BLACKLIST_UI_SPECS[section_key]
        frame = getattr(self, spec["frame_attr"])
        for widget in frame.winfo_children():
            widget.destroy()

        bl_dir = getattr(self.config, spec["dir_attr"])
        icons = self._get_ordered_blacklist_icons(section_key, bl_dir)
        disabled_set = set(self.config.get(section_key, "disabled_items", []) or [])
        self._update_blacklist_title_count(section_key, icons, disabled_set)

        if not icons:
            ctk.CTkLabel(
                frame,
                text=spec["empty_text"],
                text_color="#9CA3AF",
                font=("Segoe UI", 11)
            ).pack(pady=30, padx=10)
            return

        list_scroll = ctk.CTkScrollableFrame(
            frame,
            fg_color="transparent",
            height=spec["scroll_height"],
            scrollbar_button_color="#1F2937",
            scrollbar_button_hover_color="#374151"
        )
        list_scroll.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self._stabilize_scrollable_frame(list_scroll)

        images_list = []
        vars_list = []
        setattr(self, spec["images_attr"], images_list)
        setattr(self, spec["vars_attr"], vars_list)

        total = len(icons)
        for idx, p in enumerate(icons):
            is_enabled = p.name not in disabled_set
            row = ctk.CTkFrame(list_scroll, fg_color="#161C28", corner_radius=7, border_width=1, border_color="#1F2937")
            row.pack(fill=tk.X, padx=4, pady=3)
            rpad = ctk.CTkFrame(row, fg_color="transparent")
            rpad.pack(fill=tk.X, padx=8, pady=6)

            var_en = tk.BooleanVar(value=is_enabled)
            vars_list.append(var_en)

            sw_holder = ctk.CTkFrame(rpad, fg_color="transparent")
            sw_holder.pack(side=tk.LEFT, padx=(0, 4))

            try:
                pil_img = Image.open(p)
                ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(30, 30))
                images_list.append(ctk_img)
                ctk.CTkLabel(rpad, image=ctk_img, text="").pack(side=tk.LEFT, padx=(0, 8))
            except Exception:
                pass

            # Pack right-side actions right-to-left: [Top] [▲] [▼] [Hapus]
            self._make_obsidian_btn(
                rpad, "Hapus", command=lambda path=p, sk=section_key: self._delete_blacklist_icon(sk, path),
                variant="secondary", height=26, width=48, font_size=10, bold=False
            ).pack(side=tk.RIGHT)

            btn_down = self._make_obsidian_btn(
                rpad, "▼", command=lambda fn=p.name, sk=section_key: self._move_blacklist_item(sk, fn, "down"),
                variant="secondary", height=26, width=24, font_size=10, bold=True
            )
            if idx == total - 1:
                btn_down.configure(state="disabled")
            btn_down.pack(side=tk.RIGHT, padx=(0, 3))

            btn_up = self._make_obsidian_btn(
                rpad, "▲", command=lambda fn=p.name, sk=section_key: self._move_blacklist_item(sk, fn, "up"),
                variant="secondary", height=26, width=24, font_size=10, bold=True
            )
            if idx == 0:
                btn_up.configure(state="disabled")
            btn_up.pack(side=tk.RIGHT, padx=(0, 3))

            btn_top = self._make_obsidian_btn(
                rpad, "Top", command=lambda fn=p.name, sk=section_key: self._move_blacklist_item(sk, fn, "top"),
                variant="secondary", height=26, width=32, font_size=9, bold=True
            )
            if idx == 0:
                btn_top.configure(state="disabled")
            btn_top.pack(side=tk.RIGHT, padx=(0, 3))

            info_col = ctk.CTkFrame(rpad, fg_color="transparent")
            info_col.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

            name_lbl = ctk.CTkLabel(
                info_col,
                text=f"{idx + 1}. {p.stem}",
                font=("Segoe UI", 11, "bold"),
                text_color="#F3F4F6" if is_enabled else "#9CA3AF",
                anchor="w"
            )
            name_lbl.pack(anchor="w")

            badge_wrap = ctk.CTkFrame(
                info_col,
                fg_color=spec["active_fg"] if is_enabled else "#1F2937",
                corner_radius=5
            )
            badge_wrap.pack(anchor="w", pady=(3, 0))

            badge = ctk.CTkLabel(
                badge_wrap,
                text=spec["active_badge"] if is_enabled else spec["inactive_badge"],
                font=("Segoe UI", 9, "bold"),
                fg_color="transparent",
                text_color=spec["active_tc"] if is_enabled else "#9CA3AF",
                height=16
            )
            badge.pack(padx=8, pady=2)

            sw = self._make_obsidian_switch(
                sw_holder,
                variable=var_en,
                text="",
                command=lambda sk=section_key, fn=p.name, v=var_en, bw=badge_wrap, b=badge, nl=name_lbl: self._toggle_blacklist_item(sk, fn, v, bw, b, nl)
            )
            sw.configure(width=42)
            sw.pack()

    def _get_target_dir_and_title(self, target: str):
        if target == "storage_withdraw_blacklist":
            return self.config.storage_withdraw_blacklist_dir, "Blacklist Tarik Gudang"
        elif target == "storage_blacklist":
            return self.config.storage_blacklist_dir, "Blacklist Simpan Gudang"
        elif target == "vending_items":
            return self.config.vending_items_dir, "Auto Vending"
        elif target == "arrow_packs":
            return self.config.arrow_packs_dir, "Auto Expand Arrow"
        else:
            return self.config.merchant_blacklist_dir, "Blacklist Jual NPC"

    def _refresh_target_view(self, target: str, added_filename: Optional[str] = None):
        """Refreshes the matching list view after adding/cropping an icon."""
        if target == "storage_withdraw_blacklist":
            self.refresh_storage_withdraw_blacklist_view()
        elif target == "storage_blacklist":
            self.refresh_storage_blacklist_view()
        elif target == "vending_items":
            if added_filename:
                v_cfg = self.config.data.setdefault("auto_vending", {})
                items_meta = v_cfg.setdefault("items", {})
                items_meta.setdefault(added_filename, {"enabled": True, "item_type": "single", "qty": 1, "price": 0})
                self.config.save()
            self._refresh_vending_items_view()
            if added_filename:
                self.after(80, lambda fn=added_filename: self._open_vending_item_editor(fn))
        elif target == "arrow_packs":
            if added_filename:
                arr_cfg = self.config.data.setdefault("arrow_expand", {})
                items_meta = arr_cfg.setdefault("items", {})
                pack_size = 3 if ("x3" in added_filename.lower() or "3" in Path(added_filename).stem) else 10
                items_meta.setdefault(added_filename, {"enabled": True, "pack_size": pack_size})
                self.config.save()
            self._refresh_arrow_packs_view()
        else:
            self.refresh_whitelist_view()

    def _get_unique_save_path(self, target_dir: Path, base_name: str, ext: str = ".png") -> Path:
        """
        Generates a non-overwriting file path.
        If 'base_name.png' exists, produces 'base_name_2.png', 'base_name_3.png', etc.
        Ensures existing blacklist items are never overwritten when adding new ones.
        """
        clean_name = base_name.strip()
        if clean_name.lower().endswith(ext.lower()):
            clean_name = clean_name[:-len(ext)]
        if not clean_name:
            clean_name = "item"

        candidate = target_dir / f"{clean_name}{ext}"
        if not candidate.exists():
            return candidate

        idx = 2
        while True:
            candidate = target_dir / f"{clean_name}_{idx}{ext}"
            if not candidate.exists():
                return candidate
            idx += 1

    def add_whitelist_icon(self, target: str = "storage_blacklist"):
        target_dir, target_name = self._get_target_dir_and_title(target)

        f = filedialog.askopenfilename(
            title=f"Pilih Gambar Ikon Item ({target_name})",
            filetypes=[("Image files", "*.png;*.jpg;*.jpeg;*.bmp")]
        )
        if f:
            src = Path(f)
            dest = self._get_unique_save_path(target_dir, src.stem, src.suffix or ".png")
            try:
                im = Image.open(src)
                im.save(dest)
                self._refresh_target_view(target, added_filename=dest.name)
                self.append_log(f"Ikon ditambahkan ke {target_name}: '{dest.name}'.")
                self.show_toast(f"✓ Ikon '{dest.name}' berhasil ditambahkan ke {target_name}!", level="success")
            except Exception as e:
                messagebox.showerror("Error", f"Gagal menyimpan ikon: {e}")

    def crop_icon_dialog(self, target: str = "storage_blacklist", source_area: str = "inventory"):
        target_dir, target_name = self._get_target_dir_and_title(target)

        is_storage_src = (source_area == "storage")
        if is_storage_src:
            store_cfg = self.config.get("storage", {})
            cols = int(store_cfg.get("cols", 10))
            rows = int(store_cfg.get("rows", 12))
            source_label = "Gudang (Storage)"
        else:
            inv_cfg = self.config.get("inventory", {})
            cols = int(inv_cfg.get("cols", 6))
            rows = int(inv_cfg.get("rows", 4))
            source_label = "Tas (Inventory)"

        win = ctk.CTkToplevel(self)
        win.title(f"Potong Ikon Slot {source_label} ({target_name})")
        win.geometry("450x410")
        win.configure(fg_color="#131822")
        win.resizable(False, False)
        self._enable_dark_title_bar(win)

        ctk.CTkLabel(
            win,
            text=f"Potong Ikon dari Slot {source_label}\n({target_name})",
            font=("Segoe UI", 13, "bold"),
            text_color="#60A5FA"
        ).pack(pady=(14, 4))

        ctk.CTkLabel(
            win,
            text=f"Grid {source_label} Terkalibrasi: {cols} Kolom x {rows} Baris ({cols * rows} Slot)",
            font=("Segoe UI", 10),
            text_color="#9CA3AF"
        ).pack(pady=(0, 10))

        f_grid = ctk.CTkFrame(win, fg_color="transparent")
        f_grid.pack(pady=4)

        ctk.CTkLabel(f_grid, text=f"Kolom (1 - {cols}):", text_color="#F3F4F6", font=("Segoe UI", 11)).grid(row=0, column=0, padx=6, pady=4, sticky=tk.W)
        col_entry = self._make_obsidian_entry(f_grid, width=90, font_color="#F3F4F6")
        col_entry.insert(0, "1")
        col_entry.grid(row=0, column=1, padx=6, pady=4, sticky=tk.W)

        ctk.CTkLabel(f_grid, text=f"Baris (1 - {rows}):", text_color="#F3F4F6", font=("Segoe UI", 11)).grid(row=1, column=0, padx=6, pady=4, sticky=tk.W)
        row_entry = self._make_obsidian_entry(f_grid, width=90, font_color="#F3F4F6")
        row_entry.insert(0, "1")
        row_entry.grid(row=1, column=1, padx=6, pady=4, sticky=tk.W)

        ctk.CTkLabel(f_grid, text="Nama Item:", text_color="#F3F4F6", font=("Segoe UI", 11)).grid(row=2, column=0, padx=6, pady=4, sticky=tk.W)
        name_entry = self._make_obsidian_entry(f_grid, width=180, font_color="#F3F4F6", mono=False)
        name_entry.insert(0, "item_baru")
        name_entry.grid(row=2, column=1, padx=6, pady=4, sticky=tk.W)

        # Preview Container
        f_prev = ctk.CTkFrame(win, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937")
        f_prev.pack(pady=10, padx=20)

        lbl_img_prev = ctk.CTkLabel(f_prev, text="[ Belum ada preview ]", text_color="#9CA3AF", width=160, height=56)
        lbl_img_prev.pack(padx=12, pady=8)

        lbl_status = ctk.CTkLabel(win, text="Klik 'Ambil / Preview Slot' untuk melihat gambar dari game.", font=("Segoe UI", 10), text_color="#9CA3AF")
        lbl_status.pack(pady=(0, 8))

        current_crop = [None]
        preview_tk = [None]

        def get_active_crop():
            try:
                c = int(col_entry.get().strip()) - 1
                r = int(row_entry.get().strip()) - 1
                if not (0 <= c < cols and 0 <= r < rows):
                    messagebox.showwarning("Rentang Tidak Valid", f"Kolom harus 1..{cols} dan Baris harus 1..{rows}!")
                    return None

                if not self.wm.hwnd:
                    self.wm.find_window()

                if not self.wm.hwnd and sys.platform == "win32":
                    messagebox.showerror("Game Tidak Ditemukan", "Jendela game Tantra belum terdeteksi!\nPastikan game berjalan di layar atau pilih di tombol 'Cek Jendela Game'.")
                    return None

                # Activate game window and wait for DWM render
                self.wm.activate_window()
                time.sleep(0.35)

                client_img = self.screen.capture_client()
                if is_storage_src:
                    crop = self.bot.get_storage_slot_crop(client_img, c, r)
                else:
                    crop = self.bot.get_inventory_slot_crop(client_img, c, r)
                return crop
            except Exception as ex:
                messagebox.showerror("Error", f"Gagal mengambil slot: {ex}")
                return None

        def do_preview():
            crop = get_active_crop()
            if crop is None:
                return

            current_crop[0] = crop
            is_empty = self.matcher.is_slot_empty(crop)

            ctk_img = ctk.CTkImage(light_image=crop, dark_image=crop, size=(48, 48))
            preview_tk[0] = ctk_img
            lbl_img_prev.configure(image=ctk_img, text="", width=48, height=48)

            if is_empty:
                lbl_status.configure(text="⚠️ Slot terdeteksi KOSONG / Blank. Pastikan slot ada isinya!", text_color="#EF4444")
            else:
                lbl_status.configure(text="✓ Ikon item berhasil tertangkap!", text_color="#10B981")

        def do_save():
            if current_crop[0] is None:
                do_preview()
            if current_crop[0] is None:
                return

            c = int(col_entry.get().strip())
            r = int(row_entry.get().strip())
            name = name_entry.get().strip() or f"item_c{c}_r{r}"

            save_path = self._get_unique_save_path(target_dir, name, ".png")
            current_crop[0].save(save_path)

            win.destroy()
            self._refresh_target_view(target, added_filename=save_path.name)
            self.append_log(f"✂️ Ikon [{r},{c}] disimpan ke {target_name}: '{save_path.name}'.")
            if target != "vending_items":
                messagebox.showinfo(
                    "Sukses",
                    f"Berhasil memotong ikon slot [{r},{c}] dan disimpan ke '{target_name}' sebagai:\n\n"
                    f"📄 {save_path.name}\n\n"
                    f"✓ Data item lama tidak tertimpa dan jumlah item berhasil bertambah!"
                )

        btn_bar = ctk.CTkFrame(win, fg_color="transparent")
        btn_bar.pack(pady=6)

        self._make_obsidian_btn(btn_bar, "🔍 Ambil / Preview Slot", command=do_preview, variant="primary", height=32).pack(side=tk.LEFT, padx=6)
        self._make_obsidian_btn(btn_bar, "💾 Simpan Ikon", command=do_save, variant="success", height=32).pack(side=tk.LEFT, padx=6)

    # =========================================================================
    # TAB 6B: Auto Vending (Personal Store Automation) - Obsidian Dark
    # =========================================================================
    def _build_vending_tab(self):
        _, container = self._make_scroll_page(self.tab_vending)

        v_cfg = self.config.get("auto_vending", {}) or {}
        wrap_val = 380 if self.is_compact_mode else 720
        desc_compact = (
            "Alur Auto Vending:\n"
            "• Potong item tas + atur Tipe (Single/Bulk), Qty, & Harga.\n"
            "• Klik Jalankan: tekan 'i' -> Vendor -> isi slot otomatis (SETA Off=24 / On=48)."
        )
        desc_normal = (
            "Cara Kerja Auto Vending (Toko Personal / Vendor):\n"
            "• Tahap Persiapan: Potong ikon item dari Tas lalu tentukan apakah item Single atau Bulk (Quantity + Harga Rupiah).\n"
            "• Eksekusi Otomatis: Buka Inventory ('i') -> klik Vendor -> klik item terdaftar -> input Quantity (jika Bulk) & Harga + Enter.\n"
            "• Item yang tidak terdaftar / dinonaktifkan akan dilewati otomatis. Kuota: 24 slot (SETA Off) / 48 slot (SETA On)."
        )

        _, cfg_inner, _ = self._make_obsidian_card(container, "🏪 PENGATURAN AUTO VENDING", title_color="#60A5FA", bottom_pad=8)

        desc = ctk.CTkLabel(
            cfg_inner,
            text=desc_compact if self.is_compact_mode else desc_normal,
            font=("Segoe UI", 11),
            text_color="#9CA3AF",
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=wrap_val
        )
        desc.pack(fill=tk.X, pady=(0, 8))
        self._responsive_labels.append((desc, desc_compact, desc_normal))

        self.var_vending_seta = tk.BooleanVar(value=bool(v_cfg.get("seta_enabled", False)))

        sw_row1 = ctk.CTkFrame(cfg_inner, fg_color="transparent")
        sw_row1.pack(fill=tk.X, pady=(0, 8))
        self.sw_vending_seta = self._make_obsidian_switch(
            sw_row1, variable=self.var_vending_seta,
            text="💎 SETA Aktif (48 Slot Vendor — jika OFF maksimal 24 Slot)",
            command=self._save_vending_settings, text_color="#F59E0B"
        )
        self.sw_vending_seta.pack(side=tk.LEFT)

        param_row = ctk.CTkFrame(cfg_inner, fg_color="transparent")
        param_row.pack(fill=tk.X, pady=(0, 8))
        ctk.CTkLabel(param_row, text="Akurasi Match:", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
        self.entry_vending_thresh = self._make_obsidian_entry(param_row, width=54, font_color="#60A5FA")
        self.entry_vending_thresh.insert(0, str(v_cfg.get("match_threshold", 0.65)))
        self.entry_vending_thresh.pack(side=tk.LEFT, padx=(4, 10))

        sp_lvl = int(self.config.get("delays", "speed_level", 5) or 5)
        self.lbl_vending_speed = ctk.CTkLabel(
            param_row,
            text=f"Kecepatan: Lv.{sp_lvl}/10",
            font=("Consolas", 10, "bold"),
            text_color="#34D399"
        )
        self.lbl_vending_speed.pack(side=tk.LEFT, padx=(0, 10))

        self.lbl_vending_quota = ctk.CTkLabel(
            param_row,
            text=f"Kuota: {'48 Slot (SETA)' if v_cfg.get('seta_enabled', False) else '24 Slot'}",
            font=("Consolas", 10, "bold"),
            text_color="#F59E0B" if v_cfg.get("seta_enabled", False) else "#93C5FD"
        )
        self.lbl_vending_quota.pack(side=tk.LEFT)

        coord_row = ctk.CTkFrame(cfg_inner, fg_color="transparent")
        coord_row.pack(fill=tk.X, pady=(0, 8))
        vx = int(v_cfg.get("vendor_btn_x", 0) or 0)
        vy = int(v_cfg.get("vendor_btn_y", 0) or 0)
        self.lbl_vendor_btn_pos = ctk.CTkLabel(
            coord_row,
            text=f"Tombol Vendor: ({vx}, {vy})" if (vx > 0 and vy > 0) else "Tombol Vendor: Auto-Detect",
            font=("Consolas", 10),
            text_color="#9CA3AF"
        )
        self.lbl_vendor_btn_pos.pack(side=tk.LEFT, padx=(0, 8))
        self._make_obsidian_btn(
            coord_row, "🎯 Kalibrasi Vendor", command=self._calibrate_vendor_button, variant="secondary", height=28, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(
            coord_row, "💾 Simpan", command=self._save_vending_settings, variant="success", height=28, font_size=10
        ).pack(side=tk.LEFT)

        quick_row = ctk.CTkFrame(cfg_inner, fg_color="transparent")
        quick_row.pack(fill=tk.X)
        ctk.CTkLabel(
            quick_row, text="⚡ Aksi Cepat:", font=("Segoe UI", 10, "bold"), text_color="#9CA3AF"
        ).pack(side=tk.LEFT, padx=(0, 8))
        self._make_obsidian_btn(
            quick_row, "🏪 Jalankan Vending",
            command=lambda: self.run_specific_task("auto_vending"),
            variant="success", height=28, font_size=10
        ).pack(side=tk.LEFT)

        # Registered Vending Items Card
        _, list_inner, self.lbl_vending_card_title = self._make_obsidian_card(
            container, "📦 Daftar Item Auto Vending (0 Aktif)", title_color="#10B981", fill=tk.BOTH, expand=True, bottom_pad=4
        )

        btn_bar = ctk.CTkFrame(list_inner, fg_color="transparent")
        btn_bar.pack(fill=tk.X, pady=(0, 8))

        self._make_obsidian_btn(
            btn_bar, "✂️ Item Tas", command=lambda: self.crop_icon_dialog(target="vending_items"),
            variant="primary", height=30, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(
            btn_bar, "➕ Gambar", command=lambda: self.add_whitelist_icon(target="vending_items"),
            variant="secondary", height=30, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(
            btn_bar, "🔄 Refresh", command=self._refresh_vending_items_view,
            variant="secondary", height=30, font_size=10, bold=False
        ).pack(side=tk.LEFT)

        self.vending_items_frame = ctk.CTkFrame(
            list_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937"
        )
        self.vending_items_frame.pack(fill=tk.BOTH, expand=True)

        self._refresh_vending_items_view()

    def _calibrate_vendor_button(self):
        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()

        def on_saved(rect):
            x1, y1, x2, y2 = rect
            cx = (x1 + x2) // 2
            cy = (y1 + y2) // 2
            v_cfg = self.config.data.setdefault("auto_vending", {})
            v_cfg["vendor_btn_x"] = cx
            v_cfg["vendor_btn_y"] = cy
            self.config.save()
            if hasattr(self, "lbl_vendor_btn_pos"):
                self.lbl_vendor_btn_pos.configure(text=f"Tombol Vendor: ({cx}, {cy})")
            self.append_log(f"🏪 [Auto Vending] Posisi tombol Vendor disimpan: ({cx}, {cy}).")
            self.show_toast("✓ Posisi tombol Vendor disimpan!", level="success")

        AreaSelectorWindow(self, "Tombol 'Vendor' di Inventory", 1, 1, client_img, on_saved)

    def _save_vending_settings(self, silent: bool = False):
        try:
            v_cfg = self.config.data.setdefault("auto_vending", {})
            seta_on = bool(self.var_vending_seta.get()) if hasattr(self, "var_vending_seta") else False
            thresh = max(0.35, min(0.99, float(self.entry_vending_thresh.get().strip())))

            v_cfg["seta_enabled"] = seta_on
            v_cfg["match_threshold"] = thresh
            self.config.save()

            if hasattr(self, "lbl_vending_quota"):
                self.lbl_vending_quota.configure(
                    text=f"Kuota: {'48 Slot (SETA)' if seta_on else '24 Slot'}",
                    text_color="#F59E0B" if seta_on else "#93C5FD"
                )
            if not silent:
                self.append_log(f"🏪 [Auto Vending] Pengaturan disimpan (SETA={'ON (48)' if seta_on else 'OFF (24)'}).")
                self.show_toast("✓ Pengaturan Auto Vending disimpan!", level="success")
        except Exception as e:
            if not silent:
                self.show_toast(f"Gagal menyimpan Auto Vending: {e}", level="error")

    def _toggle_vending_item(self, filename: str, var_en: tk.BooleanVar):
        v_cfg = self.config.data.setdefault("auto_vending", {})
        items_meta = v_cfg.setdefault("items", {})
        meta = items_meta.setdefault(filename, {"enabled": True, "item_type": "single", "qty": 1, "price": 0})
        meta["enabled"] = bool(var_en.get())
        self.config.save()
        self._refresh_vending_items_view()

    def _move_vending_item(self, filename: str, direction: str):
        icons = self._get_ordered_blacklist_icons("auto_vending", self.config.vending_items_dir)
        updated = self._reorder_list_item([p.name for p in icons], filename, direction)
        if updated is None:
            return
        v_cfg = self.config.data.setdefault("auto_vending", {})
        v_cfg["item_order"] = updated
        self.config.save()
        self._refresh_vending_items_view()

    def _delete_vending_item(self, path: Path):
        if messagebox.askyesno("Konfirmasi", f"Hapus item '{path.stem}' dari daftar Auto Vending?"):
            try:
                fname = path.name
                path.unlink()
                v_cfg = self.config.data.get("auto_vending", {})
                if isinstance(v_cfg.get("items"), dict):
                    v_cfg["items"].pop(fname, None)
                if isinstance(v_cfg.get("item_order"), list):
                    v_cfg["item_order"] = [x for x in v_cfg["item_order"] if x != fname]
                self.config.save()
                self._refresh_vending_items_view()
            except Exception as e:
                messagebox.showerror("Error", f"Gagal menghapus item: {e}")

    def _open_vending_item_editor(self, filename: str):
        v_cfg = self.config.data.setdefault("auto_vending", {})
        items_meta = v_cfg.setdefault("items", {})
        meta = items_meta.get(filename, {"enabled": True, "item_type": "single", "qty": 1, "price": 0})

        dlg = ctk.CTkToplevel(self)
        dlg.title(f"Atur Harga Vending: {Path(filename).stem}")
        dlg.geometry("390x285")
        dlg.configure(fg_color="#131822")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()
        self._enable_dark_title_bar(dlg)

        ctk.CTkLabel(
            dlg, text=f"🏪 Konfigurasi Item: {Path(filename).stem}",
            font=("Segoe UI", 13, "bold"), text_color="#60A5FA"
        ).pack(pady=(14, 8))

        form = ctk.CTkFrame(dlg, fg_color="transparent")
        form.pack(fill=tk.X, padx=22, pady=4)

        var_type = tk.StringVar(value=str(meta.get("item_type", "single")).lower())

        ctk.CTkLabel(form, text="Jenis Item:", font=("Segoe UI", 11), text_color="#F3F4F6").grid(row=0, column=0, sticky=tk.W, pady=6)
        type_row = ctk.CTkFrame(form, fg_color="transparent")
        type_row.grid(row=0, column=1, sticky=tk.W, padx=(10, 0), pady=6)

        ctk.CTkLabel(form, text="Quantity Jual:", font=("Segoe UI", 11), text_color="#F3F4F6").grid(row=1, column=0, sticky=tk.W, pady=6)
        entry_qty = self._make_obsidian_entry(form, width=160, font_color="#F59E0B")
        entry_qty.insert(0, str(max(1, int(meta.get("qty", 1) or 1))))
        entry_qty.grid(row=1, column=1, sticky=tk.W, padx=(10, 0), pady=6)

        def _sync_qty_state():
            if var_type.get() == "bulk":
                entry_qty.configure(state="normal", fg_color="#0E121A")
            else:
                entry_qty.configure(state="disabled", fg_color="#1A2230")

        ctk.CTkRadioButton(
            type_row, text="Single (Satuan)", variable=var_type, value="single", command=_sync_qty_state,
            font=("Segoe UI", 11), text_color="#F3F4F6", fg_color="#3B82F6"
        ).pack(side=tk.LEFT, padx=(0, 10))
        ctk.CTkRadioButton(
            type_row, text="Bulk (Tumpuk)", variable=var_type, value="bulk", command=_sync_qty_state,
            font=("Segoe UI", 11), text_color="#F3F4F6", fg_color="#3B82F6"
        ).pack(side=tk.LEFT)
        _sync_qty_state()

        ctk.CTkLabel(form, text="Harga (Rupiah):", font=("Segoe UI", 11), text_color="#F3F4F6").grid(row=2, column=0, sticky=tk.W, pady=6)
        entry_price = self._make_obsidian_entry(form, width=160, font_color="#34D399")
        cur_price = int(meta.get("price", 0) or 0)
        entry_price.insert(0, str(cur_price if cur_price > 0 else 1000))
        entry_price.grid(row=2, column=1, sticky=tk.W, padx=(10, 0), pady=6)

        ctk.CTkLabel(
            dlg,
            text="Bulk memotong jumlah (Enter) lalu isi harga (Enter).\nSingle langsung mengisi harga jual (Enter).",
            font=("Segoe UI", 10), text_color="#9CA3AF"
        ).pack(pady=(6, 10))

        def save_item():
            try:
                itype = var_type.get()
                qty_val = max(1, int(entry_qty.get().strip())) if itype == "bulk" else 1
                price_str = entry_price.get().strip().replace(".", "").replace(",", "")
                price_val = int(price_str)
                if price_val <= 0:
                    messagebox.showwarning("Harga Tidak Valid", "Harga Rupiah harus lebih besar dari 0.", parent=dlg)
                    return
                items_meta[filename] = {
                    "enabled": bool(meta.get("enabled", True)),
                    "item_type": itype,
                    "qty": qty_val,
                    "price": price_val,
                }
                self.config.save()
                dlg.destroy()
                self._refresh_vending_items_view()
                self.append_log(
                    f"🏪 [Auto Vending] '{Path(filename).stem}' disimpan: "
                    f"{'Bulk x'+str(qty_val) if itype=='bulk' else 'Single'} @ {price_val:,} Rp."
                )
            except ValueError:
                messagebox.showwarning("Input Tidak Valid", "Masukkan angka bulat yang valid untuk Quantity dan Harga.", parent=dlg)

        btns = ctk.CTkFrame(dlg, fg_color="transparent")
        btns.pack(pady=4)
        self._make_obsidian_btn(btns, "💾 Simpan Item", command=save_item, variant="success", height=30).pack(side=tk.LEFT, padx=6)
        self._make_obsidian_btn(btns, "Batal", command=dlg.destroy, variant="secondary", height=30, bold=False).pack(side=tk.LEFT, padx=6)

    def _refresh_vending_items_view(self):
        if not hasattr(self, "vending_items_frame"):
            return
        for w in self.vending_items_frame.winfo_children():
            w.destroy()

        icons = self._get_ordered_blacklist_icons("auto_vending", self.config.vending_items_dir)
        v_cfg = self.config.get("auto_vending", {}) or {}
        items_meta = v_cfg.get("items", {}) or {}
        active_cnt = sum(
            1 for p in icons
            if bool(items_meta.get(p.name, {}).get("enabled", True)) and int(items_meta.get(p.name, {}).get("price", 0) or 0) > 0
        )

        if hasattr(self, "lbl_vending_card_title"):
            self.lbl_vending_card_title.configure(text=f"📦 Daftar Item Auto Vending ({active_cnt}/{len(icons)} Siap Jual)")

        if not icons:
            ctk.CTkLabel(
                self.vending_items_frame,
                text="Belum ada item Auto Vending.\nKlik '✂️ Item Tas' untuk memotong ikon & mengatur Qty/Harga jual.",
                text_color="#9CA3AF",
                font=("Segoe UI", 11)
            ).pack(pady=30, padx=10)
            return

        list_scroll = ctk.CTkScrollableFrame(
            self.vending_items_frame,
            fg_color="transparent",
            height=260,
            scrollbar_button_color="#1F2937",
            scrollbar_button_hover_color="#374151"
        )
        list_scroll.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self._stabilize_scrollable_frame(list_scroll)

        self._vending_item_images = []
        self._vending_item_vars = []
        total = len(icons)

        for idx, p in enumerate(icons):
            meta = items_meta.get(p.name, {})
            is_enabled = bool(meta.get("enabled", True))
            itype = str(meta.get("item_type", "single")).lower()
            qty = max(1, int(meta.get("qty", 1) or 1))
            price = int(meta.get("price", 0) or 0)

            row = ctk.CTkFrame(list_scroll, fg_color="#161C28", corner_radius=7, border_width=1, border_color="#1F2937")
            row.pack(fill=tk.X, padx=4, pady=3)
            rpad = ctk.CTkFrame(row, fg_color="transparent")
            rpad.pack(fill=tk.X, padx=8, pady=6)

            var_en = tk.BooleanVar(value=is_enabled)
            self._vending_item_vars.append(var_en)
            sw_holder = ctk.CTkFrame(rpad, fg_color="transparent")
            sw_holder.pack(side=tk.LEFT, padx=(0, 4))

            try:
                pil_img = Image.open(p)
                ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(30, 30))
                self._vending_item_images.append(ctk_img)
                ctk.CTkLabel(rpad, image=ctk_img, text="").pack(side=tk.LEFT, padx=(0, 8))
            except Exception:
                pass

            # Right controls: [Edit] [Top] [▲] [▼] [Hapus]
            self._make_obsidian_btn(
                rpad, "Hapus", command=lambda path=p: self._delete_vending_item(path),
                variant="secondary", height=26, width=46, font_size=10, bold=False
            ).pack(side=tk.RIGHT)

            btn_down = self._make_obsidian_btn(
                rpad, "▼", command=lambda fn=p.name: self._move_vending_item(fn, "down"),
                variant="secondary", height=26, width=22, font_size=10, bold=True
            )
            if idx == total - 1:
                btn_down.configure(state="disabled")
            btn_down.pack(side=tk.RIGHT, padx=(0, 2))

            btn_up = self._make_obsidian_btn(
                rpad, "▲", command=lambda fn=p.name: self._move_vending_item(fn, "up"),
                variant="secondary", height=26, width=22, font_size=10, bold=True
            )
            if idx == 0:
                btn_up.configure(state="disabled")
            btn_up.pack(side=tk.RIGHT, padx=(0, 2))

            btn_top = self._make_obsidian_btn(
                rpad, "Top", command=lambda fn=p.name: self._move_vending_item(fn, "top"),
                variant="secondary", height=26, width=30, font_size=9, bold=True
            )
            if idx == 0:
                btn_top.configure(state="disabled")
            btn_top.pack(side=tk.RIGHT, padx=(0, 2))

            self._make_obsidian_btn(
                rpad, "Edit", command=lambda fn=p.name: self._open_vending_item_editor(fn),
                variant="primary", height=26, width=40, font_size=10, bold=True
            ).pack(side=tk.RIGHT, padx=(0, 4))

            info_col = ctk.CTkFrame(rpad, fg_color="transparent")
            info_col.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

            ctk.CTkLabel(
                info_col,
                text=f"{idx + 1}. {p.stem}",
                font=("Segoe UI", 11, "bold"),
                text_color="#F3F4F6" if (is_enabled and price > 0) else "#9CA3AF",
                anchor="w"
            ).pack(anchor="w")

            if price <= 0:
                badge_txt, badge_fg, badge_tc = "Belum atur harga", "#45121B", "#FCA5A5"
            elif not is_enabled:
                badge_txt, badge_fg, badge_tc = "Nonaktif • Skip", "#1F2937", "#9CA3AF"
            else:
                kind = f"Bulk x{qty}" if itype == "bulk" else "Single"
                badge_txt = f"{kind} • {price:,} Rp"
                badge_fg, badge_tc = "#0D2F26", "#34D399"

            bwrap = ctk.CTkFrame(info_col, fg_color=badge_fg, corner_radius=5)
            bwrap.pack(anchor="w", pady=(3, 0))
            ctk.CTkLabel(
                bwrap, text=badge_txt, font=("Segoe UI", 9, "bold"),
                fg_color="transparent", text_color=badge_tc, height=16
            ).pack(padx=8, pady=2)

            sw = self._make_obsidian_switch(
                sw_holder, variable=var_en, text="",
                command=lambda fn=p.name, v=var_en: self._toggle_vending_item(fn, v)
            )
            sw.configure(width=40)
            sw.pack()

    # =========================================================================
    # TAB 6C: Repair Durability & Auto Expand Arrow (#38, #39) - Obsidian Dark
    # =========================================================================
    def _build_combat_tools_tab(self):
        _, container = self._make_scroll_page(self.tab_tools)

        dur_cfg = self.config.get("durability_guard", {}) or {}
        arr_cfg = self.config.get("arrow_expand", {}) or {}
        valid_keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "e", "r", "f",
                      "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10"]

        # 0. Shared Interval Card (Repair & Arrow run together in 1 Inventory open)
        _, iv_inner, _ = self._make_obsidian_card(
            container, "⏱️ INTERVAL CEK BERSAMA (REPAIR & ARROW)", title_color="#60A5FA", bottom_pad=8
        )
        iv_row = ctk.CTkFrame(iv_inner, fg_color="transparent")
        iv_row.pack(fill=tk.X)
        ctk.CTkLabel(iv_row, text="Interval Cek (dtk):", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
        shared_iv = dur_cfg.get("check_interval_sec", arr_cfg.get("check_interval_sec", 60.0))
        self.entry_tools_interval = self._make_obsidian_entry(iv_row, width=60, font_color="#60A5FA")
        self.entry_tools_interval.insert(0, str(shared_iv))
        self.entry_tools_interval.pack(side=tk.LEFT, padx=(6, 10))
        self._make_obsidian_btn(
            iv_row, "💾 Simpan", command=self._save_combat_tools_settings,
            variant="success", height=26, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 10))
        ctk.CTkLabel(
            iv_row,
            text="Repair & Arrow memakai interval sama (1x buka Inventory).",
            font=("Segoe UI", 10),
            text_color="#9CA3AF"
        ).pack(side=tk.LEFT)

        # 1. Auto Repair Durability Card (#38)
        _, dur_inner, _ = self._make_obsidian_card(
            container, "🔧 AUTO REPAIR DURABILITY SENJATA", title_color="#F59E0B", bottom_pad=8
        )

        self.var_durability_enabled = tk.BooleanVar(value=bool(dur_cfg.get("enabled", False)))
        sw_d_row = ctk.CTkFrame(dur_inner, fg_color="transparent")
        sw_d_row.pack(fill=tk.X, pady=(0, 6))
        self.sw_durability_enabled = self._make_obsidian_switch(
            sw_d_row,
            variable=self.var_durability_enabled,
            text="🔧 Aktifkan Auto Repair Durability (Hunt / Skill / Guard / Repair & Arrow)",
            command=self._save_combat_tools_settings,
            text_color="#F59E0B"
        )
        self.sw_durability_enabled.pack(side=tk.LEFT)

        dur_param = ctk.CTkFrame(dur_inner, fg_color="transparent")
        dur_param.pack(fill=tk.X, pady=(0, 6))

        ctk.CTkLabel(dur_param, text="Batas (<=):", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
        self.entry_dur_threshold = self._make_obsidian_entry(dur_param, width=48, font_color="#FCA5A5")
        self.entry_dur_threshold.insert(0, str(dur_cfg.get("threshold", 5)))
        self.entry_dur_threshold.pack(side=tk.LEFT, padx=(4, 10))

        ctk.CTkLabel(dur_param, text="Key Repair:", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
        self.combo_dur_key = self._make_obsidian_combo(dur_param, valid_keys, width=68)
        cur_rk = str(dur_cfg.get("repair_key", "8")).lower()
        self.combo_dur_key.set(cur_rk if cur_rk in valid_keys else "8")
        self.combo_dur_key.pack(side=tk.LEFT, padx=(4, 0))

        dur_coord = ctk.CTkFrame(dur_inner, fg_color="transparent")
        dur_coord.pack(fill=tk.X, pady=(0, 6))
        wx = int(dur_cfg.get("weapon_x", 0) or 0)
        wy = int(dur_cfg.get("weapon_y", 0) or 0)
        self.lbl_dur_weapon_pos = ctk.CTkLabel(
            dur_coord,
            text=f"Slot Senjata: ({wx}, {wy})" if (wx > 0 and wy > 0) else "Slot Senjata: Auto (Relatif Inventory)",
            font=("Consolas", 10),
            text_color="#9CA3AF"
        )
        self.lbl_dur_weapon_pos.pack(side=tk.LEFT, padx=(0, 12))

        tb = dur_cfg.get("tooltip_box", {}) or {}
        tw, th = int(tb.get("w", 0) or 0), int(tb.get("h", 0) or 0)
        tx, ty = int(tb.get("x", 0) or 0), int(tb.get("y", 0) or 0)
        self.lbl_dur_tooltip_pos = ctk.CTkLabel(
            dur_coord,
            text=f"Tooltip: ({tx},{ty} {tw}x{th})" if (tw > 10 and th > 10) else "Tooltip: Auto (Dalam Inventory)",
            font=("Consolas", 10),
            text_color="#9CA3AF"
        )
        self.lbl_dur_tooltip_pos.pack(side=tk.LEFT)

        dur_btns = ctk.CTkFrame(dur_inner, fg_color="transparent")
        dur_btns.pack(fill=tk.X, pady=(0, 4))
        self._make_obsidian_btn(
            dur_btns, "🎯 Kalibrasi Senjata", command=self._calibrate_weapon_slot,
            variant="secondary", height=28, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(
            dur_btns, "📐 Area Tooltip", command=self._calibrate_weapon_tooltip_box,
            variant="secondary", height=28, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(
            dur_btns, "🔧 Tes & Repair", command=lambda: self.run_specific_task("check_repair_durability"),
            variant="warning", height=28, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(
            dur_btns, "💾 Simpan", command=self._save_combat_tools_settings,
            variant="success", height=28, font_size=10
        ).pack(side=tk.LEFT)

        self.lbl_durability_status = ctk.CTkLabel(
            dur_inner,
            text="Status Durability: Standby (Klik 'Tes & Repair' untuk uji pembacaan tooltip)",
            font=("Consolas", 10),
            text_color="#9CA3AF",
            anchor=tk.W
        )
        self.lbl_durability_status.pack(fill=tk.X, pady=(4, 0))

        # 2. Auto Expand Arrow Card (#39)
        _, arr_inner, self.lbl_arrow_card_title = self._make_obsidian_card(
            container, "🏹 AUTO EXPAND ARROW (PACK x3 / x10)", title_color="#10B981", fill=tk.BOTH, expand=True, bottom_pad=4
        )

        self.var_arrow_enabled = tk.BooleanVar(value=bool(arr_cfg.get("enabled", False)))
        sw_a_row = ctk.CTkFrame(arr_inner, fg_color="transparent")
        sw_a_row.pack(fill=tk.X, pady=(0, 6))
        self.sw_arrow_enabled = self._make_obsidian_switch(
            sw_a_row,
            variable=self.var_arrow_enabled,
            text="🏹 Aktifkan Auto Expand Arrow (Klik kanan arrow pack saat slot kosong mencukupi)",
            command=self._save_combat_tools_settings,
            text_color="#10B981"
        )
        self.sw_arrow_enabled.pack(side=tk.LEFT)

        arr_param = ctk.CTkFrame(arr_inner, fg_color="transparent")
        arr_param.pack(fill=tk.X, pady=(0, 8))
        ctk.CTkLabel(arr_param, text="Akurasi Match:", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
        self.entry_arr_thresh = self._make_obsidian_entry(arr_param, width=54, font_color="#34D399")
        self.entry_arr_thresh.insert(0, str(arr_cfg.get("match_threshold", 0.50)))
        self.entry_arr_thresh.pack(side=tk.LEFT, padx=(4, 10))

        self._make_obsidian_btn(
            arr_param, "💾 Simpan", command=self._save_combat_tools_settings,
            variant="success", height=28, font_size=10
        ).pack(side=tk.LEFT)

        arr_bar = ctk.CTkFrame(arr_inner, fg_color="transparent")
        arr_bar.pack(fill=tk.X, pady=(0, 8))
        self._make_obsidian_btn(
            arr_bar, "✂️ Item Tas", command=lambda: self.crop_icon_dialog(target="arrow_packs"),
            variant="primary", height=28, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(
            arr_bar, "➕ Gambar", command=lambda: self.add_whitelist_icon(target="arrow_packs"),
            variant="secondary", height=28, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(
            arr_bar, "🏹 Expand Sekarang", command=lambda: self.run_specific_task("expand_arrow"),
            variant="success", height=28, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(
            arr_bar, "🔄 Refresh", command=self._refresh_arrow_packs_view,
            variant="secondary", height=28, font_size=10, bold=False
        ).pack(side=tk.LEFT)

        self.arrow_packs_frame = ctk.CTkFrame(
            arr_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937"
        )
        self.arrow_packs_frame.pack(fill=tk.BOTH, expand=True)

        self._refresh_arrow_packs_view()

    def _calibrate_weapon_slot(self):
        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()

        def on_saved(rect):
            x1, y1, x2, y2 = rect
            wx = (x1 + x2) // 2
            wy = (y1 + y2) // 2
            dur_cfg = self.config.data.setdefault("durability_guard", {})
            dur_cfg["weapon_x"] = wx
            dur_cfg["weapon_y"] = wy
            self.config.save()
            if hasattr(self, "lbl_dur_weapon_pos"):
                self.lbl_dur_weapon_pos.configure(text=f"Slot Senjata: ({wx}, {wy})")
            self.append_log(f"🔧 [Durability] Koordinat slot senjata disimpan: ({wx}, {wy}).")
            self.show_toast("✓ Koordinat slot senjata disimpan!", level="success")

        AreaSelectorWindow(self, "Slot Senjata di Inventory", 1, 1, client_img, on_saved)

    def _calibrate_weapon_tooltip_box(self):
        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()

        def on_saved(rect):
            x1, y1, x2, y2 = rect
            w = max(1, x2 - x1)
            h = max(1, y2 - y1)
            dur_cfg = self.config.data.setdefault("durability_guard", {})
            dur_cfg["tooltip_box"] = {"x": x1, "y": y1, "w": w, "h": h}
            self.config.save()
            if hasattr(self, "lbl_dur_tooltip_pos"):
                self.lbl_dur_tooltip_pos.configure(text=f"Tooltip: ({x1},{y1} {w}x{h})")
            self.append_log(f"📐 [Durability] Area Tooltip senjata disimpan: ({x1},{y1}) {w}x{h}.")
            self.show_toast("✓ Area Tooltip senjata berhasil disimpan!", level="success")

        AreaSelectorWindow(self, "Area Muncul Tooltip Durability Senjata", 1, 1, client_img, on_saved)

    def _save_combat_tools_settings(self, silent: bool = False):
        try:
            shared_interval = max(5.0, float(self.entry_tools_interval.get().strip()))

            dur_cfg = self.config.data.setdefault("durability_guard", {})
            dur_cfg["enabled"] = bool(self.var_durability_enabled.get())
            dur_cfg["check_interval_sec"] = shared_interval
            dur_cfg["threshold"] = max(0, min(250, int(self.entry_dur_threshold.get().strip())))
            dur_cfg["repair_key"] = self.combo_dur_key.get().strip().lower() or "8"

            arr_cfg = self.config.data.setdefault("arrow_expand", {})
            arr_cfg["enabled"] = bool(self.var_arrow_enabled.get())
            arr_cfg["check_interval_sec"] = shared_interval
            arr_cfg["match_threshold"] = max(0.35, min(0.99, float(self.entry_arr_thresh.get().strip())))

            self.config.save()
            if not silent:
                self.append_log("🔧 [Repair & Arrow] Pengaturan berhasil disimpan.")
                self.show_toast("✓ Pengaturan Repair & Arrow disimpan!", level="success")
        except Exception as e:
            if not silent:
                self.show_toast(f"Gagal menyimpan Repair & Arrow: {e}", level="error")

    def _toggle_arrow_pack(self, filename: str, var_en: tk.BooleanVar):
        arr_cfg = self.config.data.setdefault("arrow_expand", {})
        items_meta = arr_cfg.setdefault("items", {})
        meta = items_meta.setdefault(filename, {"enabled": True, "pack_size": 10})
        meta["enabled"] = bool(var_en.get())
        self.config.save()
        self._refresh_arrow_packs_view()

    def _toggle_arrow_pack_size(self, filename: str):
        arr_cfg = self.config.data.setdefault("arrow_expand", {})
        items_meta = arr_cfg.setdefault("items", {})
        meta = items_meta.setdefault(filename, {"enabled": True, "pack_size": 10})
        meta["pack_size"] = 3 if int(meta.get("pack_size", 10) or 10) == 10 else 10
        self.config.save()
        self._refresh_arrow_packs_view()

    def _move_arrow_pack(self, filename: str, direction: str):
        icons = self._get_ordered_blacklist_icons("arrow_expand", self.config.arrow_packs_dir)
        updated = self._reorder_list_item([p.name for p in icons], filename, direction)
        if updated is None:
            return
        arr_cfg = self.config.data.setdefault("arrow_expand", {})
        arr_cfg["item_order"] = updated
        self.config.save()
        self._refresh_arrow_packs_view()

    def _delete_arrow_pack(self, path: Path):
        if messagebox.askyesno("Konfirmasi", f"Hapus '{path.stem}' dari Auto Expand Arrow?"):
            try:
                fname = path.name
                path.unlink()
                arr_cfg = self.config.data.get("arrow_expand", {})
                if isinstance(arr_cfg.get("items"), dict):
                    arr_cfg["items"].pop(fname, None)
                if isinstance(arr_cfg.get("item_order"), list):
                    arr_cfg["item_order"] = [x for x in arr_cfg["item_order"] if x != fname]
                self.config.save()
                self._refresh_arrow_packs_view()
            except Exception as e:
                messagebox.showerror("Error", f"Gagal menghapus: {e}")

    def _refresh_arrow_packs_view(self):
        if not hasattr(self, "arrow_packs_frame"):
            return
        for w in self.arrow_packs_frame.winfo_children():
            w.destroy()

        icons = self._get_ordered_blacklist_icons("arrow_expand", self.config.arrow_packs_dir)
        arr_cfg = self.config.get("arrow_expand", {}) or {}
        items_meta = arr_cfg.get("items", {}) or {}
        active_cnt = sum(1 for p in icons if bool(items_meta.get(p.name, {}).get("enabled", True)))

        if hasattr(self, "lbl_arrow_card_title"):
            self.lbl_arrow_card_title.configure(text=f"🏹 Daftar Arrow Pack ({active_cnt}/{len(icons)} Aktif)")

        if not icons:
            ctk.CTkLabel(
                self.arrow_packs_frame,
                text="Belum ada ikon arrow pack.\nKlik '✂️ Item Tas' atau '➕ Gambar' untuk mendaftarkan.",
                text_color="#9CA3AF",
                font=("Segoe UI", 11)
            ).pack(pady=24, padx=10)
            return

        list_scroll = ctk.CTkScrollableFrame(
            self.arrow_packs_frame,
            fg_color="transparent",
            height=190,
            scrollbar_button_color="#1F2937",
            scrollbar_button_hover_color="#374151"
        )
        list_scroll.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self._stabilize_scrollable_frame(list_scroll)

        self._arrow_pack_images = []
        self._arrow_pack_vars = []
        total = len(icons)

        for idx, p in enumerate(icons):
            meta = items_meta.get(p.name, {})
            is_enabled = bool(meta.get("enabled", True))
            default_sz = 3 if ("x3" in p.stem.lower() or p.stem.endswith("3")) else 10
            pack_size = max(1, int(meta.get("pack_size", default_sz) or default_sz))

            row = ctk.CTkFrame(list_scroll, fg_color="#161C28", corner_radius=7, border_width=1, border_color="#1F2937")
            row.pack(fill=tk.X, padx=4, pady=3)
            rpad = ctk.CTkFrame(row, fg_color="transparent")
            rpad.pack(fill=tk.X, padx=8, pady=6)

            var_en = tk.BooleanVar(value=is_enabled)
            self._arrow_pack_vars.append(var_en)
            sw_holder = ctk.CTkFrame(rpad, fg_color="transparent")
            sw_holder.pack(side=tk.LEFT, padx=(0, 4))

            try:
                pil_img = Image.open(p)
                ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(30, 30))
                self._arrow_pack_images.append(ctk_img)
                ctk.CTkLabel(rpad, image=ctk_img, text="").pack(side=tk.LEFT, padx=(0, 8))
            except Exception:
                pass

            self._make_obsidian_btn(
                rpad, "Hapus", command=lambda path=p: self._delete_arrow_pack(path),
                variant="secondary", height=26, width=46, font_size=10, bold=False
            ).pack(side=tk.RIGHT)

            btn_down = self._make_obsidian_btn(
                rpad, "▼", command=lambda fn=p.name: self._move_arrow_pack(fn, "down"),
                variant="secondary", height=26, width=22, font_size=10, bold=True
            )
            if idx == total - 1:
                btn_down.configure(state="disabled")
            btn_down.pack(side=tk.RIGHT, padx=(0, 2))

            btn_up = self._make_obsidian_btn(
                rpad, "▲", command=lambda fn=p.name: self._move_arrow_pack(fn, "up"),
                variant="secondary", height=26, width=22, font_size=10, bold=True
            )
            if idx == 0:
                btn_up.configure(state="disabled")
            btn_up.pack(side=tk.RIGHT, padx=(0, 2))

            btn_top = self._make_obsidian_btn(
                rpad, "Top", command=lambda fn=p.name: self._move_arrow_pack(fn, "top"),
                variant="secondary", height=26, width=30, font_size=9, bold=True
            )
            if idx == 0:
                btn_top.configure(state="disabled")
            btn_top.pack(side=tk.RIGHT, padx=(0, 2))

            self._make_obsidian_btn(
                rpad, f"Isi:{pack_size}", command=lambda fn=p.name: self._toggle_arrow_pack_size(fn),
                variant="primary", height=26, width=44, font_size=10, bold=True
            ).pack(side=tk.RIGHT, padx=(0, 4))

            info_col = ctk.CTkFrame(rpad, fg_color="transparent")
            info_col.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

            ctk.CTkLabel(
                info_col,
                text=f"{idx + 1}. {p.stem}",
                font=("Segoe UI", 11, "bold"),
                text_color="#F3F4F6" if is_enabled else "#9CA3AF",
                anchor="w"
            ).pack(anchor="w")

            badge_txt = f"Min ≥ {pack_size} Slot Kosong" if is_enabled else "Nonaktif • Skip"
            badge_fg = "#0D2F26" if is_enabled else "#1F2937"
            badge_tc = "#34D399" if is_enabled else "#9CA3AF"
            bwrap = ctk.CTkFrame(info_col, fg_color=badge_fg, corner_radius=5)
            bwrap.pack(anchor="w", pady=(3, 0))
            ctk.CTkLabel(
                bwrap, text=badge_txt, font=("Segoe UI", 9, "bold"),
                fg_color="transparent", text_color=badge_tc, height=16
            ).pack(padx=8, pady=2)

            sw = self._make_obsidian_switch(
                sw_holder, variable=var_en, text="",
                command=lambda fn=p.name, v=var_en: self._toggle_arrow_pack(fn, v)
            )
            sw.configure(width=40)
            sw.pack()

    # =========================================================================
    # TAB 7: Auto Skill (Smart Combo & Timer Interval) - Obsidian Dark
    # =========================================================================
    def _build_skill_tab(self):
        _, container = self._make_scroll_page(self.tab_skill)

        _, top_inner, _ = self._make_obsidian_card(container, bottom_pad=8)

        skill_cfg = self.config.get("auto_skill", DEFAULT_SKILL_CONFIG)
        self.var_skill_enabled = tk.BooleanVar(value=skill_cfg.get("enabled", True))
        self.var_skill_sync_hunt = tk.BooleanVar(value=skill_cfg.get("sync_with_auto_hunt", True))
        self.var_skill_mode = tk.StringVar(value=skill_cfg.get("mode", "smart_combo"))
        self.var_skill_combo_interval = tk.StringVar(value=str(skill_cfg.get("combo_check_interval_sec", 0.05)))

        top_sw1 = ctk.CTkFrame(top_inner, fg_color="transparent")
        top_sw1.pack(fill=tk.X, pady=(0, 4))
        self.sw_skill_en = self._make_obsidian_switch(
            top_sw1, variable=self.var_skill_enabled, text="⚡ Aktifkan Auto Skill",
            command=self._save_skill_settings, text_color="#60A5FA"
        )
        self.sw_skill_en.pack(side=tk.LEFT)

        top_sw2 = ctk.CTkFrame(top_inner, fg_color="transparent")
        top_sw2.pack(fill=tk.X, pady=(2, 8))
        self.sw_skill_sync = self._make_obsidian_switch(
            top_sw2, variable=self.var_skill_sync_hunt, text="⚔️ Sinkronkan dengan Mode Auto Hunt",
            command=self._save_skill_settings, text_color="#D1D5DB", bold=False
        )
        self.sw_skill_sync.pack(side=tk.LEFT)

        # Mode Selection Bar (Clear Modern Segmented Mode Cards - Issue #30)
        mode_box = ctk.CTkFrame(
            top_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937"
        )
        mode_box.pack(fill=tk.X, pady=(0, 8))
        mode_pad = ctk.CTkFrame(mode_box, fg_color="transparent")
        mode_pad.pack(fill=tk.X, padx=10, pady=8)

        mode_header_row = ctk.CTkFrame(mode_pad, fg_color="transparent")
        mode_header_row.pack(fill=tk.X, pady=(0, 6))
        ctk.CTkLabel(
            mode_header_row,
            text="PILIH MODE AUTO SKILL:",
            text_color="#F59E0B",
            font=("Segoe UI", 10, "bold")
        ).pack(side=tk.LEFT)

        self.lbl_skill_mode_active_badge = ctk.CTkLabel(
            mode_header_row,
            text="● AKTIF: SMART COMBO",
            fg_color="#3B82F6",
            text_color="#FFFFFF",
            font=("Consolas", 10, "bold"),
            corner_radius=6,
            height=22,
            padx=8
        )
        self.lbl_skill_mode_active_badge.pack(side=tk.RIGHT)

        mode_opts_row = ctk.CTkFrame(mode_pad, fg_color="transparent")
        mode_opts_row.pack(fill=tk.X)

        def _make_mode_card(parent, mode_val, title_text, desc_text):
            card = ctk.CTkFrame(
                parent,
                fg_color="#131822",
                border_width=1,
                border_color="#1F2937",
                corner_radius=8,
                cursor="hand2"
            )
            cpad = ctk.CTkFrame(card, fg_color="transparent", cursor="hand2")
            cpad.pack(fill=tk.X, padx=10, pady=7)

            top_line = ctk.CTkFrame(cpad, fg_color="transparent", cursor="hand2")
            top_line.pack(fill=tk.X)

            lbl_title = ctk.CTkLabel(
                top_line,
                text=title_text,
                text_color="#F3F4F6",
                font=("Segoe UI", 11, "bold"),
                cursor="hand2"
            )
            lbl_title.pack(side=tk.LEFT)

            lbl_pill = ctk.CTkLabel(
                top_line,
                text="Nonaktif",
                fg_color="#1A2230",
                text_color="#6B7280",
                font=("Consolas", 9, "bold"),
                corner_radius=5,
                height=20,
                padx=6,
                cursor="hand2"
            )
            lbl_pill.pack(side=tk.RIGHT)

            lbl_desc = ctk.CTkLabel(
                cpad,
                text=desc_text,
                text_color="#9CA3AF",
                font=("Segoe UI", 10),
                anchor=tk.W,
                justify=tk.LEFT,
                wraplength=170 if self.is_compact_mode else 280,
                cursor="hand2"
            )
            lbl_desc.pack(fill=tk.X, pady=(2, 0))

            for w in (card, cpad, top_line, lbl_title, lbl_pill, lbl_desc):
                w.bind("<Button-1>", lambda e, mv=mode_val: self._select_skill_mode(mv))

            return {
                "card": card,
                "title": lbl_title,
                "pill": lbl_pill,
                "desc": lbl_desc
            }

        self._mode_card_smart = _make_mode_card(
            mode_opts_row,
            "smart_combo",
            "🎯 Smart Combo",
            "Cooldown Deteksi & Auto Buff"
        )
        self._mode_card_smart["card"].pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

        self._mode_card_timer = _make_mode_card(
            mode_opts_row,
            "timer_interval",
            "⏱️ Timer Interval",
            "Tekan tombol berkala per detik"
        )
        self._mode_card_timer["card"].pack(side=tk.LEFT, fill=tk.X, expand=True)

        btn_bar = ctk.CTkFrame(top_inner, fg_color="transparent")
        btn_bar.pack(fill=tk.X, pady=(2, 0))

        self._make_obsidian_btn(btn_bar, "💾 Simpan Skill", command=self._save_skill_settings, variant="success", height=30).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(btn_bar, "🔄 Reset Status", command=self._reset_skill_timers, variant="secondary", height=30, bold=False).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(btn_bar, "🔍 Test Cooldown", command=self._test_detect_combo_skills, variant="primary", height=30).pack(side=tk.LEFT)

        # -------------------------------------------------------------
        # Target Monster Awareness (Hold skill when no target)
        # -------------------------------------------------------------
        tgt_cfg = skill_cfg.get("target_monster") or DEFAULT_SKILL_CONFIG.get("target_monster", {})
        self.var_target_monster_enabled = tk.BooleanVar(value=tgt_cfg.get("enabled", True))

        _, target_inner, _ = self._make_obsidian_card(
            container, "🎯 DETEKSI TARGET MONSTER", title_color="#F59E0B", bottom_pad=8
        )

        # Row 1: Switch + Live Status Badge
        tgt_r1 = ctk.CTkFrame(target_inner, fg_color="transparent")
        tgt_r1.pack(fill=tk.X, pady=(0, 6))

        self.sw_target_en = self._make_obsidian_switch(
            tgt_r1, variable=self.var_target_monster_enabled, text="Tahan skill saat target kosong",
            command=self._save_skill_settings, text_color="#60A5FA"
        )
        self.sw_target_en.pack(side=tk.LEFT)

        self.lbl_target_monster_live = ctk.CTkLabel(
            tgt_r1,
            text="[STOPPED]",
            fg_color="#0E121A",
            text_color="#9CA3AF",
            font=("Consolas", 10, "bold"),
            corner_radius=6,
            height=22,
            padx=8
        )
        self.lbl_target_monster_live.pack(side=tk.RIGHT)

        # Row 2: Calibration, Area Info, & Test Button
        tgt_r2 = ctk.CTkFrame(target_inner, fg_color="transparent")
        tgt_r2.pack(fill=tk.X)

        self._make_obsidian_btn(
            tgt_r2, "🎯 Kalibrasi Target", command=self.calibrate_target_monster_area, variant="purple", height=28, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.lbl_target_monster_info = ctk.CTkLabel(
            tgt_r2,
            text="Kotak: -",
            fg_color="#0E121A",
            text_color="#9CA3AF",
            font=("Consolas", 10),
            corner_radius=6,
            height=26,
            padx=8
        )
        self.lbl_target_monster_info.pack(side=tk.LEFT, padx=(0, 6))
        self._update_target_monster_label()

        self._make_obsidian_btn(
            tgt_r2, "🔍 Tes Target", command=self._test_detect_target_monster, variant="primary", height=28, font_size=10, bold=False
        ).pack(side=tk.LEFT)

        # -------------------------------------------------------------
        # Basic Hunting Actions (E, R, F)
        # -------------------------------------------------------------
        hunt_keys_cfg = skill_cfg.get("hunt_keys") or DEFAULT_SKILL_CONFIG.get("hunt_keys", {})
        e_cfg = hunt_keys_cfg.get("e", {})
        r_cfg = hunt_keys_cfg.get("r", {})
        f_cfg = hunt_keys_cfg.get("f", {})

        self.var_hunt_e_en = tk.BooleanVar(value=e_cfg.get("enabled", False))
        self.var_hunt_e_interval = tk.StringVar(value=str(e_cfg.get("interval", 1.5)))
        self.var_hunt_r_en = tk.BooleanVar(value=r_cfg.get("enabled", False))
        self.var_hunt_r_interval = tk.StringVar(value=str(r_cfg.get("interval", 0.8)))
        self.var_hunt_f_en = tk.BooleanVar(value=f_cfg.get("enabled", False))
        self.var_hunt_f_interval = tk.StringVar(value=str(f_cfg.get("interval", 1.0)))

        _, hunt_inner_card, _ = self._make_obsidian_card(
            container, "🗡️ AKSI HUNTING DASAR (E / R / F)", title_color="#F59E0B", bottom_pad=8
        )

        hunt_inner = ctk.CTkFrame(hunt_inner_card, fg_color="transparent")
        hunt_inner.pack(fill=tk.X)

        def make_hunt_col(parent, label_compact, label_normal, var_en, var_sec, cd_attr_name):
            col = ctk.CTkFrame(parent, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937")
            col.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=3)
            cpad = ctk.CTkFrame(col, fg_color="transparent")
            cpad.pack(fill=tk.X, padx=8, pady=6)

            cb_text = label_compact if self.is_compact_mode else label_normal
            cb = ctk.CTkCheckBox(
                cpad,
                text=cb_text,
                variable=var_en,
                command=lambda: self._apply_skill_gui_to_config(save_to_disk=True),
                checkbox_width=16,
                checkbox_height=16,
                corner_radius=4,
                fg_color="#3B82F6",
                hover_color="#2563EB",
                border_color="#4B5563",
                text_color="#60A5FA",
                font=("Segoe UI", 10, "bold"),
                width=40
            )
            cb.pack(side=tk.LEFT, padx=(0, 4))
            self._responsive_checkbuttons.append((cb, label_compact, label_normal))

            ent = self._make_obsidian_entry(cpad, width=42, textvariable=var_sec, font_color="#F3F4F6")
            ent.configure(height=24)
            ent.pack(side=tk.LEFT, padx=(0, 2))

            ctk.CTkLabel(cpad, text="s", text_color="#9CA3AF", font=("Segoe UI", 10)).pack(side=tk.LEFT, padx=(0, 4))

            lbl_cd = ctk.CTkLabel(cpad, text="-", text_color="#9CA3AF", font=("Consolas", 10, "bold"), width=32, anchor=tk.W)
            lbl_cd.pack(side=tk.LEFT)
            setattr(self, cd_attr_name, lbl_cd)

        make_hunt_col(hunt_inner, "E", "🎯 E", self.var_hunt_e_en, self.var_hunt_e_interval, "lbl_hunt_e_cd")
        make_hunt_col(hunt_inner, "R", "⚔️ R", self.var_hunt_r_en, self.var_hunt_r_interval, "lbl_hunt_r_cd")
        make_hunt_col(hunt_inner, "F", "📦 F", self.var_hunt_f_en, self.var_hunt_f_interval, "lbl_hunt_f_cd")

        # Body container
        self.skill_body_container = ctk.CTkFrame(container, fg_color="transparent")
        self.skill_body_container.pack(fill=tk.BOTH, expand=True)

        # -------------------------------------------------------------
        # 1. SMART COMBO MODE VIEW (Combo Serang & Auto Buff)
        # -------------------------------------------------------------
        self.frame_combo_mode = ctk.CTkFrame(self.skill_body_container, fg_color="transparent")

        self.combo_notebook = ctk.CTkTabview(
            self.frame_combo_mode,
            fg_color="#131822",
            border_width=1,
            border_color="#1F2937",
            corner_radius=10,
            segmented_button_fg_color="#0B0E14",
            segmented_button_selected_color="#3B82F6",
            segmented_button_selected_hover_color="#2563EB",
            segmented_button_unselected_color="#0E121A",
            segmented_button_unselected_hover_color="#1A2230",
            text_color="#F3F4F6"
        )
        self.combo_notebook.pack(fill=tk.BOTH, expand=True)
        self.tab_combo_attack = self.combo_notebook.add("⚔️ Combo Skill Serang")
        self.tab_combo_buff = self.combo_notebook.add("🛡️ Auto Buff (Floating Bar)")

        # --- SUB-TAB 1: COMBO SERANG ---
        combo_bar_ctrl = ctk.CTkFrame(
            self.tab_combo_attack, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937"
        )
        combo_bar_ctrl.pack(fill=tk.X, pady=(0, 8))
        cbar_pad = ctk.CTkFrame(combo_bar_ctrl, fg_color="transparent")
        cbar_pad.pack(fill=tk.X, padx=10, pady=8)

        qbar_cfg = skill_cfg.get("quickslot_bar", {}) or {}
        init_ori = str(qbar_cfg.get("orientation", "")).lower().strip()
        if not init_ori:
            init_ori = "vertical" if (int(qbar_cfg.get("cols", 10)) == 2 and int(qbar_cfg.get("rows", 2)) == 10) else "horizontal"
        self.var_quickslot_orientation = tk.StringVar(value=init_ori)

        # Row 0: Orientasi Bar Skill (Horizontal vs Vertical - Issue #28)
        cbar_r0 = ctk.CTkFrame(cbar_pad, fg_color="transparent")
        cbar_r0.pack(fill=tk.X, pady=(0, 6))

        ctk.CTkLabel(
            cbar_r0, text="Orientasi Bar:", text_color="#F59E0B", font=("Segoe UI", 10, "bold")
        ).pack(side=tk.LEFT, padx=(0, 8))

        ctk.CTkRadioButton(
            cbar_r0,
            text="↔️ Horizontal (1-0 Atas)",
            variable=self.var_quickslot_orientation,
            value="horizontal",
            command=self._on_quickslot_orientation_changed,
            radiobutton_width=14,
            radiobutton_height=14,
            fg_color="#3B82F6",
            hover_color="#60A5FA",
            border_color="#4B5563",
            text_color="#F3F4F6",
            font=("Segoe UI", 10, "bold")
        ).pack(side=tk.LEFT, padx=(0, 10))

        ctk.CTkRadioButton(
            cbar_r0,
            text="↕️ Vertikal (1-0 Kanan)",
            variable=self.var_quickslot_orientation,
            value="vertical",
            command=self._on_quickslot_orientation_changed,
            radiobutton_width=14,
            radiobutton_height=14,
            fg_color="#3B82F6",
            hover_color="#60A5FA",
            border_color="#4B5563",
            text_color="#F3F4F6",
            font=("Segoe UI", 10, "bold")
        ).pack(side=tk.LEFT)

        # Row 1: Kalibrasi bar & label info
        cbar_r1 = ctk.CTkFrame(cbar_pad, fg_color="transparent")
        cbar_r1.pack(fill=tk.X, pady=(0, 6))

        self._make_obsidian_btn(
            cbar_r1, "🎯 Kalibrasi Bar Skill", command=self.calibrate_quickslot_bar, variant="purple", height=28, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 8))

        self.lbl_quickslot_bar_info = ctk.CTkLabel(
            cbar_r1,
            text="Bar: -",
            fg_color="#131822",
            text_color="#9CA3AF",
            font=("Consolas", 10),
            corner_radius=6,
            height=26,
            padx=8
        )
        self.lbl_quickslot_bar_info.pack(side=tk.LEFT)
        self._update_quickslot_bar_label()

        # Row 2: Tambah skill & interval
        cbar_r2 = ctk.CTkFrame(cbar_pad, fg_color="transparent")
        cbar_r2.pack(fill=tk.X)

        self._make_obsidian_btn(
            cbar_r2, "➕ Tambah Skill", command=self._add_combo_skill, variant="success", height=28, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 10))

        ctk.CTkLabel(
            cbar_r2, text="Interval Cek (detik):", text_color="#9CA3AF", font=("Segoe UI", 10)
        ).pack(side=tk.LEFT, padx=(0, 4))

        ent_cint = self._make_obsidian_entry(cbar_r2, width=54, textvariable=self.var_skill_combo_interval, font_color="#F3F4F6")
        ent_cint.configure(height=26)
        ent_cint.pack(side=tk.LEFT)

        ctk.CTkLabel(
            self.tab_combo_attack,
            text="💡 Rotasi combo dicek berurutan (1 ➔ 2 ➔ 3...). Skill Cooldown (gelap) otomatis dilewati.",
            text_color="#10B981",
            font=("Segoe UI", 10, "italic"),
            anchor=tk.W,
            wraplength=360 if self.is_compact_mode else 620
        ).pack(fill=tk.X, pady=(0, 6))

        self.frame_combo_list = ctk.CTkFrame(
            self.tab_combo_attack,
            fg_color="#0B0E14",
            corner_radius=8,
            border_width=1,
            border_color="#1F2937"
        )
        self.frame_combo_list.pack(fill=tk.BOTH, expand=True)

        self._combo_thumbnails = []
        self._combo_row_vars = []
        self._combo_status_labels = []

        # --- SUB-TAB 2: AUTO BUFF ---
        buffs_cfg = skill_cfg.get("buffs") or DEFAULT_SKILL_CONFIG.get("buffs", {})
        self.var_buff_enabled = tk.BooleanVar(value=buffs_cfg.get("enabled", True))
        self.var_buff_check_interval = tk.StringVar(value=str(buffs_cfg.get("check_interval_sec", 0.5)))

        buff_bar_ctrl = ctk.CTkFrame(
            self.tab_combo_buff, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937"
        )
        buff_bar_ctrl.pack(fill=tk.X, pady=(0, 8))
        bbar_pad = ctk.CTkFrame(buff_bar_ctrl, fg_color="transparent")
        bbar_pad.pack(fill=tk.X, padx=10, pady=8)

        # Row 1: Switch & Calibration & Area Info
        bbar_r1 = ctk.CTkFrame(bbar_pad, fg_color="transparent")
        bbar_r1.pack(fill=tk.X, pady=(0, 6))

        self.sw_buff_en = self._make_obsidian_switch(
            bbar_r1, variable=self.var_buff_enabled, text="🛡️ Aktifkan Auto Buff",
            command=self._save_skill_settings, text_color="#10B981"
        )
        self.sw_buff_en.pack(side=tk.LEFT, padx=(0, 8))

        self._make_obsidian_btn(
            bbar_r1, "🎯 Kalibrasi Area Buff", command=self.calibrate_floating_buff_area, variant="purple", height=28, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.lbl_floating_buff_info = ctk.CTkLabel(
            bbar_r1,
            text="Area Buff: -",
            fg_color="#131822",
            text_color="#9CA3AF",
            font=("Consolas", 10),
            corner_radius=6,
            height=26,
            padx=8
        )
        self.lbl_floating_buff_info.pack(side=tk.LEFT)
        self._update_floating_buff_label()

        # Row 2: Tambah buff, interval & test
        bbar_r2 = ctk.CTkFrame(bbar_pad, fg_color="transparent")
        bbar_r2.pack(fill=tk.X)

        self._make_obsidian_btn(
            bbar_r2, "➕ Tambah Buff", command=self._add_buff_item, variant="success", height=28, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 8))

        ctk.CTkLabel(
            bbar_r2, text="Interval (s):", text_color="#9CA3AF", font=("Segoe UI", 10)
        ).pack(side=tk.LEFT, padx=(0, 4))

        ent_bint = self._make_obsidian_entry(bbar_r2, width=52, textvariable=self.var_buff_check_interval, font_color="#F3F4F6")
        ent_bint.configure(height=26)
        ent_bint.pack(side=tk.LEFT, padx=(0, 8))

        self._make_obsidian_btn(
            bbar_r2, "🔍 Tes Buff", command=self._test_detect_buffs, variant="primary", height=28, font_size=10, bold=False
        ).pack(side=tk.LEFT)

        ctk.CTkLabel(
            self.tab_combo_buff,
            text="💡 Monitor icon di Floating Buff Area. Jika icon hilang (durasi habis), buff otomatis di-cast ulang.",
            text_color="#10B981",
            font=("Segoe UI", 10, "italic"),
            anchor=tk.W,
            wraplength=360 if self.is_compact_mode else 620
        ).pack(fill=tk.X, pady=(0, 6))

        self.frame_buff_list = ctk.CTkFrame(
            self.tab_combo_buff,
            fg_color="#0B0E14",
            corner_radius=8,
            border_width=1,
            border_color="#1F2937"
        )
        self.frame_buff_list.pack(fill=tk.BOTH, expand=True)

        self._buff_thumbnails = []
        self._buff_row_vars = []
        self._buff_status_labels = []

        # -------------------------------------------------------------
        # 2. TIMER INTERVAL MODE VIEW
        # -------------------------------------------------------------
        self.frame_timer_mode = ctk.CTkFrame(self.skill_body_container, fg_color="transparent")

        self.skill_vars = {}
        keys_cfg = skill_cfg.get("keys", {})

        def make_section(title, pairs):
            _, sec_inner, _ = self._make_obsidian_card(
                self.frame_timer_mode, f"⏱️ {title.upper()}", title_color="#F59E0B", bottom_pad=8
            )

            cols_wrap = ctk.CTkFrame(sec_inner, fg_color="transparent")
            cols_wrap.pack(fill=tk.X)

            col_left = ctk.CTkFrame(cols_wrap, fg_color="transparent")
            col_left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))
            col_right = ctk.CTkFrame(cols_wrap, fg_color="transparent")
            col_right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

            def add_header(parent):
                hdr = ctk.CTkFrame(parent, fg_color="transparent")
                hdr.pack(fill=tk.X, pady=(0, 2))
                ctk.CTkLabel(hdr, text="Key", text_color="#9CA3AF", font=("Segoe UI", 10, "bold"), width=42, anchor=tk.W).pack(side=tk.LEFT, padx=(6, 0))
                ctk.CTkLabel(hdr, text="Detik", text_color="#9CA3AF", font=("Segoe UI", 10, "bold"), width=62, anchor=tk.W).pack(side=tk.LEFT)
                ctk.CTkLabel(hdr, text="Status", text_color="#60A5FA", font=("Segoe UI", 10, "bold"), anchor=tk.W).pack(side=tk.LEFT)

            add_header(col_left)
            add_header(col_right)

            def add_key_row(parent, key_name):
                row = ctk.CTkFrame(parent, fg_color="#0E121A", corner_radius=6, border_width=1, border_color="#1F2937")
                row.pack(fill=tk.X, pady=2)
                rpad = ctk.CTkFrame(row, fg_color="transparent")
                rpad.pack(fill=tk.X, padx=6, pady=4)

                k_info = keys_cfg.get(key_name, {})
                var_en = tk.BooleanVar(value=k_info.get("enabled", False))
                var_sec = tk.StringVar(value=str(k_info.get("interval", 10.0)))

                cb = ctk.CTkCheckBox(
                    rpad,
                    text=key_name.upper(),
                    variable=var_en,
                    checkbox_width=16,
                    checkbox_height=16,
                    corner_radius=4,
                    fg_color="#3B82F6",
                    hover_color="#2563EB",
                    border_color="#4B5563",
                    text_color="#F3F4F6",
                    font=("Consolas", 10, "bold"),
                    width=50
                )
                cb.pack(side=tk.LEFT)

                entry = self._make_obsidian_entry(rpad, width=52, textvariable=var_sec, font_color="#F3F4F6")
                entry.configure(height=24)
                entry.pack(side=tk.LEFT, padx=(4, 6))

                lbl_countdown = ctk.CTkLabel(rpad, text="-", text_color="#9CA3AF", font=("Consolas", 10, "bold"), anchor=tk.W)
                lbl_countdown.pack(side=tk.LEFT)

                self.skill_vars[key_name] = {
                    "enabled": var_en,
                    "interval": var_sec,
                    "lbl_countdown": lbl_countdown
                }

            for left_k, right_k in pairs:
                if left_k:
                    add_key_row(col_left, left_k)
                if right_k:
                    add_key_row(col_right, right_k)

        # 1. NUMBER KEYS
        make_section(
            "NUMBER KEYS (1 - 5 kiri | 6 - 0 kanan)",
            [("1", "6"), ("2", "7"), ("3", "8"), ("4", "9"), ("5", "0")]
        )

        # 2. FUNCTION KEYS
        make_section(
            "FUNCTION KEYS (F1 - F5 kiri | F6 - F10 kanan)",
            [("f1", "f6"), ("f2", "f7"), ("f3", "f8"), ("f4", "f9"), ("f5", "f10")]
        )

        # Render combo & buff items initially
        self._render_combo_items()
        self._render_buff_items()

        # Show appropriate view based on initial mode
        self._on_skill_mode_changed()

        # Start countdown / status updater
        self.after(100, self._update_skill_countdowns)

    def _select_skill_mode(self, mode_val: str):
        if hasattr(self, "var_skill_mode"):
            self.var_skill_mode.set(mode_val)
        self._on_skill_mode_changed()
        if "auto_skill" not in self.config.data:
            self.config.data["auto_skill"] = dict(DEFAULT_SKILL_CONFIG)
        self.config.data["auto_skill"]["mode"] = mode_val
        self.config.save()

    def _on_skill_mode_changed(self):
        mode = self.var_skill_mode.get() if hasattr(self, "var_skill_mode") else "smart_combo"
        is_smart = (mode == "smart_combo")

        # Update Segmented Mode Cards styling (#30 + #31 Obsidian)
        if hasattr(self, "_mode_card_smart") and hasattr(self, "_mode_card_timer"):
            cards = [
                (self._mode_card_smart, is_smart),
                (self._mode_card_timer, not is_smart)
            ]
            for c_dict, active in cards:
                card_bg = "#132540" if active else "#131822"
                border_col = "#3B82F6" if active else "#1F2937"
                border_w = 2 if active else 1
                title_fg = "#FFFFFF" if active else "#9CA3AF"
                desc_fg = "#93C5FD" if active else "#6B7280"
                pill_text = "✓ AKTIF" if active else "Nonaktif"
                pill_bg = "#10B981" if active else "#1A2230"
                pill_fg = "#FFFFFF" if active else "#6B7280"

                c_dict["card"].configure(fg_color=card_bg, border_color=border_col, border_width=border_w)
                c_dict["title"].configure(text_color=title_fg)
                c_dict["desc"].configure(text_color=desc_fg)
                c_dict["pill"].configure(text=pill_text, fg_color=pill_bg, text_color=pill_fg)

        if hasattr(self, "lbl_skill_mode_active_badge"):
            if is_smart:
                self.lbl_skill_mode_active_badge.configure(text="● AKTIF: SMART COMBO", fg_color="#3B82F6", text_color="#FFFFFF")
            else:
                self.lbl_skill_mode_active_badge.configure(text="● AKTIF: TIMER INTERVAL", fg_color="#8B5CF6", text_color="#FFFFFF")

        if is_smart:
            self.frame_timer_mode.pack_forget()
            self.frame_combo_mode.pack(fill=tk.BOTH, expand=True)
        else:
            self.frame_combo_mode.pack_forget()
            self.frame_timer_mode.pack(fill=tk.BOTH, expand=True)

    def _get_quickslot_orientation(self) -> str:
        if hasattr(self, "var_quickslot_orientation"):
            val = str(self.var_quickslot_orientation.get()).lower().strip()
            if val in ("horizontal", "vertical"):
                return val
        bar = self.config.get("auto_skill", {}).get("quickslot_bar", {}) or {}
        ori = str(bar.get("orientation", "")).lower().strip()
        if ori in ("horizontal", "vertical"):
            return ori
        return "vertical" if (int(bar.get("cols", 10)) == 2 and int(bar.get("rows", 2)) == 10) else "horizontal"

    def _get_slot_options_for_orientation(self, orientation: str) -> List[str]:
        if orientation == "vertical":
            top_prefix = "Kanan"
            bot_prefix = "Kiri"
        else:
            top_prefix = "Atas"
            bot_prefix = "Bawah"

        opts = []
        for i in range(1, 11):
            k = i if i < 10 else 0
            opts.append(f"{top_prefix}: Slot {i} ({k})")
        for i in range(1, 11):
            opts.append(f"{bot_prefix}: Slot F{i}")
        opts.append("Custom Area")
        return opts

    def _format_slot_str_for_orientation(self, slot_str: str, slot_index: int, hotkey: str, orientation: str) -> str:
        s = str(slot_str or "").strip()
        if s == "Custom Area":
            return "Custom Area"
        group_idx, slot_pos = parse_slot_info(s, hotkey)
        slot_num = slot_pos + 1
        if orientation == "vertical":
            top_prefix, bot_prefix = "Kanan", "Kiri"
        else:
            top_prefix, bot_prefix = "Atas", "Bawah"

        if group_idx == 1:
            return f"{bot_prefix}: Slot F{slot_num}"
        num_k = slot_num if slot_num < 10 else 0
        return f"{top_prefix}: Slot {slot_num} ({num_k})"

    def _on_quickslot_orientation_changed(self):
        self._apply_skill_gui_to_config(save_to_disk=False)
        ori = self._get_quickslot_orientation()
        auto_skill = self.config.data.setdefault("auto_skill", dict(DEFAULT_SKILL_CONFIG))
        bar = auto_skill.setdefault("quickslot_bar", dict(DEFAULT_SKILL_CONFIG["quickslot_bar"]))
        bar["orientation"] = ori
        if ori == "vertical":
            bar["cols"] = 2
            bar["rows"] = 10
        else:
            bar["cols"] = 10
            bar["rows"] = 2

        # Convert existing combo & buff slot labels cleanly to match selected orientation
        for item in auto_skill.get("combo_list", []):
            item["slot_str"] = self._format_slot_str_for_orientation(
                item.get("slot_str", ""), item.get("slot_index", 1), item.get("hotkey", ""), ori
            )
        for item in auto_skill.get("buffs", {}).get("list", []):
            item["slot_str"] = self._format_slot_str_for_orientation(
                item.get("slot_str", ""), item.get("slot_index", 1), item.get("hotkey", ""), ori
            )

        self.config.save()
        self._update_quickslot_bar_label()
        self._render_combo_items()
        self._render_buff_items()

        ori_label = "Vertikal (2x10, 1-0 Kanan)" if ori == "vertical" else "Horizontal (10x2, 1-0 Atas)"
        self.append_log(f"⚡ [Auto Skill] Orientasi Bar Quickslot diatur ke: {ori_label}.")
        self.show_toast(f"Orientasi Bar: {ori_label}", level="info")

    def _update_quickslot_bar_label(self):
        bar = self.config.get("auto_skill", {}).get("quickslot_bar", {})
        ori = self._get_quickslot_orientation()
        if ori == "vertical":
            mode_tag = "Vertikal 2x10 (1-0 Kanan)"
        else:
            mode_tag = "Horizontal 10x2 (1-0 Atas)"
        if bar and "x" in bar:
            self.lbl_quickslot_bar_info.configure(
                text=f"Bar {mode_tag}: X={bar.get('x')} Y={bar.get('y')} W={bar.get('w')} H={bar.get('h')}",
                text_color="#10B981"
            )
        else:
            self.lbl_quickslot_bar_info.configure(
                text=f"Bar {mode_tag}: Belum Dikalibrasi",
                text_color="#EF4444"
            )

    def _add_combo_skill(self):
        self._apply_skill_gui_to_config(save_to_disk=False)
        ori = self._get_quickslot_orientation()
        top_prefix = "Kanan" if ori == "vertical" else "Atas"
        bot_prefix = "Kiri" if ori == "vertical" else "Bawah"
        combo_list = self.config.data.setdefault("auto_skill", {}).setdefault("combo_list", [])
        new_idx = len(combo_list) + 1
        if new_idx <= 10:
            num_k = new_idx if new_idx < 10 else 0
            default_slot_str = f"{top_prefix}: Slot {new_idx} ({num_k})"
            default_hk = str(num_k)
        else:
            f_num = min(10, new_idx - 10)
            default_slot_str = f"{bot_prefix}: Slot F{f_num}"
            default_hk = f"f{f_num}"

        combo_list.append({
            "id": f"skill_{int(time.time() * 1000)}",
            "name": f"Skill {new_idx}",
            "hotkey": default_hk,
            "slot_str": default_slot_str,
            "slot_index": new_idx,
            "slot_box": None,
            "template_path": "",
            "similarity_threshold": 0.75,
            "brightness_ratio_threshold": 0.70,
            "cast_delay_sec": 0.30,
            "enabled": True
        })
        self._render_combo_items()

    def _delete_combo_item(self, idx: int):
        self._apply_skill_gui_to_config(save_to_disk=False)
        combo_list = self.config.data.get("auto_skill", {}).get("combo_list", [])
        if 0 <= idx < len(combo_list):
            del combo_list[idx]
            self._render_combo_items()

    def _move_combo_item(self, idx: int, direction: int):
        self._apply_skill_gui_to_config(save_to_disk=False)
        combo_list = self.config.data.get("auto_skill", {}).get("combo_list", [])
        target_idx = idx + direction
        if 0 <= idx < len(combo_list) and 0 <= target_idx < len(combo_list):
            combo_list[idx], combo_list[target_idx] = combo_list[target_idx], combo_list[idx]
            self._render_combo_items()

    def _render_combo_items(self):
        for widget in self.frame_combo_list.winfo_children():
            widget.destroy()

        self._combo_thumbnails = []
        self._combo_row_vars = []
        self._combo_status_labels = []

        combo_list = self.config.get("auto_skill", {}).get("combo_list", [])
        if not combo_list:
            ctk.CTkLabel(
                self.frame_combo_list,
                text="Belum ada skill dalam combo list.\nKlik tombol '➕ Tambah Skill' di atas untuk memulai.",
                text_color="#9CA3AF",
                font=("Segoe UI", 11)
            ).pack(pady=24, padx=10)
            return

        hotkey_options = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "e", "r", "f",
                          "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10"]
        ori = self._get_quickslot_orientation()
        slot_options = self._get_slot_options_for_orientation(ori)

        for idx, item in enumerate(combo_list):
            card = ctk.CTkFrame(
                self.frame_combo_list,
                fg_color="#161C28",
                corner_radius=8,
                border_width=1,
                border_color="#1F2937"
            )
            card.pack(fill=tk.X, padx=4, pady=(0, 6))
            cpad = ctk.CTkFrame(card, fg_color="transparent")
            cpad.pack(fill=tk.X, padx=10, pady=8)

            tpl_path = item.get("template_path", "")

            # Header row: Title + Buttons (Up, Down, Delete) + Status badge
            hdr = ctk.CTkFrame(cpad, fg_color="transparent")
            hdr.pack(fill=tk.X, pady=(0, 6))

            ctk.CTkLabel(
                hdr,
                text=f"⚔️ #{idx + 1} • {item.get('name', f'Skill {idx+1}')}",
                text_color="#60A5FA",
                font=("Segoe UI", 11, "bold")
            ).pack(side=tk.LEFT)

            self._make_obsidian_btn(hdr, "🗑️", command=lambda i=idx: self._delete_combo_item(i), variant="danger", height=24, width=28, font_size=10).pack(side=tk.RIGHT, padx=(4, 0))
            self._make_obsidian_btn(hdr, "⬇️", command=lambda i=idx: self._move_combo_item(i, 1), variant="secondary", height=24, width=28, font_size=10, bold=False).pack(side=tk.RIGHT, padx=2)
            self._make_obsidian_btn(hdr, "⬆️", command=lambda i=idx: self._move_combo_item(i, -1), variant="secondary", height=24, width=28, font_size=10, bold=False).pack(side=tk.RIGHT, padx=2)

            lbl_status = ctk.CTkLabel(
                hdr,
                text="[READY]" if tpl_path else "[BELUM DI-CAPTURE]",
                fg_color="#0E121A",
                text_color="#10B981" if tpl_path else "#9CA3AF",
                font=("Consolas", 9, "bold"),
                corner_radius=5,
                height=22,
                padx=7
            )
            lbl_status.pack(side=tk.RIGHT, padx=(0, 6))
            self._combo_status_labels.append(lbl_status)

            # Row 1a: Aktif, Nama, Cast Delay
            r1a = ctk.CTkFrame(cpad, fg_color="transparent")
            r1a.pack(fill=tk.X, pady=(0, 5))

            var_en = tk.BooleanVar(value=item.get("enabled", True))
            ctk.CTkCheckBox(
                r1a,
                text="Aktif",
                variable=var_en,
                checkbox_width=16,
                checkbox_height=16,
                corner_radius=4,
                fg_color="#10B981",
                hover_color="#059669",
                border_color="#4B5563",
                text_color="#10B981",
                font=("Segoe UI", 10, "bold"),
                width=58
            ).pack(side=tk.LEFT, padx=(0, 6))

            ctk.CTkLabel(r1a, text="Nama:", text_color="#9CA3AF", font=("Segoe UI", 10)).pack(side=tk.LEFT)
            var_name = tk.StringVar(value=item.get("name", f"Skill {idx+1}"))
            ent_n = self._make_obsidian_entry(r1a, width=105, textvariable=var_name, font_color="#F3F4F6", mono=False)
            ent_n.configure(height=26)
            ent_n.pack(side=tk.LEFT, padx=(4, 10))

            ctk.CTkLabel(r1a, text="Delay (s):", text_color="#9CA3AF", font=("Segoe UI", 10)).pack(side=tk.LEFT)
            var_delay = tk.StringVar(value=str(item.get("cast_delay_sec", 0.30)))
            ent_d = self._make_obsidian_entry(r1a, width=50, textvariable=var_delay, font_color="#F3F4F6")
            ent_d.configure(height=26)
            ent_d.pack(side=tk.LEFT, padx=(4, 0))

            # Row 1b: Slot & Hotkey selectors
            r1b = ctk.CTkFrame(cpad, fg_color="transparent")
            r1b.pack(fill=tk.X, pady=(0, 6))

            ctk.CTkLabel(r1b, text="Slot:", text_color="#9CA3AF", font=("Segoe UI", 10)).pack(side=tk.LEFT)
            init_slot_str = item.get("slot_str")
            if not init_slot_str or init_slot_str not in slot_options:
                init_slot_str = self._format_slot_str_for_orientation(
                    init_slot_str or "", item.get("slot_index", 1), item.get("hotkey", ""), ori
                )
                if init_slot_str not in slot_options:
                    init_slot_str = "Custom Area"

            var_slot = tk.StringVar(value=init_slot_str)
            var_hotkey = tk.StringVar(value=str(item.get("hotkey", "1")).lower())

            def _on_slot_change(val, vs=var_slot, vh=var_hotkey):
                if val.startswith("Atas: Slot ") or val.startswith("Kanan: Slot "):
                    import re
                    m = re.search(r"\((\d+)\)", val)
                    if m:
                        vh.set(m.group(1))
                elif val.startswith("Bawah: Slot ") or val.startswith("Kiri: Slot "):
                    import re
                    m = re.search(r"(F\d+)", val, re.IGNORECASE)
                    if m:
                        vh.set(m.group(1).lower())

            cb_slot = self._make_obsidian_combo(r1b, slot_options, variable=var_slot, width=155, command=_on_slot_change)
            cb_slot.pack(side=tk.LEFT, padx=(4, 10))

            ctk.CTkLabel(r1b, text="Key:", text_color="#9CA3AF", font=("Segoe UI", 10)).pack(side=tk.LEFT)
            cb_hotkey = self._make_obsidian_combo(r1b, hotkey_options, variable=var_hotkey, width=64)
            cb_hotkey.pack(side=tk.LEFT, padx=(4, 0))

            # Row 2: Template icon & capture actions
            r2 = ctk.CTkFrame(cpad, fg_color="transparent")
            r2.pack(fill=tk.X, pady=(0, 4))

            img_displayed = False
            if tpl_path:
                full_tpl_path = Path(tpl_path) if Path(tpl_path).is_absolute() else Path(self.config.base_dir) / tpl_path
                if full_tpl_path.exists():
                    try:
                        pil_img = Image.open(full_tpl_path).convert("RGB")
                        ctk_thumb = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(28, 28))
                        self._combo_thumbnails.append(ctk_thumb)
                        ctk.CTkLabel(r2, image=ctk_thumb, text="", fg_color="#0B0E14", corner_radius=5).pack(side=tk.LEFT, padx=(0, 6))
                        img_displayed = True
                    except Exception:
                        pass

            if not img_displayed:
                ctk.CTkLabel(
                    r2, text="No Icon", fg_color="#0B0E14", text_color="#6B7280",
                    font=("Consolas", 9), corner_radius=5, width=54, height=28
                ).pack(side=tk.LEFT, padx=(0, 6))

            self._make_obsidian_btn(r2, "📸 Ambil Slot", command=lambda i=idx: self.capture_skill_icon_from_slot(i), variant="success", height=26, font_size=10).pack(side=tk.LEFT, padx=(0, 4))
            self._make_obsidian_btn(r2, "✂️ Crop", command=lambda i=idx: self.capture_skill_icon_manual(i), variant="secondary", height=26, font_size=10, bold=False).pack(side=tk.LEFT, padx=(0, 4))
            self._make_obsidian_btn(r2, "📍 Set Slot", command=lambda i=idx: self.calibrate_single_skill_slot(i), variant="secondary", height=26, font_size=10, bold=False).pack(side=tk.LEFT)

            # Slot box / position pill on clean footer line
            slot_box = item.get("slot_box")
            if slot_box:
                box_str = f"Box: X={slot_box.get('x')} Y={slot_box.get('y')} W={slot_box.get('w')} H={slot_box.get('h')}"
            else:
                box_str = f"Auto: {init_slot_str}"
            ctk.CTkLabel(
                cpad, text=box_str, fg_color="#0E121A", text_color="#9CA3AF",
                font=("Consolas", 9), corner_radius=5, height=20, padx=6, anchor=tk.W
            ).pack(anchor=tk.W, pady=(2, 0))

            self._combo_row_vars.append({
                "id": item.get("id", f"skill_{idx+1}"),
                "enabled": var_en,
                "name": var_name,
                "slot_str": var_slot,
                "hotkey": var_hotkey,
                "delay": var_delay,
                "slot_box": slot_box,
                "template_path": tpl_path,
                "similarity_threshold": item.get("similarity_threshold", 0.75),
                "brightness_ratio_threshold": item.get("brightness_ratio_threshold", 0.70)
            })

    def calibrate_quickslot_bar(self):
        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()
        ori = self._get_quickslot_orientation()
        is_vert = (ori == "vertical")
        cols, rows = (2, 10) if is_vert else (10, 2)

        def on_saved(rect):
            x1, y1, x2, y2 = rect
            w = max(10, x2 - x1)
            h = max(10, y2 - y1)
            if "auto_skill" not in self.config.data:
                self.config.data["auto_skill"] = dict(DEFAULT_SKILL_CONFIG)
            self.config.data["auto_skill"]["quickslot_bar"] = {
                "x": x1, "y": y1, "w": w, "h": h, "cols": cols, "rows": rows, "orientation": ori
            }
            self.config.save()
            self._update_quickslot_bar_label()
            if is_vert:
                self.append_log(f"⚡ [Auto Skill] Bar Quickslot Vertikal (2 Kolom x 10 Baris) dikalibrasi: X={x1}, Y={y1}, W={w}, H={h}.")
                messagebox.showinfo(
                    "Kalibrasi Berhasil",
                    f"Bar Quickslot Vertikal (2 Kolom x 10 Baris) berhasil disimpan!\nKoordinat: X={x1}, Y={y1}, W={w}, H={h}\n\n"
                    f"• Kolom Kanan: Tombol 1 s/d 0 (10 slot dari atas ke bawah)\n"
                    f"• Kolom Kiri: Tombol F1 s/d F10 (10 slot dari atas ke bawah)\n\n"
                    f"Setiap slot sekarang otomatis terpotong 1 grid vertikal."
                )
            else:
                self.append_log(f"⚡ [Auto Skill] Bar Quickslot Horizontal (10 Kolom x 2 Baris) dikalibrasi: X={x1}, Y={y1}, W={w}, H={h}.")
                messagebox.showinfo(
                    "Kalibrasi Berhasil",
                    f"Bar Quickslot Horizontal (10 Kolom x 2 Baris) berhasil disimpan!\nKoordinat: X={x1}, Y={y1}, W={w}, H={h}\n\n"
                    f"• Baris Atas: Tombol 1 s/d 0 (10 slot)\n"
                    f"• Baris Bawah: Tombol F1 s/d F10 (10 slot)\n\n"
                    f"Setiap slot sekarang otomatis terpotong 1 grid (hanya barisnya masing-masing)."
                )

        if is_vert:
            title_msg = "Pilih Seluruh Bar Quickslot VERTIKAL (2 Kolom x 10 Baris: Kiri F1-F10, Kanan 1-0)"
        else:
            title_msg = "Pilih Seluruh Bar Quickslot HORIZONTAL (10 Kolom x 2 Baris: Atas 1-0, Bawah F1-F10)"
        AreaSelectorWindow(self, title_msg, cols, rows, client_img, on_saved)

    def calibrate_single_skill_slot(self, idx: int):
        self._apply_skill_gui_to_config(save_to_disk=False)
        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()

        def on_saved(rect):
            x1, y1, x2, y2 = rect
            w = max(5, x2 - x1)
            h = max(5, y2 - y1)
            combo_list = self.config.data.get("auto_skill", {}).get("combo_list", [])
            if 0 <= idx < len(combo_list):
                combo_list[idx]["slot_box"] = {"x": x1, "y": y1, "w": w, "h": h}
                self.config.save()
                self._render_combo_items()
                self.append_log(f"⚡ [Auto Skill] Slot #{idx+1} box dikalibrasi: X={x1}, Y={y1}, W={w}, H={h}")
                self.show_toast(f"✓ Area Slot #{idx+1} berhasil disimpan!", level="success")

        AreaSelectorWindow(self, f"Pilih Kotak Slot untuk Combo #{idx+1}", 1, 1, client_img, on_saved)

    def capture_skill_icon_from_slot(self, idx: int):
        self._apply_skill_gui_to_config(save_to_disk=False)
        combo_list = self.config.data.get("auto_skill", {}).get("combo_list", [])
        if not (0 <= idx < len(combo_list)):
            return
        item = combo_list[idx]
        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()

        crop_img = self.bot.skills.get_skill_slot_crop(client_img, item)
        if not crop_img:
            messagebox.showwarning(
                "Slot Belum Dikalibrasi",
                f"Kotak slot untuk #{idx+1} belum diketahui.\n"
                f"Silakan Kalibrasi Bar Skill (10 Slot) terlebih dahulu, atau gunakan tombol '✂️ Crop Manual'."
            )
            return

        skills_dir = self.config.skills_dir
        skills_dir.mkdir(parents=True, exist_ok=True)
        filename = f"skill_{item.get('id', f'idx_{idx}')}_{int(time.time())}.png"
        save_path = skills_dir / filename
        crop_img.save(save_path)

        rel_path = f"assets/skills/{filename}"
        item["template_path"] = rel_path
        self.config.save()
        self._render_combo_items()
        self.append_log(f"⚡ [Auto Skill] Icon aktif #{idx+1} berhasil dicapture dari slot ke {rel_path}.")
        self.show_toast(f"✓ Icon aktif #{idx+1} berhasil dicapture!", level="success")

    def capture_skill_icon_manual(self, idx: int):
        self._apply_skill_gui_to_config(save_to_disk=False)
        combo_list = self.config.data.get("auto_skill", {}).get("combo_list", [])
        if not (0 <= idx < len(combo_list)):
            return
        item = combo_list[idx]
        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()

        def on_saved(rect):
            x1, y1, x2, y2 = rect
            w = max(5, x2 - x1)
            h = max(5, y2 - y1)
            crop_img = client_img.crop(rect)
            skills_dir = self.config.skills_dir
            skills_dir.mkdir(parents=True, exist_ok=True)
            filename = f"skill_{item.get('id', f'idx_{idx}')}_{int(time.time())}.png"
            save_path = skills_dir / filename
            crop_img.save(save_path)

            rel_path = f"assets/skills/{filename}"
            item["template_path"] = rel_path
            item["slot_box"] = {"x": x1, "y": y1, "w": w, "h": h}
            self.config.save()
            self._render_combo_items()
            self.append_log(f"⚡ [Auto Skill] Icon aktif #{idx+1} manual crop berhasil ke {rel_path}.")
            self.show_toast(f"✓ Icon aktif #{idx+1} berhasil disimpan!", level="success")

        AreaSelectorWindow(self, f"Crop Icon Skill Aktif #{idx+1} (Drag Kotak Icon)", 1, 1, client_img, on_saved)

    def _test_detect_combo_skills(self):
        self._apply_skill_gui_to_config(save_to_disk=False)
        combo_list = self.config.data.get("auto_skill", {}).get("combo_list", [])
        if not combo_list:
            messagebox.showinfo("Info", "Belum ada skill dalam combo list.")
            return

        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()

        summary_lines = []
        for idx, item in enumerate(combo_list):
            name = item.get("name", f"Skill {idx+1}")
            hotkey = item.get("hotkey", "?")
            tpl_path = item.get("template_path", "")

            if not tpl_path:
                status_str = "BELUM CAPTURE ICON"
                summary_lines.append(f"• #{idx+1} ({name}, Key {hotkey.upper()}): {status_str}")
                if idx < len(self._combo_status_labels):
                    self._combo_status_labels[idx].configure(text=f"[{status_str}]", text_color="#9CA3AF")
                continue

            crop = self.bot.skills.get_skill_slot_crop(client_img, item)
            if not crop:
                status_str = "SLOT TIDAK DITEMUKAN"
                summary_lines.append(f"• #{idx+1} ({name}, Key {hotkey.upper()}): {status_str}")
                if idx < len(self._combo_status_labels):
                    self._combo_status_labels[idx].configure(text=f"[{status_str}]", text_color="#EF4444")
                continue

            tpl_img = self.bot.skills.load_skill_template(tpl_path)
            if not tpl_img:
                status_str = "FILE TEMPLATE HILANG"
                summary_lines.append(f"• #{idx+1} ({name}, Key {hotkey.upper()}): {status_str}")
                if idx < len(self._combo_status_labels):
                    self._combo_status_labels[idx].configure(text=f"[{status_str}]", text_color="#EF4444")
                continue

            is_active = self.bot.skills.is_skill_active(client_img, item, tpl_img)
            if is_active:
                status_str = "READY / AKTIF"
                color = "#10B981"
            else:
                status_str = "COOLDOWN (GELAP)"
                color = "#EF4444"

            summary_lines.append(f"• #{idx+1} ({name}, Key {hotkey.upper()}): {status_str}")
            if idx < len(self._combo_status_labels):
                self._combo_status_labels[idx].configure(text=f"[{status_str}]", text_color=color)

        res_text = "\n".join(summary_lines)
        self.append_log(f"⚡ [Auto Skill Test Cooldown]:\n{res_text}")
        messagebox.showinfo("Hasil Cek Cooldown Real-time", f"Hasil deteksi saat ini:\n\n{res_text}")

    # =========================================================================
    # Target Monster Detection Handlers
    # =========================================================================
    def _update_target_monster_label(self):
        area = self.config.get("auto_skill", {}).get("target_monster", {}).get("area", {})
        if area and "x" in area:
            self.lbl_target_monster_info.configure(
                text=f"Kotak: X={area.get('x')} Y={area.get('y')} W={area.get('w')} H={area.get('h')}",
                text_color="#10B981"
            )
        else:
            self.lbl_target_monster_info.configure(
                text="Kotak: Belum Dikalibrasi",
                text_color="#EF4444"
            )

    def calibrate_target_monster_area(self):
        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()

        def on_saved(rect):
            x1, y1, x2, y2 = rect
            w = max(10, x2 - x1)
            h = max(10, y2 - y1)
            if "auto_skill" not in self.config.data:
                self.config.data["auto_skill"] = dict(DEFAULT_SKILL_CONFIG)
            tgt_cfg = self.config.data["auto_skill"].setdefault("target_monster", dict(DEFAULT_SKILL_CONFIG["target_monster"]))
            tgt_cfg["area"] = {
                "x": x1, "y": y1, "w": w, "h": h
            }
            self.config.save()
            self._update_target_monster_label()
            self.append_log(f"🎯 [Target Monster] Kotak target monster dikalibrasi: X={x1}, Y={y1}, W={w}, H={h}.")
            messagebox.showinfo(
                "Kalibrasi Berhasil",
                f"Kotak Target Monster berhasil disimpan!\nKoordinat: X={x1}, Y={y1}, W={w}, H={h}\n\n"
                f"Macro akan memonitor HP bar dan status target di area ini agar tidak spam skill saat target kosong."
            )

        AreaSelectorWindow(self, "Pilih Kotak Target Monster (Tempat Nama & HP Monster Muncul di Layar)", 1, 1, client_img, on_saved)

    def _test_detect_target_monster(self):
        self._apply_skill_gui_to_config(save_to_disk=False)
        tgt_cfg = self.config.data.get("auto_skill", {}).get("target_monster", {})
        area = tgt_cfg.get("area")
        if not area or "x" not in area:
            messagebox.showwarning("Perhatian", "Area Target Monster belum dikalibrasi.\nSilakan klik '🎯 Kalibrasi Kotak Target Monster' terlebih dahulu.")
            return

        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()
        if client_img is None:
            messagebox.showerror("Error", "Gagal mengambil capture layar game.")
            return

        is_targeted = self.bot.skills.has_target_monster(client_img, tgt_cfg)
        if is_targeted:
            res_str = "🎯 TARGET MONSTER TERDETEKSI!\n\nStatus: HP Bar / Frame Target Monster AKTIF.\nSkill akan dieksekusi normal saat kondisi ini."
            self.append_log("🎯 [Test Target Monster]: TARGET TERDETEKSI (HP Bar Monster Aktif).")
            messagebox.showinfo("Hasil Cek Target Monster", res_str)
        else:
            res_str = "⚪ TARGET KOSONG / HILANG.\n\nStatus: Tidak ada target monster yang terdeteksi.\nSkill akan di-HOLD (tidak spam) sampai target monster baru muncul."
            self.append_log("⚪ [Test Target Monster]: TARGET KOSONG (Skill di-HOLD).")
            messagebox.showinfo("Hasil Cek Target Monster", res_str)

    # =========================================================================
    # Auto Buff (Floating Bar) Handlers
    # =========================================================================
    def _update_floating_buff_label(self):
        area = self.config.get("auto_skill", {}).get("buffs", {}).get("floating_area", {})
        if area and "x" in area:
            self.lbl_floating_buff_info.configure(
                text=f"Area: X={area.get('x')} Y={area.get('y')} W={area.get('w')} H={area.get('h')}",
                text_color="#10B981"
            )
        else:
            self.lbl_floating_buff_info.configure(
                text="Area: Belum Dikalibrasi",
                text_color="#EF4444"
            )

    def calibrate_floating_buff_area(self):
        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()

        def on_saved(rect):
            x1, y1, x2, y2 = rect
            w = max(10, x2 - x1)
            h = max(10, y2 - y1)
            if "auto_skill" not in self.config.data:
                self.config.data["auto_skill"] = dict(DEFAULT_SKILL_CONFIG)
            buffs_cfg = self.config.data["auto_skill"].setdefault("buffs", dict(DEFAULT_SKILL_CONFIG["buffs"]))
            buffs_cfg["floating_area"] = {
                "x": x1, "y": y1, "w": w, "h": h
            }
            self.config.save()
            self._update_floating_buff_label()
            self.append_log(f"🛡️ [Auto Buff] Floating Buff Area dikalibrasi: X={x1}, Y={y1}, W={w}, H={h}.")
            messagebox.showinfo(
                "Kalibrasi Berhasil",
                f"Floating Buff Area berhasil disimpan!\nKoordinat: X={x1}, Y={y1}, W={w}, H={h}\n\n"
                f"Macro akan memonitor kemunculan icon buff di area ini."
            )

        AreaSelectorWindow(self, "Pilih Area Floating Buff (Tempat Icon Buff Muncul di Layar)", 1, 1, client_img, on_saved)

    def _add_buff_item(self):
        self._apply_skill_gui_to_config(save_to_disk=False)
        ori = self._get_quickslot_orientation()
        top_prefix = "Kanan" if ori == "vertical" else "Atas"
        bot_prefix = "Kiri" if ori == "vertical" else "Bawah"
        buffs_cfg = self.config.data.setdefault("auto_skill", {}).setdefault("buffs", dict(DEFAULT_SKILL_CONFIG["buffs"]))
        buff_list = buffs_cfg.setdefault("list", [])
        new_idx = len(buff_list) + 1
        default_slot_str = "Custom Area"
        default_hk = "1"
        if new_idx <= 10:
            num_k = new_idx if new_idx < 10 else 0
            default_slot_str = f"{top_prefix}: Slot {new_idx} ({num_k})"
            default_hk = str(num_k)
        else:
            f_num = min(10, new_idx - 10)
            default_slot_str = f"{bot_prefix}: Slot F{f_num}"
            default_hk = f"f{f_num}"

        buff_list.append({
            "id": f"buff_{int(time.time() * 1000)}",
            "name": f"Buff {new_idx}",
            "hotkey": default_hk,
            "slot_str": default_slot_str,
            "slot_index": new_idx,
            "recast_cooldown_sec": 5.0,
            "cast_delay_sec": 1.0,
            "template_path": "",
            "enabled": True
        })
        self._render_buff_items()

    def _delete_buff_item(self, idx: int):
        self._apply_skill_gui_to_config(save_to_disk=False)
        buff_list = self.config.data.get("auto_skill", {}).get("buffs", {}).get("list", [])
        if 0 <= idx < len(buff_list):
            del buff_list[idx]
            self._render_buff_items()

    def _render_buff_items(self):
        for widget in self.frame_buff_list.winfo_children():
            widget.destroy()

        self._buff_thumbnails = []
        self._buff_row_vars = []
        self._buff_status_labels = []

        buff_list = self.config.get("auto_skill", {}).get("buffs", {}).get("list", [])
        if not buff_list:
            ctk.CTkLabel(
                self.frame_buff_list,
                text="Belum ada buff terdaftar.\nKlik tombol '➕ Tambah Buff' di atas untuk menambahkan buff yang ingin dimonitor.",
                text_color="#9CA3AF",
                font=("Segoe UI", 11)
            ).pack(pady=24, padx=10)
            return

        hotkey_options = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0",
                          "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "e", "r", "f"]
        ori = self._get_quickslot_orientation()
        slot_options = self._get_slot_options_for_orientation(ori)

        for idx, item in enumerate(buff_list):
            card = ctk.CTkFrame(
                self.frame_buff_list,
                fg_color="#161C28",
                corner_radius=8,
                border_width=1,
                border_color="#1F2937"
            )
            card.pack(fill=tk.X, padx=4, pady=(0, 6))
            cpad = ctk.CTkFrame(card, fg_color="transparent")
            cpad.pack(fill=tk.X, padx=10, pady=8)

            tpl_path = item.get("template_path") or item.get("icon_filename", "")

            # Header row: Title + Delete button + Status badge
            hdr = ctk.CTkFrame(cpad, fg_color="transparent")
            hdr.pack(fill=tk.X, pady=(0, 6))

            ctk.CTkLabel(
                hdr,
                text=f"🛡️ #{idx + 1} • {item.get('name', f'Buff {idx+1}')}",
                text_color="#10B981",
                font=("Segoe UI", 11, "bold")
            ).pack(side=tk.LEFT)

            self._make_obsidian_btn(hdr, "🗑️", command=lambda i=idx: self._delete_buff_item(i), variant="danger", height=24, width=28, font_size=10).pack(side=tk.RIGHT, padx=(4, 0))

            lbl_status = ctk.CTkLabel(
                hdr,
                text="[READY]" if tpl_path else "[BELUM DI-CAPTURE]",
                fg_color="#0E121A",
                text_color="#10B981" if tpl_path else "#9CA3AF",
                font=("Consolas", 9, "bold"),
                corner_radius=5,
                height=22,
                padx=7
            )
            lbl_status.pack(side=tk.RIGHT, padx=(0, 4))
            self._buff_status_labels.append(lbl_status)

            # Row 1a: Aktif, Nama, Recast Cooldown, Cast Delay
            r1a = ctk.CTkFrame(cpad, fg_color="transparent")
            r1a.pack(fill=tk.X, pady=(0, 5))

            var_en = tk.BooleanVar(value=item.get("enabled", True))
            ctk.CTkCheckBox(
                r1a,
                text="Aktif",
                variable=var_en,
                checkbox_width=16,
                checkbox_height=16,
                corner_radius=4,
                fg_color="#10B981",
                hover_color="#059669",
                border_color="#4B5563",
                text_color="#10B981",
                font=("Segoe UI", 10, "bold"),
                width=58
            ).pack(side=tk.LEFT, padx=(0, 6))

            ctk.CTkLabel(r1a, text="Nama:", text_color="#9CA3AF", font=("Segoe UI", 10)).pack(side=tk.LEFT)
            var_name = tk.StringVar(value=item.get("name", f"Buff {idx+1}"))
            ent_n = self._make_obsidian_entry(r1a, width=105, textvariable=var_name, font_color="#F3F4F6", mono=False)
            ent_n.configure(height=26)
            ent_n.pack(side=tk.LEFT, padx=(4, 8))

            ctk.CTkLabel(r1a, text="CD (s):", text_color="#9CA3AF", font=("Segoe UI", 10)).pack(side=tk.LEFT)
            var_recast_cd = tk.StringVar(value=str(item.get("recast_cooldown_sec", 5.0)))
            ent_rc = self._make_obsidian_entry(r1a, width=46, textvariable=var_recast_cd, font_color="#F3F4F6")
            ent_rc.configure(height=26)
            ent_rc.pack(side=tk.LEFT, padx=(4, 8))

            ctk.CTkLabel(r1a, text="Delay (s):", text_color="#9CA3AF", font=("Segoe UI", 10)).pack(side=tk.LEFT)
            var_delay = tk.StringVar(value=str(item.get("cast_delay_sec", 1.0)))
            ent_dl = self._make_obsidian_entry(r1a, width=46, textvariable=var_delay, font_color="#F3F4F6")
            ent_dl.configure(height=26)
            ent_dl.pack(side=tk.LEFT, padx=(4, 0))

            # Row 1b: Slot Buff & Hotkey
            r1b = ctk.CTkFrame(cpad, fg_color="transparent")
            r1b.pack(fill=tk.X, pady=(0, 6))

            ctk.CTkLabel(r1b, text="Slot Buff:", text_color="#9CA3AF", font=("Segoe UI", 10)).pack(side=tk.LEFT)
            init_slot_str = item.get("slot_str")
            if not init_slot_str or init_slot_str not in slot_options:
                init_slot_str = self._format_slot_str_for_orientation(
                    init_slot_str or "", item.get("slot_index", 1), item.get("hotkey", ""), ori
                )
                if init_slot_str not in slot_options:
                    init_slot_str = "Custom Area"

            var_slot = tk.StringVar(value=init_slot_str)
            var_hotkey = tk.StringVar(value=str(item.get("hotkey", "1")).lower())

            def _on_buff_slot_change(val, vs=var_slot, vh=var_hotkey):
                if val.startswith("Atas: Slot ") or val.startswith("Kanan: Slot "):
                    import re
                    m = re.search(r"\((\d+)\)", val)
                    if m:
                        vh.set(m.group(1))
                elif val.startswith("Bawah: Slot ") or val.startswith("Kiri: Slot "):
                    import re
                    m = re.search(r"(F\d+)", val, re.IGNORECASE)
                    if m:
                        vh.set(m.group(1).lower())

            cb_slot = self._make_obsidian_combo(r1b, slot_options, variable=var_slot, width=155, command=_on_buff_slot_change)
            cb_slot.pack(side=tk.LEFT, padx=(4, 10))

            ctk.CTkLabel(r1b, text="Key:", text_color="#9CA3AF", font=("Segoe UI", 10)).pack(side=tk.LEFT)
            cb_hotkey = self._make_obsidian_combo(r1b, hotkey_options, variable=var_hotkey, width=64)
            cb_hotkey.pack(side=tk.LEFT, padx=(4, 0))

            # Row 2: Template icon, capture actions
            r2 = ctk.CTkFrame(cpad, fg_color="transparent")
            r2.pack(fill=tk.X)

            img_displayed = False
            if tpl_path:
                full_tpl_path = Path(tpl_path) if Path(tpl_path).is_absolute() else Path(self.config.base_dir) / tpl_path
                if full_tpl_path.exists():
                    try:
                        pil_img = Image.open(full_tpl_path).convert("RGB")
                        ctk_thumb = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(28, 28))
                        self._buff_thumbnails.append(ctk_thumb)
                        ctk.CTkLabel(r2, image=ctk_thumb, text="", fg_color="#0B0E14", corner_radius=5).pack(side=tk.LEFT, padx=(0, 6))
                        img_displayed = True
                    except Exception:
                        pass

            if not img_displayed:
                ctk.CTkLabel(
                    r2, text="No Icon", fg_color="#0B0E14", text_color="#6B7280",
                    font=("Consolas", 9), corner_radius=5, width=54, height=28
                ).pack(side=tk.LEFT, padx=(0, 6))

            self._make_obsidian_btn(r2, "📸 Ambil Slot", command=lambda i=idx: self.capture_buff_icon_from_slot(i), variant="success", height=26, font_size=10).pack(side=tk.LEFT, padx=(0, 4))
            self._make_obsidian_btn(r2, "✂️ Crop Floating", command=lambda i=idx: self.capture_buff_icon_from_floating(i), variant="secondary", height=26, font_size=10, bold=False).pack(side=tk.LEFT)

            self._buff_row_vars.append({
                "id": item.get("id", f"buff_{idx+1}"),
                "enabled": var_en,
                "name": var_name,
                "slot_str": var_slot,
                "hotkey": var_hotkey,
                "recast_cooldown_sec": var_recast_cd,
                "cast_delay_sec": var_delay,
                "template_path": tpl_path
            })

    def capture_buff_icon_from_slot(self, idx: int):
        self._apply_skill_gui_to_config(save_to_disk=False)
        buff_list = self.config.data.get("auto_skill", {}).get("buffs", {}).get("list", [])
        if not (0 <= idx < len(buff_list)):
            return
        item = buff_list[idx]
        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()

        raw_crop = self.bot.skills.get_skill_slot_crop(client_img, item)
        if not raw_crop:
            messagebox.showwarning(
                "Slot Belum Dikalibrasi",
                f"Kotak slot untuk Buff #{idx+1} belum diketahui.\n"
                f"Silakan Kalibrasi Bar Skill terlebih dahulu pada tab Combo Serang, atau gunakan tombol '✂️ Crop dari Floating Buff'."
            )
            return

        # Eliminasi border slot luar (~16%) agar ikon bersih tanpa frame saat dicocokkan dengan floating buff (#27)
        crop_img = trim_slot_border(raw_crop, ratio=0.16, min_size=16)

        skills_dir = self.config.skills_dir
        skills_dir.mkdir(parents=True, exist_ok=True)
        filename = f"buff_{item.get('id', f'idx_{idx}')}_{int(time.time())}.png"
        save_path = skills_dir / filename
        crop_img.save(save_path)

        rel_path = f"assets/skills/{filename}"
        item["template_path"] = rel_path
        self.config.save()
        self._render_buff_items()
        self.append_log(f"🛡️ [Auto Buff] Icon buff #{idx+1} dicapture bebas border ({crop_img.width}x{crop_img.height}px) ke {rel_path}.")
        self.show_toast(f"✓ Icon Buff #{idx+1} bebas border disimpan!", level="success")

    def capture_buff_icon_from_floating(self, idx: int):
        self._apply_skill_gui_to_config(save_to_disk=False)
        buff_list = self.config.data.get("auto_skill", {}).get("buffs", {}).get("list", [])
        if not (0 <= idx < len(buff_list)):
            return
        item = buff_list[idx]
        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()

        def on_saved(rect):
            x1, y1, x2, y2 = rect
            w = max(5, x2 - x1)
            h = max(5, y2 - y1)
            crop_img = client_img.crop(rect)
            skills_dir = self.config.skills_dir
            skills_dir.mkdir(parents=True, exist_ok=True)
            filename = f"buff_{item.get('id', f'idx_{idx}')}_{int(time.time())}.png"
            save_path = skills_dir / filename
            crop_img.save(save_path)

            rel_path = f"assets/skills/{filename}"
            item["template_path"] = rel_path
            self.config.save()
            self._render_buff_items()
            self.append_log(f"🛡️ [Auto Buff] Icon buff #{idx+1} berhasil di-crop dari floating area ke {rel_path}.")
            self.show_toast(f"✓ Icon Buff #{idx+1} berhasil disimpan!", level="success")

        AreaSelectorWindow(self, f"Crop Icon Buff #{idx+1} dari Floating Buff Bar", 1, 1, client_img, on_saved)

    def _test_detect_buffs(self):
        self._apply_skill_gui_to_config(save_to_disk=False)
        buffs_cfg = self.config.data.get("auto_skill", {}).get("buffs", {})
        buff_list = buffs_cfg.get("list", [])
        if not buff_list:
            messagebox.showinfo("Info", "Belum ada buff dalam daftar Auto Buff.")
            return

        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()
        if client_img is None:
            messagebox.showerror("Error", "Gagal mengambil capture layar game.")
            return

        summary_lines = []
        for idx, item in enumerate(buff_list):
            name = item.get("name", f"Buff {idx+1}")
            hotkey = item.get("hotkey", "?")
            tpl_path = item.get("template_path") or item.get("icon_filename", "")

            if not tpl_path:
                status_str = "BELUM CAPTURE ICON"
                summary_lines.append(f"• #{idx+1} ({name}, Key {hotkey.upper()}): {status_str}")
                if idx < len(self._buff_status_labels):
                    self._buff_status_labels[idx].configure(text=f"[{status_str}]", text_color="#9CA3AF")
                continue

            is_present = self.bot.skills.is_buff_present_in_floating_area(client_img, item)
            if is_present:
                status_str = "AKTIF DI FLOATING BAR"
                color = "#10B981"
            else:
                status_str = "HILANG / EXPIRED (PERLU RECAST)"
                color = "#EF4444"

            summary_lines.append(f"• #{idx+1} ({name}, Key {hotkey.upper()}): {status_str}")
            if idx < len(self._buff_status_labels):
                self._buff_status_labels[idx].configure(text=f"[{status_str}]", text_color=color)

        res_text = "\n".join(summary_lines)
        self.append_log(f"🛡️ [Auto Buff Test]:\n{res_text}")
        messagebox.showinfo("Hasil Cek Floating Buff", f"Status buff saat ini di Floating Buff Area:\n\n{res_text}")

    def _apply_skill_gui_to_config(self, save_to_disk=False):
        if "auto_skill" not in self.config.data:
            self.config.data["auto_skill"] = dict(DEFAULT_SKILL_CONFIG)

        if hasattr(self, "var_skill_enabled"):
            self.config.data["auto_skill"]["enabled"] = self.var_skill_enabled.get()
        if hasattr(self, "var_skill_sync_hunt"):
            self.config.data["auto_skill"]["sync_with_auto_hunt"] = self.var_skill_sync_hunt.get()
        if hasattr(self, "var_skill_mode"):
            self.config.data["auto_skill"]["mode"] = self.var_skill_mode.get()
        if hasattr(self, "var_skill_combo_interval"):
            try:
                self.config.data["auto_skill"]["combo_check_interval_sec"] = max(0.01, float(self.var_skill_combo_interval.get().strip()))
            except ValueError:
                self.config.data["auto_skill"]["combo_check_interval_sec"] = 0.05

        # Save target monster awareness
        if hasattr(self, "var_target_monster_enabled"):
            tgt_cfg = self.config.data["auto_skill"].setdefault("target_monster", dict(DEFAULT_SKILL_CONFIG.get("target_monster", {})))
            tgt_cfg["enabled"] = self.var_target_monster_enabled.get()

        # Save hunt keys (E, R, F)
        if hasattr(self, "var_hunt_e_en"):
            try:
                e_int = max(0.1, float(self.var_hunt_e_interval.get().strip()))
            except ValueError:
                e_int = 1.5
            try:
                r_int = max(0.1, float(self.var_hunt_r_interval.get().strip()))
            except ValueError:
                r_int = 0.8
            try:
                f_int = max(0.1, float(self.var_hunt_f_interval.get().strip()))
            except ValueError:
                f_int = 1.0

            self.config.data["auto_skill"]["hunt_keys"] = {
                "e": {"enabled": self.var_hunt_e_en.get(), "interval": e_int, "desc": "Target Monster (E)"},
                "r": {"enabled": self.var_hunt_r_en.get(), "interval": r_int, "desc": "Serang Monster (R)"},
                "f": {"enabled": self.var_hunt_f_en.get(), "interval": f_int, "desc": "Pick Loot Drop (F)"}
            }

        # Save combo items from UI
        if hasattr(self, "_combo_row_vars") and self._combo_row_vars:
            combo_list = []
            for item_vars in self._combo_row_vars:
                slot_str = item_vars["slot_str"].get()
                import re
                m = re.search(r"\d+", slot_str)
                slot_idx = int(m.group(0)) if m else 1

                try:
                    delay_val = max(0.05, float(item_vars["delay"].get().strip()))
                except ValueError:
                    delay_val = 0.30

                combo_list.append({
                    "id": item_vars["id"],
                    "enabled": item_vars["enabled"].get(),
                    "name": item_vars["name"].get().strip(),
                    "slot_str": slot_str,
                    "slot_index": slot_idx,
                    "hotkey": item_vars["hotkey"].get().strip().lower(),
                    "cast_delay_sec": delay_val,
                    "slot_box": item_vars["slot_box"],
                    "template_path": item_vars["template_path"],
                    "similarity_threshold": item_vars["similarity_threshold"],
                    "brightness_ratio_threshold": item_vars["brightness_ratio_threshold"]
                })
            self.config.data["auto_skill"]["combo_list"] = combo_list

        # Save buffs configuration
        if hasattr(self, "var_buff_enabled"):
            buffs_cfg = self.config.data["auto_skill"].setdefault("buffs", dict(DEFAULT_SKILL_CONFIG["buffs"]))
            buffs_cfg["enabled"] = self.var_buff_enabled.get()
            try:
                buffs_cfg["check_interval_sec"] = max(0.05, float(self.var_buff_check_interval.get().strip()))
            except ValueError:
                buffs_cfg["check_interval_sec"] = 0.5

            if hasattr(self, "_buff_row_vars") and self._buff_row_vars:
                buff_list = []
                for item_vars in self._buff_row_vars:
                    slot_str = item_vars["slot_str"].get()
                    import re
                    m = re.search(r"\d+", slot_str)
                    slot_idx = int(m.group(0)) if m else 1

                    try:
                        recast_cd = max(1.0, float(item_vars["recast_cooldown_sec"].get().strip()))
                    except ValueError:
                        recast_cd = 5.0

                    try:
                        cast_delay = max(0.1, float(item_vars["cast_delay_sec"].get().strip()))
                    except ValueError:
                        cast_delay = 1.0

                    buff_list.append({
                        "id": item_vars["id"],
                        "enabled": item_vars["enabled"].get(),
                        "name": item_vars["name"].get().strip(),
                        "slot_str": slot_str,
                        "slot_index": slot_idx,
                        "hotkey": item_vars["hotkey"].get().strip().lower(),
                        "recast_cooldown_sec": recast_cd,
                        "cast_delay_sec": cast_delay,
                        "template_path": item_vars["template_path"]
                    })
                buffs_cfg["list"] = buff_list

        # Save timer interval keys from UI
        if hasattr(self, "skill_vars") and self.skill_vars:
            if "keys" not in self.config.data["auto_skill"]:
                self.config.data["auto_skill"]["keys"] = {}
            for k, widgets in self.skill_vars.items():
                try:
                    sec_val = float(widgets["interval"].get().strip())
                except ValueError:
                    sec_val = 10.0
                self.config.data["auto_skill"]["keys"][k] = {
                    "enabled": widgets["enabled"].get(),
                    "interval": max(0.1, sec_val)
                }
            # Ensure e/r/f legacy entries in 'keys' stay disabled (strictly controlled by hunt_keys) (#29)
            for hk in ("e", "r", "f"):
                if hk in self.config.data["auto_skill"]["keys"]:
                    self.config.data["auto_skill"]["keys"][hk]["enabled"] = False

        if save_to_disk:
            self.config.save()

    def _save_skill_settings(self):
        try:
            self._apply_skill_gui_to_config(save_to_disk=True)
            self.show_toast("✓ Pengaturan Auto Skill berhasil disimpan!", level="success")
        except Exception as e:
            self.show_toast(f"Gagal menyimpan skill: {e}", level="error")

    def _reset_skill_timers(self):
        self.bot.skills.reset_timers()
        if hasattr(self, "skill_vars") and self.skill_vars:
            for k, widgets in self.skill_vars.items():
                widgets["lbl_countdown"].configure(text="-", text_color="#9CA3AF")
        if hasattr(self, "lbl_hunt_e_cd"):
            self.lbl_hunt_e_cd.configure(text="-", text_color="#9CA3AF")
            self.lbl_hunt_r_cd.configure(text="-", text_color="#9CA3AF")
            self.lbl_hunt_f_cd.configure(text="-", text_color="#9CA3AF")
        if hasattr(self, "lbl_target_monster_live"):
            self.lbl_target_monster_live.configure(text="[RESET]", text_color="#9CA3AF")
        if hasattr(self, "_combo_status_labels"):
            for lbl in self._combo_status_labels:
                lbl.configure(text="[RESET]", text_color="#9CA3AF")
        if hasattr(self, "_buff_status_labels"):
            for lbl in self._buff_status_labels:
                lbl.configure(text="[RESET]", text_color="#9CA3AF")

    def _set_label_if_changed(self, cache_key: Any, widget, text: str, text_color: Optional[str] = None):
        """Updates a CTkLabel only when its displayed text or color changed."""
        cache = getattr(self, "_ui_label_cache", None)
        if cache is None:
            cache = {}
            self._ui_label_cache = cache
        sig = (id(widget), text, text_color)
        if cache.get(cache_key) == sig:
            return
        cache[cache_key] = sig
        if text_color is not None:
            widget.configure(text=text, text_color=text_color)
        else:
            widget.configure(text=text)

    def _update_skill_countdowns(self):
        is_running = False
        on_skill_tab = getattr(self, "current_tab", "dashboard") == "skill"
        try:
            is_running = self.bot.skills.is_running
            if not on_skill_tab and not is_running and getattr(self, "_skill_ui_idle_synced", False):
                self.after(500, self._update_skill_countdowns)
                return
            if not on_skill_tab and is_running:
                self._skill_ui_idle_synced = False
                self.after(400, self._update_skill_countdowns)
                return

            now = time.time()

            # Target Monster live status indicator
            if hasattr(self, "lbl_target_monster_live"):
                if not is_running:
                    self._set_label_if_changed("target_live", self.lbl_target_monster_live, "[STOPPED]", "#9CA3AF")
                elif hasattr(self, "var_target_monster_enabled") and not self.var_target_monster_enabled.get():
                    self._set_label_if_changed("target_live", self.lbl_target_monster_live, "[DETEKSI NONAKTIF]", "#9CA3AF")
                else:
                    has_tgt = getattr(self.bot.skills, "has_target", False)
                    if has_tgt:
                        self._set_label_if_changed("target_live", self.lbl_target_monster_live, "🎯 [TARGET AKTIF]", "#10B981")
                    else:
                        self._set_label_if_changed("target_live", self.lbl_target_monster_live, "⏸️ [HOLD - MENUNGGU]", "#F59E0B")

            # Hunt keys (E, R, F) countdown updates
            if hasattr(self, "lbl_hunt_e_cd"):
                for k, en_var, cd_var, lbl in [
                    ("e", self.var_hunt_e_en, self.var_hunt_e_interval, self.lbl_hunt_e_cd),
                    ("r", self.var_hunt_r_en, self.var_hunt_r_interval, self.lbl_hunt_r_cd),
                    ("f", self.var_hunt_f_en, self.var_hunt_f_interval, self.lbl_hunt_f_cd)
                ]:
                    if not is_running or not en_var.get():
                        self._set_label_if_changed(("hunt", k), lbl, "-", "#9CA3AF")
                        continue
                    try:
                        iv = float(cd_var.get().strip())
                    except ValueError:
                        iv = 1.0
                    last_t = self.bot.skills.last_hunt_press_times.get(k, 0.0)
                    if last_t <= 0.0:
                        self._set_label_if_changed(("hunt", k), lbl, "0.0s", "#F59E0B")
                    else:
                        rem = max(0.0, iv - (now - last_t))
                        self._set_label_if_changed(("hunt", k), lbl, f"{rem:.1f}s", "#F59E0B" if rem <= 0.3 else "#10B981")

            # Timer mode countdown updates
            if hasattr(self, "skill_vars") and self.skill_vars:
                for k, widgets in self.skill_vars.items():
                    is_enabled = widgets["enabled"].get()
                    lbl = widgets["lbl_countdown"]

                    if not is_running or not is_enabled:
                        self._set_label_if_changed(("skill", k), lbl, "-", "#9CA3AF")
                        continue

                    try:
                        interval = float(widgets["interval"].get().strip())
                    except ValueError:
                        interval = 10.0

                    last_t = self.bot.skills.last_press_times.get(k, 0.0)
                    if last_t <= 0.0:
                        disp = "0.0s"
                        fg_color = "#F59E0B"
                    else:
                        elapsed = now - last_t
                        remaining = max(0.0, interval - elapsed)
                        if remaining >= 10.0:
                            disp = f"{int(math.ceil(remaining))}s"
                        elif remaining > 0.0:
                            disp = f"{remaining:.1f}s"
                        else:
                            disp = "0.0s"
                        fg_color = "#F59E0B" if remaining <= 1.0 else "#10B981"

                    self._set_label_if_changed(("skill", k), lbl, disp, fg_color)

            # Smart combo mode live status indicator
            if is_running and hasattr(self, "var_skill_mode") and self.var_skill_mode.get() == "smart_combo":
                active_combo_idx = self.bot.skills.current_combo_index
                if hasattr(self, "_combo_status_labels"):
                    for idx, lbl in enumerate(self._combo_status_labels):
                        if idx == active_combo_idx:
                            self._set_label_if_changed(("combo", idx), lbl, "▶ [RUNNING]", "#60A5FA")

            # Auto Buff live status badges
            if hasattr(self, "_buff_status_labels") and self._buff_status_labels:
                buff_statuses = dict(getattr(self.bot.skills, "buff_status", {}))
                for idx, lbl in enumerate(self._buff_status_labels):
                    if idx < len(self._buff_row_vars):
                        b_id = self._buff_row_vars[idx]["id"]
                        if not is_running:
                            self._set_label_if_changed(("buff", idx), lbl, "[STOPPED]", "#9CA3AF")
                        elif b_id in buff_statuses:
                            is_act = buff_statuses[b_id].get("is_active", False)
                            if is_act:
                                self._set_label_if_changed(("buff", idx), lbl, "[AKTIF]", "#10B981")
                            else:
                                self._set_label_if_changed(("buff", idx), lbl, "[HILANG/RECAST]", "#EF4444")

            self._skill_ui_idle_synced = not is_running
        except Exception:
            pass
        delay_ms = 120 if (is_running and on_skill_tab) else 450
        self.after(delay_ms, self._update_skill_countdowns)

    # =========================================================================
    # TAB 8: Auto Pot (HP & TP)
    # =========================================================================
    # =========================================================================
    # TAB 8: Auto Pot (HP & TP) - Obsidian Dark
    # =========================================================================
    def _make_coord_entry(self, parent, label_text: str, default_val: int):
        ctk.CTkLabel(parent, text=label_text, font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT, padx=(4, 2))
        entry = self._make_obsidian_entry(parent, width=54, font_color="#F3F4F6")
        entry.configure(height=26)
        entry.insert(0, str(default_val))
        entry.pack(side=tk.LEFT, padx=(0, 6))
        return entry

    def _build_pot_tab(self):
        _, container = self._make_scroll_page(self.tab_pot)

        pot_cfg = self.config.get("auto_pot", DEFAULT_POT_CONFIG)
        hp_cfg = pot_cfg.get("hp", DEFAULT_POT_CONFIG["hp"])
        tp_cfg = pot_cfg.get("tp", DEFAULT_POT_CONFIG["tp"])
        prot_cfg = pot_cfg.get("protect", DEFAULT_POT_CONFIG.get("protect", {}))

        # 1. Top Control Header Card
        _, top_inner, _ = self._make_obsidian_card(container, bottom_pad=8)

        self.var_pot_enabled = tk.BooleanVar(value=pot_cfg.get("enabled", True))
        self.var_pot_sync_hunt = tk.BooleanVar(value=pot_cfg.get("sync_with_auto_hunt", True))

        top_sw1 = ctk.CTkFrame(top_inner, fg_color="transparent")
        top_sw1.pack(fill=tk.X, pady=(0, 4))
        self.sw_pot_enabled = self._make_obsidian_switch(
            top_sw1, variable=self.var_pot_enabled, text="🧪 Aktifkan Auto Pot",
            command=self._save_pot_settings, text_color="#60A5FA"
        )
        self.sw_pot_enabled.pack(side=tk.LEFT)

        top_sw2 = ctk.CTkFrame(top_inner, fg_color="transparent")
        top_sw2.pack(fill=tk.X, pady=(2, 8))
        self.sw_pot_sync = self._make_obsidian_switch(
            top_sw2, variable=self.var_pot_sync_hunt, text="⚔️ Sinkronkan dengan Mode Auto Hunt",
            command=self._save_pot_settings, text_color="#D1D5DB", bold=False
        )
        self.sw_pot_sync.pack(side=tk.LEFT)

        # Timing inputs
        timing_row = ctk.CTkFrame(top_inner, fg_color="transparent")
        timing_row.pack(fill=tk.X, pady=(0, 8))

        ctk.CTkLabel(timing_row, text="⏱️ CD Pot (s):", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
        self.entry_pot_cooldown = self._make_obsidian_entry(timing_row, width=56, font_color="#60A5FA")
        self.entry_pot_cooldown.insert(0, str(hp_cfg.get("cooldown_sec", 1.0)))
        self.entry_pot_cooldown.pack(side=tk.LEFT, padx=(4, 14))

        ctk.CTkLabel(timing_row, text="🔍 Interval Cek (s):", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
        self.entry_pot_interval = self._make_obsidian_entry(timing_row, width=56, font_color="#60A5FA")
        self.entry_pot_interval.insert(0, str(pot_cfg.get("check_interval_sec", 0.20)))
        self.entry_pot_interval.pack(side=tk.LEFT, padx=(4, 0))

        # Buttons bar
        btn_bar = ctk.CTkFrame(top_inner, fg_color="transparent")
        btn_bar.pack(fill=tk.X)

        self._make_obsidian_btn(
            btn_bar, "💾 Simpan", command=self._save_pot_settings, variant="success", height=30, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.btn_pot_toggle = self._make_obsidian_btn(
            btn_bar, "▶️ Mulai Auto Pot", command=self._toggle_pot_standalone, variant="primary", height=30, font_size=10
        )
        self.btn_pot_toggle.pack(side=tk.LEFT, padx=(0, 6))

        self._make_obsidian_btn(
            btn_bar, "🔍 Tes Bar", command=lambda: self.test_pot_reading(show_dialog=True), variant="warning", height=30, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.lbl_pot_running_status = ctk.CTkLabel(
            btn_bar,
            text="○ NONAKTIF",
            font=("Consolas", 10, "bold"),
            fg_color="#0E121A",
            text_color="#9CA3AF",
            corner_radius=6,
            height=26,
            padx=8
        )
        self.lbl_pot_running_status.pack(side=tk.RIGHT)

        # 2. HP Section Card
        hp_box = hp_cfg.get("box", {"x": 4, "y": 54, "w": 214, "h": 14})
        _, hp_inner, _ = self._make_obsidian_card(
            container, "❤️ PENGATURAN AUTO POT HP", title_color="#EF4444", bottom_pad=8
        )

        hp_top = ctk.CTkFrame(hp_inner, fg_color="transparent")
        hp_top.pack(fill=tk.X, pady=(0, 6))

        self.lbl_hp_coords = ctk.CTkLabel(
            hp_top,
            text=f"HP box: X={hp_box.get('x', 4)} Y={hp_box.get('y', 54)} W={hp_box.get('w', 214)} H={hp_box.get('h', 14)}",
            font=("Consolas", 10, "bold"),
            fg_color="#0E121A",
            text_color="#F3F4F6",
            corner_radius=6,
            height=26,
            padx=8
        )
        self.lbl_hp_coords.pack(side=tk.LEFT)

        hp_top_btns = ctk.CTkFrame(hp_inner, fg_color="transparent")
        hp_top_btns.pack(fill=tk.X, pady=(0, 8))

        self._make_obsidian_btn(
            hp_top_btns, "🎯 Kalibrasi Kotak HP", command=self.calibrate_hp_box, variant="danger", height=28, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(
            hp_top_btns, "🔍 Deteksi Otomatis", command=self.auto_detect_pot_bars, variant="secondary", height=28, font_size=10, bold=False
        ).pack(side=tk.LEFT)

        # HP Trigger controls (clean 2 rows to prevent clipping in 520px compact)
        hp_ctrl_sw = ctk.CTkFrame(hp_inner, fg_color="transparent")
        hp_ctrl_sw.pack(fill=tk.X, pady=(0, 4))

        self.var_hp_enabled = tk.BooleanVar(value=hp_cfg.get("enabled", True))
        self.sw_hp = self._make_obsidian_switch(
            hp_ctrl_sw, variable=self.var_hp_enabled, text="Aktifkan HP Auto Pot", command=self._save_pot_settings
        )
        self.sw_hp.pack(side=tk.LEFT)

        hp_ctrl = ctk.CTkFrame(hp_inner, fg_color="transparent")
        hp_ctrl.pack(fill=tk.X, pady=(0, 6))

        ctk.CTkLabel(hp_ctrl, text="Threshold (%):", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
        self.entry_hp_threshold = self._make_obsidian_entry(hp_ctrl, width=54, font_color="#EF4444")
        self.entry_hp_threshold.insert(0, str(hp_cfg.get("threshold_pct", 50)))
        self.entry_hp_threshold.pack(side=tk.LEFT, padx=(4, 14))

        ctk.CTkLabel(hp_ctrl, text="Hotkey:", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
        valid_keys = ["f9", "f10", "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "e", "r", "f"]
        self.combo_hp_key = self._make_obsidian_combo(hp_ctrl, valid_keys, width=72)
        current_hp_k = str(hp_cfg.get("key", "f9")).lower()
        self.combo_hp_key.set(current_hp_k if current_hp_k in valid_keys else "f9")
        self.combo_hp_key.pack(side=tk.LEFT, padx=(4, 0))

        # HP Status box matching Dashboard HUD
        hp_stat = ctk.CTkFrame(hp_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937")
        hp_stat.pack(fill=tk.X, pady=(2, 0))
        hp_stat_pad = ctk.CTkFrame(hp_stat, fg_color="transparent")
        hp_stat_pad.pack(fill=tk.X, padx=10, pady=8)

        hp_stat_header = ctk.CTkFrame(hp_stat_pad, fg_color="transparent")
        hp_stat_header.pack(fill=tk.X, pady=(0, 6))
        self.lbl_hp_status = ctk.CTkLabel(hp_stat_header, text="❤️ HP: Standby", font=("Segoe UI", 10, "bold"), text_color="#9CA3AF")
        self.lbl_hp_status.pack(side=tk.LEFT)
        self.lbl_hp_count = ctk.CTkLabel(hp_stat_header, text="Total Pot Diminum: 0", font=("Consolas", 10), text_color="#D1D5DB")
        self.lbl_hp_count.pack(side=tk.RIGHT)

        self.bar_hp = ctk.CTkProgressBar(hp_stat_pad, height=10, corner_radius=5, fg_color="#1F2937", progress_color="#10B981")
        self.bar_hp.pack(fill=tk.X)
        self.bar_hp.set(0.0)

        # 3. Emergency Protect / Heal Skill Section Card
        _, prot_inner, _ = self._make_obsidian_card(
            container, "🛡️ SKILL PROTEKSI DARURAT", title_color="#F59E0B", bottom_pad=8
        )

        ctk.CTkLabel(
            prot_inner,
            text="💡 Terhubung dengan kalibrasi HP di atas. Saat HP di bawah batas darurat, makro menekan skill protect/heal.",
            font=("Segoe UI", 10, "italic"),
            text_color="#10B981",
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=360 if self.is_compact_mode else 620
        ).pack(fill=tk.X, pady=(0, 6))

        prot_sw_row = ctk.CTkFrame(prot_inner, fg_color="transparent")
        prot_sw_row.pack(fill=tk.X, pady=(0, 4))

        self.var_protect_enabled = tk.BooleanVar(value=prot_cfg.get("enabled", False))
        self.sw_protect = self._make_obsidian_switch(
            prot_sw_row, variable=self.var_protect_enabled, text="Aktifkan Protect / Heal", command=self._save_pot_settings
        )
        self.sw_protect.pack(side=tk.LEFT)

        prot_ctrl = ctk.CTkFrame(prot_inner, fg_color="transparent")
        prot_ctrl.pack(fill=tk.X, pady=(0, 6))

        ctk.CTkLabel(prot_ctrl, text="Trigger (%):", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
        self.entry_protect_threshold = self._make_obsidian_entry(prot_ctrl, width=50, font_color="#F59E0B")
        self.entry_protect_threshold.insert(0, str(prot_cfg.get("threshold_pct", 30)))
        self.entry_protect_threshold.pack(side=tk.LEFT, padx=(4, 10))

        ctk.CTkLabel(prot_ctrl, text="Key:", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
        self.combo_protect_key = self._make_obsidian_combo(prot_ctrl, valid_keys, width=64)
        current_prot_k = str(prot_cfg.get("key", "1")).lower()
        self.combo_protect_key.set(current_prot_k if current_prot_k in valid_keys else "1")
        self.combo_protect_key.pack(side=tk.LEFT, padx=(4, 10))

        ctk.CTkLabel(prot_ctrl, text="CD (s):", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
        self.entry_protect_cooldown = self._make_obsidian_entry(prot_ctrl, width=50, font_color="#60A5FA")
        self.entry_protect_cooldown.insert(0, str(prot_cfg.get("cooldown_sec", 10.0)))
        self.entry_protect_cooldown.pack(side=tk.LEFT, padx=(4, 0))

        prot_stat = ctk.CTkFrame(prot_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937")
        prot_stat.pack(fill=tk.X, pady=(2, 0))
        prot_stat_pad = ctk.CTkFrame(prot_stat, fg_color="transparent")
        prot_stat_pad.pack(fill=tk.X, padx=10, pady=7)

        self.lbl_protect_status = ctk.CTkLabel(prot_stat_pad, text="Protect: Standby", font=("Segoe UI", 10, "bold"), text_color="#9CA3AF")
        self.lbl_protect_status.pack(side=tk.LEFT)

        self.lbl_protect_count = ctk.CTkLabel(prot_stat_pad, text="Total Skill Keluar: 0", font=("Consolas", 10), text_color="#D1D5DB")
        self.lbl_protect_count.pack(side=tk.RIGHT)

        # 4. TP Section Card
        tp_box = tp_cfg.get("box", {"x": 4, "y": 69, "w": 214, "h": 14})
        _, tp_inner, _ = self._make_obsidian_card(
            container, "💙 PENGATURAN AUTO POT TP", title_color="#60A5FA", bottom_pad=8
        )

        tp_top = ctk.CTkFrame(tp_inner, fg_color="transparent")
        tp_top.pack(fill=tk.X, pady=(0, 6))

        self.lbl_tp_coords = ctk.CTkLabel(
            tp_top,
            text=f"TP box: X={tp_box.get('x', 4)} Y={tp_box.get('y', 69)} W={tp_box.get('w', 214)} H={tp_box.get('h', 14)}",
            font=("Consolas", 10, "bold"),
            fg_color="#0E121A",
            text_color="#F3F4F6",
            corner_radius=6,
            height=26,
            padx=8
        )
        self.lbl_tp_coords.pack(side=tk.LEFT)

        tp_top_btns = ctk.CTkFrame(tp_inner, fg_color="transparent")
        tp_top_btns.pack(fill=tk.X, pady=(0, 8))

        self._make_obsidian_btn(
            tp_top_btns, "🎯 Kalibrasi Kotak TP", command=self.calibrate_tp_box, variant="primary", height=28, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(
            tp_top_btns, "🔍 Deteksi Otomatis", command=self.auto_detect_pot_bars, variant="secondary", height=28, font_size=10, bold=False
        ).pack(side=tk.LEFT)

        # TP Trigger controls
        tp_ctrl_sw = ctk.CTkFrame(tp_inner, fg_color="transparent")
        tp_ctrl_sw.pack(fill=tk.X, pady=(0, 4))

        self.var_tp_enabled = tk.BooleanVar(value=tp_cfg.get("enabled", True))
        self.sw_tp = self._make_obsidian_switch(
            tp_ctrl_sw, variable=self.var_tp_enabled, text="Aktifkan TP Auto Pot", command=self._save_pot_settings
        )
        self.sw_tp.pack(side=tk.LEFT)

        tp_ctrl = ctk.CTkFrame(tp_inner, fg_color="transparent")
        tp_ctrl.pack(fill=tk.X, pady=(0, 6))

        ctk.CTkLabel(tp_ctrl, text="Threshold (%):", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
        self.entry_tp_threshold = self._make_obsidian_entry(tp_ctrl, width=54, font_color="#60A5FA")
        self.entry_tp_threshold.insert(0, str(tp_cfg.get("threshold_pct", 50)))
        self.entry_tp_threshold.pack(side=tk.LEFT, padx=(4, 14))

        ctk.CTkLabel(tp_ctrl, text="Hotkey:", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
        self.combo_tp_key = self._make_obsidian_combo(tp_ctrl, valid_keys, width=72)
        current_tp_k = str(tp_cfg.get("key", "f10")).lower()
        self.combo_tp_key.set(current_tp_k if current_tp_k in valid_keys else "f10")
        self.combo_tp_key.pack(side=tk.LEFT, padx=(4, 0))

        # TP Status box matching Dashboard HUD
        tp_stat = ctk.CTkFrame(tp_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937")
        tp_stat.pack(fill=tk.X, pady=(2, 0))
        tp_stat_pad = ctk.CTkFrame(tp_stat, fg_color="transparent")
        tp_stat_pad.pack(fill=tk.X, padx=10, pady=8)

        tp_stat_header = ctk.CTkFrame(tp_stat_pad, fg_color="transparent")
        tp_stat_header.pack(fill=tk.X, pady=(0, 6))
        self.lbl_tp_status = ctk.CTkLabel(tp_stat_header, text="💙 TP/Prana: Standby", font=("Segoe UI", 10, "bold"), text_color="#9CA3AF")
        self.lbl_tp_status.pack(side=tk.LEFT)
        self.lbl_tp_count = ctk.CTkLabel(tp_stat_header, text="Total Pot Diminum: 0", font=("Consolas", 10), text_color="#D1D5DB")
        self.lbl_tp_count.pack(side=tk.RIGHT)

        self.bar_tp = ctk.CTkProgressBar(tp_stat_pad, height=10, corner_radius=5, fg_color="#1F2937", progress_color="#3B82F6")
        self.bar_tp.pack(fill=tk.X)
        self.bar_tp.set(0.0)

        # 4b. Anti Naik Level (EXP Guard - Bar Tengah Bawah)
        exp_cfg = self.config.get("exp_guard", {}) or {}
        _, exp_inner, _ = self._make_obsidian_card(
            container, "🛡️ ANTI NAIK LEVEL (EXP GUARD - BAR BAWAH)", title_color="#10B981", bottom_pad=8
        )

        self.var_exp_guard_enabled = tk.BooleanVar(value=bool(exp_cfg.get("enabled", False)))
        exp_sw_row = ctk.CTkFrame(exp_inner, fg_color="transparent")
        exp_sw_row.pack(fill=tk.X, pady=(0, 6))
        self.sw_exp_guard = self._make_obsidian_switch(
            exp_sw_row,
            variable=self.var_exp_guard_enabled,
            text="🛡️ Aktifkan Anti Naik Level (Pantau EXP agar tidak menyentuh 100%)",
            command=self._save_pot_settings,
            text_color="#10B981"
        )
        self.sw_exp_guard.pack(side=tk.LEFT)

        exp_ctrl = ctk.CTkFrame(exp_inner, fg_color="transparent")
        exp_ctrl.pack(fill=tk.X, pady=(0, 6))

        ctk.CTkLabel(exp_ctrl, text="Batas EXP (%):", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
        self.entry_exp_max_pct = self._make_obsidian_entry(exp_ctrl, width=54, font_color="#34D399")
        self.entry_exp_max_pct.insert(0, str(exp_cfg.get("max_exp_pct", 90.0)))
        self.entry_exp_max_pct.pack(side=tk.LEFT, padx=(4, 10))

        ctk.CTkLabel(exp_ctrl, text="Aksi:", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
        exp_actions = ["Stop Makro & Tutup Game", "Stop Makro Saja"]
        self.combo_exp_action = self._make_obsidian_combo(exp_ctrl, exp_actions, width=172)
        cur_exp_act = "Stop Makro & Tutup Game" if exp_cfg.get("action", "stop_and_close") == "stop_and_close" else "Stop Makro Saja"
        self.combo_exp_action.set(cur_exp_act)
        self.combo_exp_action.pack(side=tk.LEFT, padx=(4, 8))

        self._make_obsidian_btn(
            exp_ctrl, "🔍 Tes EXP", command=lambda: self.test_exp_reading(show_dialog=True),
            variant="warning", height=28, font_size=10
        ).pack(side=tk.LEFT)

        exp_stat = ctk.CTkFrame(exp_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937")
        exp_stat.pack(fill=tk.X, pady=(2, 0))
        exp_stat_pad = ctk.CTkFrame(exp_stat, fg_color="transparent")
        exp_stat_pad.pack(fill=tk.X, padx=10, pady=8)

        exp_stat_header = ctk.CTkFrame(exp_stat_pad, fg_color="transparent")
        exp_stat_header.pack(fill=tk.X, pady=(0, 6))
        self.lbl_exp_status = ctk.CTkLabel(exp_stat_header, text="📊 EXP: Standby", font=("Segoe UI", 10, "bold"), text_color="#9CA3AF")
        self.lbl_exp_status.pack(side=tk.LEFT)
        self.lbl_exp_guard_mode = ctk.CTkLabel(
            exp_stat_header,
            text=f"Batas: {float(exp_cfg.get('max_exp_pct', 90.0)):.1f}% ({'Aktif' if exp_cfg.get('enabled', False) else 'Nonaktif'})",
            font=("Consolas", 10),
            text_color="#D1D5DB"
        )
        self.lbl_exp_guard_mode.pack(side=tk.RIGHT)

        self.bar_exp = ctk.CTkProgressBar(exp_stat_pad, height=10, corner_radius=5, fg_color="#1F2937", progress_color="#10B981")
        self.bar_exp.pack(fill=tk.X)
        self.bar_exp.set(0.0)

        # 5. Manual Coordinate Fine-Tuning Card
        _, manual_inner, _ = self._make_obsidian_card(
            container, "🛠️ PENYESUAIAN MANUAL KOORDINAT BAR (FINE-TUNING)", title_color="#9CA3AF", bottom_pad=4
        )

        ctk.CTkLabel(
            manual_inner,
            text="Masukkan angka X, Y, W, H langsung untuk mengatur pergeseran per-pixel:",
            font=("Segoe UI", 10),
            text_color="#9CA3AF",
            anchor=tk.W
        ).pack(fill=tk.X, pady=(0, 6))

        # HP manual entries
        hp_m_row = ctk.CTkFrame(manual_inner, fg_color="transparent")
        hp_m_row.pack(fill=tk.X, pady=2)
        ctk.CTkLabel(hp_m_row, text="HP Box:", font=("Segoe UI", 10, "bold"), text_color="#EF4444", width=56, anchor=tk.W).pack(side=tk.LEFT)
        self.e_hp_x = self._make_coord_entry(hp_m_row, "X:", hp_box.get("x", 4))
        self.e_hp_y = self._make_coord_entry(hp_m_row, "Y:", hp_box.get("y", 54))
        self.e_hp_w = self._make_coord_entry(hp_m_row, "W:", hp_box.get("w", 214))
        self.e_hp_h = self._make_coord_entry(hp_m_row, "H:", hp_box.get("h", 14))

        # TP manual entries
        tp_m_row = ctk.CTkFrame(manual_inner, fg_color="transparent")
        tp_m_row.pack(fill=tk.X, pady=2)
        ctk.CTkLabel(tp_m_row, text="TP Box:", font=("Segoe UI", 10, "bold"), text_color="#60A5FA", width=56, anchor=tk.W).pack(side=tk.LEFT)
        self.e_tp_x = self._make_coord_entry(tp_m_row, "X:", tp_box.get("x", 4))
        self.e_tp_y = self._make_coord_entry(tp_m_row, "Y:", tp_box.get("y", 69))
        self.e_tp_w = self._make_coord_entry(tp_m_row, "W:", tp_box.get("w", 214))
        self.e_tp_h = self._make_coord_entry(tp_m_row, "H:", tp_box.get("h", 14))

        self._make_obsidian_btn(
            manual_inner, "📐 Terapkan Koordinat Manual", command=self._save_manual_coords, variant="secondary", height=30, font_size=10, bold=False
        ).pack(anchor=tk.W, pady=(8, 0))

        self._start_pot_status_loop()

    def _start_pot_status_loop(self):
        if getattr(self, "_pot_poll_started", False):
            return
        self._pot_poll_started = True
        self.after(300, self._update_pot_status)

    def _save_pot_settings(self, silent: bool = False):
        try:
            cooldown = max(0.2, float(self.entry_pot_cooldown.get().strip()))
            interval = max(0.05, float(self.entry_pot_interval.get().strip()))
            hp_thresh = max(1.0, min(99.0, float(self.entry_hp_threshold.get().strip())))
            tp_thresh = max(1.0, min(99.0, float(self.entry_tp_threshold.get().strip())))
            prot_thresh = max(1.0, min(99.0, float(self.entry_protect_threshold.get().strip())))
            prot_cooldown = max(0.5, float(self.entry_protect_cooldown.get().strip()))

            hp_k = self.combo_hp_key.get().strip().lower() or "f9"
            tp_k = self.combo_tp_key.get().strip().lower() or "f10"
            prot_k = self.combo_protect_key.get().strip().lower() or "1"

            if "auto_pot" not in self.config.data:
                self.config.data["auto_pot"] = dict(DEFAULT_POT_CONFIG)

            self.config.data["auto_pot"]["enabled"] = self.var_pot_enabled.get()
            self.config.data["auto_pot"]["sync_with_auto_hunt"] = self.var_pot_sync_hunt.get()
            self.config.data["auto_pot"]["check_interval_sec"] = interval

            if "hp" not in self.config.data["auto_pot"]:
                self.config.data["auto_pot"]["hp"] = dict(DEFAULT_POT_CONFIG["hp"])
            self.config.data["auto_pot"]["hp"]["enabled"] = self.var_hp_enabled.get()
            self.config.data["auto_pot"]["hp"]["threshold_pct"] = hp_thresh
            self.config.data["auto_pot"]["hp"]["key"] = hp_k
            self.config.data["auto_pot"]["hp"]["cooldown_sec"] = cooldown

            if "protect" not in self.config.data["auto_pot"]:
                self.config.data["auto_pot"]["protect"] = dict(DEFAULT_POT_CONFIG.get("protect", {}))
            self.config.data["auto_pot"]["protect"]["enabled"] = self.var_protect_enabled.get()
            self.config.data["auto_pot"]["protect"]["threshold_pct"] = prot_thresh
            self.config.data["auto_pot"]["protect"]["key"] = prot_k
            self.config.data["auto_pot"]["protect"]["cooldown_sec"] = prot_cooldown

            if "tp" not in self.config.data["auto_pot"]:
                self.config.data["auto_pot"]["tp"] = dict(DEFAULT_POT_CONFIG["tp"])
            self.config.data["auto_pot"]["tp"]["enabled"] = self.var_tp_enabled.get()
            self.config.data["auto_pot"]["tp"]["threshold_pct"] = tp_thresh
            self.config.data["auto_pot"]["tp"]["key"] = tp_k
            self.config.data["auto_pot"]["tp"]["cooldown_sec"] = cooldown

            if hasattr(self, "var_exp_guard_enabled"):
                exp_max = 90.0
                if hasattr(self, "entry_exp_max_pct"):
                    exp_max = max(1.0, min(99.9, float(self.entry_exp_max_pct.get().strip())))
                exp_act_label = self.combo_exp_action.get().strip() if hasattr(self, "combo_exp_action") else "Stop Makro & Tutup Game"
                exp_action = "stop_and_close" if "Tutup" in exp_act_label else "stop_only"
                exp_enabled = bool(self.var_exp_guard_enabled.get())
                exp_cfg = self.config.data.setdefault("exp_guard", {})
                exp_cfg["enabled"] = exp_enabled
                exp_cfg["max_exp_pct"] = exp_max
                exp_cfg["action"] = exp_action
                if hasattr(self, "lbl_exp_guard_mode"):
                    self.lbl_exp_guard_mode.configure(
                        text=f"Batas: {exp_max:.1f}% ({'Aktif' if exp_enabled else 'Nonaktif'})"
                    )
                self._update_exp_labels(getattr(self.bot.pots, "current_exp_pct", None), getattr(self.bot.pots, "current_exp_source", ""))

            self.config.save()
            if not silent:
                self.append_log("Pengaturan Auto Pot berhasil disimpan.")
                self.show_toast("✓ Pengaturan Auto Pot berhasil disimpan!", level="success")
        except Exception as e:
            if not silent:
                self.show_toast(f"Gagal menyimpan Auto Pot: {e}", level="error")

    def _toggle_pot_standalone(self):
        if self.bot.pots.is_running:
            self.bot.pots.stop()
            self.append_log("🧪 [Auto Pot] Mode Standalone dihentikan.")
        else:
            self._save_pot_settings(silent=True)
            self.is_exp_limit_stopped = False
            self.bot.reset_exp_guard()
            self.bot.pots.reset_counts()
            self.bot.pots.start()
            self.append_log("🧪 [Auto Pot] Mode Standalone dimulai.")

    def test_exp_reading(self, show_dialog: bool = True):
        try:
            self.wm.activate_window()
            time.sleep(0.2)
            client_img = self.screen.capture_client()
            exp_cfg = self.config.get("exp_guard", {}) or {}
            exp_pct, source = self.bot.pots.read_exp_percentage(
                client_img=client_img,
                ocr_engine=self.ocr,
                use_ocr=bool(exp_cfg.get("use_ocr_fallback", True))
            )
            self._update_exp_labels(exp_pct, source)

            if exp_pct is not None:
                self.append_log(f"🛡️ [EXP Guard Reading] EXP: {exp_pct:.2f}% [{source}]")
                if show_dialog:
                    max_exp = float(exp_cfg.get("max_exp_pct", 90.0))
                    messagebox.showinfo(
                        "Hasil Pembacaan EXP",
                        f"EXP Karakter Saat Ini : {exp_pct:.2f}%\n"
                        f"Sumber Deteksi         : {source}\n"
                        f"Batas Stop/Close       : {max_exp:.1f}%\n\n"
                        f"Bar EXP otomatis dideteksi dari bagian bawah jendela game."
                    )
            else:
                self.append_log("🛡️ [EXP Guard Reading] Bar EXP di bagian bawah window game tidak terdeteksi.")
                if show_dialog:
                    messagebox.showwarning(
                        "EXP Tidak Terbaca",
                        "Bar EXP di bagian tengah bawah window game tidak terdeteksi.\n"
                        "Pastikan game Tantra terbuka, tidak diminimize, dan area bawah jendela game terlihat jelas."
                    )
        except Exception as e:
            self.append_log(f"🛡️ [EXP Guard Reading Error]: {e}")
            if show_dialog:
                messagebox.showerror("Error", f"Gagal membaca EXP: {e}")

    def test_pot_reading(self, show_dialog: bool = True):
        try:
            self.wm.activate_window()
            time.sleep(0.2)
            client_img = self.screen.capture_client()
            hp_pct, tp_pct = self.bot.pots.get_current_readings(client_img)

            hp_str = f"{hp_pct:.1f}%" if hp_pct is not None else "Gagal dibaca"
            tp_str = f"{tp_pct:.1f}%" if tp_pct is not None else "Gagal dibaca"

            self.append_log(f"🧪 [Auto Pot Reading] HP: {hp_str} | TP: {tp_str}")
            self._update_pot_labels_with_values(hp_pct, tp_pct)

            if show_dialog:
                messagebox.showinfo(
                    "Hasil Pembacaan HP & TP",
                    f"Pembacaan Bar Karakter Saat Ini:\n\n"
                    f"❤️ HP Karakter : {hp_str}\n"
                    f"💙 TP Karakter : {tp_str}\n\n"
                    f"Pastikan jendela game terlihat jelas dan kotak HP/TP sudah dikalibrasi dengan benar."
                )
        except Exception as e:
            self.append_log(f"🧪 [Auto Pot Reading Error]: {e}")
            if show_dialog:
                messagebox.showerror("Error", f"Gagal membaca layar game: {e}")

    def calibrate_hp_box(self):
        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()

        def on_saved(rect):
            x1, y1, x2, y2 = rect
            w = max(1, x2 - x1)
            h = max(1, y2 - y1)
            if "auto_pot" not in self.config.data:
                self.config.data["auto_pot"] = dict(DEFAULT_POT_CONFIG)
            if "hp" not in self.config.data["auto_pot"]:
                self.config.data["auto_pot"]["hp"] = dict(DEFAULT_POT_CONFIG["hp"])
            self.config.data["auto_pot"]["hp"]["box"] = {"x": x1, "y": y1, "w": w, "h": h}
            self.config.save()
            self._sync_pot_ui_from_config()
            self.append_log(f"🧪 [Auto Pot] Kotak HP berhasil dikalibrasi: X={x1}, Y={y1}, W={w}, H={h}.")
            self.show_toast("✓ Area HP Bar berhasil disimpan!", level="success")

        AreaSelectorWindow(self, "Pilih Kotak HP Bar (Drag dari Kiri-Atas ke Kanan-Bawah)", 1, 1, client_img, on_saved)

    def calibrate_tp_box(self):
        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()

        def on_saved(rect):
            x1, y1, x2, y2 = rect
            w = max(1, x2 - x1)
            h = max(1, y2 - y1)
            if "auto_pot" not in self.config.data:
                self.config.data["auto_pot"] = dict(DEFAULT_POT_CONFIG)
            if "tp" not in self.config.data["auto_pot"]:
                self.config.data["auto_pot"]["tp"] = dict(DEFAULT_POT_CONFIG["tp"])
            self.config.data["auto_pot"]["tp"]["box"] = {"x": x1, "y": y1, "w": w, "h": h}
            self.config.save()
            self._sync_pot_ui_from_config()
            self.append_log(f"🧪 [Auto Pot] Kotak TP berhasil dikalibrasi: X={x1}, Y={y1}, W={w}, H={h}.")
            self.show_toast("✓ Area TP Bar berhasil disimpan!", level="success")

        AreaSelectorWindow(self, "Pilih Kotak TP Bar (Drag dari Kiri-Atas ke Kanan-Bawah)", 1, 1, client_img, on_saved)

    def auto_detect_pot_bars(self):
        self.wm.activate_window()
        time.sleep(0.3)
        client_img = self.screen.capture_client()
        hp_box, tp_box = PotController.auto_detect_hud_bars(client_img)
        if not hp_box and not tp_box:
            messagebox.showwarning("Auto Detect Gagal", "Tidak dapat mendeteksi bar HP/TP secara otomatis.\nPastikan game berada di layar dan tidak tertutup window lain, atau gunakan tombol Calibrate manual.")
            return

        msg = "Hasil Deteksi Otomatis Bar Karakter:\n\n"
        if "auto_pot" not in self.config.data:
            self.config.data["auto_pot"] = dict(DEFAULT_POT_CONFIG)

        if hp_box:
            if "hp" not in self.config.data["auto_pot"]:
                self.config.data["auto_pot"]["hp"] = dict(DEFAULT_POT_CONFIG["hp"])
            self.config.data["auto_pot"]["hp"]["box"] = hp_box
            msg += f"❤️ HP Box: X={hp_box['x']}, Y={hp_box['y']}, W={hp_box['w']}, H={hp_box['h']}\n"

        if tp_box:
            if "tp" not in self.config.data["auto_pot"]:
                self.config.data["auto_pot"]["tp"] = dict(DEFAULT_POT_CONFIG["tp"])
            self.config.data["auto_pot"]["tp"]["box"] = tp_box
            msg += f"💙 TP Box: X={tp_box['x']}, Y={tp_box['y']}, W={tp_box['w']}, H={tp_box['h']}\n"

        self.config.save()
        self._sync_pot_ui_from_config()
        self.append_log("🧪 [Auto Pot] Deteksi otomatis berhasil memperbarui koordinat HP/TP.")
        self.show_toast("✓ Auto-detect koordinat HP & TP berhasil!", level="success")

    def _save_manual_coords(self):
        try:
            hx = int(self.e_hp_x.get().strip())
            hy = int(self.e_hp_y.get().strip())
            hw = max(1, int(self.e_hp_w.get().strip()))
            hh = max(1, int(self.e_hp_h.get().strip()))

            tx = int(self.e_tp_x.get().strip())
            ty = int(self.e_tp_y.get().strip())
            tw = max(1, int(self.e_tp_w.get().strip()))
            th = max(1, int(self.e_tp_h.get().strip()))

            if "auto_pot" not in self.config.data:
                self.config.data["auto_pot"] = dict(DEFAULT_POT_CONFIG)
            if "hp" not in self.config.data["auto_pot"]:
                self.config.data["auto_pot"]["hp"] = dict(DEFAULT_POT_CONFIG["hp"])
            if "tp" not in self.config.data["auto_pot"]:
                self.config.data["auto_pot"]["tp"] = dict(DEFAULT_POT_CONFIG["tp"])

            self.config.data["auto_pot"]["hp"]["box"] = {"x": hx, "y": hy, "w": hw, "h": hh}
            self.config.data["auto_pot"]["tp"]["box"] = {"x": tx, "y": ty, "w": tw, "h": th}
            self.config.save()
            self._sync_pot_ui_from_config()
            self.append_log(f"🧪 [Auto Pot] Koordinat manual diterapkan: HP=({hx},{hy},{hw},{hh}), TP=({tx},{ty},{tw},{th}).")
            self.show_toast("✓ Koordinat manual HP & TP disimpan!", level="success")
        except Exception as e:
            messagebox.showerror("Error", f"Gagal menerapkan koordinat manual: {e}")

    def _sync_pot_ui_from_config(self):
        if not hasattr(self, "lbl_hp_coords"):
            return
        pot_cfg = self.config.get("auto_pot", DEFAULT_POT_CONFIG)
        hp_box = pot_cfg.get("hp", {}).get("box", {"x": 4, "y": 54, "w": 214, "h": 14})
        tp_box = pot_cfg.get("tp", {}).get("box", {"x": 4, "y": 69, "w": 214, "h": 14})

        self.lbl_hp_coords.configure(text=f"HP box: X={hp_box.get('x', 4)} Y={hp_box.get('y', 54)} W={hp_box.get('w', 214)} H={hp_box.get('h', 14)}")
        self.lbl_tp_coords.configure(text=f"TP box: X={tp_box.get('x', 4)} Y={tp_box.get('y', 69)} W={tp_box.get('w', 214)} H={tp_box.get('h', 14)}")

        for entry, val in [(self.e_hp_x, hp_box.get("x", 4)), (self.e_hp_y, hp_box.get("y", 54)),
                           (self.e_hp_w, hp_box.get("w", 214)), (self.e_hp_h, hp_box.get("h", 14)),
                           (self.e_tp_x, tp_box.get("x", 4)), (self.e_tp_y, tp_box.get("y", 69)),
                           (self.e_tp_w, tp_box.get("w", 214)), (self.e_tp_h, tp_box.get("h", 14))]:
            entry.delete(0, tk.END)
            entry.insert(0, str(val))

    def _update_pot_labels_with_values(self, hp_pct: Optional[float], tp_pct: Optional[float]):
        pot_cfg = self.config.get("auto_pot", DEFAULT_POT_CONFIG)
        try:
            if hasattr(self, "entry_hp_threshold"):
                hp_thresh = float(self.entry_hp_threshold.get().strip() or "50")
            else:
                hp_thresh = float(pot_cfg.get("hp", {}).get("threshold_pct", 50))
        except ValueError:
            hp_thresh = 50.0

        try:
            if hasattr(self, "entry_tp_threshold"):
                tp_thresh = float(self.entry_tp_threshold.get().strip() or "50")
            else:
                tp_thresh = float(pot_cfg.get("tp", {}).get("threshold_pct", 50))
        except ValueError:
            tp_thresh = 50.0

        try:
            if hasattr(self, "entry_protect_threshold"):
                prot_thresh = float(self.entry_protect_threshold.get().strip() or "30")
            else:
                prot_thresh = float(pot_cfg.get("protect", {}).get("threshold_pct", 30))
        except ValueError:
            prot_thresh = 30.0

        if hasattr(self, "var_protect_enabled"):
            prot_en = bool(self.var_protect_enabled.get())
        else:
            prot_en = bool(pot_cfg.get("protect", {}).get("enabled", False))
        is_dead = bool(getattr(self, "is_character_dead", False))
        any_running = bool(getattr(self.bot, "is_running", False) or getattr(self.bot.pots, "is_running", False))
        hp_key = None if hp_pct is None else round(hp_pct, 1)
        tp_key = None if tp_pct is None else round(tp_pct, 1)
        sig = (hp_key, tp_key, hp_thresh, tp_thresh, prot_thresh, prot_en, is_dead, any_running)
        if getattr(self, "_last_pot_ui_sig", None) == sig:
            return
        self._last_pot_ui_sig = sig

        if hp_pct is not None:
            if hp_pct <= prot_thresh and prot_en:
                prot_color = "#EF4444"
                prot_tag = "[KRITIS - TRIGGER PROTECT/HEAL]"
            else:
                prot_color = "#10B981" if hp_pct > prot_thresh else "#F59E0B"
                prot_tag = "[Standby]"
            if hasattr(self, "lbl_protect_status"):
                self.lbl_protect_status.configure(text=f"🛡️ Protect/Heal Status: {prot_tag}", text_color=prot_color)

            if hp_pct <= hp_thresh:
                color = "#EF4444"
                tag = "[MINUM POT]"
            elif hp_pct <= 75.0:
                color = "#F59E0B"
                tag = "[Waspada]"
            else:
                color = "#10B981"
                tag = "[Aman]"
            if hasattr(self, "lbl_hp_status"):
                self.lbl_hp_status.configure(text=f"❤️ HP Saat Ini: {hp_pct:.1f}% {tag}", text_color=color)
            if hasattr(self, "bar_hp"):
                self.bar_hp.configure(progress_color=color)
                self.bar_hp.set(max(0.0, min(1.0, hp_pct / 100.0)))
            if hasattr(self, "dash_bar_hp"):
                self.dash_bar_hp.configure(progress_color=color)
                self.dash_bar_hp.set(max(0.0, min(1.0, hp_pct / 100.0)))
            if hasattr(self, "lbl_dash_hp_pct"):
                self.lbl_dash_hp_pct.configure(text=f"{hp_pct:.1f}%  {tag}", text_color=color)
        else:
            if hasattr(self, "lbl_hp_status"):
                self.lbl_hp_status.configure(text="❤️ HP: Tidak terbaca", text_color="#9CA3AF")
            if hasattr(self, "bar_hp"):
                self.bar_hp.configure(progress_color="#374151")
                self.bar_hp.set(0.0)
            if hasattr(self, "dash_bar_hp"):
                self.dash_bar_hp.configure(progress_color="#374151")
                self.dash_bar_hp.set(0.0)
            if hasattr(self, "lbl_dash_hp_pct"):
                self.lbl_dash_hp_pct.configure(text="Standby / N/A", text_color="#9CA3AF")
            if hasattr(self, "lbl_protect_status"):
                self.lbl_protect_status.configure(text="🛡️ Protect/Heal: Standby", text_color="#9CA3AF")

        if tp_pct is not None:
            if tp_pct <= tp_thresh:
                bar_color = "#EF4444"
                txt_color = "#EF4444"
                tag = "[MINUM POT]"
            elif tp_pct <= 75.0:
                bar_color = "#F59E0B"
                txt_color = "#F59E0B"
                tag = "[Waspada]"
            else:
                bar_color = "#3B82F6"
                txt_color = "#60A5FA"
                tag = "[Aman]"
            if hasattr(self, "lbl_tp_status"):
                self.lbl_tp_status.configure(text=f"💙 TP Saat Ini: {tp_pct:.1f}% {tag}", text_color=txt_color)
            if hasattr(self, "bar_tp"):
                self.bar_tp.configure(progress_color=bar_color)
                self.bar_tp.set(max(0.0, min(1.0, tp_pct / 100.0)))
            if hasattr(self, "dash_bar_tp"):
                self.dash_bar_tp.configure(progress_color=bar_color)
                self.dash_bar_tp.set(max(0.0, min(1.0, tp_pct / 100.0)))
            if hasattr(self, "lbl_dash_tp_pct"):
                self.lbl_dash_tp_pct.configure(text=f"{tp_pct:.1f}%  {tag}", text_color=txt_color)
        else:
            if hasattr(self, "lbl_tp_status"):
                self.lbl_tp_status.configure(text="💙 TP: Tidak terbaca", text_color="#9CA3AF")
            if hasattr(self, "bar_tp"):
                self.bar_tp.configure(progress_color="#374151")
                self.bar_tp.set(0.0)
            if hasattr(self, "dash_bar_tp"):
                self.dash_bar_tp.configure(progress_color="#374151")
                self.dash_bar_tp.set(0.0)
            if hasattr(self, "lbl_dash_tp_pct"):
                self.lbl_dash_tp_pct.configure(text="Standby / N/A", text_color="#9CA3AF")

        if hasattr(self, "lbl_dash_vitals_status"):
            if getattr(self, "is_character_dead", False):
                self.lbl_dash_vitals_status.configure(text="MATI", text_color="#FFFFFF", fg_color="#7F1D1D")
            elif getattr(self, "is_exp_limit_stopped", False):
                self.lbl_dash_vitals_status.configure(text="EXP LIMIT", text_color="#FFFFFF", fg_color="#92400E")
            elif hp_pct is not None and hp_pct <= hp_thresh:
                self.lbl_dash_vitals_status.configure(text="MINUM POT", text_color="#FCA5A5", fg_color="#7F1D1D")
            elif getattr(self.bot, "is_running", False) or getattr(self.bot.pots, "is_running", False):
                self.lbl_dash_vitals_status.configure(text="● RUNNING", text_color="#10B981", fg_color="#0D2F26")
            else:
                self.lbl_dash_vitals_status.configure(text="STANDBY", text_color="#9CA3AF", fg_color="#1A2230")

    def _update_exp_labels(self, exp_pct: Optional[float], source: str = ""):
        exp_cfg = self.config.get("exp_guard", {}) or {}
        is_guard_mode = getattr(self, "current_running_task_name", "") == "exp_guard_only"
        exp_enabled = bool(exp_cfg.get("enabled", False)) or is_guard_mode
        max_exp = float(exp_cfg.get("max_exp_pct", 90.0))
        guard_tag = f"[Guard: {max_exp:.0f}%]" if exp_enabled else "[Guard: Off]"

        if exp_pct is not None:
            if exp_enabled and exp_pct >= max_exp:
                bar_col = "#EF4444"
                txt_col = "#EF4444"
                status_tag = "[BATAS!]"
            elif exp_enabled and exp_pct >= max(0.0, max_exp - 5.0):
                bar_col = "#F59E0B"
                txt_col = "#F59E0B"
                status_tag = "[Mendekati Batas]"
            else:
                bar_col = "#10B981"
                txt_col = "#34D399"
                status_tag = "[Aman]"

            src_str = f" ({source})" if source else ""
            if hasattr(self, "lbl_exp_status"):
                self.lbl_exp_status.configure(text=f"📊 EXP Saat Ini: {exp_pct:.2f}%{src_str} {status_tag}", text_color=txt_col)
            if hasattr(self, "bar_exp"):
                self.bar_exp.configure(progress_color=bar_col)
                self.bar_exp.set(max(0.0, min(1.0, exp_pct / 100.0)))
            if hasattr(self, "dash_bar_exp"):
                self.dash_bar_exp.configure(progress_color=bar_col)
                self.dash_bar_exp.set(max(0.0, min(1.0, exp_pct / 100.0)))
            if hasattr(self, "lbl_dash_exp_pct"):
                self.lbl_dash_exp_pct.configure(text=f"{exp_pct:.2f}%  {guard_tag}", text_color=txt_col)
        else:
            if hasattr(self, "lbl_exp_status"):
                self.lbl_exp_status.configure(text="📊 EXP: Standby", text_color="#9CA3AF")
            if hasattr(self, "bar_exp"):
                self.bar_exp.configure(progress_color="#374151")
                self.bar_exp.set(0.0)
            if hasattr(self, "dash_bar_exp"):
                self.dash_bar_exp.configure(progress_color="#374151")
                self.dash_bar_exp.set(0.0)
            if hasattr(self, "lbl_dash_exp_pct"):
                self.lbl_dash_exp_pct.configure(text=f"Standby  {guard_tag}", text_color="#9CA3AF")

    def _update_combat_tools_dash_labels(self):
        """Updates Dashboard durability and empty inventory slot readouts."""
        dur_cfg = self.config.get("durability_guard", {}) or {}
        thresh = int(dur_cfg.get("threshold", 5) or 0)
        is_tools_mode = getattr(self, "current_running_task_name", "") == "repair_arrow_standalone"
        dur_enabled = bool(dur_cfg.get("enabled", False)) or is_tools_mode

        dur = getattr(self.bot, "last_durability_reading", None)
        rep_cnt = int(getattr(self.bot, "repair_count", 0) or 0)
        if dur is not None:
            cur_d, max_d = dur
            rep_sfx = f" • Rep:{rep_cnt}" if rep_cnt > 0 else ""
            if cur_d <= thresh:
                dur_txt = f"{cur_d}/{max_d} [Repair!]{rep_sfx}"
                dur_col = "#EF4444"
            elif cur_d <= thresh + 5:
                dur_txt = f"{cur_d}/{max_d} [Menipis]{rep_sfx}"
                dur_col = "#F59E0B"
            else:
                dur_txt = f"{cur_d}/{max_d} [Aman]{rep_sfx}"
                dur_col = "#34D399"
            if hasattr(self, "lbl_durability_status") and self.lbl_durability_status.winfo_exists():
                self._set_label_if_changed(
                    "tools_durability_status",
                    self.lbl_durability_status,
                    f"Status Durability: {cur_d}/{max_d} (Batas <= {thresh}{rep_sfx})",
                    dur_col
                )
        else:
            dur_txt = f"Standby (-- | <={thresh})" if dur_enabled else "Standby (Off)"
            dur_col = "#9CA3AF"

        if hasattr(self, "lbl_dash_durability") and self.lbl_dash_durability.winfo_exists():
            self._set_label_if_changed("dash_durability", self.lbl_dash_durability, dur_txt, dur_col)

        empty_n = getattr(self.bot, "last_inventory_empty", None)
        total_n = getattr(self.bot, "last_inventory_total", None)
        if total_n is None:
            inv_cfg = self.config.get("inventory", {}) or {}
            total_n = int(inv_cfg.get("cols", 6)) * int(inv_cfg.get("rows", 4))
        exp_cnt = int(getattr(self.bot, "arrow_expand_count", 0) or 0)
        exp_sfx = f" • Arr:{exp_cnt}" if exp_cnt > 0 else ""

        if empty_n is not None:
            slot_txt = f"{empty_n}/{total_n}{exp_sfx}"
            if empty_n < 3:
                slot_col = "#EF4444"
            elif empty_n < 10:
                slot_col = "#F59E0B"
            else:
                slot_col = "#34D399"
        else:
            slot_txt = f"--/{total_n}"
            slot_col = "#9CA3AF"

        if hasattr(self, "lbl_dash_empty_slots") and self.lbl_dash_empty_slots.winfo_exists():
            self._set_label_if_changed("dash_empty_slots", self.lbl_dash_empty_slots, slot_txt, slot_col)

    def _update_pot_status(self):
        is_running = False
        try:
            is_running = self.bot.pots.is_running
            hp_cnt = self.bot.pots.hp_pot_count
            tp_cnt = self.bot.pots.tp_pot_count
            prot_cnt = getattr(self.bot.pots, "protect_skill_count", 0)
            hp_pct = self.bot.pots.current_hp_pct
            tp_pct = self.bot.pots.current_tp_pct

            if hasattr(self, "btn_pot_toggle") and hasattr(self, "lbl_pot_running_status"):
                prev_run = getattr(self, "_last_pot_run_sig", None)
                if prev_run != is_running:
                    self._last_pot_run_sig = is_running
                    if is_running:
                        self.btn_pot_toggle.configure(text="⏹️ Hentikan Auto Pot", fg_color="#EF4444", hover_color="#DC2626", text_color="#FFFFFF")
                        self.lbl_pot_running_status.configure(text="● AUTO POT AKTIF", text_color="#10B981", fg_color="#0D2F26")
                    else:
                        self.btn_pot_toggle.configure(text="▶️ Mulai Auto Pot", fg_color="#3B82F6", hover_color="#2563EB", text_color="#FFFFFF")
                        self.lbl_pot_running_status.configure(text="○ NONAKTIF", text_color="#9CA3AF", fg_color="#0E121A")

            if hasattr(self, "lbl_hp_count") and hasattr(self, "lbl_tp_count"):
                cnt_sig = (hp_cnt, tp_cnt, prot_cnt)
                if getattr(self, "_last_pot_cnt_sig", None) != cnt_sig:
                    self._last_pot_cnt_sig = cnt_sig
                    self.lbl_hp_count.configure(text=f"Total Diminum: {hp_cnt}")
                    self.lbl_tp_count.configure(text=f"Total Diminum: {tp_cnt}")
                    if hasattr(self, "lbl_protect_count"):
                        self.lbl_protect_count.configure(text=f"Total Skill Keluar: {prot_cnt}")

            if is_running and hp_pct is not None and tp_pct is not None:
                self._update_pot_labels_with_values(hp_pct, tp_pct)

            exp_pct = getattr(self.bot.pots, "current_exp_pct", None)
            exp_src = getattr(self.bot.pots, "current_exp_source", "")
            exp_cfg_ui = self.config.get("exp_guard", {}) or {}
            is_guard_mode = getattr(self, "current_running_task_name", "") == "exp_guard_only"
            exp_sig = (
                round(exp_pct, 2) if exp_pct is not None else None,
                exp_src,
                bool(exp_cfg_ui.get("enabled", False)) or is_guard_mode,
                round(float(exp_cfg_ui.get("max_exp_pct", 90.0)), 1),
            )
            if getattr(self, "_last_exp_ui_sig", None) != exp_sig:
                self._last_exp_ui_sig = exp_sig
                self._update_exp_labels(exp_pct, exp_src)

            self._update_combat_tools_dash_labels()

            if hasattr(self, "lbl_dash_session_stats") and self.lbl_dash_session_stats.winfo_exists():
                bot_running = bool(getattr(self.bot, "is_running", False))
                s_start = float(getattr(self.bot, "session_start_time", 0.0) or 0.0)
                if bot_running and s_start > 0:
                    el = max(0, int(time.time() - s_start))
                    hh, rem = divmod(el, 3600)
                    mm, ss = divmod(rem, 60)
                    dur_str = f"{hh:02d}:{mm:02d}:{ss:02d}"
                    p_cnt = int(getattr(self.bot, "session_items_transferred", 0))
                    j_cnt = int(getattr(self.bot, "session_items_sold", 0))
                    stat_txt = f"Sesi: {dur_str}  •  Pindah: {p_cnt}  •  Jual: {j_cnt}  •  Pot: {hp_cnt}/{tp_cnt}"
                    stat_col = "#F59E0B" if getattr(self.bot, "is_paused", False) else "#93C5FD"
                else:
                    p_cnt = int(getattr(self.bot, "session_items_transferred", 0))
                    j_cnt = int(getattr(self.bot, "session_items_sold", 0))
                    stat_txt = f"Sesi terakhir  •  Pindah: {p_cnt}  •  Jual: {j_cnt}" if (p_cnt or j_cnt) else "Sesi: 00:00:00  •  Pindah: 0  •  Jual: 0"
                    stat_col = "#6B7280"
                self._set_label_if_changed("dash_session_stats", self.lbl_dash_session_stats, stat_txt, stat_col)
        except Exception:
            pass
        self.after(300 if is_running else 600, self._update_pot_status)

    # =========================================================================
    # TAB 9: Settings - Obsidian Dark
    # =========================================================================
    def _build_settings_tab(self):
        wrap_val = 360 if self.is_compact_mode else 660

        settings_tabs = ctk.CTkTabview(
            self.tab_settings,
            fg_color="#0B0E14",
            segmented_button_fg_color="#131822",
            segmented_button_selected_color="#1D4ED8",
            segmented_button_selected_hover_color="#2563EB",
            segmented_button_unselected_color="#131822",
            segmented_button_unselected_hover_color="#1F2937",
            text_color="#F3F4F6",
            corner_radius=8
        )
        settings_tabs.pack(fill=tk.BOTH, expand=True, padx=8, pady=6)

        t_general = settings_tabs.add("⚡ Kecepatan & Shortcut")
        t_params = settings_tabs.add("⚙️ Parameter Delay")
        t_profile = settings_tabs.add("💾 Profil & Keamanan")

        _, gen_container = self._make_scroll_page(t_general)
        _, param_container = self._make_scroll_page(t_params)
        _, prof_container = self._make_scroll_page(t_profile)

        # -------------------------------------------------------------
        # SUB-TAB 1: KECEPATAN, LOW-SPEC & GLOBAL SHORTCUTS
        # -------------------------------------------------------------
        _, speed_inner, _ = self._make_obsidian_card(
            gen_container, "⚡ KECEPATAN MOUSE & PEMINDAHAN ITEM", title_color="#60A5FA", bottom_pad=8
        )

        desc_sp_c = "Geser kiri untuk pelan (stabil), atau kanan hingga 10x lebih cepat:"
        desc_sp_n = "Geser ke kiri untuk pergerakan pelan (stabil), atau ke kanan untuk kecepatan maksimal (hingga 10x lebih cepat):"
        lbl_sp_desc = ctk.CTkLabel(
            speed_inner,
            text=desc_sp_c if self.is_compact_mode else desc_sp_n,
            text_color="#9CA3AF",
            font=("Segoe UI", 10),
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=wrap_val
        )
        lbl_sp_desc.pack(fill=tk.X, pady=(0, 6))
        self._responsive_labels.append((lbl_sp_desc, desc_sp_c, desc_sp_n))

        slider_frame = ctk.CTkFrame(speed_inner, fg_color="#131822")
        slider_frame.pack(fill=tk.X, pady=2)

        ctk.CTkLabel(slider_frame, text="🐢 Pelan", font=("Segoe UI", 10, "bold"), text_color="#9CA3AF").pack(side=tk.LEFT, padx=(0, 8))

        cur_sp = int(self.config.get("delays", "speed_level", 5))

        self.speed_scale = ctk.CTkSlider(
            slider_frame,
            from_=1,
            to=10,
            number_of_steps=9,
            fg_color="#1F2937",
            progress_color="#3B82F6",
            button_color="#60A5FA",
            button_hover_color="#93C5FD",
            height=18,
            command=self._on_speed_slider_change
        )
        self.speed_scale.set(cur_sp)
        self.speed_scale.pack(side=tk.LEFT, fill=tk.X, expand=True)

        ctk.CTkLabel(slider_frame, text="⚡ 10x", font=("Segoe UI", 10, "bold"), text_color="#10B981").pack(side=tk.LEFT, padx=(8, 0))

        self.speed_status_lbl = ctk.CTkLabel(
            speed_inner,
            text="",
            text_color="#10B981",
            font=("Segoe UI", 10, "bold"),
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=wrap_val
        )
        self.speed_status_lbl.pack(fill=tk.X, pady=(6, 0))
        self._update_speed_label(cur_sp)

        # Low-Spec Mode Switch (Issue #14)
        _, low_inner, _ = self._make_obsidian_card(
            gen_container, "🐢 MODE HEMAT DAYA (LOW-SPEC PC)", title_color="#F59E0B", bottom_pad=8
        )

        self.var_low_spec_mode = tk.BooleanVar(value=bool(self.config.get("auto_nav", "low_spec_mode", False)))
        low_row = ctk.CTkFrame(low_inner, fg_color="#131822")
        low_row.pack(fill=tk.X, pady=2)
        self.sw_low_spec = self._make_obsidian_switch(
            low_row, variable=self.var_low_spec_mode, text="", command=self._on_toggle_low_spec_mode
        )
        self.sw_low_spec.configure(width=44)
        self.sw_low_spec.pack(side=tk.LEFT, padx=(0, 8), anchor=tk.N)

        lbl_low_c = (
            "Aktifkan Mode PC Low-Spec (Core i3, RAM 4GB)\n"
            "Perpanjang jeda rotasi kamera agar tidak drop FPS saat cari Ashuri."
        )
        lbl_low_n = (
            "Aktifkan Mode PC Low-Spec (Core i3, RAM 4GB)\n"
            "• Memperpanjang jeda rotasi kamera dan render frame agar tidak blur / drop FPS.\n"
            "• Mengatasi masalah kamera berputar-putar tanpa henti saat mencari NPC Ashuri."
        )
        lbl_low = ctk.CTkLabel(
            low_row,
            text=lbl_low_c if self.is_compact_mode else lbl_low_n,
            text_color="#D1D5DB",
            font=("Segoe UI", 10),
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=310 if self.is_compact_mode else 620
        )
        lbl_low.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self._responsive_labels.append((lbl_low, lbl_low_c, lbl_low_n))

        # Hotkeys Configuration Box
        _, hk_inner, _ = self._make_obsidian_card(
            gen_container, "⌨️ PENGATURAN SHORTCUT / GLOBAL HOTKEYS", title_color="#60A5FA", bottom_pad=8
        )

        ctk.CTkLabel(
            hk_inner,
            text="Ganti tombol shortcut jika bentrok atau memakai Remote Desktop:",
            text_color="#9CA3AF",
            font=("Segoe UI", 10),
            anchor=tk.W
        ).pack(fill=tk.X, pady=(0, 4))

        hk_grid = ctk.CTkFrame(hk_inner, fg_color="#131822")
        hk_grid.pack(fill=tk.X)
        hk_grid.columnconfigure(0, weight=1)

        hk_fields = [
            ("Mulai Makro (Start):", "start", "f11"),
            ("Jeda / Lanjutkan (Pause):", "pause", "f6"),
            ("Hentikan Makro (Stop):", "stop", "f12"),
            ("Auto Tarik & Jual Loop:", "auto_loop", "f7"),
            ("Storage ➔ Tas:", "storage_to_inv", "f9"),
            ("Tas ➔ NPC Merchant:", "inv_to_merchant", "f10"),
            ("Tas ➔ Gudang (Simpan):", "inv_to_storage", "f8"),
        ]

        self.hk_entries = {}
        for idx, (label_text, hk_key, def_val) in enumerate(hk_fields):
            ctk.CTkLabel(
                hk_grid, text=label_text, text_color="#D1D5DB", font=("Segoe UI", 10), anchor=tk.W
            ).grid(row=idx, column=0, sticky=tk.W, pady=2, padx=(0, 10))
            cur_val = self.config.get("hotkeys", hk_key, def_val)
            e = self._make_obsidian_entry(hk_grid, width=108, font_color="#79C0FF")
            e.configure(height=24)
            e.insert(0, str(cur_val))
            e.grid(row=idx, column=1, sticky=tk.E, pady=2)
            self.hk_entries[hk_key] = e

        self._make_obsidian_btn(
            gen_container, "💾 Simpan Pengaturan", command=self.save_settings, variant="success", height=34, width=210
        ).pack(anchor=tk.W, pady=(2, 6))

        # -------------------------------------------------------------
        # SUB-TAB 2: PARAMETER DELAY & THRESHOLD
        # -------------------------------------------------------------
        _, adv_inner, _ = self._make_obsidian_card(
            param_container, "⚙️ PARAMETER DELAY, THRESHOLD & NAVIGASI", title_color="#9CA3AF", bottom_pad=8
        )

        grid = ctk.CTkFrame(adv_inner, fg_color="#131822")
        grid.pack(fill=tk.X, pady=2)
        grid.columnconfigure(0, weight=1)

        self.entries = {}
        fields = [
            ("Jeda Hover Tooltip NPC (detik):", "delays", "hover_delay_sec"),
            ("Timeout Pop-up Konfirmasi Jual (detik):", "delays", "popup_wait_timeout_sec"),
            ("Timeout Tunggu Item Terjual (detik):", "delays", "sell_wait_timeout_sec"),
            ("Jeda Pasca Jual NPC (detik):", "delays", "sell_post_delay_sec"),
            ("Sensitivitas Deteksi Kosong (StdDev):", "rules", "empty_slot_threshold"),
            ("Threshold Blacklist Jual (0.5 - 1.0):", "rules", "sell_whitelist_match_threshold"),
            ("Threshold Blacklist Simpan Gudang (0.5 - 1.0):", "rules", "storage_blacklist_match_threshold"),
            ("Threshold Blacklist Tarik Gudang (0.5 - 1.0):", "rules", "storage_withdraw_blacklist_match_threshold"),
            ("Threshold Popup Storage (0.5 - 1.0):", "storage_popup", "match_threshold"),
            ("Interval Cek Auto Hunt (detik):", "delays", "hunt_loop_interval_sec"),
            ("Waktu Jalan ke Merchant (detik 'W'):", "auto_nav", "walk_to_merchant_sec"),
            ("Waktu Jalan ke Gudang (detik 'S'):", "auto_nav", "walk_to_storage_sec"),
            ("Klik Offset NPC Y (bawah tag kuning):", "auto_nav", "npc_click_y_offset"),
            ("Klik Popup Storage X (Teks Kiri Atas):", "storage_popup", "click_x"),
            ("Klik Popup Storage Y (Teks Kiri Atas):", "storage_popup", "click_y"),
        ]

        for i, (label_text, sec, key) in enumerate(fields):
            ctk.CTkLabel(
                grid, text=label_text, text_color="#D1D5DB", font=("Segoe UI", 10), anchor=tk.W
            ).grid(row=i, column=0, sticky=tk.W, pady=2, padx=(0, 10))
            val = self.config.get(sec, key)
            if val is None and key in ("storage_blacklist_match_threshold", "storage_withdraw_blacklist_match_threshold"):
                val = self.config.get("rules", "sell_whitelist_match_threshold", 0.50)
            if val is None and key == "match_threshold":
                val = 0.70
            if val is None and key == "sell_wait_timeout_sec":
                val = 2.0
            if val is None and key == "sell_post_delay_sec":
                val = 0.35
            e = self._make_obsidian_entry(grid, width=96, font_color="#79C0FF")
            e.configure(height=24)
            e.insert(0, str(val))
            e.grid(row=i, column=1, sticky=tk.E, pady=2)
            self.entries[(sec, key)] = e

        self._make_obsidian_btn(
            param_container, "💾 Simpan Parameter", command=self.save_settings, variant="success", height=34, width=210
        ).pack(anchor=tk.W, pady=(2, 6))

        # -------------------------------------------------------------
        # SUB-TAB 3: PROFIL, KEAMANAN & INFO APLIKASI
        # -------------------------------------------------------------
        _, bak_inner, _ = self._make_obsidian_card(
            prof_container, "💾 BACKUP & PULIHKAN PROFIL", title_color="#10B981", bottom_pad=8
        )
        ctk.CTkLabel(
            bak_inner,
            text="Ekspor atau impor seluruh pengaturan & ikon kalibrasi (config.json + folder assets) dalam 1 file .zip:",
            text_color="#9CA3AF",
            font=("Segoe UI", 10),
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=wrap_val
        ).pack(fill=tk.X, pady=(0, 8))

        bak_row = ctk.CTkFrame(bak_inner, fg_color="#131822")
        bak_row.pack(fill=tk.X)
        self._make_obsidian_btn(
            bak_row, "📦 Ekspor Profil (.zip)", command=self._export_profile_zip, variant="primary", height=30, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 8))
        self._make_obsidian_btn(
            bak_row, "📥 Impor Profil (.zip)", command=self._import_profile_zip, variant="warning", height=30, font_size=10
        ).pack(side=tk.LEFT)

        _, sec_inner, _ = self._make_obsidian_card(
            prof_container, "🔐 KEAMANAN & GANTI PASSWORD AKSES", title_color="#F59E0B", bottom_pad=8
        )

        sec_grid = ctk.CTkFrame(sec_inner, fg_color="#131822")
        sec_grid.pack(anchor=tk.W)

        ctk.CTkLabel(sec_grid, text="Password Baru:", text_color="#D1D5DB", font=("Segoe UI", 10)).grid(row=0, column=0, sticky=tk.W, pady=4, padx=(0, 10))
        self.entry_new_pwd = self._make_obsidian_entry(sec_grid, width=180, show="●", font_color="#FFFFFF", mono=False)
        self.entry_new_pwd.grid(row=0, column=1, sticky=tk.W, pady=4)

        ctk.CTkLabel(sec_grid, text="Konfirmasi Password:", text_color="#D1D5DB", font=("Segoe UI", 10)).grid(row=1, column=0, sticky=tk.W, pady=4, padx=(0, 10))
        self.entry_confirm_pwd = self._make_obsidian_entry(sec_grid, width=180, show="●", font_color="#FFFFFF", mono=False)
        self.entry_confirm_pwd.grid(row=1, column=1, sticky=tk.W, pady=4)

        self._make_obsidian_btn(
            sec_inner, "🔑 Ubah Password", command=self._change_password, variant="secondary", height=30, width=165
        ).pack(anchor=tk.W, pady=(8, 0))

        _, info_inner, _ = self._make_obsidian_card(
            prof_container, f"ℹ️ INFORMASI APLIKASI ({APP_VERSION})", title_color="#60A5FA", bottom_pad=4
        )

        start_k = self.config.get("hotkeys", "start", "f11").upper()
        pause_k = self.config.get("hotkeys", "pause", "f6").upper()
        stop_k = self.config.get("hotkeys", "stop", "f12").upper()
        s2i_k = self.config.get("hotkeys", "storage_to_inv", "f9").upper()
        i2n_k = self.config.get("hotkeys", "inv_to_merchant", "f10").upper()
        i2s_k = self.config.get("hotkeys", "inv_to_storage", "f8").upper()

        info_text = (
            f"TantraFarmer Macro Versi: {APP_VERSION}\n"
            f"Daftar Global Shortcut Aktif:\n"
            f"  • [{start_k}] : Jalankan Macro (Mode di Dashboard)\n"
            f"  • [{pause_k}]  : Jeda / Lanjutkan Macro\n"
            f"  • [{stop_k}] : Hentikan / Stop Macro\n"
            f"  • [{s2i_k}]  : Tarik Storage -> Tas\n"
            f"  • [{i2n_k}] : Jual Tas -> NPC Merchant\n"
            f"  • [{i2s_k}]  : Simpan Tas -> Gudang"
        )
        self.lbl_info_shortcuts = ctk.CTkLabel(
            info_inner,
            text=info_text,
            text_color="#D1D5DB",
            font=("Consolas", 10),
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=wrap_val
        )
        self.lbl_info_shortcuts.pack(fill=tk.X)

        btn_info_row = ctk.CTkFrame(info_inner, fg_color="#131822")
        btn_info_row.pack(fill=tk.X, pady=(8, 0))

        self._make_obsidian_btn(
            btn_info_row, "🛡️ Tes Popup", command=lambda: self.run_specific_task("dismiss_popup"),
            variant="warning", height=30, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(
            btn_info_row, "🔄 Cek Update", command=lambda: self._check_update_in_background(silent=False, auto_apply=False),
            variant="success", height=30, font_size=10
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_obsidian_btn(
            btn_info_row, "💬 Masukan", command=lambda: webbrowser.open("https://github.com/bivacandra/farmer/issues"),
            variant="primary", height=30, font_size=10
        ).pack(side=tk.LEFT)

    def _on_speed_slider_change(self, val):
        try:
            sp = int(round(float(val)))
        except Exception:
            sp = 5
        self._update_speed_label(sp)

    def _update_speed_label(self, sp: int):
        if not hasattr(self, "speed_status_lbl"):
            return
        desc_map = {
            1: "Level 1: 🐢 Paling Pelan (~0.8s/item) - Sangat stabil, aman untuk PC/koneksi berat",
            2: "Level 2: 🐢 Pelan (~0.65s/item)",
            3: "Level 3: 🟢 Agak Pelan (~0.5s/item)",
            4: "Level 4: 🟢 Normal Ringan (~0.4s/item)",
            5: "Level 5: ⚖️ Standar / Seimbang (~0.35s/item) - Rekomendasi bawaan",
            6: "Level 6: ⚡ Cepat (~0.25s/item)",
            7: "Level 7: ⚡ Sangat Cepat (~0.18s/item)",
            8: "Level 8: 🚀 Super Cepat (~0.12s/item)",
            9: "Level 9: 🚀 Ultra Cepat (~0.09s/item)",
            10: "Level 10: ⚡⚡ MAKSIMAL 10X (~0.05s/item) - Kecepatan transfer item tertinggi!"
        }
        self.speed_status_lbl.configure(text=desc_map.get(sp, f"Level {sp}"))

    def _on_toggle_low_spec_mode(self):
        val = self.var_low_spec_mode.get()
        self.config.set("auto_nav", "low_spec_mode", val)
        self.config.save()
        status_text = "AKTIF (Optimasi Core i3 / RAM 4GB)" if val else "NON-AKTIF"
        self.append_log(f"🐢 Mode PC Low-Spec diatur ke: {status_text}")
        self.show_toast(f"Mode PC Low-Spec {'diaktifkan' if val else 'dinonaktifkan'}", "info")

    def save_settings(self):
        try:
            for (sec, key), e in self.entries.items():
                val_str = e.get().strip()
                if "." in val_str:
                    val = float(val_str)
                else:
                    val = int(val_str)
                self.config.set(sec, key, val)

            # Simpan Slider Kecepatan Mouse (Issue #13)
            if hasattr(self, "speed_scale"):
                sp = int(round(float(self.speed_scale.get())))
                self.config.set("delays", "speed_level", sp)
                drag_dur = round(max(0.02, 0.35 - (sp - 1) * 0.036), 3)
                post_dur = round(max(0.02, 0.25 - (sp - 1) * 0.025), 3)
                self.config.set("delays", "drag_duration_sec", drag_dur)
                self.config.set("delays", "post_action_delay_sec", post_dur)
                if hasattr(self, "lbl_vending_speed"):
                    self.lbl_vending_speed.configure(text=f"Kecepatan: Lv.{sp}/10")

            # Simpan Mode PC Low-Spec (Issue #14)
            if hasattr(self, "var_low_spec_mode"):
                self.config.set("auto_nav", "low_spec_mode", bool(self.var_low_spec_mode.get()))

            # Simpan Shortcut Keyboard
            if hasattr(self, "hk_entries"):
                if "hotkeys" not in self.config.data:
                    self.config.data["hotkeys"] = {}
                for hk_key, entry in self.hk_entries.items():
                    val = entry.get().strip().lower()
                    if val:
                        self.config.data["hotkeys"][hk_key] = val
                self._setup_hotkeys()

            self.config.save()
            self.show_toast("✓ Pengaturan kecepatan & shortcut berhasil disimpan!", level="success")
        except Exception as e:
            messagebox.showerror("Error", f"Gagal menyimpan: {e}")

    def _change_password(self):
        p1 = self.entry_new_pwd.get().strip()
        p2 = self.entry_confirm_pwd.get().strip()
        if not p1:
            messagebox.showwarning("Peringatan", "Password baru tidak boleh kosong!")
            return
        if p1 != p2:
            messagebox.showerror("Error", "Password baru dan konfirmasi tidak cocok!")
            return

        new_hash = hash_password(p1)
        self.config.set("security", "password_hash", new_hash)
        self.config.save()
        self.entry_new_pwd.delete(0, tk.END)
        self.entry_confirm_pwd.delete(0, tk.END)
        self.show_toast("✓ Password akses aplikasi berhasil diperbarui!", level="success")

    def _build_footer(self):
        self.footer_frame = ctk.CTkFrame(self, fg_color="#0E121A", height=26, corner_radius=0)
        self.footer_frame.pack(fill=tk.X, side=tk.BOTTOM)
        self.footer_frame.pack_propagate(False)
        ctk.CTkFrame(self.footer_frame, fg_color="#1F2937", height=1, corner_radius=0).pack(fill=tk.X, side=tk.TOP)
        ctk.CTkLabel(
            self.footer_frame,
            text=f"Tantra Farmer {APP_VERSION} • Resolution Independent • DirectInput Engine",
            font=("Segoe UI", 10),
            text_color="#6B7280"
        ).pack(side=tk.LEFT, padx=12, pady=2)

    def _setup_hotkeys(self, verbose: bool = True):
        if HAS_KEYBOARD and sys.platform == "win32":
            try:
                try:
                    keyboard.unhook_all_hotkeys()
                except Exception:
                    pass

                start_hk = self.config.get("hotkeys", "start", "f11")
                pause_hk = self.config.get("hotkeys", "pause", "f6")
                stop_hk = self.config.get("hotkeys", "stop", "f12")
                abort_hk = self.config.get("hotkeys", "emergency_abort", None)
                s2i_hk = self.config.get("hotkeys", "storage_to_inv", "f9")
                i2n_hk = self.config.get("hotkeys", "inv_to_merchant", "f10")
                i2s_hk = self.config.get("hotkeys", "inv_to_storage", "f8")
                loop_hk = self.config.get("hotkeys", "auto_loop", "f7")

                if start_hk:
                    keyboard.add_hotkey(start_hk, lambda: self.after(0, self.start_macro))
                if pause_hk:
                    keyboard.add_hotkey(pause_hk, lambda: self.after(0, self.toggle_pause_macro))
                if stop_hk:
                    keyboard.add_hotkey(stop_hk, lambda: self.after(0, self.stop_macro))
                if abort_hk and abort_hk.lower() not in ["esc", "escape"]:
                    keyboard.add_hotkey(abort_hk, lambda: self.after(0, self.stop_macro))
                if s2i_hk:
                    keyboard.add_hotkey(s2i_hk, lambda: self.after(0, self.run_specific_task, "storage_to_inv"))
                if i2n_hk:
                    keyboard.add_hotkey(i2n_hk, lambda: self.after(0, self.run_specific_task, "inv_to_merchant"))
                if i2s_hk:
                    keyboard.add_hotkey(i2s_hk, lambda: self.after(0, self.run_specific_task, "inv_to_storage"))
                if loop_hk:
                    keyboard.add_hotkey(loop_hk, lambda: self.after(0, self.run_specific_task, "auto_storage_merchant_loop"))

                try:
                    keyboard.add_hotkey("shift+end", lambda: self.after(0, self.test_pot_reading, False))
                except Exception:
                    pass

                if verbose:
                    self.append_log(
                        f"Global Hotkeys aktif: {start_hk.upper()} (Start), {pause_hk.upper()} (Jeda), {stop_hk.upper()} (Stop), "
                        f"{loop_hk.upper()} (Auto Loop), {s2i_hk.upper()} (Storage->Tas), {i2n_hk.upper()} (Tas->NPC), {i2s_hk.upper()} (Tas->Gudang)."
                    )
                self._update_hotkey_labels()
            except Exception as e:
                if verbose:
                    self.append_log(f"Warning: Failed to hook global keyboard hotkeys: {e}")

    def _update_hotkey_labels(self):
        start_hk = self.config.get("hotkeys", "start", "f11").upper()
        pause_hk = self.config.get("hotkeys", "pause", "f6").upper()
        stop_hk = self.config.get("hotkeys", "stop", "f12").upper()
        s2i_hk = self.config.get("hotkeys", "storage_to_inv", "f9").upper()
        i2n_hk = self.config.get("hotkeys", "inv_to_merchant", "f10").upper()
        i2s_hk = self.config.get("hotkeys", "inv_to_storage", "f8").upper()
        loop_hk = self.config.get("hotkeys", "auto_loop", "f7").upper()

        if hasattr(self, "status_badge") and not getattr(self, "is_character_dead", False) and not self.bot.is_running:
            self._set_header_status(f"IDLE ({start_hk} | {stop_hk})", dot_color="#10B981", text_color="#9CA3AF", pill_bg="#131822", border_color="#1F2937")
        if hasattr(self, "btn_start"):
            self.btn_start.configure(text=f"▶ MULAI ({start_hk})")
        if hasattr(self, "btn_pause"):
            self._update_pause_button_ui()
        if hasattr(self, "btn_stop"):
            self.btn_stop.configure(text=f"⏹ STOP ({stop_hk})")
        if hasattr(self, "lbl_quick_loop_hk"):
            self.lbl_quick_loop_hk.configure(text=f"[{loop_hk}]")
        if hasattr(self, "lbl_quick_s2i_hk"):
            self.lbl_quick_s2i_hk.configure(text=f"[{s2i_hk}]")
        if hasattr(self, "lbl_quick_i2n_hk"):
            self.lbl_quick_i2n_hk.configure(text=f"[{i2n_hk}]")
        if hasattr(self, "lbl_quick_i2s_hk"):
            self.lbl_quick_i2s_hk.configure(text=f"[{i2s_hk}]")
        if hasattr(self, "lbl_info_shortcuts"):
            info_text = (
                f"TantraFarmer Macro Versi: {APP_VERSION}\n"
                f"Daftar Global Shortcut Aktif:\n"
                f"  • [{start_hk}] : Jalankan Macro (Mode di Dashboard)\n"
                f"  • [{pause_hk}] : Jeda / Lanjutkan Macro\n"
                f"  • [{stop_hk}] : Hentikan / Stop Macro\n"
                f"  • [{s2i_hk}]  : Tarik Storage -> Tas\n"
                f"  • [{i2n_hk}] : Jual Tas -> NPC Merchant\n"
                f"  • [{i2s_hk}]  : Simpan Tas -> Gudang"
            )
            self.lbl_info_shortcuts.configure(text=info_text)

    @staticmethod
    def _is_verbose_debug_log(text: str) -> bool:
        """
        Separates noisy per-tick/per-slot telemetry from user-facing status events.
        Safety stops, warnings, errors, summaries, and calibration messages are never hidden.
        """
        lower = text.lower()
        if any(k in lower for k in ["🚨", "⚠️", "error", "gagal", "mati", "peringatan", "penuh", "ditolak", "bahaya", "abort", "timeout"]):
            return False

        debug_markers = (
            "[auto skill timer] menekan",
            "[smart combo] eksekusi",
            "[auto pot] hp di bawah",
            "[auto pot] tp di bawah",
            ": match '",
            "[auto hunt] slot #",
            "menekan enter untuk konfirmasi",
            "terkonfirmasi terjual dalam",
            "memindahkan slot #",
            "menarik item storage #",
            "menjual slot #",
            "tidak ada popup yang cocok terdeteksi",
            "target monster kosong / hilang. menahan skill",
        )
        return any(m in lower for m in debug_markers)

    def _toggle_activity_log(self):
        self.is_log_expanded = not getattr(self, "is_log_expanded", False)
        self.config.set("ui", "show_activity_log", self.is_log_expanded)
        self.config.save()

        if self.is_log_expanded:
            self.btn_toggle_log.configure(text="🔼 Tutup Riwayat")
            self.btn_clear_log.pack(side=tk.RIGHT, padx=(0, 6))
            self.chk_debug_log.pack(side=tk.RIGHT, padx=(0, 6))
            self.dash_log_card.pack_configure(fill=tk.BOTH, expand=True)
            self.log_box_frame.pack(fill=tk.BOTH, expand=True, pady=(5, 0))
            self._rebuild_log_view()
        else:
            self.btn_toggle_log.configure(text="🔽 Lihat Riwayat")
            self.log_box_frame.pack_forget()
            self.btn_clear_log.pack_forget()
            self.chk_debug_log.pack_forget()
            self.dash_log_card.pack_configure(fill=tk.X, expand=False)

    def _on_toggle_debug_log(self):
        show_debug = bool(self.var_debug_log.get())
        self.config.set("ui", "debug_log", show_debug)
        self.config.save()
        if getattr(self, "is_log_expanded", False):
            self._rebuild_log_view()

    def _rebuild_log_view(self):
        if not hasattr(self, "txt_log") or not self.txt_log.winfo_exists():
            return
        show_debug = bool(getattr(self, "var_debug_log", None) and self.var_debug_log.get())
        try:
            self.txt_log.delete("1.0", tk.END)
            for ts, text, tag, is_debug in getattr(self, "_log_history", ()):
                if is_debug and not show_debug:
                    continue
                self.txt_log.insert(tk.END, ts, "ts")
                self.txt_log.insert(tk.END, text + "\n", tag)
            self.txt_log.see(tk.END)
        except Exception:
            pass

    def append_log(self, text: str):
        def _append():
            if not hasattr(self, "txt_log") or not self.txt_log.winfo_exists():
                return
            ts = time.strftime("[%H:%M:%S] ")
            lower = text.lower()
            if any(k in lower for k in ["🚨", "error", "gagal", "mati", "ditolak", "bahaya", "abort"]):
                tag = "danger"
                strip_color = "#EF4444"
            elif any(k in lower for k in ["⚠️", "warning", "peringatan", "perhatian", "timeout"]):
                tag = "warning"
                strip_color = "#F59E0B"
            elif any(k in lower for k in ["✓", "berhasil", "sukses", "selesai", "diterima", "terhubung"]):
                tag = "success"
                strip_color = "#10B981"
            elif any(k in lower for k in ["⚡", "📍", "🧲", "snap", "zero-in", "re-hook", "kalibrasi"]):
                tag = "accent"
                strip_color = "#A78BFA"
            else:
                tag = "info"
                strip_color = "#93C5FD"

            is_debug = self._is_verbose_debug_log(text)
            history = getattr(self, "_log_history", None)
            if history is not None:
                history.append((ts, text, tag, is_debug))

            if not is_debug and hasattr(self, "lbl_dash_last_activity") and self.lbl_dash_last_activity.winfo_exists():
                one_line = " ".join(text.split())
                max_chars = 52 if getattr(self, "is_compact_mode", False) else 92
                if len(one_line) > max_chars:
                    one_line = one_line[:max_chars - 3] + "..."
                self._set_label_if_changed(
                    "dash_last_activity",
                    self.lbl_dash_last_activity,
                    f"{ts}{one_line}",
                    strip_color
                )

            if not getattr(self, "is_log_expanded", False):
                return

            show_debug = bool(getattr(self, "var_debug_log", None) and self.var_debug_log.get())
            if is_debug and not show_debug:
                return

            try:
                was_at_bottom = self.txt_log.yview()[1] >= 0.95
                line_count = int(float(self.txt_log.index("end-1c")))
                if line_count > 600:
                    self.txt_log.delete("1.0", f"{line_count - 599}.0")
                self.txt_log.insert(tk.END, ts, "ts")
                self.txt_log.insert(tk.END, text + "\n", tag)
                if was_at_bottom:
                    self.txt_log.see(tk.END)
            except Exception:
                pass
        self.after(0, _append)

    def zeroin_game_window(self):
        """Move the game window to screen coordinate (0, 0)."""
        if not self.wm.hwnd:
            self.wm.find_window()

        if not self.wm.hwnd:
            self.append_log("⚠️ Jendela game belum terdeteksi. Buka game atau pilih jendela via 'Cek Window'.")
            self.open_window_picker()
            return

        success = self.wm.zero_in_window()
        if success:
            self.append_log(f"📍 Window game '{self.wm.window_title}' berhasil diposisikan ke koordinat (0, 0).")
        else:
            self.append_log("⚠️ Gagal memposisikan window game ke (0, 0).")

    def snap_macro_beside_game(self):
        """Snaps the macro window right beside the game window so they don't overlap."""
        if not self.wm.hwnd:
            self.wm.find_window()

        if not self.wm.hwnd:
            self.append_log("⚠️ Jendela game belum terdeteksi. Buka game atau pilih jendela via 'Cek Window'.")
            self.open_window_picker()
            return

        self.wm.update_bounds()
        if not self.wm.window_rect:
            self.append_log("⚠️ Gagal membaca batas koordinat jendela game.")
            return

        left, top, right, bottom = self.wm.window_rect
        self.update_idletasks()
        cur_w = self.winfo_width()
        cur_h = self.winfo_height()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()

        target_x = right
        target_y = max(0, top)

        # Ensure macro window stays nicely visible on screen
        if target_x + cur_w > sw:
            if sw > right:
                # Align as close to right edge of screen as possible
                target_x = max(0, sw - cur_w)
            elif left >= cur_w:
                # If there's room on the left side of the game window
                target_x = max(0, left - cur_w)

        # Ensure target_y does not push window below taskbar/screen bottom
        if target_y + cur_h > sh:
            target_y = max(0, sh - cur_h - 40)

        self.geometry(f"{cur_w}x{cur_h}+{target_x}+{target_y}")
        self.append_log(f"🧲 Makro ditempelkan di samping game: X={target_x}, Y={target_y}")

    def check_game_window(self):
        found = self.wm.find_window()
        if found:
            origin_x, origin_y, w, h = self.wm.client_rect or (0, 0, 0, 0)
            messagebox.showinfo(
                "Jendela Game Ditemukan",
                f"Jendela game terdeteksi!\n\n"
                f"Judul: '{self.wm.window_title}'\n"
                f"Posisi Klien: ({origin_x}, {origin_y})\n"
                f"Ukuran Klien: {w}x{h}"
            )
            self.append_log(f"Game terhubung: '{self.wm.window_title}' ({w}x{h})")
        else:
            self.open_window_picker()

    def open_window_picker(self):
        win = ctk.CTkToplevel(self)
        win.title("Pilih Jendela Game dari Daftar")
        win.geometry("580x440")
        win.configure(fg_color="#131822")
        self._enable_dark_title_bar(win)

        ctk.CTkLabel(
            win,
            text="Jendela game otomatis belum cocok dengan kata kunci ('Kathana' / 'Tantra').\nSilakan pilih jendela game Anda dari daftar aktif di bawah:",
            font=("Segoe UI", 11),
            text_color="#F3F4F6",
            anchor=tk.W,
            justify=tk.LEFT
        ).pack(padx=14, pady=(14, 8), anchor=tk.W)

        frame_list = ctk.CTkFrame(win, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937")
        frame_list.pack(fill=tk.BOTH, expand=True, padx=14, pady=4)

        inner_lb = tk.Frame(frame_list, bg="#0B0E14")
        inner_lb.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        scroll = ttk.Scrollbar(inner_lb, orient="vertical", style="Vertical.TScrollbar")
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        lb = tk.Listbox(
            inner_lb,
            bg="#0B0E14",
            fg="#60A5FA",
            selectbackground="#3B82F6",
            selectforeground="#FFFFFF",
            highlightthickness=0,
            bd=0,
            font=("Consolas", 10),
            yscrollcommand=scroll.set
        )
        lb.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.config(command=lb.yview)

        windows = self.wm.get_visible_windows()
        for hwnd, title in windows:
            lb.insert(tk.END, f"[{hwnd}] {title}")

        def on_select():
            sel = lb.curselection()
            if not sel:
                messagebox.showwarning("Perhatian", "Pilih salah satu jendela dari daftar terlebih dahulu.", parent=win)
                return
            idx = sel[0]
            chosen_hwnd, chosen_title = windows[idx]
            self.wm.find_window(exact_hwnd=chosen_hwnd)
            self.wm.window_title = chosen_title

            patterns = self.config.get("window", "title_patterns", [])
            if chosen_title not in patterns:
                patterns.insert(0, chosen_title)
                self.config.set("window", "title_patterns", patterns)
                self.config.save()

            origin_x, origin_y, w, h = self.wm.client_rect or (0, 0, 0, 0)
            self.append_log(f"Jendela berhasil dihubungkan: '{chosen_title}' ({w}x{h})")
            win.destroy()
            messagebox.showinfo("Sukses Terhubung", f"Jendela game berhasil dihubungkan!\n\nJudul: {chosen_title}\nUkuran Klien: {w}x{h}")

        btn_bar = ctk.CTkFrame(win, fg_color="transparent")
        btn_bar.pack(fill=tk.X, padx=14, pady=12)

        self._make_obsidian_btn(btn_bar, "✔ Hubungkan Jendela Terpilih", command=on_select, variant="success", height=32).pack(side=tk.LEFT)

        def refresh_list():
            nonlocal windows
            lb.delete(0, tk.END)
            windows = self.wm.get_visible_windows()
            for hwnd, title in windows:
                lb.insert(tk.END, f"[{hwnd}] {title}")

        self._make_obsidian_btn(btn_bar, "🔄 Segarkan Daftar", command=refresh_list, variant="secondary", height=32, bold=False).pack(side=tk.RIGHT)

    def _export_profile_zip(self):
        default_name = f"TantraFarmer_Profile_{time.strftime('%Y%m%d_%H%M')}.zip"
        dest = filedialog.asksaveasfilename(
            title="Ekspor Profil & Kalibrasi (.zip)",
            defaultextension=".zip",
            initialfile=default_name,
            filetypes=[("ZIP Archive", "*.zip")]
        )
        if not dest:
            return
        try:
            self.config.save()
            file_count = 0
            with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                if self.config.config_path.exists():
                    zf.write(self.config.config_path, arcname="config.json")
                    file_count += 1
                assets_dir = self.config.assets_dir
                if assets_dir.exists():
                    for p in assets_dir.rglob("*"):
                        if p.is_file():
                            rel = p.relative_to(self.config.base_dir)
                            zf.write(p, arcname=str(rel).replace("\\", "/"))
                            file_count += 1
            self.append_log(f"✓ Profil berhasil diekspor ({file_count} file) ke {Path(dest).name}")
            self.show_toast(f"✓ Profil diekspor ({file_count} file)", level="success")
        except Exception as e:
            messagebox.showerror("Gagal Ekspor Profil", f"Tidak dapat membuat file backup:\n{e}")

    def _import_profile_zip(self):
        if getattr(self.bot, "is_running", False):
            messagebox.showwarning("Makro Aktif", "Hentikan makro terlebih dahulu sebelum mengimpor profil.")
            return
        src = filedialog.askopenfilename(
            title="Impor Profil & Kalibrasi (.zip)",
            filetypes=[("ZIP Archive", "*.zip")]
        )
        if not src:
            return
        try:
            with zipfile.ZipFile(src, "r") as zf:
                names = zf.namelist()
                if "config.json" not in names:
                    messagebox.showerror("File Tidak Valid", "Arsip ZIP ini tidak berisi 'config.json' profil TantraFarmer.")
                    return
                base_resolved = self.config.base_dir.resolve()
                safe_entries = []
                for member in zf.infolist():
                    if member.is_dir():
                        continue
                    rel_norm = member.filename.replace("\\", "/")
                    if not (rel_norm == "config.json" or rel_norm.startswith("assets/")):
                        continue
                    target_path = (base_resolved / rel_norm).resolve()
                    if base_resolved not in target_path.parents and target_path != base_resolved:
                        raise ValueError(f"Path tidak aman di dalam arsip: {member.filename}")
                    safe_entries.append((member, target_path))

                if not messagebox.askyesno(
                    "Konfirmasi Impor Profil",
                    f"Impor {len(safe_entries)} file profil & aset kalibrasi dari:\n{Path(src).name}\n\n"
                    "Pengaturan saat ini akan digantikan oleh isi profil ini. Lanjutkan?"
                ):
                    return

                for member, target_path in safe_entries:
                    target_path.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(member, "r") as src_f, open(target_path, "wb") as dst_f:
                        dst_f.write(src_f.read())

            # Reload in-place so all controllers keep referencing the updated Config data
            self.config.data = self.config._load()
            if hasattr(self, "matcher"):
                self.matcher._cached_templates.clear()
                self.matcher._cached_cv2.clear()
                self.matcher._cached_whitelist_entries.clear()
                self.matcher._cached_dir_files.clear()
            if hasattr(self, "_sync_pot_ui_from_config"):
                self._sync_pot_ui_from_config()
            self._setup_hotkeys(verbose=False)
            self.append_log(f"✓ Profil berhasil diimpor dari '{Path(src).name}' ({len(safe_entries)} file).")
            messagebox.showinfo(
                "Impor Berhasil",
                f"Profil berhasil dipulihkan ({len(safe_entries)} file).\nDisarankan restart aplikasi bila mengubah banyak ikon tab."
            )
        except Exception as e:
            messagebox.showerror("Gagal Impor Profil", f"Gagal memulihkan profil:\n{e}")

    def _run_quick_setup(self):
        """1-click setup: find game window -> move game to (0, 0) -> snap macro -> auto-detect HP/TP bars."""
        if not self.wm.hwnd:
            self.wm.find_window()
        if not self.wm.hwnd:
            self.append_log("⚠️ [Setup Cepat] Jendela game belum ditemukan. Silakan pilih dari daftar.")
            self.open_window_picker()
            return

        if sys.platform == "win32":
            self.wm.zero_in_window()
            time.sleep(0.15)
        self.snap_macro_beside_game()

        detected_bars = "Lewat (game belum di layar)"
        try:
            self.wm.activate_window()
            time.sleep(0.2)
            client_img = self.screen.capture_client(force_refresh=True)
            hp_box, tp_box = PotController.auto_detect_hud_bars(client_img)
            if hp_box or tp_box:
                pot_cfg = self.config.get("auto_pot", dict(DEFAULT_POT_CONFIG))
                if hp_box:
                    pot_cfg.setdefault("hp", {})["box"] = hp_box
                if tp_box:
                    pot_cfg.setdefault("tp", {})["box"] = tp_box
                self.config.data["auto_pot"] = pot_cfg
                self.config.save()
                if hasattr(self, "_sync_pot_ui_from_config"):
                    self._sync_pot_ui_from_config()
                detected_bars = f"OK (HP={'Ya' if hp_box else '-'}, TP={'Ya' if tp_box else '-'})"
            else:
                detected_bars = "Belum terdeteksi (cek tab Auto Pot jika perlu)"
        except Exception as e:
            detected_bars = f"Error: {e}"

        self.append_log(f"✨ [Setup Cepat] Selesai: '{self.wm.window_title}' diposisikan + HP/TP: {detected_bars}")
        self.show_toast("✓ Setup Cepat selesai!", level="success")

    def _run_preflight_check(self, mode: str) -> bool:
        """
        Checks essential prerequisites for the selected mode before running.
        If gaps are found, lets user jump straight to the relevant tab or proceed anyway.
        """
        missing: List[Tuple[str, str]] = []

        if not self.wm.hwnd:
            self.wm.find_window()
        if not self.wm.hwnd and sys.platform == "win32":
            missing.append(("Jendela game Tantra belum terdeteksi", "dashboard"))

        if mode in ("auto_storage_merchant_loop", "inv_to_storage", "storage_to_inv", "inv_to_merchant", "hunt_auto_deposit", "auto_vending", "repair_arrow_standalone"):
            inv = self.config.get("inventory", {})
            if inv.get("x2", 0) <= inv.get("x1", 0) or inv.get("y2", 0) <= inv.get("y1", 0):
                missing.append(("Area Inventory belum valid (Tab Kalibrasi Area)", "area"))

        if mode == "auto_vending":
            v_cfg = self.config.get("auto_vending", {}) or {}
            items_meta = v_cfg.get("items", {}) or {}
            v_icons = list(self.config.vending_items_dir.glob("*.png")) + list(self.config.vending_items_dir.glob("*.jpg"))
            has_ready_item = any(
                bool(items_meta.get(p.name, {}).get("enabled", True)) and int(items_meta.get(p.name, {}).get("price", 0) or 0) > 0
                for p in v_icons
            )
            if not has_ready_item:
                missing.append(("Belum ada item siap jual (> 0 Rp) di Tab Auto Vending", "vending"))

        if mode in ("auto_storage_merchant_loop", "inv_to_storage", "storage_to_inv", "hunt_auto_deposit"):
            st = self.config.get("storage", {})
            if st.get("x2", 0) <= st.get("x1", 0) or st.get("y2", 0) <= st.get("y1", 0):
                missing.append(("Area Storage belum valid (Tab Kalibrasi Area)", "area"))

        if mode in ("auto_skill_standalone", "hunt_auto_deposit"):
            sk_cfg = self.config.get("auto_skill", {})
            if mode == "auto_skill_standalone" and not sk_cfg.get("enabled", False):
                missing.append(("Auto Skill masih nonaktif di Tab Auto Skill", "skill"))
            elif sk_cfg.get("enabled", False) and sk_cfg.get("mode", "smart_combo") == "smart_combo":
                has_combo = any(it.get("enabled", True) for it in sk_cfg.get("combo_list", []))
                has_hunt = any(v.get("enabled", False) for v in sk_cfg.get("hunt_keys", {}).values())
                if not has_combo and not has_hunt:
                    missing.append(("Belum ada skill/tombol hunt aktif di Tab Auto Skill", "skill"))

        if mode == "auto_pot_standalone":
            pot_cfg = self.config.get("auto_pot", {})
            hp_b = pot_cfg.get("hp", {}).get("box", {})
            if hp_b.get("w", 0) <= 0 or hp_b.get("h", 0) <= 0:
                missing.append(("Kotak HP Bar belum dikalibrasi (Tab Auto Pot)", "pot"))

        if mode == "repair_arrow_standalone":
            dur_en = bool((self.config.get("durability_guard", {}) or {}).get("enabled", False))
            arr_en = bool((self.config.get("arrow_expand", {}) or {}).get("enabled", False))
            if not dur_en and not arr_en:
                missing.append(("Auto Repair & Auto Expand Arrow masih nonaktif (keduanya akan dijalankan jika lanjut)", "tools"))

        if not missing:
            return True

        bullets = "\n".join(f"• {msg}" for msg, _ in missing)
        first_tab = missing[0][1]
        if first_tab == "dashboard" and not self.wm.hwnd:
            proceed = messagebox.askyesno(
                "Cek Kesiapan (Pre-Flight)",
                f"Hal berikut belum siap sebelum mulai:\n\n{bullets}\n\n"
                "Klik YES untuk tetap menjalankan, atau NO untuk membuka daftar jendela game."
            )
            if not proceed:
                self.open_window_picker()
            return proceed

        proceed = messagebox.askyesno(
            "Cek Kesiapan (Pre-Flight)",
            f"Hal berikut perlu dicek sebelum mulai:\n\n{bullets}\n\n"
            "Klik YES untuk tetap menjalankan, atau NO untuk langsung menuju pengaturan terkait."
        )
        if not proceed:
            self.select_tab(first_tab)
        return proceed

    def _update_pause_button_ui(self):
        if not hasattr(self, "btn_pause") or not self.btn_pause.winfo_exists():
            return
        pause_k = self.config.get("hotkeys", "pause", "f6").upper()
        if not getattr(self.bot, "is_running", False):
            self.btn_pause.configure(
                text=f"⏸ JEDA ({pause_k})",
                state="disabled",
                fg_color="#1E293B",
                hover_color="#334155",
                text_color="#64748B"
            )
        elif getattr(self.bot, "is_paused", False):
            self.btn_pause.configure(
                text=f"▶ LANJUT ({pause_k})",
                state="normal",
                fg_color="#F59E0B",
                hover_color="#D97706",
                text_color="#111827"
            )
        else:
            self.btn_pause.configure(
                text=f"⏸ JEDA ({pause_k})",
                state="normal",
                fg_color="#3B82F6",
                hover_color="#2563EB",
                text_color="#FFFFFF"
            )

    def toggle_pause_macro(self):
        if not getattr(self.bot, "is_running", False):
            return
        paused = self.bot.toggle_pause()
        self._update_pause_button_ui()
        if paused:
            self.show_toast("⏸ Makro dijeda sementara", level="warning")
        else:
            self.show_toast("▶ Makro dilanjutkan", level="success")

    def start_macro(self):
        if self.bot.is_running:
            return

        self.is_character_dead = False
        self.is_exp_limit_stopped = False
        self._apply_skill_gui_to_config(save_to_disk=False)
        mode = self.selected_mode.get()
        if not self._run_preflight_check(mode):
            return

        self.bot.input.reset_abort()
        self.bot.reset_session_stats()
        self.bot.reset_exp_guard()
        if hasattr(self, "entry_dur_threshold"):
            self._save_combat_tools_settings(silent=True)
        self.bot.reset_combat_tool_timers()
        self.current_running_task_name = mode
        self._set_header_status(f"RUNNING ({mode})", dot_color="#10B981", text_color="#10B981", pill_bg="#0D2F26", border_color="#10B981")
        if hasattr(self, "lbl_dash_vitals_status"):
            self.lbl_dash_vitals_status.configure(text="● RUNNING", text_color="#10B981", fg_color="#0D2F26")
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.after(20, self._update_pause_button_ui)

        def runner():
            try:
                # Bawa game window ke foreground sebelum macro mulai berinteraksi
                self.wm.activate_window()
                time.sleep(0.3)

                if mode == "hunt_auto_deposit":
                    self.bot.run_hunt_auto_deposit()
                elif mode == "auto_skill_standalone":
                    self.bot.is_running = True
                    self.bot.skills.start()
                    pot_cfg = self.config.get("auto_pot", {})
                    if pot_cfg.get("enabled", True) and pot_cfg.get("sync_with_auto_hunt", True):
                        self.bot.pots.start()
                    try:
                        self._run_passive_guard_loop("Auto Skill")
                    finally:
                        self.bot.skills.stop()
                        self.bot.pots.stop()
                        self.bot.is_running = False
                elif mode == "auto_pot_standalone":
                    self.bot.is_running = True
                    self.bot.pots.start()
                    try:
                        self._run_passive_guard_loop("Auto Pot")
                    finally:
                        self.bot.pots.stop()
                        self.bot.is_running = False
                elif mode == "exp_guard_only":
                    exp_cfg = self.config.get("exp_guard", {}) or {}
                    max_exp = float(exp_cfg.get("max_exp_pct", 90.0))
                    act = str(exp_cfg.get("action", "stop_and_close"))
                    act_lbl = "Stop Makro & Tutup Game" if act == "stop_and_close" else "Stop Makro Saja"
                    self.append_log(
                        f"🛡️ [EXP Guard Monitor] Memantau EXP bar bawah secara pasif (Batas: {max_exp:.1f}% | Aksi: {act_lbl}). "
                        "Auto Hunt bawaan game dapat berjalan normal."
                    )
                    self.bot.is_running = True
                    try:
                        self._run_passive_guard_loop("EXP Guard Monitor", force_exp_guard=True)
                    finally:
                        self.bot.is_running = False
                elif mode == "repair_arrow_standalone":
                    dur_en = bool((self.config.get("durability_guard", {}) or {}).get("enabled", False))
                    arr_en = bool((self.config.get("arrow_expand", {}) or {}).get("enabled", False))
                    active_lbl = (
                        "Auto Repair & Auto Expand Arrow"
                        if (dur_en == arr_en)
                        else ("Auto Repair Durability" if dur_en else "Auto Expand Arrow")
                    )
                    self.append_log(
                        f"🏹 [Repair & Arrow Standalone] Menjalankan {active_lbl} dalam 1x buka Inventory berkala "
                        "(Auto Hunt bawaan game dapat berjalan normal)."
                    )
                    self.bot.is_running = True
                    try:
                        self._run_passive_guard_loop("Repair & Arrow", standalone_tools=True)
                    finally:
                        self.bot.is_running = False
                elif mode == "inv_to_storage":
                    self.bot.run_inventory_to_storage()
                elif mode == "storage_to_inv":
                    self.bot.run_storage_to_inventory()
                elif mode == "inv_to_merchant":
                    self.bot.run_inventory_to_npc()
                elif mode == "auto_vending":
                    self.bot.run_auto_vending()
                elif mode == "auto_storage_merchant_loop":
                    self.bot.run_auto_storage_merchant_loop()
            finally:
                self.after(0, self._on_macro_finished)

        self.worker_thread = threading.Thread(target=runner, daemon=True)
        self.worker_thread.start()

    def _run_passive_guard_loop(self, stop_label: str, force_exp_guard: bool = False, standalone_tools: bool = False):
        """Shared passive monitoring loop checking character death, EXP guard, and unified Repair/Arrow tools."""
        last_check = 0.0
        last_inv_slot_scan = 0.0
        while self.bot.is_running:
            if getattr(self.bot, "is_paused", False):
                time.sleep(0.2)
                continue
            now = time.time()
            if now - last_check >= 1.0:
                last_check = now
                client_img = self.screen.capture_client()
                if self.matcher.detect_death_popup(client_img):
                    self.append_log(f"🚨 [SAFETY STOP] Karakter mati terdeteksi! Menghentikan {stop_label}.")
                    self._on_character_death()
                    break
                if self.bot.check_exp_guard(client_img=client_img, force_enable=force_exp_guard):
                    break
                if (now - last_inv_slot_scan) >= 5.0:
                    last_inv_slot_scan = now
                    if client_img is not None and self.matcher.detect_inventory_open(client_img):
                        self.bot.update_inventory_slot_stats(client_img)
                self.bot.check_repair_and_arrow(standalone=standalone_tools)
            time.sleep(0.2)

    def run_specific_task(self, task_name: str):
        if self.bot.is_running:
            if hasattr(self, 'worker_thread') and self.worker_thread and not self.worker_thread.is_alive():
                self.bot.is_running = False
            else:
                stop_k = self.config.get("hotkeys", "stop", "f12").upper()
                self.append_log(f"Peringatan: Macro sedang berjalan. Tekan {stop_k} terlebih dahulu untuk menghentikan.")
                return

        self._apply_skill_gui_to_config(save_to_disk=False)
        if task_name in ("check_repair_durability", "expand_arrow") and hasattr(self, "entry_dur_threshold"):
            self._save_combat_tools_settings(silent=True)
        self.bot.input.reset_abort()
        self.bot.reset_session_stats()
        self.current_running_task_name = task_name
        self._set_header_status(f"RUNNING ({task_name})", dot_color="#10B981", text_color="#10B981", pill_bg="#0D2F26", border_color="#10B981")
        if hasattr(self, "lbl_dash_vitals_status"):
            self.lbl_dash_vitals_status.configure(text="● RUNNING", text_color="#10B981", fg_color="#0D2F26")
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.after(20, self._update_pause_button_ui)

        def runner():
            try:
                self.wm.activate_window()
                time.sleep(0.3)

                if task_name == "storage_to_inv":
                    self.bot.run_storage_to_inventory()
                elif task_name == "inv_to_merchant":
                    self.bot.run_inventory_to_npc()
                elif task_name == "inv_to_storage":
                    self.bot.run_inventory_to_storage()
                elif task_name == "auto_vending":
                    self.bot.run_auto_vending()
                elif task_name == "check_repair_durability":
                    res = self.bot.check_and_repair_durability(force=True)
                    def _upd_dur(r=res):
                        if hasattr(self, "lbl_durability_status"):
                            if r is None:
                                self.lbl_durability_status.configure(
                                    text="Status Durability: Gagal membaca tooltip (cek posisi senjata/OCR)",
                                    text_color="#EF4444"
                                )
                            else:
                                rep = " -> REPAIRED!" if r.get("repaired") else " (Aman)"
                                self.lbl_durability_status.configure(
                                    text=f"Status Durability: {r['cur']}/{r['max']}{rep}",
                                    text_color="#F59E0B" if r.get("repaired") else "#34D399"
                                )
                    self.after(0, _upd_dur)
                elif task_name == "expand_arrow":
                    self.bot.check_and_expand_arrow(force=True)
                elif task_name == "dismiss_popup":
                    self.bot.dismiss_storage_popup()
                elif task_name == "auto_storage_merchant_loop":
                    self.bot.run_auto_storage_merchant_loop()
            finally:
                self.after(0, self._on_macro_finished)

        self.worker_thread = threading.Thread(target=runner, daemon=True)
        self.worker_thread.start()

    def stop_macro(self):
        self.bot.stop()
        self._on_macro_finished()
        self._setup_hotkeys(verbose=False)

    def _on_macro_finished(self):
        self.current_running_task_name = ""
        if hasattr(self, "lbl_dash_vitals_status") and not getattr(self, "is_character_dead", False) and not getattr(self, "is_exp_limit_stopped", False):
            self.lbl_dash_vitals_status.configure(text="STANDBY", text_color="#9CA3AF", fg_color="#1A2230")
        if getattr(self, "is_character_dead", False) or getattr(self, "is_exp_limit_stopped", False):
            self.btn_start.configure(state="normal")
            self.btn_stop.configure(state="normal")
            self._update_pause_button_ui()
            return

        start_hk = self.config.get("hotkeys", "start", "f11").upper()
        stop_hk = self.config.get("hotkeys", "stop", "f12").upper()
        self._set_header_status(f"IDLE ({start_hk} | {stop_hk})", dot_color="#10B981", text_color="#9CA3AF", pill_bg="#131822", border_color="#1F2937")
        self.btn_start.configure(state="normal")
        self.btn_stop.configure(state="normal")
        self._update_pause_button_ui()
        # Re-register global hotkeys to refresh hooks dropped by Windows during active simulation (Issue #12)
        self._setup_hotkeys(verbose=False)

    def _on_character_death(self):
        self.is_character_dead = True
        def _update():
            self.bot.stop()
            self._set_header_status("KARAKTER MATI", dot_color="#EF4444", text_color="#FFFFFF", pill_bg="#7F1D1D", border_color="#EF4444")
            if hasattr(self, "lbl_dash_vitals_status"):
                self.lbl_dash_vitals_status.configure(text="MATI", text_color="#FFFFFF", fg_color="#7F1D1D")
            self.btn_start.configure(state="normal")
            self.btn_stop.configure(state="normal")
            self._update_pause_button_ui()
            self.append_log("🚨 [PERINGATAN] Makro dihentikan otomatis karena mendeteksi popup respawn (Karakter Telah Mati)!")
            try:
                import winsound
                winsound.MessageBeep(winsound.MB_ICONHAND)
            except Exception:
                try:
                    sys.stdout.write('\a')
                    sys.stdout.flush()
                except Exception:
                    pass
        self.after(0, _update)

    def _on_exp_limit_reached(self, exp_pct: float, max_exp: float, action: str):
        self.is_exp_limit_stopped = True
        closed_game = False
        if action == "stop_and_close":
            closed_game = self.wm.close_window()

        def _update():
            self.bot.stop()
            self._set_header_status("EXP LIMIT", dot_color="#F59E0B", text_color="#FFFFFF", pill_bg="#92400E", border_color="#F59E0B")
            if hasattr(self, "lbl_dash_vitals_status"):
                self.lbl_dash_vitals_status.configure(text="EXP LIMIT", text_color="#FFFFFF", fg_color="#92400E")
            self.btn_start.configure(state="normal")
            self.btn_stop.configure(state="normal")
            self._update_pause_button_ui()
            self._update_exp_labels(exp_pct, getattr(self.bot.pots, "current_exp_source", ""))
            extra = " Game Tantra telah ditutup otomatis." if closed_game else ""
            self.append_log(
                f"🛡️ [ANTI NAIK LEVEL] EXP mencapai {exp_pct:.2f}% (Batas {max_exp:.1f}%). Makro dihentikan.{extra}"
            )
            try:
                import winsound
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
            except Exception:
                try:
                    sys.stdout.write('\a')
                    sys.stdout.flush()
                except Exception:
                    pass
        self.after(0, _update)

    # =========================================================================
    # AUTO-UPDATER & NOTIFIKASI PEMBARUAN
    # =========================================================================
    def _check_update_in_background(self, silent: bool = True, auto_apply: bool = False):
        def _bg():
            try:
                info = check_for_updates(APP_VERSION, timeout=12.0, raise_on_error=not silent)
                if info:
                    self.after(0, lambda: self._on_update_found(info, silent=silent, auto_apply=auto_apply))
                elif not silent:
                    self.after(0, lambda: messagebox.showinfo("Pembaruan", f"Aplikasi Anda sudah versi terbaru ({APP_VERSION})."))
            except Exception as e:
                self.append_log(f"⚠️ Gagal cek pembaruan: {e}")
                if not silent:
                    self.after(0, lambda err=str(e): messagebox.showerror("Gagal Cek Update", f"Terjadi kesalahan saat memeriksa pembaruan:\n\n{err}"))

        threading.Thread(target=_bg, daemon=True).start()

    def _on_update_found(self, update_info: dict, silent: bool = False, auto_apply: bool = False):
        latest = update_info.get("latest_version", "")
        self._latest_available_version = latest
        target_hdr = getattr(self, "header_inner", None) or getattr(self, "header_frame", None)
        if target_hdr is not None and target_hdr.winfo_exists():
            pill_txt = f"☁️ {latest}" if getattr(self, "is_compact_mode", False) else f"☁️ Update {latest}"
            if not hasattr(self, "btn_update_pill") or not self.btn_update_pill.winfo_exists():
                self.btn_update_pill = ctk.CTkButton(
                    target_hdr,
                    text=pill_txt,
                    font=("Segoe UI", 10, "bold"),
                    fg_color="#1D4ED8",
                    hover_color="#2563EB",
                    border_width=1,
                    border_color="#60A5FA",
                    text_color="#FFFFFF",
                    corner_radius=12,
                    height=26,
                    width=10,
                    command=lambda info=update_info: self._start_cloud_update(info)
                )
                self.btn_update_pill.pack(side=tk.RIGHT, padx=(0, 8))
                self._bind_sidebar_tooltip(
                    self.btn_update_pill,
                    f"Unduh & pasang update {latest} lalu restart otomatis"
                )
            else:
                self.btn_update_pill.configure(
                    text=pill_txt,
                    command=lambda info=update_info: self._start_cloud_update(info)
                )

        self.append_log(f"🔔 Pembaruan tersedia: {latest} (versi saat ini: {APP_VERSION}). Klik ikon ☁️ di atas untuk update.")

        if auto_apply:
            self.show_toast(f"⬇️ Memulai unduhan & pembaruan {latest}...", level="info")
            self.start_download_update(update_info)
        elif silent:
            self.show_toast(f"☁️ Update {latest} siap! Klik tombol awan di atas untuk update.", level="info", duration_ms=4000)
        else:
            self.prompt_update(update_info)

    def _start_cloud_update(self, update_info: dict):
        """Prompts confirmation, then downloads update, closes app, installs silently, and auto-relaunches."""
        if getattr(self, "_is_updating_now", False):
            return
        self.prompt_update(update_info)

    def prompt_update(self, update_info: dict):
        if getattr(self, "_is_updating_now", False):
            return
        latest = update_info.get("latest_version", "")
        size_mb = update_info.get("asset_size", 0) / (1024 * 1024)
        notes = update_info.get("release_notes", "").strip()
        if len(notes) > 220:
            notes = notes[:217] + "..."

        is_running = bool(getattr(getattr(self, "bot", None), "is_running", False))
        msg = (
            f"Versi Baru Tersedia: {latest}\n"
            f"Versi Anda Saat Ini: {APP_VERSION}\n"
            f"Ukuran File: {size_mb:.1f} MB\n\n"
        )
        if notes:
            msg += f"Catatan Rilis:\n{notes}\n\n"
        if is_running:
            msg += "⚠️ Makro sedang berjalan dan akan dihentikan otomatis.\n"
        msg += (
            "Apakah Anda ingin mengunduh pembaruan & me-restart aplikasi sekarang?\n"
            "(Klik YES untuk Unduh & Restart, atau NO/Cancel untuk membatalkan. Pengaturan & kalibrasi Anda tetap aman)."
        )

        ans = messagebox.askyesno("Pembaruan Tersedia", msg)
        if ans:
            if getattr(getattr(self, "bot", None), "is_running", False):
                self.stop_macro()
            self.show_toast(f"☁️ Mengunduh update {latest} & siap restart otomatis...", level="info")
            self.start_download_update(update_info)

    def start_download_update(self, update_info: dict):
        latest = update_info.get("latest_version", "")
        url = update_info.get("download_url", "")
        if not url:
            messagebox.showerror("Error", "URL unduhan pembaruan tidak ditemukan.")
            return

        self._is_updating_now = True
        if hasattr(self, "btn_update_pill") and self.btn_update_pill.winfo_exists():
            self.btn_update_pill.configure(state="disabled", text="☁️ Mengunduh...")

        # Modal dialog progres unduh
        dlg = ctk.CTkToplevel(self)
        dlg.title(f"Mengunduh Pembaruan {latest}")
        dlg.geometry("450x185")
        dlg.configure(fg_color="#131822")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()
        self._enable_dark_title_bar(dlg)

        sw = dlg.winfo_screenwidth()
        sh = dlg.winfo_screenheight()
        dlg.geometry(f"450x185+{(sw - 450) // 2}+{(sh - 185) // 2}")

        ctk.CTkLabel(
            dlg,
            text=f"Mengunduh TantraFarmer {latest}...",
            font=("Segoe UI", 13, "bold"),
            text_color="#60A5FA"
        ).pack(pady=(16, 8))

        pbar = ctk.CTkProgressBar(dlg, width=380, height=10, corner_radius=5, fg_color="#1F2937", progress_color="#3B82F6")
        pbar.pack(pady=8)
        pbar.set(0.0)

        lbl_status = ctk.CTkLabel(
            dlg,
            text="Menghubungkan ke server GitHub...",
            font=("Segoe UI", 11),
            text_color="#D1D5DB"
        )
        lbl_status.pack(pady=4)

        is_cancelled = False

        def on_cancel():
            nonlocal is_cancelled
            is_cancelled = True
            self._is_updating_now = False
            if hasattr(self, "btn_update_pill") and self.btn_update_pill.winfo_exists():
                lat = getattr(self, "_latest_available_version", "")
                pill_txt = f"☁️ {lat}" if getattr(self, "is_compact_mode", False) else f"☁️ Update {lat}"
                self.btn_update_pill.configure(state="normal", text=pill_txt)
            dlg.destroy()

        btn_cancel = self._make_obsidian_btn(dlg, "Batal", command=on_cancel, variant="secondary", height=28, width=90, font_size=10, bold=False)
        btn_cancel.pack(pady=(8, 0))

        def _download_thread():
            try:
                def progress_cb(dl, total):
                    if is_cancelled:
                        return
                    pct = int((dl / total) * 100) if total > 0 else 0
                    dl_mb = dl / (1024 * 1024)
                    tot_mb = total / (1024 * 1024)

                    def update_ui():
                        if dlg.winfo_exists():
                            pbar.set(max(0.0, min(1.0, pct / 100.0)))
                            lbl_status.configure(text=f"{dl_mb:.1f} MB / {tot_mb:.1f} MB ({pct}%)")

                    dlg.after(0, update_ui)

                target_dir = Path(tempfile.gettempdir()) / "TantraFarmer_update"
                new_file = download_update(url, target_dir, progress_callback=progress_cb, cancel_flag=lambda: is_cancelled)

                if is_cancelled:
                    return

                def on_done():
                    if dlg.winfo_exists():
                        lbl_status.configure(text="✓ Unduhan selesai! Menerapkan pembaruan & restart...", text_color="#10B981")
                        btn_cancel.configure(state="disabled")
                        dlg.after(600, lambda: apply_update_and_restart(new_file))

                dlg.after(0, on_done)
            except InterruptedError:
                pass
            except Exception as e:
                def on_err():
                    self._is_updating_now = False
                    if hasattr(self, "btn_update_pill") and self.btn_update_pill.winfo_exists():
                        lat = getattr(self, "_latest_available_version", "")
                        pill_txt = f"☁️ {lat}" if getattr(self, "is_compact_mode", False) else f"☁️ Update {lat}"
                        self.btn_update_pill.configure(state="normal", text=pill_txt)
                    if dlg.winfo_exists():
                        dlg.destroy()
                    messagebox.showerror("Gagal Update", f"Error saat mengunduh pembaruan: {e}")

                dlg.after(0, on_err)

        threading.Thread(target=_download_thread, daemon=True).start()


if __name__ == "__main__":
    import traceback
    try:
        app = FarmerGUI()
        app.mainloop()
    except Exception as e:
        with open("crash.log", "w", encoding="utf-8") as f:
            traceback.print_exc(file=f)
        try:
            import tkinter as tk
            from tkinter import messagebox
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror(
                "Tantra Farmer - Error",
                f"Aplikasi gagal dimulai:\n\n{traceback.format_exc()}\n\nDetail error telah dicatat di file crash.log"
            )
        except Exception:
            pass
