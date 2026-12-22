"""
Cluster 5q: the history names a person as every other place does.

Intent (from docs/history-and-audit/history.md, "Who changed what?"):

    Each version of a record says who made it. One person has one name in lex-app: first and last name, else the e-mail
    address, else the username -- last, because a sign-in through Keycloak makes it from a hash of the address.

Covers: lex/api/views/model_entries/History.py, lex/authentication/identity.py.
Scenarios 5.135 - 5.136.
"""

from __future__ import annotations

import pytest
from django.contrib.auth.models import User

from lex.test_project.tests._e2e_test_case import E2ETestCase

from .models import ALL_MODELS, HIST_SIMPLE, HistSimpleItem

pytestmark = pytest.mark.history

CODE = "x7Qk2bLr0mYt9VdWzA4sN1uHc8E"      # a username as the sign-in through Keycloak makes it
#: (first name, last name, e-mail address, username, the person's name)
PEOPLE = (
    ("Ada", "Harbour", "ada@example.com", CODE, "Ada Harbour"),
    ("Ada", "", "ada@example.com", CODE, "Ada"),
    ("", "Harbour", "ada@example.com", CODE, "Harbour"),
    ("", "", "ada@example.com", CODE, "ada@example.com"),
    ("", "", "", CODE, CODE),
    ("", "", "", "", "Unknown User"),
)


class TestCluster05q_WhoChangedIt(E2ETestCase):
    """``user`` of a history entry, through the API."""

    e2e_models = ALL_MODELS

    def test_5_135_each_version_names_who_made_it(self) -> None:
        """
        Scenario 5.135: the person's name in the history
        Given: a record changed by a signed-in person with both names, one, only an e-mail address, or neither
        When: its history is read
        Then: the version's user has the person's id and that name, never blank
        """
        for first, last, email, username, name in PEOPLE:
            User.objects.filter(pk=self.user.pk).update(first_name=first, last_name=last, email=email, username=username)
            with self.subTest(name=name):
                made = self.client.post(self.url_create(HIST_SIMPLE), data={"name": "Pier", "value": 1}, format="json")
                self.assertIn(made.status_code, (200, 201), getattr(made, "data", None))
                got = self.client.get(self.url_history(HIST_SIMPLE, HistSimpleItem.objects.latest("pk").pk))
                self.assertEqual(got.status_code, 200)
                self.assertEqual([entry["user"] for entry in got.data],
                                 [{"id": self.user.pk, "email": email, "name": name}])

    def test_5_136_a_change_by_an_api_key_names_no_person(self) -> None:
        """
        Scenario 5.136: a change no person made
        Given: a record created by a caller with an API key
        When: its history is read
        Then: the version has no user, and created_by names the technical user, as before
        """
        self.authenticate_as_api_key(name="Technical User")
        made = self.client.post(self.url_create(HIST_SIMPLE), data={"name": "Pier", "value": 1}, format="json")
        self.assertIn(made.status_code, (200, 201), getattr(made, "data", None))
        item = HistSimpleItem.objects.latest("pk")
        got = self.client.get(self.url_history(HIST_SIMPLE, item.pk))
        self.assertEqual((got.status_code, [entry["user"] for entry in got.data]), (200, [None]))
        self.assertEqual(item.created_by, "Technical User")
