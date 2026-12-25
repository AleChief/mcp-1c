"""Two startup cases measured: files change during the first index build, index files are cut."""
import os, shutil, sys, tempfile, time
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from m1c import model as m, release
from m1c.server import Server
from m1c.stands import Args
from m1c.server import write
ws = Path(tempfile.mkdtemp()); store = Path(os.environ.get("STORE") or ws / "store"); N, K = int(os.environ.get("N", 3000)), int(os.environ.get("K", 10))
bins = {v: release.get(v, store)[0] for v in ("1.25.1", "1.30.1")} | {"main": Path(sys.argv[2]).resolve()}
M = "CommonModules/ОбщегоНазначения/Ext/Module.bsl"
Q = ("search_code", {"query": "ОкруглитьСумму", "mode": "exact"})
def up(sv, limit):
    t = time.monotonic(); first = ""
    while time.monotonic() - t < limit:
        r = sv.call(*Q)
        if r["kind"] == "ok": return f"{time.monotonic() - t:.1f} с", first
        first = first or " ".join(r["text"].split())[:200]
        time.sleep(0.2)
    return f"больше {limit} с", first
print("Первая сборка индекса, модулей:", N); print("версия | файлы не менялись | один файл сохранён на первой секунде | ответ во время ожидания")
for name, b in bins.items():
    args = Args(b, ws / f"h{name}")
    row = []
    for edit in (False, True):
        d = ws / f"d{name}{edit}"
        root = write(d / "dump", {**m.dump_files(), **{f"CommonModules/Мод{i}/Ext/Module.bsl": m.M_ORDERS * 6 for i in range(N)}})
        with Server(b, args(dump=root), d / "cache") as sv:
            if edit:
                time.sleep(0.6); (root / M).write_text(m.M_COMMON + "\n// правка\n", encoding="utf-8")
            row.append(up(sv, 100))
    print(name, "|", row[0][0], "|", row[1][0], "|", row[1][1], flush=True)
print("\nОбрезанные файлы индекса"); print("версия | файл | исходы | поиск ответил | после --reindex")
root = write(ws / "c" / "dump", m.dump_files())
for name in ("1.30.1", "main"):
    b = bins[name]; args = Args(b, ws / f"h{name}"); good = ws / f"good{name}"
    with Server(b, args(dump=root), good) as sv: up(sv, 60)
    for suffix, size in (("root.bolt", 36864), ("root.bolt", 32768), ("root.bolt", 40960), ("root.bolt", 4096), (".zap", 0.5), ("manifest.json", 0.5)):
        seen, text, after = Counter(), "", Counter()
        for n in range(K):
            c = ws / f"cut{name}{suffix}{size}{n}"; shutil.copytree(good, c)
            for p in c.rglob("*"):
                if p.is_file() and p.name.endswith(suffix):
                    data = p.read_bytes(); p.write_bytes(data[: size if isinstance(size, int) else int(len(data) * size)])
            with Server(b, args(dump=root), c) as sv:
                t = time.monotonic(); a = sv.call(*Q)
                while a["kind"] != "ok" and "готовит" in a["text"] and time.monotonic() - t < 20: a = sv.call(*Q)
                r = sv.call("metadata_summary", {"kind": "configuration"}); time.sleep(0.2)
                dead = r["kind"] == "dead" or not sv.alive
                seen[f"сервер завершился, код {sv.proc.wait()}" if dead else "поиск работает" if a["kind"] == "ok" else "жив, поиск отказывает"] += 1
                if not dead and a["kind"] != "ok": text = " ".join(a["text"].split())[:330]
            if n < 2 and seen and "поиск работает" not in seen:
                with Server(b, [*args(dump=root), "--reindex"], c) as sv: after["поиск работает" if up(sv, 30)[0].startswith("больше") is False else "нет"] += 1
            shutil.rmtree(c, ignore_errors=True)
        print(name, "|", suffix, size, "|", dict(seen), "|", text, "|", dict(after), flush=True)
