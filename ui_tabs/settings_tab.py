"""Settings & Profile lazy-loaded tab builder (Issue #42)."""

import webbrowser
import tkinter as tk
import customtkinter as ctk
from config import APP_VERSION


def build_settings_tab(app):
    """Builds Settings tab (Speed/Hotkeys, Delays, Backup/Security/Info)."""
    wrap_val = 360 if app.is_compact_mode else 660

    settings_tabs = ctk.CTkTabview(
        app.tab_settings,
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

    _, gen_container = app._make_scroll_page(t_general)
    _, param_container = app._make_scroll_page(t_params)
    _, prof_container = app._make_scroll_page(t_profile)

    # SUB-TAB 1: KECEPATAN, LOW-SPEC & GLOBAL SHORTCUTS
    _, speed_inner, _ = app._make_obsidian_card(
        gen_container, "⚡ KECEPATAN MOUSE & PEMINDAHAN ITEM", title_color="#60A5FA", bottom_pad=8
    )

    desc_sp_c = "Geser kiri untuk pelan (stabil), atau kanan hingga 10x lebih cepat:"
    desc_sp_n = "Geser ke kiri untuk pergerakan pelan (stabil), atau ke kanan untuk kecepatan maksimal (hingga 10x lebih cepat):"
    lbl_sp_desc = ctk.CTkLabel(
        speed_inner,
        text=desc_sp_c if app.is_compact_mode else desc_sp_n,
        text_color="#9CA3AF",
        font=("Segoe UI", 10),
        anchor=tk.W,
        justify=tk.LEFT,
        wraplength=wrap_val
    )
    lbl_sp_desc.pack(fill=tk.X, pady=(0, 6))
    app._responsive_labels.append((lbl_sp_desc, desc_sp_c, desc_sp_n))

    slider_frame = ctk.CTkFrame(speed_inner, fg_color="#131822")
    slider_frame.pack(fill=tk.X, pady=2)

    ctk.CTkLabel(slider_frame, text="🐢 Pelan", font=("Segoe UI", 10, "bold"), text_color="#9CA3AF").pack(side=tk.LEFT, padx=(0, 8))

    cur_sp = int(app.config.get("delays", "speed_level", 5))
    app.speed_scale = ctk.CTkSlider(
        slider_frame,
        from_=1,
        to=10,
        number_of_steps=9,
        fg_color="#1F2937",
        progress_color="#3B82F6",
        button_color="#60A5FA",
        button_hover_color="#93C5FD",
        height=18,
        command=app._on_speed_slider_change
    )
    app.speed_scale.set(cur_sp)
    app.speed_scale.pack(side=tk.LEFT, fill=tk.X, expand=True)

    ctk.CTkLabel(slider_frame, text="⚡ 10x", font=("Segoe UI", 10, "bold"), text_color="#10B981").pack(side=tk.LEFT, padx=(8, 0))

    app.speed_status_lbl = ctk.CTkLabel(
        speed_inner,
        text="",
        text_color="#10B981",
        font=("Segoe UI", 10, "bold"),
        anchor=tk.W,
        justify=tk.LEFT,
        wraplength=wrap_val
    )
    app.speed_status_lbl.pack(fill=tk.X, pady=(6, 0))
    app._update_speed_label(cur_sp)

    _, low_inner, _ = app._make_obsidian_card(
        gen_container, "🐢 MODE HEMAT DAYA (LOW-SPEC PC)", title_color="#F59E0B", bottom_pad=8
    )

    app.var_low_spec_mode = tk.BooleanVar(value=bool(app.config.get("auto_nav", "low_spec_mode", False)))
    low_row = ctk.CTkFrame(low_inner, fg_color="#131822")
    low_row.pack(fill=tk.X, pady=2)
    app.sw_low_spec = app._make_obsidian_switch(
        low_row, variable=app.var_low_spec_mode, text="", command=app._on_toggle_low_spec_mode
    )
    app.sw_low_spec.configure(width=44)
    app.sw_low_spec.pack(side=tk.LEFT, padx=(0, 8), anchor=tk.N)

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
        text=lbl_low_c if app.is_compact_mode else lbl_low_n,
        text_color="#D1D5DB",
        font=("Segoe UI", 10),
        anchor=tk.W,
        justify=tk.LEFT,
        wraplength=310 if app.is_compact_mode else 620
    )
    lbl_low.pack(side=tk.LEFT, fill=tk.X, expand=True)
    app._responsive_labels.append((lbl_low, lbl_low_c, lbl_low_n))

    _, hk_inner, _ = app._make_obsidian_card(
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

    app.hk_entries = {}
    for idx, (label_text, hk_key, def_val) in enumerate(hk_fields):
        ctk.CTkLabel(
            hk_grid, text=label_text, text_color="#D1D5DB", font=("Segoe UI", 10), anchor=tk.W
        ).grid(row=idx, column=0, sticky=tk.W, pady=2, padx=(0, 10))
        cur_val = app.config.get("hotkeys", hk_key, def_val)
        e = app._make_obsidian_entry(hk_grid, width=108, font_color="#79C0FF")
        e.configure(height=24)
        e.insert(0, str(cur_val))
        e.grid(row=idx, column=1, sticky=tk.E, pady=2)
        app.hk_entries[hk_key] = e

    app._make_obsidian_btn(
        gen_container, "💾 Simpan Pengaturan", command=app.save_settings, variant="success", height=34, width=210
    ).pack(anchor=tk.W, pady=(2, 6))

    # SUB-TAB 2: PARAMETER DELAY & THRESHOLD
    _, adv_inner, _ = app._make_obsidian_card(
        param_container, "⚙️ PARAMETER DELAY, THRESHOLD & NAVIGASI", title_color="#9CA3AF", bottom_pad=8
    )

    grid = ctk.CTkFrame(adv_inner, fg_color="#131822")
    grid.pack(fill=tk.X, pady=2)
    grid.columnconfigure(0, weight=1)

    app.entries = {}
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
        val = app.config.get(sec, key)
        if val is None and key in ("storage_blacklist_match_threshold", "storage_withdraw_blacklist_match_threshold"):
            val = app.config.get("rules", "sell_whitelist_match_threshold", 0.50)
        if val is None and key == "match_threshold":
            val = 0.70
        if val is None and key == "sell_wait_timeout_sec":
            val = 2.0
        if val is None and key == "sell_post_delay_sec":
            val = 0.35
        e = app._make_obsidian_entry(grid, width=96, font_color="#79C0FF")
        e.configure(height=24)
        e.insert(0, str(val))
        e.grid(row=i, column=1, sticky=tk.E, pady=2)
        app.entries[(sec, key)] = e

    app._make_obsidian_btn(
        param_container, "💾 Simpan Parameter", command=app.save_settings, variant="success", height=34, width=210
    ).pack(anchor=tk.W, pady=(2, 6))

    # SUB-TAB 3: PROFIL, KEAMANAN & INFO APLIKASI
    _, bak_inner, _ = app._make_obsidian_card(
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
    app._make_obsidian_btn(
        bak_row, "📦 Ekspor Profil (.zip)", command=app._export_profile_zip, variant="primary", height=30, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 8))
    app._make_obsidian_btn(
        bak_row, "📥 Impor Profil (.zip)", command=app._import_profile_zip, variant="warning", height=30, font_size=10
    ).pack(side=tk.LEFT)

    _, sec_inner, _ = app._make_obsidian_card(
        prof_container, "🔐 KEAMANAN & GANTI PASSWORD AKSES", title_color="#F59E0B", bottom_pad=8
    )

    sec_grid = ctk.CTkFrame(sec_inner, fg_color="#131822")
    sec_grid.pack(anchor=tk.W)

    ctk.CTkLabel(sec_grid, text="Password Baru:", text_color="#D1D5DB", font=("Segoe UI", 10)).grid(row=0, column=0, sticky=tk.W, pady=4, padx=(0, 10))
    app.entry_new_pwd = app._make_obsidian_entry(sec_grid, width=180, show="●", font_color="#FFFFFF", mono=False)
    app.entry_new_pwd.grid(row=0, column=1, sticky=tk.W, pady=4)

    ctk.CTkLabel(sec_grid, text="Konfirmasi Password:", text_color="#D1D5DB", font=("Segoe UI", 10)).grid(row=1, column=0, sticky=tk.W, pady=4, padx=(0, 10))
    app.entry_confirm_pwd = app._make_obsidian_entry(sec_grid, width=180, show="●", font_color="#FFFFFF", mono=False)
    app.entry_confirm_pwd.grid(row=1, column=1, sticky=tk.W, pady=4)

    app._make_obsidian_btn(
        sec_inner, "🔑 Ubah Password", command=app._change_password, variant="secondary", height=30, width=165
    ).pack(anchor=tk.W, pady=(8, 0))

    _, info_inner, _ = app._make_obsidian_card(
        prof_container, f"ℹ️ INFORMASI APLIKASI ({APP_VERSION})", title_color="#60A5FA", bottom_pad=4
    )

    start_k = app.config.get("hotkeys", "start", "f11").upper()
    pause_k = app.config.get("hotkeys", "pause", "f6").upper()
    stop_k = app.config.get("hotkeys", "stop", "f12").upper()
    loop_k = app.config.get("hotkeys", "auto_loop", "f7").upper()
    s2i_k = app.config.get("hotkeys", "storage_to_inv", "f9").upper()
    i2n_k = app.config.get("hotkeys", "inv_to_merchant", "f10").upper()
    i2s_k = app.config.get("hotkeys", "inv_to_storage", "f8").upper()

    info_text = (
        f"TantraFarmer Macro Versi: {APP_VERSION}\n"
        f"Daftar Global Shortcut Aktif:\n"
        f"  • [{start_k}] : Jalankan Macro (Mode di Dashboard)\n"
        f"  • [{pause_k}]  : Jeda / Lanjutkan Macro\n"
        f"  • [{stop_k}] : Hentikan / Stop Macro\n"
        f"  • [{loop_k}]  : Full Auto Loop (Gudang <-> NPC)\n"
        f"  • [{s2i_k}]  : Tarik Storage -> Tas\n"
        f"  • [{i2n_k}] : Jual Tas -> NPC Merchant\n"
        f"  • [{i2s_k}]  : Simpan Tas -> Gudang"
    )
    app.lbl_info_shortcuts = ctk.CTkLabel(
        info_inner,
        text=info_text,
        text_color="#D1D5DB",
        font=("Consolas", 10),
        anchor=tk.W,
        justify=tk.LEFT,
        wraplength=wrap_val
    )
    app.lbl_info_shortcuts.pack(fill=tk.X)

    btn_info_row = ctk.CTkFrame(info_inner, fg_color="#131822")
    btn_info_row.pack(fill=tk.X, pady=(8, 0))

    app._make_obsidian_btn(
        btn_info_row, "🚧 Tes Popup", command=lambda: app.run_specific_task("dismiss_popup"),
        variant="warning", height=30, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        btn_info_row, "🔄 Cek Update", command=lambda: app._check_update_in_background(silent=False, auto_apply=False),
        variant="success", height=30, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        btn_info_row, "💬 Masukan", command=lambda: webbrowser.open("https://github.com/bivacandra/farmer/issues"),
        variant="primary", height=30, font_size=10
    ).pack(side=tk.LEFT)
