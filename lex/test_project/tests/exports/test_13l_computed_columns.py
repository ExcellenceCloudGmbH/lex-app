"""What an export takes for a column that is no database column.

Intent: an export reads. A column is a field, a property, what a serializer or the manager gives out, the record's
name, or a method the model names for it; every other name is left out, and nothing of the model runs because of it.
A column that leads to another record follows that record's rules, as a foreign key does.
Cluster 13l -- scenarios 13.66-13.79. Type: E.
Covers: lex/api/utils/export_columns.py, lex/api/views/file_operations/ModelExport.py.
Run: python -m lex pytest lex/test_project/tests/exports/test_13l_computed_columns.py -v
"""

from __future__ import annotations

from contextlib import nullcontext
from io import BytesIO
from unittest import mock

import openpyxl
import pytest
from rest_framework import serializers

from lex.api.views.file_operations.ModelExport import ModelExportView
from lex.core.models.CalculationModel import CalculationModel
from lex.core.models.LexModel import LexModel, PermissionResult
from lex.test_project.tests.crud_api.rule_models import RuleDesk, RulePay
from lex.test_project.tests.crud_api.write_models import WriteTag
from lex.test_project.tests.queries.models import QueryDefaultPermissionItem

from . import test_13k_read_rules as read_rules
from .models import (
    ACTING,
    FAST,
    RULED,
    SEALED_ORDER,
    ExportActingItem,
    ExportPointer,
    ExportRuledItem,
    ExportSealedItem,
    ExportSealedOrder,
    FastExportItem,
)

pytestmark = pytest.mark.exports

DEFAULT = mock.patch.object(ExportActingItem, "permission_export", LexModel.permission_export)


class ActingCase(read_rules.ReadRulesCase):
    """Orders for the three items, and records with computed columns that lead to them."""

    e2e_models = [*read_rules.ReadRulesCase.e2e_models, ExportActingItem, ExportPointer, WriteTag, RuleDesk, RulePay]

    def setUp(self):
        super().setUp()
        self.acting = []
        for item in (self.open, self.sealed, self.withheld):
            order = ExportSealedOrder.objects.create(name=f"to {item.name}", item=item)
            self.acting.append(ExportActingItem.objects.create(name=item.name, order=order))
        ExportActingItem.DONE.clear()

    def _acting(self, *columns, **more):
        """The rows of the streamed export, which the default export right gives."""
        with DEFAULT:
            return self._rows(self._grid("name", *columns, model=ACTING, **more))


