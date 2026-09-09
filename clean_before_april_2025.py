import os
import sys
import asyncio
from datetime import datetime, timezone
from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.errors import FloodWaitError
from telethon.tl.types import User, Chat, Channel

sys.stdout.reconfigure(encoding='utf-8')
load_dotenv()

API_ID = int(os.getenv("TELEGRAM_API_ID", "0"))
API_HASH = os.getenv("TELEGRAM_API_HASH", "")

# Batas akhir: 31 Maret 2025 23:59:59 UTC (Semua pesan sebelum 1 April 2025)
CUTOFF_DATE = datetime(2025, 4, 1, 0, 0, 0, tzinfo=timezone.utc)

async def ensure_connected(client: TelegramClient, max_retries: int = 5):
    """Memastikan koneksi ke Telegram tetap aktif, otomatis reconnect jika putus."""
    for attempt in range(1, max_retries + 1):
        try:
            if not client.is_connected():
                print(f"[JARINGAN] Menghubungkan ulang ke server Telegram (Percobaan {attempt}/{max_retries})...")
                await client.connect()
            if await client.is_user_authorized():
                return True
        except Exception as e:
            print(f"[JARINGAN] Gagal terhubung ({e}). Menunggu {attempt * 3} detik...")
            await asyncio.sleep(attempt * 3)
    return False

