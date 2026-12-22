"""Pages of a sorted list never repeat or lose a row, and what a row hides stays hidden.

Intent: a page is a slice of one order, so walking the pages must show every row
exactly once. That only holds when the order leaves no two rows equal: the
primary key always ends a list of rows, and the group's own key always ends a
list of groups. A regression makes rows vanish from a sorted grid on PostgreSQL,
which may arrange equal rows differently for every page. SQLite usually keeps
them in place, so these tests read the ORDER BY of the page query as well.
The second half asks what the grid says about a field that ``permission_read``
hides on some rows only: an answer must not depend on a value the caller may
not read, whichever way it is asked for.
Cluster 14m — scenarios 14.87–14.98. Type: E.
Covers: lex/api/views/model_entries/List.py (``with_stable_order``, ``_apply_leaf_order``,
``_group_order_key``, ``CustomPageNumberPagination``, ``_execute_group_level``,
``_execute_pivot_mode``), lex/api/views/file_operations/ModelExport.py (flat exports),
lex/api/filter_policy.py.
Run: python -m lex pytest lex/test_project/tests/queries/test_14m_stable_paging_and_row_level_fields.py -v
"""

from __future__ import annotations

import re
from unittest import mock

import pytest
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework import status

from lex.audit_logging.models.AuditLog import AuditLog
from lex.audit_logging.models.AuditLogStatus import AuditLogStatus
from lex.audit_logging.models.CalculationLog import CalculationLog
from lex.test_project.tests._e2e_test_case import E2ETestCase

from .models import (
    ALL_MODELS,
    ITEM,
    QUERY_STATUS_CHOICES,
    SEALED_ITEM,
    SEALED_MODELS,
    QueryCategory,
    QueryItem,
    QuerySealedItem,
)

pytestmark = pytest.mark.queries

ROWS = 60
PAGE = 7


def _ag(**overrides) -> dict:
    return {
        "request": {
            "startRow": 0, "endRow": 100, "rowGroupCols": [], "groupKeys": [], "pivotCols": [],
            "pivotMode": False, "valueCols": [], "sortModel": [], "filterModel": {}, **overrides,
        }
    }


def _col(field: str, agg: str | None = None) -> dict:
    return {"id": field, "field": field, **({"aggFunc": agg} if agg else {})}


def _order_terms(queries, table: str) -> list[str]:
    """The ORDER BY terms of the last ordered SELECT on ``table``, quotes removed."""
    for query in reversed(list(queries)):
        sql = query["sql"].replace('"', "")
        found = re.search(rf"\bFROM {table}\b.*\bORDER BY (.*?)(?: LIMIT .*)?$", sql, re.S)
        if found:
            return [term.strip() for term in found.group(1).split(",")]
    raise AssertionError(f"no ordered SELECT on {table}")


