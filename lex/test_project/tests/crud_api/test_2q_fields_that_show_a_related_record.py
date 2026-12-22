"""Serializer fields that show a related record, and serializers of every ordinary shape.

Intent: a related record's own rule holds for its text, its values and the record itself, however the serializer asks
for them; a form that sends back what it got is saved; and a serializer that can't be built without a request takes
nothing away from the audit log.
Cluster 2q -- scenarios 2.162-2.170, 2.177-2.180. Type: E.
Covers: lex/api/serializers/related_fields.py, lex/api/serializers/base_serializers.py, lex/api/security.py,
lex/api/utils/field_sources.py, lex/api/views/model_entries/mixins/PermissionAwareSerializerMixin.py.
Run: python -m lex pytest lex/test_project/tests/crud_api/test_2q_fields_that_show_a_related_record.py -v
"""

from __future__ import annotations

import os
from unittest import mock

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework import serializers

from lex.api.views.model_entries.mixins.PermissionAwareSerializerMixin import add_permission_checks
from lex.audit_logging.models.AuditLog import AuditLog
from lex.core.models.LexModel import PermissionResult

from .rule_models import RuleAsset, RuleDesk, RuleHouse, RuleLink, RuleNote, RulePay, RulePlace, RuleVisit
from .test_2o_write_rules import RuleCase
from .write_models import WriteTag

pytestmark = pytest.mark.crud_api


def shown_as(model, serializer, **more):
    """``model`` answered with ``serializer``."""
    return mock.patch.object(model, "api_serializers", {"default": serializer, **more}, create=True)


class DeskSerializer(serializers.ModelSerializer):
    ceiling = serializers.IntegerField(source="limit", required=False)

    class Meta:
        model = RuleDesk
        fields = ["id", "name", "limit", "ceiling"]


