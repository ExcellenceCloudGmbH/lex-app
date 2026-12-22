"""What decides a write to one record: which fields, which records, and what the answer says.

Intent: a rule holds for what is written. A field the person may not change is refused, a list of related
records included, and the answer tells nobody a value or a name they may not read.
Cluster 2o -- scenarios 2.135-2.138 and 2.143-2.149. Type: E.
Covers: lex/api/security.py, lex/api/views/model_entries/One.py, lex/api/views/model_entries/Many.py,
lex/api/views/model_entries/mixins/DestroyOneWithPayloadMixin.py, lex/api/views/permissions/UserPermission.py,
lex/api/serializers/base_serializers.py, lex/api/utils/helpers.py.
Run: python -m lex pytest lex/test_project/tests/crud_api/test_2o_write_rules.py -v
"""

from __future__ import annotations

import functools
import os
from io import BytesIO
from types import SimpleNamespace
from unittest import mock

import pandas as pd
import pytest
from django.db import connection
from rest_framework.test import APIRequestFactory

from lex.api.middleware.keycloak_permissions import KeycloakPermissionsMiddleware
from lex.api.serializers.base_serializers import model2serializer
from lex.api.utils.api_key_requests import APIKeyRequestIdentity
from lex.api.views.global_search_for_models.Search import Search
from lex.audit_logging.models.AuditLog import AuditLog
from lex.core.mixins.ModelModificationRestriction import ModelModificationRestriction
from lex.core.models.LexModel import LexModel, PermissionResult

from ._write_case import WriteCase
from .rule_models import RULE_MODELS, RuleAsset, RuleDesk, RuleHouse, RuleLink, RuleNote, RulePlace, RuleShop, RuleVisit
from .write_models import WriteTag

pytestmark = pytest.mark.crud_api


class RuleCase(WriteCase):
    e2e_models = RULE_MODELS

    def refused(self, response, **fields):
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(response.json()["fields"], {name: "Not editable." for name in fields} or None)

    def as_boss(self, yes=True):
        self.user.is_superuser = yes
        self.user.save()


