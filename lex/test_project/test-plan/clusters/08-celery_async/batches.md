## Cluster 8 — Celery & Async (existing 8a–8g)

### Batch 8h — Dispatcher & local scheduler

| Property | Value |
| --- | --- |
| Scenario range | 8.40 – 8.52 |
| Type | I |
| Files covered | `core/tasks/CeleryTaskDispatcher.py`, `process_admin/utils/local_scheduler.py` |
| Test file | `lex/test_project/tests/celery/test_dispatcher_and_local_scheduler.py` |
| Test classes | `TestCeleryTaskDispatcherRouting` (CELERY_ACTIVE on/off branches — use `patch.dict` per the test-suite rule), `TestLocalSchedulerFallback` (sync execution, error capture, status update) |
| Fixtures | `AtomicCalc`, `NonAtomicCalc` |
| Est. tests | ~12 |
| Coverage gain | +0.7 % |
| Prereqs | none |

### Batch 8i — `celery.py` app config

| Property | Value |
| --- | --- |
| Scenario range | 8.53 – 8.57 |
| Type | U |
| Files covered | `lex/lex_app/celery.py` |
| Test file | `lex/test_project/tests/celery/test_celery_app_config.py` |
| Test classes | `TestCeleryAppConfig` (broker URL resolution, autodiscover, beat schedule registration) |
| Fixtures | none |
| Est. tests | ~5 |
| Coverage gain | +0.2 % |
| Prereqs | none |

> `celery_tasks.py` keeps its slot in cluster 8j (Tier-A coverage forecast).

### Batch 8u — Cancellation-aware CallbackTask failure mapping (Session 67 — June 1)

| Property | Value |
| --- | --- |
| Scenario range | 8.73 – 8.77 |
| Type | U |
| Files covered | `lex/lex_app/celery_tasks.py` — `_is_cancellation_exception` helper + the `CallbackTask.on_failure` branch that maps `TaskRevokedError` / `SoftTimeLimitExceeded` / `WorkerLostError` / `billiard.Terminated` / `CalculationCancelled` onto `CANCELLED` (not `ERROR`); **Session 68** added 8.77 pinning `CallbackTask._update_model_status`'s audit-status mapping, and **Session 69** widened the mapping to three distinct values — SUCCESS → `success`, CANCELLED → `cancelled`, ERROR → `failure` — so the audit row can distinguish a user-cancelled run from a crash without relying on the error_message string |
| Test file | `lex/test_project/tests/celery_async/test_8u_cancel_revoke.py` |
| Test classes | `TestCluster08u_CancellationExceptionDetector` (every documented cancellation class recognised; generic runtime errors rejected; subclasses of cancellation classes still detected; `None` handled safely); `TestCluster08u_AuditStatusForTerminalStates` (8.77 — SUCCESS → `success`, ERROR / CANCELLED → `failure`) |
| Fixtures | none (synthetic exception stand-ins mirroring celery/billiard class names so the worker stack does not have to be imported; 8.77 mocks `ensure_terminal_calculation_audit` to observe the `audit_status` argument) |
| Est. tests | 5 (12 sub-test cases) |
| Coverage gain | +0.15 % |
| Prereqs | none |
| Status | ✅ Complete (Session 67 — 4 scenarios; Session 68 extended +1 — 5 pass / 0 fail / 12 sub-tests pass / 0.11s; runs broker-free, DB-free) |

---

### Batch 8v — Cluster-wide cascade cancellation: Redis cancel index (Session 74 — June 5)

| Property | Value |
| --- | --- |
| Scenario range | 8.78 – 8.89 |
| Type | U (+ one E for 8.87) |
| Files covered | `lex/core/cancellation/cluster_cancel_index.py` (new — best-effort Redis HASH tree keyed by `calculation_id`: `register_task` / `unregister_task` / `get_tree` / `mark_cancelled` / `is_cancelled`, lazy `redis.from_url(CELERY_BROKER_URL)` client, `_enabled_by_config` gate on `CELERY_ACTIVE` + `LEX_CLUSTER_CANCEL_ENABLED`, all ops try/except → silent no-op, never raise); `lex/core/signals/ActiveCalculationStateStore.py` (`set_task_id` → `register_task`, `clear` → `unregister_task`, both outside the store lock); `lex/core/models/CalculationModel.py` (`cancel()` unions in-memory descendants with `get_tree`, revokes every cluster-discovered task, `mark_cancelled` when recursive); `lex/lex_app/celery_tasks.py` (`calc_and_save` checks `is_cancelled` at task start, raises `CalculationCancelled`); `lex/lex_app/settings.py` (`LEX_CLUSTER_CANCEL_ENABLED` + tree/marker TTL knobs) |
| Test file | `lex/test_project/tests/celery_async/test_8v_cluster_cascade_cancel.py` |
| Test classes | `TestCluster08v_IndexOperations` (8.78–8.82 register/unregister/get_tree/mark+is_cancelled/no-client-degrades, `SimpleTestCase`, mocked redis); `TestCluster08v_IndexDisabled` (8.83–8.84 `CELERY_ACTIVE` off + master-switch off → no-op); `TestCluster08v_StoreWriteThrough` (8.85–8.86 attach task_id writes through / terminal node leaves the index); `TestCluster08v_CancelUnionsClusterTree` (8.87 — **`E2ETestCase`**, `e2e_models=[CelerySyncCalc]`, `e2e_unpatch={"mark_in_progress"}`: `cancel()` revokes a child registered only in the Redis index); `TestCluster08v_CooperativeMarkerCheck` (8.88–8.89 late pod self-aborts on marker / no marker → runs normally) |
| Fixtures | none — `unittest.mock` on the redis client + `CeleryTaskDispatcher.app.control.revoke`; 8.87 reuses the `CelerySyncCalc` E2E model (schema-editor table creation, matching `test_7n_cancellation.py`) |
| Tests landed | **12 pass / 0 fail** (8.78–8.89); cluster_cancel_index coverage 70 % (uncovered lines are the Redis-failure `except` branches, exercised only on a real connection error — the suite mocks redis); regression across `celery_async` + `calculations` = 252 pass / 4 skip; existing 8u + 7n cancellation suites green |
| Coverage gain | new module `cluster_cancel_index.py` 0 → 70 % |
| Prereqs | none (graceful-degradation means no live Redis required for the suite) |
| Status | ✅ Complete (Session 74 — June 5; designed brainstorming→spec→plan, executed subagent-driven) |

