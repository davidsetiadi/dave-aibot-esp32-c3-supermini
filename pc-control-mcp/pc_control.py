"""
PC Control MCP Server untuk Xiaozhi (Windows).

Tool yang disediakan untuk AI:
- Volume: get_volume, set_volume, change_volume, mute
- Musik / media: media_control, play_youtube
- Browser: open_website, search_google, browser_action
- Aplikasi: open_app, close_app
- Sistem: lock_screen, get_pc_status

Dijalankan lewat mcp_pipe.py (jangan print ke stdout; stdout dipakai protokol MCP).
"""

import ctypes
import json
import logging
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime
from typing import Literal, Optional

try:  # mcp 2.x: FastMCP diganti nama menjadi MCPServer
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP

logging.basicConfig(stream=sys.stderr, level=logging.INFO,
                    format="%(asctime)s [pc_control] %(message)s")
log = logging.getLogger("pc_control")

mcp = FastMCP("PC Control")

IS_WINDOWS = sys.platform == "win32"
CREATE_NO_WINDOW = 0x08000000

# ---------------------------------------------------------------------------
# Keyboard helper (tombol media & hotkey) via WinAPI keybd_event
# ---------------------------------------------------------------------------
KEYEVENTF_KEYUP = 0x0002
VK = {
    "volume_mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF,
    "next": 0xB0, "previous": 0xB1, "stop": 0xB2, "play_pause": 0xB3,
    "ctrl": 0x11, "shift": 0x10, "alt": 0x12, "tab": 0x09,
    "left": 0x25, "right": 0x27, "f5": 0x74, "f11": 0x7A,
    "t": 0x54, "w": 0x57,
}


def _press(vk: int, times: int = 1) -> None:
    user32 = ctypes.windll.user32
    for _ in range(times):
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)


def _hotkey(*keys: str) -> None:
    user32 = ctypes.windll.user32
    codes = [VK[k] for k in keys]
    for c in codes:
        user32.keybd_event(c, 0, 0, 0)
        time.sleep(0.01)
    for c in reversed(codes):
        user32.keybd_event(c, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.01)


# ---------------------------------------------------------------------------
# Volume (pycaw, dengan fallback tombol volume bila pycaw tidak tersedia)
# ---------------------------------------------------------------------------
def _endpoint_volume():
    """Kembalikan objek IAudioEndpointVolume speaker default, atau None."""
    try:
        from ctypes import POINTER, cast

        import comtypes
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

        try:
            comtypes.CoInitialize()
        except OSError:
            pass
        speakers = AudioUtilities.GetSpeakers()
        # pycaw versi baru punya properti EndpointVolume, versi lama pakai Activate().
        ep = getattr(speakers, "EndpointVolume", None)
        if ep is not None:
            return ep
        interface = speakers.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return cast(interface, POINTER(IAudioEndpointVolume))
    except Exception as exc:  # noqa: BLE001
        log.warning("pycaw tidak tersedia/gagal: %s", exc)
        return None


def _get_volume() -> Optional[int]:
    ep = _endpoint_volume()
    if ep is None:
        return None
    return int(round(ep.GetMasterVolumeLevelScalar() * 100))


def _set_volume(level: int) -> int:
    level = max(0, min(100, int(level)))
    ep = _endpoint_volume()
    if ep is not None:
        ep.SetMasterVolumeLevelScalar(level / 100.0, None)
        if level > 0:
            ep.SetMute(0, None)
        return level
    # Fallback: tiap tekan tombol volume = 2%
    _press(VK["volume_down"], 50)
    _press(VK["volume_up"], level // 2)
    return level


@mcp.tool()
def get_volume() -> dict:
    """Cek volume suara PC saat ini (0-100) dan status mute."""
    ep = _endpoint_volume()
    if ep is None:
        return {"success": False, "error": "Volume tidak bisa dibaca (pycaw belum terpasang)."}
    return {"success": True,
            "volume": int(round(ep.GetMasterVolumeLevelScalar() * 100)),
            "muted": bool(ep.GetMute())}


@mcp.tool()
def set_volume(level: int) -> dict:
    """Atur volume suara PC ke nilai tertentu 0-100. Contoh: 'volume komputer 50 persen'."""
    new_level = _set_volume(level)
    return {"success": True, "volume": new_level}


@mcp.tool()
def change_volume(step: int) -> dict:
    """Naikkan/turunkan volume PC relatif. step positif = naik, negatif = turun.
    Contoh: 'besarkan suara komputer' -> step=10, 'kecilkan sedikit' -> step=-10."""
    current = _get_volume()
    if current is None:
        key = VK["volume_up"] if step > 0 else VK["volume_down"]
        _press(key, max(1, abs(int(step)) // 2))
        return {"success": True, "note": "Volume diubah lewat tombol media."}
    return {"success": True, "volume": _set_volume(current + int(step))}


@mcp.tool()
def mute(on: Optional[bool] = None) -> dict:
    """Mute / unmute suara PC. on=true untuk mute, on=false untuk unmute, kosong untuk toggle."""
    ep = _endpoint_volume()
    if ep is None:
        _press(VK["volume_mute"])
        return {"success": True, "note": "Mute di-toggle lewat tombol media."}
    state = (not bool(ep.GetMute())) if on is None else bool(on)
    ep.SetMute(1 if state else 0, None)
    return {"success": True, "muted": state}


# ---------------------------------------------------------------------------
# Media / musik
# ---------------------------------------------------------------------------
@mcp.tool()
def media_control(action: Literal["play_pause", "next", "previous", "stop"]) -> dict:
    """Kontrol pemutar musik/video yang sedang aktif di PC (YouTube, Spotify, dll).
    play_pause = putar/jeda, next = lagu berikutnya, previous = lagu sebelumnya, stop = berhenti."""
    _press(VK[action])
    return {"success": True, "action": action}


def _first_youtube_video(query: str) -> Optional[str]:
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query)
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
    })
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            html = resp.read().decode("utf-8", "ignore")
        match = re.search(r'"videoId":"([\w-]{11})"', html)
        return match.group(1) if match else None
    except Exception as exc:  # noqa: BLE001
        log.warning("Pencarian YouTube gagal: %s", exc)
        return None


