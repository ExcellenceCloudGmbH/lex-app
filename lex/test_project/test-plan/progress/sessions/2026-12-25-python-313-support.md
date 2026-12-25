---
date: 2026-12-25
clusters: [1, 4, 8, 10]
tests_added: "15 new scenarios across 4 batches: 1jd (1.2180-1.2185), 4ad (4.283-4.285), 8af (8.206-8.208), 10ak (10.225-10.227)"
suite_tally: "1jd 6 pass, 4ad 3 pass, 8af 3 pass, 10ak 3 pass on both Python 3.12 and Python 3.13; full cluster suite 2,380 pass / 0 fail"
---

# Python 3.13 runtime support and standard-library adoptions

Adds Python 3.13 support alongside Python 3.12 (`requires-python = ">=3.12,<3.14"`, CI matrices on `3.12` + `3.13`) and adopts Python 3.13's built-in standard-library capabilities with clean 3.12 fallbacks:

- [Batch 1jd](../../clusters/01-init/batches.md) (`1.2180–1.2185`): deterministic `contextlib.closing` SQLite cleanup in `setup_with_ai` (eliminating Python 3.13's `ResourceWarning: unclosed database`), `queue.Queue.shutdown()` EOF signalling in MCP stdio probing, `mimetypes.guess_file_type` in `test_groups._asset_data_uri`, re-entrant thread-safe `@LexSingleton` construction, and direct `asyncio.EventLoop` creation in `lex.bin.lex`.
- [Batch 4ad](../../clusters/04-permissions/batches.md) (`4.283–4.285`): `copy.replace` immutable context updates in `UserContext.with_instance`, preserving subclass types and fields automatically.
- [Batch 8af](../../clusters/08-celery_async/batches.md) (`8.206–8.208`): double-checked locking in `cluster_cancel_index._get_client()`, fixing a cold-cache race where concurrent threads observed `_client_initialised == True` before `_client` was assigned.
- [Batch 10ak](../../clusters/10-api_layer/batches.md) (`10.225–10.227`): `mimetypes.guess_file_type` and `PathLike` support in `LexAPI.build_attachments_from_paths` so local filenames carrying `#` or `?` retain their real MIME types.
