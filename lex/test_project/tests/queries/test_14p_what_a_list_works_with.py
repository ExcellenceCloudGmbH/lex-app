"""What a list counts, filters, orders and searches by is what the caller sees.

Intent: a record that shows the caller nothing is no record of theirs, whichever
hook says so, and takes no part in counts, groups, totals and filters. A name
that is no field the API gives out can't be used to ask about one that is
hidden. An order by a model's own key is an order by that key alone. The records
are judged once per request. The search looks only at fields the API gives out
as they are stored, and its order says nothing of a hidden value.
Cluster 14p — scenarios 14.120–14.128. Type: E.
Covers: lex/api/filter_policy.py, lex/api/views/model_entries/filter_backends.py (``judged_rows``),
lex/api/views/model_entries/List.py (orders), lex/api/views/file_operations/ModelExport.py
(``_check_export_fields``), lex/api/views/global_search_for_models/Search.py.
Run: python -m lex pytest lex/test_project/tests/queries/test_14p_what_a_list_works_with.py -v
"""

from __future__ import annotations

import json
import os
import unittest
from types import SimpleNamespace
from unittest import mock

import pytest
from django.db import connection
from rest_framework import status

from lex.api import filter_policy
from lex.api.middleware.keycloak_permissions import KeycloakPermissionsMiddleware
from lex.audit_logging.models.AuditLog import AuditLog
from lex.audit_logging.models.AuditLogStatus import AuditLogStatus
from lex.audit_logging.models.CalculationLog import CalculationLog
from lex.test_project.tests._e2e_test_case import E2ETestCase

from .models import (
    ALL_MODELS,
    READ_RULE_MODELS,
    SEALED_ITEM,
    SEALED_MODELS,
    QueryAsset,
    QueryBothRulesItem,
    QueryBuilding,
    QueryDoubledItem,
    QueryItem,
    QueryOwnCanReadItem,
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


class TestCluster14p_WhatAListWorksWith(E2ETestCase):
    """Cluster 14p: hidden records and values take no part in a list, an export or a search."""

    e2e_models = [*ALL_MODELS, *SEALED_MODELS, *READ_RULE_MODELS]
    e2e_framework_models = [AuditLog, AuditLogStatus, CalculationLog]

    def setUp(self):
        super().setUp()
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("LEX_SEC_", "LEX_LEGACY_SECURITY"))}
        patcher = mock.patch.dict(os.environ, clean, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    # -- helpers -------------------------------------------------------

    def _granted(self, *models):
        grants = [{"rsname": f"lex_app.{model.__name__}", "scopes": ["read", "list", "export"]} for model in models]

        def with_grants(middleware, request):
            request.user_permissions, request.userinfo, request.client_roles = grants, {}, []
            return middleware.get_response(request)

        return mock.patch.object(KeycloakPermissionsMiddleware, "__call__", with_grants)

    def _grid(self, model, query="", **request):
        return self.client.post(self.url_list(model) + query, _ag(**request), format="json")

    def _rows(self, resp) -> list:
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.content[:300])
        body = resp.json()
        return body if isinstance(body, list) else body.get("rowData", body.get("results"))

    def assertRefused(self, resp):
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST, getattr(resp, "content", b"")[:300])
        self.assertEqual(resp.json()["code"], "FILTER_NOT_ALLOWED")

    def _search(self, model, word) -> list:
        from lex.api.views.global_search_for_models.Search import Search
        from lex.process_admin.settings import processAdminSite

        view = Search()
        name = model._meta.model_name
        maps = processAdminSite.model_collection.get_container(name).get_serializers_map
        container = SimpleNamespace(id=name, title="Item", model_class=model, get_serializers_map=maps)
        view.model_collection = SimpleNamespace(all_containers=[container])
        view.kwargs = {"query": word}
        with mock.patch("lex.api.views.global_search_for_models.Search.UserPermission"):
            data = view.get(self.client.get("/").wsgi_request).data
        return [hit["id"] for hit in data["data"]] if isinstance(data, dict) else []

    # -- 14.120 --------------------------------------------------------
    def test_14_120_a_record_hidden_by_can_read_takes_no_part(self):
        """
        Scenario 14.120: a ``can_read`` that shows nothing of a record
        Given: models with and without a ``permission_read`` of their own, whose ``can_read`` hides
               one of two records, and their history tables
        When: the records are listed, filtered by the hidden one's amount, grouped with a total,
              and the values of the amount are asked for
        Then: every answer is the one there would be without the hidden record
        """
        for model in (QueryOwnCanReadItem, QueryBothRulesItem):
            model.objects.create(name="shown", amount=5)
            model.objects.create(name="hidden", state="sealed", amount=777)
            for name in (model._meta.model_name, model.history.model._meta.model_name):
                with self.subTest(model=name), self._granted(model):
                    self.assertEqual([row["name"] for row in self._rows(self._grid(name))], ["shown"])
                    hit = {"amount": {"filterType": "number", "type": "equals", "filter": 777}}
                    self.assertEqual(self._rows(self._grid(name, filterModel=hit)), [])
                    listed = self.client.get(self.url_list(name), {"amount": 777, "perPage": 5})
                    self.assertEqual((self._rows(listed), listed.json()["count"]), ([], 0))
                    keys = self.client.get(self.url_list(name), {"amount": 777, "pk_only": "true"})
                    self.assertNotIn(str(model.objects.get(name="hidden").pk), keys.content.decode())
                    groups = self._rows(self._grid(name, rowGroupCols=[_col("name")], valueCols=[_col("amount", "sum")]))
                    self.assertEqual([(row["name"], row["amount"]) for row in groups], [("shown", 5)])
            with self._granted(model):
                values = self.client.post(self.url_filter_values(model._meta.model_name), {"field": "state"}, format="json")
            self.assertNotIn("sealed", values.content.decode())
