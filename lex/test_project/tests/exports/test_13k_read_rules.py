"""An export holds what the caller may both read and export, record by record.

Intent: "what you see is what you get" -- restricted fields are excluded from
exported files, and an export applies the read permission. So a record the
caller may not read is missing, and one they may read but not export comes with
its keys alone; a cell is blank where the
record it comes from hides the field, also when it is reached through a foreign
key; and a related record the caller may not see is written as its key, not by
its name. Every way to build the file is asked: the plain export, the grid's
streamed one, the pandas one (a model with its own export rule), a selection,
groups, and a history table. A model without rules of its own costs no more.
Cluster 13k — scenarios 13.53–13.65. Type: E.
Covers: lex/api/views/file_operations/ModelExport.py, lex/api/filter_policy.py (``readable_rows``),
lex/api/views/model_entries/filter_backends.py (``readable_ids``).
Run: python -m lex pytest lex/test_project/tests/exports/test_13k_read_rules.py -v
"""

from __future__ import annotations

import base64
import os
from io import BytesIO
from unittest import mock
from urllib.parse import urlencode

import pandas as pd
import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework import status

from lex.api.middleware.keycloak_permissions import KeycloakPermissionsMiddleware
from lex.test_project.tests._e2e_test_case import E2ETestCase
from lex.test_project.tests.queries.models import DEFAULT_PERM_ITEM, QueryCategory, QueryDefaultPermissionItem

from .models import (
    ALL_MODELS,
    FAST,
    RULED,
    SEALED,
    SEALED_MODELS,
    SEALED_ORDER,
    ExportCategory,
    ExportRuledItem,
    ExportSealedItem,
    ExportSealedOrder,
    FastExportItem,
)

pytestmark = pytest.mark.exports


def _col(field: str, agg: str | None = None) -> dict:
    return {"id": field, "field": field, **({"aggFunc": agg} if agg else {})}


