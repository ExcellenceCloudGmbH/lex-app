"""The history endpoint names the editor of a version where the caller may read ``edited_by``.

Intent (docs/features/tracking/bitemporal history.md, docs/reference/Environment Variables.md, READ_SURFACES): a version
says no more of a record than the caller may read there, and who edited it is one of its fields.

Cluster 5q -- scenario 5.140. Type: E.
Covers: lex/api/views/model_entries/History.py.
"""

from __future__ import annotations

import os
from unittest import mock

import pytest
from django.utils import timezone
from rest_framework import serializers

from lex.core.models.LexModel import PermissionResult
from lex.test_project.tests._e2e_test_case import E2ETestCase

from .models import ALL_MODELS, HIST_SIMPLE, HistSimpleItem

pytestmark = pytest.mark.history


class TestCluster05q_EditorOfAVersion(E2ETestCase):
    """5.140: the editor beside a version follows its ``edited_by``."""

    e2e_models = ALL_MODELS

    # -- 5.140 ---------------------------------------------------------
    def test_5_140_a_version_names_its_editor_where_edited_by_may_be_read(self) -> None:
        """
        Scenario 5.140: who made a version.
        Given: a record with two versions somebody made.
        When:  its history is read whole, a page, and as recorded now, by a caller who may read ``edited_by`` and by
               one who may not; with lex-app's serializer and with one of the project's own that leaves the field out.
        Then:  the editor stands beside each version for the first, beside none for the second, whose values are as
               before; with LEX_SEC_READ_SURFACES=false it stands there again.
        """
        class Own(serializers.ModelSerializer):
            class Meta:
                model = HistSimpleItem
                fields = ["name"]

        item = HistSimpleItem.objects.create(name="One", value=1)
        item.name = "Two"
        item.save()
        versions = HistSimpleItem.history.model
        for rows in (versions, versions.meta_history.model):
            rows.objects.update(history_user=self.user)

        def answers() -> list:
            out = []
            for asked in ({}, {"page": 1}, {"as_of": timezone.now().isoformat()}):
                got = self.client.get(self.url_history(HIST_SIMPLE, item.pk), asked)
                self.assertEqual(got.status_code, 200, got.content[:300])
                out.append([(one["snapshot"]["name"], (one["user"] or {}).get("id"))
                            for one in (got.data["results"] if isinstance(got.data, dict) else got.data)])
            return out

        named, unnamed = ([[("Two", who), ("One", who)]] * 3 for who in (self.user.pk, None))
        rules = ((PermissionResult.allow_all("5q"), named),
                 (PermissionResult.allow_all_except({"edited_by"}, "5q"), unnamed))
        for own in ({}, {"default": Own}):
            for rule, wanted in rules:
                with self.subTest(own=bool(own), names=wanted is named), \
                        mock.patch.object(HistSimpleItem, "api_serializers", own, create=True), \
                        mock.patch.object(HistSimpleItem, "permission_read", lambda *_, rule=rule: rule):
                    self.assertEqual(answers(), wanted)
        with mock.patch.dict(os.environ, {"LEX_SEC_READ_SURFACES": "false"}), \
                mock.patch.object(HistSimpleItem, "permission_read", lambda *_: rules[1][0]):
            self.assertEqual(answers(), named)
