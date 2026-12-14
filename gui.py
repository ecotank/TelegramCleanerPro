import os
import sys
import threading
import asyncio
import subprocess
import webbrowser
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional, Set
import customtkinter as ctk
from tkinter import messagebox

from telegram_engine import TelegramEngine, BACKUP_DIR

# Theme configuration (Vercel-inspired Light & Dark)
ctk.set_appearance_mode("Dark")
_BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
_THEME_PATH = os.path.join(_BASE_DIR, "vercel_theme.json")
ctk.set_default_color_theme(_THEME_PATH if os.path.exists(_THEME_PATH) else "blue")

THEME = {
    "bg": ("#FAFAFA", "#000000"),
    "surface": ("#FFFFFF", "#0A0A0A"),
    "subtle": ("#F4F4F5", "#111111"),
    "border": ("#E4E4E7", "#27272A"),
    "text": ("#09090B", "#FAFAFA"),
    "muted": ("#71717A", "#A1A1AA"),
    "primary_bg": ("#09090B", "#FAFAFA"),
    "primary_fg": ("#FAFAFA", "#09090B"),
    "primary_hover": ("#27272A", "#E4E4E7"),
    "accent": ("#0070F3", "#3291FF"),
    "success": ("#16A34A", "#22C55E"),
    "warning": ("#D97706", "#F59E0B"),
    "danger": ("#DC2626", "#EF4444"),
    "danger_hover": ("#B91C1C", "#DC2626"),
}