---

### Batch 8w — Worker-recovery terminal-outcome guard: no ERROR→SUCCESS resurrection

| Property | Value |
| --- | --- |
| Scenario range | 8.90 – 8.102 |
| Type | U (helper logic + `scan_and_recover` orchestration, mocked registry/backend) + I (real `CalculationModel` rows for the row-state signal) |
| Files covered | `lex/lex_app/celery_recovery/supervisor.py` — new `_result_already_settled` (ready `AsyncResult` ⇒ task body concluded; defensive degrade to False on backend error), `_rows_already_settled` (every extracted `CalculationModel` row out of `IN_PROGRESS`/`NOT_CALCULATED` ⇒ settled; False on no rows / any unfinished / DB error), `_already_finished` (OR of the two), and the `scan_and_recover` guard inserted **after** the cancellation check and **before** the retries/budget branch (deregister + count `already_finished`, never requeue) |
| Test file | `lex/test_project/tests/celery_async/test_8w_recovery_terminal_guard.py` |
| Test classes | `TestCluster08w_ResultBackendSettled` (8.90–8.92 ready ⇒ settled / unready ⇒ not / backend error degrades, `SimpleTestCase`, mocked app); `TestCluster08w_AlreadyFinishedCombination` (8.98–8.99 backend alone settles / neither signal ⇒ unfinished); `TestCluster08w_ScanSkipsFinished` (8.100–8.102 — drives real `scan_and_recover` with the registry boundary mocked: finished ⇒ deregister-not-requeue, unfinished-under-budget ⇒ requeue, finished-beats-budget-exhaustion ordering); `TestCluster08w_RowsSettled` (8.93–8.97 + 8.93b — **`E2ETestCase`**, `e2e_models=[CelerySyncCalc]`: all-terminal/IN_PROGRESS/NOT_CALCULATED/mixed/no-rows + every terminal state) |
| Fixtures | none — `unittest.mock` on `app.AsyncResult` and the `registry`/`_requeue`/`_give_up` seams; the row scenarios reuse the existing `CelerySyncCalc` E2E model |
| Tests landed | **8 pass / 0 fail** (the U scenarios: result-backend signal, OR-combination, full `scan_and_recover` orchestration incl. resurrection-prevention + guard-before-budget ordering). The 6 I (real-row) scenario **bodies pass their assertions** — only Django's shared `TransactionTestCase` teardown-flush errors in the borrowed local venv (`test_db_lex` missing tables), identically to the pre-existing 8v E2E test; a DB-provisioning gap of the local environment, not a code defect — they gate normally on the CI Postgres service |
| Coverage gain | `lex/lex_app/celery_recovery/supervisor.py` — terminal-guard branch + 3 new helpers newly covered |
| Prereqs | the I (real-row) scenarios need a Postgres test DB with the lex schema migrated (CI service); the U scenarios are broker-/DB-free |
| Status | ✅ Complete — source fix + paired tests + plan sync in one change |

---

### Batch 8x — Liveness-aware startup reset: recovery hand-off (no live-calc abort)

