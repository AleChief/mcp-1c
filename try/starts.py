"""How often a sound release fails to start or dies during the scan. argv: package, version, seconds."""
import collections, contextlib, io, sys, time
from pathlib import Path
pkg, version, limit = sys.argv[1], sys.argv[2], float(sys.argv[3])
root = Path(__file__).resolve().parent.parent / "tests/release_scan"
sys.path.insert(0, str(root))
import importlib
import scan
release = importlib.import_module(pkg + ".release")
binary, _ = release.get(version, root / "cache")
began, n, bad, other = time.monotonic(), 0, 0, collections.Counter()
first = None
while time.monotonic() - began < limit:
    with contextlib.redirect_stdout(io.StringIO()):
        rep = scan.scan(binary, None, version, False)
    n += 1
    failed = {c["id"]: c for c in rep["checks"] if c["status"] == "fail"}
    for i in ("server.start", "server.alive"):
        if i in failed:
            bad += 1; print(f"--- прогон {n}: {i}\n{failed[i]['actual'][:1800]}", flush=True)
    if not {"server.start", "server.alive"} & set(failed):
        first = first or set(failed)
        for i in set(failed) ^ first: other[i] += 1
print(f"=== прогонов {n}, сбоев сервера {bad}, непостоянных проверок {dict(other)}")
