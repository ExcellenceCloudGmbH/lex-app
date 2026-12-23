"""The history of a record: each version, and each record of a version, by its own values.

Intent: ``permission_read`` may answer by a value that changed. A version, and what was recorded about it before a
correction, is shown to whoever may read those values. A project's own serializer and a model's own ``__init__`` work
in a history as they do for a stored record, and a history says no more than "not found" about a record that is not
the caller's to read.
Cluster 5p -- scenarios 5.130-5.135. Type: E.
Covers: lex/api/views/model_entries/History.py, lex/api/serializers/base_serializers.py (``_unwrap_instance``,
``_get_base_user_context``, ``model2serializer``, ``_wrap_custom_serializer``).
Run: python -m lex pytest lex/test_project/tests/history/test_5p_versions_judged_one_by_one.py -v
"""

from __future__ import annotations

import json
import os
from unittest import mock

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework import serializers
from simple_history import register

from lex.core.models.LexModel import LexModel, PermissionResult
from lex.core.services.StandardHistory import StandardHistory
from lex.process_admin.utils.model_registration import ModelRegistration
from lex.test_project.tests._e2e_test_case import E2ETestCase

from .models import ALL_MODELS, HistPart, HistSlot

pytestmark = pytest.mark.history

SLOT = "histslot"


