"""What decides a write to one record: which fields, which records, and what the answer says.

Intent: a rule holds for what is written. A field the person may not change is refused, a list of related
records included, and the answer tells nobody a value or a name they may not read.
Cluster 2o -- scenarios 2.135-2.138 and 2.143-2.146. Type: E.
Covers: lex/api/security.py, lex/api/views/model_entries/One.py, lex/api/views/model_entries/Many.py,
lex/api/views/model_entries/mixins/DestroyOneWithPayloadMixin.py, lex/api/views/permissions/UserPermission.py,
lex/api/serializers/base_serializers.py, lex/api/utils/helpers.py.
Run: python -m lex pytest lex/test_project/tests/crud_api/test_2o_write_rules.py -v
"""

from __future__ import annotations

import os
from unittest import mock

import pytest

from lex.audit_logging.models.AuditLog import AuditLog
from lex.core.mixins.ModelModificationRestriction import ModelModificationRestriction

from ._write_case import WriteCase
from .rule_models import RULE_MODELS, RuleAsset, RuleDesk, RuleHouse, RuleLink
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
        link = RuleLink.objects.create()
        self.assertEqual(self.patch(link, desks=[desk.pk]).status_code, 200)
        self.assertEqual(list(link.desks.all()), [desk])

    # -- 2.136 ---------------------------------------------------------
    def test_2_136_a_refusal_does_not_tell_a_hidden_value(self):
        """
        Scenario 2.136: a field that may be neither read nor changed.
        Given: a desk with a limit of 900
        When: a person sends 899, then 900
        Then: both are refused with the same answer.
        """
        desk = RuleDesk.objects.create(name="Alder", limit=900)
        wrong, right = self.patch(desk, limit=899), self.patch(desk, limit=900)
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
        hidden, desk = RuleDesk.objects.create(name="hidden", limit=900), RuleDesk.objects.create(name="Alder")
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
