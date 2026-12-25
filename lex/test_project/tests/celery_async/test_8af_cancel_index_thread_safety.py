"""Thread-safe lazy Redis client initialisation in cluster_cancel_index.

Intent: ``cluster_cancel_index`` registers every running calculation node's
Celery ``task_id`` in Redis so ``CalculationModel.cancel`` can revoke the entire
tree across worker pods. When multiple worker threads (including Python 3.13+
free-threaded workers) enter ``_get_client()`` simultaneously on a cold cache,
every caller must wait for client construction rather than observing
``_client_initialised == True`` while ``_client`` is still ``None`` and silently
dropping task registrations.

Cluster 8af — scenarios 8.206–8.208. Type: U.
Covers: lex/core/cancellation/cluster_cancel_index.py.
Run: python -m lex pytest lex/test_project/tests/celery_async/test_8af_cancel_index_thread_safety.py -v
"""

from __future__ import annotations

import threading
import time
from unittest import mock

import pytest
from django.test import SimpleTestCase, override_settings

from lex.core.cancellation import cluster_cancel_index as idx

pytestmark = pytest.mark.celery_async


@override_settings(
    CELERY_ACTIVE=True,
    LEX_CLUSTER_CANCEL_ENABLED=True,
    LEX_CLUSTER_CANCEL_TREE_TTL_SECONDS=14400,
    LEX_CLUSTER_CANCEL_MARKER_TTL_SECONDS=3600,
    CELERY_BROKER_URL="redis://localhost:6379/1",
)
class TestCluster08af_CancelIndexThreadSafety(SimpleTestCase):
    """Cluster 8af: concurrent cold-cache initialisation of cluster_cancel_index."""

    def setUp(self) -> None:
        idx.reset_client_cache()
        self.addCleanup(idx.reset_client_cache)

    def test_08_206_concurrent_cold_start_constructs_redis_client_once_and_drops_no_writes(self) -> None:
        """
        Scenario 8.206: Concurrent cold-cache callers construct one Redis client and lose zero registrations.
        Given: a cold cluster_cancel_index cache and a redis.from_url constructor that sleeps 30ms.
        When:  16 threads arrive at a Barrier and call register_task("calc-race", f"rec-{i}", f"task-{i}").
        Then:  redis.from_url is called exactly once and all 16 hset writes reach the client (none
               dropped to a premature None read during initialisation).
        """
        client = mock.MagicMock()
        recorded_fields: list[tuple[str, str]] = []
        fields_lock = threading.Lock()

        def _hset(_key: str, field: str, value: str) -> int:
            with fields_lock:
                recorded_fields.append((field, value))
            return 1

        client.hset.side_effect = _hset

        def _slow_from_url(url: str, *, decode_responses: bool = False):
            time.sleep(0.03)
            return client

        barrier = threading.Barrier(16)
        errors: list[BaseException] = []

        def _worker(i: int) -> None:
            try:
                barrier.wait(timeout=5.0)
                idx.register_task("calc-race", f"rec-{i}", f"task-{i}")
            except BaseException as exc:  # pragma: no cover
                with fields_lock:
                    errors.append(exc)

        with mock.patch("redis.from_url", side_effect=_slow_from_url) as mock_from_url:
            threads = [threading.Thread(target=_worker, args=(i,)) for i in range(16)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10.0)

        self.assertEqual(errors, [], msg=f"Worker threads raised unexpectedly: {errors!r}")
        self.assertEqual(
            mock_from_url.call_count,
            1,
            msg="Cold-cache race must construct only one Redis client across all threads.",
        )
        self.assertEqual(
            len(recorded_fields),
            16,
            msg=(
                f"All 16 concurrent register_task calls must hit the initialised client; "
                f"only {len(recorded_fields)} succeeded (premature _client_initialised visibility leak)."
            ),
        )

    def test_08_207_concurrent_failure_caches_none_once_and_reset_recovers(self) -> None:
        """
        Scenario 8.207: Concurrent cold-start failure caches None without retry storms and recovers on reset.
        Given: redis.from_url raising ConnectionError on cold start.
        When:  8 threads concurrently call is_cancelled("calc-down"), followed by reset_client_cache()
               once Redis recovers.
        Then:  the failing constructor runs once, every thread gets False without raising, and after
               reset_client_cache() a healthy client serves is_cancelled == True.
        """
        barrier = threading.Barrier(8)
        answers: list[bool] = []
        lock = threading.Lock()

        def _failing_from_url(*_args, **_kwargs):
            time.sleep(0.02)
            raise ConnectionError("redis unreachable")

        def _worker() -> None:
            barrier.wait(timeout=5.0)
            res = idx.is_cancelled("calc-down")
            with lock:
                answers.append(res)

        with mock.patch("redis.from_url", side_effect=_failing_from_url) as failing_mock:
            threads = [threading.Thread(target=_worker) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10.0)

        self.assertEqual(failing_mock.call_count, 1)
        self.assertEqual(answers, [False] * 8)

        idx.reset_client_cache()
        healthy_client = mock.MagicMock()
        healthy_client.exists.return_value = 1
        with mock.patch("redis.from_url", return_value=healthy_client) as recovery_mock:
            self.assertTrue(idx.is_cancelled("calc-down"))
        self.assertEqual(recovery_mock.call_count, 1)

    @override_settings(CELERY_ACTIVE=False)
    def test_08_208_disabled_config_never_initialises_redis_under_concurrency(self) -> None:
        """
        Scenario 8.208: Disabled Celery/cancel config short-circuits before client construction.
        Given: CELERY_ACTIVE=False.
        When:  register_task, get_tree, and is_cancelled are called.
        Then:  redis.from_url is never invoked and read helpers return empty/False defaults.
        """
        with mock.patch("redis.from_url") as mock_from_url:
            idx.register_task("calc-1", "rec-1", "task-1")
            self.assertEqual(idx.get_tree("calc-1"), {})
            self.assertFalse(idx.is_cancelled("calc-1"))
        mock_from_url.assert_not_called()
