# lex.ui component roadmap — what to wrap next, and why

**Date:** 2026-11-29
**Status:** Agreed in conversation: the goal, the five families, the order (A first, then B). Each family gets its
own spec, plan and build; this file is the record that ties them together. Decisions are added as they are made.

---

## 1. The goal

lex.ui is lex-app's layer over Reflex and RFDS. Its components are predefined and general, each with its own layout
and behaviour, so that a project writes as little UI code as possible. The rules every component follows:

- **One purpose,** stated in one sentence in its docstring and its docs page.
- **A standard layout:** one fixed RFDS layout, professional, clean and minimal. No styling arguments.
- **Documented in full:** what it is for, when to use it and when not, a runnable example, how to drop to raw Reflex
  for the part it does not cover, and a picture from the headless docs pipeline.
- **As powerful as raw Reflex when needed.** lex.ui never hides Reflex. A project can drop to raw Reflex for one part
  without leaving lex.ui for the page:
  - `ui.custom_block` puts raw Reflex in any slot;
  - `@ui.custom` makes a raw handler on a `ui.State`;
  - `ui.reflex_page` is a raw page inside the frame;
  - `ui.embed` puts a lex.ui part inside a raw page.
  Every new component keeps these ways out.

## 2. Where the reviewed project stands (measured 2026-11-29)

The reviewed project's Reflex UI package, at the head of its lex.ui refactor PR, holds 73,616 code lines (blank lines,
comments and docstrings not counted):

| Part | Code lines | Share |
| --- | --- | --- |
| Domain logic without Reflex (stays) | about 26,000 | 35% |
| Raw Reflex: hand-written `rx.State` classes, component functions, mixed code | about 35,000 | 47% |
| lex.ui | about 10,500 | 14% |
| Module level (imports, constants) | about 8,400 | 11% (overlaps) |

In the raw part: about 500 `@rx.event` handlers (about 260 of them setters and small state changes, about 130
background jobs with locks), 1,201 `rx.cond` (351 of them `rx.cond(x, part, rx.fragment())`, which is `visible=`),
about 700 raw HTML elements, about 140 hand-made toasts.

lex.ui parts the tool pages do not use yet: `ui.review`, `ui.step`, `ui.workspace`, `ui.outcome`, `ui.switch`,
`visible=`. Every `ui.custom_block` and `@ui.custom` states its reason; those reasons name the gaps below.

## 3. The five families, by estimated lines removed

The line figures are estimates from reading the code, not measurements. Each family is measured for real after its
adoption pass.

| Family | What it adds | Est. lines |
| --- | --- | --- |
| **B. Actions and dialogs** | `ui.dialog` with fields (no open/close handlers); a richer `ui.review` (body slots, ticks, notes, a result list per item); a page-wide "one operation at a time" scope with the reason on every greyed-out button; result lines; "latest run wins" | about 5,000 |
| **D. Forms and steps** | a file field on `ui.workspace` (progress, remove, limits, check, preview); repeating rows; fields that show or change on another's value; a field searched on the server; date; help; "choice or new"; an unsaved-changes guard; steps that are reached, done or locked, a sticky next-action bar, the step kept in the address | about 4,000 |
| **C. Tables** | selection (one or many) with toolbar actions that need a selection; grouped rows with group actions; expandable rows; filter chips and switches remembered per browser; card lists with a toggle | about 3,000 |
| **A. Page lifecycle and feedback** | drop-on-leave; a standard load lifecycle (skeleton, "taking longer… Try again", failed with reference and Try again); `ui.messages`; status and badge tones from state outside tables; `ui.note`, `ui.help`, `ui.stat` | about 3,000 |
| **E. Long work** | a queue that runs rows one by one with per-row status and Retry; a live section that refreshes and can pause; a "prepare then download" card | about 1,500 |

Together about 16,000 of the 35,000 raw lines.

**Stays in the project:** the rich-text mail editor, the interactive structure chart, search ranking, the process-wide
cache, business wording and domain logic.

## 4. Order

1. **A — page lifecycle and feedback.** Small; every other family reuses its pieces; removes the most
   `custom_block`s fastest.
2. **B — actions and dialogs.** The biggest reduction; the rich `ui.review` is half built.
3. D, C, E — order decided after B is measured.

After each family: an adoption pass in the reviewed project, measured in code lines against the line before it.

## 5. Decision log

