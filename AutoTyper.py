import asyncio
import base64
from collections import deque
import ctypes
from datetime import datetime, timezone
import importlib.util
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import urllib.error
import urllib.request
import webbrowser
import winsound
import keyboard
import pyperclip
from pynput.keyboard import Controller, Key

# ==================== معلومات الإصدار والتحديث والروابط ====================
APP_VERSION = '2.0.6'
REMOTE_CONFIG_URL = (
    'https://raw.githubusercontent.com/Lors-1/AutoTyper/refs/heads/main/remote.json'
)
DEFAULT_SERVER_NAME = 'سيرفرنا'
DEFAULT_SERVER_URL = 'https://discord.gg/vvu'
DEFAULT_CHANNEL_NAME = '📺 قناتي'
DEFAULT_CHANNEL_URL = 'https://youtube.com/@Imd7om'
SUGGESTIONS_WEBHOOK_URL = (
    'https://discord.com/api/webhooks/1578317674256015411/'
    'wt30fGrb1-q6fPugo8JkTcGLny1hyo46n9j3n28O6qo3gcabLpFFVfMdKHLCBH9KBl8G'
)
SUGGESTION_COOLDOWN_SEC = 30

# تفعيل دقة DPI الحقيقية لويندوز لتطابق إحداثيات الماوس مع الشاشة 100%
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

# فحص المكتبات الاختيارية بدون تحميلها وقت التشغيل لتسريع فتح الأداة
HAS_MSS = importlib.util.find_spec('mss') is not None
HAS_PIL = importlib.util.find_spec('PIL') is not None
HAS_TESSERACT_LIB = importlib.util.find_spec('pytesseract') is not None
HAS_WINOCR_LIB = importlib.util.find_spec('winocr') is not None
HAS_EASYOCR_LIB = (
    importlib.util.find_spec('easyocr') is not None
    and importlib.util.find_spec('numpy') is not None
)

keyboard_controller = Controller()
CONFIG_DIR = os.path.join(
    os.environ.get('APPDATA', os.path.expanduser('~')), 'AutoTyperLors'
)
os.makedirs(CONFIG_DIR, exist_ok=True)
CONFIG_FILE = os.path.join(CONFIG_DIR, 'config.json')
SESSION_LOG_FILE = os.path.join(CONFIG_DIR, 'session_log.txt')

AI_OCR_PROMPT = (
    'اقرأ النص الموجود في هذه الصورة بالضبط كما هو وبنفس ترتيب الكلمات العربية '
    'الصحيح من اليمين إلى اليسار. أعد النص المستخرج فقط بدون أي شرح أو '
    'مقدمات أو علامات اقتباس.'
)

ZW_CHARS = ('\u200b', '\u200c', '\u200d')
ARABIC_JOINING_LETTERS = set('بتثجحخسشصضطظعغفقكلمنهيئ')
ARABIC_LETTERS_RANGE = re.compile(r'[\u0621-\u064A]')
TRAILING_PUNCT_RE = re.compile(r'^([^\w\u0600-\u06FF]*)(.*?)([^\w\u0600-\u06FF]*)$')

ADJACENT_KEYS_MAP = {
    'a': 'qwsz', 'b': 'vghn', 'c': 'xdfv', 'd': 'serfcx', 'e': 'wsdr',
    'f': 'drtgvc', 'g': 'ftyhbv', 'h': 'gyujnb', 'i': 'ujko', 'j': 'huikmn',
    'k': 'jiolm', 'l': 'kop', 'm': 'njk', 'n': 'bhjm', 'o': 'iklp',
    'p': 'ol', 'q': 'wa', 'r': 'edft', 's': 'awedxz', 't': 'rfgy',
    'u': 'yhji', 'v': 'cfgb', 'w': 'qase', 'x': 'zsdc', 'y': 'tghu',
    'z': 'asx',
    'ض': 'صش', 'ص': 'ضثس', 'ث': 'صقي', 'ق': 'ثفب', 'ف': 'قغل',
    'غ': 'فعأ', 'ع': 'غهت', 'ه': 'عخن', 'خ': 'هحم', 'ح': 'خجك',
    'ج': 'حدط', 'ش': 'ضسئ', 'س': 'شصيء', 'ي': 'سثبؤ', 'ب': 'يقلر',
    'ل': 'بفا', 'ا': 'لغتة', 'ت': 'اعنو', 'ن': 'تهما', 'م': 'نخكز',
    'ك': 'محطظ', 'ط': 'كج', 'ر': 'بيؤ', 'و': 'تةز', 'ة': 'او',
}

# ==================== محرك ويندوز المدمج (مع إصلاح ترتيب العربي RTL) ====================
WIN_OCR_PS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    return $netTask.Result
}

[Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.FileAccessMode, Windows.Storage, ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrResult, Windows.Media.Ocr, ContentType=WindowsRuntime] | Out-Null
[Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime] | Out-Null

$langs = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages
$engines = @()

$arLang = $langs | Where-Object { $_.LanguageTag -like 'ar*' } | Select-Object -First 1
if ($arLang) {
    $e = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($arLang)
    if ($e) { $engines += $e }
}
$enLang = $langs | Where-Object { $_.LanguageTag -like 'en*' } | Select-Object -First 1
if ($enLang) {
    $e = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($enLang)
    if ($e) { $engines += $e }
}
if ($engines.Count -eq 0) {
    $e = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
    if ($e) { $engines += $e }
}

[Console]::WriteLine('READY')
[Console]::Out.Flush()