| Property | Value |
| --- | --- |
| Scenario range | 8.103 – 8.115 |
| Type | U (ownership lookup, mocked registry) + I (real `CalculationModel` rows driven through the startup sweep) |
| Files covered | `lex/lex_app/celery_recovery/supervisor.py` — new `tracked_calculation_record_ids()` (reads `registry.list_tracked()` + `get_payload()`, reuses `_extract_calculation_models`, returns `{(label_lower, pk)}` for tracked rows with a non-None pk — alive **or** expired-but-tracked, no `is_alive` gate; empty set when recovery off / Redis down). `lex/process_admin/utils/model_registration.py` — `_handle_calculation_model_reset` gains an optional `tracked_record_ids` param and a skip-if-owned `continue` placed **before** the `ABORTED` flip / history write / audit call; `register_models` computes the set once on the first `CalculationModel` and only when `CALLED_FROM_START_COMMAND` is set (no registry read outside startup), threading it through the per-model loop |
| Test file | `lex/test_project/tests/celery_async/test_8x_startup_reset_recovery_handoff.py` |
| Test classes | `TestCluster08x_TrackedRecordIds` (8.103–8.108 — `SimpleTestCase`, mocked registry: alive-tracked ⇒ owned / expired-but-tracked ⇒ still owned & `is_alive` never called / empty registry ⇒ empty set / non-calc payload ⇒ nothing / multi-task ⇒ union / pk-None ⇒ excluded); `TestCluster08x_StartupSweepDefersToOwnership` (8.109–8.115 — **`E2ETestCase`**, `e2e_models=[CelerySyncCalc]`: owned row stays `IN_PROGRESS` & not audited / untracked ⇒ `ABORTED` + audited / mixed ⇒ only untracked aborts / empty ownership ⇒ all abort (back-compat) / gate-off ⇒ no-op / precomputed set ⇒ no registry recompute / 8.115 no-kwarg ⇒ self-computes from registry) |
| Fixtures | none — `unittest.mock` on the `registry.list_tracked`/`get_payload` seams and on `supervisor.tracked_calculation_record_ids`; the row scenarios reuse the existing `CelerySyncCalc` E2E model and the `E2ETestCase` default `ensure_terminal_calculation_audit` patch (read via `self._patch_map`) |
| Tests landed | **6 pass / 0 fail** (the U scenarios: ownership lookup incl. the load-bearing no-`is_alive` invariant and the empty-set degrade). The 7 I (real-row sweep) scenario **bodies pass their assertions** — only Django's shared `TransactionTestCase` teardown-flush errors in the borrowed local venv, identically to the pre-existing 8v/8w E2E tests; a DB-provisioning gap of the local environment, not a code defect — they gate normally on the CI Postgres service |
| Coverage gain | `lex/lex_app/celery_recovery/supervisor.py` — `tracked_calculation_record_ids` newly covered; `lex/process_admin/utils/model_registration.py` — the startup-reset skip-if-owned branch + caller threading newly covered |
| Prereqs | the I (real-row) scenarios need a Postgres test DB with the lex schema migrated (CI service); the U scenarios are broker-/DB-free. Stacked on Batch 8w (#603 terminal guard) — the deferral composes with that guard |
| Status | ✅ Complete — source fix + paired tests + plan sync in one change |

---

### Batch 8y — Embedded-beat recovery driver: schedule wiring, queue isolation, entrypoint

| Property | Value |
| --- | --- |
| Scenario range | 8.116 – 8.122 |
| Type | U |
| Files covered | `lex/lex_app/settings.py` — the `CELERY_BEAT_SCHEDULE` `lex-celery-recovery-sweep` entry: `task` bound to the registered `sweep_dead_workers` name, `options.queue = "recovery"` (off the main KEDA-watched queue), `options.expires` bounding stale ticks. `lex/lex_app/celery_recovery/entrypoint.py` — new `beat_main(argv=None)` obtains the one canonical app via `supervisor._get_app()` and calls `app.worker_main(["worker","-B","-Q","recovery","--concurrency","1","--scheduler","django_celery_beat.schedulers:DatabaseScheduler","-l","info", …])`; registered as the `lex-recovery-beat` console script in `pyproject.toml`. `lex/lex_app/celery_recovery/supervisor.py` — `_requeue` queue routing (unchanged, pinned: `incremented.get("queue") or _default_queue()` ⇒ recovered task to its main queue, never `recovery`). `lex/lex_app/celery_recovery/heartbeat.py` — `_UNTRACKED_TASK_NAMES` already excludes the sweep (pinned). |
| Test file | `lex/test_project/tests/celery_async/test_8y_beat_recovery_driver.py` |
| Test classes | `TestCluster08y_BeatScheduleWiring` (8.116–8.119 — `SimpleTestCase`, reads `django.conf.settings` + `heartbeat._UNTRACKED_TASK_NAMES`: schedule names the registered sweep / sweep excluded from heartbeat tracking / sweep on dedicated `recovery` queue / that queue ≠ main default queue); `TestCluster08y_RequeueRoutingInvariant` (8.120–8.121 — fake Celery app records `send_task`: recovered task to payload's main queue not `recovery` / missing-queue fallback is the default main queue); `TestCluster08y_RecoveryBeatEntrypoint` (8.122 — `mock.patch` `worker_main` on `supervisor._get_app()`: argv starts `worker` with `-B`, binds `-Q recovery`, selects the `DatabaseScheduler`) |
| Fixtures | none — `unittest.mock` on `app.worker_main` and a synthetic fake Celery app (`send_task`/`backend.mark_as_failure`); settings read directly from `django.conf.settings`. Broker, Redis, and Celery itself never contacted |
| Tests landed | **7 pass / 0 fail** locally (0.09s) — pure-logic U across the settings dict, the heartbeat frozenset, `_requeue`'s queue selection, and the `worker_main` argv |
| Coverage gain | `lex/lex_app/celery_recovery/entrypoint.py` — `beat_main` + factored `_bootstrap_django` newly covered; `lex/lex_app/celery_recovery/supervisor.py` — `_requeue` main-queue routing pinned; `settings.py` `CELERY_BEAT_SCHEDULE` recovery entry asserted |
| Prereqs | none — all scenarios are broker-/DB-free. Infra (chart `celery_beat_recovery.yaml` + `workers.recoveryDriver` selector, supervisor gating) lives in `LEX_TERRAFORM_MODULES` on a matching branch and is out of scope for the framework test-plan |
| Status | ✅ Complete — source + paired cluster tests + plan sync in one change (tests were first mis-placed in the legacy `lex/tests/unit/infra/` audit tree; reverted and rewritten here per AGENTS.md Prime Directive 2) |

---

### Batch 8aa — Post-task warm shutdown honours the idle-shutdown master switch (Session 85 — June 26)

| Property | Value |
| --- | --- |
| Scenario range | 8.125 – 8.128 |
| Type | U |
| Files covered | `lex/lex_app/celery.py` — `shutdown_worker_after_task_completion` (the `task_postrun` handler). Added the missing `_idle_shutdown_enabled()` early-return guard so `LEX_WORKER_IDLE_SHUTDOWN_ENABLED=false` disables the post-task warm shutdown, matching the `task_revoked` fast-path and the `worker_ready` idle watchdog (which already gate on it). Fixes the embedded-beat recovery pod (`celery_beat_recovery.yaml`) crash-loop: it warm-shut-down after its first `sweep_dead_workers`, killing beat |
| Test file | `lex/test_project/tests/celery_async/test_8aa_postrun_shutdown_guard.py` |
| Test classes | `TestCluster08aa_PostrunShutdownGuard` (8.125 master switch off ⇒ no broadcast — the recovery-beat bug; 8.126 switch on + non-local ⇒ broadcast still fires to the completing worker with `completed_task_id` excluded; 8.127 local target ⇒ never broadcasts; 8.128 `task=None` ⇒ safe no-op) |
| Fixtures | none — `unittest.mock` on `_is_non_local_deployment_target` / `_idle_shutdown_enabled` and a task stand-in whose `.app.control.broadcast` is observed; broker-/DB-free |
| Tests landed | **4 pass / 0 fail** (8.125–8.128). Regression: full `celery_async` cluster + `lex/tests/unit/infra/test_worker_self_termination.py` = 144 pass / 4 skip / 12 subtests |
| Coverage gain | `lex/lex_app/celery.py` — the disabled-flag branch of `shutdown_worker_after_task_completion`, which previously had **no** test (the gap that let the bug ship) |
| Status | ✅ Complete — source fix + paired tests + plan sync in one change. Allocated `8aa` because `8y` (recovery driver) and `8z` (initial-data executor) were both already taken |

---

### Batch 8ab — Nested fan-out join is worker-safe: `allow_join_result` wrap (Session 88 — July 1)

| Property | Value |
| --- | --- |
| Scenario range | 8.129 – 8.138 |
| Type | U |
| Files covered | `lex/core/tasks/CeleryTaskDispatcher.py` — `_handle_task_results` now wraps `rs.join(propagate=False)` in `allow_join_result()` (import added to the lazy `from celery.result import ResultSet, allow_join_result`). A **nested** calc fanning out from inside a Celery worker (`dispatch_calculation_groups` → `_dispatch_single_group` → `_handle_task_results`) previously hit an unwrapped `ResultSet.join()`, which Celery hard-forbids inside a task ("Never call result.get() within a task!"). The old `is_celery_worker_process()` guard masked it by running nested calcs inline; removing that guard (batch 7q — nested fan-out now dispatches by default) exposed the crash. Prod repro: `InvestmentPosting` (5072 models, 2 tasks) crashed on the assertion, fell back to complete-sync, re-committed persisted rows → duplicate-key violation. Fix mirrors `WaitForTasks.wait_for_completion`, which already blocks under `allow_join_result` |
| Test file | `lex/test_project/tests/celery_async/test_8ab_dispatcher_join_worker_safe.py` |
| Test classes | `TestCluster08ab_HandleResultsJoinWorkerSafe` (8.129 in-worker join no longer raises — the exact crash regression; 8.130 worker join-block flag restored after return; 8.131 non-worker path unaffected; 8.132 worker-safe + failed group still retried; 8.133 worker-safe + join raises → complete sync; 8.134 worker-safe + raising status check still queues group; 8.135 `allow_join_result` import required); `TestCluster08ab_NestedDispatchWorkerSafe` (8.136 no context ⇒ implicit `WaitForTasks` + safe join — the production path; 8.137 explicit `WaitForTasks` reused + safe join; 8.138 explicit `FireAndForget` reused + safe join) |
| Fixtures | none — deterministic broker-free repro: `celery._state._set_task_join_will_block(True)` simulates a worker, a fake `ResultSet` (patched only on `celery.result.ResultSet`) whose `.join` calls the **real** `celery.result.assert_will_not_block()`, with the **real** `allow_join_result` left in place so the wrap is genuinely exercised. `calc_and_save.delay` / FF / WFT lazy imports mocked as in batch 8l |
| Tests landed | **10 pass / 0 fail** (8.129–8.138). Regression: full `celery_async` cluster + `test_7q_worker_default_dispatch.py` = 143 pass / 4 skip / 12 subtests |
| Coverage gain | `CeleryTaskDispatcher._handle_task_results` — the `allow_join_result`-wrapped join branch and its worker-context behaviour, plus the end-to-end nested `dispatch_calculation_groups` path under a simulated worker (previously only exercised outside a worker, where the missing wrap never triggered) |
| Status | ✅ Complete — source fix + paired tests + plan sync in one change. Allocated `8ab` (next free letter after `8aa`); 8.129 picks up after cluster-8 scenario max 8.128 |

---

### Batch 8ac — Complete-sync fallback is idempotent: Report 2 duplicate-key fix (Session 89 — July 1)

| Property | Value |
| --- | --- |
| Scenario range | 8.139 – 8.141 |
| Type | I (real DB — `CombinatorialCalc.defining_fields=[region, category]` yields a real `UniqueConstraint('defining_fields_CombinatorialCalc')`) |
| Files covered | `lex/core/mixins/CalculatedModelMixin.py` (`calc_and_save_sync` — now calls `delete_models_with_same_defining_fields()` immediately before `prepared.lex_func()(*args)` / `prepared.save()`, mirroring `calc_and_save_streaming`); exercises `lex/core/tasks/CeleryTaskDispatcher.py`'s complete-sync fallback. Production Report 2 (local, `celery --concurrency 3` + 14 workers): a connection storm (`FATAL: sorry, too many clients already`) crashed fan-out setup → the fallback ran `calc_and_save_sync(all_models)` on models dedup-resolved at T0 (pk reset for fresh INSERT) → a sibling had since committed the row → blind `save()` INSERTed a duplicate → `duplicate key value violates unique constraint "defining_fields_EndBalance"` (558 models). Re-resolving before save makes it idempotent: 1 existing row → UPDATE, 0 → INSERT. Option A (chosen over restoring the mixin inline guard) so 7q's parallel fan-out is preserved; one edit fixes all four fallback call sites (`CeleryTaskDispatcher.py:147, 229, 378, 412`) |
| Test file | `lex/test_project/tests/celery_async/test_8ac_sync_fallback_idempotent.py` |
| Test classes | `TestCluster08ac_SyncFallbackIdempotent` (8.139 fallback on a model whose defining-fields row a sibling already committed ⇒ re-resolves → UPDATE, same pk, exactly 1 row; 8.140 fallback on a fresh model ⇒ INSERT, 1 row; 8.141 end-to-end `dispatch_calculation_groups` with `_dispatch_single_group` raising a simulated connection storm + one row pre-committed ⇒ complete-sync fallback ⇒ NO duplicate key, (US,A) UPDATEd + (EU,B) INSERTed) |
| Fixtures | `CombinatorialCalc` (reused from cluster 7, via E2ETestCase — its defining-fields UNIQUE constraint is what makes the duplicate-key path real); `fail_for_region` reset to `None` in `setUp` |
| Tests landed | 3 pass / 0 fail (8.139–8.141). Regression: full `celery_async` cluster = 140 pass / 4 skip |
| Coverage gain | the re-resolve-before-save branch of `calc_and_save_sync` + the complete-sync fallback in `dispatch_calculation_groups`, now pinned as a live Report 2 duplicate-key regression gate |
| Status | ✅ Complete — source fix + paired tests + plan sync in one change. Allocated `8ac` (next free letter after `8ab`); 8.139 picks up after cluster-8 scenario max 8.138 |

---

### Batch 8ad — Dispatched @lex_shared_task self-aborts on the cluster cancel marker: Report 1 fix with dispatch preserved (Session 91 — July 2)

| Property | Value |
| --- | --- |
| Scenario range | 8.142 – 8.144 |
| Type | U (`SimpleTestCase` — pure wrapper logic; the cancel index is mocked at the module boundary) |
| Files covered | `lex/lex_app/celery_tasks.py` (`lex_shared_task` wrapper — cooperative cancel-marker check at task start). Replaces the withdrawn Batch 7r inline guard as the Report 1 (abort→resume) fix: nested calcs keep DISPATCHING by default (7q — the developer's explicit parallelism requirement), and abort-safety comes from the restart-surviving Redis marker `cancel()` already persists (`cluster_cancel_index.mark_cancelled`). `calc_and_save` already checked the marker; decorated calculate methods dispatched via `func.delay` (e.g. a project's `CalculateNAV.calculate`) did not — the uncovered hole. The wrapper now raises `CalculationCancelled` before running anything when a dispatched execution (`context` kwarg with a calculation_id) finds its marker set, so a broker-redelivered child of an aborted calculation lands CANCELLED instead of silently resuming. Sync calls carry no context and never touch the cancel index |
| Test file | `lex/test_project/tests/celery_async/test_8ad_dispatched_task_cancel_marker.py` |
| Test classes | `TestCluster08ad_DispatchedTaskCancelMarker` (8.142 dispatched run + marker set ⇒ raises `CalculationCancelled` before the wrapped function runs, marker consulted for that calculation_id; 8.143 dispatched run + no marker ⇒ marker consulted, function runs exactly once; 8.144 synchronous run (no context kwarg) ⇒ cancel index never consulted, function runs — zero Redis dependency in sync mode) |
| Fixtures | none (module-level `@lex_shared_task` probe function; `_celery_is_active` patched False so calling the descriptor executes the task body in-process, the same code path a worker runs for a redelivered message) |
| Tests landed | 3 pass / 0 fail (8.142–8.144). Regression: full `calculations` + `celery_async` trees = 325 pass / 7 skip / 0 fail |
| Coverage gain | the dispatched-context cancel-marker branch of the `lex_shared_task` wrapper — pinned as the live Report 1 abort→resume regression gate that does NOT sacrifice nested-dispatch parallelism |
| Status | ✅ Complete — source fix + paired tests + plan sync in one change. Allocated `8ad` (next free letter after `8ac`); 8.142 picks up after cluster-8 scenario max 8.141. Companion: Batch 7r withdrawn (inline guard + 7.199 flip + test file removed), 7q restored to committed assertions |

---

### Batch 8c — Celery dispatch must not move `edited_at` / `edited_by` (BUG-028) ✅

| Property | Value |
| --- | --- |
| Scenario range | 8.145 – 8.153 |
| Type | I |
| Files covered | `lex/lex_app/celery_tasks.py` (`lex_shared_task` wrapper, `calc_and_save`, `CallbackTask` status persistence), `lex/core/models/CalculationModel.py` (`dispatch_calculation_task`) |
| Test file | `lex/test_project/tests/celery_async/test_8c_calculation_audit_columns.py` |
| Test classes | `TestCluster08c_CalculationAuditColumns` — 8.145 undecorated dispatch keeps both columns (✅); **8.146/8.147** decorated dispatch keeps `edited_at`/`edited_by` (✅, was BUG-028); 8.148 failed decorated calc keeps them, and what it wrote (✅, see 8o); **8.149** child output rows under decorated dispatch (✅); 8.150 terminal status write (✅); **8.151** decorated-vs-undecorated parity — the invariant stated directly (✅); 8.152 negative control, a user edit under Celery still stamps (✅); **8.153** the boundary — a decorated `calculate()` with **Celery OFF** is clean (✅), so the trigger is decoration *and* Celery dispatch, not decoration alone |
| Fixtures | `AuditUndecoratedCalc` / `AuditDecoratedCalc` (byte-identical bodies, differing only by `@lex_shared_task`), `AuditDecoratedFailingCalc` (non-atomic), `AuditCeleryChild`, `AuditDecoratedParentCalc` — added to `celery_async/models.py` |
| Tests landed | **9 pass / 0 fail** |
| Coverage gain | the audit-column contract across both Celery dispatch paths; pins the parity invariant |
| Status | ✅ Complete — **BUG-028 resolved.** The `lex_shared_task` worker wrapper now enters `calculation_execution_context()` (the same guard the undecorated `calc_and_save` path uses), so a decorated `calculate()` no longer stamps `edited_at`/`edited_by`. The four scenarios that asserted the correct behaviour are now live regression gates. |
| Note | Two assertions had to be strengthened before they could detect the defect, and both are worth remembering. (1) `edited_by`: a worker resolves the same fallback actor the fixture already carried, so an identical overwrite was invisible — 8.147 now seeds a distinct sentinel via `queryset.update()`. (2) The failing calc is deliberately `is_atomic = False`: under `is_atomic = True` the raise rolls the whole calculation back and would hide any stamp. Fixture note — the decorated tasks require explicit Celery task names; Celery derives a default name from `module.func_name` and all three `calculate` methods share one fixture module, so without them the last registration silently wins and one model runs another's body. |

---

### Batch 8e — `create(*args)` reach `calculate()` on every route, Celery included (BUG-054) ✅

| Property | Value |
| --- | --- |
| Scenario range | 8.157 – 8.163 |
| Type | I |
| Files covered | `lex/lex_app/celery_tasks.py` (`calc_and_save` names the `group_index` slot of its message and calls `model.lex_func()(*args)`); `lex/core/tasks/CeleryTaskDispatcher.py` (`_dispatch_single_group` documents the message it sends, `(group, group_index, *args)`, unchanged); `lex/core/mixins/CalculatedModelMixin.py` (`create` and both sync consumers, unchanged); `lex/core/models/CalculationModel.py` (`dispatch_calculation_task`, the task's other sender, unchanged) |
| Test file | `lex/test_project/tests/celery_async/test_8e_create_args_reach_calculate.py` |
| Test classes | `TestCluster08e_CreateArgsReachCalculate`: 8.157 Celery route, three groups, `create("Q4", 7)`; 8.158 Celery route with a `calculate(self)` that takes no arguments; 8.159 a worker running a group message in the shape v2.4.2 queued; 8.160 the message `dispatch_calculation_task` sends; 8.161 sync streaming; 8.162 sync materialising; 8.163 Celery with the fallback after a failed task |
| Fixtures | `CreateArgsBatch` (writes the arguments its `calculate()` received onto the row, logs every call, can fail once per region) and `NoArgBatch` (`calculate(self)`): both `@lex_shared_task` with explicit task names, one Celery group per region, listed in `CREATE_ARGS_MODELS` rather than `ALL_MODELS`; `CelerySyncCalc` (existing). The module runs each eager task with the empty dispatch scopes a worker process starts with (`task_prerun` / `task_postrun`) and records the executed tasks from `task_prerun` |
| Tests landed | **7 pass / 0 fail** (8.157–8.163). On v2.4.2, 8.157, 8.159 and 8.163 fail: every `calculate()` a task called received no arguments. Mutation-checked: passing the index on as well fails 8.157–8.159 and 8.163; moving the index to a keyword on both sides fails 8.159. Regression: `celery_async` 156 pass / 7 skip (the opt-in Redis broker and recovery-beat tests) and `calculations` 218 pass, 0 fail, 31 subtests, 4 min 55 s |
| Coverage gain | `calc_and_save` with arguments, run by a worker and reached through `create()`; the message contract on both sides; every route `create()` can take |
| Status | ✅ Complete. BUG-054 resolved. |
| Note | Without the per-task dispatch scopes, eager mode shows a task the dispatcher's own `WaitForTasks` scope, which is open in the same thread. The task then sends `calculate()` off as one more message, Celery pickles it even in eager mode, and the row is saved without the result: a decorated batch's results never persist under plain `_celery_eager()`. A worker process has no such scope. Letter `d` and 8.154–8.156 belong to PR #865, so 8e starts at 8.157. The per-group retry in `_handle_task_results` and the per-group fallback after a `CeleryDispatchError` are not covered separately (see cluster.md). |
### Batch 8d — The startup reset works on every route and leaves asyncio usable (BUG-046) ✅

| Property | Value |
| --- | --- |
| Scenario range | 8.154 – 8.156 |
| Type | I |
| Files covered | `lex/process_admin/utils/model_registration.py` (`register_models`, `_handle_calculation_model_reset`, new `_run_on_own_thread`) |
| Test file | `lex/test_project/tests/celery_async/test_8d_startup_reset_event_loops.py` |
| Test classes | `TestCluster08d_StartupResetLeavesAsyncioUsable`: 8.154 no running loop; 8.155 inside a running asyncio loop; 8.156 inside a running uvloop loop (skipped without uvloop) |
| Fixtures | `CelerySyncCalc` (existing, `celery_async/models.py`). Each scenario starts a fresh interpreter from this checkout (`PYTHONPATH`), gives it the test database by name, and wraps its two `async_to_sync` calls in a `faulthandler` watchdog |
| Tests landed | **3 pass / 0 fail**. On v2.4.2 all three fail. In 8.154 and 8.155 the watchdog fires (the second call is blocked in asgiref's `run_until_future`). 8.156 fails with `RuntimeError: Failed to register model CelerySyncCalc: Can't patch loop of type <class 'uvloop.Loop'>` |
| Coverage gain | every route the startup reset can run by; `_run_on_own_thread` |
| Status | ✅ Complete. BUG-046 resolved. |
| Note | 8x's `tearDown` no longer calls `nest_asyncio.apply()`. It did so to close the connection that asgiref's shared executor thread kept open, and the reset's own thread now closes that connection. That tearDown is what left asyncio patched for the rest of a single-process run, which is how the bug surfaced (1aq 1.360 hung after 8x). Letter `d` is the first letter absent from `allocation.yaml`. That file does not list the existing `8aa`–`8ad`. |

---

---

### Batch 8f — Scheduled dispatch — cron in a time zone, exactly-once claim, overlap, missed slots, one-off, the Celery route ✅

| Property | Value |
| --- | --- |
| Scenario range | 8.167 – 8.182 |
| Type | U + E |
| Files covered | `lex/scheduling/cron.py`, `lex/scheduling/dispatch.py` (`run_due_jobs`, `_claim`, `fire`), `lex/scheduling/models.py` (`next_slot_after`, the next-slot bookkeeping of `save`) |
| Test file | `lex/test_project/tests/celery_async/test_8f_scheduled_dispatch.py` |
| Test classes | `TestCluster08f_CronSchedule` (U, 8.167–8.173), `TestCluster08f_SchedulerTick` (E, 8.174–8.181) |
| Fixtures | `ScheduledJobTestCase` and `ScheduledTargetCalc` (`tests/_scheduling_support.py`, `calculations/models.py`) |
| Tests landed | **16 pass / 0 fail** |
| Status | ✅ Complete (2026-11-10) — scheduled jobs, paired with the other five scheduling batches (8f, 7x, 10ac, 6v, 4z, 1bn) |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 8.167 | weekday schedule skips the weekend | `0 6 * * 1-5` after Friday 07:00 Berlin fires Mon–Thu 06:00 CET |
| 8.168 | classic cron syntax | steps, range steps, lists, month/weekday names, `@hourly`/`@monthly`; `7` = `0` = Sunday |
| 8.169 | day fields OR rule | both restricted → a day matching either fires; one `*` → only the other counts |
| 8.170 | unusable expressions refused | empty, 4 or 6 fields, out of range, backwards range, zero step, never fires, `@reboot`, unknown macro or name — each with its reason |
| 8.171 | spring-forward | a skipped 02:30 fires once at 03:00 CEST; a half-hourly schedule collapses the gap into one run |
| 8.172 | fall-back | a repeated 02:30 fires once; a half-hourly schedule does not rerun the repeated hour |
| 8.173 | unknown time zone refused | the message names a valid example |
| 8.174 | a due job runs and moves on | only the due job starts; `last_run_at` = now; next slot = next 06:00; a job not due is untouched |
| 8.175 | a disabled job never runs | no next slot; forced due, still ignored |
| 8.176 | two clocks, one run | two threads with their own connections tick at once; one starts the slot; the target runs once |
| 8.177 | runs never stack | a slot due mid-run is skipped with its reason and moves on; the run's own end-of-run save keeps the note and the moved slot |
| 8.178 | recent misses collapse | five missed 10-minute slots inside the grace window cost one run; next slot = next mark after now |
| 8.179 | old misses are recorded | a slot two hours late (grace one hour) does not run; the message names it; next slot = tomorrow |
| 8.180 | one-off runs once | next slot = `run_at`; it runs once; afterwards no next slot and no second run |
| 8.181 | the Celery route | with Celery on, `calc_and_save.delay` receives the job; nothing is calculated in the backend |
| 8.182 | an old copy cannot bring a slot back | a copy loaded before the clock ran the slot, renamed and saved after: name stored, slot and status kept, nothing runs again |

**Why a regression matters:** Double runs, runs at the wrong hour twice a year, a pile-up of runs after an outage, or jobs that silently never run.

**Allocation note:** Allocated past the letters and scenario IDs that in-flight branches (feat/ext-*, feat/auth-long-sessions) already hold: the first letter absent from lex-app-v2 and every remote branch, and a range above the highest max_scenario on any branch, so neither side has to renumber on merge. Design: [`docs/superpowers/plans/2026-11-10-scheduled-jobs.md`](../../../../../docs/superpowers/plans/2026-11-10-scheduled-jobs.md).

### Batch 8o — The record after a run on a Celery worker, and its next run ✅

| Property | Value |
| --- | --- |
| Scenario range | 8.186 – 8.203 |
| Type | I |
| Files covered | `lex/core/models/CalculationModel.py` (`calculate_hook`, `_end_run_on_worker`, `newer_run_goes`, `_shown_in_progress`), `lex/lex_app/celery_tasks.py` (`CallbackTask`, `WaitForTasks`), `lex/core/calculation_start.py` (`run_goes`, `mark_calculation_started`), `lex/api/views/model_entries/One.py`, `lex/core/signals/ActiveCalculationStateStore.py` (`forget`), `lex/lex_app/celery_recovery/supervisor.py` |
| Test file | `lex/test_project/tests/celery_async/test_8o_end_of_a_run_on_a_worker.py` |
| Test classes | `TestCluster08o_EndOfARunOnAWorker` (8.186 – 8.192), `TestCluster08o_CalculatedAgain` (8.193 – 8.203) |
| Fixtures | `AuditUndecoratedCalc`, `AuditDecoratedFailingCalc`, `AuditReferringCalc`. `_on_a_worker` stands for the worker: pickled arguments, a list of running calculations of its own, Celery's own `apply` |
| Tests landed | **18 pass / 0 fail** |
| Status | ✅ Complete — see [session note](../../progress/sessions/2026-12-23-end-of-a-run-on-a-worker.md) |

### Batch 8p — The reason a record shows is its last run's, on a worker ✅

| Property | Value |
| --- | --- |
| Scenario range | 8.204 – 8.205 |
| Type | I |
| Files covered | `lex/core/models/CalculationModel.py` (`clear_last_reason`, `save`), `lex/core/calculation_start.py` (`mark_calculation_started`) |
| Test file | `lex/test_project/tests/celery_async/test_8p_the_last_runs_reason_on_a_worker.py` |
| Test class | `TestCluster08p_TheLastRunsReasonOnAWorker` (8.204 – 8.205) |
| Fixtures | `AuditUndecoratedCalc`; `_on_a_worker` of batch 8o |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete — see [session note](../../progress/sessions/2026-12-23-the-last-runs-reason.md) |
