"""Python 3.15 builtins.sentinel for ListModelEntries typed filter conversion (_CONVERSION_FAILED).

Intent: ``List._coerce_typed_value`` converts GET ``__exact`` / ``__in`` query
values by the model field's type and returns ``_CONVERSION_FAILED`` when a raw
query value cannot be coerced, so ``_build_query_from_values`` drops invalid
entries cleanly (matching zero rows when none survive, rather than failing open
or returning HTTP 400 on a GET read) while keeping legitimate ``None`` / ``False``
/ ``0`` values intact. Adopting Python 3.15's built-in ``sentinel`` (PEP 661)
gives ``_CONVERSION_FAILED`` self-describing ``repr`` and singleton identity
preserved across ``copy``, ``deepcopy``, and ``pickle``.

Cluster 14q — scenarios 14.132–14.134. Type: U + E (14.134).
Covers: lex/api/views/model_entries/List.py (_CONVERSION_FAILED, _coerce_typed_value).
Run: python -m lex pytest lex/test_project/tests/queries/test_14q_python315_conversion_sentinel.py -v
"""

from __future__ import annotations

import builtins
import copy
import pickle
from datetime import date

import pytest
from django.db import models
from django.test import SimpleTestCase

from lex.api.views.model_entries import List as list_module
from lex.test_project.tests._e2e_test_case import E2ETestCase

from .models import ALL_MODELS, QueryCategory, QueryItem

pytestmark = pytest.mark.queries


class TestCluster14q_ConversionSentinelUnit(SimpleTestCase):
    """Cluster 14q (14.132–14.133): _CONVERSION_FAILED sentinel semantics and typed coercion."""

    def test_14_132_conversion_failed_sentinel_preserves_identity_and_never_collides_with_falsy_values(self) -> None:
        """
        Scenario 14.132: _CONVERSION_FAILED is distinct from every valid coerced value and singleton-safe on 3.15+.
        Given: ``list_module._CONVERSION_FAILED``.
        When:  compared against ``None``, ``False``, ``0``, ``""`` and round-tripped via copy/deepcopy/pickle on 3.15+.
        Then:  it never collides with valid falsy values, and on Python 3.15+ preserves ``is`` identity
               across copy, deepcopy, and pickle with ``_CONVERSION_FAILED`` in ``repr()``.
        """
        failed = list_module._CONVERSION_FAILED
        for valid_value in (None, False, 0, "", []):
            self.assertIsNot(failed, valid_value)
            self.assertNotEqual(failed, valid_value)

        if hasattr(builtins, "sentinel"):
            self.assertIn("_CONVERSION_FAILED", repr(failed))
            self.assertIs(copy.copy(failed), failed)
            self.assertIs(copy.deepcopy(failed), failed)
            self.assertIs(pickle.loads(pickle.dumps(failed)), failed)

    def test_14_133_coerce_typed_value_distinguishes_valid_false_and_zero_from_conversion_failed(self) -> None:
        """
        Scenario 14.133: _coerce_typed_value returns False/0 for valid inputs and _CONVERSION_FAILED for unparseable ones.
        Given: Django IntegerField and BooleanField instances.
        When:  _coerce_typed_value converts ``"0"``, ``"not-an-int"``, ``"false"``, and ``"maybe"``.
        Then:  ``"0"`` -> ``0``, ``"false"`` -> ``False``, and both invalid inputs return ``_CONVERSION_FAILED``.
        """
        int_field = models.IntegerField()
        bool_field = models.BooleanField()

        self.assertEqual(list_module._coerce_typed_value(int_field, "0"), 0)
        self.assertIs(list_module._coerce_typed_value(int_field, "not-an-int"), list_module._CONVERSION_FAILED)

        self.assertIs(list_module._coerce_typed_value(bool_field, "false"), False)
        self.assertIs(list_module._coerce_typed_value(bool_field, "maybe"), list_module._CONVERSION_FAILED)


class TestCluster14q_ConversionSentinelEndpoint(E2ETestCase):
    """Cluster 14q (14.134): GET list __in drops _CONVERSION_FAILED entries end-to-end."""

    e2e_models = ALL_MODELS

    def test_14_134_get_list_in_lookup_drops_unconvertible_keys_and_fails_closed_when_none_survive(self) -> None:
        """
        Scenario 14.134: GET ?category__in=... drops _CONVERSION_FAILED values and matches zero rows when all fail.
        Given: two QueryItems (one linked to a QueryCategory, one without).
        When:  GET /api/model_entries/queryitem/list is called with mixed valid+invalid ``category__in``
               values and with exclusively invalid ``category__in=not-a-pk``.
        Then:  the mixed query returns only the matching category's row (200), and the all-invalid query
               returns zero rows (200, never failing open to return the whole table).
        """
        cat = QueryCategory.objects.create(name="cat-315")
        matched = QueryItem.objects.create(name="row-matched", created_on=date(2026, 5, 1), category=cat)
        QueryItem.objects.create(name="row-other", created_on=date(2026, 5, 2), category=None)

        mixed_resp = self.client.get(
            f"/api/model_entries/queryitem/list?category__in={cat.pk}&category__in=not-an-int"
        )
        self.assertEqual(mixed_resp.status_code, 200)
        mixed_payload = mixed_resp.json()
        mixed_rows = mixed_payload["data"] if isinstance(mixed_payload, dict) else mixed_payload
        self.assertEqual([r["id"] for r in mixed_rows], [matched.pk])

        invalid_only_resp = self.client.get(
            "/api/model_entries/queryitem/list?category__in=not-an-int"
        )
        self.assertEqual(invalid_only_resp.status_code, 200)
        invalid_payload = invalid_only_resp.json()
        invalid_rows = invalid_payload["data"] if isinstance(invalid_payload, dict) else invalid_payload
        self.assertEqual(
            invalid_rows,
            [],
            msg="When every __in value yields _CONVERSION_FAILED, the GET filter must fail closed (0 rows).",
        )
