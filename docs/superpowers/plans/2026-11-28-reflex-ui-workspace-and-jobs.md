# lex.ui tool workspace and the fuller `@ui.job` — implementation plan (part 1: lex-app)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `ui.workspace` (a per-tab, per-person holding area with claims, staged files and owner-only
downloads) and new `@ui.job` options (workspace pinning, claims, a server-enforced review with a one-time key,
`ui.Stopped`, a recorded outcome with `on_end`, a restart notice) to lex-app's lex.ui.

**Architecture:** One new module, `lex/lex_app/reflex/ui/workspace.py`, holds the areas, claims, staged files
and download links in process memory and a private directory, beside `ui.private` (`private.py`), whose memory
budget it shares. `handlers.job` gains the options. A new module `lex/lex_app/reflex/ui/review.py` holds review
keys. Two new page parts (`ui.outcome`, the review dialog) live in `lex/lex_app/reflex/ui/pages/jobparts.py`.
The download route rides lex-app's existing ASGI transformer in `lex/lex_app/reflex/session.py`.

**Tech Stack:** Python 3.12, Reflex 0.9 (`reflex_base` event processor), RFDS components, Starlette
(`FileResponse`), pytest through `python -m lex pytest`, Django `SimpleTestCase`.

**Spec:** `docs/superpowers/specs/2026-11-27-reflex-ui-workspace-and-jobs-design.md`

**Scope of this plan:** spec sections 4, 5, 6 and the lex-app half of 10. The pilot (spec section 7) and its
measurement (section 8) are a **second plan**, written once this one has landed: the pilot's code depends on
the API as built here, and it lives in another repository.

## Global Constraints