class TestCluster2o_Fields(RuleCase):
    # -- 2.135 ---------------------------------------------------------
    def test_2_135_a_many_to_many_field_is_a_field(self):
        """
        Scenario 2.135: permission_edit leaves out a many-to-many field.
        Given: a desk with one tag, whose tags this person may read and not change
        When: they send other tags, the same tags, and the same tags in another order with another field
        Then: the first is refused at the field and nothing changes; what changes nothing is accepted.
        """
        one, two = (WriteTag.objects.create(label=label) for label in ("one", "two"))
        desk = RuleDesk.objects.create(name="Alder")
        desk.tags.set([one, two])
        for tags in ([one.pk], [], [one.pk, two.pk, WriteTag.objects.create(label="three").pk]):
            self.refused(self.patch(desk, tags=tags), tags=1)
        self.assertEqual(set(desk.tags.all()), {one, two})
        self.assertEqual(self.patch(desk, tags=[two.pk, one.pk], team="b").status_code, 200)
        desk.refresh_from_db()
        self.assertEqual((desk.team, set(desk.tags.all())), ("b", {one, two}))
        form = self.client.patch(self.url_detail("ruledesk", desk.pk, "run-1"), {"tags": [one.pk, two.pk], "team": "c"},
                                 format="multipart")
        self.assertEqual(form.status_code, 200, form.content)
        for env in ({}, {"LEX_SEC_EDIT": "false"}):  # a body that is no record
            with mock.patch.dict(os.environ, env):
                self.assertEqual(self.client.patch(self.url_detail("ruledesk", desk.pk, "run-1"), [{"team": "d"}],
                                                   format="json").status_code, 400)
        link = RuleLink.objects.create()
        self.assertEqual(self.patch(link, desks=[desk.pk]).status_code, 200)
        self.assertEqual(list(link.desks.all()), [desk])

    # -- 2.136 ---------------------------------------------------------
    def test_2_136_a_refusal_does_not_tell_a_hidden_value(self):
        """
        Scenario 2.136: a field that may be neither read nor changed.
        Given: a desk with a limit of 90090090
        When: a person changes it, or sends it unchanged
        Then: both are refused with the same answer.
        """
        desk = RuleDesk.objects.create(name="Alder", limit=90090090)
        wrong, right = self.patch(desk, limit=899), self.patch(desk, limit=90090090)
        self.refused(wrong, limit=1)
        self.assertEqual((right.status_code, right.json()), (wrong.status_code, wrong.json()))

    # -- 2.137 ---------------------------------------------------------
    def test_2_137_a_refusal_does_not_tell_a_hidden_name(self):
        """
        Scenario 2.137: a model whose modification_restriction refuses a record.
        Given: a desk the person may read and one they may not, both closed by the restriction
        When: they change each of them, through the endpoint for one record
        Then: the first is refused in words without its name; the second does not exist, as for a GET.
        """
        class Closed(ModelModificationRestriction):
            def can_be_modified(self, instance, user, violations):
                return False

        seen, unseen = RuleDesk.objects.create(name="Alder"), RuleDesk.objects.create(name="hidden")
        with mock.patch.object(RuleDesk, "modification_restriction", Closed(), create=True):
            answer = self.patch(seen, team="b")
            self.assertEqual(answer.status_code, 403)
            self.assertNotIn("Alder", answer.content.decode())
            self.assertIn("modify-access to the requested instance", answer.json()["detail"])
            self.assertEqual(self.patch(unseen, team="b").status_code, 404)

    # -- 2.138 ---------------------------------------------------------
    def test_2_138_a_failed_changes_entry_is_read_by_who_reads_the_record(self):
        """
        Scenario 2.138: the audit entry of a change that failed.
        Given: a superuser's change of a record only superusers read, which fails with the record's text in the error
        When: a person who may not read the record reads the audit entry and its status
        Then: neither is found, though the entry names only the changed field; the superuser reads both. The
              failed change of a record the person does read stays readable, without the fields hidden from them.
        """
        hidden, desk = RuleDesk.objects.create(name="hidden", limit=90090090), RuleDesk.objects.create(name="Alder")
        self.start_over()
        self.as_boss()
        self.assertEqual(self.patch(hidden, team="explodes").status_code, 500)
        self.assertEqual(self.patch(desk, team="explodes").status_code, 500)
        entries = list(AuditLog.objects.order_by("id"))
        self.assertEqual([int(entry.payload["id"]) for entry in entries], [hidden.pk, desk.pk])

        def answers():
            return [[self.client.get(self.url_detail(model, pk)).status_code for model, pk in (
                ("auditlog", entry.pk), ("auditlogstatus", entry.status_records.get().pk))] for entry in entries]

        self.assertEqual(answers(), [[200, 200], [200, 200]])
        self.as_boss(False)
        self.assertEqual(answers(), [[404, 404], [200, 200]])

        def by_name(desk, uc):
            return PermissionResult.allow_all_except(set() if desk.name == "Alder" else {"team"}, "rule tests")

        with mock.patch.object(RuleDesk, "permission_read", by_name):  # the fields of the stored record, too
            entry = self.client.get(self.url_detail("auditlog", entries[1].pk)).json()
        self.assertEqual(entry["payload"]["team"], "explodes")


