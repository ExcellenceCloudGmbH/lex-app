---
date: 2026-12-25
clusters: [1, 4, 14]
tests_added: "11 new scenarios across 3 batches: 1jf (1.2191-1.2195), 4af (4.289-4.291), 14q (14.132-14.134)"
suite_tally: "1jf 5 pass, 4af 3 pass, 14q 3 pass across Python 3.12, 3.13, 3.14, and 3.15"
---

# Python 3.15 runtime support and PEP 810 / PEP 814 / PEP 661 adoptions

Stacked on `feat/python-3.14-support`, brings `lex-app` compatible with Python 3.15 (`requires-python = ">=3.12,<3.16"`, CI matrices on `3.12`, `3.13`, `3.14`, `3.15`) and adopts Python 3.15's built-in VM and standard-type features with zero-cost fallbacks for 3.12–3.14:

- [Batch 1jf](../../clusters/01-init/batches.md) (`1.2191–1.2195`): declares PEP 810 `__lazy_modules__` in `lex/bin/lex.py` so CPython 3.15's VM defers loading `uvicorn` and unused OS helpers on non-Streamlit CLI invocations while keeping `lex.ws_header_limits` eager ahead of every import; adopts Python 3.15's built-in `frozendict` (`PEP 814`) on `RegisteredJob.kwargs`; and updates packaging/CI matrices to include Python 3.15.
- [Batch 4af](../../clusters/04-permissions/batches.md) (`4.289–4.291`): adopts `frozendict` in `UserContext._normalize_permissions` so UMA grant mappings on frozen `UserContext` instances are genuinely immutable while remaining JSON/DRF serializable, and adopts built-in `sentinel` (`PEP 661`) for `api_key_requests._UNSET`.
- [Batch 14q](../../clusters/14-queries/batches.md) (`14.132–14.134`): adopts built-in `sentinel` (`PEP 661`) for `List._CONVERSION_FAILED` in typed GET query-parameter coercion.
