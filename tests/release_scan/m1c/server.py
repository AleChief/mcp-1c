"""Клиент MCP поверх stdio и запуск mcp-1c во временной папке."""

from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

PROTOCOL = "2025-06-18"


def clean_env(cache: Path) -> dict[str, str]:
    """Окружение без настроек пользователя: чужой MCP_1C_* и кэш не должны влиять на проверку."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("MCP_1C_")}
    env |= {"MCP_1C_CACHE_DIR": str(cache), "XDG_CACHE_HOME": str(cache), "XDG_CONFIG_HOME": str(cache / "config"), "NO_PROXY": "*", "no_proxy": "*"}
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
        env.pop(k, None)
    return env


class Server:
    """Один процесс mcp-1c. Вызовы можно слать из нескольких потоков."""

    def __init__(self, binary: Path, args: list[str], cache: Path, cwd: Path | None = None):
        cache.mkdir(parents=True, exist_ok=True)
        self.args, self.cache = args, cache
        self.err = open(cache / "stderr.txt", "ab")
        self.proc = subprocess.Popen([str(binary), *args, "--cache-dir", str(cache)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err, env=clean_env(cache), cwd=str(cwd or cache))
        self.lock = threading.Lock()
        self.waiting: dict[int, queue.Queue] = {}
        self.n = self.late = 0
        self.noise: list[str] = []
        threading.Thread(target=self._read, daemon=True).start()
        self.info = self.request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {}, "clientInfo": {"name": "m1c-map", "version": "1"}}, 40).get("result", {})
        try:
            self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        except OSError:
            pass  # процесс уже завершился: это покажет первый же вызов

    def _read(self) -> None:
        for line in self.proc.stdout:  # type: ignore[union-attr]
            try:
                msg = json.loads(line)
            except ValueError:
                self.noise.append(line.decode("utf-8", "replace")[:300])
                continue
            q = self.waiting.pop(msg.get("id"), None) if msg.get("id") is not None else None
            if q:
                q.put(msg)
        for q in list(self.waiting.values()):
            q.put({"dead": True})

    def send(self, msg: dict) -> None:
        with self.lock:
            self.proc.stdin.write(json.dumps(msg, ensure_ascii=False).encode("utf-8") + b"\n")  # type: ignore[union-attr]
            self.proc.stdin.flush()  # type: ignore[union-attr]

    def request(self, method: str, params: dict, timeout: float = 60) -> dict:
        q: queue.Queue = queue.Queue()
        with self.lock:
            self.n += 1
            i = self.n
            self.waiting[i] = q
        try:
            self.send({"jsonrpc": "2.0", "id": i, "method": method, "params": params})
            answer = q.get(timeout=timeout)
            self.late = 0
            return answer
        except queue.Empty:
            self.late += 1
            if self.late > 1 and self.alive:  # завис: дальше каждый вызов ждал бы столько же
                self.err.write("сервер дважды подряд не ответил, сканер его остановил\n".encode())
                self.err.flush()
                self.proc.kill()
            return {"timeout": True}
        except OSError:
            return {"dead": True}

    def tools(self) -> list[dict]:
        out, cursor = [], None
        while True:
            r = self.request("tools/list", {"cursor": cursor} if cursor else {}).get("result", {})
            out += r.get("tools", [])
            cursor = r.get("nextCursor")
            if not cursor:
                return out

    def call(self, tool: str, args: Any, timeout: float = 60) -> dict[str, Any]:
        """{kind: ok|refusal|protocol|dead|timeout, text, ms}. refusal — ответ с isError, protocol — ошибка JSON-RPC."""
        t = time.monotonic()
        r = self.request("tools/call", {"name": tool, "arguments": args}, timeout)
        ms = round((time.monotonic() - t) * 1000)
        if "result" in r:
            content = r["result"].get("content", [])
            return {"kind": "refusal" if r["result"].get("isError") else "ok", "text": "\n".join(c.get("text", f"[{c.get('type')}]") for c in content), "ms": ms}
        if "error" in r:
            return {"kind": "protocol", "text": f"{r['error'].get('code')}: {r['error'].get('message')}", "ms": ms}
        return {"kind": "timeout" if r.get("timeout") else "dead", "text": "нет ответа" if r.get("timeout") else "сервер завершился: " + self.tail(), "ms": ms}

    def tail(self, n: int = 1500) -> str:
        out = ""
        for name in ("stderr.txt", "stderr.log", "server.log"):
            p = self.cache / name
            if p.is_file():
                out += p.read_text(encoding="utf-8", errors="replace")[-n:]
        return out

    @property
    def alive(self) -> bool:
        return self.proc.poll() is None

    def close(self) -> int | None:
        try:
            self.proc.stdin.close()  # type: ignore[union-attr]
            self.proc.wait(timeout=8)
        except OSError:
            self.proc.wait()
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.err.close()
        return self.proc.returncode

    def __enter__(self) -> "Server":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


def write(root: Path, files: dict[str, str | bytes]) -> Path:
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    return root
