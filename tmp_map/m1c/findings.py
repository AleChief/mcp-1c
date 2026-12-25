"""Найденные ошибки и улучшения. Каждая находка воспроизводится сама: файлы, запуск, вызовы и признак ошибки в ответе."""

from __future__ import annotations

import hashlib
from typing import Any, NamedTuple

from . import model as m

URL = "https://github.com/feenlace/mcp-1c/issues/"
LONGER = "@длиннее"


class Call(NamedTuple):
    tool: str
    args: Any
    bad: str | None          # признак ошибки в ответе или в том, что ушло в 1С; None — вызов для сравнения
    note: str = ""
    cut: int = 700


class F(NamedTuple):
    id: str
    title: str
    run: str                 # dump | base | project
    files: dict[str, str]    # выгрузка или папка проекта
    replies: dict[str, list]  # ответы 1С: {"GET /путь": [код, JSON или текст]}
    calls: list[Call]
    text: str
    expected: str
    reason: str
    fix: str
    checks: list[str]
    sev: str = "средняя"
    edit: str = ""           # файл, который меняется сразу после запуска
    damage: str = ""         # файл кэша и длина, до которой он обрезается перед вторым запуском


def tiny(objs: list[m.Obj], subs: list[tuple] = (), conf: dict | None = None, more: str = "") -> dict[str, str]:
    out = {"Configuration.xml": m.configuration_xml(objs, list(subs), conf or {"name": "Demo", "syn": "Demo", "version": "1.0", "vendor": "Demo"}, more)}
    for o in objs:
        out |= m.object_files(o)
    return out | m.subsystem_files(list(subs))


MOD = m.Obj("CommonModule", "Общий", modules={"Ext/Module.bsl": "Функция Сложить(А, Б) Экспорт\n\tВозврат А + Б;\nКонецФункции\n"})
CATALOG = m.Obj("Catalog", "Товары", "Товары")
DOC = {"object_type": "Document", "object_name": "Заказ"}
ORDER = m.Obj("Document", "Заказ", "Заказ клиента", attrs=[("Контрагент", "Покупатель", m.STR)])
STRUCT = {"name": "Заказ", "synonym": "Заказ клиента", "attributes": [{"name": "Сумма", "synonym": "Сумма", "type": "Число"}]}
SUBS = [("Продажи", "Продажи", ["Catalog.Товары"], [("Розница", "Розница", ["Catalog.Товары"], [])])]
Q = "ВЫБРАТЬ 1 КАК Поле"
ROWS = {"columns": ["Поле"], "rows": [[1]], "total": 1, "truncated": False}
FORM_BTN = m.form("Форма", '<UsualGroup name="Группа" id="1"><ChildItems><Button name="КнопкаПечать" id="2"><CommandName>Form.Command.Печать</CommandName></Button></ChildItems></UsualGroup>', "", "",
                  '<Command name="Печать" id="1"><Action>ПечататьЧек</Action></Command>')

