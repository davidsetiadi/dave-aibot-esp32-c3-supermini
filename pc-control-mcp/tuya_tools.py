"""
Tool MCP untuk mengontrol perangkat Tuya / Smart Life (lampu, stopkontak, saklar)
lewat Tuya Cloud API (library tinytuya).

Konfigurasi di .env / .env.example:
  TUYA_API_KEY=...      (Access ID dari project Tuya IoT Platform)
  TUYA_API_SECRET=...   (Access Secret)
  TUYA_REGION=sg        (us, us-e, eu, eu-w, in, cn, sg - sesuai Data Center project)
  TUYA_DEVICE_ID=...    (opsional: ID salah satu perangkat)
"""

import json
import os
import re
import time
from typing import Optional

# Kategori Tuya yang dianggap "lampu"
LIGHT_CATEGORIES = {"dj", "dd", "xdd", "fwd", "dc", "fsd", "tgq", "tgkg", "gyd"}
# Kode saklar yang dicoba berurutan
SWITCH_CODES = ["switch_led", "switch_1", "switch", "switch_on", "led_switch"]
BRIGHT_CODES = ["bright_value_v2", "bright_value", "bright_value_1"]


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


class TuyaHub:
    def __init__(self, log):
        self.log = log
        self.cloud = None
        self.devices = []
        self.devices_time = 0.0
        self.functions = {}

    # ---------------------------------------------------------------- koneksi
    def _client(self):
        if self.cloud is not None:
            return self.cloud
        key = os.environ.get("TUYA_API_KEY", "").strip()
        secret = os.environ.get("TUYA_API_SECRET", "").strip()
        region = os.environ.get("TUYA_REGION", "sg").strip() or "sg"
        device_id = os.environ.get("TUYA_DEVICE_ID", "").strip() or None
        if not key or not secret or "ISI_" in key:
            raise RuntimeError("TUYA_API_KEY / TUYA_API_SECRET belum diisi di file .env")
        import tinytuya  # import di sini supaya tool lain tetap jalan bila belum terpasang

        self.cloud = tinytuya.Cloud(apiRegion=region, apiKey=key, apiSecret=secret,
                                    apiDeviceID=device_id)
        if getattr(self.cloud, "error", None):
            err = self.cloud.error
            self.cloud = None
            raise RuntimeError(f"Gagal login Tuya Cloud: {err}")
        return self.cloud

    def list_devices(self, refresh: bool = False) -> list:
        if not refresh and self.devices and time.time() - self.devices_time < 600:
            return self.devices
        result = self._client().getdevices(verbose=False)
        if isinstance(result, dict):  # tinytuya mengembalikan dict bila error
            raise RuntimeError(f"Gagal mengambil daftar perangkat: {result}")
        self.devices = [{"id": d.get("id"), "name": d.get("name", ""),
                         "category": d.get("category", "")} for d in result]
        self.devices_time = time.time()
        self.log.info("Tuya: %d perangkat", len(self.devices))
        return self.devices

    # ---------------------------------------------------------------- helper
    def find(self, name: str) -> Optional[dict]:
        query = _norm(name)
        words = [w for w in re.split(r"\s+", (name or "").lower()) if w]
        best, best_score = None, 0
        for dev in self.list_devices():
            stem = _norm(dev["name"])
            if stem == query:
                score = 100
            elif query and query in stem:
                score = 60 - (len(stem) - len(query)) * 0.1
            elif words and all(_norm(w) in stem for w in words):
                score = 40
            else:
                hits = sum(1 for w in words if len(w) > 2 and _norm(w) in stem)
                score = hits * 10
            if score > best_score:
                best, best_score = dev, score
        return best if best_score >= 10 else None

    def _functions(self, device_id: str) -> dict:
        if device_id not in self.functions:
            res = self._client().getfunctions(device_id) or {}
            funcs = (res.get("result") or {}).get("functions") or []
            self.functions[device_id] = {f["code"]: f for f in funcs if "code" in f}
        return self.functions[device_id]

    def _pick(self, device_id: str, codes: list, channel: Optional[int] = None) -> Optional[str]:
        funcs = self._functions(device_id)
        if channel:
            code = f"switch_{channel}"
            return code if code in funcs else None
        for code in codes:
            if code in funcs:
                return code
        # fallback: kode apa pun yang diawali "switch" bertipe Boolean
        for code, f in funcs.items():
            if code.startswith("switch") and f.get("type") == "Boolean":
                return code
        return None

    def _send(self, device_id: str, commands: list) -> dict:
        res = self._client().sendcommand(device_id, {"commands": commands}) or {}
        return {"success": bool(res.get("success")), "detail": res.get("msg", "")}

    # ---------------------------------------------------------------- aksi
    def switch(self, dev: dict, on: bool, channel: Optional[int] = None) -> dict:
        code = self._pick(dev["id"], SWITCH_CODES, channel)
        if code is None:
            return {"success": False, "error": f"'{dev['name']}' tidak punya fungsi on/off."}
        res = self._send(dev["id"], [{"code": code, "value": bool(on)}])
        res.update(device=dev["name"], state="on" if on else "off")
        return res

    def brightness(self, dev: dict, percent: int) -> dict:
        funcs = self._functions(dev["id"])
        code = next((c for c in BRIGHT_CODES if c in funcs), None)
        if code is None:
            return {"success": False, "error": f"'{dev['name']}' tidak bisa diatur kecerahannya."}
        try:
            values = json.loads(funcs[code].get("values") or "{}")
        except ValueError:
            values = {}
        lo, hi = int(values.get("min", 10)), int(values.get("max", 1000))
        percent = max(1, min(100, int(percent)))
        value = int(lo + (hi - lo) * percent / 100)
        cmds = [{"code": code, "value": value}]
        sw = self._pick(dev["id"], SWITCH_CODES)
        if sw:
            cmds.insert(0, {"code": sw, "value": True})
        res = self._send(dev["id"], cmds)
        res.update(device=dev["name"], brightness=percent)
        return res

    def status(self, dev: dict) -> dict:
        res = self._client().getstatus(dev["id"]) or {}
        items = res.get("result") or []
        return {"success": bool(res.get("success")), "device": dev["name"],
                "status": {i.get("code"): i.get("value") for i in items}}


