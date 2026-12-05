"""Auto Vending tab, live 3-digit Rupiah price formatter, and item editor (Issues #41 & #46)."""

from pathlib import Path
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk
from PIL import Image


def format_rupiah(value: int) -> str:
    """Formats integer price using 3-digit dot thousands separator (e.g. 200000 -> '200.000')."""
    return f"{int(value):,}".replace(",", ".")


def build_vending_tab(app):
    """Builds the Auto Vending configuration and registered item list tab."""
    _, container = app._make_scroll_page(app.tab_vending)

    v_cfg = app.config.get("auto_vending", {}) or {}
    wrap_val = 380 if app.is_compact_mode else 720
    desc_compact = (
        "Alur Auto Vending (6 Kolom):\n"
        "• Buka Inventory manual terlebih dahulu -> makro langsung klik tombol Vendor.\n"
        "• Non-SETA: 12 slot (Baris 1-2 x Kolom 1-6) | SETA On: 24 slot (Baris 1-4 x Kolom 1-6)."
    )
    desc_normal = (
        "Cara Kerja Auto Vending (Toko Personal / Vendor):\n"
        "• Tahap Persiapan: Potong ikon item dari Tas lalu tentukan apakah item Single atau Bulk (Quantity + Harga Rupiah).\n"
        "• Eksekusi Otomatis: Pastikan Inventory sudah terbuka -> makro langsung klik Vendor -> isi item prioritas Baris 1-2 (kolom 1-6), "
        "dan Baris 3-4 bila SETA aktif (tidak menekan 'i' otomatis).\n"
        "• Item tidak terdaftar / nonaktif dilewati. Kuota: 12 slot (SETA Off / Baris 1-2) / 24 slot (SETA On / Baris 1-4)."
    )

    _, cfg_inner, _ = app._make_obsidian_card(container, "🏪 PENGATURAN AUTO VENDING", title_color="#60A5FA", bottom_pad=8)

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

    app.var_vending_seta = tk.BooleanVar(value=bool(v_cfg.get("seta_enabled", False)))

    sw_row1 = ctk.CTkFrame(cfg_inner, fg_color="transparent")
    sw_row1.pack(fill=tk.X, pady=(0, 8))
    app.sw_vending_seta = app._make_obsidian_switch(
        sw_row1, variable=app.var_vending_seta,
        text="💎 SETA Aktif (24 Slot / Baris 1-4 — jika OFF 12 Slot / Baris 1-2)",
        command=app._save_vending_settings, text_color="#F59E0B"
    )
    app.sw_vending_seta.pack(side=tk.LEFT)

    param_row = ctk.CTkFrame(cfg_inner, fg_color="transparent")
    param_row.pack(fill=tk.X, pady=(0, 8))
    ctk.CTkLabel(param_row, text="Akurasi Match:", font=("Segoe UI", 10), text_color="#9CA3AF").pack(side=tk.LEFT)
    app.entry_vending_thresh = app._make_obsidian_entry(param_row, width=54, font_color="#60A5FA")
    app.entry_vending_thresh.insert(0, str(v_cfg.get("match_threshold", 0.65)))
    app.entry_vending_thresh.pack(side=tk.LEFT, padx=(4, 10))

    sp_lvl = int(app.config.get("delays", "speed_level", 5) or 5)
    app.lbl_vending_speed = ctk.CTkLabel(
        param_row,
        text=f"Kecepatan: Lv.{sp_lvl}/10",
        font=("Consolas", 10, "bold"),
        text_color="#34D399"
    )
    app.lbl_vending_speed.pack(side=tk.LEFT, padx=(0, 10))

    seta_active = bool(v_cfg.get("seta_enabled", False))
    app.lbl_vending_quota = ctk.CTkLabel(
        param_row,
        text="Kuota: 24 Slot (SETA)" if seta_active else "Kuota: 12 Slot (Baris 1-2)",
        font=("Consolas", 10, "bold"),
        text_color="#F59E0B" if seta_active else "#93C5FD"
    )
    app.lbl_vending_quota.pack(side=tk.LEFT)

    coord_row = ctk.CTkFrame(cfg_inner, fg_color="transparent")
    coord_row.pack(fill=tk.X, pady=(0, 8))
    vx = int(v_cfg.get("vendor_btn_x", 0) or 0)
    vy = int(v_cfg.get("vendor_btn_y", 0) or 0)
    app.lbl_vendor_btn_pos = ctk.CTkLabel(
        coord_row,
        text=f"Tombol Vendor: ({vx}, {vy})" if (vx > 0 and vy > 0) else "Tombol Vendor: Auto-Detect",
        font=("Consolas", 10),
        text_color="#9CA3AF"
    )
    app.lbl_vendor_btn_pos.pack(side=tk.LEFT, padx=(0, 8))
    app._make_obsidian_btn(
        coord_row, "🎯 Kalibrasi Vendor", command=app._calibrate_vendor_button, variant="secondary", height=28, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        coord_row, "💾 Simpan", command=app._save_vending_settings, variant="success", height=28, font_size=10
    ).pack(side=tk.LEFT)

    quick_row = ctk.CTkFrame(cfg_inner, fg_color="transparent")
    quick_row.pack(fill=tk.X)
    ctk.CTkLabel(
        quick_row, text="⚡ Aksi Cepat:", font=("Segoe UI", 10, "bold"), text_color="#9CA3AF"
    ).pack(side=tk.LEFT, padx=(0, 8))
    app._make_obsidian_btn(
        quick_row, "🏪 Jalankan Vending",
        command=lambda: app.run_specific_task("auto_vending"),
        variant="success", height=28, font_size=10
    ).pack(side=tk.LEFT)

    _, list_inner, app.lbl_vending_card_title = app._make_obsidian_card(
        container, "📦 Daftar Item Auto Vending (0 Aktif)", title_color="#10B981", fill=tk.BOTH, expand=True, bottom_pad=4
    )

    btn_bar = ctk.CTkFrame(list_inner, fg_color="transparent")
    btn_bar.pack(fill=tk.X, pady=(0, 8))

    app._make_obsidian_btn(
        btn_bar, "📷 Item Tas", command=lambda: app.crop_icon_dialog(target="vending_items"),
        variant="primary", height=30, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        btn_bar, "➕ Gambar", command=lambda: app.add_whitelist_icon(target="vending_items"),
        variant="secondary", height=30, font_size=10
    ).pack(side=tk.LEFT, padx=(0, 6))
    app._make_obsidian_btn(
        btn_bar, "🔄 Refresh", command=app._refresh_vending_items_view,
        variant="secondary", height=30, font_size=10, bold=False
    ).pack(side=tk.LEFT)

    app.vending_items_frame = ctk.CTkFrame(
        list_inner, fg_color="#0E121A", corner_radius=8, border_width=1, border_color="#1F2937"
    )
    app.vending_items_frame.pack(fill=tk.BOTH, expand=True)

    refresh_vending_items_view(app)


