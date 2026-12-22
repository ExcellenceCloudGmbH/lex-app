"""Every version in a history table is judged by its own values.

Intent: ``permission_read`` may answer by a value that changed between two
versions of a record. The read filter remembers its answers for one request, so
that a page doesn't ask twice; an answer remembered for one version, or for the
record as it is now, must not decide another. Otherwise a version shows a field
that it hides, or hides one that it shows. Asked of the grid, the GET list,
``as_of``, and a request that also filters or groups.
Cluster 14o — scenarios 14.113–14.118. Type: E.
Covers: lex/api/security.py (``_memo_key``), lex/api/serializers/base_serializers.py (``_unwrap_instance``),
lex/api/views/model_entries/filter_backends.py (``judged_rows``),
lex/api/filter_policy.py (``known_unreadable``).
Run: python -m lex pytest lex/test_project/tests/queries/test_14o_versions_judged_apart.py -v
"""

from __future__ import annotations

import os
from types import SimpleNamespace
from unittest import mock

import pytest
from django.utils import timezone
from rest_framework import status

from lex.api.security import recalled, remember
from lex.api.serializers.base_serializers import LexSerializer
from lex.test_project.tests._e2e_test_case import E2ETestCase

from .models import ALL_MODELS, SEALED_ITEM, SEALED_MODELS, QuerySealedItem

pytestmark = pytest.mark.queries

HISTORY = "historicalquerysealeditem"