- Every new public name is exported from `lex/ui.py` (`__all__` and the module docstring's table): `workspace`,
  `StagedFile`, `review`, `summary`, `outcome`, `Stopped`.
- Plain-words refusals, verbatim (each through `results.message(key, default, **values)`):
  - `lex.ui.private.gone`: "This is no longer available: it is kept only for a while. Start again." (reuse
    `private.Gone`)
  - `lex.ui.workspace.busy.tab`: "Another operation is running in this tab. Try again when it has finished."
  - `lex.ui.workspace.busy.user`: "Another operation is running in another of your tabs. Try again when it has
    finished."
  - `lex.ui.job.busy.tab`: "{name} is running in this tab. Try again when it has finished."
  - `lex.ui.job.busy.user`: "{name} is running in another of your tabs. Try again when it has finished."
  - `lex.ui.workspace.full`: "This file would take the working area over its limit of {mb} MB."
  - `lex.ui.review.stale`: "This review is no longer current. Open it again."
  - `lex.ui.job.interrupted`: "This run was interrupted when the server restarted."
  - `lex.ui.job.went_on` (a developer error, `RuntimeError`): "the job went on after it was stopped: after
    ui.Stopped, return or re-raise; do not yield again."
- Defaults: `ui.workspace(name, idle_minutes=30, max_hours=8, max_mb=200)`; link validity 15 minutes; review key
  validity 15 minutes; `wait=0`; `one_at_a_time="tab"`.
- New setting `LEX_UI_WORKSPACE_DIR`; default `<tempfile.gettempdir()>/lex-ui-workspace-<os.getuid()>`; every
  directory made `0o700`.
- Download route prefix: `/_lex/ui/files/`. Answers `404` (empty body) for anything but the owner with a live link.
  Headers on success: `Content-Disposition: attachment; filename=...`, `Cache-Control: no-store`.
- Area values are never written to Reflex state, Redis or disk. Outcome messages and review facts reach the browser
  through a `data.RowsNotStored` state (left out of what Reflex stores).
- A job with none of the new options behaves exactly as today: the existing `test_1ci_ui_job.py`,
  `test_1dw_ui_job_limit.py`, `test_1dv_ui_private.py`, `test_1ck_ui_stale_runs.py` must pass unchanged.
- No project, customer or vendor names anywhere in lex-app (code, tests, docs, commit messages).
- Tests follow `.claude/skills/lex-testing` (cluster 1, letters `fc`…`fl`, scenarios from `1.1131`), live in
  `lex/test_project/tests/init/`, carry `pytestmark = pytest.mark.init`, an `Intent:` header, and
  Given/When/Then docstrings. Each task updates `clusters/01-init/allocation.yaml` (its letter, `max_scenario`),
  `batches.md` (its batch block) and `cluster.md` (its scenario rows) in the same commit.
- Run tests only this way (shared lock, memory cap, the borrowed venv; one run at a time):

  ```bash
  flock /tmp/claude-1000/-home-syscall-Documents-lex/75dbc05b-2395-4fc2-a18f-12a1c33c3b53/scratchpad/lex-tests.lock \
    systemd-run --user --scope -q -p MemoryMax=3G -p MemorySwapMax=0 \
    timeout -k 10 900 env DJANGO_SETTINGS_MODULE=lex_app.settings DATABASE_DEPLOYMENT_TARGET=default \
    CELERY_ACTIVE=False PROJECT_ROOT="$PWD" \
    /home/syscall/Documents/lex/.claude/worktrees/lex_ui_tables/.venv-oss/bin/python -m lex pytest <paths> -v
  ```

  Below, `RUN <paths>` means exactly this command.
- Commits: `git -c user.name=hazempgm -c user.email=30691209+hazempgm@users.noreply.github.com commit -F <file>`,
  message ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never push; never `git stash`.
- Never write or edit `*.html` files. Never start a Reflex dev server or a browser preview. The two real-server
  tests (Task 11) run headless Chrome on the CPU inside
  `bwrap --dev-bind / / --tmpfs /dev/dri --ro-bind /dev/null /dev/kfd -- …`.

## Rulings against the spec (made while planning)

- **R1 — `on_end=` and `summary=` take a method name.** The spec's example passes `SyncState.after_send` inside
  `class SyncState`'s own body, where the name does not exist yet. Both options take either a handler of another
  state or the name (`str`) of a method of the job's own state, resolved when the job first runs.
- **R2 — a key that was never written raises `Gone`.** `area[k]` for a missing key raises `private.Gone` (the
  plain refusal), so a value lost with a dropped area and a value read after a restart read the same way;
  `area.get(k, default)` is how a tool reads an optional value.
- **R3 — review facts are shown as text.** The summary's facts are formatted on the server (`str(value)`, or the
  fact's `kind` applied by `vocab.plain_text` when it exists) and shown as label/value pairs; they do not reuse
  the client-side formatting of record-page facts.

## File structure

| File | Responsibility |
| --- | --- |
| `lex/lex_app/reflex/ui/workspace.py` (new) | `Workspace` declarations, `Area` store, claims, staged files, download links and the route's handler, sweeps |
| `lex/lex_app/reflex/ui/review.py` (new) | `Review`, `Summary`, the one-time key store |
| `lex/lex_app/reflex/ui/pages/jobparts.py` (new) | `ui.outcome` part, the review dialog, `OutcomeView` and `ReviewView` states |
| `lex/lex_app/reflex/ui/private.py` | shared memory budget (`make_room`), `forget` also drops areas |
| `lex/lex_app/reflex/ui/runs.py` | heartbeat: area sweep, directory sweep, one-process warning; `sweep` records the restart notice |
| `lex/lex_app/reflex/ui/handlers.py` | `ui.Stopped`; job options; outcome recording; `on_end`; review spend |
| `lex/lex_app/reflex/ui/results.py` | `download(file=)` |
| `lex/lex_app/reflex/ui/context.py` | `RESERVED` gains `workspace`; `Invocation.operation` |
| `lex/lex_app/reflex/ui/state.py` | `State.workspace`, `ui_interrupted` field |
| `lex/lex_app/reflex/ui/pages/vocab.py` | a button on a reviewed job opens the review dialog |
| `lex/lex_app/reflex/session.py` | the transformer serves `/_lex/ui/files/` |
| `lex/lex_app/reflex/ui/testing.py` | the harness fails instead of hanging |
| `lex/ui.py` | exports and docstring table |

---

### Task 1: The test harness fails instead of hanging

**Files:**
- Modify: `lex/lex_app/reflex/ui/testing.py` (`Harness.send`, new `_Watched`, `SEND_TIMEOUT_SECONDS`)
- Test: `lex/test_project/tests/init/test_1fc_ui_harness_fails_fast.py`
- Plan shards: letter `fc`, scenarios 1.1131–1.1132

**Interfaces:**
- Produces: `Harness.send(...)` returns a `_Watched` whose `await` and `wait_all()` raise the processor task's
  exception, or `AssertionError("…did not finish within N s…")`, instead of blocking. `testing.SEND_TIMEOUT_SECONDS
  = 30`.

- [ ] **Step 1: Write the failing tests**

```python
"""ui.testing: a harness event that cannot run fails the test instead of hanging it.

Intent: lex.ui's tests drive handlers through Reflex's own event processor. When a handler passes on an event the
harness's registry does not know, Reflex's queue task dies with a KeyError and the awaiting test used to block
forever, so a broken test froze the whole run. The harness must surface the processor's failure (or time out)
so the test fails with the reason.
Cluster 1fc -- scenarios 1.1131-1.1132. Type: U.
Covers: lex/lex_app/reflex/ui/testing.py (Harness.send, _Watched).
Run: python -m lex pytest lex/test_project/tests/init/test_1fc_ui_harness_fails_fast.py -v
"""

from __future__ import annotations

import asyncio
import time

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import testing

pytestmark = pytest.mark.init


class TestCluster01fc_HarnessFailsFast(SimpleTestCase):
    """Cluster 1fc: a dead processor or a stuck event fails the test with its reason."""

    def test_01_1131_dead_processor_raises(self):
        """
        Scenario 1.1131: the processor's queue task died -- the test sees its exception
        Given: a harness whose processor queue task has died with KeyError("No registered handler found ...")
        When: the test awaits an event's future
        Then: the await raises that KeyError within the timeout, instead of blocking forever
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/")
                task = h._processor._queue_task
                self.assertIsNotNone(task, "the harness started Reflex's queue task")
                task.cancel()
                dead = asyncio.get_running_loop().create_future()
                dead.set_exception(KeyError("No registered handler found for event: x"))
                h._processor._queue_task = dead       # as Reflex's queue task is after that KeyError
                started = time.monotonic()
                with self.assertRaises(KeyError, msg="the processor's failure reaches the test"):
                    await (await h.send(ui.State, "ui_ask_close", open=False))
                self.assertLess(time.monotonic() - started, 5, "it fails at once, not after the timeout")

        asyncio.run(scenario())

    def test_01_1132_stuck_event_times_out(self):
        """
        Scenario 1.1132: an event that never finishes fails after SEND_TIMEOUT_SECONDS
        Given: SEND_TIMEOUT_SECONDS lowered to 0.2 and a future that never resolves
        When: the test awaits it (await, and wait_all)
        Then: both raise AssertionError naming the event and the timeout
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/")
                previous, testing.SEND_TIMEOUT_SECONDS = testing.SEND_TIMEOUT_SECONDS, 0.2
                try:
                    never = asyncio.get_running_loop().create_future()
                    watched = testing._Watched(never, h._processor, "State.never")
                    with self.assertRaisesRegex(AssertionError, r"State\.never did not finish within 0\.2 s"):
                        await watched
                finally:
                    testing.SEND_TIMEOUT_SECONDS = previous

        asyncio.run(scenario())
```

The event sent in 1.1131 is never processed (its queue task is the dead future), so the await must end through
the dead task, not through the event. Reflex may raise on `enqueue` itself once the task is done: if so, assert the
`KeyError` on `h.send(...)` and keep the timing assertion.

- [ ] **Step 2: Run them and see them fail**

Run: `RUN lex/test_project/tests/init/test_1fc_ui_harness_fails_fast.py`
Expected: 1.1131 hangs until `timeout` kills it, or fails with `AttributeError: module ... has no attribute
'_Watched'`. Run 1.1132 alone first (`-k 1132`) to see the `AttributeError` quickly.

- [ ] **Step 3: Implement `_Watched` and use it in `send`**

In `testing.py`, beside `Harness`:

```python
#: Longest one event may take in a test before the harness fails it (a stuck event, a dead processor).
SEND_TIMEOUT_SECONDS = 30


class _Watched:
    """An event's future that fails instead of hanging.

    Reflex's processor runs every event from one queue task. When that task dies -- a handler passed on an
    event the registry lacks, and Reflex raised ``KeyError: No registered handler found for event`` -- the
    event's future never resolves and an awaiting test would block forever. Awaiting this raises the task's
    exception as soon as it has died, and an ``AssertionError`` after :data:`SEND_TIMEOUT_SECONDS`.
    """

    def __init__(self, future: Any, processor: Any, name: str):
        self._future, self._processor, self._name = future, processor, name

    def __getattr__(self, name: str) -> Any:
        return getattr(self._future, name)

    async def _guard(self, waiting: Any) -> Any:
        waiter = asyncio.ensure_future(waiting)
        queue_task = getattr(self._processor, "_queue_task", None)
        watched = {waiter} | ({queue_task} if queue_task is not None else set())
        done, _ = await asyncio.wait(watched, timeout=SEND_TIMEOUT_SECONDS, return_when=asyncio.FIRST_COMPLETED)
        if waiter in done:
            return waiter.result()
        waiter.cancel()
        if queue_task is not None and queue_task in done:
            failure = queue_task.exception() if not queue_task.cancelled() else None
            if failure is not None:
                raise failure
            raise AssertionError(f"{self._name}: Reflex's event processor stopped before the event finished")
        raise AssertionError(f"{self._name} did not finish within {SEND_TIMEOUT_SECONDS} s: a handler is stuck, or "
                             "it passed on an event the test never runs")

    def __await__(self):
        return self._guard(asyncio.shield(self._future) if isinstance(self._future, asyncio.Future)
                           else self._future).__await__()

    async def wait_all(self) -> Any:
        return await self._guard(self._future.wait_all())
```

Change `Harness.send` to return `_Watched(future, self._processor, event_name)`:

```python
        name = f"{state_cls.get_full_name()}.{handler}"
        future = await self._processor.enqueue(self.token, Event(name=name, router_data=_router_data or {},
                                                                 payload=arguments))
        return _Watched(future, self._processor, name)
```

`asyncio` is already imported in `testing.py` (check; add `import asyncio` if not).

- [ ] **Step 4: Run the new tests and the existing harness users**

Run: `RUN lex/test_project/tests/init/test_1fc_ui_harness_fails_fast.py lex/test_project/tests/init/test_1fb_ui_testing_search_gone_api.py lex/test_project/tests/init/test_1ci_ui_job.py lex/test_project/tests/init/test_1dw_ui_job_limit.py`
Expected: all PASS.

- [ ] **Step 5: Plan shards**

`allocation.yaml`, under `letters:` (append after `fb`), and set `max_scenario: 1132`:

```yaml
  fc:
    title: 'ui.testing: an event that cannot run fails the test instead of hanging it'
    scenarios: '1.1131-1.1132'
    status: complete
    tests:
      pass: 2
      skip: 0
      xfail: 0
    note: >-
      Spec 2026-11-27 section 6. These tests fail on a harness await that blocks when Reflex's queue task died,
      or that waits past SEND_TIMEOUT_SECONDS without saying which event.
```

`batches.md`: append a `### Batch 1fc — …` block in the shape of `1fb` (scenario range, type U, files covered,
test file, class `TestCluster01fc_HarnessFailsFast`, tests landed `2 pass / 0 fail`, the scenario table).
`cluster.md`: add rows 1.1131 and 1.1132 to the cluster's scenario table in the same shape as 1.1130.

- [ ] **Step 6: Commit**

```bash
git add lex/lex_app/reflex/ui/testing.py lex/test_project/tests/init/test_1fc_ui_harness_fails_fast.py lex/test_project/test-plan/clusters/01-init
git -c user.name=hazempgm -c user.email=30691209+hazempgm@users.noreply.github.com commit -F <msgfile>
```

Message: `test(reflex): lex.ui - a harness event that cannot run fails the test instead of hanging it`.

---

### Task 2: `ui.workspace` — declaring, reaching, values, who sees what, when an area is dropped

**Files:**
- Create: `lex/lex_app/reflex/ui/workspace.py`
- Modify: `lex/lex_app/reflex/ui/private.py` (`put` uses the shared budget; `forget` drops areas)
- Modify: `lex/lex_app/reflex/ui/context.py` (`RESERVED` + `"workspace"`; `Invocation.operation: Any = None`)
- Modify: `lex/lex_app/reflex/ui/state.py` (`workspace = property(...)`)
- Modify: `lex/lex_app/reflex/ui/runs.py` (`heartbeat`'s beat also calls `workspace.sweep()`)
- Modify: `lex/ui.py` (export `workspace`)
- Test: `lex/test_project/tests/init/test_1fd_ui_workspace_areas.py`
- Plan shards: letter `fd`, scenarios 1.1133–1.1142

**Interfaces:**
- Produces:
  - `workspace.workspace(name: str, *, idle_minutes: float = 30, max_hours: float = 8, max_mb: float = 200) ->
    Workspace` (exported as `ui.workspace`). `Workspace` has `.name`, `.idle_minutes`, `.max_hours`, `.max_mb`,
    `.module`.
  - `workspace.declared() -> dict[str, Workspace]`.
  - `workspace.reach(ws: Workspace) -> Area` (inside a lex.ui handler body: `self.workspace(ws)`).
  - `workspace.reach_for(ws, *, tab: str, owner: str) -> Area` (lex.ui's own code, on the event loop).
  - `workspace.find(ws_name: str, *, tab: str, owner: str) -> Area | None` (no creation; for views).
  - `Area`: `__getitem__/__setitem__/__delitem__/__contains__`, `get(k, default=None)`, `clear()`, `drop()`,
    `pin()`, `unpin()`, `.key -> tuple[str, str, str]` (tab, owner, workspace name), `.ident -> str` (random),
    `.dropped -> bool`.
  - `workspace.sweep() -> int`, `workspace.forget(owner: str) -> int`, `workspace.clear() -> None` (tests).
  - `workspace.make_room(owner: str, size: int, *, keep: Any = None) -> None`: the shared budget, used by
    `private.put` and by `Area.__setitem__`.

- [ ] **Step 1: Write the failing tests**

`test_1fd_ui_workspace_areas.py`. The header follows Task 1's shape (Intent: a tool's working data stays on the
server, for its person and tab only, and leaves on the rules of spec 4.3; a regression shows one person's data
to another, keeps data past its time, or drops an area under a running operation). Tests drive the public
entry points: `self.workspace(WS)` in a handler run through `ui.testing.run` / `Harness`, and `private.forget`
as sign-out calls it.

```python
from __future__ import annotations

import asyncio
from unittest import mock

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, testing, workspace

pytestmark = pytest.mark.init

TOOL = ui.workspace("tool-1fd", idle_minutes=1, max_hours=1, max_mb=5)


class ToolState(ui.State):
    """A tool that keeps its working data in TOOL."""

    seen: str = ""

    @ui.action
    def choose(self, plan: str):
        self.workspace(TOOL)["plan"] = {"name": plan}

    @ui.action
    def show(self):
        self.seen = self.workspace(TOOL)["plan"]["name"]

    @ui.action
    def show_optional(self):
        self.seen = str(self.workspace(TOOL).get("note", "none"))

    @ui.job
    def read_in_job(self):
        self.seen = self.workspace(TOOL)["plan"]["name"]
        yield

    @ui.load
    def read_in_load(self):
        self.seen = self.workspace(TOOL).get("plan", {}).get("name", "")

    @ui.action
    def finish(self):
        self.workspace(TOOL).drop()


class TestCluster01fd_WorkspaceAreas(SimpleTestCase):
    """Cluster 1fd: a workspace's areas: declared once, reached from handlers, kept for one person and tab."""

    def setUp(self):
        workspace.clear()
        private.clear()

    def test_01_1133_duplicate_name_stops_start_up(self):
        """
        Scenario 1.1133: two modules declaring one workspace name stop start-up, naming both modules
        Given: TOOL declared as "tool-1fd" in this module
        When: another module declares ui.workspace("tool-1fd")
        Then: ValueError naming this module and the other one
        """
        with mock.patch("lex.lex_app.reflex.ui.workspace._caller_module", return_value="other.module"):
            with self.assertRaises(ValueError) as caught:
                ui.workspace("tool-1fd")
        self.assertIn(__name__, str(caught.exception), "the first declaration's module is named")
        self.assertIn("other.module", str(caught.exception), "the second declaration's module is named")

    def test_01_1134_bad_limits_refused(self):
        """
        Scenario 1.1134: idle_minutes, max_hours and max_mb are numbers above 0
        Given: nothing
        When: ui.workspace("x", max_mb=0), ui.workspace("y", idle_minutes=True)
        Then: ValueError for each, naming the option
        """
        for kwargs in ({"max_mb": 0}, {"idle_minutes": True}, {"max_hours": -1}):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(ValueError, next(iter(kwargs))):
                ui.workspace("bad-1fd", **kwargs)

    def test_01_1135_reached_from_action_job_and_load(self):
        """
        Scenario 1.1135: an action writes the area; a later action, a job and a load of the same tab read it
        Given: one harness tab, user anna
        When: choose("Q4") then show, read_in_job, read_in_load
        Then: each sees "Q4"
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                await (await h.send(ToolState, "choose", plan="Q4"))
                for handler in ("show", "read_in_job", "read_in_load"):
                    await (await h.send(ToolState, "set_seen", value=""))
                    await (await h.send(ToolState, handler)).wait_all()
                    self.assertEqual((await h.fields(ToolState))["seen"], "Q4", f"{handler} reads the area")

        asyncio.run(scenario())

    def test_01_1136_outside_a_handler_says_where_it_belongs(self):
        """
        Scenario 1.1136: workspace.reach outside a lex.ui handler raises an error saying where it belongs
        When: workspace.reach(TOOL) is called with no handler running
        Then: RuntimeError mentioning "self.workspace" and "@ui.action"
        """
        with self.assertRaisesRegex(RuntimeError, r"self\.workspace\(.*\).*@ui\.action"):
            workspace.reach(TOOL)

    def test_01_1137_another_person_on_the_tab_gets_a_fresh_area(self):
        """
        Scenario 1.1137: another person signing in on the same tab gets a fresh area; the first one's is dropped
        Given: anna wrote "Q4" on tab1
        When: bob, on tab1, reads the plan; then anna's area is looked for
        Then: bob is refused with the gone sentence; anna's area is gone from the store
        """
        async def scenario():
            async with testing.Harness(user="anna", token="tab1") as h:
                await h.open_tab("/")
                await (await h.send(ToolState, "choose", plan="Q4"))
            async with testing.Harness(user="bob", token="tab1") as h:
                await h.open_tab("/")
                await (await h.send(ToolState, "show"))
                self.assertIn("no longer available", " ".join(str(t) for t in h.results), "bob is refused")
            self.assertIsNone(workspace.find(TOOL.name, tab="tab1", owner="anna"), "anna's area was dropped")

        asyncio.run(scenario())

    def test_01_1138_missing_key_is_gone_and_get_is_optional(self):
        """
        Scenario 1.1138: a key never written reads as gone; get() gives the default
        When: show (reads "plan") on a fresh tab; show_optional
        Then: the gone refusal; "none"
        """
        result = testing.run(ToolState, "show", user="anna")
        self.assertIn("no longer available", result.refused, "a missing key is the plain refusal")
        result = testing.run(ToolState, "show_optional", user="anna")
        self.assertEqual(result.fields["seen"], "none", "get() reads an optional value")

    def test_01_1139_idle_and_max_age_drop_but_never_while_pinned(self):
        """
        Scenario 1.1139: the sweep drops an area past its idle time or age, and never a pinned one
        Given: two areas of anna; one pinned; the clock moved 2 minutes on (idle_minutes=1)
        When: workspace.sweep()
        Then: the unpinned area is gone, the pinned one stays; after unpin and another sweep it is gone too
        """
        idle = workspace.reach_for(TOOL, tab="t1", owner="anna")
        busy = workspace.reach_for(TOOL, tab="t2", owner="anna")
        idle["x"], busy["x"] = 1, 2
        busy.pin()
        with mock.patch.object(workspace, "_now", return_value=workspace._now() + 121):
            self.assertEqual(workspace.sweep(), 1, "one area left")
            self.assertTrue(idle.dropped, "the idle area is dropped")
            self.assertFalse(busy.dropped, "a pinned area stays")
            busy.unpin()
            workspace.sweep()
        self.assertTrue(busy.dropped, "dropped once nothing pins it")
        with self.assertRaises(private.Gone):
            busy["x"]

    def test_01_1140_sign_out_drops_the_persons_areas(self):
        """
        Scenario 1.1140: sign-out (private.forget) drops the person's areas; a pinned one when it is released
        Given: anna has two areas, one pinned; bob has one
        When: private.forget("anna")
        Then: anna's unpinned area is gone at once, the pinned one on unpin; bob's stays
        """
        free = workspace.reach_for(TOOL, tab="t1", owner="anna")
        held = workspace.reach_for(TOOL, tab="t2", owner="anna")
        other = workspace.reach_for(TOOL, tab="t3", owner="bob")
        free["a"] = held["a"] = other["a"] = 1
        held.pin()
        private.forget("anna")
        self.assertTrue(free.dropped, "dropped at sign-out")
        self.assertFalse(held.dropped, "a pinned area waits")
        held.unpin()
        self.assertTrue(held.dropped, "dropped as soon as the claim ends")
        self.assertFalse(other.dropped, "another person's area stays")

    def test_01_1141_drop_and_the_page_finishing(self):
        """
        Scenario 1.1141: area.drop() drops it now; opening another page in the tab does not
        Given: anna chose "Q4"
        When: ui_open of another page; then finish (area.drop())
        Then: the plan survives the page open; after finish, show is refused as gone
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                await (await h.send(ToolState, "choose", plan="Q4"))
                await (await h.send(ui.State, "ui_open", page="/elsewhere"))
                await (await h.send(ToolState, "show"))
                self.assertEqual((await h.fields(ToolState))["seen"], "Q4", "another page keeps the area")
                await (await h.send(ToolState, "finish"))
                await (await h.send(ToolState, "show"))
                self.assertIn("no longer available", " ".join(str(t) for t in h.results), "dropped by finish")

        asyncio.run(scenario())

    def test_01_1142_area_values_share_the_persons_budget(self):
        """
        Scenario 1.1142: area values and ui.private values share LEX_UI_PRIVATE_MB_PER_USER, oldest first
        Given: LEX_UI_PRIVATE_MB_PER_USER=1; anna's older area holds ~0.6 MB, then a newer one ~0.6 MB
        When: the newer value is written
        Then: the older (least recently used, unpinned) area is dropped; a value over 1 MB alone is refused
        """
        with mock.patch.dict("os.environ", {"LEX_UI_PRIVATE_MB_PER_USER": "1"}):
            old = workspace.reach_for(TOOL, tab="t1", owner="anna")
            old["blob"] = b"x" * 600_000
            new = workspace.reach_for(TOOL, tab="t2", owner="anna")
            new["blob"] = b"y" * 600_000
            self.assertTrue(old.dropped, "the least recently used area goes first")
            with self.assertRaisesRegex(ValueError, "LEX_UI_PRIVATE_MB_PER_USER"):
                new["huge"] = b"z" * 1_200_000
```

`set_seen` is Reflex's generated setter for the `seen` field. If `ToolState` has no setter in this Reflex
version, add an `@ui.action def reset(self): self.seen = ""` and send that instead.

- [ ] **Step 2: Run them and see them fail**

Run: `RUN lex/test_project/tests/init/test_1fd_ui_workspace_areas.py`
Expected: collection fails with `AttributeError: module 'lex.ui' has no attribute 'workspace'`.

- [ ] **Step 3: Write `workspace.py` (areas only; claims and files come in Tasks 3–5)**

```python
"""``ui.workspace``: a tool's working data, held in this server process for one browser tab and one person.

A workspace is declared once per tool, at module level::

    SYNC = ui.workspace("sync", idle_minutes=30, max_hours=8, max_mb=200)

and reached from any lex.ui handler with ``self.workspace(SYNC)``: an *area*, one per (tab, signed-in person,
workspace). Its values are plain Python, read and written like a dict; they never enter Reflex state, Redis or
a pickle. An area is dropped after its idle time, at its maximum age, when its person signs out, when another
person signs in on the tab, when the process holds too much for its person (``LEX_UI_PRIVATE_MB_PER_USER``,
shared with ``ui.private``), and on ``area.drop()`` -- never while an operation holds a claim on it.
"""

from __future__ import annotations

import collections
import dataclasses
import inspect
import os
import threading
import time
import uuid
from typing import Any

from lex.lex_app.reflex.ui import private

_NOT_IN_A_HANDLER = ("self.workspace(...) belongs in a lex.ui handler (@ui.load, @ui.action, @ui.job, @ui.rows): "
                     "it finds the area of the tab and the person the handler runs for.")


def _now() -> float:
    return time.monotonic()


def _caller_module() -> str:
    frame = inspect.stack()[2].frame
    return str(frame.f_globals.get("__name__", "?"))


@dataclasses.dataclass(frozen=True)
class Workspace:
    """A tool's declared holding area: its name and limits."""

    name: str
    idle_minutes: float
    max_hours: float
    max_mb: float
    module: str


_DECLARED: dict[str, Workspace] = {}


def workspace(name: str, *, idle_minutes: float = 30, max_hours: float = 8, max_mb: float = 200) -> Workspace:
    """Declare a tool's workspace, once, at module level. See the module docstring."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"ui.workspace() takes the tool's name first: ui.workspace(\"sync\"); got {name!r}")
    for option, given in (("idle_minutes", idle_minutes), ("max_hours", max_hours), ("max_mb", max_mb)):
        if isinstance(given, bool) or not isinstance(given, (int, float)) or given <= 0:
            raise ValueError(f"ui.workspace({option}=) is a number above 0; got {given!r}")
    module = _caller_module()
    found = _DECLARED.get(name)
    if found is not None and found.module != module:
        raise ValueError(f"ui.workspace({name!r}) is declared twice: in {found.module} and in {module}. "
                         f"A workspace's name is unique in the app; rename one.")
    made = Workspace(name, float(idle_minutes), float(max_hours), float(max_mb), module)
    _DECLARED[name] = made          # the same module declaring it again (a reload) replaces it
    return made


def declared() -> dict[str, Workspace]:
    return dict(_DECLARED)


class Area:
    """One (tab, person, workspace)'s values. Read and write it like a dict; each call is atomic."""

    def __init__(self, ws: Workspace, tab: str, owner: str):
        self.ws, self.tab, self.owner = ws, tab, owner
        self.ident = uuid.uuid4().hex
        now = _now()
        self.written = self.used = now
        self.pins = 0
        self.dropping = False        # dropped as soon as nothing pins it
        self.dropped = False
        self._values: dict[str, Any] = {}
        self._sizes: dict[str, int] = {}

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.tab, self.owner, self.ws.name)

    @property
    def size(self) -> int:
        return sum(self._sizes.values())

    def _live(self) -> None:
        """Raise ``Gone`` if the area was dropped or is past its time; else mark it used. Call under _LOCK."""
        if not self.dropped and not self.pins and _expired(self, _now()):
            _drop_locked(self)
        if self.dropped:
            raise private.Gone()
        self.used = _now()
        _AREAS.move_to_end(self.key)

    def __getitem__(self, name: str) -> Any:
        with _LOCK:
            self._live()
            if name not in self._values:
                raise private.Gone()
            return self._values[name]

    def get(self, name: str, default: Any = None) -> Any:
        with _LOCK:
            self._live()
            return self._values.get(name, default)

    def __contains__(self, name: str) -> bool:
        with _LOCK:
            self._live()
            return name in self._values

    def __setitem__(self, name: str, value: Any) -> None:
        size = private._size(value)
        with private._LOCK, _LOCK:
            self._live()
            make_room(self.owner, size - self._sizes.get(name, 0), keep=self)
            self._values[name] = value
            self._sizes[name] = size

    def __delitem__(self, name: str) -> None:
        with _LOCK:
            self._live()
            self._values.pop(name, None)
            self._sizes.pop(name, None)

    def clear(self) -> None:
        with _LOCK:
            self._live()
            self._values.clear()
            self._sizes.clear()

    def drop(self) -> None:
        """Drop the area now (the tool is finished with it); when an operation holds a claim, as it ends."""
        with _LOCK:
            _drop_locked(self)

    def pin(self) -> None:
        with _LOCK:
            if self.dropped:
                raise private.Gone()
            self.pins += 1

    def unpin(self) -> None:
        with _LOCK:
            self.pins = max(0, self.pins - 1)
            if not self.pins and self.dropping:
                _drop_locked(self)


_AREAS: "collections.OrderedDict[tuple[str, str, str], Area]" = collections.OrderedDict()
#: Taken after ``private._LOCK`` when both are needed, never before it.
_LOCK = threading.RLock()


def _expired(area: Area, now: float) -> bool:
    return now - area.used > area.ws.idle_minutes * 60 or now - area.written > area.ws.max_hours * 3600


def _drop_locked(area: Area) -> None:
    if area.dropped:
        return
    if area.pins:
        area.dropping = True
        return
    area.dropped = True
    area._values.clear()
    area._sizes.clear()
    if _AREAS.get(area.key) is area:
        del _AREAS[area.key]
    for hook in _ON_DROP:
        hook(area)


#: Called with each area as it is dropped (staged files and download links, Tasks 4-5).
_ON_DROP: list = []


def reach_for(ws: Workspace, *, tab: str, owner: str) -> Area:
    """The area of ``tab`` and ``owner`` in ``ws``, made when there is none. Another person's areas on the tab go."""
    with _LOCK:
        for key, other in list(_AREAS.items()):
            if key[0] == tab and key[1] != owner:
                _drop_locked(other)
        area = _AREAS.get((tab, owner, ws.name))
        if area is not None and not area.pins and _expired(area, _now()):
            _drop_locked(area)
            area = None
        if area is None or area.dropped:
            area = _AREAS[(tab, owner, ws.name)] = Area(ws, tab, owner)
        area.used = _now()
        _AREAS.move_to_end(area.key)
        return area


def reach(ws: Workspace) -> Area:
    """``self.workspace(ws)``: the area of the running handler's tab and person."""
    from lex.lex_app.reflex.ui import context

    inv = context.active()
    if inv is None:
        raise RuntimeError(_NOT_IN_A_HANDLER)
    if not isinstance(ws, Workspace):
        raise TypeError(f"self.workspace() takes a ui.workspace declared at module level; got {ws!r}")
    return reach_for(ws, tab=inv.session.tab, owner=inv.session.user.id)


def find(ws_name: str, *, tab: str, owner: str) -> Area | None:
    with _LOCK:
        area = _AREAS.get((tab, owner, ws_name))
        return area if area is not None and not area.dropped else None


def make_room(owner: str, size: int, *, keep: Any = None) -> None:
    """Make room for ``size`` more bytes of ``owner``'s values; call holding ``private._LOCK`` and ``_LOCK``.

    The person's ``ui.private`` values and unpinned areas count together; the least recently used go first
    (never ``keep``). One value larger than the budget is refused.
    """
    room = private.per_user()
    if size > room:
        raise ValueError(
            f"one value of about {size / 1048576:.1f} MB is more than one user may keep in this process "
            f"({room / 1048576:g} MB, the setting LEX_UI_PRIVATE_MB_PER_USER). Keep less, or raise "
            f"LEX_UI_PRIVATE_MB_PER_USER.")
    held: list[tuple[float, int, Any]] = []
    for name, entry in private._STORE.items():
        if entry.owner == owner and entry is not keep:
            held.append((entry.used, entry.size, ("private", name)))
    for area in _AREAS.values():
        if area.owner == owner and area is not keep:
            held.append((area.used, area.size, area))
    total = sum(item[1] for item in held) + (keep.size if isinstance(keep, Area) else 0)
    for _, used_size, what in sorted(held, key=lambda item: item[0]):
        if total + size <= room:
            break
        if isinstance(what, Area):
            if what.pins:
                continue
            _drop_locked(what)
        else:
            private._STORE.pop(what[1], None)
        total -= used_size


def sweep() -> int:
    """Drop every unpinned area past its idle time or age (the lex.ui clock); returns how many."""
    now, gone = _now(), 0
    with _LOCK:
        for area in list(_AREAS.values()):
            if (area.dropping or _expired(area, now)) and not area.pins:
                _drop_locked(area)
                gone += 1
    return gone


def forget(owner: str) -> int:
    """``owner`` signed out: drop their areas (a pinned one as soon as it is released); returns how many."""
    if not owner:
        return 0
    with _LOCK:
        mine = [area for area in _AREAS.values() if area.owner == owner]
        for area in mine:
            _drop_locked(area)
    return len(mine)


def clear() -> None:
    """Forget every area (tests)."""
    with _LOCK:
        for area in list(_AREAS.values()):
            area.pins = 0
            _drop_locked(area)
        _AREAS.clear()
```

`private._STORE` keys are `(tab, state, field)` tuples and its entries are `_Entry`; `make_room` pops them
directly while holding `private._LOCK`.

- [ ] **Step 4: Share the budget from `private.put`, and drop areas at sign-out**

In `private.put`, replace the block from `own = [...]` through the eviction loop with:

```python
            from lex.lex_app.reflex.ui import workspace

            with workspace._LOCK:
                workspace.make_room(owner, size, keep=_STORE.get(key))
```

(Keep the existing `if size > room: raise ValueError(...)` above it: its sentence names the field.) In
`private.forget`, after dropping the private values:

```python
    from lex.lex_app.reflex.ui import workspace

    return len(gone) + workspace.forget(owner)
```

- [ ] **Step 5: `self.workspace`, the reserved name, the operation slot, the clock**

`context.py`: `RESERVED = ("user", "api", "params", "can", "state", "tab_id", "progress", "workspace")`; in
`Invocation` add `operation: Any = None  # the claim holder of a run (Task 3)`.

`state.py`, beside `tab_id`:

```python
    #: The tool's holding area for this tab and person: ``self.workspace(SYNC)`` (``ui.workspace``).
    workspace = property(lambda self: _reach_workspace)
```

and at module level (after imports): `from lex.lex_app.reflex.ui.workspace import reach as _reach_workspace`.

`runs.heartbeat.beat`: next to `private.sweep()` add
`with contextlib.suppress(Exception): workspace.sweep()` (import `workspace` beside `private`).

`lex/ui.py`: `from lex.lex_app.reflex.ui.workspace import workspace`, add `"workspace"` to `__all__`, and a row to
the docstring table:

```
``ui.workspace``            a tool's working data on the server, for one tab and person:
                            ``SYNC = ui.workspace("sync", idle_minutes=30, max_hours=8, max_mb=200)``
                            at module level; ``self.workspace(SYNC)`` in any handler is a dict-like
                            area (``.get``, ``.drop()``, ``.claim(name)``, ``.stage_file``); gone on the
                            ``ui.private`` rules, never while a claim holds it
```

- [ ] **Step 6: Run the tests**

Run: `RUN lex/test_project/tests/init/test_1fd_ui_workspace_areas.py lex/test_project/tests/init/test_1dv_ui_private.py lex/test_project/tests/init/test_1cm_ui_namespace_and_examples.py`
Expected: all PASS. If `test_1cm` pins `ui.__all__` exactly, add the new name there; that is the namespace's own
test and the change is intended.

- [ ] **Step 7: Plan shards and commit**

Letter `fd`, title `'ui.workspace: an area per tab and person, reached from handlers, dropped on the private
rules and never while pinned'`, scenarios `'1.1133-1.1142'`, `pass: 10`, `max_scenario: 1142`; batch block and
scenario rows as in Task 1. Commit: `feat(reflex): lex.ui - ui.workspace, a tool's working data for one tab and
person`.

---

### Task 3: Claims — one operation at a time

**Files:**
- Modify: `lex/lex_app/reflex/ui/workspace.py` (`Operation`, `Area.claim`, `take`, `release`, `try_take`)
- Test: `lex/test_project/tests/init/test_1fe_ui_workspace_claims.py`
- Plan shards: letter `fe`, scenarios 1.1143–1.1147

**Interfaces:**
- Consumes: `Area`, `reach_for`, `Invocation.operation` (Task 2).
- Produces:
  - `workspace.Operation(label: str = "", tab: str = "")`: a claim holder. `label` names it in refusals (a job's
    button words).
  - `Area.claim(name: str, *, wait: float = 0, scope: str = "tab")`: a context manager; holder =
    `context.active().operation or context.active()`.
  - `workspace.try_take(area, name, holder, scope) -> tuple[bool, Operation | Any | None]` (non-blocking; on
    failure returns the current holder).
  - `workspace.release(area, name, holder, scope) -> None`.
  - `workspace.busy_message(holder: Any, *, tab: str) -> str` (the refusal words for a taken claim).

- [ ] **Step 1: Write the failing tests**

```python
"""ui.workspace: claims -- one operation at a time in an area, or for a person across their tabs.

Intent: a tool's write must not run twice at once over the same working data (two tabs, a double press, a read
pass beside the write). A claim excludes the same name, waits up to wait= seconds, never queues, may be taken
again by the operation holding it, and pins the area. A regression lets two writes overlap, blocks a holder on
itself, or drops the area under a running write.
Cluster 1fe -- scenarios 1.1143-1.1147. Type: U.
Covers: lex/lex_app/reflex/ui/workspace.py (Area.claim, try_take, release, busy_message).
Run: python -m lex pytest lex/test_project/tests/init/test_1fe_ui_workspace_claims.py -v
"""

from __future__ import annotations

import threading
import time
from unittest import mock

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import context, private, workspace

pytestmark = pytest.mark.init

TOOL = ui.workspace("tool-1fe")


def _as(operation):
    """Run the next calls as if inside a handler whose run is ``operation``."""
    inv = mock.Mock(operation=operation)
    return mock.patch.object(context, "active", return_value=inv)


class TestCluster01fe_Claims(SimpleTestCase):
    """Cluster 1fe: claims on an area."""

    def setUp(self):
        workspace.clear()
        private.clear()

    def test_01_1143_same_name_excludes_other_names_do_not(self):
        """
        Scenario 1.1143: a claim excludes the same name in the area, not another name
        Given: operation A holds "write" on anna's tab-1 area
        When: operation B claims "write" (wait=0), then "read"
        Then: "write" is refused with the tab sentence; "read" is granted
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        a, b = workspace.Operation(tab="t1"), workspace.Operation(tab="t1")
        with _as(a), area.claim("write"):
            with _as(b):
                with self.assertRaises(ui.Refuse) as caught, area.claim("write"):
                    pass
                self.assertEqual(caught.exception.message,
                                 "Another operation is running in this tab. Try again when it has finished.")
                with area.claim("read"):
                    pass

    def test_01_1144_wait_then_granted(self):
        """
        Scenario 1.1144: wait= waits for the claim to be released, then grants it
        Given: A holds "write" and releases it after 0.2 s on another thread
        When: B claims "write" with wait=2
        Then: B is granted after about 0.2 s, not refused
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        a, b = workspace.Operation(tab="t1"), workspace.Operation(tab="t1")
        taken = threading.Event()

        def hold():
            with _as(a), area.claim("write"):
                taken.set()
                time.sleep(0.2)

        threading.Thread(target=hold).start()
        taken.wait(2)
        started = time.monotonic()
        with _as(b), area.claim("write", wait=2):
            waited = time.monotonic() - started
        self.assertGreater(waited, 0.1, "it waited for the holder")
        self.assertLess(waited, 1.5, "and was granted when the holder released")

    def test_01_1145_user_scope_spans_the_persons_tabs(self):
        """
        Scenario 1.1145: scope="user" excludes the same name in the person's other tabs, not another person's
        Given: A holds "write" with scope="user" in anna's tab-1 area
        When: B claims "write" scope="user" in anna's tab-2 area; C in bob's area
        Then: B is refused with the other-tabs sentence; C is granted
        """
        mine1 = workspace.reach_for(TOOL, tab="t1", owner="anna")
        mine2 = workspace.reach_for(TOOL, tab="t2", owner="anna")
        bobs = workspace.reach_for(TOOL, tab="t3", owner="bob")
        a, b, c = workspace.Operation(tab="t1"), workspace.Operation(tab="t2"), workspace.Operation(tab="t3")
        with _as(a), mine1.claim("write", scope="user"):
            with _as(b), self.assertRaises(ui.Refuse) as caught, mine2.claim("write", scope="user"):
                pass
            self.assertEqual(caught.exception.message, "Another operation is running in another of your tabs. "
                                                       "Try again when it has finished.")
            with _as(c), bobs.claim("write", scope="user"):
                pass

    def test_01_1146_reentrant_for_its_holder(self):
        """
        Scenario 1.1146: the operation holding a claim may claim it again without waiting on itself
        Given: A holds "write"
        When: A claims "write" again (a helper it calls), wait=0
        Then: granted; after the inner block A still holds it (B is refused), after the outer one it is free
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        a, b = workspace.Operation(tab="t1"), workspace.Operation(tab="t1")
        with _as(a), area.claim("write"):
            with area.claim("write"):
                pass
            with _as(b), self.assertRaises(ui.Refuse), area.claim("write"):
                pass
        with _as(b), area.claim("write"):
            pass

    def test_01_1147_a_claim_pins_its_area(self):
        """
        Scenario 1.1147: an area is not dropped while a claim holds it
        Given: A holds "write" on anna's area
        When: the area passes its idle time and the sweep runs; then A releases
        Then: the area stays during the claim and is dropped by the next sweep after it
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        area["plan"] = 1
        a = workspace.Operation(tab="t1")
        later = workspace._now() + 31 * 60
        with _as(a), area.claim("write"):
            with mock.patch.object(workspace, "_now", return_value=later):
                workspace.sweep()
            self.assertFalse(area.dropped, "pinned by the claim")
        with mock.patch.object(workspace, "_now", return_value=later):
            workspace.sweep()
        self.assertTrue(area.dropped, "dropped once released")
```

- [ ] **Step 2: Run and see them fail** — `RUN lex/test_project/tests/init/test_1fe_ui_workspace_claims.py`;
Expected: `AttributeError: module ... has no attribute 'Operation'`.

- [ ] **Step 3: Implement claims in `workspace.py`**

```python
@dataclasses.dataclass(eq=False)
class Operation:
    """Who holds a claim: one run of a handler. ``label`` names it in refusals (a job's button words)."""

    label: str = ""
    tab: str = ""


#: (scope key, claim name) -> [holder, depth, area]. Scope key: the area's key ("tab") or (owner, workspace) ("user").
_CLAIMS: dict[tuple, list] = {}
_CLAIMED = threading.Condition(_LOCK)


def _scope_key(area: Area, scope: str) -> tuple:
    if scope == "tab":
        return ("tab", *area.key)
    if scope == "user":
        return ("user", area.owner, area.ws.name)
    raise ValueError(f"a claim's scope is \"tab\" or \"user\"; got {scope!r}")


def try_take(area: Area, name: str, holder: Any, scope: str = "tab") -> tuple[bool, Any]:
    """Take ``name`` for ``holder`` at once, or say who holds it. Re-entrant for the same holder."""
    with _LOCK:
        if area.dropped:
            raise private.Gone()
        slot = (_scope_key(area, scope), name)
        held = _CLAIMS.get(slot)
        if held is not None and held[0] is not holder:
            return False, held[0]
        if held is None:
            _CLAIMS[slot] = [holder, 1, area]
            area.pins += 1
        else:
            held[1] += 1
        return True, None


def release(area: Area, name: str, holder: Any, scope: str = "tab") -> None:
    with _LOCK:
        slot = (_scope_key(area, scope), name)
        held = _CLAIMS.get(slot)
        if held is None or held[0] is not holder:
            return
        held[1] -= 1
        if held[1] <= 0:
            del _CLAIMS[slot]
            area.pins = max(0, area.pins - 1)
            if not area.pins and area.dropping:
                _drop_locked(area)
        _CLAIMED.notify_all()


def busy_message(holder: Any, *, tab: str) -> str:
    """The refusal for a claim ``holder`` has: named after its job when it has a label, in this tab or another."""
    from lex.lex_app.reflex.ui import results

    here = getattr(holder, "tab", tab) == tab
    label = getattr(holder, "label", "")
    if label:
        return results.message("lex.ui.job.busy.tab" if here else "lex.ui.job.busy.user",
                               "{name} is running in this tab. Try again when it has finished." if here else
                               "{name} is running in another of your tabs. Try again when it has finished.",
                               name=label)
    return results.message("lex.ui.workspace.busy.tab" if here else "lex.ui.workspace.busy.user",
                           "Another operation is running in this tab. Try again when it has finished." if here else
                           "Another operation is running in another of your tabs. Try again when it has finished.")
```

and on `Area`:

```python
    @contextlib.contextmanager
    def claim(self, name: str, *, wait: float = 0, scope: str = "tab"):
        """Hold ``name`` in this area (``scope="user"``: across the person's tabs) while the block runs.

        Waits up to ``wait`` seconds for another operation to release it, then refuses in plain words. The
        operation holding it may claim it again. The area is not dropped while a claim holds it.
        """
        from lex.lex_app.reflex.ui import context, results

        inv = context.active()
        if inv is None:
            raise RuntimeError(_NOT_IN_A_HANDLER)
        holder = inv.operation if inv.operation is not None else inv
        deadline = time.monotonic() + max(0.0, float(wait))
        with _CLAIMED:
            while True:
                taken, other = try_take(self, name, holder, scope)
                if taken:
                    break
                left = deadline - time.monotonic()
                if left <= 0:
                    raise results.Refuse(busy_message(other, tab=self.tab))
                _CLAIMED.wait(left)
        try:
            yield self
        finally:
            release(self, name, holder, scope)
```

Add `import contextlib` at the top. In `clear()` also `_CLAIMS.clear()`.

- [ ] **Step 4: Run** — `RUN lex/test_project/tests/init/test_1fe_ui_workspace_claims.py lex/test_project/tests/init/test_1fd_ui_workspace_areas.py`; Expected: PASS.

- [ ] **Step 5: Plan shards and commit** — letter `fe`, title `'ui.workspace claims: one operation at a time in
a tab or across a person''s tabs; re-entrant, waiting, pinning'`, `'1.1143-1.1147'`, `pass: 5`,
`max_scenario: 1147`. Commit: `feat(reflex): lex.ui - workspace claims, one operation at a time`.

---

### Task 4: Staged files, the start-up directory sweep, and the one-process warning

**Files:**
- Modify: `lex/lex_app/reflex/ui/workspace.py` (`StagedFile`, `Area.stage_file/files/file/remove_file`,
  `root()`, `_area_dir`, file deletion hook, `sweep_dirs`, `warn_if_many_processes`)
- Modify: `lex/lex_app/reflex/ui/runs.py` (`heartbeat` calls `sweep_dirs` once, then the warning)
- Modify: `lex/ui.py` (export `StagedFile`)
- Test: `lex/test_project/tests/init/test_1ff_ui_workspace_files.py`
- Plan shards: letter `ff`, scenarios 1.1148–1.1154

**Interfaces:**
- Consumes: `Area`, `_ON_DROP`, `runs.BOOT`, `runs.alive`, `runs.HEARTBEAT_TTL_SECONDS`.
- Produces:
  - `StagedFile(name: str, size: int, staged: datetime.datetime, area: str)` (frozen dataclass; `area` is the
    area's `ident`).
  - `Area.stage_file(name: str, data: bytes | bytearray | memoryview | IO[bytes] | Iterable[bytes]) -> StagedFile`;
    `Area.files -> list[StagedFile]`; `Area.file(handle_or_name) -> BinaryIO`; `Area.remove_file(handle_or_name)`;
    `Area.path_of(handle_or_name) -> pathlib.Path` (lex.ui's own use: the download route).
  - `workspace.root() -> pathlib.Path`; `async workspace.sweep_dirs(alive=runs.alive) -> int`;
    `workspace.warn_if_many_processes(workers: Callable[[], int] | None = None) -> bool`.

- [ ] **Step 1: Write the failing tests**

```python
"""ui.workspace: staged files -- private to the process and the area, bounded, and gone with their area.

Intent: a tool stages archives and exports of hundreds of megabytes for one person. They must never land in
Reflex's upload folder (served to anyone), must stay inside the area's own 0700 directory, must respect max_mb
in plain words, must leave with their area, and must not outlive a process that ended. With several backend
processes an area can be lost on reload; lex-app says so once at start-up.
Cluster 1ff -- scenarios 1.1148-1.1154. Type: U.
Covers: lex/lex_app/reflex/ui/workspace.py (stage_file, files, file, remove_file, sweep_dirs,
warn_if_many_processes).
Run: python -m lex pytest lex/test_project/tests/init/test_1ff_ui_workspace_files.py -v
"""

from __future__ import annotations

import asyncio
import io
import logging
import os
import stat
import tempfile
import time
from pathlib import Path
from unittest import mock

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, runs, workspace

pytestmark = pytest.mark.init

TOOL = ui.workspace("tool-1ff", max_mb=1)


class TestCluster01ff_StagedFiles(SimpleTestCase):
    """Cluster 1ff: staged files."""

    def setUp(self):
        workspace.clear()
        private.clear()
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": self.dir.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)

    def test_01_1148_three_input_kinds(self):
        """
        Scenario 1.1148: bytes, a binary file object and an iterator of bytes are staged alike
        When: three files are staged from each kind
        Then: each handle has its name and size; reading each back gives the same bytes; files lists all three
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        given = {"a.bin": b"abc", "b.bin": io.BytesIO(b"defg"), "c.bin": iter([b"hi", b"jk"])}
        expected = {"a.bin": b"abc", "b.bin": b"defg", "c.bin": b"hijk"}
        for name, data in given.items():
            handle = area.stage_file(name, data)
            self.assertEqual((handle.name, handle.size), (name, len(expected[name])), f"{name}'s handle")
            with area.file(handle) as read:
                self.assertEqual(read.read(), expected[name], f"{name} reads back")
        self.assertEqual(sorted(f.name for f in area.files), sorted(given), "files lists every staged file")

    def test_01_1149_private_directory_outside_reflex_uploads(self):
        """
        Scenario 1.1149: files live under LEX_UI_WORKSPACE_DIR in 0700 directories, never in Reflex's upload folder
        When: a file is staged
        Then: its path is under LEX_UI_WORKSPACE_DIR/<process>/<area>; every directory on the way is mode 0700
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        path = area.path_of(area.stage_file("a.bin", b"x"))
        self.assertTrue(str(path).startswith(self.dir.name), "under LEX_UI_WORKSPACE_DIR")
        for folder in (path.parent, path.parent.parent, Path(self.dir.name) if False else path.parent.parent):
            self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700, f"{folder} is private")
        import reflex as rx
        self.assertNotIn(str(rx.get_upload_dir()), str(path), "never in Reflex's served upload folder")

    def test_01_1150_max_mb_refused_in_words(self):
        """
        Scenario 1.1150: a file that would take the area over max_mb is refused in plain words, and leaves nothing
        Given: max_mb=1, 0.6 MB staged
        When: a second 0.6 MB file is staged; then the first is replaced by a 0.3 MB one under the same name
        Then: the second is refused with "over its limit of 1 MB"; no partial file is left; replacing is allowed
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        area.stage_file("one.bin", b"x" * 600_000)
        with self.assertRaises(ui.Refuse) as caught:
            area.stage_file("two.bin", iter([b"y" * 300_000, b"y" * 300_000]))
        self.assertEqual(caught.exception.message, "This file would take the working area over its limit of 1 MB.")
        self.assertEqual([f.name for f in area.files], ["one.bin"], "nothing of the refused file is kept")
        self.assertEqual(len(list(area.path_of("one.bin").parent.iterdir())), 1, "no partial file on disk")
        area.stage_file("one.bin", b"z" * 300_000)
        self.assertEqual(area.files[0].size, 300_000, "the same name replaces")

    def test_01_1151_names_with_path_parts_refused(self):
        """
        Scenario 1.1151: a name never carries path parts
        When: stage_file("../x"), "a/b", "", ".."
        Then: ValueError for each; nothing is written outside the area's directory
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        for name in ("../x", "a/b", "a\\b", "", ".."):
            with self.subTest(name=name), self.assertRaises(ValueError):
                area.stage_file(name, b"x")

    def test_01_1152_files_leave_with_their_area(self):
        """
        Scenario 1.1152: dropping an area deletes its directory; remove_file deletes one file
        When: remove_file("a.bin"); then area.drop()
        Then: a.bin is gone from files and disk; after the drop the area's directory no longer exists
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        a = area.path_of(area.stage_file("a.bin", b"x"))
        area.stage_file("b.bin", b"y")
        area.remove_file("a.bin")
        self.assertFalse(a.exists(), "removed from disk")
        folder = a.parent
        area.drop()
        self.assertFalse(folder.exists(), "the area's directory leaves with it")

    def test_01_1153_start_up_sweep_removes_dead_processes_dirs(self):
        """
        Scenario 1.1153: at start-up, directories of processes that are no longer running are removed
        Given: a directory for a dead process (old), one for a live process (old), one very new, and ours
        When: sweep_dirs(alive=...) runs
        Then: only the dead process's directory is removed
        """
        root = workspace.root()
        dead, live, fresh = (root / name for name in ("deadboot", "liveboot", "freshboot"))
        for folder in (dead, live, fresh, root / runs.BOOT):
            folder.mkdir(parents=True, exist_ok=True)
        old = time.time() - 3600
        for folder in (dead, live):
            os.utime(folder, (old, old))

        async def alive(boot):
            return boot == "liveboot"

        removed = asyncio.run(workspace.sweep_dirs(alive=alive))
        self.assertEqual(removed, 1, "one directory removed")
        self.assertFalse(dead.exists(), "the dead process's files are gone")
        self.assertTrue(live.exists() and fresh.exists() and (root / runs.BOOT).exists(), "the others stay")

    def test_01_1154_one_process_warning(self):
        """
        Scenario 1.1154: with a workspace declared and several backend processes, one warning at start-up
        When: warn_if_many_processes with 1 worker, then with 5 workers
        Then: no warning with 1; one warning with 5 naming the reload condition; it never raises
        """
        with self.assertNoLogs("lex.lex_app.reflex.ui.workspace", level="WARNING"):
            self.assertFalse(workspace.warn_if_many_processes(lambda: 1))
        with self.assertLogs("lex.lex_app.reflex.ui.workspace", level="WARNING") as logs:
            self.assertTrue(workspace.warn_if_many_processes(lambda: 5))
        self.assertIn("5 backend processes", logs.output[0])
        self.assertFalse(workspace.warn_if_many_processes(lambda: (_ for _ in ()).throw(SystemExit(1))),
                         "a worker count that cannot be read is no warning and no failure")
```

Fix the loop in 1.1149 while implementing to check exactly `path.parent` (the area's directory),
`path.parent.parent` (the process's directory) and `workspace.root()`; the shape above shows the intent.

- [ ] **Step 2: Run and see them fail** — `RUN lex/test_project/tests/init/test_1ff_ui_workspace_files.py`;
Expected: `AttributeError: 'Area' object has no attribute 'stage_file'`.

- [ ] **Step 3: Implement staged files**

Add to `workspace.py` (imports: `datetime`, `logging`, `pathlib`, `shutil`, `tempfile`; `logger =
logging.getLogger(__name__)`):

```python
CHUNK = 1024 * 1024


def root() -> pathlib.Path:
    """Where staged files go: ``LEX_UI_WORKSPACE_DIR``, else a folder of this user's in the system temp dir."""
    given = (os.getenv("LEX_UI_WORKSPACE_DIR") or "").strip()
    folder = pathlib.Path(given) if given else pathlib.Path(tempfile.gettempdir()) / f"lex-ui-workspace-{os.getuid()}"
    _private_dir(folder)
    return folder


def _private_dir(folder: pathlib.Path) -> pathlib.Path:
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    return folder


@dataclasses.dataclass(frozen=True)
class StagedFile:
    """A file staged in an area: its name, size in bytes, when it was staged (UTC), and its area's id."""

    name: str
    size: int
    staged: datetime.datetime
    area: str


def _check_name(name: str) -> str:
    if not isinstance(name, str) or name in ("", ".", "..") or "/" in name or "\\" in name or "\0" in name:
        raise ValueError(f"a staged file's name is a plain file name, without folders: \"plan.zip\"; got {name!r}")
    return name


def _chunks(data: Any):
    if isinstance(data, (bytes, bytearray, memoryview)):
        yield bytes(data)
    elif hasattr(data, "read"):
        while True:
            part = data.read(CHUNK)
            if not part:
                return
            yield part
    else:
        for part in data:
            if not isinstance(part, (bytes, bytearray, memoryview)):
                raise TypeError(f"stage_file() takes bytes, a binary file or an iterator of bytes; got a part {type(part).__name__}")
            yield bytes(part)
```

On `Area` add `self._files: dict[str, StagedFile] = {}` in `__init__`, and:

```python
    @property
    def folder(self) -> pathlib.Path:
        from lex.lex_app.reflex.ui import runs

        return root() / runs.BOOT / self.ident

    def stage_file(self, name: str, data: Any) -> StagedFile:
        """Keep a file in this area (bytes, a binary file read in chunks, or an iterator of bytes)."""
        from lex.lex_app.reflex.ui import results

        _check_name(name)
        with _LOCK:
            self._live()
            folder = _private_dir(self.folder)
            _private_dir(folder.parent)
            room = self.ws.max_mb * 1024 * 1024 - sum(f.size for n, f in self._files.items() if n != name)
        partial = folder / f".{uuid.uuid4().hex}.part"
        written = 0
        try:
            with open(partial, "wb") as out:
                os.chmod(partial, 0o600)
                for part in _chunks(data):
                    written += len(part)
                    if written > room:
                        raise results.Refuse(results.message(
                            "lex.ui.workspace.full", "This file would take the working area over its limit of {mb} MB.",
                            mb=f"{self.ws.max_mb:g}"))
                    out.write(part)
            with _LOCK:
                self._live()
                os.replace(partial, folder / name)
                handle = StagedFile(name, written, datetime.datetime.now(datetime.timezone.utc), self.ident)
                self._files[name] = handle
                return handle
        finally:
            if partial.exists():
                partial.unlink()

    @property
    def files(self) -> list[StagedFile]:
        with _LOCK:
            self._live()
            return list(self._files.values())

    def _name_of(self, handle_or_name: Any) -> str:
        name = handle_or_name.name if isinstance(handle_or_name, StagedFile) else _check_name(handle_or_name)
        if isinstance(handle_or_name, StagedFile) and handle_or_name.area != self.ident:
            raise private.Gone()
        if name not in self._files:
            raise private.Gone()
        return name

    def path_of(self, handle_or_name: Any) -> pathlib.Path:
        with _LOCK:
            self._live()
            return self.folder / self._name_of(handle_or_name)

    def file(self, handle_or_name: Any):
        return open(self.path_of(handle_or_name), "rb")

    def remove_file(self, handle_or_name: Any) -> None:
        with _LOCK:
            self._live()
            name = self._name_of(handle_or_name)
            self._files.pop(name, None)
            (self.folder / name).unlink(missing_ok=True)
```

The drop hook (module level, after `_ON_DROP`):

```python
def _delete_files(area: Area) -> None:
    area._files.clear()
    shutil.rmtree(area.folder, ignore_errors=True)


_ON_DROP.append(_delete_files)
```

The sweep and the warning:

```python
async def sweep_dirs(alive: Any = None) -> int:
    """Remove the staged files of backend processes that are no longer running; returns how many directories.

    A directory younger than the heartbeat's lifetime is left: its process may not have beaten yet.
    """
    from lex.lex_app.reflex.ui import runs

    check = alive or runs.alive
    removed = 0
    try:
        folders = [one for one in root().iterdir() if one.is_dir()]
    except OSError:
        return 0
    for folder in folders:
        if folder.name == runs.BOOT:
            continue
        try:
            if time.time() - folder.stat().st_mtime < runs.HEARTBEAT_TTL_SECONDS:
                continue
            if await check(folder.name):
                continue
        except Exception:  # noqa: BLE001 - unknown: leave it for the next start
            continue
        shutil.rmtree(folder, ignore_errors=True)
        removed += 1
    return removed


def warn_if_many_processes(workers: Any = None) -> bool:
    """Log one warning when a workspace is declared and Reflex runs several backend processes."""
    if not _DECLARED:
        return False
    try:
        if workers is None:
            from reflex.utils.processes import get_num_workers as workers
        count = int(workers())
    except BaseException:  # noqa: BLE001 - get_num_workers exits when Redis cannot be reached
        return False
    if count <= 1:
        return False
    logger.warning(
        "lex.ui: %s backend processes run this app, and ui.workspace areas live in one process's memory. A reload "
        "that reaches another process finds its area gone, and Stop cannot reach a job running in the first. "
        "Route a tab to one process, or run one backend process, where that matters.", count)
    return True
```

Note: `_DECLARED` is not empty in the test because `TOOL` is declared at module level.

In `runs.heartbeat`, before `task = asyncio.ensure_future(beat())`:

```python
    from lex.lex_app.reflex.ui import workspace

    with contextlib.suppress(Exception):
        await workspace.sweep_dirs()
    workspace.warn_if_many_processes()
```

Export `StagedFile` from `lex/ui.py` (`from lex.lex_app.reflex.ui.workspace import StagedFile, workspace`).

- [ ] **Step 4: Run** — `RUN lex/test_project/tests/init/test_1ff_ui_workspace_files.py lex/test_project/tests/init/test_1fd_ui_workspace_areas.py lex/test_project/tests/init/test_1fe_ui_workspace_claims.py lex/test_project/tests/init/test_1ck_ui_stale_runs.py`; Expected: PASS.

- [ ] **Step 5: Plan shards and commit** — letter `ff`, title `'ui.workspace staged files: private 0700
directories, max_mb in words, gone with the area, dead processes swept at start-up; the one-process warning'`,
`'1.1148-1.1154'`, `pass: 7`, `max_scenario: 1154`. Commit: `feat(reflex): lex.ui - staged files in a workspace`.

---

### Task 5: Owner-only streamed downloads — `ui.download(file=)` and the route

**Files:**
- Modify: `lex/lex_app/reflex/ui/workspace.py` (`issue_link`, `_LINKS`, `serve`, link drop hook)
- Modify: `lex/lex_app/reflex/ui/results.py` (`download(file=)`)
- Modify: `lex/lex_app/reflex/session.py` (`transformer` serves `FILES_PREFIX`)
- Test: `lex/test_project/tests/init/test_1fg_ui_workspace_downloads.py`
- Plan shards: letter `fg`, scenarios 1.1155–1.1159

**Interfaces:**
- Consumes: `Area.path_of`, `StagedFile`, `session._request_principal(request) -> str`,
  `session._backend_origin_of(state) -> str`.
- Produces:
  - `workspace.FILES_PREFIX = "/_lex/ui/files/"`, `workspace.LINK_SECONDS = 15 * 60`.
  - `workspace.issue_link(handle: StagedFile) -> str` (the path, `FILES_PREFIX + id`).
  - `async workspace.serve(scope, principal=None) -> starlette.responses.Response`.
  - `ui.download(file=handle)`: a `Download` whose `url` is the backend origin + the link path and whose
    `filename` is the staged name. The `url=`/`data=` forms are unchanged.

- [ ] **Step 1: Write the failing tests**

```python
"""ui.download(file=): a staged file reaches only its owner, streamed, for a short while.

Intent: a staged archive holds one person's data. Its link must work only for that person's session, only while
the area lives and at most 15 minutes, must answer 404 to anyone else without telling them whether it exists, and
must stream so a large file never sits whole in the server's memory. A regression hands one person's file to
another, keeps it reachable after sign-out, or loads it into memory.
Cluster 1fg -- scenarios 1.1155-1.1159. Type: E (the route over HTTP through Starlette's TestClient).
Covers: lex/lex_app/reflex/ui/workspace.py (issue_link, serve), lex/lex_app/reflex/ui/results.py (download),
lex/lex_app/reflex/session.py (transformer).
Run: python -m lex pytest lex/test_project/tests/init/test_1fg_ui_workspace_downloads.py -v
"""

from __future__ import annotations

import os
import tempfile
from unittest import mock

import pytest
from django.test import SimpleTestCase
from starlette.applications import Starlette
from starlette.testclient import TestClient

from lex import ui
from lex.lex_app.reflex import session
from lex.lex_app.reflex.ui import private, testing, workspace

pytestmark = pytest.mark.init

TOOL = ui.workspace("tool-1fg")


class ExportState(ui.State):
    """Stages a file and hands it to the user."""

    @ui.action
    def export(self):
        handle = self.workspace(TOOL).stage_file("plan.csv", b"a,b\n1,2\n")
        return ui.download(file=handle)


def _client(principal: str) -> TestClient:
    """lex-app's ASGI layer around an empty app; the request's person is ``principal``."""
    async def who(request):
        return principal

    patcher = mock.patch.object(session, "_request_principal", who)
    patcher.start()
    return TestClient(session.transformer(Starlette()))


class TestCluster01fg_Downloads(SimpleTestCase):
    """Cluster 1fg: staged-file downloads."""

    def setUp(self):
        workspace.clear()
        private.clear()
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": self.dir.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)
        self.addCleanup(mock.patch.stopall)

    def _link(self, owner="anna") -> str:
        area = workspace.reach_for(TOOL, tab="t1", owner=owner)
        return workspace.issue_link(area.stage_file("plan.csv", b"a,b\n1,2\n"))

    def test_01_1155_owner_gets_the_bytes_streamed(self):
        """
        Scenario 1.1155: the owner's session gets the file, as an attachment, not cached
        When: anna GETs her link
        Then: 200, the bytes, Content-Disposition attachment with the name, Cache-Control no-store
        """
        reply = _client("anna").get(self._link())
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.content, b"a,b\n1,2\n")
        self.assertIn('attachment; filename="plan.csv"', reply.headers["content-disposition"])
        self.assertEqual(reply.headers["cache-control"], "no-store")

    def test_01_1156_anyone_else_gets_404(self):
        """
        Scenario 1.1156: another person, or nobody signed in, gets 404 with nothing in the body
        When: bob GETs anna's link; then an anonymous request
        Then: 404 and an empty body for both
        """
        link = self._link()
        for who in ("bob", ""):
            reply = _client(who).get(link)
            self.assertEqual((reply.status_code, reply.content), (404, b""), f"{who or 'nobody'} is not told")

    def test_01_1157_expired_unknown_and_dropped_links_404(self):
        """
        Scenario 1.1157: an expired link, an unknown id and a dropped area's link all answer 404
        When: the clock passes 15 minutes; an id never issued; anna's area dropped (sign-out)
        Then: 404 for each
        """
        link = self._link()
        with mock.patch.object(workspace, "_now", return_value=workspace._now() + workspace.LINK_SECONDS + 1):
            self.assertEqual(_client("anna").get(link).status_code, 404, "expired")
        self.assertEqual(_client("anna").get(workspace.FILES_PREFIX + "nope").status_code, 404, "unknown")
        link = self._link()
        private.forget("anna")
        self.assertEqual(_client("anna").get(link).status_code, 404, "the area left at sign-out")

    def test_01_1158_ui_download_file_from_a_handler(self):
        """
        Scenario 1.1158: a handler returning ui.download(file=handle) sends the browser a link to the route
        When: ExportState.export runs as anna
        Then: one download whose url ends with a FILES_PREFIX link and whose filename is plan.csv; the link serves anna
        """
        result = testing.run(ExportState, "export", user="anna")
        self.assertEqual(len(result.downloads), 1, "one download")
        sent = result.downloads[0]
        self.assertIn(workspace.FILES_PREFIX, sent.url)
        self.assertEqual(sent.filename, "plan.csv")
        path = sent.url[sent.url.index(workspace.FILES_PREFIX):]
        self.assertEqual(_client("anna").get(path).content, b"a,b\n1,2\n")

    def test_01_1159_download_takes_one_form(self):
        """
        Scenario 1.1159: ui.download takes url=, data= or file=, and file= is a staged file's handle
        When: ui.download(file="plan.csv"); ui.download(file=h, url="/x")
        Then: TypeError for a name instead of a handle; ValueError for two forms at once
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        handle = area.stage_file("plan.csv", b"x")
        with self.assertRaises(TypeError):
            ui.download(file="plan.csv")
        with self.assertRaises(ValueError):
            ui.download(file=handle, url="/x")
```

If `testing.run` does not run with a router that carries a host, `_backend_origin_of` returns `""` and the url is
the bare path; the test accepts both (it searches for `FILES_PREFIX`).

- [ ] **Step 2: Run and see them fail** — `RUN lex/test_project/tests/init/test_1fg_ui_workspace_downloads.py`;
Expected: `AttributeError: ... has no attribute 'issue_link'`.

- [ ] **Step 3: Links and the route's handler in `workspace.py`**

```python
FILES_PREFIX = "/_lex/ui/files/"
LINK_SECONDS = 15 * 60


@dataclasses.dataclass(frozen=True)
class _Link:
    area: Area
    name: str
    expires: float


_LINKS: dict[str, _Link] = {}


def issue_link(handle: StagedFile) -> str:
    """A link to a staged file, valid for :data:`LINK_SECONDS` or until its area is dropped: the route's path."""
    import secrets

    with _LOCK:
        area = next((one for one in _AREAS.values() if one.ident == handle.area and not one.dropped), None)
        if area is None or handle.name not in area._files:
            raise private.Gone()
        now = _now()
        for ident, link in list(_LINKS.items()):
            if link.expires < now or link.area.dropped:
                del _LINKS[ident]
        ident = secrets.token_urlsafe(32)
        _LINKS[ident] = _Link(area, handle.name, now + LINK_SECONDS)
        return FILES_PREFIX + ident


def _forget_links(area: Area) -> None:
    for ident, link in list(_LINKS.items()):
        if link.area is area:
            del _LINKS[ident]


_ON_DROP.append(_forget_links)


async def serve(scope: Any, principal: Any = None) -> Any:
    """``GET /_lex/ui/files/<id>``: the file, streamed, to its area's person only; 404 for everything else."""
    from starlette.requests import Request
    from starlette.responses import FileResponse, Response

    from lex.lex_app.reflex import session

    missing = Response(status_code=404, headers={"Cache-Control": "no-store"})
    ident = str(scope.get("path") or "")[len(FILES_PREFIX):]
    with _LOCK:
        link = _LINKS.get(ident)
        if link is None or link.expires < _now() or link.area.dropped:
            return missing
        area, name = link.area, link.name
    try:
        who = await (principal or session._request_principal)(Request(scope))
    except Exception:  # noqa: BLE001 - nobody known
        return missing
    if not who or who != area.owner:
        return missing
    try:
        path = area.path_of(name)
    except private.Gone:
        return missing
    if not path.is_file():
        return missing
    return FileResponse(path, filename=name, content_disposition_type="attachment",
                        headers={"Cache-Control": "no-store"})
```

`FileResponse` streams in 64 KB chunks.

- [ ] **Step 4: The route in `session.transformer`**

In `asgi`, after the `_ROUTES` branch:

```python
        if kind == "http" and path.startswith(workspace.FILES_PREFIX) and scope.get("method") in ("GET", "HEAD"):
            response = await workspace.serve(scope)
            await response(scope, receive, send)
            return
```

with `from lex.lex_app.reflex.ui import workspace` imported inside `transformer` (lazily, as the module does for
its other lex.ui imports).

- [ ] **Step 5: `ui.download(file=)` in `results.py`**

```python
def download(*, url: str | None = None, filename: str | None = None, data: Any = None, file: Any = None) -> Download:
    """Hand the user a file: by ``url``, ``data`` with a ``filename``, or ``file`` -- a staged file of a
    ``ui.workspace`` area, streamed by lex-app to its owner only. The browser is told what the file is from
    its name (``report.pdf`` is a PDF)."""
    if file is not None:
        from lex.lex_app.reflex.ui import context, workcopy, workspace
        from lex.lex_app.reflex import session

        if not isinstance(file, workspace.StagedFile):
            raise TypeError(f"ui.download(file=) takes a staged file's handle (area.stage_file(...)); got {file!r}")
        if url is not None or data is not None:
            raise ValueError("ui.download() takes one of url=, data= or file=")
        path = workspace.issue_link(file)
        inv = context.active()
        origin = session._backend_origin_of(workcopy.raw(inv.live)) if inv is not None else ""
        return Download(origin + path, filename or file.name, None, None)
    if url is None and data is None:
        raise ValueError("ui.download() needs url=, data= or file=")
    import mimetypes

    kind = mimetypes.guess_type(filename)[0] if (data is not None and filename) else None
    return Download(url, filename, data, kind)
```

- [ ] **Step 6: Run** — `RUN lex/test_project/tests/init/test_1fg_ui_workspace_downloads.py lex/test_project/tests/init/test_1cc_ui_results_and_pools.py lex/test_project/tests/init/test_1bx_reflex_sign_in_handoff.py`; Expected: PASS.

- [ ] **Step 7: Plan shards and commit** — letter `fg`, title `'ui.download(file=): a staged file streamed to its
owner only; 404 for anyone else, an expired link or a dropped area'`, `'1.1155-1.1159'`, type E, `pass: 5`,
`max_scenario: 1159`. Commit: `feat(reflex): lex.ui - owner-only streamed downloads of staged files`.

---

### Task 6: `ui.Stopped` — the stop raised into the job's body

**Files:**
- Modify: `lex/lex_app/reflex/ui/handlers.py` (`Stopped`, `_Return.stopped`, `_drive.body`, `_Reporter.__call__`,
  the action/load/job consumers of `_Return`)
- Modify: `lex/ui.py` (export `Stopped`)
- Test: `lex/test_project/tests/init/test_1fh_ui_job_stopped.py`
- Plan shards: letter `fh`, scenarios 1.1160–1.1163

**Interfaces:**
- Produces:
  - `handlers.Stopped(GeneratorExit)`, exported as `ui.Stopped`.
  - `_Return(value, stopped: bool = False)`. On a stop, `_drive` yields `_Return(returned_value_or_None,
    stopped=True)`.
  - The job wrapper keeps the stopped body's returned text as `stopped_with: str` (used in Task 8).

- [ ] **Step 1: Write the failing tests**

```python
"""ui.Stopped: Stop reaches the job's body as an exception it can catch, between units.

Intent: a job that writes in units must know where Stop caught it, to record what it did not reach. Stop still
takes effect only at the next yield or self.progress call, so a unit in flight completes. ui.Stopped subclasses
GeneratorExit, so `except Exception` never swallows it and code catching GeneratorExit keeps working. A regression
loses the body's record, swallows the stop, or lets a body keep yielding after it.
Cluster 1fh -- scenarios 1.1160-1.1163. Type: U.
Covers: lex/lex_app/reflex/ui/handlers.py (Stopped, _drive, _Reporter).
Run: python -m lex pytest lex/test_project/tests/init/test_1fh_ui_job_stopped.py -v
"""

from __future__ import annotations

import asyncio
import threading
import time

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import testing

pytestmark = pytest.mark.init

GO = threading.Event()
SEEN: dict = {}


class UnitsState(ui.State):
    """Jobs that work in units."""

    @ui.job
    def catching(self):
        done = 0
        try:
            for _ in range(50):
                GO.wait(5)
                done += 1
                yield ui.progress(done / 50, f"{done} sent")
        except ui.Stopped:
            SEEN["not_sent"] = 50 - done
            return "Stopped. The rest was not sent."

    @ui.job
    def reraising(self):
        try:
            for _ in range(50):
                GO.wait(5)
                yield
        except ui.Stopped:
            SEEN["reraised"] = True
            raise

    @ui.job
    def swallowing(self):
        for _ in range(50):
            try:
                GO.wait(5)
                yield
            except Exception:  # noqa: BLE001 - must not catch the stop
                SEEN["swallowed"] = True

    @ui.job
    def going_on(self):
        try:
            while True:
                GO.wait(5)
                yield
        except ui.Stopped:
            yield                  # wrong: yields after the stop

    @ui.job
    def by_callback(self):
        try:
            for step in range(100):
                GO.wait(5)
                self.progress(step / 100, "working")
        except ui.Stopped:
            SEEN["callback"] = step
            return "Stopped at a step"


async def _stop_after_start(h, handler):
    future = await h.send(UnitsState, handler)
    deadline = time.monotonic() + 5
    while not (await h.fields(UnitsState))["ui_running"].get(f"UnitsState.{handler}"):
        if time.monotonic() > deadline:
            raise AssertionError(f"{handler} never started")
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.05)
    await (await h.send(ui.State, "ui_cancel", key=f"UnitsState.{handler}"))
    await future
    return await h.fields(UnitsState)


class TestCluster01fh_Stopped(SimpleTestCase):
    """Cluster 1fh: ui.Stopped."""

    def setUp(self):
        SEEN.clear()
        GO.set()

    def test_01_1160_caught_and_recorded(self):
        """
        Scenario 1.1160: a body catches ui.Stopped, records what it did not reach, and returns; the run ends stopped
        When: catching is started and Stop pressed
        Then: SEEN["not_sent"] is between 1 and 49; the job is not running and not failed
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/")
                fields = await _stop_after_start(h, "catching")
                self.assertTrue(0 < SEEN.get("not_sent", 0) < 50, f"recorded: {SEEN}")
                self.assertNotIn("UnitsState.catching", fields["ui_running"], "not running")
                self.assertNotIn("UnitsState.catching", fields["ui_failed"], "a stop is not a failure")

        asyncio.run(scenario())

    def test_01_1161_reraised_and_not_swallowed(self):
        """
        Scenario 1.1161: re-raising ends the run as stopped; `except Exception` does not catch ui.Stopped
        When: reraising and swallowing are each stopped
        Then: SEEN["reraised"] is True; SEEN has no "swallowed"; neither job is failed
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/")
                for handler in ("reraising", "swallowing"):
                    fields = await _stop_after_start(h, handler)
                    self.assertNotIn(f"UnitsState.{handler}", fields["ui_failed"], f"{handler} ended stopped")
                self.assertTrue(SEEN.get("reraised"), "the body saw the stop")
                self.assertNotIn("swallowed", SEEN, "except Exception does not catch ui.Stopped")
                self.assertTrue(issubclass(ui.Stopped, GeneratorExit), "ui.Stopped is a GeneratorExit")

        asyncio.run(scenario())

    def test_01_1162_yield_after_stop_fails(self):
        """
        Scenario 1.1162: a body that yields again after the stop fails with an error saying so
        When: going_on is stopped
        Then: the job is failed ("Something went wrong" with a reference); the log names "went on after it was stopped"
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/")
                with self.assertLogs("lex.lex_app.reflex.ui.handlers", level="ERROR") as logs:
                    fields = await _stop_after_start(h, "going_on")
                self.assertIn("Something went wrong", fields["ui_failed"].get("UnitsState.going_on", ""))
                self.assertIn("went on after it was stopped", "\n".join(logs.output))

        asyncio.run(scenario())

    def test_01_1163_self_progress_raises_stopped(self):
        """
        Scenario 1.1163: self.progress raises ui.Stopped after Stop, so a library callback stops too
        When: by_callback is stopped
        Then: SEEN["callback"] is recorded; the run is not failed
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/")
                fields = await _stop_after_start(h, "by_callback")
                self.assertIn("callback", SEEN, "the callback raised ui.Stopped into the body")
                self.assertNotIn("UnitsState.by_callback", fields["ui_failed"])

        asyncio.run(scenario())
```

- [ ] **Step 2: Run and see them fail** — `RUN lex/test_project/tests/init/test_1fh_ui_job_stopped.py`;
Expected: `AttributeError: module 'lex.ui' has no attribute 'Stopped'`.

- [ ] **Step 3: Implement**

In `handlers.py`:

```python
class Stopped(GeneratorExit):
    """Raised into a job's body at its next ``yield`` or ``self.progress(...)`` once it was stopped.

    A ``GeneratorExit``: ``except Exception`` does not catch it. Catch it to record what the job did not reach,
    then return (a text becomes the run's message) or re-raise; either way the run ends as stopped.
    """


_WENT_ON = ("the job went on after it was stopped: after ui.Stopped, return or re-raise; do not yield again.")
```

`_Return` becomes:

```python
@dataclasses.dataclass
class _Return:
    value: Any
    stopped: bool = False
```

Delete `_STOPPED`; add a small holder `@dataclasses.dataclass class _StoppedWith: value: Any`.

`_Reporter.__call__`: `raise Stopped` instead of `raise GeneratorExit`.

In `_drive.body`, replace the generator loop and the `except GeneratorExit` with:

```python
                    out = fn(target, *args, **kwargs)
                    if not inspect.isgenerator(out):
                        if reports_to is not None and reports_to.stopped:
                            return _StoppedWith(out)     # self.progress raised the stop, the body caught it
                        return out
                    try:
                        while True:
                            if emit(next(out)):
                                try:
                                    out.throw(Stopped())
                                except GeneratorExit:      # re-raised (ui.Stopped is one)
                                    return _StoppedWith(None)
                                except StopIteration as done:
                                    return _StoppedWith(done.value)
                                out.close()
                                raise RuntimeError(_WENT_ON)
                    except StopIteration as done:
                        return done.value
                except GeneratorExit:
                    with lock:
                        stopped = halted or (reports_to is not None and reports_to.stopped)
                    if stopped:              # self.progress raised the stop, and the body let it through
                        return _StoppedWith(None)
                    raise
```

and the end of `_drive`:

```python
    value = await task
    if isinstance(value, _StoppedWith):
        yield _Return(value.value, stopped=True)
    else:
        yield _Return(value)
```

`emit` must return `True` (stop) for the step on which Stop arrived; it already does through `step.stop`.

Consumers:
- `action`: `results.split(step.value, ...)` → `results.split(None if getattr(step, "stopped", False) else
  step.value, ...)`.
- `load`: same.
- `job`: before `found, report = ...`, add

```python
                            if final and step.stopped:
                                stopped = True
                                stopped_with = step.value if isinstance(step.value, str) else ""
                                found, report = [], None
                            else:
                                found, report = (...existing expression...)
```

and declare `stopped_with = ""` beside `stopped = False`. A stopped run's returned text is shown as an info
toast when the job has no `workspace=` (Task 8 records it instead): after the steps loop,

```python
                    if stopped and stopped_with and job_workspace is None:
                        for event in results.to_events([results.toast(stopped_with)]):
                            yield event
```

(`job_workspace` is introduced in Task 7; until then write `if stopped and stopped_with:`.)

Export `Stopped` from `lex/ui.py`
(`from lex.lex_app.reflex.ui.handlers import Stopped, action, custom, job, load`) with a docstring row:

```
``ui.Stopped``              raised into a job's body at its next yield once it was stopped; catch it
                            to record what was not reached, then return a sentence or re-raise
```

- [ ] **Step 4: Run** — `RUN lex/test_project/tests/init/test_1fh_ui_job_stopped.py lex/test_project/tests/init/test_1ci_ui_job.py lex/test_project/tests/init/test_1ch_ui_action.py lex/test_project/tests/init/test_1cj_ui_load.py lex/test_project/tests/init/test_1dw_ui_job_limit.py`; Expected: PASS.

- [ ] **Step 5: Plan shards and commit** — letter `fh`, title `'ui.Stopped: Stop raised into a job''s body between
units; caught, re-raised, never swallowed; no yield after it'`, `'1.1160-1.1163'`, `pass: 4`,
`max_scenario: 1163`. Commit: `feat(reflex): lex.ui - ui.Stopped, the stop raised into a job's body`.

---

### Task 7: Job options `workspace=`, `claim=`, `one_at_a_time=`, `wait=`

**Files:**
- Modify: `lex/lex_app/reflex/ui/handlers.py` (`job` signature, validation, pin, claim, release)
- Test: `lex/test_project/tests/init/test_1fi_ui_job_workspace_claims.py`
- Plan shards: letter `fi`, scenarios 1.1164–1.1168

**Interfaces:**
- Consumes: `workspace.reach_for`, `Area.pin/unpin`, `workspace.Operation`, `try_take`, `release`,
  `busy_message` (Tasks 2–3); `Invocation.operation`.
- Produces:
  - `job(fn=None, *, requires=None, stop_on_leave=False, limit=None, workspace=None, claim=None,
    one_at_a_time="tab", wait=0, confirm=None, on_end=None)`. (`confirm` and `on_end` are accepted and stored in
    `__ui_options__` here; Tasks 8–9 act on them.)
  - `handlers._JOB_WORKSPACE: dict[str, str]` (job key → workspace name), for Task 8.
  - Inside the wrapper: `area` (the pinned area or `None`), `op` (the run's `Operation`).

- [ ] **Step 1: Write the failing tests**

```python
"""@ui.job(workspace=, claim=, one_at_a_time=, wait=): a job pins its area and excludes others by claim.

Intent: a tool's write job must keep its working data while it runs, and must not run beside another operation
over the same data -- in the tab, or (one_at_a_time="user") in any of the person's tabs. A refused start says what
is running. Bad combinations stop start-up. A regression drops the area mid-run, lets a read job run beside the
write, or leaves a claim taken after the job ended.
Cluster 1fi -- scenarios 1.1164-1.1168. Type: U.
Covers: lex/lex_app/reflex/ui/handlers.py (job).
Run: python -m lex pytest lex/test_project/tests/init/test_1fi_ui_job_workspace_claims.py -v
"""

from __future__ import annotations

import asyncio
import threading
import time
from unittest import mock

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, testing, workspace

pytestmark = pytest.mark.init

TOOL = ui.workspace("tool-1fi")
GATE = threading.Event()


class SyncState(ui.State):
    """A read pass and a write sharing the claim "write"."""

    @ui.job(workspace=TOOL, claim="write")
    def write(self):
        self.workspace(TOOL)["wrote"] = True
        GATE.wait(5)
        yield

    @ui.job(workspace=TOOL, claim="write")
    def read_pass(self):
        self.workspace(TOOL)["read"] = True

    @ui.job(workspace=TOOL, claim="write", one_at_a_time="user")
    def send(self):
        GATE.wait(5)
        yield

    @ui.job(workspace=TOOL, claim="write", wait=2)
    def patient(self):
        self.workspace(TOOL)["patient"] = True


async def _started(h, state, handler):
    future = await h.send(state, handler)
    deadline = time.monotonic() + 5
    while not (await h.fields(state))["ui_running"].get(f"{state.__name__}.{handler}"):
        if time.monotonic() > deadline:
            raise AssertionError(f"{handler} never started")
        await asyncio.sleep(0.01)
    return future


class TestCluster01fi_JobClaims(SimpleTestCase):
    """Cluster 1fi: job options for the workspace."""

    def setUp(self):
        workspace.clear()
        private.clear()
        GATE.clear()

    def test_01_1164_pinned_while_running(self):
        """
        Scenario 1.1164: a job's area is pinned while it runs: sign-out waits for it
        Given: write is running for anna
        When: anna signs out (private.forget) mid-run, then the job ends
        Then: the area still holds "wrote" during the run, and is dropped after the end
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                future = await _started(h, SyncState, "write")
                private.forget("anna")
                area = workspace.find(TOOL.name, tab=h.token, owner="anna")
                self.assertIsNotNone(area, "pinned: not dropped mid-run")
                GATE.set()
                await future
                self.assertIsNone(workspace.find(TOOL.name, tab=h.token, owner="anna"), "dropped after the end")

        asyncio.run(scenario())

    def test_01_1165_shared_claim_refuses_with_the_jobs_name(self):
        """
        Scenario 1.1165: a read job sharing the write's claim is refused while the write runs, naming it
        Given: write is running; its button says "Send the plan"
        When: read_pass is pressed in the same tab
        Then: read_pass is refused "Send the plan is running in this tab. Try again when it has finished." and did not run
        """
        from lex.lex_app.reflex.ui import runs

        runs.name_job(SyncState.write, "Send the plan")

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                future = await _started(h, SyncState, "write")
                await (await h.send(SyncState, "read_pass"))
                failed = (await h.fields(SyncState))["ui_failed"].get("SyncState.read_pass", "")
                self.assertEqual(failed, "Send the plan is running in this tab. Try again when it has finished.")
                GATE.set()
                await future
                self.assertNotIn("read", workspace.find(TOOL.name, tab=h.token, owner="anna"), "read_pass never ran")

        asyncio.run(scenario())

    def test_01_1166_one_at_a_time_user_spans_tabs(self):
        """
        Scenario 1.1166: one_at_a_time="user" refuses a start in the person's other tab
        Given: send running in anna's tab1
        When: anna presses send in tab2
        Then: tab2's run is refused "... is running in another of your tabs. ..."
        """
        async def scenario():
            async with testing.Harness(user="anna", token="tab1") as one:
                await one.open_tab("/")
                future = await _started(one, SyncState, "send")
                async with testing.Harness(user="anna", token="tab2") as two:
                    await two.open_tab("/")
                    await (await two.send(SyncState, "send"))
                    failed = (await two.fields(SyncState))["ui_failed"].get("SyncState.send", "")
                    self.assertIn("is running in another of your tabs", failed)
                GATE.set()
                await future

        asyncio.run(scenario())

    def test_01_1167_wait_and_release(self):
        """
        Scenario 1.1167: wait= lets a start wait for the claim; the claim is released at every end
        Given: write running; patient pressed (wait=2)
        When: write ends 0.2 s later
        Then: patient runs; afterwards the claim is free (try_take succeeds)
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                future = await _started(h, SyncState, "write")
                waiting = await h.send(SyncState, "patient")
                await asyncio.sleep(0.2)
                GATE.set()
                await future
                await waiting
                area = workspace.find(TOOL.name, tab=h.token, owner="anna")
                self.assertTrue(area.get("patient"), "patient ran after waiting")
                taken, _ = workspace.try_take(area, "write", object())
                self.assertTrue(taken, "the claim was released")

        asyncio.run(scenario())

    def test_01_1168_bad_combinations_stop_start_up(self):
        """
        Scenario 1.1168: claim= without workspace=, a bad one_at_a_time, a bad wait stop start-up
        When: each is declared
        Then: TypeError or ValueError naming the option
        """
        cases = [({"claim": "write"}, TypeError, "workspace="),
                 ({"workspace": TOOL, "claim": "w", "one_at_a_time": "all"}, ValueError, "one_at_a_time"),
                 ({"workspace": TOOL, "claim": "w", "wait": -1}, ValueError, "wait"),
                 ({"workspace": "sync"}, TypeError, "ui.workspace")]
        for options, error, words in cases:
            with self.subTest(options=options), self.assertRaisesRegex(error, words):
                ui.job(**options)(lambda self: None)
```

- [ ] **Step 2: Run and see them fail** — Expected: `TypeError: job() got an unexpected keyword argument
'workspace'`.

- [ ] **Step 3: Implement in `handlers.job`**

Signature and validation (before `def decorate`):

```python
def job(fn: Callable[..., Any] | None = None, *, requires: Any = None, stop_on_leave: bool = False,
        limit: int | None = None, workspace: Any = None, claim: str | None = None, one_at_a_time: str = "tab",
        wait: float = 0, confirm: Any = None, on_end: Any = None) -> Any:
    ...existing limit check...
    from lex.lex_app.reflex.ui import workspace as workspaces

    if workspace is not None and not isinstance(workspace, workspaces.Workspace):
        raise TypeError(f"@ui.job(workspace=) takes a ui.workspace declared at module level; got {workspace!r}")
    if claim is not None and workspace is None:
        raise TypeError("@ui.job(claim=) needs workspace=: a claim is held in the job's area. "
                        "Write @ui.job(workspace=SYNC, claim=\"write\").")
    if one_at_a_time not in ("tab", "user"):
        raise ValueError(f"@ui.job(one_at_a_time=) is \"tab\" or \"user\"; got {one_at_a_time!r}")
    if isinstance(wait, bool) or not isinstance(wait, (int, float)) or wait < 0:
        raise ValueError(f"@ui.job(wait=) is how many seconds a start waits for the claim: 0 or more; got {wait!r}")
```

In `decorate`: `if workspace is not None: _JOB_WORKSPACE[key] = workspace.name` (module-level
`_JOB_WORKSPACE: dict[str, str] = {}`).

In `wrapper`, after the `limit` place is taken and before `forms.receive`:

```python
                    if failure is None and workspace is not None:
                        area = workspaces.reach_for(workspace, tab=token, owner=session.user.id)
                        area.pin()
                        pinned = True
                        op = workspaces.Operation(label=runs.words_of(fn), tab=token)
                        if claim is not None:
                            deadline = time.monotonic() + float(wait)
                            while True:
                                taken, other = workspaces.try_take(area, claim, op, one_at_a_time)
                                if taken:
                                    claimed = True
                                    break
                                if time.monotonic() >= deadline:
                                    failure = busy = results.Refuse(workspaces.busy_message(other, tab=token))
                                    break
                                await asyncio.sleep(0.05)
```

Declare `area = None; op = None; pinned = False; claimed = False` with the other locals. Set
`inv.operation = op` where `inv` is built. In `wind_up`'s `finally`:

```python
                    if claimed:
                        workspaces.release(area, claim, op, one_at_a_time)
                    if pinned:
                        area.unpin()
```

(before `runs.release`). Add `workspace=..., claim=..., one_at_a_time=..., wait=..., confirm=..., on_end=...` to
`_mark(...)` options and to `wrapper.__ui_again__`'s `functools.partial`.

Rename the local `workspace` parameter's module import to `workspaces` everywhere in `job` to avoid shadowing.
Set `job_workspace = workspace` for Task 6's toast condition.

- [ ] **Step 4: Run** — `RUN lex/test_project/tests/init/test_1fi_ui_job_workspace_claims.py lex/test_project/tests/init/test_1ci_ui_job.py lex/test_project/tests/init/test_1dw_ui_job_limit.py lex/test_project/tests/init/test_1dc_ui_mixin_handlers.py`; Expected: PASS.

- [ ] **Step 5: Plan shards and commit** — letter `fi`, title `'@ui.job(workspace=, claim=, one_at_a_time=, wait=):
the area pinned while it runs; claims refused in the job''s words; bad combinations stop start-up'`,
`'1.1164-1.1168'`, `pass: 5`, `max_scenario: 1168`. Commit: `feat(reflex): lex.ui - a job pins its workspace and
takes a claim`.

---

### Task 8: The recorded outcome, `ui.outcome`, `on_end`, and the restart notice

**Files:**
- Create: `lex/lex_app/reflex/ui/pages/jobparts.py` (`OutcomeView`, `Outcome` part, `outcome()`)
- Modify: `lex/lex_app/reflex/ui/handlers.py` (`Outcome.reference`; record the ending; yield `OutcomeView.load`
  and `on_end`)
- Modify: `lex/lex_app/reflex/ui/workspace.py` (`Ending`, `record_ending`, `ending_of`)
- Modify: `lex/lex_app/reflex/ui/runs.py` (`sweep` records `ui_interrupted`; `mark_started` clears it)
- Modify: `lex/lex_app/reflex/ui/state.py` (`ui_interrupted: dict[str, str] = {}`)
- Modify: `lex/ui.py` (export `outcome`)
- Test: `lex/test_project/tests/init/test_1fj_ui_job_outcome.py`
- Plan shards: letter `fj`, scenarios 1.1169–1.1175

**Interfaces:**
- Consumes: `_JOB_WORKSPACE`, `stopped_with` (Task 6), `area` (Task 7).
- Produces:
  - `workspace.Ending(status: str, message: str, reference: str, ended: datetime)` (`status` in
    `"done"|"failed"|"stopped"|"interrupted"`); `Ending.as_dict() -> dict[str, str]` (`ended` ISO 8601 UTC).
  - `workspace.record_ending(area, job_key, ending)`, `workspace.ending_of(area, job_key) -> Ending | None`.
  - `jobparts.OutcomeView` (a `data.RowsNotStored` state; `endings: dict[str, dict]`, `load(key)`), and
    `ui.outcome(job_handler) -> Part`.
  - `handlers.Outcome` gains `reference: str = ""`.
  - `on_end=` resolves to a lex.ui action (a handler, or the name of a method of the job's state) and runs with
    the ending's `as_dict()`.

- [ ] **Step 1: Write the failing tests**

```python
"""@ui.job outcomes: every end of a workspace job is recorded, shown with ui.outcome, and handed to on_end.

Intent: a person leaving a long write and coming back (or reloading) must see how it ended -- done, failed with its
reference, stopped with the job's own words, or interrupted by a restart -- without the tool keeping its own
outcome memory and hidden trigger. The message is personal: it never goes into the state Reflex stores. A
regression loses the outcome on reload, stores it in Redis, or never runs the follow-up.
Cluster 1fj -- scenarios 1.1169-1.1175. Type: U.
Covers: lex/lex_app/reflex/ui/handlers.py (job outcome, on_end), lex/lex_app/reflex/ui/pages/jobparts.py
(OutcomeView, outcome), lex/lex_app/reflex/ui/runs.py (sweep, interrupted), lex/lex_app/reflex/ui/workspace.py
(record_ending).
Run: python -m lex pytest lex/test_project/tests/init/test_1fj_ui_job_outcome.py -v
"""

from __future__ import annotations

import asyncio
import pickle

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, runs, testing, workspace
from lex.lex_app.reflex.ui.pages import jobparts

pytestmark = pytest.mark.init

TOOL = ui.workspace("tool-1fj")
ENDS: list = []


class SendState(ui.State):
    """Jobs ending each way, with on_end recording what it was given."""

    @ui.job(workspace=TOOL, on_end="after")
    def ok(self):
        return "All 12 units sent."

    @ui.job(workspace=TOOL, on_end="after")
    def broken(self):
        raise RuntimeError("the other system is away")

    @ui.job(workspace=TOOL, on_end="after")
    def refused(self):
        raise ui.Refuse("Nothing to send.")

    @ui.action
    def after(self, ending: dict):
        ENDS.append(ending)

    @ui.job
    def plain(self):
        return None


class TestCluster01fj_Outcome(SimpleTestCase):
    """Cluster 1fj: outcomes."""

    def setUp(self):
        workspace.clear()
        private.clear()
        ENDS.clear()

    async def _ending(self, h, handler):
        await (await h.send(SendState, handler)).wait_all()
        area = workspace.find(TOOL.name, tab=h.token, owner="anna")
        return workspace.ending_of(area, f"SendState.{handler}")

    def test_01_1169_done_recorded_with_its_message(self):
        """
        Scenario 1.1169: a done run is recorded with the job's returned text and when it ended
        When: ok runs
        Then: status "done", message "All 12 units sent.", no reference, ended is UTC
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                ending = await self._ending(h, "ok")
                self.assertEqual((ending.status, ending.message, ending.reference), ("done", "All 12 units sent.", ""))
                self.assertEqual(ending.ended.utcoffset().total_seconds(), 0, "UTC")

        asyncio.run(scenario())

    def test_01_1170_failed_recorded_with_its_reference(self):
        """
        Scenario 1.1170: a failed run keeps the incident reference the person was shown; a refusal its own words
        When: broken runs; refused runs
        Then: broken: status "failed", message "Something went wrong. Reference: X", reference X;
              refused: status "failed", message "Nothing to send.", no reference
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                with self.assertLogs("lex.lex_app.reflex.ui.handlers", level="ERROR"):
                    ending = await self._ending(h, "broken")
                self.assertEqual(ending.status, "failed")
                self.assertTrue(ending.reference and ending.reference in ending.message, ending)
                ending = await self._ending(h, "refused")
                self.assertEqual((ending.status, ending.message, ending.reference), ("failed", "Nothing to send.", ""))

        asyncio.run(scenario())

    def test_01_1171_on_end_runs_for_each_end(self):
        """
        Scenario 1.1171: on_end runs after done and failed ends with the ending as a dict
        When: ok, then broken
        Then: ENDS holds two dicts, statuses done and failed, each with message, reference and ended
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                await self._ending(h, "ok")
                with self.assertLogs("lex.lex_app.reflex.ui.handlers", level="ERROR"):
                    await self._ending(h, "broken")
                self.assertEqual([e["status"] for e in ENDS], ["done", "failed"])
                self.assertEqual(set(ENDS[0]), {"status", "message", "reference", "ended"})

        asyncio.run(scenario())

    def test_01_1172_outcome_view_reads_it_and_never_stores_it(self):
        """
        Scenario 1.1172: ui.outcome's state reads the ending, and the state Reflex stores leaves it out
        Given: ok has ended for anna
        When: OutcomeView.load("SendState.ok") runs; the state is pickled as Reflex stores it
        Then: endings["SendState.ok"]["message"] is the job's text; the pickle does not contain it
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                await self._ending(h, "ok")
                await (await h.send(jobparts.OutcomeView, "load", key="SendState.ok"))
                view = await h._state(jobparts.OutcomeView)
                self.assertEqual(view.endings["SendState.ok"]["message"], "All 12 units sent.")
                self.assertNotIn(b"All 12 units sent.", pickle.dumps(view.__getstate__()), "never stored")

        asyncio.run(scenario())

    def test_01_1173_stopped_recorded_with_the_bodys_words(self):
        """
        Scenario 1.1173: a stopped run is recorded as stopped with the words the body returned; on_end runs
        Given: a job with workspace= that catches ui.Stopped and returns "Stopped. The rest was not sent."
        When: it is stopped
        Then: status "stopped", that message; ENDS has a "stopped" entry
        (Write the job in this test module like UnitsState.catching in test_1fh, with workspace=TOOL, on_end="after".)
        """

    def test_01_1174_restart_notice(self):
        """
        Scenario 1.1174: a run of a workspace job cut short by a restart shows the restart notice; on_end does not run
        Given: SendState.ok marked running under a boot that is gone (seed _ui_boots and ui_running)
        When: runs.sweep runs (as on the next page open); OutcomeView.load("SendState.ok")
        Then: ui_interrupted holds the notice; the view shows status "interrupted", "This run was interrupted when the
              server restarted."; ENDS is empty; a job without workspace= gets no notice
        """

    def test_01_1175_outcome_of_a_job_without_workspace_stops_start_up(self):
        """
        Scenario 1.1175: ui.outcome of a job declared without workspace= stops start-up
        When: ui.outcome(SendState.plain)
        Then: TypeError saying it needs workspace= and naming ui.failed/ui.running
        """
        with self.assertRaisesRegex(TypeError, r"workspace=.*ui\.failed"):
            ui.outcome(SendState.plain)
```

Write 1.1173 and 1.1174 fully while implementing, following the Given/When/Then above: 1.1173 reuses the
`_stop_after_start` helper from `test_1fh` (copy it into this module); 1.1174 seeds through `Harness.set_fields(
ui.State, ui_running={"SendState.ok": [""]}, _ui_boots={"SendState.ok|": "goneboot"})` and calls
`await runs.sweep(state, alive=lambda boot: False-returning coroutine)` on `await h._state(ui.State)`, then loads
`OutcomeView`.

- [ ] **Step 2: Run and see them fail** — Expected: `ImportError: cannot import name 'jobparts'`.

- [ ] **Step 3: Endings in `workspace.py`**

```python
@dataclasses.dataclass(frozen=True)
class Ending:
    """How a job's latest run ended: done, failed, stopped or interrupted."""

    status: str
    message: str
    reference: str
    ended: datetime.datetime

    def as_dict(self) -> dict[str, str]:
        return {"status": self.status, "message": self.message, "reference": self.reference,
                "ended": self.ended.isoformat()}


def record_ending(area: Area, job_key: str, ending: Ending) -> None:
    with _LOCK:
        if not area.dropped:
            area._endings[job_key] = ending


def ending_of(area: Area | None, job_key: str) -> Ending | None:
    if area is None:
        return None
    with _LOCK:
        return None if area.dropped else area._endings.get(job_key)
```

`Area.__init__`: `self._endings: dict[str, Ending] = {}`. Endings are short texts; they are not counted toward the
budget.

- [ ] **Step 4: Reference on `handlers.Outcome`; record and hand on at the end of a job**

`Outcome` gains `reference: str = ""`; in `_classify`'s error branch pass `reference=reference`.

In `job.wrapper`, keep the classified outcome in a local `ended_outcome: Outcome | None = None` (set in the
`except` branch). After the `try/except` and before `finally`, i.e. as the last thing a run that got as far as
starting does (also for a stopped run; not for a refusal before start — a claim or limit refusal is not a run):

```python
            if started and job_workspace is not None:
                from lex.lex_app.reflex.ui import workspace as workspaces

                if ended_outcome is not None:
                    ending = workspaces.Ending("failed", ended_outcome.message, ended_outcome.reference, _utcnow())
                elif stopped:
                    words = stopped_with or results.message("lex.ui.job.stopped", "Stopped.")
                    ending = workspaces.Ending("stopped", words, "", _utcnow())
                else:
                    words = returned if isinstance(returned, str) else results.message("lex.ui.job.done", "Done.")
                    ending = workspaces.Ending("done", words, "", _utcnow())
                workspaces.record_ending(area, key, ending)
                from lex.lex_app.reflex.ui.pages import jobparts

                yield jobparts.OutcomeView.load(key)
                follow = _on_end_handler(type(workcopy.raw(self)), on_end)
                if follow is not None:
                    yield follow(ending.as_dict())
```

with `returned` set from the final `_Return` step's value (`if final: returned = step.value`), `_utcnow =
lambda: datetime.datetime.now(datetime.timezone.utc)`, and:

```python
def _on_end_handler(state_cls: Any, on_end: Any) -> Any:
    """``on_end=``: a lex.ui action, given as itself or as the name of a method of the job's state (R1)."""
    if on_end is None:
        return None
    found = getattr(state_cls, on_end, None) if isinstance(on_end, str) else on_end
    if getattr(getattr(found, "fn", None), "__ui_kind__", "") != "action":
        raise TypeError(f"@ui.job(on_end={on_end!r}) is a @ui.action of a state (or the name of one of the job's "
                        f"state): it runs after the job ends, with the outcome.")
    return found
```

A job whose returned value is a `str` used to be passed to `results.split` (where a bare string is not a result).
Keep `results.split` seeing the value as before; only the ending reads `returned` as text. If `results.split`
raises on a bare `str` today, the `ok` job in the test returns its text through a `ui.toast` instead — check
`results.split` first and keep whichever is already allowed.

- [ ] **Step 5: `jobparts.py` — the view state and the part**

```python
"""Page parts of a job: its latest outcome (``ui.outcome``) and its review dialog (``ui.review``, Task 9)."""

from __future__ import annotations

import dataclasses
from typing import Any

import reflex as rx

from lex.lex_app.reflex.data import RowsNotStored
from lex.lex_app.reflex.ui.pages.parts import Build, Part


class OutcomeView(RowsNotStored, rx.State):
    """The outcomes shown on the page: personal words, sent to the browser, never stored with the state."""

    rows_not_stored = True
    _NOT_STORED = {"endings": dict}
    endings: dict[str, dict[str, str]] = {}
    _keys: list[str] = []

    @rx.event
    async def load(self, key: str = ""):
        """Read the latest outcome of each job shown (``key``: one more to show)."""
        from lex.lex_app.reflex.ui import context, handlers, workspace
        from lex.lex_app.reflex.ui.state import State

        if key and key not in self._keys:
            self._keys = [*self._keys, key]
        tab = str(self.router.session.client_token or "")
        owner = context.user_id_of(self)
        interrupted = dict((await self.get_state(State)).ui_interrupted)
        shown: dict[str, dict[str, str]] = {}
        for one in self._keys:
            name = handlers._JOB_WORKSPACE.get(one)
            ending = workspace.ending_of(workspace.find(name, tab=tab, owner=owner) if name else None, one)
            if ending is not None:
                shown[one] = ending.as_dict()
            elif one in interrupted:
                shown[one] = {"status": "interrupted", "message": interrupted[one], "reference": "", "ended": ""}
        self.endings = shown
        self._rows_dropped = False
        return None


_TONE = {"done": "success", "failed": "danger", "stopped": "warning", "interrupted": "warning"}
_WORD = {"done": "Done", "failed": "Failed", "stopped": "Stopped", "interrupted": "Interrupted"}


@dataclasses.dataclass(eq=False)
class Outcome(Part):
    key: str
    visible: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        import rfds

        from lex.lex_app.reflex.ui.pages.tables import restorer

        ending = OutcomeView.endings[self.key]
        status = ending["status"].to(str)
        shown = rx.hstack(
            rx.match(status, *[(word, rfds.badge(_WORD[word], tone=_TONE[word])) for word in _WORD], rx.fragment()),
            rx.text(ending["message"].to(str)),
            spacing="2", align="center",
        )
        return rx.fragment(
            rx.cond(OutcomeView.endings.contains(self.key), shown, rx.fragment()),
            restorer(OutcomeView),
            on_mount=OutcomeView.load(self.key),
        )


def outcome(job: Any, *, visible: Any = None) -> Outcome:
    """The latest outcome of ``job`` (a ``@ui.job`` declared with ``workspace=``): a status badge and its message."""
    from lex.lex_app.reflex.ui import handlers, runs

    fn = getattr(job, "fn", job)
    if getattr(fn, "__ui_kind__", "") != "job":
        raise TypeError(f"ui.outcome() takes a @ui.job; got {job!r}")
    key = runs.key_of(job)
    if key not in handlers._JOB_WORKSPACE:
        raise TypeError(f"ui.outcome({key}): the job is declared without workspace=, so no outcome is recorded. "
                        f"Declare @ui.job(workspace=...), or show ui.failed({key}) and ui.running({key}).")
    return Outcome(key, visible)
```

Check `rfds.badge`'s exact name and its tone parameter against `vocab.Status._render` (which renders `ui.status`)
and use the same call. `rx.fragment(on_mount=...)` must carry the mount event: if `rx.fragment` drops it, wrap in
`rx.box(..., on_mount=...)` as `vocab` does elsewhere. The reference is already inside the message
("Something went wrong. Reference: X"), so it is not shown twice.

Export `outcome` from `lex/ui.py` (`from lex.lex_app.reflex.ui.pages.jobparts import outcome`) with a docstring
row: ``ui.outcome``  the latest outcome of a ``@ui.job(workspace=)``: done, failed (with its reference),
stopped (with the job's words) or interrupted by a restart.

- [ ] **Step 6: The restart notice in `runs.py` and `state.py`**

`state.py`: `ui_interrupted: dict[str, str] = {}` beside `ui_failed` (with a comment: standard words only,
nothing personal).

`runs.sweep`, where a gone boot's marks are cleared:

```python
            from lex.lex_app.reflex.ui import handlers, results

            if key in handlers._JOB_WORKSPACE:
                s.ui_interrupted = {**dict(s.ui_interrupted), key: results.message(
                    "lex.ui.job.interrupted", "This run was interrupted when the server restarted.")}
```

`runs.mark_started`: `interrupted = dict(s.ui_interrupted); interrupted.pop(key, None); s.ui_interrupted =
interrupted` (guard with `if key in s.ui_interrupted` to avoid a needless delta).

- [ ] **Step 7: Run** — `RUN lex/test_project/tests/init/test_1fj_ui_job_outcome.py lex/test_project/tests/init/test_1ck_ui_stale_runs.py lex/test_project/tests/init/test_1ci_ui_job.py lex/test_project/tests/init/test_1fh_ui_job_stopped.py lex/test_project/tests/init/test_1fi_ui_job_workspace_claims.py`; Expected: PASS.

- [ ] **Step 8: Plan shards and commit** — letter `fj`, title `'@ui.job outcomes: done, failed, stopped and
interrupted recorded in the area, shown by ui.outcome without being stored, handed to on_end'`,
`'1.1169-1.1175'`, `pass: 7`, `max_scenario: 1175`. Commit: `feat(reflex): lex.ui - a job's recorded outcome,
ui.outcome and on_end`.

---

### Task 9: `confirm=ui.review(...)` — a review the server enforces with a one-time key

**Files:**
- Create: `lex/lex_app/reflex/ui/review.py` (`Review`, `Summary`, `review()`, `summary()`, key store)
- Modify: `lex/lex_app/reflex/ui/pages/jobparts.py` (`ReviewView`, `review_dialog`)
- Modify: `lex/lex_app/reflex/ui/pages/vocab.py` (`Button.click` opens the review for a reviewed job; a button
  `confirm=` on a reviewed job stops start-up)
- Modify: `lex/lex_app/reflex/ui/handlers.py` (`job`: `confirm=` validation; spend the key; `reviewed=`)
- Modify: `lex/ui.py` (export `review`, `summary`)
- Test: `lex/test_project/tests/init/test_1fk_ui_job_review.py`
- Plan shards: letter `fk`, scenarios 1.1176–1.1183

**Interfaces:**
- Consumes: `workspace.reach_for`, `Area` values, `runs.call_key`, `handlers._session`, `_drive`.
- Produces:
  - `review.review(title: str, *, summary: Any, acknowledge: Sequence[str] = (), type_word: str | None = None,
    snapshot: bool = False) -> Review` (exported as `ui.review`).
  - `review.summary(*facts, value: Any) -> Summary` (exported as `ui.summary`).
  - `review.issue(*, tab, owner, job, call) -> str`, `review.arm(key, *, tab, owner, ticked: int, typed: str) ->
    bool`, `review.cancel(key)`, `review.spend(key, *, tab, owner, job, call) -> str` (`"ok" | "spent" |
    "stale"`), `review.KEY_SECONDS = 15 * 60`.
  - `jobparts.ReviewView` (`open`, `tick`, `type_word`, `confirm`, `cancel` events) and
    `jobparts.review_dialog(ctx, button) -> event list`.
  - The job's body receives `reviewed=<snapshot value>` when `snapshot=True`.
  - The job's event takes the key as the keyword `ui_review`.

- [ ] **Step 1: Write the failing tests**

```python
"""@ui.job(confirm=ui.review(...)): what the person reviewed is what runs, exactly once, and nothing runs without it.

Intent: a write that changes another system must be reviewed first: the facts it will act on, the boxes the person
must tick, the word they must type. A button's confirm= question is only a dialog in the browser; a review is
enforced on the server with a one-time key bound to the tab, the person, the job and its arguments. A regression
runs the write twice from one review, runs it from a forged or stale key, runs it with no review at all, or runs
something other than what was shown.
Cluster 1fk -- scenarios 1.1176-1.1183. Type: U.
Covers: lex/lex_app/reflex/ui/review.py, lex/lex_app/reflex/ui/pages/jobparts.py (ReviewView),
lex/lex_app/reflex/ui/handlers.py (job confirm=), lex/lex_app/reflex/ui/pages/vocab.py (Button.click).
Run: python -m lex pytest lex/test_project/tests/init/test_1fk_ui_job_review.py -v
"""

from __future__ import annotations

import asyncio
from unittest import mock

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, review, testing, workspace
from lex.lex_app.reflex.ui.pages import jobparts

pytestmark = pytest.mark.init

TOOL = ui.workspace("tool-1fk")
SENT: list = []


class PlanState(ui.State):
    """A reviewed write."""

    def plan_summary(self, plan_id: str):
        area = self.workspace(TOOL)
        return ui.summary(ui.fact("Plan", plan_id), ui.fact("Units", 3), value={"plan": plan_id, "units": [1, 2, 3]})

    @ui.job(workspace=TOOL, claim="write",
            confirm=ui.review("Send the plan", summary="plan_summary", acknowledge=["I checked the amounts"],
                              type_word="SEND", snapshot=True))
    def send(self, plan_id: str, reviewed=None):
        SENT.append((plan_id, reviewed))


DIALOG = "plan-review"


class TestCluster01fk_Review(SimpleTestCase):
    """Cluster 1fk: reviews."""

    def setUp(self):
        workspace.clear()
        private.clear()
        review.clear()
        SENT.clear()

    async def _open(self, h, plan_id="P-7"):
        await (await h.send(jobparts.ReviewView, "open", dialog=DIALOG, job="PlanState.send", args=[plan_id])).wait_all()
        return await h._state(jobparts.ReviewView)

    async def _confirm(self, h, *, tick=True, word="SEND"):
        if tick:
            await (await h.send(jobparts.ReviewView, "tick", index=0, value=True))
        await (await h.send(jobparts.ReviewView, "set_typed", value=word))
        await (await h.send(jobparts.ReviewView, "confirm")).wait_all()

    def test_01_1176_facts_shown_from_the_server(self):
        """
        Scenario 1.1176: opening the review runs the summary on the server and shows its facts and checks
        When: the review of send("P-7") opens
        Then: facts [("Plan","P-7"),("Units","3")], one box to tick, the word asked; Confirm not ready
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                view = await self._open(h)
                self.assertEqual([(f["label"], f["value"]) for f in view.facts], [("Plan", "P-7"), ("Units", "3")])
                self.assertEqual(list(view.acknowledge), ["I checked the amounts"])
                self.assertEqual(view.type_word, "SEND")
                self.assertFalse(view.ready, "not ready before the box and the word")

        asyncio.run(scenario())

    def test_01_1177_confirm_runs_once_with_the_snapshot(self):
        """
        Scenario 1.1177: a confirmed review runs the job once, with what was reviewed as reviewed=
        When: the box is ticked, SEND typed, Confirm pressed
        Then: SENT == [("P-7", {"plan": "P-7", "units": [1, 2, 3]})]
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                await self._open(h)
                await self._confirm(h)
                self.assertEqual(SENT, [("P-7", {"plan": "P-7", "units": [1, 2, 3]})])

        asyncio.run(scenario())

    def test_01_1178_server_checks_ticks_and_word(self):
        """
        Scenario 1.1178: Confirm without the box ticked, or with the wrong word, does not start the job
        When: Confirm with no tick; Confirm with "send"
        Then: SENT stays empty both times
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                await self._open(h)
                await self._confirm(h, tick=False)
                await self._confirm(h, tick=True, word="send")
                self.assertEqual(SENT, [], "the server checked the box and the word")

        asyncio.run(scenario())

    def test_01_1179_second_press_with_the_same_key_ignored(self):
        """
        Scenario 1.1179: sending the job again with the spent key is ignored, without a message
        Given: a confirmed review ran send once
        When: the job's event is sent again with the same ui_review key
        Then: SENT has one entry; no failure is shown
        """

    def test_01_1180_stale_foreign_or_forged_keys_refused(self):
        """
        Scenario 1.1180: a key past 15 minutes, another person's key, and a made-up key are refused in words
        When: send("P-7", ui_review=<each>) is sent straight to the server
        Then: SENT stays empty; ui_failed["PlanState.send"] is "This review is no longer current. Open it again."
        """

    def test_01_1181_no_key_no_run(self):
        """
        Scenario 1.1181: the job cannot start without a review, even by an event sent straight to the server
        When: send("P-7") is sent with no ui_review
        Then: SENT stays empty; the stale-review refusal is shown
        """

    def test_01_1182_cancel_ends_the_key(self):
        """
        Scenario 1.1182: cancelling the dialog makes its key unusable
        When: the review opens, is cancelled, and the job is then sent with that key
        Then: refused as no longer current
        """

    def test_01_1183_bad_combinations_stop_start_up(self):
        """
        Scenario 1.1183: snapshot=True without workspace=, and a button confirm= on a reviewed job, stop start-up
        When: @ui.job(confirm=ui.review(..., snapshot=True)) without workspace=; a page with
              ui.button("Send", PlanState.send, "P-7", confirm="Send it?")
        Then: TypeError naming workspace=; PageError naming the button and ui.review
        """
```

Write 1.1179–1.1183 fully while implementing, from the Given/When/Then above. For "sent straight to the server"
use `h.send(PlanState, "send", plan_id="P-7", ui_review=key)`. For the stale key use
`mock.patch.object(review, "_now", return_value=review._now() + review.KEY_SECONDS + 1)`. For another person's key,
issue it with `review.issue(tab=h.token, owner="bob", job="PlanState.send", call=...)`. For the page check, build
the page through the same helper `test_1cs_ui_page_kinds.py` uses to build a page and expect `PageError`.

- [ ] **Step 2: Run and see them fail** — Expected: `AttributeError: module 'lex.ui' has no attribute 'review'`.

- [ ] **Step 3: `review.py`**

```python
"""``ui.review``: what a person checks before a job that changes something runs, enforced on the server.

Opening the review issues a one-time key held in this process, bound to the tab, the person, the job and its
arguments, for :data:`KEY_SECONDS` or until the dialog is cancelled. Confirm arms it once every box is ticked and
the word typed (checked here, on the server). The job starts only with an armed, unspent key, and spends it.
"""

from __future__ import annotations

import dataclasses
import secrets
import threading
import time
from typing import Any, Sequence

KEY_SECONDS = 15 * 60


def _now() -> float:
    return time.monotonic()


@dataclasses.dataclass(frozen=True)
class Review:
    title: str
    summary: Any                # a method of the job's state, or its name (R1)
    acknowledge: tuple[str, ...] = ()
    type_word: str | None = None
    snapshot: bool = False


@dataclasses.dataclass(frozen=True)
class Summary:
    facts: tuple
    value: Any


def review(title: str, *, summary: Any, acknowledge: Sequence[str] = (), type_word: str | None = None,
           snapshot: bool = False) -> Review:
    """A review before a job runs: ``@ui.job(confirm=ui.review("Send the plan", summary="plan_summary"))``.

    ``summary`` is a method of the job's state (or its name), run on the server when the review opens with the
    job's arguments; it returns the facts to show (``ui.fact``), or with ``snapshot=True`` ``ui.summary(*facts,
    value=...)``, whose value is what the job then receives as ``reviewed=``. ``acknowledge`` lines are boxes to
    tick; ``type_word`` a word to type. Confirm is enabled when all are done, and the server checks them again.
    """
    if not isinstance(title, str) or not title.strip():
        raise ValueError("ui.review() takes the review's title first: ui.review(\"Send the plan\", summary=...)")
    if summary is None:
        raise ValueError("ui.review(summary=) is the method that returns what the person reviews")
    lines = tuple(acknowledge)
    if not all(isinstance(line, str) and line.strip() for line in lines):
        raise TypeError("ui.review(acknowledge=) is a list of sentences to tick")
    if type_word is not None and (not isinstance(type_word, str) or not type_word.strip()):
        raise TypeError("ui.review(type_word=) is the word to type, such as \"SEND\"")
    return Review(title, summary, lines, type_word, bool(snapshot))


def summary(*facts: Any, value: Any) -> Summary:
    """What a review shows (``facts``) and the value the job receives as ``reviewed=`` (``snapshot=True``)."""
    return Summary(tuple(facts), value)


@dataclasses.dataclass
class _Key:
    tab: str
    owner: str
    job: str
    call: str
    issued: float
    needs: tuple[int, str | None]       # how many boxes, which word
    state: str = "open"                 # open, armed, spent


_KEYS: dict[str, _Key] = {}
_LOCK = threading.Lock()


def _prune(now: float) -> None:
    for key, held in list(_KEYS.items()):
        if now - held.issued > KEY_SECONDS:
            del _KEYS[key]


def issue(*, tab: str, owner: str, job: str, call: str, boxes: int = 0, word: str | None = None) -> str:
    key = secrets.token_urlsafe(32)
    with _LOCK:
        now = _now()
        _prune(now)
        _KEYS[key] = _Key(tab, owner, job, call, now, (boxes, word))
    return key


def arm(key: str, *, tab: str, owner: str, ticked: int, typed: str) -> bool:
    """Confirm arrived: arm the key when every box is ticked and the word matches. False otherwise."""
    with _LOCK:
        held = _KEYS.get(key)
        if held is None or held.state != "open" or (held.tab, held.owner) != (tab, owner) \
                or _now() - held.issued > KEY_SECONDS:
            return False
        boxes, word = held.needs
        if ticked < boxes or (word is not None and typed.strip() != word):
            return False
        held.state = "armed"
        return True


def cancel(key: str) -> None:
    with _LOCK:
        _KEYS.pop(key, None)


def spend(key: str | None, *, tab: str, owner: str, job: str, call: str) -> str:
    """``"ok"`` (armed and now spent), ``"spent"`` (a second press: ignore it), or ``"stale"`` (refuse)."""
    with _LOCK:
        held = _KEYS.get(key or "")
        if held is None or (held.tab, held.owner, held.job, held.call) != (tab, owner, job, call) \
                or _now() - held.issued > KEY_SECONDS:
            return "stale"
        if held.state == "spent":
            return "spent"
        if held.state != "armed":
            return "stale"
        held.state = "spent"
        return "ok"


def clear() -> None:
    with _LOCK:
        _KEYS.clear()
```

- [ ] **Step 4: The job spends the key**

In `job` (validation, beside Task 7's):

```python
    from lex.lex_app.reflex.ui import review as reviews

    if confirm is not None and not isinstance(confirm, reviews.Review):
        raise TypeError("@ui.job(confirm=) takes ui.review(...): a job's review is enforced on the server. "
                        "A plain question belongs on its button: ui.button(..., confirm=\"Send it?\").")
    if isinstance(confirm, reviews.Review) and confirm.snapshot and workspace is None:
        raise TypeError("@ui.job(confirm=ui.review(..., snapshot=True)) needs workspace=: the reviewed value is "
                        "kept in the job's area until it runs.")
```

In `wrapper`, first thing: `review_key = kwargs.pop("ui_review", None) if confirm is not None else None` — the
call key and the view's arg are computed **after** this pop. After `_session` succeeds and before taking a place:

```python
                    if failure is None and confirm is not None:
                        verdict = reviews.spend(review_key, tab=token, owner=session.user.id, job=key, call=call)
                        if verdict == "spent":
                            return                        # a second press of a confirmed review: ignored
                        if verdict == "stale":
                            failure = results.Refuse(results.message(
                                "lex.ui.review.stale", "This review is no longer current. Open it again."))
                        elif confirm.snapshot:
                            snap_area = workspaces.reach_for(workspace, tab=token, owner=session.user.id)
                            kwargs = {**kwargs, "reviewed": snap_area.get(("review", review_key))}
                            del snap_area[("review", review_key)]
```

Place this `return` so `wind_up` still releases the run's claim (`runs.release`): the early `return` sits inside the
`try/finally`, as the existing "a field has a problem" `return` does.

- [ ] **Step 5: `ReviewView` and the dialog in `jobparts.py`**

```python
class ReviewView(RowsNotStored, rx.State):
    """The open review: facts (personal: never stored), boxes, the typed word, and its key."""

    rows_not_stored = True
    _NOT_STORED = {"facts": list}
    asking: str = ""
    title: str = ""
    facts: list[dict[str, str]] = []
    acknowledge: list[str] = []
    ticked: list[bool] = []
    type_word: str = ""
    typed: str = ""
    loading: bool = False
    _key: str = ""
    _job: str = ""
    _args: list = []

    @rx.var
    def ready(self) -> bool:
        return all(self.ticked) and len(self.ticked) == len(self.acknowledge) and \
            (not self.type_word or self.typed.strip() == self.type_word)

    @rx.event(background=True)
    async def open(self, dialog: str, job: str, args: list):
        """Run the job's summary on the server, as the person, and issue the review's key."""
        ...
```

`open`'s body:
1. Look up the job: `state_cls, handler = handlers.job_handler(job)`, then `options = handler.fn.__ui_options__`
   (`options["confirm"]` is the `Review`, `options["requires"]` the requirements). Add to `handlers.py`:

   ```python
   def job_handler(key: str) -> tuple[Any, Any]:
       """The state class and Reflex's handler of the lex.ui job ``key`` (``State.handler``); ``LookupError`` if none.

       Found among the states, not kept from the decorator: the decorator sees the function before its class exists.
       """
       from lex.lex_app.reflex.ui.state import State

       stack = [State]
       while stack:
           cls = stack.pop()
           stack.extend(cls.class_subclasses)
           for handler in getattr(cls, "event_handlers", {}).values():
               fn = getattr(handler, "fn", None)
               if getattr(fn, "__ui_kind__", "") == "job" and getattr(fn, "__ui_key__", "") == key:
                   return cls, handler
       raise LookupError(f"no @ui.job {key}")
   ```

   (`class_subclasses` is Reflex's set of direct substates; check the attribute name in this Reflex version.)
2. `requirements = options["requires"]`.
3. `job_state = await self.get_state(state_cls)` (inside `async with self`), then
   `session, failure = await handlers._session(job_state, requirements)`; on failure set `asking=""` and return
   (the job would be refused anyway).
4. Run the summary off the loop, as the person, with lex.ui's invocation context:
   ```python
   inv = context.Invocation(handler=f"{job}.summary", kind="action", session=session,
                            loop=asyncio.get_running_loop(), live=job_state, orm=requirements is not None)
   fn = getattr(state_cls, review.summary) if isinstance(review.summary, str) else review.summary
   async with contextlib.aclosing(handlers._drive(inv, "interactive", getattr(fn, "fn", fn), job_state,
                                                  tuple(args), {})) as steps:
       async for step in steps:
           if isinstance(step, handlers._Return):
               answer = step.value
   ```
   (`_drive` with `kind="action"` writes nothing back: the summary only reads. If `_drive` expects a working copy
   for loads, pass `workcopy.Draft(state_cls, workcopy.snapshot(job_state))` taken inside `async with self`.)
5. `facts = answer.facts if isinstance(answer, reviews.Summary) else tuple(answer or ())`; each is a `vocab.Fact`;
   shown as `{"label": str(f.label), "value": _as_text(f.value, f.kind)}` (R3: `_as_text` is `str(value)` with
   `kind="number"`/`"money"` formatted `f"{value:,}"`; keep it to that).
6. `call = runs.call_key(handler.__ui_fn__, tuple(args), {})`;
   `key = reviews.issue(tab=token, owner=session.user.id, job=job, call=call, boxes=len(review.acknowledge),
   word=review.type_word)`; with `snapshot=True`, `workspace.reach_for(ws, tab=token, owner=...)[("review", key)] =
   answer.value`.
7. `async with self:` set `asking=dialog`, `title`, `facts`, `acknowledge=list(...)`, `ticked=[False]*n`,
   `type_word=review.type_word or ""`, `typed=""`, `_key=key`, `_job=job`, `_args=list(args)`, `loading=False`.
A summary that raises: classify it with `handlers._classify`, show it as a toast (`results.to_events([
handlers._toast(outcome)])`) and leave the dialog closed.

The other events:

```python
    @rx.event
    def tick(self, index: int, value: bool):
        ticked = list(self.ticked)
        if 0 <= index < len(ticked):
            ticked[index] = bool(value)
        self.ticked = ticked

    @rx.event
    def set_typed(self, value: str):
        self.typed = str(value)[:200]

    @rx.event
    def confirm(self):
        """Confirm: the server checks the boxes and the word, arms the key, and starts the job with it."""
        from lex.lex_app.reflex.ui import context, handlers, review as reviews

        token = str(self.router.session.client_token or "")
        if not reviews.arm(self._key, tab=token, owner=context.user_id_of(self),
                           ticked=sum(1 for one in self.ticked if one), typed=self.typed):
            return None
        _, handler = handlers.job_handler(self._job)
        key, args = self._key, list(self._args)
        self.asking, self.facts, self._key = "", [], ""
        return handler(*args, ui_review=key)

    @rx.event
    def cancel(self, open: bool = False):  # noqa: A002 - the name Radix gives the value
        from lex.lex_app.reflex.ui import review as reviews

        if not open:
            reviews.cancel(self._key)
            self.asking, self.facts, self._key = "", [], ""
```

The dialog, built once per button (as `forms.dialog` does), registered in `ctx.overlays`:

```python
def review_dialog(ctx: Build, button: Any) -> list:
    """The review dialog of a button whose job has ``confirm=ui.review(...)``; returns the events that open it."""
    import rfds

    from lex.lex_app.reflex.ui import runs
    from lex.lex_app.reflex.ui.pages import kinds
    from lex.lex_app.reflex.ui.pages.vocab import say

    handler = button.handler
    job = runs.key_of(handler)
    written = ("review", job, str(button.label), tuple(str(one) for one in button.args))
    if written in ctx.asked:
        return ctx.asked[written]
    ident = f"{slug(ctx.page)}-review-{next(_DIALOGS)}"
    body = rx.vstack(
        rx.foreach(ReviewView.facts, lambda fact: rfds.kv_item(fact["label"], fact["value"])),
        rx.foreach(ReviewView.acknowledge, lambda line, index: rfds.checkbox(
            line, checked=ReviewView.ticked[index], on_change=lambda value: ReviewView.tick(index, value))),
        rx.cond(ReviewView.type_word != "", rfds.input(
            label=ReviewView.type_word, value=ReviewView.typed, on_change=ReviewView.set_typed)),
        spacing="3",
    )
    shown = kinds._rfds(ctx, lambda: rfds.confirm_dialog(
        open=ReviewView.asking == ident, on_open_change=ReviewView.cancel, title=ReviewView.title, body=body,
        confirm_label=say(button.label), on_confirm=ReviewView.confirm, confirm_disabled=~ReviewView.ready,
        tone="danger" if button.tone == "danger" else "neutral"))
    ctx.overlays.append(shown)
    ctx.asked[written] = [ReviewView.open(ident, job, list(button.args))]
    return ctx.asked[written]
```

`slug` and `_DIALOGS` come from `pages/forms.py` (import them). Check `rfds.confirm_dialog`'s parameters (in
`forms.dialog` it takes `open`, `on_open_change`, `title`, `body`, `confirm_label`, `on_confirm`, `tone`); if it
has no `confirm_disabled`, build the dialog as `forms.dialog` builds the `ask=` variant (`rfds.dialog` with a form
and `form_actions(send, cancel)`, the send button `disabled=~ReviewView.ready`). Check `rfds.checkbox` and
`rfds.input` names the same way (`pages/forms.py` builds checkbox and text fields: use the same calls).

- [ ] **Step 6: The button opens the review; a button `confirm=` on a reviewed job stops start-up**

In `vocab.Button.click`, before the `confirm`/`ask` branch:

```python
        options = getattr(getattr(self.handler, "fn", None), "__ui_options__", {}) or {}
        from lex.lex_app.reflex.ui import review as reviews

        if isinstance(options.get("confirm"), reviews.Review):
            if self.confirm is not None or self.ask:
                raise ctx.fail(f"the button `{self.label}` has `confirm=` and its job is reviewed "
                               f"(`@ui.job(confirm=ui.review(...))`).",
                               "Leave the button's `confirm=` out: the job's review asks before it runs.")
            from lex.lex_app.reflex.ui.pages import jobparts

            return jobparts.review_dialog(ctx, self)
```

A `tone="danger"` button on a reviewed job needs no `confirm=` (the review is the question): the danger check below
is reached only when there is no review.

Export from `lex/ui.py`: `from lex.lex_app.reflex.ui.review import review, summary`, docstring rows:

```
``ui.review/summary``       ``@ui.job(confirm=ui.review("Send the plan", summary="plan_summary",
                            acknowledge=[...], type_word="SEND", snapshot=True))``: the job's
                            buttons open a review of facts the server computed; Confirm runs it
                            exactly once, with ``reviewed=`` what was shown; nothing starts it
                            without a confirmed review
```

- [ ] **Step 7: Run** — `RUN lex/test_project/tests/init/test_1fk_ui_job_review.py lex/test_project/tests/init/test_1cs_ui_page_kinds.py lex/test_project/tests/init/test_1co_ui_page_parts.py lex/test_project/tests/init/test_1ci_ui_job.py lex/test_project/tests/init/test_1fi_ui_job_workspace_claims.py`; Expected: PASS.

- [ ] **Step 8: Plan shards and commit** — letter `fk`, title `'@ui.job(confirm=ui.review(...)): facts from the
server, boxes and word checked there, a one-time key spent once; nothing runs without it'`, `'1.1176-1.1183'`,
`pass: 8`, `max_scenario: 1183`. Commit: `feat(reflex): lex.ui - ui.review, a job's review enforced on the server`.

---

### Task 10: Two tests against a real server

**Files:**
- Create: `lex/test_project/tests/init/test_1fl_ui_workspace_real_server.py`
- Create: `lex/test_project/tests/init/_ui_workspace_app/` (a minimal Reflex app module the AppHarness runs:
  one page with a staging job, a long job with Stop and `ui.outcome`)
- Plan shards: letter `fl`, scenarios 1.1184–1.1185

**Interfaces:**
- Consumes: everything above; the AppHarness pattern of an existing real-server test in `lex/test_project/tests/init/`
  (find it with `grep -ln "AppHarness" lex/test_project/tests/init/*.py`; reuse its fixture, its sign-in stand-in
  and its skip rule for machines without Chrome).

- [ ] **Step 1: Write the two tests**

Header: Intent — the two behaviours that only a real server shows: a large download does not pass through memory,
and a reload re-attaches to a running job. Type E. Both are marked to skip, with the reason, when the AppHarness
cannot start (no Chrome, no node), as the existing AppHarness test does.

- 1.1184 *A 300 MB staged file downloads with less than 50 MB of server memory growth.* Given: the app's backend
  process (its PID from the harness); a job that stages 300 MB from an iterator of 1 MB chunks. When: the test reads
  the server's RSS (`/proc/<pid>/status` `VmRSS`), then downloads the file through the link with `httpx.stream`
  (reading and discarding 1 MB chunks, with the browser's cookie), sampling RSS every 0.1 s. Then: the bytes count is
  300 MB, and the peak RSS minus the start is below 50 MB.
- 1.1185 *A reload while a job runs shows its progress and its Stop button, then its outcome.* Given: the page with
  a job that yields progress for 10 s. When: the test starts it, waits for "Step 2", reloads the page (Playwright
  `page.reload()`). Then: the progress text and the Stop button are visible again after the reload; pressing Stop
  shows the outcome "Stopped" badge and the job's words.

- [ ] **Step 2: Run them inside the sandbox, headless, on the CPU**

```bash
flock /tmp/claude-1000/-home-syscall-Documents-lex/75dbc05b-2395-4fc2-a18f-12a1c33c3b53/scratchpad/lex-tests.lock \
  systemd-run --user --scope -q -p MemoryMax=3G -p MemorySwapMax=0 timeout -k 10 900 \
  bwrap --dev-bind / / --tmpfs /dev/dri --ro-bind /dev/null /dev/kfd -- \
  env DJANGO_SETTINGS_MODULE=lex_app.settings DATABASE_DEPLOYMENT_TARGET=default CELERY_ACTIVE=False \
  PROJECT_ROOT="$PWD" PLAYWRIGHT_CHROMIUM_ARGS="--disable-gpu --use-angle=swiftshader" \
  /home/syscall/Documents/lex/.claude/worktrees/lex_ui_tables/.venv-oss/bin/python -m lex pytest \
  lex/test_project/tests/init/test_1fl_ui_workspace_real_server.py -v
```

Launch Chromium in the test with `headless=True, args=["--disable-gpu", "--use-angle=swiftshader"]`. Never open the
app in the in-app browser pane, never start `reflex run` outside the harness.
Expected: 2 PASS. If the AppHarness cannot run on this machine, the tests skip with their reason: record that in
the batch, do not mark them complete, and report it.

- [ ] **Step 3: Plan shards and commit** — letter `fl`, title `'ui.workspace against a real server: a 300 MB
download under 50 MB memory growth; a reload re-attaches to a running job'`, `'1.1184-1.1185'`, type E, the real
pass/skip counts, `max_scenario: 1185`. Commit: `test(reflex): lex.ui - workspace downloads and job re-attach on a
real server`.

---

### Task 11: Docs, the namespace, and the test-plan's session record

**Files:**
- Modify: `lex/ui.py` (the docstring table rows added in Tasks 2–9 read as one; `__all__` sorted)
- Modify: `lex/test_project/tests/init/test_1cm_ui_namespace_and_examples.py` only if it pins `__all__`
- Modify: the lex.ui docs site pages on #916's branch: **not in this worktree.** Write the two pages
  (`workspace.md`, `job-options.md`) into `docs/_drafts/lex-ui-docs/` here, for moving onto #916's branch after review.
- Modify (other repository, local commit only): `/home/syscall/LUND_IT/lex-app-docs_reflex_rfds_env/content/reference/Environment Variables.md`
  (branch `docs/reflex-rfds-env-vars`, lex-app-docs #276): a row for `LEX_UI_WORKSPACE_DIR` after
  `LEX_UI_LOG_ERROR_TEXT`.
- Create: `lex/test_project/test-plan/progress/sessions/2026-11-28-fc-fl-ui-workspace.md`
- Regenerate: `lex/test_project/test-plan/progress/dashboard.md`

- [ ] **Step 1: The environment-variable row (lex-app-docs, local commit; pushing waits for the user)**

```
| `LEX_UI_WORKSPACE_DIR` | Where a Reflex dashboard's tools keep the files they stage for one person (`ui.workspace`). Default: a folder `lex-ui-workspace-<user id>` in the system's temp directory. lex-app makes each folder readable only by the server's user, deletes a tool's files when its working area is dropped, and at start-up removes the files of server processes that no longer run. Never point it at a folder the web server serves. |
```

Commit there with the same identity flags; message `docs(reference): LEX_UI_WORKSPACE_DIR for lex.ui staged
files`. Do **not** push: the user decides when #276 moves (it already waits on a push).

- [ ] **Step 2: The two docs pages (drafts here)**

`docs/_drafts/lex-ui-docs/workspace.md`: what a workspace is for (a tool's working data on the server), declaring
it, reading and writing values, when an area is dropped (the six rules), claims (one paragraph with the example),
staged files and `ui.download(file=)`, the one-process note. `docs/_drafts/lex-ui-docs/job-options.md`: the
spec's section 5 example, then one short section per option (`workspace=`, `claim=`/`one_at_a_time=`/`wait=`,
`confirm=ui.review`, `ui.Stopped`, `ui.outcome`/`on_end`, a restart). Conversational, no internal class names
(`_AREAS`, `_KEYS`, `RowsNotStored` stay out), each example runnable as written (the R1 string form of
`on_end=`/`summary=`).

- [ ] **Step 3: Session fragment and dashboard**

```markdown
---
date: 2026-11-28
clusters: [1]
tests_added: <sum of the passes of fc-fl>
suite_tally: <the cluster-1 tally after RUN lex/test_project/tests/init>
---

lex.ui's tool workspace and the fuller `@ui.job` landed as batches [1fc–1fl](../../clusters/01-init/batches.md):
the harness fails instead of hanging, areas, claims, staged files, owner-only downloads, `ui.Stopped`, recorded
outcomes with `on_end` and the restart notice, and the server-enforced review.
```

Run the whole cluster once: `RUN lex/test_project/tests/init` (expect the same failures as on `04393a92` and no
new ones: record both tallies). Then
`/home/syscall/Documents/lex/.claude/worktrees/lex_ui_tables/.venv-oss/bin/python .github/scripts/test_plan_aggregates.py build`
and commit the regenerated `progress/dashboard.md`.

- [ ] **Step 4: Docs gates**

Run `python .github/scripts/check_doc_env_vars.py` (and the other docs checkers in `.github/scripts/` that
`docs_reference_gates` runs). `LEX_UI_WORKSPACE_DIR` is read with `os.getenv` in `workspace.py`, so the gate will
ask for it in the mirrored docs; it is satisfied once #276 merges and the daily sync brings it down. Record the
gate's result in the ledger; do not add the name to `INTERNAL_OR_INDIRECT` (it is a real setting).

- [ ] **Step 5: Commit** — `docs(reflex): lex.ui - workspace and job options documented; test-plan session record`.

---

## Self-review (done while writing)

- **Spec coverage:** 4.1 → T2; 4.2 → T2 (1.1137); 4.3 → T2 (1.1139–1.1142), T3 (1.1147); 4.4 → T3; 4.5 → T4;
  4.6 → T5; 4.7 → T4 (1.1154); 5.1 → T7 (1.1164); 5.2 → T7; 5.3 → T9; 5.4 → T6; 5.5 → T8; 5.6 → T10 (1.1185);
  5.7 → T8 (1.1174); 6 "harness first" → T1; 6 real-server tests → T10; 6 docs → T11; 10 delivery → this branch,
  PR to `lex-app-v2` after the user's go. Sections 7–8 (pilot, measurement) → the second plan.
- **Placeholders:** the scenarios written as Given/When/Then only (1.1173, 1.1174, 1.1179–1.1183, 1.1184–1.1185)
  carry exact inputs and assertions; the implementer writes their bodies from them in the same task.
- **Names used across tasks:** `reach_for`, `find`, `Operation`, `try_take`, `release`, `busy_message`, `Ending`,
  `record_ending`, `ending_of`, `_JOB_WORKSPACE`, `job_handler`, `issue/arm/spend/cancel`, `OutcomeView.load`,
  `ReviewView.open/tick/set_typed/confirm/cancel` — each defined in the task that produces it and listed in its
  Interfaces block.
