#!/usr/bin/env python3
"""Карта mcp-1c: что отвалилось в инструментах, параметрах, ответах и индексе кода.

  python scan.py                                   последний выпуск против предыдущего
  python scan.py --release 1.30.1 --baseline 1.25.1
  python scan.py --binary ./mcp-1c --source . --baseline 1.30.1

Код возврата: 0 - ничего не отвалилось, 1 - отвалилось, 2 - сервер упал,
3 - сканер не смог проверить всё (не скачался выпуск, сломалась сама проверка).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import signal
import sys
import tempfile
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if sys.version_info < (3, 9):
    sys.exit("Нужен Python 3.9 или новее.")

from m1c import checks, index_checks, release, report, selftest, stands, static_go
from m1c.fake1c import Fake1C
from m1c.lab import Lab

HERE = Path(__file__).resolve().parent


def known() -> list[dict]:
    return json.loads((HERE / "known_issues.json").read_text(encoding="utf-8"))


def scan(binary: Path, source: Path | None, version: str, keep: bool) -> dict:
    started = time.monotonic()
    ws = Path(tempfile.mkdtemp(prefix="m1c-")).resolve()
    line = release.binary_version(binary)
    print(f"Проверяю {line} ({binary})", flush=True)
    fake = Fake1C()
    lab = Lab(fake, known())
    static: dict = {"tools": {}, "tables": {}}
    try:
        try:
            args = stands.build(lab, binary, ws, fake)
        except OSError as exc:
            lab.add("server.start", "Сервер запускается", False, area="tool", sev="crit", cause="server-down", expected="процесс отвечает на initialize", actual=f"{type(exc).__name__}: {exc}")
            return report.build(lab, static, ws, version, line, time.monotonic() - started)
        lab.add("server.start", "Сервер запускается", bool(lab.schema), area="tool", sev="crit", cause="server-down", expected="список инструментов в ответе tools/list", actual="\n".join(f"{n}: {s.tail(400)}" for n, s in lab.stands.items())[:1500])
        with ThreadPoolExecutor(3) as pool:
            jobs = [pool.submit(checks.guard, lab, f, binary, args, ws) for f in (index_checks.incremental, index_checks.startup_edit, index_checks.layouts)]
            checks.run(lab)
            for step in (index_checks.modules, index_checks.differential, index_checks.methods, index_checks.display):
                checks.guard(lab, step)
            checks.guard(lab, selftest.run, binary, args, ws)
            if source:
                checks.guard(lab, lambda _: static.update(static_go.run(lab, source)))
            for j in jobs:
                j.result()
        checks.guard(lab, index_checks.protocol, binary, args, ws)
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


def stops(rep: dict, base: dict | None, diff: dict | None) -> tuple[list[str], list[str]]:
    """Из-за чего выпуск нельзя публиковать: (сервер упал, проверки отвалились).

    Проверки исходного кода не в счёт: они зависят от того, как написан код, а не от ответов."""
    was = {c["id"] for c in base["checks"] if c["status"] == "fail"} if base else set()
    by = {c["id"]: c for c in rep["checks"]}
    down = [i for i in ("server.start", "server.alive") if by.get(i, {}).get("status") == "fail" and i not in was]
    return down, [i for i in diff["regressed"] if by[i]["area"] != "source"] if diff else []


def main() -> int:
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # чтобы убрать за собой и при отмене прогона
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
            prev = (args.baseline or "").lstrip("v") or release.published(number or None)
            base = by_version(prev, args)

    rep = scan(binary, source, version, args.keep)
    diff = report.compare(rep, base) if base else None
    down, regressed = stops(rep, base, diff)
    if down or regressed:
        print(f"Не прошло то, что проходило раньше: {len(down) + len(regressed)}. Проверяю ещё раз, чтобы отсеять случайность.", flush=True)
        again = scan(binary, source, version, args.keep)
        if down and not stops(again, base, None)[0]:
            rep, again = again, rep
        report.confirm(rep, again)
        diff = report.compare(rep, base) if base else None
        down, regressed = stops(rep, base, diff)
    new = save(rep, diff, args.out / version)
    print()
    print(report.summary(rep, diff))
    print(f"\nКарта: {args.out / version / 'map.html'}")
    if new:
        print(f"Черновики issue по новым причинам ({len(new)}): {args.out / version / 'new_issues'}")
    broken = [c for c in rep["checks"] if c["cause"] == "scanner-crash" and c["status"] == "fail"]
    if base and any(c["id"] == "server.start" and c["status"] == "fail" for c in base["checks"]):
        broken.append({"title": f"Прошлая версия {base['version']} не запустилась, сравнивать не с чем", "actual": ""})
    for c in broken:
        print(f"Проверено не всё: {c['title']}. {c['actual']}")
    return 2 if down else 1 if regressed else 3 if broken else 0


if __name__ == "__main__":
    try:
        code = main()
    except SystemExit as exc:
        if not isinstance(exc.code, str):
            raise
        print(exc.code, file=sys.stderr)
        code = 3
    except Exception:  # noqa: BLE001 - код 1 значит «отвалилось», сбой сканера с ним путать нельзя
        traceback.print_exc()
        code = 3
    sys.exit(code)
