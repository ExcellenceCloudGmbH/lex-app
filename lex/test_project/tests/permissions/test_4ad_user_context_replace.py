"""UserContext immutable replacement via Python 3.13 copy.replace.

Intent: ``UserContext.with_instance`` builds per-record authorization contexts
across list/export/history scans without mutating the request's base context.
Using Python 3.13's ``copy.replace`` protocol (with ``dataclasses.replace`` on
3.12) guarantees every base field and subclass field survives replacement
automatically while updating ``keycloak_scopes`` for both live and unwrapped
historical model instances.

Cluster 4ad — scenarios 4.283–4.285. Type: U.
Covers: lex/core/models/LexModel.py.
Run: python -m lex pytest lex/test_project/tests/permissions/test_4ad_user_context_replace.py -v
"""

from __future__ import annotations

import copy
from dataclasses import FrozenInstanceError, dataclass
from types import SimpleNamespace

import pytest
from django.test import SimpleTestCase

from lex.core.models.LexModel import PermissionResult, UserContext, _copy_replace

pytestmark = pytest.mark.permissions


def _stub_instance(app_label: str, model_name: str, pk: object) -> SimpleNamespace:
    meta = SimpleNamespace(app_label=app_label)
    cls = type(model_name, (), {"_meta": meta})
    obj = cls()
    obj.pk = pk
    return obj


@dataclass(frozen=True)
class _ExtendedUserContext(UserContext):
    tenant_slug: str = "acme"


class TestCluster04ad_UserContextReplace(SimpleTestCase):
    """Cluster 4ad: UserContext.with_instance and copy.replace immutability."""

    def test_4_283_with_instance_resolves_live_and_historical_scopes_preserving_base_fields(self) -> None:
        """
        Scenario 4.283: with_instance resolves per-record and historical scopes without mutating base context.
        Given: a base UserContext carrying user identity, groups, client_roles, and UMA grants on
               both ``core.Quarter`` (record 7) and ``core.HistoricalQuarter`` (model-wide).
        When:  with_instance is called with unwrapped ``Quarter(pk=7)`` and ``original_instance=HistoricalQuarter(pk=99)``.
        Then:  the returned context carries the union of matching scopes, preserves every other field
               from the base context, and leaves the base context's empty keycloak_scopes untouched.
        """
        sentinel_user = SimpleNamespace(username="alice")
        perms = (
            {"rsname": "core.Quarter", "resource_set_id": "7", "scopes": ["view", "edit"]},
            {"rsname": "core.Quarter", "resource_set_id": "8", "scopes": ["delete"]},
            {"rsname": "core.HistoricalQuarter", "resource_set_id": None, "scopes": ["history"]},
        )
        base_ctx = UserContext(
            user=sentinel_user,
            email="alice@example.com",
            is_authenticated=True,
            is_superuser=False,
            groups={"analysts"},
            keycloak_scopes=set(),
            user_permissions=perms,
            client_roles=frozenset({"auditor"}),
        )

        quarter = _stub_instance("core", "Quarter", 7)
        hist_quarter = _stub_instance("core", "HistoricalQuarter", 99)

        resolved = base_ctx.with_instance(None, quarter, original_instance=hist_quarter)

        self.assertEqual(
            resolved.keycloak_scopes,
            {"view", "edit", "history"},
            msg="with_instance must include matching record scopes and original historical resource scopes.",
        )
        self.assertEqual(
            base_ctx.keycloak_scopes,
            set(),
            msg="Base UserContext must remain untouched across per-row with_instance calls.",
        )
        self.assertIs(resolved.user, sentinel_user)
        self.assertEqual(resolved.email, "alice@example.com")
        self.assertTrue(resolved.is_authenticated)
        self.assertFalse(resolved.is_superuser)
        self.assertEqual(resolved.groups, {"analysts"})
        self.assertEqual(resolved.user_permissions, perms)
        self.assertEqual(resolved.client_roles, frozenset({"auditor"}))

    def test_4_284_with_instance_preserves_user_context_subclass_and_extra_fields(self) -> None:
        """
        Scenario 4.284: with_instance preserves subclass identity and subclass fields via copy.replace.
        Given: a frozen UserContext subclass adding ``tenant_slug``.
        When:  with_instance resolves scopes for a target record.
        Then:  the returned object is still an instance of the subclass with ``tenant_slug`` intact.
        """
        sub_ctx = _ExtendedUserContext(
            user=None,
            email="ops@example.com",
            is_authenticated=True,
            is_superuser=False,
            groups={"ops"},
            keycloak_scopes=set(),
            user_permissions=({"rsname": "core.Deal", "resource_set_id": None, "scopes": ["read"]},),
            client_roles=frozenset({"reader"}),
            tenant_slug="nordic-unit",
        )
        deal = _stub_instance("core", "Deal", 1)

        resolved = sub_ctx.with_instance(None, deal)

        self.assertIsInstance(
            resolved,
            _ExtendedUserContext,
            msg="copy.replace must preserve the concrete UserContext subclass rather than downcasting.",
        )
        self.assertEqual(resolved.tenant_slug, "nordic-unit")
        self.assertEqual(resolved.keycloak_scopes, {"read"})

    def test_4_285_copy_replace_protocol_and_frozen_immutability_on_permission_types(self) -> None:
        """
        Scenario 4.285: UserContext and PermissionResult support immutable replacement and reject mutation.
        Given: frozen UserContext and PermissionResult instances.
        When:  _copy_replace (and stdlib copy.replace when present on Python 3.13+) updates fields,
               and direct attribute assignment is attempted.
        Then:  replacement yields an updated copy without mutating the original, and direct mutation
               raises FrozenInstanceError.
        """
        ctx = UserContext.anonymous()
        elevated = _copy_replace(ctx, is_authenticated=True, email="svc@example.com")
        self.assertFalse(ctx.is_authenticated)
        self.assertTrue(elevated.is_authenticated)
        self.assertEqual(elevated.email, "svc@example.com")

        res = PermissionResult.allow_fields(["name", "status"], reason="initial")
        updated_res = _copy_replace(res, reason="refined")
        self.assertEqual(res.reason, "initial")
        self.assertEqual(updated_res.reason, "refined")
        self.assertEqual(updated_res.fields, {"name", "status"})

        if hasattr(copy, "replace"):
            via_stdlib = copy.replace(elevated, is_superuser=True)
            self.assertTrue(via_stdlib.is_superuser)

        with self.assertRaises(FrozenInstanceError):
            elevated.email = "tampered@example.com"  # type: ignore[misc]
