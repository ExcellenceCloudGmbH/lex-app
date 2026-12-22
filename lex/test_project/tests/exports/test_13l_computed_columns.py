"""What an export takes for a column that is no database column.

Intent: an export reads. A column is a field, a property, what a serializer or the manager gives out, the record's
name, or a method the model names for it; every other name is left out, and nothing of the model runs because of it.
A column that leads to another record follows that record's rules, as a foreign key does.
Cluster 13l -- scenarios 13.66-13.73. Type: E.
Covers: lex/api/utils/export_columns.py, lex/api/views/file_operations/ModelExport.py.
Run: python -m lex pytest lex/test_project/tests/exports/test_13l_computed_columns.py -v
"""

from __future__ import annotations

from contextlib import nullcontext
from unittest import mock

import pytest
from rest_framework import serializers

from lex.core.models.CalculationModel import CalculationModel
from lex.core.models.LexModel import LexModel, PermissionResult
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


class TestCluster13l_ComputedColumns(read_rules.ReadRulesCase):
    e2e_models = [*read_rules.ReadRulesCase.e2e_models, ExportActingItem]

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