class ReadRulesCase(E2ETestCase):
    """An open, a sealed and a withheld record, and the ways to export them."""

    e2e_models = [*ALL_MODELS, *SEALED_MODELS, QueryCategory, QueryDefaultPermissionItem]

    def setUp(self):
        super().setUp()
        self._env()
        self.scopes = mock.patch(
            "lex.core.models.LexModel.UserContext._resolve_keycloak_scopes", return_value={"export", "read", "list"},
        )
        self.scopes.start()
        self.addCleanup(self.scopes.stop)
        self.open = ExportSealedItem.objects.create(name="open", amount=500, secret="s1")
        self.sealed = ExportSealedItem.objects.create(name="sealed", state="sealed", amount=77, secret="s2")
        self.withheld = ExportSealedItem.objects.create(name="withheld", state="withheld", amount=88, secret="s3")

    # -- helpers -------------------------------------------------------

    def _env(self, **extra):
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("LEX_SEC_", "LEX_LEGACY_SECURITY"))}
        patcher = mock.patch.dict(os.environ, {**clean, **extra}, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _rows(self, resp) -> list:
        """The sheet's rows, a blank cell as ``None``."""
        self.assertEqual(resp.status_code, status.HTTP_200_OK, getattr(resp, "content", b"")[:300])
        df = pd.read_excel(BytesIO(b"".join(resp.streaming_content))).astype(object)
        return df.where(df.notna(), None).to_dict("records")

    def _plain(self, model=SEALED, ids=None, query=""):
        payload = {}
        if ids is not None:
            chosen = "&".join(f"ids={pk}" for pk in ids)
            payload = {"filtered_export": base64.b64encode(chosen.encode()).decode()}
        return self.client.post(self.url_export(model) + query, payload, format="json")

    def _grid(self, *columns, model=SEALED, ids=None, query="", **request):
        payload = {
            "ag_export": {
                "request": {
                    "startRow": 0, "endRow": 100, "rowGroupCols": [], "groupKeys": [], "pivotCols": [],
                    "pivotMode": False, "valueCols": [], "sortModel": [], "filterModel": {}, **request,
                },
                "columns": [{"dataKey": name, "headerName": name} for name in columns],
                "includeColumnLabels": True,
            }
        }
        if ids is not None:
            chosen = "&".join(f"ids={pk}" for pk in ids)
            payload["filtered_export"] = base64.b64encode(chosen.encode()).decode()
        return self.client.post(self.url_export(model) + query, payload, format="json")

    def _granted(self, grants):
        """The rights Keycloak would give the user, instead of the scopes patched in ``setUp``."""

        def with_grants(middleware, request):
            request.user_permissions, request.userinfo, request.client_roles = grants, {}, []
            return middleware.get_response(request)

        return mock.patch.object(KeycloakPermissionsMiddleware, "__call__", with_grants)

    @staticmethod
    def _by_name(rows, *fields) -> dict:
        return {row["name"]: tuple(row[field] for field in fields) for row in rows}


class TestCluster13k_ReadRules(ReadRulesCase):
    """Cluster 13k: no export shows more than the caller may read, or may export."""

    # -- 13.53 ---------------------------------------------------------
    def test_13_53_the_plain_export(self):
        """
        Scenario 13.53: the plain export
        Given: an open record, one that hides its amount, and one that may not be read
        When: the table is exported
        Then: the hidden cell is blank, the field no record shows is blank, and the last record is missing
        """
        rows = self._rows(self._plain())
        self.assertEqual(self._by_name(rows, "amount", "secret"), {"open": (500, None), "sealed": (None, None)})

    # -- 13.54 ---------------------------------------------------------
    def test_13_54_the_grid_export(self):
        """
        Scenario 13.54: the grid's export
        Given: the same records
        When: the grid is exported with the amount, a column computed from it, and the hidden field,
              before and after a record is added that shows everything
        Then: the amount is blank for the sealed record, the column that no record shows is left out,
              and the computed column is written only for the record that hides nothing
        """
        columns = ("name", "amount", "amount_label", "short_description", "secret")
        rows = self._rows(self._grid(*columns))
        self.assertEqual(
            self._by_name(rows, "amount", "short_description"),
            {"open": (500, "Sealed<open>"), "sealed": (None, "Sealed<sealed>")},
        )
        self.assertNotIn("secret", rows[0])

        ExportSealedItem.objects.create(name="full", state="full", amount=9, secret="s4")
        self.assertEqual(self._by_name(self._rows(self._grid(*columns)), "amount", "amount_label", "secret"), {
            "open": (500, None, None), "sealed": (None, None, None), "full": (9, "9 EUR", "s4"),
        })

    # -- 13.55 ---------------------------------------------------------
    def test_13_55_selected_records(self):
        """
        Scenario 13.55: a selection
        Given: the sealed and the withheld record are selected
        When: the selection is exported from the grid and as a plain export
        Then: only the sealed record is written, without its amount
        """
        ids = [self.sealed.pk, self.withheld.pk]
        for resp in (self._grid("name", "state", "amount", ids=ids), self._plain(ids=ids)):
            rows = self._rows(resp)
            self.assertEqual([row["name"] for row in rows], ["sealed"])
            self.assertIsNone(rows[0].get("amount"))
        self.assertEqual(self._grid("name", ids=[self.withheld.pk]).status_code, status.HTTP_404_NOT_FOUND)

    # -- 13.56 ---------------------------------------------------------
    def test_13_56_fields_of_related_records(self):
        """
        Scenario 13.56: columns through a foreign key
        Given: an order for each of the three records, all orders readable
        When: the orders are exported with the record, its name and its amount
        Then: the sealed record's amount is blank, and the withheld record gives its key alone
        """
        for item in (self.open, self.sealed, self.withheld):
            ExportSealedOrder.objects.create(name=item.name, item=item)
        rows = self._rows(self._grid("name", "item", "item.name", "item.amount", "item.id", model=SEALED_ORDER))
        self.assertEqual(self._by_name(rows, "item", "item.name", "item.amount"), {
            "open": ("Sealed<open>", "open", 500),
            "sealed": ("Sealed<sealed>", "sealed", None),
            "withheld": (self.withheld.pk, None, None),
        })

    # -- 13.57 ---------------------------------------------------------
    def test_13_57_the_name_of_a_related_record(self):
        """
        Scenario 13.57: the foreign key's own column
        Given: an order for each of the three records
        When: the orders are exported plain, from the grid, and grouped by the record
        Then: the readable records are written by name, the withheld one as its key
        """
        for item in (self.open, self.sealed, self.withheld):
            ExportSealedOrder.objects.create(name=item.name, item=item)
        expected = {"Sealed<open>", "Sealed<sealed>", str(self.withheld.pk)}
        answers = (
            self._plain(SEALED_ORDER),
            self._grid("name", "item", model=SEALED_ORDER),
            self._grid("short_description", "item", model=SEALED_ORDER),
            self._grid("item", model=SEALED_ORDER, rowGroupCols=[_col("item")]),
        )
        for resp in answers:
            self.assertEqual({str(row["item"]) for row in self._rows(resp)}, expected)

    # -- 13.58 ---------------------------------------------------------
    def test_13_58_a_read_rule_and_an_export_rule(self):
        """
        Scenario 13.58: both rules vary by record
        Given: records that hide a field from reading, hide another from exports, or are not exported
        When: they are exported plain and from the grid
        Then: each cell needs both rights, and the record without the export right has its key alone
        """
        for state in ("open", "unread", "unexported", "kept"):
            ExportRuledItem.objects.create(name=state, state=state, amount=5, region="north")
        for resp in (self._plain(RULED), self._grid("name", "amount", "region", model=RULED)):
            self.assertEqual(self._by_name(self._rows(resp), "amount", "region"), {
                "open": (5, "north"), "unread": (5, None), "unexported": (None, "north"), None: (None, None),
            })

    # -- 13.59 ---------------------------------------------------------
    def test_13_59_groups_and_totals(self):
        """
        Scenario 13.59: a grouped export
        Given: a record whose amount may be read but not exported, and one that is not exported
        When: the export is grouped by state with a total of the amount, and without it
        Then: the total is refused, and the groups leave the record out that may not be exported
        """
        for state in ("open", "unexported", "kept"):
            ExportRuledItem.objects.create(name=state, state=state, amount=5, region="north")
        groups = [_col("state")]
        refused = self._grid("state", "amount", model=RULED, rowGroupCols=groups, valueCols=[_col("amount", "sum")])
        self.assertEqual(refused.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(refused.json()["code"], "FILTER_NOT_ALLOWED")
        rows = self._rows(self._grid("state", model=RULED, rowGroupCols=groups))
        self.assertEqual({row["state"] for row in rows}, {"open", "unexported"})

    # -- 13.60 ---------------------------------------------------------
    def test_13_60_a_history_table(self):
        """
        Scenario 13.60: the versions of a record
        Given: a record that was open and is sealed now, and one that was sealed and is open now
        When: the history table is exported, and the table as of now
        Then: every version shows its amount by its own state
        """
        self.open.state, self.sealed.state = "sealed", "open"
        self.open.save()
        self.sealed.save()
        history = ExportSealedItem.history.model._meta.model_name
        for resp in (self._plain(history), self._grid("name", "state", "amount", model=history)):
            shown = {(row["name"], row["state"], row["amount"]) for row in self._rows(resp)}
            self.assertEqual(shown, {
                ("open", "open", 500), ("open", "sealed", None), ("sealed", "sealed", None), ("sealed", "open", 77),
            })
        now = "?" + urlencode({"as_of": timezone.now().isoformat()})
        for resp in (self._plain(query=now), self._grid("name", "state", "amount", query=now)):
            shown = {(row["name"], row["state"], row["amount"]) for row in self._rows(resp)}
            self.assertEqual(shown, {("open", "sealed", None), ("sealed", "open", 77)})

    # -- 13.61 ---------------------------------------------------------
    def test_13_61_a_right_on_single_records(self):
        """
        Scenario 13.61: the default export right, given for one record
        Given: a model with the default export permission, and a user with the right on one record
        When: the table is exported plain and from the grid
        Then: that record is written, and the other comes without its values
        """
        kept = FastExportItem.objects.create(name="kept", amount=1)
        FastExportItem.objects.create(name="other", amount=2)
        grants = [{"rsname": "lex_app.FastExportItem", "resource_set_id": str(kept.pk), "scopes": ["export"]}]

        self.scopes.stop()
        with self._granted(grants):
            for resp in (self._plain(FAST), self._grid("id", "name", model=FAST)):
                self.assertEqual([row["name"] for row in self._rows(resp)], ["kept", None])

    # -- 13.62 ---------------------------------------------------------
    def test_13_62_only_the_models_own_columns(self):
        """
        Scenario 13.62: a column name that is no column
        Given: a model with a computed column and a method of its own
        When: the export asks for them, and for names the model doesn't define as a column
        Then: the first two are written and the others are left out
        """
        category = ExportCategory.objects.create(name="alpha")
        FastExportItem.objects.create(name="a", amount=2, count=3, category=category)
        names = ("get_deferred_fields", "category.pk_or_none", "_state")
        rows = self._rows(self._grid("name", "display_label", "compute_amount_times_count", *names, model=FAST))
        self.assertEqual(list(rows[0]), ["name", "display_label", "compute_amount_times_count"])

    # -- 13.63 ---------------------------------------------------------
    def test_13_63_a_model_without_rules_costs_no_more(self):
        """
        Scenario 13.63: the default permissions
        Given: a model that keeps the default permissions, and a user who may read and export it
        When: it is exported plain and from the grid, with the switch on and off, with few and many records
        Then: the files are the same, and so is the number of queries
        """
        def cost(**env) -> tuple:
            self._env(**env)
            sizes, sheets = [], []
            for ask in (lambda: self._plain(DEFAULT_PERM_ITEM), lambda: self._grid("name", model=DEFAULT_PERM_ITEM)):
                with CaptureQueriesContext(connection) as queries:
                    sheets.append(self._rows(ask()))
                sizes.append(len(queries))
            return sizes, sheets

        self.scopes.stop()
        with self._granted([{"rsname": "lex_app.QueryDefaultPermissionItem", "scopes": ["read", "export"]}]):
            for n in range(3):
                QueryDefaultPermissionItem.objects.create(name=f"first {n}")
            cost()  # what the process looks up once
            few, _ = cost()
            for n in range(17):
                QueryDefaultPermissionItem.objects.create(name=f"more {n}")
            many, on = cost()
            before, off = cost(LEX_SEC_READ_SURFACES="false")
        self.assertEqual([len(sheet) for sheet in on], [20, 20])
        self.assertEqual(on, off)
        self.assertEqual(few, many)
        self.assertEqual(many, before)

    # -- 13.64 ---------------------------------------------------------
    def test_13_64_the_switch_restores_the_old_export(self):
        """
        Scenario 13.64: LEX_SEC_READ_SURFACES=false
        Given: the switch is off
        When: the table is exported
        Then: the export right alone decides, as before
        """
        self._env(LEX_SEC_READ_SURFACES="false")
        self.assertEqual(self._by_name(self._rows(self._plain()), "amount")["sealed"], (77,))

    # -- 13.65 ---------------------------------------------------------
    def test_13_65_without_the_export_right(self):
        """
        Scenario 13.65: a user who may read records but not export them
        Given: readable records, one of them hiding who created and edited it, and an unreadable one
        When: they are exported plain, as a history table, from the grid, and grouped
        Then: the readable records come with their keys alone, and with who created and edited them
              where that may be read; the unreadable one is missing, and there are no groups
        """
        unsigned = ExportSealedItem.objects.create(name="unsigned", state="unsigned", amount=3)
        ExportSealedItem.objects.update(created_by="ann", edited_by="bob")
        readable = [self.open.pk, self.sealed.pk, unsigned.pk]
        self.scopes.stop()

        rows = self._rows(self._plain())
        signed = {row["id"]: (row["created_by"], row["edited_by"]) for row in rows}
        self.assertEqual(signed, {
            self.open.pk: ("ann", "bob"), self.sealed.pk: ("ann", "bob"), unsigned.pk: (None, None),
        })
        self.assertEqual({row[name] for row in rows for name in ("name", "state", "amount", "secret")}, {None})

        versions = self._rows(self._plain(ExportSealedItem.history.model._meta.model_name))
        self.assertEqual({row["id"] for row in versions}, set(readable))
        self.assertEqual({row[name] for row in versions for name in ("name", "amount", "history_type")}, {None})

        grid = self._rows(self._grid("name", "amount", "amount_label", "short_description"))
        self.assertEqual(grid, [{"id": pk} for pk in readable])
        groups = self._grid("state", rowGroupCols=[_col("state")])
        self.assertEqual(groups.status_code, status.HTTP_404_NOT_FOUND)
        orders = ExportSealedOrder.objects.create(name="order", item=self.open)
        self.assertEqual(self._rows(self._grid("name", "item.name", model=SEALED_ORDER)), [{"id": orders.pk}])
