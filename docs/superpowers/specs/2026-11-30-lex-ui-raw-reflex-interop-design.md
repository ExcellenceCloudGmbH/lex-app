# lex.ui family F — raw Reflex and lex.ui working together — design

**Date:** 2026-11-30
**Status:** Decided by the controller under the goal "make your own decisions", after the first adoption pass in the
reviewed project stalled on these gaps. The implementer refines against the code and records every change here and in
the roadmap's decision log.
**Why:** the roadmap's rule "lex.ui is as powerful as raw Reflex; a project can drop to raw Reflex for one part without
leaving lex.ui for the page" holds for putting raw parts inside lex.ui, but not the other way round, nor for raw code
reaching lex.ui's server-side pieces. A project moving a large page a part at a time needs both directions.

## Decisions

### F-1 — Raw parts can start lex.ui's dialogs, confirmations and reviews

`ui.opens(DIALOG, *args)`, `ui.asks(State.handler, *args)` (the handler's `confirm=`/`ask=` or `ui.review`) return the
Reflex event(s) a raw component puts in `on_click`; the server-side rules are the same as for a `ui.button` (keys,
checks, guards, exclusive). The dialog, confirmation or review itself is drawn by lex.ui: a page holding such an event
gets the overlay the way a `ui.button` would place it (the raw part registers it at build through the event helper).
A raw use counts as a plain or guarded use in the declaration registries exactly as the matching `ui.button` would.

### F-2 — `ui.embed` takes any lex.ui part

`ui.embed(part)` accepts every lex.ui part (buttons, dialogs, steps, cards, stats, messages, outcomes, queue tables,
exports, forms), not only tables and sections, and places the overlays (dialogs, results dialog, working line) those
parts need inside the embed. Lines of an embedded part's handler are shown in the embed when it holds a slot.

### F-3 — Raw code reads lex.ui's server pieces through public calls

`ui.workspace` areas can be reached outside a lex.ui handler with `area_of(WS, state)` (the tab and person from a raw
state, refused when nobody is signed in) and from a raw block route or API route with `area_for_request(WS, request)`
(the person from lex-app's session cookie, the tab from a header/query parameter the page passes). Read-only helpers
for `ui.private` values from raw states (`private.read(State, "_field")`) are documented as public.

### F-4 — Handing on raw events

A lex.ui action or job may return or yield raw Reflex events (`rx.call_script`, `rx.redirect`, another state's raw
handler) next to lex.ui results; `ui.script(js, callback=None)` is the documented form for scripts. `on_end=` takes a
`@ui.custom` raw handler too. `on_leave` receives the address the tab went to (`to`).

### F-5 — Table rows and columns the old lists need

`ui.table(group_by=..., group_cells={"amount": "sum" | handler})`: a group row may show its own cells (a sum, a count,
a handler of the group's rows), a two-line label (`group_label=lambda group: ...` from the group's first row), and a
tick for the whole group when `select="many"` (ticks every selectable row of the group, checked on the server).
`ui.column(..., hidden=True)` starts a column hidden (the person may show it with choose_columns), and `visible=State.flag`
makes a column follow a state switch. *(The group tick is opt-in: see I18.)*

## Tests and docs

Cluster 1, next free letters; each decision through public entry points; docs: make-it-your-app/your-own-reflex.md
(F-1..F-4), show-your-data/tables.md (F-5), workspace docs (F-3).

## Refinements made while building (I1-I16; batches 1gz-1hd, 1.1357-1.1374)

F-1:
- I1. **A raw build.** `ui.opens`/`ui.asks` are called while a raw component is made, before lex-app builds the
  page, so lex-app holds a *raw build* (a `Build` of the page in a context variable) while it runs a page function:
  a `@ui.page`'s (`declare._page_kind`; the page's own build shares its overlays and ids), a `@ui.dashboard`'s, a
  raw `lex_page`'s (`raw.page_body`, which also places the overlays after the body), and a docs demo's (the docs
  site's renderer). Outside one they raise `TypeError` saying where they belong -- a dialog has no page to sit on.
- I2. **They build a `ui.button`.** `ui.opens(D, *args)` is `ui.button(D.title, *args, opens=D).click(raw build)`
  and `ui.asks(h, *args, confirm=, ask=, label=, tone=)` is `ui.button(label, h, *args, ...).click(raw build)`:
  the same ids (`dialog_id`, deterministic), registries (`review.plain`/`guard` at declaration; steps and table
  holds at the click), dialogs and server events (`ui_dialog`, `ui_ask`, `ui_confirm`, `ReviewView.open`). So a
  guarded handler started straight stays refused, and a raw use counts as a button's. `label` defaults to the
  handler's name in words. `ui.asks` with nothing to ask (no `confirm=`, `ask=`, review) is refused: the handler
  goes in `on_click` itself.
- I3. **A rebuilt page forgets before its function runs** (`forget_built` moved ahead of the page function, for
  pages and `main()`), since raw parts register as the function runs. A raw `lex_page` forgets nothing (its ids
  are re-registered as they are).
- I4. **Production.** A production backend never compiles a raw page. *(Corrected by I17: the first version learned
  a raw page on a tab's first open, which left a raw page's guards, step gates and table holds open until a tab
  opened that page in that process.)* lex-app now learns every registered raw page (`leave._RAW`) eagerly, in
  `declare.install(app)` after `finalize()`, in every process, and again on the reconnect path of `ui_open`. The
  learning runs the page function under its raw build (`raw.page_body`), so the dialogs, guards, step gates and table
  holds of a raw page are registered in every process before any tab opens it.

F-2:
- I5. `ui.embed` takes every `Part` and a `ui.form` (a `Kind` that stands on its own); `ui.record`, `ui.list`,
  `ui.calculation` stay refused; a `ui.dialog` is refused with the way (`ui.opens`, or a `ui.button` in an embed).
  The overlays were already placed in the embed (`with_overlays`); the working line is added for an exclusive part.
- I6. **The results dialog** lives in lex-app's frame (`lex_chrome`), which a `lex_page` has: an embed adds none
  (two embeds would open two). A page lex-app does not frame shows no results dialog (documented).
- I7. **Lines and steps need the page's address.** `Build.address` (new) is the address of the page holding the
  embed, from the raw build: an embed in a `lex_page` (or a `@ui.page`'s custom block) registers its line slots
  under it (`vocab.slot`/`page_built`), so `ui.lines` show at an embedded section's top; `ui.steps` keep their step
  under it. Elsewhere lines stay toasts and steps are refused (naming a raw `lex_page` as the way).

F-3:
- I8. `ui.area_of(WS, state)`: the tab is the state's client token, the person `context.user_id_of` (lex-app's
  signed-in profile); inside a lex.ui handler it is `self.workspace(WS)` (the job's pinned area). Nobody signed in:
  `ui.Refuse` ("Nobody is signed in on this tab. Sign in again to continue."), no area made.
- I9. `await ui.area_for_request(WS, request, principal=None)`: the person from lex-app's session cookie
  (`session._request_principal`, as staged-file downloads), the tab from RFDS's `X-Reflex-Client-Token` header (what
  its grids send) or `?lex_tab=`. It returns an **existing** area only (a request never makes one) and `None` for
  nobody, no tab or no area alike, so a request learns nothing. A tab only chooses among that person's areas.
- I10. `ui.private.read(state, "_field")` is a function attribute of `ui.private` (no new top-level name): the
  ui.State instance a raw handler reaches with `get_state`; gone raises the field's own `Gone` (`ui.Refuse`); read
  only (writes stay in lex.ui handlers, which keep the rules).

F-4:
- I11. `results.split`/`to_events` hand on Reflex's own events (an `EventSpec`/`EventHandler` with no state:
  `rx.call_script`, `rx.set_clipboard`, `rx.redirect`...) as they are, in order. This **replaces** the rule of
  scenario 1.829 (raw events refused, "use @ui.custom"); 1.829 now asserts the new rule.
- I12. `ui.script(code, callback=None)` returns a `Script` result, turned into `rx.call_script`; the callback is a
  state's handler given itself (not a rows or load handler); its value comes from the browser.
- I13. `on_end=` takes a `@ui.action`, a `@ui.custom` handler or a raw state's `@rx.event` taking the outcome (given
  itself), or the name of an action or `@ui.custom` of the job's state; a handler taking nothing, a load, rows, a
  job are refused when declared.
