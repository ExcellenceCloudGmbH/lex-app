"""Python 3.13 runtime support — SQLite hygiene, Queue.shutdown, file MIME types, thread-safe singletons, and asyncio.EventLoop.

Intent: Ensure lex-app's CLI, AI setup, test-report asset pipeline, and singleton
machinery run cleanly on Python 3.13 while preserving full Python 3.12 compatibility:
  1. SQLite state bootstrapping deterministically closes database handles (no
     Python 3.13+ ``ResourceWarning: unclosed database``).
  2. MCP stdio probing drains buffered output and terminates immediately on EOF
     via Python 3.13's ``queue.Queue.shutdown()`` without hanging until deadline.
  3. Report data-URI encoding resolves MIME types for filesystem paths containing
     ``#`` or ``?`` via ``mimetypes.guess_file_type`` rather than URI parsing.
  4. ``@LexSingleton`` synchronises concurrent construction (safe for multi-threaded
     and free-threaded Python 3.13+ builds) while preserving re-entrancy and pickling.
  5. ``lex.bin.lex._new_stdlib_event_loop`` constructs a native stdlib event loop
     directly via ``asyncio.EventLoop`` on Python 3.13+.
  6. Packaging metadata and CI workflows declare and test Python 3.12 and 3.13.

Cluster 1jd — scenarios 1.2180–1.2185. Type: U.
Covers: lex/tools/setup_with_ai.py, lex/tools/test_groups.py,
lex/utilities/decorators/singleton.py, lex/bin/lex.py, pyproject.toml,
.github/workflows/scripts_tests.yml, .github/workflows/wheel_migrations.yml.
Run: python -m lex pytest lex/test_project/tests/init/test_1jd_python313_runtime_support.py -v
"""

from __future__ import annotations

import asyncio
import base64
import gc
import pickle
import sqlite3
import sys
import tempfile
import textwrap
import threading
import time
import tomllib
import warnings
from pathlib import Path
from unittest import mock

import pytest
import yaml
from django.test import SimpleTestCase

from lex.bin import lex as lex_cli
from lex.tools import setup_with_ai, test_groups
from lex.utilities.decorators.singleton import LexSingleton

pytestmark = pytest.mark.init

REPO_ROOT = Path(__file__).resolve().parents[4]


@LexSingleton
class _PicklableCounterSingleton:
    """Module-level singleton fixture so ``pickle`` can resolve its qualname."""

    def __init__(self, label: str = "default") -> None:
        self.label = label


