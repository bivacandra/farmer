# 📜 Catatan Riwayat Versi (Changelog) - Tantra Farmer Macro

Semua perubahan, penambahan fitur, dan perbaikan bug pada proyek **Tantra Farmer Macro** didokumentasikan di dalam file ini.
Format ini mengacu pada prinsip [Keep a Changelog](https://keepachangelog.com/id/1.0.0/).

---

## [v1.9.0] - 2026-12-05

### 🟢 Added
- **Auto Receive Trade Event GM (Resolve #49)**:
  - Menambahkan tab baru **`🤝 Auto Trade`** (lazy-loaded di [`ui_tabs/trade_tab.py`](ui_tabs/trade_tab.py), dibundling di [`tantra_farmer.spec`](tantra_farmer.spec)) serta Mode Operasi **`Auto Trade (Event GM)`** di Dashboard.
  - **Standby + Buff Anti-Duduk**: menekan skill buff berkala sesuai interval kustom (default `20s`) saat menunggu giliran trade dari GM.
  - **Alur 4 Tahap Akurat + 6 Template Bawaan**: otomatis mengenali popup **`requested a trade`** (`trade_request_msg.png` + `trade_popup_ok.png`), mendeteksi jendela **`Trade`** (`trade_window_title.png`) dan mengklik tombol **`TRADE` sisi kanan kita** terjangkar di kiri `Cancel` (`btn_trade.png` & `btn_trade_cancel.png` — anti-salah klik tombol lawan/Inventory), lalu menunggu dan menyetujui popup akhir **`Confirm the trade?`** (`trade_confirm_msg.png` -> `OK`), sambil tetap mengecualikan popup respawn mati.
  - Mendukung 2 mode: **`Terima Item Saja`** dan **`Tukar Item Event`** (memilih item terdaftar yang aktif dari Inventory dengan **klik kiri** sebelum menekan `TRADE`), opsi `Standby Berkelanjutan`, serta kalibrasi ulang template/koordinat.

### 🛡️ Safety & ✨ Improved
- **Emergency Stop via 2x Trigger & Guard NPC (Resolve #48)**:
  - Memicu ulang aksi/hotkey yang sedang aktif di `run_specific_task()` kini langsung menghentikan makro (`🛑 Emergency Stop`), termasuk saat jeda persiapan `0.3s`.
  - Menambahkan pengecekan abort pada `run_inventory_to_npc()` setelah `drag_and_drop` sehingga tidak menekan `Enter` konfirmasi buang/jual ketika dihentikan mendadak.
- **Penyeragaman Istilah `Simpan Gudang` (Resolve #47)**:
  - Mengganti wording yang membingungkan (`Tas ➔ Gudang`, `Tarik Storage`, `Inventory ke Storage`, `Storage ke Inventory`) di UI kartu aksi, dialog `Atur Key`, pengaturan, panduan, dan log menjadi istilah konsisten: **`Simpan Gudang`**, **`Tarik Gudang`**, **`Jual ke NPC`**, dan **`Full Auto Loop`**.

### 🐛 Fixed
- **Fix OCR Durability Tooltip Warna Perak / Area Besar (Resolve #51)**:
  - Menambahkan mask netral perak/putih (`min_lo=82, max_chroma=48`), kurva stretch kontras `_preprocess_smooth_white` lebih tajam (`/ 90.0`), pita tengah otomatis saat user mengkalibrasi area sebesar seluruh Inventory (`height > 260`), skala adaptif (`_adaptive_scale`), dan batch eksekusi Windows WinRT OCR dalam 1 proses (`_read_batch_with_windows_ocr`, timeout `15s`) tanpa menimpa pesan diagnosa engine (`WindowsOCR_NoLang`, `WindowsOCR_Timeout`, `WindowsOCR_Err`, `WindowsOCR_Empty`) menjadi `"None"`.
- **Fix Auto Vending Jangan Tekan `i` (Resolve #50)**:
  - Menghentikan penekanan hotkey `i` pada `run_auto_vending()` agar sepenuhnya mengikuti kondisi Inventory yang sudah dibuka user dan langsung mengeklik tombol `Vendor` (atau memberi log peringatan jelas bila Inventory/Vendor belum terlihat), serta mengubah default `auto_open_inventory` ke `False`.

---

## [v1.8.0] - 2026-12-04

### 🟢 Added & ✨ Improved
- **Tab Terpadu `📦 Blacklist & Aksi` + Sub-Tab Khusus `🚧 Popup` (Resolve #43, Resolve #44)**:
  - Menggabungkan pengelolaan *Blacklist Simpan*, *Blacklist Tarik*, dan *Blacklist Jual* ke satu hub terpadu **`📦 Blacklist & Aksi`** lengkap dengan sub-tab khusus **`🚧 Popup`** (memisahkan Filter Popup dari Blacklist Simpan).
  - Menambahkan kartu aksi cepat Castle 2x2 (**`Tas ➔ Gudang`**, **`Tarik Gudang`**, **`Jual ke NPC`**, **`Full Auto Loop`**) lengkap dengan badge shortcut key aktif (`[F8]`, `[F9]`, `[F10]`, `[F7]`) dan tombol **`🎹 Atur Key`** untuk kustomisasi key langsung dengan urutan field selaras UI.
  - Menyederhanakan Mode Operasi di Dashboard (menghapus 3 mode redundant yang telah dipindah ke hub) dan menyisakan **`Auto Loop (Gudang ↔ NPC)`** di kartu shortcut Dashboard.
- **Format Pemisah Ribuan Otomatis pada Input Harga Auto Vending (Resolve #46)**:
  - Input harga per unit kini memformat pemisah ribuan 3 digit titik (contoh `100.000`) secara real-time sambil menjaga posisi kursor, dilengkapi pratinjau `Nominal: Rp ...` dan konversi bersih saat dikirim ke game.
- **Tampilan Mode Compact & Konsistensi Ikon UI**:
  - Memperbaiki layout 2x2 pada tombol window game di Dashboard (`🪟 Cek Game`, `📐 (0, 0)`, `📐 Reset`) dan kartu aksi Castle agar seluruh tombol & label tetap terlihat utuh saat **Mode Compact**.
  - Menghapus emoji berkarakter selector (`\ufe0f`) pada elemen widget agar spasi tombol di Windows tampil rapi tanpa celah berlebih.

### ⚡ Performance
- **Instan Login & Code-Splitting UI (Resolve #42)**:
  - Memecah builder tab ke modul terpisah di package [`ui_tabs/`](ui_tabs/) (`blacklist_hub_tab.py`, `vending_tab.py`, `combat_tools_tab.py`, `area_inspector_tabs.py`, `settings_tab.py`).
  - Menerapkan *lazy loading* murni on-demand saat tab dibuka dan menunda impor modul berat (`_load_backend_modules`, `_get_area_selector_cls`) agar tampilan Dashboard muncul instan setelah login.

### 🐛 Fixed
- **Fix Auto Vending Hanya Membaca 5 Kolom Slot (Resolve #41)**:
  - Memperbaiki pembulatan crop grid slot di `template_matcher.py` memakai `round()` sehingga 6 kolom slot (`0..5`) terbaca penuh dan presisi; mendukung kuota non-SETA `12 slot` (baris 1-2) dan SETA `24 slot` (baris 1-4) serta memarkir kursor ke luar area tas sebelum pemindaian (`force_refresh=True`).
- **Fix Auto Vending Tidak Menutup Inventory yang Sudah Terbuka (Resolve #45)**:
  - Menambahkan `_is_inventory_open_for_vending()` beserta fallback deteksi tombol `Vendor` (`0.70`), judul tab (`0.66`), dan window Vendor agar saat Inventory sudah terbuka macro tidak menekan `i` yang justru menutup tas.

---

## [v1.7.0] - 2026-12-03

### 🟢 Added
- **Auto Repair Durability Senjata (Resolve #38)**:
  - Menambahkan tab baru **🔧 Repair & Arrow** berisi konfigurasi Auto Repair Durability senjata (Batas Repair `<= threshold`, Key Repair, kalibrasi `🎯 Slot Senjata`, kalibrasi **`📐 Area Tooltip`**, dan tombol **`🔧 Tes & Repair`**).
  - Otomatis membuka Inventory (jika belum terbuka), mengarahkan kursor ke slot senjata, membaca `Durability: X / Y` dari tooltip menggunakan OCR (Tesseract / EasyOCR / WinRT **WindowsOCR** bawaan Windows 10/11), menutup Inventory, lalu menekan hotkey repair bila durability `<= threshold`.
- **Auto Expand Arrow Pack x3 / x10 (Resolve #39)**:
  - Menambahkan fitur Auto Expand Arrow pack (`Arrow Pack x10.png` & `Arrow Pack x3.png` bawaan serta crop/tambah gambar custom) lengkap dengan urutan prioritas (`Top`/`▲`/`▼`), syarat minimal slot kosong otomatis (`>= 3` untuk x3, `>= 10` untuk x10), dan tombol **`🏹 Expand Sekarang`**.
- **Mode Operasi `Repair & Arrow Standalone` + Interval Bersama & HUD Dashboard**:
  - Menambahkan Mode Operasi **`Repair & Arrow Standalone`** (`repair_arrow_standalone`) khusus Archer dan menggabungkan pengecekan Auto Repair + Auto Expand Arrow dalam **1x buka Inventory** menggunakan **1 interval bersama** (`check_repair_and_arrow`).
  - Menampilkan **🔧 Durability** senjata dan **🎒 Slot Kosong** Inventory langsung di kartu **Vitals** Dashboard.

### 🐛 Fixed & ⚡ Performance
- Memperbaiki kegagalan OCR pada font kecil tooltip senjata Windows (`l) 41)`): menambahkan preprocessing grayscale halus **`_preprocess_smooth_white`** (stretch putih netral tanpa potongan biner keras + upscale `4x` LANCZOS), penyempitan crop otomatis di dalam panel Inventory agar tidak membaca teks nama karakter di luar tas, serta opsi kalibrasi **`📐 Area Tooltip`**.
- Mengoptimalkan preprocessing OCR menggunakan vectorization `numpy` (dengan fallback Python murni) dan membatasi pemindaian status Inventory terbuka di `_run_passive_guard_loop` menjadi tiap 5 detik untuk menghemat CPU di mode standalone.

---

## [v1.6.0] - 2026-12-03

### 🟢 Added
- **Auto Vending Toko Personal (Resolve #35)**:
  - Menambahkan tab baru **🏪 Auto Vending** beserta Mode Operasi **Auto Vending** di Dashboard, editor konfigurasi per item (**Single** vs **Bulk + Quantity + Harga Rupiah**), toggle aktif/nonaktif per item, ordering (`Top`/`▲`/`▼`), serta kuota otomatis **24 slot (`SETA OFF`)** / **48 slot (`SETA ON`)**.
  - Otomatis mendeteksi apakah window Inventory sudah terbuka (menekan `i` bila belum terbuka), mengeklik tombol `Vendor` (template matching `btn_vendor.png` + kalibrasi opsional), melewati item tak terdaftar, dan mengetik jumlah/harga dengan kecepatan tersinkron dari slider *Kecepatan Eksekusi* (`speed_level`).
  - Menambahkan baris **⚡ Aksi Cepat** (`🏪 Jalankan Vending`) di tab Auto Vending.
- **Anti Naik Level / EXP Guard & Mode `EXP Guard Monitor` (Resolve #34)**:
  - Menambahkan deteksi otomatis EXP bar hijau di bagian bawah jendela game (didukung verifikasi OCR tengah-bawah bila Tesseract tersedia) dengan konfirmasi 2x beruntun anti salah picu.
  - Menambahkan kartu konfigurasi **🛡️ ANTI NAIK LEVEL (EXP GUARD)** di tab Auto Pot, indikator EXP live di kartu **Vitals** Dashboard, opsi aksi **`Stop Makro & Tutup Game`** (`WM_CLOSE` + fallback `TerminateProcess`) atau **`Stop Makro Saja`**, serta Mode Operasi khusus **`EXP Guard Monitor`** untuk memantau EXP secara pasif saat memakai Auto Hunt bawaan game.
- **Shortcut Aksi Cepat di Tab Blacklist Tarik (Resolve #33)**:
  - Menambahkan tombol **⚡ Aksi Cepat** (`📤 Tarik Gudang` dan `💰 Jual ke NPC`) langsung di tab *Blacklist Tarik* agar user bisa langsung mengeksekusi setelah toggle item tanpa pindah ke Dashboard.
- **Per-Item ON/OFF & Ordering Seragam untuk Semua Blacklist (Resolve #37)**:
  - Memperluas switch ON/OFF per item, tombol pengaturan urutan (`Top`/`▲`/`▼`), serta master toggle ke seluruh daftar blacklist (*Blacklist Simpan Gudang*, *Blacklist Tarik Gudang*, dan *Blacklist Jual NPC*) beserta filter `disabled_items` di seluruh mode `FarmerBot`.

### 🐛 Fixed
- Memperbaiki tampilan badge status item blacklist (`CTkFrame` wrapper + `CTkLabel` transparan) agar teks `Aktif • Tinggal di Gudang` tidak terpotong di tepi sudut.

---

## [v1.5.11] - 2026-12-02

### 🐛 Fixed
- **Perbaikan Auto-Updater (Install & Auto-Relaunch di Windows)**:
  - Mengganti flag `DETACHED_PROCESS | CREATE_NO_WINDOW` pada eksekusi `updater.bat` dengan `CREATE_NEW_CONSOLE | CREATE_NEW_PROCESS_GROUP` agar installer Inno Setup (`TantraFarmer-Setup_update.exe`) dan relaunch `TantraFarmer.exe` berjalan di sesi desktop Windows yang aktif (tidak tertutup diam-diam tanpa mengganti file).
  - Menjalankan installer menggunakan `start "" /wait ... /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /DIR=...` agar `updater.bat` benar-benar menunggu proses instalasi selesai sebelum membuka ulang `TantraFarmer.exe`, lengkap dengan backup sementara `config.json` dan pencatatan diagnosa di `updater.log`.
- **Dialog Konfirmasi Sebelum Unduh & Restart Update**:
  - Mengubah tombol **🔄 Cek Update** di pengaturan (`auto_apply=False`) serta tombol awan update di header (`_start_cloud_update`) agar menampilkan dialog konfirmasi **Unduh & Restart** atau **Cancel** terlebih dahulu sebelum menghentikan makro dan mengunduh pembaruan.

---

## [v1.5.10] - 2026-12-02

### 🟢 Added & Improved
- **Shortcut Aksi Langsung `Simpan Gudang` (`Tas ➔ Gudang`, Resolve #32)**:
  - Menggantikan kartu shortcut `Tutup Popup` di Dashboard dengan **`Simpan Gudang`** (`inv_to_storage`) agar pengguna dapat langsung memindahkan item tas ke gudang tanpa memilih mode dan menekan Mulai.
  - Mengalihkan hotkey default `F8` ke `inv_to_storage` (dapat diubah di sub-tab *Kecepatan & Shortcut* sebagai `Tas ➔ Gudang (Simpan)`), serta melepas hotkey global `dismiss_popup` agar tidak bentrok pada konfigurasi lama (tombol `🛡️ Tes Popup` tetap tersedia di tab Profil).

### 🔧 Chores & Build
- **Perapian `.gitignore` & Auto-Generate Default Config di CI**:
  - Menambahkan aturan ignore untuk `build/`, `dist/`, `*.log`, `*.bak`, `TantraFarmer_Profile_*.zip`, dan `assets/skills/buff_*.png`, serta melepas tracking file runtime lokal (`config.json` & `Notice_2.png`) dari Git agar perubahan lokal tidak mengganggu status repo.
  - Menambahkan pembuatan `config.json` default otomatis di workflow `release.yml` sebelum PyInstaller & Inno Setup dijalankan.

---

## [v1.5.9] - 2026-12-01

### ⚡ Performance & Startup Smoothness
- **Buka Dashboard Seketika Pasca-Login (1x Layout Pass + Idle Pre-Warm)**:
  - Mempersingkat jeda login (`50ms`), menyembunyikan jendela singkat selama transisi `_unlock_app()` untuk mengeksekusi penataan geometri 1x saja tanpa kedipan, serta menunda pemasangan global hotkey (`200ms`) agar Dashboard tampil duluan secara instan.
  - Menunda pemanasan tab lain ke `800ms` setelah login dan membangun 1 tab per `200ms` saat idle (menahan otomatis saat makro berjalan) sehingga Dashboard langsung responsif sambil tetap menjaga klik pertama tab lain tetap cepat.
  - Menjadikan Dashboard HUD (`_start_pot_status_loop`, `_update_pot_labels_with_values`) berdiri mandiri dengan fallback config tanpa bergantung pada tab Auto Pot.

### 🟢 Added & Improved (Auto-Updater)
- **Tombol Cloud Download 1-Klik di Header Atas (`☁️ Update ...`)**:
  - Ketika pembaruan baru terdeteksi saat startup (`silent=True`), aplikasi menampilkan tombol `☁️ Update vX.Y.Z` (atau `☁️ vX.Y.Z` pada Compact Mode) di samping badge status tanpa popup pengganggu saat startup.
  - Mengklik tombol tersebut langsung mengunduh update, menutup aplikasi, memasang pembaruan secara silent, dan membuka ulang aplikasi secara otomatis (disertai guard anti double-click dan `/D` working directory di `updater.bat`).

---

## [v1.5.8] - 2026-12-01

### ⚡ Performance & UI Responsiveness
- **Perpindahan Antar Tab Instan (`tkraise` + Differential Sidebar)**:
  - Mengganti `pack_forget()`/`pack()` pada `select_tab` menjadi tumpukan `grid(row=0, column=0, sticky="nsew")` dengan `frame.tkraise()` agar perpindahan antar tab tidak menghitung ulang layout atau remapping ratusan widget Win32 (`Deteksi Slot`, `Auto Skill`, `Pengaturan`).
  - Menambahkan guard klik tab yang sama dan hanya memperbarui styling 2 tombol sidebar yang berubah (tab lama & tab tujuan), serta membatasi router scroll hanya untuk tab yang sedang aktif.
- **Load Dashboard Cepat Pasca-Login (*Staggered Tab Loading*)**:
  - Setelah login berhasil (`_unlock_app`), aplikasi kini hanya membangun tab **Dashboard** secara sinkron agar Dashboard langsung tampil cepat.
  - Kedelapan tab lainnya dibangun bertahap (*deferred*) tiap `35ms` di latar belakang UI atau otomatis dibangun seketika saat tab diklik (`_ensure_tab_built`).

### 🛠️ Fixed
- **Perbaikan Hover Card Shortcut Nyangkut**:
  - Mengikat event `<Enter>` dan `<Leave>` pada seluruh elemen child card (`sc`, `accent_bar`, `lbl_name`, `hk_badge`) di `_make_shortcut_card` lengkap dengan verifikasi posisi pointer `25ms` serta reset otomatis saat diklik atau berpindah tab.

---

## [v1.5.7] - 2026-12-01

### 🛠️ Fixed & UI Smoothness
- **Eliminasi GDI Scroll Tearing/Shutter (`CTkScrollableFrame`)**:
  - Mengganti banyak listener `<MouseWheel>` bawaan `CTkScrollableFrame` dengan 1 router scroll global terpadu yang melakukan *coalescing* `16ms` (~60Hz), penjagaan batas canvas, serta sinkronisasi repaint (`canvas.update_idletasks()`) pada wheel dan drag scrollbar sehingga tampilan tidak lagi terduplikasi/tersedat saat di-scroll di Windows.
  - Mengganti frame kontainer card dari `"transparent"` ke warna latar solid (`#0B0E14` / `#131822`) untuk mencegah artefak redraw bertumpuk.
- **Tata Ulang Tab Pengaturan (3 Sub-Tab Ringkas)**:
  - Memecah tab Pengaturan yang sebelumnya memanjang menjadi 3 sub-tab (`⚡ Kecepatan & Shortcut`, `⚙️ Parameter Delay`, dan `💾 Profil & Keamanan`) agar muat rapi tanpa scroll panjang.

### ⚡ Performance
- **Optimasi Background Worker (`SkillController`, `FarmerBot`, `TemplateMatcher`)**:
  - Caching hasil resize dan nilai brightness referensi pada `_calc_skill_active_metrics` disertai jalur kalkulasi `numpy` vectorized.
  - Caching kandidat multi-skala ikon Auto Buff (`_get_buff_scale_candidates`) dan konversi `floating_area` 1x per tick.
  - Mengganti scan piksel `getpixel()` di `has_target_monster` dengan `numpy` vectorized / `img.load()`, serta memakai `capture_roi()` saat target monster dicek tanpa perlu frame penuh.
  - Menambahkan `TemplateMatcher.list_image_files()` berbasis `st_mtime_ns`, `np.asarray` di `is_slot_empty`, dan scan berurutan `start_idx` pada `find_empty_storage_slot` untuk batch transfer Auto Hunt/Storage.

### 🟢 Added (Kemudahan Pengguna)
- **Tombol & Hotkey Jeda (`Pause / Resume`)**: Menambahkan tombol `⏸ JEDA` / `▶ LANJUT` di Dashboard dan hotkey global `pause` (default `F6`, dapat diubah di Pengaturan) yang menjeda sementara eksekusi bot, Auto Skill, dan Auto Pot tanpa mereset sesi.
- **Pre-Flight Check Sebelum Mulai**: Memeriksa koneksi jendela game, area kalibrasi mode terkait, serta kesiapan Auto Skill/Auto Pot sebelum dijalankan—menawarkan navigasi langsung ke tab terkait bila masih ada yang kurang.
- **✨ Setup Cepat 1-Klik**: Deteksi jendela game → posisikan ke `(0, 0)` → tempel jendela makro di samping game → jalankan auto-detect bar HP & TP sekaligus.
- **Statistik Sesi Live di Dashboard**: Menampilkan durasi berjalan (`HH:MM:SS`), jumlah item dipindah, item terjual, dan pot terpakai langsung di panel Kontrol Eksekusi.
- **Backup & Pulihkan Profil (`.zip`)**: Fitur Ekspor & Impor `config.json` beserta folder `assets/` ke 1 arsip `.zip` di sub-tab `💾 Profil & Keamanan` (lengkap dengan proteksi path ZipSlip).

---

## [v1.5.6] - 2026-12-01

### ⚡ Performance & Stability
- **Optimasi Template Matcher & Whitelist Caching**:
  - Menambahkan cache in-memory dengan validasi signature file (`mtime` + `size`) pada `TemplateMatcher` untuk gambar template, array OpenCV BGR (`cv2`), serta varian ikon whitelist/blacklist yang sudah di-resize (`cv_small`, `cv_exact`, `cv_needle`).
  - Memindahkan konversi slot ke luar loop pencocokan ikon dan menggunakan `np.asarray` tanpa salinan ekstra untuk memangkas beban CPU dan disk I/O.
- **Screen Capture Micro-Cache & ROI Capture**:
  - Menambahkan micro-cache `40ms` (dengan dukungan `force_refresh`) pada `ScreenCapture.capture_client()` agar worker yang aktif bersamaan tidak menangkap layar penuh berulang secara duplikat.
  - Menambahkan `ScreenCapture.capture_roi()` untuk menangkap area sub-persegi kecil secara langsung.
- **Optimasi Auto Pot Bar Reading**:
  - Mengubah `PotController` agar hanya menangkap ROI gabungan kotak bar HP & TP via `capture_roi()` (bukan `1024x768` penuh setiap `0.2s`) dan mengganti loop `img.getpixel()` dengan akses buffer langsung `img.load()`.
- **Efisiensi UI Loop & Pencegahan Memory Bloat (Overnight Ready)**:
  - Menambahkan state *dirty-checking* dan interval adaptif pada `_set_header_status`, `_update_skill_countdowns`, dan `_update_pot_status` agar widget CustomTkinter tidak terus di-redraw ketika nilai/tab tidak berubah.
  - Membatasi buffer tampilan `txt_log` maksimal `600` baris serta menjaga posisi auto-scroll hanya ketika scrollbar berada di bagian bawah.

### 🎨 UI & UX Improvements
- **Dashboard Bebas Lag Scroll (*Smooth Scrolling*)**:
  - Menghentikan animasi blink/pulse header saat `RUNNING`, menambahkan debounce `55ms` pada hover card shortcut Dashboard untuk mencegah redraw saat scroll, serta menghilangkan nested `CTkScrollableFrame` pada daftar Smart Combo & Auto Buff.
- **Aktivitas 1-Baris & Riwayat Lipat (*User-Friendly Activity Log*)**:
  - Mengganti kotak log permanen di Dashboard menjadi strip ringkas 1 baris (`📋 AKTIVITAS`) dengan tombol **`Lihat Riwayat`** / **`Tutup Riwayat`** agar Dashboard lebih ringkas dan tidak memerlukan scroll.
  - Menyaring pesan teknis per-tick/per-slot secara otomatis (hanya tampil jika opsi **`Detail`** dicentang), sementara safety stop, peringatan penuh, error, dan ringkasan tugas tetap tampil jelas.

---

## [v1.5.5] - 2026-12-01

### 🛠️ Fixed
- **Perbaikan Verifikasi SSL Auto-Updater**: Membundel `certifi` (`cacert.pem`) dan memuat Windows ROOT/CA certificate store di `updater.py` untuk mengatasi error `SSL: CERTIFICATE_VERIFY_FAILED` pada executable Windows, serta pengamanan callback dialog download saat jendela ditutup.

---

## [v1.5.4] - 2026-12-01

### 🛠️ Fixed
- **Resilient Auto-Updater & Instant Manual Update**: Menambahkan fallback web GitHub bebas rate-limit saat pemeriksaan pembaruan, menampilkan pesan error eksplisit pada pengecekan manual, mengarahkan unduhan pembaruan ke `%TEMP%/TantraFarmer_update`, serta langsung mengunduh, memasang, dan me-restart saat pengguna menekan `Cek Update`.

---

## [v1.5.3] - 2026-12-01

### 🎨 Changed & Fixed
- **Migrasi UI Obsidian Dark CustomTkinter**: Pembaruan antarmuka penuh (Login, Header, Sidebar 56px, Dashboard HUD 1 layar, Tab 2–9, dan dialog) lengkap dengan dukungan **Compact Mode (520px)**.
- **Perbaikan Auto Skill & Storage Withdraw**: Pemotongan border ikon Auto Buff, kalibrasi bar quickslot vertikal 2x10 (`1-0` & `F1-F10`), pengamanan trigger tombol hunting `E/R/F`, kartu status mode aktif, dan toggle switch aktif/nonaktif per item di Blacklist Tarik Gudang.

---

## [v1.5.1] - [v1.5.2] - 2026-11-30

### 🛠️ Fixed
- **Installer Silent Update & Perlindungan `config.json`**: Mengutamakan installer `TantraFarmer-Setup.exe` mode silent untuk mengganti seluruh file aplikasi lama dan relaunch otomatis, serta mengecualikan/mem-backup `config.json` agar pengaturan dan kalibrasi pengguna tidak tertimpa saat update.

---

## [v1.4.0] - [v1.5.0] - 2026-11-27

### 🟢 Added & Improved
- **Smart Combo, Target Monster Detection, Auto Buff & Protect/Heal**: Menambahkan rotasi Smart Combo berbasis deteksi cooldown visual, kalibrasi area Target Monster (*auto hold* saat target kosong), deteksi Floating Buff Area otomatis, pemicu darurat Skill Protect/Heal terkalibrasi HP bar, serta perombakan desain GUI modern dan thread-safety capture MSS.

---

## [v1.3.0] - 2026-11-26

### 🟢 Added & Feature Release
- **Fitur Baru: 🧪 Auto Pot HP & TP Berdasarkan Persentase Bar Karakter**:
  - Mendeteksi kondisi HP (Red Bar) dan TP/MP (Blue Bar) secara berkala melalui analisis warna pixel dan screen capture yang hemat sumber daya.
  - Kebal terhadap angka teks/font di atas bar (seperti `56/56` atau `34/34`) melalui *multi-vertical sampling* (15%, 25%, 35%, 80%).
  - Menyediakan threshold picu persentase yang dapat disesuaikan (default: 50%), tombol hotkey bebas (F1-F10, 1-0, E, R, F), dan proteksi *cooldown* agar tidak boros potion saat pemulihan berlangsung.
  - **Fitur Kalibrasi Lengkap**:
    - Tombol `🎯 Calibrate HP Box` & `🎯 Calibrate MP Box` dengan *drag & drop overlay* interaktif di layar.
    - Tombol `🔍 Auto Detect HUD Bar` untuk deteksi otomatis posisi kotak bar HP dan TP langsung dari layar game.
    - Opsi penyesuaian manual koordinat (X, Y, W, H) untuk kebutuhan per-pixel fine-tuning.
    - Tombol & Hotkey global `Shift+End` untuk memeriksa nilai persentase HP & TP saat ini secara langsung (*live test reading*).
  - Terintegrasi penuh dengan Mode Auto Hunt dan dapat dijalankan secara Standalone.

---

## [v1.2.3] - 2026-11-26

### 🛠️ Fixed & Improved
- **Pembedaan Warna & Palet pada Template Matcher (Color Fidelity & Histogram Weighting)**:
  - Menyelesaikan masalah false-positive di mana item yang memiliki siluet/bentuk 3D identik namun berbeda warna/tier (seperti Medali Perunggu vs Medali Emas, Pustika vs Ziva Pustika, Potion merah vs biru) terdeteksi sama saat salah satu di-blacklist.
  - Menambahkan pembobotan `calc_color_fidelity` yang memeriksa perbedaan per-kanal RGB (fokus area 75% grafik item) dan irisan histogram warna 32-bin.
  - Menyelaraskan pemotongan batas slot (`inner_slot` dan `inner_icon`) secara simetris untuk menjaga ketajaman detail ikon dan akurasi pergeseran posisi (jitter/shift 1-2px).

---

## [v1.2.2] - 2026-11-26

### 🛠️ Fixed
- **Perbaikan Error Pemanggilan OCR pada Blacklist Tarik Gudang**:
  - Memperbaiki `AttributeError: 'OCREngine' object has no attribute 'get_item_name_from_tooltip'` saat memeriksa slot Storage ke Inventory.
  - Penarikan dari gudang kini sepenuhnya menggunakan pencocokan visual template ikon (`match_item_in_whitelist`) yang cepat, presisi, dan konsisten dengan sistem Blacklist Simpan & Jual.

---

## [v1.2.1] - 2026-11-26

### 🟢 Added & Improved
- **Fitur Blacklist Penarikan Gudang (Storage $\to$ Inventory) (Resolve #15)**:
  - Menambahkan tab antarmuka baru: **`🚫 Blacklist Tarik Gudang`** untuk mencegah item-item berharga atau cadangan di gudang (seperti Ore, Potion cadangan, Equip simpanan) ikut terambil ke tas dan tidak sengaja terjual.
  - Mendukung pemotongan ikon langsung dari **Slot Gudang (Storage 120 slot)** maupun **Slot Tas (Inventory 24 slot)**, penambahan gambar file manual, serta fallback pencocokan nama via OCR tooltip.
  - Pengaturan threshold match tersendiri di tab Pengaturan (`storage_withdraw_blacklist_match_threshold`).

### 🛠️ Fixed
- **Optimasi Stabilitas Auto Loop Kamera di PC Low-Spec / Mini-PC (Resolve #14)**:
  - Menghadirkan opsi **Mode PC Low-Spec** (dioptimasi khusus untuk Core i3 / RAM 4GB seperti Mini-PC Wearnes MP-8101).
  - Mengatasi masalah kamera berputar-putar tanpa henti dengan:
    1. Memperpanjang jeda pasca *zoom-out* agar animasi kamera mundur terproses penuh sebelum pencarian NPC dimulai.
    2. Memberikan jeda stabilisasi rotasi (*settle delay*) setelah tombol putar dilepas agar GPU terintegrasi sempat merender frame yang tajam tanpa efek kabur (*motion blur / frame drop*).
    3. Impuls putaran lebih halus (durasi tekan tombol lebih pendek) untuk mencegah sudut NPC Ashuri terlewati.
    4. Menambahkan *Recovery Sweep Pass* otomatis jika pada putaran pertama NPC belum terdeteksi.

---

## [v1.2.0] - 2026-11-25

### 🟢 Added & Improved
- **Mode Otomasi Penuh: Siklus Tarik Gudang & Jual ke NPC Merchant (Issue / Task 5)**:
  - Mengotomasi seluruh siklus secara terus-menerus (*end-to-end loop*):
    1. Buka gudang via NPC *Tradesman Abahan* -> Ambil barang sampai tas penuh.
    2. Tutup jendela gudang (`Esc`).
    3. Bergerak lurus ke pedagang (*Jeweler Ashuri*) menggunakan tombol keyboard (`W`) tanpa perlu klik tanah, menghindari hambatan peti toko (*vending stall*).
    4. Buka dialog toko *Jeweler Ashuri* -> Jual semua barang di inventaris.
    5. Tutup dialog toko (`Esc`).
    6. Bergerak mundur kembali ke gudang (*Tradesman Abahan*) menggunakan tombol keyboard (`S`) secara presisi tanpa memutar kamera.
    7. Ulangi siklus secara otomatis hingga gudang kosong atau pengguna menekan hotkey stop (`F12`).
- **Penyelarasan Kamera Otomatis (*Auto Camera Alignment & Zoom-Out*)**:
  - Kamera otomatis melakukan *full zoom-out* (gulir ke bawah) saat makro dimulai.
  - Memutar sudut pandang (panah kiri) hingga garis lurus antara *Tradesman Abahan* dan *Jeweler Ashuri* sejajar dan terkunci secara otomatis.
- **Deteksi Presisi & Cepat Berbasis Binary IoU Matching**:
  - Membedakan nama NPC target dengan akurasi tinggi menggunakan perbandingan bentuk font pixel (IoU ~0.95+), mencegah salah klik pada NPC lain di sekitar seperti *Craftsman Kirika* (skor IoU < 0.20 langsung ditolak).
  - Akselerasi C pada pemindaian warna kuning teks via `ImageChops`, mempercepat deteksi dari 1.200 ms menjadi ~140 ms per frame.
  - Penyesuaian titik klik model karakter NPC tepat di tengah horizontal bawah namanya.
- **Dukungan UI & Shortcut Baru**:
  - Menambahkan radio button Mode *🔄 Siklus Penuh: Tarik Gudang & Jual ke NPC*.
  - Menambahkan tombol aksi cepat *🔄 Auto Loop [F7]* di GUI beserta shortcut keyboard global *F7*.
  - Tab Pengaturan baru untuk durasi jalan (`walk_to_merchant_sec`, `walk_to_storage_sec`) dan opsi penyesuaian navigasi.

---

## [v1.1.2] - 2026-11-24

### 🟢 Added & Improved
- **UI Slider Kecepatan Mouse & Peningkatan Kecepatan Hingga 10x (Issue #13)**:
  - Mengganti pengisian angka desimal manual yang membingungkan dengan komponen Slider Geser Horizontal (`tk.Scale`) 10 level kecepatan: dari *Level 1 (Pelan & Stabil)* hingga *Level 10 (Maksimal 10x Cepat)*.
  - Menjadikan transisi jeda kursor (*settle delay*, durasi *drag*, dan jeda *post-action*) adaptif proporsional terhadap slider, mempercepat pemindahan item hingga ~`0.05` detik per item pada kecepatan maksimal.
- **Installer Windows Resmi (`TantraFarmer-Setup.exe`)**:
  - Menghadirkan installer otomatis via Inno Setup lengkap dengan pembuatan icon shortcut di Desktop dan Start Menu.
  - Menjamin path instalasi tetap permanen di PC pengguna, sehingga setiap pembaruan versi via auto-update selalu tepat sasaran.
- **Deteksi Folder Sementara (Unextracted ZIP Guard)**:
  - Menambahkan dialog peringatan jika pengguna menjalankan makro langsung dari dalam preview ZIP atau folder sementara Windows (`Temp`), mengingatkan pengguna untuk mengekstrak folder terlebih dahulu agar pengaturan dan pembaruan versi tersimpan permanen.

### 🛠️ Fixed
- **Penyegaran Shortcut Keyboard Otomatis (*Auto Re-hook*) (Issue #12)**:
  - Memperbaiki masalah shortcut keyboard (seperti `F9`, `F10`) yang macet / tidak merespon setelah Auto Hunt Loop dihentikan.
  - Aplikasi secara otomatis mendaftarkan ulang seluruh low-level keyboard hook (`WH_KEYBOARD_LL`) di setiap kali makro selesai atau dihentikan.
  - Perbaikan closure thread callback pada shortcut untuk menghindari hambatan eksekusi tugas di antarmuka Tkinter.
- **Keandalan Skrip Auto-Updater**:
  - Skrip batch updater kini menggunakan *Absolute Path* lengkap dari executable yang sedang aktif dan perintah jeda non-interaktif aman (`ping 127.0.0.1`) agar penggantian file executable tidak gagal saat dijalankan di latar belakang (*detached process*).

---

## [v1.1.1] - 2026-11-22

### 🛠️ Fixed & Improved
- **Jeda dan Verifikasi Slot Kosong saat Penjualan ke NPC Merchant (Issue #11)**:
  - Memperbaiki bug visual dan desync item hilang di kursor akibat proses penjualan yang terlalu cepat.
  - Setelah menekan `Enter` untuk konfirmasi penjualan, bot kini secara aktif memverifikasi citra slot inventaris (`is_slot_empty`) hingga item benar-benar terkonfirmasi lenyap dari tas sebelum berpindah ke slot berikutnya.
  - Menambahkan safety timeout (`sell_wait_timeout_sec`, default 2.0s) agar bot tidak macet jika koneksi server game lag.
  - Menambahkan jeda stabilisasi kursor pasca jual (`sell_post_delay_sec`, default 0.35s) yang dapat dikustomisasi di Tab Pengaturan.

---

## [v1.1.0] - 2026-11-22

### 🟢 Added & Improved
- **Mode Compact untuk Layar 1366x768 & Game 800x600 (Issue #8)**:
  - Tombol toggle satu-klik *"🗕 Mode Compact"* / *"🗖 Mode Normal"* pada header aplikasi.
  - Pada Mode Compact, lebar jendela disesuaikan menjadi ~`520px` dan otomatis menempel di samping kanan jendela game (*Snap-to-Game*), mencegah tumpang tindih (*overlap*) pada layar resolusi `1366x768`.
  - Batas minimum ukuran jendela (`minsize`) diperkecil menjadi `(460, 480)` sehingga pengguna bebas mengatur ukuran jendela makro.
  - Tata letak Dashboard dibuat responsif dengan pemisahan baris tombol aksi dan bantuan penempatan jendela.
  - Preferensi mode compact disimpan otomatis di [config.json](file:///home/simple/Personals/tantra/farmer/config.json) (`ui.compact_mode`).
- **Kustomisasi Shortcut Keyboard Semua Fitur (Issue #9)**:
  - Panel konfigurasi baru *"⌨️ Pengaturan Shortcut / Global Hotkeys"* di Tab Pengaturan (Settings).
  - Pengguna dapat mengganti shortcut untuk seluruh aksi: *Mulai Makro* (default `F11`), *Hentikan Makro* (default `F12`), *Storage ke Tas* (`F9`), *Tas ke NPC Merchant* (`F10`), dan *Tutup Popup* (`F8`).
  - Sangat berguna bagi pengguna Remote Desktop (AnyDesk, TeamViewer, RDP) yang tombol `F11`/`F12`-nya sering tertahan atau bentrok.
  - Saat disimpan, hotkey langsung terdaftar ulang secara *live* tanpa perlu restart aplikasi.
  - Seluruh label tombol dan badge status di antarmuka otomatis dinamis menampilkan tombol shortcut yang aktif.

### 🛠️ Fixed
- **Safety Stop Karakter Mati (Respawn Dialog Detection) (Issue #10)**:
  - Melepas pembatasan `is_foreground()` pada pemeriksaan pasif kematian, sehingga deteksi kematian tetap aktif memindai game meskipun pengguna sedang fokus pada jendela lain atau mengontrol lewat Remote Desktop.
  - Memindai seluruh area klien game (*Full Client Match*) tanpa pemotongan statis sehingga kompatibel penuh dengan resolusi game `800x600` maupun `1024x768` di mana pun dialog respawn berada.
  - Menghentikan proses Auto Skill seketika saat deteksi kematian terpicu.
  - Memperbaiki bug status badge di mana badge peringatan merah `🚨 KARAKTER MATI` sebelumnya tertimpa kembali menjadi status `IDLE` oleh blok `finally`.

---

## [v1.0.9] - 2026-11-19

### 🛠️ Fixed & Improved
- **Popup Guard Aktif di Setiap Putaran Auto Hunt Loop**:
  - Memperbaiki masalah di mana Auto Hunt Loop tidak mendeteksi popup penutup jika tidak ada item baru di tas yang siap dipindahkan ke gudang (`items_to_transfer` kosong).
  - Pengecekan `dismiss_storage_popup()` kini aktif di awal setiap siklus Auto Hunt dan dipindai secara responsif tiap ~1.5 detik di sela-sela interval tunggu, sehingga popup Notice / Quiz / Raffle langsung terdeteksi & ditutup seketika.
- **Pencarian Popup di Seluruh Layar (Full Screen Match)**:
  - Melepas batas crop pencarian `(650x600)` sehingga popup yang digeser ke posisi mana pun di jendela game Tantra (`1024x768`) tetap dapat terdeteksi dan ditutup secara presisi.

---

## [v1.0.8] - 2026-11-19

### 🛠️ Fixed
- **Pelepasan Global Hook ESC (Fix Makro Berhenti Sendiri saat Tutup Popup)**:
  - Memperbaiki bug di mana makro tiba-tiba berhenti (`Macro stopped by user`) saat bot mengirim tombol `Esc` untuk menutup popup Notice/Quiz.
  - Hook global `Esc` dilepaskan sepenuhnya sehingga `Esc` tidak lagi memicu abort makro. Tombol penghenti resmi makro tetap murni menggunakan **`[F12]`**.
  - Pengiriman tombol `Esc` oleh bot kini dikirim langsung melalui Win32 message (`PostMessageW WM_KEYDOWN VK_ESCAPE`) ke jendela game Tantra tanpa memicu event keyboard global.

---

## [v1.0.7] - 2026-11-19

### 🟢 Added
- **Filter Pop-Up Penutup Storage Mandiri (Issue #6)**:
  - Panel manajemen *"🛡️ Filter Pop-up Penutup Storage"* di Tab 4 untuk mendeteksi dan menutup popup modal (Notice, Lucky Number, Raffle, Quiz) secara cerdas.
  - Tombol *"✂️ Potong Judul Popup dari Layar..."* untuk memotong judul popup langsung dari layar game menggunakan visual selector interaktif.
  - Prosedur penutupan otomatis: makro memindai header popup yang terdaftar, mengklik tepat pada judul (bukan di tengah sehingga aman dari tombol berbayar Rupiah), lalu mengirimkan `Esc` 1x untuk menutup modal tanpa menutup jendela Storage.
- **Safety Stop saat Karakter Mati / Pop-Up Respawn (Issue #7)**:
  - Deteksi otomatis pop-up konfirmasi kematian karakter: `"If you click 'OK', you will respawn at the last saved location"`.
  - Jika terdeteksi saat Auto Hunt atau Auto Skill, makro seketika berhenti total (`Safety Stop`), mengubah status badge menjadi merah mencolok (`🚨 KARAKTER MATI`), memunculkan log peringatan, serta membunyikan alarm suara agar karakter tidak bergerak tanpa pengawasan.
- **Non-Overwriting Multi-Template Blacklist (Issue #1)**:
  - Saat menambahkan template blacklist (baik Gudang maupun Jual NPC) dengan nama yang sudah ada, sistem tidak lagi menimpa file lama. File otomatis diberi penomoran unik berurutan (`nama_2.png`, `nama_3.png`, dst.) sehingga varian template item bertambah dan tidak ada data sebelumnya yang hilang.
  - Jumlah total item terdaftar kini ditampilkan di judul frame Blacklist: *(X Item Terdaftar)* dan daftar item diurutkan secara alfabetis agar varian item yang sama berkumpul rapi.
- **Tombol Zero-In Window Game ke (0, 0) (Issue #2)**:
  - Tombol `📍 Zero-In (0, 0)` di Dashboard & Tab Kalibrasi Area untuk memposisikan window game Tantra tepat ke koordinat layar `(0, 0)` secara otomatis menggunakan Win32 `SetWindowPos`.
- **Tombol Snap Makro ke Samping Game (Issue #3)**:
  - Tombol `🧲 Snap Samping Game` di Dashboard & Tab Kalibrasi Area untuk menempelkan window makro persis di sisi kanan window game Tantra agar tidak saling menutupi.
- **Scrollable Frame pada Tab Pengaturan & Kalibrasi (Issue #4)**:
  - Tab Pengaturan & Delay dan Tab Kalibrasi Area kini menggunakan canvas scrollable dengan dukungan penuh *mouse wheel* dan scrollbar vertikal. Informasi aplikasi, konfigurasi delay, dan ganti password tidak lagi terpotong pada monitor resolusi kecil/laptop.
- **Adaptive Window Size**:
  - Ukuran window makro otomatis menyesuaikan dengan resolusi monitor pengguna.

### ⚡ Changed
- **Penyederhanaan Menu Blacklist (Issue #5)**:
  - Tombol manual *"Tambah Ikon Gambar..."* dihilangkan dari Tab Blacklist Gudang dan Tab Blacklist Jual NPC; seluruh proses penambahan blacklist difokuskan langsung menggunakan tombol *"✂️ Potong dari Slot Tas..."*.

---

## [v1.0.6] - 2026-11-17

### 🟢 Added
- **Sistem Auto-Updater Otomatis**: Aplikasi kini dapat mendeteksi versi terbaru langsung dari GitHub Releases secara senyap di latar belakang.
- **Pemberitahuan Update di UI**: Tombol notifikasi kuning `⚡ Update vX.X.X Tersedia!` di header aplikasi serta pop-up dialog konfirmasi update.
- **Modal Download dengan Progress Bar**: Menampilkan persentase unduhan (%) dan ukuran file (MB) secara real-time saat mendownload file `.exe` baru.
- **Transisi & Restart Mandiri**: Menggunakan skrip transisi `updater.bat` yang mengganti file `TantraFarmer.exe` lama dengan yang baru tanpa menghapus data kalibrasi `config.json` dan ikon blacklist yang sudah dipotong.
- **Tombol Cek Update Manual**: Disediakan tombol `🔄 Cek Pembaruan (Auto-Update)` pada Tab 7 (Pengaturan) agar user dapat memeriksa pembaruan kapan saja.

### ⚡ Changed
- Repositori diset ke **Public** sehingga auto-updater dapat mengunduh release aset tanpa memerlukan token autentikasi GitHub.
- Module `updater.py` ditambahkan ke `hidden_imports` pada `tantra_farmer.spec`.

---

## [v1.0.5] - 2026-11-17

### 🟢 Added
- **Informasi Versi Aplikasi Terpadu**:
  - Judul jendela aplikasi: `Tantra Farmer Macro v1.0.5`.
  - Badge hijau penanda versi di header samping judul utama.
  - Teks versi di bagian footer bawah aplikasi.
  - Kartu Informasi Aplikasi di Tab 7 (Pengaturan).
- **Shortcut Aksi Cepat Mandiri (Direct Action Hotkeys)**:
  - `[F9]`: Langsung menjalankan **Tarik Storage ke Tas** (`Storage -> Inventory`).
  - `[F10]`: Langsung menjalankan **Jual Tas ke NPC Merchant** (`Inventory -> NPC`).
  - Panel tombol aksi cepat di Dashboard: `📦 Tarik Storage -> Tas [F9]`, `💰 Jual Tas -> NPC [F10]`, dan `🛡️ Tutup Popup Storage [F8]`.
- **Fitur Pengaman Tutup Popup Storage (`F8`)**:
  - Mengatasi kendala jendela Storage tertutup pop-up modal (*Notice*, *Lucky Number*, *Raffle*, *Quiz*).
  - Prosedur aman: klik area teks/judul kiri atas objek (default `X=85, Y=55`) agar tidak memicu tombol berbayar Rupiah di tengah, lalu tekan `Esc` tepat 1x agar jendela Storage tidak ikut tertutup.
  - Opsi checkbox di Tab Storage: *"🛡️ Tutup Otomatis Popup sebelum proses Storage"*.

---

## [v1.0.4] - 2026-11-16

### 🛠️ Fixed
- **Active Window Guard pada Auto Hunt**: Memperbaiki bug di mana screenshot tas pada mode Auto Hunt menangkap tampilan latar belakang GUI aplikasi (bukan game) karena game belum berada di foreground saat loop dimulai.
- Ditambahkan fungsi `is_foreground()` di `window_manager.py` untuk memastikan game Tantra selalu aktif di baris depan sebelum melakukan screen capture.

---

## [v1.0.3] - 2026-11-16

### 🟢 Added
- **Log Real-Time Skor Matching Blacklist Gudang**:
  - Menampilkan skor kemiripan per slot di dashboard pada mode Auto Hunt:
    `[Auto Hunt] Slot #1 [B:1, K:1]: Match 'Amulet'=0.88 (Min:0.50) -> 🛑 BLACKLIST GUDANG`
  - Cache status per slot untuk mencegah banjir (*spam*) log setiap 1.5 detik jika kondisi tas tidak berubah.
- **Pengaturan Khusus Threshold Blacklist Gudang**: Opsi input mandiri di Tab 7: `Threshold Match Blacklist Gudang (0.5 - 1.0)`.

### ⚡ Changed
- **Peningkatan Algoritma Template Matcher (Scale C - Unresized Needle)**: Mengambil potongan tengah ikon asli (1:1 tanpa resizing) untuk mempertahankan ketajaman pixel art, meningkatkan skor kecocokan ikon dari ~0.35 menjadi $\ge 0.80$.

---

## [v1.0.2] - 2026-11-16

### 🟢 Added
- **Live Preview Alat Pemotong Ikon (Crop Tool)**: Menampilkan kotak seleksi dan preview gambar secara real-time saat mouse digeser, serta otomatis mengaktifkan jendela game agar tangkapan layar tidak berwarna abu-abu/blank.
- **Toleransi Kesetaraan Threshold**: Logika matching diperbarui agar jika skor $\ge$ threshold (contoh: `0.70 == 0.70`), item langsung dianggap Blacklist dan TIDAK dieksekusi/dijual.

### 🛠️ Fixed
- Memperbaiki `NameError: name 'container' is not defined` saat menekan tombol "Simpan Pengaturan" di Tab 7.

### ⚡ Changed
- Nilai default seluruh tombol pada `DEFAULT_SKILL_CONFIG` diatur ke `enabled: false` dengan interval `10.0` detik.

---

## [v1.0.1] - 2026-11-15

### 🛠️ Fixed
- **Startup Crash pada Executable Windows**: Memperbaiki error saat file `.exe` dijalankan akibat pemanggilan `simpledialog.askstring` sebelum root Tkinter siap.
- Mengganti dialog login popup dengan layar form login terintegrasi (*in-window login*) yang mulus dan stabil.

---

## [v1.0.0] - 2026-11-15

### 🟢 Added
- Rilis perdana executable standalone untuk Windows (`TantraFarmer.exe`).
- Proteksi keamanan password akses saat membuka aplikasi.
- Fitur Auto Move Inventory ke Storage (120 slot) dan Inventory ke NPC Merchant (Auto Sell).
- Fitur Auto Skill Macro (Slot 1–0, F1–F10, E/R/F) dengan countdown detik mundur real-time.
- Fitur sinkronisasi Auto Skill dengan Mode Auto Hunt.
- Alat kalibrasi koordinat area visual (Select Area) untuk Tas, Gudang, dan Toko Merchant.
- Pipeline GitHub Actions otomatis untuk kompilasi executable Windows (`Build and Release Windows Executable`).
