# lex.ui batch M: a refusal's button in place, one section, a wide table, a searched grid (2026-12-03)

Four items left after families A-L (the candidates list of 2026-12-03): one gap (G50) and three places where lex.ui's
default layout fell short (V8-V10). V7 (the frame stays light under a dark browser preference) stays as documented in
batch L: lex-app's rule. Each item was reproduced first -- a cluster test through the public entry point, a compile of
a built page, or a neutral demo page in a CPU-only sandboxed browser -- then fixed. Tests: cluster 1, batch 1iu
(1.1966-1.1974). Roadmap decision 72.

## G50: a refusal shown in place offers its button

A press's refusal could offer a way on in its toast (a handler returning `ui.toast(..., action=ui.button(...))`). The
same refusal shown in place -- a table whose read it refused, a section or part whose load it refused, a page refused
by a rule, a form's refusal above its submit -- offered nothing: "Your session has ended." with no "Reload page".

- **API.** `ui.Refuse(message, title=, action=ui.button("Reload page", Desk.reload_page))`. The button is checked
  where it is written, as a toast's (`results._toast_action`, now naming the argument it checks): an `@ui.action` or
  `@ui.job`, asking nothing first (no `confirm=`/`ask=`/`opens=`), shown and enabled, not a reviewed job, not a handler
  a dialog's check guards; its values are plain (text, numbers, true/false, None) because they wait on the server.
- **A rule may answer with it.** A `@ui.rule` returns -- or raises -- a `ui.Refuse`: its sentence is the refusal and
  its button is offered wherever the rule refuses. Raised, it is the rule's answer, not a failure (anything else a rule
  raises still refuses as a failure). `_ask` returns the `Refuse`; `_NotPermitted` carries its sentence, title and
  button; `_classify` puts the button on the `Outcome` (`Outcome.action`).
- **Where it is drawn.** A press: the toast carries it (`_toast(outcome)`, also headed by a denied rule's title). A form:
  inside its refusal above the submit (`forms._refusal`). A section's or a part's load: beside Try again (`kinds.states`).
  A table (rows or model): RFDS's message, Try again and the button (`tables.read_failed`, passed as `data_table(error=)`;
  a card grid's message too). A page a rule refused: under the no-access notice (`shell._decided`); never on a page
  shown as missing (`denied_as_missing`). A page kind's load that is refused goes to `/ui-error`, which keeps its
  sentence and Try again and leaves the button out: the error page is not the page the button belongs to.
- **Same server rules.** The button's handler is never named by the browser. The server notes the refusal's button
  with the refusal (`ui/offers.py`): its words reach the browser (`State.ui_offers[place]`, a table's
  `refused_offer`), the handler's id and its values stay on the server (`State._ui_offers`, a table's
  `_refused_offer`). A press sends only the place (`State.ui_offered(place)`, a table's `run_offer`); the server hands
  on the noted handler -- a declared `@ui.action`/`@ui.job` found among the states by its id
  (`handlers.declared_handler`) -- only while that refusal is the one shown there. The handler then runs as any button's
  event: its own `requires=`, its refusals, and the guards lex-app learned as the app started (`leave.unlearned`,
  `unstarted`). A new run of the load, a read that succeeds, another person on the tab remove the button.
- Places: a load's key (`runs.mark_finished` notes it with the failure, `mark_started` removes it -- which also covers
  a form's handler, whose key is the form's), `page:<route>` (`_ui_start`, beside `ui_access`), and a table's own state.

Chosen over sending the handler's event to the browser (as a toast does): a refusal in place is drawn from the state,
and a component's button cannot be bound to a handler chosen at run time; a generic "run what the server noted" event
keeps the browser from naming handlers or values. Chosen over keeping the call in process memory: the stored state
(Redis) holds it, so a press handled by another server process still finds it; it is a handler id and plain values.

## The look

- **V8 One section, no "On this page".** A `ui.record` of exactly one section draws no section list
  (`kinds.without_section_nav` removes RFDS's `rfds-object-nav` from the built page), so RFDS's 200 px column is gone
  and the section takes the width. Read as RFDS builds it: when RFDS builds it otherwise, the build stops with a
  sentence. Two sections keep the list; `tabs=True` with one section is drawn the same way (tabs need two). A section
  shown by a state value (`visible=State.x`) still builds: its entry would have been the list's only one.
- **V9 A wide table shares its width before it scrolls.** The stylesheet kept every cell on one line (1a24a646), so a
  grouped table of seven columns in a record at 1440 px overflowed and scrolled while its long text column could have
  wrapped -- and crushed the first column instead. Now a text cell wraps between its words (`white-space: normal`,
  never inside a word); a number, amount, share and date (RFDS's `rfds-num`) keeps its one line. The browser's table
  layout keeps every value on one line while they fit and scrolls only when even the words do not fit. This replaces
  the earlier rule (decision 72), which preferred scrolling to "Birch Secondaries" on two lines.
- **V10 A searched grid that found nothing says one line.** A `ui.cards` grid searched (its own box or a `ui.find` box)
  that found nothing drew the empty grid's "Nothing here yet / Nothing has been added here yet." -- under the page's own
  `found_in(otherwise=)` line. While the search holds text the grid now shows lex.ui's one quiet line, "Nothing matches
  “zz”." (`finds.grid_says_nothing_found`); the empty state stays for a grid with no rows at all. A part built after the
  grid that follows its rows with `found_in(otherwise=)` says it in its own words, and the grid's line is left out
  (`Following.nothing_found` empties the grid's slot while the page is built).

Screenshots (neutral demo, invented data, CPU-only sandboxed Chrome, 1440 px): `~/.cache/lex-rigs/batchM/shots/`.

## Review round 1 (review M; tests 1iu, 1.1975-1.1977)

- **M-1 (Important): an offer lives only while its refusal is shown there** (the coordinator's ruling). Every offer
  is noted with the page the tab shows and the person (`context.user_id_of`, the resolver the rest of lex.ui uses):
  `[id, values, page, person]`. A press takes it (`offers.take`): a second press runs nothing, as a place never
  offered; a press on another page, by another person, or on `page:<route>` for another route runs nothing. A new
  visit (`ui_open`) keeps only the offers of kept forms' refusals (`offers.keep_only`). A press's refusal is no offer
  in place any more: `mark_finished` notes one only for a load's part (`in_place=True`) or a form's refusal kept in
  `ui_refused`. A toast's button now sends only its place, `toast:<n>` (`offers.toast_place`), one at a time: the
  toast's `on_dismiss` drops it (`State.ui_offer_drop`), the next press (`mark_started(press=True)`, an action or a
  job; a load is no press) and the next refusal shown as a toast replace it. A toast closed with no word to the server
  keeps it until one of those or the next visit, still at most once: clicks.md says so.
- **m-1:** 1dj, 1dl, 1dn assert the form page's exact events: the submit and exactly one `ui_offered` (the form's
  refusal draws its button once, under its message).
- **m-2:** a table's offer carries its page and person; `run_offer` takes it on every press and runs it only for the
  same person on the same page, so a person signed in through a project's own resolver cannot press the last one's.
