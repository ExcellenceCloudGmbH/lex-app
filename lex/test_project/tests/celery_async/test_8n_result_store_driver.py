"""The address of Celery's result store names a driver that lex-app installs.

Intent
------
With ``CELERY_ACTIVE`` on, a Celery worker opens the result store when it starts, and the web process opens it when it
hands over a task. Both use ``settings.CELERY_RESULT_BACKEND``, and Celery opens it with SQLAlchemy. SQLAlchemy chooses
a driver of its own when the address names none, and that choice changed from psycopg2 to psycopg in version 2.1. lex-app
installs psycopg2 only, so no worker started and no calculation could be handed over.

The driver is loaded here from lex-app's own settings with the packages that are installed, so a new pin of either
package that breaks this fails here. Settings are worked out once per process, from its environment, so each scenario
reads them in a fresh interpreter: as a local project does, and as a deployed instance does.

Cluster 8n -- scenarios 8.183-8.185. Type: I (8.185 on PostgreSQL only).
Covers: lex/lex_app/settings.py (``CELERY_RESULT_BACKEND``).
Run: python -m lex pytest lex/test_project/tests/celery_async/test_8n_result_store_driver.py -v
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest import skipUnless

import pytest
from django.db import connection
from django.test import SimpleTestCase, TransactionTestCase

import lex

pytestmark = pytest.mark.celery_async

#: The checkout holding the ``lex`` package, so the child imports this lex.
_CHECKOUT = Path(lex.__file__).resolve().parents[1]

#: What decides the address, and must not come from the test process: Celery reads CELERY_RESULT_BACKEND itself, before
#: any setting.
_CLEARED = (
    "CELERY_RESULT_BACKEND", "DEPLOYMENT_ENVIRONMENT", "DATABASE_DEPLOYMENT_TARGET", "DJANGO_SETTINGS_MODULE",
    "PROJECT_ROOT", "PYTHONPATH", "CELERY_ACTIVE", "C_FORCE_ROOT",
)

#: What a deployed instance is given. ``DEV`` is the environment that reports nothing to Sentry.
_DEPLOYED = {
    "DEPLOYMENT_ENVIRONMENT": "DEV", "DOMAIN_HOSTED": "localhost", "DJANGO_SECRET_KEY": "8n-only-for-this-test",
    "POSTGRES_USERNAME": "django", "POSTGRES_PASSWORD": "unused", "DATABASE_DOMAIN": "localhost",
    "DATABASE_NAME": "db_8n",
    # Named, as the settings ask for them; nothing here connects to Redis.
    "REDIS_HOST": "localhost", "REDIS_USERNAME": "unused", "REDIS_PASSWORD": "unused",
}

#: The child opens the address as Celery's database store does. ``driver`` stops before a connection is made.
_CHILD = r"""
import json, sys

import lex.bin.lex  # what every `lex` command does first: PROJECT_ROOT, settings
from celery.app.backends import by_url
from celery.backends.database.session import SessionManager
from lex.lex_app.celery import app

if sys.argv[1] == "driver":
    _, address = by_url(app.conf.result_backend, app.loader)
    said = SessionManager().get_engine(address).dialect.dbapi.__name__
else:
    app.backend.store_result("8n-task", {"total": 42}, "SUCCESS")
    said = app.AsyncResult("8n-task").get(timeout=30)
print(json.dumps(said))
"""


def _in_a_fresh_process(what: str, **environment: str):
    """What the child reports, or its error."""
    env = {key: value for key, value in os.environ.items() if key not in _CLEARED}
    env.update(environment, PYTHONPATH=_CHECKOUT.as_posix(), PROJECT_ROOT=_CHECKOUT.as_posix())
    child = subprocess.run([sys.executable, "-c", _CHILD, what], cwd=_CHECKOUT, env=env, capture_output=True, text=True,
                           timeout=180)
    if child.returncode:
        raise AssertionError(f"Celery's result store could not be opened:\n{child.stderr[-2000:]}")
    return json.loads(child.stdout.strip().splitlines()[-1])


class TestCluster08n_ResultStoreDriver(SimpleTestCase):
    """8.183-8.184."""

    # -- 8.183 ---------------------------------------------------------
    def test_08_183_a_local_project_loads_the_installed_driver(self):
        """
        Scenario 8.183: the result store's address in a local project.
        Given: no deployment environment, and the installed SQLAlchemy and PostgreSQL driver.
        When:  Celery's database store opens the address of the settings.
        Then:  psycopg2 is loaded, the driver lex-app installs.
        """
        self.assertEqual(_in_a_fresh_process("driver"), "psycopg2")

    # -- 8.184 ---------------------------------------------------------
    def test_08_184_a_deployed_instance_loads_the_installed_driver(self):
        """
        Scenario 8.184: the same on a deployed instance, whose address is put together from its environment.
        Given: the environment of a deployed instance.
        When:  Celery's database store opens the address of the settings.
        Then:  psycopg2 is loaded.
        """
        self.assertEqual(_in_a_fresh_process("driver", **_DEPLOYED), "psycopg2")


@skipUnless(connection.vendor == "postgresql", "the result store is a PostgreSQL database")
class TestCluster08n_ResultStoredAndRead(TransactionTestCase):
    """8.185."""

    def tearDown(self):
        with connection.cursor() as cursor:
            cursor.execute("DROP TABLE IF EXISTS celery_taskmeta, celery_tasksetmeta")
            cursor.execute("DROP SEQUENCE IF EXISTS task_id_sequence, taskset_id_sequence")
        super().tearDown()

    # -- 8.185 ---------------------------------------------------------
    def test_08_185_a_result_is_stored_and_read_back(self):
        """
        Scenario 8.185: a deployed instance stores the result of a task.
        Given: a deployed instance on this test's database.
        When:  Celery stores a task's result in lex-app's own address and reads it back.
        Then:  the result is the one stored, and its row is in the instance's database.
        """
        db = connection.settings_dict
        result = _in_a_fresh_process("result", **{
            **_DEPLOYED, "POSTGRES_USERNAME": db["USER"], "POSTGRES_PASSWORD": db["PASSWORD"],
            "DATABASE_DOMAIN": f"{db['HOST'] or 'localhost'}:{db['PORT'] or 5432}", "DATABASE_NAME": db["NAME"]})
        self.assertEqual(result, {"total": 42})
        with connection.cursor() as cursor:
            cursor.execute("SELECT status FROM celery_taskmeta WHERE task_id = '8n-task'")
            self.assertEqual(cursor.fetchall(), [("SUCCESS",)])