class TelegramCleanerGUI(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Telegram Cleaner Pro")
        self.geometry("1060x780")
        self.minsize(960, 680)
        self.configure(fg_color=THEME["bg"])

        self.engine = TelegramEngine()
        self.loop = asyncio.new_event_loop()
        self.worker_thread = threading.Thread(target=self._run_async_loop, daemon=True)
        self.worker_thread.start()

        self.cancel_event = None
        self.dialogs_cache: List[Dict[str, Any]] = []
        self.selected_dialog = None
        self.multi_chat_checkboxes: List[ctk.CTkCheckBox] = []
        self.inactive_dialogs: List[Dict[str, Any]] = []
        self.inactive_checkboxes: List[ctk.CTkCheckBox] = []

        # Scheduler State
        self.scheduler_running = False
        self.scheduler_thread = None

        self._create_widgets()
        self.after(200, self._check_auth_status)
        self.after(300, self._refresh_wordlist_count)

    def _run_async_loop(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def run_coro(self, coro, callback=None):
        def _wrapper():
            future = asyncio.run_coroutine_threadsafe(coro, self.loop)
            try:
                result = future.result()
                if callback:
                    self.after(0, lambda r=result: callback(r))
            except Exception as e:
                err_msg = str(e)
                self.after(0, lambda err=err_msg: self._on_error(err))

        threading.Thread(target=_wrapper, daemon=True).start()

    def _toggle_appearance_mode(self):
        current = ctk.get_appearance_mode()
        if current == "Dark":
            ctk.set_appearance_mode("Light")
            self.btn_theme_toggle.configure(text="Dark Mode")
        else:
            ctk.set_appearance_mode("Dark")
            self.btn_theme_toggle.configure(text="Light Mode")

    def _on_error(self, error):
        self.log(f"[ERROR] {error}")
        messagebox.showerror("Terjadi Kesalahan", str(error))

    def _create_widgets(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Header Frame
        header_frame = ctk.CTkFrame(
            self, height=56, corner_radius=0,
            fg_color=THEME["surface"], border_width=1, border_color=THEME["border"]
        )
        header_frame.grid(row=0, column=0, sticky="ew", padx=0, pady=0)
        header_frame.grid_columnconfigure(1, weight=1)

        title_lbl = ctk.CTkLabel(
            header_frame,
            text="Telegram Cleaner Pro",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=THEME["text"]
        )
        title_lbl.grid(row=0, column=0, padx=20, pady=12, sticky="w")

        self.user_status_lbl = ctk.CTkLabel(
            header_frame, 
            text="● Belum Login", 
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=THEME["danger"]
        )
        self.user_status_lbl.grid(row=0, column=1, padx=15, pady=12, sticky="e")

        self.btn_theme_toggle = ctk.CTkButton(
            header_frame,
            text="Light Mode",
            width=96,
            height=30,
            corner_radius=6,
            fg_color="transparent",
            border_width=1,
            border_color=THEME["border"],
            text_color=THEME["text"],
            hover_color=THEME["subtle"],
            command=self._toggle_appearance_mode
        )
        self.btn_theme_toggle.grid(row=0, column=2, padx=(0, 8), pady=12)

        self.btn_refresh_auth = ctk.CTkButton(
            header_frame,
            text="Reconnect",
            width=96,
            height=30,
            corner_radius=6,
            fg_color=THEME["primary_bg"],
            text_color=THEME["primary_fg"],
            hover_color=THEME["primary_hover"],
            command=self._check_auth_status
        )
        self.btn_refresh_auth.grid(row=0, column=3, padx=(0, 20), pady=12)

        # Main Tabview (6 Tabs)
        self.tabview = ctk.CTkTabview(
            self,
            corner_radius=8,
            fg_color=THEME["surface"],
            border_width=1,
            border_color=THEME["border"],
            segmented_button_fg_color=THEME["subtle"],
            segmented_button_selected_color=THEME["border"],
            segmented_button_selected_hover_color=THEME["border"],
            segmented_button_unselected_color=THEME["subtle"],
            segmented_button_unselected_hover_color=THEME["border"],
            text_color=THEME["text"]
        )
        self.tabview.grid(row=1, column=0, sticky="nsew", padx=16, pady=14)

        self.tab_cleaner = self.tabview.add("Pembersih Pesan")
        self.tab_backup = self.tabview.add("Backup & Ekspor")
        self.tab_scheduler = self.tabview.add("Penjadwal")
        self.tab_inactive = self.tabview.add("Auto-Leave")
        self.tab_account = self.tabview.add("Multi-Akun")
        self.tab_tutorial = self.tabview.add("Panduan")

        self._setup_cleaner_tab()
        self._setup_backup_tab()
        self._setup_scheduler_tab()
        self._setup_inactive_tab()
        self._setup_account_tab()
        self._setup_tutorial_tab()

    # =========================================================================
    # TAB 1: PEMBERSIH PESAN (DATE RANGE, MEDIA, MULTI-CHAT, BACKUP, REGEX)
    # =========================================================================
    def _setup_cleaner_tab(self):
        tab = self.tab_cleaner
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        # Left Column: Chat Selector (Single & Multi-Chat Mode)
        left_frame = ctk.CTkFrame(tab)
        left_frame.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(5, 5), pady=5)
        left_frame.grid_columnconfigure(0, weight=1)
        left_frame.grid_rowconfigure(4, weight=1)

        chat_hdr_frame = ctk.CTkFrame(left_frame, fg_color="transparent")
        chat_hdr_frame.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 5))
        ctk.CTkLabel(chat_hdr_frame, text="Pilih Obrolan Target", font=ctk.CTkFont(size=14, weight="bold")).pack(side="left")

        # Multi-Chat Toggle (FITUR 4)
        self.multi_chat_mode_var = ctk.BooleanVar(value=False)
        self.chk_multi_mode = ctk.CTkSwitch(
            chat_hdr_frame, 
            text="Multi-Chat (Banyak Grup)", 
            variable=self.multi_chat_mode_var,
            command=self._on_toggle_multi_mode
        )
        self.chk_multi_mode.pack(side="right")

        # Search box & Refresh
        search_box_frame = ctk.CTkFrame(left_frame, fg_color="transparent")
        search_box_frame.grid(row=1, column=0, sticky="ew", padx=10, pady=2)
        search_box_frame.grid_columnconfigure(0, weight=1)

        self.search_entry = ctk.CTkEntry(search_box_frame, placeholder_text="Cari nama chat / ID...")
        self.search_entry.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        self.search_entry.bind("<KeyRelease>", self._filter_dialogs_list)

        self.btn_load_dialogs = ctk.CTkButton(search_box_frame, text="Muat Chat", width=90, command=self._load_dialogs)
        self.btn_load_dialogs.grid(row=0, column=1)

        # Input ID Manual
        manual_id_frame = ctk.CTkFrame(left_frame, fg_color="transparent")
        manual_id_frame.grid(row=2, column=0, sticky="ew", padx=10, pady=2)
        manual_id_frame.grid_columnconfigure(0, weight=1)

        self.manual_id_entry = ctk.CTkEntry(manual_id_frame, placeholder_text="Ketik ID manual (misal: -4014810939)")
        self.manual_id_entry.grid(row=0, column=0, sticky="ew", padx=(0, 5))

        self.btn_select_manual = ctk.CTkButton(manual_id_frame, text="Pilih ID", width=90, fg_color=THEME["primary_bg"], text_color=THEME["primary_fg"], hover_color=THEME["primary_hover"], command=self._select_manual_id)
        self.btn_select_manual.grid(row=0, column=1)

        # Multi-Chat Select All / Deselect All Action Bar
        self.multi_action_bar = ctk.CTkFrame(left_frame, fg_color="transparent")
        self.btn_multi_all = ctk.CTkButton(self.multi_action_bar, text="Pilih Semua", width=85, command=self._select_all_multi_chats)
        self.btn_multi_all.pack(side="left", padx=(0, 5))
        self.btn_multi_none = ctk.CTkButton(self.multi_action_bar, text="Batal Pilih", width=85, command=self._deselect_all_multi_chats)
        self.btn_multi_none.pack(side="left")

        # Scrollable Dialog List
        self.dialog_scroll_frame = ctk.CTkScrollableFrame(left_frame, label_text="Daftar Obrolan", fg_color=THEME["surface"], label_fg_color=THEME["subtle"], label_text_color=THEME["text"])
        self.dialog_scroll_frame.grid(row=4, column=0, sticky="nsew", padx=10, pady=(5, 10))

        # Right Column: Cleaning Options & Filters
        right_frame = ctk.CTkFrame(tab)
        right_frame.grid(row=0, column=1, sticky="nsew", padx=(5, 5), pady=5)
        right_frame.grid_columnconfigure(0, weight=1)

        self.selected_chat_lbl = ctk.CTkLabel(right_frame, text="Chat Terpilih: [Belum Dipilih]", text_color=THEME["accent"], font=ctk.CTkFont(weight="bold"))
        self.selected_chat_lbl.grid(row=0, column=0, padx=15, pady=(10, 5), sticky="w")

        # 1. Pengirim
        self.sender_var = ctk.StringVar(value="only_me")
        sender_frame = ctk.CTkFrame(right_frame, fg_color="transparent")
        sender_frame.grid(row=1, column=0, sticky="w", padx=15, pady=2)
        ctk.CTkRadioButton(sender_frame, text="Hanya Pesan Saya Sendiri", variable=self.sender_var, value="only_me").pack(side="left", padx=(0, 15))
        ctk.CTkRadioButton(sender_frame, text="Semua Pesan", variable=self.sender_var, value="all").pack(side="left")

        # 2. Date Range Picker (FITUR 1)
        date_box = ctk.CTkFrame(right_frame)
        date_box.grid(row=2, column=0, sticky="ew", padx=15, pady=5)
        date_box.grid_columnconfigure(1, weight=1)
        date_box.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(date_box, text="Rentang Tanggal (YYYY-MM-DD):", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, columnspan=4, padx=10, pady=(5, 2), sticky="w")
        
        ctk.CTkLabel(date_box, text="Mulai:").grid(row=1, column=0, padx=(10, 2), pady=2, sticky="w")
        self.entry_start_date = ctk.CTkEntry(date_box, placeholder_text="2023-01-01")
        self.entry_start_date.grid(row=1, column=1, padx=5, pady=2, sticky="ew")

        ctk.CTkLabel(date_box, text="Sampai:").grid(row=1, column=2, padx=(5, 2), pady=2, sticky="w")
        self.entry_end_date = ctk.CTkEntry(date_box, placeholder_text="2025-04-01")
        self.entry_end_date.grid(row=1, column=3, padx=(5, 10), pady=2, sticky="ew")

        # Preset Tanggal Cepat
        preset_frame = ctk.CTkFrame(date_box, fg_color="transparent")
        preset_frame.grid(row=2, column=0, columnspan=4, padx=10, pady=(4, 8), sticky="ew")
        
        ctk.CTkButton(preset_frame, text="2023 - Mar 2025", width=110, height=24, fg_color=THEME["subtle"], text_color=THEME["text"], hover_color=THEME["border"], border_width=1, border_color=THEME["border"], command=self._preset_2023_mar2025).pack(side="left", padx=2)
        ctk.CTkButton(preset_frame, text="30 Hari Terakhir", width=105, height=24, fg_color=THEME["subtle"], text_color=THEME["text"], hover_color=THEME["border"], border_width=1, border_color=THEME["border"], command=self._preset_30days).pack(side="left", padx=2)
        ctk.CTkButton(preset_frame, text="1 Tahun Terakhir", width=105, height=24, fg_color=THEME["subtle"], text_color=THEME["text"], hover_color=THEME["border"], border_width=1, border_color=THEME["border"], command=self._preset_1year).pack(side="left", padx=2)
        ctk.CTkButton(preset_frame, text="Semua Waktu", width=90, height=24, fg_color=THEME["subtle"], text_color=THEME["text"], hover_color=THEME["border"], border_width=1, border_color=THEME["border"], command=self._preset_all_time).pack(side="left", padx=2)

        # 3. Filter Jenis Media & Tipe Pesan (FITUR 3 & 6)
        media_box = ctk.CTkFrame(right_frame)
        media_box.grid(row=3, column=0, sticky="ew", padx=15, pady=5)
        
        ctk.CTkLabel(media_box, text="Filter Jenis Konten (Centang yang ingin dihapus):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=10, pady=(5, 2))
        
        m_row1 = ctk.CTkFrame(media_box, fg_color="transparent")
        m_row1.pack(fill="x", padx=10, pady=2)
        self.chk_media_all = ctk.CTkCheckBox(m_row1, text="Semua Jenis", command=self._on_toggle_all_media)
        self.chk_media_all.select()
        self.chk_media_all.pack(side="left", padx=(0, 10))

        self.chk_media_photo = ctk.CTkCheckBox(m_row1, text="Foto")
        self.chk_media_photo.select()
        self.chk_media_photo.pack(side="left", padx=5)

        self.chk_media_video = ctk.CTkCheckBox(m_row1, text="Video")
        self.chk_media_video.select()
        self.chk_media_video.pack(side="left", padx=5)

        self.chk_media_voice = ctk.CTkCheckBox(m_row1, text="Voice/Audio")
        self.chk_media_voice.select()
        self.chk_media_voice.pack(side="left", padx=5)

        m_row2 = ctk.CTkFrame(media_box, fg_color="transparent")
        m_row2.pack(fill="x", padx=10, pady=(2, 6))

        self.chk_media_doc = ctk.CTkCheckBox(m_row2, text="Dokumen")
        self.chk_media_doc.select()
        self.chk_media_doc.pack(side="left", padx=(0, 10))

        self.chk_media_sticker = ctk.CTkCheckBox(m_row2, text="Stiker/GIF")
        self.chk_media_sticker.select()
        self.chk_media_sticker.pack(side="left", padx=5)

        self.chk_only_links = ctk.CTkCheckBox(m_row2, text="Hanya Link URL")
        self.chk_only_links.pack(side="left", padx=5)

        self.chk_only_forwards = ctk.CTkCheckBox(m_row2, text="Hanya Pesan Terusan")
        self.chk_only_forwards.pack(side="left", padx=5)

        # 4. Filter Kata Kunci & Kamus Kata (Wordlist)
        extra_box = ctk.CTkFrame(right_frame)
        extra_box.grid(row=4, column=0, sticky="ew", padx=15, pady=4)
        extra_box.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(extra_box, text="Filter Teks & Kamus Kata:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, columnspan=2, padx=10, pady=(5, 2), sticky="w")

        # Baris 1: Kamus Kata (keywords.txt)
        wl_row = ctk.CTkFrame(extra_box, fg_color="transparent")
        wl_row.grid(row=1, column=0, columnspan=2, sticky="ew", padx=10, pady=2)
        
        self.use_wordlist_var = ctk.BooleanVar(value=True)
        self.chk_use_wordlist = ctk.CTkCheckBox(wl_row, text="Gunakan Kamus Kata (keywords.txt)", variable=self.use_wordlist_var)
        self.chk_use_wordlist.pack(side="left", padx=(0, 10))

        self.wordlist_count_lbl = ctk.CTkLabel(wl_row, text="(Memuat...)", text_color=THEME["accent"])
        self.wordlist_count_lbl.pack(side="left", padx=5)

        ctk.CTkButton(wl_row, text="Edit Kamus", width=95, height=24, fg_color=THEME["primary_bg"], text_color=THEME["primary_fg"], hover_color=THEME["primary_hover"], command=self._open_wordlist_file).pack(side="right", padx=2)
        ctk.CTkButton(wl_row, text="Refresh", width=75, height=24, fg_color=THEME["subtle"], text_color=THEME["text"], hover_color=THEME["border"], border_width=1, border_color=THEME["border"], command=self._refresh_wordlist_count).pack(side="right", padx=2)

        # Baris 2: Input Kata Kunci Manual Tambahan / Regex
        kw_manual_row = ctk.CTkFrame(extra_box, fg_color="transparent")
        kw_manual_row.grid(row=2, column=0, columnspan=2, sticky="ew", padx=10, pady=2)
        kw_manual_row.grid_columnconfigure(0, weight=1)

        self.entry_keyword = ctk.CTkEntry(kw_manual_row, placeholder_text="Atau ketik kata kunci manual tambahan / pola regex di sini...")
        self.entry_keyword.grid(row=0, column=0, sticky="ew", padx=(0, 10))

        self.regex_var = ctk.BooleanVar(value=False)
        self.chk_regex = ctk.CTkCheckBox(kw_manual_row, text="Regex", variable=self.regex_var)
        self.chk_regex.grid(row=0, column=1, sticky="w")

        # Baris 3: Backup Checkbox
        self.backup_before_del_var = ctk.BooleanVar(value=True)
        self.chk_backup = ctk.CTkCheckBox(extra_box, text="Cadangkan/Backup pesan ke JSON sebelum dihapus", variable=self.backup_before_del_var)
        self.chk_backup.grid(row=3, column=0, columnspan=2, sticky="w", padx=10, pady=(4, 6))

        # Action Buttons
        btn_frame = ctk.CTkFrame(right_frame, fg_color="transparent")
        btn_frame.grid(row=5, column=0, sticky="ew", padx=15, pady=10)
        btn_frame.grid_columnconfigure(0, weight=1)
        btn_frame.grid_columnconfigure(1, weight=1)
        btn_frame.grid_columnconfigure(2, weight=1)

        self.btn_dry_run = ctk.CTkButton(
            btn_frame, 
            text="🔍 Simulasi (Dry Run)", 
            fg_color=THEME["subtle"], border_width=1, border_color=THEME["border"], hover_color=THEME["border"],
            text_color=THEME["text"],
            command=lambda: self._start_clean(dry_run=True)
        )
        self.btn_dry_run.grid(row=0, column=0, padx=4, sticky="ew")

        self.btn_execute_clean = ctk.CTkButton(
            btn_frame, 
            text="🗑️ Hapus Pesan", 
            fg_color=THEME["danger"], hover_color=THEME["danger_hover"], text_color="#FFFFFF",
            command=lambda: self._start_clean(dry_run=False)
        )
        self.btn_execute_clean.grid(row=0, column=1, padx=4, sticky="ew")

        self.btn_cancel = ctk.CTkButton(
            btn_frame, 
            text="Batal", 
            fg_color="transparent", border_width=1, border_color=THEME["border"], text_color=THEME["text"], hover_color=THEME["subtle"],
            state="disabled",
            command=self._cancel_task
        )
        self.btn_cancel.grid(row=0, column=2, padx=4, sticky="ew")

        # Bottom Frame: Progress & Live Log
        log_frame = ctk.CTkFrame(tab)
        log_frame.grid(row=1, column=1, sticky="nsew", padx=(5, 5), pady=5)
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(2, weight=1)

        self.progress_bar = ctk.CTkProgressBar(log_frame)
        self.progress_bar.grid(row=0, column=0, sticky="ew", padx=15, pady=(8, 2))
        self.progress_bar.set(0)

        self.status_progress_lbl = ctk.CTkLabel(log_frame, text="Siap.", font=ctk.CTkFont(size=12))
        self.status_progress_lbl.grid(row=1, column=0, sticky="w", padx=15, pady=0)

        self.log_textbox = ctk.CTkTextbox(log_frame, height=130, font=ctk.CTkFont(family="Consolas", size=11))
        self.log_textbox.grid(row=2, column=0, sticky="nsew", padx=15, pady=(4, 8))

    # =========================================================================
    # TAB 2: BACKUP & EKSPOR RIWAYAT (FITUR 2)
    # =========================================================================
    def _setup_backup_tab(self):
        tab = self.tab_backup
        tab.grid_columnconfigure(0, weight=1)

        box = ctk.CTkFrame(tab)
        box.grid(row=0, column=0, sticky="ew", padx=20, pady=20)
        box.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(box, text="Ekspor & Arsip Riwayat Chat", font=ctk.CTkFont(size=16, weight="bold")).grid(row=0, column=0, columnspan=2, padx=15, pady=(15, 10), sticky="w")
        ctk.CTkLabel(box, text="Simpan seluruh riwayat pesan dari obrolan yang sedang dipilih ke komputer.").grid(row=1, column=0, columnspan=2, padx=15, pady=(0, 15), sticky="w")

        ctk.CTkLabel(box, text="Format Ekspor:").grid(row=2, column=0, padx=15, pady=5, sticky="w")
        self.export_format_var = ctk.StringVar(value="json")
        fmt_frame = ctk.CTkFrame(box, fg_color="transparent")
        fmt_frame.grid(row=2, column=1, padx=15, pady=5, sticky="w")
        ctk.CTkRadioButton(fmt_frame, text="JSON (Lengkap & Terstruktur)", variable=self.export_format_var, value="json").pack(side="left", padx=(0, 15))
        ctk.CTkRadioButton(fmt_frame, text="TXT (Teks Mudah Dibaca)", variable=self.export_format_var, value="txt").pack(side="left")

        btn_row = ctk.CTkFrame(box, fg_color="transparent")
        btn_row.grid(row=3, column=0, columnspan=2, padx=15, pady=20, sticky="w")

        self.btn_export_now = ctk.CTkButton(btn_row, text="Ekspor Chat Terpilih Sekarang", fg_color=THEME["primary_bg"], text_color=THEME["primary_fg"], hover_color=THEME["primary_hover"], command=self._start_export_chat)
        self.btn_export_now.pack(side="left", padx=(0, 15))

        self.btn_open_backup_dir = ctk.CTkButton(btn_row, text="Buka Folder Backup", fg_color=THEME["subtle"], text_color=THEME["text"], hover_color=THEME["border"], border_width=1, border_color=THEME["border"], command=self._open_backup_folder)
        self.btn_open_backup_dir.pack(side="left")

        self.backup_status_lbl = ctk.CTkLabel(box, text="")
        self.backup_status_lbl.grid(row=4, column=0, columnspan=2, padx=15, pady=(0, 15), sticky="w")

    # =========================================================================
    # TAB 3: PENJADWAL OTOMATIS (FITUR 5)
    # =========================================================================
    def _setup_scheduler_tab(self):
        tab = self.tab_scheduler
        tab.grid_columnconfigure(0, weight=1)

        box = ctk.CTkFrame(tab)
        box.grid(row=0, column=0, sticky="ew", padx=20, pady=20)
        box.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(box, text="Penjadwal Pembersihan Otomatis (Background)", font=ctk.CTkFont(size=16, weight="bold")).grid(row=0, column=0, columnspan=2, padx=15, pady=(15, 10), sticky="w")
        ctk.CTkLabel(box, text="Jalankan pembersihan pesan lama secara otomatis berkala di latar belakang.").grid(row=1, column=0, columnspan=2, padx=15, pady=(0, 15), sticky="w")

        ctk.CTkLabel(box, text="Interval Jadwal:").grid(row=2, column=0, padx=15, pady=8, sticky="w")
        self.entry_sched_interval = ctk.CTkEntry(box, width=120)
        self.entry_sched_interval.insert(0, "24")
        self.entry_sched_interval.grid(row=2, column=1, padx=15, pady=8, sticky="w")

        ctk.CTkLabel(box, text="Hapus pesan lebih lama dari:").grid(row=3, column=0, padx=15, pady=8, sticky="w")
        self.entry_sched_days = ctk.CTkEntry(box, width=120)
        self.entry_sched_days.insert(0, "30")
        self.entry_sched_days.grid(row=3, column=1, padx=15, pady=8, sticky="w")

        ctk.CTkLabel(box, text="Status Scheduler:").grid(row=4, column=0, padx=15, pady=8, sticky="w")
        self.sched_status_lbl = ctk.CTkLabel(box, text="Nonaktif", font=ctk.CTkFont(weight="bold"), text_color=THEME["danger"])
        self.sched_status_lbl.grid(row=4, column=1, padx=15, pady=8, sticky="w")

        btn_row = ctk.CTkFrame(box, fg_color="transparent")
        btn_row.grid(row=5, column=0, columnspan=2, padx=15, pady=20, sticky="w")

        self.btn_start_sched = ctk.CTkButton(btn_row, text="Mulai Scheduler", fg_color=THEME["primary_bg"], text_color=THEME["primary_fg"], hover_color=THEME["primary_hover"], command=self._start_scheduler)
        self.btn_start_sched.pack(side="left", padx=(0, 15))

        self.btn_stop_sched = ctk.CTkButton(btn_row, text="Hentikan Scheduler", fg_color=THEME["danger"], hover_color=THEME["danger_hover"], text_color="#FFFFFF", state="disabled", command=self._stop_scheduler)
        self.btn_stop_sched.pack(side="left")

    # =========================================================================
    # TAB 4: AUTO-LEAVE CHAT PASIF
    # =========================================================================
    def _setup_inactive_tab(self):
        tab = self.tab_inactive
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(2, weight=1)

        ctrl_frame = ctk.CTkFrame(tab)
        ctrl_frame.grid(row=0, column=0, sticky="ew", padx=10, pady=10)
        ctrl_frame.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(ctrl_frame, text="Ambang Batas Pasif:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, padx=(15, 5), pady=10)
        self.entry_inactive_days = ctk.CTkEntry(ctrl_frame, width=70)
        self.entry_inactive_days.insert(0, "60")
        self.entry_inactive_days.grid(row=0, column=1, padx=5, pady=10)
        ctk.CTkLabel(ctrl_frame, text="hari tanpa aktivitas").grid(row=0, column=2, padx=5, pady=10)

        self.btn_scan_inactive = ctk.CTkButton(ctrl_frame, text="🔍 Pindai Grup/Channel Mati", command=self._start_scan_inactive)
        self.btn_scan_inactive.grid(row=0, column=3, padx=15, pady=10, sticky="e")

        action_bar = ctk.CTkFrame(tab, fg_color="transparent")
        action_bar.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 5))
        
        self.btn_select_all_inact = ctk.CTkButton(action_bar, text="Pilih Semua", width=100, command=self._select_all_inactive)
        self.btn_select_all_inact.pack(side="left", padx=(0, 10))

        self.btn_deselect_all_inact = ctk.CTkButton(action_bar, text="Batal Pilih", width=100, command=self._deselect_all_inactive)
        self.btn_deselect_all_inact.pack(side="left", padx=(0, 10))

        self.inactive_count_lbl = ctk.CTkLabel(action_bar, text="0 obrolan pasif ditemukan.")
        self.inactive_count_lbl.pack(side="left", padx=10)

        self.btn_leave_selected = ctk.CTkButton(
            action_bar, text="Keluar dari Obrolan Terpilih", 
            fg_color=THEME["danger"], hover_color=THEME["danger_hover"], text_color="#FFFFFF", command=self._start_leave_selected
        )
        self.btn_leave_selected.pack(side="right")

        self.inactive_scroll_frame = ctk.CTkScrollableFrame(tab, label_text="Daftar Grup / Channel Tidak Aktif", fg_color=THEME["surface"], label_fg_color=THEME["subtle"], label_text_color=THEME["text"])
        self.inactive_scroll_frame.grid(row=2, column=0, sticky="nsew", padx=10, pady=(0, 10))

    # =========================================================================
    # TAB 5: MULTI-AKUN & PENGATURAN (FITUR 7)
    # =========================================================================
    def _setup_account_tab(self):
        tab = self.tab_account
        tab.grid_columnconfigure(0, weight=1)

        # Multi-Account Box
        acc_box = ctk.CTkFrame(tab)
        acc_box.grid(row=0, column=0, sticky="ew", padx=20, pady=15)
        acc_box.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(acc_box, text="Manajemen Multi-Akun Telegram", font=ctk.CTkFont(size=15, weight="bold")).grid(row=0, column=0, columnspan=2, padx=15, pady=(15, 10), sticky="w")
        
        ctk.CTkLabel(acc_box, text="Akun / Sesi Tersimpan:").grid(row=1, column=0, padx=15, pady=5, sticky="w")
        self.session_menu = ctk.CTkOptionMenu(acc_box, values=["cleaner_session"])
        self.session_menu.grid(row=1, column=1, padx=15, pady=5, sticky="w")

        btn_acc_row = ctk.CTkFrame(acc_box, fg_color="transparent")
        btn_acc_row.grid(row=2, column=0, columnspan=2, padx=15, pady=15, sticky="w")

        ctk.CTkButton(btn_acc_row, text="🔁 Ganti ke Akun Ini", command=self._switch_account).pack(side="left", padx=(0, 10))
        ctk.CTkButton(btn_acc_row, text="Tambah Akun Baru", fg_color=THEME["primary_bg"], text_color=THEME["primary_fg"], hover_color=THEME["primary_hover"], command=self._show_add_account_dialog).pack(side="left")

        # Credentials Box
        set_frame = ctk.CTkFrame(tab)
        set_frame.grid(row=1, column=0, sticky="ew", padx=20, pady=10)
        set_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(set_frame, text="Kredensial API Telegram", font=ctk.CTkFont(size=14, weight="bold")).grid(row=0, column=0, columnspan=2, padx=15, pady=(15, 10), sticky="w")
        
        ctk.CTkLabel(set_frame, text="API ID:").grid(row=1, column=0, padx=15, pady=5, sticky="w")
        self.entry_api_id = ctk.CTkEntry(set_frame)
        self.entry_api_id.insert(0, str(self.engine.api_id or ""))
        self.entry_api_id.grid(row=1, column=1, padx=15, pady=5, sticky="ew")

        ctk.CTkLabel(set_frame, text="API HASH:").grid(row=2, column=0, padx=15, pady=5, sticky="w")
        self.entry_api_hash = ctk.CTkEntry(set_frame, show="*")
        self.entry_api_hash.insert(0, self.engine.api_hash or "")
        self.entry_api_hash.grid(row=2, column=1, padx=15, pady=5, sticky="ew")

        ctk.CTkButton(set_frame, text="Simpan Kredensial", command=self._save_credentials).grid(row=3, column=1, padx=15, pady=15, sticky="e")

    # =========================================================================
    # TAB 6: PANDUAN & TUTORIAL LENGKAP PENGGUNAAN
    # =========================================================================
    def _setup_tutorial_tab(self):
        tab = self.tab_tutorial
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        scroll = ctk.CTkScrollableFrame(tab, label_text="Panduan Lengkap Penggunaan Telegram Cleaner Pro")
        scroll.grid(row=0, column=0, sticky="nsew", padx=15, pady=15)
        scroll.grid_columnconfigure(0, weight=1)

        # Header Card
        hdr_card = ctk.CTkFrame(scroll, fg_color=THEME["subtle"], border_width=1, border_color=THEME["border"])
        hdr_card.pack(fill="x", padx=10, pady=5)
        ctk.CTkLabel(hdr_card, text="Selamat Datang di Telegram Cleaner Pro!", font=ctk.CTkFont(size=16, weight="bold"), text_color=THEME["text"]).pack(anchor="w", padx=15, pady=(10, 2))
        ctk.CTkLabel(hdr_card, text="Aplikasi ini membantu Anda membersihkan riwayat pesan, memoderasi teks terlarang, backup chat, dan auto-leave grup tidak aktif secara massal.", wraplength=780, justify="left").pack(anchor="w", padx=15, pady=(0, 10))

        # Bab 1: API Telegram
        c1 = ctk.CTkFrame(scroll)
        c1.pack(fill="x", padx=10, pady=6)
        ctk.CTkLabel(c1, text="Bab 1: Mendapatkan API ID & API Hash (Hanya 1 Kali di Awal)", font=ctk.CTkFont(size=14, weight="bold"), text_color=THEME["text"]).pack(anchor="w", padx=15, pady=(10, 5))
        
        t1 = (
            "Telegram mewajibkan kunci API resmi untuk mengakses riwayat obrolan:\n"
            "1. Buka browser dan kunjungi: https://my.telegram.org\n"
            "2. Masukkan nomor HP Telegram Anda (format internasional, contoh: +628123456789).\n"
            "3. Masukkan kode konfirmasi yang masuk ke aplikasi Telegram Anda.\n"
            "4. Klik menu 'API development tools'.\n"
            "5. Isi kolom 'App title' (contoh: CleanerApp) dan 'Short name' (contoh: cleaner9821).\n"
            "6. Pilih Platform 'Desktop', lalu klik 'Create application'.\n"
            "7. Anda akan mendapatkan api_id (angka) dan api_hash (kombinasi huruf/angka)."
        )
        ctk.CTkLabel(c1, text=t1, justify="left", font=ctk.CTkFont(size=12)).pack(anchor="w", padx=15, pady=(0, 8))
        
        btn_open_web = ctk.CTkButton(c1, text="Buka my.telegram.org di Browser", width=220, fg_color=THEME["primary_bg"], text_color=THEME["primary_fg"], hover_color=THEME["primary_hover"], command=lambda: webbrowser.open("https://my.telegram.org"))
        btn_open_web.pack(anchor="w", padx=15, pady=(0, 12))

        # Bab 2: Login Akun
        c2 = ctk.CTkFrame(scroll)
        c2.pack(fill="x", padx=10, pady=6)
        ctk.CTkLabel(c2, text="Bab 2: Menghubungkan Akun Telegram ke Aplikasi", font=ctk.CTkFont(size=14, weight="bold"), text_color=THEME["text"]).pack(anchor="w", padx=15, pady=(10, 5))
        t2 = (
            "1. Buka Tab 'Multi-Akun & Pengaturan' di aplikasi ini.\n"
            "2. Masukkan api_id dan api_hash Anda, lalu klik 'Simpan Kredensial'.\n"
            "3. Klik tombol 'Tambah Akun Baru'.\n"
            "4. Masukkan nomor HP Anda (contoh: 08123456789 atau +628123456789) -> Klik 'Kirim Kode OTP'.\n"
            "5. Cek kode OTP yang masuk di aplikasi Telegram Anda -> Ketik kode -> Klik 'Verifikasi & Simpan'.\n"
            "6. Status di pojok kanan atas akan berubah menjadi '🟢 Terhubung: [Nama Anda]'."
        )
        ctk.CTkLabel(c2, text=t2, justify="left", font=ctk.CTkFont(size=12)).pack(anchor="w", padx=15, pady=(0, 12))

        # Bab 3: Pembersih Pesan
        c3 = ctk.CTkFrame(scroll)
        c3.pack(fill="x", padx=10, pady=6)
        ctk.CTkLabel(c3, text="Bab 3: Cara Membersihkan Pesan Massal", font=ctk.CTkFont(size=14, weight="bold"), text_color=THEME["text"]).pack(anchor="w", padx=15, pady=(10, 5))
        t3 = (
            "1. Buka Tab 'Pembersih Pesan'.\n"
            "2. Pilih obrolan dari daftar sebelah kiri (atau aktifkan sakelar 'Multi-Chat' untuk memilih banyak grup sekaligus).\n"
            "3. Atur filter pembersihan:\n"
            "   - Pengirim: Pilih 'Hanya Pesan Saya Sendiri' (Aman & disarankan).\n"
            "   - Rentang Tanggal: Gunakan tombol preset cepat (seperti '2023 - Mar 2025') atau ketik tanggal manual.\n"
            "   - Filter Media: Centang jenis konten yang ingin dihapus (Foto, Video, Voice, Dokumen, Link, dll).\n"
            "   - Kamus Kata: Centang opsi 'Gunakan Kamus Kata' untuk menyaring 130+ kata makian, pornografi, atau spam.\n"
            "4. Klik tombol '🔍 Simulasi (Dry Run)' untuk tes hitung pesan tanpa menghapus.\n"
            "5. Klik tombol '🗑️ Hapus Pesan' untuk eksekusi penghapusan permanen."
        )
        ctk.CTkLabel(c3, text=t3, justify="left", font=ctk.CTkFont(size=12)).pack(anchor="w", padx=15, pady=(0, 12))

        # Bab 4: Kamus Kata
        c4 = ctk.CTkFrame(scroll)
        c4.pack(fill="x", padx=10, pady=6)
        ctk.CTkLabel(c4, text="Bab 4: Menambah / Mengedit Kamus Kata (Wordlist)", font=ctk.CTkFont(size=14, weight="bold"), text_color=THEME["text"]).pack(anchor="w", padx=15, pady=(10, 5))
        t4 = (
            "1. Klik tombol 'Edit Kamus' di Tab Pembersih Pesan.\n"
            "2. File 'keywords.txt' akan otomatis terbuka di Notepad.\n"
            "3. Tambahkan kata kunci baru (1 kata per baris), lalu simpan file (Ctrl + S).\n"
            "4. Klik tombol 'Refresh' di aplikasi untuk memuat kata-kata baru."
        )
        ctk.CTkLabel(c4, text=t4, justify="left", font=ctk.CTkFont(size=12)).pack(anchor="w", padx=15, pady=(0, 12))

        # Bab 5: Backup & Auto-Leave
        c5 = ctk.CTkFrame(scroll)
        c5.pack(fill="x", padx=10, pady=6)
        ctk.CTkLabel(c5, text="Bab 5: Backup Chat & Keluar Grup Pasif", font=ctk.CTkFont(size=14, weight="bold"), text_color=THEME["text"]).pack(anchor="w", padx=15, pady=(10, 5))
        t5 = (
            "- Backup Otomatis: Centang 'Cadangkan ke JSON sebelum dihapus' agar riwayat pesan aman terarsip di folder backups/.\n"
            "- Ekspor Mandiri: Buka Tab 'Backup & Ekspor' untuk mencadangkan seluruh chat ke JSON/TXT kapan saja.\n"
            "- Auto-Leave Grup Mati: Buka Tab 'Auto-Leave Pasif' -> Klik 'Pindai Grup Mati' -> Centang grup yang ingin ditinggalkan -> Klik 'Keluar dari Obrolan Terpilih'."
        )
        ctk.CTkLabel(c5, text=t5, justify="left", font=ctk.CTkFont(size=12)).pack(anchor="w", padx=15, pady=(0, 12))

        # Bab 6: Privasi & Keamanan
        c6 = ctk.CTkFrame(scroll, fg_color=THEME["subtle"], border_width=1, border_color=THEME["border"])
        c6.pack(fill="x", padx=10, pady=(6, 15))
        ctk.CTkLabel(c6, text="Keamanan & Privasi Akun", font=ctk.CTkFont(size=14, weight="bold"), text_color=THEME["text"]).pack(anchor="w", padx=15, pady=(10, 5))
        t6 = (
            "Kredensial (api_id/api_hash) dan file sesi login (.session) Anda tersimpan 100% secara lokal di komputer ini.\n"
            "Aplikasi tidak pernah mengirim data login ke server pihak ketiga mana pun."
        )
        ctk.CTkLabel(c6, text=t6, justify="left", font=ctk.CTkFont(size=12)).pack(anchor="w", padx=15, pady=(0, 12))

    # =========================================================================
    # PRESETS & FILTERS LOGIC
    # =========================================================================
    def _preset_2023_mar2025(self):
        self.entry_start_date.delete(0, "end")
        self.entry_start_date.insert(0, "2023-01-01")
        self.entry_end_date.delete(0, "end")
        self.entry_end_date.insert(0, "2025-04-01")
        self.log("[PRESET] Rentang tanggal diatur ke: 2023 s/d 31 Maret 2025.")

    def _preset_30days(self):
        end = datetime.now()
        start = end - timedelta(days=30)
        self.entry_start_date.delete(0, "end")
        self.entry_start_date.insert(0, start.strftime("%Y-%m-%d"))
        self.entry_end_date.delete(0, "end")
        self.entry_end_date.insert(0, end.strftime("%Y-%m-%d"))

    def _preset_1year(self):
        end = datetime.now()
        start = end - timedelta(days=365)
        self.entry_start_date.delete(0, "end")
        self.entry_start_date.insert(0, start.strftime("%Y-%m-%d"))
        self.entry_end_date.delete(0, "end")
        self.entry_end_date.insert(0, end.strftime("%Y-%m-%d"))

    def _preset_all_time(self):
        self.entry_start_date.delete(0, "end")
        self.entry_end_date.delete(0, "end")
        self.log("[PRESET] Filter tanggal dinonaktifkan (Semua Waktu).")

    def _on_toggle_all_media(self):
        is_all = self.chk_media_all.get() == 1
        for chk in [self.chk_media_photo, self.chk_media_video, self.chk_media_voice, self.chk_media_doc, self.chk_media_sticker]:
            if is_all:
                chk.select()
            else:
                chk.deselect()

    def _get_selected_media_types(self) -> Optional[Set[str]]:
        if self.chk_media_all.get() == 1:
            return None # All types
        types = set()
        if self.chk_media_photo.get() == 1: types.add("photo")
        if self.chk_media_video.get() == 1: types.add("video")
        if self.chk_media_voice.get() == 1: types.add("voice"); types.add("audio")
        if self.chk_media_doc.get() == 1: types.add("document")
        if self.chk_media_sticker.get() == 1: types.add("sticker")
        return types

    # =========================================================================
    # MULTI-CHAT LOGIC
    # =========================================================================
    def _on_toggle_multi_mode(self):
        if self.multi_chat_mode_var.get():
            self.multi_action_bar.grid(row=3, column=0, sticky="ew", padx=10, pady=2)
            self._render_multi_chat_list(self.dialogs_cache)
        else:
            self.multi_action_bar.grid_forget()
            self._render_dialog_list(self.dialogs_cache)

    def _render_multi_chat_list(self, dialogs):
        for widget in self.dialog_scroll_frame.winfo_children():
            widget.destroy()
        self.multi_chat_checkboxes.clear()

        for d in dialogs:
            chk = ctk.CTkCheckBox(self.dialog_scroll_frame, text=f"{d['name']} ({d['id']}) [{d['type']}]", text_color=THEME["text"])
            chk.pack(anchor="w", padx=5, pady=2)
            chk.dialog_item = d
            self.multi_chat_checkboxes.append(chk)

    def _select_all_multi_chats(self):
        for chk in self.multi_chat_checkboxes: chk.select()

    def _deselect_all_multi_chats(self):
        for chk in self.multi_chat_checkboxes: chk.deselect()

    def _refresh_wordlist_count(self):
        kws = TelegramEngine.load_keywords_from_file("keywords.txt")
        self.wordlist_count_lbl.configure(text=f"({len(kws)} kata aktif)")
        self.log(f"[KAMUS] Memuat {len(kws)} kata kunci dari keywords.txt.")

    def _open_wordlist_file(self):
        wl_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "keywords.txt")
        if not os.path.exists(wl_path):
            with open(wl_path, "w", encoding="utf-8") as f:
                f.write("# Masukkan kata kunci di sini, 1 kata per baris\n")
        if sys.platform == "win32":
            os.startfile(wl_path)
        else:
            subprocess.Popen(["xdg-open", wl_path])
        self.after(2500, self._refresh_wordlist_count)

    # =========================================================================
    # CORE CLEANER EXECUTION
    # =========================================================================
    def _start_clean(self, dry_run: bool):
        # 1. Tentukan target obrolan (Single / Multi)
        is_multi = self.multi_chat_mode_var.get()
        target_entities = []

        if is_multi:
            target_entities = [chk.dialog_item["entity"] for chk in self.multi_chat_checkboxes if chk.get() == 1]
            if not target_entities:
                messagebox.showwarning("Peringatan", "Pilih setidaknya satu obrolan dari daftar multi-chat!")
                return
        else:
            if not self.selected_dialog:
                messagebox.showwarning("Peringatan", "Pilih obrolan target dari daftar di sebelah kiri!")
                return
            target_entities = [self.selected_dialog["entity"]]

        # 2. Parse Date Range
        start_date = None
        s_raw = self.entry_start_date.get().strip()
        if s_raw:
            try:
                start_date = datetime.strptime(s_raw, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            except ValueError:
                messagebox.showerror("Error", "Format Tanggal Mulai salah! Gunakan format YYYY-MM-DD (contoh: 2023-01-01)")
                return

        end_date = None
        e_raw = self.entry_end_date.get().strip()
        if e_raw:
            try:
                end_date = datetime.strptime(e_raw, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            except ValueError:
                messagebox.showerror("Error", "Format Tanggal Selesai salah! Gunakan format YYYY-MM-DD (contoh: 2025-04-01)")
                return

        # 3. Parse Filters
        only_me = (self.sender_var.get() == "only_me")
        allowed_media = self._get_selected_media_types()
        only_forwards = (self.chk_only_forwards.get() == 1)
        only_links = (self.chk_only_links.get() == 1)
        kw_pattern = self.entry_keyword.get().strip() or None
        is_regex = self.regex_var.get()
        backup_before_del = self.backup_before_del_var.get()

        keywords_list = None
        if self.chk_use_wordlist.get() == 1:
            keywords_list = TelegramEngine.load_keywords_from_file("keywords.txt")
            if keywords_list:
                self.log(f"[KAMUS] Menggunakan {len(keywords_list)} kata kunci dari kamus.")

        if not dry_run:
            cf_text = f"Anda akan MENGHAPUS PERMANEN pesan pada {len(target_entities)} obrolan terpilih!\n\nLanjutkan?"
            if not messagebox.askyesno("Konfirmasi Penghapusan", cf_text):
                return

        # UI State
        self.btn_dry_run.configure(state="disabled")
        self.btn_execute_clean.configure(state="disabled")
        self.btn_cancel.configure(state="normal")
        self.progress_bar.set(0)
        self.progress_bar.configure(mode="indeterminate")
        self.progress_bar.start()

        mode_str = "[SIMULASI]" if dry_run else "[HAPUS REAL]"
        self.log(f"\n{mode_str} Memulai proses pembersihan {len(target_entities)} obrolan...")
        self.cancel_event = asyncio.Event()

        def progress_cb(data):
            if data["type"] == "progress":
                scanned = data.get("scanned", 0)
                approx = data.get("approx_total", 0)
                matched = data.get("matched", 0)
                deleted = data.get("deleted", 0)
                txt = f"Dipindai: {scanned:,}" + (f" / ~{approx:,}" if approx > 0 else "") + f" | Cocok: {matched:,} | Dihapus: {deleted:,}"
                self.after(0, lambda t=txt: self.status_progress_lbl.configure(text=t))
            elif data["type"] == "multi_chat_progress":
                txt = f"Memproses Chat {data['current_chat']}/{data['total_chats']}: {data['chat_name']}"
                self.after(0, lambda t=txt: self.status_progress_lbl.configure(text=t))
            elif data["type"] == "log":
                msg_text = data.get("message", "")
                self.after(0, lambda m=msg_text: self.log(m))

        clean_params = {
            "only_me": only_me,
            "start_date": start_date,
            "end_date": end_date,
            "allowed_media_types": allowed_media,
            "only_forwards": only_forwards,
            "only_links": only_links,
            "keyword_pattern": kw_pattern,
            "keywords_list": keywords_list,
            "is_regex": is_regex,
            "backup_before_delete": backup_before_del,
            "dry_run": dry_run
        }

        async def _exec():
            if len(target_entities) == 1:
                return await self.engine.clean_messages(
                    entity=target_entities[0],
                    progress_callback=progress_cb,
                    cancel_event=self.cancel_event,
                    **clean_params
                )
            else:
                return await self.engine.clean_multiple_dialogs(
                    dialog_entities=target_entities,
                    clean_kwargs=clean_params,
                    progress_callback=progress_cb,
                    cancel_event=self.cancel_event
                )

        def _done(res):
            self.progress_bar.stop()
            self.progress_bar.configure(mode="determinate")
            self.progress_bar.set(1.0)
            self.btn_dry_run.configure(state="normal")
            self.btn_execute_clean.configure(state="normal")
            self.btn_cancel.configure(state="disabled")

            if res.get("status") == "completed":
                if "aggregate_deleted" in res:
                    summary = f"Selesai! {res['total_chats']} obrolan. Total Cocok: {res['aggregate_matched']}, Terhapus: {res['aggregate_deleted']}"
                else:
                    summary = f"Selesai! Dipindai: {res['scanned']}, Cocok: {res['matched']}, Terhapus: {res['deleted']}"
                
                if res.get("backup_file"):
                    summary += f"\nBackup: {res['backup_file']}"
                
                self.status_progress_lbl.configure(text=summary)
                self.log(f"[SELESAI] {summary}")
                messagebox.showinfo("Proses Selesai", summary)
            else:
                self.log(f"[ERROR] {res.get('message')}")

        self.run_coro(_exec(), _done)

    def _cancel_task(self):
        if self.cancel_event:
            self.cancel_event.set()
            self.log("[INFO] Membatalkan proses...")

    # =========================================================================
    # BACKUP TAB ACTIONS
    # =========================================================================
    def _start_export_chat(self):
        if not self.selected_dialog:
            messagebox.showwarning("Peringatan", "Pilih obrolan dari Tab Pembersih terlebih dahulu!")
            return

        fmt = self.export_format_var.get()
        self.backup_status_lbl.configure(text="Mengekspor riwayat obrolan...", text_color=THEME["warning"])
        self.btn_export_now.configure(state="disabled")

        async def _export():
            msgs = []
            async for m in self.engine.client.iter_messages(self.selected_dialog["entity"], limit=None):
                msgs.append({
                    "id": m.id,
                    "date": m.date.isoformat() if m.date else None,
                    "sender_id": m.sender_id,
                    "text": m.text or m.raw_text or "",
                    "media_type": self.engine.classify_message_media(m)
                })
            return self.engine.export_messages_to_file(
                self.selected_dialog["name"],
                self.selected_dialog["id"],
                msgs,
                export_format=fmt
            )

        def _done(filepath):
            self.btn_export_now.configure(state="normal")
            self.backup_status_lbl.configure(text=f"Berhasil diekspor: {filepath}", text_color=THEME["success"])
            self.log(f"[BACKUP] File tersimpan: {filepath}")
            messagebox.showinfo("Sukses Ekspor", f"Riwayat chat berhasil diekspor ke:\n{filepath}")

        self.run_coro(_export(), _done)

    def _open_backup_folder(self):
        os.makedirs(BACKUP_DIR, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(BACKUP_DIR)
        else:
            subprocess.Popen(["xdg-open", BACKUP_DIR])

    # =========================================================================
    # SCHEDULER ACTIONS
    # =========================================================================
    def _start_scheduler(self):
        try:
            interval_hours = float(self.entry_sched_interval.get().strip())
            days_old = int(self.entry_sched_days.get().strip())
        except ValueError:
            messagebox.showerror("Error", "Interval dan hari harus berupa angka!")
            return

        self.scheduler_running = True
        self.sched_status_lbl.configure(text="🟢 Aktif Berjalan", text_color=THEME["success"])
        self.btn_start_sched.configure(state="disabled")
        self.btn_stop_sched.configure(state="normal")
        self.log(f"[SCHEDULER] Dimulai. Berjalan setiap {interval_hours} jam untuk pesan > {days_old} hari.")

        def _scheduler_loop():
            while self.scheduler_running:
                self.log(f"\n[SCHEDULER] Menjalankan pembersihan otomatis terjadwal...")
                cutoff = datetime.now(timezone.utc) - timedelta(days=days_old)
                
                async def _auto_job():
                    dialogs = await self.engine.get_dialogs(limit=50)
                    for d in dialogs:
                        if not self.scheduler_running: break
                        await self.engine.clean_messages(
                            entity=d["entity"],
                            only_me=True,
                            end_date=cutoff,
                            dry_run=False
                        )

                asyncio.run_coroutine_threadsafe(_auto_job(), self.loop)
                # Tidur selama interval jam
                for _ in range(int(interval_hours * 3600)):
                    if not self.scheduler_running: break
                    threading.Event().wait(1)

        self.scheduler_thread = threading.Thread(target=_scheduler_loop, daemon=True)
        self.scheduler_thread.start()

    def _stop_scheduler(self):
        self.scheduler_running = False
        self.sched_status_lbl.configure(text="Nonaktif", text_color=THEME["danger"])
        self.btn_start_sched.configure(state="normal")
        self.btn_stop_sched.configure(state="disabled")
        self.log("[SCHEDULER] Dihentikan.")

    # =========================================================================
    # INACTIVE CHATS ACTIONS
    # =========================================================================
    def _start_scan_inactive(self):
        try:
            days = int(self.entry_inactive_days.get().strip())
        except ValueError:
            messagebox.showerror("Error", "Ambang batas hari harus berupa angka bulat!")
            return

        self.btn_scan_inactive.configure(state="disabled")
        self.inactive_count_lbl.configure(text="Memindai grup & channel pasif...")
        self.cancel_event = asyncio.Event()

        def progress_cb(data):
            self.after(0, lambda: self.inactive_count_lbl.configure(
                text=f"Dipindai: {data['scanned']} chat | Ditemukan pasif: {data['inactive_found']}"
            ))

        async def _scan():
            return await self.engine.scan_inactive_dialogs(
                days_threshold=days,
                progress_callback=progress_cb,
                cancel_event=self.cancel_event
            )

        def _done(inactive_list):
            self.inactive_dialogs = inactive_list
            self.btn_scan_inactive.configure(state="normal")
            self._render_inactive_list(inactive_list)
            self.inactive_count_lbl.configure(text=f"Ditemukan {len(inactive_list)} grup/channel pasif (> {days} hari).")

        self.run_coro(_scan(), _done)

    def _render_inactive_list(self, inactive_list):
        for widget in self.inactive_scroll_frame.winfo_children(): widget.destroy()
        self.inactive_checkboxes.clear()

        if not inactive_list:
            lbl = ctk.CTkLabel(self.inactive_scroll_frame, text="Tidak ada grup/channel pasif ditemukan.")
            lbl.pack(pady=20)
            return

        for item in inactive_list:
            chk = ctk.CTkCheckBox(
                self.inactive_scroll_frame,
                text=f"[{item['type']}] {item['name']} — Pasif: {item['inactive_days']} hari (Terakhir: {item['last_date']})"
            )
            chk.select()
            chk.pack(anchor="w", padx=10, pady=4)
            chk.dialog_item = item
            self.inactive_checkboxes.append(chk)

    def _select_all_inactive(self):
        for chk in self.inactive_checkboxes: chk.select()

    def _deselect_all_inactive(self):
        for chk in self.inactive_checkboxes: chk.deselect()

    def _start_leave_selected(self):
        selected_entities = [chk.dialog_item["entity"] for chk in self.inactive_checkboxes if chk.get() == 1]
        if not selected_entities:
            messagebox.showwarning("Peringatan", "Pilih setidaknya 1 grup/channel untuk keluar!")
            return

        if not messagebox.askyesno("Konfirmasi Keluar Chat", f"Anda akan keluar dari {len(selected_entities)} grup/channel terpilih.\n\nLanjutkan?"):
            return

        self.btn_leave_selected.configure(state="disabled")
        self.cancel_event = asyncio.Event()

        def progress_cb(data):
            self.after(0, lambda: self.inactive_count_lbl.configure(
                text=f"Keluar: {data['left']}/{data['total']} | Gagal: {data['failed']}"
            ))

        async def _leave():
            return await self.engine.leave_multiple_dialogs(
                selected_entities,
                progress_callback=progress_cb,
                cancel_event=self.cancel_event
            )

        def _done(res):
            self.btn_leave_selected.configure(state="normal")
            msg = f"Berhasil keluar dari {res['left']} obrolan (Gagal: {res['failed']})."
            self.inactive_count_lbl.configure(text=msg)
            messagebox.showinfo("Selesai", msg)
            self._start_scan_inactive()

        self.run_coro(_leave(), _done)

    # =========================================================================
    # MULTI-ACCOUNT & AUTH ACTIONS
    # =========================================================================
    def _refresh_session_menu(self):
        sessions = self.engine.list_saved_sessions()
        if not sessions:
            sessions = ["cleaner_session"]
        self.session_menu.configure(values=sessions)
        self.session_menu.set(self.engine.session_name)

    def _switch_account(self):
        target_session = self.session_menu.get()
        self.log(f"Beralih ke akun sesi: {target_session}...")

        async def _sw():
            return await self.engine.switch_session(target_session)

        def _done(is_auth):
            self._check_auth_status()

        self.run_coro(_sw(), _done)

    def _show_add_account_dialog(self):
        login_win = ctk.CTkToplevel(self)
        login_win.title("Tambah Akun Telegram Baru")
        login_win.geometry("440x400")
        login_win.grab_set()

        ctk.CTkLabel(login_win, text="Nama Sesi / Akun (Contoh: akun_kedua):", font=ctk.CTkFont(weight="bold")).pack(pady=(15, 2))
        sess_entry = ctk.CTkEntry(login_win, width=280)
        sess_entry.insert(0, f"akun_{len(self.engine.list_saved_sessions()) + 1}")
        sess_entry.pack(pady=4)

        ctk.CTkLabel(login_win, text="Nomor HP Telegram:").pack(pady=(8, 2))
        phone_entry = ctk.CTkEntry(login_win, width=280, placeholder_text="08123456789")
        phone_entry.pack(pady=4)

        status_lbl = ctk.CTkLabel(login_win, text="")
        status_lbl.pack(pady=4)

        code_entry = ctk.CTkEntry(login_win, width=280, placeholder_text="Kode OTP dari Telegram")
        pass_entry = ctk.CTkEntry(login_win, width=280, placeholder_text="Password 2FA (Jika ada)", show="*")

        def send_otp():
            sname = sess_entry.get().strip()
            phone = phone_entry.get().strip()
            if not phone or not sname:
                status_lbl.configure(text="Nama sesi & Nomor HP wajib diisi!", text_color=THEME["danger"])
                return
            
            status_lbl.configure(text="Mengirim kode OTP...", text_color=THEME["warning"])
            
            async def _send():
                self.engine.session_name = sname
                self.engine.client = None
                return await self.engine.send_auth_code(phone)

            def _done(res):
                status_lbl.configure(text=f"OTP terkirim ke Telegram {res['phone']}", text_color=THEME["success"])
                code_entry.pack(pady=5)
                pass_entry.pack(pady=5)
                btn_send_otp.configure(state="disabled")
                btn_verify.configure(state="normal")

            self.run_coro(_send(), _done)

        def verify():
            code = code_entry.get().strip()
            pwd = pass_entry.get().strip() or None
            status_lbl.configure(text="Memverifikasi kode...", text_color=THEME["warning"])

            async def _sign_in():
                return await self.engine.sign_in_with_code(code, pwd)

            def _done(res):
                if res.get("status") == "success":
                    status_lbl.configure(text="Login Berhasil!", text_color=THEME["success"])
                    login_win.destroy()
                    self._refresh_session_menu()
                    self._check_auth_status()
                elif res.get("status") == "password_needed":
                    status_lbl.configure(text="Akun dilindungi 2FA. Masukkan Password 2FA!", text_color="orange")
                else:
                    status_lbl.configure(text=res.get("message", "Gagal login"), text_color=THEME["danger"])

            self.run_coro(_sign_in(), _done)

        btn_send_otp = ctk.CTkButton(login_win, text="Kirim Kode OTP", command=send_otp)
        btn_send_otp.pack(pady=10)

        btn_verify = ctk.CTkButton(login_win, text="Verifikasi & Simpan Akun", command=verify, state="disabled", fg_color=THEME["primary_bg"], text_color=THEME["primary_fg"], hover_color=THEME["primary_hover"])
        btn_verify.pack(pady=5)

    def _save_credentials(self):
        api_id = self.entry_api_id.get().strip()
        api_hash = self.entry_api_hash.get().strip()

        with open(".env", "w", encoding="utf-8") as f:
            f.write(f"TELEGRAM_API_ID={api_id}\n")
            f.write(f"TELEGRAM_API_HASH={api_hash}\n")

        self.engine.api_id = int(api_id) if api_id.isdigit() else 0
        self.engine.api_hash = api_hash
        messagebox.showinfo("Sukses", "Kredensial berhasil disimpan di .env!")

    # =========================================================================
    # HELPERS & GENERAL
    # =========================================================================
    def log(self, text: str):
        self.log_textbox.insert("end", text + "\n")
        self.log_textbox.see("end")

    def _check_auth_status(self):
        session_file = f"{self.engine.session_name}.session"
        if os.path.exists(session_file):
            self.user_status_lbl.configure(text="● Sudah Login (Menghubungkan...)", text_color=THEME["warning"])
        else:
            self.user_status_lbl.configure(text="● Belum Login", text_color=THEME["danger"])
        
        async def _check():
            is_auth = await self.engine.connect()
            if is_auth:
                me = await self.engine.get_me()
                name = f"{me.first_name or ''} {me.last_name or ''}".strip()
                uname = f"(@{me.username})" if me.username else ""
                return {"auth": True, "name": f"{name} {uname}", "phone": me.phone}
            return {"auth": False}

        def _on_done(res):
            self._refresh_session_menu()
            if res.get("auth"):
                self.user_status_lbl.configure(text=f"● Terhubung: {res['name']}", text_color=THEME["success"])
                self.log(f"[OK] Terhubung ke Telegram ({self.engine.session_name}) sebagai {res['name']}")
                self._load_dialogs()
            else:
                self.user_status_lbl.configure(text="● Belum Login", text_color=THEME["danger"])

        self.run_coro(_check(), _on_done)

    def _load_dialogs(self):
        self.btn_load_dialogs.configure(state="disabled")
        self.log("Mengambil daftar obrolan...")

        async def _fetch():
            return await self.engine.get_dialogs(limit=200)

        def _done(dialogs):
            self.dialogs_cache = dialogs
            self.btn_load_dialogs.configure(state="normal")
            if self.multi_chat_mode_var.get():
                self._render_multi_chat_list(dialogs)
            else:
                self._render_dialog_list(dialogs)
            self.log(f"[OK] Memuat {len(dialogs)} obrolan.")

        self.run_coro(_fetch(), _done)

    def _render_dialog_list(self, dialogs):
        for widget in self.dialog_scroll_frame.winfo_children(): widget.destroy()

        for d in dialogs:
            item_btn = ctk.CTkButton(
                self.dialog_scroll_frame,
                text=f"{d['name']} ({d['id']}) [{d['type']}]",
                anchor="w",
                fg_color=THEME["subtle"],
                hover_color=THEME["border"],
                text_color=THEME["text"],
                border_width=1,
                border_color=THEME["border"],
                command=lambda dlg=d: self._select_dialog(dlg)
            )
            item_btn.pack(fill="x", padx=5, pady=2)

    def _filter_dialogs_list(self, event=None):
        q = self.search_entry.get().strip().lower()
        if not q:
            dialogs = self.dialogs_cache
        else:
            dialogs = [d for d in self.dialogs_cache if q in d['name'].lower() or q in str(d['id'])]

        if self.multi_chat_mode_var.get():
            self._render_multi_chat_list(dialogs)
        else:
            self._render_dialog_list(dialogs)

    def _select_dialog(self, dialog):
        self.selected_dialog = dialog
        self.selected_chat_lbl.configure(text=f"Chat Terpilih: {dialog['name']} (ID: {dialog['id']}) [{dialog['type']}]")
        self.log(f"Dipilih: {dialog['name']} (ID: {dialog['id']})")

    def _select_manual_id(self):
        raw_id = self.manual_id_entry.get().strip()
        if not raw_id:
            messagebox.showwarning("Peringatan", "Masukkan ID obrolan terlebih dahulu!")
            return

        self.log(f"Mencari entitas dengan ID / Username: '{raw_id}'...")

        async def _fetch_ent():
            target = int(raw_id) if raw_id.lstrip('-').isdigit() else raw_id
            ent = await self.engine.client.get_entity(target)
            name = getattr(ent, 'title', None) or f"{getattr(ent, 'first_name', '')} {getattr(ent, 'last_name', '')}".strip()
            ent_type = "Group/Channel" if hasattr(ent, 'title') else "User"
            return {"id": target, "name": name or "Custom Chat", "type": ent_type, "entity": ent}

        def _done(dlg):
            self._select_dialog(dlg)
            self.log(f"[OK] Berhasil memilih: {dlg['name']} (ID: {dlg['id']})")

        self.run_coro(_fetch_ent(), _done)

def main():
    app = TelegramCleanerGUI()
    app.mainloop()

if __name__ == "__main__":
    main()
