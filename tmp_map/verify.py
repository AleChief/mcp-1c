#!/usr/bin/env python3
"""Перепроверка описанных ошибок и улучшений на любой версии.

  python verify.py --release 1.31.0              что исправлено, а что осталось
  python verify.py E01 E05 --release 1.30.1      только эти, с полным ответом сервера
  python verify.py --release 1.30.1 --also 1.25.1 main=./mcp-1c --write
                                                 заново собрать ERRORS.md, IMPROVEMENTS.md, issues/ и send.html
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if sys.version_info < (3, 9):
    sys.exit("Нужен Python 3.9 или новее.")

from m1c import issues, release
from m1c.findings import ALL, F
from m1c.server import clean_env, write

HERE = Path(__file__).resolve().parent


def run(binary: Path, f: F) -> list[str]:
    """Ответы на вызовы находки. Запускается тот же скрипт, что приложен к issue."""
    ws = Path(tempfile.mkdtemp(prefix="m1c-verify-")).resolve()
    try:
        if f.files:
            write(ws / issues.FOLDER[f.run], f.files)
        if f.replies:
            (ws / "replies.json").write_text(json.dumps(f.replies, ensure_ascii=False), encoding="utf-8")
        env = {**clean_env(ws / "cache"), "BIN": str(binary), "PYTHONIOENCODING": "utf-8"}
        env.pop("MCP_1C_CACHE_DIR")
        call = lambda args, more: subprocess.run([sys.executable, str(HERE / "m1c" / "repro.py"), *issues.keys(f), "--", *args], cwd=ws, env={**env, **more}, capture_output=True, timeout=110)  # noqa: E731
        r = None
        for _ in range(5 if f.damage else 1):
            if f.damage:
                name, size = f.damage.split(":")
                shutil.rmtree(ws / "cache", ignore_errors=True)
                call(["search_code", '{"query": "Сложить"}'], {})
                for p in (ws / "cache").rglob(name):
                    p.write_bytes(p.read_bytes()[: int(size)])
            r = call(issues.pairs(f), {"EDIT": "dump/" + f.edit} if f.edit else {})
            if r.returncode:
                break
        text = r.stdout.decode("utf-8", "replace").replace(str(ws) + os.sep, "")
        heads = [f"### {t} {a}\n" for t, a in zip(issues.pairs(f)[::2], issues.pairs(f)[1::2])]
        out, at = [], 0
        for n, h in enumerate(heads):
            start = text.find(h, at)
            if start < 0:
                out.append(text[at:].strip() or "нет ответа: " + r.stderr.decode("utf-8", "replace")[-600:])
                continue
            end = text.find(heads[n + 1], start + len(h)) if n + 1 < len(heads) else len(text)
            out.append(text[start + len(h): end if end >= 0 else len(text)].strip())
            at = start + len(h)
        return out
    finally:
        shutil.rmtree(ws, ignore_errors=True)


def visible(f: F, answers: list[str]) -> list[bool | None]:
    """Виден ли признак ошибки в каждом ответе; None — вызов для сравнения."""
    return [None if not c.bad else bool(re.search(c.bad, a, re.S)) for c, a in zip(f.calls, answers)]


def verdict(f: F, answers: list[str]) -> str:
    seen = [x for x in visible(f, answers) if x is not None]
    return "есть" if all(seen) else "частично" if any(seen) else "нет"


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ids", nargs="*", help="номера находок; по умолчанию все")
    ap.add_argument("--release", metavar="X.Y.Z", help="версия выпуска; по умолчанию последняя")
    ap.add_argument("--binary", type=Path, help="своя сборка mcp-1c")
    ap.add_argument("--also", nargs="*", default=[], metavar="X.Y.Z|имя=путь", help="ещё версии для сравнения")
    ap.add_argument("--write", action="store_true", help="пересобрать файлы issue по ответам версии --release")
    ap.add_argument("--cache", type=Path, default=HERE / "cache")
    ap.add_argument("--dest", type=Path, default=HERE, help="куда писать файлы при --write")
    args = ap.parse_args()
    items = [f for f in ALL if not args.ids or f.id in {i.upper() for i in args.ids}]
    if not items:
        ap.error("нет таких номеров: " + ", ".join(args.ids))
    if args.write and (args.ids or args.binary):
        ap.error("--write пересобирает все файлы сразу: без номеров и с --release")

    def find(spec: str) -> tuple[str, Path]:
        name, _, path = spec.partition("=")
        return (name, Path(path).resolve()) if path else (spec.lstrip("v"), release.get(spec.lstrip("v"), args.cache)[0])
    main_one = ("своя сборка", args.binary.resolve()) if args.binary else find(args.release or release.published())
    binaries = [main_one, *(find(s) for s in args.also)]
    for name, path in binaries:
        if not path.is_file():
            ap.error(f"{name}: нет файла {path}")

    with ThreadPoolExecutor(6) as pool:
        jobs = {(v, f.id): pool.submit(run, b, f) for v, b in binaries for f in items}
        answers = {v: {f.id: jobs[v, f.id].result() for f in items} for v, _ in binaries}
    table = {f.id: {v: verdict(f, answers[v][f.id]) for v, _ in binaries} for f in items}
    names = [v for v, _ in binaries]
    if args.ids:
        for f in items:
            print(f"\n{f.id}. {f.title}: {table[f.id][names[0]]}\nОжидается: {f.expected}")
            for c, a, bad in zip(f.calls, answers[names[0]][f.id], visible(f, answers[names[0]][f.id])):
                mark = {None: "для сравнения", True: "ОШИБКА ВИДНА", False: "ошибки нет"}[bad]
                print(f"\n  {c.tool} {json.dumps(c.args, ensure_ascii=False) if c.args is not None else 'без arguments'}\n  [{mark}] {a[:3000]}")
    else:
        print("номер  " + "  ".join(f"{n:<11}" for n in names) + "  находка")
        for f in items:
            print(f"{f.id:<6} " + "  ".join(f"{table[f.id][n]:<11}" for n in names) + f"  {f.title}")
    if args.write:
        issues.write(args.dest, f"{platform.system()} {platform.machine()}", names, table, answers[names[0]])
        print(f"\nЗаписано: {args.dest / 'ERRORS.md'}, {args.dest / 'IMPROVEMENTS.md'}, {args.dest / 'issues'}, {args.dest / 'send.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