def open_vending_item_editor(app, filename: str):
    """Opens item price/qty dialog with automatic 3-digit Rupiah dot separators (#46)."""
    v_cfg = app.config.data.setdefault("auto_vending", {})
    items_meta = v_cfg.setdefault("items", {})
    meta = items_meta.get(filename, {"enabled": True, "item_type": "single", "qty": 1, "price": 0})

    dlg = ctk.CTkToplevel(app)
    dlg.title(f"Atur Harga Vending: {Path(filename).stem}")
    dlg.geometry("400x315")
    dlg.configure(fg_color="#131822")
    dlg.resizable(False, False)
    dlg.transient(app)
    dlg.grab_set()
    app._enable_dark_title_bar(dlg)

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
    entry_qty = app._make_obsidian_entry(form, width=165, font_color="#F59E0B")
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
    entry_price = app._make_obsidian_entry(form, width=165, font_color="#34D399")
    cur_price = int(meta.get("price", 0) or 0)
    init_price = cur_price if cur_price > 0 else 1000
    entry_price.insert(0, format_rupiah(init_price))
    entry_price.grid(row=2, column=1, sticky=tk.W, padx=(10, 0), pady=6)

    lbl_price_preview = ctk.CTkLabel(
        form, text=f"Nominal: Rp {format_rupiah(init_price)}",
        font=("Consolas", 10, "bold"), text_color="#34D399"
    )
    lbl_price_preview.grid(row=3, column=1, sticky=tk.W, padx=(10, 0), pady=(0, 4))

    def _on_price_key(event=None):
        raw = entry_price.get()
        digits = "".join(ch for ch in raw if ch.isdigit())
        if not digits:
            if raw != "":
                entry_price.delete(0, tk.END)
            lbl_price_preview.configure(text="Nominal: Rp 0", text_color="#FCA5A5")
            return
        val = int(digits)
        formatted = format_rupiah(val)
        lbl_price_preview.configure(text=f"Nominal: Rp {formatted}", text_color="#34D399" if val > 0 else "#FCA5A5")
        if raw != formatted:
            # Preserve digit cursor offset from right edge so mid-string edits feel natural
            try:
                cur_idx = entry_price.index(tk.INSERT)
            except Exception:
                cur_idx = len(raw)
            digits_right = sum(1 for ch in raw[cur_idx:] if ch.isdigit())
            entry_price.delete(0, tk.END)
            entry_price.insert(0, formatted)
            if digits_right == 0:
                entry_price.icursor(len(formatted))
            else:
                seen = 0
                pos = len(formatted)
                for i in range(len(formatted) - 1, -1, -1):
                    if formatted[i].isdigit():
                        seen += 1
                        if seen == digits_right:
                            pos = i
                            break
                entry_price.icursor(pos)

    entry_price.bind("<KeyRelease>", _on_price_key)

    ctk.CTkLabel(
        dlg,
        text="Bulk memotong jumlah (Enter) lalu isi harga (Enter).\nSingle langsung mengisi harga jual (Enter).",
        font=("Segoe UI", 10), text_color="#9CA3AF"
    ).pack(pady=(4, 10))

    def save_item():
        try:
            itype = var_type.get()
            qty_val = max(1, int(entry_qty.get().strip())) if itype == "bulk" else 1
            price_str = "".join(ch for ch in entry_price.get() if ch.isdigit())
            if not price_str:
                raise ValueError("empty")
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
            app.config.save()
            dlg.destroy()
            app._refresh_vending_items_view()
            app.append_log(
                f"🏪 [Auto Vending] '{Path(filename).stem}' disimpan: "
                f"{'Bulk x'+str(qty_val) if itype=='bulk' else 'Single'} @ {format_rupiah(price_val)} Rp."
            )
        except ValueError:
            messagebox.showwarning("Input Tidak Valid", "Masukkan angka bulat yang valid untuk Quantity dan Harga.", parent=dlg)

    btns = ctk.CTkFrame(dlg, fg_color="transparent")
    btns.pack(pady=4)
    app._make_obsidian_btn(btns, "💾 Simpan Item", command=save_item, variant="success", height=30).pack(side=tk.LEFT, padx=6)
    app._make_obsidian_btn(btns, "Batal", command=dlg.destroy, variant="secondary", height=30, bold=False).pack(side=tk.LEFT, padx=6)