class TestCluster2o_RelatedRecords(RuleCase):
    # -- 2.143 ---------------------------------------------------------
    def test_2_143_a_relation_to_a_record_one_may_not_read(self):
        """
        Scenario 2.143: a link to a hidden desk.
        Given: a desk the person may not read, one they may, and a link that already points at the hidden one
        When: they point a link at the hidden desk, by foreign key and by many-to-many field, on create and update
        Then: the answer is that of a desk that does not exist; a link that keeps its hidden desk is saved.
              With LEX_SEC_NOT_FOUND off the link is stored.
        """
        hidden, seen = RuleDesk.objects.create(name="hidden"), RuleDesk.objects.create(name="Alder")
        gone = RuleDesk.objects.create(name="gone")
        missing = gone.pk
        gone.delete()
        link = RuleLink.objects.create()
        for name, value in (("desk", lambda pk: pk), ("desks", lambda pk: [seen.pk, pk])):
            for write in (lambda values: self.patch(link, **values), lambda values: self.post("rulelink", **values)):
                nothing, unread = write({name: value(missing)}), write({name: value(hidden.pk)})
                self.assertEqual((unread.status_code, unread.content.decode().replace(str(hidden.pk), "#")),
                                 (400, nothing.content.decode().replace(str(missing), "#")))
            codes = []
            for pk in (missing, hidden.pk):
                serializer = model2serializer(RuleLink, [name])(
                    data={name: value(pk)}, context={"request": SimpleNamespace(user=self.user, user_permissions=[])})
                self.assertFalse(serializer.is_valid())
                codes.append([error.code for error in serializer.errors[name]])
            self.assertEqual(codes, [["does_not_exist"]] * 2)
        self.assertEqual((RuleLink.objects.count(), link.desks.count()), (1, 0))

        RuleLink.objects.filter(pk=link.pk).update(desk=hidden)
        link.desks.set([hidden])
        kept = self.patch(link, desk=hidden.pk, desks=[hidden.pk, seen.pk])
        self.assertEqual(kept.status_code, 200, kept.content)
        self.assertEqual(set(link.desks.all()), {hidden, seen})
        with mock.patch.dict(os.environ, {"LEX_SEC_NOT_FOUND": "false"}):
            self.assertEqual(self.post("rulelink", desk=hidden.pk).status_code, 201)

    # -- 2.144 ---------------------------------------------------------
    def test_2_144_the_name_of_a_record_one_may_not_read_is_not_shown(self):
        """
        Scenario 2.144: the display name beside a foreign key.
        Given: links to a hidden desk and to one the person may read
        When: they read each link, and the list of links
        Then: the readable desk's name is there, the hidden one's is empty; a superuser sees both.
        """
        hidden, seen = RuleDesk.objects.create(name="hidden", limit=90090090), RuleDesk.objects.create(name="Alder")
        links = [RuleLink.objects.create(desk=desk) for desk in (hidden, seen)]

        def names():
            rows = self.client.get(self.url_list("rulelink")).json()
            rows = rows if isinstance(rows, list) else rows["results"]
            listed = {row["id"]: row["desk__short_description"] for row in rows}
            return ([self.client.get(self.url_detail("rulelink", link.pk)).json()["desk__short_description"]
                     for link in links], [listed[link.pk] for link in links])

        self.assertEqual(names(), ([None, "Alder, limit 0"],) * 2)
        self.as_boss()
        self.assertEqual(names(), (["hidden, limit 90090090", "Alder, limit 0"],) * 2)
        RulePlace.objects.create(name="Farm", code="7")
        visit = RuleVisit.objects.create(coded=RulePlace.objects.create(name="Mill", code="1"))  # a key by another column
        self.assertEqual(self.client.get(self.url_detail("rulevisit", visit.pk)).json()["coded__short_description"], "Place<Mill>")

    # -- 2.145 ---------------------------------------------------------
    def test_2_145_a_record_of_a_more_special_model_keeps_that_models_rules(self):
        """
        Scenario 2.145: a house written as the asset it also is.
        Given: a house, whose title may not be changed and which may not be deleted, and a plain asset
        When: each is changed and deleted through the asset's address
        Then: the house is refused as through its own address; the asset is written.
        """
        house, asset = RuleHouse.objects.create(title="Mill", rooms=3), RuleAsset.objects.create(title="Van")
        as_asset = RuleAsset.objects.get(pk=house.pk)
        self.refused(self.patch(house, title="x"), title=1)
        self.refused(self.patch(as_asset, title="x"), title=1)
        self.assertEqual(self.remove(as_asset).status_code, 403)
        self.assertEqual(self.patch(asset, title="Lorry").status_code, 200)
        self.assertEqual(self.remove(asset).status_code, 200)
        self.assertEqual(list(RuleHouse.objects.values_list("title", "rooms")), [("Mill", 3)])

    # -- 2.146 ---------------------------------------------------------
    def test_2_146_several_records_at_once(self):
        """
        Scenario 2.146: the endpoint for several records.
        Given: a house and an asset, and desks of which one is hidden, closed by a restriction
        When: the assets are changed and deleted together, and the hidden desk is changed with another
        Then: the house refuses both, nothing is written; the hidden desk does not exist. With LEX_SEC_EDIT off
              the house's own rules are not asked.
        """
        class Closed(ModelModificationRestriction):
            def can_be_modified(self, instance, user, violations):
                return False

        house, asset = RuleHouse.objects.create(title="Mill", rooms=3), RuleAsset.objects.create(title="Van")
        assets = f"{self.url_many('ruleasset')}?ids={house.pk}&ids={asset.pk}"
        self.refused(self.client.patch(assets, {"title": "x"}, format="json"), title=1)
        answer = self.client.delete(assets)
        self.assertEqual((answer.status_code, answer.json()["ids"]), (400, [house.pk]))
        self.assertEqual(set(RuleAsset.objects.values_list("title", flat=True)), {"Mill", "Van"})

        seen, unseen = RuleDesk.objects.create(name="Alder"), RuleDesk.objects.create(name="hidden")
        with mock.patch.object(RuleDesk, "modification_restriction", Closed(), create=True):
            desks = f"{self.url_many('ruledesk')}?ids={seen.pk}&ids={unseen.pk}"
            self.assertEqual(self.client.patch(desks, {"team": "b"}, format="json").status_code, 404)
        with mock.patch.dict(os.environ, {"LEX_SEC_EDIT": "false"}):
            self.assertEqual(self.remove(RuleAsset.objects.get(pk=house.pk)).status_code, 200)


