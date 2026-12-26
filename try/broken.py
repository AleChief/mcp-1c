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
            if name in ("param", "accepted") or name == "param_once" and runs["n"] == 1: s.pop("category", None)
            if name == "type": s["limit"]["type"] = "string"
            if name == "required": x["inputSchema"].setdefault("required", []).append("category")
            if name == "closed": s["path"]["enum"] = ["a", "b"]
            if name == "enum": s["mode"]["enum"] = [v for v in s["mode"]["enum"] if v != "regex"]
        if x["name"] == "analyze_subsystems" and name.startswith("closed_"): s["action"]["enum"] = ["orphans", "containing"] + ["intersections"] * (name == "closed_all")
    return [x for x in t if not (name == "tool" and x["name"] == "get_form_structure")]
def answer(self, tool, args, timeout=60):
    r = call(self, tool, args, timeout)
    if tool == "get_object_structure" and r["kind"] == "ok":
        if name == "heading": r["text"] = r["text"].replace("## Реквизиты", "## Поля")
        if name == "flat": r["text"] = re.sub(r"^#{1,6} ", "", r["text"], flags=re.M).replace("|", " ")
    if name == "foreign_subsystem" and tool == "analyze_subsystems" and r["kind"] == "ok" and args.get("action") == "containing":
        r["text"] = r["text"].replace("(корень: ", "(корень: Продажи)\n- Продажи.НетТакой (корень: ", 1)
    if name in ("wrong_root", "empty_root") and tool == "analyze_subsystems" and r["kind"] == "ok" and args.get("object") == "Report.АнализПродаж":
        r["text"], n = re.subn(r"\(корень: Закупки\)", "(корень: Склад)" if name == "wrong_root" else "(корень: )", r["text"], count=1); assert n == 1, r["text"]
    if name == "foreign_intersection" and tool == "analyze_subsystems" and r["kind"] == "ok" and args.get("action") == "intersections":
        r["text"] = r["text"].replace("- Склад (корень: Склад)", "- Склад (корень: Склад)\n- Закупки (корень: Закупки)", 1)
    if name in ("extra_attribute", "new_field", "false_synonym") and tool == "metadata_summary" and r["kind"] == "ok" and args.get("name") == "ЗаказПокупателя":
        block = re.search(r"```json\n(.*?)\n```", r["text"], re.S)[1]; data = json.loads(block)
        if "attributes" in data:
            if name == "extra_attribute": data["attributes"].append({"name": "Чужой", "types": ["xs:string"]})
            else: data["attributes"] = [{**x, "note" if name == "new_field" else "synonym": "Проба"} for x in data["attributes"]]
            r["text"] = r["text"].replace(block, json.dumps(data, ensure_ascii=False, indent=2))
    if r["kind"] == "ok" and tool == "get_object_structure" and args.get("object_name") == "ЗаказПокупателя":
        if name == "one_type": r["text"] = r["text"].replace(" — Дата", " — Строка", 1)
        if name == "new_section": r["text"] += "\n\n## Новый раздел\n\n- **Новое** - значение\n"
    if r["kind"] == "ok" and tool == "search_code" and args.get("query") == "РассчитатьСумму" and args.get("mode") == "exact":  # испорчена вторая находка
        parts = re.split(r"(?=^### `)", r["text"], flags=re.M)
        if len(parts) > 2:
            if name == "no_path": parts[2], n = re.subn(r"^Файл в выгрузке .*\n", "", parts[2], flags=re.M); assert n == 1, parts[2]
            if name == "no_code": parts[2], n = re.subn(r"^```bsl\n.*?^```\n?", "", parts[2], flags=re.M | re.S); assert n == 1, parts[2]
            r["text"] = "".join(parts)
    if r["kind"] == "ok" and tool == "search_code" and self.cache_dir.name == "cache_rnd" and (name, args.get("query"), args.get("mode") or "smart") in (("row_repeat", "Контрагент", "exact"), ("row_foreign", "Цена", "regex"), ("row_smart", "ВЫБРАТЬ", "smart")) and args.get("limit") == 500:
        parts = re.split(r"(?=^### `)", r["text"], flags=re.M)
        at = lambda i, n: next(k for k, x in enumerate(parts) if x.startswith("### ") and f"(строка {n}" in x.split("\n")[0] and f"/Случай{i}/" in x)
        if name == "row_repeat": parts[at(0, 18)] = parts[at(0, 3)]
        if name == "row_smart": parts[2] = parts[1]
        if name == "row_foreign":
            from m1c import index_checks, sweep
            path = "CommonModules/Случай1/Ext/Module.bsl"; row = index_checks.lines(index_checks.random_dump()[path])[0]; assert "Цена" not in row, row
            parts[at(0, 6)] = f"### `{sweep.module_name(path)}` (строка 1)\nФайл в выгрузке `{path}`\n```bsl\n{row}\n```\n\n"
        r["text"] = "".join(parts); print("подменено", name, args, flush=True)
    if r["kind"] == "ok" and tool == "search_code" and name.startswith("method_") and args.get("terms") == ["ЛожнаяВКомментарии", "Подождать"]:
        row = next(x for x in r["text"].splitlines(True) if x.startswith("- "))
        r["text"], was = {"method_foreign": r["text"].replace("`ВыбратьПоУмолчанию`, строки 4–11", "`EnglishName`, строки 15–20"),
                          "method_none": re.sub(r"(совпадений.*?|методов): 1", r"\1: 0", r["text"].replace(row, "").replace("Ближайшие методы:", "Ничего не найдено по проверенным методам выбранного состава.")),
                          "method_word": r["text"].replace("Не хватает: `ЛожнаяВКомментарии`", "Не хватает: `Подождать`"),
                          "method_repeat": r["text"].replace(row, row * 2).replace("совпадений: 1", "совпадений: 2").replace("методов: 1", "методов: 2")}[name], r["text"]
        assert r["text"] != was, was; print("подменено", name, args, flush=True)
    if name == "no_dash" and tool == "analyze_subsystems" and r["kind"] == "ok" and args.get("object") == "Report.АнализПродаж":
        r["text"], n = re.subn(r"^- (.*?) \(корень: .*\)$", r"\1", r["text"], count=1, flags=re.M); assert n == 1, r["text"]
    if tool == "search_code" and args.get("query") == "ОкруглитьСумму" and "edit" in self.cache_dir.parts and (name == "calm_empty" or name == "edit_refused" and "calm" not in self.cache_dir.parts):
        r = {**r, "kind": "ok", "text": "с совпадениями: 0"} if name == "calm_empty" else {**r, "kind": "refusal", "text": "индекс не построен"}
    if r["kind"] == "ok" and name in ("filter_lost", "smart_lost", "count_zero", "storage_empty", "ext_orphans", "ext_summary", "smart_limit", "ext_none", "smart_twice", "smart_five", "page_first", "page_tip", "page_rows", "smart_count", "other_forms", "help_twice", "side_twice", "edit_count", "patterns_lost"):
        was, home = r["text"], self.cache_dir.name
        if name == "filter_lost" and home == "cache_dump" and tool == "search_code" and args == {"query": "СообщитьМаркерФормы", "mode": "exact", "category": "Документ"}:
            r["text"] = re.split(r"(?=^### )", was, flags=re.M); r["text"] = "".join(r["text"][:-1]).replace("совпадениями: 2", "совпадениями: 1")
        if name == "smart_lost" and home == "cache_rnd" and tool == "search_code" and args == {"query": "ВЫБРАТЬ", "limit": 500}:
            head, *hits = re.split(r"(?=^### )", was, flags=re.M); left = [x for x in hits if not re.search(r"\bselect\b", x) or "ВЫБРАТЬ" in x.upper()]
            r["text"] = head.replace(f"совпадениями: {len(hits)}", f"совпадениями: {len(left)}") + "".join(left)
        if name == "smart_limit" and home == "cache_dump" and tool == "search_code" and args == {"mode": "smart", "query": "Процедура", "limit": 2}: r["text"] = re.sub(r"(совпадениями: )\d+", r"\g<1>2", was, count=1)
        if name == "smart_twice" and home == "cache_dump" and tool == "search_code" and args == {"mode": "smart", "query": "Процедура", "limit": 2}:    # второй модуль заменён другой строкой первого
            from m1c import index_checks, truth
            head, one, two = re.split(r"(?=^### )", was, flags=re.M); rx = r"(?<!\w)(Процедура|Procedure)(?!\w)"
            if len(re.findall(rx, truth.FILES[index_checks.files_of(one)[0]], re.I)) < 2: one = two.split("\n```\n", 1)[0] + "\n```\n\n"    # нужен модуль, где таких строк хотя бы две
            path = index_checks.files_of(one)[0]; code = index_checks.lines(truth.FILES[path]); n = [i for i, x in enumerate(code, 1) if re.search(rx, x, re.I)][1]; assert index_checks.places(one)[0][1] < n
            r["text"] = head + one + re.sub(r"\(строка \d+", f"(строка {n}", one.split("```bsl")[0]) + f"```bsl\n{code[n - 1]}\n```\n\n" + two.split("\n```\n", 1)[1].lstrip("\n")
        if name == "smart_five" and home == "cache_dump" and tool == "search_code" and args == {"mode": "smart", "query": "Процедура", "category": "Документ"}:    # лишняя запись от уже показанного модуля и число на один больше
            from m1c import index_checks, truth
            rx = r"(?<!\w)(Процедура|Procedure)(?!\w)"; one = next(x for x in re.findall(r"^### .*?\n```\n\n", was, flags=re.M | re.S) if len(re.findall(rx, truth.FILES[index_checks.files_of(x)[0]], re.I)) > 1)
            code = index_checks.lines(truth.FILES[index_checks.files_of(one)[0]]); n = [i for i, x in enumerate(code, 1) if re.search(rx, x, re.I)][1]; k = int(re.search(r"совпадениями: (\d+)", was)[1])
            r["text"] = was.replace(one, one + re.sub(r"\(строка \d+", f"(строка {n}", one.split("```bsl")[0]) + f"```bsl\n{code[n - 1]}\n```\n\n").replace(f"совпадениями: {k}", f"совпадениями: {k + 1}")
        if name == "patterns_lost" and tool == "form_patterns" and not args: r["text"] = re.sub(r"^## Список\n.*?(?=^## )", "", was, flags=re.M | re.S)
        if name == "page_first" and home == "cache_dump" and tool == "search_code" and args == {"mode": "exact", "query": "Процедура", "category": "Документ", "limit": 2, "offset": 1}:    # строки первой страницы вместо второй
            split = lambda x: re.split(r"(?=^### )|(?=^> П)", x, flags=re.M); mine, first = split(was), split(call(self, tool, {**args, "offset": 0}, timeout)["text"]); r["text"] = "".join([mine[0], *first[1:3], *mine[3:]])
        if name in ("page_tip", "page_rows") and home == "cache_rnd" and tool == "search_code" and args == {"query": "Цена", "mode": "exact", "limit": 7, "offset": 7}:
            r["text"] = was.replace("тот же поиск с offset=14", "тот же поиск с offset=7") if name == "page_tip" else was.replace("Позиции выдачи 8–14", "Позиции выдачи 1–14")
        if name == "smart_count" and home == "cache_rnd" and tool == "search_code" and args == {"query": "ВЫБРАТЬ", "limit": 500}: r["text"] = was.replace("строк с совпадениями в модуле: 2)", "строк с совпадениями в модуле: 3)", 1)
        if name == "other_forms" and home == "cache_dump" and tool == "get_form_structure" and args == {"object_type": "Document", "object_name": "ЗаказПокупателя"}: r["text"] = was.replace("другие формы: `ФормаСписка`", "другие формы: `ФормаДокумента`")
        if name == "help_twice" and tool == "bsl_syntax_help" and args == {"query": "Стр"}: r["text"] = was + "\n---\n\n## СтрНайти / StrFind\n\nдругой текст\n"
        if name == "side_twice" and home == "cache_side" and tool == "search_code" and args.get("query") == "ОкруглитьСумму(Значение)":
            one, two = re.findall(r"^Файл в выгрузке `(.*)`", was, flags=re.M); r["text"] = was.replace(max(one, two), min(one, two))
        if name == "edit_count" and home == "cache" and self.cache_dir.parent.name == "inc" and tool == "search_code" and args == {"query": "НоваяПроцедура", "mode": "exact"} and "совпадениями: 1" in was: r["text"] = was.split("### ")[0]
        if name == "ext_none" and tool == "search_code" and args.get("namespace") == "ext" and args.get("mode") == "smart": r["text"] = "Ничего не найдено."
        if name == "count_zero" and tool == "count_records": r["text"] = was.replace('"count": 42', '"count": 0')
        if name == "storage_empty" and tool == "get_storage_structure" and args.get("object_name") == "Хозрасчетный" and args.get("object_type") == "ПланСчетов": r["text"] = was.split("\n## ")[0].replace("Таблиц: 1.", "Таблиц: 0.")
        if name == "ext_orphans" and tool == "analyze_subsystems" and args == {"action": "orphans"} and "Доработки" in was: r["text"] = "# Объекты вне подсистем (0)\n\n> Диагностика: Доработки\n"
        if name == "ext_summary" and tool == "metadata_summary" and args == {"kind": "configuration"} and "Доработки" in was: r["text"] = '```json\n{"name": "Доработки", "object_counts": {}}\n```'
        if r["text"] != was: print("подменено", name, home, args, flush=True)
    if name == "verdict" and tool == "validate_query": r["text"] = r["text"].replace("✅ Запрос корректен.", "❌ Запрос некорректен.")
    return r