class TestCluster14o_VersionsJudgedApart(E2ETestCase):
    """Cluster 14o: the answer for one version never decides another."""

    e2e_models = [*ALL_MODELS, *SEALED_MODELS]

    def setUp(self):
        super().setUp()
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("LEX_SEC_", "LEX_LEGACY_SECURITY"))}
        patcher = mock.patch.dict(os.environ, clean, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        # One record that was open and is sealed now, and one the other way round.
        self.closing = QuerySealedItem.objects.create(name="closing", amount=500)
        self.closing.state = "sealed"
        self.closing.save()
        self.opening = QuerySealedItem.objects.create(name="opening", state="sealed", amount=77)
        self.opening.state = "open"
        self.opening.save()

    # -- helpers -------------------------------------------------------

    def _grid(self, model=HISTORY, query="", **request):
        payload = {
            "startRow": 0, "endRow": 100, "rowGroupCols": [], "groupKeys": [], "pivotCols": [], "pivotMode": False,
            "valueCols": [], "sortModel": [], "filterModel": {}, **request,
        }
        return self.client.post(self.url_list(model) + query, {"request": payload}, format="json")

    def _versions(self, resp) -> set:
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.content[:300])
        body = resp.json()
        rows = body if isinstance(body, list) else body.get("rowData", body.get("results"))
        return {(row["name"], row["state"], row.get("amount")) for row in rows}

    BY_ITS_OWN_STATE = {
        ("closing", "open", 500), ("closing", "sealed", None), ("opening", "sealed", None), ("opening", "open", 77),
    }

    # -- 14.113 --------------------------------------------------------
    def test_14_113_the_grid(self):
        """
        Scenario 14.113: the grid of a history table
        Given: a record that was open and is sealed now, and one that was sealed and is open now
        When: the grid is asked for their versions, in either order
        Then: every version shows its amount by its own state
        """
        for sort in ("asc", "desc"):
            resp = self._grid(sortModel=[{"colId": "history_id", "sort": sort}])
            self.assertEqual(self._versions(resp), self.BY_ITS_OWN_STATE)

    # -- 14.114 --------------------------------------------------------
    def test_14_114_the_plain_list(self):
        """
        Scenario 14.114: the GET list of a history table
        Given: the same records
        When: the versions are listed, in either order
        Then: every version shows its amount by its own state
        """
        for order in ("history_id", "-history_id"):
            resp = self.client.get(self.url_list(HISTORY), {"ordering": order})
            self.assertEqual(self._versions(resp), self.BY_ITS_OWN_STATE)

    # -- 14.115 --------------------------------------------------------
    def test_14_115_the_filter_pass(self):
        """
        Scenario 14.115: a request that judges the versions before it lists them
        Given: versions that may not be read, next to versions of the same record that may
        When: the versions are filtered and sorted by the name
        Then: exactly the readable versions are listed, and the amount is refused as a filter
        """
        gone = QuerySealedItem.objects.create(name="gone", amount=1)
        gone.state = "withheld"
        gone.save()
        back = QuerySealedItem.objects.create(name="back", state="withheld", amount=2)
        back.state = "open"
        back.save()
        expected = self.BY_ITS_OWN_STATE | {("gone", "open", 1), ("back", "open", 2)}
        by_name = {"name": {"filterType": "text", "type": "notEqual", "filter": "x"}}
        resp = self._grid(filterModel=by_name, sortModel=[{"colId": "name", "sort": "asc"}])
        self.assertEqual(self._versions(resp), expected)
        self.assertEqual(self._versions(self.client.get(self.url_list(HISTORY), {"ordering": "name"})), expected)
        refused = self._grid(filterModel={"amount": {"filterType": "number", "type": "greaterThan", "filter": 1}})
        self.assertEqual(refused.status_code, status.HTTP_400_BAD_REQUEST)

    # -- 14.116 --------------------------------------------------------
    def test_14_116_the_list_as_of_a_moment(self):
        """
        Scenario 14.116: ``as_of``
        Given: a moment at which the two records had their earlier state
        When: the list is asked for as of that moment, and as of now
        Then: each answer goes by the state the records had then
        """
        now = timezone.now()
        history = QuerySealedItem.history.model
        earlier, later = now - timezone.timedelta(days=2), now - timezone.timedelta(days=1)
        for item in (self.closing, self.opening):
            first, second = history.objects.filter(id=item.pk).order_by("history_id")
            history.objects.filter(pk=first.pk).update(valid_from=earlier, valid_to=later)
            history.objects.filter(pk=second.pk).update(valid_from=later, valid_to=None)
        then = {"as_of": (later - timezone.timedelta(hours=1)).isoformat()}
        self.assertEqual(
            self._versions(self.client.get(self.url_list(SEALED_ITEM), then)),
            {("closing", "open", 500), ("opening", "sealed", None)},
        )
        self.assertEqual(
            self._versions(self.client.get(self.url_list(SEALED_ITEM), {"as_of": now.isoformat()})),
            {("closing", "sealed", None), ("opening", "open", 77)},
        )

    # -- 14.117 --------------------------------------------------------
    def test_14_117_the_history_of_one_record(self):
        """
        Scenario 14.117: a record's own history
        Given: the same records
        When: the history of each is read
        Then: a snapshot shows the amount by the state of its version, not of the record now
        """
        for item, expected in ((self.closing, {("open", 500), ("sealed", None)}), (self.opening, {("sealed", None), ("open", 77)})):
            resp = self.client.get(self.url_history(SEALED_ITEM, item.pk))
            self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.content[:300])
            shown = {(row["snapshot"]["state"], row["snapshot"].get("amount")) for row in resp.json()}
            self.assertEqual(shown, expected)

    # -- 14.118 --------------------------------------------------------
    def test_14_118_what_the_memory_keeps(self):
        """
        Scenario 14.118: the memory of answers
        Given: an answer remembered for a saved record, and one for a version of it
        When: the answers for the record and for both versions are recalled
        Then: each gives its own answer or none, and never another's
        """
        request = SimpleNamespace()
        first, second = QuerySealedItem.history.model.objects.filter(id=self.closing.pk).order_by("history_id")

        remember(request, "read", self.closing, "record")
        remember(request, "read", LexSerializer._unwrap_instance(first), "first")
        self.assertEqual(recalled(request, "read", QuerySealedItem.objects.get(pk=self.closing.pk)), "record")
        self.assertEqual(recalled(request, "read", LexSerializer._unwrap_instance(first)), "first")
        self.assertIsNone(recalled(request, "read", LexSerializer._unwrap_instance(second)))
