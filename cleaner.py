import os
import sys
import asyncio
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv
from telegram_engine import TelegramEngine
from telethon.tl.types import User, Chat, Channel

load_dotenv()

async def main_cli():
    engine = TelegramEngine()
    print("\n===========================================")
    print("      TELEGRAM CLEANER PRO (CLI MODE)      ")
    print("===========================================")

    is_auth = await engine.connect()
    if not is_auth:
        phone_input = input("\nMasukkan nomor HP Telegram (contoh: 0896xxx atau +62896xxx): ").strip()
        print("Mengirim kode OTP...")
        await engine.send_auth_code(phone_input)
        code = input("Masukkan kode OTP dari Telegram: ").strip()
        pwd = None
        res = await engine.sign_in_with_code(code)
        if res.get("status") == "password_needed":
            pwd = input("Masukkan Password 2FA: ").strip()
            res = await engine.sign_in_with_code(code, pwd)
        
        if res.get("status") != "success":
            print(f"[ERROR] Gagal login: {res.get('message')}")
            return

    me = await engine.get_me()
    print(f"[OK] Berhasil login sebagai: {me.first_name} (@{me.username or 'tanpa_username'})")

    while True:
        print("\n=== MENU UTAMA ===")
        print("1. Pembersih Pesan Obrolan (dengan Filter Teks/Regex & Tanggal)")
        print("2. Pindai & Keluar dari Grup/Channel Pasif (Auto-Leave)")
        print("0. Keluar")
        
        choice = input("\nPilih menu (0-2): ").strip()
        if choice == "0":
            break
        elif choice == "1":
            await clean_messages_menu(engine)
        elif choice == "2":
            await inactive_leave_menu(engine)

    await engine.disconnect()
    print("\nSelesai. Sampai jumpa!")

async def clean_messages_menu(engine: TelegramEngine):
    print("\nMengambil 30 obrolan terakhir...")
    dialogs = await engine.get_dialogs(limit=30)

    print("\n--- Daftar Obrolan ---")
    for idx, d in enumerate(dialogs):
        print(f"[{idx + 1}] {d['name']} ({d['type']})")

    print(f"[{len(dialogs) + 1}] Masukkan ID / Username obrolan manual")
    print("[0] Kembali")

    c = input("\nPilih nomor obrolan: ").strip()
    if c == "0":
        return
    
    selected_entity = None
    try:
        c_idx = int(c)
        if 1 <= c_idx <= len(dialogs):
            selected_entity = dialogs[c_idx - 1]["entity"]
        elif c_idx == len(dialogs) + 1:
            target_input = input("Masukkan @username atau ID obrolan: ").strip()
            if target_input.lstrip('-').isdigit():
                target_input = int(target_input)
            selected_entity = await engine.client.get_entity(target_input)
    except Exception as e:
        print(f"[ERROR] Pilihan tidak valid: {e}")
        return

    if not selected_entity:
        return

    # Opsi Sender
    print("\n--- Opsi Pengirim ---")
    print("1. Hanya pesan saya sendiri (Default)")
    print("2. Semua pesan")
    sender_opt = input("Pilih (1/2, default 1): ").strip() or "1"
    only_me = (sender_opt == "1")

    # Opsi Hari
    print("\n--- Filter Hari ---")
    print("1. Semua waktu")
    print("2. Lebih lama dari N hari")
    age_opt = input("Pilih (1/2, default 1): ").strip() or "1"
    days_cutoff = None
    if age_opt == "2":
        days_input = input("Berapa hari? (contoh: 30): ").strip()
        days_cutoff = int(days_input) if days_input.isdigit() else None

    # Opsi Kata Kunci / Regex (FITUR 2)
    print("\n--- Filter Kata Kunci / Regex ---")
    print("1. Tanpa filter teks (Hapus semua yang cocok filter waktu)")
    print("2. Filter Kata Kunci / Teks Spesifik")
    print("3. Filter Pola Regular Expression (Regex)")
    kw_opt = input("Pilih (1-3, default 1): ").strip() or "1"
    
    keyword_pattern = None
    is_regex = False
    if kw_opt == "2":
        keyword_pattern = input("Masukkan kata kunci teks: ").strip()
    elif kw_opt == "3":
        keyword_pattern = input("Masukkan pola Regex (contoh: https?://\\S+|#promo): ").strip()
        is_regex = True

    # Dry Run
    print("\n--- Mode Eksekusi ---")
    print("1. Hapus Langsung")
    print("2. Simulasi (Dry Run - hitung pesan)")
    dry_opt = input("Pilih (1/2, default 1): ").strip() or "1"
    dry_run = (dry_opt == "2")

    if not dry_run:
        cf = input("\n[PERINGATAN] Pesan yang dihapus TIDAK BISA kembali! Lanjutkan? (y/N): ").strip().lower()
        if cf != "y":
            print("Dibatalkan.")
            return

    print("\nMemulai pembersihan...")
    res = await engine.clean_messages(
        entity=selected_entity,
        only_me=only_me,
        days_cutoff=days_cutoff,
        keyword_pattern=keyword_pattern,
        is_regex=is_regex,
        dry_run=dry_run,
        progress_callback=lambda d: print(f"-> Dipindai: {d.get('scanned')}, Cocok: {d.get('matched')}, Dihapus: {d.get('deleted')}") if d.get('type') == 'progress' else None
    )

    print("\n=== Hasil Akhir ===")
    print(f"Status: {res['status']}")
    print(f"Total Dipindai: {res['scanned']}")
    print(f"Total Cocok: {res['matched']}")
    print(f"Total Dihapus: {res['deleted']}")

