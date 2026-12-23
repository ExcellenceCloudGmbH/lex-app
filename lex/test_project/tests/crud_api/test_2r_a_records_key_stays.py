"""An update never gives a record another primary key.

Intent: a key names a record, so a record stored under another key is a second record, which nobody allowed. The same
key sent back, as a form does, changes nothing.
Cluster 2r -- scenarios 2.171-2.176. Type: E.
Covers: lex/api/security.py (``changed_keys``, ``key_denial``, ``keep_key``), lex/api/views/model_entries/One.py,
lex/api/views/model_entries/Many.py.
Run: python -m lex pytest lex/test_project/tests/crud_api/test_2r_a_records_key_stays.py -v
"""

from __future__ import annotations

import os
import uuid
from unittest import mock

import pytest
from rest_framework import serializers

from lex.api.serializers.base_serializers import model2serializer
from lex.core.models.LexModel import PermissionResult

from .rule_models import RuleAsset, RuleCode, RuleHouse, RuleNumbered, RuleSubCode, RuleTicket
from .test_2o_write_rules import RuleCase

pytestmark = pytest.mark.crud_api

STAYS = ["The key of a record can't be changed."]


class RenamedSerializer(serializers.ModelSerializer):
    number = serializers.IntegerField(source="code", required=False)

    class Meta:
        fields = ["number", "text"]