class TestCluster14m_StablePaging(E2ETestCase):
    """Cluster 14m: every paged order ends with a key that is unique per row or group."""

    e2e_models = ALL_MODELS
    e2e_framework_models = [AuditLog, AuditLogStatus, CalculationLog]

    def setUp(self):
        super().setUp()
        # Two categories of the same name: equal in any order by name.
        self.categories = [QueryCategory.objects.create(name=name) for name in ("same", "same", "other")]
        states = [choice for choice, _ in QUERY_STATUS_CHOICES]
        QueryItem.objects.bulk_create(
            QueryItem(
                name=f"item-{n:02}", status=states[n % 3], amount=1, count=n,
                category=self.categories[n % 3], is_active=bool(n % 2),
            )
            for n in range(ROWS)
        )
        self.item_ids = sorted(QueryItem.objects.values_list("pk", flat=True))

    # -- helpers -------------------------------------------------------

    def _post(self, model: str, **request) -> dict:
        resp = self.client.post(self.url_list(model), _ag(**request), format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.content[:300])
        return resp.json()

    def _walk(self, model: str, table: str, key: str, total: int, page: int = PAGE, **request):
        """Every row's ``key``, page by page, and the ORDER BY of the last page."""
        seen, terms = [], []
        for start in range(0, total, page):
            with CaptureQueriesContext(connection) as captured:
                body = self._post(model, startRow=start, endRow=start + page, **request)
            seen += [row[key] for row in body["rowData"]]
            terms = _order_terms(captured, table)
        return seen, terms

    def assertEndsWithGroupKey(self, terms, column):
        # Django may name a selected column by its position; the group key is selected first.
        self.assertIn(terms[-1], {f"lex_app_queryitem.{column} ASC", "1 ASC"}, terms)

    # -- 14.87 ---------------------------------------------------------
    def test_14_87_sorted_grid_pages_hold_every_row_once(self):
        """
        Scenario 14.87: a grid sorted by a column with repeated values
        Given: 60 items with three different statuses
        When: the grid POST is walked page by page, sorted by status up and down
        Then: every item appears exactly once and the primary key ends the order
        """
        for direction in ("asc", "desc"):
            with self.subTest(direction=direction):
                seen, terms = self._walk(
                    ITEM, "lex_app_queryitem", "id", ROWS, sortModel=[{"colId": "status", "sort": direction}],
                )
                self.assertEqual(sorted(seen), self.item_ids)
                self.assertEqual(terms, [f"lex_app_queryitem.status {direction.upper()}", "lex_app_queryitem.id ASC"])

    # -- 14.88 ---------------------------------------------------------
    def test_14_88_a_primary_key_in_the_sort_is_kept_as_asked(self):
        """
        Scenario 14.88: the primary key is added once, and only when missing
        Given: 60 items
        When: the grid POST is sorted by id downwards, and the GET list by ``-id``
        Then: the rows come in that order and the primary key is ordered by once
        """
        seen, terms = self._walk(ITEM, "lex_app_queryitem", "id", ROWS, sortModel=[{"colId": "id", "sort": "desc"}])
        self.assertEqual(seen, self.item_ids[::-1])
        self.assertEqual(terms, ["lex_app_queryitem.id DESC"])

        with CaptureQueriesContext(connection) as captured:
            resp = self.client.get(self.url_list(ITEM), {"ordering": "-id", "perPage": PAGE})
        self.assertEqual([row["id"] for row in resp.json()["results"]], self.item_ids[::-1][:PAGE])
        self.assertEqual(_order_terms(captured, "lex_app_queryitem"), ["lex_app_queryitem.id DESC"])

    # -- 14.89 ---------------------------------------------------------
    def test_14_89_get_list_pages_hold_every_row_once(self):
        """
        Scenario 14.89: the plain GET list, ordered by a repeated value or not at all
        Given: 60 items with three different statuses
        When: the pages are walked with ``ordering=status`` and without ``ordering``
        Then: every item appears exactly once and the primary key ends the order
        """
        for params, expected in (
            ({"ordering": "status"}, ["lex_app_queryitem.status ASC", "lex_app_queryitem.id ASC"]),
            ({}, ["lex_app_queryitem.id ASC"]),
        ):
            with self.subTest(params=params):
                seen = []
                for page in range(1, ROWS // PAGE + 2):
                    with CaptureQueriesContext(connection) as captured:
                        resp = self.client.get(self.url_list(ITEM), {**params, "perPage": PAGE, "page": page})
                    self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.content[:300])
                    seen += [row["id"] for row in resp.json()["results"]]
                    self.assertEqual(_order_terms(captured, "lex_app_queryitem"), expected)
                self.assertEqual(sorted(seen), self.item_ids)

    # -- 14.90 ---------------------------------------------------------
    def test_14_90_the_model_s_own_order_is_kept_on_the_get_list(self):
        """
        Scenario 14.90: a model with ``Meta.ordering``
        Given: items whose model orders by status, downwards
        When: the GET list is asked without ``ordering``
        Then: that order applies, and the primary key ends it
        """
        with mock.patch.object(QueryItem._meta, "ordering", ["-status"]):
            with CaptureQueriesContext(connection) as captured:
                resp = self.client.get(self.url_list(ITEM), {"perPage": PAGE})
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.content[:300])
        self.assertEqual(
            _order_terms(captured, "lex_app_queryitem"), ["lex_app_queryitem.status DESC", "lex_app_queryitem.id ASC"],
        )

    # -- 14.91 ---------------------------------------------------------
    def test_14_91_audit_log_pages_hold_every_entry_once(self):
        """
        Scenario 14.91: the audit log, sorted by a column with repeated values
        Given: 20 audit entries of two authors about readable items
        When: the grid POST is walked page by page, sorted by author
        Then: every entry appears exactly once and the primary key ends the order
        """
        content_type = ContentType.objects.get_for_model(QueryItem)
        for n in range(20):
            AuditLog.objects.create(
                author=f"author-{n % 2}", resource=ITEM, action="create", content_type=content_type,
                object_id=self.item_ids[n], payload={"id": self.item_ids[n]},
            )
        table = AuditLog._meta.db_table
        seen, terms = self._walk("auditlog", table, "id", 20, sortModel=[{"colId": "author", "sort": "asc"}])
        self.assertEqual(sorted(seen), sorted(AuditLog.objects.values_list("pk", flat=True)))
        self.assertEqual(terms, [f"{table}.author ASC", f"{table}.id ASC"])

    # -- 14.92 ---------------------------------------------------------
    def test_14_92_group_pages_hold_every_group_once(self):
        """
        Scenario 14.92: a level of groups, unsorted and sorted by an equal total
        Given: 60 items in three statuses, every status with the same total
        When: the groups are walked one per page, with and without a sort on the total, in
              normal and in pivot mode
        Then: every group appears exactly once and the group's key ends the order
        """
        states = sorted(choice for choice, _ in QUERY_STATUS_CHOICES)
        for pivot, total in ((False, "amount"), (True, "true__amount__sum")):
            extra = {"pivotMode": True, "pivotCols": [_col("is_active")]} if pivot else {}
            for sort_model in ([], [{"colId": total, "sort": "desc"}]):
                with self.subTest(pivot=pivot, sort_model=sort_model):
                    seen, terms = self._walk(
                        ITEM, "lex_app_queryitem", "status", 3, page=1, sortModel=sort_model,
                        rowGroupCols=[_col("status")], valueCols=[_col("amount", "sum")], **extra,
                    )
                    self.assertEqual(seen, states)
                    self.assertEqual(len(terms), len(sort_model) + 1, terms)
                    self.assertEndsWithGroupKey(terms, "status")

    # -- 14.93 ---------------------------------------------------------
    def test_14_93_groups_of_a_relation_end_with_its_own_column(self):
        """
        Scenario 14.93: groups of a foreign key whose model orders by a repeated name
        Given: three categories, two of them with the same name, ordered by name
        When: the groups are walked one per page, sorted by the category
        Then: every category appears exactly once; the foreign key's column ends the order
        """
        with mock.patch.object(QueryCategory._meta, "ordering", ["name"]):
            seen, terms = self._walk(
                ITEM, "lex_app_queryitem", "category", 3, page=1,
                rowGroupCols=[_col("category")], sortModel=[{"colId": "category", "sort": "asc"}],
            )
        self.assertEqual(sorted(seen), sorted(category.pk for category in self.categories))
        self.assertEqual(len(terms), 2, terms)
        self.assertEndsWithGroupKey(terms, "category_id")

    # -- 14.94 ---------------------------------------------------------
    def test_14_94_an_order_in_the_url_does_not_split_groups(self):
        """
        Scenario 14.94: ``?ordering=`` on a grouped grid POST
        Given: 60 items in three statuses
        When: the groups are asked for with ``?ordering=name`` in the URL
        Then: there is one row per status, not one per item
        """
        resp = self.client.post(
            self.url_list(ITEM) + "?ordering=name", _ag(rowGroupCols=[_col("status")]), format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.content[:300])
        self.assertEqual([row["__childCount"] for row in resp.json()["rowData"]], [ROWS // 3] * 3)

    # -- 14.95 ---------------------------------------------------------
    def test_14_95_an_export_has_the_order_of_the_grid(self):
        """
        Scenario 14.95: an export of a sorted grid
        Given: 60 items with three different statuses and a caller who may export
        When: the grid is exported, sorted by status
        Then: the sheet's query ends with the primary key, like the grid's pages
        """
        payload = {
            "ag_export": {
                **_ag(sortModel=[{"colId": "status", "sort": "asc"}]),
                "columns": [{"dataKey": "name", "headerName": "Name"}],
                "includeColumnLabels": True,
            }
        }
        with mock.patch(
            "lex.core.models.LexModel.UserContext._resolve_keycloak_scopes",
            return_value={"export", "read", "list"},
        ), CaptureQueriesContext(connection) as captured:
            resp = self.client.post(self.url_export(ITEM), payload, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(
            _order_terms(captured, "lex_app_queryitem"), ["lex_app_queryitem.status ASC", "lex_app_queryitem.id ASC"],
        )


class TestCluster14m_FieldsHiddenOnSomeRows(E2ETestCase):
    """Cluster 14m: an answer must not depend on a value the caller may not read."""

    e2e_models = SEALED_MODELS

    def setUp(self):
        super().setUp()
        QuerySealedItem.objects.create(name="open", amount=500, region="north")
        self.sealed = QuerySealedItem.objects.create(name="sealed", sealed=True, amount=1, region="south")

    def _assert_same_answer(self, ask):
        """``ask`` answers alike whatever the sealed row's hidden fields hold."""
        answers = []
        for amount, region in ((1, "south"), (9000, "west")):
            QuerySealedItem.objects.filter(pk=self.sealed.pk).update(amount=amount, region=region)
            resp = ask()
            if resp.status_code not in (200, 400):
                raise RuntimeError(resp.content[:300])  # not the leak the xfail stands for
            answers.append(resp.json())
        self.assertEqual(*answers, "the answer shows a value the caller may not read")

    def _assert_grid_hides(self, **request):
        self._assert_same_answer(lambda: self.client.post(self.url_list(SEALED_ITEM), _ag(**request), format="json"))

    # -- 14.96 ---------------------------------------------------------
    def test_14_96_the_rows_themselves_hide_the_field(self):
        """
        Scenario 14.96: the list of rows honours the row's own rule
        Given: an open row and a sealed row whose amount and region the caller may not read
        When: the grid's rows are asked for before and after the hidden values change
        Then: the answers are equal, and only the open row shows its amount
        """
        self._assert_grid_hides()
        rows = self.client.post(self.url_list(SEALED_ITEM), _ag(), format="json").json()["rowData"]
        self.assertEqual({row["name"]: row.get("amount") for row in rows}, {"open": 500, "sealed": None})

    # -- 14.97 ---------------------------------------------------------
    @pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-059")
    def test_14_97a_a_group_total_leaves_the_field_out(self):
        """Scenario 14.97a: Given a row hiding its amount / When grouping by name with a
        sum of amount / Then the totals do not depend on the hidden amount."""
        self._assert_grid_hides(rowGroupCols=[_col("name")], valueCols=[_col("amount", "sum")])

    @pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-059")
    def test_14_97b_a_group_key_leaves_the_field_out(self):
        """Scenario 14.97b: Given a row hiding its region / When grouping by region / Then
        the groups do not depend on the hidden region."""
        self._assert_grid_hides(rowGroupCols=[_col("region")])

    @pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-059")
    def test_14_97c_a_pivot_column_leaves_the_field_out(self):
        """Scenario 14.97c: Given a row hiding its region / When pivoting on region with a
        count of name / Then the pivot columns do not depend on the hidden region."""
        self._assert_grid_hides(pivotMode=True, pivotCols=[_col("region")], valueCols=[_col("name", "count")])

    @pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-059")
    def test_14_97d_a_grid_filter_leaves_the_field_out(self):
        """Scenario 14.97d: Given a row hiding its amount / When the grid filters amount > 100
        / Then the rows returned do not depend on the hidden amount."""
        self._assert_grid_hides(
            filterModel={"amount": {"filterType": "number", "type": "greaterThan", "filter": 100}},
        )

    @pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-059")
    def test_14_97e_a_grid_sort_leaves_the_field_out(self):
        """Scenario 14.97e: Given a row hiding its amount / When the grid sorts by amount /
        Then the order of the rows does not depend on the hidden amount."""
        self._assert_grid_hides(sortModel=[{"colId": "amount", "sort": "asc"}])

    # -- 14.98 ---------------------------------------------------------
    @pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-059")
    def test_14_98a_a_get_filter_leaves_the_field_out(self):
        """Scenario 14.98a: Given a row hiding its amount / When the GET list is asked
        ``amount__gt=100`` / Then the rows returned do not depend on the hidden amount."""
        self._assert_same_answer(lambda: self.client.get(self.url_list(SEALED_ITEM), {"amount__gt": 100}))

    @pytest.mark.xfail(strict=True, raises=AssertionError, reason="BUG-059")
    def test_14_98b_a_get_ordering_leaves_the_field_out(self):
        """Scenario 14.98b: Given a row hiding its amount / When the GET list is ordered by
        amount / Then the order of the rows does not depend on the hidden amount."""
        self._assert_same_answer(lambda: self.client.get(self.url_list(SEALED_ITEM), {"ordering": "amount"}))
