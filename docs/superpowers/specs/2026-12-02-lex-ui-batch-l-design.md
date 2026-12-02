# lex.ui batch L: what an app written with lex.ui alone ran into (2026-12-02)

An example app built with lex.ui only -- no raw Reflex, no styling of its own -- found five bugs and seven places where
lex.ui's default layout did not read well. Each was reproduced first (a cluster test through the public entry point, or
a compile check of a neutral page), then fixed in lex.ui. Tests: cluster 1, batches 1ir (bugs, 1.1950-1.1954) and 1is
(the look, 1.1955-1.1961). Roadmap decision 67.

## Bugs

- **L1 A state's value in a date or percent field crashed the page.** Reflex's client state (`ClientStateVar.create`)
  merges only its start value's *own* var data. lex.ui converts a state value for its input (`State.x.to(str)`), whose
  own var data is empty, so the `useState` hook read the state without the state's `useContext` -- before the page
  declared it, and, once Reflex memoized the input on its own (a date's, a percent's), never: "ReferenceError: ... is
  not defined". `pages/forms.held_in_browser` hands the client state its start with the whole var data; a field's
  value and a `ui.repeat(value=)`'s rows use it. Proved by compiling a page through Reflex's own page pipeline (its
  memoized components included) and checking that every component declares the states it reads before reading them,
  and in a browser on the neutral demo (`before-L1-model-crash.png` / `after-L1-model.png`).
- **L2 `self.state(Other)` in a searched choice's rows handler raised ImmutableStateError.** The search runs in the
  background, off the tab's lock; a rows handler's read of another state took it without the lock. The read now takes
  the lock when it runs in the background (`context.Invocation._snapshot_of`); a table's read already holds it. Read
  only, as for every rows handler.
- **L3 A review's money fact showed the raw float.** A summary's facts and figures are data (`ReviewView.facts`,
  `.items`); each now carries its value with the kind the browser formats (`jobparts._shaped`: money with its
  currency, `""` for the home currency; a whole number apart from one with decimals; percent; date; datetime; bool)
  and the dialog draws it with lex.ui's formatters (`_drawn_value`, `vocab.shape`), as a fact on a page. Text in a
  money fact stays text.
- **L4 `Harness.search` sent no form values.** It takes `values=` (what the person chose before the field), else what
  `h.fill` last gave the form, and sends them as the page does: only when the rows handler takes `values`, only the
  choices and boxes up to the field; a field no browser sends with the search is a `ValueError`.
  `ui.testing.search(..., values=)` too.
- **L5 A model table's foreign key showed only `str(record)`.** `ui.column("customer", related="code")`, or
  `related=<function of the record>`: the page's related records are read through lex-app's API as the person, one
  request per column (`data.related_labels`), and the label replaces the name in `<fk>__short_description`; the
  column still sorts by the key; a record the person may not read keeps its name. Refused on a field that is no
  foreign key, a field the related model lacks or that is a relation, with `kind=`/`show=`, and on a `@ui.rows` table
  (its rows say their own words).

Chosen over a server-side ORM read for L5: the API applies the person's permissions and the field-level masking
lex-app's grid applies; the cost is one request per foreign key column per page.

## The bare look

- **V1** The frame's product name: lex's header rules start at `html` (they lost to RFDS's neutral link, the text
  colour, dark on the dark band), and the name inherits the chrome's colour.
- **V2** A `ui.record` and a `ui.list` page stand in RFDS's page container (`rfds.page`: the page grid's outer
  margins), as a form and a calculation page already did: the title, facts, figures, cards, search box and next bar
  stand off the navigation and the window's edge, in line with the breadcrumbs.
- **V3** The record header takes the page header's width (`.rfds-page-header-context > .rfds-object-header`), and a
  fact's label column is as wide as its label (`label_width="max-content"`, `data-lex-fact`), its text not wrapping:
  a two-word label and its "?" stay on one line.
- **V4** A card's facts: the label column is at least its longest word and at most its words
  (`minmax(min-content, max-content)`), labels never break inside a word, a long value wraps in its own column.
  The status showed twice (beside the title and as the last fact: the status column was made twice and compared by
  identity); it shows once.
- **V5** Locked steps: one quiet line under the step list, the reason of the first locked step after the open one;
  the stepper marks every locked step and a click on one says its own reason. Was one line per locked step.
- **V6** A card's `ui.link` action is RFDS's link (the link colour, underlined); a table row's stays RFDS's small
  button (`Table._row_actions(links="card")`, the build place `"card"`).
- **V7** Under a dark browser preference the frame stays light: lex-app's rule (decision E13, `default_color_mode`
  light; inside lex-app a dashboard follows lex-app's switch). Documented in "The look" rather than changed.

Screenshots (neutral demo, made-up data, CPU-only sandboxed Chrome): `~/.cache/lex-rigs/batchL/shots/`.
