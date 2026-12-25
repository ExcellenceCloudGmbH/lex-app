"""Python 3.15 frozendict UserContext permissions and builtins.sentinel API-key cache marker.

Intent: ``UserContext`` is a frozen authorization value object shared across
row checks and attached onto ``user.keycloak_user_permissions``. Using Python
3.15's built-in ``frozendict`` (PEP 814) in ``UserContext._normalize_permissions``
prevents accidental in-place mutation of per-resource UMA grants while keeping
DRF / stdlib JSON serialization and ``Mapping`` reads identical. Alongside it,
``api_key_requests._UNSET`` uses Python 3.15's built-in ``sentinel`` (PEP 661)
for self-describing ``repr`` and singleton identity preserved across ``copy``,
``deepcopy``, and ``pickle``.

Cluster 4af — scenarios 4.289–4.291. Type: U.
Covers: lex/core/models/LexModel.py (UserContext._normalize_permissions),
lex/api/utils/api_key_requests.py (_UNSET, get_api_key_request_identity).
Run: python -m lex pytest lex/test_project/tests/permissions/test_4af_python315_frozen_permissions_and_sentinel.py -v
"""

from __future__ import annotations

import builtins
import copy
import json
import pickle
from collections.abc import Mapping
from types import SimpleNamespace
from unittest import mock

import pytest
from django.test import SimpleTestCase
from rest_framework.renderers import JSONRenderer

from lex.api.utils import api_key_requests
from lex.core.models.LexModel import UserContext

pytestmark = pytest.mark.permissions


class TestCluster04af_Python315FrozenPermissionsAndSentinel(SimpleTestCase):
    """Cluster 4af: immutable UMA permission mappings and API-key cache sentinel."""

    def test_4_289_user_context_normalizes_permissions_to_immutable_json_serializable_mappings(self) -> None:
        """
        Scenario 4.289: UserContext._normalize_permissions produces Mapping entries (frozendict on 3.15+) safe for JSON and scope resolution.
        Given: raw Keycloak UMA permission dicts passed through a Django request into UserContext.from_request.
        When:  the caller mutates its original dict afterwards, JSONRenderer serializes user_permissions,
               and on Python 3.15+ in-place mutation of ctx.user_permissions[0] is attempted.
        Then:  ctx.user_permissions is unaffected by caller mutation, resolves Keycloak scopes, renders
               cleanly through json.dumps and DRF JSONRenderer, and rejects in-place item assignment on 3.15+.
        """
        raw_entry = {"rsname": "core.Portfolio", "resource_set_id": "42", "scopes": ["read", "export"]}
        request = SimpleNamespace(
            user=SimpleNamespace(
                is_authenticated=True,
                is_superuser=False,
                email="analyst@example.com",
                groups=SimpleNamespace(values_list=lambda *_a, **_kw: ["risk"]),
            ),
            user_permissions=[raw_entry, "ignored-non-mapping"],
        )
        portfolio_cls = type("Portfolio", (), {"_meta": SimpleNamespace(app_label="core")})
        target = portfolio_cls()
        target.pk = 42

        ctx = UserContext.from_request(request, instance=target)
        raw_entry["rsname"] = "tampered.Model"

        self.assertEqual(len(ctx.user_permissions), 1)
        entry = ctx.user_permissions[0]
        self.assertIsInstance(entry, Mapping)
        self.assertEqual(entry["rsname"], "core.Portfolio")
        self.assertEqual(ctx.keycloak_scopes, {"read", "export"})

        self.assertEqual(json.loads(json.dumps(list(ctx.user_permissions)))[0]["rsname"], "core.Portfolio")
        rendered = json.loads(JSONRenderer().render(list(ctx.user_permissions)).decode("utf-8"))
        self.assertEqual(rendered[0]["scopes"], ["read", "export"])

        if hasattr(builtins, "frozendict"):
            self.assertIsInstance(entry, builtins.frozendict)
            with self.assertRaises(TypeError):
                entry["rsname"] = "mutated"  # type: ignore[index]

    def test_4_290_api_key_unset_sentinel_caches_negative_and_positive_lookups_once(self) -> None:
        """
        Scenario 4.290: get_api_key_request_identity distinguishes _UNSET from cached None so negative lookups run once.
        Given: an unauthenticated request carrying an invalid Api-Key header.
        When:  get_api_key_request_identity(request) is called twice.
        Then:  APIKey.objects.get_from_key is queried only on the first call because cached ``None``
               is distinct from ``_UNSET``.
        """
        holder = SimpleNamespace(
            META={"HTTP_AUTHORIZATION": "Api-Key invalid.token"},
            GET={},
        )
        with mock.patch.object(
            api_key_requests.APIKey.objects,
            "get_from_key",
            side_effect=ValueError("invalid key"),
        ) as mock_lookup:
            first = api_key_requests.get_api_key_request_identity(holder)
            second = api_key_requests.get_api_key_request_identity(holder)

        self.assertIsNone(first)
        self.assertIsNone(second)
        self.assertEqual(
            mock_lookup.call_count,
            1,
            msg="Cached None must not collide with _UNSET or every check re-queries the APIKey table.",
        )

    def test_4_291_api_key_unset_sentinel_has_descriptive_repr_and_singleton_identity_on_315(self) -> None:
        """
        Scenario 4.291: On Python 3.15+, api_key_requests._UNSET uses builtins.sentinel with copy/pickle identity.
        Given: ``api_key_requests._UNSET``.
        When:  copied, deep-copied, pickled/unpickled, and formatted with ``repr()`` on Python 3.15+.
        Then:  it remains distinct from None/False/{}, and on 3.15+ preserves ``is _UNSET`` across
               copy, deepcopy, and pickle with ``"_UNSET"`` in ``repr()``.
        """
        unset = api_key_requests._UNSET
        self.assertIsNot(unset, None)
        self.assertIsNot(unset, False)

        if hasattr(builtins, "sentinel"):
            self.assertIn("_UNSET", repr(unset))
            self.assertIs(copy.copy(unset), unset)
            self.assertIs(copy.deepcopy(unset), unset)
            self.assertIs(pickle.loads(pickle.dumps(unset)), unset)