ERRORS: list[F] = [
    F("E01", "search_code: правка файла во время первой сборки индекса отключает поиск на минуту", "dump", {**tiny([MOD]), **{f"CommonModules/М{i}/Ext/Module.bsl": m.M_ORDERS * 3 for i in range(300)}}, {},
      [Call("search_code", {"query": "Сложить", "mode": "exact"}, "ещё готовит индекс", "вызов сразу после запуска, ждёт 10 с", 400), Call("reload_dump", {}, "ещё готовит индекс", "", 400)],
      "Если при запуске, пока индекс строится впервые, меняется хотя бы один файл выгрузки, сборка начинается заново только через 60 секунд. Всё это время `search_code` отвечает «Повторите вызов через несколько секунд», а `reload_dump` отказывает. "
      "На большой конфигурации первая сборка идёт минуты, и попасть в это окно легко: достаточно сохранить модуль или запустить сервер, когда выгрузка ещё не закончилась. Правки во время повторной сборки снова дают минуту ожидания. "
      "На 3000 модулей без правок поиск готов через 2,5 секунды, с одной правкой — через 64. В 1.25.1 такого не было.",
      "сборка повторяется сразу или через секунду-две после последней правки; пока её нет, ответ называет настоящую причину и срок.",
      "`dump/open_index.go:150`: после `ErrGenerationSourceMoved` сервер ждёт `ServeRefreshInterval`, то есть минуту. Этот интервал задуман для фоновой сверки уже готового индекса.",
      "для первой сборки взять короткую паузу с нарастанием (1, 2, 4… секунды) и сообщать «выгрузка изменилась во время сборки, повтор через N с».", ["startup.edit"], "высокая", edit="CommonModules/Общий/Ext/Module.bsl"),

    F("E02", "execute_query: даты внутри массива параметров остаются строками", "base", {}, {"POST /query": [200, {**ROWS, "rows": [], "total": 0}]},
      [Call("execute_query", {"query": "ВЫБРАТЬ Т.Ссылка ИЗ Документ.Заказ КАК Т ГДЕ НАЧАЛОПЕРИОДА(Т.Дата, ДЕНЬ) В (&Даты)", "parameters": {"Даты": ["2026-01-01", "2026-01-02"]}}, r'"Даты": \["2026-01-01"', "массив уходит как есть, преобразовать его должен обработчик; ответ подставлен скриптом", 300)],
      "Описание `parameters` предлагает «ISO-даты и массивы простых значений для В (&Список)». Одиночную дату обработчик превращает в тип Дата, а внутри массива строки остаются строками. Условие `В (&Даты)` сравнивает поле типа Дата со строками, поэтому нужные строки не найдутся.\n\n"
      "Функцию обработчика я запустил отдельно в OneScript. На настоящей базе не проверял: возможен и пустой результат, и ошибка типов."
      "\n\n```\n{\"Дата\":\"2026-01-01\"}                  → Date 01/01/2026 00:00:00\n{\"Даты\":[\"2026-01-01\",\"2026-01-02\"]}  → String 2026-01-01, String 2026-01-02\n```",
      "даты в массиве преобразуются так же, как одиночные.",
      "`extension/src/HTTPServices/MCPService/Ext/Module.bsl:16`, `ПреобразоватьЗначениеПараметра`: всё, что не строка, возвращается как есть. Та же функция в `docs/bsl/query.bsl` и в `epf/source/MCPConnector/Forms/Main/Ext/Form/Module.bsl`.",
      "для массива вызывать преобразование каждого элемента; элемент-массив обходить так же.", ["contract.query.date_array"], "высокая"),

    F("E03", "execute_query: имя параметра с & или пробелом даёт отказ с советом проверить прокси", "base", {}, {"POST /query": [400, {"error": "request body is not valid JSON: Задано неправильное имя атрибута структуры '&Склад'"}]},
      [Call("execute_query", {"query": "ВЫБРАТЬ 1 ГДЕ &Склад = 1", "parameters": {"&Склад": 1}}, "Перенаправления на пути к публикации", "амперсанд взят из текста запроса", 1300)],
      "Параметр в запросе пишется как `&Склад`, и модель нередко передаёт имя вместе с амперсандом. Сервер отправляет его как есть. Расширение читает JSON в структуру, а имя ключа структуры не может содержать `&` или пробел, поэтому приходит «request body is not valid JSON». "
      "На это сервер отвечает, что переписывать запрос бесполезно, и советует искать перенаправления и прокси. Отказ разбора подтверждён запуском `РазобратьJSON` в OneScript, на настоящей базе не проверял.",
      "ведущий `&` отбрасывается; имя с пробелом или другим недопустимым знаком отклоняется до отправки: «имя параметра: буквы, цифры и подчёркивание, без &».",
      "`tools/query.go`: ключи `parameters` не проверяются. `tools/toolerror.go:370`, `remedyQueryBodyRejected`: любой такой ответ объясняется потерей тела запроса.",
      "проверять имена параметров тем же правилом, что имена объектов в `onec/storage.go`, до обращения к 1С.", ["execute_query.parameters.name.*"], "высокая"),

    F("E04", "Ещё 7 инструментов молча отбрасывают неизвестные параметры", "dump", tiny([ORDER], [("Продажи", "Продажи", [], [])]), {},
      [Call("analyze_subsystems", {"action": "containing", "object": "Заказ", "type": "Catalog"}, r"^(?!.*\"type\")(?=.*Подсистемы, содержащие)", "правильное имя параметра — object_type", 260),
       Call("get_form_structure", {**DOC, "form": "ФормаСписка"}, r"^(?!.*unknown)(?=.*not_found)", "параметр называется form_name", 330),
       Call("find_event_subscriptions", {"name": "Заказ", "type": "Document"}, None, "здесь об опечатке сказано", 200)],
      f"То же, что описано для `search_code` в [#136]({URL}136), но в других инструментах: `analyze_subsystems`, `execute_query`, `get_form_structure`, `get_metadata_tree`, `get_object_structure`, `get_storage_structure`, `validate_query`. "
      "Например, `get_metadata_tree` с опечаткой `fliter` возвращает всю сводку, а `execute_query` с `max_rows` вместо `limit` — 100 строк. Ответ выглядит так, будто параметр применён.",
      "ошибка с именем лишнего параметра, как у `metadata_summary`, `count_records` и `get_event_log`.",
      "обработчики читают аргументы обычным `json.Unmarshal`, а в схеме нет `\"additionalProperties\": false`.",
      "общая функция разбора с `DisallowUnknownFields` для всех инструментов и `additionalProperties: false` в схемах.", ["*.unknown_param"], "высокая"),

    F("E05", "get_event_log и form_patterns отклоняют вызов без arguments", "base", {}, {"POST /eventlog": [200, {"events": [], "total": 0}]},
      [Call("get_event_log", None, "expected one JSON object", "поля arguments в запросе нет", 200), Call("form_patterns", None, "expected one JSON object", "", 200), Call("get_event_log", {}, None, "пустой объект принимается", 200)],
      "Поле `arguments` в `tools/call` необязательно, и клиент вправе не передавать его, когда параметров нет. Обязательных параметров у этих двух инструментов нет, но они отвечают ошибкой −32602. `get_metadata_tree`, `reload_dump` и `environment_passport` такой вызов принимают.",
      "тот же ответ, что при `{}`.",
      "`tools/local_files.go:22`, `localDecode`: пустые данные считаются ошибкой. Её вызывают `tools/eventlog.go:116` и `tools/form_patterns.go:56`.",
      "считать отсутствующие аргументы пустым объектом.", ["*.no_arguments"]),

    F("E06", "analyze_subsystems не действует object_type, если имя нашлось один раз", "dump", tiny([CATALOG], [("Продажи", "Продажи", ["Catalog.Товары"], [])]), {},
      [Call("analyze_subsystems", {"action": "containing", "object": "Товары", "object_type": "Документ"}, r"Справочник\.Товары", "спросили о документе", 300)],
      "Вопрос был о документе «Товары», которого в конфигурации нет. Инструмент отвечает о справочнике и ничем этого не выдаёт, кроме слова в заголовке. То же с полным именем: `Catalog.Товары` вместе с `object_type=Document`.",
      "«документа Товары нет, есть Справочник.Товары».",
      "`tools/analyze_subsystems.go:387`: отбор по виду включается только при `len(matched) > 1`, а если он не оставил ничего, результат отбора отбрасывается.",
      "применять `object_type` всегда; если после отбора пусто, показать найденные виды.", ["analyze_subsystems.object_type.mismatch"]),

    F("E07", "analyze_subsystems на неверной папке отвечает «объектов вне подсистем 0»", "dump", {f"src/cf/{k}": v for k, v in tiny([CATALOG]).items()}, {},
      [Call("analyze_subsystems", {"action": "orphans"}, r"Объекты вне подсистем \(0\)", "--dump указан на папку выше выгрузки", 300), Call("metadata_summary", {"kind": "configuration"}, None, "сосед отказывает и объясняет", 420)],
      "Когда в `--dump` указана папка выше выгрузки или пустая папка, инструмент возвращает обычный ответ с нулём. Модель сообщает пользователю, что все объекты разложены по подсистемам.\n\n"
      "Соседний случай: рядом лежат `cf` с конфигурацией и `cfe` с расширением, `--dump` указан на общую папку. Тогда `get_form_structure` без `form_name` отдаёт форму из расширения как форму самого документа и не говорит, откуда она.",
      "отказ с советом указать папку с `Configuration.xml`, как у `metadata_summary`; у формы из расширения — его имя.",
      "`tools/analyze_subsystems.go:334`: пустой список объектов считается ответом. `Configuration.xml` этот путь не проверяет.",
      "проверять корень выгрузки так же, как `summarySourcePrefix` в `dump/metadata_summary.go`.", ["layout.*.analyze_subsystems", "layout.side.form_owner"]),

    F("E08", "get_metadata_tree скрывает справочники присоединённых файлов и не говорит об этом", "base", {}, {"GET /metadata": [200, {"Справочники": ["Товары", "ТоварыПрисоединенныеФайлы", "DocsAttachedFiles"]}]},
      [Call("get_metadata_tree", {"filter": "Справочники"}, r"^(?!.*Присоединенн)(?!.*исключ)(?=.*Товары)", "1С вернула три справочника", 300), Call("get_metadata_tree", {}, r"\(1\)", "в сводке тоже один", 300)],
      "Из ответа и из счётчика убираются справочники с именами на `ПрисоединенныеФайлы` и `AttachedFiles`. Об этом сказано только в `instructions`, а сам ответ выглядит полным. Модель ищет `ТоварыПрисоединенныеФайлы`, не находит и делает вывод, что его нет; `metadata_summary` на той же конфигурации называет другое число. "
      "Пометка появляется, только если скрыты все справочники. `analyze_subsystems` пропускает их так же молча.",
      "строка «скрыто справочников присоединённых файлов: 2» и способ их увидеть.",
      "`tools/metadata.go:141` и `:189`, `filterNoise`: число убранных имён никуда не передаётся.",
      "дописывать к ответу количество скрытых и их имена, если список короткий.", ["get_metadata_tree.hidden"]),

    F("E09", "get_form_structure: у команды формы расширения показан только последний обработчик", "dump", tiny([m.Obj("Document", "Заказ", "Заказ", props="<ObjectBelonging>Adopted</ObjectBelonging>", forms={"Форма": m.FORM_EXT})], [], m.EXT_CONF, m.EXT_MORE), {},
      [Call("get_form_structure", DOC, r"^(?!.*др_ПечатьПеред)(?=.*др_ПечатьПосле)", "в Form.xml два Action: Before и After", 900)],
      "В форме расширения у одной команды бывает несколько элементов `Action` с разным `callType`. В ответ попадает последний, первый пропадает без пометки. У событий формы в той же форме показаны оба.",
      "оба обработчика с пометкой «перед» и «после».",
      "`dump/formparser.go:1346`: `cmd.Action = readCharData(…)` перезаписывает прежнее значение, `callType` не читается.",
      "хранить у команды список обработчиков, как у событий, и показывать `callType` и там и там.", ["get_form_structure.extension.action"]),

    F("E10", "Обрезанный файл кэша роняет сервер при каждом запуске", "dump", tiny([MOD]), {},
      [Call("metadata_summary", {"kind": "configuration"}, "СЕРВЕР ЗАВЕРШИЛСЯ|internal error", "файл root.bolt в кэше обрезан до 36864 байт; инструмент индексом не пользуется", 400)],
      "После сбоя питания или переполнения диска файл индекса может остаться короче, чем был. Сервер отображает его в память, обращается за конец файла и получает SIGBUS. Процесс завершается с кодом 2, пропадают все инструменты, а не только поиск. "
      "Перезапуск не помогает: кэш остаётся прежним, и клиент видит только «сервер отключился». В моих прогонах с длиной 36864 байта сервер падал в 9 случаях из 10: многое зависит от того, как bbolt разложил страницы, поэтому пример повторяет попытку до пяти раз.\n\n"
      "Если файл обрезан сильнее или повреждён сегмент `.zap`, сервер остаётся жив, но `search_code` и `reload_dump` отвечают «serve open: internal error while opening the index». На повреждённый `manifest.json` ответ советует «restart with --reindex», здесь совета нет.",
      "сервер запускается, повреждённое поколение индекса перестраивается, остальные инструменты работают.",
      "SIGBUS в Go — это `fatal error`, `recover()` в `dump/generation.go:761` его не ловит. Там же, в строке 762, пойманная паника заменяется текстом без совета.",
      "записывать размеры файлов поколения в `READY` и сверять их до открытия: чего-то не хватает — строить поколение заново. К тексту «internal error» добавить совет про `--reindex`.", ["cache.*"], "высокая", damage="root.bolt:36864"),

    F("E11", "Имя подсистемы из ответа сервера не принимает следующий инструмент", "dump", tiny([CATALOG], SUBS), {},
      [Call("analyze_subsystems", {"action": "containing", "object": "Товары"}, None, "", 260), Call("get_object_structure", {"object_type": "Subsystem", "object_name": "Продажи.Розница"}, "не найдена в дампе", "так вложенную подсистему печатает analyze_subsystems в main", 200),
       Call("metadata_summary", {"kind": "subsystem", "name": "Продажи.Розница"}, "not found", "", 200), Call("get_object_structure", {"object_type": "Subsystem", "object_name": "Подсистема.Продажи.Подсистема.Розница"}, "не найдена в дампе", "полное имя, которое возвращает сама 1С", 200),
       Call("get_object_structure", {"object_type": "Subsystem", "object_name": "Подсистема.Продажи.Розница"}, None, "принимается только такой вид", 200)],
      "У вложенной подсистемы три разных имени. В основной ветке, начиная с коммита e9f56d2, `analyze_subsystems` печатает `Продажи.Розница`, 1С возвращает `Подсистема.Продажи.Подсистема.Розница`, а по выгрузке принимается только `Подсистема.Продажи.Розница`. "
      "В 1.30.1 `analyze_subsystems` печатал короткое имя, и оно подходило, поэтому после выхода следующей версии цепочка вызовов сломается. По базе `Продажи.Розница` тоже отклоняется. Кроме того, имя подсистемы чувствительно к регистру, хотя у остальных объектов регистр не важен.",
      "все три написания находят подсистему, регистр не важен.",
      "`tools/subsystem_dump_source.go:154`: сравнивается точная строка с `FullName`. Печать пути — `tools/analyze_subsystems.go:447` в основной ветке.",
      "перед сравнением убирать из имени слова `Подсистема.` и `Subsystem.` и сравнивать без учёта регистра.", ["names.subsystem.*"]),

    F("E12", "get_form_structure: объект без форм выдаётся за отсутствующий", "base", {}, {"GET /form/Catalog/Товары": [404, {"error": "Form not found"}]},
      [Call("get_form_structure", {"object_type": "Catalog", "object_name": "Товары"}, "объект с таким видом и именем оно в базе не нашло", "справочник есть, своих форм у него нет", 700)],
      "Расширение различает два случая: «Object not found» и «Form not found». Сервер на оба отвечает, что объекта в базе нет, и советует проверить имя. Справочник без своих форм — обычное дело: платформа рисует форму сама. По выгрузке та же путаница: ответы для объекта без форм и для несуществующего объекта одинаковы.",
      "«у объекта нет своих форм, 1С строит форму автоматически».",
      "`tools/toolerror.go:1162`: проверяется только код 404, текст «Form not found» не смотрится.",
      "разделить два текста; по выгрузке проверять, есть ли XML самого объекта.", ["get_form_structure.no_forms.*"]),

    F("E13", "Имя объекта вставляется в адрес запроса без кодирования", "base", {}, {"GET /object/Document/Заказ?old": [200, STRUCT], "GET /object/Document/Заказ": [200, STRUCT]},
      [Call("get_object_structure", {"object_type": "Document", "object_name": "Заказ?old"}, "Заказ клиента", "объекта с таким именем быть не может, ответ пришёл о другом", 260), Call("get_object_structure", {"object_type": "Document", "object_name": "Скидка 10%"}, "некорректный адрес подключения", "", 330),
       Call("get_storage_structure", {"object_type": "Document", "object_name": "Заказ?old"}, None, "сосед проверяет имя", 260)],
      "Знаки `?` и `#` обрезают имя, и инструмент отвечает о другом объекте. Знак `%` даёт «некорректный адрес подключения» и совет проверить `--base`, хотя адрес верный. То же у `get_form_structure`.",
      "«object_name: буквы, цифры и подчёркивание», как у `get_storage_structure`.",
      "`tools/object_structure.go:109` и `tools/form.go:164`: `fmt.Sprintf(\"/object/%s/%s\", …)` без `url.PathEscape` и без проверки имени.",
      "вынести проверку из `onec/storage.go` в общую функцию.", ["*.object_name.url.*"], "низкая"),

    F("E14", "environment_passport теряет версию и поставщика с обычными знаками", "dump", tiny([], [], {"name": "Demo", "syn": "Demo", "version": "КОРП 3.0.1", "vendor": "ООО Рога/Копыта"}), {},
      [Call("environment_passport", {}, r"^(?!.*configuration_version)(?=.*\"available\")", "", 520), Call("metadata_summary", {"kind": "configuration"}, None, "сосед показывает оба значения", 260)],
      "Версия принимается только в виде от двух до четырёх чисел через точку, поставщик — без `/ : = @ \\`. Остальное молча пропадает. Ответ при этом говорит «Незаполненные значения недоступны» и ставит источнику статус `available`.",
      "значение показано либо сказано, что оно скрыто проверкой.",
      "`tools/environment_passport.go:48` (`passportVersion`) и `:62` (`passportText`).",
      "для отброшенного значения ставить свой статус, например `redacted`.", ["environment_passport.values"], "низкая"),
]

