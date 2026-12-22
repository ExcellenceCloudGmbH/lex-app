"""Fields that a serializer gives another name than the model does.

Intent: a permission rule names the model's fields. A serializer may give such a field another name, or give out a value
of a related record; the rule of the field behind the name holds for it, in what is read and in what is written, and a
related record's own rule holds for its values.
Cluster 2p -- scenarios 2.154-2.161. Type: E.
Covers: lex/api/utils/field_sources.py, lex/api/security.py, lex/api/serializers/base_serializers.py,
lex/api/filter_policy.py, lex/api/views/model_entries/mixins/PermissionAwareSerializerMixin.py.
Run: python -m lex pytest lex/test_project/tests/crud_api/test_2p_renamed_fields.py -v
"""

from __future__ import annotations

from unittest import mock

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from lex.api.views.model_entries.mixins.PermissionAwareSerializerMixin import add_permission_checks
from lex.audit_logging.models.AuditLog import AuditLog
from lex.core.models.LexModel import PermissionResult

from .rule_models import RuleDesk, RuleNote, RulePay, RulePaySerializer, RuleVan, RuleVisit
from .test_2o_write_rules import RuleCase
from .write_models import WriteTag

pytestmark = pytest.mark.crud_api


class TestCluster2p_RenamedFields(RuleCase):
    def setUp(self):
        super().setUp()
        self.desk = RuleDesk.objects.create(name="Alder", limit=90090090)
        self.hidden = RuleDesk.objects.create(name="hidden", limit=90090090)
        self.pay = RulePay.objects.create(name="Kim", salary=51235123, desk=self.desk)
        self.start_over()

    def _stored(self):
        self.pay.refresh_from_db()
        return self.pay.name, self.pay.salary, self.pay.desk_id, list(self.pay.tags.values_list("pk", flat=True))

    # -- 2.154 ---------------------------------------------------------
    def test_2_154_a_change_is_judged_by_the_field_behind_the_name(self):
        """
        Scenario 2.154: a change that names the serializer's fields.
        Given: a record whose salary may be neither read nor changed, and whose tags may be read only
        When: a person sends them under the serializer's names, changed and as they are, alone and with another field,
              for one record and for several
        Then: each is refused under the name that was sent, whatever its value where it may not be read; nothing is
              stored. A field they may change is changed, and what changes nothing or can't be written is no change.
        """
        tag = WriteTag.objects.create(label="one")
        before = self._stored()
        for wage in (77997799, 51235123):
            self.refused(self.patch(self.pay, wage=wage), wage=1)
            self.refused(self.patch(self.pay, wage=wage, title="Lee"), wage=1)
        put = self.client.put(self.url_detail("rulepay", self.pay.pk, "run-1"), {"title": "Lee", "wage": 77997799}, format="json")
        self.refused(put, wage=1)
        many = self.client.patch(f"{self.url_many('rulepay')}?ids={self.pay.pk}", {"wage": 77997799}, format="json")
        self.refused(many, wage=1)
        self.refused(self.patch(self.pay, labels=[tag.pk]), labels=1)
        self.assertEqual(self._stored(), before)

        answer = self.patch(self.pay, title="Lee", labels=[], band="Grade two", desk_limit=1, desk_key=self.desk.pk)
        self.assertEqual(answer.status_code, 200, answer.content)
        self.assertEqual(self._stored(), ("Lee", 51235123, self.desk.pk, []))
        self.assertNotIn("51235123", answer.content.decode())

    # -- 2.155 ---------------------------------------------------------
    def test_2_155_a_link_under_another_name(self):
        """
        Scenario 2.155: a foreign key that the serializer writes under another name, by record and by number.
        Given: a desk the person may read, one they may not, and a number no desk has
        When: they link to each of them, on a change and on a new record; and link where the desk may not be changed
        Then: the first is accepted; the others are refused alike; the refused field is the one that was sent
        """
        other, gone = RuleDesk.objects.create(name="Birch"), RuleDesk.objects.create(name="gone")
        missing = gone.pk
        gone.delete()
        for name in ("desk_key", "desk_number"):
            with self.subTest(name=name):
                refused = [self.patch(self.pay, **{name: pk}) for pk in (self.hidden.pk, missing)]
                refused += [self.post("rulepay", title="new", **{name: pk}) for pk in (self.hidden.pk, missing)]
                self.assertEqual({one.status_code for one in refused}, {400})
                texts = {one.content.decode().replace(str(pk), "#")
                         for one, pk in zip(refused, (self.hidden.pk, missing) * 2)}
                self.assertEqual(len(texts), 1, texts)
                self.assertIn(name, texts.pop())
                self.assertEqual(self.patch(self.pay, **{name: other.pk}).status_code, 200)
                self.assertEqual(self._stored()[2], other.pk)
                self.assertEqual(self.patch(self.pay, **{name: self.desk.pk}).status_code, 200)
                rule = PermissionResult.allow_fields({"name"}, "2p")
                with mock.patch.object(RulePay, "permission_edit", lambda pay, uc: rule):
                    self.refused(self.patch(self.pay, **{name: other.pk}), **{name: 1})
                    self.assertEqual(self.patch(self.pay, title="Kim", **{name: self.desk.pk}).status_code, 200)

    # -- 2.156 ---------------------------------------------------------
    def test_2_156_what_is_read_follows_the_field_behind_the_name(self):
        """
        Scenario 2.156: the fields a person gets under the serializer's names.
        Given: a record whose salary and grade are hidden, at a desk whose limit is hidden, then at a hidden desk
        When: it is read alone, in the list, in the grid, as a version, and in its audit entries, after a change
        Then: the hidden values are nowhere; a hidden desk gives its key alone, as the foreign key does; what the
              project works out itself is there; a superuser gets everything
        """
        self.assertEqual(self.patch(self.pay, title="Lee").status_code, 200)
        self.patch(self.pay, wage=77997799)
        self.pay.tags.add(WriteTag.objects.create(label="one"))

        def shown():
            found = [self.client.get(self.url_detail("rulepay", self.pay.pk)).json(),
                     self.extract_results(self.client.get(self.url_list("rulepay")).data)[0],
                     self.client.post(self.url_list("rulepay"), {"startRow": 0, "endRow": 9}, format="json").json()["rowData"][0]]
            return [{name: row.get(name) for name in RulePaySerializer.Meta.fields if name in row} for row in found]

        base = {"id": self.pay.pk, "title": "Lee", "desk_key": self.desk.pk, "desk_number": self.desk.pk,
                "desk_name": "Alder", "labels": [self.pay.tags.get().pk], "doubled": "Lee Lee", "length": 3}
        self.assertEqual(shown(), [base] * 3)
        history = self.client.get(self.url_history("rulepay", self.pay.pk))
        entries = self.client.get(self.url_list("auditlog"))
        for answer in (history, entries):
            self.assertEqual(answer.status_code, 200)
            for value in ("51235123", "Grade one", "77997799", "90090090"):
                self.assertNotIn(value, answer.content.decode())
        self.assertGreaterEqual(AuditLog.objects.filter(resource="rulepay").count(), 1)

        RulePay.objects.filter(pk=self.pay.pk).update(desk=self.hidden)
        moved = {**base, "desk_key": self.hidden.pk, "desk_number": self.hidden.pk}
        del moved["desk_name"]
        self.assertEqual(shown(), [moved] * 3)
        self.as_boss()
        self.assertEqual({(row["wage"], row["band"], row["desk_name"]) for row in shown()},
                         {(51235123, "Grade one", "hidden")})

    # -- 2.157 ---------------------------------------------------------
    def test_2_157_a_name_the_model_uses_for_another_field(self):
        """
        Scenario 2.157: a serializer whose `name` is the salary.
        Given: a model with a field of that name, which may be read, and an audit entry written by the serializer
        When: the person reads the record and the entry, sends the name, and filters by it and by the salary
        Then: the value is left out and the change refused; so is a filter by the salary, and one by the model's own
              name, which the API doesn't give out; a superuser may filter by the salary
        """
        class Swapped(serializers.ModelSerializer):
            name = serializers.IntegerField(source="salary", required=False)

            class Meta:
                fields = ["id", "name"]

        with mock.patch.object(RulePay, "api_serializers", {"default": Swapped}):
            AuditLog.objects.create(author="x", resource="rulepay", action="create", payload={
                "id": self.pay.pk, "id_field": "id", "name": 51235123})
            for url in (self.url_detail("rulepay", self.pay.pk), self.url_list("rulepay"), self.url_list("auditlog")):
                answer = self.client.get(url)
                self.assertEqual(answer.status_code, 200)
                self.assertNotIn("51235123", answer.content.decode())
            self.refused(self.patch(self.pay, name=1), name=1)
            self.assertEqual(self.client.get(self.url_list("rulepay"), {"salary": 51235123}).status_code, 400)
            self.assertEqual(self.client.get(self.url_list("rulepay"), {"name": "Kim"}).status_code, 400)
            self.as_boss()
            self.assertEqual(self.client.get(self.url_list("rulepay"), {"salary": 51235123}).status_code, 200)

    # -- 2.158 ---------------------------------------------------------
    def test_2_158_the_decorator_and_the_queries(self):
        """
        Scenario 2.158: `@add_permission_checks` on such a serializer, and what a longer list costs.
        Given: the decorated serializer; ten records at one desk, then forty
        When: a renamed field is validated; the list is read
        Then: the refusal names the field that was sent; forty records take no more queries than ten
        """
        class Checked(RulePaySerializer):
            class Meta(RulePaySerializer.Meta):
                model = RulePay

        request = mock.Mock(user=self.user, session={}, user_permissions=[], spec=["user", "session", "user_permissions"])
        judged = add_permission_checks(Checked)(self.pay, data={"wage": 1}, partial=True, context={"request": request})
        with self.assertRaisesRegex(PermissionDenied, "'wage'"):
            judged.run_validation({"wage": 1})

        counts = []
        for size in (10, 40):
            for number in range(RulePay.objects.count(), size):
                RulePay.objects.create(name=f"p{number}", desk=self.desk)
            with CaptureQueriesContext(connection) as asked:
                rows = self.extract_results(self.client.get(self.url_list("rulepay"), {"page": 1, "perPage": 100}).data)
            self.assertEqual(len(rows), size)
            counts.append(sum("ruledesk" not in q["sql"] and "tags" not in q["sql"] for q in asked.captured_queries))
        self.assertEqual(counts[0], counts[1])

    # -- 2.159 ---------------------------------------------------------
    def test_2_159_a_field_of_a_related_record(self):
        """
        Scenario 2.159: a serializer whose own `update()` writes fields of the desk, and of the desk's chief.
        Given: a desk whose name may be changed and whose limit may not, a hidden desk, and a record without a desk
        When: a person sends the desk's name, its limit and its key; also with the desk closed to changes, and with
              the foreign key closed; and the same without an `update()` of the serializer's own
        Then: the desk's own rule decides, as if the desk were changed; a desk they may not read is none they may
              change; without a desk, the rule of the foreign key decides. Without `update()`, it is DRF's error
        """
        class Through(serializers.ModelSerializer):
            desk_name = serializers.CharField(source="desk.name", required=False)
            desk_limit = serializers.IntegerField(source="desk.limit", required=False)
            desk_id_there = serializers.IntegerField(source="desk.id", required=False)

            class Meta:
                fields = ["id", "desk_name", "desk_limit", "desk_id_there"]

        class Writes(Through):
            def update(self, instance, validated_data):
                sent = validated_data.pop("desk", {})
                if "id" in sent:
                    instance.desk_id = sent.pop("id")
                elif instance.desk_id is None and sent:
                    instance.desk = RuleDesk.objects.create()
                RuleDesk.objects.filter(pk=instance.desk_id).update(**sent)
                instance.save()
                return instance

        only_name = PermissionResult.allow_fields({"name"}, "2p")
        closed = mock.patch.object(RulePay, "permission_edit", lambda pay, uc: only_name)
        with mock.patch.object(RulePay, "api_serializers", {"default": Writes}):
            self.assertEqual(self.patch(self.pay, desk_name="Birch").status_code, 200)
            self.desk.refresh_from_db()
            self.assertEqual(self.desk.name, "Birch")
            for limit in (1, 90090090):
                self.refused(self.patch(self.pay, desk_limit=limit), desk_limit=1)
            with closed:  # the desk is changed, not which desk it is
                self.assertEqual(self.patch(self.pay, desk_name="Cedar").status_code, 200)
                self.refused(self.patch(self.pay, desk_id_there=self.hidden.pk), desk_id_there=1)
            with mock.patch.object(RuleDesk, "permission_edit", lambda desk, uc: PermissionResult.deny("2p")):
                self.refused(self.patch(self.pay, desk_name="Dogwood"), desk_name=1)
            linked = self.patch(self.pay, desk_id_there=self.hidden.pk)
            self.assertEqual((linked.status_code, "does not exist" in linked.content.decode()), (400, True))

            RulePay.objects.filter(pk=self.pay.pk).update(desk=self.hidden)
            self.refused(self.patch(self.pay, desk_name="Elm"), desk_name=1)
            RulePay.objects.filter(pk=self.pay.pk).update(desk=None)
            with closed:
                self.refused(self.patch(self.pay, desk_name="Elm"), desk_name=1)
            self.assertEqual(self.patch(self.pay, desk_name="Elm").status_code, 200)
        self.assertEqual(sorted(RuleDesk.objects.values_list("name", "limit")),
                         [("Cedar", 90090090), ("Elm", 0), ("hidden", 90090090)])

        RulePay.objects.filter(pk=self.pay.pk).update(desk=self.desk)
        with mock.patch.object(RulePay, "api_serializers", {"default": Through}):
            self.assertEqual(self.patch(self.pay, desk_name="Fir").status_code, 500)
        self.desk.refresh_from_db()
        self.assertEqual(self.desk.name, "Cedar")

    # -- 2.160 ---------------------------------------------------------
    def test_2_160_a_field_two_records_away(self):
        """
        Scenario 2.160: a serializer that reads and writes a field of the next record but one.
        Given: three notes in a row, which the person reads and changes, but for the `limit` of each
        When: they read and change the last one's name and limit; then the middle one is hidden
        Then: the last note's rule decides; past a note they may not read nothing is shown or changed
        """
        class Far(serializers.ModelSerializer):
            far_name = serializers.CharField(source="next.next.name", required=False)
            far_limit = serializers.IntegerField(source="next.next.limit", required=False)

            class Meta:
                fields = ["id", "name", "far_name", "far_limit"]

            def update(self, instance, validated_data):
                RuleNote.objects.filter(pk=instance.next.next_id).update(**validated_data["next"]["next"])
                return instance

        last = RuleNote.objects.create(name="last", limit=70707070)
        middle = RuleNote.objects.create(name="middle", next=last)
        first = RuleNote.objects.create(name="first", next=middle)

        def row():
            return self.client.get(self.url_detail("rulenote", first.pk)).json()

        with mock.patch.object(RuleNote, "api_serializers", {"default": Far}, create=True):
            self.assertEqual((row()["far_name"], "far_limit" in row()), ("last", False))
            self.assertEqual(self.patch(first, far_name="end").status_code, 200)
            self.refused(self.patch(first, far_limit=1), far_limit=1)
            RuleNote.objects.filter(pk=middle.pk).update(name="hidden, middle")
            self.assertNotIn("far_name", row())
            self.refused(self.patch(first, far_name="other"), far_name=1)
        last.refresh_from_db()
        self.assertEqual((last.name, last.limit), ("end", 70707070))

    # -- 2.161 ---------------------------------------------------------
    def test_2_161_a_related_record_of_a_parent_model(self):
        """
        Scenario 2.161: a value of a related record that an inheriting model keeps a rule for.
        Given: visits to two assets that are vans, one of which the person may not read as a van
        When: they read the visits with the asset's title
        Then: only the readable van's title is there
        """
        class Titled(serializers.ModelSerializer):
            asset_title = serializers.CharField(source="asset.title", read_only=True)

            class Meta:
                fields = ["id", "asset_title"]

        for title in ("hidden van", "open van"):
            RuleVisit.objects.create(asset=RuleVan.objects.create(title=title))
        with mock.patch.object(RuleVisit, "api_serializers", {"default": Titled}, create=True):
            rows = self.extract_results(self.client.get(self.url_list("rulevisit")).data)
        self.assertEqual([row.get("asset_title") for row in rows], [None, "open van"])