class TestCluster05p_VersionsJudgedOneByOne(E2ETestCase):
    e2e_models = [*ALL_MODELS, HistSlot, HistPart]

    @classmethod
    def setUpClass(cls):
        if not hasattr(HistPart, "history"):
            register(HistPart, records_class=StandardHistory, excluded_fields=["status"])
            ModelRegistration._register_standard_model(HistPart, [])
        super().setUpClass()

    def setUp(self):
        super().setUp()
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("LEX_SEC_", "LEX_LEGACY_SECURITY"))}
        patcher = mock.patch.dict(os.environ, clean, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(setattr, HistSlot, "refuses", "")

    @staticmethod
    def _slot(*versions) -> HistSlot:
        slot = HistSlot()
        for title, state in versions:
            slot.title, slot.status = title, state
            slot.save()
        return slot

    def _history(self, key, **query):
        answer = self.client.get(self.url_history(SLOT, key), query)
        self.assertEqual(answer.status_code, 200, answer.content[:300])
        return answer.data

    # -- 5.130 ---------------------------------------------------------
    def test_5_130_the_records_of_a_version_are_judged_one_by_one(self):
        """
        Scenario 5.130: a version that was corrected
        Given: a version first recorded as closed, with a reason, and corrected to an open one
        When: the history is read by a user who may read open ones, and by one who may read all
        Then: the first gets the version with its last record alone; the second gets both records
        """
        slot = self._slot(("Private title", "closed"))
        row = HistSlot.history.model.objects.get(number=slot.pk)
        row.history_change_reason = "Private reason"
        row.save()
        row.status, row.title, row.history_change_reason = "open", "Fine", "Corrected"
        row.save()
        HistSlot.objects.filter(pk=slot.pk).update(status="open")

        version, = self._history(slot.pk)
        with mock.patch.object(HistSlot, "permission_read", lambda self, uc: PermissionResult.allow_all("all")):
            whole, = self._history(slot.pk)
        self.assertEqual(version["snapshot"]["title"], "Fine")
        self.assertGreater(len(whole["system_history"]), 1)
        self.assertEqual(version["system_history"], whole["system_history"][:1])
        self.assertNotIn("Private", json.dumps(version, default=str))

    # -- 5.131 ---------------------------------------------------------
    def test_5_131_a_projects_serializer_has_its_version(self):
        """
        Scenario 5.131: a project's default serializer that reads ``self.instance``
        Given: a record with two versions, and a serializer that uses its instance, itself and in a nested one
        When: the history is read, now and with as_of
        Then: every version carries its own title, and more versions read the user's groups no more often
        """
        class Nested(serializers.Serializer):
            said = serializers.SerializerMethodField()

            def get_said(self, obj):
                return f"nested {self.parent.instance.title}"

        class Own(serializers.ModelSerializer):
            said = serializers.SerializerMethodField()
            inner = Nested(source="*")

            class Meta:
                model = HistSlot
                fields = ["title", "said", "inner"]

            def get_said(self, obj):
                return f"own {self.instance.title}"

        slot = self._slot(("One", "open"), ("Two", "open"))
        with mock.patch.object(HistSlot, "api_serializers", {"default": Own}, create=True):
            for query in ({}, {"as_of": timezone.now().isoformat()}):
                with self.subTest(query=list(query)):
                    said = [(row["snapshot"]["said"], row["snapshot"]["inner"]["said"])
                            for row in self._history(slot.pk, **query)]
                    self.assertEqual(said, [("own Two", "nested Two"), ("own One", "nested One")])

        def cost() -> int:
            with CaptureQueriesContext(connection) as queries:
                self._history(slot.pk)
            return sum("auth_group" in query["sql"] for query in queries)

        before = cost()
        for title in ("Three", "Four", "Five"):
            slot.title = title
            slot.save()
        self.assertEqual(cost(), before)

    # -- 5.132 ---------------------------------------------------------
    def test_5_132_a_model_with_an_init_of_its_own(self):
        """
        Scenario 5.132: the record a version describes is made as Django makes one it read
        Given: a model whose ``__init__`` refuses values by name, and a record with an open, a closed, an open version
        When: its history is read, now and with as_of, and the grid of its versions
        Then: the open versions have their values, the closed one has none, and the rule never saw a new record
        """
        slot = self._slot(("One", "open"), ("Shut", "closed"), ("Three", "open"))
        HistSlot.refuses, HistSlot.built = "names", []
        for query in ({}, {"as_of": timezone.now().isoformat()}):
            with self.subTest(query=list(query)):
                rows = self._history(slot.pk, **query)
                self.assertEqual([row["snapshot"].get("title") for row in rows], ["Three", None, "One"])
                self.assertEqual(rows[0]["snapshot"]["number"], slot.pk)
        grid = self.client.get(self.url_list("historicalhistslot"))
        self.assertEqual({row["title"] for row in self.extract_results(grid.data)}, {"Three", "One"})
        self.assertEqual(set(HistSlot.built), {False})

    # -- 5.133 ---------------------------------------------------------
    def test_5_133_a_version_whose_record_cannot_be_built(self):
        """
        Scenario 5.133: a model whose ``__init__`` refuses every stored value
        Given: the versions of a deleted record of it
        When: its history is read, with LEX_SEC_FAIL_CLOSED on and off
        Then: the history is withheld and the log names the model; with the switch off the error is raised
        """
        slot = self._slot(("One", "open"))
        key = slot.pk
        slot.delete()
        HistSlot.refuses = "all"
        with self.assertLogs("lex.api", "ERROR") as logs:
            self.assertEqual(self.client.get(self.url_history(SLOT, key)).status_code, 404)
        self.assertIn("HistSlot", logs.output[0])
        with mock.patch.dict(os.environ, {"LEX_SEC_FAIL_CLOSED": "false"}):
            self.client.raise_request_exception = False
            self.assertEqual(self.client.get(self.url_history(SLOT, key)).status_code, 500)

    # -- 5.134 ---------------------------------------------------------
    def test_5_134_a_key_with_another_name_and_a_record_that_never_was(self):
        """
        Scenario 5.134: a model whose key is not called id
        Given: an open and a closed record of it; then a default serializer of the project's own that lists its fields
        When: the grid is read, and the history of the closed record and of one that never existed
        Then: the open row comes with its key under its own name and no field id; both histories answer the same 404
        """
        slot, closed = self._slot(("One", "open")), self._slot(("Two", "closed"))

        class Own(serializers.ModelSerializer):
            class Meta:
                model = HistSlot
                fields = ["number", "title"]

        for own in (None, {"default": Own}):
            with self.subTest(own=bool(own)), mock.patch.object(HistSlot, "api_serializers", own, create=True):
                answer = self.client.get(self.url_list(SLOT))
                self.assertEqual(answer.status_code, 200)
                row, = self.extract_results(answer.data)
                self.assertEqual((row["number"], row["title"], row["id_field"]), (slot.pk, "One", "number"))
                self.assertNotIn("id", row)
        unread, missing = (self.client.get(self.url_history(SLOT, key)) for key in (closed.pk, 99999))
        self.assertEqual((unread.status_code, unread.content), (404, missing.content))
        self.assertEqual(missing.status_code, 404)

    # -- 5.135 ---------------------------------------------------------
    def test_5_135_a_history_that_leaves_a_field_out(self):
        """
        Scenario 5.135: a rule that reads a field the history leaves out
        Given: an open and a closed record of a model whose history leaves out the status its rule reads
        When: their versions are read as a table, and their histories; then the open record is gone; then the model
              has the default rule
        Then: a version is judged by the status its record has now; without the record it is withheld, and with
              LEX_SEC_FAIL_CLOSED off judged by the default; under the default rule nothing changes
        """
        opened, closed = HistPart.objects.create(title="One"), HistPart.objects.create(title="Two", status="closed")
        self.assertFalse(hasattr(HistPart.history.model.objects.first(), "status"))

        def titles():
            return {row["title"] for row in self.extract_results(self.client.get(self.url_list("historicalhistpart")).data)}

        self.assertEqual(titles(), {"One"})
        self.assertEqual([row["snapshot"]["title"] for row in self.client.get(
            self.url_history("histpart", opened.pk)).data], ["One"])
        self.assertEqual(self.client.get(self.url_history("histpart", closed.pk)).status_code, 404)
        HistPart.objects.filter(pk=opened.pk).delete()
        with self.assertLogs("lex.api", "ERROR"):
            self.assertEqual(titles(), set())
        with mock.patch.dict(os.environ, {"LEX_SEC_FAIL_CLOSED": "false"}):
            self.assertIn("One", titles())
        scopes = mock.patch(
            "lex.core.models.LexModel.UserContext._resolve_keycloak_scopes", return_value={"read", "list"})
        grants = mock.patch(
            "lex.api.views.model_entries.filter_backends.UserReadRestrictionFilterBackend.readable_ids", return_value=None)
        with mock.patch.object(HistPart, "permission_read", LexModel.permission_read), scopes, grants:
            self.assertEqual(titles(), {"One", "Two"})

    # -- 5.136 ---------------------------------------------------------
    def test_5_136_an_id_the_serializer_declares(self):
        """
        Scenario 5.136: a model whose key is not called id, and a serializer that declares an ``id``
        Given: a serializer with an ``id`` of its own, which its field list doesn't name
        When: it is made ready for the API
        Then: the record carries that ``id``; a serializer without one gives none
        """
        from lex.api.serializers.base_serializers import _wrap_custom_serializer

        class Plain(serializers.ModelSerializer):
            class Meta:
                model = HistSlot
                fields = ["title"]

        class Own(serializers.ModelSerializer):
            id = serializers.SerializerMethodField()
            Meta = Plain.Meta

            def get_id(self, obj):
                return f"slot-{obj.pk}"

        slot = HistSlot.objects.create(title="One")
        self.assertEqual(_wrap_custom_serializer(Own, HistSlot)(slot).data["id"], f"slot-{slot.pk}")
        self.assertNotIn("id", _wrap_custom_serializer(Plain, HistSlot)(slot).data)

    # -- 5.137 ---------------------------------------------------------
    def test_5_137_a_refused_version_keeps_its_records_to_itself(self):
        """
        Scenario 5.137: a version that was corrected to a closed one
        Given: an open record, whose version was first recorded as open and corrected to closed
        When: its history is read
        Then: the version has neither values nor reason, nor the earlier records it could be read by
        """
        slot = self._slot(("One", "open"))
        row = HistSlot.history.model.objects.get(number=slot.pk)
        row.status, row.history_change_reason = "closed", "Private reason"
        row.save()
        HistSlot.objects.filter(pk=slot.pk).update(status="open")
        version, = self._history(slot.pk)
        self.assertEqual((version["snapshot"], version["system_history"], version["change_reason"]), ({}, [], None))

    # -- 5.138 ---------------------------------------------------------
    def test_5_138_one_version_that_cannot_be_built(self):
        """
        Scenario 5.138: a model that refuses the values of one version
        Given: an open record with two versions, the first with a title its ``__init__`` refuses
        When: its history and the table of versions are read
        Then: that version comes without values, and is missing in the table; the other is there
        """
        slot = self._slot(("Odd", "open"), ("Two", "open"))
        HistSlot.refuses = "Odd"
        with self.assertLogs("lex.api", "ERROR"):
            self.assertEqual([row["snapshot"].get("title") for row in self._history(slot.pk)], ["Two", None])
            grid = self.client.get(self.url_list("historicalhistslot"))
        self.assertEqual([row["title"] for row in self.extract_results(grid.data)], ["Two"])

    # -- 5.139 ---------------------------------------------------------
    def test_5_139_a_deleted_record_is_judged_by_its_last_version(self):
        """
        Scenario 5.139: the history of a record that is gone
        Given: two deleted records: one was closed at last, one was closed first and open at last
        When: their histories are read
        Then: the first isn't found, as if it had never existed; of the second the open versions have their values
        """
        shut, opened = self._slot(("One", "open"), ("Two", "closed")), self._slot(("Three", "closed"), ("Four", "open"))
        keys = shut.pk, opened.pk
        shut.delete()
        opened.delete()
        self.assertEqual(self.client.get(self.url_history(SLOT, keys[0])).status_code, 404)
        titles = {row["snapshot"].get("title") for row in self._history(keys[1])}
        self.assertEqual(titles, {"Four", None})
