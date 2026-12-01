---
date: 2026-12-01
clusters: [1]
tests_added: 10
suite_tally: "Cluster 1: 1636 pass / 0 fail / 15 skipped"
---

Fix batch B10 of the lex.ui final review (R24, R25, R26, R32, R33, R34), batch
[1hy](../../clusters/01-init/batches.md).
- A button sends its handler the values written after it, never the browser's click: a parameter left out gets
  its default, one without a default must be given (refused at build); in the button and its `confirm=` dialog.
- A dialog's check takes the button's values (refused at build otherwise); `opens=` with a handler is refused.
- A guarded form whose action or job sends the person on is marked sent before the redirect reaches the browser.
- A `confirm=`/`ask=` dialog of a button in `ui.each` or a table's rows uses no item's words (refused at build).
- With `denied_as_missing`, a raw page's tab title is decided at install, and a refused load reaches the browser
  as a missing page; page actions and a list page's `?q=` are documented as the code places them.
