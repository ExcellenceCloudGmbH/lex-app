---
date: 2026-12-25
clusters: [1, 4, 8, 10, 15]
tests_added: "17 new scenarios across 5 batches: 1je (1.2186-1.2190), 4ae (4.286-4.288), 8ag (8.209-8.211), 10al (10.228-10.230), 15t (15.102-15.104)"
suite_tally: "1je 5 pass, 4ae 3 pass, 8ag 3 pass, 10al 3 pass, 15t 3 pass across Python 3.12, 3.13, and 3.14; all 6 previously failing 15p/8c scenarios now pass on Python 3.14 with zero DeprecationWarnings"
---

# Python 3.14 compatibility fixes and PEP 649 / `compression.zstd` adoptions

Stacked on `feat/python-3.13-support`, brings `lex-app` compatible with Python 3.14 (`requires-python = ">=3.12,<3.15"`, CI matrices on `3.12`, `3.13`, `3.14`), resolves every Python 3.14 runtime regression, and adopts Python 3.14's built-in language and standard-library features:

- [Batch 8ag](../../clusters/08-celery_async/batches.md) (`8.209–8.211`) & [Batch 15t](../../clusters/15-calculation_logging/batches.md) (`15.102–15.104`): fixes `@lex_shared_task` on Python 3.14+, where Celery 5.6's `_getfullargspec` followed `wrapper.__wrapped__` via `inspect.signature` and rejected the `context` / `model_context` kwargs injected by `CalculationModel.dispatch_calculation_task` (fixing `15.72–15.74`, `15.77`, `8.146`, `8.149`), and verifies PEP 649 forward-annotated `@lex_shared_task` methods.
- [Batch 4ae](../../clusters/04-permissions/batches.md) (`4.286–4.288`) & [Batch 10al](../../clusters/10-api_layer/batches.md) (`10.228–10.230`): introduces `safe_signature` (`annotationlib.Format.FORWARDREF` on Python 3.14+) so PEP 649 deferred forward annotations in `ModificationRestriction` hooks and `HTMLReport.get_html` never raise `NameError` at request time.
- [Batch 1je](../../clusters/01-init/batches.md) (`1.2186–1.2190`): adopts Python 3.14's built-in `compression.zstd` (`PEP 784`) for large enterprise Keycloak OIDC access-token cookies that overflow 4,096 bytes under `zlib`, eliminates the two `asyncio` event-loop policy `DeprecationWarning`s slated for removal in Python 3.16, and applies `safe_signature` to Reflex startup, `full_migration_workflow`, and `lex/proxy.py`.