class TestCluster1jd_Python313RuntimeSupport(SimpleTestCase):
    """Cluster 1jd: Python 3.13 stdlib features and runtime compatibility."""

    def setUp(self) -> None:
        _PicklableCounterSingleton._singleton_instance = None
        _PicklableCounterSingleton._singleton_initialized = False
        self.addCleanup(self._reset_picklable_singleton)

    @staticmethod
    def _reset_picklable_singleton() -> None:
        _PicklableCounterSingleton._singleton_instance = None
        _PicklableCounterSingleton._singleton_initialized = False

    def test_1_2180_copilot_sqlite_bootstrap_closes_connection_without_resource_warning(self) -> None:
        """
        Scenario 1.2180: GitHub Copilot SQLite bootstrap commits and closes its connection cleanly.
        Given: a SetupWithAIMCPProbeResult and a temporary state database path.
        When:  bootstrap_github_copilot_mcp_server_for_pycharm runs (both happy path and write error)
               and garbage collection is forced under ResourceWarning capture.
        Then:  committed rows persist on success, failed writes raise SetupWithAIError without partial
               state, and zero unclosed-database ResourceWarnings are emitted.
        """
        probe = setup_with_ai.SetupWithAIMCPProbeResult(
            server_name="lex-mcp-local",
            server_version="1.2.3",
            tool_count=1,
            prompt_count=0,
            resource_count=0,
            resource_template_count=0,
            tools=({"name": "ping", "description": "health"},),
        )

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "copilot" / "state.sqlite3"
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always", ResourceWarning)
                returned_path = setup_with_ai.bootstrap_github_copilot_mcp_server_for_pycharm(
                    probe,
                    state_db_path=db_path,
                )
                gc.collect()

            resource_warnings = [
                w for w in caught if issubclass(w.category, ResourceWarning)
            ]
            self.assertEqual(
                resource_warnings,
                [],
                msg=f"SQLite bootstrap must close its connection deterministically; got {resource_warnings!r}",
            )
            self.assertEqual(returned_path, db_path.resolve())

            conn = sqlite3.connect(db_path)
            try:
                rows = dict(conn.execute("SELECT key, value FROM state").fetchall())
            finally:
                conn.close()
            self.assertIn(
                setup_with_ai.GITHUB_COPILOT_MCP_SERVERS_CACHE_KEY,
                rows,
                msg="Committed MCP server cache row must be readable after bootstrap closes the DB.",
            )

            # Error path: a failing write rolls back and still closes without ResourceWarning.
            with warnings.catch_warnings(record=True) as err_caught:
                warnings.simplefilter("always", ResourceWarning)
                with mock.patch.object(
                    setup_with_ai,
                    "_write_github_copilot_state_value",
                    side_effect=sqlite3.OperationalError("simulated disk error"),
                ):
                    with self.assertRaises(setup_with_ai.SetupWithAIError):
                        setup_with_ai.bootstrap_github_copilot_mcp_server_for_pycharm(
                            probe,
                            state_db_path=db_path,
                        )
                gc.collect()

            err_resource_warnings = [
                w for w in err_caught if issubclass(w.category, ResourceWarning)
            ]
            self.assertEqual(
                err_resource_warnings,
                [],
                msg="Failed SQLite bootstrap must still close its connection without ResourceWarning.",
            )

    def test_1_2181_mcp_stdio_probe_drains_and_unblocks_immediately_on_eof(self) -> None:
        """
        Scenario 1.2181: MCP stdio probe drains buffered responses and exits immediately on subprocess EOF.
        Given: (a) a stub MCP wrapper script that answers initialize + inventory requests and exits,
               and (b) a crashing wrapper script that answers initialize then closes stdout on tools/list.
        When:  probe_lex_mcp_local_server runs with a generous 15s startup_timeout_seconds.
        Then:  (a) returns the full inventory cleanly, and (b) raises SetupWithAIError in well under
               the 15s timeout while preserving the diagnostic output emitted before EOF.
        """
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            good_script = tmp_dir / "good_mcp.py"
            good_script.write_text(
                textwrap.dedent(
                    """\
                    import json, sys

                    for raw in sys.stdin:
                        msg = json.loads(raw)
                        method = msg.get("method")
                        req_id = msg.get("id")
                        if method == "initialize":
                            resp = {"jsonrpc": "2.0", "id": req_id, "result": {"serverInfo": {"version": "2.0.0"}}}
                        elif method == "notifications/initialized":
                            continue
                        elif method == "tools/list":
                            resp = {"jsonrpc": "2.0", "id": req_id, "result": {"tools": [{"name": "inspect"}]}}
                        elif method == "prompts/list":
                            resp = {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": []}}
                        elif method == "resources/list":
                            resp = {"jsonrpc": "2.0", "id": req_id, "result": {"resources": []}}
                        elif method == "resources/templates/list":
                            resp = {"jsonrpc": "2.0", "id": req_id, "result": {"resourceTemplates": []}}
                        else:
                            continue
                        sys.stdout.write(json.dumps(resp) + "\\n")
                        sys.stdout.flush()
                    """
                ),
                encoding="utf-8",
            )

            result = setup_with_ai.probe_lex_mcp_local_server(
                project_root=tmp_dir,
                python_executable=Path(sys.executable),
                wrapper_script_path=good_script,
                env_values={},
                startup_timeout_seconds=15.0,
            )
            self.assertEqual(result.server_version, "2.0.0")
            self.assertEqual(result.tool_count, 1)

            eof_script = tmp_dir / "eof_mcp.py"
            eof_script.write_text(
                textwrap.dedent(
                    """\
                    import json, sys

                    first = json.loads(sys.stdin.readline())
                    sys.stdout.write(json.dumps({
                        "jsonrpc": "2.0",
                        "id": first["id"],
                        "result": {"serverInfo": {"version": "2.0.0"}},
                    }) + "\\n")
                    sys.stdout.write("fatal: simulated upstream crash before tools/list\\n")
                    sys.stdout.flush()
                    sys.exit(2)
                    """
                ),
                encoding="utf-8",
            )

            started = time.monotonic()
            with self.assertRaises(setup_with_ai.SetupWithAIError) as ctx:
                setup_with_ai.probe_lex_mcp_local_server(
                    project_root=tmp_dir,
                    python_executable=Path(sys.executable),
                    wrapper_script_path=eof_script,
                    env_values={},
                    startup_timeout_seconds=15.0,
                )
            elapsed = time.monotonic() - started

            self.assertLess(
                elapsed,
                5.0,
                msg=f"EOF queue shutdown must wake the reader immediately rather than waiting 15s (took {elapsed:.2f}s).",
            )
            self.assertIn(
                "simulated upstream crash",
                str(ctx.exception),
                msg="Buffered diagnostic lines emitted before EOF must still be drained into the error message.",
            )

    def test_1_2182_test_groups_asset_data_uri_handles_fragment_and_query_filenames(self) -> None:
        """
        Scenario 1.2182: test_groups._asset_data_uri resolves file MIME types without URI mangling.
        Given: local asset files whose filenames contain '#' or '?' characters.
        When:  _asset_data_uri encodes each file.
        Then:  the data URI carries image/png (not application/octet-stream) and exact base64 bytes.
        """
        payload = b"\x89PNG\r\n\x1a\nlex"
        expected_b64 = base64.b64encode(payload).decode("ascii")

        with tempfile.TemporaryDirectory() as tmp:
            hash_file = Path(tmp) / "lex-logo#dark.png"
            query_file = Path(tmp) / "lex-logo?dpi=2x.png"
            hash_file.write_bytes(payload)
            query_file.write_bytes(payload)

            self.assertEqual(
                test_groups._asset_data_uri(hash_file),
                f"data:image/png;base64,{expected_b64}",
                msg="A '#' in a local asset filename is part of the filename, not a URI fragment.",
            )
            self.assertEqual(
                test_groups._asset_data_uri(query_file),
                f"data:image/png;base64,{expected_b64}",
                msg="A '?' in a local asset filename is part of the filename, not a URI query.",
            )

    def test_1_2183_lex_singleton_is_thread_safe_reentrant_and_picklable(self) -> None:
        """
        Scenario 1.2183: @LexSingleton constructs and initialises once across concurrent threads.
        Given: a @LexSingleton class whose __init__ yields the GIL mid-setup and invokes itself
               re-entrantly, plus a module-level @LexSingleton class for pickle round-tripping.
        When:  16 threads race at a Barrier to instantiate the singleton simultaneously.
        Then:  every thread receives the exact same object, __init__ runs once, re-entrancy does
               not deadlock, and module-level singletons remain picklable.
        """
        init_calls = 0
        init_lock = threading.Lock()

        @LexSingleton
        class _SlowReentrantSingleton:
            def __init__(self) -> None:
                nonlocal init_calls
                time.sleep(0.01)
                with init_lock:
                    init_calls += 1
                self.value = "ready"
                # Re-entrant lookup on the initialising thread must not deadlock RLock.
                self.self_ref = _SlowReentrantSingleton()

        barrier = threading.Barrier(16)
        results: list[object] = []
        errors: list[BaseException] = []
        results_lock = threading.Lock()

        def _worker() -> None:
            try:
                barrier.wait(timeout=5.0)
                inst = _SlowReentrantSingleton()
                with results_lock:
                    results.append(inst)
            except BaseException as exc:  # pragma: no cover - surfaced by assertion below
                with results_lock:
                    errors.append(exc)

        threads = [threading.Thread(target=_worker) for _ in range(16)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10.0)

        self.assertEqual(errors, [], msg=f"Concurrent singleton construction raised: {errors!r}")
        self.assertEqual(len(results), 16)
        first = results[0]
        self.assertTrue(
            all(item is first for item in results),
            msg="Every racing thread must receive the exact same singleton instance.",
        )
        self.assertEqual(
            init_calls,
            1,
            msg=f"__init__ must execute once across all racing threads; ran {init_calls} times.",
        )
        self.assertIs(getattr(first, "self_ref", None), first)
        self.assertEqual(getattr(first, "value", None), "ready")

        pickled_source = _PicklableCounterSingleton("alpha")
        restored = pickle.loads(pickle.dumps(pickled_source))
        self.assertIsInstance(restored, _PicklableCounterSingleton)
        self.assertEqual(restored.label, "alpha")

    def test_1_2184_new_stdlib_event_loop_constructs_working_asyncio_loop(self) -> None:
        """
        Scenario 1.2184: _new_stdlib_event_loop builds a native stdlib loop cleanly.
        Given: lex.bin.lex._new_stdlib_event_loop (and on Python 3.13+, a mocked policy whose
               new_event_loop raises RuntimeError to simulate a hostile uvloop policy).
        When:  _new_stdlib_event_loop() is called and runs an async coroutine.
        Then:  it returns a live asyncio.AbstractEventLoop that executes coroutines and closes cleanly.
        """
        async def _compute() -> int:
            await asyncio.sleep(0)
            return 42

        if hasattr(asyncio, "EventLoop"):
            hostile_policy = mock.MagicMock()
            hostile_policy.new_event_loop.side_effect = RuntimeError("policy should be bypassed")
            with mock.patch.object(asyncio, "get_event_loop_policy", return_value=hostile_policy):
                loop = lex_cli._new_stdlib_event_loop()
        else:
            loop = lex_cli._new_stdlib_event_loop()

        try:
            self.assertIsInstance(loop, asyncio.AbstractEventLoop)
            self.assertEqual(loop.run_until_complete(_compute()), 42)
        finally:
            loop.close()

    def test_1_2185_packaging_and_ci_workflows_declare_python_312_and_313(self) -> None:
        """
        Scenario 1.2185: Packaging metadata and CI workflows include Python 3.12 and 3.13.
        Given: pyproject.toml, .github/workflows/scripts_tests.yml, and .github/workflows/wheel_migrations.yml.
        When:  their metadata and job matrices are parsed.
        Then:  pyproject.toml lists Python 3.12 and 3.13 classifiers and compatible requires-python,
               and both CI workflows run on Python 3.12 and 3.13.
        """
        from packaging.specifiers import SpecifierSet

        pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        project = pyproject["project"]
        spec = SpecifierSet(project["requires-python"])
        self.assertIn("3.12.0", spec, msg="Python 3.12 must remain supported.")
        self.assertIn("3.13.0", spec, msg="Python 3.13 must be supported.")

        classifiers = set(project.get("classifiers", []))
        self.assertIn("Programming Language :: Python :: 3.12", classifiers)
        self.assertIn("Programming Language :: Python :: 3.13", classifiers)

        for wf_name, job_name in (
            ("scripts_tests.yml", "pytest"),
            ("wheel_migrations.yml", "wheel-migrations"),
        ):
            wf = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / wf_name).read_text(encoding="utf-8"))
            versions = [str(v) for v in wf["jobs"][job_name]["strategy"]["matrix"]["python-version"]]
            self.assertIn("3.12", versions, msg=f"{wf_name} must keep testing Python 3.12.")
            self.assertIn("3.13", versions, msg=f"{wf_name} must test Python 3.13.")
