"""Файлы для отправки: ERRORS.md, IMPROVEMENTS.md, issues/<номер>.md и send.html с кнопками.

Заголовки повторяют шаблоны .github/ISSUE_TEMPLATE проекта mcp-1c.
"""

from __future__ import annotations

import json
import re
import shlex
from pathlib import Path
from urllib.parse import quote

from .findings import ERRORS, IMPROVEMENTS, F

HERE = Path(__file__).resolve().parent
NEW = "https://github.com/feenlace/mcp-1c/issues/new"
FOLDER = {"dump": "dump", "project": "project", "base": ""}


def keys(f: F) -> list[str]:
    return ["--dump", "dump"] if f.run == "dump" else ["--project-root", "project"] if f.run == "project" else []


def pairs(f: F) -> list[str]:
    return [x for c in f.calls for x in (c.tool, "-" if c.args is None else json.dumps(c.args, ensure_ascii=False))]


def bash(f: F) -> str:
    out = []
    files = f.files
    many = [p for p in files if re.match(r"CommonModules/М\d+/", p)]
    small = {p: t for p, t in files.items() if p not in many}
    if small:
        dirs = dict.fromkeys(f"{FOLDER[f.run]}/{p}".rsplit("/", 1)[0] for p in small)
        out.append("mkdir -p " + " ".join(shlex.quote(d) for d in dirs))
        out += [f"cat > {shlex.quote(FOLDER[f.run] + '/' + p)} <<'X'\n{t}{'' if t.endswith(chr(10)) else chr(10)}X" for p, t in small.items()]
    if many:
        out.append(f"for i in $(seq {len(many)}); do mkdir -p dump/CommonModules/М$i/Ext; for k in $(seq 200); do echo \"// строка $k модуля $i\"; done > dump/CommonModules/М$i/Ext/Module.bsl; done")
    if f.replies:
        out.append("cat > replies.json <<'X'\n" + json.dumps(f.replies, ensure_ascii=False, indent=1) + "\nX")
    run = "python3 mcp.py " + " ".join([*keys(f), "--", *(shlex.quote(x) for x in pairs(f))])
    if f.damage:
        name, size = f.damage.split(":")
        search = "search_code '{\"query\": \"Сложить\"}'"
        out.append(f"""for i in 1 2 3 4 5; do
  rm -rf cache; python3 mcp.py --dump dump -- {search} > /dev/null            # первый запуск строит кэш
  f=$(find cache -name {name}); head -c {size} "$f" > t && mv t "$f"     # файл обрезан, как после сбоя питания
  {run} > out.txt || break                                               # второй запуск
done; cat out.txt""")
        return "\n".join(out)
    out.append((f"EDIT={shlex.quote('dump/' + f.edit)} " if f.edit else "") + run)
    return "\n".join(out)


def shown(f: F, answers: list[str]) -> str:
    out = []
    for c, a in zip(f.calls, answers):
        a = re.sub(r"http://127\.0\.0\.1:\d+", "http://127.0.0.1:9191", a)
        out.append(f"### {c.tool} " + ("без arguments" if c.args is None else json.dumps(c.args, ensure_ascii=False)) + (f"   ({c.note})" if c.note else "") + "\n" + a[:c.cut].rstrip() + (" …" if len(a) > c.cut else ""))
    return "\n\n".join(out)


HOW = {"dump": "по stdio, `--stdio --no-mcp-env --dump <папка>`, без базы", "base": "по stdio, `--base <адрес>`; вместо 1С отвечает скрипт из шагов ниже", "project": "по stdio, `--project-root <папка>`, без базы"}


def since(f: F, versions: list[str], table: dict[str, dict[str, str]]) -> str:
    row = table[f.id]
    say = {"есть": "есть", "частично": "есть частично", "нет": "нет"}
    return "; ".join(f"{v} — {say[row[v]]}" for v in versions)