class TestCluster2o_HiddenFieldsAndRecords(RuleCase):
    # -- 2.147 ---------------------------------------------------------
    def test_2_147_a_field_one_may_not_read_is_answered_the_same(self):
        """
        Scenario 2.147: a hidden field in every kind of change.
        Given: a desk whose rule hides the limit, and a note whose can_read does
        When: the limit is sent, unchanged and changed, to PATCH, PUT and the endpoint for several records; then again
              where the limit may be changed but not read
        Then: the answer is the same for both values: a refusal at the field, and the second time a plain success
              that doesn't tell the limit
        """
        for record in (RuleDesk.objects.create(name="Alder", limit=90090090), RuleNote.objects.create(name="Alder", limit=90090090)):
            model = type(record)
            name = model._meta.model_name
            full = {field: value for field, value in self.client.get(self.url_detail(name, record.pk)).json().items()
                    if field in ("name", "team", "tags", "next")}
            many = f"{self.url_many(name)}?ids={record.pk}"

            def answers(ways=3):
                """Per way to write: the answers to the same limit, and to another."""
                found = []
                for write in (
                    lambda limit: self.patch(record, limit=limit),
                    lambda limit: self.client.put(self.url_detail(name, record.pk, "run-1"), {**full, "limit": limit}, format="json"),
                    lambda limit: self.client.patch(many, [{"id": record.pk, "limit": limit}], format="json"),
                )[:ways]:
                    pair = []
                    for limit in (90090090, 899):
                        model.objects.filter(pk=record.pk).update(limit=90090090)
                        before = record.history.count()
                        answer = write(limit)
                        body = answer.json()
                        if isinstance(body, dict):
                            for own in ("edited_at", "short_description"):  # when, and the text the desk gives itself
                                body.pop(own, None)
                        pair.append((answer.status_code, body, record.history.count() - before))
                    found.append(pair)
                return found

            with self.subTest(model=name):
                for same, other in answers():
                    self.assertEqual(same, other)
                    self.assertEqual((same[0], same[1]["fields"]), (400, {"limit": "Not editable."}))
                allowed = mock.patch.object(model, "permission_edit", lambda self, uc: PermissionResult.allow_all("rule tests"))
                with allowed:  # a change of several records needs a serializer of the project's own
                    for same, other in answers(ways=2):
                        self.assertEqual(same, other)
                        self.assertEqual(same[0], 200, same)
                        self.assertNotIn("limit", same[1])

    # -- 2.148 ---------------------------------------------------------
    def test_2_148_a_record_that_can_read_hides_is_not_there(self):
        """
        Scenario 2.148: a can_read that shows nothing of a record.
        Given: a note that can_read hides, one for which it raises, and one the person may read that points at the first
        When: they read, change and delete the hidden ones, read their histories, their audit entries, and the
              readable note's name for the first, in the list, the record, the list of values and the audit log
        Then: they are answered like a note that doesn't exist, no entry of theirs is listed, and their names are
              nowhere; with LEX_SEC_NOT_FOUND off the record is answered empty, as before
        """
        hidden = RuleNote.objects.create(name="hidden, one", limit=90090090)
        raises = RuleNote.objects.create(name="hidden, raises", limit=90090090)
        gone = RuleNote.objects.create(name="gone")
        missing = gone.pk
        gone.history.all().delete()
        RuleNote.objects.filter(pk=missing).delete()
        RuleNote.history.model.objects.filter(id=missing).delete()
        self.start_over()
        self.assertEqual(self.post("rulenote", name="Alder", next=None).status_code, 201)
        seen = RuleNote.objects.get(name="Alder")
        with mock.patch.object(RuleNote, "can_read", LexModel.can_read):
            self.assertEqual(self.patch(seen, next=hidden.pk).status_code, 200)
            self.assertEqual(self.patch(hidden, name="hidden, two").status_code, 200)
        self.assertEqual(AuditLog.objects.count(), 3)

        def answers(pk):
            detail = self.url_detail("rulenote", pk, "run-1")
            found = [self.client.get(detail), self.client.patch(detail, {"name": "x"}, format="json"),
                     self.client.delete(detail), self.client.get(self.url_history("rulenote", pk))]
            return [(one.status_code, one.content.decode().replace(str(pk), "#")) for one in found]

        entries = self.client.get(self.url_list("auditlog"))
        nothing = answers(missing)
        self.assertEqual([status for status, _ in nothing], [404] * 4)
        self.assertEqual([answers(hidden.pk), answers(raises.pk)], [nothing] * 2)
        rows = self.client.get(self.url_list("rulenote"))
        self.assertEqual([row["id"] for row in self.extract_results(rows.data)], [seen.pk])
        grid = self.client.post(self.url_list("rulenote"), {"startRow": 0, "endRow": 10}, format="json").json()
        self.assertEqual((grid["rowCount"], [row["id"] for row in grid["rowData"]]), (1, [seen.pk]))
        values = self.client.post("/api/model_entries/rulenote/filter_values", {"field": "next"}, format="json")
        self.assertEqual(values.json()["values"], [{"key": str(hidden.pk), "label": str(hidden.pk), "count": 1}])
        for answer in (entries, rows, self.client.get(self.url_detail("rulenote", seen.pk))):
            self.assertEqual(answer.status_code, 200)
            self.assertNotIn("hidden", answer.content.decode())
            self.assertIn("Alder", answer.content.decode())
            self.assertNotIn("90090090", answer.content.decode())
        self.assertEqual(len(self.extract_results(entries.data)), 2)
        with mock.patch.dict(os.environ, {"LEX_SEC_NOT_FOUND": "false"}):
            answer = self.client.get(self.url_detail("rulenote", hidden.pk))
        self.assertEqual((answer.status_code, answer.json()), (200, {}))

    # -- 2.149 ---------------------------------------------------------
    def test_2_149_can_read_beside_the_default_permission_read(self):
        """
        Scenario 2.149: a can_read of its own on a model with the default permission_read.
        Given: a grant to read all notes, a hidden note and a readable one, each with its audit entry
        When: the audit log is read; then the same without the model's can_read
        Then: only the readable note's entry is listed; without it the grant alone decides, and both are
        """
        self.start_over()
        for name in ("hidden", "Alder"):
            with mock.patch.object(RuleNote, "can_read", LexModel.can_read):
                self.assertEqual(self.post("rulenote", name=name).status_code, 201)
        entries = list(AuditLog.objects.order_by("id"))
        granted = [{"rsname": "lex_app.RuleNote", "scopes": ["read", "list"], "resource_set_id": None}]

        def listed():
            from lex.api.views.model_entries.filter_backends import apply_read_restriction

            request = SimpleNamespace(user=self.user, user_permissions=granted, session={}, META={}, headers={})
            return set(apply_read_restriction(AuditLog.objects.all(), request))

        with mock.patch.object(RuleNote, "permission_read", LexModel.permission_read), mock.patch(
            "lex.core.models.LexModel.UserContext._resolve_keycloak_scopes", return_value={"read", "list"}):
            self.assertEqual(listed(), {entries[1]})
            with mock.patch.object(RuleNote, "can_read", LexModel.can_read):
                self.assertEqual(listed(), set(entries))


