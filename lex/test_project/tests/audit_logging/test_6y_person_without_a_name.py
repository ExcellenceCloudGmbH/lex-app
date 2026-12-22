"""
Cluster 6y: the audit trail names a person whose account has no name.

Intent (from docs/history-and-audit/audit logs.md, and the created_by / edited_by columns of LexModel):

    Whoever changes a record through lex-app is named in the trail: in created_by and edited_by, as the author of the
    audit entry, and as the user of the history row. An account need not have a first and last name. It is then named by
    its e-mail address, and by its username only without one: a sign-in through Keycloak makes the username from a hash
    of the e-mail address, which names nobody to a reader. "Initial Data Upload" is for data nobody signed in for.

Covers: lex/authentication/identity.py, lex/process_admin/utils/model_registration.py,
lex/api/views/model_entries/mixins/ModelEntryProviderMixin.py.
Scenarios 6.185 - 6.188.
"""

from __future__ import annotations

import time

import pytest
from django.contrib.auth.models import User
from django.core.files.base import ContentFile

from lex.audit_logging.models.AuditLog import AuditLog
from lex.audit_logging.models.AuditLogStatus import AuditLogStatus
from lex.core.models.CalculationModel import CalculationModel
from lex.test_project.tests._e2e_test_case import _MockContainer, E2ETestCase

from .models import ALL_MODELS, AUDIT_ATOMIC, AUDIT_FILE, AUDIT_SIMPLE, FILE_MODELS, AuditAtomicCalc, AuditFileItem, \
    AuditSimpleItem

pytestmark = pytest.mark.audit_logging

CODE = "x7Qk2bLr0mYt9VdWzA4sN1uHc8E"      # a username as the sign-in through Keycloak makes it
#: (first name, last name, e-mail address, username, how the trail names the person)
PEOPLE = (
    ("Ada", "Harbour", "ada@example.com", CODE, "Ada Harbour"),
    ("Ada", "", "ada@example.com", CODE, "Ada"),
    ("", "Harbour", "ada@example.com", CODE, "Harbour"),
    ("", "", "ada@example.com", CODE, "ada@example.com"),
    ("", "", "", CODE, CODE),
    ("", "", "", "", "Unknown User"),
)


class TestCluster06y_PersonWithoutAName(E2ETestCase):
    """A person is named in every trail, whatever their account holds."""

    e2e_models = [*ALL_MODELS, *(model for model in FILE_MODELS if model not in ALL_MODELS)]
    e2e_framework_models = [AuditLog, AuditLogStatus]
    e2e_unpatch = {"store_message", "build_cache_key", "ensure_terminal_calculation_audit"}

    def as_each(self):
        """Signs in as each person of :data:`PEOPLE` in turn: the same account with other names."""
        for first, last, email, username, name in PEOPLE:
            User.objects.filter(pk=self.user.pk).update(username=username, first_name=first, last_name=last, email=email)
            AuditLog.objects.all().delete()
            yield name

    def authors(self, action: str) -> set:
        return set(AuditLog.objects.filter(action=action).values_list("author", flat=True))

    def test_6_185_a_change_names_the_person(self) -> None:
        """
        Scenario 6.185: created and changed through the API
        Given: a signed-in person with both names, one of them, only an e-mail address, or neither
               (then a username, or not even that)
        When: they create a record and change it
        Then: created_by, edited_by and the author of both audit entries are the name, else the e-mail address, else the
              username, else "Unknown User"; never blank, never "Initial Data Upload"; and the history rows' user is that person
        """
        for name in self.as_each():
            with self.subTest(name=name):
                made = self.client.post(self.url_create(AUDIT_SIMPLE), data={"name": "New", "value": 1}, format="json")
                self.assertIn(made.status_code, (200, 201), getattr(made, "data", None))
                item = AuditSimpleItem.objects.latest("pk")
                self.assertEqual(item.created_by, name)
                changed = self.client.patch(self.url_detail(AUDIT_SIMPLE, item.pk), data={"value": 2}, format="json")
                self.assertEqual(changed.status_code, 200, getattr(changed, "data", None))
                item.refresh_from_db()
                self.assertEqual((item.value, item.created_by, item.edited_by), (2, name, name))
                self.assertEqual((self.authors("create"), self.authors("update")), ({name}, {name}))
                self.assertEqual({row.history_user_id for row in item.history.all()}, {self.user.pk})

    def test_6_186_a_calculation_names_the_person(self) -> None:
        """
        Scenario 6.186: a calculation started through the API
        Given: the same people
        When: each starts a calculation
        Then: every audit entry of the run has them as its author
        """
        for name in self.as_each():
            with self.subTest(name=name):
                calc = AuditAtomicCalc.objects.create(name="run")
                started = self.client.patch(self.url_detail(AUDIT_ATOMIC, calc.pk), data={"calculate": "true"},
                                            format="json")
                self.assertLess(started.status_code, 300, getattr(started, "data", None))
                until = time.monotonic() + 10
                while calc.is_calculated in (CalculationModel.NOT_CALCULATED, CalculationModel.IN_PROGRESS):
                    self.assertLess(time.monotonic(), until, "the calculation did not finish")
                    time.sleep(0.05)
                    calc.refresh_from_db()
                self.assertEqual(calc.is_calculated, CalculationModel.SUCCESS)
                self.assertEqual(self.authors("update"), {name})

    def test_6_187_a_download_names_the_person(self) -> None:
        """
        Scenario 6.187: a file taken out of lex-app
        Given: the same people
        When: each downloads a record's file
        Then: the audit entry of the download has them as its author
        """
        document = AuditFileItem.objects.create(name="statement")
        document.attachment.save("statement.txt", ContentFile(b"bytes"))
        self.addCleanup(document.attachment.delete, save=False)
        for name in self.as_each():
            with self.subTest(name=name):
                got = self.client.get(self._url("file-download", model_container=_MockContainer(AUDIT_FILE)),
                                      {"pk": document.pk, "field": "attachment"})
                self.assertEqual(got.status_code, 200)
                b"".join(got.streaming_content if getattr(got, "streaming", False) else ())
                self.assertEqual(self.authors("download"), {name})

    def test_6_188_a_person_to_choose_has_a_name(self) -> None:
        """
        Scenario 6.188: the words a person is chosen by, where a record refers to one
        Given: the same people
        When: lex-app renders the user
        Then: "first last - e-mail" with a name, as before; without one the e-mail address alone, or the username; never
              words that start or end with a lone dash
        """
        from lex.api.views.model_entries.mixins.ModelEntryProviderMixin import UserModelSerializer

        expected = iter(("Ada Harbour - ada@example.com", "Ada - ada@example.com", "Harbour - ada@example.com",
                         "ada@example.com", CODE, "Unknown User"))
        for name in self.as_each():
            with self.subTest(name=name):
                person = User.objects.get(pk=self.user.pk)
                self.assertEqual(UserModelSerializer(person).data["short_description"], next(expected))
