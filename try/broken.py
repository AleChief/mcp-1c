"""The gate against a server whose answers are spoilt on purpose. argv: scenario, code directory."""
import json, re, signal, sys, threading, time
from pathlib import Path
name, code = sys.argv[1], Path(sys.argv[2]).resolve()
sys.path.insert(0, str(code / "tests/release_scan"))
import scan
from m1c import release, report, server
S = server.Server
tools, call, init = S.tools, S.call, S.__init__
runs = {"n": 0}
real = scan.scan
def counted(*a):
    runs["n"] += 1
    return real(*a)
scan.scan = counted
def listed(self):
    t = tools(self)
    for x in t:
        s = x["inputSchema"].get("properties") or {}
        if x["name"] == "search_code":
            if name in ("param", "accepted"): s.pop("category", None)
            if name == "type": s["limit"]["type"] = "string"
            if name == "required": x["inputSchema"].setdefault("required", []).append("category")
            if name == "enum": s["mode"]["enum"] = [v for v in s["mode"]["enum"] if v != "regex"]
    return [x for x in t if not (name == "tool" and x["name"] == "get_form_structure")]
def answer(self, tool, args, timeout=60):
    r = call(self, tool, args, timeout)
    if tool == "get_object_structure" and r["kind"] == "ok":
        if name == "heading": r["text"] = r["text"].replace("## Реквизиты", "## Поля")
        if name == "flat": r["text"] = re.sub(r"^#{1,6} ", "", r["text"], flags=re.M).replace("|", " ")
    return r
S.tools, S.call = listed, answer
def started(self, binary, args, cache, cwd=None):
    init(self, binary, args, cache, cwd)
    if cache.name == "cache_dump":
        if name == "killed_once" and runs["n"] == 1: threading.Timer(1.5, self.proc.kill).start()
        if name == "hung": threading.Timer(1.5, lambda: self.proc.send_signal(signal.SIGSTOP)).start()
    if name == "temp_killed" and cache.name == "cache_clean": (self.proc.kill(), self.proc.wait())
    if name == "cache_once" and runs["n"] == 1 and cache.name == "cache_cut0": (self.proc.kill(), self.proc.wait(), print("убит сервер на обрезанном кэше", flush=True))
if name in ("killed_once", "hung", "temp_killed", "cache_once"): S.__init__ = started
if name == "previous_once":
    from m1c import stands
    build = stands.build
    def once(*a, **k):
        if runs["n"] == 2: raise RuntimeError("проба: прошлая версия не запустилась")
        return build(*a, **k)
    stands.build = once
args = ["--release", "1.30.1", "--baseline", "first/1.30.1/report.json", "--out", "out"]
if name == "previous_once": args[3] = "1.25.1"
if name.startswith("no_network"):
    args[3] = "1.25.1"
    fetch = release.urllib.request.urlopen
    def urlopen(req, *a, **k):
        if "1.25.1" in (req.full_url if hasattr(req, "full_url") else req): raise OSError("нет сети")
        return fetch(req, *a, **k)
    release.urllib.request.urlopen = urlopen; release.time.sleep = lambda s: None
if name == "no_network_broken":
    def dead(self, binary, args, cache, cwd=None): init(self, "/bin/false", args, cache, cwd)
    S.__init__ = dead
if name == "blind":  # самопроверка: испорченная выгрузка подменена исправной
    from m1c import selftest
    selftest.DAMAGE = {k: (x, x) for k, (x, _) in selftest.DAMAGE.items()}
if name == "scanner_bug": report.build = lambda *a: {}["нет такого ключа"]
if name == "accepted":
    f = code / "tests/release_scan/accepted_changes.json"
    if f.exists(): f.write_text(json.dumps([{"id": "schema.search_code.category", "baseline": "1.30.1", "reason": "проба"}]), encoding="utf-8")
sys.argv = ["scan.py", *args]
for s in (sys.stdout, sys.stderr): s.reconfigure(encoding="utf-8", errors="replace")
bug = 4 if hasattr(release, "Unavailable") else 3
try: sys.exit(scan.main())
except SystemExit as e:
    if isinstance(e.code, str): print(e.code); sys.exit(bug)
    raise
except Exception as e:
    print(type(e).__name__, e); sys.exit(bug)
finally:
    f = code / "tests/release_scan/accepted_changes.json"
    if name == "accepted" and f.exists(): f.write_text("[]\n", encoding="utf-8")