S.tools, S.call = listed, answer
def started(self, binary, args, cache, cwd=None):
    self.cache_dir = Path(cache)
    init(self, binary, args, cache, cwd)
    if cache.name == "cache_dump":
        if name == "killed_once" and runs["n"] == 1: threading.Timer(1.5, self.proc.kill).start()
        if name == "hung": threading.Timer(1.5, lambda: self.proc.send_signal(signal.SIGSTOP)).start()
    if name == "temp_killed" and cache.name == "cache_clean": (self.proc.kill(), self.proc.wait())
    if name == "cache_once" and runs["n"] == 1 and cache.name == "cache_cut0": (self.proc.kill(), self.proc.wait(), print("убит сервер на обрезанном кэше", flush=True))
S.__init__ = started
if name == "previous_once":
    from m1c import stands
    build = stands.build
    def once(*a, **k):
        if runs["n"] == 2: raise RuntimeError("проба: прошлая версия не запустилась")
        return build(*a, **k)
    stands.build = once
args = ["--release", "1.30.1", "--baseline", "first/1.30.1/report.json", "--out", "out"]
if name == "previous_once": args[3] = "1.25.1"
if name in ("previous_blind", "previous_effects"):  # самопроверка не прошла у прошлой версии
    old = json.loads(Path(args[3]).read_text(encoding="utf-8")); cid = {"previous_blind": "scanner.damage", "previous_effects": "scanner.effects"}[name]
    hit = [c for c in old["checks"] if c["id"] == cid]; assert len(hit) == 1 and hit[0]["status"] == "pass", hit
    hit[0]["status"] = "fail"; Path("blind.json").write_text(json.dumps(old), encoding="utf-8"); args[3] = "blind.json"
if name.startswith("baseline_"):  # вместо отчёта прошлой версии другой файл
    Path("other.json").write_text({"baseline_empty": "{}", "baseline_null": "null"}[name], encoding="utf-8"); args[3] = "other.json"
if name == "html_sums":  # вместо сумм прошлого выпуска пришла страница
    args[2:4] = []; fetch0 = release.fetch
    release.fetch = lambda url: b"<!DOCTYPE html><title>Sign in</title>" if url.endswith("/checksums.txt") and "1.30.1" not in url else fetch0(url)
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
if name.startswith(("blind", "effects")):  # самопроверка: испорченная выгрузка подменена исправной или проверка параметра проходит без параметра
    from m1c import selftest
    check, damage, effects = selftest.run, selftest.DAMAGE, selftest.EFFECTS
    def run(*a):
        bad = not name.endswith("_once") or runs["n"] == 1
        selftest.DAMAGE = {k: (x, x) for k, (x, _) in damage.items()} if bad and name.startswith("blind") else damage
        selftest.EFFECTS = [e._replace(test=lambda *_: True) if e.test else e for e in effects] if bad and name.startswith("effects") else effects
        return check(*a)
    run.__name__ = "run"
    selftest.run = run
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
