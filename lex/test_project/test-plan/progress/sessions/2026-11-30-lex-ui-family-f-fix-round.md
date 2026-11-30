---
date: 2026-11-30
clusters: [1]
tests_added: 7
suite_tally: "Cluster 1: 1457 pass / 0 fail / 15 skipped"
---

The family F fix round landed as batch [1he](../../clusters/01-init/batches.md): every raw `lex_page` is learned in
`declare.install` (and on a reconnect), so its guards, step gates and table holds hold before a tab opens the page; a
page that cannot be built is logged once and what it held is refused; the group tick is opt-in
(`group_tick=True`); `on_leave` gets `to` by keyword; `data.stable` keys functions by module and name.