def body(f: F, system: str, versions: list[str], table: dict, answers: dict[str, list[str]], bug: bool) -> str:
    steps = f"""Нужны Python 3 и программа `mcp-1c`. Скрипт запускает сервер {HOW[f.run]}.

<details><summary>Подготовка: mcp.py, один на все примеры</summary>

```bash
export BIN=$PWD/mcp-1c      # проверяемая программа
cd $(mktemp -d)
cat > mcp.py <<'PY'
{(HERE / 'repro.py').read_text(encoding='utf-8').rstrip()}
PY
```

</details>

```bash
{bash(f)}
```"""
    env = f"- **ОС:** {system}\n- **Версия MCP-1C:** {since(f, versions, table)}\n- **Версия платформы 1С:** не нужна\n- **Конфигурация 1С:** тестовая, из шагов воспроизведения\n- **MCP-клиент:** скрипт на Python по stdio"
    now = f"````\n{shown(f, answers[f.id])}\n````"
    if bug:
        return f"""## Описание ошибки

{f.text}

## Шаги воспроизведения

{steps}

## Ожидаемое поведение

{f.expected[0].upper() + f.expected[1:]}

## Фактическое поведение

{now}

## Окружение

{env}

## Дополнительный контекст

**Где в коде.** {f.reason[0].upper() + f.reason[1:]}

**Возможное решение.** {f.fix[0].upper() + f.fix[1:]}
"""
    return f"""## Проблема

{f.text}

Сейчас:

{now}

## Предлагаемое решение

{f.expected[0].upper() + f.expected[1:]}

**Где в коде.** {f.reason[0].upper() + f.reason[1:]}

**Как сделать.** {f.fix[0].upper() + f.fix[1:]}

## Контекст

{env}

## Дополнительные материалы

{steps}
"""


def write(dest: Path, system: str, versions: list[str], table: dict, answers: dict[str, list[str]]) -> None:
    (dest / "issues").mkdir(parents=True, exist_ok=True)
    for old in (dest / "issues").glob("*.md"):
        old.unlink()
    pages = []
    lead = {"ERRORS.md": "Ответ неверный, пропал или вводит в заблуждение.", "IMPROVEMENTS.md": "Ответ верный, но его трудно понять или им трудно воспользоваться."}
    for name, title, items in (("ERRORS.md", "Ошибки", ERRORS), ("IMPROVEMENTS.md", "Улучшения", IMPROVEMENTS)):
        bug = name == "ERRORS.md"
        live = [f for f in items if any(table[f.id][v] != "нет" for v in (versions[0], "main") if v in versions)]
        out = [f"# {title} mcp-1c {versions[0]}", "", lead[name] + " Каждый пункт — готовый issue. На 24.12.2026 среди 8 открытых issue проекта ([#136](https://github.com/feenlace/mcp-1c/issues/136)–[#143](https://github.com/feenlace/mcp-1c/issues/143)) и в заголовках 79 закрытых таких нет.", "",
               f"Проверить пункт: `python3 verify.py {items[0].id} --release {versions[0]}`. Отправить: откройте `send.html` или возьмите текст из `issues/`.", ""]
        if "main" in versions:
            out += ["Столбец «main» — основная ветка проекта на 24.12.2026 (коммит 6a362a7): видно, что ещё не исправлено.", ""]
        out += ["| № | " + ("Важность | " if bug else "") + "Суть | " + " | ".join(versions) + " |", "|---|" + ("---|" if bug else "") + "---|" + "---|" * len(versions)]
        out += [f"| [{f.id}](issues/{f.id}.md) | " + (f"{f.sev} | " if bug else "") + f"{f.title} | " + " | ".join(table[f.id][v] for v in versions) + " |" for f in live] + [""]
        for f in live:
            text = body(f, system, versions, table, answers, bug)
            (dest / "issues" / f"{f.id}.md").write_text(text, encoding="utf-8")
            calls = "\n".join(f"- `{c.tool}` " + ("без `arguments`" if c.args is None else f"`{json.dumps(c.args, ensure_ascii=False)}`") + (f": {c.note}" if c.note else "") for c in f.calls)
            out += [f"## {f.id}. {f.title}", "", f.text, "", "Вызовы:", "", calls, "", f"Ожидается: {f.expected}", "", f"Где в коде: {f.reason}", "", f"Возможное решение: {f.fix}", "",
                    f"[Полный текст issue с ответами сервера](issues/{f.id}.md) · [Открыть форму на GitHub]({NEW}?labels={'bug' if bug else 'enhancement'}&title={quote(f.title)})", ""]
            pages.append({"id": f.id, "kind": title, "title": f.title, "body": text, "text": f.text.split("\n\n")[0], "sev": f.sev if bug else "", "label": "bug" if bug else "enhancement"})
        (dest / name).write_text("\n".join(out), encoding="utf-8")
    data = json.dumps(pages, ensure_ascii=False).replace("</", "<\\/")
    page = (HERE / "send.html").read_text(encoding="utf-8")
    (dest / "send.html").write_text(page.replace("/*DATA*/null", data).replace("{VERSION}", versions[0]), encoding="utf-8")