def register(mcp, log):
    hub = TuyaHub(log)

    def _guard(fn):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            log.warning("Tuya error: %s", exc)
            return {"success": False, "error": str(exc)}

    @mcp.tool()
    def tuya_list_devices(refresh: bool = False) -> dict:
        """Daftar perangkat smart home Tuya/Smart Life di rumah (lampu, stopkontak, saklar)."""
        return _guard(lambda: {"success": True, "devices": [
            {"name": d["name"], "category": d["category"]} for d in hub.list_devices(refresh)]})

    @mcp.tool()
    def tuya_switch(device: str, on: bool, channel: Optional[int] = None) -> dict:
        """Nyalakan (on=true) atau matikan (on=false) perangkat smart home Tuya di rumah,
        misalnya 'nyalakan lampu kamar', 'matikan lampu teras', 'matikan stopkontak TV'.
        device = nama perangkat seperti di aplikasi Smart Life. channel = nomor saklar
        untuk saklar multi-gang (opsional)."""
        def run():
            dev = hub.find(device)
            if dev is None:
                return {"success": False, "error": f"Perangkat '{device}' tidak ditemukan.",
                        "available": [d["name"] for d in hub.list_devices()]}
            return hub.switch(dev, on, channel)
        return _guard(run)

    @mcp.tool()
    def tuya_all_lights(on: bool) -> dict:
        """Nyalakan atau matikan SEMUA lampu Tuya di rumah sekaligus."""
        def run():
            lights = [d for d in hub.list_devices() if d["category"] in LIGHT_CATEGORIES
                      or "lampu" in d["name"].lower() or "light" in d["name"].lower()]
            results = [hub.switch(d, on) for d in lights]
            return {"success": all(r.get("success") for r in results) if results else False,
                    "devices": [r.get("device") for r in results if r.get("success")],
                    "failed": [r for r in results if not r.get("success")]}
        return _guard(run)

    @mcp.tool()
    def tuya_set_brightness(device: str, percent: int) -> dict:
        """Atur kecerahan lampu Tuya 1-100 persen, misalnya 'redupkan lampu kamar jadi 30 persen'."""
        def run():
            dev = hub.find(device)
            if dev is None:
                return {"success": False, "error": f"Perangkat '{device}' tidak ditemukan."}
            return hub.brightness(dev, percent)
        return _guard(run)

    @mcp.tool()
    def tuya_status(device: str) -> dict:
        """Cek status perangkat Tuya (nyala/mati, kecerahan, dll), misalnya 'lampu teras nyala?'."""
        def run():
            dev = hub.find(device)
            if dev is None:
                return {"success": False, "error": f"Perangkat '{device}' tidak ditemukan."}
            return hub.status(dev)
        return _guard(run)