class TestCluster13l_ComputedColumns(ActingCase):
    # -- 13.66 ---------------------------------------------------------
    def test_13_66_an_export_runs_no_method(self):
        """
        Scenario 13.66: names that are methods
        Given: a calculation model whose own methods act, with both kinds of export rule, and records that point at others
        When: every public name of the model that isn't a field is asked for, plain, through a relation and in groups,
              with the security switches on and off
        Then: no method ran but the one the model names, and the records are as they were
        """
        fields = {field.name for field in ExportActingItem._meta.get_fields()}
        names = sorted({
            name for cls in (ExportActingItem, CalculationModel, LexModel) for name in dir(cls)
            if not name.startswith("__") and name not in fields
        })
        names += [f"{relation}.{name}" for relation in ("order", "order.item", "item") for name in names]
        before = list(ExportActingItem._base_manager.order_by("pk").values())
        others = list(ExportSealedOrder._base_manager.order_by("pk").values())
        for env in ({}, {"LEX_LEGACY_SECURITY": "true"}):
            self._env(**env)
            for default, rule in ((True, DEFAULT), (False, nullcontext())):
                with self.subTest(env=env, default=default), rule:
                    rows = self._rows(self._grid("name", *names, model=ACTING))
                    acting = {"delete", "save", "calculate", "close_books", "close_all", "order.delete"}
                    self.assertEqual(acting & set(rows[0]), set())
                    self._grid("name", *names, model=ACTING, rowGroupCols=[read_rules._col("name")], valueCols=[read_rules._col("delete", "sum")])
                    self._grid("name", model=ACTING, rowGroupCols=[read_rules._col("close_books")])
        self.assertEqual(ExportActingItem.DONE, [])
        self.assertEqual(list(ExportActingItem._base_manager.order_by("pk").values()), before)
        self.assertEqual(list(ExportSealedOrder._base_manager.order_by("pk").values()), others)

    # -- 13.67 ---------------------------------------------------------
    def test_13_67_what_is_a_column(self):
        """
        Scenario 13.67: the names an export writes
        Given: a model with a property, a cached property, a value its manager adds, a named method, and a property that raises
        When: they are exported, with the record's name; then with a serializer that reads a method and has its own field
        Then: each has its value, the one that raises is blank, and the serializer's method is written as in the grid
        """
        asked = ("label", "cached", "double", "named", "short_description", "raises", "action", "close_books")
        self.assertEqual(self._acting(*asked)[0], {
            "name": "open", "label": "label open", "cached": "cached open", "double": 2, "named": "named open",
            "short_description": "Acting<open>", "raises": None, "action": None,
        })

        class Own(serializers.ModelSerializer):
            close_books = serializers.ReadOnlyField()
            delete = serializers.ReadOnlyField()
            extra = serializers.SerializerMethodField()

            class Meta:
                model = ExportActingItem
                fields = ["name", "close_books", "delete", "extra"]

            def get_extra(self, obj):
                return "extra"

        for text, there in (("close_books_now", False), ("close_books", True)):  # a name without a comma is text
            ExportActingItem.DONE.clear()
            with mock.patch.object(ExportActingItem, "lex_export_methods", text):
                self.assertEqual("close_books" in self._acting("close_books")[0], there)
            self.assertEqual("close_books" in ExportActingItem.DONE, there)
        with mock.patch.object(ExportActingItem, "api_serializers", {"own": Own}, create=True):
            row = self._acting("close_books", "delete", "extra")[0]
        self.assertEqual(row, {"name": "open", "close_books": "closed", "extra": None})
        self.assertNotIn("delete", ExportActingItem.DONE)

    # -- 13.68 ---------------------------------------------------------
    def test_13_68_a_property_that_is_a_record(self):
        """
        Scenario 13.68: a property that returns another record
        Given: records whose property is an item: one hides a field, one hides its amount as well, one may not be read
        When: the property, its fields, a computed column of it, and a list and a queryset of records are exported
        Then: they follow the item's rules: the name where it may be read, else the key; no field and no computed
              column that the item hides
        """
        ExportSealedItem.objects.filter(pk=self.open.pk).update(state="full")
        rows = self._acting("item", "item.name", "item.amount", "item.amount_label", "items", "orders", "table")
        cells = [[row[name] for name in ("item", "item.name", "item.amount", "item.amount_label")] for row in rows]
        self.assertEqual(cells, [
            ["Sealed<open>", "open", 500, "500 EUR"],
            ["Sealed<sealed>", "sealed", None, None],
            [self.withheld.pk, None, None, None],
        ])
        self.assertEqual(rows[2]["items"], str([self.withheld.pk] * 2))
        self.assertIn("ExportSealedOrder object", rows[0]["orders"])
        self.assertEqual({row["table"] for row in rows}, {None})
        with mock.patch.object(ExportSealedOrder, "permission_read", lambda self, uc: PermissionResult.deny("13l")):
            rows = self._acting("order", "orders")
        self.assertEqual([(row["order"], row["orders"]) for row in rows],
                         [(one.order_id, str([one.order_id])) for one in self.acting])

    # -- 13.69 ---------------------------------------------------------
    def test_13_69_a_computed_column_of_a_related_record(self):
        """
        Scenario 13.69: computed columns through foreign keys, beside the keys themselves
        Given: records that lead over an order to an item
        When: the item's computed column and name are exported with the foreign key's column, in both spellings
        Then: every column is there, filled where the item hides nothing
        """
        ExportSealedItem.objects.filter(pk=self.open.pk).update(state="full")
        rows = self._acting("order_id", "order.item_id", "order.item.name", "order.item.amount_label", "label")
        self.assertEqual(list(rows[0]), [
            "name", "order_id", "order.item_id", "order.item.name", "order.item.amount_label", "label"])
        self.assertEqual([(row["order.item.name"], row["order.item.amount_label"]) for row in rows],
                         [("open", "500 EUR"), ("sealed", None), (None, None)])
        self.assertEqual({row["label"] is None for row in rows}, {False})

    # -- 13.70 ---------------------------------------------------------
    def test_13_70_a_relation_that_hides_nothing(self):
        """
        Scenario 13.70: a dotted computed column of a model without rules
        Given: a record with a category
        When: the category's name in both spellings is exported
        Then: it is written
        """
        from .models import ExportCategory

        FastExportItem.objects.create(name="a", category=ExportCategory.objects.create(name="alpha"))
        row, = self._rows(self._grid("name", "category.name", "category.short_description", model=FAST))
        self.assertEqual((row["category.name"], "alpha" in row["category.short_description"]), ("alpha", True))


