"""
Jembatan antara MCP endpoint xiaozhi.me (WebSocket) dan server MCP lokal (stdio).

Pemakaian:  python mcp_pipe.py pc_control.py
Alamat endpoint dibaca dari file .env (MCP_ENDPOINT=wss://api.xiaozhi.me/mcp/?token=...).
Otomatis menyambung ulang bila koneksi putus.
"""

import asyncio
import logging
import os
import sys

import websockets
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
# Baca .env; bila tidak ada, coba .env.txt (Windows sering menambah .txt) lalu .env.example.
for _name in (".env", ".env.txt", ".env.example"):
    _path = os.path.join(HERE, _name)
    if os.path.isfile(_path):
        load_dotenv(_path)
        if "TEMPEL_TOKEN" not in os.environ.get("MCP_ENDPOINT", "TEMPEL_TOKEN"):
            break
        os.environ.pop("MCP_ENDPOINT", None)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [mcp_pipe] %(message)s")
log = logging.getLogger("mcp_pipe")

INITIAL_BACKOFF = 1
MAX_BACKOFF = 60


async def ws_to_proc(ws, proc):
    async for message in ws:
        if isinstance(message, bytes):
            message = message.decode("utf-8")
        proc.stdin.write((message.rstrip("\n") + "\n").encode("utf-8"))
        await proc.stdin.drain()


async def proc_to_ws(proc, ws):
    while True:
        line = await proc.stdout.readline()
        if not line:
            raise RuntimeError("Server MCP lokal berhenti")
        await ws.send(line.decode("utf-8").rstrip("\r\n"))


async def forward_stderr(proc):
    while True:
        line = await proc.stderr.readline()
        if not line:
            return
        sys.stderr.write(line.decode("utf-8", "replace"))
        sys.stderr.flush()


async def run_once(endpoint: str, script: str) -> None:
    async with websockets.connect(endpoint, ping_interval=20, ping_timeout=20,
                                  max_size=None) as ws:
        log.info("Terhubung ke xiaozhi.me, menjalankan %s", os.path.basename(script))
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        proc = await asyncio.create_subprocess_exec(
            sys.executable, script,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, env=env, limit=4 * 1024 * 1024)
        err_task = asyncio.create_task(forward_stderr(proc))
        tasks = [asyncio.create_task(ws_to_proc(ws, proc)),
                 asyncio.create_task(proc_to_ws(proc, ws))]
        try:
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for t in pending:
                t.cancel()
            for t in done:
                exc = t.exception()
                if exc:
                    raise exc
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
            err_task.cancel()


async def main() -> None:
    endpoint = os.environ.get("MCP_ENDPOINT", "").strip()
    if not endpoint:
        log.error("MCP_ENDPOINT belum diisi di file .env")
        sys.exit(1)
    script = sys.argv[1] if len(sys.argv) > 1 else "pc_control.py"
    if not os.path.isabs(script):
        script = os.path.join(HERE, script)

    backoff = INITIAL_BACKOFF
    while True:
        try:
            await run_once(endpoint, script)
            backoff = INITIAL_BACKOFF
            log.info("Koneksi ditutup, menyambung ulang...")
        except Exception as exc:  # noqa: BLE001
            log.warning("Koneksi gagal/putus: %s. Coba lagi dalam %d detik", exc, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, MAX_BACKOFF)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("Dihentikan.")
