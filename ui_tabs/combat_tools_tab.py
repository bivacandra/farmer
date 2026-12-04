"""Repair Durability & Auto Expand Arrow tab builder (Issues #38, #39, #42)."""

import tkinter as tk
import customtkinter as ctk
from PIL import Image


def build_combat_tools_tab(app):
    """Builds the Repair & Arrow maintenance tab."""
    _, container = app._make_scroll_page(app.tab_tools)

    dur_cfg = app.config.get("durability_guard", {}) or {}
    arr_cfg = app.config.get("arrow_expand", {}) or {}
    valid_keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "e", "r", "f",
                  "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10"]

    # 0. Shared Interval Card (Repair & Arrow run together in 1 Inventory open)
    _, iv_inner, _ = app._make_obsidian_card(
        container, "⏱️ INTERVAL CEK BERSAMA (REPAIR & ARROW)", title_color="#60A5FA", bottom_pad=8
    )
    iv_row = ctk.CTkFrame(iv_inner, fg_color="transparent")
    iv_row.pack(fill=tk.X)
    ctk.CTkLabel(iv_row, text="Interval Cek (dtk):", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
    shared_iv = dur_cfg.get("check_interval_sec", arr_cfg.get("check_interval_sec", 60.0))
    app.entry_tools_interval = app._make_obsidian_entry(iv_row, width=60, font_color="#60A5FA")
    app.entry_tools_interval.insert(0, str(shared_iv))
    app.entry_tools_interval.pack(side=tk.LEFT, padx=(6, 10))
    app._make_obsidian_btn(
        iv_row, "💾 Simpan", command=app._save_combat_tools_settings,
        variant="success", height=26, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 10))
    ctk.CTkLabel(
        iv_row,
        text="Repair & Arrow memakai interval sama (1x buka Inventory).",
        font=("Segoe UI", 10),
        text_color="#9CA3AF"
    ).pack(side=tk.LEFT)

    # 1. Auto Repair Durability Card (#38)
    _, dur_inner, _ = app._make_obsidian_card(
        container, "🔧 AUTO REPAIR DURABILITY SENJATA", title_color="#F59E0B", bottom_pad=8
    )

    app.var_durability_enabled = tk.BooleanVar(value=bool(dur_cfg.get("enabled", False)))
    sw_d_row = ctk.CTkFrame(dur_inner, fg_color="transparent")
    sw_d_row.pack(fill=tk.X, pady=(0, 6))
    app.sw_durability_enabled = app._make_obsidian_switch(
        sw_d_row,
        variable=app.var_durability_enabled,
        text="🔧 Aktifkan Auto Repair Durability (Hunt / Skill / Guard / Repair & Arrow)",
        command=app._save_combat_tools_settings,
        text_color="#F59E0B"
    )
    app.sw_durability_enabled.pack(side=tk.LEFT)

    dur_param = ctk.CTkFrame(dur_inner, fg_color="transparent")
    dur_param.pack(fill=tk.X, pady=(0, 6))

    ctk.CTkLabel(dur_param, text="Batas (<=):", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
    app.entry_dur_threshold = app._make_obsidian_entry(dur_param, width=48, font_color="#FCA5A5")
    app.entry_dur_threshold.insert(0, str(dur_cfg.get("threshold", 5)))
    app.entry_dur_threshold.pack(side=tk.LEFT, padx=(4, 10))

    ctk.CTkLabel(dur_param, text="Key Repair:", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
    app.combo_dur_key = app._make_obsidian_combo(dur_param, valid_keys, width=68)
    cur_rk = str(dur_cfg.get("repair_key", "8")).lower()
    app.combo_dur_key.set(cur_rk if cur_rk in valid_keys else "8")
    app.combo_dur_key.pack(side=tk.LEFT, padx=(4, 0))

    dur_coord = ctk.CTkFrame(dur_inner, fg_color="transparent")
    dur_coord.pack(fill=tk.X, pady=(0, 6))
    wx = int(dur_cfg.get("weapon_x", 0) or 0)
    wy = int(dur_cfg.get("weapon_y", 0) or 0)
    app.lbl_dur_weapon_pos = ctk.CTkLabel(
        dur_coord,
        text=f"Slot Senjata: ({wx}, {wy})" if (wx > 0 and wy > 0) else "Slot Senjata: Auto (Relatif Inventory)",
        font=("Consolas", 10),
        text_color="#9CA3AF"
    )
    app.lbl_dur_weapon_pos.pack(side=tk.LEFT, padx=(0, 12))

    tb = dur_cfg.get("tooltip_box", {}) or {}
    tw, th = int(tb.get("w", 0) or 0), int(tb.get("h", 0) or 0)
    tx, ty = int(tb.get("x", 0) or 0), int(tb.get("y", 0) or 0)
    app.lbl_dur_tooltip_pos = ctk.CTkLabel(
        dur_coord,
        text=f"Tooltip: ({tx},{ty} {tw}x{th})" if (tw > 10 and th > 10) else "Tooltip: Auto (Dalam Inventory)",
        font=("Consolas", 10),
        text_color="#9CA3AF"
    )
    app.lbl_dur_tooltip_pos.pack(side=tk.LEFT)

    dur_btns = ctk.CTkFrame(dur_inner, fg_color="transparent")
    dur_btns.pack(fill=tk.X, pady=(0, 4))
    app._make_obsidian_btn(
        dur_btns, "🎯 Kalibrasi Senjata", command=app._calibrate_weapon_slot,
        variant="secondary", height=28, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        dur_btns, "📐 Area Tooltip", command=app._calibrate_weapon_tooltip_box,
        variant="secondary", height=28, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        dur_btns, "🔧 Tes & Repair", command=lambda: app.run_specific_task("check_repair_durability"),
        variant="warning", height=28, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        dur_btns, "💾 Simpan", command=app._save_combat_tools_settings,
        variant="success", height=28, font_size=10
    ).pack(side=tk.LEFT)

    app.lbl_durability_status = ctk.CTkLabel(
        dur_inner,
        text="Status Durability: Standby (Klik 'Tes & Repair' untuk uji pembacaan tooltip)",
        font=("Consolas", 10),
        text_color="#9CA3AF",
        anchor=tk.W
    )
    app.lbl_durability_status.pack(fill=tk.X, pady=(4, 0))

    # 2. Auto Expand Arrow Card (#39)
    _, arr_inner, app.lbl_arrow_card_title = app._make_obsidian_card(
        container, "🏹 AUTO EXPAND ARROW (PACK x3 / x10)", title_color="#10B981", fill=tk.BOTH, expand=True, bottom_pad=4
    )

    app.var_arrow_enabled = tk.BooleanVar(value=bool(arr_cfg.get("enabled", False)))
    sw_a_row = ctk.CTkFrame(arr_inner, fg_color="transparent")
    sw_a_row.pack(fill=tk.X, pady=(0, 6))
    app.sw_arrow_enabled = app._make_obsidian_switch(
        sw_a_row,
        variable=app.var_arrow_enabled,
        text="🏹 Aktifkan Auto Expand Arrow (Klik kanan arrow pack saat slot kosong mencukupi)",
        command=app._save_combat_tools_settings,
        text_color="#10B981"
    )
    app.sw_arrow_enabled.pack(side=tk.LEFT)

    arr_param = ctk.CTkFrame(arr_inner, fg_color="transparent")
    arr_param.pack(fill=tk.X, pady=(0, 8))
    ctk.CTkLabel(arr_param, text="Akurasi Match:", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
    app.entry_arr_thresh = app._make_obsidian_entry(arr_param, width=54, font_color="#34D399")
    app.entry_arr_thresh.insert(0, str(arr_cfg.get("match_threshold", 0.50)))
    app.entry_arr_thresh.pack(side=tk.LEFT, padx=(4, 10))

    app._make_obsidian_btn(
        arr_param, "💾 Simpan", command=app._save_combat_tools_settings,
        variant="success", height=28, font_size=10
    ).pack(side=tk.LEFT)

    arr_bar = ctk.CTkFrame(arr_inner, fg_color="transparent")
    arr_bar.pack(fill=tk.X, pady=(0, 8))
    app._make_obsidian_btn(
        arr_bar, "📷 Item Tas", command=lambda: app.crop_icon_dialog(target="arrow_packs"),
        variant="primary", height=28, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        arr_bar, "➕ Gambar", command=lambda: app.add_whitelist_icon(target="arrow_packs"),
        variant="secondary", height=28, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        arr_bar, "🏹 Expand Sekarang", command=lambda: app.run_specific_task("expand_arrow"),
        variant="success", height=28, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        arr_bar, "🔄 Refresh", command=app._refresh_arrow_packs_view,
        variant="secondary", height=28, font_size=10, bold=False
    ).pack(side=tk.LEFT)

    app.arrow_packs_frame = ctk.CTkFrame(
        arr_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937"
    )
    app.arrow_packs_frame.pack(fill=tk.BOTH, expand=True)

    refresh_arrow_packs_view(app)


def refresh_arrow_packs_view(app):
    """Refreshes the registered Arrow Pack icon list."""
    if not hasattr(app, "arrow_packs_frame"):
        return
    for w in app.arrow_packs_frame.winfo_children():
        w.destroy()

    icons = app._get_ordered_blacklist_icons("arrow_expand", app.config.arrow_packs_dir)
    arr_cfg = app.config.get("arrow_expand", {}) or {}
    items_meta = arr_cfg.get("items", {}) or {}
    active_cnt = sum(1 for p in icons if bool(items_meta.get(p.name, {}).get("enabled", True)))

    if hasattr(app, "lbl_arrow_card_title"):
        app.lbl_arrow_card_title.configure(text=f"🏹 Daftar Arrow Pack ({active_cnt}/{len(icons)} Aktif)")

    if not icons:
        ctk.CTkLabel(
            app.arrow_packs_frame,
            text="Belum ada ikon arrow pack.\nKlik '📷 Item Tas' atau '➕ Gambar' untuk mendaftarkan.",
            text_color="#9CA3AF",
            font=("Segoe UI", 11)
        ).pack(pady=24, padx=10)
        return

    list_scroll = ctk.CTkScrollableFrame(
        app.arrow_packs_frame,
        fg_color="transparent",
        height=190,
        scrollbar_button_color="#1F2937",
        scrollbar_button_hover_color="#374151"
    )
    list_scroll.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
    app._stabilize_scrollable_frame(list_scroll)

    app._arrow_pack_images = []
    app._arrow_pack_vars = []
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
        app._arrow_pack_vars.append(var_en)
        sw_holder = ctk.CTkFrame(rpad, fg_color="transparent")
        sw_holder.pack(side=tk.LEFT, padx=(0, 4))

        try:
            pil_img = Image.open(p)
            ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(30, 30))
            app._arrow_pack_images.append(ctk_img)
            ctk.CTkLabel(rpad, image=ctk_img, text="").pack(side=tk.LEFT, padx=(0, 8))
        except Exception:
            pass

        app._make_obsidian_btn(
            rpad, "Hapus", command=lambda path=p: app._delete_arrow_pack(path),
            variant="secondary", height=26, width=46, font_size=10, bold=False
        ).pack(side=tk.RIGHT)

        btn_down = app._make_obsidian_btn(
            rpad, "▼", command=lambda fn=p.name: app._move_arrow_pack(fn, "down"),
            variant="secondary", height=26, width=22, font_size=10, bold=True
        )
        if idx == total - 1:
            btn_down.configure(state="disabled")
        btn_down.pack(side=tk.RIGHT, padx=(0, 2))

        btn_up = app._make_obsidian_btn(
            rpad, "▲", command=lambda fn=p.name: app._move_arrow_pack(fn, "up"),
            variant="secondary", height=26, width=22, font_size=10, bold=True
        )
        if idx == 0:
            btn_up.configure(state="disabled")
        btn_up.pack(side=tk.RIGHT, padx=(0, 2))

        btn_top = app._make_obsidian_btn(
            rpad, "Top", command=lambda fn=p.name: app._move_arrow_pack(fn, "top"),
            variant="secondary", height=26, width=30, font_size=9, bold=True
        )
        if idx == 0:
            btn_top.configure(state="disabled")
        btn_top.pack(side=tk.RIGHT, padx=(0, 2))

        app._make_obsidian_btn(
            rpad, f"Isi:{pack_size}", command=lambda fn=p.name: app._toggle_arrow_pack_size(fn),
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

        sw = app._make_obsidian_switch(
            sw_holder, variable=var_en, text="",
            command=lambda fn=p.name, v=var_en: app._toggle_arrow_pack(fn, v)
        )
        sw.configure(width=40)
        sw.pack()
