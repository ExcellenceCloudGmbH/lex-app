"""PEP 649 deferred-annotation safety in UserPermission and signature_utils (Python 3.14+).

Intent: Downstream Lex applications declare ``ModificationRestriction`` hooks
(`can_be_modified`, `can_be_deleted`) with type annotations referencing models
or ``TYPE_CHECKING``-only symbols. On Python 3.14+, PEP 649 defers those
annotations at class creation without ``from __future__ import annotations``,
causing bare ``inspect.signature(...)`` to raise ``NameError`` at request time.
``UserPermission.has_object_permission`` uses ``safe_signature``
(``annotationlib.Format.FORWARDREF`` on Python 3.14+) so optional
``request_data`` parameters are detected cleanly without crashing requests.

Cluster 4ae — scenarios 4.286–4.288. Type: U.
Covers: lex/api/views/permissions/UserPermission.py,
lex/utilities/utils/signature_utils.py.
Run: python -m lex pytest lex/test_project/tests/permissions/test_4ae_pep649_permission_signatures.py -v
"""

from __future__ import annotations

import functools
import inspect
import sys
from types import SimpleNamespace

import pytest
from django.test import SimpleTestCase

from lex.api.views.permissions.UserPermission import UserPermission
from lex.utilities.utils.signature_utils import safe_signature

pytestmark = pytest.mark.permissions


def _exec_pep649(code: str, symbol: str):
    ns: dict[str, object] = {}
    prefix = "" if sys.version_info >= (3, 14) else "from __future__ import annotations\n"
    code_obj = compile(prefix + code, "<pep649_4ae>", "exec", dont_inherit=True)
    exec(code_obj, ns)
    return ns[symbol]


class TestCluster04ae_PEP649PermissionSignatures(SimpleTestCase):
    """Cluster 4ae: PEP 649 forward-ref signature inspection in UserPermission."""

    def test_4_286_has_object_permission_modify_handles_pep649_forward_annotations(self) -> None:
        """
        Scenario 4.286: PATCH/PUT object permission checks survive PEP 649 unimported annotations.
        Given: ModificationRestriction classes whose ``can_be_modified`` methods annotate parameters
               with unimported forward-reference types (both 4-arg ``request_data`` and 3-arg forms).
        When:  UserPermission().has_object_permission(request, view, obj) runs for PATCH.
        Then:  no NameError is raised; the 4-arg hook receives ``request.data`` and the 3-arg hook
               is called without ``request.data``.
        """
        RestrictionWithData = _exec_pep649(
            "class RestrictionWithData:\n"
            "    def __init__(self):\n"
            "        self.calls = []\n"
            "    def can_be_modified(self, obj: UnimportedDeal, user: UnimportedUser, violations: list[str], request_data: UnimportedPayload) -> UnimportedBool:\n"
            "        self.calls.append((obj, user, list(violations), request_data))\n"
            "        return request_data.get('approved') is True\n",
            "RestrictionWithData",
        )
        RestrictionThreeArg = _exec_pep649(
            "class RestrictionThreeArg:\n"
            "    def __init__(self):\n"
            "        self.calls = []\n"
            "    def can_be_modified(self, obj: UnimportedDeal, user: UnimportedUser, violations: list[str]) -> UnimportedBool:\n"
            "        self.calls.append((obj, user))\n"
            "        return True\n",
            "RestrictionThreeArg",
        )

        perm = UserPermission()
        user = SimpleNamespace(username="editor")
        obj = "deal-row"

        r_with_data = RestrictionWithData()
        view_with_data = SimpleNamespace(
            kwargs={"model_container": SimpleNamespace(get_modification_restriction=lambda: r_with_data)},
            post_as_read=False,
        )
        req_allow = SimpleNamespace(method="PATCH", user=user, data={"approved": True})
        self.assertTrue(perm.has_object_permission(req_allow, view_with_data, obj))
        self.assertEqual(r_with_data.calls, [(obj, user, [], {"approved": True})])

        r_three = RestrictionThreeArg()
        view_three = SimpleNamespace(
            kwargs={"model_container": SimpleNamespace(get_modification_restriction=lambda: r_three)},
            post_as_read=False,
        )
        self.assertTrue(perm.has_object_permission(req_allow, view_three, obj))
        self.assertEqual(r_three.calls, [(obj, user)])

    def test_4_287_has_object_permission_delete_handles_pep649_forward_annotations(self) -> None:
        """
        Scenario 4.287: DELETE object permission checks survive PEP 649 unimported annotations.
        Given: a ModificationRestriction whose ``can_be_deleted`` annotates parameters with
               unimported forward references and appends a violation reason when denying.
        When:  UserPermission().has_object_permission(request, view, obj) runs for DELETE.
        Then:  no NameError is raised, ``request.data`` is passed when declared, and denials
               populate ``perm.message`` with the recorded violation.
        """
        DeleteRestriction = _exec_pep649(
            "class DeleteRestriction:\n"
            "    def can_be_deleted(self, obj: MissingModel, user: MissingUser, violations: list[str], request_data: MissingDeleteBody) -> bool:\n"
            "        if not request_data.get('confirm'):\n"
            "            violations.append('confirmation required')\n"
            "            return False\n"
            "        return True\n",
            "DeleteRestriction",
        )
        perm = UserPermission()
        restriction = DeleteRestriction()
        view = SimpleNamespace(
            kwargs={"model_container": SimpleNamespace(get_modification_restriction=lambda: restriction)},
            post_as_read=False,
        )
        deny_req = SimpleNamespace(method="DELETE", user=SimpleNamespace(), data={"confirm": False})
        self.assertFalse(perm.has_object_permission(deny_req, view, SimpleNamespace()))
        self.assertIn("confirmation required", perm.message or "")

        allow_req = SimpleNamespace(method="DELETE", user=SimpleNamespace(), data={"confirm": True})
        self.assertTrue(perm.has_object_permission(allow_req, view, SimpleNamespace()))

    def test_4_288_safe_signature_preserves_parameters_defaults_and_follow_wrapped(self) -> None:
        """
        Scenario 4.288: safe_signature preserves parameter metadata and follow_wrapped semantics.
        Given: a PEP 649 function with unresolved annotations wrapped by functools.wraps.
        When:  safe_signature is called with follow_wrapped=True and follow_wrapped=False (and on
               Python 3.14+, contrasted against raw inspect.signature raising NameError).
        Then:  follow_wrapped=True sees the inner parameters + defaults, follow_wrapped=False sees
               (*args, **kwargs), and on Python 3.14+ unresolved annotations become ForwardRefs.
        """
        inner = _exec_pep649(
            "def inner(record: UndefinedRecord, limit: int = 25) -> UndefinedResult:\n"
            "    return record\n",
            "inner",
        )

        @functools.wraps(inner)
        def outer(*args, **kwargs):
            return inner(*args, **kwargs)

        if sys.version_info >= (3, 14):
            with self.assertRaises(NameError):
                inspect.signature(inner)

        unwrapped_sig = safe_signature(outer, follow_wrapped=True)
        self.assertEqual(list(unwrapped_sig.parameters), ["record", "limit"])
        self.assertEqual(unwrapped_sig.parameters["limit"].default, 25)

        wrapper_sig = safe_signature(outer, follow_wrapped=False)
        self.assertEqual(list(wrapper_sig.parameters), ["args", "kwargs"])