@mcp.tool()
def play_youtube(query: str) -> dict:
    """Putar lagu/video di YouTube pada browser PC. query = judul lagu, penyanyi, atau topik.
    Contoh: 'putar lagu Tulus Hati-Hati di Jalan di komputer'."""
    video_id = _first_youtube_video(query)
    if video_id:
        url = f"https://www.youtube.com/watch?v={video_id}"
        webbrowser.open(url)
        return {"success": True, "opened": url}
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query)
    webbrowser.open(url)
    return {"success": True, "opened": url, "note": "Membuka halaman hasil pencarian."}


# ---------------------------------------------------------------------------
# Browser
# ---------------------------------------------------------------------------
@mcp.tool()
def open_website(url: str) -> dict:
    """Buka website di browser PC. Boleh nama domain saja, misal 'tokopedia.com'."""
    url = url.strip()
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    webbrowser.open(url)
    return {"success": True, "opened": url}


@mcp.tool()
def search_google(query: str) -> dict:
    """Cari sesuatu di Google dan tampilkan hasilnya di browser PC."""
    url = "https://www.google.com/search?q=" + urllib.parse.quote_plus(query)
    webbrowser.open(url)
    return {"success": True, "opened": url}


@mcp.tool()
def browser_action(action: Literal["new_tab", "close_tab", "next_tab", "previous_tab",
                                   "refresh", "back", "forward", "fullscreen"]) -> dict:
    """Kontrol jendela browser yang sedang aktif di PC: tab baru, tutup tab, pindah tab,
    refresh, kembali, maju, atau layar penuh."""
    combos = {
        "new_tab": ("ctrl", "t"),
        "close_tab": ("ctrl", "w"),
        "next_tab": ("ctrl", "tab"),
        "previous_tab": ("ctrl", "shift", "tab"),
        "refresh": ("f5",),
        "back": ("alt", "left"),
        "forward": ("alt", "right"),
        "fullscreen": ("f11",),
    }
    _hotkey(*combos[action])
    return {"success": True, "action": action}


# ---------------------------------------------------------------------------
# Aplikasi (whitelist supaya aman)
# ---------------------------------------------------------------------------
# nama: (perintah untuk membuka, nama proses untuk ditutup / None = tidak boleh ditutup)
APPS = {
    "chrome": ("chrome", "chrome.exe"),
    "edge": ("msedge", "msedge.exe"),
    "firefox": ("firefox", "firefox.exe"),
    "notepad": ("notepad", "notepad.exe"),
    "calculator": ("calc", "CalculatorApp.exe"),
    "file explorer": ("explorer", None),
    "spotify": ("spotify:", "Spotify.exe"),
    "vscode": ("code", "Code.exe"),
    "word": ("winword", "WINWORD.EXE"),
    "excel": ("excel", "EXCEL.EXE"),
    "powerpoint": ("powerpnt", "POWERPNT.EXE"),
    "task manager": ("taskmgr", None),
    "settings": ("ms-settings:", None),
}
ALIASES = {
    "googlechrome": "chrome", "browser": "chrome", "microsoftedge": "edge",
    "kalkulator": "calculator", "calc": "calculator",
    "explorer": "file explorer", "filemanager": "file explorer", "folder": "file explorer",
    "visualstudiocode": "vscode", "code": "vscode",
    "microsoftword": "word", "msword": "word", "microsoftexcel": "excel", "msexcel": "excel",
    "ppt": "powerpoint", "microsoftpowerpoint": "powerpoint", "mspowerpoint": "powerpoint",
    "pengaturan": "settings", "taskmanager": "task manager",
}
# Aplikasi bawaan Windows / URI yang dibuka langsung lewat perintah start.
DIRECT_START = {"notepad", "calculator", "file explorer", "spotify", "task manager", "settings"}
# Nama yang dicari di Start Menu / daftar aplikasi Windows (urut prioritas).
SEARCH_NAMES = {
    "chrome": ["Google Chrome"],
    "edge": ["Microsoft Edge"],
    "vscode": ["Visual Studio Code"],
    "powerpoint": ["PowerPoint", "WPS Presentation", "WPS Office"],
    "word": ["Word", "WPS Writer", "WPS Office"],
    "excel": ["Excel", "WPS Spreadsheets", "WPS Office"],
}
OFFICE_EXE = {"powerpoint": "POWERPNT.EXE", "word": "WINWORD.EXE", "excel": "EXCEL.EXE"}