REPORT1 = m.HEAD + f'<MetaDataObject {m.NS.replace("2.17", "2.20")}>\n<ExternalReport uuid="{m.uuid("x")}"><Properties><Name>Отчет1</Name></Properties><ChildObjects/></ExternalReport>\n</MetaDataObject>\n'


def tree(path: str, text: str) -> str:
    """Общий хеш набора из одного файла: правило из docs/local-helpers.md."""
    sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
    return sha(f"{path}\0{sha(text.encode('utf-8'))}\n".encode("utf-8"))


ERRORS.append(
    F("E15", "help_add: справка записана, а ответ начинается словами «не выполнено»", "project", {"ext/Отчет1.xml": REPORT1}, {},
      [Call("help_add", {"manifest_path": "ext/Отчет1.xml", "expected_source_sha256": tree("ext/Отчет1.xml", REPORT1), "language": "ru", "content": "Справка", "mode": "patch_and_check", "artifact_path": "check.erf"}, r"^Добавление справки не выполнено(?=.*\"patched\")", "Конфигуратор для проверки не настроен", 700)],
      "В режиме `patch_and_check` без настроенного Конфигуратора справка записывается в исходники, а проверка сборкой получает статус `unavailable`. Документация это описывает. Но ответ помечен как ошибка и начинается с «Добавление справки не выполнено». Модель повторит вызов и получит отказ: хеш исходников уже другой.",
      "«Справка записана. Проверка сборкой не выполнялась: Конфигуратор не настроен».",
      "`tools/help_add.go`: общий заголовок отказа ставится при любом статусе проверки, кроме `passed`.",
      "выбирать заголовок по `patch.status`; отказом считать только случай, когда файлы не изменены.", ["help_add.heading"], "низкая"))