- I14. `on_leave` taking `to` gets the address the tab went to: its path and query as the browser reports it
  (`handlers._location`, at most 2,000 characters), documented as "decide what to keep, never what is allowed". An
  action without `to` is called as before.

F-5:
- I15. `group_cells={"col": "sum" | "count" | fn}` is worked out on the server in `_grouped` from every row of the
  group (the wire rows: the fields the table uses); a money sum carries its currency (`ccy_field`) and is `None`
  when the group's rows have several; a function's failure is the table's error. The group row is drawn cell by
  cell only when `group_cells=` is given (else one spanning cell, as before). `group_label=` is a function of the
  group's first row returning `ui.text`/`ui.status`/`ui.link` (its fields recorded as `show=`'s are), shown as a
  muted second line. Both need `group_by=`; a sum needs a numeric column; the first column holds the name.
- I16. **Group tick** *(now opt-in with `group_tick=True`: I18)*: with `select="many"` every group row got a tick
  (the spec's "when select=many": no option; a grouped multi-select table had it). `tick_group(value)` ticks every tickable row of the group the table
  holds now (or unticks them when all are), bounded by `max_selected`; the tick's look (`group_ticks`: all/some) is
  worked out on the server after every selection change and read; a group row carries how many of its rows may be
  ticked (`_tickable`), and its tick is disabled at 0. `ui.column(hidden=True)` needs `choose_columns=True` (else
  nobody could show it) and starts out of the menu's default; `visible=State.flag` filters the shown list in the
  browser by the flag; the first column may be neither; export keeps every column.

Also in this round (final re-review, commit 724eb1c2): C-1 process-stable `data.stable` and digests, M-1 two
dialogs behind the same words (actions-and-dialogs spec, "Final re-review rulings").

## Fix round (I17-I20; batch 1he, scenarios 1.1375-1.1380)

- I17. **A raw page is learned in every process at start (rules I-1).** Probe: a guarded handler used through
  `ui.asks` on a raw `lex_page` ran when its event was sent straight, in a process where no tab had opened the page.
  `declare.install(app)` calls `leave.learn_all_raw()` after `finalize()`, and `ui_open`'s reconnect path calls it
  too; each page is built once, with try/log. A page that fails to build is logged once at WARNING and unknown; the
  handlers it had guarded (`review._GUARDED`), gated by a step (`steps._GATED`) or handed to a table
  (`table_actions._HELD`) before it failed are kept in `leave._UNKNOWN_USES`, and `_spend_guard` (every handler
  passes it, before its step gate) and `table_actions.given` refuse them rather than run. Cost: the page function runs once more at start for pages
  Reflex compiles anyway (a page function that registers something for the process runs twice, as the I3 note says
  for rebuilds).
- I18. **The group tick is opt-in (rules I-2).** `ui.table(..., group_tick=True)` puts a tick on each group row. It
  needs `select="many"` and `group_by=`; without them the page is refused naming the missing option. A grouped
  `select="many"` table without `group_tick=` renders exactly as before this family (no tick, no `_tickable`). This
  reverses the F-5 sentence that gave every grouped `select="many"` table the tick.
- I19. **Smaller rulings.** `on_leave` is called with `to` as a keyword and must accept `to` by name or `**kwargs`; a
  leave with no known address passes `""`, never the route pattern. `ui.area_for_request(...)`'s test hook is
  `_principal` (not public). `check_on_end` checks that a `@ui.custom` handler named by `on_end=` takes the outcome
  (the check `_follows_up` makes), and the unreachable `kind == "custom" and not callable(fn)` clause is gone.
  `ui.script`'s docstring and the docs warn against joining a person's or the database's values into its code
  (`json.dumps`).
- I20. **`data.stable` keys a function by module and qualified name**, never `co_filename` (an absolute path that
  differs per checkout); a nested code object by its qualified name and first line.

## Final review fix B2 (I21-I25; batch 1hj, scenarios 1.1432-1.1440)

The final review (S7-1..S7-3, S2-3, S10-1, S10-4, S7-5, S10-7) found I17's rule applied to raw `lex_page`s only.
A production backend (`REFLEX_SKIP_COMPILE`) evaluates only the routes the compile marked as stateful -- never `/`
unless `main()` happens to create a state class -- so `main()`, the models' dashboard hooks, the frame's header and
every `ui.raw_build` page (added after `create_app`, when `install` had already run) were never built there.

- I21. **Everything lex-app builds is learned in `install()`, in every process, fail-closed (roadmap rule).**
  `declare.install` runs `finalize()` (`@ui.page`, a failure stops the start as before), then `declare.learn_all()`:
  `leave.learn_all_raw()` (raw `lex_page` and `ui.raw_build` pages), `dashboards.learn_dashboards(structure)`
  (`main()` and each model's `reflex_main`/`reflex_class_main`, each on its own) and `shell.header_actions()`. Each
  of the last three goes through `leave.learn_part(key, name, build)`: built once per process (`leave._PARTS`),
  under try/log; a failure is logged at ERROR with the traceback, naming the part, does not stop the start, and puts
  into `leave._UNKNOWN_USES` what the build had guarded/gated/held before it failed **and** every handler a table it
  had made would hold (`table_actions.expecting()`: `Table.__post_init__` notes its `needs=` actions, group actions
  and a card's toggle while a learn is running). The same collector now also serves a failing raw page, which before
  left a table action whose table was never built open. `ui_open`'s reconnect calls `learn_all()` (a no-op once
  everything is learned). Ruling on the plan's `dashboard_page(structure)()`: the parts are built one by one, not
  through `/`'s whole component, so one failing hook neither hides `main()` nor the other hooks, and nothing of the
  chrome is built twice.
- I22. **One build per start in a process that compiles.** What `learn_dashboards` built is kept in
  `dashboards._FIRST` and taken by `structure_main`/`_hook_component` when `/` is compiled, as `finalize` does for a
  `@ui.page`; a later compile builds again. A backend that never evaluates `/` holds that one component tree.
  Start-up cost: one build of `main()` and of each hook in every backend process (before: none where `/` was not
  stateful); in a compiling process none extra. lex-app's own learning path reads no database (`dashboard_models` is
  the app registry); a project page function that queries at build now does so in every process at start, as it
  already did in the compile -- the docs say to keep page functions free of reads.
- I23. **`ui.raw_build` learns its page at once** (`leave.page(route)`), checks its route (`state.check_route`) and
  registers it for `ui_open` (no loads, no requirements of lex-app's), so the documented
  `on_load=ui.State.ui_open(route)` gives it lex.ui's visit. A page `app.add_page` put at another route than
  `raw_build`'s is refused when it is built (`declare._added_at` reads the app `install` was given).
- I24. **`ui.embed` takes the enclosing build's `requires=`** (`raw.current().requires`): a table embedded in a
  `@ui.page`'s custom block or overlay reads only for users the page grants. A dashboard and a raw `lex_page` have
  no page requirements (unchanged: a `lex_page`'s `requires=` is what the user sees).
- I25. **A kind is built under its page's raw build** (`declare._build`, in `finalize`, a rebuild and a dashboard):
  `ui.opens`/`ui.asks` in `ui.each`'s function or a lazily made `ui.switch` case work as in the page function.

### Fix round 1 (review B2-1..B2-7; batch 1hk, scenarios 1.1441-1.1447)

- I26. **Routes are compared as Reflex keys them** (B2-1). `app._unevaluated_pages` is keyed by `format_route`
  (`"/tools"` is `"tools"`, `/` is `index`); `_added_at` normalises both sides and names the route with its slash.
  Tested on a real `rx.App` through Reflex's own `_compile_page`, with a route argument.
- I27. **Every page the app holds is learned in every process** (B2-2, controller ruling). `learn_all` also builds
  each page of `app._unevaluated_pages` that lex-app does not build itself (`__lex_built__` marks `lex_page`,
  `raw_build`, `/`, `/ui-error`, `/logout`, the 404 page) and Reflex has not evaluated here, each through
  `learn_part`. The app's pages are complete only once the project's module has run, so `install` does not build
  them (`learn_all(app_pages=False)`: an app page's function may also declare a `ui.reflex_page` the route check at
  install would see too early); it puts a pass-through into `app.api_transformer` (after RFDS's routes, before the
  outermost sign-in layer): Reflex applies it in `app()`, in every worker, after `_compile` and before the first
  request, outside the event loop under granian and gunicorn. A reconnect learns them too. Ruling on the plan's "under a raw
  build": an app page is built as Reflex builds it, with no raw build, so the backend registers exactly what the
  compile registers (under a raw build, `ui.asks`/`ui.opens` and steps would pass where the compile refuses them).
- I28. **Fail-closed covers what a failed part never reached** (B2-3, controller ruling). Any page or part that
  fails during the start's learning puts its name into `leave._UNKNOWN`; from then on `_spend_guard` refuses every
  `@ui.action`/`@ui.job` whose id is not in `leave._SEEN` ("A page of this app could not be started ..."), and one
  ERROR says so. `_SEEN` is filled by `review.guard`/`plain`, `table_actions.hold`/`placed`, a page's `on_leave` and
  `lex_page` `on_load`, and the handlers every completed build's components send (`leave._walk_component`). With no
  failure nothing changes.
- I29. **Over-refusal stays** (B2-4, ruling: fail-closed wins): a handler a failed part held is refused also where a
  working page's table holds it; documented.
- I30. **No tree kept for a compile that never comes** (B2-5): `declare.will_compile()` (Reflex's
  `__REFLEX_SKIP_COMPILE`, the dev backend's `nocompile`); `dashboards._FIRST` and `finalize`'s first build are kept
  only where it is true, and a compile takes them.
- I31. **A table embedded outside any build is refused on a guarded page** (B2-6, the safer option): `embed` records
  a loose embed holding a table (`raw._LOOSE`); a `@ui.page` with `requires=` that shows one in a custom block or in
  `overlays=` fails at the start, saying to call `ui.embed` in the page function. A page without `requires=` is
  unchanged.
- I32. **Tests** (B2-7): the reconnect's `learn_all`, and a subprocess that starts a backend as production does
  (`import lex.reflex_app`, a page added after `create_app`, `app()` with `__REFLEX_SKIP_COMPILE`, the stateful
  marker empty: Reflex evaluates nothing) and finds `main()`'s and the plain page's handlers guarded.

### Fix round 2 (re-review RB-1..RB-5; batch 1hl, scenarios 1.1448-1.1452)

- I33. **Never built on the event loop** (RB-1). The served hook calls `declare.learn_off_loop()`: with no running
  loop on the thread (granian, gunicorn `--preload`) it learns there; inside one (uvicorn's factory) it learns on a
  one-thread executor with the context copied, waits for it, and closes that thread's database connections. The
  reconnect learns through `run_orm` (Django's thread for synchronous work). A database read at build is then no
  failure; a genuine build error still fails closed.
- I34. **The first event learns when the server did not** (RB-2). `LexSessionMiddleware.preprocess` awaits
  `declare.ensure_learned()` first: once per process (`_SERVED`, set by the served hook too), under an asyncio lock,
  through `run_orm`.
- I35. **lex.ui's own follow-ups are shown by the run that sends them** (RB-3): a job's `on_end=` handler is marked
  seen when its run hands it on, and a summary's `then=` handlers when the review that hands them on opens.
- I36. **Raw components' own events are tested** (RB-4): 1.1451 fails when `_handler_state` stops marking them seen.
- I37. **`raw._LOOSE` holds no tree** (RB-5, ruling): a `WeakValueDictionary`. Emptying it once the app had started
  was tried and dropped: a second `install` in the process (a test, a reload) would no longer see a module's own
  loose embed, which is what the check exists for; weak entries keep nothing alive and vanish with the component.
