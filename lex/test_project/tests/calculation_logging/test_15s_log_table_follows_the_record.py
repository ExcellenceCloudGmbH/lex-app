"""The calculation-log table shows the logs of records the caller may read.

Intent: the calculation-log tree, its PDFs, ``api/init-calculation-logs`` and the live sockets show a calculation's log to
whoever may read a record it ran on, and every log to a superuser (``LEX_SEC_INTERNAL``). The same rows are served as an
ordinary table, ``calculationlog``: its list, its grid, one row, several rows, its export and the values of its columns.
They follow the same rule, so that a log is not refused in one place and given out in another.

Cluster 15s -- scenarios 15.90-15.101. Type: E.
Covers: lex/api/views/model_entries/filter_backends.py (restrict, _handle_calculationlog),
lex/api/views/model_entries/CalculationLogTreeView.py (visible_calculations, calculation_visible).
Run: python -m lex pytest lex/test_project/tests/calculation_logging/test_15s_log_table_follows_the_record.py -v
"""
from __future__ import annotations

import io
import os
from unittest import mock

import pandas
import pytest
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.test.utils import CaptureQueriesContext

from lex.audit_logging.models.AuditLog import AuditLog
from lex.audit_logging.models.AuditLogStatus import AuditLogStatus
from lex.audit_logging.models.CalculationLog import CalculationLog
from lex.lex_app.tests.auth import stub_keycloak_uma
from lex.test_project.tests._e2e_test_case import E2ETestCase, sign_in

from .models import GUARDED_LOG_MODELS, LogCodedCalc, LogDatedCalc, LogGrantedCalc, LogGuardedCalc

pytestmark = pytest.mark.calculation_logging

LOGS = "calculationlog"
#: A Keycloak that is configured, so that its (stubbed) grants are asked for.
KEYCLOAK = {"KEYCLOAK_URL": "http://127.0.0.1:1", "KEYCLOAK_REALM": "lex", "OIDC_RP_CLIENT_ID": "lex-app"}
GRID = {"startRow": 0, "endRow": 100, "rowGroupCols": [], "groupKeys": [], "pivotCols": [], "pivotMode": False,
        "valueCols": [], "sortModel": [], "filterModel": {}}


