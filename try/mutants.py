"""Each edit of the last commit, taken away one at a time, must make the unit tests fail."""
import subprocess as sp, sys
from pathlib import Path
D = Path("tests/release_scan")
M = {"повторы и пропажи не сверяются": ("m1c/index_checks.py", "or astray(got, want):", "or False:"),
     "число не сверяется": ("m1c/index_checks.py", "if total(a) != len(want) or astray", "if astray"),
     "только первая страница": ("m1c/index_checks.py", "while len(got) < total(first):", "while False:"),
     "повтор на странице": ("m1c/sweep.py", "for _, n, _, path, _ in read).items() if k > 1]", "for _, n, _, path, _ in read).items() if k > 9]"),
     "повтор метода": ("m1c/sweep.py", "_, path, *_ in read).items() if k > 1]", "_, path, *_ in read).items() if k > 9]"),
     "чужой метод": ("m1c/sweep.py", "if key not in best or name != module_name(path):", "if key not in due:\n            pass\n        elif name != module_name(path):"),
     "числа методов": ("m1c/sweep.py", "if (full, part) != (len(whole)", "if False and (full, part) != (len(whole)"),
     "limit методов": ("m1c/sweep.py", 'min(a.args.get("limit") or 50, 500, len(best))', "len(best)"),
     "показано меньше": ("m1c/sweep.py", "if len(read) != min(", "if len(read) > min("),
     "не названо, чего не хватает": ("m1c/sweep.py", "elif lost != due[key] or", "elif"),
     "отказ прошлой версии не учтён": ("m1c/report.py", '(known or {}).get(f"{t}.{p}", [])', "[]"),
     "принятые значения не сверяются": ("m1c/report.py", "lost = [v for v in had if", 'lost = [v for v in m["enum"] if'),
     "принятым считается и отказ": ("m1c/report.py", "if a.ok and a.tool == tool", "if a.tool == tool"),
     "шапка без числа": ("m1c/sweep.py", "if fit and total != len(due)", "if fit and total and total != len(due)"),
     "отбор не учтён": ("m1c/sweep.py", "and chosen(path, a.args)}    # где искать", "}    # где искать"),
     "отбор методов не учтён": ("m1c/sweep.py", 'if path.endswith(".bsl") and chosen(path, a.args)})', 'if path.endswith(".bsl")})'),
     "чужой модуль в smart": ("m1c/sweep.py", "        if path not in code:\n", "        if False:\n"),
     "второе написание": ("m1c/index_checks.py", "(word, *SAME_WORD.get(word.lower(), ()))", "(word,)"),
     "smart теряет модуль": ("m1c/sweep.py", 'if len(read) < (a.args.get("limit") or 50) else []', "if False else []"),
     "число в шапке smart": ("m1c/sweep.py", "if not len(want) <= total <= len(has):", "if total > len(has):"),
     "лишнее в шапке smart": ("m1c/sweep.py", "if not len(want) <= total <= len(has):", "if len(want) > total:"),
     "модуль дважды в smart": ("m1c/sweep.py", 'Counter((path, n if fit else "")', "Counter((path, n)"),
     "часть слова в smart": ("m1c/index_checks.py", "(?<!\\w)(?:{'|'.join(map(re.escape, words))})(?!\\w)", "(?:{'|'.join(map(re.escape, words))})"),
     "мало строк в модуле": ("m1c/sweep.py", "return range(max(1, min(n)), max(n) + 1)", "return range(1, max(n) + 1)"),
     "много строк в модуле": ("m1c/sweep.py", "return range(max(1, min(n)), max(n) + 1)", "return range(max(1, min(n)), max(n) + 9)"),
     "оба написания вместе": ("m1c/sweep.py", "next((n for both in (False, True) if", "next((n for both in (True, True) if"),
     "слово через точку": ("m1c/sweep.py", """count([re.sub(r"\\w+(?:[.':]\\w+)+", " ", x) for x in text])""", "count(text)"),
     "позиции страницы": ("m1c/sweep.py", "for rx, want in right.items() for x", "for rx, want in [*right.items()][1:] for x"),
     "показано из скольких": ("m1c/sweep.py", "if tuple(map(int, x)) != want]", "if len(x) > 2 and tuple(map(int, x)) != want]"),
     "с какого места продолжать": ("m1c/sweep.py", "if told != following and", "if False and"),
     "страница из другого места": ("m1c/sweep.py", "out.append((a, f\"на позиции", "len((a, f\"на позиции"),
     "страницы не сверяются": ("m1c/sweep.py", """bad += shuffled([a for a in found if a.ok]) if mode in ("exact", "regex") else []""", "pass"),
     "другие формы": ("m1c/sweep.py", """sorted({*forms} - {name, ""}) if told else []""", """sorted(re.findall(r"`(\\w+)`", " ".join(re.findall(r"другие формы: (.*?)\\. ", a.text))))"""),
     "другие формы пропали": ("m1c/sweep.py", """told = not a.args.get("form_name") or """, "told = "),
     "статья дважды": ("m1c/checks.py", " and len(titles) == len(set(titles)), tool=", ", tool="),
     "один файл за два": ("m1c/index_checks.py", "sorted(files_of(r[\"text\"])) == two", "len(files_of(r[\"text\"])) == 2"),
     "число без строк": ("m1c/index_checks.py", " and len(set(re.findall(r\"^### `([^`]*)` \\(строка (\\d+)\", r[\"text\"], re.M))) == min(int(n[1]), 50)", ""),
     "строка дважды": ("m1c/index_checks.py", "len(set(re.findall(r\"^### `([^`]*)` \\(строка (\\d+)\", r[\"text\"], re.M)))", "len(re.findall(r\"^### `([^`]*)` \\(строка (\\d+)\", r[\"text\"], re.M))"),
     "находка без пути": ("m1c/index_checks.py", "len(set(re.findall(r\"^### `([^`]*)` \\(строка (\\d+)\", r[\"text\"], re.M)))", "len(set(places(r[\"text\"])))"),
     "раздел списка форм": ("m1c/effects.py", "all(parts(b).count(x) == 1 for x in (", "all(parts(b) for x in ("),
     "только первое слово": ("m1c/sweep.py", "for w in q.split() if any(", "for w in q.split()[:1] if any("),
     "второе слово не ищется": ("m1c/sweep.py", 'if not fit and re.fullmatch(r"\\w+(\\s+\\w+)*", q):', 'if not fit and re.fullmatch(r"\\w+", q):'),
     "вид в другом регистре": ("m1c/sweep.py", "category == kind.ru or category.lower() in (", "category.lower() in (kind.ru.lower(), "),
     "число записей": ("m1c/sweep.py", ', "count": 42}', "}"),
     "сводка на стенде с расширением": ("m1c/sweep.py", '("dump", "odd", "ext")', '("dump", "odd")'),
     "подсистемы на стенде с расширением": ("m1c/sweep.py", '(BASE_STANDS + ("dump", "ext"),', '(BASE_STANDS + ("dump",),'),
     "формы на стенде с расширением": ("m1c/sweep.py", '("dump", "cfe", "ext")', '("dump", "cfe")'),
     "комментарий как код": ("m1c/sweep.py", """x[0] if x[0][0] == '"' else blank(x)""", "x[0]"),
     "он же при двух прогонах": ("m1c/report.py", 'changes(was, r["schema"], known)', 'changes(was, r["schema"])'),
     "строка не подходит выражению": ("m1c/sweep.py", "elif not ((path, n) in due if fit else", "elif not (True if fit else"),
     "полное число": ("m1c/sweep.py", "!= len(due):\n", "!= len(due) and False:\n"),
     "закрытый список не мешает": ("m1c/report.py", 'key == "type" or closed or bool(lost)', 'key == "type" or bool(lost)'),
     "любая смена списка мешает": ("m1c/report.py", 'closed = key == "enum" and not had', 'closed = key == "enum"')}
bad = 0
if (r := sp.run([sys.executable, "-B", "-m", "unittest", "discover", str(D)], capture_output=True, text=True, encoding="utf-8")).returncode:    # иначе «пойман» был бы любой мутант
    sys.exit("тесты падают и без мутантов:\n" + r.stderr[-1500:])
for name, (f, a, b) in M.items():
    p = D / f; t = p.read_text(encoding="utf-8"); assert t.count(a) == 1, (name, t.count(a))
    p.write_text(t.replace(a, b), encoding="utf-8")
    r = sp.run([sys.executable, "-B", "-m", "unittest", "discover", str(D)], capture_output=True, text=True, encoding="utf-8")
    p.write_text(t, encoding="utf-8")
    print("===", name, "пойман" if r.returncode else "ВЫЖИЛ", ", ".join(x.split()[1] for x in r.stderr.splitlines() if x.startswith(("FAIL:", "ERROR:")))[:200], flush=True); bad |= r.returncode == 0
sys.exit(bad)
