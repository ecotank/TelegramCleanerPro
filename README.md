# ⚡ Telegram Cleaner Pro (Ultimate Edition)

Aplikasi Desktop modern berbasis Python & CustomTkinter untuk membersihkan riwayat pesan Telegram massal dengan filter canggih, backup otomatis, dan manajemen obrolan.

---

## 🌟 Fitur Utama

1. **🧹 Pembersih Pesan Cerdas**:
   - **Date Range Picker**: Filter rentang tanggal awal & akhir (dengan preset cepat *2023 - Mar 2025*, *30 Hari*, *1 Tahun*).
   - **Filter Jenis Media**: Hapus spesifik Foto, Video, Voice/Audio, Dokumen, atau Stiker/GIF.
   - **Filter Tipe Pesan**: Hapus pesan terusan (*forwarded*) atau pesan berisi link URL.
   - **📚 Kamus Kata (Wordlist Dictionary)**: Otomatis mendeteksi 130+ kata terlarang, makian, pornografi, singkatan chat (*vcs, ajg, kntl, bo, dll.*) via file `keywords.txt`.
   - **🔍 Simulasi (Dry Run)**: Hitung pesan yang cocok sebelum dihapus permanen.

2. **📦 Backup & Ekspor Riwayat**:
   - Otomatis mencadangkan pesan ke file `.json` atau `.txt` sebelum dihapus ke folder `backups/`.

3. **👥 Multi-Chat Batch Selection**:
   - Centang dan bersihkan banyak grup/channel sekaligus dalam satu kali klik.

4. **⏰ Penjadwal Otomatis (Background Scheduler)**:
   - Bersihkan obrolan secara berkala di latar belakang setiap N jam.

5. **🚪 Auto-Leave Chat Pasif**:
   - Pindai grup/channel mati tanpa aktivitas > N hari lalu keluar massal.

6. **👥 Manajemen Multi-Akun**:
   - Dukungan login dan beralih beberapa nomor akun Telegram dengan mudah.

---

## 🚀 Cara Menjalankan (Untuk Teman / Pengguna Baru)

### Langkah 1: Persiapan
1. Pastikan komputer sudah terinstall **Python 3.10+** (Centang *"Add Python to PATH"* saat install).
2. Dapatkan `api_id` dan `api_hash` gratis dari [my.telegram.org](https://my.telegram.org) -> Menu *API development tools*.

### Langkah 2: Menjalankan Aplikasi
- **Cara Praktis (Windows)**: Cukup klik ganda file **`run.bat`**.
- **Cara Manual (Terminal / PowerShell)**:
  ```powershell
  pip install -r requirements.txt
  python gui.py
  ```

---

## 🔒 Privasi & Keamanan
- Kredensial dan sesi Telegram tersimpan secara lokal di komputer masing-masing (`.env` dan `*.session`).
- Jangan membagikan file `.env` atau `*.session` pribadi ke orang lain.
