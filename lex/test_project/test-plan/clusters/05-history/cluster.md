## 5. History & Bitemporal

**What it tests:** That every `.save()` on a `LexModel` creates a history row, that `valid_from`/`valid_to` chain correctly, and that the MetaHistory layer works.

**Why fifth:** Customers start looking at history after they've been editing records for a while. "What changed and when?" is a compliance requirement.

**Documented contract** (from `docs/features/tracking/history.md` + `docs/features/tracking/bitemporal history.md` + `docs/interface/record-detail/history tab.md` + `docs/features/tracking/tracking tables.md`): every `LexModel` save / update / delete produces a Level-1 `Historical*` row with a **full snapshot of all field values** (not just the changed ones) + `history_type` (`+`/`~`/`-`) + `history_user` (the person who edited the record, or the user who launched the calculation that produced this change) + optional `history_change_reason` (currently only writable from code, not from the UI). Unlike audit logging (which is API-only), history is triggered at the ORM level by every `save()` — both API-driven edits and programmatic/calculation-driven writes produce history rows. Rows are auto-chained so each row's `valid_to` matches the next row's `valid_from` and the latest row carries `valid_to=NULL`; a Level-2 `MetaHistorical*` row records *system time* (`sys_from`/`sys_to`) for every Level-1 change so retroactive `valid_from` corrections are themselves auditable; opt-outs (`untrack()` / `track()` / `save_without_historical_record()` / `bulk_create(skip_history=True)` / `untracked_models` in `model_structure.yaml` / `suspend_bitemporal()` for derived calc outputs) keep the customer in control of overhead; time-travel via `get_queryset_as_of(Model, t)` (valid time) or `get_queryset_as_of(HistoryModel, t)` (system time), and via `GET /api/<model>/<id>/history/?as_of=...` from the UI's *As-Of* control.

**Models needed:**
- `SimpleItem` (reused from Cluster 2)
- `AtomicCalc`, `NonAtomicCalc` (from Cluster 7)

**Test scenarios:**

| # | Scenario | What We Assert |
|---|----------|----------------|
| 5.1 | Create a record | Exactly 1 history row, type = "+" (created) |
| 5.2 | Update a record | New history row, type = "~" (changed), `valid_from` = `edited_at` |
| 5.3 | Delete a record | New history row, type = "-" (deleted) |
| 5.4 | Multiple updates | History rows ordered by `history_date`, `valid_to` of row N = `valid_from` of row N+1 |
| 5.5 | `skip_history_when_saving` | No history row created for that save |
| 5.6 | Calculation success history | History shows NOT_CALCULATED → IN_PROGRESS → SUCCESS (3 rows) |
| 5.7 | Calculation failure history | History shows NOT_CALCULATED → IN_PROGRESS → ERROR (3 rows) |
| 5.8 | History survives failed atomic calculation | IN_PROGRESS history row is NOT rolled back (**known bug — expected failure**) |
| 5.9 | History via API (`/history/` endpoint) | Returns correct history rows with field values at each point in time |
| 5.10 | Concurrent edits produce distinct history rows | Two rapid saves → two distinct history entries |

> **Audit notes — May 5.** Walked the implementation against `docs/features/tracking/`:
> * **5.4 partial.** `test_5_4` only asserts ascending `history_id`; the docstring's "valid_to of row N = valid_from of row N+1" half is *not* yet pinned. New gap sub-cluster **5g** (below) closes it as scenario **5.61**.
> * **5.5 narrow.** `skip_history_when_saving` is one of *four* documented suppression toggles (`skip_history_when_saving`, `save_without_historical_record()`, `untrack()`/`track()`, `bulk_create(skip_history=True)`). The other three are uncovered — see **5h** scenarios 5.62–5.65.
> * **5.9 thin.** Only HTTP 200 + ≥3 rows asserted. The documented response shape (`history_id` / `valid_from` / `valid_to` / `history_type` / `user` / `snapshot` / `system_history`) and the `?as_of=...` system-time time-travel branch are *not* asserted — see **5i** scenarios 5.71–5.74.
> * **History snapshot contract not asserted anywhere.** Docs guarantee each history row carries a full snapshot of every field at that moment ("if your model has 10 fields, every history row has all 10"). 5.1/5.2/5.3 only check counts and types. See **5j** scenario 5.75.
> * **`history_user` actor not asserted.** API-driven save must stamp `history_user` to the authenticated user; not pinned anywhere. See **5j** scenario 5.76.
> * **MetaHistory (Level 2) positive contract uncovered.** 9.7–9.10 cover the suppression *primitives* but no test ever asserts that a save *creates* a MetaHistorical row, that `sys_from`/`sys_to` chain, or that an `history_object` FK points back to L1. See **5k** scenarios 5.81–5.84.
> * **`suspend_bitemporal()` positive contract uncovered.** 9.7–9.10 lock down the underlying ContextVars; the customer-facing CM (`with suspend_bitemporal(): obj.save()` → 1 query, 0 history rows, 0 meta rows) is not exercised. See **5h** scenario 5.66.
> * **`untracked_models` config not tested.** Documented `model_structure.yaml` opt-out at the *model* level (no `Historical*` table generated) — see **5h** scenario 5.67 (deferred-fixture).
> * **Time-travel helpers `get_queryset_as_of(...)` uncovered.** Both branches (main-model → valid time; history-model → system time) — see **5i** scenarios 5.72–5.73.

---

### 5m. Edit-time correctness + as_of time-travel round trip ✅ (BUG-026 gate)

