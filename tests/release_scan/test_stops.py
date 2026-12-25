"""Что останавливает выпуск, а что нет. Без сервера и сети: python -m unittest discover tests/release_scan"""

from __future__ import annotations

import copy
import http.client
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import scan
from m1c import release, report
from m1c.lab import Answer, Lab, fields
from m1c.server import Server


def check(cid: str, status: str = "pass", **kw) -> dict:
    return {"id": cid, "title": cid, "status": status, "tool": None, "param": None, "area": "answer", "sev": "major", "cause": cid, "actual": "", **kw}


def rep(version: str, *checks: dict) -> dict:
    schema = {"t": {"description": "", "required": ["q"], "params": {p: {"type": "string", "description": "", "enum": []} for p in ("q", "tz")}}}
    answer = {"tool": "t", "args": {}, "answer": "{}", "fields": ["rows", "rows[].line", "rows[].path"]}
    return {"version": version, "calls": 1, "seconds": 1, "checks": [check("server.alive"), *checks], "schema": schema, "answers": {"t {}": answer}}


CRASH = dict(status="fail", cause="scanner-crash", actual="AttributeError")


class Stops(unittest.TestCase):
    def setUp(self) -> None:
        self.old = rep("1.0.0", check("a"), check("b"), check("t.tz.type", tool="t", param="tz"))
        self.new = copy.deepcopy(self.old)
        self.new["version"] = "1.1.0-local"

    def why(self, accept: tuple = ()) -> dict:
        return scan.stops(self.new, self.old, report.compare(self.new, self.old), list(accept))[1]

    def drop(self, cid: str) -> None:
        self.new["checks"] = [c for c in self.new["checks"] if c["id"] != cid]

    def test_same(self) -> None:
        self.assertEqual(self.why(), {})

    def test_regressed(self) -> None:
        self.new["checks"][1]["status"] = "fail"
        self.assertEqual(set(self.why()), {"a"})

    def test_old_failure_does_not_stop(self) -> None:
        for r in (self.old, self.new):
            r["checks"][1]["status"] = "fail"
        self.assertEqual(self.why(), {})

    def test_vanished(self) -> None:
        self.drop("b")
        self.assertEqual(set(self.why()), {"b"})

    def test_param_gone_is_named_once(self) -> None:
        del self.new["schema"]["t"]["params"]["tz"]
        self.drop("t.tz.type")
        self.assertEqual(set(self.why()), {"schema.t.tz"})

    def test_type_and_required(self) -> None:
        self.new["schema"]["t"]["params"]["tz"]["type"] = "integer"
        self.new["schema"]["t"]["required"].append("tz")
        self.assertEqual(self.why(), {"schema.t.tz": "изменилось: тип; стал обязательным"})

    def test_requirement_lifted_does_not_stop(self) -> None:
        self.old["checks"].append(check("t.q.required", tool="t", param="q"))
        self.new["schema"]["t"]["required"] = []
        self.assertEqual(self.why(), {})

    def test_enum(self) -> None:
        was, now = (r["schema"]["t"]["params"]["tz"] for r in (self.old, self.new))
        was["enum"], now["enum"] = ["a", "b"], ["a", "b", "c"]
        self.assertEqual(self.why(), {}, "новое значение никому не мешает")
        now["enum"] = ["a"]
        self.assertEqual(self.why(), {"schema.t.tz": "больше не принимает: b"})

    def test_server_did_not_start_is_named_alone(self) -> None:
        self.old["checks"].append(check("server.start"))
        self.new.update(schema={}, checks=[check("server.start", "fail")])
        down, why = scan.stops(self.new, self.old, report.compare(self.new, self.old), [])
        self.assertEqual((down, why), (["server.start"], {}))

    def test_new_requirement_explains_lost_checks(self) -> None:
        self.new["schema"]["t"]["required"].append("tz")
        self.old["checks"].append(check("t.q.type", tool="t", param="q"))
        self.assertEqual(set(self.why()), {"schema.t.tz"})

    def test_tool_gone(self) -> None:
        self.new["schema"] = {}
        self.drop("t.tz.type")
        self.assertEqual(set(self.why()), {"schema.t"})

    def test_new_optional_param_does_not_stop(self) -> None:
        self.new["schema"]["t"]["params"]["extra"] = {"type": "string", "description": "", "enum": []}
        self.assertEqual(self.why(), {})

    def test_field_gone(self) -> None:
        self.new["answers"]["t {}"]["fields"] = ["rows", "rows[].path"]
        self.assertEqual(set(self.why()), {"field.t.rows[].line"})
        self.new["answers"]["t {}"]["fields"] = ["items"]
        self.assertEqual(set(self.why()), {"field.t.rows"})

    def test_all_fields_gone(self) -> None:
        self.new["answers"]["t {}"]["fields"] = []
        self.assertEqual(set(self.why()), {"field.t.rows"})

    def test_failed_answer_has_no_fields(self) -> None:
        self.new["answers"]["t {}"]["fields"] = None
        self.assertEqual(self.why(), {})

    def test_check_broken_by_answer(self) -> None:
        self.new["checks"].append(check("scanner.crash.f.1", **CRASH))
        self.assertEqual(set(self.why()), {"scanner.crash.f.1"})
        self.old["checks"].append(check("scanner.crash.f.1", **CRASH))
        self.assertEqual(self.why(), {}, "сломана и на прошлой версии: дело в сканере")

    def test_source_parser_does_not_stop(self) -> None:
        self.new["checks"].append(check("scanner.crash.f.1", **CRASH, area="source"))
        self.assertEqual(self.why(), {})

    def test_accepted(self) -> None:
        del self.new["schema"]["t"]["params"]["tz"]
        self.drop("t.tz.type")
        entry = {"id": "schema.t.tz", "baseline": "1.0.0", "reason": "не нужен"}
        self.assertEqual(self.why((entry,)), {})
        self.assertEqual(self.new["verdict"]["accepted"], {"schema.t.tz": "не нужен"})
        self.assertEqual(set(self.why(({**entry, "baseline": "0.9.0"},))), {"schema.t.tz"}, "запись для другой версии")


