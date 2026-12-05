"""Unified Blacklist & Castle Action Hub + dedicated Filter Popup sub-tab (Issues #43 & #44)."""

import tkinter as tk
import customtkinter as ctk


def build_blacklist_hub_tab(app):
    """Builds unified management tab for Simpan/Tarik/Jual Blacklists, Castle quick actions, and Popup Filter."""
    parent = app.tab_blacklist_hub
    wrap_val = 320 if app.is_compact_mode else 700

    # Top Quick Action Bar — 2x2 Obsidian Shortcut Cards with live hotkey badges (#43)
    top_wrap = ctk.CTkFrame(parent, fg_color="transparent")
    top_wrap.pack(fill=tk.X, padx=10, pady=(8, 4))

    _, qa_inner, _ = app._make_obsidian_card(
        top_wrap, "", padx=10, pady=7, bottom_pad=0
    )
    qa_hdr = ctk.CTkFrame(qa_inner, fg_color="transparent")
    qa_hdr.pack(fill=tk.X, pady=(0, 5))

    ctk.CTkLabel(
        qa_hdr,
        text="⚡ EKSEKUSI CEPAT CASTLE",
        font=("Segoe UI", 11, "bold"),
        text_color="#60A5FA",
        height=18
    ).pack(side=tk.LEFT)

    app._make_obsidian_btn(
        qa_hdr, "🎹 Atur Key", command=app._open_castle_hotkey_editor,
        variant="secondary", height=22, width=82, font_size=9
    ).pack(side=tk.RIGHT)

    qa_row = ctk.CTkFrame(qa_inner, fg_color="transparent")
    qa_row.pack(fill=tk.X)
    qa_row.grid_columnconfigure(0, weight=1, uniform="bhcol")
    qa_row.grid_columnconfigure(1, weight=1, uniform="bhcol")

    i2s_hk = app.config.get("hotkeys", "inv_to_storage", "f8").upper()
    s2i_hk = app.config.get("hotkeys", "storage_to_inv", "f9").upper()
    i2n_hk = app.config.get("hotkeys", "inv_to_merchant", "f10").upper()
    loop_hk = app.config.get("hotkeys", "auto_loop", "f7").upper()

    app.lbl_hub_i2s_hk = app._create_shortcut_card(
        qa_row, 0, 0, "Simpan Gudang", i2s_hk, "#F59E0B", "inv_to_storage",
        font_size=10, grid_padx=(0, 6), grid_pady=(0, 5)
    )
    app.lbl_hub_s2i_hk = app._create_shortcut_card(
        qa_row, 0, 1, "Tarik Gudang", s2i_hk, "#3B82F6", "storage_to_inv",
        font_size=10, grid_padx=(0, 0), grid_pady=(0, 5)
    )
    app.lbl_hub_i2n_hk = app._create_shortcut_card(
        qa_row, 1, 0, "Jual ke NPC", i2n_hk, "#8B5CF6", "inv_to_merchant",
        font_size=10, grid_padx=(0, 6), grid_pady=(0, 0)
    )
    app.lbl_hub_loop_hk = app._create_shortcut_card(
        qa_row, 1, 1, "Full Auto Loop", loop_hk, "#10B981", "auto_storage_merchant_loop",
        font_size=10, grid_padx=(0, 0), grid_pady=(0, 0)
    )

    # Segmented Sub-Tabs for Clean Separation (#43 & #44)
    app.blacklist_subtabs = ctk.CTkTabview(
        parent,
        fg_color="#0B0E14",
        segmented_button_fg_color="#131822",
        segmented_button_selected_color="#1D4ED8",
        segmented_button_selected_hover_color="#2563EB",
        segmented_button_unselected_color="#131822",
        segmented_button_unselected_hover_color="#1F2937",
        text_color="#F3F4F6",
        corner_radius=8
    )
    app.blacklist_subtabs.pack(fill=tk.BOTH, expand=True, padx=10, pady=(2, 8))

    t_simpan = app.blacklist_subtabs.add("📥 Simpan")
    t_tarik = app.blacklist_subtabs.add("📤 Tarik")
    t_jual = app.blacklist_subtabs.add("💰 Jual")
    t_popup = app.blacklist_subtabs.add("🚧 Popup")

    _, simpan_container = app._make_scroll_page(t_simpan, padx=4, pady=4)
    _, tarik_container = app._make_scroll_page(t_tarik, padx=4, pady=4)
    _, jual_container = app._make_scroll_page(t_jual, padx=4, pady=4)
    _, popup_container = app._make_scroll_page(t_popup, padx=4, pady=4)

    # ------------------------------------------------------------------
    # SUB-TAB 1: Blacklist Simpan Gudang (NO Filter Popup mixed in — #44)
    # ------------------------------------------------------------------
    desc_s_c = (
        "Aturan Simpan Gudang:\n"
        "• 🚫 Blacklist: Item di daftar TIDAK dipindahkan (aman di tas).\n"
        "• ⚡ Item Lain: Dipindahkan otomatis ke slot kosong gudang."
    )
    desc_s_n = (
        "Aturan Simpan Gudang (Pindahkan isi Tas ke Gudang):\n"
        "• 🚫 BLACKLIST SIMPAN GUDANG: Item di daftar ini TIDAK AKAN disimpan ke gudang (tetap di tas, misal: Potion, Gear utama).\n"
        "• ⚡ SEMUA ITEM LAIN: Seluruh item selain Blacklist akan langsung disimpan ke slot kosong di gudang."
    )
    _, rule_s_inner, _ = app._make_obsidian_card(simpan_container, bottom_pad=8)
    lbl_desc_s = ctk.CTkLabel(
        rule_s_inner, text=desc_s_c if app.is_compact_mode else desc_s_n,
        font=("Segoe UI", 11), text_color="#9CA3AF", anchor=tk.W, justify=tk.LEFT, wraplength=wrap_val
    )
    lbl_desc_s.pack(fill=tk.X, pady=(0, 8))
    app._responsive_labels.append((lbl_desc_s, desc_s_c, desc_s_n))

    app.var_storage_blacklist_enabled = tk.BooleanVar(
        value=app.config.get("storage_deposit", "blacklist_enabled", True)
    )
    cb1_c = "Aktifkan Blacklist Simpan Gudang (Jangan simpan item blacklist)"
    cb1_n = "Aktifkan Blacklist Simpan Gudang (Jangan pindahkan item yang cocok dengan Ikon Blacklist)"
    sw_row1 = ctk.CTkFrame(rule_s_inner, fg_color="transparent")
    sw_row1.pack(fill=tk.X, pady=(2, 0))
    app.sw_storage_bl = app._make_obsidian_switch(
        sw_row1, variable=app.var_storage_blacklist_enabled, text="", command=app._on_toggle_storage_blacklist
    )
    app.sw_storage_bl.configure(width=44)
    app.sw_storage_bl.pack(side=tk.LEFT, padx=(0, 6))
    lbl_cb1 = ctk.CTkLabel(
        sw_row1, text=cb1_c if app.is_compact_mode else cb1_n,
        text_color="#F3F4F6", font=("Segoe UI", 11, "bold"), anchor=tk.W, justify=tk.LEFT, wraplength=wrap_val
    )
    lbl_cb1.pack(side=tk.LEFT, fill=tk.X, expand=True)
    app._responsive_labels.append((lbl_cb1, cb1_c, cb1_n))

    app.box_storage_frame, bl_inner, app.lbl_storage_card_title = app._make_obsidian_card(
        simpan_container, "🚫 Daftar Blacklist Simpan Gudang (Item Ditinggal di Tas)",
        title_color="#EF4444", fill=tk.BOTH, expand=True, bottom_pad=4
    )
    btn_bar_s = ctk.CTkFrame(bl_inner, fg_color="transparent")
    btn_bar_s.pack(fill=tk.X, pady=(0, 8))
    app._make_obsidian_btn(
        btn_bar_s, "📷 Tangkap Ikon Tas", command=lambda: app.crop_icon_dialog(target="storage_blacklist"),
        variant="primary", height=30, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 8))
    app._make_obsidian_btn(
        btn_bar_s, "🔄 Refresh", command=app.refresh_storage_blacklist_view, variant="secondary", height=30, bold=False
    ).pack(side=tk.LEFT)

    app.storage_blacklist_frame = ctk.CTkFrame(
        bl_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937"
    )
    app.storage_blacklist_frame.pack(fill=tk.BOTH, expand=True)

    # ------------------------------------------------------------------
    # SUB-TAB 2: Blacklist Tarik Gudang
    # ------------------------------------------------------------------
    desc_w_c = (
        "Aturan Tarik Gudang:\n"
        "• 🚫 Blacklist: Item di daftar TIDAK ditarik (tetap di gudang).\n"
        "• ⚡ Item Lain: Ditarik ke tas sampai penuh untuk dijual ke NPC."
    )
    desc_w_n = (
        "Aturan Tarik Gudang (Ambil isi Gudang ke Tas):\n"
        "• 🚫 BLACKLIST TARIK GUDANG: Item di daftar ini TIDAK AKAN ditarik ke tas (tetap aman di gudang, misal: Ore, Potion cadangan, Equip simpanan).\n"
        "• ⚡ SEMUA ITEM LAIN: Seluruh item selain Blacklist akan ditarik ke slot tas kosong sampai tas penuh untuk dijual ke pedagang."
    )
    _, rule_w_inner, _ = app._make_obsidian_card(tarik_container, bottom_pad=8)
    lbl_desc_w = ctk.CTkLabel(
        rule_w_inner, text=desc_w_c if app.is_compact_mode else desc_w_n,
        font=("Segoe UI", 11), text_color="#9CA3AF", anchor=tk.W, justify=tk.LEFT, wraplength=wrap_val
    )
    lbl_desc_w.pack(fill=tk.X, pady=(0, 8))
    app._responsive_labels.append((lbl_desc_w, desc_w_c, desc_w_n))

    app.var_storage_withdraw_blacklist_enabled = tk.BooleanVar(
        value=app.config.get("storage_withdraw", "blacklist_enabled", True)
    )
    cbw_c = "Aktifkan Blacklist Tarik (Jangan tarik item blacklist)"
    cbw_n = "Aktifkan Blacklist Tarik Gudang (Jangan tarik item yang cocok dengan Ikon Blacklist)"
    sw_row_w = ctk.CTkFrame(rule_w_inner, fg_color="transparent")
    sw_row_w.pack(fill=tk.X, pady=(2, 0))
    app.sw_withdraw_bl = app._make_obsidian_switch(
        sw_row_w, variable=app.var_storage_withdraw_blacklist_enabled, text="", command=app._on_toggle_storage_withdraw_blacklist
    )
    app.sw_withdraw_bl.configure(width=44)
    app.sw_withdraw_bl.pack(side=tk.LEFT, padx=(0, 6))
    lbl_w = ctk.CTkLabel(
        sw_row_w, text=cbw_c if app.is_compact_mode else cbw_n,
        text_color="#F3F4F6", font=("Segoe UI", 11, "bold"), anchor=tk.W, justify=tk.LEFT, wraplength=wrap_val
    )
    lbl_w.pack(side=tk.LEFT, fill=tk.X, expand=True)
    app._responsive_labels.append((lbl_w, cbw_c, cbw_n))

    app.box_storage_withdraw_frame, wd_inner, app.lbl_storage_withdraw_title = app._make_obsidian_card(
        tarik_container, "🚫 Daftar Blacklist Tarik Gudang (Item Ditinggal di Gudang)",
        title_color="#EF4444", fill=tk.BOTH, expand=True, bottom_pad=4
    )
    btn_bar_w = ctk.CTkFrame(wd_inner, fg_color="transparent")
    btn_bar_w.pack(fill=tk.X, pady=(0, 8))
    app._make_obsidian_btn(
        btn_bar_w, "📷 Ikon Gudang",
        command=lambda: app.crop_icon_dialog(target="storage_withdraw_blacklist", source_area="storage"),
        variant="primary", height=30, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        btn_bar_w, "📷 Ikon Tas",
        command=lambda: app.crop_icon_dialog(target="storage_withdraw_blacklist", source_area="inventory"),
        variant="secondary", height=30, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        btn_bar_w, "➕ Gambar",
        command=lambda: app.add_whitelist_icon(target="storage_withdraw_blacklist"),
        variant="secondary", height=30
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        btn_bar_w, "🔄 Refresh", command=app.refresh_storage_withdraw_blacklist_view,
        variant="secondary", height=30, bold=False
    ).pack(side=tk.LEFT)

    app.storage_withdraw_blacklist_frame = ctk.CTkFrame(
        wd_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937"
    )
    app.storage_withdraw_blacklist_frame.pack(fill=tk.BOTH, expand=True)

    # ------------------------------------------------------------------
    # SUB-TAB 3: Blacklist Jual Merchant NPC
    # ------------------------------------------------------------------
    desc_m_c = (
        "Aturan Jual ke Merchant NPC:\n"
        "• 🚫 Blacklist: Item di daftar TIDAK dijual (aman di tas).\n"
        "• ⚡ Item Lain: Langsung dijual ke toko NPC."
    )
    desc_m_n = (
        "Daftar item yang TIDAK BOLEH dijual ke Merchant NPC (Blacklist Toko):\n"
        "• 🚫 BLACKLIST JUAL NPC: Item di daftar ini TIDAK AKAN dijual (tetap aman di tas, misal: Potion, Gear utama).\n"
        "• ⚡ SEMUA ITEM LAIN: Seluruh item selain Blacklist akan langsung dijual ke toko dan dikonfirmasi dengan tombol Enter."
    )
    _, rule_m_inner, _ = app._make_obsidian_card(jual_container, bottom_pad=8)
    lbl_desc_m = ctk.CTkLabel(
        rule_m_inner, text=desc_m_c if app.is_compact_mode else desc_m_n,
        font=("Segoe UI", 11), text_color="#9CA3AF", anchor=tk.W, justify=tk.LEFT, wraplength=wrap_val
    )
    lbl_desc_m.pack(fill=tk.X, pady=(0, 8))
    app._responsive_labels.append((lbl_desc_m, desc_m_c, desc_m_n))

    app.var_merchant_blacklist_enabled = tk.BooleanVar(
        value=app.config.get("merchant_blacklist", "blacklist_enabled", True)
    )
    cbm_c = "Aktifkan Blacklist Jual NPC (Jangan jual item blacklist)"
    cbm_n = "Aktifkan Blacklist Jual NPC (Jangan jual item yang cocok dengan Ikon Blacklist)"
    sw_row_m = ctk.CTkFrame(rule_m_inner, fg_color="transparent")
    sw_row_m.pack(fill=tk.X, pady=(2, 0))
    app.sw_merchant_bl = app._make_obsidian_switch(
        sw_row_m,
        variable=app.var_merchant_blacklist_enabled,
        text="",
        command=lambda: app._on_toggle_blacklist_master(
            "merchant_blacklist", app.var_merchant_blacklist_enabled, "Blacklist Jual NPC"
        )
    )
    app.sw_merchant_bl.configure(width=44)
    app.sw_merchant_bl.pack(side=tk.LEFT, padx=(0, 6))
    lbl_m = ctk.CTkLabel(
        sw_row_m, text=cbm_c if app.is_compact_mode else cbm_n,
        text_color="#F3F4F6", font=("Segoe UI", 11, "bold"), anchor=tk.W, justify=tk.LEFT, wraplength=wrap_val
    )
    lbl_m.pack(side=tk.LEFT, fill=tk.X, expand=True)
    app._responsive_labels.append((lbl_m, cbm_c, cbm_n))

    app.box_merchant_frame, merch_inner, app.lbl_merchant_bl_title = app._make_obsidian_card(
        jual_container, "🚫 Daftar Blacklist Jual NPC (Item Ditinggal di Tas)",
        title_color="#EF4444", fill=tk.BOTH, expand=True, bottom_pad=4
    )
    bar_m = ctk.CTkFrame(merch_inner, fg_color="transparent")
    bar_m.pack(fill=tk.X, pady=(0, 8))
    app._make_obsidian_btn(
        bar_m, "📷 Tangkap Ikon Tas", command=lambda: app.crop_icon_dialog(target="merchant"),
        variant="primary", height=30, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 8))
    app._make_obsidian_btn(
        bar_m, "🔄 Refresh", command=app.refresh_whitelist_view, variant="secondary", height=30, bold=False
    ).pack(side=tk.LEFT)

    app.whitelist_frame = ctk.CTkFrame(
        merch_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937"
    )
    app.whitelist_frame.pack(fill=tk.BOTH, expand=True)

    # ------------------------------------------------------------------
    # SUB-TAB 4: Dedicated Filter Pop-up Penutup Storage (#44)
    # ------------------------------------------------------------------
    app.box_popup_frame, pop_inner, app.lbl_popup_card_title = app._make_obsidian_card(
        popup_container, "🚧 FILTER POP-UP PENUTUP STORAGE", title_color="#F59E0B", fill=tk.BOTH, expand=True, bottom_pad=4
    )

    app.var_auto_dismiss_popup = tk.BooleanVar(value=app.config.get("storage_popup", "auto_dismiss", True))
    cb2_c = "Tutup otomatis popup sebelum proses Storage"
    cb2_n = "Tutup Otomatis Popup yang terdeteksi sebelum proses Storage (Klik judul popup -> Esc 1x)"
    sw_row2 = ctk.CTkFrame(pop_inner, fg_color="transparent")
    sw_row2.pack(fill=tk.X, pady=(0, 8))
    app.sw_auto_dismiss = app._make_obsidian_switch(
        sw_row2, variable=app.var_auto_dismiss_popup, text="", command=app._on_toggle_auto_dismiss_popup
    )
    app.sw_auto_dismiss.configure(width=44)
    app.sw_auto_dismiss.pack(side=tk.LEFT, padx=(0, 6))
    lbl_cb2 = ctk.CTkLabel(
        sw_row2, text=cb2_c if app.is_compact_mode else cb2_n,
        text_color="#D1D5DB", font=("Segoe UI", 11), anchor=tk.W, justify=tk.LEFT, wraplength=wrap_val
    )
    lbl_cb2.pack(side=tk.LEFT, fill=tk.X, expand=True)
    app._responsive_labels.append((lbl_cb2, cb2_c, cb2_n))

    pop_btn_bar = ctk.CTkFrame(pop_inner, fg_color="transparent")
    pop_btn_bar.pack(fill=tk.X, pady=(0, 8))
    app._make_obsidian_btn(
        pop_btn_bar, "📷 Tangkap Popup", command=app.crop_popup_header_dialog, variant="warning", height=30, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        pop_btn_bar, "🚧 Tes Popup", command=lambda: app.run_specific_task("dismiss_popup"), variant="secondary", height=30, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        pop_btn_bar, "🔄 Refresh", command=app.refresh_storage_popup_view, variant="secondary", height=30, font_size=10, bold=False
    ).pack(side=tk.LEFT)

    app.storage_popup_frame = ctk.CTkFrame(
        pop_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937"
    )
    app.storage_popup_frame.pack(fill=tk.BOTH, expand=True)

    app.refresh_storage_blacklist_view()
    app.refresh_storage_withdraw_blacklist_view()
    app.refresh_whitelist_view()
    app.refresh_storage_popup_view()
