"""Auto Receive Trade tab builder & exchange item list UI (Issue #49)."""

from pathlib import Path
import tkinter as tk
import customtkinter as ctk
from PIL import Image


def build_trade_tab(app):
    """Builds the Auto Receive Trade configuration, template/coord calibration, and exchange item list tab."""
    _, container = app._make_scroll_page(app.tab_trade)

    t_cfg = app.config.get("auto_trade", {}) or {}
    wrap_val = 380 if app.is_compact_mode else 720
    desc_compact = (
        "Alur Auto Receive Trade Event GM:\n"
        "• Standby + buff berkala agar karakter tidak duduk.\n"
        "• Klik OK popup trade -> taruh item (jika Mode Tukar) -> klik TRADE -> klik OK 'Confirm the trade?'."
    )
    desc_normal = (
        "Cara Kerja Auto Receive Trade (Event Trading GM):\n"
        "• Mode 1 (Terima Item Saja): Standby + skill buff anti-duduk (misal tiap 20s) -> "
        "klik OK saat popup '<Nama> requested a trade' muncul -> klik TRADE kanan -> klik OK saat 'Confirm the trade?' muncul.\n"
        "• Mode 2 (Tukar Item Event): Saat jendela Trade terbuka, memilih item pertukaran dari Inventory "
        "sesuai daftar prioritas sebelum klik TRADE & konfirmasi OK."
    )

    _, cfg_inner, _ = app._make_obsidian_card(
        container, "🤝 AUTO RECEIVE TRADE (EVENT GM)", title_color="#60A5FA", bottom_pad=8
    )

    desc = ctk.CTkLabel(
        cfg_inner,
        text=desc_compact if app.is_compact_mode else desc_normal,
        font=("Segoe UI", 11),
        text_color="#9CA3AF",
        anchor=tk.W,
        justify=tk.LEFT,
        wraplength=wrap_val
    )
    desc.pack(fill=tk.X, pady=(0, 8))
    app._responsive_labels.append((desc, desc_compact, desc_normal))

    mode_row = ctk.CTkFrame(cfg_inner, fg_color="transparent")
    mode_row.pack(fill=tk.X, pady=(0, 8))
    ctk.CTkLabel(mode_row, text="Mode Trade:", font=("Segoe UI", 10, "bold"), text_color="#E5E7EB").pack(
        side=tk.LEFT, padx=(0, 8)
    )
    cur_mode = str(t_cfg.get("mode", "receive_only") or "receive_only").lower()
    mode_label = "Tukar Item Event" if cur_mode == "exchange_item" else "Terima Item Saja"
    app.var_trade_mode = tk.StringVar(value=mode_label)
    app.seg_trade_mode = ctk.CTkSegmentedButton(
        mode_row,
        values=["Terima Item Saja", "Tukar Item Event"],
        variable=app.var_trade_mode,
        command=lambda _v: app._save_trade_settings(silent=True),
        fg_color="#0E121A",
        selected_color="#3B82F6",
        selected_hover_color="#2563EB",
        unselected_color="#1A2230",
        unselected_hover_color="#242F42",
        text_color="#F3F4F6",
        font=("Segoe UI", 10, "bold"),
        height=28
    )
    app.seg_trade_mode.pack(side=tk.LEFT)

    # Anti-sit buff row
    app.var_trade_antisit = tk.BooleanVar(value=bool(t_cfg.get("anti_sit_enabled", True)))
    buff_row = ctk.CTkFrame(cfg_inner, fg_color="transparent")
    buff_row.pack(fill=tk.X, pady=(0, 6))
    app.sw_trade_antisit = app._make_obsidian_switch(
        buff_row,
        variable=app.var_trade_antisit,
        text="Buff Anti-Duduk",
        command=lambda: app._save_trade_settings(silent=True),
        text_color="#F59E0B"
    )
    app.sw_trade_antisit.pack(side=tk.LEFT, padx=(0, 10))

    ctk.CTkLabel(buff_row, text="Key:", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
    app.entry_trade_buff_key = app._make_obsidian_entry(buff_row, width=48, font_color="#60A5FA")
    app.entry_trade_buff_key.insert(0, str(t_cfg.get("buff_key", "1") or "1"))
    app.entry_trade_buff_key.pack(side=tk.LEFT, padx=(4, 10))

    ctk.CTkLabel(buff_row, text="Tiap (s):", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
    app.entry_trade_buff_iv = app._make_obsidian_entry(buff_row, width=52, font_color="#34D399")
    app.entry_trade_buff_iv.insert(0, str(t_cfg.get("buff_interval_sec", 20.0) or 20.0))
    app.entry_trade_buff_iv.pack(side=tk.LEFT, padx=(4, 0))

    app.var_trade_continuous = tk.BooleanVar(value=bool(t_cfg.get("continuous_loop", True)))
    loop_row = ctk.CTkFrame(cfg_inner, fg_color="transparent")
    loop_row.pack(fill=tk.X, pady=(0, 8))
    app.sw_trade_continuous = app._make_obsidian_switch(
        loop_row,
        variable=app.var_trade_continuous,
        text="Standby Berkelanjutan (Ulangi setelah Trade selesai)",
        command=lambda: app._save_trade_settings(silent=True),
        text_color="#D1D5DB"
    )
    app.sw_trade_continuous.pack(side=tk.LEFT)

    quick_row = ctk.CTkFrame(cfg_inner, fg_color="transparent")
    quick_row.pack(fill=tk.X)
    app._make_obsidian_btn(
        quick_row, "💾 Simpan", command=app._save_trade_settings,
        variant="primary", height=30, width=96, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 8))
    app._make_obsidian_btn(
        quick_row, "🤝 Jalankan Auto Trade", command=lambda: app.run_specific_task("auto_trade"),
        variant="success", height=30, font_size=10
    ).pack(side=tk.LEFT, fill=tk.X, expand=True)

    # 2. Calibration & Detection Card
    _, cal_inner, _ = app._make_obsidian_card(
        container, "🎯 KALIBRASI TOMBOL & DETEKSI TRADE", title_color="#F59E0B", bottom_pad=8
    )

    ok_tpl_exists = (app.config.templates_dir / "trade_popup_ok.png").exists()
    ox, oy = int(t_cfg.get("ok_btn_x", 0) or 0), int(t_cfg.get("ok_btn_y", 0) or 0)
    ok_status_txt = (
        f"Popup OK: {'Template Custom' if ok_tpl_exists else 'Template Message Bawaan'}"
        f"{f' | ({ox}, {oy})' if (ox > 0 and oy > 0) else ''}"
    )
    app.lbl_trade_ok_status = ctk.CTkLabel(
        cal_inner, text=ok_status_txt, font=("Consolas", 10), text_color="#9CA3AF", anchor=tk.W
    )
    app.lbl_trade_ok_status.pack(fill=tk.X, pady=(0, 4))

    ok_btns = ctk.CTkFrame(cal_inner, fg_color="transparent")
    ok_btns.pack(fill=tk.X, pady=(0, 8))
    app._make_obsidian_btn(
        ok_btns, "📷 Tangkap Popup OK",
        command=lambda: app._capture_trade_template("trade_popup_ok.png", "Tombol OK pada Popup Trade"),
        variant="primary", height=28, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6), fill=tk.X, expand=True)
    app._make_obsidian_btn(
        ok_btns, "🎯 Koord OK",
        command=lambda: app._calibrate_trade_coord("ok_btn_x", "ok_btn_y", "Tombol OK Trade"),
        variant="secondary", height=28, font_size=10
    ).pack(side=tk.LEFT, fill=tk.X, expand=True)

    tr_tpl_exists = (app.config.templates_dir / "btn_trade.png").exists()
    tx, ty = int(t_cfg.get("trade_btn_x", 0) or 0), int(t_cfg.get("trade_btn_y", 0) or 0)
    tr_status_txt = (
        f"Tombol TRADE: {'Template Siap' if tr_tpl_exists else 'Belum Tangkap Template'}"
        f"{f' | ({tx}, {ty})' if (tx > 0 and ty > 0) else ''}"
    )
    app.lbl_trade_btn_status = ctk.CTkLabel(
        cal_inner, text=tr_status_txt, font=("Consolas", 10),
        text_color="#34D399" if (tr_tpl_exists or (tx > 0 and ty > 0)) else "#F87171", anchor=tk.W
    )
    app.lbl_trade_btn_status.pack(fill=tk.X, pady=(0, 4))

    tr_btns = ctk.CTkFrame(cal_inner, fg_color="transparent")
    tr_btns.pack(fill=tk.X, pady=(0, 8))
    app._make_obsidian_btn(
        tr_btns, "📷 Tangkap TRADE",
        command=lambda: app._capture_trade_template("btn_trade.png", "Tombol TRADE di Jendela Trade"),
        variant="primary", height=28, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6), fill=tk.X, expand=True)
    app._make_obsidian_btn(
        tr_btns, "🎯 Koord TRADE",
        command=lambda: app._calibrate_trade_coord("trade_btn_x", "trade_btn_y", "Tombol TRADE"),
        variant="secondary", height=28, font_size=10
    ).pack(side=tk.LEFT, fill=tk.X, expand=True)

    # Exchange options row (always left-click item inside Inventory)
    ex_row = ctk.CTkFrame(cal_inner, fg_color="transparent")
    ex_row.pack(fill=tk.X)
    ctk.CTkLabel(
        ex_row, text="Item Tukar (Klik Kiri Tas) • Maks:", font=("Segoe UI", 10), text_color="#9CA3AF"
    ).pack(side=tk.LEFT)
    app.entry_trade_max_items = app._make_obsidian_entry(ex_row, width=42, font_color="#F59E0B")
    app.entry_trade_max_items.insert(0, str(max(1, int(t_cfg.get("items_per_trade", 1) or 1))))
    app.entry_trade_max_items.pack(side=tk.LEFT, padx=(6, 10))

    app.var_trade_qty_enter = tk.BooleanVar(value=bool(t_cfg.get("auto_confirm_qty_enter", False)))
    ctk.CTkCheckBox(
        ex_row, text="Tekan Enter (Item Qty)", variable=app.var_trade_qty_enter,
        command=lambda: app._save_trade_settings(silent=True),
        font=("Segoe UI", 10), text_color="#D1D5DB", checkbox_width=16, checkbox_height=16
    ).pack(side=tk.LEFT)

    # 3. Exchange Item List Card
    _, list_inner, app.lbl_trade_card_title = app._make_obsidian_card(
        container, "🎒 Daftar Item Tukar Trade (0 Aktif)", title_color="#10B981", fill=tk.BOTH, expand=True, bottom_pad=4
    )

    btn_bar = ctk.CTkFrame(list_inner, fg_color="transparent")
    btn_bar.pack(fill=tk.X, pady=(0, 8))
    app._make_obsidian_btn(
        btn_bar, "📷 Item Tas", command=lambda: app.crop_icon_dialog(target="trade_items"),
        variant="primary", height=30, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        btn_bar, "➕ Gambar", command=lambda: app.add_whitelist_icon(target="trade_items"),
        variant="secondary", height=30, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        btn_bar, "🔄 Refresh", command=app._refresh_trade_items_view,
        variant="secondary", height=30, font_size=10, bold=False
    ).pack(side=tk.LEFT)

    app.trade_items_frame = ctk.CTkFrame(
        list_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937"
    )
    app.trade_items_frame.pack(fill=tk.BOTH, expand=True)

    refresh_trade_items_view(app)


