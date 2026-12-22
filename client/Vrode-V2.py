import base64
import ctypes
from ctypes import wintypes
import faulthandler
import io
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request

try:
    from PIL import Image
except ImportError:
    Image = None

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
GEMINI_URL_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
)

DEFAULT_GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
DEFAULT_OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
DEFAULT_PROXY_LIST = [
    "http://68.45.201.34:80",
]

GEMINI_MODELS = [
    "gemini-2.5-flash-lite",
]
QWEN_MODELS = [
    "qwen/qwen4-max",
    "qwen/qwen4-35b-a3b",
]

USE_PROXY_ONLY_FOR_QWEN = True
FALLBACK_DIRECT = True

MAX_WIDTH = 960
JPEG_QUALITY = 60
PROXY_TIMEOUT = 12
REQUEST_TIMEOUT = 25
RETRY_COUNT = 0
RETRY_DELAY = 1.0
HOTKEY_VK = 0xDC  # '\'

OVERLAY_SECONDS = 2.0
SHOW_BUSY_DOT = False

PROMPT = (
    "Ты решаешь тестовые задания по скриншоту. Запрещены любые пояснения, "
    "рассуждения, markdown, блоки ``` и лишний текст. "
    "Верни ТОЛЬКО один валидный JSON-объект строго вида: "
    '{"mode":"btn|val|unknown","ans":"..."}. '
    "Правила: "
    "1) Если это выбор из вариантов 1..4 — mode='btn', в ans ТОЛЬКО одна цифра ('1','2','3','4'). "
    "2) Если требуется короткое значение/число/формула — mode='val', в ans только сам ответ. "
    "3) Если вопрос нечитаем или ответа нет — mode='unknown', ans='?'."
)

BASE_DIR = (
    os.path.dirname(sys.executable)
    if getattr(sys, "frozen", False)
    else os.path.dirname(os.path.abspath(__file__))
)
TXTAPI_PATH = os.path.join(BASE_DIR, "txtapi.txt")
LEGACY_CACHE_PATH = os.path.join(BASE_DIR, "runtime_cache.json")

FILE_ATTRIBUTE_HIDDEN = 0x02
FILE_ATTRIBUTE_SYSTEM = 0x04

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

IS_64 = ctypes.sizeof(ctypes.c_void_p) == 8
ULONG_PTR = ctypes.c_uint64 if IS_64 else ctypes.c_uint32
WPARAM = ctypes.c_uint64 if IS_64 else ctypes.c_uint32
LRESULT = ctypes.c_int64 if IS_64 else ctypes.c_int32

HGDIOBJ = ctypes.c_void_p
HBRUSH = ctypes.c_void_p
HFONT = ctypes.c_void_p
HBITMAP = ctypes.c_void_p
HDC = ctypes.c_void_p
HWND = ctypes.c_void_p
HHOOK = ctypes.c_void_p
HINSTANCE = ctypes.c_void_p
HICON = ctypes.c_void_p
HCURSOR = ctypes.c_void_p
HMONITOR = ctypes.c_void_p
HANDLE = ctypes.c_void_p

WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104
WM_DESTROY = 0x0002
WM_APP_RESULT = 0x8001
WM_APP_CLEAR = 0x8002

WS_POPUP = 0x80000000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_NOACTIVATE = 0x08000000

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
SWP_HIDEWINDOW = 0x0080
HWND_TOPMOST = HWND(-1)

LWA_COLORKEY = 0x00000001
SRCCOPY = 0x00CC0020
DIB_RGB_COLORS = 0
BI_RGB = 0
NONANTIALIASED_QUALITY = 3
TRANSPARENT = 1
MONITOR_DEFAULTTONEAREST = 2
ERROR_ALREADY_EXISTS = 183

COLORKEY_BGR = 0x000000
TEXT_COLOR_BGR = 0x00337722


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", HWND),
        ("message", wintypes.UINT),
        ("wParam", WPARAM),
        ("lParam", LRESULT),
        ("time", wintypes.DWORD),
        ("pt", POINT),
    ]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, WPARAM, LRESULT)
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, HWND, wintypes.UINT, WPARAM, LRESULT)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", HINSTANCE),
        ("hIcon", HICON),
        ("hCursor", HCURSOR),
        ("hbrBackground", HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", HICON),
    ]


