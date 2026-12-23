"""What an audit entry says about its record beside the payload follows the payload's decision.

Intent (docs/history-and-audit/audit logs.md): the payload of an entry holds the fields the caller may read on its
record. The entry also names the record, repeats its state and its error, and carries a traceback. These are made of the
same values, so they are given out by the same decision, asked once per entry:

* a model field: when the caller may read it;
* ``short_description``: to every reader of the record, as the record itself and an export give it;
* any other text worked out from the record: when nothing of the record is hidden from the caller;
* why a run failed (``details.error_message``, ``error_traceback``): when the record's own error fields are readable.

Without a name to give, the entry says ``<model> #<key>``.

Cluster 6z -- scenarios 6.189-6.197. Type: E.
Covers: lex/audit_logging/serializers/AuditLogSerializer.py, lex/api/serializers/base_serializers.py
        (``to_representation``), lex/api/security.py (``reason_shown``), lex/api/filter_policy.py (``check_filter``),
        lex/api/views/model_entries/filter_backends.py, lex/api/views/file_operations/ModelExport.py.
Run: python -m lex pytest lex/test_project/tests/audit_logging/test_6z_entry_texts_follow_the_payload.py -v
"""

from __future__ import annotations

import base64
import io
import json
from unittest import mock
from urllib.parse import urlencode

import pandas
import pytest
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext

from lex.audit_logging.models.AuditLog import AuditLog
from lex.audit_logging.models.AuditLogStatus import AuditLogStatus
from lex.audit_logging.utils.content_types import safe_get_content_type
from lex.test_project.tests._e2e_test_case import E2ETestCase, sign_in

from .models import AUDIT_REASON_HIDDEN, AuditEntryPointer, AuditReasonHidden

pytestmark = pytest.mark.audit_logging

NAME, WHY, TRACE = "Hiddenname", "Hiddenreason", "Traceback: Hiddenreason"


