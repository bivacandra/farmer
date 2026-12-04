"""Area Calibration & Slot Inspector lazy-loaded tabs (Issue #42)."""

import tkinter as tk
import customtkinter as ctk


def build_area_tab(app):
    """Builds Visual Area Calibration tab (Inventory, Storage, Merchant)."""
    _, container = app._make_scroll_page(app.tab_area)

    wrap_val = 380 if app.is_compact_mode else 700
    desc_compact = "🎯 Kalibrasi Visual Area: Sesuaikan posisi Inventory, Storage, dan Merchant agar presisi."
    desc_normal = (
        "🎯 Kalibrasi Visual Area: Sesuaikan posisi koordinat Inventory, Storage, dan Merchant "
        "secara bebas agar makro beroperasi presisi pada resolusi layar apa pun."
    )
    desc = ctk.CTkLabel(
        container,
        text=desc_compact if app.is_compact_mode else desc_normal,
        font=("Segoe UI", 11),
        text_color="#9CA3AF",
        anchor=tk.W,
        justify=tk.LEFT,
        wraplength=wrap_val
    )
    desc.pack(fill=tk.X, pady=(0, 8))
    app._responsive_labels.append((desc, desc_compact, desc_normal))

    _, win_inner, _ = app._make_obsidian_card(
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

    app._make_obsidian_btn(
        wb_btns, "📍 Reset Posisi (0, 0)", command=app.zeroin_game_window, variant="primary", height=32
    ).pack(side=tk.LEFT, padx=(0, 6), fill=tk.X, expand=True)
    app._make_obsidian_btn(
        wb_btns, "🧲 Tempel ke Game", command=app.snap_macro_beside_game, variant="success", height=32
    ).pack(side=tk.LEFT, padx=(0, 6), fill=tk.X, expand=True)
    app._make_obsidian_btn(
        wb_btns, "🔍 Deteksi Game", command=app.check_game_window, variant="secondary", height=32
    ).pack(side=tk.LEFT, fill=tk.X, expand=True)

    _, inv_inner, _ = app._make_obsidian_card(
        container, "🎒 AREA INVENTORY (TAS 24 SLOT • 6x4)", title_color="#60A5FA"
    )
    inv_row = ctk.CTkFrame(inv_inner, fg_color="transparent")
    inv_row.pack(fill=tk.X)

    inv_cfg = app.config.get("inventory")
    inv_box_pill = ctk.CTkFrame(inv_row, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937")
    inv_box_pill.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))
    app.lbl_inv_coords = ctk.CTkLabel(
        inv_box_pill,
        text=f"X=[{inv_cfg.get('x1', 537)}..{inv_cfg.get('x2', 758)}], Y=[{inv_cfg.get('y1', 280)}..{inv_cfg.get('y2', 430)}]\n"
             f"Grid: {inv_cfg.get('cols', 6)}x{inv_cfg.get('rows', 4)} ({inv_cfg.get('cols', 6) * inv_cfg.get('rows', 4)} slot)",
        font=("Consolas", 11),
        text_color="#93C5FD",
        justify=tk.LEFT,
        anchor=tk.W
    )
    app.lbl_inv_coords.pack(fill=tk.BOTH, expand=True, padx=10, pady=6)

    app._make_obsidian_btn(
        inv_row,
        "🎯 Kalibrasi Area",
        command=lambda: app.launch_area_selector("Inventory (24 Slot)", 6, 4, "inventory"),
        variant="primary",
        height=36,
        width=140
    ).pack(side=tk.RIGHT)

    _, store_inner, _ = app._make_obsidian_card(
        container, "🏦 AREA STORAGE (GUDANG 120 SLOT • 10x12)", title_color="#60A5FA"
    )
    store_row = ctk.CTkFrame(store_inner, fg_color="transparent")
    store_row.pack(fill=tk.X)

    store_cfg = app.config.get("storage")
    store_box_pill = ctk.CTkFrame(store_row, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937")
    store_box_pill.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))
    app.lbl_store_coords = ctk.CTkLabel(
        store_box_pill,
        text=f"X=[{store_cfg.get('x1', 55)}..{store_cfg.get('x2', 467)}], Y=[{store_cfg.get('y1', 233)}..{store_cfg.get('y2', 691)}]\n"
             f"Grid: {store_cfg.get('cols', 10)}x{store_cfg.get('rows', 12)} ({store_cfg.get('cols', 10) * store_cfg.get('rows', 12)} slot)",
        font=("Consolas", 11),
        text_color="#93C5FD",
        justify=tk.LEFT,
        anchor=tk.W
    )
    app.lbl_store_coords.pack(fill=tk.BOTH, expand=True, padx=10, pady=6)

    app._make_obsidian_btn(
        store_row,
        "🎯 Kalibrasi Area",
        command=lambda: app.launch_area_selector("Storage (120 Slot)", 10, 12, "storage"),
        variant="primary",
        height=36,
        width=140
    ).pack(side=tk.RIGHT)

    _, merch_inner, _ = app._make_obsidian_card(
        container, "🏪 AREA TOKO NPC MERCHANT (DROP JUAL)", title_color="#60A5FA"
    )
    merch_row = ctk.CTkFrame(merch_inner, fg_color="transparent")
    merch_row.pack(fill=tk.X)

    merch_cfg = app.config.get("merchant")
    merch_box_pill = ctk.CTkFrame(merch_row, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937")
    merch_box_pill.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))
    app.lbl_merch_coords = ctk.CTkLabel(
        merch_box_pill,
        text=f"Drop: X=[{merch_cfg.get('x1', 360)}..{merch_cfg.get('x2', 650)}]\n"
             f"      Y=[{merch_cfg.get('y1', 250)}..{merch_cfg.get('y2', 650)}]",
        font=("Consolas", 11),
        text_color="#93C5FD",
        justify=tk.LEFT,
        anchor=tk.W
    )
    app.lbl_merch_coords.pack(fill=tk.BOTH, expand=True, padx=10, pady=6)

    app._make_obsidian_btn(
        merch_row,
        "🎯 Kalibrasi Area",
        command=lambda: app.launch_area_selector("Toko Merchant (Drop Area)", 1, 1, "merchant"),
        variant="primary",
        height=36,
        width=140
    ).pack(side=tk.RIGHT)