class TestCluster15s_LogTableFollowsTheRecord(E2ETestCase):
    """15.90-15.101: who reads which rows of ``calculationlog``."""

    e2e_models = GUARDED_LOG_MODELS
    e2e_framework_models = [CalculationLog, AuditLog, AuditLogStatus]

    def setUp(self) -> None:
        super().setUp()
        CalculationLog.objects.all().delete()
        self.people = {name: User.objects.create_user(username=name, password="pw") for name in ("ada", "bob")}
        self.people["root"] = User.objects.create_superuser(username="root", password="pw")
        self.adas, self.bobs = self._log("ada", "Adas line"), self._log("bob", "Bobs line")

    def _log(self, reader: str, text: str) -> CalculationLog:
        """The log of a run on a record only ``reader`` may read: its line, and a section with one line in it."""
        record = self._record(reader)
        run = f"logguardedcalc_{record.pk}_update_15s"
        line = self._line(run, text, record)
        self._line(run, f"{text} in a section", heading="Section", parent_log=line)
        return line

    def _record(self, reader: str) -> LogGuardedCalc:
        return LogGuardedCalc.objects.create(name=f"calc of {reader}", reader=reader)

    def _line(self, run: str, text: str, record=None, **fields) -> CalculationLog:
        if record is not None:
            fields.update(content_type=ContentType.objects.get_for_model(type(record)), object_id=record.pk)
        return CalculationLog.objects.create(calculationId=run, calculation_log=text, **fields)

    def _as(self, name: str) -> None:
        sign_in(self.client, self.people[name])

    def _texts(self) -> dict[str, set]:
        """The log texts the signed-in person gets, by the way they asked."""
        def rows(answer):
            self.assertEqual(answer.status_code, 200, answer.content[:300])
            found = answer.json()
            return found.get("results", found.get("rowData")) if isinstance(found, dict) else found

        ids = list(CalculationLog.objects.values_list("pk", flat=True))
        got = {
            "list": rows(self.client.get(self.url_list(LOGS), {"page": 1, "perPage": 100})),
            "grid": rows(self.client.post(self.url_list(LOGS), {"request": GRID}, format="json")),
            "several": rows(self.client.get(self.url_many(LOGS), {"ids": ids})),
            "one": [one for one in (self.client.get(self.url_detail(LOGS, pk)).json() for pk in ids)
                    if "calculation_log" in one],
        }
        out = {way: {one["calculation_log"] for one in found} for way, found in got.items()}
        file = self.client.post(self.url_export(LOGS), {}, format="json")
        self.assertEqual(file.status_code, 200)
        body = b"".join(file.streaming_content) if file.streaming else file.content
        frame = pandas.read_excel(io.BytesIO(body))
        out["export"] = set(frame["calculation_log"]) if "calculation_log" in frame else set()
        return out

    def _grid(self, **changed) -> dict:
        answer = self.client.post(self.url_list(LOGS), {"request": {**GRID, **changed}}, format="json")
        self.assertEqual(answer.status_code, 200, answer.content[:300])
        return answer.json()

    def _tree(self, run: str) -> set:
        answer = self.client.get("/api/calculationlog/tree/", {"calculation_id": run})
        self.assertEqual(answer.status_code, 200, answer.content[:300])
        return {one["id"] for one in answer.json()["data"]}

    def _table(self, run: str) -> set:
        return {one["id"] for one in self._grid()["rowData"] if one["calculationId"] == run}

    # -- 15.90 ---------------------------------------------------------
    def test_15_90_each_person_reads_the_logs_of_their_records(self) -> None:
        """
        Scenario 15.90: the table, in every way it is read.
        Given: a run on a record only Ada may read, and one on a record only Bob may read.
        When:  Ada reads the list, the grid, the rows one by one and together, and the export.
        Then:  each holds the lines of her run, sections included, and none of Bob's.
        """
        self._as("ada")
        for way, texts in self._texts().items():
            with self.subTest(way=way):
                self.assertEqual(texts, {"Adas line", "Adas line in a section"})

    # -- 15.91 ---------------------------------------------------------
    def test_15_91_a_filter_and_a_total_count_those_rows_only(self) -> None:
        """
        Scenario 15.91: asking about a text instead of reading it.
        Given: the two runs of 15.90.
        When:  Ada filters the table by a text that only Bob's log holds, in the list and in the grid.
        Then:  she gets no row and the total 0.
        """
        self._as("ada")
        listed = self.client.get(self.url_list(LOGS), {"page": 1, "perPage": 100, "calculation_log__contains": "Bobs"})
        found = listed.json()
        self.assertEqual(found["results"] if isinstance(found, dict) else found, [])
        filtered = {**GRID, "filterModel": {"calculation_log": {"filterType": "text", "type": "contains", "filter": "Bobs"}}}
        grid = self.client.post(self.url_list(LOGS), {"request": filtered}, format="json").json()
        self.assertEqual((grid["rowData"], grid.get("rowCount", 0)), ([], 0))

    # -- 15.92 ---------------------------------------------------------
    def test_15_92_groups_sorts_and_value_lists_hold_those_rows_only(self) -> None:
        """
        Scenario 15.92: what the grid works out over the rows.
        Given: the two runs of 15.90.
        When:  Ada groups the table by its calculation, sorts it by its text both ways, and asks for the
               values of each column that lists them.
        Then:  her run is the only group, with its own count; each order holds her two lines; each value list counts
               her two lines.
        """
        self._as("ada")
        column = [{"id": "calculationId", "field": "calculationId", "displayName": "Calculation"}]
        groups = self._grid(rowGroupCols=column)
        self.assertEqual([one["calculationId"] for one in groups["rowData"]], [self.adas.calculationId])
        for way, order in (("asc", ["Adas line", "Adas line in a section"]),
                           ("desc", ["Adas line in a section", "Adas line"])):
            with self.subTest(sort=way):
                got = self._grid(sortModel=[{"colId": "calculation_log", "sort": way}])
                self.assertEqual([one["calculation_log"] for one in got["rowData"]], order)
        answered = []
        for field in CalculationLog._meta.concrete_fields:
            answer = self.client.post(self.url_filter_values(LOGS), {"field": field.name}, format="json")
            if answer.status_code == 200:                               # not every kind of column has a value list
                answered.append(field.name)
                with self.subTest(values=field.name):
                    self.assertEqual(sum(one["count"] for one in answer.json()["values"]), 2)
        self.assertTrue(answered)

    # -- 15.93 ---------------------------------------------------------
    def test_15_93_logs_that_name_no_record_a_reader_has(self) -> None:
        """
        Scenario 15.93: runs whose logs name no record, a deleted one, a generated one, or several.
        Given: a run started by the server, whose lines name nothing; a run on a record deleted since; a run on Bob's
               record that also calculated one of Ada's; a run of which Ada may read a record that logs after sixty of
               Bob's.
        When:  Ada, Bob and a superuser open each run in the table and in the log tree.
        Then:  both show the same lines: the first two runs to the superuser alone, the last two to Ada and Bob whole.
        """
        gone = self._record("ada")
        adas, bobs = self._record("ada"), self._record("bob")
        self._line("server_15s", "Started by the server")
        self._line("gone_15s", "Of a record that is gone", gone)
        gone.delete()
        self._line("both_15s", "Bobs step", bobs)
        self._line("both_15s", "Adas step", adas)
        for number in range(60):
            self._line("many_15s", f"Bobs step {number}", bobs)
        self._line("many_15s", "Adas step", adas)
        for name, seen in (("ada", {"both_15s", "many_15s"}), ("bob", {"both_15s", "many_15s"}),
                           ("root", {"server_15s", "gone_15s", "both_15s", "many_15s"})):
            self._as(name)
            for run in ("server_15s", "gone_15s", "both_15s", "many_15s"):
                with self.subTest(person=name, run=run):
                    every = set(CalculationLog.objects.filter(calculationId=run).values_list("pk", flat=True))
                    self.assertEqual(self._table(run), every if run in seen else set())
                    self.assertEqual(self._tree(run), self._table(run), "the tree and the table agree")

    # -- 15.94 ---------------------------------------------------------
    def test_15_94_superusers_the_servers_own_key_and_the_switch(self) -> None:
        """
        Scenario 15.94: who reads every log.
        Given: the two runs of 15.90, and one on a record that leaves its rights to the grants.
        When:  a superuser, the server's own key (LEX_API_KEY) and a key made for another system read the table; then
               Ada, with LEX_SEC_INTERNAL=false.
        Then:  each of them reads every line, but the other system's key only the lines of records a key may read.
        """
        shared = LogGrantedCalc.objects.create(name="15s")
        self._line("shared_15s", "Of a record left to the grants", shared)
        every = set(CalculationLog.objects.values_list("calculation_log", flat=True))
        self._as("root")
        for way, texts in self._texts().items():
            with self.subTest(caller="superuser", way=way):
                self.assertEqual(texts, every)
        self._as("ada")
        self.assertNotIn("Of a record left to the grants", self._texts()["grid"])
        with mock.patch.dict(os.environ, {"LEX_SEC_INTERNAL": "false"}):
            self.assertEqual(self._texts()["grid"], every)
        self.authenticate_as_api_key("another system")
        self.assertEqual(self._texts()["grid"], {"Of a record left to the grants"})
        with mock.patch("lex.api.views.model_entries.filter_backends.is_instance_api_key_request", return_value=True):
            self.assertEqual(self._texts()["grid"], every)

    # -- 15.95 ---------------------------------------------------------
    def test_15_95_nobody_writes_a_line_and_a_refusal_tells_nothing(self) -> None:
        """
        Scenario 15.95: changing the log instead of reading it.
        Given: the two runs of 15.90.
        When:  Ada changes and deletes a line of hers and one of Bob's, one at a time and together, and adds a line of
               her record to Bob's run; a superuser does the same; Ada asks for a line's history.
        Then:  each is refused, the answers about Bob's line hold nothing of it, and the log is as before.
        """
        before = list(CalculationLog.objects.order_by("pk").values())
        for name in ("ada", "root"):
            self._as(name)
            for line in (self.adas, self.bobs):
                asked = {
                    "change": self.client.patch(self.url_detail(LOGS, line.pk), {"calculation_log": "x"}, format="json"),
                    "delete": self.client.delete(self.url_detail(LOGS, line.pk)),
                    "change several": self.client.patch(f"{self.url_many(LOGS)}?ids={line.pk}", {"calculation_log": "x"},
                                                        format="json"),
                    "delete several": self.client.delete(f"{self.url_many(LOGS)}?ids={line.pk}"),
                    "add": self.client.post(self.url_create(LOGS), {
                        "calculationId": line.calculationId, "calculation_log": "x", "object_id": self.adas.object_id,
                        "content_type": self.adas.content_type_id}, format="json"),
                    "history": self.client.get(self.url_history(LOGS, line.pk)),
                }
                for way, answer in asked.items():
                    with self.subTest(person=name, way=way, line=line.calculation_log):
                        self.assertGreaterEqual(answer.status_code, 400, answer.content[:300])
                        self.assertNotIn(b"Bobs", answer.content)
        self.assertEqual(list(CalculationLog.objects.order_by("pk").values()), before)

    # -- 15.96 ---------------------------------------------------------
    def test_15_96_the_grants_of_a_model_count(self) -> None:
        """
        Scenario 15.96: a record that leaves its rights to the grants.
        Given: runs on two such records.
        When:  somebody with a grant for the first one reads the table, then somebody with one for the whole model.
        Then:  the first run's line; then both.
        """
        first, second = (LogGrantedCalc.objects.create(name=name) for name in ("one", "two"))
        self._line("first_15s", "First", first)
        self._line("second_15s", "Second", second)
        for grant, wanted in ((str(first.pk), {"First"}), (None, {"First", "Second"})):
            permission = {"rsname": "lex_app.LogGrantedCalc", "scopes": ["read"]}
            if grant is not None:
                permission["resource_set_id"] = grant
            person = User.objects.create_user(username=f"granted {grant}", password="pw")
            with self.subTest(grant=grant), mock.patch.dict(os.environ, KEYCLOAK), stub_keycloak_uma([permission]):
                sign_in(self.client, person)
                self.assertEqual({one["calculation_log"] for one in self._grid()["rowData"]}, wanted)

    # -- 15.97 ---------------------------------------------------------
    def test_15_97_the_number_of_queries_does_not_grow_with_the_log(self) -> None:
        """
        Scenario 15.97: a table with many lines and many runs.
        Given: twenty runs of ten lines each on records of both people; then four hundred.
        When:  Ada opens the first page of the grid each time.
        Then:  it takes the same number of queries.
        """
        self._as("ada")
        kind, counts = ContentType.objects.get_for_model(LogGuardedCalc), []
        for runs in (range(20), range(20, 400)):
            for run in runs:
                record = self.adas if run % 2 else self.bobs
                CalculationLog.objects.bulk_create([
                    CalculationLog(calculationId=f"run_{run}", calculation_log=f"line {line}", content_type=kind,
                                   object_id=record.object_id) for line in range(10)])
            self._grid(endRow=20)                                       # what is read once per process
            with CaptureQueriesContext(connection) as queries:
                self.assertEqual(len(self._grid(endRow=20, sortModel=[{"colId": "id", "sort": "desc"}])["rowData"]), 20)
            counts.append(len(queries))
        self.assertEqual(counts[0], counts[1])

    # -- 15.98 ---------------------------------------------------------
    def test_15_98_a_line_that_names_a_line_of_the_log(self) -> None:
        """
        Scenario 15.98: a log whose record is a line of the log itself, or of a model that is no longer there.
        Given: such lines.
        When:  Ada and a superuser open the table.
        Then:  it answers; only the superuser gets them.
        """
        self._line("itself_15s", "About a line", self.adas)
        lost = ContentType.objects.create(app_label="lex_app", model="gone_15s")
        self.addCleanup(lost.delete)
        self._line("lost_15s", "Of a model that is gone", content_type=lost, object_id=1)
        texts = {}
        for name in ("ada", "root"):
            self._as(name)
            texts[name] = {one["calculation_log"] for one in self._grid()["rowData"]}
        self.assertEqual(texts["ada"], {"Adas line", "Adas line in a section"})
        self.assertLessEqual({"About a line", "Of a model that is gone"}, texts["root"])

    # -- 15.99 ---------------------------------------------------------
    def test_15_99_a_key_counts_for_its_own_model(self) -> None:
        """
        Scenario 15.99: records of two models with the same key.
        Given: a record of Ada's and one of Bob's in one model, and in another model a record of Bob's under the key
               of Ada's and one of Ada's under the key of Bob's; a run on each, and a line for each.
        When:  Ada and Bob read the table.
        Then:  each gets the lines of their own two records.
        """
        for key, reader, text in ((self.adas.object_id, "bob", "Bobs coded"), (self.bobs.object_id, "ada", "Adas coded")):
            record = LogCodedCalc.objects.create(code=str(key), reader=reader)
            self._line(f"coded_{key}_15s", text, content_type=ContentType.objects.get_for_model(LogCodedCalc),
                       object_id=int(record.pk))
        for name, person in (("ada", "Adas"), ("bob", "Bobs")):
            self._as(name)
            with self.subTest(person=name):
                self.assertEqual({one["calculation_log"] for one in self._grid()["rowData"]},
                                 {f"{person} line", f"{person} line in a section", f"{person} coded"})

    # -- 15.100 --------------------------------------------------------
    def test_15_100_a_number_that_is_no_key(self) -> None:
        """
        Scenario 15.100: a line whose number can't be a key of its model.
        Given: a model with a day for a key, which everybody reads, and a line with a number for it.
        When:  Ada and a superuser read the table and open the run in the log tree.
        Then:  both answer: Ada gets the lines of her own run alone, the superuser gets this one too.
        """
        self._line("day_15s", "Of no day", content_type=ContentType.objects.get_for_model(LogDatedCalc), object_id=7)
        for name, seen in (("ada", False), ("root", True)):
            self._as(name)
            with self.subTest(person=name):
                self.assertEqual("Of no day" in {one["calculation_log"] for one in self._grid()["rowData"]}, seen)
                self.assertEqual(bool(self._tree("day_15s")), seen)

    # -- 15.101 --------------------------------------------------------
    def test_15_101_a_text_for_a_key(self) -> None:
        """
        Scenario 15.101: records whose key is a text.
        Given: a run on one that only Ada may read, and on one that only Bob may read.
        When:  Ada reads the table and opens both runs in the log tree.
        Then:  she gets the first run alone, in both.
        """
        kind = ContentType.objects.get_for_model(LogCodedCalc)
        for key, reader in ((70001, "ada"), (70002, "bob")):
            LogCodedCalc.objects.create(code=str(key), reader=reader)
            self._line(f"code_{key}", f"Coded {reader}", content_type=kind, object_id=key)
        self._as("ada")
        texts = {one["calculation_log"] for one in self._grid()["rowData"]}
        self.assertEqual({text for text in texts if text.startswith("Coded")}, {"Coded ada"})
        self.assertEqual((len(self._tree("code_70001")), self._tree("code_70002")), (1, set()))
