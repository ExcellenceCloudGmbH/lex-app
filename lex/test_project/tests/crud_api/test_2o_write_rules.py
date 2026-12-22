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