def refresh_trade_items_view(app):
    """Renders ordered Trade exchange items with enable switch and priority controls."""
    if not hasattr(app, "trade_items_frame"):
        return
    for w in app.trade_items_frame.winfo_children():
        w.destroy()

    icons = app._get_ordered_blacklist_icons("auto_trade", app.config.trade_items_dir)
    t_cfg = app.config.get("auto_trade", {}) or {}
    items_meta = t_cfg.get("items", {}) or {}
    active_cnt = sum(1 for p in icons if bool(items_meta.get(p.name, {}).get("enabled", True)))

    if hasattr(app, "lbl_trade_card_title"):
        app.lbl_trade_card_title.configure(text=f"🎒 Daftar Item Tukar Trade ({active_cnt}/{len(icons)} Aktif)")

    if not icons:
        ctk.CTkLabel(
            app.trade_items_frame,
            text="Belum ada item pertukaran Trade.\nKhusus Mode 'Tukar Item Event', klik '📷 Item Tas' untuk menambahkan ikon item yang diminta GM.",
            text_color="#9CA3AF",
            font=("Segoe UI", 11),
            wraplength=360 if app.is_compact_mode else 620
        ).pack(pady=24, padx=10)
        return

    list_scroll = ctk.CTkScrollableFrame(
        app.trade_items_frame,
        fg_color="transparent",
        height=220,
        scrollbar_button_color="#1F2937",
        scrollbar_button_hover_color="#374151"
    )
    list_scroll.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
    app._stabilize_scrollable_frame(list_scroll)

    app._trade_item_images = []
    app._trade_item_vars = []
    total = len(icons)

    for idx, p in enumerate(icons):
        is_enabled = bool(items_meta.get(p.name, {}).get("enabled", True))
        row = ctk.CTkFrame(list_scroll, fg_color="#161C28", corner_radius=7, border_width=1, border_color="#1F2937")
        row.pack(fill=tk.X, padx=4, pady=3)
        rpad = ctk.CTkFrame(row, fg_color="transparent")
        rpad.pack(fill=tk.X, padx=8, pady=6)

        var_en = tk.BooleanVar(value=is_enabled)
        app._trade_item_vars.append(var_en)
        sw_holder = ctk.CTkFrame(rpad, fg_color="transparent")
        sw_holder.pack(side=tk.LEFT, padx=(0, 4))

        try:
            pil_img = Image.open(p)
            ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(30, 30))
            app._trade_item_images.append(ctk_img)
            ctk.CTkLabel(rpad, image=ctk_img, text="").pack(side=tk.LEFT, padx=(0, 8))
        except Exception:
            pass

        app._make_obsidian_btn(
            rpad, "Hapus", command=lambda path=p: app._delete_trade_item(path),
            variant="secondary", height=26, width=46, font_size=10, bold=False
        ).pack(side=tk.RIGHT)

        btn_down = app._make_obsidian_btn(
            rpad, "▼", command=lambda fn=p.name: app._move_trade_item(fn, "down"),
            variant="secondary", height=26, width=22, font_size=10, bold=True
        )
        if idx == total - 1:
            btn_down.configure(state="disabled")
        btn_down.pack(side=tk.RIGHT, padx=(0, 2))

        btn_up = app._make_obsidian_btn(
            rpad, "▲", command=lambda fn=p.name: app._move_trade_item(fn, "up"),
            variant="secondary", height=26, width=22, font_size=10, bold=True
        )
        if idx == 0:
            btn_up.configure(state="disabled")
        btn_up.pack(side=tk.RIGHT, padx=(0, 2))

        btn_top = app._make_obsidian_btn(
            rpad, "Top", command=lambda fn=p.name: app._move_trade_item(fn, "top"),
            variant="secondary", height=26, width=30, font_size=9, bold=True
        )
        if idx == 0:
            btn_top.configure(state="disabled")
        btn_top.pack(side=tk.RIGHT, padx=(0, 4))

        info_col = ctk.CTkFrame(rpad, fg_color="transparent")
        info_col.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        ctk.CTkLabel(
            info_col,
            text=f"{idx + 1}. {p.stem}",
            font=("Segoe UI", 11, "bold"),
            text_color="#F3F4F6" if is_enabled else "#9CA3AF",
            anchor="w"
        ).pack(anchor="w")

        bwrap = ctk.CTkFrame(info_col, fg_color="#0D2F26" if is_enabled else "#1F2937", corner_radius=5)
        bwrap.pack(anchor="w", pady=(3, 0))
        ctk.CTkLabel(
            bwrap,
            text="Aktif • Siap Tukar" if is_enabled else "Nonaktif • Skip",
            font=("Segoe UI", 9, "bold"),
            fg_color="transparent",
            text_color="#34D399" if is_enabled else "#9CA3AF",
            height=16
        ).pack(padx=8, pady=2)

        sw = app._make_obsidian_switch(
            sw_holder, variable=var_en, text="",
            command=lambda fn=p.name, v=var_en: app._toggle_trade_item(fn, v)
        )
        sw.configure(width=40)
        sw.pack()
