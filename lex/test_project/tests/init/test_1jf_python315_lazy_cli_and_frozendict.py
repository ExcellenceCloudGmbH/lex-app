"""Python 3.15 support — PEP 810 lazy CLI imports, PEP 814 frozendict RegisteredJob.kwargs, and packaging/CI matrices.

Intent: Adopt Python 3.15's built-in VM and type-system capabilities while
retaining identical runtime semantics on Python 3.12, 3.13, and 3.14:
  1. ``lex/bin/lex.py`` declares PEP 810 ``__lazy_modules__`` so CPython 3.15's
     VM defers loading ``uvicorn`` and unused OS helpers during lightweight CLI
     invocations (`lex --version`, `lex --help`, `lex pytest`, `lex init`) while
     keeping ``lex.ws_header_limits`` eager ahead of every import.
  2. ``RegisteredJob.kwargs`` uses Python 3.15's built-in ``frozendict`` (PEP 814)
     so frozen ``@lex_job`` registry entries cannot have their keyword-argument
     mapping mutated in place after registration, while remaining ``Mapping``
     instances, ``==``-equal to ``dict``, JSON-serializable, and compatible with
     ``sync_code_jobs()``.
  3. Packaging metadata and CI workflows declare and test Python 3.12–3.15.

Cluster 1jf — scenarios 1.2191–1.2195. Type: U + I (1.2194).
Covers: lex/bin/lex.py, lex/scheduling/registry.py, pyproject.toml,
.github/workflows/scripts_tests.yml, .github/workflows/wheel_migrations.yml.
Run: python -m lex pytest lex/test_project/tests/init/test_1jf_python315_lazy_cli_and_frozendict.py -v
"""

from __future__ import annotations

import builtins
import json
import os
import subprocess
import sys
import tomllib
from collections.abc import Mapping
from pathlib import Path

import pytest
import yaml
from django.test import SimpleTestCase, TestCase

from lex.bin import lex as lex_cli
from lex.scheduling import registry as job_registry
from lex.scheduling.models import ScheduledJob

pytestmark = pytest.mark.init

REPO_ROOT = Path(__file__).resolve().parents[4]


