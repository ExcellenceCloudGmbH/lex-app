"""
Cluster 10aj: the signed-in person's own name.

Intent (from docs/access-and-dashboards/permissions.md and ``lex.authentication.identity``):

    ``api/user/`` says who is signed in; without a sign-in through Keycloak it answers from the user record. The token of
    the feedback widget carries the person's id, e-mail address and name. Both name the person as the audit trail and
    the history do: first and last name, else the e-mail address, else the username.

Scenarios 10.218 - 10.219.
"""

from __future__ import annotations

import base64
import json

import pytest
from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings

pytestmark = pytest.mark.api_layer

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


class TestCluster10aj_OneNameForAPerson(TestCase):
    """``api/user/`` and the feedback widget's token, for a person signed in without Keycloak."""

    def as_each(self):
        user = User.objects.create_user(username="ada", password="pw")
        for first, last, email, username, name in PEOPLE:
            User.objects.filter(pk=user.pk).update(first_name=first, last_name=last, email=email, username=username)
            user.refresh_from_db()
            client = Client()
            client.force_login(user, backend="django.contrib.auth.backends.ModelBackend")
            yield client, user, name

    def test_10_218_the_page_is_told_the_persons_name(self) -> None:
        """
        Scenario 10.218: api/user/ from the user record
        Given: people with both names, one, only an e-mail address, or neither
        When: each asks who they are
        Then: "name" is that name, never blank; the other fields are as they were
        """
        for client, user, name in self.as_each():
            with self.subTest(name=name):
                got = client.get("/api/user/")
                self.assertEqual(got.status_code, 200, got.content)
                said = got.json()
                self.assertEqual((said["name"], said["email"], said["preferred_username"], said["given_name"]),
                                 (name, user.email, user.username, user.first_name))

    @override_settings(QUACKBACK_WIDGET_SECRET="not-a-real-one")
    def test_10_219_the_feedback_widget_is_told_the_same_name(self) -> None:
        """
        Scenario 10.219: the feedback widget's token
        Given: the same people
        When: each asks for a token
        Then: it carries the same name, with the id and the e-mail address the widget knows them by unchanged; without an
              address there is no token, as before
        """
        for client, user, name in self.as_each():
            with self.subTest(name=name):
                got = client.post("/api/quackback-widget-token")
                if not user.email:
                    self.assertEqual(got.status_code, 400)
                    continue
                body = got.json()["ssoToken"].split(".")[1]
                said = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
                self.assertEqual((said["sub"], said["email"], said["name"]), (str(user.pk), user.email, name))