class TestCluster2o_WhoMayName(RuleCase):
    # -- 2.150 ---------------------------------------------------------
    def test_2_150_an_api_key_and_a_superuser_name_the_records_the_grants_decide_on(self):
        """
        Scenario 2.150: a related model whose rights are left to the grants.
        Given: a place, and visits; an API key with all rights; a superuser and a person, both
              without a grant
        When: each links a visit to the place, by foreign key and by many-to-many field, and reads the visit, the
              list, a list filtered, grouped and sorted by the place's name, and the list of its values
        Then: the key and the superuser are answered, with the name; the person can't link it, sees no name, and
              may not filter by it. A key without the read right is answered like the person
        """
        place = RulePlace.objects.create(name="Mill")
        values = {"filterModel": {"place.name": {"filterType": "text", "type": "equals", "filter": "Mill"}},
                  "sortModel": [{"colId": "place.name", "sort": "asc"}], "startRow": 0, "endRow": 10}

        def answers():
            visit = RuleVisit.objects.create(note="kept")
            linked = [self.patch(visit, place=place.pk), self.patch(visit, places=[place.pk])]
            RuleVisit.objects.filter(pk=visit.pk).update(place=place)
            named = self.client.get(self.url_detail("rulevisit", visit.pk)).json()["place__short_description"]
            rows = self.extract_results(self.client.get(self.url_list("rulevisit")).data)
            kept = self.client.post("/api/model_entries/rulevisit/filter_values", {"field": "place"}, format="json").json()
            listed = [self.client.post(self.url_list("rulevisit"), body, format="json").status_code for body in (
                values, {**values, "filterModel": {}, "rowGroupCols": [{"id": "place.name", "field": "place.name"}]})]
            found = ([one.status_code for one in linked], named,
                     {row["place__short_description"] for row in rows}, [one["label"] for one in kept["values"]], listed)
            RuleVisit.objects.all().delete()
            return found

        shown = ([200, 200], "Place<Mill>", {"Place<Mill>"}, ["Place<Mill>"], [200, 200])
        unknown = ([400, 400], None, {None}, [str(place.pk)], [400, 400])
        self.assertEqual(answers(), unknown)
        self.as_boss()
        self.assertEqual(answers(), shown)
        self.as_boss(False)
        self.authenticate_as_api_key(name="Callback")
        self.assertEqual(answers(), shown)
        self.assertEqual(len(self.extract_results(self.client.get(self.url_list("ruleplace")).data)), 0)
        without = functools.partial(APIKeyRequestIdentity, scopes=frozenset({"edit"}))
        with mock.patch("lex.api.utils.api_key_requests.APIKeyRequestIdentity", without):
            self.assertEqual(answers(), unknown)

    # -- 2.151 ---------------------------------------------------------
    def test_2_151_a_hidden_record_through_its_parent_model(self):
        """
        Scenario 2.151: a van the person may not read, addressed as the asset it also is.
        Given: a hidden van, one they may read, and a plain asset, each linked by a visit
        When: they read, change and delete the first as an asset, read its history, the list of assets, the assets'
              audit entries, the visits, the values of the visits' asset, and filter visits by the asset's title
        Then: it is answered like an asset that doesn't exist and is named nowhere, and the filter is refused; a
              superuser sees it. With LEX_SEC_NOT_FOUND off the asset is answered
        """
        self.start_over()
        self.as_boss()
        for model, title in (("rulevan", "hidden van"), ("rulevan", "Lorry"), ("ruleasset", "Mill")):
            self.assertEqual(self.post(model, title=title).status_code, 201)
        van = RuleAsset.objects.get(title="hidden van")
        self.assertEqual(self.patch(van, title="hidden van 2").status_code, 200)
        for asset in RuleAsset.objects.all():
            RuleVisit.objects.create(asset=asset)
        by_title = {"filterModel": {"asset.title": {"filterType": "text", "type": "equals", "filter": "Mill"}},
                    "startRow": 0, "endRow": 10}

        def answers():
            gets = [self.client.get(url) for url in (
                self.url_detail("ruleasset", van.pk), self.url_history("ruleasset", van.pk))]
            texts = [self.client.get(self.url_list(name)).content.decode() for name in ("ruleasset", "auditlog", "rulevisit")]
            texts.append(self.client.post(
                "/api/model_entries/rulevisit/filter_values", {"field": "asset"}, format="json").content.decode())
            texts.append(self.client.get(self.url_list("historicalruleasset")).content.decode())
            return ([one.status_code for one in gets], ["hidden" in text for text in texts],
                    self.client.post(self.url_list("rulevisit"), by_title, format="json").status_code)

        self.assertEqual(answers(), ([200, 200], [True, True, False, False, True], 200))
        self.as_boss(False)
        self.assertEqual(answers(), ([404, 404], [False] * 5, 400))
        self.assertEqual([self.patch(van, title="x").status_code, self.remove(van).status_code], [404, 404])
        self.assertEqual({row["title"] for row in self.extract_results(self.client.get(self.url_list("ruleasset")).data)},
                         {"Lorry", "Mill"})
        with mock.patch.dict(os.environ, {"LEX_SEC_NOT_FOUND": "false"}):
            self.assertEqual(self.client.get(self.url_detail("ruleasset", van.pk)).status_code, 200)

    # -- 2.152 ---------------------------------------------------------
    def test_2_152_an_api_key_and_a_model_left_to_the_grants(self):
        """
        Scenario 2.152: what an API key reads of a model with the default permissions.
        Given: two places, visits to one of them, and an API key
        When: it reads the places' list, page, count, total, list of values, history and exports, and one place;
              then the visits' export with the place, and with the place's name
        Then: a table of places is empty for it and has no export, one place is answered, and the related place is named
        """
        for name in ("Mill", "Farm"):
            RulePlace.objects.create(name=name)
        mill = RulePlace.objects.get(name="Mill")
        RuleVisit.objects.create(note="one", place=mill)
        self.authenticate_as_api_key(name="Callback")

        def grid(model, **request):
            answer = self.client.post(self.url_list(model), {"startRow": 0, "endRow": 10, **request}, format="json")
            return answer.status_code, answer.json().get("rowCount"), len(answer.json().get("rowData") or [])

        def sheet(model, *columns):
            payload = {"ag_export": {"columns": [{"dataKey": name, "headerName": name} for name in columns], "request": {
                "startRow": 0, "endRow": 10, "rowGroupCols": [], "groupKeys": [], "pivotCols": [], "pivotMode": False,
                "valueCols": [], "sortModel": [], "filterModel": {}}, "includeColumnLabels": True}} if columns else {}
            answer = self.client.post(self.url_export(model), payload, format="json")
            if answer.status_code != 200:
                return answer.status_code
            rows = pd.read_excel(BytesIO(b"".join(answer.streaming_content)))
            return [[row[name] for name in columns or ("name",)] for row in rows.to_dict("records")]

        found = {
            "list": len(self.extract_results(self.client.get(self.url_list("ruleplace")).data)),
            "page": grid("ruleplace"),
            "total": grid("ruleplace", rowGroupCols=[{"id": "name", "field": "name"}],
                          valueCols=[{"id": "id", "field": "id", "aggFunc": "sum"}]),
            "values": self.client.post("/api/model_entries/ruleplace/filter_values", {"field": "name"}, format="json").json(),
            "history": len(self.extract_results(self.client.get(self.url_list("historicalruleplace")).data)),
            "one": self.client.get(self.url_detail("ruleplace", mill.pk)).status_code,
            "exports": [sheet("ruleplace"), sheet("ruleplace", "name")],
            "related": [sheet("rulevisit", "note", "place"), sheet("rulevisit", "note", "place.name")],
        }
        if connection.vendor == "postgresql":
            container = SimpleNamespace(
                id="ruleplace", title="Place", model_class=RulePlace, get_modification_restriction=lambda: None)
            view = Search.as_view(model_collection=SimpleNamespace(all_containers=[container]))
            with mock.patch("lex.api.views.global_search_for_models.Search.UserPermission"):
                request = APIRequestFactory().get("/", **self.client._credentials)
                self.assertEqual(view(request, query="Mill").data, "No match found")
        self.assertEqual(found, {
            "list": 0, "page": (200, 0, 0), "total": (200, 0, 0), "values": {"values": [], "truncated": False},
            "history": 0, "one": 200, "exports": [404, 404],
            "related": [[["one", "Place<Mill>"]], [["one", "Mill"]]],
        })

    # -- 2.153 ---------------------------------------------------------
    def test_2_153_a_parent_model_left_to_the_grants(self):
        """
        Scenario 2.153: a parent model with the default permissions, and a child model with a rule of its own.
        Given: a plain place, an open and a closed shop, and a person with a grant for all places
        When: the person reads the places' list, the grid with a sort, the values of the name, the history and the export
        Then: the closed shop is in none of them, and is answered as missing; the open one and the place are there
        """
        for name, closed in (("Mill", None), ("Bakery", False), ("Closed", True)):
            RulePlace.objects.create(name=name) if closed is None else RuleShop.objects.create(name=name, closed=closed)
        for shop in RuleShop.objects.all():
            RulePlace.objects.get(pk=shop.pk).save()  # so that the places' history has it as well
        grants = [{"rsname": f"lex_app.{name}", "resource_set_id": None, "scopes": ["read", "list", "export"]}
                  for name in ("RulePlace", "HistoricalRulePlace")]

        def granted(middleware, request):
            request.user_permissions, request.userinfo, request.client_roles = grants, {}, []
            return middleware.get_response(request)

        with mock.patch.object(KeycloakPermissionsMiddleware, "__call__", granted):
            sort = {"startRow": 0, "endRow": 10, "sortModel": [{"colId": "name", "sort": "asc"}]}
            grid = self.client.post(self.url_list("ruleplace"), sort, format="json").json()
            values = self.client.post("/api/model_entries/ruleplace/filter_values", {"field": "name"}, format="json").json()
            sheet = pd.read_excel(BytesIO(b"".join(self.client.post(self.url_export("ruleplace"), {}).streaming_content)))
            found = [
                [row["name"] for row in self.extract_results(self.client.get(self.url_list("ruleplace")).data)],
                [row["name"] for row in grid["rowData"]],
                [row["name"] for row in self.extract_results(self.client.get(self.url_list("historicalruleplace")).data)],
                [one["label"] for one in values["values"]], list(sheet["name"]),
            ]
            missing = self.client.get(self.url_detail("ruleplace", RulePlace.objects.get(name="Closed").pk)).status_code
        self.assertEqual([sorted(names) for names in found], [["Bakery", "Mill"]] * 5)
        self.assertEqual((grid["rowCount"], missing), (2, 404))