async def inactive_leave_menu(engine: TelegramEngine):
    print("\n=== Pindai Grup / Channel Pasif ===")
    days_str = input("Masukkan batas hari tidak aktif (default: 60): ").strip() or "60"
    days = int(days_str) if days_str.isdigit() else 60

    print(f"Memindai grup & channel tanpa aktivitas selama >= {days} hari...")
    inactive_list = await engine.scan_inactive_dialogs(days_threshold=days)

    if not inactive_list:
        print("Tidak ada grup/channel pasif yang ditemukan.")
        return

    print(f"\nDitemukan {len(inactive_list)} grup/channel pasif:")
    for idx, item in enumerate(inactive_list):
        print(f"[{idx + 1}] [{item['type']}] {item['name']} — Pasif: {item['inactive_days']} hari (Terakhir: {item['last_date']})")

    print("\nPilihan:")
    print("1. Keluar dari SEMUA obrolan pasif ini")
    print("2. Pilih nomor tertentu untuk keluar (contoh: 1,3,5)")
    print("0. Batal")
    
    act = input("Pilih tindakan: ").strip()
    selected_entities = []

    if act == "1":
        selected_entities = [i["entity"] for i in inactive_list]
    elif act == "2":
        nums = input("Masukkan nomor dipisah koma (contoh: 1, 2, 5): ").strip().split(",")
        for n in nums:
            n = n.strip()
            if n.isdigit() and 1 <= int(n) <= len(inactive_list):
                selected_entities.append(inactive_list[int(n) - 1]["entity"])
    else:
        return

    if not selected_entities:
        print("Tidak ada yang dipilih.")
        return

    confirm = input(f"\nYakin ingin keluar dari {len(selected_entities)} grup/channel? (y/N): ").strip().lower()
    if confirm != "y":
        print("Dibatalkan.")
        return

    print("Memproses auto-leave...")
    res = await engine.leave_multiple_dialogs(
        selected_entities,
        progress_callback=lambda d: print(f"-> Keluar: {d.get('left')}/{d.get('total')}...")
    )
    print(f"\nSelesai! Berhasil keluar dari {res['left']} obrolan (Gagal: {res['failed']}).")

if __name__ == "__main__":
    asyncio.run(main_cli())