class TestCluster13l_KeysAndRights(read_rules.ReadRulesCase):
    e2e_models = [*read_rules.ReadRulesCase.e2e_models, ExportPointer]

    # -- 13.71 ---------------------------------------------------------
    def test_13_71_a_row_without_values_says_which_it_is(self):
        """
        Scenario 13.71: records that may be read but not exported, when no key is asked for
        Given: records without the export right on the model, with a right on one record, and with an own export rule
        When: columns are exported from the grid, a foreign key among them, from the table and its history
        Then: the key is written in front, and every row has it; a key that is asked for isn't written twice
        """
        ExportRuledItem.objects.create(name="kept", state="kept")
        ExportRuledItem.objects.create(name="open")
        orders = [ExportSealedOrder.objects.create(name=name, item=self.open).pk for name in ("one", "two")]
        kept, other = (FastExportItem.objects.create(name=name) for name in ("kept", "other"))
        self.scopes.stop()

        for columns in (("name", "item"), ("item",), ("name", "item.id", "item_id"), ("name", "id")):
            rows = self._rows(self._grid(*columns, model=SEALED_ORDER))
            self.assertEqual([row["id"] for row in rows], orders, columns)
            self.assertEqual({value for row in rows for name, value in row.items() if name != "id"} - {None}, set())
        versions = self._rows(self._grid("name", "item", model=ExportSealedOrder.history.model._meta.model_name))
        self.assertEqual({row["id"] for row in versions}, set(orders))
        self.assertTrue(all(row["history_id"] for row in versions))

        for model in (RULED, ExportRuledItem.history.model._meta.model_name):
            rows = self._rows(self._grid("name", "amount", "short_description", model=model))
            self.assertEqual([row["name"] for row in rows], [None, "open"])
            self.assertEqual([row["short_description"] is None for row in rows], [True, False])
            self.assertTrue(all(row["id"] for row in rows))
        with self._granted([{"rsname": "lex_app.FastExportItem", "resource_set_id": str(kept.pk), "scopes": ["export"]}]):
            rows = self._rows(self._grid("name", "short_description", "compute_amount_times_count", model=FAST))
        self.assertEqual([list(row.values()) for row in rows], [
            [kept.pk, "kept", str(kept), 0], [other.pk, None, None, None]])

    # -- 13.72 ---------------------------------------------------------
    def test_13_72_an_export_right_on_the_history_table(self):
        """
        Scenario 13.72: the export right, given for the history table
        Given: a model with the default export permission, and the right on its history, for all or for one record
        When: the history and the table are exported
        Then: the versions are written with their values, those of the one record in the second case; the table
              itself comes with its keys alone
        """
        kept, other = (ExportSealedOrder.objects.create(name=name, item=self.open) for name in ("kept", "other"))
        history = ExportSealedOrder.history.model
        self.scopes.stop()
        for record, names in ((None, {"kept", "other"}), (str(kept.pk), {"kept", None})):
            grants = [{"rsname": f"lex_app.{history.__name__}", "resource_set_id": record, "scopes": ["export"]}]
            with self._granted(grants):
                for resp in (self._plain(history._meta.model_name), self._grid("name", model=history._meta.model_name)):
                    self.assertEqual({row["name"] for row in self._rows(resp)}, names)
                self.assertEqual({row["name"] for row in self._rows(self._plain(SEALED_ORDER))}, {None})

    # -- 13.73 ---------------------------------------------------------
    def test_13_73_names_where_the_grants_decide(self):
        """
        Scenario 13.73: the name of a related record whose rights are left to the grants
        Given: records that point at an item with the default permissions, exported by a person and a superuser without
               a grant for it, and by an API key, which has its rights for every record
        When: the item's own column and its name are exported
        Then: the superuser's and the key's sheets have the name, the person's has the key alone
        """
        item = QueryDefaultPermissionItem.objects.create(name="Mill")
        ExportPointer.objects.create(name="one", item=item)
        self.scopes.stop()

        def cells():
            with self._granted([{"rsname": "lex_app.ExportPointer", "resource_set_id": None, "scopes": ["export"]}]):
                row, = self._rows(self._grid("name", "item", "item.name", model="exportpointer"))
            return row["item"], row["item.name"]

        self.assertEqual(cells(), (item.pk, None))
        self.user.is_superuser = True
        self.user.save()
        self.assertEqual(cells(), (str(item), "Mill"))
        self.user.is_superuser = False
        self.user.save()
        self.authenticate_as_api_key(name="Callback")
        self.assertEqual(cells(), (str(item), "Mill"))