**What it tests:** the full timestamp chain a client depends on when time-traveling: the edit stamps `edited_at` (naive UTC), the API serializes it with an explicit `Z` (BUG-025 fix), `parse_as_of_datetime` normalizes the query value back to naive UTC, and `get_queryset_as_of` compares it against the `valid_from`/`sys_from` windows. A shift anywhere returns plausible wrong data instead of an error.

**Why a regression matters:** `as_of` answers "what did this record look like before the edit?" — audit-grade functionality customers explicitly rely on.

**Scenario range:** 5.98 – 5.103. **Test file:** `lex/test_project/tests/history/test_5m_asof_edit_time.py`. **Type:** E. **Status:** ✅ Complete — 5 pass; 5.101 `xfail(strict)` pins **BUG-026** (`edited_at` vs history-window clock-read gap; anchoring `as_of` at a record's own `edited_at` misses the edit).

---

### 5o. In-database activation applier ✅

**What it tests:** that a future-dated change lands at its instant with no lex-app process involved. lex-app records intent — a full-snapshot history row with a future `valid_from` and a `SCHEDULED` meta row — and PostgreSQL applies it: `lex_apply_due_activations()` (installed by the `core` migration, called every minute by a pg_cron job the instance controller registers) discovers the bitemporal tables from the catalog, converges each due record to the history row effective *now*, flips its meta rows to `DONE` in place, and writes a heartbeat. At save time lex-app reads that heartbeat and arms its legacy in-process timer only while the applier is not alive.

**Why a regression matters:** 47 of 53 instances lose their in-process timer on every restart (design §2.1); a correctly scheduled fee, rate or status then never arrives, and a wrong calculation weeks later is the first sign.

**Scenario range:** 5.110 – 5.129. **Test file:** `lex/test_project/tests/history/test_5o_activation_applier.py`. **Type:** I (PostgreSQL only). **Status:** ✅ Complete — 20 pass. **Design:** `docs/superpowers/specs/2026-09-16-bitemporal-activation-applier-design.md`.

| # | Scenario | What We Assert |
|---|----------|----------------|
| 5.110 | Future save, applier alive | Meta `SCHEDULED` named `db_applier_*`; no local timer; no `PeriodicTask` under `CELERY_ACTIVE=true`; main row untouched |
| 5.111 | Future save, applier not alive | Legacy behaviour intact: local timer armed once, `local_thread_*` name; a stale heartbeat counts as not alive; the window is configurable |
| 5.112 | Discovery from the catalog | Fixture triple found with `pk_column`, content-type rows deleted first; the partial `SCHEDULED` index exists on the meta table |
| 5.113 | Quoted mixed-case names | A capitalised triple built in SQL is discovered, applied and flipped |
| 5.114 | Incomplete triple | Skipped with a `NOTICE` naming it; the fixture's due row still applies |
| 5.115 | Pending view around a tick | Due and future rows listed with the right flag before; only the future one after |
| 5.116 | Pending age | A row due for 400 days reports `due_for ≥ 399 days` |
| 5.117 | Happy path | Main converged, meta `DONE`, heartbeat `applied=1 failed=0`, `applier_is_alive()` true |
| 5.118 | Supersede | Later due change wins; both rows flipped |
| 5.119 | Cancelled and orphan rows | Untouched; orphan visible in the pending view with no pk |
| 5.120 | Several due rows | Converge to the effective row; one record counted; every SCHEDULED version flipped |
| 5.121 | Deletion | `history_type='-'` removes the main row |
| 5.122 | Due for a year | Applied, not skipped |
| 5.123 | Parity with the Python task | Every shared column equals the snapshot on both paths; no history row minted; Django's table names ⊆ catalog discovery |
| 5.124 | Pure data write | Other model rows, history count and meta version count unchanged |
| 5.125 | Meta flip mirror | Every `SCHEDULED` version → `DONE`; `NONE` version untouched; no new version |
| 5.126 | Instant, not wall clock | +05:00 past instant applied; −05:00 future instant not |
| 5.127 | Idempotence | Second tick applies 0; Python task after the applier changes nothing |
| 5.128 | Poison record | Healthy record applied; poison stays `SCHEDULED`; heartbeat `failed=1`; `WARNING` names it |
| 5.129 | The boundary | One `SELECT` between save and final state; Python entry points instrumented to fail; three tables final |

### 5p. Each version, and each record of a version, by its own values ✅

**Scenario range:** 5.130 – 5.139. **Test file:** `lex/test_project/tests/history/test_5p_versions_judged_one_by_one.py`. **Type:** E.

| # | Scenario | Expected |
| --- | --- | --- |
| 5.130 | A version that was corrected | Only the records the caller may read by their own values |
| 5.131 | A project's serializer that reads `self.instance` | Its own version each time; more versions read the user's groups no more often |
| 5.132 | A model with an `__init__` of its own | Built with `from_db`; the rule never sees a new record |
| 5.133 | A record that can't be built | Withheld, the log names the model; raised with `LEX_SEC_FAIL_CLOSED=false` |
| 5.134 | A key not called `id`; a record that never existed | Read under its own key name; 404 like a record one may not read |
| 5.135 | A rule that reads a field the history leaves out | Judged by the value the record has now; withheld without it |
| 5.136 | An `id` that a serializer declares, on a model whose key has another name | Written |
| 5.137 | A version corrected to one the caller may not read | No values, no reason, no earlier records |
| 5.138 | One version that cannot be built | Without values, missing in the table; the others are there |
| 5.139 | The history of a deleted record | Judged by its last version |
| 5.140 | The editor of a version | Named where the caller may read `edited_by` in that version; whole, paged and as recorded then; with lex-app's serializer and a project's own |
