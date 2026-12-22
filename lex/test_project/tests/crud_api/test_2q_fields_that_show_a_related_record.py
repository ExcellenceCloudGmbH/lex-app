"""Serializer fields that show a related record, and serializers of every ordinary shape.

Intent: a related record's own rule holds for its text, its values and the record itself, however the serializer asks
for them; a form that sends back what it got is saved; and a serializer that can't be built without a request takes
nothing away from the audit log.
Cluster 2q -- scenarios 2.162-2.170, 2.177-2.181. Type: E.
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


HIDDEN = ["Part of this field isn't shown to you, so it can't be saved here."]


def in_pieces(rows) -> dict:
    """Nested ``desks`` as a form sends them."""
    return {f"desks[{place}]{name}": value for place, row in enumerate(rows) for name, value in row.items()}


def nested_writers(names, row=None) -> list:
    """Serializers of a link that write its desks, in the ways people write `update()`."""
    class Row(serializers.ModelSerializer):
        class Meta:
            model = RuleDesk
            fields = names

    class Keyed(row or Row):
        id = serializers.IntegerField(required=False)

    class Recreates(serializers.ModelSerializer):
        desks = (row or Row)(many=True, required=False)

        class Meta:
            fields = ["id", "desks"]

        def update(self, instance, validated_data):
            rows = validated_data.pop("desks", [])
            instance.desks.all().delete()
            instance.desks.set([RuleDesk.objects.create(**one) for one in rows])
            return instance

    class Asks(Recreates):
        def update(self, instance, validated_data):
            return super().update(instance, {"desks": validated_data.pop("desks")})

    class Syncs(Recreates):
        desks = Keyed(many=True, required=False)

        def update(self, instance, validated_data):
            rows = validated_data.pop("desks", [])
            instance.desks.exclude(pk__in=[one["id"] for one in rows if "id" in one]).delete()
            for one in rows:
                desk, _new = RuleDesk.objects.update_or_create(pk=one.pop("id", None), defaults=one)
                instance.desks.add(desk)
            return instance

    return [Recreates, Asks, Syncs]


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
        everything, none = PermissionResult.allow_all("2q"), PermissionResult.deny("2q")
        shows = mock.patch.object(  # all of a desk, as what isn't shown can't be saved (2.177)
            RuleDesk, "permission_read", lambda desk, uc: none if desk.name == "hidden" else everything)
        shows.start()
        self.addCleanup(shows.stop)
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
    def test_2_177_nested_rows_of_which_something_is_hidden(self):
        """
        Scenario 2.177: rows that the project's own `update()` writes, and a person who isn't shown all of them.
        Given: a desk whose limit is hidden, and beside it one the person may not read; `update()` in the ways people
               write it, which take a missing list for an empty one
        When: the record is read, and sent back as it is, with PATCH and PUT, as JSON and as a form, also with the
              switch for edits off, and in a list of records; then with PUT without the desks
        Then: it is shown like a list that only reads; what is sent is refused at that field, and all desks stay
        """
        link = RuleLink.objects.create()
        for desks, seen in (([self.desk], 1), ([self.desk, self.hidden], 1), ([self.hidden], 0)):
            link.desks.set(desks)
            before = self._desks()
            for serializer in nested_writers(["id", "name", "limit"]):
                with shown_as(RuleLink, serializer):
                    shown = self._row(link)["desks"]
                    self.assertEqual(shown, [{"id": self.desk.pk, "name": "Alder"}][:seen])
                    several = self.client.patch(f"{self.url_many('rulelink')}?ids={link.pk}",
                                                [{"id": link.pk, "desks": shown}], format="json")
                    self.assertEqual((several.status_code, several.json()), (400, {"desks": HIDDEN}))
                    for env in ({}, {"LEX_SEC_EDIT": "false"}):
                        for method, form, sent in (
                                ("patch", "json", {"desks": shown}), ("put", "json", {"desks": shown}),
                                ("put", "json", {}), ("put", "multipart", {"id": link.pk}),
                                ("patch", "multipart", in_pieces(shown)), ("patch", "json", {"desks": []})):
                            if not sent and method == "patch":
                                continue  # a form can't say that a list is empty
                            with self.subTest(update=serializer.__name__, seen=seen, method=method, sent=sent, env=env), \
                                    mock.patch.dict(os.environ, env):
                                self.assertEqual(self._send(link, sent, method, form), (400, {"desks": HIDDEN}))
                                self.assertEqual((self._desks(), link.desks.count()), (before, len(desks)))
        with mock.patch.dict(os.environ, {"LEX_SEC_NOT_FOUND": "false"}):  # all of it is shown
            for serializer in nested_writers(["id", "name", "limit"]):
                with shown_as(RuleLink, serializer):
                    row = self.extract_results(self.client.get(self.url_list("rulelink")).data)[0]
                    self.assertEqual([one["limit"] for one in row["desks"]], [90090090])

    # -- 2.178 ---------------------------------------------------------
    def test_2_178_what_counts_as_hidden(self):
        """
        Scenario 2.178: hidden fields that the nested serializer doesn't write, or that lie deeper.
        Given: a hidden limit that it doesn't name, only shows, or only takes; and one of a record two steps away
        When: what was read is sent back
        Then: the first three are saved, as nothing is lost; the last is refused. So is a list that `validate()` writes;
              where no `update()` gets it, PUT without the list is saved and changes nothing
        """
        class Shows(serializers.ModelSerializer):
            limit = serializers.IntegerField(read_only=True)

            class Meta:
                model = RuleDesk
                fields = ["id", "name", "limit"]

        class Takes(Shows):
            limit = serializers.IntegerField(write_only=True, required=False)

        class Note(serializers.ModelSerializer):
            class Meta:
                model = RuleNote
                fields = ["name", "limit"]

        class Middle(serializers.ModelSerializer):
            next = Note(required=False)

            class Meta:
                model = RuleNote
                fields = ["name", "next"]

        class Outer(serializers.ModelSerializer):
            next = Middle(required=False)

            class Meta:
                fields = ["id", "next"]

            def update(self, instance, validated_data):
                raise AssertionError("not to be reached")

        link = RuleLink.objects.create()
        for row in (None, Shows, Takes):
            for serializer in nested_writers(["id", "name"], row)[:2]:
                link.desks.set([RuleDesk.objects.create(name="Oak")])
                with self.subTest(update=serializer.__name__, row=row), shown_as(RuleLink, serializer):
                    status, _answer = self._send(link, {"desks": self._row(link)["desks"]}, "put")
                    self.assertEqual((status, list(link.desks.values_list("name", flat=True))), (200, ["Oak"]))
        class Row(serializers.ModelSerializer):
            class Meta:
                model = RuleDesk
                fields = ["id", "name", "limit"]

        class Validates(serializers.ModelSerializer):
            desks = Row(many=True, required=False)

            class Meta:
                fields = ["id", "desks"]

            def validate(self, attrs):
                if "desks" in attrs:
                    raise AssertionError("not to be reached")
                return attrs

        link.desks.set([self.desk, self.hidden])
        with shown_as(RuleLink, Validates):
            shown = self._row(link)["desks"]
            self.assertEqual(shown, [{"id": self.desk.pk, "name": "Alder"}])
            self.assertEqual(self._send(link, {"desks": shown}), (400, {"desks": HIDDEN}))
            self.assertEqual((self._send(link, {"id": link.pk}, "put")[0], link.desks.count()), (200, 2))
        middle = RuleNote.objects.create(name="middle", next=RuleNote.objects.create(name="last", limit=7))
        first = RuleNote.objects.create(name="first", next=middle)
        with shown_as(RuleNote, Outer):
            shown = self._row(first)["next"]
            self.assertEqual(shown, {"name": "middle", "next": {"name": "last"}})
            self.assertEqual(self._send(first, {"next": shown}), (400, {"next": HIDDEN}))

    # -- 2.179 ---------------------------------------------------------
    def test_2_179_values_of_related_records(self):
        """
        Scenario 2.179: a link and a list by a value (`SlugRelatedField`), and a desk the person may not read.
        Given: fields that Django REST framework writes, one of them with a default; and the same with an `update()` of
               the project's own
        When: what was read is sent back with PUT, as JSON and as a form; then without fields that were shown
        Then: the first keep the links, as they are missing in the answer; the second are shown without that desk, and
              refused; a field that was shown is asked for, or gets its default. A foreign key that the record itself
              hides may be missing
        """
        class Linked(serializers.ModelSerializer):
            place = serializers.SlugRelatedField(
                source="desk", slug_field="name", queryset=RuleDesk.objects.all(), allow_null=True, default=None)
            names = serializers.SlugRelatedField(
                source="desks", slug_field="name", many=True, queryset=RuleDesk.objects.all())

            class Meta:
                fields = ["id", "place", "names"]

        class Own(Linked):
            def update(self, instance, validated_data):
                raise AssertionError("not to be reached")

        link = RuleLink.objects.create(desk=self.hidden)
        link.desks.set([self.desk, self.hidden])

        def links():
            link.refresh_from_db()
            return link.desk_id, link.desks.count()

        with shown_as(RuleLink, Linked):
            for form in ("json", "multipart"):
                self.assertEqual({"place", "names"} & set(self._row(link)), set())
                self.assertEqual(self._send(link, {"id": link.pk}, "put", form)[0], 200)
                self.assertEqual(links(), (self.hidden.pk, 2))
        with shown_as(RuleLink, Own):
            shown = {name: value for name, value in self._row(link).items() if name in ("place", "names")}
            self.assertEqual(shown, {"place": None, "names": ["Alder"]})
            for method, sent in (("put", {}), ("put", shown), ("patch", shown)):
                self.assertEqual(self._send(link, sent, method), (400, {"place": HIDDEN, "names": HIDDEN}))
            self.assertEqual(links(), (self.hidden.pk, 2))
        class Keys(serializers.ModelSerializer):
            class Meta:
                fields = ["id", "desk"]

            def update(self, instance, validated_data):
                assert "desk" not in validated_data
                return instance

        no_desk = PermissionResult.allow_all_except({"desk"}, "2q")
        with shown_as(RuleLink, Keys), mock.patch.object(RuleLink, "permission_read", lambda link, uc: no_desk):
            self.assertNotIn("desk", self._row(link))
            self.assertEqual((self._send(link, {"id": link.pk}, "put")[0], links()), (200, (self.hidden.pk, 2)))
        with shown_as(RuleLink, Linked):
            link.desks.set([self.desk])
            self.assertEqual(self._send(link, {}, "put"), (400, {"names": ["This field is required."]}))
            RuleLink.objects.filter(pk=link.pk).update(desk=self.desk)
            self.assertEqual(self._send(link, {"names": ["Alder"]}, "put")[0], 200)
            self.assertEqual(links(), (None, 1))

    def _closed(self, *names):
        """Everybody sees all of a desk, and nobody may change those with ``names``."""
        everything, no = PermissionResult.allow_all("2q"), PermissionResult.deny("2q")
        for hook, rule in (("permission_read", lambda desk, uc: everything),
                           ("permission_edit", lambda desk, uc: no if desk.name in names else everything)):
            patched = mock.patch.object(RuleDesk, hook, rule)
            patched.start()
            self.addCleanup(patched.stop)

    # -- 2.180 ---------------------------------------------------------
    def test_2_180_a_nested_record_that_may_not_be_changed(self):
        """
        Scenario 2.180: one nested desk whose `permission_edit` refuses every change, and of which all is shown.
        Given: a serializer whose own `update()` writes it
        When: the record is sent back with a new name and its desk as shown, as JSON and as a form; then the desk with
              another value, with a value missing, and as another desk
        Then: the first are saved, and the desk keeps its values; the others are refused
        """
        class Desk(serializers.ModelSerializer):
            id = serializers.IntegerField(required=False)

            class Meta:
                model = RuleDesk
                fields = ["id", "name", "limit"]
                extra_kwargs = {"name": {"required": False}}

        class Pay(serializers.ModelSerializer):
            desk = Desk(required=False)

            class Meta:
                fields = ["id", "name", "desk"]

            def update(self, instance, validated_data):
                desk = validated_data.pop("desk")
                RuleDesk.objects.filter(pk=instance.desk_id).update(**desk)
                return super().update(instance, validated_data)

        self._closed("Alder", "hidden")
        before = self._desks()
        with shown_as(RulePay, Pay):
            shown = self._row(self.pay)["desk"]
            self.assertEqual(shown, {"id": self.desk.pk, "name": "Alder", "limit": 90090090})
            pieces = {f"desk.{name}": value for name, value in shown.items()}
            for name, sent, form in (("Lee", {"desk": shown}, "json"), ("Max", pieces, "multipart")):
                self.assertEqual(self._send(self.pay, {"name": name, **sent}, form=form)[0], 200)
                self.pay.refresh_from_db()
                self.assertEqual((self.pay.name, self._desks()), (name, before))
            for other in ({**shown, "name": "alder"}, {**shown, "limit": 1}, {"id": self.desk.pk, "name": "Alder"}, {},
                          {"id": self.hidden.pk, "name": "hidden", "limit": 90090090}):
                with self.subTest(sent=other):
                    self.refused(self.patch(self.pay, desk=other), desk=1)
            self.refused(self.client.patch(self.url_detail("rulepay", self.pay.pk, "run-1"),
                                           {**pieces, "desk.limit": 1}, format="multipart"), desk=1)
        self.assertEqual(self._desks(), before)

    # -- 2.181 ---------------------------------------------------------
    def test_2_181_nested_rows_that_may_not_be_changed(self):
        """
        Scenario 2.181: a list of desks, two of which may not be changed, and of which all is shown.
        Given: `update()` that deletes the desks and writes them anew, one that asks for the list, and one that goes by
               the keys it gets
        When: the rows are sent back as shown, in another order, with the open one changed and with a new one beside
              them; then with a closed one changed, incomplete or twice; then without a closed one
        Then: the first are saved, and the closed ones keep their values; the next are refused. A closed one that is
              missing is refused where all rows are written anew, and is the project's matter where it gets keys. A record
              further down counts like the row it is in
        """
        self._closed("Alder", "Birch")
        link = RuleLink.objects.create()
        for serializer in nested_writers(["id", "name", "limit"]):
            keyed = serializer.__name__ == "Syncs"

            def start():
                link.desks.all().delete()
                link.desks.set([RuleDesk.objects.create(name=name, limit=limit)
                                for name, limit in (("Alder", 1), ("Birch", 2), ("open", 3))])
                return sorted(self._row(link)["desks"], key=lambda one: one["limit"])

            def stored():
                return sorted(link.desks.values_list("name", "limit"))

            closed = [("Alder", 1), ("Birch", 2)]
            with shown_as(RuleLink, serializer):
                for change, wanted in (
                        (lambda rows: rows, [*closed, ("open", 3)]),
                        (lambda rows: rows[::-1], [*closed, ("open", 3)]),
                        (lambda rows: [*rows[:2], {**rows[2], "limit": 4}], [*closed, ("open", 4)]),
                        (lambda rows: rows[:2], closed),
                        (lambda rows: [*rows, {"name": "new", "limit": 5}], [*closed, ("new", 5), ("open", 3)])):
                    for method, form in (("patch", "json"), ("put", "json"), ("patch", "multipart")):
                        rows = change(start())
                        with self.subTest(update=serializer.__name__, rows=rows, method=method, form=form):
                            sent = {"desks": rows} if form == "json" else in_pieces(rows)
                            status, answer = self._send(link, sent, method, form)
                            self.assertEqual((status, stored()), (200, sorted(wanted)), answer)
                for change in (lambda rows: [{**rows[0], "limit": 9}, *rows[1:]],
                               lambda rows: [{"id": rows[0]["id"], "name": "Alder"}, *rows[1:]],
                               lambda rows: [rows[0], *rows]):
                    rows = change(start())
                    with self.subTest(update=serializer.__name__, refused=rows):
                        status, answer = self._send(link, {"desks": rows})
                        self.assertEqual((status, stored()), (400, [*closed, ("open", 3)]), answer)
                        self.assertEqual(self._send(link, in_pieces(rows), form="multipart")[0], 400)
                rows = start()[1:]
                self.assertEqual(self._send(link, {"desks": rows})[0], 200 if keyed else 400)

        class Tag(serializers.ModelSerializer):
            class Meta:
                model = WriteTag
                fields = ["label"]

        class Desk(serializers.ModelSerializer):
            tags = Tag(many=True, required=False)

            class Meta:
                model = RuleDesk
                fields = ["name", "tags"]

        no = PermissionResult.deny("2q")
        link.desks.set([RuleDesk.objects.create(name="open")])
        link.desks.get().tags.add(WriteTag.objects.create(label="closed"))
        with shown_as(RuleLink, nested_writers([], Desk)[0]), mock.patch.object(
                WriteTag, "permission_edit", lambda tag, uc: no, create=True):
            shown = self._row(link)["desks"]
            self.assertEqual(shown, [{"name": "open", "tags": [{"label": "closed"}]}])
            self.assertEqual(self._send(link, {"desks": [{"name": "open", "tags": [{"label": "new"}]}]})[0], 400)
            self.assertEqual(self._send(link, {"desks": [{"name": "open"}]})[0], 400)

    def _desks(self):
        return sorted(RuleDesk.objects.values_list("name", "limit"))

    def _send(self, record, sent, method="patch", form="json"):
        answer = getattr(self.client, method)(
            self.url_detail(record._meta.model_name, record.pk, "run-1"), sent, format=form)
        return answer.status_code, answer.json()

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
