"""A list answers nothing about a field that is hidden on some of the records.

Intent: ``permission_read`` may hide a field on some records only. Filters,
orders, groups, pivots, totals, value lists and exports are worked out over all
records, so they may use a field only when the caller may read it on every
record they may read. Anything else is refused with FILTER_NOT_ALLOWED before a
value is read -- not ignored, which would answer another question. The records
are judged as a whole, before any condition of the request. Lists that do not
use such a field keep working, and a model without such a rule pays nothing.
Cluster 14n — scenarios 14.96–14.112. Type: E.
Covers: lex/api/filter_policy.py, lex/api/views/model_entries/List.py,
lex/api/views/model_entries/FilterValues.py, lex/api/views/model_entries/filter_backends.py,
lex/api/views/file_operations/ModelExport.py, lex/api/views/global_search_for_models/Search.py.
Run: python -m lex pytest lex/test_project/tests/queries/test_14n_fields_hidden_on_some_records.py -v
"""

from __future__ import annotations

import json
import os
import unittest
from types import SimpleNamespace
from unittest import mock

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework import status

from lex.audit_logging.models.AuditLog import AuditLog
from lex.audit_logging.models.AuditLogStatus import AuditLogStatus
from lex.audit_logging.models.CalculationLog import CalculationLog
from lex.test_project.tests._e2e_test_case import E2ETestCase

from .models import (
    ALL_MODELS,
    ITEM,
    MASKED_ITEM,
    SEALED_ITEM,
    SEALED_MODELS,
    SEALED_ORDER,
    QueryItem,
    QueryMaskedItem,
    QuerySealedItem,
    QuerySealedOrder,
)

pytestmark = pytest.mark.queries


def _ag(**overrides) -> dict:
    return {
        "request": {
            "startRow": 0, "endRow": 100, "rowGroupCols": [], "groupKeys": [], "pivotCols": [],
            "pivotMode": False, "valueCols": [], "sortModel": [], "filterModel": {}, **overrides,
        }
    }


def _col(field: str, agg: str | None = None) -> dict:
    return {"id": field, "field": field, **({"aggFunc": agg} if agg else {})}


OVER_100 = {"amount": {"filterType": "number", "type": "greaterThan", "filter": 100}}
BY_AMOUNT = [{"colId": "amount", "sort": "asc"}]