class TestCluster2r_ARecordsKeyStays(RuleCase):
    def setUp(self):
        super().setUp()
        self.record = RuleCode.objects.create(code=1, text="one")
        self.start_over()

    def put(self, record, **values):
        return self.client.put(self.url_detail(record._meta.model_name, record.pk, "run-1"), values, format="json")

    def told(self, answer, **fields):
        self.assertEqual((answer.status_code, answer.json()), (400, fields))

    def everybody(self):
        """A person, a superuser and an API key, one after the other."""
        for who in ("person", "superuser", "key"):
            if who == "superuser":
                self.as_boss()
            elif who == "key":
                self.authenticate_as_api_key(name="Callback")
            with self.subTest(who=who):
                yield who

    # -- 2.171 ---------------------------------------------------------
    def test_2_171_another_key_is_refused(self):
        """
        Scenario 2.171: a change of a record that names another key.
        Given: a model with a key that people give, whose key may not be edited, then may; with and without the right
               to add records; a person, a superuser and an API key
        When: each sends another key, with PATCH and PUT, as JSON and as a form, also with the switch for edits off
        Then: it is refused at that field, as any field one may not change, or because a key stays; nothing is stored
        """
        every, form = PermissionResult.allow_all("2r"), {"code": "2", "text": "form"}
        for _who in self.everybody():
            for create in (False, True):
                with mock.patch.object(RuleCode, "permission_create", lambda record, uc: create):
                    self.refused(self.patch(self.record, code=2), code=1)
                    self.refused(self.put(self.record, code=2, text="two"), code=1)
                    with mock.patch.object(RuleCode, "permission_edit", lambda record, uc: every):
                        self.told(self.patch(self.record, code=2), code=STAYS)
                        self.told(self.put(self.record, code=2, text="two"), code=STAYS)
                        url = self.url_detail("rulecode", 1, "run-1")
                        self.told(self.client.patch(url, form, format="multipart"), code=STAYS)
                    with mock.patch.dict(os.environ, {"LEX_LEGACY_SECURITY": "true"}):
                        self.told(self.patch(self.record, code=2), code=STAYS)
            self.assertEqual(list(RuleCode.objects.values_list("code", "text")), [(1, "one")])

    # -- 2.172 ---------------------------------------------------------
    def test_2_172_the_same_key_sent_back(self):
        """
        Scenario 2.172: a form that sends the record's key with a change.
        Given: the record of 2.171, whose key may not be edited
        When: each caller sends the key it has, as a number and as a text, with another text
        Then: the text is saved, and there is one record
        """
        for who in self.everybody():
            for key in (1, "1"):
                for send in (self.patch, self.put):
                    answer = send(self.record, code=key, text=f"{who} {key!r}")
                    self.assertEqual(answer.status_code, 200, answer.content)
                    self.assertEqual(list(RuleCode.objects.values_list("code", "text")), [(1, f"{who} {key!r}")])

    # -- 2.173 ---------------------------------------------------------
    def test_2_173_a_key_with_another_name_and_several_records(self):
        """
        Scenario 2.173: a serializer that calls the key `number`, for one record and for several.
        Given: two records, and a serializer that writes a list in its order
        When: another key is sent for one of them, alone and in a list, and then their own keys; and a serializer's
              own `validate` puts another key in; and a serializer is used without the API
        Then: the first are refused at `number`, by the serializer too; the last is saved under the key the record has
        """
        class Swaps(RenamedSerializer):
            def validate(self, attrs):
                return {**attrs, "code": 9}

        RuleCode.objects.create(code=2, text="two")
        every, several = PermissionResult.allow_all("2r"), f"{self.url_many('rulecode')}?ids=1&ids=2"
        with mock.patch.object(RuleCode, "api_serializers", {"default": RenamedSerializer}, create=True):
            other = [{"number": 1, "text": "a"}, {"number": 9, "text": "b"}]
            self.refused(self.patch(self.record, number=9), number=1)
            self.refused(self.client.patch(several, other, format="json"), number=1)
            with mock.patch.object(RuleCode, "permission_edit", lambda record, uc: every):
                self.told(self.patch(self.record, number=9), number=STAYS)
                self.told(self.client.patch(several, other, format="json"), number=STAYS)
            self.assertEqual(self.patch(self.record, number=1, text="same").status_code, 200)
        alone = model2serializer(RuleCode)(self.record, data={"code": 9}, partial=True)
        self.assertEqual((alone.is_valid(), alone.errors), (False, {"code": STAYS}))
        with mock.patch.object(RuleCode, "api_serializers", {"default": Swaps}, create=True):
            self.assertEqual(self.patch(self.record, text="own").status_code, 200)
        self.assertEqual(sorted(RuleCode.objects.values_list("code", "text")), [(1, "own"), (2, "two")])

    # -- 2.174 ---------------------------------------------------------
    def test_2_174_the_key_of_the_parent_model(self):
        """
        Scenario 2.174: a model that inherits from another one, whose key it shares.
        Given: a record of each of two such models, and a second asset
        When: they are changed with another key of the parent model, or with a link to another parent record
        Then: that is refused, and every record is as before
        """
        class Linked(serializers.ModelSerializer):
            ruleasset_ptr = serializers.PrimaryKeyRelatedField(queryset=RuleAsset.objects.all())

            class Meta:
                fields = ["ruleasset_ptr", "title"]

        sub, house = RuleSubCode.objects.create(code=5, text="sub"), RuleHouse.objects.create(title="Mill")
        other = RuleAsset.objects.create(title="Van")
        everything = PermissionResult.allow_all("2r")
        with mock.patch.object(RuleHouse, "permission_edit", lambda record, uc: everything), mock.patch.object(
                RuleCode, "permission_edit", lambda record, uc: everything):
            self.told(self.patch(sub, code=6), code=STAYS)
            with mock.patch.object(RuleHouse, "api_serializers", {"default": Linked}, create=True):
                self.told(self.patch(house, ruleasset_ptr=other.pk), ruleasset_ptr=STAYS)
                self.assertEqual(self.patch(house, ruleasset_ptr=house.pk, title="Barn").status_code, 200)
            self.assertEqual(self.patch(house, ruleasset_ptr=other.pk).status_code, 200)  # not written
            self.told(self.patch(RuleCode.objects.get(pk=5), code=6), code=STAYS)
        self.assertEqual((RuleCode.objects.count(), RuleSubCode.objects.count()), (2, 1))
        self.assertEqual((RuleAsset.objects.count(), RuleHouse.objects.get().pk), (2, house.pk))

    # -- 2.175 ---------------------------------------------------------
    def test_2_175_a_uuid(self):
        """
        Scenario 2.175: a model whose key is a uuid. The address of one record takes numbers only.
        Given: a record that everybody may change
        When: another uuid is sent, and something that is none, in a list of records and to the model's serializer;
              then its own to the serializer, in both ways to write it
        Then: the first are refused; the last two are saved
        """
        ticket = RuleTicket.objects.create(text="one")
        url = f"{self.url_many('ruleticket')}?ids={ticket.pk}"

        def written(sent):
            return model2serializer(RuleTicket)(ticket, data={"number": sent, "text": sent[:20]}, partial=True)

        for sent in (str(uuid.uuid4()), "none"):
            self.told(self.client.patch(url, [{"number": sent, "text": "two"}], format="json"), number=STAYS)
            serializer = written(sent)
            self.assertEqual((serializer.is_valid(), serializer.errors), (False, {"number": STAYS}))
        for sent in (str(ticket.pk), ticket.pk.hex):
            serializer = written(sent)
            self.assertTrue(serializer.is_valid(), serializer.errors)
            serializer.save()
            self.assertEqual(list(RuleTicket.objects.values_list("number", "text")), [(ticket.pk, sent[:20])])

    # -- 2.176 ---------------------------------------------------------
    def test_2_176_a_key_of_ones_own_called_id(self):
        """
        Scenario 2.176: a model whose key is called `id` and is given by people.
        Given: a record that everybody may change
        When: each caller sends another `id`, and then its own with another text
        Then: the first is refused and stores nothing; the second is saved
        """
        record = RuleNumbered.objects.create(id=1, text="one")
        for who in self.everybody():
            self.told(self.patch(record, id=2, text="two"), id=STAYS)
            self.assertEqual(self.patch(record, id="1", text=who).status_code, 200)
            self.assertEqual(list(RuleNumbered.objects.values_list("id", "text")), [(1, who)])