def refresh_vending_items_view(app):
    """Refreshes the registered Auto Vending item list."""
    if not hasattr(app, "vending_items_frame"):
        return
    for w in app.vending_items_frame.winfo_children():
        w.destroy()

    icons = app._get_ordered_blacklist_icons("auto_vending", app.config.vending_items_dir)
    v_cfg = app.config.get("auto_vending", {}) or {}
    items_meta = v_cfg.get("items", {}) or {}
    active_cnt = sum(
        1 for p in icons
        if bool(items_meta.get(p.name, {}).get("enabled", True)) and int(items_meta.get(p.name, {}).get("price", 0) or 0) > 0
    )

    if hasattr(app, "lbl_vending_card_title"):
        app.lbl_vending_card_title.configure(text=f"📦 Daftar Item Auto Vending ({active_cnt}/{len(icons)} Siap Jual)")

    if not icons:
        ctk.CTkLabel(
            app.vending_items_frame,
            text="Belum ada item Auto Vending.\nKlik '📷 Item Tas' untuk memotong ikon & mengatur Qty/Harga jual.",
            text_color="#9CA3AF",
            font=("Segoe UI", 11)
        ).pack(pady=30, padx=10)
        return

    list_scroll = ctk.CTkScrollableFrame(
        app.vending_items_frame,
        fg_color="transparent",
        height=260,
        scrollbar_button_color="#1F2937",
        scrollbar_button_hover_color="#374151"
    )
    list_scroll.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
    app._stabilize_scrollable_frame(list_scroll)

    app._vending_item_images = []
    app._vending_item_vars = []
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
        app._vending_item_vars.append(var_en)
        sw_holder = ctk.CTkFrame(rpad, fg_color="transparent")
        sw_holder.pack(side=tk.LEFT, padx=(0, 4))

        try:
            pil_img = Image.open(p)
            ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(30, 30))
            app._vending_item_images.append(ctk_img)
            ctk.CTkLabel(rpad, image=ctk_img, text="").pack(side=tk.LEFT, padx=(0, 8))
        except Exception:
            pass

        app._make_obsidian_btn(
            rpad, "Hapus", command=lambda path=p: app._delete_vending_item(path),
            variant="secondary", height=26, width=46, font_size=10, bold=False
        ).pack(side=tk.RIGHT)

        btn_down = app._make_obsidian_btn(
            rpad, "▼", command=lambda fn=p.name: app._move_vending_item(fn, "down"),
            variant="secondary", height=26, width=22, font_size=10, bold=True
        )
        if idx == total - 1:
            btn_down.configure(state="disabled")
        btn_down.pack(side=tk.RIGHT, padx=(0, 2))

        btn_up = app._make_obsidian_btn(
            rpad, "▲", command=lambda fn=p.name: app._move_vending_item(fn, "up"),
            variant="secondary", height=26, width=22, font_size=10, bold=True
        )
        if idx == 0:
            btn_up.configure(state="disabled")
        btn_up.pack(side=tk.RIGHT, padx=(0, 2))

        btn_top = app._make_obsidian_btn(
            rpad, "Top", command=lambda fn=p.name: app._move_vending_item(fn, "top"),
            variant="secondary", height=26, width=30, font_size=9, bold=True
        )
        if idx == 0:
            btn_top.configure(state="disabled")
        btn_top.pack(side=tk.RIGHT, padx=(0, 2))

        app._make_obsidian_btn(
            rpad, "Edit", command=lambda fn=p.name: app._open_vending_item_editor(fn),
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
            badge_txt = f"{kind} • {format_rupiah(price)} Rp"
            badge_fg, badge_tc = "#0D2F26", "#34D399"

        bwrap = ctk.CTkFrame(info_col, fg_color=badge_fg, corner_radius=5)
        bwrap.pack(anchor="w", pady=(3, 0))
        ctk.CTkLabel(
            bwrap, text=badge_txt, font=("Segoe UI", 9, "bold"),
            fg_color="transparent", text_color=badge_tc, height=16
        ).pack(padx=8, pady=2)

        sw = app._make_obsidian_switch(
            sw_holder, variable=var_en, text="",
            command=lambda fn=p.name, v=var_en: app._toggle_vending_item(fn, v)
        )
        sw.configure(width=40)
        sw.pack()