class TestCluster14n_FieldsHiddenOnSomeRecords(E2ETestCase):
    """Cluster 14n: a field hidden on some records is refused wherever records are not seen one by one."""

    e2e_models = [*ALL_MODELS, *SEALED_MODELS]
    e2e_framework_models = [AuditLog, AuditLogStatus, CalculationLog]

    def setUp(self):
        super().setUp()
        self._env()
        self.open = QuerySealedItem.objects.create(name="open", amount=500, region="north")
        self.sealed = QuerySealedItem.objects.create(name="sealed", state="sealed", amount=1, region="south")

    # -- helpers -------------------------------------------------------

    def _env(self, **extra):
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("LEX_SEC_", "LEX_LEGACY_SECURITY"))}
        patcher = mock.patch.dict(os.environ, {**clean, **extra}, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _grid(self, model=SEALED_ITEM, query="", **request):
        return self.client.post(self.url_list(model) + query, _ag(**request), format="json")

    def _names(self, resp) -> list:
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.content[:300])
        body = resp.json()
        rows = body if isinstance(body, list) else body.get("rowData", body.get("results"))
        return [row["name"] for row in rows]

    def _export(self, model=SEALED_ITEM, query="", selection=None, **request):
        payload = {
            "ag_export": {
                **_ag(**request), "columns": [{"dataKey": "name", "headerName": "Name"}],
                "includeColumnLabels": True, **({"selection": selection} if selection else {}),
            }
        }
        scopes = mock.patch(
            "lex.core.models.LexModel.UserContext._resolve_keycloak_scopes", return_value={"export", "read", "list"},
        )
        with scopes:
            return self.client.post(self.url_export(model) + query, payload, format="json")

    def assertRefused(self, resp, field="amount"):
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST, getattr(resp, "content", b"")[:300])
        self.assertEqual(resp.json()["code"], "FILTER_NOT_ALLOWED")
        self.assertIn(field, resp.json()["error"])

    # -- 14.96 ---------------------------------------------------------
    def test_14_96_the_list_of_records_keeps_working(self):
        """
        Scenario 14.96: a list that does not use the field
        Given: an open record, and a sealed one that hides its amount and region
        When: the grid and the GET list are asked for the records, also filtered and sorted by
              name, and with a total chosen but no groups
        Then: they answer, and only the open record shows its amount
        """
        rows = self._grid().json()["rowData"]
        self.assertEqual({row["name"]: row.get("amount") for row in rows}, {"open": 500, "sealed": None})
        by_name = [{"colId": "name", "sort": "desc"}]
        self.assertEqual(self._names(self._grid(sortModel=by_name)), ["sealed", "open"])
        self.assertEqual(self._names(self._grid(valueCols=[_col("amount", "sum")])), ["open", "sealed"])
        self.assertEqual(self._names(self.client.get(self.url_list(SEALED_ITEM), {"name": "sealed"})), ["sealed"])
        self.assertEqual(self._names(self.client.get(self.url_list(SEALED_ITEM), {"ordering": "-name"})), ["sealed", "open"])
        groups = self._grid(rowGroupCols=[_col("name")])
        self.assertEqual(self._names(groups), ["open", "sealed"])

    # -- 14.97 ---------------------------------------------------------
    def test_14_97_the_grid_refuses_the_field(self):
        """
        Scenario 14.97: every way the grid uses a field
        Given: a record that hides its amount and region
        When: the grid totals, groups, pivots, filters or sorts by one of them
        Then: each request is refused with FILTER_NOT_ALLOWED naming the field
        """
        cases = {
            "total": ("amount", dict(rowGroupCols=[_col("name")], valueCols=[_col("amount", "sum")])),
            "group": ("region", dict(rowGroupCols=[_col("region")])),
            "group key": ("region", dict(rowGroupCols=[_col("region")], groupKeys=["north"])),
            "pivot": ("region", dict(pivotMode=True, pivotCols=[_col("region")], valueCols=[_col("name", "count")])),
            "pivot total": ("amount", dict(pivotMode=True, valueCols=[_col("amount", "max")])),
            "filter": ("amount", dict(filterModel=OVER_100)),
            "sort": ("amount", dict(sortModel=BY_AMOUNT)),
        }
        for name, (field, request) in cases.items():
            with self.subTest(name):
                self.assertRefused(self._grid(**request), field)

    # -- 14.98 ---------------------------------------------------------
    def test_14_98_the_get_list_refuses_the_field(self):
        """
        Scenario 14.98: the GET list, its lookups and its ordering
        Given: a record that hides its amount
        When: the list is filtered or ordered by amount, or asked for the keys only
        Then: each request is refused with FILTER_NOT_ALLOWED naming the field
        """
        for params in (
            {"amount__gt": 100}, {"amount": 1}, {"amount__blank": "true"}, {"amount!": 1}, {"ordering": "-amount"},
            {"amount__gt": 100, "pk_only": "true"},
        ):
            with self.subTest(params):
                self.assertRefused(self.client.get(self.url_list(SEALED_ITEM), params))

    # -- 14.99 ---------------------------------------------------------
    def test_14_99_value_lists_refuse_the_field(self):
        """
        Scenario 14.99: filter_values, for the field and filtered by it
        Given: a record that hides its amount and region
        When: the values of region are asked for, and the values of name under a filter on amount
        Then: both are refused; the values of name alone are listed
        """
        url = self.url_filter_values(SEALED_ITEM)
        self.assertRefused(self.client.post(url, {"field": "region"}, format="json"), "region")
        self.assertRefused(self.client.post(url, {"field": "name", "filterModel": OVER_100}, format="json"))
        resp = self.client.post(url, {"field": "name"}, format="json")
        self.assertEqual([item["key"] for item in resp.json()["values"]], ["open", "sealed"])

    # -- 14.100 --------------------------------------------------------
    def test_14_100_exports_refuse_the_field(self):
        """
        Scenario 14.100: what an export takes over from the grid
        Given: a record that hides its amount and region
        When: an export filters, sorts, groups or totals by one of them, selects groups of one, or
              narrows by one in the URL
        Then: each is refused; an export that uses neither is written
        """
        tree = "?activeFilterTree=" + json.dumps({"children": {"region": {"entries": ["south"]}}})
        cases = {
            "filter": ("amount", dict(filterModel=OVER_100)),
            "sort": ("amount", dict(sortModel=BY_AMOUNT)),
            "group": ("region", dict(rowGroupCols=[_col("region")])),
            "total": ("amount", dict(rowGroupCols=[_col("name")], valueCols=[_col("amount", "sum")])),
            "selected groups": ("region", dict(selection={"groupKeyPaths": [[{"field": "region", "key": "south"}]]})),
            "url": ("region", dict(query=tree)),
        }
        for name, (field, request) in cases.items():
            with self.subTest(name):
                self.assertRefused(self._export(**request), field)
        self.assertEqual(self._export(rowGroupCols=[_col("name")]).status_code, status.HTTP_200_OK)
        self.assertEqual(self._export().status_code, status.HTTP_200_OK)

    # -- 14.101 --------------------------------------------------------
    def test_14_101_a_condition_does_not_change_the_answer(self):
        """
        Scenario 14.101: the records are judged before any condition of the request
        Given: a record that hides its amount
        When: amount is used in a request that leaves that record out by a filter, in the URL, or
              by a date before it existed
        Then: it is refused all the same
        """
        only_open = {"name": {"filterType": "text", "type": "equals", "filter": "open"}}
        self.assertRefused(self._grid(filterModel=only_open, sortModel=BY_AMOUNT))
        self.assertRefused(self._grid(query="?name=open", sortModel=BY_AMOUNT))
        self.assertRefused(self.client.get(self.url_list(SEALED_ITEM), {"name": "open", "ordering": "amount"}))
        self.assertRefused(self.client.get(self.url_list(SEALED_ITEM), {"as_of": "2001-01-01T00:00:00Z", "amount": 1}))

    # -- 14.102 --------------------------------------------------------
    def test_14_102_records_the_caller_cannot_read_do_not_count(self):
        """
        Scenario 14.102: a record that may not be read at all
        Given: no sealed record, but one that is denied, or allowed with no field at all
        When: the grid lists the records, and totals and sorts by amount
        Then: it answers, without that record
        """
        for state in ("withheld", "empty"):
            with self.subTest(state):
                QuerySealedItem.objects.filter(pk=self.sealed.pk).update(state=state)
                self.assertEqual(self._names(self._grid()), ["open"])
                self.assertEqual(self._names(self._grid(sortModel=BY_AMOUNT)), ["open"])
                resp = self._grid(rowGroupCols=[_col("name")], valueCols=[_col("amount", "sum")])
                self.assertEqual([(row["name"], row["amount"]) for row in resp.json()["rowData"]], [("open", 500)])

    # -- 14.103 --------------------------------------------------------
    def test_14_103_a_rule_that_raises_hides_every_field(self):
        """
        Scenario 14.103: a rule that cannot answer
        Given: a record whose permission_read raises, and none that is sealed
        When: the grid sorts by name, with LEX_SEC_FAIL_CLOSED on and off
        Then: on, it is refused, while the plain list and the primary key still work; off, it answers
        """
        QuerySealedItem.objects.filter(pk=self.sealed.pk).update(state="broken")
        by_name = [{"colId": "name", "sort": "asc"}]
        self.assertRefused(self._grid(sortModel=by_name), "name")
        self.assertEqual(self._names(self._grid()), ["open"])
        self.assertEqual(self._names(self._grid(sortModel=[{"colId": "id", "sort": "desc"}])), ["open"])
        self._env(LEX_SEC_FAIL_CLOSED="false")
        resp = self._grid(rowGroupCols=[_col("name")], sortModel=by_name)
        self.assertEqual(self._names(resp), ["open", "sealed"])

    # -- 14.104 --------------------------------------------------------
    def test_14_104_a_related_model_must_be_readable_whole(self):
        """
        Scenario 14.104: a path through a foreign key
        Given: orders of a sealed item
        When: they are filtered, sorted and grouped by the item's amount, name and key -- with the
              item sealed, then withheld
        Then: amount is refused while the item is sealed; the item's name is refused as well once it
              may not be read; the key is the order's own value and always works
        """
        QuerySealedOrder.objects.create(name="first", item=self.sealed)
        url = self.url_list(SEALED_ORDER)
        self.assertRefused(self.client.get(url, {"item__amount__gt": 0}), "item__amount")
        self.assertRefused(self._grid(SEALED_ORDER, sortModel=[{"colId": "item.amount"}]), "item__amount")
        self.assertRefused(self._grid(SEALED_ORDER, rowGroupCols=[_col("item__region")]), "item__region")
        self.assertEqual(self._names(self.client.get(url, {"item__name": "sealed"})), ["first"])

        QuerySealedItem.objects.filter(pk=self.sealed.pk).update(state="withheld")
        self.assertRefused(self.client.get(url, {"item__name": "sealed"}), "item__name")
        self.assertEqual(self._names(self.client.get(url, {"item__id": self.sealed.pk})), ["first"])
        self.assertEqual(self._names(self.client.get(url, {"item": self.sealed.pk})), ["first"])

    # -- 14.105 --------------------------------------------------------
    def test_14_105_an_order_by_a_relation_follows_the_related_order(self):
        """
        Scenario 14.105: ordering by a foreign key whose model has an order of its own
        Given: orders of items, and an item model ordered by amount, which one item hides
        When: the orders are sorted by item, in the grid and in the GET list
        Then: both are refused; with the item model ordered by name both answer
        """
        QuerySealedOrder.objects.create(name="first", item=self.sealed)
        by_item = [{"colId": "item", "sort": "asc"}]
        with mock.patch.object(QuerySealedItem._meta, "ordering", ["-amount"]):
            self.assertRefused(self._grid(SEALED_ORDER, sortModel=by_item))
            self.assertRefused(self.client.get(self.url_list(SEALED_ORDER), {"ordering": "item"}))
        with mock.patch.object(QuerySealedItem._meta, "ordering", ["name"]):
            self.assertEqual(self._names(self._grid(SEALED_ORDER, sortModel=by_item)), ["first"])

    # -- 14.106 --------------------------------------------------------
    def test_14_106_the_models_own_order_is_replaced(self):
        """
        Scenario 14.106: ``Meta.ordering`` by a field hidden on some records
        Given: a sealed record, and a model ordered by amount
        When: the GET list is asked without an ordering
        Then: it answers in the order of the primary key; once nothing is hidden, by amount
        """
        with mock.patch.object(QuerySealedItem._meta, "ordering", ["amount"]):
            url = self.url_list(SEALED_ITEM)
            self.assertEqual(self._names(self.client.get(url)), ["open", "sealed"])
            QuerySealedItem.objects.filter(pk=self.sealed.pk).update(state="open")
            self.assertEqual(self._names(self.client.get(url)), ["sealed", "open"])

    # -- 14.107 --------------------------------------------------------
    def test_14_107_a_legacy_can_read_is_honoured(self):
        """
        Scenario 14.107: a model that hides a field through ``can_read``
        Given: QueryMaskedItem, whose can_read leaves out category on masked rows
        When: the grid groups by category, with a masked row and without
        Then: it is refused with one, and answers without
        """
        masked = QueryMaskedItem.objects.create(name="masked", visible=False)
        QueryMaskedItem.objects.create(name="shown")
        self.assertRefused(self._grid(MASKED_ITEM, rowGroupCols=[_col("category")]), "category")
        masked.delete()
        self.assertEqual(self._grid(MASKED_ITEM, rowGroupCols=[_col("category")]).status_code, status.HTTP_200_OK)

    # -- 14.108 --------------------------------------------------------
    def test_14_108_history_is_judged_by_its_own_versions(self):
        """
        Scenario 14.108: history tables and ``as_of``
        Given: a record that was sealed when it was created and is open now
        When: its history table and the list as of now are filtered by amount, and the history by
              one of its own columns
        Then: amount is refused in both, because a version hides it; the history's own column works
        """
        QuerySealedItem.objects.filter(pk=self.sealed.pk).update(state="open")
        history = QuerySealedItem.history.model._meta.model_name
        self.assertRefused(self._grid(history, filterModel=OVER_100))
        self.assertRefused(self.client.get(self.url_list(history), {"amount__gt": 1}))
        now = {"as_of": timezone.now().isoformat(), "amount__gt": 1}
        self.assertRefused(self.client.get(self.url_list(SEALED_ITEM), now))
        self.assertEqual(self.client.get(self.url_list(history), {"history_type": "+"}).status_code, status.HTTP_200_OK)
        self.assertEqual(self._names(self._grid(filterModel=OVER_100)), ["open"])

    # -- 14.109 --------------------------------------------------------
    def test_14_109_the_audit_log_refuses_its_payload(self):
        """
        Scenario 14.109: audit entries carry the values of the record they name
        Given: the audit log, which leaves values out of a payload entry by entry
        When: it is filtered and sorted by payload, and by author
        Then: payload is refused; author works
        """
        text = {"filterType": "text", "type": "contains", "filter": "x"}
        self.assertRefused(self._grid("auditlog", filterModel={"payload": text}), "payload")
        self.assertRefused(self.client.get(self.url_list("auditlog"), {"ordering": "payload"}), "payload")
        self.assertEqual(self._grid("auditlog", filterModel={"author": text}).status_code, status.HTTP_200_OK)

    # -- 14.110 --------------------------------------------------------
    def test_14_110_a_model_without_such_a_rule_pays_nothing(self):
        """
        Scenario 14.110: the cost for other models
        Given: a plain model, and one whose own rule shows every record whole
        When: each is filtered, sorted, grouped and listed with LEX_SEC_FILTERS on and off
        Then: the same queries run either way, and the rule is asked as often
        """
        from .models import OPEN_ITEM, QueryOpenItem

        for n in range(5):
            QueryItem.objects.create(name=f"item-{n}", amount=n)
            QueryOpenItem.objects.create(name=f"item-{n}")
        text = {"name": {"filterType": "text", "type": "contains", "filter": "item"}}
        requests = (
            {}, dict(filterModel=text), dict(sortModel=[{"colId": "name", "sort": "asc"}]),
            dict(rowGroupCols=[_col("status")], valueCols=[_col("id", "count")]),
        )

        def cost(model, request):
            rule = QueryItem.permission_read
            with mock.patch.object(QueryItem, "permission_read", autospec=True, side_effect=rule) as asked:
                with CaptureQueriesContext(connection) as captured:
                    self.assertEqual(self._grid(model, **request).status_code, status.HTTP_200_OK)
            on_table = [q["sql"] for q in captured if "query" in q["sql"]]
            blank = sum(1 for call in asked.call_args_list if call.args[0].pk is None)
            return on_table, asked.call_count - blank

        strict = [cost(model, request) for model in (ITEM, OPEN_ITEM) for request in requests]
        self._env(LEX_SEC_FILTERS="false")
        legacy = [cost(model, request) for model in (ITEM, OPEN_ITEM) for request in requests]
        self.assertEqual(strict, legacy)
        self.assertTrue(all(queries for queries, _ in strict))

    # -- 14.111 --------------------------------------------------------
    def test_14_111_the_switch_restores_the_old_behaviour(self):
        """
        Scenario 14.111: LEX_SEC_FILTERS=false
        Given: a sealed record
        When: the grid sorts by amount with the switch off
        Then: it answers as before
        """
        self._env(LEX_SEC_FILTERS="false")
        self.assertEqual(self._names(self._grid(sortModel=BY_AMOUNT)), ["sealed", "open"])

    # -- 14.112 --------------------------------------------------------
    @unittest.skipUnless(connection.vendor == "postgresql", "the global search needs PostgreSQL's full-text search")
    def test_14_112_the_global_search_reads_what_a_record_shows(self):
        """
        Scenario 14.112: the search over all models
        Given: an open record in the region north and a sealed one in the region south
        When: north, south and sealed are searched for
        Then: the open record is found by its region, the sealed one by its name only
        """
        from lex.api.views.global_search_for_models.Search import Search
        from lex.process_admin.settings import processAdminSite

        view = Search()
        maps = processAdminSite.model_collection.get_container(SEALED_ITEM).get_serializers_map
        container = SimpleNamespace(id=SEALED_ITEM, title="Item", model_class=QuerySealedItem, get_serializers_map=maps)
        view.model_collection = SimpleNamespace(all_containers=[container])
        request = self.client.get("/").wsgi_request
        found = {}
        with mock.patch("lex.api.views.global_search_for_models.Search.UserPermission"):
            for word in ("north", "south", "sealed"):
                view.kwargs = {"query": word}
                data = view.get(request).data
                found[word] = [hit["id"] for hit in data["data"]] if isinstance(data, dict) else []
        self.assertEqual(found, {"north": [str(self.open.pk)], "south": [], "sealed": [str(self.sealed.pk)]})