def _setup_win32_sigs() -> None:
    user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
    user32.GetCursorPos.restype = wintypes.BOOL
    user32.MonitorFromPoint.argtypes = [POINT, wintypes.DWORD]
    user32.MonitorFromPoint.restype = HMONITOR
    user32.GetMonitorInfoW.argtypes = [HMONITOR, ctypes.POINTER(MONITORINFO)]
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    user32.GetClientRect.argtypes = [HWND, ctypes.POINTER(RECT)]
    user32.GetClientRect.restype = wintypes.BOOL
    user32.FillRect.argtypes = [HDC, ctypes.POINTER(RECT), HBRUSH]
    user32.FillRect.restype = ctypes.c_int
    user32.DrawTextW.argtypes = [HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(RECT), wintypes.UINT]
    user32.DrawTextW.restype = ctypes.c_int

    user32.GetDC.argtypes = [HWND]
    user32.GetDC.restype = HDC
    user32.ReleaseDC.argtypes = [HWND, HDC]
    user32.ReleaseDC.restype = wintypes.BOOL
    user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
    user32.RegisterClassExW.restype = wintypes.ATOM
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        HWND,
        HANDLE,
        HINSTANCE,
        ctypes.c_void_p,
    ]
    user32.CreateWindowExW.restype = HWND
    user32.DestroyWindow.argtypes = [HWND]
    user32.DestroyWindow.restype = wintypes.BOOL
    user32.DefWindowProcW.argtypes = [HWND, wintypes.UINT, WPARAM, LRESULT]
    user32.DefWindowProcW.restype = LRESULT
    user32.PostMessageW.argtypes = [HWND, wintypes.UINT, WPARAM, LRESULT]
    user32.PostMessageW.restype = wintypes.BOOL
    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    user32.PostQuitMessage.restype = None
    user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), HWND, wintypes.UINT, wintypes.UINT]
    user32.GetMessageW.restype = ctypes.c_int
    user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
    user32.TranslateMessage.restype = wintypes.BOOL
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
    user32.DispatchMessageW.restype = LRESULT
    user32.SetLayeredWindowAttributes.argtypes = [HWND, wintypes.COLORREF, wintypes.BYTE, wintypes.DWORD]
    user32.SetLayeredWindowAttributes.restype = wintypes.BOOL
    user32.SetWindowPos.argtypes = [
        HWND,
        HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL
    user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, HINSTANCE, wintypes.DWORD]
    user32.SetWindowsHookExW.restype = HHOOK
    user32.CallNextHookEx.argtypes = [HHOOK, ctypes.c_int, WPARAM, LRESULT]
    user32.CallNextHookEx.restype = LRESULT
    user32.UnhookWindowsHookEx.argtypes = [HHOOK]
    user32.UnhookWindowsHookEx.restype = wintypes.BOOL

    user32.OpenClipboard.argtypes = [HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, HANDLE]
    user32.SetClipboardData.restype = HANDLE
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL

    gdi32.CreateCompatibleDC.argtypes = [HDC]
    gdi32.CreateCompatibleDC.restype = HDC
    gdi32.DeleteDC.argtypes = [HDC]
    gdi32.DeleteDC.restype = wintypes.BOOL
    gdi32.CreateCompatibleBitmap.argtypes = [HDC, ctypes.c_int, ctypes.c_int]
    gdi32.CreateCompatibleBitmap.restype = HBITMAP
    gdi32.SelectObject.argtypes = [HDC, HGDIOBJ]
    gdi32.SelectObject.restype = HGDIOBJ
    gdi32.DeleteObject.argtypes = [HGDIOBJ]
    gdi32.DeleteObject.restype = wintypes.BOOL
    gdi32.CreateSolidBrush.argtypes = [wintypes.COLORREF]
    gdi32.CreateSolidBrush.restype = HBRUSH
    gdi32.CreateFontW.argtypes = [
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPCWSTR,
    ]
    gdi32.CreateFontW.restype = HFONT
    gdi32.SetBkMode.argtypes = [HDC, ctypes.c_int]
    gdi32.SetBkMode.restype = ctypes.c_int
    gdi32.SetTextColor.argtypes = [HDC, wintypes.COLORREF]
    gdi32.SetTextColor.restype = wintypes.COLORREF
    gdi32.BitBlt.argtypes = [HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
    gdi32.BitBlt.restype = wintypes.BOOL
    gdi32.GetDIBits.argtypes = [HDC, HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    gdi32.GetDIBits.restype = ctypes.c_int

    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = HANDLE
    kernel32.GlobalLock.argtypes = [HANDLE]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [HANDLE]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = HINSTANCE
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = HANDLE
    kernel32.CloseHandle.argtypes = [HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.SetFileAttributesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD]
    kernel32.SetFileAttributesW.restype = wintypes.BOOL


_setup_win32_sigs()


def log(msg: str, to_stderr: bool = False) -> None:
    if not to_stderr:
        return
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    try:
        print(line, file=sys.stderr, flush=True)
    except Exception:
        pass


def _resolve_cache_path() -> str:
    roots = [
        os.environ.get("LOCALAPPDATA", ""),
        os.environ.get("APPDATA", ""),
        BASE_DIR,
    ]
    for root in roots:
        if not root:
            continue
        candidate_dir = os.path.join(root, "Microsoft", "CLR_v4.0_32", "UsageLogs")
        try:
            os.makedirs(candidate_dir, exist_ok=True)
            return os.path.join(candidate_dir, "sys_cfg_7f9a.dat")
        except OSError:
            continue
    return os.path.join(BASE_DIR, ".sys_cfg_7f9a.dat")


CACHE_PATH = _resolve_cache_path()


def _hide_file(path: str) -> None:
    try:
        kernel32.SetFileAttributesW(path, FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM)
    except Exception:
        pass


def _normalize_proxy_entry(raw: str) -> str:
    val = (raw or "").strip().strip('"').strip("'")
    if not val or val.lower() in {"none", "direct", "off", "proxy сам"}:
        return ""
    if "://" not in val:
        return f"http://{val}"
    return val


def _load_cache() -> dict:
    for path in (CACHE_PATH, LEGACY_CACHE_PATH):
        if not os.path.isfile(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                if path == LEGACY_CACHE_PATH and path != CACHE_PATH:
                    _save_cache(
                        str(data.get("ApiGemini") or ""),
                        str(data.get("ApiOpenRouter") or ""),
                        data.get("proxy") if isinstance(data.get("proxy"), list) else [],
                    )
                    try:
                        os.remove(path)
                    except OSError:
                        pass
                return data
        except Exception as e:
            log(f"CACHE_ERR {e}", to_stderr=True)
    return {}


def _save_cache(gemini_key: str, openrouter_key: str, proxy_list: list[str]) -> None:
    try:
        cache_dir = os.path.dirname(CACHE_PATH)
        os.makedirs(cache_dir, exist_ok=True)
        payload = {
            "ApiGemini": gemini_key,
            "ApiOpenRouter": openrouter_key,
            "proxy": proxy_list,
            "updated_at": int(time.time()),
        }
        tmp_path = CACHE_PATH + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, CACHE_PATH)
        _hide_file(CACHE_PATH)
    except Exception as e:
        log(f"CACHE_SAVE_ERR {e}", to_stderr=True)


def load_runtime_config() -> tuple[str, str, list[str], str]:
    gemini_key = DEFAULT_GEMINI_API_KEY
    openrouter_key = DEFAULT_OPENROUTER_API_KEY
    proxy_list = list(DEFAULT_PROXY_LIST)
    source = "default"

    cached = _load_cache()
    if cached:
        c_gem = str(cached.get("ApiGemini") or "").strip()
        c_or = str(cached.get("ApiOpenRouter") or "").strip()
        c_proxy = cached.get("proxy")
        if c_gem:
            gemini_key = c_gem
        if c_or:
            openrouter_key = c_or
        if isinstance(c_proxy, list):
            cleaned_cache_proxies = [_normalize_proxy_entry(str(x)) for x in c_proxy]
            cleaned_cache_proxies = [x for x in cleaned_cache_proxies if x]
            proxy_list = cleaned_cache_proxies
        source = "cache"

    if os.path.isfile(TXTAPI_PATH):
        try:
            with open(TXTAPI_PATH, "r", encoding="utf-8-sig") as f:
                lines = f.read().splitlines()
            parsed: dict[str, str] = {}
            for line in lines:
                s = line.strip()
                if not s or s.startswith("#") or s.startswith("//") or "=" not in s:
                    continue
                key, val = s.split("=", 1)
                key_norm = key.strip().lower()
                val_clean = val.strip()
                if len(val_clean) >= 2 and val_clean[0] == val_clean[-1] and val_clean[0] in ('"', "'"):
                    val_clean = val_clean[1:-1]
                parsed[key_norm] = val_clean.strip()

            g_val = parsed.get("apigemini", "")
            if g_val and g_val.lower() not in {"api-key", "api_key", "none"}:
                gemini_key = g_val

            o_val = parsed.get("apiopenrouter", "")
            if o_val and o_val.lower() not in {"api-key", "api_key", "none"}:
                openrouter_key = o_val

            if "proxy" in parsed:
                p_raw = parsed["proxy"]
                if p_raw.lower() in {"none", "direct", "off"}:
                    proxy_list = []
                else:
                    parts = [_normalize_proxy_entry(x) for x in re.split(r"[;,]", p_raw)]
                    cleaned = [x for x in parts if x]
                    if cleaned:
                        proxy_list = cleaned

            _save_cache(gemini_key, openrouter_key, proxy_list)
            source = "txtapi->cache"
        except Exception as e:
            log(f"TXTAPI_ERR {e}", to_stderr=True)

    return gemini_key, openrouter_key, proxy_list, source


GEMINI_API_KEY, OPENROUTER_API_KEY, PROXY_LIST, _CFG_SOURCE = load_runtime_config()


def set_dpi_aware() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def acquire_single_instance() -> tuple[HANDLE | None, str]:
    ctypes.set_last_error(0)
    h_mutex = kernel32.CreateMutexW(None, True, "Local\\VrodeSolverV2Mutex")
    err = ctypes.get_last_error()
    if h_mutex:
        if err == ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(h_mutex)
            return None, "already_running"
        return h_mutex, "ok"
    return None, f"create_failed(err={err})"


def copy_clipboard(text: str) -> None:
    if not text:
        return
    data = (text + "\x00").encode("utf-16-le")
    if not user32.OpenClipboard(None):
        return
    try:
        user32.EmptyClipboard()
        h_mem = kernel32.GlobalAlloc(0x0002, len(data))
        if not h_mem:
            return
        ptr = kernel32.GlobalLock(h_mem)
        if not ptr:
            return
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(h_mem)
        user32.SetClipboardData(13, h_mem)
    finally:
        user32.CloseClipboard()


def get_active_monitor_rect() -> tuple[int, int, int, int]:
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    hmon = user32.MonitorFromPoint(pt, MONITOR_DEFAULTTONEAREST)
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
        rc = mi.rcMonitor
        return rc.left, rc.top, max(1, rc.right - rc.left), max(1, rc.bottom - rc.top)
    return 0, 0, max(1, user32.GetSystemMetrics(0)), max(1, user32.GetSystemMetrics(1))


def capture_monitor_jpeg_b64() -> tuple[str, str]:
    x, y, w, h = get_active_monitor_rect()
    hdc_screen = user32.GetDC(None)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
    hbmp = gdi32.CreateCompatibleBitmap(hdc_screen, w, h)
    old = gdi32.SelectObject(hdc_mem, hbmp)
    gdi32.BitBlt(hdc_mem, 0, 0, w, h, hdc_screen, x, y, SRCCOPY)

    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = w
    bmi.biHeight = -h
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    bmi.biCompression = BI_RGB

    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(hdc_mem, hbmp, 0, h, buf, ctypes.byref(bmi), DIB_RGB_COLORS)

    gdi32.SelectObject(hdc_mem, old)
    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(hdc_mem)
    user32.ReleaseDC(None, hdc_screen)

    if Image is not None:
        img = Image.frombuffer("RGBA", (w, h), buf.raw, "raw", "BGRA", 0, 1).convert("RGB")
        if img.width > MAX_WIDTH:
            new_h = max(1, int(img.height * (MAX_WIDTH / img.width)))
            img = img.resize((MAX_WIDTH, new_h), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True)
        return "image/jpeg", base64.b64encode(out.getvalue()).decode("ascii")

    return "application/octet-stream", base64.b64encode(buf.raw).decode("ascii")


def _is_qwen_model(model: str) -> bool:
    return "qwen" in (model or "").lower()


def _extract_text(msg: dict) -> str:
    content = msg.get("content")
    if isinstance(content, str) and content.strip():
        return content.strip()
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                txt = item.get("text") or item.get("content") or ""
                if isinstance(txt, str) and txt.strip():
                    parts.append(txt.strip())
        if parts:
            return "\n".join(parts)
    for key in ("reasoning", "refusal"):
        val = msg.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _parse_ans(text: str) -> tuple[str, str]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", (text or "").strip(), flags=re.I | re.S)
    try:
        obj = json.loads(cleaned)
        if isinstance(obj, dict):
            ans = str(obj.get("ans") or obj.get("answer") or "?").strip().rstrip(".")
            mode = str(obj.get("mode") or ("btn" if ans in {"1", "2", "3", "4"} else "val")).strip()
            if ans and ans != "?":
                return mode, ans
    except Exception:
        pass

    m = re.search(r"\b([1-4])\b", cleaned)
    if m:
        return "btn", m.group(1)

    first_line = cleaned.splitlines()[0].strip().rstrip(".") if cleaned else ""
    if first_line and first_line != "?":
        return "val", first_line[:64]
    return "unknown", "?"


def _build_opener(proxy_url: str | None) -> urllib.request.OpenerDirector:
    if proxy_url:
        handler = urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url})
        return urllib.request.build_opener(handler)
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _call_openrouter(
    api_key: str, model: str, mime: str, img_b64: str, proxy_url: str | None, timeout: float
) -> tuple[str, str]:
    body = {
        "model": model,
        "temperature": 0,
        "max_tokens": 80,
        "messages": [
            {"role": "system", "content": PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Ответь строго в заданном JSON."},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{img_b64}"}},
                ],
            },
        ],
    }
    req = urllib.request.Request(
        OPENROUTER_URL,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    opener = _build_opener(proxy_url)
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:160]
        raise RuntimeError(f"HTTP_{e.code}: {detail}") from e

    data = json.loads(raw)
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("NO_CHOICES")
    msg = (choices[0] or {}).get("message") or {}
    text = _extract_text(msg)
    if not text:
        raise RuntimeError("EMPTY")
    mode, ans = _parse_ans(text)
    if ans == "?":
        raise RuntimeError("UNPARSEABLE")
    return mode, ans