IMPROVEMENTS: list[F] = [
    F("U01", "Отличать неподдерживаемый вид объекта от отсутствующего", "base", {}, {"GET /object/CommonModule/Общий": [404, {"error": "Object not found"}], "GET /object/Constant/Курс": [404, {"error": "Object not found"}]},
      [Call("get_object_structure", {"object_type": "CommonModule", "object_name": "Общий"}, r"^(?!.*не поддерж)(?=.*Object not found)", "модуль в базе есть", 330)],
      "Описание `get_metadata_tree` говорит: «Имена объектов из результата используются в get_object_structure». Но для общих модулей, констант, ролей, журналов и ещё 25 видов ответ один: «Object not found». Модель решает, что ошиблась в имени, или что объекта нет. У `get_form_structure` на 404 есть подробное пояснение, здесь нет никакого.",
      "вид проверяется до запроса: «get_object_structure не читает CommonModule, возможные виды: …; по выгрузке вызовите metadata_summary».",
      "`tools/object_structure.go`: `object_type` передаётся дальше без проверки, список видов есть только в описании.",
      "взять список из описания и проверять по нему.", ["kind.*.структура"]),

    F("U02", "Писать отказы по-русски и с названием параметра", "dump", tiny([CATALOG]), {},
      [Call("metadata_summary", {"kind": "object", "object_type": "Catalog", "name": "Товар"}, "missing or ambiguous", "имя с ошибкой", 260), Call("analyze_subsystems", {"action": "containing"}, "requires the object parameter", "", 260), Call("search_code", {}, "query is required", "", 200)],
      "Ответы сервера русские, а часть отказов — внутренние английские фразы: «selected metadata XML is missing or ambiguous», «select a supported metadata kind and identifier», «count supports Catalog and Document only», «selected source digest mismatch». Они не говорят, что исправить, и встречаются у 16 инструментов.",
      "русский текст с именем параметра и допустимыми значениями.",
      "`errors.New` и `fmt.Errorf` в `tools/`, `onec/` и `dump/` доходят до ответа как есть.",
      "заменить тексты, которые видит пользователь; список по инструментам есть на карте, причина «Часть отказов написана по-английски».", ["*.error_language", "*.required"]),

    F("U03", "Подсказывать, что --base указывает не на HTTP-сервис", "base", {}, {"GET /metadata": [200, "<!DOCTYPE html><html><body>1С:Предприятие</body></html>"]},
      [Call("get_metadata_tree", {}, "invalid character '<'", "по адресу отвечает веб-клиент", 330)],
      "Частая ошибка — указать в `--base` адрес базы вместо адреса сервиса. Веб-сервер отвечает кодом 200 и страницей HTML, а пользователь видит «invalid character '<' looking for beginning of value». На те же страницы с кодами 401, 404 и 500 сервер отвечает подробно. Без совета остаются и оборванный ответ, и пустой.",
      "«по адресу --base пришла страница HTML, а не ответ расширения; адрес должен заканчиваться на /hs/mcp-1c».",
      "`onec/client.go:374`, `DecodeError`: тип содержимого не проверяется, `tools/toolerror.go` этот вид ошибки не различает.",
      "проверять `Content-Type` и первый символ, показывать тот же совет, что для чужого ответа.", ["fault.html.*", "fault.cut.*", "fault.empty.*"]),

    F("U04", "Принимать название вида в любом написании в get_metadata_tree и count_records", "base", {}, {"GET /metadata": [200, {"Справочники": ["Товары"], "РегистрыСведений": ["Цены"]}], "POST /count": [200, {}]},
      [Call("get_metadata_tree", {"filter": "Справочник"}, 'Категории "Справочник" в ответе 1С нет', "", 260), Call("get_metadata_tree", {"filter": "Регистры сведений"}, "в ответе 1С нет", "так категория названа в сводке", 260), Call("count_records", {"object_type": "Справочник", "object_name": "Товары"}, "supports Catalog and Document only", "", 200)],
      "Остальные инструменты понимают `Catalog`, `Catalogs`, `Справочник`, `справочники`. Здесь `filter` сравнивается буквально и отвечает, что категории нет, хотя она есть.",
      "любое написание приводится к одному виду.",
      "`tools/metadata.go:194` и `onec/record_count.go:65`: прямое сравнение строк.",
      "использовать `dump.CanonicalKind`, как в `get_object_structure`.", ["get_metadata_tree.filter.*", "count_records.object_type.ru"]),

    F("U05", "Показывать реквизиты адресации, признаки учёта, графы и перерасчёты по именам", "dump", tiny([m.Obj("Task", "ЗадачаИсполнителя", kids=m.child("AddressingAttribute", "Исполнитель", "t", m.typ(m.STR))), m.Obj("CalculationRegister", "Начисления", kids="<Recalculation>ПерерасчетНачислений</Recalculation>")]), {},
      [Call("metadata_summary", {"kind": "object", "object_type": "Task", "name": "ЗадачаИсполнителя"}, r"^(?!.*Исполнитель\")(?=.*unsupported child node: AddressingAttribute)", "", 1300), Call("metadata_summary", {"kind": "object", "object_type": "CalculationRegister", "name": "Начисления"}, r"^(?!.*ПерерасчетНачислений)(?=.*Recalculation)", "", 200)],
      "Для этих частей объекта ответ содержит только «unsupported child node: AddressingAttribute». Имя реквизита `Исполнитель` модель не узнает и в запросе его не использует. Имя перерасчёта нужно, чтобы вызвать `find_event_subscriptions`. Так же скрыты признаки учёта плана счетов, графы журналов и каналы сервисов интеграции. "
      "`get_object_structure` по базе о них вообще не упоминает.",
      "хотя бы имена: «AddressingAttribute: Исполнитель».",
      "`dump/metadata_summary.go:645`: в предупреждение попадает только название узла.",
      "дописывать имя в предупреждение, а реквизиты адресации и признаки учёта отдавать отдельными списками.", ["kind.*.особые части"]),

    F("U06", "Добавить синонимы реквизитов в metadata_summary", "dump", tiny([ORDER]), {},
      [Call("metadata_summary", {"kind": "object", "object_type": "Document", "name": "Заказ"}, r"^(?!.*Покупатель)(?=.*Контрагент)", "синоним реквизита — «Покупатель»", 700)],
      "Пользователь говорит «покупатель», как на экране, а реквизит называется `Контрагент`. В базе это видно через `get_object_structure`, а при работе по выгрузке синонимов реквизитов, измерений и табличных частей нет. Синонимы табличных частей не показывает ни один из двух инструментов.",
      "поле `synonym` рядом с `name`.",
      "`dump/metadata_summary.go:697`, `summaryAttribute`: читаются только `Name` и `Type`.",
      "брать `Synonym` тем же способом, что у значений перечисления.", ["metadata_summary.attributes.synonym"]),

    F("U07", "Понимать имя вместе с видом: Документ.Заказ", "dump", tiny([ORDER]), {},
      [Call("metadata_summary", {"kind": "object", "object_type": "Document", "name": "Документ.Заказ"}, "select a supported metadata kind", "", 260), Call("get_form_structure", {"object_type": "Document", "object_name": "Документ.Заказ"}, "not_found", "", 330)],
      "Другие ответы сервера печатают имена именно так: `Документ.Заказ` в `analyze_subsystems`, `cfg:DocumentRef.Заказ` в типах. Модель подставляет их в следующий вызов и получает «Object not found» или «формы этого объекта нет».",
      "вид отбрасывается, если совпадает с `object_type`; если не совпадает, ошибка говорит об этом.",
      "имя сравнивается целиком.",
      "отделять часть до точки и сверять её через `dump.CanonicalKind`.", ["names.full.*"]),

    F("U08", "Разрешить комментарий в начале запроса", "base", {}, {"POST /query": [200, ROWS]},
      [Call("execute_query", {"query": "// Остатки по складам\n" + Q}, "разрешены только запросы", "", 260), Call("execute_query", {"query": Q}, None, "", 200)],
      "Язык запросов 1С допускает `//`, и модели часто подписывают запрос первой строкой. Отказ говорит, что запрос не начинается с ВЫБРАТЬ.",
      "комментарии и пустые строки в начале пропускаются.",
      "`tools/query.go:131`: проверяются первые знаки текста. Такая же проверка есть в `ЗапросPOST` расширения.",
      "убирать начальные комментарии до проверки и отправки, тогда расширение менять не нужно.", ["execute_query.comment"]),

    F("U09", "Показывать команду кнопки и вложенность элементов формы", "dump", tiny([m.Obj("Document", "Заказ", "Заказ", forms={"Форма": FORM_BTN})]), {},
      [Call("get_form_structure", DOC, r"^(?!.*Form\.Command)(?=.*КнопкаПечать)", "", 900)],
      "По ответу видно, что есть кнопка и есть команда, но не видно, что кнопка вызывает именно её. Элементы перечислены подряд, и непонятно, на какой странице или в какой группе они стоят. Чтобы ответить «что делает кнопка» и «где находится поле», приходится читать `Form.xml` другими средствами.",
      "столбцы «Команда» и «Внутри» или отступ по уровню.",
      "`dump/formparser.go`: `CommandName` и родитель элемента не сохраняются.",
      "добавить два поля в `FormElement`.", ["get_form_structure.button"]),

    F("U10", "help_add: сообщать, какой хеш нужен", "project", {"ext/Отчет1.xml": REPORT1}, {},
      [Call("help_add", {"manifest_path": "ext/Отчет1.xml", "expected_source_sha256": "0" * 64, "language": "ru", "content": "Справка", "mode": "patch"}, "selected source digest mismatch", "", 330)],
      "`expected_source_sha256` — это хеш списка «путь, NUL, SHA-256 файла, LF» по всем исходникам объекта. Правило есть только в `docs/local-helpers.md` и на странице настроек. Ни один инструмент хеш не возвращает, в схеме у параметра нет описания, а отказ ничего не объясняет. Модель передаёт хеш одного XML и не может понять, что не так.",
      "отказ приводит вычисленный хеш или правило, в схеме есть описание параметра.",
      "`dump/help_patch.go:225` и схема в `tools/help_add.go:31`.",
      "описать правило в схеме. Показывать готовый хеш в отказе можно, если это не мешает задуманной проверке.", ["help_add.hash_hint"]),

    F("U11", "Не превращать & < > в \\u0026 в ответах с JSON", "dump", tiny([m.Obj("Catalog", "Товары", "Товары &amp; услуги")], [], {"name": "Demo", "syn": "Demo", "version": "1.0", "vendor": "Рога & Копыта"}), {},
      [Call("metadata_summary", {"kind": "object", "object_type": "Catalog", "name": "Товары"}, r"\\u0026", "", 420)],
      "`json.MarshalIndent` экранирует эти знаки для вставки в HTML. Здесь ответ читает модель, и «Товары \\u0026 услуги» она повторяет в тексте или в коде. Это касается `metadata_summary`, `environment_passport`, `find_event_subscriptions` и `count_records`.",
      "«Товары & услуги».",
      "`tools/metadata_summary.go:63` и такие же места в соседних файлах.",
      "`json.Encoder` с `SetEscapeHTML(false)`, как уже сделано в `cmd/mock-1c`.", ["metadata_summary.escape"]),

    F("U12", "Проверять порядок дат в get_event_log", "base", {}, {"POST /eventlog": [200, {"events": [], "total": 0, "start_date": "2026-03-05T00:00:00", "start_date_defaulted": False, "end_date": "2026-03-01T00:00:00", "truncated": False}]},
      [Call("get_event_log", {"start_date": "2026-03-05", "end_date": "2026-03-01"}, "Записей не найдено", "границы перепутаны", 330), Call("count_records", {"object_type": "Document", "object_name": "Заказ", "period": {"field": "Дата", "start": "2026-03-05T00:00:00", "end": "2026-03-01T00:00:00"}}, None, "сосед проверяет", 200)],
      "На перепутанные границы приходит «Записей не найдено», и модель сообщает, что ошибок в журнале нет. Второй случай: `end_date` без времени означает полночь, поэтому «по 1 марта» не включает само 1 марта. Сейчас это видно только по строке «Конец периода».",
      "ошибка о порядке дат; для даты без времени — конец дня или пояснение в описании параметра.",
      "`tools/eventlog.go`: даты не разбираются, проверку делает только 1С.",
      "сравнить даты до отправки, как `validateCountRequest` в `onec/record_count.go`.", ["get_event_log.period.order"]),

    F("U13", "bsl_syntax_help: на точное имя отдавать одну статью", "dump", tiny([]), {},
      [Call("bsl_syntax_help", {"query": "Окр"}, "СокрЛП", "имя передано целиком", 900)],
      "`instructions` советуют: «Знаешь имя целиком, передавай его целиком». Но `Окр` возвращает ещё и `СокрЛП`, потому что поиск идёт по части слова.",
      "при точном совпадении — только эта статья, остальные именами в одной строке.",
      "`bsl/functions.go:1955`, `Search`: точное совпадение поднимается наверх, но остальные остаются.",
      "если есть точное совпадение, не добавлять частичные.", ["bsl_syntax_help.exact"]),

    F("U14", "Сообщать о заменённом limit и описать пределы metadata_summary", "base", {}, {"POST /query": [200, ROWS]},
      [Call("execute_query", {"query": Q, "limit": -5}, r'"limit": 100', "в 1С ушло 100", 260)],
      "Отрицательный и нулевой `limit` молча становится значением по умолчанию в `execute_query`, `get_event_log` и `search_code`. В `instructions` сказано, что `limit` есть только у этих трёх, а у остальных ограничить ответ нечем, хотя у `metadata_summary` есть `predefined_limit` и `exchange_content_limit`.",
      "ошибка «limit: целое число от 1 до 1000», `minimum` в схеме и поправленный текст `instructions`.",
      "`tools/result.go:46`, `clampLimit`; `internal/instructions`.",
      "для явно переданного значения вне границ возвращать ошибку.", ["*.limit.negative", "instructions.limit"]),

    F("U15", "Говорить, что у отчёта нет основной схемы компоновки", "base", {}, {"GET /object/Report/Остатки": [200, {"name": "Остатки", "synonym": "Остатки", "attributes": [], "dcsStatus": "absent"}]},
      [Call("get_object_structure", {"object_type": "Report", "object_name": "Остатки"}, r"^(?!.*[Сс]хем)(?=.*Остатки)", "расширение прислало dcsStatus=absent", 260)],
      "Расширение различает «схемы нет» (`absent`), «прочитать не удалось» (`unavailable`) и нехватку прав. Первый случай сервер не показывает, и он неотличим от старого расширения и от запрета на чтение отчёта.",
      "«Основной схемы компоновки данных у отчёта нет».",
      "`tools/object_structure.go:247`, `writeDCS`: обрабатывается только `unavailable`.",
      "добавить строку для `absent`.", ["get_object_structure.dcs.absent"]),

    F("U16", "Не показывать пустой объект, если 1С прислала пустой ответ", "base", {}, {"GET /object/Document/Заказ": [200, {}], "POST /validate-query": [200, {}]},
      [Call("get_object_structure", DOC, r"\n#  \(\)", "", 200), Call("validate_query", {"query": Q}, "Запрос содержит ошибки", "ошибок нет, но запрос назван ошибочным", 200)],
      "Если по адресу отвечает другой сервис или обработчик вернул `{}`, структура объекта выходит пустой, а `validate_query` сообщает об ошибках в запросе с пустым списком. `get_storage_structure` и `count_records` такие ответы отклоняют.",
      "отказ «ответ 1С не похож на описание объекта».",
      "обязательные поля ответа проверяются только в `onec/storage.go` и `onec/record_count.go`.",
      "проверять `name` у объекта и формы, `valid` у проверки запроса, `columns` у результата.", ["fault.null.*"], "низкая"),
]
ALL = [*ERRORS, *IMPROVEMENTS]