class TwoRuns(unittest.TestCase):
    def test_flaky_is_marked_and_not_fixed(self) -> None:
        old = rep("1.0.0", check("a"), check("b", "fail"))
        one, two = rep("1.1.0", check("a", "fail"), check("b", "fail")), rep("1.1.0", check("a"), check("b"))
        report.confirm(one, two)
        self.assertEqual({c["id"] for c in one["checks"] if c.get("flaky")}, {"a", "b"})
        diff = report.compare(one, old)
        self.assertEqual((diff["regressed"], diff["fixed"]), ([], []))

    def test_skip_does_not_excuse(self) -> None:
        one, two = rep("1.1.0", check("a", "fail")), rep("1.1.0", check("a", "skip"))
        report.confirm(one, two)
        self.assertEqual(one["checks"][0]["status"], "fail")

    def test_answer_failed_once_takes_fields_from_second_run(self) -> None:
        for first, second, want in ((None, ["a"], ["a"]), (["a"], ["b"], ["a", "b"]), (None, None, None)):
            one, two = rep("1.1.0"), rep("1.1.0")
            one["answers"]["t {}"]["fields"], two["answers"]["t {}"]["fields"] = first, second
            report.confirm(one, two)
            self.assertEqual(one["answers"]["t {}"]["fields"], want)

    def test_broken_once_takes_checks_from_second_run(self) -> None:
        old = rep("1.0.0", check("a"), check("b"))
        one, two = rep("1.1.0", check("scanner.crash.f.1", **CRASH)), rep("1.1.0", check("a"), check("b"))
        report.confirm(one, two)
        self.assertEqual(scan.stops(one, old, report.compare(one, old), [])[1], {})

    def test_server_crash_stays(self) -> None:
        old, full, cut = rep("1.0.0", check("a")), rep("1.1.0", check("a")), rep("1.1.0")
        cut["checks"][0]["status"] = "fail"
        report.crashed(full, cut)
        down, why = scan.stops(full, old, report.compare(full, old), [])
        self.assertEqual((down, why), (["server.alive"], {}))


