import os
import re
import json
import glob
import asyncio
import threading
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Callable, Optional, Set
from dotenv import load_dotenv
from telethon import TelegramClient, functions
from telethon.errors import (
    FloodWaitError,
    SessionPasswordNeededError,
    PhoneCodeInvalidError,
    PasswordHashInvalidError
)
from telethon.tl.types import (
    User, Chat, Channel,
    MessageMediaPhoto, MessageMediaDocument, MessageMediaWebPage,
    DocumentAttributeVideo, DocumentAttributeAudio, DocumentAttributeSticker,
    DocumentAttributeAnimated, MessageMediaContact, MessageMediaGeo
)
from telethon.tl.functions.channels import LeaveChannelRequest
from telethon.tl.functions.messages import DeleteChatUserRequest

load_dotenv()

BACKUP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backups")
os.makedirs(BACKUP_DIR, exist_ok=True)

class TelegramEngine:
    def __init__(self, api_id: Optional[int] = None, api_hash: Optional[str] = None, session_name: str = "cleaner_session"):
        self.api_id = api_id or int(os.getenv("TELEGRAM_API_ID", "0"))
        self.api_hash = api_hash or os.getenv("TELEGRAM_API_HASH", "")
        self.session_name = session_name
        self.client: Optional[TelegramClient] = None
        self._phone_code_hash: Optional[str] = None
        self._phone: Optional[str] = None

    def init_client(self):
        if not self.client and self.api_id and self.api_hash:
            self.client = TelegramClient(
                self.session_name,
                self.api_id,
                self.api_hash,
                connection_retries=15,
                retry_delay=3,
                auto_reconnect=True,
                timeout=60
            )

    async def connect(self) -> bool:
        if not self.api_id or not self.api_hash:
            return False
        self.init_client()
        if not self.client:
            return False
        if not self.client.is_connected():
            await self.client.connect()
        return await self.client.is_user_authorized()

    async def disconnect(self):
        if self.client and self.client.is_connected():
            await self.client.disconnect()
            self.client = None

    def format_phone(self, phone: str) -> str:
        phone = phone.strip().replace(" ", "").replace("-", "")
        if phone.startswith("08"):
            phone = "+628" + phone[2:]
        elif not phone.startswith("+"):
            phone = "+" + phone
        return phone

    async def send_auth_code(self, phone: str) -> Dict[str, Any]:
        self.init_client()
        if not self.client.is_connected():
            await self.client.connect()
        
        self._phone = self.format_phone(phone)
        res = await self.client.send_code_request(self._phone)
        self._phone_code_hash = res.phone_code_hash
        return {"status": "code_sent", "phone": self._phone, "hash": self._phone_code_hash}

    async def sign_in_with_code(self, code: str, password: Optional[str] = None) -> Dict[str, Any]:
        try:
            await self.client.sign_in(phone=self._phone, code=code, phone_code_hash=self._phone_code_hash)
            return {"status": "success"}
        except SessionPasswordNeededError:
            if password:
                try:
                    await self.client.sign_in(password=password)
                    return {"status": "success"}
                except PasswordHashInvalidError:
                    return {"status": "error", "message": "Password 2FA salah!"}
            return {"status": "password_needed"}
        except PhoneCodeInvalidError:
            return {"status": "error", "message": "Kode OTP salah atau kadaluarsa!"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    async def get_me(self):
        if not self.client or not await self.client.is_user_authorized():
            return None
        return await self.client.get_me()

    # ------------------ MULTI-AKUN (FITUR 7) ------------------
    def list_saved_sessions(self) -> List[str]:
        base_dir = os.path.dirname(os.path.abspath(__file__))
        sessions = [
            os.path.splitext(os.path.basename(f))[0] 
            for f in glob.glob(os.path.join(base_dir, "*.session"))
        ]
        return sorted(list(set(sessions)))

    async def switch_session(self, session_name: str) -> bool:
        await self.disconnect()
        self.session_name = session_name
        self.init_client()
        return await self.connect()

    # ------------------ DIALOGS ------------------
    async def get_dialogs(self, limit: int = 200) -> List[Dict[str, Any]]:
        self.init_client()
        if not await self.client.is_user_authorized():
            return []

        dialog_list = []
        async for d in self.client.iter_dialogs(limit=limit):
            entity_type = "Grup"
            if isinstance(d.entity, User):
                entity_type = "Private"
            elif isinstance(d.entity, Channel):
                entity_type = "Channel" if getattr(d.entity, 'broadcast', False) else "Supergroup"
            elif isinstance(d.entity, Chat):
                entity_type = "Group"

            last_date = d.date.strftime("%Y-%m-%d %H:%M") if d.date else "-"
            name = d.name or "Tanpa Nama"

            dialog_list.append({
                "id": d.id,
                "name": name,
                "type": entity_type,
                "unread_count": d.unread_count,
                "last_date": last_date,
                "entity": d.entity,
                "raw_date": d.date
            })
        return dialog_list

    # ------------------ MEDIA TYPE DETECTOR (FITUR 3 & 6) ------------------
    def classify_message_media(self, msg) -> str:
        """Mengidentifikasi tipe media/pesan: photo, video, audio, voice, document, sticker, link, text"""
        if not msg.media:
            # Periksa apakah teks mengandung URL
            text = msg.text or ""
            if "http://" in text or "https://" in text or "t.me/" in text:
                return "link"
            return "text"

        media = msg.media
        if isinstance(media, MessageMediaPhoto):
            return "photo"
        elif isinstance(media, MessageMediaDocument) and media.document:
            attrs = media.document.attributes or []
            for attr in attrs:
                if isinstance(attr, DocumentAttributeVideo):
                    return "video"
                elif isinstance(attr, DocumentAttributeAudio):
                    return "voice" if getattr(attr, 'voice', False) else "audio"
                elif isinstance(attr, (DocumentAttributeSticker, DocumentAttributeAnimated)):
                    return "sticker"
            return "document"
        elif isinstance(media, MessageMediaWebPage):
            return "link"
        
        return "other_media"

    # ------------------ BACKUP & EKSPOR (FITUR 2) ------------------
    def export_messages_to_file(self, chat_name: str, chat_id: int, messages_data: List[Dict[str, Any]], export_format: str = "json") -> str:
        safe_title = re.sub(r'[\\/*?:"<>|]', '_', chat_name)[:30]
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"backup_{safe_title}_{chat_id}_{timestamp}.{export_format}"
        filepath = os.path.join(BACKUP_DIR, filename)

        if export_format == "json":
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump({
                    "chat_name": chat_name,
                    "chat_id": chat_id,
                    "exported_at": datetime.now(timezone.utc).isoformat(),
                    "total_messages": len(messages_data),
                    "messages": messages_data
                }, f, ensure_ascii=False, indent=2, default=str)
        else: # txt format
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(f"=== BACKUP RIWAYAT OBROLAN: {chat_name} (ID: {chat_id}) ===\n")
                f.write(f"Waktu Backup: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"Total Pesan: {len(messages_data)}\n")
                f.write("=" * 60 + "\n\n")
                for m in messages_data:
                    f.write(f"[{m.get('date')}] ID: {m.get('id')} | Sender: {m.get('sender_name', 'Unknown')} (ID: {m.get('sender_id')}):\n")
                    f.write(f"{m.get('text', '')}\n")
                    if m.get('media_type') != 'text':
                        f.write(f"[Media: {m.get('media_type')}]\n")
                    f.write("-" * 40 + "\n")

        return filepath

    @staticmethod
    def load_keywords_from_file(filepath: str = "keywords.txt") -> List[str]:
        """Membaca daftar kata kunci dari file kamus kata (mengabaikan komentar #)."""
        if not os.path.isabs(filepath):
            filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), filepath)
        if not os.path.exists(filepath):
            return []
        keywords = []
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    keywords.append(line)
        return keywords

    # ------------------ PEMBERSIH UTAMA (SEMUA FITUR 1 - 6 + KAMUS) ------------------
    async def clean_messages(
        self,
        entity: Any,
        only_me: bool = True,
        start_date: Optional[datetime] = None,   # FITUR 1: Date Range Awal
        end_date: Optional[datetime] = None,     # FITUR 1: Date Range Akhir
        allowed_media_types: Optional[Set[str]] = None, # FITUR 3: Filter Media (photo, video, voice, doc, sticker, text)
        only_forwards: bool = False,             # FITUR 6: Forwarded only
        only_links: bool = False,                # FITUR 6: Links only
        keyword_pattern: Optional[str] = None,
        keywords_list: Optional[List[str]] = None, # KAMUS KATA FILTER
        is_regex: bool = False,
        backup_before_delete: bool = False,      # FITUR 2: Backup Otomatis
        dry_run: bool = False,
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        cancel_event: Optional[asyncio.Event] = None
    ) -> Dict[str, Any]:
        
        me = await self.client.get_me()
        me_id = me.id

        # Gabungkan kata kunci manual dan daftar kata dari kamus kata
        patterns = []
        if keyword_pattern and keyword_pattern.strip():
            if is_regex:
                patterns.append(keyword_pattern.strip())
            else:
                patterns.append(re.escape(keyword_pattern.strip()))
        if keywords_list:
            for kw in keywords_list:
                if kw and kw.strip():
                    patterns.append(re.escape(kw.strip()))

        regex_compiled = None
        if patterns:
            combined_pattern = "|".join(patterns)
            try:
                regex_compiled = re.compile(combined_pattern, re.IGNORECASE)
            except re.error as e:
                return {"status": "error", "message": f"Pola kata kunci tidak valid: {e}"}

        total_scanned = 0
        total_matched = 0
        total_deleted = 0
        batch_ids = []
        messages_to_backup = []

        entities_to_scan = [entity]
        migrated_id = getattr(entity, 'migrated_from_chat_id', None)
        if migrated_id:
            try:
                migrated_entity = await self.client.get_entity(migrated_id)
                entities_to_scan.append(migrated_entity)
            except Exception:
                pass

        for target_ent in entities_to_scan:
            if cancel_event and cancel_event.is_set():
                break

            target_name = getattr(target_ent, 'title', None) or getattr(target_ent, 'first_name', 'Target')
            
            approx_total = 0
            try:
                async for last_m in self.client.iter_messages(target_ent, limit=1):
                    approx_total = last_m.id
            except Exception:
                pass

            if progress_callback:
                progress_callback({
                    "type": "log",
                    "message": f"Memindai '{target_name}' (Estimasi ~{approx_total} pesan)..."
                })

            # Parameter offset date jika end_date diisi
            iter_kwargs = {"limit": None}
            if end_date:
                iter_kwargs["offset_date"] = end_date

            async for msg in self.client.iter_messages(target_ent, **iter_kwargs):
                if cancel_event and cancel_event.is_set():
                    break

                total_scanned += 1

                # 1. Filter Pengirim
                is_my_message = (
                    getattr(msg, 'out', False) is True
                    or msg.sender_id == me_id
                    or (getattr(msg, 'from_id', None) and getattr(msg.from_id, 'user_id', None) == me_id)
                )
                if only_me and not is_my_message:
                    if progress_callback and total_scanned % 50 == 0:
                        progress_callback({
                            "type": "progress", "scanned": total_scanned, "approx_total": approx_total,
                            "matched": total_matched, "deleted": total_deleted, "dry_run": dry_run
                        })
                    continue

                # 2. Filter Rentang Tanggal (FITUR 1)
                msg_date = msg.date
                if end_date and msg_date and msg_date > end_date:
                    continue
                if start_date and msg_date and msg_date < start_date:
                    continue

                # 3. Filter Pesan Terusan (FITUR 6)
                if only_forwards and not msg.fwd_from:
                    continue

                # 4. Filter Jenis Media (FITUR 3)
                media_type = self.classify_message_media(msg)
                if only_links and media_type != "link" and not ("http://" in (msg.text or "") or "https://" in (msg.text or "")):
                    continue

                if allowed_media_types and len(allowed_media_types) > 0:
                    if media_type not in allowed_media_types:
                        continue

                # 5. Filter Kata Kunci / Regex
                msg_text = msg.text or msg.raw_text or (msg.message or "")
                if regex_compiled and not regex_compiled.search(msg_text):
                    continue

                total_matched += 1
                batch_ids.append(msg.id)

                if backup_before_delete:
                    messages_to_backup.append({
                        "id": msg.id,
                        "date": msg.date.isoformat() if msg.date else None,
                        "sender_id": msg.sender_id,
                        "text": msg_text,
                        "media_type": media_type
                    })

                # Batch delete per 100
                if len(batch_ids) >= 100:
                    if not dry_run:
                        try:
                            await self.client.delete_messages(target_ent, batch_ids)
                            total_deleted += len(batch_ids)
                            await asyncio.sleep(0.8)
                        except FloodWaitError as e:
                            if progress_callback:
                                progress_callback({"type": "log", "message": f"[RATE LIMIT] Menunggu {e.seconds} detik..."})
                            await asyncio.sleep(e.seconds + 1)
                            await self.client.delete_messages(target_ent, batch_ids)
                            total_deleted += len(batch_ids)
                        except Exception as ex:
                            if progress_callback:
                                progress_callback({"type": "log", "message": f"[ERROR] Gagal hapus batch: {ex}"})
                    batch_ids = []

                if progress_callback and total_scanned % 20 == 0:
                    progress_callback({
                        "type": "progress", "scanned": total_scanned, "approx_total": approx_total,
                        "matched": total_matched, "deleted": total_deleted, "dry_run": dry_run
                    })

            # Sisa batch
            if batch_ids:
                if not dry_run:
                    try:
                        await self.client.delete_messages(target_ent, batch_ids)
                        total_deleted += len(batch_ids)
                    except FloodWaitError as e:
                        if progress_callback:
                            progress_callback({"type": "log", "message": f"[RATE LIMIT] Menunggu {e.seconds} detik..."})
                        await asyncio.sleep(e.seconds + 1)
                        await self.client.delete_messages(target_ent, batch_ids)
                        total_deleted += len(batch_ids)
                    except Exception as ex:
                        if progress_callback:
                            progress_callback({"type": "log", "message": f"[ERROR] Gagal hapus sisa batch: {ex}"})
                batch_ids = []

        backup_file_path = None
        if backup_before_delete and messages_to_backup:
            chat_name = getattr(entity, 'title', None) or getattr(entity, 'first_name', 'Chat')
            chat_id = getattr(entity, 'id', 0)
            backup_file_path = self.export_messages_to_file(chat_name, chat_id, messages_to_backup, export_format="json")
            if progress_callback:
                progress_callback({"type": "log", "message": f"[BACKUP] Tersimpan di: {backup_file_path}"})

        return {
            "status": "completed",
            "scanned": total_scanned,
            "matched": total_matched,
            "deleted": total_deleted,
            "dry_run": dry_run,
            "backup_file": backup_file_path,
            "cancelled": bool(cancel_event and cancel_event.is_set())
        }

    # ------------------ MULTI-CHAT BATCH CLEANER (FITUR 4) ------------------
    async def clean_multiple_dialogs(
        self,
        dialog_entities: List[Any],
        clean_kwargs: Dict[str, Any],
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        cancel_event: Optional[asyncio.Event] = None
    ) -> Dict[str, Any]:
        total_chats = len(dialog_entities)
        aggregate_scanned = 0
        aggregate_matched = 0
        aggregate_deleted = 0
        results_per_chat = []

        for idx, ent in enumerate(dialog_entities):
            if cancel_event and cancel_event.is_set():
                break

            c_name = getattr(ent, 'title', None) or getattr(ent, 'first_name', 'Chat')
            if progress_callback:
                progress_callback({
                    "type": "multi_chat_progress",
                    "current_chat": idx + 1,
                    "total_chats": total_chats,
                    "chat_name": c_name
                })

            res = await self.clean_messages(
                entity=ent,
                progress_callback=progress_callback,
                cancel_event=cancel_event,
                **clean_kwargs
            )

            aggregate_scanned += res.get("scanned", 0)
            aggregate_matched += res.get("matched", 0)
            aggregate_deleted += res.get("deleted", 0)
            results_per_chat.append({"name": c_name, "res": res})

            await asyncio.sleep(1) # Jeda antar chat

        return {
            "status": "completed",
            "total_chats": total_chats,
            "aggregate_scanned": aggregate_scanned,
            "aggregate_matched": aggregate_matched,
            "aggregate_deleted": aggregate_deleted,
            "chat_results": results_per_chat,
            "cancelled": bool(cancel_event and cancel_event.is_set())
        }

    # ------------------ AUTO-LEAVE CHAT PASIF ------------------
    async def scan_inactive_dialogs(
        self,
        days_threshold: int = 60,
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        cancel_event: Optional[asyncio.Event] = None
    ) -> List[Dict[str, Any]]:
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_threshold)
        inactive_list = []
        scanned_count = 0

        async for d in self.client.iter_dialogs():
            if cancel_event and cancel_event.is_set():
                break

            if not isinstance(d.entity, (Chat, Channel)):
                continue

            scanned_count += 1
            last_date = d.date

            if not last_date or last_date < cutoff_date:
                inactive_days = (datetime.now(timezone.utc) - last_date).days if last_date else 9999
                inactive_list.append({
                    "id": d.id,
                    "name": d.name or "Tanpa Nama",
                    "type": "Channel" if getattr(d, 'is_channel', False) else "Grup",
                    "inactive_days": inactive_days,
                    "last_date": last_date.strftime("%Y-%m-%d %H:%M") if last_date else "Tidak Ada Data",
                    "entity": d.entity
                })

            if progress_callback and scanned_count % 10 == 0:
                progress_callback({
                    "type": "scan_progress",
                    "scanned": scanned_count,
                    "inactive_found": len(inactive_list)
                })

        return inactive_list

    async def leave_dialog(self, entity: Any) -> bool:
        for attempt in range(2):
            try:
                if isinstance(entity, Channel):
                    try:
                        await self.client(LeaveChannelRequest(entity))
                    except Exception:
                        pass
                    await self.client.delete_dialog(entity)
                    return True
                elif isinstance(entity, Chat):
                    me = await self.client.get_me()
                    try:
                        await self.client(DeleteChatUserRequest(chat_id=entity.id, user_id=me.id))
                    except Exception:
                        pass
                    await self.client.delete_dialog(entity)
                    return True
                return False
            except FloodWaitError as e:
                if attempt == 0:
                    await asyncio.sleep(e.seconds + 1)
                    continue
                return False
            except Exception:
                return False
        return False

    async def leave_multiple_dialogs(
        self,
        entities: List[Any],
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        cancel_event: Optional[asyncio.Event] = None
    ) -> Dict[str, Any]:
        left_count = 0
        failed_count = 0

        for idx, ent in enumerate(entities):
            if cancel_event and cancel_event.is_set():
                break

            success = await self.leave_dialog(ent)
            if success:
                left_count += 1
            else:
                failed_count += 1

            if progress_callback:
                progress_callback({
                    "type": "leave_progress",
                    "current": idx + 1,
                    "total": len(entities),
                    "left": left_count,
                    "failed": failed_count
                })

            await asyncio.sleep(1.5)

        return {
            "status": "completed",
            "total": len(entities),
            "left": left_count,
            "failed": failed_count,
            "cancelled": bool(cancel_event and cancel_event.is_set())
        }