async def run_cleaner():
    client = TelegramClient(
        "cleaner_session", 
        API_ID, 
        API_HASH,
        connection_retries=15,
        retry_delay=3,
        auto_reconnect=True,
        timeout=60
    )
    await client.connect()

    if not await client.is_user_authorized():
        print("[ERROR] Sesi belum login. Buka cleaner.py atau gui.py untuk login terlebih dahulu.")
        return

    me = await client.get_me()
    print(f"\n[OK] Akun login: {me.first_name} {me.last_name or ''} (@{me.username}) | ID: {me.id}")
    print(f"Batas Waktu: Semua pesan sebelum 1 April 2025 (Tahun 2023, 2024, dan Jan-Mar 2025)")

    print("\n--- Opsi Cakupan Obrolan ---")
    print("1. Pindai & Bersihkan SEMUA Obrolan di Akun")
    print("2. Pilih Obrolan Tertentu")
    c_scope = input("Pilih cakupan (1/2, default 1): ").strip() or "1"

    target_dialogs = []
    print("\nMengambil daftar obrolan...")
    async for d in client.iter_dialogs():
        target_dialogs.append(d)

    selected_dialogs = []
    if c_scope == "2":
        print("\n--- 30 Obrolan Teratas ---")
        for idx, d in enumerate(target_dialogs[:30]):
            print(f"[{idx + 1}] {d.name} (ID: {d.id}) [{type(d.entity).__name__}]")
        raw_choices = input("\nMasukkan nomor obrolan (pisahkan koma, misal: 1, 3, 5): ").strip()
        for c in raw_choices.split(","):
            c = c.strip()
            if c.isdigit() and 1 <= int(c) <= len(target_dialogs[:30]):
                selected_dialogs.append(target_dialogs[int(c) - 1])
    else:
        selected_dialogs = target_dialogs

    if not selected_dialogs:
        print("Tidak ada obrolan yang dipilih.")
        await client.disconnect()
        return

    print("\n--- Opsi Pengirim ---")
    print("1. Hanya pesan saya sendiri (Direkomendasikan & Aman)")
    print("2. Semua pesan (Khusus chat pribadi / jika admin grup)")
    c_sender = input("Pilih pengirim (1/2, default 1): ").strip() or "1"
    only_me = (c_sender == "1")

    print("\n--- Mode Eksekusi ---")
    print("1. Simulasi (Dry Run - hitung pesan yang akan dihapus)")
    print("2. Hapus Langsung Permanen")
    c_mode = input("Pilih eksekusi (1/2, default 1): ").strip() or "1"
    dry_run = (c_mode == "1")

    if not dry_run:
        cf = input(f"\n[PERINGATAN] Pesan sebelum 1 April 2025 di {len(selected_dialogs)} obrolan akan DIHAPUS PERMANEN!\nKetik 'Y' untuk konfirmasi eksekusi: ").strip().upper()
        if cf != "Y":
            print("Operasi dibatalkan.")
            await client.disconnect()
            return

    print("\n================ MEMULAI PEMINDAIAN ================")
    grand_matched = 0
    grand_deleted = 0
    chat_summary = []

    for idx, d in enumerate(selected_dialogs):
        chat_title = d.name or "Tanpa Nama"
        print(f"\n[{idx + 1}/{len(selected_dialogs)}] Memproses '{chat_title}' (ID: {d.id})...")

        # Cek dan pastikan koneksi masih hidup sebelum proses tiap chat
        await ensure_connected(client)

        matched_ids = []
        retry_chat = 0
        max_chat_retries = 3

        while retry_chat < max_chat_retries:
            try:
                # Iterasi pesan dari offset_date CUTOFF_DATE langsung
                async for msg in client.iter_messages(d.entity, offset_date=CUTOFF_DATE, limit=None):
                    # Verifikasi tanggal
                    if msg.date >= CUTOFF_DATE:
                        continue

                    # Verifikasi pengirim
                    is_mine = getattr(msg, 'out', False) or msg.sender_id == me.id
                    if only_me and not is_mine:
                        continue

                    matched_ids.append(msg.id)
                break # Berhasil memindai tanpa error jaringan

            except (ConnectionError, OSError, asyncio.TimeoutError) as net_err:
                retry_chat += 1
                print(f"  [JARINGAN DROP] Terputus saat memindai: {net_err}. Mencoba ulang ({retry_chat}/{max_chat_retries})...")
                matched_ids.clear()
                await ensure_connected(client)
                await asyncio.sleep(3)
            except Exception as ex:
                print(f"  [ERROR AKSES] {ex}")
                break

        if matched_ids:
            print(f"  -> Ditemukan {len(matched_ids)} pesan sebelum April 2025.")
            grand_matched += len(matched_ids)
            deleted_this_chat = 0

            if not dry_run:
                # Batch delete per 100 pesan
                for i in range(0, len(matched_ids), 100):
                    batch = matched_ids[i:i+100]
                    batch_success = False
                    batch_retry = 0

                    while not batch_success and batch_retry < 3:
                        try:
                            await ensure_connected(client)
                            await client.delete_messages(d.entity, batch)
                            deleted_this_chat += len(batch)
                            print(f"     Terhapus {deleted_this_chat}/{len(matched_ids)} pesan...")
                            await asyncio.sleep(0.8) # Jeda anti-flood
                            batch_success = True
                        except FloodWaitError as e:
                            print(f"     [RATE LIMIT] Menunggu {e.seconds} detik...")
                            await asyncio.sleep(e.seconds + 1)
                        except (ConnectionError, OSError) as net_err:
                            batch_retry += 1
                            print(f"     [JARINGAN PUTUS] Reconnecting: {net_err}...")
                            await ensure_connected(client)
                            await asyncio.sleep(3)
                        except Exception as ex:
                            print(f"     [ERROR HAPUS] {ex}")
                            break

                grand_deleted += deleted_this_chat

            chat_summary.append({
                "name": chat_title,
                "matched": len(matched_ids),
                "deleted": deleted_this_chat if not dry_run else 0
            })
        else:
            print("  -> Tidak ada pesan sebelum April 2025.")

    print("\n================ RINGKASAN AKHIR ================")
    mode_label = "SIMULASI" if dry_run else "SELESAI DIHAPUS"
    print(f"Status: {mode_label}")
    print(f"Total pesan cocok (2023 - Maret 2025): {grand_matched}")
    if not dry_run:
        print(f"Total pesan berhasil dihapus: {grand_deleted}")

    if chat_summary:
        print("\nDaftar Obrolan yang Terpengaruh:")
        for c in chat_summary:
            if dry_run:
                print(f"- {c['name']}: {c['matched']} pesan akan dihapus")
            else:
                print(f"- {c['name']}: {c['deleted']}/{c['matched']} pesan terhapus")

    print("=================================================")
    await client.disconnect()

if __name__ == "__main__":
    asyncio.run(run_cleaner())