class TestCluster1jf_Python315LazyCliAndFrozenJobKwargs(SimpleTestCase):
    """Cluster 1jf: PEP 810 lazy CLI imports, PEP 814 RegisteredJob.kwargs, and 3.15 metadata."""

    def test_1_2191_cli_declares_pep810_lazy_uvicorn_while_keeping_ws_header_limits_eager(self) -> None:
        """
        Scenario 1.2191: Importing lex.bin.lex keeps ws_header_limits eager and defers uvicorn on Python 3.15+.
        Given: a fresh Python subprocess importing ``lex.bin.lex`` without invoking ``lex streamlit``.
        When:  ``sys.modules``, ``sys.lazy_modules`` (on 3.15+), and ``WEBSOCKETS_MAX_LINE_LENGTH`` are inspected.
        Then:  ``lex.ws_header_limits`` has already set ``WEBSOCKETS_MAX_LINE_LENGTH``, ``__lazy_modules__``
               names ``uvicorn``, and on Python 3.15+ ``uvicorn`` remains unloaded until accessed.
        """
        self.assertIn("uvicorn", lex_cli.__lazy_modules__)

        probe_code = (
            "import json, os, sys\n"
            "os.environ.pop('WEBSOCKETS_MAX_LINE_LENGTH', None)\n"
            "import lex.bin.lex as cli\n"
            "lazy_mods = list(getattr(sys, 'lazy_modules', ()))\n"
            "before_loaded = 'uvicorn' in sys.modules\n"
            "_ = cli.uvicorn.Config\n"
            "after_loaded = 'uvicorn' in sys.modules\n"
            "print(json.dumps({\n"
            "    'ws_limit': os.environ.get('WEBSOCKETS_MAX_LINE_LENGTH'),\n"
            "    'before_loaded': before_loaded,\n"
            "    'in_lazy_modules': 'uvicorn' in lazy_mods,\n"
            "    'after_loaded': after_loaded,\n"
            "}))\n"
        )
        env = dict(os.environ)
        env["PYTHONPATH"] = str(REPO_ROOT) + (
            os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
        )
        raw = subprocess.check_output([sys.executable, "-c", probe_code], env=env, text=True)
        payload = json.loads(raw.strip().splitlines()[-1])

        self.assertEqual(
            payload["ws_limit"],
            "65536",
            msg="lex.ws_header_limits must still execute eagerly before any command runs.",
        )
        self.assertTrue(payload["after_loaded"], msg="Accessing cli.uvicorn.Config must materialise uvicorn.")
        if sys.version_info >= (3, 15):
            self.assertFalse(
                payload["before_loaded"],
                msg="On Python 3.15+, PEP 810 __lazy_modules__ must keep uvicorn out of sys.modules until needed.",
            )
            self.assertTrue(payload["in_lazy_modules"])

    def test_1_2192_registered_job_kwargs_uses_frozendict_on_315_and_preserves_mapping_contract(self) -> None:
        """
        Scenario 1.2192: RegisteredJob.kwargs is a Mapping, JSON-serializable, and immutable on Python 3.15+.
        Given: a function registered via ``@lex_job`` with ``kwargs={"days": 30, "notify": True}``,
               plus a direct ``RegisteredJob(...)`` instantiation mutating the caller's source dict afterwards.
        When:  ``job.kwargs`` is inspected, serialized with ``json.dumps``, and mutated on Python 3.15+.
        Then:  mutating the caller's input dict never leaks into ``job.kwargs``; ``job.kwargs`` equals
               the dict and serializes to JSON; and on Python 3.15+ item assignment raises ``TypeError``.
        """
        job_name = "test_1jf_purge_exports"
        self.addCleanup(job_registry.unregister, job_name)

        caller_dict = {"days": 30, "notify": True}

        @job_registry.lex_job(job_name, schedule="0 3 * * *", kwargs=caller_dict)
        def _purge(days: int = 30, notify: bool = False) -> int:
            return days

        caller_dict["days"] = 999
        registered = job_registry.get_job(job_name)
        self.assertIsNotNone(registered)
        assert registered is not None

        self.assertIsInstance(registered.kwargs, Mapping)
        self.assertEqual(registered.kwargs, {"days": 30, "notify": True})
        self.assertEqual(json.loads(json.dumps(registered.kwargs)), {"days": 30, "notify": True})

        if hasattr(builtins, "frozendict"):
            self.assertIsInstance(registered.kwargs, builtins.frozendict)
            with self.assertRaises(TypeError):
                registered.kwargs["days"] = 1  # type: ignore[index]

    def test_1_2193_direct_registered_job_construction_normalises_none_or_dict_kwargs(self) -> None:
        """
        Scenario 1.2193: Direct RegisteredJob construction normalises kwargs cleanly.
        Given: RegisteredJob instances built with default kwargs and explicit dict kwargs.
        When:  their kwargs attributes are inspected.
        Then:  default kwargs is an empty Mapping and explicit kwargs copies into an immutable mapping on 3.15+.
        """
        empty_job = job_registry.RegisteredJob(name="j1", func=lambda: None)
        self.assertEqual(empty_job.kwargs, {})

        explicit_src = {"batch_size": 500}
        explicit_job = job_registry.RegisteredJob(name="j2", func=lambda: None, kwargs=explicit_src)
        explicit_src["batch_size"] = 1
        self.assertEqual(explicit_job.kwargs, {"batch_size": 500})
        if hasattr(builtins, "frozendict"):
            self.assertIsInstance(empty_job.kwargs, builtins.frozendict)
            self.assertIsInstance(explicit_job.kwargs, builtins.frozendict)

    def test_1_2195_packaging_and_ci_workflows_declare_python_312_through_315(self) -> None:
        """
        Scenario 1.2195: Packaging metadata and CI workflows include Python 3.12, 3.13, 3.14, and 3.15.
        Given: pyproject.toml, .github/workflows/scripts_tests.yml, and .github/workflows/wheel_migrations.yml.
        When:  their metadata and job matrices are parsed.
        Then:  all four Python versions (3.12–3.15) are present in requires-python, classifiers, and CI matrices.
        """
        from packaging.specifiers import SpecifierSet

        pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        project = pyproject["project"]
        spec = SpecifierSet(project["requires-python"])
        for ver in ("3.12.0", "3.13.0", "3.14.0", "3.15.0"):
            self.assertIn(ver, spec, msg=f"Python {ver} must satisfy requires-python.")

        classifiers = set(project.get("classifiers", []))
        for ver in ("3.12", "3.13", "3.14", "3.15"):
            self.assertIn(f"Programming Language :: Python :: {ver}", classifiers)

        for wf_name, job_name in (
            ("scripts_tests.yml", "pytest"),
            ("wheel_migrations.yml", "wheel-migrations"),
        ):
            wf = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / wf_name).read_text(encoding="utf-8"))
            versions = [str(v) for v in wf["jobs"][job_name]["strategy"]["matrix"]["python-version"]]
            for ver in ("3.12", "3.13", "3.14", "3.15"):
                self.assertIn(ver, versions, msg=f"{wf_name} must test Python {ver}.")


class TestCluster1jf_SyncCodeJobsWithFrozenKwargs(TestCase):
    """Cluster 1jf (1.2194): sync_code_jobs persists RegisteredJob.kwargs cleanly to ScheduledJob."""

    def test_1_2194_sync_code_jobs_persists_and_updates_frozen_kwargs_in_database(self) -> None:
        """
        Scenario 1.2194: sync_code_jobs writes RegisteredJob.kwargs to ScheduledJob.kwargs JSONField without drift.
        Given: a code-declared @lex_job carrying kwargs={"retention_days": 14}.
        When:  sync_code_jobs() runs twice in a row.
        Then:  the first run creates the ScheduledJob row with kwargs={"retention_days": 14}, and the
               second run detects zero spurious updates (frozendict == dict equality holds).
        """
        job_name = "test_1jf_sync_db_job"
        self.addCleanup(job_registry.unregister, job_name)

        @job_registry.lex_job(job_name, schedule="15 4 * * *", kwargs={"retention_days": 14})
        def _cleanup(retention_days: int = 14) -> None:
            return None

        first_report = job_registry.sync_code_jobs()
        self.assertIn(job_name, first_report.created)

        row = ScheduledJob.objects.get(name=job_name)
        self.assertEqual(row.kwargs, {"retention_days": 14})

        second_report = job_registry.sync_code_jobs()
        self.assertNotIn(
            job_name,
            second_report.updated,
            msg="Unchanged frozendict kwargs must compare equal to the JSONField dict without rewriting the row.",
        )