def build_inspector_tab(app):
    """Builds Visual Slot Inspector tab."""
    container = ctk.CTkFrame(app.tab_inspector, fg_color="transparent")
    container.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

    _, top_inner, _ = app._make_obsidian_card(container, bottom_pad=8)

    top_row = ctk.CTkFrame(top_inner, fg_color="transparent")
    top_row.pack(fill=tk.X, pady=(0, 8))

    app._make_obsidian_btn(
        top_row, "🔍 Pindai Status Slot", command=app.run_slot_scan_inspector, variant="success", height=34, width=165
    ).pack(side=tk.LEFT, padx=(0, 10))

    app.lbl_scan_summary = ctk.CTkLabel(
        top_row,
        text="Klik tombol untuk memeriksa status slot Tas (24) dan Gudang (120).",
        font=("Segoe UI", 11),
        text_color="#D1D5DB",
        anchor=tk.W,
        justify=tk.LEFT,
        wraplength=260 if app.is_compact_mode else 540
    )
    app.lbl_scan_summary.pack(side=tk.LEFT, fill=tk.X, expand=True)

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

    cur_thresh = app.config.get("rules", "empty_slot_threshold", 18.0)
    app.thresh_entry = app._make_obsidian_entry(thresh_pad, width=70)
    app.thresh_entry.insert(0, str(cur_thresh))
    app.thresh_entry.pack(side=tk.LEFT, padx=(0, 8))

    app._make_obsidian_btn(
        thresh_pad, "💾 Simpan", command=app.save_empty_threshold, variant="secondary", height=28, width=90
    ).pack(side=tk.LEFT)

    _, grid_inner, _ = app._make_obsidian_card(container, padx=8, pady=8, fill=tk.BOTH, expand=True, bottom_pad=0)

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
    t_store = insp_tabs.add("🏦 Gudang (120 Slot)")

    inv_scroll = ctk.CTkScrollableFrame(t_inv, fg_color="#0E121A", scrollbar_button_color="#1F2937", scrollbar_button_hover_color="#374151")
    inv_scroll.pack(fill=tk.BOTH, expand=True)
    app._stabilize_scrollable_frame(inv_scroll)
    app.frame_inv_grid = tk.Frame(inv_scroll, bg="#0E121A", padx=6, pady=6)
    app.frame_inv_grid.pack(anchor=tk.CENTER)

    store_scroll = ctk.CTkScrollableFrame(t_store, fg_color="#0E121A", scrollbar_button_color="#1F2937", scrollbar_button_hover_color="#374151")
    store_scroll.pack(fill=tk.BOTH, expand=True)
    app._stabilize_scrollable_frame(store_scroll)
    app.frame_store_grid = tk.Frame(store_scroll, bg="#0E121A", padx=6, pady=6)
    app.frame_store_grid.pack(anchor=tk.CENTER)