class TestCluster06z_EntryTextsFollowThePayload(E2ETestCase):
    """6.189-6.197: names, states, errors and tracebacks beside the payload."""

    e2e_models = [AuditReasonHidden, AuditEntryPointer]
    e2e_framework_models = [AuditLog, AuditLogStatus]

    def setUp(self) -> None:
        super().setUp()
        AuditLog.objects.all().delete()
        self.people = {name: User.objects.create_user(username=name, password="pw") for name in ("clerk", "reader")}

    def _entry(self, hides: str, **payload) -> AuditLog:
        """A failed change of a record that hides ``hides`` from the reader."""
        record = AuditReasonHidden.objects.create(name=NAME, calculation_error_message=WHY, length=5, hides=hides)
        whole = {"id": record.pk, "id_field": "id", "name": NAME, "calculation_error_message": WHY, "length": 5,
                 "hides": hides, "is_calculated": "ERROR", "error_message": WHY, **payload}
        entry = AuditLog.objects.create(author="clerk", resource=AUDIT_REASON_HIDDEN, action="update", payload=whole,
                                        content_type=safe_get_content_type(AuditReasonHidden), object_id=record.pk)
        AuditLogStatus.objects.create(audit_log=entry, status="failure", error_traceback=TRACE)
        return entry

    def _seen(self, who: str, entry: AuditLog) -> dict[str, dict]:
        """The entry as ``who`` gets it: in the list, by its key and in the grid."""
        sign_in(self.client, self.people[who])
        listed = self.client.get(self.url_list("auditlog"), {"page": 1, "perPage": 100}).json()
        grid = self.client.post(self.url_list("auditlog"), {"request": {"startRow": 0, "endRow": 50}}, format="json")
        rows = {"list": listed["results"] if isinstance(listed, dict) else listed, "grid": grid.json()["rowData"]}
        seen = {where: next(one for one in found if one["id"] == entry.pk) for where, found in rows.items()}
        return {**seen, "single": self.client.get(self.url_detail("auditlog", entry.pk)).json()}

    # -- 6.189 ---------------------------------------------------------
    def test_6_189_a_hidden_name_is_not_the_entrys_name(self) -> None:
        """
        Scenario 6.189: an entry of a record whose name the caller may not read.
        Given: a record that hides `name` from the reader, and an entry with its values and a text made of them.
        When:  the clerk and the reader read the entry in the list, by its key and in the grid.
        Then:  the clerk gets the name; the reader gets `<model> #<key>` and the hidden name nowhere in the entry.
        """
        entry = self._entry("name", display=f"{NAME}, made")
        for where, seen in self._seen("clerk", entry).items():
            with self.subTest(who="clerk", where=where):
                self.assertEqual(seen["calculation_record"]["display_name"], NAME)
                self.assertEqual(seen["calculation_record"]["details"], {"is_calculated": "ERROR", "error_message": WHY})
        for where, seen in self._seen("reader", entry).items():
            with self.subTest(who="reader", where=where):
                self.assertEqual(seen["calculation_record"]["display_name"], f"{AUDIT_REASON_HIDDEN} #{entry.object_id}")
                self.assertEqual(seen["payload"]["length"], 5)
                self.assertNotIn(NAME, json.dumps(seen))

    # -- 6.190 ---------------------------------------------------------
    def test_6_190_a_hidden_error_is_not_told_beside_the_payload(self) -> None:
        """
        Scenario 6.190: an entry of a failed run whose error message the caller may not read.
        Given: a record that hides its error message from the reader; one that hides its length only.
        When:  both people read the entries, and the entries' states in `auditlogstatus`.
        Then:  of the first the reader learns that it failed, not why; the clerk, and the reader of the second, get the
               traceback, as before.
        """
        hidden, other = self._entry("calculation_error_message"), self._entry("length")
        for where, seen in self._seen("reader", hidden).items():
            with self.subTest(where=where):
                self.assertEqual((seen["status"], seen["error_traceback"]), ("failure", None))
                self.assertNotIn(WHY, json.dumps(seen))
                self.assertEqual(seen["calculation_record"]["display_name"], NAME, "what may be read is still told")
        self.assertEqual({one["error_traceback"] for one in self._seen("reader", other).values()}, {TRACE})
        self.assertEqual({one["error_traceback"] for one in self._seen("clerk", hidden).values()}, {TRACE})

        def told(who):
            sign_in(self.client, self.people[who])
            found = self.client.get(self.url_list("auditlogstatus"), {"page": 1, "perPage": 100}).json()
            found = found["results"] if isinstance(found, dict) else found
            for one in found:
                again = self.client.get(self.url_detail("auditlogstatus", one["id"])).json()
                self.assertEqual(again["error_traceback"], one["error_traceback"])
            return {one["audit_log"]: (one["status"], one["error_traceback"]) for one in found}

        self.assertEqual(told("clerk"), {hidden.pk: ("failure", TRACE), other.pk: ("failure", TRACE)})
        self.assertEqual(told("reader"), {hidden.pk: ("failure", None), other.pk: ("failure", TRACE)})

    # -- 6.191 ---------------------------------------------------------
    def test_6_191_the_records_own_text_names_it_to_its_readers(self) -> None:
        """
        Scenario 6.191: an entry whose payload holds the record's `short_description`.
        Given: a record that hides `name` from the reader and says of itself what its `__str__` says.
        When:  the reader reads the entry, and the record itself.
        Then:  the entry names it by that text, which the record gives the reader as well.
        """
        entry = self._entry("name", short_description="Berth of length 5")
        for where, seen in self._seen("reader", entry).items():
            with self.subTest(where=where):
                self.assertEqual(seen["calculation_record"]["display_name"], "Berth of length 5")
        record = self.client.get(self.url_detail(AUDIT_REASON_HIDDEN, entry.object_id)).json()
        self.assertEqual(record["short_description"], "Berth of length 5")
        self.assertNotIn("name", record)

    # -- 6.192 ---------------------------------------------------------
    def test_6_192_a_longer_list_asks_no_more_often(self) -> None:
        """
        Scenario 6.192: a page of 100 entries, and of 100 states.
        Given: 10 entries of failed runs, then 100, that hide something from the reader.
        When:  the reader lists `auditlog` and `auditlogstatus`.
        Then:  an entry takes no more queries than two, and a state no more than one.
        """
        def queries(model, size):
            sign_in(self.client, self.people["reader"])
            self.client.get(self.url_list(model), {"page": 1, "perPage": 100})
            with CaptureQueriesContext(connection) as asked:
                found = self.client.get(self.url_list(model), {"page": 1, "perPage": 100}).json()
            self.assertEqual(len(found["results"] if isinstance(found, dict) else found), size)
            return len(asked)

        counts = {}
        for size in (10, 100):
            while AuditLog.objects.count() < size:
                self._entry("name")
            counts[size] = {model: queries(model, size) for model in ("auditlog", "auditlogstatus")}
        for model, before in (("auditlog", 2), ("auditlogstatus", 1)):
            self.assertLessEqual((counts[100][model] - counts[10][model]) / 90, before, model)

    # -- 6.195 ---------------------------------------------------------
    def test_6_195_an_entry_that_cannot_be_judged(self) -> None:
        """
        Scenario 6.195: what the reader may see of an entry can't be worked out.
        Given: an entry of a failed run, and an error in the code that judges its payload.
        When:  a person who may read all of the record reads the entry.
        Then:  it is there, named by its key alone, without a payload and without a traceback.
        """
        entry = self._entry("length")
        with mock.patch("lex.api.serializers.base_serializers.LexSerializer._get_audit_log_payload_visible_fields",
                        side_effect=RuntimeError("no answer")):
            for where, seen in self._seen("clerk", entry).items():
                with self.subTest(where=where):
                    self.assertEqual((seen["payload"], seen["error_traceback"]), ({}, None))
                    self.assertNotIn(NAME, json.dumps(seen))
                    self.assertIn(f"#{entry.object_id}", seen["calculation_record"]["display_name"])

    # -- 6.196 ---------------------------------------------------------
    def test_6_196_the_entries_of_one_record(self) -> None:
        """
        Scenario 6.196: the Audit Log tab of a record's page, which asks for the entries with the record's key.
        Given: an entry of a record that hides its name from the reader, and one of a record they may not read.
        When:  the reader, the clerk and a superuser list the entries of each, as rows, as keys only, in the grid, in
               groups; and the reader compares anything else of the payload.
        Then:  the first record's entry is there for everybody. Of the second the reader gets no entry, no group and
               no count, like for a key that no record has. Every other comparison is refused.
        """
        first, second = self._entry("name"), self._entry("everything")
        self.people["root"] = User.objects.create_superuser(username="root", password="pw")
        groups = {"startRow": 0, "endRow": 50, "rowGroupCols": [{"id": "action", "field": "action"}], "groupKeys": []}

        def found(key, lookup="payload.id"):
            asked = {"resource": AUDIT_REASON_HIDDEN, lookup: key}
            rows = self.client.get(self.url_list("auditlog"), {
                **asked, "page": 1, "perPage": 1000, "ordering": "-date", "serializer": "default"}).json()
            keys = self.client.get(self.url_list("auditlog"), {**asked, "pk_only": "true"}).json()
            query = "?" + urlencode(asked)
            grid = self.client.post(self.url_list("auditlog") + query, {"request": {"startRow": 0, "endRow": 50}},
                                    format="json").json()
            grouped = self.client.post(self.url_list("auditlog") + query, {"request": groups}, format="json").json()
            for column in ("author", "payload"):  # this table lists no values
                values = self.client.post(self.url_filter_values("auditlog") + query, {"field": column}, format="json")
                self.assertEqual(values.status_code, 400, values.content[:200])
            ids = [one["id"] for one in rows["results"]]
            self.assertEqual((rows["count"], keys["ids"], [one["id"] for one in grid["rowData"]]), (len(ids), ids, ids))
            self.assertEqual(len(grouped["rowData"]), len(ids))
            return ids

        for who, seen in (("reader", []), ("clerk", [second.pk]), ("root", None)):
            sign_in(self.client, self.people[who])
            with self.subTest(who=who):
                for lookup in ("payload.id", "payload.id__exact", "payload.id__in"):
                    self.assertEqual(found(first.object_id, lookup), [first.pk])
                    if seen is not None:
                        self.assertEqual(found(second.object_id, lookup), seen)
                self.assertEqual(found(987654), [])
        sign_in(self.client, self.people["reader"])
        for lookup in ("payload.name", "payload", "payload__contains", "payload.id!", "payload.id__gt", "payload.id__isnull",
                       "payload.id.x", "payload.updates.id", "payload.id__startswith"):
            with self.subTest(lookup=lookup):
                refused = self.client.get(self.url_list("auditlog"), {lookup: "1"})
                self.assertEqual(refused.status_code, 400, refused.content[:200])
        refused = self.client.get(self.url_list("auditlog"), {"ordering": "payload.id"})
        self.assertEqual(refused.status_code, 400)

    # -- 6.197 ---------------------------------------------------------
    def test_6_197_the_run_a_record_failed_with(self) -> None:
        """
        Scenario 6.197: the page of a record whose calculation failed, which asks for its last run in the audit log.
        Given: entries with the ids of failed runs, of a record the reader may read and of one they may not.
        When:  the reader asks for the newest entry of each record's runs that ended in a failure.
        Then:  they get the first one's, and none of the second's.
        """
        for hides, count in (("name", 1), ("everything", 0)):
            entry = self._entry(hides)
            run = f"{AUDIT_REASON_HIDDEN}_{entry.object_id}_"
            AuditLog.objects.filter(pk=entry.pk).update(calculation_id=f"{run}update_1")
            sign_in(self.client, self.people["reader"])
            answer = self.client.get(self.url_list("auditlog"), {
                "calculation_id__startswith": run, "status_records.status": "failure", "page": 1, "perPage": 1,
                "ordering": "-id"})
            self.assertEqual(answer.status_code, 200, answer.content[:200])
            self.assertEqual(answer.json()["count"], count)

    # -- 6.193 ---------------------------------------------------------
    def test_6_193_neither_an_export_nor_a_filter_tells_it(self) -> None:
        """
        Scenario 6.193: the reader exports the entries and their states, and filters the states by the traceback.
        Given: an entry of a record that hides its name and its error message from the reader.
        When:  the reader exports `auditlog` and `auditlogstatus`, and filters `auditlogstatus` by its traceback.
        Then:  neither file holds the hidden values, and the filter is refused.
        """
        self._entry("name,calculation_error_message")
        sign_in(self.client, self.people["reader"])
        for model in ("auditlog", "auditlogstatus"):
            with self.subTest(model=model):
                answer = self.client.post(self.url_export(model), data={}, format="json")
                self.assertEqual(answer.status_code, 200)
                body = b"".join(answer.streaming_content) if answer.streaming else answer.content
                cells = pandas.read_excel(io.BytesIO(body)).to_csv()
                self.assertIn("failure" if model == "auditlogstatus" else "clerk", cells)
                self.assertNotIn(NAME, cells)
                self.assertNotIn(WHY, cells)
        refused = self.client.get(self.url_list("auditlogstatus"), {"error_traceback__icontains": "Hidden"})
        self.assertEqual(refused.status_code, 400, refused.content[:200])

    # -- 6.194 ---------------------------------------------------------
    def test_6_194_an_export_gives_what_the_api_gives(self) -> None:
        """
        Scenario 6.194: the columns of an entry and of its state, in the ways to export them.
        Given: an entry of a record that hides its name and its error message from the reader, and a record of the
               project that points at the entry; and the same for an entry the reader may not read at all.
        When:  both people export the entry and its state without a grid, from the grid, by ticked rows, inside a
               group, and through the record that points at it.
        Then:  every cell is what the API gives them for that entry; groups by the payload or the traceback are refused.
        """
        entry = self._entry("name,calculation_error_message")
        state, unread = entry.status_records.get(), self._entry("everything")
        for one in (entry, unread):
            AuditEntryPointer.objects.create(entry=one)
        columns = ["id", "author", "payload", "calculation_record", "status", "error_traceback", "duration"]

        def rows(answer):
            self.assertEqual(answer.status_code, 200)
            cells = pandas.read_excel(io.BytesIO(b"".join(answer.streaming_content))).astype(object)
            return cells.where(cells.notna(), None).to_dict("records")

        def grid(model, *names, ticked=None, **request):
            body = {"ag_export": {
                "request": {"startRow": 0, "endRow": 50, **request},
                "columns": [{"dataKey": name, "headerName": name} for name in names]}}
            if ticked:
                body["filtered_export"] = base64.b64encode(f"ids={ticked}".encode()).decode()
            return self.client.post(self.url_export(model), data=body, format="json")

        def text(value):
            return str(value) if isinstance(value, dict) else value

        for who in ("clerk", "reader"):
            seen = self._seen(who, entry)["single"]
            told = self.client.get(self.url_detail("auditlogstatus", state.pk)).json()["error_traceback"]
            self.assertEqual((told, NAME in str(seen)), (TRACE, True) if who == "clerk" else (None, False))
            group = {"rowGroupCols": [{"id": "resource", "field": "resource"}], "groupKeys": [AUDIT_REASON_HIDDEN]}
            for way, answer in {"grid": grid("auditlog", *columns), "ticked": grid("auditlog", *columns, ticked=entry.pk),
                                "group": grid("auditlog", *columns, **group)}.items():
                with self.subTest(who=who, way=way):
                    row = next(one for one in rows(answer) if one["id"] == entry.pk)
                    for name in columns:
                        self.assertEqual(row[name], text(seen[name]), name)
            plain = next(one for one in rows(self.client.post(self.url_export("auditlog"), {}, format="json"))
                         if one["id"] == entry.pk)
            self.assertEqual(plain["payload"], str(seen["payload"]))
            for answer in (self.client.post(self.url_export("auditlogstatus"), {}, format="json"),
                           grid("auditlogstatus", "id", "error_traceback"),
                           grid("auditlogstatus", "id", "error_traceback", ticked=state.pk)):
                row = next(one for one in rows(answer) if one["id"] == state.pk)
                self.assertEqual(row["error_traceback"], told)
            with mock.patch("lex.core.models.LexModel.UserContext._resolve_keycloak_scopes",
                            return_value={"export", "read", "list"}):
                row, other = rows(grid("auditentrypointer", "id", "entry__payload", "entry.author", "entry.calculation_record"))
            del row["id"]
            self.assertEqual(row, {"entry__payload": str(seen["payload"]), "entry.author": "clerk",
                                   "entry.calculation_record": str(seen["calculation_record"])})
            self.assertEqual(other["entry.author"], "clerk" if who == "clerk" else None)
            for model, field in (("auditlog", "payload"), ("auditlogstatus", "error_traceback")):
                refused = grid(model, field, rowGroupCols=[{"id": field, "field": field}])
                self.assertEqual(refused.status_code, 400)