| # | Date | Family | Decision |
| --- | --- | --- | --- |
| 1 | 2026-11-29 | all | Goal and rules as in section 1. |
| 2 | 2026-11-29 | all | Five families as in section 3; order A, then B. |
| 3 | 2026-11-29 | A | On a real leave, every lex.ui page drops what it showed by default; `keep=` opts out; `on_leave=` adds work. |
| 4 | 2026-11-29 | A | Every load shows "taking longer… Try again" after 30 s and Try again beside a failure; `slow_after=` changes the wait. |
| 5 | 2026-11-29 | A | A leave is detected on the server at the next page open (`ui_open`, `ui_frame_open`), not by a browser unmount. |
| 6 | 2026-11-29 | all | The user set the goal: decide alone, build all families with docs, then finish the desk refactoring and merge desk main into its refactor branch. Decisions keep being logged here. |
| 7 | 2026-11-29 | A | D4-D9 of the family A spec: what a leave resets, tones from state, `ui.messages`, `ui.note`/`ui.help`/`ui.stat(s)`, `ui.NotFound`, docs in the docs site (merged in). |
| 8 | 2026-11-29 | all | Each family is built by one implementer agent (spec section -> plan -> TDD -> docs page) and reviewed by a separate reviewer, fixes reviewed again; the desk moves after all families, area by area, measured. |
| 9 | 2026-11-29 | A | Built; B1-B19 of the family A spec: leave noticed in `ui_open` only, states learned from the build, reset in `ui_left` after `on_leave`; slow notice timed on the server for loads, in the browser for tables; Try again only for the page's own loads, a newer run wins; `ui.field(help=)` stays the hint, `ui.stat` has no tone, `ui.help` out of `import *`; `ui.NotFound` is a `ui.Refuse`. |
| 10 | 2026-11-29 | A | Review rulings R1-R4, M1-M6 (spec section 4): a leave never resets browser-stored fields; raw `lex_page`s are learned on first open (unknown: reset nothing); leaves are numbered, each `ui_left` resets its own after its own `on_leave`; raw states only when the project defines them, `ui.keep` keeps any; a reset drops its states' running loads. |
| 11 | 2026-11-29 | A | Re-review follow-ups F1-F4 (spec section 4): a leave to or on a page lex.ui does not know resets nothing; at most 8 leaves wait, older ones are dropped unreset; a raw page that fails to build is a warning; no reset (a load's included) touches browser-stored fields. |
| 12 | 2026-11-29 | B | Built; C1-C22 of the family B spec: dialogs open through `ui_asking` after a check driven on the server; `ui.confirm` ticks counted before the handler is handed on (still the button's question); review notes kept with the key; `ui.results` from any run, its dialog in lex-app's chrome, recorded with the outcome; exclusive holds the tab's page, greys only pages that hold such a handler, working line timed on the server; lines placed only for handlers whose body says `ui.lines`; latest runs superseded and silent; toast buttons ask nothing; menus not in page actions, hidden sections not on record pages. |
| 13 | 2026-11-29 | B | Review rulings R1-R13 (spec section 6): a `ui.dialog` with `check=` and a `ui.confirm(acknowledge=)` run their handler only by spending a one-time key the server arms after checking again (submit through `ui_dialog_submit` with the held values); the exclusive hold is re-checked where it is taken and kept per page; lines keep stored keys and in-memory text, every action button has an inert slot, no slot means toasts; inert `latest=` combinations refused. |
| 14 | 2026-11-29 | B | Re-review rulings S1-S6 (spec section 6): no shared lines bucket -- every built page registers, routeless parts nowhere, lines toast where the tab's page has no place; guards and plain uses registered at declaration, a guarded handler is never shared (second use refused); line text in process memory documented; a spent review refused late says "Open the review again."; the check runs twice and must be safe to repeat. |
| 15 | 2026-11-29 | D | Built; E1-E17 of the family D spec: uploads in chunks into a workspace area under lex.ui's own name (never Reflex's folder), owner- and visit-bound, refused per drop; `ui.form(workspace=)`, `StagedFile.open/read`; `ui.preview` inline to the owner, PDF and images only; `ui.repeat` rows drawn and shown by the browser; `visible_when=`; a searched choice's rows take `values` (not `self.values`); `allow_new` marks typed text; guard is RFDS's; `ui.steps` one per `@ui.page`, a step change is not a visit, locked refused on the server. |
| 16 | 2026-11-29 | D | Review rulings R1-R13 (family D spec section 5): a drop is all or nothing and taken only on its page for whom its handler lets in; a step opens only by its address, a locked step's handlers are refused on the server; a reviewed job is named by its module-qualified id everywhere (family B fix); a drop dirties a guarded form and a refused submit stays unsent; a running handler's files are never deleted. |
| 17 | 2026-11-29 | D | Re-review rulings R14-R17 (family D spec section 5): every step holding a handler counts for the gate, and a lockable step's handler is refused anywhere else at build; only images are sandboxed in a preview; a handed-over file no field holds goes when its run ends; a job form not stopped by leaving counts as sent when accepted. |
| 18 | 2026-11-29 | D | Follow-ups R18-R19 (family D spec section 5): a job form counts as sent where its run is marked running, after the late refusals; a page built again forgets its route's steps and handler places first. |
| 19 | 2026-11-29 | C | Built; T1-T15 of the family C spec: the row options are for `@ui.rows` tables; a table's action gets keys taken from its state and checked against the rows it holds, never from the browser, and runs only from its table; groups and details worked out on the server, details never stored; chips and switches are the rows handler's `view`; `remember="browser"` one checked local-storage entry per table; `ui.cards` is a kind of table; `total_row=` a rows handler; `sticky_header=False` the new value. |
| 20 | 2026-11-29 | C | Review rulings R1-R10 (family C spec section 4): a failed read of a table's rows is the action's classified failure; held handlers are kept per route and forgotten on a rebuild, and a handler a table holds is refused anywhere else at build; kept filters are named by the declaration only and bound to the person; the builder swap is guarded and locked; view/key handlers only where given. |
| 21 | 2026-11-30 | C | Follow-ups F1-F3 (family C spec section 5): the builder swap is a re-entrant lock; the action's table hold is `held_by_table`; the kept filters' person digest is an HMAC keyed with the server's secret (old entries stop applying). |
| 22 | 2026-11-30 | E | Built; Q1-Q12, L1-L7, X1-X5 of the family E spec: `@ui.queue` is a `@ui.job` over a `@ui.rows` source, one run per tab, statuses in process memory per tab and person (`QueueView` never stored), Retry a failed row / the rest checked on the server, `ui.queue_table` drawn from RFDS cells; `live=` (2-3600 s) on sections (refresh = no reset, no skeleton, last data kept on failure) and `@ui.rows` tables (`LiveRows`), a browser ticker gated on visibility and on-screen, pause per visit; `ui.follow` follows the person's run in another tab of this process via the frame's ticker; `ui.export` holds its job's staged file with the outcome and issues the link at Download. |
| 23 | 2026-11-30 | E | Review rulings R1-R9 (family E spec section 4): a refresh already asked is not asked again and a new visit clears refreshes and follows; a queue hands its page at most two updates a second and the end's; a queue table is guarded per page; a broken run marks its rows; a running entry is kept, finished rows trimmed; the person digest is `salted_hmac`; refusals of job options; a shared progress part. |
| 24 | 2026-11-30 | B | Final review I-1, I-3, M1, M2, M4, M9, M10 (actions-and-dialogs spec F1-F7): a reviewed job is refused at every place that runs it straight (dialog/form submit, toast action, toggle, group action, `needs=`) through one helper; dialog ids and rows-table class names are digests of where and what they are, the same in every process; `arm_for` replaces an armed unspent key (a double submit runs once); a new visit closes an open review; one busy wording "{name} is running. Try again when it has finished." (other tab kept); a page or the `main()` dashboard built again forgets its last build's places, dialogs and confirmations (an embed or a model hook forgets nothing: its name is not its own); review keys capped by count and indexed by tab and person. |
| 25 | 2026-11-30 | E | Final review I-2, I-4, M3, M10 (long-work spec F1-F5): a new visit unmarks the runs it only followed (no phantom run holds a leave); the next row is marked Running before each update; `ui.queue_table(confirm=)` asks before Start/Continue/Retry, "Retry all failed" runs only failed rows; a wrong row return fails that row with a reference; the queue memory never evicts a running entry; a mixin's queue tested on its own. |
| 26 | 2026-11-30 | all | Final review M7, M8: `lex/ui.py`'s table grouped (handlers and returns, page structure, parts, forms/dialogs/confirm/steps, tables and cards, long work, ways out); docs: `ui.lines` and `exclusive=` on clicks.md, queue statuses and table state in on-open's "Stays", what an embed lacks and distinct embed names, `SECRET_KEY` rotation drops kept filters, one load with two `slow_after=` values. |
| 27 | 2026-11-30 | B, C | Final re-review C-1, M-1: `data.stable` (and so every dialog id and rows-table class name) is the same in every process -- code constants and sets encoded in a fixed order, no `id()`, no address, a `ui.confirm` digested as written; two different `ui.dialog`s behind the same words on one page get `-2` in build order. |
| 28 | 2026-11-30 | F | Built; I1-I16 of the family F spec: `ui.opens`/`ui.asks` click a `ui.button` in a raw build lex-app holds while it runs a page function (pages, dashboards, raw `lex_page`s, also when a production process learns a raw page), so ids, registries and server rules are a button's; `ui.embed` takes any part and `ui.form`, with the page's address for lines and steps in a `lex_page`; `ui.area_of`/`ui.area_for_request` (existing areas only, `None` alike)/`ui.private.read`; Reflex's own events handed on (1.829's refusal replaced), `ui.script`, raw `on_end=`, `on_leave(to)`; `group_cells=`/`group_label=`, a server-side group tick under `select="many"`, `ui.column(hidden=, visible=)`. |
| 29 | 2026-11-30 | F | Fix round (I17-I20): every raw `lex_page` is learned in `declare.install` and on `ui_open`'s reconnect, in every process, so its guards, step gates and table holds hold before any tab opens it (a page that cannot be built: logged once, its guarded/gated/held handlers refused); `ui.table(group_tick=True)` makes the group tick opt-in (needs `select="many"` and `group_by=`); `on_leave(to=)` by keyword (`""` without an address); `data.stable` keys functions by module and qualname. |
| 30 | 2026-11-30 | G | Built; G-1..G-4 of the family G spec: a reviewed job may be a table's `needs=` or group action (the review gets the server-checked `keys`/`key`/`group`, its key binds to that exact set and is re-checked at spend); `ui.review(summary_writes=True)` merges the summary's writes to its own state as the review opens; `ui.stat(tone=)` (RFDS status tone, a state value too, drawn by `data-lex-stat-tone` and lex-app's stylesheet); `ui.help` takes lines, `ui.text`/`ui.note` and `ui.each`. |
| 31 | 2026-11-30 | H | Built; H-1..H-8 of the family H spec: `overlays=` (raw components beside a record, list, form or calculation page, outside every section so never counted as tables); a job behind a table's toolbar or group button shows its progress and Stop in the toolbar; `ui.button(disabled=(state value, reason))` for a choice row's current button; a table action, group action and their review take `view` (the chips, from the server, bound into the review's key); `**bold**` and `` `code` `` in written `ui.text`/`ui.help` sentences (state values never parsed); `ui.summary(then=[...])` hands raw events on after a `summary_writes=True` review opens; `ui.raw_build(fn, route=)` builds a hand-registered raw page as a `lex_page`; `ui.column(kind="progress")`, in rows and group cells. |
| 32 | 2026-11-30 | review B1 | Identity on the tab is the server's: a person change (an event under another `sub` than `ui.State._ui_for`) starts the tab's whole state tree over and `ui.tabs.forget_tab` supersedes its runs and ends its process stores; an anonymous hydrate gets no delta; the pages spec's "next user of a tab" limit is removed. Every `/auth/*` answer is written by one helper (script data JSON-escaped, nonce CSP, nosniff, frame-ancestors); `/auth/logout` signs out only on a same-origin POST. One host registry (`LEX_INSTANCE_HOSTS`) feeds the sign-in, the event socket's CORS (never `*` when deployed) and frame-ancestors. |
| 33 | 2026-11-30 | review B1, round 1 | One guard (`handlers._keeps_tab`) on every path a run reaches its tab by, also from another worker. An anonymous session runs no event. The sign-out POST is accepted with the dashboard's Origin or a per-session HMAC token (`sign_out_token`), and `form-action` names lex-app, the identity provider and the dashboard. The owner record is written by every event of its person, and an unrecorded tree is kept only when it holds nothing. A person change ends the tab's shared-state links. An empty `sub` counts as nobody. `instance_hosts` merges `LEX_<ROLE>_HOSTS` into its surfaces, and every reader uses that registry. Round 2: a person change also drops every computed var's cache. |
| 34 | 2026-12-01 | review B2 | **Rule: everything lex-app can build is learned in `declare.install()`, in every process, fail-closed** - `@ui.page`, raw `lex_page` and `ui.raw_build` pages, `main()`, every model dashboard hook and the frame header; never left to Reflex compiling or evaluating a route (a production backend evaluates only stateful routes, often not `/`). A part that fails at the start is logged and its guarded, gated and table-held handlers (also those of tables it had made) are refused; `ui.raw_build` learns its page at once and checks its route; a process that compiles reuses the start's build. `ui.embed` takes the enclosing page's `requires=`; a kind is built under its page's raw build (`ui.opens` in `ui.each`). Interop spec I21-I25. |
| 35 | 2026-12-01 | review B2, round 1 | The start-up rule covers **every page the app holds**: `app.add_page`/`@rx.page` pages are built in every process when the server makes the app (a pass-through first in `app.api_transformer`) and on a reconnect, as Reflex builds them (no raw build). **Real fail-closed**: once any page or part fails during the start's learning, every `@ui.action`/`@ui.job` no completed build has shown is refused in that process; without a failure nothing changes. Over-refusal of a held handler shared with a working page accepted. Routes compared as Reflex keys them; a backend keeps no page tree; a table embedded outside any build is refused on a page with `requires=`. Interop spec I26-I32. |
| 36 | 2026-12-01 | review B2, round 2 | Learning never runs page functions on the event loop: inside a running loop (uvicorn's factory) it runs on a worker thread and is waited for; the reconnect and the first-event fallback use `run_orm`. The first event of a process learns the app's pages when the server did not (`LexSessionMiddleware`). lex.ui's own follow-ups (`on_end=`, `ui.summary(then=)`) of a handler that ran are never refused. Loose embeds are held weakly. Interop spec I33-I37. |
| 37 | 2026-12-01 | review B3 | **Rule: a server check decides by what happened, never by words or by a guess at an expression.** A refusal is its outcome kind (an empty `ui.Refuse` says its title or "This cannot be done."); a dialog opens and its submit runs only when the check's body ended done (`handlers.run_check`). A value the server reads with `getattr` (`ui.step(locked=/done=)`, `ui.field(options=)`, the title `opened=` reports) is exactly a field or computed var of the right type (`parts.state_field`), else refused at build (the title: `""`). `ui.confirm(acknowledge=)` only on `@ui.action`/`@ui.job`. Actions-and-dialogs spec T1-T5. |
| 38 | 2026-12-01 | review B3, round 1 | A file field's `check=` takes a file only when it returns `None` (a returned or raised `ui.Refuse` refuses it, in its words). A dialog's check decides in its own body: one that hands on to another handler has not passed (dropped, told, logged). Actions-and-dialogs spec T6-T8. |
| 39 | 2026-12-01 | review B4 | **Rule: what a browser sends is read by one strict form per kind, in a few steps whatever was sent.** One ASCII grammar for numeric text (sign, at most 30 digits before the point and 12 after, no exponent, no `_`) for number, money, percent, repeat rows and a search's `values`; a year is four digits from 0001, a day `YYYY-MM-DD`, a date and time `YYYY-MM-DDTHH:MM[:SS]` read in the app's zone (an offset converted). A state-field `options=` holding `None` offers nothing (unless `allow_new=True`). A datetime field's start is app-zone wall time, fixed or from the state (formatted in the browser). lex.ui's event numbers, the hand-off counter and date filters take ASCII digits and ignore anything else. Forms-and-steps spec V1-V6. |
| 40 | 2026-12-01 | review B4, round 1 | A date and time whose instant has no wall time in the app's zone is refused at the field. A datetime field carries its start beside the wall time it shows (`<key>__was`), taken back only when its wall time is what was sent: an unchanged value arrives exactly (seconds, fraction, the right one of a repeated hour). Kept filters read from the browser are bounded and ignored when hostile. Forms-and-steps spec V7-V9. |
| 41 | 2026-12-01 | review B5 | **Rule: a one-time key is bound to its call one way on both sides** (`review.call_of`: by name, the first parameter by position, defaults filled; a table's values as given, a page button's converted as Reflex will): a reviewed table job with a hint or `view` last runs; a guarded handler's first parameter may have any name. A review's summary is called the way the job is (a table's values **by name** - changes G-1/H-4). A reviewed start refused before its key is spent ends the review and says so (also a run already going, the page's hold). A table's action is claimed after its rows are given. Armed keys live 30 s; at most 500 keys per person. A plain toolbar or row button taking `view` is refused at build. A run's handed files are its own and released however it ends; a failed export's file goes. Actions-and-dialogs spec K1-K9. |
| 42 | 2026-12-01 | review B5, round 1 | A replayed reviewed job event (the running run started with the same key) is ignored and the first start runs; a refusal about the job's own run is a toast only, never left in `ui_failed`; a plain table button passing `view` itself builds; a table job's concurrent runs for other rows are kept, sharing the toolbar's bar and Stop. Actions-and-dialogs spec K10-K12. |

The family specs hold each decision's reasons and costs.
