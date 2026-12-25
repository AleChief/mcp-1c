#!/usr/bin/env python3
"""Карта mcp-1c: что отвалилось в инструментах, параметрах, ответах и индексе кода.

  python scan.py                                   последний выпуск против предыдущего
  python scan.py --release 1.30.1 --baseline 1.25.1
  python scan.py --binary ./mcp-1c --source . --baseline 1.30.1
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if sys.version_info < (3, 9):
    sys.exit("Нужен Python 3.9 или новее.")

from m1c import checks, findings, index_checks, release, report, selftest, stands, static_go
from m1c.fake1c import Fake1C
from m1c.lab import Lab

HERE = Path(__file__).resolve().parent


def known() -> list[dict]:
    out = json.loads((HERE / "known_issues.json").read_text(encoding="utf-8"))
    sent = json.loads((HERE / "sent.json").read_text(encoding="utf-8")) if (HERE / "sent.json").is_file() else {}
    return out + [{"url": sent.get(f.id) or f"issues/{f.id}.md", "title": f"{f.id}. {f.title}", "checks": f.checks} for f in findings.ALL if f.checks]


def scan(binary: Path, source: Path | None, version: str, keep: bool) -> dict:
    started = time.monotonic()
    ws = Path(tempfile.mkdtemp(prefix="m1c-")).resolve()
    line = release.binary_version(binary)
    print(f"Проверяю {line} ({binary})", flush=True)
    fake = Fake1C()
    lab = Lab(fake, known())
    static: dict = {"tools": {}, "tables": {}}
    try:
        args = stands.build(lab, binary, ws, fake)
        with ThreadPoolExecutor(3) as pool:
            jobs = [pool.submit(f, lab, binary, args, ws) for f in (index_checks.incremental, index_checks.startup_edit, index_checks.layouts)]
            checks.run(lab)
            for step in (index_checks.modules, index_checks.differential, index_checks.methods, index_checks.display):
                step(lab)
            selftest.run(lab, binary, args, ws)
            if source:
                static = static_go.run(lab, source)
            for j in jobs:
                j.result()
        index_checks.protocol(lab, binary, args, ws)
        return report.build(lab, static, ws, version, line, time.monotonic() - started)
    finally:
        lab.close()
        fake.close()
        if keep:
            print(f"Временная папка сохранена: {ws}")
        else:
            shutil.rmtree(ws, ignore_errors=True)


def by_version(version: str, args: argparse.Namespace) -> dict:
    """Отчёт версии: готовый из results или новый прогон."""
    path = args.out / version / "report.json"
    if path.is_file() and not args.fresh:
        return json.loads(path.read_text(encoding="utf-8"))
    binary, source = release.get(version, args.cache)
    rep = scan(binary, source, version, args.keep)
    save(rep, None, args.out / version)
    return rep


def save(rep: dict, diff: dict | None, folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.json").write_text(json.dumps(rep, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (folder / "summary.txt").write_text(report.summary(rep, diff) + "\n", encoding="utf-8")
    report.html(rep, diff, folder / "map.html")
    return report.drafts(rep, diff, folder / "new_issues")


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--release", metavar="X.Y.Z", help="версия выпуска; по умолчанию последняя")
    ap.add_argument("--binary", type=Path, help="своя сборка mcp-1c вместо выпуска")
    ap.add_argument("--source", type=Path, help="исходники этой сборки: корень репозитория с файлом go.mod")
    ap.add_argument("--baseline", metavar="X.Y.Z|report.json|no", help="с чем сравнить; по умолчанию предыдущий выпуск с готовыми программами, no — не сравнивать")
    ap.add_argument("--out", type=Path, default=HERE / "results", help="папка отчётов")
    ap.add_argument("--cache", type=Path, default=HERE / "cache", help="папка скачанных выпусков")
    ap.add_argument("--fresh", action="store_true", help="прогнать прошлую версию заново, даже если её отчёт уже есть")
    ap.add_argument("--keep", action="store_true", help="не удалять временную папку")
    args = ap.parse_args()
    args.out, args.cache = args.out.resolve(), args.cache.resolve()

    if args.binary:
        if not args.binary.is_file():
            ap.error(f"нет файла {args.binary}")
        if args.source and not (args.source / "go.mod").is_file():
            ap.error(f"в {args.source} нет файла go.mod")
        binary, source = args.binary.resolve(), args.source.resolve() if args.source else None
        found = re.search(r"\d+\.\d+\.\d+", release.binary_version(binary))
        number = found.group() if found else ""
        version = (number or "0.0.0") + "-local"
    else:
        number = version = args.release.lstrip("v") if args.release else release.published()
        binary, source = release.get(version, args.cache)

    base = None
    if args.baseline != "no":
        if args.baseline and args.baseline.endswith(".json"):
            base = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
        else:
            # у своей сборки сравниваем с выпуском того же номера, у выпуска — с предыдущим
            prev = (args.baseline or "").lstrip("v") or (number if args.binary and number else release.published(number) if number else release.published())
            base = by_version(prev, args)

    rep = scan(binary, source, version, args.keep)
    diff = report.compare(rep, base) if base else None
    new = save(rep, diff, args.out / version)
    print()
    print(report.summary(rep, diff))
    print(f"\nКарта: {args.out / version / 'map.html'}")
    if new:
        print(f"Черновики issue по новым причинам ({len(new)}): {args.out / version / 'new_issues'}")
    crashed = any(c["cause"] == "server-down" and c["status"] == "fail" for c in rep["checks"])
    return 2 if crashed else 1 if diff and diff["regressed"] else 0


if __name__ == "__main__":
    sys.exit(main())