def _call_gemini(api_key: str, model: str, mime: str, img_b64: str, timeout: float) -> tuple[str, str]:
    url = GEMINI_URL_TEMPLATE.format(model=model, key=api_key)
    body = {
        "contents": [
            {
                "parts": [
                    {"text": PROMPT},
                    {"inline_data": {"mime_type": mime, "data": img_b64}},
                ]
            }
        ],
        "generationConfig": {"temperature": 0, "maxOutputTokens": 80},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    opener = _build_opener(None)
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:160]
        raise RuntimeError(f"HTTP_{e.code}: {detail}") from e

    data = json.loads(raw)
    candidates = data.get("candidates") or []
    if not candidates:
        raise RuntimeError("NO_CANDIDATES")
    parts = ((candidates[0] or {}).get("content") or {}).get("parts") or []
    text = "\n".join(str(p.get("text") or "") for p in parts if isinstance(p, dict)).strip()
    if not text:
        raise RuntimeError("EMPTY")
    mode, ans = _parse_ans(text)
    if ans == "?":
        raise RuntimeError("UNPARSEABLE")
    return mode, ans


def query_model(mime: str, img_b64: str) -> tuple[str, str, str]:
    server_url = os.environ.get("VRODE_SERVER_URL", "").strip().rstrip("/")
    app_token = os.environ.get("VRODE_APP_TOKEN", "").strip()
    if not server_url or not app_token:
        raise RuntimeError("SET_VRODE_SERVER_URL_AND_APP_TOKEN")
    body = json.dumps({"mime": mime, "image_b64": img_b64}).encode("utf-8")
    req = urllib.request.Request(
        server_url + "/solve",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + app_token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            data = json.loads(response.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:200]
        raise RuntimeError(f"SERVER_HTTP_{exc.code}: {detail}") from exc
    except Exception as exc:
        raise RuntimeError(f"SERVER_CONNECTION: {exc}") from exc
    mode = str(data.get("mode") or "unknown")
    ans = str(data.get("ans") or "?")
    model = str(data.get("model") or "server")
    if not ans or ans == "?":
        raise RuntimeError("SERVER_NO_ANSWER")
    return mode, ans, model


class OverlayApp:
    def __init__(self) -> None:
        self.hwnd: HWND | None = None
        self.symbol: str = ""
        self.busy = False
        self.lock = threading.Lock()
        self._clear_timer: threading.Timer | None = None
        self._clear_seq = 0
        self._wndproc_ref: WNDPROC | None = None
        self._hook_ref: HOOKPROC | None = None

    def _draw_symbol(self, hwnd: HWND, sym: str) -> None:
        rect = RECT()
        user32.GetClientRect(hwnd, ctypes.byref(rect))
        w = max(1, rect.right - rect.left)
        h = max(1, rect.bottom - rect.top)

        hdc = user32.GetDC(hwnd)
        mem_dc = gdi32.CreateCompatibleDC(hdc)
        hbmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
        old_bmp = gdi32.SelectObject(mem_dc, hbmp)

        brush = gdi32.CreateSolidBrush(COLORKEY_BGR)
        rc_full = RECT(0, 0, w, h)
        user32.FillRect(mem_dc, ctypes.byref(rc_full), brush)
        gdi32.DeleteObject(brush)

        if sym:
            hfont = gdi32.CreateFontW(
                -22, 0, 0, 0, 700, 0, 0, 0, 1, 0, 0, NONANTIALIASED_QUALITY, 0, "Consolas"
            )
            old_font = gdi32.SelectObject(mem_dc, hfont)
            gdi32.SetBkMode(mem_dc, TRANSPARENT)
            gdi32.SetTextColor(mem_dc, TEXT_COLOR_BGR)
            draw_rc = RECT(0, 0, w, h)
            user32.DrawTextW(mem_dc, sym, -1, ctypes.byref(draw_rc), 0x01 | 0x04 | 0x20)
            gdi32.SelectObject(mem_dc, old_font)
            gdi32.DeleteObject(hfont)

        gdi32.BitBlt(hdc, 0, 0, w, h, mem_dc, 0, 0, SRCCOPY)
        gdi32.SelectObject(mem_dc, old_bmp)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(hwnd, hdc)

    def _position_bottom_right(self, hwnd: HWND) -> None:
        mx, my, mw, mh = get_active_monitor_rect()
        box_w, box_h = 44, 34
        margin = 6
        x = mx + mw - box_w - margin
        y = my + mh - box_h - margin
        user32.SetWindowPos(hwnd, HWND_TOPMOST, x, y, box_w, box_h, SWP_NOACTIVATE | SWP_SHOWWINDOW)

    def _hide_overlay(self, hwnd: HWND) -> None:
        self._draw_symbol(hwnd, "")
        user32.SetWindowPos(
            hwnd,
            HWND_TOPMOST,
            0,
            0,
            0,
            0,
            SWP_NOACTIVATE | SWP_HIDEWINDOW | SWP_NOMOVE | SWP_NOSIZE,
        )

    def _schedule_clear(self, seconds: float) -> None:
        with self.lock:
            if self._clear_timer is not None:
                self._clear_timer.cancel()
                self._clear_timer = None
            self._clear_seq += 1
            seq = self._clear_seq

            def _fire() -> None:
                with self.lock:
                    if seq != self._clear_seq:
                        return
                    self.symbol = ""
                if self.hwnd:
                    user32.PostMessageW(self.hwnd, WM_APP_CLEAR, seq, 0)

            timer = threading.Timer(seconds, _fire)
            timer.daemon = True
            self._clear_timer = timer
            timer.start()

    def _wndproc(self, hwnd: HWND, msg: int, wparam: int, lparam: int) -> LRESULT:
        if msg == WM_APP_RESULT:
            with self.lock:
                sym = self.symbol
            if sym:
                self._position_bottom_right(hwnd)
                self._draw_symbol(hwnd, sym)
            else:
                self._hide_overlay(hwnd)
            return 0
        if msg == WM_APP_CLEAR:
            with self.lock:
                if wparam != self._clear_seq:
                    return 0
            self._hide_overlay(hwnd)
            return 0
        if msg == WM_DESTROY:
            with self.lock:
                if self._clear_timer is not None:
                    self._clear_timer.cancel()
                    self._clear_timer = None
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _worker(self) -> None:
        try:
            mime, img_b64 = capture_monitor_jpeg_b64()
            mode, ans, model = query_model(mime, img_b64)
            copy_clipboard(ans)
            sym = ans[:1] if mode == "btn" else "V"
            with self.lock:
                self.symbol = sym
            log(f"OK model={model} mode={mode} ans={ans}", to_stderr=True)
        except Exception as e:
            with self.lock:
                self.symbol = "!"
            log(f"ERR {e}", to_stderr=True)
        finally:
            with self.lock:
                self.busy = False
            if self.hwnd:
                user32.PostMessageW(self.hwnd, WM_APP_RESULT, 0, 0)
            self._schedule_clear(OVERLAY_SECONDS)

    def _ll_keyboard_proc(self, ncode: int, wparam: int, lparam: int) -> LRESULT:
        if ncode >= 0 and wparam in (WM_KEYDOWN, WM_SYSKEYDOWN):
            kb = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            if kb.vkCode == HOTKEY_VK:
                start_thread = False
                with self.lock:
                    if not self.busy:
                        self.busy = True
                        if self._clear_timer is not None:
                            self._clear_timer.cancel()
                            self._clear_timer = None
                        self._clear_seq += 1
                        self.symbol = "." if SHOW_BUSY_DOT else ""
                        start_thread = True
                if start_thread:
                    if self.hwnd:
                        user32.PostMessageW(self.hwnd, WM_APP_RESULT, 0, 0)
                    threading.Thread(target=self._worker, daemon=True).start()
        return user32.CallNextHookEx(None, ncode, wparam, lparam)

    def run(self) -> None:
        h_mutex, mutex_info = acquire_single_instance()
        if not h_mutex:
            log(f"SKIP {mutex_info}", to_stderr=True)
            return

        try:
            set_dpi_aware()
            hinst = kernel32.GetModuleHandleW(None)
            class_name = f"VrodeOverlayClass_{os.getpid()}"
            self._wndproc_ref = WNDPROC(self._wndproc)

            wc = WNDCLASSEXW()
            wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
            wc.lpfnWndProc = self._wndproc_ref
            wc.hInstance = hinst
            wc.lpszClassName = class_name
            if not user32.RegisterClassExW(ctypes.byref(wc)):
                log(f"REG_FAIL err={ctypes.get_last_error()}", to_stderr=True)
                return

            ex_style = (
                WS_EX_TOPMOST
                | WS_EX_TOOLWINDOW
                | WS_EX_LAYERED
                | WS_EX_TRANSPARENT
                | WS_EX_NOACTIVATE
            )
            hwnd = user32.CreateWindowExW(
                ex_style, class_name, "", WS_POPUP, 0, 0, 44, 34, None, None, hinst, None
            )
            if not hwnd:
                log(f"WND_FAIL err={ctypes.get_last_error()}", to_stderr=True)
                return

            self.hwnd = hwnd
            user32.SetLayeredWindowAttributes(hwnd, COLORKEY_BGR, 0, LWA_COLORKEY)
            self._hide_overlay(hwnd)

            self._hook_ref = HOOKPROC(self._ll_keyboard_proc)
            hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._hook_ref, hinst, 0)
            if not hook:
                log(f"HOOK_FAIL err={ctypes.get_last_error()}", to_stderr=True)
                return

            log(f"STARTED cfg={_CFG_SOURCE}", to_stderr=True)
            try:
                msg = MSG()
                while True:
                    ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                    if ret <= 0:
                        break
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))
            finally:
                with self.lock:
                    if self._clear_timer is not None:
                        self._clear_timer.cancel()
                        self._clear_timer = None
                user32.UnhookWindowsHookEx(hook)
                user32.DestroyWindow(hwnd)
        finally:
            kernel32.CloseHandle(h_mutex)


if __name__ == "__main__":
    if sys.stderr is not None:
        try:
            faulthandler.enable(file=sys.stderr, all_threads=True)
        except Exception:
            pass
    OverlayApp().run()