def _norm(text: str) -> str:
    """'Power Point' -> 'powerpoint', 'VS-Code' -> 'vscode'."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _resolve_app(name: str) -> Optional[str]:
    key = _norm(name)
    key = ALIASES.get(key, key)
    for app, (target, process) in APPS.items():
        # Cocokkan nama aplikasi, perintah (powerpnt, winword) atau nama proses (POWERPNT.EXE).
        candidates = {_norm(app), _norm(target)}
        if process:
            candidates.add(_norm(process))
            candidates.add(_norm(os.path.splitext(process)[0]))
        if key in candidates:
            return app
    return None


def _start_menu_dirs():
    for base in (os.environ.get("ProgramData"), os.environ.get("APPDATA")):
        if base:
            path = os.path.join(base, "Microsoft", "Windows", "Start Menu", "Programs")
            if os.path.isdir(path):
                yield path


def _find_shortcut(name: str) -> Optional[str]:
    """Cari shortcut (.lnk) di Start Menu yang namanya paling cocok."""
    query = _norm(name)
    if not query:
        return None
    best, best_score = None, 0
    for root_dir in _start_menu_dirs():
        for root, _dirs, files in os.walk(root_dir):
            for f in files:
                if not f.lower().endswith((".lnk", ".url")):
                    continue
                stem = _norm(os.path.splitext(f)[0])
                if not stem or "uninstall" in stem:
                    continue
                if stem == query:
                    score = 3
                elif stem.startswith(query):
                    score = 2
                elif query in stem:
                    score = 1
                else:
                    continue
                if score > best_score or (score == best_score and best and len(f) < len(os.path.basename(best))):
                    best, best_score = os.path.join(root, f), score
    return best


def _cmd_start(target: str) -> bool:
    proc = subprocess.run(["cmd", "/c", "start", "", target], capture_output=True,
                          creationflags=CREATE_NO_WINDOW)
    return proc.returncode == 0


def _score(candidate: str, query: str) -> int:
    stem = _norm(candidate)
    if not stem or not query or "uninstall" in stem:
        return 0
    if stem == query:
        return 3
    if stem.startswith(query):
        return 2
    if query in stem:
        return 1
    return 0


_start_apps_cache = {"time": 0.0, "apps": []}


def _start_apps() -> list:
    """Daftar aplikasi Windows (termasuk aplikasi Microsoft Store) via Get-StartApps."""
    if time.time() - _start_apps_cache["time"] < 300 and _start_apps_cache["apps"]:
        return _start_apps_cache["apps"]
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
             "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress"],
            capture_output=True, timeout=20, creationflags=CREATE_NO_WINDOW)
        data = json.loads(proc.stdout.decode("utf-8", "ignore") or "[]")
        if isinstance(data, dict):
            data = [data]
        apps = [(d.get("Name") or "", d.get("AppID") or "") for d in data]
        _start_apps_cache.update(time=time.time(), apps=apps)
        log.info("Get-StartApps: %d aplikasi ditemukan", len(apps))
        return apps
    except Exception as exc:  # noqa: BLE001
        log.warning("Get-StartApps gagal: %s", exc)
        return []


def _find_start_app(name: str):
    query = _norm(name)
    best, best_score = None, 0
    for app_name, app_id in _start_apps():
        sc = _score(app_name, query)
        if sc > best_score or (sc == best_score and best and len(app_name) < len(best[0])):
            best, best_score = (app_name, app_id), sc
    return best if best_score else None


def _find_exe(key: Optional[str]) -> Optional[str]:
    """Cari exe lewat registry App Paths dan folder instalasi Office."""
    exe = OFFICE_EXE.get(key or "")
    if key and not exe and APPS.get(key, (None, None))[1]:
        exe = APPS[key][1]
    if not exe:
        return None
    try:
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\" + exe) as k:
                    path = winreg.QueryValue(k, None)
                    if path and os.path.isfile(path.strip('"')):
                        return path.strip('"')
            except OSError:
                pass
    except ImportError:
        pass
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if not base:
            continue
        for sub in ("root\\Office16", "root\\Office15", "Office16", "Office15", "Office14"):
            path = os.path.join(base, "Microsoft Office", sub, exe)
            if os.path.isfile(path):
                return path
    return None


@mcp.tool()
def open_app(name: str) -> dict:
    """Buka aplikasi apa pun yang terpasang di PC, misalnya PowerPoint, Word, Excel, Chrome,
    Spotify, VS Code, Zoom, WhatsApp, kalkulator, notepad. Kirim nama aplikasinya (bukan nama file)."""
    key = _resolve_app(name)
    log.info("open_app: name=%r -> key=%r", name, key)
    # 1) Aplikasi bawaan Windows / URI
    if key in DIRECT_START and _cmd_start(APPS[key][0]):
        return {"success": True, "opened": key}
    queries = SEARCH_NAMES.get(key, []) + ([key] if key else []) + [name]
    # 2) Untuk tiap nama: shortcut Start Menu, lalu daftar aplikasi Windows (termasuk Store)
    for q in queries:
        shortcut = _find_shortcut(q)
        if shortcut:
            os.startfile(shortcut)
            log.info("open_app: buka shortcut %s", shortcut)
            return {"success": True, "opened": os.path.splitext(os.path.basename(shortcut))[0]}
        found = _find_start_app(q)
        if found:
            subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + found[1]])
            log.info("open_app: buka aplikasi %s (%s)", found[0], found[1])
            return {"success": True, "opened": found[0]}
    # 4) Lokasi exe (registry / folder Office)
    exe = _find_exe(key)
    if exe:
        subprocess.Popen([exe])
        log.info("open_app: buka exe %s", exe)
        return {"success": True, "opened": os.path.basename(exe)}
    log.warning("open_app: '%s' tidak ditemukan", name)
    return {"success": False, "error": f"Aplikasi '{name}' tidak ditemukan di PC ini."}


@mcp.tool()
def list_apps(keyword: str = "") -> dict:
    """Tampilkan daftar aplikasi yang terpasang di PC (bisa difilter kata kunci)."""
    query = _norm(keyword)
    names = sorted({n for n, _ in _start_apps() if not query or query in _norm(n)})
    return {"success": True, "count": len(names), "apps": names[:80]}


@mcp.tool()
def close_app(name: str) -> dict:
    """Tutup aplikasi di PC. Pilihan: chrome, edge, firefox, notepad, calculator,
    spotify, vscode, word, excel, powerpoint."""
    key = _resolve_app(name)
    if key is None or APPS[key][1] is None:
        return {"success": False, "error": f"Aplikasi '{name}' tidak bisa ditutup lewat suara."}
    proc = subprocess.run(["taskkill", "/IM", APPS[key][1]], capture_output=True, text=True,
                          creationflags=CREATE_NO_WINDOW)
    ok = proc.returncode == 0
    return {"success": ok, "closed": key if ok else None,
            "detail": (proc.stdout or proc.stderr).strip()}


# ---------------------------------------------------------------------------
# Sistem
# ---------------------------------------------------------------------------
@mcp.tool()
def lock_screen() -> dict:
    """Kunci layar PC (Windows + L)."""
    ctypes.windll.user32.LockWorkStation()
    return {"success": True}


class _PowerStatus(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte),
                ("BatteryLifePercent", ctypes.c_byte), ("SystemStatusFlag", ctypes.c_byte),
                ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]


@mcp.tool()
def get_pc_status() -> dict:
    """Info status PC: jam, baterai laptop (persen & sedang dicas atau tidak), dan volume."""
    info = {"success": True, "time": datetime.now().strftime("%Y-%m-%d %H:%M")}
    status = _PowerStatus()
    if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        pct = status.BatteryLifePercent & 0xFF
        if pct != 255:
            info["battery_percent"] = pct
            info["charging"] = status.ACLineStatus == 1
    vol = _get_volume()
    if vol is not None:
        info["volume"] = vol
    return info


# ---------------------------------------------------------------------------
# Smart home Tuya / Smart Life
# ---------------------------------------------------------------------------
try:
    import tuya_tools
    tuya_tools.register(mcp, log)
except Exception as exc:  # noqa: BLE001
    log.warning("Tool Tuya tidak dimuat: %s", exc)


if __name__ == "__main__":
    if not IS_WINDOWS:
        log.warning("Server ini dirancang untuk Windows; sebagian tool tidak akan berfungsi.")
    mcp.run(transport="stdio")