class TestCluster2q_RelatedRecords(RuleCase):
    def setUp(self):
        super().setUp()
        self.desk = RuleDesk.objects.create(name="Alder", limit=90090090)
        self.hidden = RuleDesk.objects.create(name="hidden", limit=90090090)
        self.pay = RulePay.objects.create(name="Kim", salary=51235123, desk=self.desk)
        self.start_over()

    def _row(self, record):
        """``record`` as the list gives it, which is what its page gives."""
        name = record._meta.model_name
        row = next(one for one in self.extract_results(self.client.get(self.url_list(name)).data) if one["id"] == record.pk)
        alone = self.client.get(self.url_detail(name, record.pk)).json()
        self.assertEqual({key: row.get(key) for key in alone if "__short" not in key},
                         {key: value for key, value in alone.items() if "__short" not in key})
        return alone

    # -- 2.162 ---------------------------------------------------------
    def test_2_162_a_form_sent_back_is_saved(self):
        """
        Scenario 2.162: `@add_permission_checks` on the documented serializer, with fields of every kind beside it.
        Given: a record whose desk may not be changed; a person, a superuser and an API key
        When: each reads the record and sends all of it back, as it is and with a new name
        Then: both are accepted, and the new name is saved
        """
        @add_permission_checks
        class Basic(serializers.ModelSerializer):
            class Meta:
                model = RulePay
                fields = "__all__"

        @add_permission_checks
        class Full(serializers.ModelSerializer):
            title = serializers.CharField(source="name", required=False)
            desk_text = serializers.StringRelatedField(source="desk")
            desk_name = serializers.CharField(source="desk.name", read_only=True)
            desk_slug = serializers.SlugRelatedField(source="desk", slug_field="name", read_only=True)
            desk_there = DeskSerializer(source="desk", read_only=True)
            labels = serializers.SlugRelatedField(
                source="tags", slug_field="label", many=True, queryset=WriteTag.objects.all(), required=False)

            class Meta:
                model = RulePay
                fields = ["id", "title", "desk_text", "desk_name", "desk_slug", "desk_there", "labels"]

        @add_permission_checks
        class Deep(serializers.ModelSerializer):
            class Meta:
                model = RulePay
                fields = ["id", "name", "desk"]
                depth = 1

        self.pay.tags.add(WriteTag.objects.create(label="one"))
        rule = PermissionResult.allow_fields({"name"}, "2q")

        def key():
            self.authenticate_as_api_key(name="Callback")

        with mock.patch.object(RulePay, "permission_edit", lambda pay, uc: rule):
            for who, sign_in in (("person", lambda: None), ("superuser", self.as_boss), ("key", key)):
                sign_in()
                for serializer, name in ((Basic, "name"), (Full, "title"), (Deep, "name")):
                    with self.subTest(who=who, serializer=serializer.__name__), shown_as(RulePay, serializer):
                        got = self._row(self.pay)
                        got = {field: value for field, value in got.items() if field in serializer().fields}
                        for text in (got[name], f"{who} {name}"):
                            answer = self.patch(self.pay, **{**got, name: text})
                            self.assertEqual(answer.status_code, 200, answer.content)
                        self.pay.refresh_from_db()
                        self.assertEqual(self.pay.name, f"{who} {name}")

    # -- 2.163 ---------------------------------------------------------
    def test_2_163_a_serializer_that_needs_a_request(self):
        """
        Scenario 2.163: serializers that can't be built on their own.
        Given: one that reads the request for its fields, and one that names a field the model doesn't have
        When: the audit entries of the record are read, and the record itself
        Then: an entry keeps what the person may read, and has nothing of what they may not, under any name
        """
        class Asks(serializers.ModelSerializer):
            wage = serializers.IntegerField(source="salary", required=False)

            class Meta:
                fields = ["id", "name", "wage"]

            def get_fields(self):
                assert self.context["request"].user
                return super().get_fields()

        class Misses(serializers.ModelSerializer):
            name = serializers.IntegerField(source="salary")

            class Meta:
                fields = ["id", "name", "no_such_field"]

        def entry():
            payload = {"id": self.pay.pk, "id_field": "id", "name": "Kim", "wage": 51235123}
            one = AuditLog.objects.create(author="x", resource="rulepay", action="create", payload=payload)
            return self.client.get(self.url_detail("auditlog", one.pk)).json()["payload"]

        with shown_as(RulePay, Asks):
            self.assertEqual(entry(), {"id": self.pay.pk, "id_field": "id", "name": "Kim"})
            self.assertEqual(self._row(self.pay)["name"], "Kim")
        with shown_as(RulePay, Asks, other=Misses):
            self.assertEqual(entry(), {"id": self.pay.pk, "id_field": "id"})

    # -- 2.170 ---------------------------------------------------------
    def test_2_170_other_names_in_an_audit_entry(self):
        """
        Scenario 2.170: an entry with names of a serializer's own, also among its `updates`.
        Given: names for the hidden salary, for the record's name, and for the name of its desk; a person and
               somebody who sees everything
        When: they read the entry
        Then: the person gets the record's own fields under their own names, and nothing under the names of the hidden
              one or of the desk, which hides something from them
        """
        class Shows(serializers.ModelSerializer):
            wage = serializers.IntegerField(source="salary")
            desk_name = serializers.CharField(source="desk.name")
            desk_there = DeskSerializer(source="desk")

            class Meta:
                fields = ["id", "name", "wage", "desk_name", "desk_there"]

        given = {"name": "Kim", "wage": 51235123, "desk_name": "Alder", "desk_there": {"limit": 90090090}}
        one = AuditLog.objects.create(author="x", resource="rulepay", action="update",
                                      payload={"id": self.pay.pk, **given, "updates": dict(given)})
        with shown_as(RulePay, Shows):
            payload = self.client.get(self.url_detail("auditlog", one.pk)).json()["payload"]
        self.assertEqual(payload, {"id": self.pay.pk, "name": "Kim", "updates": {"name": "Kim"}})

    # -- 2.164 ---------------------------------------------------------
    def test_2_164_one_related_record(self):
        """
        Scenario 2.164: a desk shown by its text, by a value, nested, and by `depth`.
        Given: a record at a desk whose limit is hidden, then at a desk the person may not read
        When: they read the record; also with the switch for related records off, and as a superuser
        Then: of the first they get everything but the limit; of the second its key where its text would be, and
              nothing where a value or the desk would be. A field that takes values is left out then, so that a form
              sent back keeps the link
        """
        class Shows(serializers.ModelSerializer):
            text = serializers.StringRelatedField(source="desk")
            value = serializers.SlugRelatedField(source="desk", slug_field="name", read_only=True)
            ceiling = serializers.SlugRelatedField(source="desk", slug_field="limit", read_only=True)
            taken = serializers.SlugRelatedField(
                source="desk", slug_field="name", queryset=RuleDesk.objects.all(), required=False, allow_null=True)
            nested = DeskSerializer(source="desk", read_only=True)

            class Meta:
                fields = ["id", "name", "text", "value", "ceiling", "taken", "nested"]

        class Deep(serializers.ModelSerializer):
            class Meta:
                fields = ["id", "name", "desk"]
                depth = 1

        class Boss(serializers.ModelSerializer):
            class Meta:
                fields = ["id", "name"]

            def get_fields(self):
                return {**super().get_fields(), "next": Again(read_only=True)}

        class Again(Boss):
            class Meta:
                model = RuleNote
                fields = ["id", "name"]

        def got(names=("text", "value", "ceiling", "taken", "nested")):
            row = self._row(self.pay)
            return {name: row[name] for name in names if name in row}

        nested = {"id": self.desk.pk, "name": "Alder"}
        text = str(self.desk)
        with shown_as(RulePay, Shows):
            self.assertEqual(got(), {"text": text, "value": "Alder", "ceiling": None, "taken": "Alder", "nested": nested})
        with shown_as(RulePay, Deep):
            desk = got(("desk",))["desk"]
            self.assertEqual((desk["name"], "limit" in desk), ("Alder", False))

        RulePay.objects.filter(pk=self.pay.pk).update(desk=self.hidden)
        with shown_as(RulePay, Shows):
            seen = {"text": self.hidden.pk, "value": None, "ceiling": None, "nested": None}
            self.assertEqual(got(), seen)
            self.assertEqual(self.patch(self.pay, name="Lee", **seen).status_code, 200)
            self.pay.refresh_from_db()
            self.assertEqual((self.pay.name, self.pay.desk_id), ("Lee", self.hidden.pk))
            with mock.patch.dict(os.environ, {"LEX_SEC_NOT_FOUND": "false"}):
                self.assertEqual(got(("value", "taken")), {"value": "hidden", "taken": "hidden"})
        with shown_as(RulePay, Deep):
            self.assertIsNone(got(("desk",))["desk"])
        first = RuleNote.objects.create(name="first", next=RuleNote.objects.create(name="last"))
        with shown_as(RuleNote, Boss):  # a serializer nested in itself
            last = {"id": first.next_id, "name": "last", "next": None}
            self.assertEqual(self._row(first)["next"], last)
        self.as_boss()
        with shown_as(RulePay, Shows):
            self.assertEqual((got()["value"], got()["nested"]["name"]), ("hidden", "hidden"))

    # -- 2.165 ---------------------------------------------------------
    def test_2_165_several_related_records(self):
        """
        Scenario 2.165: a list of desks, by text, by value and nested.
        Given: a record with a desk the person may read and one they may not
        When: they read it
        Then: the second desk is its key among the texts, and is missing from the values and the nested desks; a list
              that takes values is left out whole, because sending it back would take the second desk away
        """
        class Lists(serializers.ModelSerializer):
            texts = serializers.StringRelatedField(source="desks", many=True)
            values = serializers.SlugRelatedField(source="desks", slug_field="name", many=True, read_only=True)
            taken = serializers.SlugRelatedField(
                source="desks", slug_field="name", many=True, queryset=RuleDesk.objects.all(), required=False)
            nested = DeskSerializer(source="desks", many=True, read_only=True)

            class Meta:
                fields = ["id", "texts", "values", "taken", "nested"]

        link = RuleLink.objects.create()
        link.desks.set([self.desk, self.hidden])
        with shown_as(RuleLink, Lists):
            row = self._row(link)
            self.assertCountEqual(row["texts"], [str(self.desk), self.hidden.pk])
            self.assertEqual((row["values"], row["nested"]), (["Alder"], [{"id": self.desk.pk, "name": "Alder"}]))
            self.assertNotIn("taken", row)
            link.desks.set([self.desk])
            self.assertEqual(self._row(link)["taken"], ["Alder"])

    # -- 2.166 ---------------------------------------------------------
    def test_2_166_a_related_model_left_to_the_grants(self):
        """
        Scenario 2.166: a place whose rights are left to the grants.
        Given: a visit to it; a person without a grant, a superuser without one, and an API key
        When: they read the visit with the place's name, its text and the nested place
        Then: the person gets the key alone; the superuser and the key get what they got before
        """
        class PlaceSerializer(serializers.ModelSerializer):
            class Meta:
                model = RulePlace
                fields = ["id", "name"]

        class Shows(serializers.ModelSerializer):
            place = PlaceSerializer(read_only=True)
            text = serializers.StringRelatedField(source="place")
            place_name = serializers.CharField(source="place.name", read_only=True)

            class Meta:
                fields = ["id", "place", "text", "place_name"]

        place = RulePlace.objects.create(name="Mill")
        visit = RuleVisit.objects.create(place=place)
        with shown_as(RuleVisit, Shows), mock.patch(
                "lex.core.models.LexModel.UserContext._resolve_keycloak_scopes", return_value=set()):
            row = self._row(visit)
            self.assertEqual((row["place"], row["text"], "place_name" in row), (None, place.pk, False))
        with shown_as(RuleVisit, Shows):
            self.as_boss()
            for sign_in in (lambda: None, lambda: self.authenticate_as_api_key(name="Callback")):
                sign_in()
                row = self._row(visit)
                self.assertEqual((row["place"], row["text"], row["place_name"]),
                                 ({"id": place.pk, "name": "Mill"}, str(place), "Mill"))

    # -- 2.167 ---------------------------------------------------------
    def test_2_167_a_nested_serializer_that_writes(self):
        """
        Scenario 2.167: a serializer whose own `update()` writes the nested desk, and the desks of a list.
        Given: a desk whose name may be changed and whose limit may not, and a desk the person may not read
        When: they send the desk with each field; with another desk's key; and a list with both desks
        Then: the desk's own rule decides, under the name of the nested field
        """
        class Desk(serializers.ModelSerializer):
            id = serializers.IntegerField(required=False)

            class Meta:
                model = RuleDesk
                fields = ["id", "name", "limit"]
                extra_kwargs = {"name": {"required": False}}

        def save(sent):
            for one in sent:
                RuleDesk.objects.filter(pk=one.pop("id")).update(**one)

        class Pay(serializers.ModelSerializer):
            desk = Desk(required=False)

            class Meta:
                fields = ["id", "name", "desk"]

            def update(self, instance, validated_data):
                save([{"id": instance.desk_id, **validated_data["desk"]}])
                return instance

        class Link(serializers.ModelSerializer):
            desks = Desk(many=True, required=False)

            class Meta:
                fields = ["id", "desks"]

            def update(self, instance, validated_data):
                save(validated_data["desks"])
                return instance

        only_name = PermissionResult.allow_fields({"name"}, "2q")
        with shown_as(RulePay, Pay):
            with mock.patch.object(RulePay, "permission_edit", lambda pay, uc: only_name):
                self.assertEqual(self.patch(self.pay, desk={"name": "Birch"}).status_code, 200)
                self.refused(self.patch(self.pay, desk={"id": self.hidden.pk, "name": "x"}), desk=1)
            self.refused(self.patch(self.pay, desk={"name": "Birch", "limit": 1}), desk=1)
            RulePay.objects.filter(pk=self.pay.pk).update(desk=self.hidden)
            self.refused(self.patch(self.pay, desk={"name": "x"}), desk=1)

            RulePay.objects.filter(pk=self.pay.pk).update(desk=self.desk)
            self.refused(self.patch(self.pay, desk={"id": self.hidden.pk, "name": "x"}), desk=1)

        link = RuleLink.objects.create()
        link.desks.set([self.desk, self.hidden])
        both = [{"id": self.desk.pk, "name": "Cedar"}, {"id": self.hidden.pk, "name": "x"}]
        with shown_as(RuleLink, Link):
            self.refused(self.patch(link, desks=both), desks=1)
            link.desks.set([self.desk])
            self.refused(self.patch(link, desks=[{"id": self.desk.pk, "limit": 1}]), desks=1)
            self.refused(self.patch(link, desks=both), desks=1)
            others = PermissionResult.allow_all_except({"desks"}, "2q")
            with mock.patch.object(RuleLink, "permission_edit", lambda link, uc: others):
                self.refused(self.patch(link, desks=[]), desks=1)  # which desks are linked would change
                self.refused(self.patch(link, desks=[{"name": "new"}]), desks=1)
            self.assertEqual(self.patch(link, desks=both[:1]).status_code, 200)
        self.assertEqual(sorted(RuleDesk.objects.values_list("name", "limit")),
                         [("Cedar", 90090090), ("hidden", 90090090)])

    # -- 2.177 ---------------------------------------------------------
    def test_2_177_nested_rows_that_hide_a_field(self):
        """
        Scenario 2.177: rows that a serializer's own `update()` deletes and writes anew, and what it got is sent back.
        Given: rows whose limit is hidden, alone or below another nested field; the same without an `update()`, and
               with a serializer that only shows them or doesn't name the limit
        When: they are read; and the whole answer is sent back, with PATCH and PUT
        Then: rows that would lose the limit are left out whole, and keep it; the others are shown without it
        """
        class Row(serializers.ModelSerializer):
            class Meta:
                model = RuleDesk
                fields = ["name", "limit"]

        class Short(Row):
            class Meta(Row.Meta):
                fields = ["name", "team"]

        class Shows(serializers.ModelSerializer):
            desks = Row(many=True, required=False)

            class Meta:
                fields = ["id", "desks"]

        class Writes(Shows):
            def update(self, instance, validated_data):
                if "desks" in validated_data:
                    instance.desks.all().delete()
                    instance.desks.set([RuleDesk.objects.create(**one) for one in validated_data["desks"]])
                return instance

        class Reads(Writes):
            desks = Row(many=True, read_only=True)

        class Brief(Writes):
            desks = Short(many=True, required=False)

        class Note(serializers.ModelSerializer):
            class Meta:
                model = RuleNote
                fields = ["name", "limit"]

        class Middle(Note):
            next = Note(required=False)

            class Meta(Note.Meta):
                fields = ["name", "next"]

        class Outer(serializers.ModelSerializer):
            next = Middle(required=False)

            class Meta:
                fields = ["id", "next"]

            def update(self, instance, validated_data):
                raise AssertionError("nothing of it is sent")

        link = RuleLink.objects.create()
        link.desks.set([self.desk])
        for serializer, seen in ((Shows, {"name": "Alder"}), (Writes, None), (Reads, {"name": "Alder"}),
                                 (Brief, {"name": "Alder", "team": ""})):
            with self.subTest(serializer=serializer.__name__), shown_as(RuleLink, serializer):
                self.assertEqual(self._row(link).get("desks"), seen and [seen])
        with shown_as(RuleLink, Writes):
            for send in (self.client.patch, self.client.put):
                got = {name: value for name, value in self._row(link).items() if name in ("id", "desks")}
                answer = send(self.url_detail("rulelink", link.pk, "run-1"), got, format="json")
                self.assertEqual(answer.status_code, 200, answer.content)
                self.assertEqual(list(link.desks.values_list("name", "limit")), [("Alder", 90090090)])
            with mock.patch.object(RuleDesk, "permission_read", lambda desk, uc: PermissionResult.allow_all("2q")):
                self.assertEqual(self._row(link)["desks"], [{"name": "Alder", "limit": 90090090}])
        middle = RuleNote.objects.create(name="middle", next=RuleNote.objects.create(name="last", limit=7))
        first = RuleNote.objects.create(name="first", next=middle)
        with shown_as(RuleNote, Outer):
            self.assertNotIn("next", self._row(first))
            RuleNote.objects.filter(pk=middle.pk).update(next=None)
            self.assertEqual(self._row(first)["next"], {"name": "middle", "next": None})

    # -- 2.178 ---------------------------------------------------------
    def test_2_178_the_whole_form_with_put(self):
        """
        Scenario 2.178: PUT without a field that the answer left out.
        Given: a desk the person may not read, linked by a field with a default, by one that must be sent, and in a
               list of values
        When: what was read is sent back with PUT, as JSON and as a form; then without fields that were shown
        Then: the links stay as they are; a field that was shown is asked for, or gets its default
        """
        class Linked(serializers.ModelSerializer):
            place = serializers.SlugRelatedField(
                source="desk", slug_field="name", queryset=RuleDesk.objects.all(), allow_null=True, default=None)
            names = serializers.SlugRelatedField(
                source="desks", slug_field="name", many=True, queryset=RuleDesk.objects.all())

            class Meta:
                fields = ["id", "place", "names"]

        link = RuleLink.objects.create(desk=self.hidden)
        link.desks.set([self.desk, self.hidden])
        url = self.url_detail("rulelink", link.pk, "run-1")
        with shown_as(RuleLink, Linked):
            for form in ("json", "multipart"):
                with self.subTest(form=form):
                    self.assertEqual({"place", "names"} & set(self._row(link)), set())
                    answer = self.client.put(url, {"id": link.pk}, format=form)
                    self.assertEqual(answer.status_code, 200, answer.content)
                    link.refresh_from_db()
                    self.assertEqual((link.desk_id, link.desks.count()), (self.hidden.pk, 2))
            link.desks.set([self.desk])
            self.assertEqual(self.client.put(url, {"id": link.pk}, format="json").json(),
                             {"names": ["This field is required."]})
            RuleLink.objects.filter(pk=link.pk).update(desk=self.desk)
            self.assertEqual(self.client.put(url, {"names": ["Alder"]}, format="json").status_code, 200)
            link.refresh_from_db()
            self.assertIsNone(link.desk_id)

    def _closed_desk(self):
        """Nobody may change a desk; it has a badge that no column holds."""
        no = PermissionResult.deny("2q")
        for name, value, more in (("permission_edit", lambda desk, uc: no, {}),
                                  ("badge", property(lambda desk: "B-" + desk.name), {"create": True})):
            patched = mock.patch.object(RuleDesk, name, value, **more)
            patched.start()
            self.addCleanup(patched.stop)

        class Desk(serializers.ModelSerializer):
            id = serializers.IntegerField(required=False)
            title = serializers.CharField(source="name", required=False)
            badge = serializers.CharField(required=False)

            class Meta:
                model = RuleDesk
                fields = ["id", "title", "badge"]

        return Desk

    # -- 2.179 ---------------------------------------------------------
    def test_2_179_a_nested_record_that_may_not_be_changed(self):
        """
        Scenario 2.179: a nested desk whose `permission_edit` refuses every change.
        Given: a serializer that writes it, as Django REST framework's documentation does; also a hidden field that it
               only takes
        When: the desk is sent back as it was shown, whole or in part, with a new name for the record; then with any
              other value, and with one for the hidden limit, the stored one among them; as JSON and as a form
        Then: the first are saved, and the desk is not written: no version, no entry; the others are refused alike
        """
        class Desk(self._closed_desk()):
            limit = serializers.IntegerField(required=False, write_only=True)

            class Meta:
                model = RuleDesk
                fields = ["id", "title", "badge", "limit"]

        class Pay(serializers.ModelSerializer):
            there = Desk(source="desk", required=False)

            class Meta:
                fields = ["id", "name", "there"]

            def update(self, instance, validated_data):
                for name, value in (validated_data.pop("desk", None) or {}).items():
                    setattr(instance.desk, name, value)
                    instance.desk.save()
                return super().update(instance, validated_data)

        class Strict(Pay):
            def update(self, instance, validated_data):
                validated_data.pop("desk")
                raise AssertionError("not to be reached")

        def stored():
            return (RuleDesk.history.count(), AuditLog.objects.filter(resource="ruledesk").count(),
                    list(RuleDesk.objects.order_by("pk").values_list("name", "limit", "edited_at")))

        def as_form(sent):
            return self.client.patch(self.url_detail("rulepay", self.pay.pk, "run-1"),
                                     {f"there.{name}": value for name, value in sent.items()}, format="multipart")

        key, before = self.desk.pk, stored()
        with shown_as(RulePay, Pay):
            whole = self._row(self.pay)["there"]
            self.assertEqual(whole, {"id": key, "title": "Alder", "badge": "B-Alder"})
            for place, same in enumerate((whole, {"title": "Alder"}, {"id": key}, {})):
                self.assertEqual(self.patch(self.pay, name=f"Lee {place}", there=same).status_code, 200, same)
                self.pay.refresh_from_db()
                self.assertEqual(self.pay.name, f"Lee {place}")
            self.assertEqual(as_form(whole).status_code, 200)
            for other in ({"title": "Birch"}, {"badge": "x"}, {"title": "alder"}, {**whole, "limit": 5},
                          {"id": self.hidden.pk, "title": "hidden"}):
                with self.subTest(sent=other):
                    self.refused(self.patch(self.pay, there=other), there=1)
                    self.refused(as_form(other), there=1)
            self.assertEqual(self.patch(self.pay, there={"limit": 90090090}).json(),
                             self.patch(self.pay, there={"limit": 1}).json())
        with shown_as(RulePay, Strict):  # it can't do without the desk
            answer = self.patch(self.pay, name="Max", there=whole)
            self.assertEqual((answer.status_code, answer.json()), (400, {"there": ["Not editable."]}))
        self.assertEqual(stored(), before)

    # -- 2.180 ---------------------------------------------------------
    def test_2_180_nested_rows_that_may_not_be_changed(self):
        """
        Scenario 2.180: a list of desks, one of which may be changed and two not.
        Given: a serializer whose `update()` writes the rows that are sent
        When: the rows are sent back as shown, and in another order; then with a value changed, with a row missing,
              twice the same row, and with a new row
        Then: the first two are accepted and nothing is written; the others are refused, as a desk that may not be
              changed would be written with them
        """
        Desk, written = self._closed_desk(), []

        class Link(serializers.ModelSerializer):
            desks = Desk(many=True, required=False)

            class Meta:
                fields = ["id", "desks"]

            def update(self, instance, validated_data):
                written.extend(validated_data)
                return instance

        everything = PermissionResult.allow_all("2q")
        no = RuleDesk.permission_edit
        link = RuleLink.objects.create()
        link.desks.set([self.desk, RuleDesk.objects.create(name="Birch"), RuleDesk.objects.create(name="open")])
        with shown_as(RuleLink, Link), mock.patch.object(
                RuleDesk, "permission_edit", lambda desk, uc: everything if desk.name == "open" else no(desk, uc)):
            rows = self._row(link)["desks"]
            self.assertEqual(len(rows), 3)
            for same in (rows, rows[::-1]):
                for send in (self.client.patch, self.client.put):
                    answer = send(self.url_detail("rulelink", link.pk, "run-1"), {"desks": same}, format="json")
                    self.assertEqual(answer.status_code, 200, answer.content)
            changed = [{**one, "title": "new"} for one in rows]
            for other in (changed, rows[:2], rows[1:], [*rows, rows[0]], [*rows, {"title": "new"}],
                          [rows[0], rows[0], rows[1]]):
                with self.subTest(sent=other):
                    self.refused(self.patch(link, desks=other), desks=1)
        self.assertEqual((written, link.desks.count()), ([], 3))

    # -- 2.168 ---------------------------------------------------------
    def test_2_168_the_records_on_the_way(self):
        """
        Scenario 2.168: what else a path into a related record asks.
        Given: a hidden foreign key at the start and in the middle of the path, a desk whose tags are hidden, and an
               asset that is a house, whose title may not be changed
        When: the value at the end is read and changed
        Then: it is left out and refused past a hidden foreign key; so are the tags; and so is the title, which the
              asset's own rule would allow
        """
        class Through(serializers.ModelSerializer):
            desk_name = serializers.CharField(source="desk.name", required=False)
            desk_tags = serializers.PrimaryKeyRelatedField(source="desk.tags", many=True, read_only=True)

            class Meta:
                fields = ["id", "desk_name", "desk_tags"]

            def update(self, instance, validated_data):
                RuleDesk.objects.filter(pk=instance.desk_id).update(**validated_data["desk"])
                return instance

        class Far(serializers.ModelSerializer):
            far = serializers.CharField(source="next.next.name", required=False)

            class Meta:
                fields = ["id", "far"]

            def update(self, instance, validated_data):
                raise AssertionError("not to be reached")

        class Titled(serializers.ModelSerializer):
            title = serializers.CharField(source="asset.title", required=False)

            class Meta:
                fields = ["id", "title"]

            def update(self, instance, validated_data):
                RuleAsset.objects.filter(pk=instance.asset_id).update(**validated_data["asset"])
                return instance

        tag = WriteTag.objects.create(label="one")
        self.desk.tags.add(tag)
        with shown_as(RulePay, Through):
            row = self._row(self.pay)
            self.assertEqual((row["desk_name"], row["desk_tags"]), ("Alder", [tag.pk]))
            rule = PermissionResult.allow_all_except({"limit", "tags"}, "2q")
            with mock.patch.object(RuleDesk, "permission_read", lambda desk, uc: rule):
                self.assertNotIn("desk_tags", self._row(self.pay))
            rule_of_pay = PermissionResult.allow_all_except({"desk"}, "2q")
            with mock.patch.object(RulePay, "permission_read", lambda pay, uc: rule_of_pay):
                self.assertNotIn("desk_name", self._row(self.pay))
                self.refused(self.patch(self.pay, desk_name="Birch"), desk_name=1)
        last = RuleNote.objects.create(name="last")
        first = RuleNote.objects.create(name="first", next=RuleNote.objects.create(name="middle", next=last))

        def can_read(note, request):
            return {"id", "name"} if note.name == "middle" else {"id", "name", "next"}

        with shown_as(RuleNote, Far), mock.patch.object(RuleNote, "can_read", can_read):
            self.assertNotIn("far", self._row(first))
            self.refused(self.patch(first, far="x"), far=1)
        visits = [RuleVisit.objects.create(asset=asset) for asset in (
            RuleHouse.objects.create(title="house"), RuleAsset.objects.create(title="plain"))]
        with shown_as(RuleVisit, Titled):
            self.refused(self.patch(visits[0], title="new"), title=1)
            self.assertEqual(self.patch(visits[1], title="new").status_code, 200)
        self.assertEqual(sorted(RuleAsset.objects.values_list("title", flat=True)), ["house", "new"])

    # -- 2.169 ---------------------------------------------------------
    def test_2_169_what_a_longer_list_costs(self):
        """
        Scenario 2.169: a list with a nested desk, and one with several.
        Given: ten records, then forty, each at a desk of its own
        When: the list is read
        Then: a row costs the query that reads its desk, or its desks, as Django REST framework asks it, and no other
        """
        class Shows(serializers.ModelSerializer):
            nested = DeskSerializer(source="desk", read_only=True)
            text = serializers.StringRelatedField(source="desk")

            class Meta:
                fields = ["id", "nested", "text"]

        class Lists(serializers.ModelSerializer):
            nested = DeskSerializer(source="desks", many=True, read_only=True)

            class Meta:
                fields = ["id", "nested"]

        def asked(model):
            with CaptureQueriesContext(connection) as queries:
                answer = self.client.get(self.url_list(model._meta.model_name), {"page": 1, "perPage": 100})
            return len(self.extract_results(answer.data)), len(queries)

        with shown_as(RulePay, Shows), shown_as(RuleLink, Lists):
            counts = []
            for size in (10, 40):
                while RulePay.objects.count() < size:
                    RulePay.objects.create(name="p", desk=RuleDesk.objects.create(name="d"))
                while RuleLink.objects.count() < size:
                    RuleLink.objects.create().desks.set([self.desk, self.hidden])
                counts.append((asked(RulePay), asked(RuleLink)))
        for (few, short), (many, long) in zip(*counts):
            self.assertEqual((few, many), (10, 40))
            self.assertLessEqual(long - short, 30)