class Summary(unittest.TestCase):
    def test_names_every_reason(self) -> None:
        old, new = rep("1.0.0", check("a", tool="t"), check("b"), check("c")), rep("1.1.0", check("a", "fail", tool="t"), check("c", flaky=True))
        diff = report.compare(new, old)
        scan.stops(new, old, diff, [{"id": "b", "baseline": "1.0.0", "reason": "убрана"}])
        text = report.summary(new, diff)
        for part in ("отвалилось  t: 1", "Принято намеренно  b: убрана", "Нестабильно, прошли только в одном прогоне из двух: 1. c"):
            self.assertIn(part, text)
        scan.stops(new, old, diff, [])
        self.assertIn("  b: проверка раньше проходила", report.summary(new, diff))


class Shape(unittest.TestCase):
    def shape(self, text: str, kind: str = "ok") -> list[str]:
        return Answer("dump", "t", {}, {"kind": kind, "text": text, "ms": 0}, []).shape()

    def test_json(self) -> None:
        self.assertEqual(fields({"forms": ["a"], "rows": [{"a": 1}, {"b": {"c": None}}], "Имя склада": 1}), {"forms", "rows", "rows[].a", "rows[].b", "rows[].b.c", "*"})
        self.assertEqual(self.shape('# Сводка\n\n```json\n{"name": "x"}\n```'), ["name"])

    def test_markdown(self) -> None:
        text = "# `Заказ`\n\n## Реквизиты (3)\n- **Склад**\n\n| Имя | Тип |\n|---|---|\n| Код | Строка |\n\n```\n## не раздел\n```"
        self.assertEqual(self.shape(text), ["раздел «Реквизиты»", "столбец «Имя»", "столбец «Тип»"])

    def test_refusal_has_no_shape(self) -> None:
        self.assertIsNone(self.shape("## Не выполнено", "refusal"))

    def test_object_name_is_data(self) -> None:
        self.assertEqual(self.shape("## Справочник.Склады\n- Продажи"), ["раздел «*»"])


@unittest.skipIf(os.name == "nt", "нужен исполняемый сценарий")
class Processes(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ws = Path(folder.name)

    def program(self, body: str) -> Path:
        path = self.ws / "server"
        path.write_text(f"#!{sys.executable}\nimport json, sys, time\n{body}", encoding="utf-8")
        path.chmod(0o755)
        return path

    ANSWER = "for line in sys.stdin:\n    m = json.loads(line)\n    if m.get('method') == 'initialize': print(json.dumps({'id': m['id'], 'result': {}}), flush=True)\n"

    def test_hung_server_is_stopped(self) -> None:
        with Server(self.program(self.ANSWER), [], self.ws / "cache") as sv:
            self.assertEqual(sv.call("t", {}, 0.2)["kind"], "timeout")
            self.assertTrue(sv.alive, "один долгий ответ ещё не зависание")
            sv.call("t", {}, 0.2)
            sv.proc.wait(5)
            self.assertEqual(sv.call("t", {}, 30)["kind"], "dead")

    def test_crash_of_temporary_server_is_remembered(self) -> None:
        lab = Lab(None, [])
        with lab.server(self.program(self.ANSWER), [], self.ws / "fine"):
            pass
        self.assertEqual(lab.fallen, [])
        with lab.server(self.program(self.ANSWER + "    else: sys.exit('panic')\n"), [], self.ws / "bad") as sv:
            sv.call("t", {}, 5)
            sv.proc.wait(5)
        self.assertEqual(len(lab.fallen), 1)
        self.assertIn("panic", lab.fallen[0])


class Network(unittest.TestCase):
    def test_failure_is_unavailable(self) -> None:
        for exc in (OSError("нет сети"), http.client.IncompleteRead(b"")):
            with self.subTest(exc), mock.patch("urllib.request.urlopen", side_effect=exc), mock.patch("time.sleep"):
                self.assertRaises(release.Unavailable, release.fetch, "https://example.invalid/")


if __name__ == "__main__":
    unittest.main()