while ($true) {
    $line = [Console]::In.ReadLine()
    if ($null -eq $line -or $line -eq 'EXIT') { break }
    try {
        if ($engines.Count -eq 0) {
            throw 'No Windows OCR language pack found'
        }
        $imgPath = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($line))
        $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($imgPath)) ([Windows.Storage.StorageFile])
        $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
        $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        try { $stream.Dispose() } catch {}

        $finalText = ''
        foreach ($eng in $engines) {
            $res = Await ($eng.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
            if ($res -and $res.Lines -and $res.Lines.Count -gt 0) {
                $outLines = @()
                foreach ($ln in $res.Lines) {
                    $words = @($ln.Words)
                    if ($words.Count -eq 0) { continue }
                    $rawLine = ($words | ForEach-Object { $_.Text }) -join ' '
                    if ($rawLine -match '[\u0600-\u06FF]') {
                        $sortedWords = $words | Sort-Object { $_.BoundingRect.X } -Descending
                        $outLines += (($sortedWords | ForEach-Object { $_.Text }) -join ' ')
                    } else {
                        $sortedWords = $words | Sort-Object { $_.BoundingRect.X }
                        $outLines += (($sortedWords | ForEach-Object { $_.Text }) -join ' ')
                    }
                }
                $joined = ($outLines -join "`n").Trim()
                if ($joined.Length -gt 0) {
                    $finalText = $joined
                    break
                }
            }
        }
        try { $bitmap.Dispose() } catch {}
        $b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($finalText))
        [Console]::WriteLine("OK:$b64")
    } catch {
        $errMsg = $_.Exception.Message
        $b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($errMsg))
        [Console]::WriteLine("ERR:$b64")
    }
    [Console]::Out.Flush()
}
"""


class WindowsNativeOCRWorker:
    """محرك OCR المدمج في ويندوز 10/11 مع ترتيب صحيح للكلمات العربية."""

    def __init__(self):
        self.proc = None
        self.lock = threading.Lock()
        self.ps_file = os.path.join(CONFIG_DIR, 'win_ocr_worker_v2.ps1')
        self.tmp_img = os.path.join(tempfile.gettempdir(), 'lors_ocr_capture.png')

    def _ensure_started(self):
        if self.proc is not None and self.proc.poll() is None:
            return True
        try:
            with open(self.ps_file, 'w', encoding='utf-8') as f:
                f.write(WIN_OCR_PS_SCRIPT)
            self.proc = subprocess.Popen(
                [
                    'powershell.exe',
                    '-NoProfile',
                    '-ExecutionPolicy',
                    'Bypass',
                    '-File',
                    self.ps_file,
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=0x08000000,
            )
            ready_line = self.proc.stdout.readline().strip()
            return ready_line == 'READY'
        except Exception:
            self.close()
            return False

    def recognize(self, pil_img):
        with self.lock:
            if not self._ensure_started():
                return '', 'تعذر تشغيل محرك ويندوز المدمج'
            try:
                pil_img.save(self.tmp_img, format='PNG')
                encoded_path = base64.b64encode(
                    self.tmp_img.encode('utf-8')
                ).decode('ascii')
                self.proc.stdin.write(encoded_path + '\n')
                self.proc.stdin.flush()
                resp = self.proc.stdout.readline().strip()
                if resp.startswith('OK:'):
                    text = base64.b64decode(resp[3:]).decode('utf-8', errors='ignore')
                    return text.strip(), ''
                if resp.startswith('ERR:'):
                    err = base64.b64decode(resp[4:]).decode('utf-8', errors='ignore')
                    return '', err
                return '', 'استجابة غير متوقعة من محرك ويندوز'
            except Exception as e:
                self.close()
                return '', str(e)

    def close(self):
        if self.proc is not None:
            try:
                if self.proc.poll() is None:
                    self.proc.stdin.write('EXIT\n')
                    self.proc.stdin.flush()
                    self.proc.terminate()
            except Exception:
                pass
            self.proc = None


# ==================== دوال التحكم بالماوس والنافذة النشطة ====================
class POINT(ctypes.Structure):
    _fields_ = [('x', ctypes.c_long), ('y', ctypes.c_long)]


def get_mouse_pos():
    pt = POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def set_mouse_pos(x, y):
    ctypes.windll.user32.SetCursorPos(int(x), int(y))


def mouse_left_down():
    ctypes.windll.user32.mouse_event(0x0002, 0, 0, 0, 0)


def mouse_left_up():
    ctypes.windll.user32.mouse_event(0x0004, 0, 0, 0, 0)


def mouse_right_click():
    ctypes.windll.user32.mouse_event(0x0008, 0, 0, 0, 0)
    time.sleep(0.02)
    ctypes.windll.user32.mouse_event(0x0010, 0, 0, 0, 0)


def mouse_click_at(x, y):
    set_mouse_pos(x, y)
    time.sleep(0.02)
    mouse_left_down()
    time.sleep(0.02)
    mouse_left_up()


def get_active_window_title():
    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if not hwnd:
            return ''
        length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ''
        buf = ctypes.create_unicode_buffer(length + 1)
        ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value.strip()
    except Exception:
        return ''


# ==================== نوافذ التحديد على الشاشة ====================
class ScreenRegionSelector:

    def __init__(self, parent, callback):
        self.callback = callback
        self.start_x = None
        self.start_y = None
        self.start_x_root = None
        self.start_y_root = None
        self.rect_id = None

        self.win = tk.Toplevel(parent)
        self.win.attributes('-fullscreen', True)
        self.win.attributes('-alpha', 0.30)
        self.win.attributes('-topmost', True)
        self.win.configure(bg='black', cursor='cross')

        self.canvas = tk.Canvas(
            self.win, highlightthickness=0, bg='black', cursor='cross'
        )
        self.canvas.pack(fill='both', expand=True)

        self.canvas.create_text(
            self.win.winfo_screenwidth() // 2,
            45,
            text='اسحب بالماوس لتحديد مكان النص على الشاشة (ESC للإلغاء)',
            fill='#a6e3a1',
            font=('Segoe UI', 14, 'bold'),
        )

        self.canvas.bind('<ButtonPress-1>', self.on_press)
        self.canvas.bind('<B1-Motion>', self.on_drag)
        self.canvas.bind('<ButtonRelease-1>', self.on_release)
        self.win.bind('<Escape>', self.on_cancel)

    def on_cancel(self, event=None):
        self.win.destroy()
        self.callback(None)

    def on_press(self, event):
        self.start_x = event.x
        self.start_y = event.y
        self.start_x_root = event.x_root
        self.start_y_root = event.y_root
        if self.rect_id:
            self.canvas.delete(self.rect_id)
        self.rect_id = self.canvas.create_rectangle(
            self.start_x,
            self.start_y,
            self.start_x,
            self.start_y,
            outline='#89b4fa',
            width=3,
        )

    def on_drag(self, event):
        if self.rect_id:
            self.canvas.coords(
                self.rect_id, self.start_x, self.start_y, event.x, event.y
            )

    def on_release(self, event):
        x1 = min(self.start_x_root, event.x_root)
        y1 = min(self.start_y_root, event.y_root)
        x2 = max(self.start_x_root, event.x_root)
        y2 = max(self.start_y_root, event.y_root)
        self.win.destroy()

        if (x2 - x1) >= 10 and (y2 - y1) >= 10:
            self.callback({
                'left': int(x1),
                'top': int(y1),
                'width': int(x2 - x1),
                'height': int(y2 - y1),
            })
        else:
            self.callback(None)


class ScreenPointSelector:

    def __init__(self, parent, callback):
        self.callback = callback
        self.win = tk.Toplevel(parent)
        self.win.attributes('-fullscreen', True)
        self.win.attributes('-alpha', 0.28)
        self.win.attributes('-topmost', True)
        self.win.configure(bg='black', cursor='target')

        self.canvas = tk.Canvas(
            self.win, highlightthickness=0, bg='black', cursor='target'
        )
        self.canvas.pack(fill='both', expand=True)

        self.canvas.create_text(
            self.win.winfo_screenwidth() // 2,
            45,
            text='اضغط ضغطة وحدة على مكان خانة الكتابة / الشات (ESC للإلغاء)',
            fill='#f9e2af',
            font=('Segoe UI', 14, 'bold'),
        )

        self.canvas.bind('<ButtonPress-1>', self.on_click)
        self.win.bind('<Escape>', self.on_cancel)

    def on_cancel(self, event=None):
        self.win.destroy()
        self.callback(None)

    def on_click(self, event):
        pt = {'x': int(event.x_root), 'y': int(event.y_root)}
        self.win.destroy()
        self.callback(pt)


ENGINE_OPTIONS = [
    'تلقائي ذكي (Gemini ثم المحلي ثم OCR)',
    '✨ Gemini AI (API Key - أدق شي للعربي)',
    '🤖 ذكاء محلي Ollama (يشتغل تلقائي على جهازك)',
    'ويندوز المدمج (مصلّح للعربي بدون تثبيت)',
    'Tesseract OCR (الأساسي)',
    'winocr (مكتبة بايثون)',
    'EasyOCR (ذكاء اصطناعي)',
    'النسخ التلقائي بالماوس (دقة 100%)',
]


class AutoTyperSpaceSymbol:

    def __init__(self, root):
        self.root = root
        self.root.title(
            f'اداءه تسطير v{APP_VERSION} - صنع من x4r3 و u26l'
        )
        self.root.geometry('535x805')
        self.root.minsize(490, 620)
        self.is_running = False
        self.is_oneshot_running = False
        self._save_lock = threading.Lock()
        self._save_timer = None
        self._adv_win = None
        self._suggest_win = None
        self._last_suggestion_time = 0.0
        self._adv_listening_cb = None
        self._adv_ocr_widgets = {}
        self.has_placeholder = True
        self.mention_has_placeholder = True

        # التحديث التلقائي وزر السيرفر المتغيّر وزر القناة
        self.current_server_name = DEFAULT_SERVER_NAME
        self.current_server_url = DEFAULT_SERVER_URL
        self.current_channel_name = DEFAULT_CHANNEL_NAME
        self.current_channel_url = DEFAULT_CHANNEL_URL
        self._update_in_progress = False

        # القيم الافتراضية الأساسية
        self.start_key = 'f1'
        self.stop_key = 'f2'
        self.oneshot_key = 'f3'
        self.saved_presets = {'التسطير الأول': ''}
        self.last_preset = 'التسطير الأول'
        self.saved_mention_presets = {'المنشن الأول': ''}
        self.last_mention_preset = 'المنشن الأول'
        self.delay_val = 2
        self.speed_val = 0.03
        self.symbol_val = '~'
        self.custom_symbol_val = '*_*'
        self.loop_mode_val = 'infinite'
        self.loop_count_val = 5
        self.randomize_val = False
        self.cycle_presets_val = False
        self.random_presets_val = False
        self.clean_symbols_val = True
        self.clean_target_symbol_val = ', ، ( )'
        self.use_clipboard_paste_val = True
        self.enable_human_typing_val = False
        self.enable_window_lock_val = False
        self.locked_window_title_val = ''
        self.topmost_val = True

        # القيم الافتراضية للإعدادات المتقدمة (الأساسيات)
        self.paste_delay_ms = 50
        self.enable_anti_spam = False
        self.anti_spam_min = 1.0
        self.anti_spam_max = 2.0
        self.enable_countdown = False
        self.discord_format = 'none'
        self.enable_dynamic_vars = False
        self.enable_auto_timer = False
        self.auto_timer_minutes = 5
        self.opacity_val = 1.0

        # القيم الافتراضية لقراءة الشاشة OCR + AI (داخل الإعدادات المتقدمة - مقفلة افتراضياً)
        self.use_screen_ocr_val = False
        self.watch_change_only_val = False
        self.screen_region_val = None
        self.chat_point_val = None
        self.ocr_engine_val = ENGINE_OPTIONS[0]
        self.gemini_api_key_val = ''
        self.ollama_model_val = 'qwen2.5vl:3b'
        self.auto_start_ai_val = True
        self.reverse_arabic_ocr_val = False
        self.enable_typo_fix_val = True
        self.typo_dict = {'بع': 'يع'}

        # 1) وضع Hold + Macro (مقفل افتراضياً)
        self.enable_hold_macro = False
        self.hold_macro_hotkey = 'f4'
        self.hold_macro_mode = 'hold_plus_macro'
        self.hold_macro_activation = 'toggle'
        self.hold_key_target = 'w'
        self.macro_sequence = 'space, e'
        self.macro_interval_ms = 150
        self.hold_macro_running = False
        self._hm_stop_event = threading.Event()
        self._hm_key_down_guard = False
        self._hm_held_keys = set()

        # 2) تبديل ترتيب الكلمات (مقفل افتراضياً)
        self.enable_word_shuffle = False
        self.word_shuffle_mode = 'swap_adjacent'
        self.word_shuffle_keep_first = False
        self.word_shuffle_keep_last = False
        self.word_shuffle_preserve_punct = True

        # 3) مزايا Pro الإضافية (مقفلة افتراضياً)
        self.enable_stealth_zw = False
        self.enable_arabic_kashida = False
        self.kashida_intensity = 2
        self.enable_human_typo = False
        self.human_typo_rate = 6
        self.enable_anti_dup_guard = False
        self.anti_dup_history_size = 15
        self._recent_sent_history = deque(maxlen=15)
        self.enable_burst_mode = False
        self.burst_size = 5
        self.burst_cooldown_sec = 3.5
        self.enable_mention_rotation = False
        self._mention_rot_index = 0
        self.enable_clipboard_restore = False
        self.enable_boss_key = False
        self.boss_key = 'f9'
        self._is_hidden_boss = False
        self.enable_session_logger = False

        self.listening_for = None
        self.chars_typed = 0
        self.start_time = 0

        self.win_ocr_worker = WindowsNativeOCRWorker()
        self.ollama_proc = None
        self.easyocr_reader = None
        self.tesseract_path = self._find_tesseract_exe()

        self.load_config()
        self._recent_sent_history = deque(
            maxlen=max(3, int(self.anti_dup_history_size))
        )
        self.setup_ui()
        self.update_hotkeys_silently()

        if self.use_screen_ocr_val and self.auto_start_ai_val:
            threading.Thread(target=self.ensure_local_ai_ready, daemon=True).start()

        # فحص التحديث التلقائي وزر السيرفر والقناة في الخلفية
        threading.Thread(target=self.check_remote_updates, daemon=True).start()

        self.root.protocol('WM_DELETE_WINDOW', self.on_closing)

    # ==================== التحديث التلقائي وزر السيرفر والقناة ====================
    def open_dynamic_server(self):
        if self.current_server_url:
            webbrowser.open(self.current_server_url)

    def open_dynamic_channel(self):
        if self.current_channel_url:
            webbrowser.open(self.current_channel_url)

    def _parse_version(self, v_str):
        try:
            return tuple(
                int(x) for x in str(v_str).strip().lstrip('vV').split('.')
            )
        except Exception:
            return (0,)

    def check_remote_updates(self):
        if not REMOTE_CONFIG_URL:
            return
        try:
            url = f'{REMOTE_CONFIG_URL}?t={int(time.time())}'
            req = urllib.request.Request(
                url,
                headers={
                    'User-Agent': 'AutoTyperLors-Updater',
                    'Cache-Control': 'no-cache',
                },
            )
            with urllib.request.urlopen(req, timeout=6) as resp:
                remote = json.loads(resp.read().decode('utf-8'))

            new_srv_url = (remote.get('server_url') or '').strip()
            new_srv_name = (remote.get('server_name') or '').strip()
            if new_srv_url:
                self.current_server_url = new_srv_url
            if new_srv_name:
                self.current_server_name = new_srv_name
                self.root.after(
                    0,
                    lambda n=new_srv_name: (
                        self.server_btn.config(text=n)
                        if hasattr(self, 'server_btn') and self.server_btn.winfo_exists()
                        else None
                    ),
                )

            new_ch_url = (remote.get('channel_url') or '').strip()
            new_ch_name = (remote.get('channel_name') or '').strip()
            if new_ch_url:
                self.current_channel_url = new_ch_url
            if new_ch_name:
                self.current_channel_name = new_ch_name
                self.root.after(
                    0,
                    lambda n=new_ch_name: (
                        self.channel_btn.config(text=n)
                        if hasattr(self, 'channel_btn') and self.channel_btn.winfo_exists()
                        else None
                    ),
                )

            remote_ver = (remote.get('version') or '').strip()
            if remote_ver and self._parse_version(remote_ver) > self._parse_version(
                APP_VERSION
            ):
                self._perform_auto_update(remote, remote_ver)
        except Exception:
            pass

    def _perform_auto_update(self, remote, remote_ver):
        if self._update_in_progress:
            return
        self._update_in_progress = True
        try:
            is_frozen = getattr(sys, 'frozen', False)
            download_url = (
                remote.get('exe_url') if is_frozen else remote.get('py_url')
            ) or ''
            download_url = download_url.strip()
            if not download_url:
                return

            self.update_stats_safe(f'🔄 جاري تنزيل التحديث v{remote_ver}...')
            req = urllib.request.Request(
                f'{download_url}?t={int(time.time())}',
                headers={
                    'User-Agent': 'AutoTyperLors-Updater',
                    'Cache-Control': 'no-cache',
                },
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()

            if is_frozen:
                if len(data) < 1024 or data[:2] != b'MZ':
                    return
                current_exe = os.path.abspath(sys.executable)
                new_exe = current_exe + '.new'
                with open(new_exe, 'wb') as f:
                    f.write(data)

                bat_path = os.path.join(
                    tempfile.gettempdir(), 'lors_autoupdate.bat'
                )
                bat_script = (
                    '@echo off\r\n'
                    'chcp 65001 > nul\r\n'
                    'timeout /t 2 /nobreak > nul\r\n'
                    f'move /y "{new_exe}" "{current_exe}" > nul\r\n'
                    f'start "" "{current_exe}"\r\n'
                    'del "%~f0"\r\n'
                )
                with open(bat_path, 'w', encoding='utf-8') as f:
                    f.write(bat_script)

                subprocess.Popen(
                    ['cmd', '/c', bat_path],
                    creationflags=0x08000000,
                )
                self.root.after(0, self.on_closing)
            else:
                code_text = data.decode('utf-8')
                compile(code_text, '<update>', 'exec')
                current_py = os.path.abspath(__file__)
                tmp_py = current_py + '.tmp'
                with open(tmp_py, 'w', encoding='utf-8') as f:
                    f.write(code_text)
                os.replace(tmp_py, current_py)

                subprocess.Popen([sys.executable, current_py])
                self.root.after(0, self.on_closing)
        except Exception:
            self.update_stats_safe(
                '⚠️ تعذر التحديث التلقائي — الأداة تعمل طبيعي'
            )
        finally:
            self._update_in_progress = False

    # ==================== نظام الاقتراحات عبر Discord Webhook ====================
    def open_suggestions_window(self):
        if self._suggest_win is not None and self._suggest_win.winfo_exists():
            self._suggest_win.lift()
            return

        bg = '#181825'
        card = '#313244'
        fg = '#cdd6f4'

        win = tk.Toplevel(self.root)
        self._suggest_win = win
        win.title('💡 اقتراحاتكم — اداءه تسطير')
        win.geometry('430x380')
        win.resizable(False, False)
        win.configure(bg=bg)
        win.attributes('-topmost', True)

        tk.Label(
            win,
            text='💡 شاركنا اقتراحك أو أي مشكلة واجهتك',
            font=('Segoe UI', 11, 'bold'),
            bg=bg,
            fg='#f9e2af',
        ).pack(pady=(10, 4))

        tk.Label(
            win,
            text='اسمك أو يوزرك في ديسكورد:',
            font=('Segoe UI', 9, 'bold'),
            bg=bg,
            fg='#89dceb',
        ).pack(anchor='w', padx=14, pady=(4, 2))

        user_entry = tk.Entry(
            win,
            font=('Segoe UI', 10),
            bg=card,
            fg=fg,
            insertbackground='white',
            relief='flat',
        )
        user_entry.pack(fill='x', padx=14, pady=(0, 8), ipady=4)

        tk.Label(
            win,
            text='اكتب اقتراحك هنا:',
            font=('Segoe UI', 9, 'bold'),
            bg=bg,
            fg='#a6e3a1',
        ).pack(anchor='w', padx=14, pady=(2, 2))

        suggest_text = tk.Text(
            win,
            height=8,
            font=('Segoe UI', 10),
            bg=card,
            fg=fg,
            insertbackground='white',
            relief='flat',
            wrap='word',
        )
        suggest_text.pack(fill='both', expand=True, padx=14, pady=(0, 8))

        status_lbl = tk.Label(
            win, text='', font=('Segoe UI', 8, 'bold'), bg=bg, fg='#f9e2af'
        )
        status_lbl.pack(pady=(0, 4))

        send_btn = tk.Button(
            win,
            text='📤 إرسال الاقتراح',
            font=('Segoe UI', 10, 'bold'),
            bg='#a6e3a1',
            fg='#11111b',
            relief='flat',
            cursor='hand2',
        )
        send_btn.pack(fill='x', padx=14, pady=(0, 12), ipady=4)

        def _on_send():
            now = time.time()
            remaining = int(
                SUGGESTION_COOLDOWN_SEC - (now - self._last_suggestion_time)
            )
            if remaining > 0:
                status_lbl.config(
                    text=f'⏳ انتظر {remaining} ثانية قبل إرسال اقتراح جديد',
                    fg='#fab387',
                )
                return

            author = user_entry.get().strip() or 'مجهول'
            body = suggest_text.get('1.0', tk.END).strip()
            if not body:
                status_lbl.config(text='⚠️ اكتب اقتراحك أولاً!', fg='#f38ba8')
                return

            send_btn.config(state='disabled', text='⏳ جاري الإرسال...')
            status_lbl.config(text='جاري إرسال اقتراحك إلى ديسكورد...', fg='#f9e2af')

            def _worker():
                ok, err = self._send_suggestion_webhook(author, body)

                def _done():
                    if not win.winfo_exists():
                        return
                    if ok:
                        self._last_suggestion_time = time.time()
                        win.destroy()
                        self._suggest_win = None
                        messagebox.showinfo(
                            'تم الإرسال',
                            '✅ تم إرسال اقتراحك بنجاح! شكراً لمساهمتك.',
                        )
                    else:
                        send_btn.config(state='normal', text='📤 إرسال الاقتراح')
                        status_lbl.config(text=f'❌ فشل الإرسال: {err}', fg='#f38ba8')

                self.root.after(0, _done)

            threading.Thread(target=_worker, daemon=True).start()

        send_btn.config(command=_on_send)

        def _on_close():
            win.destroy()
            self._suggest_win = None

        win.protocol('WM_DELETE_WINDOW', _on_close)

    def _send_suggestion_webhook(self, author, suggestion_body):
        if not SUGGESTIONS_WEBHOOK_URL:
            return False, 'رابط الويب هوك غير مضبوط'
        try:
            pc_name = os.environ.get('COMPUTERNAME', 'غير معروف')
            payload = {
                'username': 'اقتراحات اداءه تسطير',
                'embeds': [{
                    'title': '💡 اقتراح جديد وصل!',
                    'color': 0x89B4FA,
                    'fields': [
                        {
                            'name': '👤 الاسم / يوزر ديسكورد',
                            'value': author[:256],
                            'inline': True,
                        },
                        {
                            'name': '📦 الإصدار',
                            'value': f'v{APP_VERSION}',
                            'inline': True,
                        },
                        {
                            'name': '💻 الجهاز',
                            'value': pc_name[:128],
                            'inline': True,
                        },
                        {
                            'name': '📝 نص الاقتراح',
                            'value': suggestion_body[:1024],
                            'inline': False,
                        },
                    ],
                    'footer': {'text': 'اداءه تسطير - صنع من x4r3 و u26l'},
                    'timestamp': datetime.now(timezone.utc).isoformat(),
                }],
            }
            data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
            req = urllib.request.Request(
                SUGGESTIONS_WEBHOOK_URL,
                data=data,
                headers={
                    'Content-Type': 'application/json',
                    'User-Agent': 'AutoTyperLors-Webhook/2.0',
                },
                method='POST',
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                if resp.status in (200, 204):
                    return True, ''
                return False, f'HTTP {resp.status}'
        except urllib.error.HTTPError as e:
            return False, f'HTTP {e.code}'
        except Exception as e:
            return False, str(e)

    def _find_tesseract_exe(self):
        candidates = [
            r'C:\Program Files\Tesseract-OCR\tesseract.exe',
            r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe',
            os.path.join(
                os.environ.get('LOCALAPPDATA', ''),
                'Programs',
                'Tesseract-OCR',
                'tesseract.exe',
            ),
            shutil.which('tesseract') or '',
        ]
        for path in candidates:
            if path and os.path.exists(path):
                return path
        return None

    def _find_ollama_exe(self):
        candidates = [
            shutil.which('ollama') or '',
            os.path.join(
                os.environ.get('LOCALAPPDATA', ''),
                'Programs',
                'Ollama',
                'ollama.exe',
            ),
        ]
        for path in candidates:
            if path and os.path.exists(path):
                return path
        return None

    def _is_ollama_running(self):
        try:
            req = urllib.request.Request('http://127.0.0.1:11434/api/tags')
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                return resp.status == 200
        except Exception:
            return False

    def ensure_local_ai_ready(self):
        if self._is_ollama_running():
            return True
        ollama_exe = self._find_ollama_exe()
        if not ollama_exe:
            return False
        try:
            self.update_ocr_preview_safe(
                '🤖 جاري تشغيل الذكاء الاصطناعي المحلي (Ollama) تلقائياً...', '#f9e2af'
            )
            self.ollama_proc = subprocess.Popen(
                [ollama_exe, 'serve'],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=0x08000000,
            )
            for _ in range(15):
                time.sleep(0.4)
                if self._is_ollama_running():
                    self.update_ocr_preview_safe(
                        '✅ تم تشغيل الذكاء الاصطناعي المحلي (Ollama) بنجاح!', '#a6e3a1'
                    )
                    return True
        except Exception:
            pass
        return False

    # ==================== الواجهة الرئيسية ====================
    def setup_ui(self):
        bg_color = '#1e1e2e'
        fg_color = '#cdd6f4'
        card_bg = '#313244'
        accent_color = '#89b4fa'
        self.root.configure(bg=bg_color)
        self.root.attributes('-topmost', self.topmost_val)
        self.root.attributes('-alpha', self.opacity_val)

        # ===== الشريط السفلي المثبت =====
        bottom_bar = tk.Frame(self.root, bg=bg_color)
        bottom_bar.pack(side='bottom', fill='x', padx=12, pady=6)

        stats_frame = tk.Frame(bottom_bar, bg='#242438')
        stats_frame.pack(fill='x', pady=2)
        self.stats_label = tk.Label(
            stats_frame,
            text='📊 الحروف المسدرة: 0 | الوقت: 00:00',
            bg='#242438',
            fg='#a6e3a1',
            font=('Segoe UI', 9, 'bold'),
        )
        self.stats_label.pack(pady=3)

        btn_frame = tk.Frame(bottom_bar, bg=bg_color)
        btn_frame.pack(fill='x', pady=3)
        self.start_btn = tk.Button(
            btn_frame,
            text='▶ ابدأ التسطير',
            font=('Segoe UI', 10, 'bold'),
            bg='#a6e3a1',
            fg='#11111b',
            relief='flat',
            command=self.start_thread,
        )
        self.start_btn.pack(side='left', fill='x', expand=True, padx=2)

        self.oneshot_run_btn = tk.Button(
            btn_frame,
            text='⚡ إرسال مرة واحدة',
            font=('Segoe UI', 9, 'bold'),
            bg='#f9e2af',
            fg='#11111b',
            relief='flat',
            command=self.run_oneshot_thread,
        )
        self.oneshot_run_btn.pack(side='left', fill='x', expand=True, padx=2)

        self.stop_btn = tk.Button(
            btn_frame,
            text='⏹ إيقاف',
            font=('Segoe UI', 10, 'bold'),
            bg='#f38ba8',
            fg='#11111b',
            relief='flat',
            command=self.stop_all_operations,
        )
        self.stop_btn.pack(side='right', fill='x', expand=True, padx=2)

        self.topmost_var = tk.BooleanVar(value=self.topmost_val)
        tk.Checkbutton(
            bottom_bar,
            text='دائماً في المقدمة (Topmost فوق كل البرامج)',
            variable=self.topmost_var,
            bg=bg_color,
            fg=fg_color,
            selectcolor=card_bg,
            activebackground=bg_color,
            activeforeground=fg_color,
            command=self.toggle_topmost,
        ).pack(pady=1)

        # أزرار السيرفر والقناة والاقتراحات + الحقوق
        footer_row = tk.Frame(bottom_bar, bg=bg_color)
        footer_row.pack(fill='x', pady=(2, 0))

        self.server_btn = tk.Button(
            footer_row,
            text=self.current_server_name,
            font=('Segoe UI', 8, 'bold'),
            bg='#5865F2',
            fg='white',
            relief='flat',
            cursor='hand2',
            command=self.open_dynamic_server,
        )
        self.server_btn.pack(side='left', fill='x', expand=True, padx=(0, 3))

        self.channel_btn = tk.Button(
            footer_row,
            text=self.current_channel_name,
            font=('Segoe UI', 8, 'bold'),
            bg='#FF0000',
            fg='white',
            relief='flat',
            cursor='hand2',
            command=self.open_dynamic_channel,
        )
        self.channel_btn.pack(side='left', fill='x', expand=True, padx=(0, 3))

        self.suggest_btn = tk.Button(
            footer_row,
            text='💡 اقتراحاتكم',
            font=('Segoe UI', 8, 'bold'),
            bg='#f9e2af',
            fg='#11111b',
            relief='flat',
            cursor='hand2',
            command=self.open_suggestions_window,
        )
        self.suggest_btn.pack(side='left', fill='x', expand=True, padx=(0, 4))

        tk.Label(
            footer_row,
            text=f'صنع من x4r3 و u26l | v{APP_VERSION}',
            bg=bg_color,
            fg='#a6adc8',
            font=('Segoe UI', 8, 'bold'),
        ).pack(side='right', padx=2)

        # ===== منطقة المحتوى القابلة للتمرير =====
        scroll_container = tk.Frame(self.root, bg=bg_color)
        scroll_container.pack(side='top', fill='both', expand=True)

        self.main_canvas = tk.Canvas(
            scroll_container, bg=bg_color, highlightthickness=0
        )
        scrollbar = ttk.Scrollbar(
            scroll_container, orient='vertical', command=self.main_canvas.yview
        )
        self.content_frame = tk.Frame(self.main_canvas, bg=bg_color)

        self.content_frame.bind(
            '<Configure>',
            lambda e: self.main_canvas.configure(
                scrollregion=self.main_canvas.bbox('all')
            ),
        )

        self.canvas_window = self.main_canvas.create_window(
            (0, 0), window=self.content_frame, anchor='nw'
        )
        self.main_canvas.bind(
            '<Configure>',
            lambda e: self.main_canvas.itemconfig(
                self.canvas_window, width=e.width
            ),
        )
        self.main_canvas.configure(yscrollcommand=scrollbar.set)

        self.main_canvas.pack(side='left', fill='both', expand=True)
        scrollbar.pack(side='right', fill='y')

        self.root.bind('<MouseWheel>', self._on_mousewheel)

        # ===== العنوان والحقوق =====
        tk.Label(
            self.content_frame,
            text='اداءه تسطير',
            font=('Segoe UI', 12, 'bold'),
            bg=bg_color,
            fg=accent_color,
        ).pack(pady=4)

        # ===== أزرار الاختصارات والإعدادات =====
        keys_frame = tk.LabelFrame(
            self.content_frame,
            text=' أزرار الاختصارات والإعدادات ',
            bg=bg_color,
            fg=fg_color,
            font=('Segoe UI', 9, 'bold'),
        )
        keys_frame.pack(fill='x', padx=12, pady=2)

        keys_sub_frame = tk.Frame(keys_frame, bg=bg_color)
        keys_sub_frame.pack(side='left', padx=5, pady=2)

        tk.Label(keys_sub_frame, text='زر البدء:', bg=bg_color, fg=fg_color).grid(
            row=0, column=0, padx=4, pady=2, sticky='w'
        )
        self.start_btn_display = tk.Button(
            keys_sub_frame,
            text=self.start_key.upper(),
            width=11,
            bg=card_bg,
            fg='#a6e3a1',
            relief='flat',
            font=('Segoe UI', 9, 'bold'),
            command=lambda: self.start_listening('start'),
        )
        self.start_btn_display.grid(row=0, column=1, padx=4, pady=2)

        tk.Label(keys_sub_frame, text='زر الإيقاف:', bg=bg_color, fg=fg_color).grid(
            row=1, column=0, padx=4, pady=2, sticky='w'
        )
        self.stop_btn_display = tk.Button(
            keys_sub_frame,
            text=self.stop_key.upper(),
            width=11,
            bg=card_bg,
            fg='#f38ba8',
            relief='flat',
            font=('Segoe UI', 9, 'bold'),
            command=lambda: self.start_listening('stop'),
        )
        self.stop_btn_display.grid(row=1, column=1, padx=4, pady=2)

        tk.Label(
            keys_sub_frame, text='⚡ ضغطة وحدة:', bg=bg_color, fg='#f9e2af'
        ).grid(row=2, column=0, padx=4, pady=2, sticky='w')
        self.oneshot_btn_display = tk.Button(
            keys_sub_frame,
            text=self.oneshot_key.upper(),
            width=11,
            bg=card_bg,
            fg='#f9e2af',
            relief='flat',
            font=('Segoe UI', 9, 'bold'),
            command=lambda: self.start_listening('oneshot'),
        )
        self.oneshot_btn_display.grid(row=2, column=1, padx=4, pady=2)

        right_tools = tk.Frame(keys_frame, bg=bg_color)
        right_tools.pack(side='right', padx=8, pady=4, fill='y')

        tk.Button(
            right_tools,
            text='⚙️ الإعدادات المتقدمة',
            bg='#cba6f7',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 9, 'bold'),
            command=self.open_advanced_settings,
        ).pack(fill='x', pady=12)

        # ===== قسم قفل النافذة المستهدفة =====
        lock_frame = tk.LabelFrame(
            self.content_frame,
            text=' 🔒 قفل النافذة المستهدفة (حماية عند Alt+Tab) ',
            bg=bg_color,
            fg='#f9e2af',
            font=('Segoe UI', 9, 'bold'),
        )
        lock_frame.pack(fill='x', padx=12, pady=3)

        lock_row = tk.Frame(lock_frame, bg=bg_color)
        lock_row.pack(fill='x', padx=5, pady=3)

        self.enable_window_lock_var = tk.BooleanVar(
            value=self.enable_window_lock_val
        )
        tk.Checkbutton(
            lock_row,
            text='قفل على:',
            variable=self.enable_window_lock_var,
            bg=bg_color,
            fg='#f9e2af',
            selectcolor=card_bg,
            activebackground=bg_color,
            activeforeground='#f9e2af',
            font=('Segoe UI', 8, 'bold'),
            command=self._sync_window_lock_state,
        ).pack(side='left')

        self.window_lock_entry = tk.Entry(
            lock_row, bg=card_bg, fg=fg_color, insertbackground='white'
        )
        self.window_lock_entry.insert(0, self.locked_window_title_val)
        self.window_lock_entry.pack(side='left', fill='x', expand=True, padx=4)
        self.window_lock_entry.bind(
            '<KeyRelease>', lambda e: self._sync_window_lock_state()
        )

        self.capture_win_btn = tk.Button(
            lock_row,
            text='📌 التقط النافذة (3ث)',
            bg='#f9e2af',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=self.start_capture_target_window,
        )
        self.capture_win_btn.pack(side='right', padx=2)

        # ===== النصوص وقوائم الحفظ =====
        text_frame = tk.LabelFrame(
            self.content_frame,
            text='  النصوص وقوائم الحفظ المخصصة ',
            bg=bg_color,
            fg=fg_color,
            font=('Segoe UI', 9, 'bold'),
        )
        text_frame.pack(fill='x', padx=12, pady=3)

        search_bar = tk.Frame(text_frame, bg=bg_color)
        search_bar.pack(fill='x', padx=5, pady=2)
        tk.Label(
            search_bar,
            text='🔍 بحث:',
            bg=bg_color,
            fg='#89dceb',
            font=('Segoe UI', 8, 'bold'),
        ).pack(side='left', padx=2)

        self.preset_search_entry = tk.Entry(
            search_bar, bg=card_bg, fg=fg_color, insertbackground='white'
        )
        self.preset_search_entry.pack(side='left', fill='x', expand=True, padx=4)
        self.preset_search_entry.bind(
            '<KeyRelease>', lambda e: self.update_preset_dropdown()
        )

        self.preset_count_label = tk.Label(
            search_bar, text='', bg=bg_color, fg='#a6adc8', font=('Segoe UI', 8)
        )
        self.preset_count_label.pack(side='left', padx=3)

        tk.Button(
            search_bar,
            text='📂 استيراد TXT',
            bg='#cba6f7',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=self.import_presets_from_txt,
        ).pack(side='right', padx=2)

        preset_bar1 = tk.Frame(text_frame, bg=bg_color)
        preset_bar1.pack(fill='x', padx=5, pady=1)
        tk.Label(
            preset_bar1,
            text='اختر المحفوظ:',
            bg=bg_color,
            fg=fg_color,
            font=('Segoe UI', 8),
        ).pack(side='left', padx=2)
        self.preset_var = tk.StringVar(value=self.last_preset)
        self.preset_combo = ttk.Combobox(
            preset_bar1, textvariable=self.preset_var, state='readonly', width=20
        )
        self.preset_combo.pack(side='left', fill='x', expand=True, padx=3)
        self.preset_combo.bind('<<ComboboxSelected>>', self.on_preset_change)
        tk.Button(
            preset_bar1,
            text='حذف الحفظ',
            bg='#f38ba8',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=self.delete_custom_preset,
        ).pack(side='right', padx=3)

        preset_bar2 = tk.Frame(text_frame, bg=bg_color)
        preset_bar2.pack(fill='x', padx=5, pady=1)
        tk.Label(
            preset_bar2,
            text='اسم الحفظ الجديد:',
            bg=bg_color,
            fg=fg_color,
            font=('Segoe UI', 8),
        ).pack(side='left', padx=2)
        self.preset_name_entry = tk.Entry(
            preset_bar2, width=14, bg=card_bg, fg=fg_color, insertbackground='white'
        )
        self.preset_name_entry.pack(side='left', padx=3)

        tk.Button(
            preset_bar2,
            text='📋 لصق',
            bg='#f9e2af',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=self.paste_from_clipboard,
        ).pack(side='right', padx=2)

        tk.Button(
            preset_bar2,
            text='💾 حفظ / تحديث',
            bg=accent_color,
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=self.save_custom_preset,
        ).pack(side='right', padx=2)

        self.text_area = tk.Text(
            text_frame,
            height=4,
            font=('Consolas', 10),
            bg=card_bg,
            fg='#6c7086',
            relief='flat',
            insertbackground='white',
        )
        self.text_area.pack(fill='both', expand=True, padx=5, pady=3)
        self.placeholder_text = (
            'اكتب تسطيرك هنا (أو افصل بين الجمل بأسطر للتبديل العشوائي)...'
        )
        self.update_preset_dropdown()
        self.load_selected_preset()
        self.text_area.bind('<FocusIn>', self.remove_placeholder)
        self.text_area.bind('<FocusOut>', self.add_placeholder)
        self.text_area.bind('<KeyRelease>', self.check_text_content)

        self.randomize_var = tk.BooleanVar(value=self.randomize_val)
        tk.Checkbutton(
            text_frame,
            text='🔀 تفعيل التبديل العشوائي بين الأسطر (لكل تكرار جملة)',
            variable=self.randomize_var,
            bg=bg_color,
            fg=fg_color,
            selectcolor=card_bg,
            activebackground=bg_color,
            activeforeground=fg_color,
            font=('Segoe UI', 8),
            command=self.schedule_save_config,
        ).pack(anchor='w', padx=5, pady=1)

        self.cycle_presets_var = tk.BooleanVar(value=self.cycle_presets_val)
        tk.Checkbutton(
            text_frame,
            text='🔄 التبديل بين المحفوظات (الدوران بالترتيب بين كل الحفظ)',
            variable=self.cycle_presets_var,
            bg=bg_color,
            fg=fg_color,
            selectcolor=card_bg,
            activebackground=bg_color,
            activeforeground=fg_color,
            font=('Segoe UI', 8, 'bold'),
            command=self.on_cycle_presets_toggle,
        ).pack(anchor='w', padx=5, pady=1)

        self.random_presets_var = tk.BooleanVar(value=self.random_presets_val)
        tk.Checkbutton(
            text_frame,
            text='🎲 التبديل العشوائي بين المحفوظات (بدون تكرار حتى تخلص كلها)',
            variable=self.random_presets_var,
            bg=bg_color,
            fg='#a6e3a1',
            selectcolor=card_bg,
            activebackground=bg_color,
            activeforeground='#a6e3a1',
            font=('Segoe UI', 8, 'bold'),
            command=self.on_random_presets_toggle,
        ).pack(anchor='w', padx=5, pady=1)

        clean_frame = tk.Frame(text_frame, bg=bg_color)
        clean_frame.pack(fill='x', padx=5, pady=2)

        self.clean_symbols_var = tk.BooleanVar(value=self.clean_symbols_val)
        tk.Checkbutton(
            clean_frame,
            text='🧹 حذف الرموز واستبدالها بمسافة:',
            variable=self.clean_symbols_var,
            bg=bg_color,
            fg='#89dceb',
            selectcolor=card_bg,
            activebackground=bg_color,
            activeforeground='#89dceb',
            font=('Segoe UI', 8, 'bold'),
            command=self.schedule_save_config,
        ).pack(side='left')

        self.clean_target_symbol_entry = tk.Entry(
            clean_frame,
            width=12,
            bg=card_bg,
            fg=fg_color,
            insertbackground='white',
            justify='center',
        )
        self.clean_target_symbol_entry.insert(0, self.clean_target_symbol_val)
        self.clean_target_symbol_entry.pack(side='left', padx=5)
        self.clean_target_symbol_entry.bind(
            '<KeyRelease>', lambda e: self.schedule_save_config()
        )

        self.use_clipboard_paste_var = tk.BooleanVar(
            value=self.use_clipboard_paste_val
        )
        tk.Checkbutton(
            text_frame,
            text='⚡ لصق النص بسرعة فوراً (موصى به بشدة للعربي)',
            variable=self.use_clipboard_paste_var,
            bg=bg_color,
            fg='#fab387',
            selectcolor=card_bg,
            activebackground=bg_color,
            activeforeground='#fab387',
            font=('Segoe UI', 8, 'bold'),
            command=self.schedule_save_config,
        ).pack(anchor='w', padx=5, pady=1)

        # ===== قسم المنشنات الذكي =====
        mention_frame = tk.LabelFrame(
            self.content_frame,
            text='  قائمة المنشنات المحفوظة (تحويل تلقائي للأيدي إلى منشن) ',
            bg=bg_color,
            fg=fg_color,
            font=('Segoe UI', 9, 'bold'),
        )
        mention_frame.pack(fill='x', padx=12, pady=3)

        mention_bar1 = tk.Frame(mention_frame, bg=bg_color)
        mention_bar1.pack(fill='x', padx=5, pady=1)
        tk.Label(
            mention_bar1,
            text='اختر المنشن:',
            bg=bg_color,
            fg=fg_color,
            font=('Segoe UI', 8),
        ).pack(side='left', padx=2)
        self.mention_preset_var = tk.StringVar(value=self.last_mention_preset)
        self.mention_preset_combo = ttk.Combobox(
            mention_bar1,
            textvariable=self.mention_preset_var,
            state='readonly',
            width=16,
        )
        self.mention_preset_combo.pack(side='left', padx=3)
        self.mention_preset_combo.bind(
            '<<ComboboxSelected>>', self.on_mention_preset_change
        )
        tk.Button(
            mention_bar1,
            text='حذف الحفظ',
            bg='#f38ba8',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=self.delete_mention_preset,
        ).pack(side='right', padx=3)

        mention_bar2 = tk.Frame(mention_frame, bg=bg_color)
        mention_bar2.pack(fill='x', padx=5, pady=1)
        tk.Label(
            mention_bar2,
            text='اسم حفظ المنشن:',
            bg=bg_color,
            fg=fg_color,
            font=('Segoe UI', 8),
        ).pack(side='left', padx=2)
        self.mention_name_entry = tk.Entry(
            mention_bar2, width=13, bg=card_bg, fg=fg_color, insertbackground='white'
        )
        self.mention_name_entry.pack(side='left', padx=3)

        tk.Button(
            mention_bar2,
            text='📋 لصق',
            bg='#f9e2af',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=self.paste_mention_from_clipboard,
        ).pack(side='right', padx=2)

        tk.Button(
            mention_bar2,
            text='💾 حفظ / تحديث',
            bg=accent_color,
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=self.save_mention_preset,
        ).pack(side='right', padx=2)

        self.mention_text_area = tk.Text(
            mention_frame,
            height=2,
            font=('Consolas', 10),
            bg=card_bg,
            fg='#6c7086',
            relief='flat',
            insertbackground='white',
        )
        self.mention_text_area.pack(fill='both', expand=True, padx=5, pady=2)
        self.mention_placeholder_text = (
            'اكتب الأيدي مباشرة أو المنشن (مثال: 1542565417187278930)...'
        )
        self.update_mention_preset_dropdown()
        self.load_selected_mention_preset()
        self.mention_text_area.bind('<FocusIn>', self.remove_mention_placeholder)
        self.mention_text_area.bind('<FocusOut>', self.add_mention_placeholder)
        self.mention_text_area.bind('<KeyRelease>', self.check_mention_text_content)

        # ===== العلامات المربوطة بالمسافة =====
        symbol_frame = tk.LabelFrame(
            self.content_frame,
            text=' اختر العلامة المربوطة بالمسافة ',
            bg=bg_color,
            fg=fg_color,
            font=('Segoe UI', 9, 'bold'),
        )
        symbol_frame.pack(fill='x', padx=12, pady=3)
        self.symbol_var = tk.StringVar(value=self.symbol_val)

        for row_items in (
            [('~ (تداولة)', '~'), ('= (يساوي)', '='), ('بلا علامة', 'none')],
            [('- (شرطة)', '-'), ('| (خط عمودي)', '|')],
            [('+', '+'), (', (فاصلة)', ',')],
        ):
            rf = tk.Frame(symbol_frame, bg=bg_color)
            rf.pack(fill='x', padx=5, pady=1)
            for text, val in row_items:
                tk.Radiobutton(
                    rf,
                    text=text,
                    variable=self.symbol_var,
                    value=val,
                    bg=bg_color,
                    fg=fg_color,
                    selectcolor=card_bg,
                    activebackground=bg_color,
                    activeforeground=fg_color,
                    command=self.schedule_save_config,
                ).pack(side='left', padx=10)

        custom_frame = tk.Frame(symbol_frame, bg=bg_color)
        custom_frame.pack(fill='x', padx=5, pady=2)
        tk.Radiobutton(
            custom_frame,
            text='علامة مخصصة:',
            variable=self.symbol_var,
            value='custom',
            bg=bg_color,
            fg=fg_color,
            selectcolor=card_bg,
            activebackground=bg_color,
            activeforeground=fg_color,
            command=self.schedule_save_config,
        ).pack(side='left', padx=5)

        self.custom_symbol_entry = tk.Entry(
            custom_frame,
            width=10,
            bg=card_bg,
            fg=fg_color,
            insertbackground='white',
            justify='center',
        )
        self.custom_symbol_entry.insert(0, self.custom_symbol_val)
        self.custom_symbol_entry.pack(side='left', padx=5)
        self.custom_symbol_entry.bind(
            '<KeyRelease>', lambda e: self.schedule_save_config()
        )

        # ===== نظام التكرار =====
        loop_frame = tk.LabelFrame(
            self.content_frame,
            text=' نظام التكرار ',
            bg=bg_color,
            fg=fg_color,
            font=('Segoe UI', 9, 'bold'),
        )
        loop_frame.pack(fill='x', padx=12, pady=3)
        self.loop_mode = tk.StringVar(value=self.loop_mode_val)
        tk.Radiobutton(
            loop_frame,
            text='تكرار دائم (لا نهائي)',
            variable=self.loop_mode,
            value='infinite',
            bg=bg_color,
            fg=fg_color,
            selectcolor=card_bg,
            activebackground=bg_color,
            activeforeground=fg_color,
            command=self.schedule_save_config,
        ).pack(anchor='w', padx=10, pady=1)

        finite_frame = tk.Frame(loop_frame, bg=bg_color)
        finite_frame.pack(fill='x', padx=10, pady=1)
        tk.Radiobutton(
            finite_frame,
            text='تكرار محدد بعدد مرات:',
            variable=self.loop_mode,
            value='finite',
            bg=bg_color,
            fg=fg_color,
            selectcolor=card_bg,
            activebackground=bg_color,
            activeforeground=fg_color,
            command=self.schedule_save_config,
        ).pack(side='left')

        self.loop_count_spin = ttk.Spinbox(
            finite_frame,
            from_=1,
            to=1000,
            width=6,
            command=self.schedule_save_config,
        )
        self.loop_count_spin.set(self.loop_count_val)
        self.loop_count_spin.pack(side='left', padx=10)
        self.loop_count_spin.bind(
            '<KeyRelease>', lambda e: self.schedule_save_config()
        )

        # ===== إعدادات السرعة والكتابة البشرية والمهلة =====
        settings_frame = tk.Frame(self.content_frame, bg=bg_color)
        settings_frame.pack(fill='x', padx=12, pady=4)

        tk.Label(
            settings_frame, text='السرعة:', bg=bg_color, fg=fg_color, font=('Segoe UI', 9)
        ).pack(side='left')
        self.speed_slider = ttk.Scale(
            settings_frame,
            from_=0.01,
            to=0.5,
            value=self.speed_val,
            command=lambda e: self.schedule_save_config(),
        )
        self.speed_slider.pack(side='left', fill='x', expand=True, padx=5)

        tk.Label(
            settings_frame,
            text='المهلة (ث):',
            bg=bg_color,
            fg=fg_color,
            font=('Segoe UI', 9),
        ).pack(side='left')
        self.delay_spin = ttk.Spinbox(
            settings_frame,
            from_=0,
            to=10,
            width=4,
            command=self.schedule_save_config,
        )
        self.delay_spin.set(self.delay_val)
        self.delay_spin.pack(side='left', padx=5)
        self.delay_spin.bind('<KeyRelease>', lambda e: self.schedule_save_config())

        self.enable_human_typing_var = tk.BooleanVar(
            value=self.enable_human_typing_val
        )
        tk.Checkbutton(
            self.content_frame,
            text='🧑 الكتابة البشرية (تفاوت عشوائي طبيعي بالسرعة عند الكتابة الحرفية)',
            variable=self.enable_human_typing_var,
            bg=bg_color,
            fg='#cba6f7',
            selectcolor=card_bg,
            activebackground=bg_color,
            activeforeground='#cba6f7',
            font=('Segoe UI', 8, 'bold'),
            command=self.schedule_save_config,
        ).pack(anchor='w', padx=14, pady=3)

    def _on_mousewheel(self, event):
        if isinstance(event.widget, tk.Text):
            return
        self.main_canvas.yview_scroll(int(-1 * (event.delta / 120)), 'units')

    def update_stats_safe(self, text):
        self.root.after(0, lambda t=text: self.stats_label.config(text=t))

    def update_ocr_preview_safe(self, text, color='#a6e3a1'):
        def _upd():
            lbl = self._adv_ocr_widgets.get('preview_label')
            if lbl is not None and lbl.winfo_exists():
                lbl.config(text=text, fg=color)
        self.root.after(0, _upd)

    # ==================== التحويل الذكي للأيدي إلى منشن ====================
    def format_mentions(self, mention_text):
        if not mention_text:
            return ''
        formatted = re.sub(
            r'(?<![<@!&#\d])(\d{17,20})(?![\d>])',
            r'<@\1>',
            mention_text,
        )
        return re.sub(r'\s+', ' ', formatted).strip()

    # ==================== قفل النافذة المستهدفة (Thread-Safe) ====================
    def _sync_window_lock_state(self):
        self.enable_window_lock_val = self.enable_window_lock_var.get()
        self.locked_window_title_val = self.window_lock_entry.get().strip()
        self.schedule_save_config()

    def start_capture_target_window(self):
        self.capture_win_btn.config(state='disabled')

        def _countdown(sec):
            if sec > 0:
                self.capture_win_btn.config(text=f'اضغط النافذة ({sec})...')
                self.root.after(1000, lambda: _countdown(sec - 1))
            else:
                title = get_active_window_title()
                self.capture_win_btn.config(text='📌 التقط النافذة (3ث)', state='normal')
                if title and 'اداءه تسطير' not in title:
                    self.window_lock_entry.delete(0, tk.END)
                    self.window_lock_entry.insert(0, title)
                    self.enable_window_lock_var.set(True)
                    self.enable_window_lock_val = True
                    self.locked_window_title_val = title
                    self.save_config()
                    try:
                        winsound.Beep(1300, 120)
                    except Exception:
                        pass
                else:
                    messagebox.showwarning(
                        'تنبيه',
                        'اضغط على نافذة التطبيق المستهدف (مثل Discord) قبل انتهاء الـ 3 ثواني!',
                    )

        _countdown(3)

    def is_locked_window_active(self):
        if not self.enable_window_lock_val or not self.locked_window_title_val:
            return True
        return self.locked_window_title_val.lower() in get_active_window_title().lower()

    # ==================== محرك تبديل ترتيب الكلمات ====================
    def reorder_words_in_text(
        self,
        text,
        mode=None,
        keep_first=None,
        keep_last=None,
        preserve_punct=None,
        force_enable=False,
    ):
        if not force_enable and not self.enable_word_shuffle:
            return text
        if not text or not text.strip():
            return text

        mode = mode or self.word_shuffle_mode
        if keep_first is None:
            keep_first = self.word_shuffle_keep_first
        if keep_last is None:
            keep_last = self.word_shuffle_keep_last
        if preserve_punct is None:
            preserve_punct = self.word_shuffle_preserve_punct

        out_lines = []
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped:
                out_lines.append(line)
                continue

            lead_punct = ''
            trail_punct = ''
            core = stripped
            if preserve_punct:
                m = TRAILING_PUNCT_RE.match(stripped)
                if m:
                    lead_punct, core, trail_punct = (
                        m.group(1),
                        m.group(2).strip(),
                        m.group(3),
                    )

            words = core.split()
            if len(words) < 2:
                out_lines.append(stripped)
                continue

            prefix = []
            suffix = []
            middle = words[:]
            if keep_first and len(middle) > 2:
                prefix = [middle.pop(0)]
            if keep_last and len(middle) > 2:
                suffix = [middle.pop(-1)]

            if len(middle) < 2:
                out_lines.append(stripped)
                continue

            original_middle = middle[:]
            result_middle = middle[:]
            has_variation = len(set(middle)) > 1

            for _ in range(8):
                cand = original_middle[:]
                if mode == 'swap_adjacent':
                    idx = random.randint(0, len(cand) - 2)
                    cand[idx], cand[idx + 1] = cand[idx + 1], cand[idx]
                elif mode == 'partial_shuffle':
                    swaps = max(1, min(3, len(cand) // 2))
                    for _ in range(swaps):
                        i, j = random.sample(range(len(cand)), 2)
                        cand[i], cand[j] = cand[j], cand[i]
                elif mode == 'rotate':
                    shift = random.randint(1, len(cand) - 1)
                    cand = cand[shift:] + cand[:shift]
                else:
                    random.shuffle(cand)

                result_middle = cand
                if not has_variation or result_middle != original_middle:
                    break

            rebuilt = ' '.join(prefix + result_middle + suffix)
            out_lines.append(f'{lead_punct}{rebuilt}{trail_punct}')

        return '\n'.join(out_lines)

    # ==================== محرك Hold + Macro ====================
    def _parse_macro_tokens(self, seq_str):
        if not seq_str or not seq_str.strip():
            return []
        raw_parts = re.split(r'[,،\n]+', seq_str)
        return [p.strip().lower() for p in raw_parts if p.strip()]

    def _release_all_held_keys(self):
        for k in list(self._hm_held_keys):
            try:
                keyboard.release(k)
            except Exception:
                pass
        self._hm_held_keys.clear()

    def start_hold_macro(self):
        if not self.enable_hold_macro or self.hold_macro_running:
            return
        self.hold_macro_running = True
        self._hm_stop_event.clear()
        try:
            winsound.Beep(1350, 80)
        except Exception:
            pass
        self.update_stats_safe(
            f'🎮 Hold+Macro نشط [{self.hold_macro_mode}] | المفتاح: {self.hold_key_target}'
        )
        threading.Thread(target=self._hold_macro_loop, daemon=True).start()

    def stop_hold_macro(self):
        if not self.hold_macro_running:
            self._release_all_held_keys()
            return
        self.hold_macro_running = False
        self._hm_stop_event.set()
        self._release_all_held_keys()
        try:
            winsound.Beep(520, 80)
        except Exception:
            pass
        self.update_stats_safe('⏹ تم إيقاف وضع Hold+Macro وتحرير جميع المفاتيح')

    def toggle_hold_macro(self):
        if not self.enable_hold_macro:
            return
        if self.hold_macro_running:
            self.stop_hold_macro()
        else:
            self.start_hold_macro()

    def _execute_macro_token(self, token):
        if token.startswith('wait:'):
            try:
                ms = max(5, min(10000, int(token.split(':', 1)[1].strip())))
                self._hm_stop_event.wait(ms / 1000.0)
            except ValueError:
                pass
            return
        if token == 'click':
            mouse_left_down()
            time.sleep(0.02)
            mouse_left_up()
            return
        if token == 'rclick':
            mouse_right_click()
            return
        try:
            if '+' in token:
                keyboard.send(token)
            else:
                keyboard.press_and_release(token)
        except Exception:
            pass

    def _hold_macro_loop(self):
        hold_key = (self.hold_key_target or '').strip().lower()
        mode = self.hold_macro_mode
        tokens = self._parse_macro_tokens(self.macro_sequence)
        interval_sec = max(0.015, float(self.macro_interval_ms) / 1000.0)
        step_idx = 0

        try:
            while self.hold_macro_running and not self._hm_stop_event.is_set():
                if not self.is_locked_window_active():
                    if self._hm_held_keys:
                        self._release_all_held_keys()
                    self._hm_stop_event.wait(0.15)
                    continue

                if mode in ('hold_only', 'hold_plus_macro') and hold_key:
                    if hold_key not in self._hm_held_keys:
                        try:
                            keyboard.press(hold_key)
                            self._hm_held_keys.add(hold_key)
                        except Exception:
                            pass

                if mode == 'hold_only':
                    self._hm_stop_event.wait(0.08)
                    continue

                if mode == 'rapid_tap':
                    if hold_key:
                        self._execute_macro_token(hold_key)
                    if tokens:
                        self._execute_macro_token(tokens[step_idx % len(tokens)])
                        step_idx += 1
                    self._hm_stop_event.wait(interval_sec)
                    continue

                if mode == 'hold_plus_macro':
                    if tokens:
                        self._execute_macro_token(tokens[step_idx % len(tokens)])
                        step_idx += 1
                    self._hm_stop_event.wait(interval_sec)
        finally:
            self._release_all_held_keys()
            self.hold_macro_running = False

    # ==================== مزايا Pro الإضافية ====================
    def _apply_arabic_kashida(self, text):
        if not self.enable_arabic_kashida or not text:
            return text
        max_insert = max(1, min(6, int(self.kashida_intensity)))
        chars = list(text)
        candidates = []
        for i in range(len(chars) - 1):
            if chars[i] in ARABIC_JOINING_LETTERS and ARABIC_LETTERS_RANGE.match(
                chars[i + 1]
            ):
                candidates.append(i)
        if not candidates:
            return text
        pick_count = random.randint(1, min(max_insert, len(candidates)))
        chosen = set(random.sample(candidates, pick_count))
        out = []
        for i, ch in enumerate(chars):
            out.append(ch)
            if i in chosen:
                out.append('ـ' * random.randint(1, 2))
        return ''.join(out)

    def _apply_stealth_zw(self, text):
        if not self.enable_stealth_zw or not text:
            return text
        words = text.split(' ')
        if len(words) < 2:
            return text + random.choice(ZW_CHARS)
        idx = random.randint(0, len(words) - 1)
        zw = ''.join(random.choices(ZW_CHARS, k=random.randint(1, 2)))
        words[idx] = words[idx] + zw
        return ' '.join(words)

    def _pick_effective_mention(self, fallback_mention, mention_presets_snapshot):
        if not self.enable_mention_rotation:
            return fallback_mention
        pool = []
        for v in mention_presets_snapshot.values():
            for ln in str(v).splitlines():
                if ln.strip():
                    pool.append(ln.strip())
        if not pool:
            return fallback_mention
        picked = pool[self._mention_rot_index % len(pool)]
        self._mention_rot_index += 1
        return self.format_mentions(picked)

    def _log_session_entry(self, text, source='loop'):
        if not self.enable_session_logger or not text:
            return
        try:
            ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            clean_line = text.replace('\n', ' ')
            with open(SESSION_LOG_FILE, 'a', encoding='utf-8') as f:
                f.write(f'[{ts}] ({source}) {clean_line}\n')
        except Exception:
            pass

    def toggle_boss_hide(self):
        if not self.enable_boss_key:
            return
        self.root.after(0, self._do_toggle_boss_hide)

    def _do_toggle_boss_hide(self):
        if not self._is_hidden_boss:
            self.stop_all_operations()
            if self._adv_win is not None and self._adv_win.winfo_exists():
                self._adv_win.withdraw()
            if self._suggest_win is not None and self._suggest_win.winfo_exists():
                self._suggest_win.withdraw()
            self.root.withdraw()
            self._is_hidden_boss = True
        else:
            self.root.deiconify()
            self.root.attributes('-topmost', self.topmost_var.get())
            self._is_hidden_boss = False

    def _prepare_unique_text(self, base_text):
        def _transform_once(src):
            t = self.reorder_words_in_text(src)
            t = self._apply_arabic_kashida(t)
            t = self._apply_stealth_zw(t)
            return t

        candidate = _transform_once(base_text)
        if not self.enable_anti_dup_guard:
            return candidate

        for _ in range(6):
            if candidate not in self._recent_sent_history:
                break
            candidate = _transform_once(base_text)
            if candidate in self._recent_sent_history and self.enable_stealth_zw:
                candidate = candidate + random.choice(ZW_CHARS)

        self._recent_sent_history.append(candidate)
        return candidate

    def stop_all_operations(self):
        self.stop_typing()
        if self.hold_macro_running:
            self.stop_hold_macro()

    # ==================== قاموس التصحيح التلقائي ====================
    def open_typo_dict_editor(self):
        parent_win = (
            self._adv_win
            if (self._adv_win is not None and self._adv_win.winfo_exists())
            else self.root
        )
        win = tk.Toplevel(parent_win)
        win.title('📖 قاموس التصحيح التلقائي للأخطاء')
        win.geometry('400x370')
        win.resizable(False, False)
        win.configure(bg='#181825')
        win.attributes('-topmost', True)

        tk.Label(
            win,
            text='اكتب كل تصحيح في سطر بصيغة: الخطأ=الصحيح',
            bg='#181825',
            fg='#89dceb',
            font=('Segoe UI', 9, 'bold'),
        ).pack(pady=(8, 2))
        tk.Label(
            win,
            text='مثال:\nبع=يع\nع=يع',
            bg='#181825',
            fg='#a6adc8',
            font=('Segoe UI', 8),
        ).pack(pady=(0, 6))

        editor = tk.Text(
            win,
            height=12,
            font=('Consolas', 10),
            bg='#313244',
            fg='#cdd6f4',
            insertbackground='white',
            relief='flat',
        )
        editor.pack(fill='both', expand=True, padx=12, pady=4)

        lines = [f'{k}={v}' for k, v in self.typo_dict.items()]
        editor.insert('1.0', '\n'.join(lines))

        def _save_dict():
            new_dict = {}
            raw = editor.get('1.0', tk.END).splitlines()
            for line in raw:
                line = line.strip()
                if '=' in line:
                    wrong, right = line.split('=', 1)
                    wrong = wrong.strip()
                    right = right.strip()
                    if wrong:
                        new_dict[wrong] = right
            self.typo_dict = new_dict
            self.save_config()
            win.destroy()
            messagebox.showinfo(
                'تم الحفظ', f'تم حفظ قاموس التصحيح ({len(new_dict)} قاعدة) بنجاح!'
            )

        tk.Button(
            win,
            text='💾 حفظ القاموس',
            bg='#a6e3a1',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 9, 'bold'),
            command=_save_dict,
        ).pack(fill='x', padx=12, pady=10)

    def apply_typo_fixes(self, text, enabled=None, typo_dict=None):
        is_enabled = self.enable_typo_fix_val if enabled is None else enabled
        rules = self.typo_dict if typo_dict is None else typo_dict
        if not is_enabled or not rules or not text:
            return text
        result = text
        for wrong, right in sorted(
            rules.items(), key=lambda kv: len(kv[0]), reverse=True
        ):
            if not wrong:
                continue
            if ' ' in wrong:
                result = result.replace(wrong, right)
            else:
                pattern = r'(?<!\w)' + re.escape(wrong) + r'(?!\w)'
                result = re.sub(pattern, right, result)
        return result

    # ==================== نظام قراءة الشاشة (OCR + AI) ====================
    def _build_engines_summary(self, api_key=None):
        ready = []
        key_val = self.gemini_api_key_val if api_key is None else api_key
        if key_val:
            ready.append('✨ Gemini AI')
        if self._find_ollama_exe():
            ready.append('🤖 Ollama محلي')
        ready.extend(['ويندوز المدمج (RTL)', 'النسخ بالماوس'])
        if HAS_WINOCR_LIB:
            ready.append('winocr')
        if HAS_TESSERACT_LIB and self.tesseract_path:
            ready.append('Tesseract')
        if HAS_EASYOCR_LIB:
            ready.append('EasyOCR')
        return '✅ الجاهز الآن: ' + ' | '.join(ready)

    def _format_region_and_chat_text(self):
        if self.screen_region_val:
            r = self.screen_region_val
            reg_str = f"المنطقة: ({r['left']},{r['top']}) {r['width']}x{r['height']}"
        else:
            reg_str = 'المنطقة: غير محددة'

        if self.chat_point_val:
            c = self.chat_point_val
            chat_str = f"الشات: ({c['x']},{c['y']})"
        else:
            chat_str = 'الشات: مكان الماوس الحالي'
        return f'{reg_str}  |  {chat_str}'

    def _refresh_ocr_status_in_adv(self):
        lbl = self._adv_ocr_widgets.get('region_status_label')
        if lbl is not None and lbl.winfo_exists():
            lbl.config(text=self._format_region_and_chat_text())

    def open_screen_selector(self):
        if self._adv_win is not None and self._adv_win.winfo_exists():
            self._adv_win.withdraw()
        self.root.withdraw()
        self.root.after(
            180, lambda: ScreenRegionSelector(self.root, self._on_region_selected)
        )

    def _on_region_selected(self, region):
        self.root.deiconify()
        if self._adv_win is not None and self._adv_win.winfo_exists():
            self._adv_win.deiconify()
            self._adv_win.lift()
        if region:
            self.screen_region_val = region
            self.use_screen_ocr_val = True
            ocr_var = self._adv_ocr_widgets.get('use_screen_ocr_var')
            if ocr_var is not None:
                ocr_var.set(True)
            self._refresh_ocr_status_in_adv()
            self.save_config()

    def open_chat_point_selector(self):
        if self._adv_win is not None and self._adv_win.winfo_exists():
            self._adv_win.withdraw()
        self.root.withdraw()
        self.root.after(
            180,
            lambda: ScreenPointSelector(self.root, self._on_chat_point_selected),
        )

    def _on_chat_point_selected(self, point):
        self.root.deiconify()
        if self._adv_win is not None and self._adv_win.winfo_exists():
            self._adv_win.deiconify()
            self._adv_win.lift()
        if point:
            self.chat_point_val = point
            self._refresh_ocr_status_in_adv()
            self.save_config()

    def capture_region_image(self):
        if not self.screen_region_val:
            return None, 'لم يتم تحديد منطقة على الشاشة بعد'
        if not HAS_PIL:
            return None, 'ثبّت pillow: pip install pillow mss'
        from PIL import Image, ImageGrab

        r = self.screen_region_val
        try:
            if HAS_MSS:
                import mss

                with mss.mss() as sct:
                    shot = sct.grab(r)
                    img = Image.frombytes('RGB', shot.size, shot.bgra, 'raw', 'BGRX')
                    return img, ''
            else:
                bbox = (
                    r['left'],
                    r['top'],
                    r['left'] + r['width'],
                    r['top'] + r['height'],
                )
                img = ImageGrab.grab(bbox=bbox, all_screens=True)
                return img.convert('RGB'), ''
        except Exception as e:
            return None, f'فشل التقاط الشاشة: {e}'

    def _images_changed(self, img1, img2, threshold=2.0):
        if img1 is None or img2 is None:
            return True
        try:
            from PIL import ImageChops, ImageStat

            t1 = img1.resize((64, 32)).convert('L')
            t2 = img2.resize((64, 32)).convert('L')
            diff = ImageChops.difference(t1, t2)
            mean_diff = ImageStat.Stat(diff).mean[0]
            return mean_diff >= threshold
        except Exception:
            return True

    def _pil_to_png_base64(self, img, upscale_small=True):
        from PIL import Image

        work_img = img
        if upscale_small and img.size[1] < 80:
            resample = getattr(Image, 'Resampling', Image).LANCZOS
            work_img = img.resize((img.size[0] * 2, img.size[1] * 2), resample)
        buf = io.BytesIO()
        work_img.save(buf, format='PNG')
        return base64.b64encode(buf.getvalue()).decode('ascii')

    def preprocess_image_for_ocr(self, img):
        from PIL import Image, ImageEnhance, ImageOps

        resample = getattr(Image, 'Resampling', Image).LANCZOS
        w, h = img.size
        scale = 3 if h < 70 else 2
        upscaled = img.resize((w * scale, h * scale), resample)

        gray = upscaled.convert('L')
        hist = gray.histogram()
        total_px = max(sum(hist), 1)
        avg_brightness = sum(i * hist[i] for i in range(256)) / total_px
        if avg_brightness < 128:
            gray = ImageOps.invert(gray)

        gray = ImageEnhance.Contrast(gray).enhance(2.2)
        gray = ImageOps.expand(gray, border=14, fill=255)
        return gray.convert('RGB'), ImageOps.expand(
            upscaled, border=14, fill=(255, 255, 255)
        )

    def _maybe_reverse_arabic_words(self, text):
        if not self.reverse_arabic_ocr_val or not text:
            return text
        fixed_lines = []
        for line in text.splitlines():
            if re.search(r'[\u0600-\u06FF]', line):
                fixed_lines.append(' '.join(line.split()[::-1]))
            else:
                fixed_lines.append(line)
        return '\n'.join(fixed_lines)

    def _read_via_gemini(self, raw_img):
        api_key = self.gemini_api_key_val.strip()
        if not api_key:
            return '', 'أدخل Gemini API Key أولاً'

        b64_img = self._pil_to_png_base64(raw_img, upscale_small=True)
        payload = json.dumps({
            'contents': [{
                'parts': [
                    {'text': AI_OCR_PROMPT},
                    {'inline_data': {'mime_type': 'image/png', 'data': b64_img}},
                ]
            }],
            'generationConfig': {'temperature': 0.0},
        }).encode('utf-8')

        last_err = ''
        for model in ('gemini-2.5-flash', 'gemini-2.0-flash'):
            url = (
                f'https://generativelanguage.googleapis.com/v1beta/models/'
                f'{model}:generateContent?key={api_key}'
            )
            req = urllib.request.Request(
                url,
                data=payload,
                headers={'Content-Type': 'application/json'},
                method='POST',
            )
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = json.loads(resp.read().decode('utf-8'))
                candidates = data.get('candidates', [])
                if candidates:
                    parts = candidates[0].get('content', {}).get('parts', [])
                    text = ''.join(p.get('text', '') for p in parts).strip()
                    if text:
                        return text, ''
                last_err = 'لم يرجع Gemini نصاً من الصورة'
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    last_err = f'الموديل {model} غير متاح'
                    continue
                if e.code in (400, 403):
                    return '', 'مفتاح Gemini API Key غير صحيح أو منتهي'
                if e.code == 429:
                    return '', 'وصلت للحد المسموح لطلبات Gemini (انتظر ثواني)'
                return '', f'خطأ Gemini HTTP {e.code}'
            except Exception as e:
                return '', f'تعذر الاتصال بـ Gemini: {e}'
        return '', last_err

    def _read_via_ollama(self, raw_img):
        model = self.ollama_model_val.strip() or 'qwen2.5vl:3b'
        if not self._is_ollama_running():
            if self.auto_start_ai_val:
                if not self.ensure_local_ai_ready():
                    return '', 'Ollama غير مثبت على جهازك (ثبّته من ollama.com)'
            else:
                return '', 'Ollama غير شغال'

        b64_img = self._pil_to_png_base64(raw_img, upscale_small=True)
        payload = json.dumps({
            'model': model,
            'prompt': AI_OCR_PROMPT,
            'images': [b64_img],
            'stream': False,
            'options': {'temperature': 0.0},
        }).encode('utf-8')

        req = urllib.request.Request(
            'http://127.0.0.1:11434/api/generate',
            data=payload,
            headers={'Content-Type': 'application/json'},
            method='POST',
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            text = (data.get('response') or '').strip()
            if text:
                return text, ''
            return '', 'لم يلتقط Ollama نصاً'
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return '', f'الموديل {model} غير محمّل — شغّل: ollama pull {model}'
            return '', f'خطأ Ollama HTTP {e.code}'
        except Exception as e:
            return '', f'خطأ Ollama: {e}'

    def _read_via_win_native(self, processed_img, raw_upscaled):
        text, err = self.win_ocr_worker.recognize(processed_img)
        if text:
            return self._maybe_reverse_arabic_words(text), ''
        text2, err2 = self.win_ocr_worker.recognize(raw_upscaled)
        if text2:
            return self._maybe_reverse_arabic_words(text2), ''
        return '', (err or err2 or 'لم يلتقط نص')

    def _read_via_winocr_lib(self, processed_img, raw_upscaled):
        if not HAS_WINOCR_LIB:
            return '', 'مكتبة winocr غير مثبتة'
        import winocr

        def _extract_ordered_text(res):
            if isinstance(res, dict) and 'lines' in res:
                out = []
                for ln in res['lines']:
                    words = ln.get('words', [])
                    if not words:
                        continue
                    raw_line = ' '.join(w.get('text', '') for w in words)
                    if re.search(r'[\u0600-\u06FF]', raw_line) and all(
                        'bounding_rect' in w for w in words
                    ):
                        words_sorted = sorted(
                            words,
                            key=lambda w: w['bounding_rect'].get('x', 0),
                            reverse=True,
                        )
                        out.append(' '.join(w.get('text', '') for w in words_sorted))
                    else:
                        out.append(raw_line)
                return '\n'.join(out).strip()
            return (
                res.get('text', '')
                if isinstance(res, dict)
                else getattr(res, 'text', '')
            ).strip()

        async def _run_winocr(pil_im):
            for lang in ('ar', 'ar-SA', 'en'):
                try:
                    res = await winocr.recognize_pil(pil_im, lang=lang)
                    txt = _extract_ordered_text(res)
                    if txt:
                        return txt
                except Exception:
                    continue
            return ''

        loop = asyncio.new_event_loop()
        try:
            t = loop.run_until_complete(_run_winocr(processed_img))
            if t:
                return self._maybe_reverse_arabic_words(t), ''
            t2 = loop.run_until_complete(_run_winocr(raw_upscaled))
            return self._maybe_reverse_arabic_words(t2), ('' if t2 else 'لم يلتقط نص')
        except Exception as e:
            return '', str(e)
        finally:
            loop.close()

    def _read_via_tesseract(self, processed_img, raw_upscaled):
        if not HAS_TESSERACT_LIB:
            return '', 'مكتبة pytesseract غير مثبتة'
        if not self.tesseract_path:
            self.tesseract_path = self._find_tesseract_exe()
        if not self.tesseract_path:
            return '', 'برنامج Tesseract-OCR غير مثبت'

        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = self.tesseract_path
        try:
            langs = pytesseract.get_languages(config='')
        except Exception:
            langs = ['eng']

        if 'ara' in langs and 'eng' in langs:
            lang_str = 'ara+eng'
        elif 'ara' in langs:
            lang_str = 'ara'
        else:
            lang_str = 'eng'

        try:
            t = pytesseract.image_to_string(
                processed_img, lang=lang_str, config='--psm 6'
            ).strip()
            if t:
                return self._maybe_reverse_arabic_words(t), ''
            t2 = pytesseract.image_to_string(
                raw_upscaled, lang=lang_str, config='--psm 6'
            ).strip()
            return self._maybe_reverse_arabic_words(t2), ('' if t2 else 'لم يلتقط نص')
        except Exception as e:
            return '', str(e)

    def _read_via_easyocr(self, processed_img, raw_upscaled):
        if not HAS_EASYOCR_LIB:
            return '', 'مكتبة easyocr غير مثبتة'
        try:
            import easyocr
            import numpy as np

            if self.easyocr_reader is None:
                self.update_ocr_preview_safe(
                    '⏳ جاري تحميل نموذج EasyOCR...', '#f9e2af'
                )
                self.easyocr_reader = easyocr.Reader(['ar', 'en'])
            res = self.easyocr_reader.readtext(
                np.array(processed_img), detail=0, paragraph=True
            )
            t = ' '.join(res).strip()
            if t:
                return self._maybe_reverse_arabic_words(t), ''
            res2 = self.easyocr_reader.readtext(
                np.array(raw_upscaled), detail=0, paragraph=True
            )
            t2 = ' '.join(res2).strip()
            return self._maybe_reverse_arabic_words(t2), ('' if t2 else 'لم يلتقط نص')
        except Exception as e:
            return '', str(e)

    def _read_via_auto_copy(self, restore_focus=True):
        if not self.screen_region_val:
            return '', 'لم يتم تحديد منطقة'
        r = self.screen_region_val
        orig_x, orig_y = get_mouse_pos()
        try:
            pyperclip.copy('')
            if r['height'] > 50:
                sx, sy = r['left'] + 6, r['top'] + 8
                ex, ey = r['left'] + r['width'] - 6, r['top'] + r['height'] - 8
            else:
                mid_y = r['top'] + r['height'] // 2
                sx, sy = r['left'] + 4, mid_y
                ex, ey = r['left'] + r['width'] - 4, mid_y

            set_mouse_pos(sx, sy)
            time.sleep(0.03)
            mouse_left_down()
            steps = 8
            for i in range(1, steps + 1):
                nx = sx + (ex - sx) * i / steps
                ny = sy + (ey - sy) * i / steps
                set_mouse_pos(nx, ny)
                time.sleep(0.012)
            mouse_left_up()
            time.sleep(0.05)
            keyboard.send('ctrl+c')
            time.sleep(0.09)
            copied = (pyperclip.paste() or '').strip()

            if restore_focus:
                if self.chat_point_val:
                    mouse_click_at(self.chat_point_val['x'], self.chat_point_val['y'])
                else:
                    mouse_click_at(orig_x, orig_y)
                time.sleep(0.05)

            if copied:
                return copied, ''
            return '', 'لم يتم نسخ نص (تأكد أن النص قابل للتحديد بالماوس)'
        except Exception as e:
            return '', str(e)

    def read_text_from_screen_region(
        self, restore_focus=True, pre_captured_img=None
    ):
        engine_choice = self.ocr_engine_val

        if engine_choice == 'النسخ التلقائي بالماوس (دقة 100%)':
            text, err = self._read_via_auto_copy(restore_focus=restore_focus)
            return text, 'النسخ بالماوس', err

        if pre_captured_img is not None:
            img, cap_err = pre_captured_img, ''
        else:
            img, cap_err = self.capture_region_image()

        if img is None:
            return '', '', cap_err

        if engine_choice == '✨ Gemini AI (API Key - أدق شي للعربي)':
            text, err = self._read_via_gemini(img)
            return text, 'Gemini AI', err

        if engine_choice == '🤖 ذكاء محلي Ollama (يشتغل تلقائي على جهازك)':
            text, err = self._read_via_ollama(img)
            return text, 'Ollama محلي', err

        processed_img, raw_upscaled = self.preprocess_image_for_ocr(img)

        ocr_map = {
            'ويندوز المدمج (مصلّح للعربي بدون تثبيت)': (
                'ويندوز المدمج',
                lambda: self._read_via_win_native(processed_img, raw_upscaled),
            ),
            'Tesseract OCR (الأساسي)': (
                'Tesseract',
                lambda: self._read_via_tesseract(processed_img, raw_upscaled),
            ),
            'winocr (مكتبة بايثون)': (
                'winocr',
                lambda: self._read_via_winocr_lib(processed_img, raw_upscaled),
            ),
            'EasyOCR (ذكاء اصطناعي)': (
                'EasyOCR',
                lambda: self._read_via_easyocr(processed_img, raw_upscaled),
            ),
        }

        if engine_choice in ocr_map:
            name, fn = ocr_map[engine_choice]
            text, err = fn()
            return text, name, err

        errors = []
        if self.gemini_api_key_val.strip():
            t, err = self._read_via_gemini(img)
            if t:
                return t, 'Gemini AI', ''
            if err:
                errors.append(f'Gemini: {err}')

        if self._find_ollama_exe() or self._is_ollama_running():
            t, err = self._read_via_ollama(img)
            if t:
                return t, 'Ollama محلي', ''
            if err:
                errors.append(f'Ollama: {err}')

        for key in (
            'ويندوز المدمج (مصلّح للعربي بدون تثبيت)',
            'Tesseract OCR (الأساسي)',
            'winocr (مكتبة بايثون)',
            'EasyOCR (ذكاء اصطناعي)',
        ):
            name, fn = ocr_map[key]
            t, err = fn()
            if t:
                return t, name, ''
            if err:
                errors.append(f'{name}: {err}')

        return '', '', ' | '.join(errors[:2]) if errors else 'لم يتم العثور على نص'

    def test_screen_read(self):
        if not self.screen_region_val:
            messagebox.showwarning('تنبيه', 'اضغط "🎯 تحديد منطقة النص" أولاً!')
            return

        clean_enabled = self.clean_symbols_var.get()
        clean_target = self.clean_target_symbol_entry.get().strip()
        self.update_ocr_preview_safe('⏳ جاري القراءة من المنطقة المحددة...', '#f9e2af')

        def _worker():
            text, used_engine, err = self.read_text_from_screen_region(
                restore_focus=False
            )
            if text:
                cleaned = self.clean_input_text(
                    text, clean_enabled, clean_target, from_screen=True
                )
                cleaned = self.apply_typo_fixes(cleaned)
                preview = (
                    f'✅ نجح [{used_engine}]\n'
                    f'الأصلي: {text}\n'
                    f'بعد التنظيف والتصحيح: {cleaned}'
                )
                self.update_ocr_preview_safe(preview, '#a6e3a1')
            else:
                self.update_ocr_preview_safe(f'❌ فشل القراءة: {err}', '#f38ba8')

        threading.Thread(target=_worker, daemon=True).start()

    # ==================== الاستيراد الجماعي للمحفوظات من TXT ====================
    def import_presets_from_txt(self):
        path = filedialog.askopenfilename(
            title='اختر ملف نصي لاستيراد المحفوظات (كل سطر = حفظ)',
            filetypes=[('Text Files', '*.txt'), ('All Files', '*.*')],
        )
        if not path:
            return

        content = None
        for enc in ('utf-8-sig', 'utf-8', 'cp1256', 'windows-1256'):
            try:
                with open(path, 'r', encoding=enc) as f:
                    content = f.read()
                break
            except Exception:
                continue

        if content is None:
            messagebox.showerror('خطأ', 'تعذر قراءة الملف النصي!')
            return

        lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
        if not lines:
            messagebox.showwarning('تنبيه', 'الملف النصي فارغ!')
            return

        if (
            len(self.saved_presets) == 1
            and 'التسطير الأول' in self.saved_presets
            and not self.saved_presets['التسطير الأول'].strip()
        ):
            del self.saved_presets['التسطير الأول']

        added = 0
        idx = len(self.saved_presets) + 1
        for line in lines:
            while f'حفظ {idx}' in self.saved_presets:
                idx += 1
            self.saved_presets[f'حفظ {idx}'] = line
            idx += 1
            added += 1

        self.preset_search_entry.delete(0, tk.END)
        self.update_preset_dropdown()
        self.load_selected_preset()
        self.save_config()
        messagebox.showinfo(
            'تم الاستيراد',
            f'تم استيراد {added} حفظ بنجاح! الإجمالي الآن: {len(self.saved_presets)} حفظ.',
        )

    # ==================== التبديل والتنظيف ====================
    def on_cycle_presets_toggle(self):
        if self.cycle_presets_var.get() and self.random_presets_var.get():
            self.random_presets_var.set(False)
        self.schedule_save_config()

    def on_random_presets_toggle(self):
        if self.random_presets_var.get() and self.cycle_presets_var.get():
            self.cycle_presets_var.set(False)
        self.schedule_save_config()

    def _build_shuffled_preset_queue(self, preset_keys, last_picked=None):
        queue = preset_keys[:]
        random.shuffle(queue)
        if last_picked and len(queue) > 1 and queue[0] == last_picked:
            swap_idx = random.randint(1, len(queue) - 1)
            queue[0], queue[swap_idx] = queue[swap_idx], queue[0]
        return queue

    def clean_input_text(self, text, clean_enabled, target_symbols, from_screen=False):
        if from_screen:
            text = re.sub(r'[\r\n]+', ' ', text)
        if not clean_enabled or not target_symbols:
            return text.strip()
        chars_to_remove = [c for c in target_symbols if not c.isspace()]
        if not chars_to_remove:
            chars_to_remove = list(target_symbols)
        pattern = '[' + re.escape(''.join(chars_to_remove)) + ']'
        cleaned = re.sub(pattern, ' ', text)
        return re.sub(r'[ \t]+', ' ', cleaned).strip()

    # ==================== نافذة الإعدادات المتقدمة (5 تبويبات منظمة) ====================
    def open_advanced_settings(self):
        if self._adv_win is not None and self._adv_win.winfo_exists():
            self._adv_win.lift()
            return

        bg = '#181825'
        card = '#313244'
        fg = '#cdd6f4'

        adv_win = tk.Toplevel(self.root)
        self._adv_win = adv_win
        adv_win.title('⚙️ الإعدادات المتقدمة')
        adv_win.geometry('535x675')
        adv_win.minsize(490, 580)
        adv_win.configure(bg=bg)
        adv_win.attributes('-topmost', True)

        tk.Label(
            adv_win,
            text='⚙️ الإعدادات المتقدمة — جميع المزايا مقفلة افتراضياً حتى تفعّلها',
            font=('Segoe UI', 10, 'bold'),
            bg=bg,
            fg='#cba6f7',
        ).pack(pady=(8, 4))

        style = ttk.Style()
        try:
            style.theme_use('clam')
        except Exception:
            pass
        style.configure('Adv.TNotebook', background=bg, borderwidth=0)
        style.configure(
            'Adv.TNotebook.Tab',
            background='#242438',
            foreground=fg,
            padding=[8, 5],
            font=('Segoe UI', 8, 'bold'),
        )
        style.map(
            'Adv.TNotebook.Tab',
            background=[('selected', '#cba6f7')],
            foreground=[('selected', '#11111b')],
        )

        notebook = ttk.Notebook(adv_win, style='Adv.TNotebook')
        notebook.pack(fill='both', expand=True, padx=10, pady=4)

        tab_base = tk.Frame(notebook, bg=bg)
        tab_ocr = tk.Frame(notebook, bg=bg)
        tab_macro = tk.Frame(notebook, bg=bg)
        tab_shuffle = tk.Frame(notebook, bg=bg)
        tab_pro = tk.Frame(notebook, bg=bg)

        notebook.add(tab_base, text='⚡ الأساسيات')
        notebook.add(tab_ocr, text='🤖 قراءة الشاشة')
        notebook.add(tab_macro, text='🎮 Hold + Macro')
        notebook.add(tab_shuffle, text='🔀 تبديل الكلمات')
        notebook.add(tab_pro, text='🚀 مزايا Pro')

        # ---------------- التبويب 1: الأساسيات ----------------
        f1 = tk.LabelFrame(
            tab_base, text=' ⚡ سرعة اللصق السريع ', bg=bg, fg=fg, font=('Segoe UI', 8, 'bold')
        )
        f1.pack(fill='x', padx=8, pady=4)
        tk.Label(
            f1, text='المهلة بين التكرارات (مللي ثانية):', bg=bg, fg=fg, font=('Segoe UI', 8)
        ).pack(side='left', padx=6, pady=4)
        paste_spin = ttk.Spinbox(f1, from_=5, to=2000, width=7)
        paste_spin.set(self.paste_delay_ms)
        paste_spin.pack(side='right', padx=6, pady=4)

        f2 = tk.LabelFrame(
            tab_base,
            text=' 🛡️ التأخير العشوائي (Anti-Spam / Rate Limit) ',
            bg=bg,
            fg=fg,
            font=('Segoe UI', 8, 'bold'),
        )
        f2.pack(fill='x', padx=8, pady=4)
        anti_spam_var = tk.BooleanVar(value=self.enable_anti_spam)
        tk.Checkbutton(
            f2,
            text='تفعيل التأخير العشوائي بين الرسائل',
            variable=anti_spam_var,
            bg=bg,
            fg=fg,
            selectcolor=card,
            activebackground=bg,
            activeforeground=fg,
            font=('Segoe UI', 8),
        ).pack(anchor='w', padx=6)

        f2_sub = tk.Frame(f2, bg=bg)
        f2_sub.pack(fill='x', padx=6, pady=3)
        tk.Label(f2_sub, text='من (ثانية):', bg=bg, fg=fg, font=('Segoe UI', 8)).pack(side='left')
        anti_min_spin = ttk.Spinbox(f2_sub, from_=0.1, to=10.0, increment=0.1, width=5)
        anti_min_spin.set(self.anti_spam_min)
        anti_min_spin.pack(side='left', padx=4)
        tk.Label(f2_sub, text='إلى (ثانية):', bg=bg, fg=fg, font=('Segoe UI', 8)).pack(side='left', padx=6)
        anti_max_spin = ttk.Spinbox(f2_sub, from_=0.2, to=20.0, increment=0.1, width=5)
        anti_max_spin.set(self.anti_spam_max)
        anti_max_spin.pack(side='left', padx=4)

        f3 = tk.LabelFrame(
            tab_base, text=' ⏱️ العداد التنازلي قبل البدء ', bg=bg, fg=fg, font=('Segoe UI', 8, 'bold')
        )
        f3.pack(fill='x', padx=8, pady=4)
        count_var = tk.BooleanVar(value=self.enable_countdown)
        tk.Checkbutton(
            f3,
            text='تفعيل العداد التنازلي (3 ثواني مهلة بعد زر البدء)',
            variable=count_var,
            bg=bg,
            fg=fg,
            selectcolor=card,
            activebackground=bg,
            activeforeground=fg,
            font=('Segoe UI', 8),
        ).pack(anchor='w', padx=6, pady=2)

        f4 = tk.LabelFrame(
            tab_base, text=' 💬 تنسيقات ديسكورد التلقائية ', bg=bg, fg=fg, font=('Segoe UI', 8, 'bold')
        )
        f4.pack(fill='x', padx=8, pady=4)
        disc_var = tk.StringVar(value=self.discord_format)
        for lbl, val in [
            ('عادي', 'none'),
            ('**Bold**', 'bold'),
            ('||Spoiler||', 'spoiler'),
            ('```Code```', 'code'),
        ]:
            tk.Radiobutton(
                f4,
                text=lbl,
                variable=disc_var,
                value=val,
                bg=bg,
                fg=fg,
                selectcolor=card,
                activebackground=bg,
                activeforeground=fg,
            ).pack(side='left', padx=8, pady=2)

        f5 = tk.LabelFrame(
            tab_base, text=' 🔢 المتغيرات التلقائية والمؤقت ', bg=bg, fg=fg, font=('Segoe UI', 8, 'bold')
        )
        f5.pack(fill='x', padx=8, pady=4)
        dyn_var = tk.BooleanVar(value=self.enable_dynamic_vars)
        tk.Checkbutton(
            f5,
            text='تفعيل العدادات النصية {num} و الوقت {time} في التسطير',
            variable=dyn_var,
            bg=bg,
            fg=fg,
            selectcolor=card,
            activebackground=bg,
            activeforeground=fg,
            font=('Segoe UI', 8),
        ).pack(anchor='w', padx=6)

        f5_sub = tk.Frame(f5, bg=bg)
        f5_sub.pack(fill='x', padx=6, pady=3)
        auto_timer_chk = tk.BooleanVar(value=self.enable_auto_timer)
        tk.Checkbutton(
            f5_sub,
            text='إيقاف تلقائي بعد (دقائق):',
            variable=auto_timer_chk,
            bg=bg,
            fg=fg,
            selectcolor=card,
            activebackground=bg,
            activeforeground=fg,
            font=('Segoe UI', 8),
        ).pack(side='left')
        auto_timer_spin = ttk.Spinbox(f5_sub, from_=1, to=300, width=5)
        auto_timer_spin.set(self.auto_timer_minutes)
        auto_timer_spin.pack(side='left', padx=6)

        f6 = tk.LabelFrame(
            tab_base, text=' 👁️ الشفافية وتصدير/استيراد الإعدادات ', bg=bg, fg=fg, font=('Segoe UI', 8, 'bold')
        )
        f6.pack(fill='x', padx=8, pady=4)
        op_row = tk.Frame(f6, bg=bg)
        op_row.pack(fill='x', padx=6, pady=3)
        tk.Label(op_row, text='شفافية النافذة:', bg=bg, fg=fg, font=('Segoe UI', 8)).pack(side='left')
        opacity_scale = ttk.Scale(op_row, from_=0.3, to=1.0, value=self.opacity_val)
        opacity_scale.pack(side='left', fill='x', expand=True, padx=6)
        opacity_scale.config(
            command=lambda v: self.root.attributes('-alpha', float(opacity_scale.get()))
        )

        f6_btn = tk.Frame(f6, bg=bg)
        f6_btn.pack(fill='x', padx=6, pady=4)
        tk.Button(
            f6_btn,
            text='📤 تصدير JSON',
            bg='#89b4fa',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=self.export_config_dialog,
        ).pack(side='left', expand=True, fill='x', padx=3)
        tk.Button(
            f6_btn,
            text='📥 استيراد JSON',
            bg='#a6e3a1',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=self.import_config_dialog,
        ).pack(side='right', expand=True, fill='x', padx=3)

        # ---------------- التبويب 2: قراءة الشاشة (OCR + AI + قاموس التصحيح) ----------------
        ocr_canvas = tk.Canvas(tab_ocr, bg=bg, highlightthickness=0)
        ocr_scroll = ttk.Scrollbar(tab_ocr, orient='vertical', command=ocr_canvas.yview)
        ocr_inner = tk.Frame(ocr_canvas, bg=bg)
        ocr_inner.bind(
            '<Configure>',
            lambda e: ocr_canvas.configure(scrollregion=ocr_canvas.bbox('all')),
        )
        ocr_win_id = ocr_canvas.create_window((0, 0), window=ocr_inner, anchor='nw')
        ocr_canvas.bind(
            '<Configure>', lambda e: ocr_canvas.itemconfig(ocr_win_id, width=e.width)
        )
        ocr_canvas.configure(yscrollcommand=ocr_scroll.set)
        ocr_canvas.pack(side='left', fill='both', expand=True)
        ocr_scroll.pack(side='right', fill='y')

        ocr_enable_var = tk.BooleanVar(value=self.use_screen_ocr_val)
        watch_change_var = tk.BooleanVar(value=self.watch_change_only_val)
        if self.ocr_engine_val not in ENGINE_OPTIONS:
            self.ocr_engine_val = ENGINE_OPTIONS[0]
        ocr_engine_var = tk.StringVar(value=self.ocr_engine_val)
        auto_start_ai_var = tk.BooleanVar(value=self.auto_start_ai_val)
        typo_fix_var = tk.BooleanVar(value=self.enable_typo_fix_val)
        rev_arabic_var = tk.BooleanVar(value=self.reverse_arabic_ocr_val)

        ocr_main_box = tk.LabelFrame(
            ocr_inner,
            text=' 🤖 تفعيل القراءة من الشاشة (مقفل افتراضياً) ',
            bg=bg,
            fg='#f5c2e7',
            font=('Segoe UI', 9, 'bold'),
        )
        ocr_main_box.pack(fill='x', padx=8, pady=5)

        def _on_ocr_enable_click():
            self.use_screen_ocr_val = ocr_enable_var.get()
            if self.use_screen_ocr_val and auto_start_ai_var.get():
                threading.Thread(
                    target=self.ensure_local_ai_ready, daemon=True
                ).start()

        tk.Checkbutton(
            ocr_main_box,
            text='تفعيل القراءة من المكان المحدد على الشاشة',
            variable=ocr_enable_var,
            bg=bg,
            fg='#f5c2e7',
            selectcolor=card,
            activebackground=bg,
            activeforeground='#f5c2e7',
            font=('Segoe UI', 9, 'bold'),
            command=_on_ocr_enable_click,
        ).pack(anchor='w', padx=6, pady=3)

        tk.Checkbutton(
            ocr_main_box,
            text='👁️ المراقبة الذكية (اكتب تلقائياً فقط لما يتغير النص في الشاشة)',
            variable=watch_change_var,
            bg=bg,
            fg='#a6e3a1',
            selectcolor=card,
            activebackground=bg,
            activeforeground='#a6e3a1',
            font=('Segoe UI', 8, 'bold'),
        ).pack(anchor='w', padx=6, pady=2)

        ocr_eng_box = tk.LabelFrame(
            ocr_inner,
            text=' ⚙️ محرك القراءة والذكاء الاصطناعي ',
            bg=bg,
            fg=fg,
            font=('Segoe UI', 8, 'bold'),
        )
        ocr_eng_box.pack(fill='x', padx=8, pady=4)

        eng_row = tk.Frame(ocr_eng_box, bg=bg)
        eng_row.pack(fill='x', padx=6, pady=4)
        tk.Label(
            eng_row, text='محرك القراءة:', bg=bg, fg=fg, font=('Segoe UI', 8, 'bold')
        ).pack(side='left', padx=2)
        ocr_engine_combo = ttk.Combobox(
            eng_row,
            textvariable=ocr_engine_var,
            values=ENGINE_OPTIONS,
            state='readonly',
            width=34,
        )
        ocr_engine_combo.pack(side='left', fill='x', expand=True, padx=4)

        gem_row = tk.Frame(ocr_eng_box, bg=bg)
        gem_row.pack(fill='x', padx=6, pady=3)
        tk.Label(
            gem_row, text='✨ Gemini API Key:', bg=bg, fg='#a6e3a1', font=('Segoe UI', 8, 'bold')
        ).pack(side='left', padx=2)
        gemini_key_entry = tk.Entry(
            gem_row, bg=card, fg=fg, insertbackground='white', show='*'
        )
        gemini_key_entry.insert(0, self.gemini_api_key_val)
        gemini_key_entry.pack(side='left', fill='x', expand=True, padx=4)

        def _paste_gem_key():
            try:
                key = self.root.clipboard_get().strip()
                if key:
                    gemini_key_entry.delete(0, tk.END)
                    gemini_key_entry.insert(0, key)
                    self.gemini_api_key_val = key
                    self.update_ocr_preview_safe(
                        self._build_engines_summary(key), '#a6e3a1'
                    )
            except Exception:
                messagebox.showwarning('تنبيه', 'الحافظة فاضية!')

        tk.Button(
            gem_row,
            text='📋 لصق المفتاح',
            bg='#f9e2af',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=_paste_gem_key,
        ).pack(side='right', padx=2)

        ollama_row = tk.Frame(ocr_eng_box, bg=bg)
        ollama_row.pack(fill='x', padx=6, pady=3)
        tk.Label(
            ollama_row,
            text='🤖 موديل Ollama المحلي:',
            bg=bg,
            fg='#89dceb',
            font=('Segoe UI', 8, 'bold'),
        ).pack(side='left', padx=2)
        ollama_model_entry = tk.Entry(
            ollama_row, width=16, bg=card, fg=fg, insertbackground='white'
        )
        ollama_model_entry.insert(0, self.ollama_model_val)
        ollama_model_entry.pack(side='left', padx=4)

        tk.Checkbutton(
            ollama_row,
            text='تشغيل تلقائي مع الصح',
            variable=auto_start_ai_var,
            bg=bg,
            fg='#89dceb',
            selectcolor=card,
            activebackground=bg,
            activeforeground='#89dceb',
            font=('Segoe UI', 8),
        ).pack(side='right')

        ocr_fix_box = tk.LabelFrame(
            ocr_inner,
            text=' 📖 التصحيح التلقائي وترتيب العربي ',
            bg=bg,
            fg='#89dceb',
            font=('Segoe UI', 8, 'bold'),
        )
        ocr_fix_box.pack(fill='x', padx=8, pady=4)

        fix_top_row = tk.Frame(ocr_fix_box, bg=bg)
        fix_top_row.pack(fill='x', padx=6, pady=3)
        tk.Checkbutton(
            fix_top_row,
            text='📖 تفعيل قاموس التصحيح التلقائي',
            variable=typo_fix_var,
            bg=bg,
            fg='#89dceb',
            selectcolor=card,
            activebackground=bg,
            activeforeground='#89dceb',
            font=('Segoe UI', 8, 'bold'),
        ).pack(side='left')
        tk.Button(
            fix_top_row,
            text='✏️ تعديل القاموس',
            bg='#89dceb',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=self.open_typo_dict_editor,
        ).pack(side='right', padx=2)

        tk.Checkbutton(
            ocr_fix_box,
            text='🔁 عكس ترتيب كلمات العربي (عند الحاجة لبعض المحركات)',
            variable=rev_arabic_var,
            bg=bg,
            fg='#fab387',
            selectcolor=card,
            activebackground=bg,
            activeforeground='#fab387',
            font=('Segoe UI', 8),
        ).pack(anchor='w', padx=6, pady=2)

        ocr_area_box = tk.LabelFrame(
            ocr_inner,
            text=' 🎯 التحديد والاختبار المباشر ',
            bg=bg,
            fg='#a6e3a1',
            font=('Segoe UI', 8, 'bold'),
        )
        ocr_area_box.pack(fill='x', padx=8, pady=4)

        def _sync_ocr_fields_live():
            self.use_screen_ocr_val = ocr_enable_var.get()
            self.watch_change_only_val = watch_change_var.get()
            self.ocr_engine_val = ocr_engine_var.get()
            self.gemini_api_key_val = gemini_key_entry.get().strip()
            self.ollama_model_val = ollama_model_entry.get().strip() or 'qwen2.5vl:3b'
            self.auto_start_ai_val = auto_start_ai_var.get()
            self.enable_typo_fix_val = typo_fix_var.get()
            self.reverse_arabic_ocr_val = rev_arabic_var.get()

        def _test_ocr_now():
            _sync_ocr_fields_live()
            self.test_screen_read()

        ocr_btns = tk.Frame(ocr_area_box, bg=bg)
        ocr_btns.pack(fill='x', padx=6, pady=4)
        tk.Button(
            ocr_btns,
            text='🎯 تحديد منطقة النص',
            bg='#89b4fa',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=self.open_screen_selector,
        ).pack(side='left', expand=True, fill='x', padx=2)
        tk.Button(
            ocr_btns,
            text='🖱️ تحديد مكان الشات',
            bg='#f9e2af',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=self.open_chat_point_selector,
        ).pack(side='left', expand=True, fill='x', padx=2)
        tk.Button(
            ocr_btns,
            text='🧪 تجربة القراءة الآن',
            bg='#a6e3a1',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=_test_ocr_now,
        ).pack(side='left', expand=True, fill='x', padx=2)

        adv_region_status = tk.Label(
            ocr_area_box,
            text=self._format_region_and_chat_text(),
            bg=bg,
            fg='#a6adc8',
            font=('Segoe UI', 8),
            justify='right',
        )
        adv_region_status.pack(anchor='w', padx=6, pady=2)

        adv_ocr_preview = tk.Label(
            ocr_area_box,
            text=self._build_engines_summary(),
            bg='#242438',
            fg='#89dceb',
            font=('Segoe UI', 8),
            wraplength=460,
            justify='right',
            anchor='w',
            padx=6,
            pady=5,
        )
        adv_ocr_preview.pack(fill='x', padx=6, pady=4)

        self._adv_ocr_widgets = {
            'use_screen_ocr_var': ocr_enable_var,
            'region_status_label': adv_region_status,
            'preview_label': adv_ocr_preview,
        }

        # ---------------- التبويب 3: Hold + Macro ----------------
        hm_enable_var = tk.BooleanVar(value=self.enable_hold_macro)
        hm_hotkey_holder = {'key': self.hold_macro_hotkey}

        hm_top = tk.LabelFrame(
            tab_macro,
            text=' 🎮 تفعيل وضع Hold + Macro (مقفل افتراضياً) ',
            bg=bg,
            fg='#a6e3a1',
            font=('Segoe UI', 9, 'bold'),
        )
        hm_top.pack(fill='x', padx=8, pady=6)

        tk.Checkbutton(
            hm_top,
            text='تفعيل نظام Hold على الحروف والمفاتيح مع الماكرو',
            variable=hm_enable_var,
            bg=bg,
            fg='#a6e3a1',
            selectcolor=card,
            activebackground=bg,
            activeforeground='#a6e3a1',
            font=('Segoe UI', 9, 'bold'),
        ).pack(anchor='w', padx=8, pady=5)

        hm_hk_row = tk.Frame(hm_top, bg=bg)
        hm_hk_row.pack(fill='x', padx=8, pady=4)
        tk.Label(
            hm_hk_row, text='زر التشغيل / الإيقاف (Hotkey):', bg=bg, fg=fg, font=('Segoe UI', 8)
        ).pack(side='left')
        hm_hk_btn = tk.Button(
            hm_hk_row,
            text=self.hold_macro_hotkey.upper(),
            width=12,
            bg=card,
            fg='#f9e2af',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
        )
        hm_hk_btn.pack(side='right', padx=4)

        def _listen_hm_hotkey():
            hm_hk_btn.config(text='اضغط الزر...', bg='#fab387', fg='#11111b')
            self.listening_for = 'adv_custom'

            def _on_key(k):
                hm_hotkey_holder['key'] = k
                if hm_hk_btn.winfo_exists():
                    hm_hk_btn.config(text=k.upper(), bg=card, fg='#f9e2af')

            self._adv_listening_cb = _on_key

        hm_hk_btn.config(command=_listen_hm_hotkey)

        hm_mode_frame = tk.LabelFrame(
            tab_macro, text=' نمط التشغيل ', bg=bg, fg=fg, font=('Segoe UI', 8, 'bold')
        )
        hm_mode_frame.pack(fill='x', padx=8, pady=4)
        hm_mode_var = tk.StringVar(value=self.hold_macro_mode)
        for lbl, val in [
            ('🔥 مزدوج (Hold مستمر على مفتاح + تنفيذ تسلسل Macro بالتوازي)', 'hold_plus_macro'),
            ('📌 Hold فقط (ضغط مستمر على الحرف/المفتاح بدون رفع)', 'hold_only'),
            ('⚡ تكرار سريع مضبوط (Rapid Tap على المفتاح والتسلسل)', 'rapid_tap'),
        ]:
            tk.Radiobutton(
                hm_mode_frame,
                text=lbl,
                variable=hm_mode_var,
                value=val,
                bg=bg,
                fg=fg,
                selectcolor=card,
                activebackground=bg,
                activeforeground=fg,
                font=('Segoe UI', 8),
            ).pack(anchor='w', padx=8, pady=2)

        hm_act_frame = tk.LabelFrame(
            tab_macro, text=' طريقة التحكم بالزر ', bg=bg, fg=fg, font=('Segoe UI', 8, 'bold')
        )
        hm_act_frame.pack(fill='x', padx=8, pady=4)
        hm_act_var = tk.StringVar(value=self.hold_macro_activation)
        tk.Radiobutton(
            hm_act_frame,
            text='تبديل بضغطة (Toggle — ضغطة للتشغيل وضغطة للإيقاف)',
            variable=hm_act_var,
            value='toggle',
            bg=bg,
            fg=fg,
            selectcolor=card,
            activebackground=bg,
            activeforeground=fg,
            font=('Segoe UI', 8),
        ).pack(anchor='w', padx=8, pady=2)
        tk.Radiobutton(
            hm_act_frame,
            text='طالما الزر مضغوط (Hold-to-Run — يتوقف فوراً عند رفع يدك)',
            variable=hm_act_var,
            value='while_held',
            bg=bg,
            fg=fg,
            selectcolor=card,
            activebackground=bg,
            activeforeground=fg,
            font=('Segoe UI', 8),
        ).pack(anchor='w', padx=8, pady=2)

        hm_cfg = tk.LabelFrame(
            tab_macro, text=' إعدادات المفاتيح والتسلسل ', bg=bg, fg=fg, font=('Segoe UI', 8, 'bold')
        )
        hm_cfg.pack(fill='x', padx=8, pady=4)

        r_hold = tk.Frame(hm_cfg, bg=bg)
        r_hold.pack(fill='x', padx=8, pady=4)
        tk.Label(
            r_hold, text='المفتاح/الحرف للـ Hold:', bg=bg, fg='#89dceb', font=('Segoe UI', 8, 'bold')
        ).pack(side='left')
        hm_hold_entry = tk.Entry(r_hold, width=16, bg=card, fg=fg, insertbackground='white')
        hm_hold_entry.insert(0, self.hold_key_target)
        hm_hold_entry.pack(side='right', padx=4)

        r_seq = tk.Frame(hm_cfg, bg=bg)
        r_seq.pack(fill='x', padx=8, pady=4)
        tk.Label(
            r_seq, text='تسلسل الماكرو (مفصول بفاصلة):', bg=bg, fg='#f9e2af', font=('Segoe UI', 8, 'bold')
        ).pack(anchor='w')
        hm_seq_entry = tk.Entry(r_seq, bg=card, fg=fg, insertbackground='white')
        hm_seq_entry.insert(0, self.macro_sequence)
        hm_seq_entry.pack(fill='x', pady=2)
        tk.Label(
            r_seq,
            text='مثال: space, e, wait:200, click  (يدعم: الحروف، click، rclick، wait:ms)',
            bg=bg,
            fg='#a6adc8',
            font=('Segoe UI', 7),
        ).pack(anchor='w')

        r_int = tk.Frame(hm_cfg, bg=bg)
        r_int.pack(fill='x', padx=8, pady=4)
        tk.Label(
            r_int, text='الفاصل بين خطوات الماكرو (مللي ثانية):', bg=bg, fg=fg, font=('Segoe UI', 8)
        ).pack(side='left')
        hm_int_spin = ttk.Spinbox(r_int, from_=20, to=5000, increment=10, width=7)
        hm_int_spin.set(self.macro_interval_ms)
        hm_int_spin.pack(side='right', padx=4)

        hm_ctrl_row = tk.Frame(tab_macro, bg=bg)
        hm_ctrl_row.pack(fill='x', padx=8, pady=6)
        tk.Button(
            hm_ctrl_row,
            text='⏹ إيقاف فوري وتحرير المفاتيح',
            bg='#f38ba8',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=self.stop_hold_macro,
        ).pack(fill='x')

        # ---------------- التبويب 4: تبديل ترتيب الكلمات ----------------
        ws_enable_var = tk.BooleanVar(value=self.enable_word_shuffle)
        ws_mode_var = tk.StringVar(value=self.word_shuffle_mode)
        ws_first_var = tk.BooleanVar(value=self.word_shuffle_keep_first)
        ws_last_var = tk.BooleanVar(value=self.word_shuffle_keep_last)
        ws_punct_var = tk.BooleanVar(value=self.word_shuffle_preserve_punct)

        ws_top = tk.LabelFrame(
            tab_shuffle,
            text=' 🔀 إعادة صياغة / تبديل ترتيب الكلمات (مقفلة افتراضياً) ',
            bg=bg,
            fg='#89dceb',
            font=('Segoe UI', 9, 'bold'),
        )
        ws_top.pack(fill='x', padx=8, pady=6)

        tk.Checkbutton(
            ws_top,
            text='تفعيل تبديل ترتيب كلمات السطر أو الحفظ تلقائياً عند كل تكرار',
            variable=ws_enable_var,
            bg=bg,
            fg='#89dceb',
            selectcolor=card,
            activebackground=bg,
            activeforeground='#89dceb',
            font=('Segoe UI', 9, 'bold'),
        ).pack(anchor='w', padx=8, pady=5)

        ws_modes = tk.LabelFrame(
            tab_shuffle, text=' أسلوب التبديل ', bg=bg, fg=fg, font=('Segoe UI', 8, 'bold')
        )
        ws_modes.pack(fill='x', padx=8, pady=4)
        for lbl, val in [
            ('تبديل ذكي متجاور (مثال: الو كيفكم صبايا -> كيفكم الو صبايا)', 'swap_adjacent'),
            ('تبديل جزئي متوازن (تبديل عدة مواضع مع بقاء الجملة قريبة)', 'partial_shuffle'),
            ('تدوير الكلمات (نقل بداية الجملة لنهايتها بشكل متغير)', 'rotate'),
            ('خلط عشوائي كامل لجميع الكلمات', 'full_shuffle'),
        ]:
            tk.Radiobutton(
                ws_modes,
                text=lbl,
                variable=ws_mode_var,
                value=val,
                bg=bg,
                fg=fg,
                selectcolor=card,
                activebackground=bg,
                activeforeground=fg,
                font=('Segoe UI', 8),
            ).pack(anchor='w', padx=8, pady=2)

        ws_opts = tk.LabelFrame(
            tab_shuffle, text=' خيارات التثبيت والدقة ', bg=bg, fg=fg, font=('Segoe UI', 8, 'bold')
        )
        ws_opts.pack(fill='x', padx=8, pady=4)
        tk.Checkbutton(
            ws_opts,
            text='تثبيت أول كلمة في مكانها',
            variable=ws_first_var,
            bg=bg,
            fg=fg,
            selectcolor=card,
            activebackground=bg,
            activeforeground=fg,
            font=('Segoe UI', 8),
        ).pack(anchor='w', padx=8, pady=2)
        tk.Checkbutton(
            ws_opts,
            text='تثبيت آخر كلمة في مكانها',
            variable=ws_last_var,
            bg=bg,
            fg=fg,
            selectcolor=card,
            activebackground=bg,
            activeforeground=fg,
            font=('Segoe UI', 8),
        ).pack(anchor='w', padx=8, pady=2)
        tk.Checkbutton(
            ws_opts,
            text='الحفاظ على علامات الترقيم النهائية (؟ ! .) في آخر الجملة',
            variable=ws_punct_var,
            bg=bg,
            fg=fg,
            selectcolor=card,
            activebackground=bg,
            activeforeground=fg,
            font=('Segoe UI', 8),
        ).pack(anchor='w', padx=8, pady=2)

        ws_test = tk.LabelFrame(
            tab_shuffle, text=' 🧪 معاينة فورية للتبديل ', bg=bg, fg='#f9e2af', font=('Segoe UI', 8, 'bold')
        )
        ws_test.pack(fill='x', padx=8, pady=5)
        ws_sample_entry = tk.Entry(ws_test, bg=card, fg=fg, insertbackground='white')
        ws_sample_entry.insert(0, 'الو كيفكم صبايا وشلونكم؟')
        ws_sample_entry.pack(fill='x', padx=8, pady=4)
        ws_preview_lbl = tk.Label(
            ws_test,
            text='النتيجة ستظهر هنا...',
            bg='#242438',
            fg='#a6e3a1',
            font=('Segoe UI', 9, 'bold'),
            pady=5,
        )
        ws_preview_lbl.pack(fill='x', padx=8, pady=3)

        def _run_ws_preview():
            res = self.reorder_words_in_text(
                ws_sample_entry.get(),
                mode=ws_mode_var.get(),
                keep_first=ws_first_var.get(),
                keep_last=ws_last_var.get(),
                preserve_punct=ws_punct_var.get(),
                force_enable=True,
            )
            ws_preview_lbl.config(text=res)

        tk.Button(
            ws_test,
            text='🎲 جرّب صياغة جديدة الآن',
            bg='#89b4fa',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=_run_ws_preview,
        ).pack(fill='x', padx=8, pady=4)

        # ---------------- التبويب 5: مزايا Pro الإضافية ----------------
        pro_canvas = tk.Canvas(tab_pro, bg=bg, highlightthickness=0)
        pro_scroll = ttk.Scrollbar(tab_pro, orient='vertical', command=pro_canvas.yview)
        pro_inner = tk.Frame(pro_canvas, bg=bg)
        pro_inner.bind(
            '<Configure>',
            lambda e: pro_canvas.configure(scrollregion=pro_canvas.bbox('all')),
        )
        pro_win_id = pro_canvas.create_window((0, 0), window=pro_inner, anchor='nw')
        pro_canvas.bind(
            '<Configure>', lambda e: pro_canvas.itemconfig(pro_win_id, width=e.width)
        )
        pro_canvas.configure(yscrollcommand=pro_scroll.set)
        pro_canvas.pack(side='left', fill='both', expand=True)
        pro_scroll.pack(side='right', fill='y')

        zw_var = tk.BooleanVar(value=self.enable_stealth_zw)
        kashida_var = tk.BooleanVar(value=self.enable_arabic_kashida)
        typo_sim_var = tk.BooleanVar(value=self.enable_human_typo)
        antidup_var = tk.BooleanVar(value=self.enable_anti_dup_guard)
        burst_var = tk.BooleanVar(value=self.enable_burst_mode)
        mrot_var = tk.BooleanVar(value=self.enable_mention_rotation)
        clip_res_var = tk.BooleanVar(value=self.enable_clipboard_restore)
        boss_var = tk.BooleanVar(value=self.enable_boss_key)
        boss_key_holder = {'key': self.boss_key}
        log_var = tk.BooleanVar(value=self.enable_session_logger)

        def _pro_card(title, var, color='#cdd6f4'):
            lf = tk.LabelFrame(
                pro_inner, text=f' {title} ', bg=bg, fg=color, font=('Segoe UI', 8, 'bold')
            )
            lf.pack(fill='x', padx=8, pady=3)
            tk.Checkbutton(
                lf,
                text='تفعيل هذه الميزة',
                variable=var,
                bg=bg,
                fg=fg,
                selectcolor=card,
                activebackground=bg,
                activeforeground=fg,
                font=('Segoe UI', 8, 'bold'),
            ).pack(anchor='w', padx=6, pady=2)
            return lf

        _pro_card('👻 البصمة الشبحية (Stealth Zero-Width)', zw_var, '#cba6f7')

        c_kash = _pro_card('✍️ التمديد العربي الذكي (Kashida Engine)', kashida_var, '#89dceb')
        r_kash = tk.Frame(c_kash, bg=bg)
        r_kash.pack(fill='x', padx=6, pady=2)
        tk.Label(r_kash, text='الكثافة (1-6):', bg=bg, fg=fg, font=('Segoe UI', 8)).pack(side='left')
        kash_spin = ttk.Spinbox(r_kash, from_=1, to=6, width=5)
        kash_spin.set(self.kashida_intensity)
        kash_spin.pack(side='right', padx=4)

        c_typo = _pro_card('⌨️ محاكي الأخطاء البشرية والتصحيح (Typo Sim)', typo_sim_var, '#fab387')
        r_typo = tk.Frame(c_typo, bg=bg)
        r_typo.pack(fill='x', padx=6, pady=2)
        tk.Label(r_typo, text='النسبة (%):', bg=bg, fg=fg, font=('Segoe UI', 8)).pack(side='left')
        typo_rate_spin = ttk.Spinbox(r_typo, from_=1, to=25, width=5)
        typo_rate_spin.set(self.human_typo_rate)
        typo_rate_spin.pack(side='right', padx=4)

        c_dup = _pro_card('🛡️ درع منع التكرار المتتالي (Anti-Duplicate Guard)', antidup_var, '#a6e3a1')
        r_dup = tk.Frame(c_dup, bg=bg)
        r_dup.pack(fill='x', padx=6, pady=2)
        tk.Label(r_dup, text='ذاكرة المنع (آخر N رسالة):', bg=bg, fg=fg, font=('Segoe UI', 8)).pack(side='left')
        dup_spin = ttk.Spinbox(r_dup, from_=3, to=100, width=5)
        dup_spin.set(self.anti_dup_history_size)
        dup_spin.pack(side='right', padx=4)

        c_burst = _pro_card('🔥 وضع الدفعات الذكي (Burst & Cooldown)', burst_var, '#f9e2af')
        r_burst = tk.Frame(c_burst, bg=bg)
        r_burst.pack(fill='x', padx=6, pady=2)
        tk.Label(r_burst, text='عدد الدفعة:', bg=bg, fg=fg, font=('Segoe UI', 8)).pack(side='left')
        burst_sz_spin = ttk.Spinbox(r_burst, from_=2, to=50, width=4)
        burst_sz_spin.set(self.burst_size)
        burst_sz_spin.pack(side='left', padx=4)
        tk.Label(r_burst, text='التهدئة (ث):', bg=bg, fg=fg, font=('Segoe UI', 8)).pack(side='left', padx=4)
        burst_cd_spin = ttk.Spinbox(r_burst, from_=0.5, to=60.0, increment=0.5, width=5)
        burst_cd_spin.set(self.burst_cooldown_sec)
        burst_cd_spin.pack(side='left', padx=4)

        _pro_card('🔄 تدوير المنشنات التلقائي (Smart Mention Rotator)', mrot_var, '#f5c2e7')
        _pro_card('🔐 حماية الحافظة التلقائية (Clipboard Vault)', clip_res_var, '#89b4fa')

        c_boss = _pro_card('🕶️ زر الإخفاء السريع للطوارئ (Panic / Boss Key)', boss_var, '#f38ba8')
        r_boss = tk.Frame(c_boss, bg=bg)
        r_boss.pack(fill='x', padx=6, pady=2)
        tk.Label(r_boss, text='اختصار الإخفاء:', bg=bg, fg=fg, font=('Segoe UI', 8)).pack(side='left')
        boss_btn = tk.Button(
            r_boss,
            text=self.boss_key.upper(),
            width=10,
            bg=card,
            fg='#f38ba8',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
        )
        boss_btn.pack(side='right', padx=4)

        def _listen_boss_hotkey():
            boss_btn.config(text='اضغط الزر...', bg='#fab387', fg='#11111b')
            self.listening_for = 'adv_custom'

            def _on_key(k):
                boss_key_holder['key'] = k
                if boss_btn.winfo_exists():
                    boss_btn.config(text=k.upper(), bg=card, fg='#f38ba8')

            self._adv_listening_cb = _on_key

        boss_btn.config(command=_listen_boss_hotkey)

        c_log = _pro_card('📝 مسجّل الجلسات التلقائي (Auto Session Logger)', log_var, '#a6e3a1')
        tk.Button(
            c_log,
            text='📂 فتح ملف السجل (session_log.txt)',
            bg=card,
            fg='#a6e3a1',
            relief='flat',
            font=('Segoe UI', 8, 'bold'),
            command=self.open_session_log_file,
        ).pack(fill='x', padx=6, pady=3)

        def _on_adv_mousewheel(event):
            if isinstance(event.widget, (tk.Text, ttk.Combobox)):
                return
            current_tab = notebook.index(notebook.select())
            if current_tab == 1:
                ocr_canvas.yview_scroll(int(-1 * (event.delta / 120)), 'units')
            elif current_tab == 4:
                pro_canvas.yview_scroll(int(-1 * (event.delta / 120)), 'units')

        adv_win.bind('<MouseWheel>', _on_adv_mousewheel)

        def save_adv_and_close():
            try:
                self.paste_delay_ms = max(5, int(paste_spin.get()))
                self.enable_anti_spam = anti_spam_var.get()
                self.anti_spam_min = float(anti_min_spin.get())
                self.anti_spam_max = max(
                    self.anti_spam_min, float(anti_max_spin.get())
                )
                self.enable_countdown = count_var.get()
                self.discord_format = disc_var.get()
                self.enable_dynamic_vars = dyn_var.get()
                self.enable_auto_timer = auto_timer_chk.get()
                self.auto_timer_minutes = max(1, int(auto_timer_spin.get()))
                self.opacity_val = float(opacity_scale.get())

                _sync_ocr_fields_live()

                self.enable_hold_macro = hm_enable_var.get()
                self.hold_macro_hotkey = hm_hotkey_holder['key']
                self.hold_macro_mode = hm_mode_var.get()
                self.hold_macro_activation = hm_act_var.get()
                self.hold_key_target = hm_hold_entry.get().strip().lower() or 'w'
                self.macro_sequence = hm_seq_entry.get().strip()
                self.macro_interval_ms = max(20, int(hm_int_spin.get()))
                if not self.enable_hold_macro and self.hold_macro_running:
                    self.stop_hold_macro()

                self.enable_word_shuffle = ws_enable_var.get()
                self.word_shuffle_mode = ws_mode_var.get()
                self.word_shuffle_keep_first = ws_first_var.get()
                self.word_shuffle_keep_last = ws_last_var.get()
                self.word_shuffle_preserve_punct = ws_punct_var.get()

                self.enable_stealth_zw = zw_var.get()
                self.enable_arabic_kashida = kashida_var.get()
                self.kashida_intensity = max(1, min(6, int(kash_spin.get())))
                self.enable_human_typo = typo_sim_var.get()
                self.human_typo_rate = max(1, min(25, int(typo_rate_spin.get())))
                self.enable_anti_dup_guard = antidup_var.get()
                self.anti_dup_history_size = max(3, int(dup_spin.get()))
                self._recent_sent_history = deque(
                    list(self._recent_sent_history), maxlen=self.anti_dup_history_size
                )
                self.enable_burst_mode = burst_var.get()
                self.burst_size = max(2, int(burst_sz_spin.get()))
                self.burst_cooldown_sec = max(0.5, float(burst_cd_spin.get()))
                self.enable_mention_rotation = mrot_var.get()
                self.enable_clipboard_restore = clip_res_var.get()
                self.enable_boss_key = boss_var.get()
                self.boss_key = boss_key_holder['key']
                self.enable_session_logger = log_var.get()

                self.listening_for = None
                self._adv_listening_cb = None
                self._adv_ocr_widgets.clear()
                self.save_config()
                self.update_hotkeys_silently()
                adv_win.destroy()
                self._adv_win = None
                messagebox.showinfo('تم الحفظ', 'تم حفظ الإعدادات المتقدمة بنجاح!')
            except Exception as e:
                messagebox.showerror('خطأ', f'حدث خطأ في حفظ الإعدادات: {e}')

        def _on_adv_close():
            if self.listening_for == 'adv_custom':
                self.listening_for = None
                self._adv_listening_cb = None
            self._adv_ocr_widgets.clear()
            adv_win.destroy()
            self._adv_win = None

        adv_win.protocol('WM_DELETE_WINDOW', _on_adv_close)

        tk.Button(
            adv_win,
            text='💾 حفظ جميع الإعدادات المتقدمة',
            bg='#a6e3a1',
            fg='#11111b',
            relief='flat',
            font=('Segoe UI', 9, 'bold'),
            command=save_adv_and_close,
        ).pack(fill='x', padx=14, pady=8)

    def open_session_log_file(self):
        try:
            if not os.path.exists(SESSION_LOG_FILE):
                with open(SESSION_LOG_FILE, 'w', encoding='utf-8') as f:
                    f.write('--- AutoTyper Session Log ---\n')
            os.startfile(SESSION_LOG_FILE)
        except Exception as e:
            messagebox.showerror('خطأ', f'تعذر فتح ملف السجل: {e}')

    # ==================== الإعدادات والحفظ (مع Debounce وحفظ خلفي آمن) ====================
    def schedule_save_config(self):
        if self._save_timer is not None:
            self.root.after_cancel(self._save_timer)
        self._save_timer = self.root.after(350, self.save_config)

    def export_config_dialog(self):
        path = filedialog.asksaveasfilename(
            defaultextension='.json', filetypes=[('JSON Files', '*.json')]
        )
        if path:
            self.save_config(sync=True)
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as src, open(
                    path, 'w', encoding='utf-8'
                ) as dst:
                    dst.write(src.read())
                messagebox.showinfo('تم التصدير', 'تم تصدير الإعدادات بنجاح!')
            except Exception as e:
                messagebox.showerror('خطأ', f'فشل التصدير: {e}')

    def import_config_dialog(self):
        path = filedialog.askopenfilename(filetypes=[('JSON Files', '*.json')])
        if path:
            try:
                with open(path, 'r', encoding='utf-8') as src:
                    data = json.load(src)
                with open(CONFIG_FILE, 'w', encoding='utf-8') as dst:
                    json.dump(data, dst, ensure_ascii=False, indent=4)
                self.load_config()
                self.update_preset_dropdown()
                self.load_selected_preset()
                self.update_mention_preset_dropdown()
                self.load_selected_mention_preset()
                self._refresh_ocr_status_in_adv()
                self.update_hotkeys_silently()
                messagebox.showinfo('تم الاستيراد', 'تم استيراد الإعدادات بنجاح!')
            except Exception as e:
                messagebox.showerror('خطأ', f'فشل الاستيراد: {e}')

    def toggle_topmost(self):
        self.root.attributes('-topmost', self.topmost_var.get())
        self.schedule_save_config()

    def paste_from_clipboard(self):
        try:
            clipboard_text = self.root.clipboard_get()
            if clipboard_text:
                if self.has_placeholder:
                    self.text_area.delete('1.0', tk.END)
                    self.text_area.config(fg='#cdd6f4')
                    self.has_placeholder = False
                self.text_area.insert(tk.INSERT, clipboard_text)
        except Exception:
            messagebox.showwarning('تنبيه', 'لا يوجد نص منسوخ في الحافظة!')

    def paste_mention_from_clipboard(self):
        try:
            clipboard_text = self.root.clipboard_get()
            if clipboard_text:
                if self.mention_has_placeholder:
                    self.mention_text_area.delete('1.0', tk.END)
                    self.mention_text_area.config(fg='#cdd6f4')
                    self.mention_has_placeholder = False
                self.mention_text_area.insert(tk.INSERT, clipboard_text)
        except Exception:
            messagebox.showwarning('تنبيه', 'لا يوجد نص منسوخ في الحافظة!')

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                self.start_key = data.get('start_key', 'f1')
                self.stop_key = data.get('stop_key', 'f2')
                self.oneshot_key = data.get('oneshot_key', 'f3')
                self.saved_presets = data.get('presets', {'التسطير الأول': ''})
                self.last_preset = data.get('last_preset', 'التسطير الأول')
                self.saved_mention_presets = data.get(
                    'mention_presets', {'المنشن الأول': ''}
                )
                self.last_mention_preset = data.get(
                    'last_mention_preset', 'المنشن الأول'
                )
                self.delay_val = data.get('delay_val', 2)
                self.speed_val = data.get('speed_val', 0.03)
                self.symbol_val = data.get('symbol_val', '~')
                self.custom_symbol_val = data.get('custom_symbol_val', '*_*')
                self.loop_mode_val = data.get('loop_mode_val', 'infinite')
                self.loop_count_val = data.get('loop_count_val', 5)
                self.randomize_val = data.get('randomize_val', False)
                self.cycle_presets_val = data.get('cycle_presets_val', False)
                self.random_presets_val = data.get('random_presets_val', False)
                self.clean_symbols_val = data.get('clean_symbols_val', True)
                self.clean_target_symbol_val = data.get(
                    'clean_target_symbol_val', ', ، ( )'
                )
                self.use_clipboard_paste_val = data.get(
                    'use_clipboard_paste_val', True
                )
                self.enable_human_typing_val = data.get(
                    'enable_human_typing_val', False
                )
                self.enable_window_lock_val = data.get(
                    'enable_window_lock_val', False
                )
                self.locked_window_title_val = data.get(
                    'locked_window_title_val', ''
                )
                self.topmost_val = data.get('topmost_val', True)

                self.paste_delay_ms = data.get('paste_delay_ms', 50)
                self.enable_anti_spam = data.get('enable_anti_spam', False)
                self.anti_spam_min = data.get('anti_spam_min', 1.0)
                self.anti_spam_max = data.get('anti_spam_max', 2.0)
                self.enable_countdown = data.get('enable_countdown', False)
                self.discord_format = data.get('discord_format', 'none')
                self.enable_dynamic_vars = data.get('enable_dynamic_vars', False)
                self.enable_auto_timer = data.get('enable_auto_timer', False)
                self.auto_timer_minutes = data.get('auto_timer_minutes', 5)
                self.opacity_val = data.get('opacity_val', 1.0)

                self.use_screen_ocr_val = data.get('use_screen_ocr_val', False)
                self.watch_change_only_val = data.get('watch_change_only_val', False)
                self.screen_region_val = data.get('screen_region_val', None)
                self.chat_point_val = data.get('chat_point_val', None)
                self.ocr_engine_val = data.get('ocr_engine_val', ENGINE_OPTIONS[0])
                self.gemini_api_key_val = data.get('gemini_api_key_val', '')
                self.ollama_model_val = data.get('ollama_model_val', 'qwen2.5vl:3b')
                self.auto_start_ai_val = data.get('auto_start_ai_val', True)
                self.reverse_arabic_ocr_val = data.get('reverse_arabic_ocr_val', False)
                self.enable_typo_fix_val = data.get('enable_typo_fix_val', True)
                loaded_typo = data.get('typo_dict', {'بع': 'يع'})
                if isinstance(loaded_typo, dict):
                    self.typo_dict = loaded_typo

                self.enable_hold_macro = data.get('enable_hold_macro', False)
                self.hold_macro_hotkey = data.get('hold_macro_hotkey', 'f4')
                self.hold_macro_mode = data.get('hold_macro_mode', 'hold_plus_macro')
                self.hold_macro_activation = data.get('hold_macro_activation', 'toggle')
                self.hold_key_target = data.get('hold_key_target', 'w')
                self.macro_sequence = data.get('macro_sequence', 'space, e')
                self.macro_interval_ms = data.get('macro_interval_ms', 150)

                self.enable_word_shuffle = data.get('enable_word_shuffle', False)
                self.word_shuffle_mode = data.get('word_shuffle_mode', 'swap_adjacent')
                self.word_shuffle_keep_first = data.get('word_shuffle_keep_first', False)
                self.word_shuffle_keep_last = data.get('word_shuffle_keep_last', False)
                self.word_shuffle_preserve_punct = data.get(
                    'word_shuffle_preserve_punct', True
                )

                self.enable_stealth_zw = data.get('enable_stealth_zw', False)
                self.enable_arabic_kashida = data.get('enable_arabic_kashida', False)
                self.kashida_intensity = data.get('kashida_intensity', 2)
                self.enable_human_typo = data.get('enable_human_typo', False)
                self.human_typo_rate = data.get('human_typo_rate', 6)
                self.enable_anti_dup_guard = data.get('enable_anti_dup_guard', False)
                self.anti_dup_history_size = data.get('anti_dup_history_size', 15)
                self.enable_burst_mode = data.get('enable_burst_mode', False)
                self.burst_size = data.get('burst_size', 5)
                self.burst_cooldown_sec = data.get('burst_cooldown_sec', 3.5)
                self.enable_mention_rotation = data.get('enable_mention_rotation', False)
                self.enable_clipboard_restore = data.get('enable_clipboard_restore', False)
                self.enable_boss_key = data.get('enable_boss_key', False)
                self.boss_key = data.get('boss_key', 'f9')
                self.enable_session_logger = data.get('enable_session_logger', False)
            except Exception:
                pass

    def _collect_config_dict(self):
        try:
            delay_input = (
                int(self.delay_spin.get())
                if hasattr(self, 'delay_spin')
                else self.delay_val
            )
        except ValueError:
            delay_input = self.delay_val

        try:
            loop_count_input = (
                int(self.loop_count_spin.get())
                if hasattr(self, 'loop_count_spin')
                else self.loop_count_val
            )
        except ValueError:
            loop_count_input = self.loop_count_val

        return {
            'start_key': self.start_key,
            'stop_key': self.stop_key,
            'oneshot_key': self.oneshot_key,
            'presets': dict(self.saved_presets),
            'last_preset': self.preset_var.get()
            if hasattr(self, 'preset_var')
            else self.last_preset,
            'mention_presets': dict(self.saved_mention_presets),
            'last_mention_preset': self.mention_preset_var.get()
            if hasattr(self, 'mention_preset_var')
            else self.last_mention_preset,
            'delay_val': delay_input,
            'speed_val': self.speed_slider.get()
            if hasattr(self, 'speed_slider')
            else self.speed_val,
            'symbol_val': self.symbol_var.get()
            if hasattr(self, 'symbol_var')
            else self.symbol_val,
            'custom_symbol_val': self.custom_symbol_entry.get()
            if hasattr(self, 'custom_symbol_entry')
            else self.custom_symbol_val,
            'loop_mode_val': self.loop_mode.get()
            if hasattr(self, 'loop_mode')
            else self.loop_mode_val,
            'loop_count_val': loop_count_input,
            'randomize_val': self.randomize_var.get()
            if hasattr(self, 'randomize_var')
            else self.randomize_val,
            'cycle_presets_val': self.cycle_presets_var.get()
            if hasattr(self, 'cycle_presets_var')
            else self.cycle_presets_val,
            'random_presets_val': self.random_presets_var.get()
            if hasattr(self, 'random_presets_var')
            else self.random_presets_val,
            'clean_symbols_val': self.clean_symbols_var.get()
            if hasattr(self, 'clean_symbols_var')
            else self.clean_symbols_val,
            'clean_target_symbol_val': self.clean_target_symbol_entry.get()
            if hasattr(self, 'clean_target_symbol_entry')
            else self.clean_target_symbol_val,
            'use_clipboard_paste_val': self.use_clipboard_paste_var.get()
            if hasattr(self, 'use_clipboard_paste_var')
            else self.use_clipboard_paste_val,
            'enable_human_typing_val': self.enable_human_typing_var.get()
            if hasattr(self, 'enable_human_typing_var')
            else self.enable_human_typing_val,
            'enable_window_lock_val': self.enable_window_lock_val,
            'locked_window_title_val': self.locked_window_title_val,
            'topmost_val': self.topmost_var.get()
            if hasattr(self, 'topmost_var')
            else self.topmost_val,
            'paste_delay_ms': self.paste_delay_ms,
            'enable_anti_spam': self.enable_anti_spam,
            'anti_spam_min': self.anti_spam_min,
            'anti_spam_max': self.anti_spam_max,
            'enable_countdown': self.enable_countdown,
            'discord_format': self.discord_format,
            'enable_dynamic_vars': self.enable_dynamic_vars,
            'enable_auto_timer': self.enable_auto_timer,
            'auto_timer_minutes': self.auto_timer_minutes,
            'opacity_val': self.opacity_val,
            'use_screen_ocr_val': self.use_screen_ocr_val,
            'watch_change_only_val': self.watch_change_only_val,
            'screen_region_val': self.screen_region_val,
            'chat_point_val': self.chat_point_val,
            'ocr_engine_val': self.ocr_engine_val,
            'gemini_api_key_val': self.gemini_api_key_val,
            'ollama_model_val': self.ollama_model_val,
            'auto_start_ai_val': self.auto_start_ai_val,
            'reverse_arabic_ocr_val': self.reverse_arabic_ocr_val,
            'enable_typo_fix_val': self.enable_typo_fix_val,
            'typo_dict': dict(self.typo_dict),
            'enable_hold_macro': self.enable_hold_macro,
            'hold_macro_hotkey': self.hold_macro_hotkey,
            'hold_macro_mode': self.hold_macro_mode,
            'hold_macro_activation': self.hold_macro_activation,
            'hold_key_target': self.hold_key_target,
            'macro_sequence': self.macro_sequence,
            'macro_interval_ms': self.macro_interval_ms,
            'enable_word_shuffle': self.enable_word_shuffle,
            'word_shuffle_mode': self.word_shuffle_mode,
            'word_shuffle_keep_first': self.word_shuffle_keep_first,
            'word_shuffle_keep_last': self.word_shuffle_keep_last,
            'word_shuffle_preserve_punct': self.word_shuffle_preserve_punct,
            'enable_stealth_zw': self.enable_stealth_zw,
            'enable_arabic_kashida': self.enable_arabic_kashida,
            'kashida_intensity': self.kashida_intensity,
            'enable_human_typo': self.enable_human_typo,
            'human_typo_rate': self.human_typo_rate,
            'enable_anti_dup_guard': self.enable_anti_dup_guard,
            'anti_dup_history_size': self.anti_dup_history_size,
            'enable_burst_mode': self.enable_burst_mode,
            'burst_size': self.burst_size,
            'burst_cooldown_sec': self.burst_cooldown_sec,
            'enable_mention_rotation': self.enable_mention_rotation,
            'enable_clipboard_restore': self.enable_clipboard_restore,
            'enable_boss_key': self.enable_boss_key,
            'boss_key': self.boss_key,
            'enable_session_logger': self.enable_session_logger,
        }

    def _write_config_payload(self, data):
        with self._save_lock:
            tmp_path = CONFIG_FILE + '.tmp'
            try:
                with open(tmp_path, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, indent=4)
                os.replace(tmp_path, CONFIG_FILE)
            except Exception:
                pass

    def save_config(self, sync=False):
        self._save_timer = None
        data = self._collect_config_dict()
        if sync:
            self._write_config_payload(data)
        else:
            threading.Thread(
                target=self._write_config_payload, args=(data,), daemon=True
            ).start()

    def on_closing(self):
        if self._save_timer is not None:
            self.root.after_cancel(self._save_timer)
        self.is_running = False
        self.is_oneshot_running = False
        self.stop_hold_macro()
        self.save_config(sync=True)
        self.win_ocr_worker.close()
        if self.ollama_proc is not None and self.ollama_proc.poll() is None:
            try:
                self.ollama_proc.terminate()
            except Exception:
                pass
        try:
            keyboard.unhook_all()
        except Exception:
            pass
        self.root.destroy()

    # ==================== إدارة المحفوظات والمنشنات ====================
    def update_preset_dropdown(self):
        all_keys = list(self.saved_presets.keys())
        query = (
            self.preset_search_entry.get().strip().lower()
            if hasattr(self, 'preset_search_entry')
            else ''
        )
        if query:
            filtered = [
                k
                for k in all_keys
                if query in k.lower()
                or query in str(self.saved_presets.get(k, '')).lower()
            ]
        else:
            filtered = all_keys

        self.preset_combo['values'] = filtered
        if hasattr(self, 'preset_count_label'):
            if query:
                self.preset_count_label.config(text=f'({len(filtered)}/{len(all_keys)})')
            else:
                self.preset_count_label.config(text=f'({len(all_keys)} حفظ)')

        if filtered and self.preset_var.get() not in filtered:
            self.preset_combo.set(filtered[0])
            if hasattr(self, 'text_area'):
                self.load_selected_preset()

    def update_mention_preset_dropdown(self):
        keys = list(self.saved_mention_presets.keys())
        self.mention_preset_combo['values'] = keys
        if keys and self.mention_preset_var.get() not in keys:
            self.mention_preset_combo.set(keys[0])

    def save_custom_preset(self):
        custom_name = (
            self.preset_name_entry.get().strip() or self.preset_var.get().strip()
        )
        if not custom_name:
            messagebox.showwarning('تنبيه', 'الرجاء كتابة اسم الحفظ أولاً!')
            return
        text_content = (
            '' if self.has_placeholder else self.text_area.get('1.0', tk.END).strip()
        )
        self.saved_presets[custom_name] = text_content
        self.update_preset_dropdown()
        self.preset_combo.set(custom_name)
        self.preset_name_entry.delete(0, tk.END)
        self.save_config()
        messagebox.showinfo('تم الحفظ', f'تم حفظ وتسمية ({custom_name}) بنجاح!')

    def save_mention_preset(self):
        custom_name = (
            self.mention_name_entry.get().strip()
            or self.mention_preset_var.get().strip()
        )
        if not custom_name:
            messagebox.showwarning('تنبيه', 'الرجاء كتابة اسم حفظ المنشن أولاً!')
            return
        text_content = (
            ''
            if self.mention_has_placeholder
            else self.mention_text_area.get('1.0', tk.END).strip()
        )
        self.saved_mention_presets[custom_name] = text_content
        self.update_mention_preset_dropdown()
        self.mention_preset_combo.set(custom_name)
        self.mention_name_entry.delete(0, tk.END)
        self.save_config()
        messagebox.showinfo('تم الحفظ', f'تم حفظ وتسمية المنشن ({custom_name}) بنجاح!')

    def delete_custom_preset(self):
        current = self.preset_var.get()
        if len(self.saved_presets) <= 1:
            messagebox.showwarning('تنبيه', 'يجب أن تبقي على حفظ واحد على الأقل!')
            return
        if current in self.saved_presets:
            del self.saved_presets[current]
            self.update_preset_dropdown()
            self.load_selected_preset()
            self.save_config()
            messagebox.showinfo('تم الحذف', f'تم حذف ({current}) بنجاح!')

    def delete_mention_preset(self):
        current = self.mention_preset_var.get()
        if len(self.saved_mention_presets) <= 1:
            messagebox.showwarning('تنبيه', 'يجب أن تبقي على حفظ منشن واحد على الأقل!')
            return
        if current in self.saved_mention_presets:
            del self.saved_mention_presets[current]
            self.update_mention_preset_dropdown()
            self.load_selected_mention_preset()
            self.save_config()
            messagebox.showinfo('تم الحذف', f'تم حذف المنشن ({current}) بنجاح!')

    def on_preset_change(self, event):
        self.load_selected_preset()
        self.schedule_save_config()

    def on_mention_preset_change(self, event):
        self.load_selected_mention_preset()
        self.schedule_save_config()

    def load_selected_preset(self):
        current = self.preset_var.get()
        if current in self.saved_presets:
            text = self.saved_presets[current]
            self.text_area.delete('1.0', tk.END)
            if text:
                self.text_area.insert('1.0', text)
                self.text_area.config(fg='#cdd6f4')
                self.has_placeholder = False
                return
            self.text_area.insert('1.0', self.placeholder_text)
            self.text_area.config(fg='#6c7086')
            self.has_placeholder = True

    def load_selected_mention_preset(self):
        current = self.mention_preset_var.get()
        if current in self.saved_mention_presets:
            text = self.saved_mention_presets[current]
            self.mention_text_area.delete('1.0', tk.END)
            if text:
                self.mention_text_area.insert('1.0', text)
                self.mention_text_area.config(fg='#cdd6f4')
                self.mention_has_placeholder = False
                return
            self.mention_text_area.insert('1.0', self.mention_placeholder_text)
            self.mention_text_area.config(fg='#6c7086')
            self.mention_has_placeholder = True

    def remove_placeholder(self, event):
        if self.has_placeholder:
            self.text_area.delete('1.0', tk.END)
            self.text_area.config(fg='#cdd6f4')
            self.has_placeholder = False

    def remove_mention_placeholder(self, event):
        if self.mention_has_placeholder:
            self.mention_text_area.delete('1.0', tk.END)
            self.mention_text_area.config(fg='#cdd6f4')
            self.mention_has_placeholder = False

    def add_placeholder(self, event):
        if not self.text_area.get('1.0', tk.END).strip():
            self.text_area.delete('1.0', tk.END)
            self.text_area.insert('1.0', self.placeholder_text)
            self.text_area.config(fg='#6c7086')
            self.has_placeholder = True

    def add_mention_placeholder(self, event):
        if not self.mention_text_area.get('1.0', tk.END).strip():
            self.mention_text_area.delete('1.0', tk.END)
            self.mention_text_area.insert('1.0', self.mention_placeholder_text)
            self.mention_text_area.config(fg='#6c7086')
            self.mention_has_placeholder = True

    def check_text_content(self, event):
        content = self.text_area.get('1.0', tk.END).strip()
        if content == '' and not self.has_placeholder:
            self.has_placeholder = True
        elif content != '' and self.has_placeholder:
            self.has_placeholder = False

    def check_mention_text_content(self, event):
        content = self.mention_text_area.get('1.0', tk.END).strip()
        if content == '' and not self.mention_has_placeholder:
            self.mention_has_placeholder = True
        elif content != '' and self.mention_has_placeholder:
            self.mention_has_placeholder = False

    # ==================== اختصارات لوحة المفاتيح ====================
    def start_listening(self, key_type):
        self.listening_for = key_type
        if key_type == 'start':
            self.start_btn_display.config(text='اضغط الزر...', bg='#fab387')
        elif key_type == 'stop':
            self.stop_btn_display.config(text='اضغط الزر...', bg='#fab387')
        elif key_type == 'oneshot':
            self.oneshot_btn_display.config(text='اضغط الزر...', bg='#fab387')

    def _matches_hotkey(self, event_name, target_hotkey):
        if not target_hotkey:
            return False
        parts = [p.strip().lower() for p in target_hotkey.split('+') if p.strip()]
        if not parts:
            return False
        if event_name != parts[-1]:
            return False
        for mod in parts[:-1]:
            if not keyboard.is_pressed(mod):
                return False
        return True

    def global_key_listener(self, event):
        if not event.name:
            return
        name = event.name.lower()

        if self.listening_for and event.event_type == keyboard.KEY_DOWN:
            if name in ('ctrl', 'shift', 'alt', 'left windows', 'right windows'):
                return
            modifiers = []
            if keyboard.is_pressed('ctrl'):
                modifiers.append('ctrl')
            if keyboard.is_pressed('shift'):
                modifiers.append('shift')
            if keyboard.is_pressed('alt'):
                modifiers.append('alt')
            modifiers.append(name)
            final_hotkey = '+'.join(modifiers)

            target_type = self.listening_for
            self.listening_for = None

            if target_type == 'adv_custom' and self._adv_listening_cb:
                cb = self._adv_listening_cb
                self._adv_listening_cb = None
                self.root.after(0, lambda k=final_hotkey, fn=cb: fn(k))
                return

            def _apply():
                if target_type == 'start':
                    self.start_key = final_hotkey
                    self.start_btn_display.config(text=final_hotkey.upper(), bg='#313244')
                elif target_type == 'stop':
                    self.stop_key = final_hotkey
                    self.stop_btn_display.config(text=final_hotkey.upper(), bg='#313244')
                elif target_type == 'oneshot':
                    self.oneshot_key = final_hotkey
                    self.oneshot_btn_display.config(text=final_hotkey.upper(), bg='#313244')
                self.update_hotkeys_silently()
                self.save_config()

            self.root.after(0, _apply)
            return

        if self.enable_hold_macro and not self.listening_for:
            hm_parts = [
                p.strip().lower() for p in self.hold_macro_hotkey.split('+') if p.strip()
            ]
            hm_main = hm_parts[-1] if hm_parts else ''
            if self.hold_macro_activation == 'while_held':
                if event.event_type == keyboard.KEY_DOWN and self._matches_hotkey(
                    name, self.hold_macro_hotkey
                ):
                    if not self.hold_macro_running:
                        self.start_hold_macro()
                elif event.event_type == keyboard.KEY_UP and name == hm_main:
                    if self.hold_macro_running:
                        self.stop_hold_macro()
            else:
                if event.event_type == keyboard.KEY_DOWN and self._matches_hotkey(
                    name, self.hold_macro_hotkey
                ):
                    if not self._hm_key_down_guard:
                        self._hm_key_down_guard = True
                        self.toggle_hold_macro()
                elif event.event_type == keyboard.KEY_UP and name == hm_main:
                    self._hm_key_down_guard = False

    def update_hotkeys_silently(self):
        try:
            keyboard.unhook_all()
            keyboard.hook(self.global_key_listener)
            keyboard.add_hotkey(
                self.start_key, lambda: self.root.after(0, self.start_thread)
            )
            keyboard.add_hotkey(
                self.stop_key, lambda: self.root.after(0, self.stop_all_operations)
            )
            keyboard.add_hotkey(
                self.oneshot_key, lambda: self.root.after(0, self.run_oneshot_thread)
            )
            if self.enable_boss_key and self.boss_key:
                keyboard.add_hotkey(self.boss_key, self.toggle_boss_hide)
        except Exception:
            return

    # ==================== لقطة إعدادات آمنة قبل تشغيل الخيوط ====================
    def _snapshot_runtime_settings(self):
        val = self.symbol_var.get()
        if val == 'none':
            symbol = ''
        elif val == 'custom':
            symbol = self.custom_symbol_entry.get()
        else:
            symbol = val

        try:
            delay = int(self.delay_spin.get())
        except ValueError:
            delay = 0

        try:
            loop_count = int(self.loop_count_spin.get())
        except ValueError:
            loop_count = 1

        self.enable_window_lock_val = self.enable_window_lock_var.get()
        self.locked_window_title_val = self.window_lock_entry.get().strip()

        return {
            'raw_text': ''
            if self.has_placeholder
            else self.text_area.get('1.0', tk.END).strip(),
            'mention_text': ''
            if self.mention_has_placeholder
            else self.format_mentions(
                self.mention_text_area.get('1.0', tk.END).strip()
            ),
            'mention_presets': dict(self.saved_mention_presets),
            'speed': float(self.speed_slider.get()),
            'delay': delay,
            'symbol': symbol,
            'loop_mode': self.loop_mode.get(),
            'loop_count': loop_count,
            'randomize': self.randomize_var.get(),
            'cycle_presets': self.cycle_presets_var.get(),
            'random_presets': self.random_presets_var.get(),
            'selected_preset': self.preset_var.get(),
            'presets': dict(self.saved_presets),
            'clean_symbols': self.clean_symbols_var.get(),
            'clean_target': self.clean_target_symbol_entry.get().strip(),
            'use_paste': self.use_clipboard_paste_var.get(),
            'human_typing': self.enable_human_typing_var.get(),
            'paste_delay_ms': self.paste_delay_ms,
            'enable_anti_spam': self.enable_anti_spam,
            'anti_spam_min': self.anti_spam_min,
            'anti_spam_max': self.anti_spam_max,
            'enable_countdown': self.enable_countdown,
            'discord_format': self.discord_format,
            'enable_dynamic_vars': self.enable_dynamic_vars,
            'enable_auto_timer': self.enable_auto_timer,
            'auto_timer_minutes': self.auto_timer_minutes,
            'screen_mode': self.use_screen_ocr_val,
            'watch_change_only': self.watch_change_only_val,
            'enable_typo_fix': self.enable_typo_fix_val,
            'typo_dict': dict(self.typo_dict),
        }

    # ==================== التنسيق والكتابة والإرسال ====================
    def build_formatted_text(self, text, symbol):
        if symbol == '':
            return text
        return text.replace(' ', f' {symbol} ')

    def _discord_wrappers(self, discord_format):
        if discord_format == 'bold':
            return '**', '**'
        if discord_format == 'spoiler':
            return '||', '||'
        if discord_format == 'code':
            return '```', '```'
        return '', ''

    def process_dynamic_vars(self, text, current_loop, enabled):
        if enabled:
            now_str = time.strftime('%H:%M:%S')
            text = text.replace('{num}', str(current_loop + 1))
            text = text.replace('{time}', now_str)
        return text

    def _char_delay(self, speed, human_typing, is_space=False):
        if not human_typing:
            return speed
        delay = max(0.005, speed * random.uniform(0.55, 1.65))
        if is_space and random.random() < 0.18:
            delay += random.uniform(0.05, 0.14)
        return delay

    def _maybe_simulate_typo(self, char, speed):
        if not self.enable_human_typo:
            return
        low = char.lower()
        if low not in ADJACENT_KEYS_MAP:
            return
        if random.randint(1, 100) <= int(self.human_typo_rate):
            wrong_char = random.choice(ADJACENT_KEYS_MAP[low])
            keyboard_controller.type(wrong_char)
            time.sleep(max(0.04, speed * random.uniform(1.2, 2.5)))
            keyboard_controller.press(Key.backspace)
            keyboard_controller.release(Key.backspace)
            time.sleep(max(0.03, speed * random.uniform(0.8, 1.5)))

    def _type_segment(
        self, text_to_type, speed, human_typing, symbol, check_active_fn, allow_typo=True
    ):
        for char in text_to_type:
            if not check_active_fn() or not self.is_locked_window_active():
                return False
            if char == ' ':
                formatted_space = ' ' if symbol == '' else f' {symbol} '
                for s_char in formatted_space:
                    if not check_active_fn() or not self.is_locked_window_active():
                        return False
                    keyboard_controller.type(s_char)
                    time.sleep(
                        self._char_delay(speed, human_typing, is_space=(s_char == ' '))
                    )
                    self.chars_typed += 1
            else:
                if allow_typo:
                    self._maybe_simulate_typo(char, speed)
                keyboard_controller.type(char)
                time.sleep(self._char_delay(speed, human_typing, is_space=False))
                self.chars_typed += 1
            elapsed = int(time.time() - self.start_time)
            mins, secs = divmod(elapsed, 60)
            self.update_stats_safe(
                f'📊 الحروف المسدرة: {self.chars_typed} | الوقت: {mins:02d}:{secs:02d}'
            )
        return True

    def _send_formatted_message(
        self, text_to_type, cfg, check_active_fn, source='loop'
    ):
        if not text_to_type or not check_active_fn():
            return False
        if not self.is_locked_window_active():
            return False

        effective_mention = self._pick_effective_mention(
            cfg['mention_text'], cfg['mention_presets']
        )
        symbol = cfg['symbol']
        wrap_pre, wrap_suf = self._discord_wrappers(cfg['discord_format'])

        if cfg['use_paste']:
            formatted_body = self.build_formatted_text(text_to_type, symbol)
            full_line = (
                f'{formatted_body} '
                if symbol == ''
                else f'{formatted_body} {symbol} '
            )
            if effective_mention:
                full_line += effective_mention
            full_line = f'{wrap_pre}{full_line}{wrap_suf}'

            saved_clip = None
            if self.enable_clipboard_restore:
                try:
                    saved_clip = pyperclip.paste()
                except Exception:
                    saved_clip = None

            pyperclip.copy(full_line)
            time.sleep(0.03)
            if not check_active_fn() or not self.is_locked_window_active():
                if saved_clip is not None:
                    try:
                        pyperclip.copy(saved_clip)
                    except Exception:
                        pass
                return False

            keyboard.send('ctrl+v')
            self.chars_typed += len(full_line)
            elapsed = int(time.time() - self.start_time)
            mins, secs = divmod(elapsed, 60)
            self.update_stats_safe(
                f'📊 الحروف المسدرة: {self.chars_typed} | الوقت: {mins:02d}:{secs:02d}'
            )
            time.sleep(cfg['paste_delay_ms'] / 1000.0)
            keyboard.press_and_release('enter')
            time.sleep(0.05)

            if saved_clip is not None:
                try:
                    pyperclip.copy(saved_clip)
                except Exception:
                    pass

            self._log_session_entry(full_line, source=source)
            return True
        else:
            speed = cfg['speed']
            human_typing = cfg['human_typing']

            if wrap_pre:
                if not self._type_segment(
                    wrap_pre, speed, human_typing, '', check_active_fn, allow_typo=False
                ):
                    return False

            if not self._type_segment(
                text_to_type, speed, human_typing, symbol, check_active_fn, allow_typo=True
            ):
                return False

            if not self._type_segment(
                ' ', speed, human_typing, symbol, check_active_fn, allow_typo=False
            ):
                return False

            if effective_mention:
                if not self._type_segment(
                    effective_mention, speed, human_typing, '', check_active_fn, allow_typo=False
                ):
                    return False

            if wrap_suf:
                if not self._type_segment(
                    wrap_suf, speed, human_typing, '', check_active_fn, allow_typo=False
                ):
                    return False

            if not check_active_fn() or not self.is_locked_window_active():
                return False

            keyboard.press_and_release('enter')
            time.sleep(0.05)
            self._log_session_entry(text_to_type, source=source)
            return True

    # ==================== اختصار ضغطة وحدة (One-Shot) ====================
    def run_oneshot_thread(self):
        if self.is_running or self.is_oneshot_running:
            return
        cfg = self._snapshot_runtime_settings()
        self.is_oneshot_running = True
        try:
            winsound.Beep(1500, 90)
        except Exception:
            pass
        threading.Thread(target=self._run_oneshot, args=(cfg,), daemon=True).start()

    def _run_oneshot(self, cfg):
        try:
            if not self.is_locked_window_active():
                self.update_stats_safe('🔒 ضغطة وحدة مرفوضة: أنت خارج النافذة المقفولة')
                return

            self.start_time = time.time()
            screen_mode = cfg['screen_mode']

            if screen_mode:
                if not self.screen_region_val:
                    self.update_stats_safe('⚠️ حدد منطقة النص من الإعدادات المتقدمة أولاً!')
                    self.update_ocr_preview_safe(
                        '⚠️ حدد منطقة النص على الشاشة أولاً!', '#f38ba8'
                    )
                    return
                text_to_type, used_eng, err = self.read_text_from_screen_region(
                    restore_focus=True
                )
                if not text_to_type:
                    self.update_stats_safe(f'❌ ضغطة وحدة OCR: {err}')
                    self.update_ocr_preview_safe(f'❌ ضغطة وحدة: {err}', '#f38ba8')
                    return
            else:
                raw_text = cfg['raw_text']
                lines = [ln.strip() for ln in raw_text.split('\n') if ln.strip()]
                text_to_type = (
                    random.choice(lines) if (cfg['randomize'] and lines) else raw_text
                )
                used_eng = 'النص'

            text_to_type = self.clean_input_text(
                text_to_type,
                cfg['clean_symbols'],
                cfg['clean_target'],
                from_screen=screen_mode,
            )
            text_to_type = self.apply_typo_fixes(
                text_to_type, cfg['enable_typo_fix'], cfg['typo_dict']
            )
            text_to_type = self.process_dynamic_vars(
                text_to_type, 0, cfg['enable_dynamic_vars']
            )
            text_to_type = self._prepare_unique_text(text_to_type)

            if not text_to_type:
                return

            if screen_mode:
                self.update_ocr_preview_safe(
                    f'⚡ [{used_eng}] إرسال فوري: {text_to_type}', '#a6e3a1'
                )
                if (
                    self.chat_point_val
                    and self.ocr_engine_val != 'النسخ التلقائي بالماوس (دقة 100%)'
                ):
                    mouse_click_at(self.chat_point_val['x'], self.chat_point_val['y'])
                    time.sleep(0.04)

            self._send_formatted_message(
                text_to_type,
                cfg,
                lambda: self.is_oneshot_running,
                source='oneshot',
            )
        finally:
            self.is_oneshot_running = False

    # ==================== التشغيل المستمر ====================
    def start_thread(self):
        if self.is_running:
            return
        cfg = self._snapshot_runtime_settings()
        multi_preset_mode = cfg['cycle_presets'] or cfg['random_presets']
        screen_mode = cfg['screen_mode']

        if not cfg['raw_text'] and not multi_preset_mode and not screen_mode:
            messagebox.showwarning(
                'تنبيه',
                'اكتب التسطير أو اختر حفظاً أو فعّل القراءة من الشاشة من الإعدادات المتقدمة!',
            )
            return

        if screen_mode and not self.screen_region_val:
            messagebox.showwarning(
                'تنبيه',
                'افتح الإعدادات المتقدمة -> قراءة الشاشة واضغط "🎯 تحديد منطقة النص" أولاً!',
            )
            return

        self.is_running = True
        try:
            winsound.Beep(1200, 150)
        except Exception:
            pass
        threading.Thread(target=self.run, args=(cfg,), daemon=True).start()

    def stop_typing(self):
        if self.is_running:
            self.is_running = False
            try:
                winsound.Beep(600, 150)
            except Exception:
                pass

    def run(self, cfg):
        if cfg['enable_countdown']:
            for _ in range(3):
                if not self.is_running:
                    return
                try:
                    winsound.Beep(800, 100)
                except Exception:
                    pass
                time.sleep(1)

        time.sleep(max(cfg['delay'], 0.15))
        self.chars_typed = 0
        self.start_time = time.time()

        mode = cfg['loop_mode']
        count = cfg['loop_count'] if mode == 'finite' else 1
        screen_mode = cfg['screen_mode']
        current_loop = 0
        burst_counter = 0
        consecutive_ocr_fails = 0

        non_empty_preset_keys = [
            k for k, v in cfg['presets'].items() if str(v).strip()
        ]
        preset_keys = non_empty_preset_keys or list(cfg['presets'].keys())
        preset_index = 0
        if cfg['cycle_presets'] and preset_keys:
            if cfg['selected_preset'] in preset_keys:
                preset_index = preset_keys.index(cfg['selected_preset'])

        random_preset_queue = []
        last_random_preset = None
        last_watch_img = None
        last_sent_screen_text = None
        paused_notice_shown = False
        lines = [line.strip() for line in cfg['raw_text'].split('\n') if line.strip()]

        while self.is_running:
            if cfg['enable_auto_timer']:
                elapsed_min = (time.time() - self.start_time) / 60.0
                if elapsed_min >= cfg['auto_timer_minutes']:
                    break

            if mode == 'finite' and current_loop >= count:
                break

            if not self.is_locked_window_active():
                if not paused_notice_shown:
                    self.update_stats_safe(
                        '⏸️ متوقف مؤقتاً (خارج النافذة المقفولة — ارجع لها ليكمل)'
                    )
                    paused_notice_shown = True
                time.sleep(0.25)
                continue
            paused_notice_shown = False

            used_eng = ''
            if screen_mode:
                watch_mode = cfg['watch_change_only']
                pre_img = None
                if watch_mode and HAS_PIL:
                    pre_img, _ = self.capture_region_image()
                    if (
                        pre_img is not None
                        and last_watch_img is not None
                        and not self._images_changed(pre_img, last_watch_img)
                    ):
                        time.sleep(0.25)
                        continue

                text_to_type, used_eng, ocr_err = self.read_text_from_screen_region(
                    restore_focus=True, pre_captured_img=pre_img
                )
                if not text_to_type:
                    consecutive_ocr_fails += 1
                    self.update_stats_safe(
                        f'⚠️ OCR لم يُقرأ نص ({consecutive_ocr_fails}): {ocr_err}'
                    )
                    self.update_ocr_preview_safe(
                        f'⚠️ لم يُقرأ نص ({consecutive_ocr_fails}): {ocr_err}', '#f38ba8'
                    )
                    if mode == 'finite' and consecutive_ocr_fails >= 3:
                        break
                    time.sleep(0.5)
                    continue
                consecutive_ocr_fails = 0
                if pre_img is not None:
                    last_watch_img = pre_img
            elif cfg['random_presets'] and preset_keys:
                if not random_preset_queue:
                    random_preset_queue = self._build_shuffled_preset_queue(
                        preset_keys, last_random_preset
                    )
                current_preset_name = random_preset_queue.pop(0)
                last_random_preset = current_preset_name
                text_to_type = cfg['presets'].get(current_preset_name, '').strip()
            elif cfg['cycle_presets'] and preset_keys:
                current_preset_name = preset_keys[preset_index]
                text_to_type = cfg['presets'].get(current_preset_name, '').strip()
                preset_index = (preset_index + 1) % len(preset_keys)
            elif cfg['randomize'] and lines:
                text_to_type = random.choice(lines)
            else:
                text_to_type = cfg['raw_text']

            text_to_type = self.clean_input_text(
                text_to_type,
                cfg['clean_symbols'],
                cfg['clean_target'],
                from_screen=screen_mode,
            )
            text_to_type = self.apply_typo_fixes(
                text_to_type, cfg['enable_typo_fix'], cfg['typo_dict']
            )

            if screen_mode and cfg['watch_change_only']:
                if text_to_type == last_sent_screen_text:
                    self.update_ocr_preview_safe(
                        f'👀 يراقب التغيير... (آخر جملة: {text_to_type})', '#89dceb'
                    )
                    time.sleep(0.25)
                    continue
                last_sent_screen_text = text_to_type

            text_to_type = self.process_dynamic_vars(
                text_to_type, current_loop, cfg['enable_dynamic_vars']
            )
            text_to_type = self._prepare_unique_text(text_to_type)

            if screen_mode and text_to_type:
                self.update_ocr_preview_safe(
                    f'✅ [{used_eng}] جاري كتابة: {text_to_type}', '#a6e3a1'
                )
                if (
                    self.chat_point_val
                    and self.ocr_engine_val != 'النسخ التلقائي بالماوس (دقة 100%)'
                ):
                    mouse_click_at(self.chat_point_val['x'], self.chat_point_val['y'])
                    time.sleep(0.04)

            sent = self._send_formatted_message(
                text_to_type,
                cfg,
                lambda: self.is_running,
                source='screen' if screen_mode else 'loop',
            )
            if not sent:
                continue

            current_loop += 1
            burst_counter += 1

            if self.enable_burst_mode and self.is_running:
                if burst_counter >= max(2, int(self.burst_size)):
                    burst_counter = 0
                    cd = max(0.5, float(self.burst_cooldown_sec)) * random.uniform(
                        0.85, 1.2
                    )
                    self.update_stats_safe(f'🔥 استراحة دفعة ({cd:.1f} ث)...')
                    end_t = time.time() + cd
                    while self.is_running and time.time() < end_t:
                        time.sleep(0.1)

            if cfg['enable_anti_spam'] and self.is_running:
                rnd_delay = random.uniform(cfg['anti_spam_min'], cfg['anti_spam_max'])
                end_t = time.time() + rnd_delay
                while self.is_running and time.time() < end_t:
                    time.sleep(0.05)

        self.root.after(0, self.stop_typing)


if __name__ == '__main__':
    root = tk.Tk()
    app = AutoTyperSpaceSymbol(root)
    root.mainloop()