def run_slot_scan_inspector(app):
    """Captures client and visualizes empty/occupied Inventory and Storage slots."""
    client_img = app.screen.capture_client()

    inv_slots = app.bot.scan_inventory_status(client_img)
    inv_empty = sum(1 for s in inv_slots if s["is_empty"])
    inv_filled = len(inv_slots) - inv_empty

    store_slots = app.bot.scan_storage_status(client_img)
    store_empty = sum(1 for s in store_slots if s["is_empty"])
    store_filled = len(store_slots) - store_empty

    app.lbl_scan_summary.configure(
        text=f"🟢 Tas: {inv_empty} Kosong, {inv_filled} Berisi ({len(inv_slots)})  |  "
             f"Gudang: {store_empty} Kosong, {store_filled} Berisi ({len(store_slots)})",
        text_color="#10B981"
    )

    for w in app.frame_inv_grid.winfo_children():
        w.destroy()

    for s in inv_slots:
        bg_col = "#0D2F26" if s["is_empty"] else "#45121B"
        border_col = "#10B981" if s["is_empty"] else "#EF4444"
        fg_col = "#6EE7B7" if s["is_empty"] else "#FCA5A5"
        txt_status = "KOSONG" if s["is_empty"] else "BERISI"

        cell = tk.Frame(
            app.frame_inv_grid, bg=bg_col, width=54, height=40,
            highlightthickness=1, highlightbackground=border_col, bd=0
        )
        cell.grid(row=s["row"], column=s["col"], padx=3, pady=3)
        cell.pack_propagate(False)

        tk.Label(cell, text=f"#{s['index']}", font=("Consolas", 8, "bold"), bg=bg_col, fg="#F3F4F6").pack(pady=(3, 0))
        tk.Label(cell, text=txt_status, font=("Segoe UI", 7, "bold"), bg=bg_col, fg=fg_col).pack()

    for w in app.frame_store_grid.winfo_children():
        w.destroy()

    for s in store_slots:
        bg_col = "#0D2F26" if s["is_empty"] else "#45121B"
        border_col = "#10B981" if s["is_empty"] else "#EF4444"

        cell = tk.Frame(
            app.frame_store_grid, bg=bg_col, width=38, height=30,
            highlightthickness=1, highlightbackground=border_col, bd=0
        )
        cell.grid(row=s["row"], column=s["col"], padx=2, pady=2)
        cell.pack_propagate(False)

        tk.Label(cell, text=f"#{s['index']}", font=("Consolas", 7, "bold"), bg=bg_col, fg="#F3F4F6").pack(expand=True)
