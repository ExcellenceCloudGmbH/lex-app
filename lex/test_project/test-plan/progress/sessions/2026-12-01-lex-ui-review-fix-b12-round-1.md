---
date: 2026-12-01
clusters: [1]
tests_added: 6
suite_tally: "Cluster 1: 1694 pass / 0 fail / 15 skipped (one whole run: 1693 pass, 1.817 failing on the behaviour R60 replaced; brought to the design, 1cw+1ih+1ii 15 pass); docs site 210 pass"
---

Fix round 1 of the lex.ui final review's batch B12, from its review (m-1, m-2, m-4, n-1, n-2, n-3), batch
[1ii](../../clusters/01-init/batches.md). The tally above is the whole cluster at the end of B13 and this round.
- The reveal/hidden pair check runs on pages whose buttons open dialogs (placing the dialogs had cleared what it
  reads).
- A dead process's marks never reset a page the person comes back to: the sweep's waiting resets run after the
  opened page kept its states.
- Stop shows for a job that stops through its state's methods (`return self._steps()`, a helper calling
  `self.progress`).
- A code piece's `{name}` is filled in place, never sent for translation; `HOLDING_SECONDS` pinned; the harness sends
  a catch-all as `splat`, a list.
- Docs (with B13's): the Stop rule on every page showing Stop (m-3), positional-only parameters (n-4).