class TestCluster13l_NamesAndRows(ActingCase):
    # -- 13.74 ---------------------------------------------------------
    def test_13_74_a_field_with_another_name(self):
        """
        Scenario 13.74: a serializer that gives a hidden field, and a field of a related record, another name
        Given: a record whose salary is hidden, at a desk that may not be read
        When: both names of each are exported from the grid, and the table without a grid
        Then: neither value is in the sheet, under any name; the project's own columns are
        """
        self.user.is_superuser = False
        self.user.save()
        desk = RuleDesk.objects.create(name="hidden desk")
        RulePay.objects.create(name="Kim", salary=51235123, desk=desk)
        sheets = [self._rows(self._grid(
            "name", "salary", "wage", "band", "desk", "desk.name", "desk_name", "desk_label", "double", model="rulepay",
        )), self._rows(self._plain("rulepay"))]
        self.assertEqual([rows[0]["name"] for rows in sheets], ["Kim"] * 2)
        self.assertEqual([rows[0]["desk"] for rows in sheets], [desk.pk] * 2)
        for value in ("51235123", "Grade one", "hidden desk"):
            self.assertNotIn(value, str(sheets))

    # -- 13.75 ---------------------------------------------------------
    def test_13_75_an_option_that_is_no_list_of_names(self):
        """
        Scenario 13.75: lex_export_methods given as a method, a property or True
        Given: a model with a method and a property, exported from the grid
        When: the option is each of these, and a list, a tuple and a set
        Then: the first three name no method, and the export goes on; the others name theirs
        """
        for option in (lambda self: ["close_books"], property(lambda self: ["close_books"]), True, None):
            with mock.patch.object(ExportActingItem, "lex_export_methods", option):
                self.assertEqual(self._acting("label", "close_books")[0], {"name": "open", "label": "label open"})
        self.assertNotIn("close_books", ExportActingItem.DONE)
        for option in (["close_books"], ("close_books",), {"close_books"}):
            with mock.patch.object(ExportActingItem, "lex_export_methods", option):
                self.assertEqual(self._acting("close_books")[0]["close_books"], "closed")

    # -- 13.76 ---------------------------------------------------------
    def test_13_76_a_related_record_that_may_not_be_exported(self):
        """
        Scenario 13.76: the export right on the exported table alone
        Given: pointers that may be exported, at an item that may be read and not exported
        When: the rows of one group are exported with the item's name, and the pointers are grouped by the item's name
        Then: the item's name is left out, and the grouping is refused; with the right on the item both are given
        """
        item = QueryDefaultPermissionItem.objects.create(name="Mill")
        ExportPointer.objects.create(name="one", item=item)
        self.scopes.stop()
        self.user.is_superuser = False
        self.user.save()

        def answers(*scopes):
            rights = {"ExportPointer": ["export"], "QueryDefaultPermissionItem": list(scopes)}
            with self._granted([{"rsname": f"lex_app.{one}", "resource_set_id": None, "scopes": given}
                                for one, given in rights.items()]):
                row, = self._rows(self._grid("name", "item__short_description", model="exportpointer",
                                             rowGroupCols=[read_rules._col("name")], groupKeys=["one"]))
                grouped = self._grid("item__name", model="exportpointer", rowGroupCols=[read_rules._col("item__name")])
                return row["item__short_description"], grouped.status_code

        self.assertEqual(answers("read", "list"), (None, 400))
        self.assertEqual(answers("read", "list", "export"), (str(item), 200))

    # -- 13.77 ---------------------------------------------------------
    def test_13_77_a_row_whose_record_is_gone(self):
        """
        Scenario 13.77: a record that disappears while the export is written
        Given: a row that was read, and whose record can't be found when the row is judged
        When: the export is written
        Then: the row is left out, because nothing says what it may show
        """
        ExportRuledItem.objects.create(name="open", amount=5)
        collect = ModelExportView._collect_ag_export_rows

        def with_one_more(view, **given):
            return [*collect(view, **given), {"id": 10**6, "name": "gone", "amount": 7}]

        with mock.patch.object(ModelExportView, "_collect_ag_export_rows", with_one_more):
            rows = self._rows(self._grid("name", "amount", model=RULED))
        self.assertEqual([row["name"] for row in rows], ["open"])

    # -- 13.78 ---------------------------------------------------------
    def test_13_78_a_record_that_shows_no_field(self):
        """
        Scenario 13.78: a rule that allows a record and names no field the model has
        Given: such a record beside an ordinary one
        When: both are exported
        Then: the first is left out, as one that may not be read
        """
        def rule(item, uc):
            return PermissionResult.allow_fields({"no_such_field"} if item.state == "sealed" else {"name"}, "13l")

        with mock.patch.object(ExportSealedItem, "permission_read", rule):
            for resp in (self._plain(), self._grid("name")):
                names = [row["name"] for row in self._rows(resp)]
                self.assertEqual(sorted(names), ["open", "withheld"])

    # -- 13.79 ---------------------------------------------------------
    def test_13_79_text_stays_text(self):
        """
        Scenario 13.79: text that a spreadsheet could take for something else
        Given: records whose text begins like a formula, a number or an address, and a column title that does
        When: they are exported without a grid, from the grid with the default export right and with an own one, and
              as one group; and with a number and a date beside them
        Then: every cell and title holds the text as it is, no cell is a formula or a link; the number is a number and
              the date a date
        """
        from datetime import date

        texts = ["=1+1", "+1", "-1", "@x", "http://example.org/a", "mailto:a@example.org",
                 "{=1+1}", "internal:Sheet1!A1"]
        for text in texts:
            FastExportItem.objects.create(name=text, count=3, happened_on=date(2026, 5, 4))
            ExportRuledItem.objects.create(name=text, amount=3)

        def cells(resp):
            sheet = openpyxl.load_workbook(BytesIO(b"".join(resp.streaming_content))).active
            found = [cell for row in sheet.iter_rows() for cell in row]
            self.assertEqual([cell.coordinate for cell in found if cell.hyperlink or cell.data_type == "f"], [])
            titles = [cell.value for cell in sheet[1]]
            return [dict(zip(titles, row)) for row in sheet.iter_rows(min_row=2)]

        def titled(model, *fields, **request):
            with mock.patch.object(self.client, "post", wraps=self.client.post) as sent:
                self._grid("name", *fields, model=model, **request)
            url, payload = sent.call_args.args
            payload["ag_export"]["columns"][0]["headerName"] = "=2+2"
            return cells(self.client.post(url, payload, format="json"))

        grouped = {"rowGroupCols": [read_rules._col("count")], "groupKeys": ["3"]}
        by_name = {"rowGroupCols": [read_rules._col("name")]}
        for title, rows in {
            "plain": ("name", cells(self._plain(FAST))), "plain, own rule": ("name", cells(self._plain(RULED))),
            "streamed": ("=2+2", titled(FAST, "count", "happened_on")),
            "streamed, computed": ("=2+2", titled(FAST, "display_label")),
            "own rule": ("=2+2", titled(RULED, "amount")),
            "one group": ("=2+2", titled(FAST, "count", **grouped)), "groups": ("=2+2", titled(FAST, **by_name)),
        }.items():
            with self.subTest(path=title):
                name, rows = rows
                self.assertEqual(sorted(row[name].value for row in rows), sorted(texts))
                self.assertEqual({row[name].data_type for row in rows}, {"s"})
                for row in rows:
                    for number in {"count", "amount"} & set(row):
                        if row[number].value is not None and title != "plain":
                            self.assertEqual((row[number].value, row[number].data_type), (3, "n"))
                    if "happened_on" in row:
                        self.assertTrue(row["happened_on"].is_date)
