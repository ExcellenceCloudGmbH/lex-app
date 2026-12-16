## 1. Init — Project Bootstrap

**What it tests:** The two CLI commands a brand-new user runs on day one:

1. **`lex setup`** — scaffolds `.env`, `.run/` (PyCharm configs), and `migrations/` in a fresh project directory
2. **`lex Init`** — applies migrations, syncs Django models to Keycloak (as Resources + Scopes), registers default roles and policies, and loads `INITIAL_DATA` if configured

If either command is broken, a new customer cannot start using the framework at all. This is the front door.

**Why first:** Every other cluster depends on a running database, a synced Keycloak realm, and loaded seed data. Without `lex setup` and `lex Init`, nothing else works.

**Fixtures needed:**
- A minimal test project directory (temp dir) with `lex_config.py`, `app.py`, and a sample model
- Mock Keycloak admin API (real HTTP boundary)
- Test JSON seed file referenced by `INITIAL_DATA`
- `SeedableItem` — simple `LexModel` used as the target of seed data

### 1a. `lex setup` — scaffolding

| # | Scenario | What We Assert |
|---|----------|----------------|
| 1.1 | Fresh directory | `.env`, `.run/`, `migrations/__init__.py` created |
| 1.2 | Existing `.env` preserved | Re-running `setup` does not overwrite user's `.env` |
| 1.3 | `.run/` configs regenerated | PyCharm run configurations (`Init`, `Start`, `Streamlit`) written with correct paths |
| 1.4 | Missing project root | Clear error message, no partial scaffolding |
| 1.5 | `find_project_root` resolves correctly | Walks up to find `lex_config.py` or uses cwd |

### 1b. `lex Init` — first-run initialization

| # | Scenario | What We Assert |
|---|----------|----------------|
| 1.6 | First run on empty DB | Migrations applied, tables created for all project models |
| 1.7 | Second run (idempotent) | No-op for migrations, Keycloak sync shows no drift, no errors |
| 1.8 | Adds a new model, runs again | New table created, new Keycloak resource registered with default scopes (`list`, `read`, `create`, `edit`, `delete`, `export`) |
| 1.9 | Renames a model, runs again | Keycloak resource renamed (not duplicated), old name removed |
| 1.10 | Deletes a model, runs again | Keycloak resource removed, excluded from sync list |
| 1.11 | Default roles registered | `admin`, `standard`, `view-only` roles created in Keycloak |
| 1.12 | Default scope → policy mapping | `create`/`delete` → admin only; `read`/`list` → all roles; `edit`/`export` → admin + standard |
| 1.13 | Keycloak unavailable (timeout) | Non-fatal error, clear message, local state consistent |
| 1.14 | Missing Keycloak env vars | Fails fast with actionable error naming the missing variable |
| 1.15 | Keycloak state file updated | `.keycloak_state.json` reflects current synced state |
| 1.16 | Excluded apps skipped | `legacy_data`, historical/metahistorical models, `AuditLog` not synced to Keycloak |

### 1c. `INITIAL_DATA` loading (part of `lex Init`)

| # | Scenario | What We Assert |
|---|----------|----------------|
| 1.17 | Seed data loads on empty database | Records created with correct field values |
| 1.18 | Seed data skips when data already exists | No duplicates, no errors, existing data untouched |
| 1.19 | Invalid seed data format | Clear error message, no partial load |
| 1.20 | Seed data with foreign key references | Related records resolved correctly |
| 1.21 | `lex_config.py` parses | `INITIAL_DATA` path and `PROJECT_GROUPS` read correctly |
| 1.22 | Missing seed file | Skipped gracefully with a log message, `Init` still succeeds |

### 1q. Migration file completeness gate ✅

**Gap:** A framework release must never rely on customer machines to generate
missing migration files during `lex Init`; that creates downstream duplicate
migration conflicts when the missing files are later committed in a follow-up
release.

**Scenario range:** 1.147 – 1.147. **Test file:** `lex/test_project/tests/init/test_1q_migration_files_complete.py`. **Type:** U. **Status:** ✅ Complete (Session 70 — June 2).

### 1s. Log-noise cleanup + lex-namespace debug control (EXC-1787) ✅

**Gap:** A customer running LEX App V2 locally (ticket EXC-1787) reported two
log-ergonomics problems. (1) urllib3's `InsecureRequestWarning` spams local logs
on every Keycloak request because TLS verification defaults off; the framework's
intent is clean logs by default, suppressed at startup with an opt-out
(`LEX_SUPPRESS_INSECURE_WARNING=False`). (2) There was no way to see the
framework's own `logger.debug(...)` without the third-party DEBUG firehose that
`LOG_LEVEL=DEBUG` pulls in; `LEX_LOG_LEVEL=DEBUG` must raise only the `lex.*`
namespace while root stays at INFO. (3) Local startup also emitted Python warnings
(e.g. Django's "Accessing the database during app initialization" RuntimeWarning);
a blanket `LEX_SUPPRESS_WARNINGS` gate (default on) quiets these, with an opt-out.

**Scenario range:** 1.159 – 1.168. **Test file:** `lex/test_project/tests/init/test_1s_log_cleanup_and_lex_debug.py`. **Type:** U. **Status:** ✅ Complete (Session 75 — June 8). Letter note: 1r is an in-flight WIP batch (lex_view embed helper), so this batch took the next free letter 1s.

### Batch 1t — `DISABLE_SERVER_SIDE_CURSORS` placement (production cursor crash)

`lex/lex_app/settings.py` declared `DISABLE_SERVER_SIDE_CURSORS = True` at **module level**, where Django ignores it — the flag is only read from the per-database config dict (`connection.settings_dict`). In deployed environments behind the `cloud-sql-proxy-...-pooling` transaction-pooling proxy, PostgreSQL server-side (named) cursors therefore stayed enabled, and every `.iterator()` query (permission filter backend, list views, exports) raised `psycopg2.OperationalError: cursor "_django_curs_..." does not exist` because the `DECLARE` and a later `FETCH` were routed to different backend connections. Deterministic per request → no reload recovered, and the calculation-log panel never loaded from the DB. **Fix:** loop over `DATABASES` after the default is resolved and set `DISABLE_SERVER_SIDE_CURSORS=True` on every PostgreSQL-engine alias, so `.iterator()` falls back to pooling-safe client-side reads.

| # | Scenario | What We Assert |
|---|----------|----------------|
| 1.169 | Flag set in every Postgres DB config dict | each PostgreSQL alias carries `DISABLE_SERVER_SIDE_CURSORS: True` inside its config dict — the only place Django reads it; guards against the module-level regression |
| 1.170 | Live default connection honours the flag | `connections["default"].settings_dict` reports it True on PostgreSQL (Django defaults the key to False when absent, so the old placement surfaces here as False); engine-gated for local SQLite |

**Scenario range:** 1.169 – 1.170. **Test file:** `lex/test_project/tests/init/test_1t_disable_server_side_cursors.py`. **Type:** U. **Status:** ✅ Complete (Session 78 — June 9). Source: `lex/lex_app/settings.py`.

### Batch 1u — Fast ASGI health/readiness probes ✅

**Gap:** PR #615 added a lightweight ASGI health/readiness layer so Kubernetes
liveness can return `200` without touching Django/DB, while readiness only
returns `200` once the database is reachable. A regression here either restarts
healthy pods (`/health` stops being cheap/static) or sends WebSocket/API traffic
to a pod before it can serve (`/readiness` lies ready).

| # | Scenario | What We Assert |
|---|----------|----------------|
| 1.171 | Health/readiness path helpers are disjoint | `/health` and `/api/health` are fast liveness only; `/readiness` and `/api/readiness` are DB-aware readiness only |
| 1.172 | Fast health ASGI app drains request body and returns static payload | multi-message request body is consumed; response is `200` with `{"status": "Healthy :)"}` and no-store headers |
| 1.173 | Readiness reflects DB availability | patched DB-ready seam returns `200 {"status":"ready"}`; DB-unavailable returns `503 {"status":"not-ready","reason":"database-unavailable"}` |
| 1.174 | Top-level ASGI app short-circuits probe paths | `/health` and `/readiness` call their lightweight ASGI apps and do not invoke Django |
| 1.175 | Non-probe HTTP delegates to Django | arbitrary application paths bypass health shortcuts and reach `django_asgi_app` |

**Scenario range:** 1.171 – 1.175. **Test file:** `lex/test_project/tests/init/test_1u_fast_health_asgi.py`. **Type:** U. **Status:** ✅ Complete (Session 81 — June 18). Sources: `lex/lex_app/fast_health.py`, `lex/lex_app/asgi.py`.

### 1v. `TIME_ZONE`↔`USE_TZ` coupling — `django_celery_beat` DatabaseScheduler correctness

`django_celery_beat`'s `DatabaseScheduler` reads naive datetimes through
`celery.utils.time.maybe_make_aware`, which **hardcodes naive == UTC**
(`ModelEntry.is_due` and `clocked.__init__`). The framework runs two beat
schedules through it: the recovery sweep (an `IntervalSchedule`) and future
history edits (a one-off `ClockedSchedule` fired at `History.valid_from`, see
`bitemporal_signals._schedule_future_activation`). Under `USE_TZ=False` (the
deliberate GCP/default production setting) Django stores **naive Berlin
wall-clock**, so if `TIME_ZONE` were a non-UTC zone beat would misread every
stored timestamp by the UTC offset — the interval sweep never becomes due and
clocked activations fire 1–2h late (DST-dependent). `settings.py` therefore
pins `TIME_ZONE = "Europe/Berlin" if USE_TZ else "UTC"`: under `USE_TZ=False`
the naive frame Django writes **is** real UTC; under `USE_TZ=True` datetimes
are tz-aware so the display zone stays free. Decoupling the two silently breaks
every beat-driven feature on a `USE_TZ=False` deployment.

| # | Scenario | What We Assert |
|---|----------|----------------|
| 1.179 | `USE_TZ=False` forces UTC | when `settings.USE_TZ` is False, `settings.TIME_ZONE == "UTC"` so beat's naive-as-UTC read is correct; under `USE_TZ=True` a display zone is still configured |
| 1.180 | Django's naive frame matches beat's assumption | under `USE_TZ=False`, `timezone.now()` is naive and within seconds of real UTC, so a stored timestamp round-trips through `maybe_make_aware` unchanged |
| 1.181 | Recovery `IntervalSchedule` is due in the live frame | replicating `ModelEntry.is_due` (`maybe_make_aware(last_run_at).astimezone(app.timezone)`): just-ran → not due with `next ≤ interval`; 3×-overdue → due (the original stuck-sweep symptom) |
| 1.182 | Future-edit `ClockedSchedule` fires at `valid_from` | `clocked(now+30s)` is ~30s away (not hours) and not due; a past target is due immediately — the exact path future history edits take under Celery |
| 1.183 | Non-UTC naive storage is misread by the offset (regression rationale) | the same instant stored naive-UTC round-trips exactly through beat's reader, while naive-Berlin is misread by ≥3600s — the skew the coupling eliminates |

**Scenario range:** 1.179 – 1.183. **Test file:** `lex/test_project/tests/init/test_1v_scheduler_tz_invariant.py`. **Type:** U. **Status:** ✅ Complete (Session 84 — June 26). Source: `lex/lex_app/settings.py` (USE_TZ↔TIME_ZONE coupling); guards the `django_celery_beat` `is_due` path it must keep correct.

---

### 1w. `LEX_TASK_RECOVERY_ENABLED` defaults OFF — stuck calc resets on restart

**What it tests:** the recovery master switch defaults to **off**, so the startup sweep (`_handle_calculation_model_reset`) stays in blind-abort mode and a stuck `IN_PROGRESS` calculation is reset to `ABORTED` on the next server restart when no recovery-supervisor pod is running (local dev, CI, un-provisioned deploys). The liveness-aware sweep otherwise skips rows a *tracked* recovery task owns — but that ownership record lingers in Redis across a restart, so without a running supervisor the row is orphaned `IN_PROGRESS` forever. The flag gates only the recovery registry/heartbeat/supervisor + the sweep skip-set; it never touches calculation dispatch, so a calculation that dispatches sub-calculations is unaffected either way.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.184 | Env unset ⟹ off | with `LEX_TASK_RECOVERY_ENABLED` absent, `settings.LEX_TASK_RECOVERY_ENABLED is False` — the startup sweep blind-aborts stuck rows on restart |
| 1.185 | Explicit `=true` opts in | `LEX_TASK_RECOVERY_ENABLED=true` ⟹ `True`, so a deployment running the supervisor pod keeps its dead-worker requeue behaviour |
| 1.186 | Explicit off + case-insensitive | `=false` ⟹ `False`; `=TRUE` ⟹ `True` (the `.lower() == "true"` parse is casing-tolerant) |

**Scenario range:** 1.184 – 1.186. **Test file:** `lex/test_project/tests/init/test_1w_recovery_default_deployment_target.py`. **Type:** U. **Status:** ✅ Complete (Session 90 — July 1). Source: `lex/lex_app/settings.py` (`LEX_TASK_RECOVERY_ENABLED` default `true` → `false`). Nested-dispatch untouched — 7j/7q/8ab all pass.

---

### 1y. IDE-aware setup run configurations

`lex setup` generates runnable project commands for the IDE that invoked it.
VS Code integrated terminals are identified from `TERM_PROGRAM`/`VSCODE_*`
markers; PyCharm and compatible JetBrains terminals are identified from their
host/terminal markers. No marker is universal, and inherited markers can
conflict, so ambiguous environments deliberately generate both `.run/*.run.xml`
and `.vscode/launch.json`.

The VS Code launch set runs `python -m lex` through `debugpy`, uses the workspace
root as `cwd`, loads `.env`, carries the command-specific environment, and maps
PyCharm's Celery worker-count macro to a VS Code `promptString`. Generated
entries are namespaced with `LEX:` and merged into existing JSON/JSONC so setup
does not remove user launch configurations.

| # | Scenario | What We Assert |
|---|----------|----------------|
| 1.203 | VS Code marker | only `.vscode/launch.json` is newly generated and reported |
| 1.204 | PyCharm marker | only `.run/*.run.xml` is newly generated and reported |
| 1.205 | No IDE marker | both IDE formats are generated as the safe fallback |
| 1.206 | Conflicting IDE markers | detection does not guess; both formats are generated |
| 1.207 | Cross-IDE parity | all ten commands retain module, args, env, cwd, `.env`, terminal, and worker prompt semantics |
| 1.208 | Existing JSONC launch file | custom configurations and inputs survive the LEX merge |
| 1.209 | Repeated setup | launch JSON is byte-identical with no duplicate configurations or prompts |
| 1.210 | Standalone generator | auto-detection is reused and the console wrapper exits successfully |

**Scenario range:** 1.203 – 1.210. **Test file:** `lex/test_project/tests/init/test_1y_ide_run_configs.py`. **Type:** U. **Status:** ✅ Complete (July 23). Sources: `generate_pycharm_configs.py`, `lex/bin/lex.py`, `pyproject.toml`.

### 1z. Streamlit auth proxy — iframe re-auth breakout (refused-to-connect fix)

**What it tests:** the Streamlit dashboard is embedded in an `<iframe>`. When the auth proxy (`lex/proxy.py`) has no valid identity it must re-authenticate — but Keycloak's login page is served with `X-Frame-Options: SAMEORIGIN` / `Content-Security-Policy: frame-ancestors 'self'` and cannot render inside a frame, so redirecting the iframe to the IdP makes the browser show "auth.&lt;host&gt; refused to connect". The proxy detects a framed document load (`Sec-Fetch-Dest: iframe`/`frame`) and breaks out to a top-level login instead, while leaving the ordinary top-level redirect and the API 401 untouched.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.211 | iframe → breakout, not IdP redirect | an unauthenticated `Sec-Fetch-Dest: iframe` document load returns a 401 HTML breakout (auto top-nav + `postMessage` + `target="_top"` link to the absolute `/auth/login`), never a `RedirectResponse` into the IdP |
| 1.212 | `<frame>` breaks out too | `Sec-Fetch-Dest: frame` is treated the same as `iframe` — both are framed contexts |
| 1.213 | top-level HTML still redirects | `Sec-Fetch-Dest: document` with `Accept: text/html` still redirects to `/auth/login` (a top-level page can render the IdP) |
| 1.214 | missing `Sec-Fetch-*` keeps redirect | a client that omits `Sec-Fetch-*` falls back to the pre-existing redirect (breakout only fires on a positively-identified frame) |
| 1.215 | non-HTML → 401 JSON | an XHR/API request (`Accept: application/json`) gets `{"error": "Authentication required"}` at 401, not a redirect or HTML |
| 1.216 | detector is case-insensitive + scoped | `_is_iframe_document_request` matches `iframe`/`FRAME`; `document` and a missing header are not framed |

**Scenario range:** 1.211 – 1.216. **Test file:** `lex/test_project/tests/init/test_1z_proxy_iframe_breakout.py`. **Type:** U. **Status:** ✅ Complete (2026-07-21). Source: `lex/proxy.py` (`_unauthenticated_response`, `_is_iframe_document_request`). Follow-up (separate change): give the embedded `auth_token` path a refresh token so the proxy renews silently instead of forcing re-login at the 4h SSO cap.

---

### 1aa. Embedded Streamlit token renewal ✅

**What it tests:** that the embedded Streamlit auth flow can renew itself — the token endpoint publishes when to renew, and the proxy adopts a renewed token instead of keeping the older one.

**Why a regression matters:** silent. Without a published expiry the caller has nothing to schedule against; if the proxy keeps the older token, every renewal is discarded and the session still dies at the original expiry — no error anywhere, just a user sent back to the login page mid-work.

**Scenario range:** 1.217 – 1.222. **Test file:** `lex/test_project/tests/init/test_1aa_embedded_token_renewal.py`. **Type:** U. **Status:** ✅ 6 pass.

---

### 1ab. Ignored client-role self-cleanup (`client-admin` platform role, LEX-5) ✅

**What it tests:** `lex init` builds tenant authz from every role found on the Keycloak client; roles in `IGNORED_CLIENT_ROLES` get no `Policy - <role>`. The sync only ever ADDS policies via Keycloak's import endpoint — it never deletes an entry just because it's missing from the re-imported payload — so a policy minted by an older lex-app for a role that later became ignored (here: the new platform-internal `client-admin` role, replacing the abandoned `release-manager`) would persist forever without an explicit cleanup step.

**Why a regression matters:** a stale `Policy - client-admin` silently grants tenant-app authorization to a role that is meant to be platform-internal only — exactly the authorization leak LEX-5 exists to close.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.223 | ignore-set contents | `client-admin` is in `IGNORED_CLIENT_ROLES`; the superseded `release-manager` is not |
| 1.224 | stale policy removed from config | a pre-existing `Policy - client-admin` is dropped from `auth_config['policies']` |
| 1.225 | reference detached from permission | a permission's `config.applyPolicies` has `Policy - client-admin` removed, other applied policies survive in order |
| 1.226 | no-op when nothing stale | a config with no ignored-role policy is left byte-for-byte unchanged |
| 1.227 | live delete by id | a live `Policy - client-admin` found via `get_client_authz_policies` is deleted via `delete_client_authz_policy` using its id |
| 1.228 | no-op when nothing live | no matching live policy → `delete_client_authz_policy` is never called |
| 1.229 | missing-id fail-fast | a matching live policy record without an `id` raises `CommandError` (mirrors `delete_resources_individual`'s permission-id check) |

**Scenario range:** 1.223 – 1.229. **Test file:** `lex/test_project/tests/init/test_1ab_ignored_role_policy_cleanup.py`. **Type:** U. **Status:** ✅ 7 pass. Source: `lex/lex_app/management/commands/init.py` (`IGNORED_CLIENT_ROLES`, `strip_ignored_role_policies`, `delete_stale_ignored_role_policies`). Design: `local_wiki/projects/admin-role-separation-5/README.md`. The live-delete-after-import ordering (so Keycloak's referential-integrity check on the policy delete passes) is not verified against a live Keycloak instance.

### 1ac. Streamlit session survival across an idle period ✅

**What it tests:** that a Streamlit dashboard left open and idle keeps working. Streamlit reads request headers off the *WebSocket handshake* (`st.context.headers` resolves the session's client), so every credential the proxy injects is a snapshot taken once, when the socket opened — and the socket then stays open for hours. Renewal therefore has to come from a channel that is still live: the proxy's `/auth/token`, which owns the refresh token and remains the only component allowed to spend it.

**Why a regression matters:** it is what the user sees. Before this batch an idle tab died on the access token's own lifetime and reported "Authentication Error: Missing user information" — a message about identity headers that were in fact present, on a page that could not recover, because the next rerun re-read the same frozen headers and invalidated again.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.230 | `/auth/token` needs the internal secret | a valid session cookie alone gets a 403 — page script can `fetch` with credentials, so the HttpOnly cookie must not be enough to exfiltrate a bearer token |
| 1.231 | the pull returns a token valid *now* | the response carries the refreshed token and its expiry, not the stale stored copy |
| 1.232 | the refresh token is never handed out | absent from the response — two components rotating it is the race the pull channel exists to avoid |
| 1.233 | an unrenewable session is a 401 | the caller must distinguish "renewed" from "sign in again" |
| 1.234 | session outranks the `st_access` cookie (HTTP) | forwarded as session auth *with* the refresh token; the cookie is set on every login, so consulting it first classified a fresh login as unrenewable `jwt` |
| 1.235 | an explicit `auth_token` still wins | the embedded renewal handoff keeps its precedence over the session |
| 1.246 | the WS handshake carries the renewable credential | the one moment a long-lived connection is handed anything must hand it the session's refresh token |
| 1.236 | a stale handshake token never replaces a renewed one | adopting on inequality reverted every renewal on the next rerun |
| 1.237 | a genuinely newer handshake token is adopted | a reconnect or a re-sourced iframe is a legitimate renewal path |
| 1.238 | renewal pulls from the proxy | the refresh token in session state stays untouched while the proxy answers |
| 1.239 | fallback when no proxy answers | the refresh token is spent only then — no second writer to race |
| 1.240 | identity survives an unrenewable token | the user stays authenticated and identified, flagged only as needing renewal |
| 1.241 | permissions are kept when Keycloak fails | a failed UMA lookup must not silently demote the user to no access |
| 1.242 | the refresher runs for session auth too | "the proxy handles it" meant nobody did — the proxy only delivers at handshake time |
| 1.243 | the refresher stops with the session | closing a tab sets no session-state flag, so a flag-only refresher outlived every abandoned session |
| 1.244 | a transient failure stays invisible | a proxy restart must not put a re-auth notice in front of someone reading a chart |
| 1.245 | a persistent failure surfaces recovery | past the grace window the cause is SSO max lifetime or a revoked session; a successful renewal clears the stamp |

**Scenario range:** 1.230 – 1.246. **Test file:** `lex/test_project/tests/init/test_1ac_streamlit_session_survival.py`. **Type:** U. **Status:** ✅ 17 pass.

### 1ad. Streamlit's asset bundle served ungated, and session durability ✅

**What it tests:** that loading a Streamlit dashboard is fast, quiet, and survives its own credential. Streamlit's frontend is code-split — 1.61 ships 365 JS chunks and names 107 of them in eager `<link rel="modulepreload">` tags — and the proxy in front of it authenticated every request through one catch-all route whose deny ran before it looked at the path. The bundle is therefore served by the proxy itself and never gated: it is package content from the installed wheel, identical for every install, with no tenant data and no identity. Everything else on the same host is the opposite, so half these scenarios exist to hold that line.

**Why a regression matters:** it is all three reports customers filed. Gate the bundle again and a credential-less moment is a hundred 401s, a cold start four times heavier than it needs to be, and — the one they saw — `TypeError: Failed to fetch dynamically imported module`, because Vite reports an HTTP failure on a dynamic `import()` as a type error. Widen the public allowlist by one path instead, and a dashboard becomes readable by anyone who knows the URL.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1753 | a chunk needs no credential | a hashed JS chunk returns 200 with no cookie, no `auth_token`, no `Authorization` |
| 1.1754 | cache headers cut both ways | content-addressed files are `immutable` for a year; `manifest.json` is `no-cache` — a stale manifest names dead hashes and causes the same TypeErrors from a different direction |
| 1.1755 | the bundle is compressed | a gzip-accepting client gets `Content-Encoding: gzip`, and compression actually reduces the bytes |
| 1.1756 | hashes cannot drift | the served directory is exactly `streamlit.file_util.get_static_dir()`, and holds the `index.html` that names the hashes |
| 1.1757 | a missing bundle degrades | an unlocatable bundle adds no routes and raises nothing — a slow authenticated `/static` beats an app that will not boot |
| 1.1758 | bootstrap endpoints are public | `/_stcore/health` and `/_stcore/host-config` reach the upstream with no credential (probes have no session; host-config is read before the WebSocket exists) |
| 1.1759 | the public path asserts no identity | none of the `X-Streamlit-User-*` / `X-Forwarded-User` headers are attached, so nothing downstream can read an anonymous probe as a signed-in user |
| 1.1760 | the boundary holds | `/`, `/media/**`, `/_stcore/upload_file` and an arbitrary app route all still 401 |
| 1.1761 | the socket is not public | an unauthenticated upgrade to `/_stcore/stream` is closed, not accepted |
| 1.1762 | the upstream client is pooled | four sequential requests share one client, not one each |
| 1.1763 | `Content-Encoding` survives | an encoded upstream body is relayed still encoded, so the saving is not thrown away |
| 1.1764 | every cookie survives | two upstream `Set-Cookie` headers both reach the client — losing Streamlit's XSRF cookie breaks the handshake |
| 1.1765 | the referrer is not leaked | proxied responses carry `Referrer-Policy: no-referrer`; the document URL holds a JWT |
| 1.1766 | a failed refresh keeps its keys | stale keys survive an unreachable Keycloak, and the retry is deferred — returning `None` used to reject every token in the cluster |
| 1.1767 | cold cache plus failure | no keys reported, and nothing raised (a raise here would become a 500 instead of an actionable 401) |
| 1.1768 | one fetch, not a hundred | 25 concurrent callers share a single blocking fetch |
| 1.1769 | reading keys never fetches | a cold cache reads as empty rather than blocking the event loop |
| 1.1770 | you come back where you were | `auth_callback` honours the stashed `next` instead of redirecting to `/` |
| 1.1771 | a hostile `next` is refused | `//host`, `https://host`, `http://host`, `/\host`, `\\host`, a bare host and `javascript:` are all rejected; same-origin paths survive intact |
| 1.1772 | the session is not trusted | an off-origin path already in the session still falls back to `/` — validating only on entry is how open redirects survive review |
| 1.1773 | the breakout can recover | the iframe recovery page's sign-in link is absolute, `target="_top"`, and carries the view being recovered |
| 1.1774 | stripping keeps the destination | removing `auth_token` preserves `model`, `pk` and the rest — dropping them would trade one bug for another |
| 1.1775 | only documents are redirected | `document` and `iframe` count; `empty` and `script` do not, so an XHR is served rather than 303'd |
| 1.1776 | the session key is derived, not demanded | `DJANGO_SECRET_KEY` yields a durable cookie key, and is not reused verbatim |
| 1.1777 | no configuration refuses to start | explicit secret, derivable secret, neither, and the published default all boot; only the first two are durable |
| 1.1778 | replicas need a shared store | `LEX_PROXY_REPLICAS>1` without Redis raises; with Redis it boots |
| 1.1779 | an unusable cookie is refused | `SameSite=None` without `Secure` raises (browsers discard such cookies outright), and so does a typo |
| 1.1780 | cross-site frames get a cookie | https defaults to `SameSite=None`; local http stays `lax` |
| 1.1781 | the session window outlasts a login | `--server.disconnectedSessionTTL` is passed and exceeds Streamlit's 120s default |
| 1.1782 | the CLI reports without blocking | the pre-flight warns about an undurable session key rather than refusing to start |

**Scenario range:** 1.1753 – 1.1808 (first numbered 1.247 – 1.302, which collided with 1ac, 1ad's theme follower, 1ae, 1af and 1ag; renumbered by a fixed +1506 on 2026-12-01). **Test file:** `lex/test_project/tests/init/test_1ad_proxy_assets_and_session_durability.py`. **Type:** U. **Status:** ✅ 56 pass, 42 subtests. **27 of the first 30 fail against the pre-fix tree**; 1.1760, 1.1761 and 1.1777 pass by design as guards. Measured and explicitly not a cause: JWT validation at 0.045 ms/request — 16 ms across all 365 chunks. Recorded **BUG-029** (a pre-existing cluster-1 flake) while running this batch.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1783 | the strip hands over every credential | the `auth_token` redirect re-issues `st_access`, so it never delivers fewer credentials than the response it replaces |
| 1.1784 | a bodiless response yields nothing | a 304 relays with no body chunk — `b""` would make GZip attach a body to it |
| 1.1785 | a mid-body failure is not a truncated 200 | the error propagates, so the browser sees a network error rather than a half-delivered chunk |
| 1.1786 | a probe with a body is not a 500 | `Content-Length` is never forwarded; httpx recomputes it from the real body |
| 1.1787 | the pooled client is per event loop | two successive loops get different clients |
| 1.1788 | the single-flight lock is per event loop | contended acquisition on a second loop does not raise |
| 1.1789 | a malformed integer setting does not stop the proxy | `LEX_PROXY_REPLICAS=auto` warns and defaults to 1 |
| 1.1790 | the bundle follows `baseUrlPath` | the mount moves to `/app/static`, and is not also left at `/static` |
| 1.1791 | the pre-flight mirrors the cookie rules | `SameSite=none` without `Secure`, and an invalid value, both fail on the main thread |
| 1.1792 | the https test agrees on both sides | `HTTPS://host` is recognised as a deployment by the CLI, as it is by the proxy |

**Scenarios 1.1783 – 1.1792** were added after an adversarial review of the first pass. All ten defects they pin lived in the *new* code, and four would have reproduced one of the three original symptoms by a different route — which is the argument for reviewing a fix as hard as the bug.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1793 | renewal reaches the proxy without an iframe reload | a newer token POSTed to `/auth/adopt` is adopted, and the session outlives its bootstrap token |
| 1.1794 | only the configured frontend may adopt | a foreign `Origin` and a missing one are both 403 |
| 1.1795 | adoption still validates | an unverifiable token is 401, an absent one 400 |
| 1.1796 | the preflight is answerable and scoped | 204 naming POST for the allowed origin, 403 for any other |
| 1.1797 | the allowlist derives from the instance hostname | `DOMAIN_HOSTED` alone permits adoption, and never `*` |
| 1.1798 | the localhost default is not promoted | `DOMAIN_HOSTED=localhost` trusts the shell's dev ports, not `https://localhost` |

**Scenarios 1.1793 – 1.1796** exist because the earlier fixes created the gap between them: freezing the iframe `src` protects the Streamlit session but removed the only channel a renewed token had. Verified before fixing — an embedded session 401s past its bootstrap token's expiry with a valid renewal sitting unused in the shell.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1799 | a closed pooled connection is retried | a request after the upstream's keep-alive expiry succeeds on a fresh connection |
| 1.1800 | the pool expires before the upstream does | the proxy's keep-alive expiry undercuts uvicorn's 5s, and reaches the client |
| 1.1801 | an unreachable upstream answers 502 | `RemoteProtocolError` yields 502 on both the public and the authenticated path |

**Scenarios 1.1799 – 1.1801** come from a production log rather than review: pooling connections is what made a stale one possible, and `RemoteProtocolError` escaped both existing handlers as an unhandled ASGI exception. `/media/...` is proxied, so the visible symptom was a document download that failed for no stated reason.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1802 | a failed request is logged at WARNING | a 404 asset and a 401 path both appear with method, path and status |
| 1.1803 | a successful asset stays quiet | suppressed by default, logged under `LEX_PROXY_ACCESS_LOG_STATIC` |
| 1.1804 | the log never carries the query string | `?auth_token=<jwt>` is recorded as `?<query>`, status preserved |
| 1.1805 | logging can be turned off | `LEX_PROXY_ACCESS_LOG=false` silences it without changing the response |

**Scenarios 1.1802 – 1.1805** exist because the production log for the bug in 1.1799–1.1801 had **no access lines**, so an asset failure could not be told apart from an auth failure or a missing file without curling the live host afterwards.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1806 | Streamlit's control exceptions are not Exceptions | `StopException`/`RerunException` derive from `BaseException`, so `except Exception` misses them |
| 1.1807 | the stop flag survives a rerun | a read interrupted by either is "do not stop", and raises nothing |
| 1.1808 | a real stop flag is still obeyed | the guard swallows control exceptions, not the answer |

**Scenarios 1.1806 – 1.1808** close the last live cause of the original report: the token refresher died on a script rerun, and a dead one is only replaced on the *next* run — so a rerun followed by idleness left nothing renewing the token. Found in a production log, which was only readable because 1.1802–1.1805 added the access log.

### 1ap. `lex reflex` — the Reflex command, its ports, and its workers' Django ✅

**What it tests:** that a project runs its Reflex dashboards the way it runs Streamlit's — `lex reflex` (default `reflex run`) from the project root, an `rxconfig.py` written once, fixed ports beside Streamlit's (8502 frontend, 8503 backend) handed only to the run modes that accept them, hot reload on the project's own files, a "Reflex" run configuration from `lex setup` — and that Reflex's worker processes, which the CLI never sets Django up for, get the CLI's environment.

**Why a regression matters:** a port Reflex refuses (`--frontend-port` on a backend-only run) stops the server before it starts; a worker without the project's `.env` sets Django up against the wrong database, and nothing says so.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.348 | `lex reflex` alone | runs `reflex run`; the CLI skips its Django bootstrap |
| 1.349 | arguments pass through | Reflex receives exactly the arguments given, `--help` included; project-less commands write nothing |
| 1.350 | rxconfig.py | written once from the template, never overwritten; Reflex runs from the project root |
| 1.351 | hot reload | the project's own top-level entries, never `.web`, hidden entries, virtualenvs or caches — and never an empty value |
| 1.352 | development ports | missing ports supplied; one chosen by flag, environment or config wins |
| 1.353 | one port per mode | backend-only, frontend-only and prod/preview runs each get only the port they can use |
| 1.354 | run configuration | PyCharm and VS Code both get "Reflex", running `reflex run` with the project's `.env` |
| 1.355 | a worker's environment | `prepare_environment()` mirrors the CLI and never overrides what is set; `setup_django()` never runs twice |
| 1.356 | one `.env` parser | the CLI's parser, shared with the workers |

**Scenario range:** 1.348 – 1.356. **Test file:** `lex/test_project/tests/init/test_1ap_reflex_cli.py`. **Type:** U. **Status:** ✅ Complete (2026-09-28). Batch: [1ap](batches.md).

### 1aq. Reflex dashboards — Keycloak sign-in, the Django ORM, and the `?model=&pk=` dispatch ✅

**What it tests:** that a Reflex dashboard gets what a Streamlit dashboard gets. Sign-in against the project's own Keycloak through Reflex Enterprise's `AuthPlugin` (no proxy), configured from the settings a project already has; the Django ORM from event handlers, which run on an event loop where Django refuses synchronous queries; a Django request's connection handling around every event; and lex-app's URL contract — `?model=&pk=` a record's dashboard, `?model=` a table's, neither the project's own — with Streamlit's checks and messages.

**Why a regression matters:** the first ORM query in a handler raising `SynchronousOnlyOperation`, one dropped database connection failing every later event until a restart, or a dashboard framed by lex-app asking the user to sign in with the wrong client.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.357 | `lex_config()` | the app module, Keycloak sign-in bound to the Keycloak session (no `offline_access`), no ports, valid app name; importing it creates no state |
| 1.358 | provider settings | `LEX_KEYCLOAK_*`, then `OIDC_*`, then Lex App's Keycloak settings — never `KEYCLOAK_CLIENT_ID` |
| 1.359 | the proxy's settings | `OIDC_ISSUER`, `OIDC_VERIFY_SSL`, the "Login with Keycloak" label |
| 1.360 | `run_orm` / `@orm` | synchronous Django code runs from the loop, returns, and raises its own errors |
| 1.361 | connection handling per event | stale connections retired around every event, never inside a transaction |
| 1.362 | the URL contract | each query string resolves to its view, in Streamlit's order |
| 1.363 | from the router | `resolve` and `current_record` read the URL an event sees, through the ORM |
| 1.364 | embed and logout | `lex_embed` and `is_logout_enabled` as lex-app sends them |
| 1.365 | the dispatch page | overriding hooks compiled in, broken hooks and structure modules refused loudly |
| 1.366 | the compiled app | sign-in routes, no Reflex Enterprise pages, `/ui-error` (where a failed `@ui.load` sends the browser), guard before `resolve`, then the lex.ui opener as every lex page's load events end, connection middleware, every dashboard |
| 1.367 | registration | the `Reflex` report and sidebar entry only when enabled; discovery never imports the Reflex package twice |
| 1.368 | granian's uvloop | Django setup on uvloop carries on and patches nothing, and `async_to_sync` works after it (rewritten for BUG-046; see 1bo below) |
| 1.369 | `LexUser` | `username` and `display_name` from Keycloak's claims |

**Scenario range:** 1.357 – 1.369. **Test file:** `lex/test_project/tests/init/test_1aq_reflex_dashboards.py`. **Type:** U + I. **Status:** ✅ Complete (2026-09-28). Batch: [1aq](batches.md). Permissions in Reflex dashboards are cluster [4n](../04-permissions/cluster.md); the search exclusion of the `Reflex` report is [10d](../10-api_layer/cluster.md).

### 1ar. Reflex dashboards sign in by themselves — no click, and the Keycloak session carries over ✅

**What it tests:** that a Reflex dashboard never asks a visitor to click to sign in when Keycloak can answer. Reflex Enterprise's `/login` is a palette that waits for a click; lex-app's (`lex_login_page`) starts the sign-in itself — the plugin's own redirect at the top level, a silent `prompt=none` request in a frame — and shows the button only when a click is the one way left, without ever bouncing a visitor back and forth.

**Why a regression matters:** a user signed in to lex-app clicking "Login with Keycloak" on every dashboard, after every restart of the Reflex server, in every new tab; or, worse, a dashboard bouncing between itself and Keycloak for ever.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.370 | `/login` is lex-app's page | the plugin's `login_page` by import path; signing in shown, the button only under `login_needs_click`; the browser check on mount; a project's own page wins; the palette for any other providers |
| 1.371 | the top level | signed out: the plugin's own redirect to Keycloak, interactive, the page asked for kept; signed in: on to that page; React's repeat mount does nothing |
| 1.372 | never a loop | the button within the retry window, automatic after it and at once after a sign-out; a sign-in that cannot start leaves the button and the plugin's error |
| 1.373 | in a frame | `prompt=none` with the plugin's own client, callback, state and PKCE; the button once Keycloak has said it cannot answer silently |
| 1.374 | "sign in first" | Keycloak's silent-request errors, through the plugin's callback, bring up the button for the same page with no error; any other error is the plugin's to report |
| 1.375 | storing tokens | a stored sign-in ends the need for a click; a token cookie over 4096 bytes is reported once, naming Keycloak's "Full scope allowed" |

**Scenario range:** 1.370 – 1.375. **Test file:** `lex/test_project/tests/init/test_1ar_reflex_automatic_sign_in.py`. **Type:** U. **Status:** ✅ Complete (2026-09-28). Batch: [1ar](batches.md).

### 1as. Reflex dashboards — a Keycloak access token too large for its cookie is stored compressed ✅

**What it tests:** that a Reflex dashboard keeps a user signed in when Keycloak's access token is larger than a browser will keep in a cookie (4096 bytes). Reflex Enterprise keeps the session, and a user's tabs in step, through its cookies; lex-app stores such a token compressed and restores it where the plugin reads the cookie, byte for byte, so everything else runs as the plugin wrote it.

**Why a regression matters:** with the cookie refused, a restart of the Reflex server or a new tab signs the user out, and one tab's sign-in signs the others out — in a realm with many clients, that is every user.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.376 | stored compressed, read as issued | a token too large for its cookie is stored compressed, small enough to keep; the plugin reads back the token as issued, and computes `at_hash` and the tab hash from it |
| 1.377 | only where needed | a token that fits is stored as the plugin would; one compressed already is not compressed again; compression that would enlarge a token is skipped; an opaque token is compressed whole |
| 1.378 | read defensively | damaged or forged compressed values — bad base64, truncated, too many parts, unknown form, inflating past the cap, not UTF-8 — are no token; the plugin's own values read as before |
| 1.379 | what the log says | compressing is logged once with both sizes; a token too large even compressed, or one compression cannot shrink, is one warning naming the cookie and "Full scope allowed" |
| 1.380 | the browser's cookie | a session with no tokens of its own — a new tab, a restart — restores the token from the cookie the browser sends |

**Scenario range:** 1.376 – 1.380. **Test file:** `lex/test_project/tests/init/test_1as_reflex_token_cookie_compression.py`. **Type:** U. **Status:** ✅ Complete (2026-09-28). Batch: [1as](batches.md).

### 1at. A Reflex development run behind one port — Reflex Enterprise's single-port proxy gets the Starlette app ✅

**What it tests:** that a Reflex development run serves its pages and its backend through the backend's one port, the way the platform runs dashboards in a pod. Reflex Enterprise's single-port mode proxies every path the backend does not own to Vite; lex-app hands that proxy the Starlette app it is written for, which Reflex 0.9.12 passes only as `starlette_app`.

**Why a regression matters:** the dashboard's URL answers `/ping` and 404s every page, and the instance's dashboards are gone.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.381 | repaired as Reflex loads rxconfig.py | the rxconfig.py `lex reflex` writes, and a hand-written one that keeps lex-app's sign-in, leave the proxy taking the Starlette app once Reflex has loaded them, and the configuration is still the project's |
| 1.382 | one port, both servers | run the way Reflex runs it, the backend's port answers the backend's routes itself and every other path, query string included, from the frontend server |
| 1.383 | once, and only where needed | repairing again changes nothing; a proxy that already takes the Starlette app, or names no `app` parameter, is left exactly as it is |

**Scenario range:** 1.381 – 1.383. **Test file:** `lex/test_project/tests/init/test_1at_reflex_single_port_proxy.py`. **Type:** U. **Status:** ✅ Complete (2026-10-02). Batch: [1at](batches.md).

### 1au. `lex --version` — the version /health reports, answered from anywhere ✅

**What it tests:** that `lex --version` prints the lex-app version a project runs — the one `/health` reports, read from `lex._version` rather than the package metadata — and answers from any directory without setting Django up.

**Why a regression matters:** "which version are you on?" is the first question support asks and the installation guide's first check. Without the option, `lex --version` answers `No such option`; read from the metadata, it disagrees with `/health` on every image built from a git ref.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.384 | the version /health reports | `lex --version` prints `lex, version <lex._version.__version__>` and exits 0, even when `lex/_version.py` was stamped after install and the package metadata says otherwise |
| 1.385 | answered from anywhere | in a directory that is no project, and that Django cannot load as an app, `lex --version` exits 0 with one version line |

**Scenario range:** 1.384 – 1.385. **Test file:** `lex/test_project/tests/init/test_1au_lex_version.py`. **Type:** U. **Status:** ✅ Complete (2026-10-03). Batch: [1au](batches.md).

---

### 1av. Startup hardening — nested project root, broken lex_config.py, cache tables, CORS origins ✅

**What it tests:** a Lex project in a subfolder of a repository runs with `python -m lex` and no wrapper variables; a broken `lex_config.py` stops startup instead of silently running with defaults; a fresh database no longer needs a manual `createcachetable`; `LEX_CORS_ALLOWED_ORIGINS` narrows CORS.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.386 | lex_config.py marks the root | `backend/` from itself and a subfolder; the git toplevel without the file |
| 1.387 | CLI in a nested project | fresh `import lex.bin.lex` in `backend/Inputs`: `PROJECT_ROOT=backend/`, settings `lex_app.settings` (a project `settings.py` is not loaded) |
| 1.388 | config fails to load | `ImproperlyConfigured` naming the error, from `ready()`'s check |
| 1.389 | wrong key types | each of the four keys (and legacy names) named in the error; a valid file loads; no file passes |
| 1.390 | after migrate | `post_migrate` creates `default_cache`/`oidc_cache`; a second run is harmless |
| 1.391 | before the initial-data load | `async_ready` has created the tables by the time it checks for data |
| 1.392 | `LEX_CORS_ALLOWED_ORIGINS` | unset: allow-all as before; set: only the listed origins |
| 1.405 | home boundary | `lex_config.py` in the home directory never wins; marker-less folders fall back to themselves |

**Scenario range:** 1.386 – 1.392, 1.405. **Test file:** `lex/test_project/tests/init/test_1av_startup_hardening.py`. **Type:** U (1.390–1.391 I). **Status:** ✅ Complete (2026-10-18). Batch: [1av](batches.md).

---

### 1aw. A plain pytest run is set up like `lex pytest` — PyCharm's test tree works ✅

**What it tests:** that a plain pytest run — PyCharm's runner, VS Code, a terminal — in a project with a `lex_test_config.yaml` gets the setup `lex pytest` does, from lex's pytest plugin, and that `lex pytest` runs on the same plugin.

**Why a regression matters:** PyCharm's test tree showed one collection error and no tests for every lex project, and projects copied `lex pytest`'s setup into their own `conftest.py` to work around it. If the plugin and `lex pytest` drift apart, the same suite passes in one and fails in the other.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.393 | the PyCharm way | a model-importing, database-writing test passes under `python -m pytest`, with lex's warning policy in force |
| 1.394 | inactive elsewhere | without a `lex_test_config.yaml` the plugin does nothing |
| 1.395 | the opt-out | `-p no:lex` switches it off |
| 1.396 | the entry point | `lex = "lex.tools.pytest_plugin"` in pyproject |
| 1.397 | collect-only needs no database | an unreachable database does not stop `--collect-only` |
| 1.398 | a database that cannot be set up | exit code 4 with the database's error, no test run |
| 1.399 | groups are markers | configured groups are markers; an undeclared marker exits 4 |
| 1.400 | invalid test config | exit code 4 with the loader's message |
| 1.401 | pytest-django alongside | refused with a message naming `-p no:django` |
| 1.402 | a copied conftest | whichever set up first, nothing is set up twice |
| 1.403 | one implementation | `lex pytest` and `lex pytest-groups` pass the plugin with `-p no:lex` |
| 1.404 | test run configurations | `Tests` and one per group, for PyCharm and VS Code |

**Scenario range:** 1.393 – 1.404. **Test file:** `lex/test_project/tests/init/test_1aw_pytest_plugin.py`. **Type:** U / I. **Status:** ✅ Complete (2026-10-15). Batch: [1aw](batches.md).

---

### 1ax. The Process model feature removed from the public surface ✅

**What it tests:** `Process` — the abstract model a project subclassed to describe a workflow — is gone, and every door into it is shut: the import, the admin site's registry, the registration branch, the reserved class name, and the `Process` node type in the model-structure payload. `HTMLReport`, the sibling feature that shares the same machinery, was deliberately kept, so each scenario checks it still works.

**Why a regression matters:** a feature that is only half removed is worse than either state. A surviving `registerProcess` collects classes nothing reads; a stale `Process` in `_RESERVED_CLASS_NAMES` keeps rejecting a project's own model for a framework class that no longer exists; a `Process` node type sends the frontend to an endpoint that is gone.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.406 | not importable | `lex.core.models.Process` raises `ModuleNotFoundError`, `Process` left `__all__` |
| 1.407 | no registry left | no `processes` / `registerProcess` / `get_process_structure_func` / `_register_process_model`; the HTMLReport equivalents survive |
| 1.408 | the name is the project's again | `class Process(LexModel)` validates; `LexModel`, `CalculationModel`, `HTMLReport` and `Historical*` still raise |
| 1.409 | no `Process` node type | the structure payload types nodes `Model` / `HTMLReport` / `Folder` only |

**Scenario range:** 1.406 – 1.409. **Test file:** `lex/test_project/tests/init/test_1ax_process_feature_removed.py`. **Type:** I. **Status:** ✅ Complete (2026-10-22). Batch: [1ax](batches.md).

### 1bo. A project's startup leaves asyncio unpatched and `async_to_sync` usable ✅

**What it tests:** that setting up a downstream Lex project changes nothing about asyncio. Every process the project runs does this setup: the web server, a Celery worker, a management command, Streamlit. `asyncio.run` stays the standard library's, and synchronous code can call into async code with `async_to_sync` as often as it needs to, from any thread.

**Why a regression matters:** `LexAppConfig.ready()` used to call `nest_asyncio.apply()`, and nest_asyncio's `asyncio.run` never closes its loop. The first `async_to_sync` with thread-sensitive work (Django's async ORM, the Reflex ORM bridge) left that open loop in the calling thread, and the second call blocked on it forever (BUG-046). A Celery task, a command or a dashboard would hang on its second call, without any error.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.665 | set up with no running loop | after `django.setup()` of a downstream project in a fresh interpreter, `asyncio.run` is the standard library's, and two `async_to_sync` calls with thread-sensitive work both return, on the calling thread |
| 1.666 | set up inside the server's loop | the same when `lex_app.asgi` is imported inside a running asyncio loop, as uvicorn does |

1.368 (1aq, granian's uvloop) was rewritten to the same contract: setup on uvloop carries on and patches nothing.

**Scenario range:** 1.665 – 1.666. **Test file:** `lex/test_project/tests/init/test_1bo_bootstrap_leaves_asyncio_unpatched.py`. **Type:** U (fresh interpreter, no database). **Status:** ✅ Complete (2026-11-06). Batch: [1bo](batches.md). The startup reset's side of the same bug is cluster [8d](../08-celery_async/cluster.md).
### 1bc. Deployed secret key, session lifetime and PKCE ✅

**What it tests:** the sign-in settings a deployed instance runs with. A pod with `DEPLOYMENT_ENVIRONMENT` set refuses to start without its own `DJANGO_SECRET_KEY`, or on the key published in this package. The Django session cookie lives `LEX_SESSION_COOKIE_AGE_DAYS` (default 31) days and the OIDC library's session clock 30 days, so Django no longer ends a sign-in before Keycloak's 30-day idle window. Both relying parties on the shared Keycloak client -- Django's `/oidc/authenticate` and the dashboard proxy's `/auth/login` -- send a PKCE S256 challenge and keep the verifier server-side.

**Why a regression matters:** a pod on the public key signs with a value anyone can read; a Django session shorter than Keycloak's logs people out early; one relying party without PKCE blocks requiring PKCE on the client.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.481 | deployed, no key | `ImproperlyConfigured` naming `DJANGO_SECRET_KEY` |
| 1.482 | deployed, published key | `ImproperlyConfigured` |
| 1.483 | private key, local run | the deployed pod signs with its key; a local run keeps the development key |
| 1.484 | lifetime defaults | cookie 31 d, library clock 30 d (inside the cookie), RS256 only, PKCE with the client secret |
| 1.485 | lifetime from the environment | 45 → 45 d / 30 d; 10 → 10 d / 9 d; `abc` and `1` refuse to start |
| 1.486 | the library accepts the lifetimes | `RefreshSessionMiddleware` constructs with the defaults and the 2-day minimum |
| 1.487 | sign-in redirect | `code_challenge_method=S256`, challenge = S256(session verifier), no verifier in the URL |
| 1.488 | code exchange | the token request carries `code_verifier` and the client secret; the user is signed in and sent to `next` |
| 1.489 | proxy sign-in | `/auth/login` redirects with an S256 challenge and no verifier |

**Scenario range:** 1.481 – 1.489. **Test file:** `lex/test_project/tests/init/test_1bc_auth_settings_hardening.py`. **Type:** U (1.481–1.486, 1.489), I (1.487–1.488). **Status:** ✅ Complete (2026-11-06). Batch: [1bc](batches.md).

### 1bd. lex-app 2.5 on django-oauth2-codeflow 3.0: settings, routes and bootstrap ✅

**What it tests:** the settings and bootstrap half of the long-lived sessions plan (P4). The OIDC middlewares run in the library's order; server-to-server Keycloak traffic can use `KEYCLOAK_INTERNAL_URL` while tokens keep the public issuer; TLS to Keycloak is verified on deployed instances; CORS is strict by default (security flag `CORS`); `LEX_INSTANCE_HOSTS` is parsed in one place; the library's sign-out events reach stdout; the contract endpoints are routed and public; `lex init` keeps the client's sign-in hardening and writes no migration into the library.

**Why a regression matters:** wrong order or issuer → spurious sign-outs; permissive CORS → any site acts as the user; invisible sign-out events → no alert.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.490 | middleware order | auth middlewares in the plan's order, no 2.x aliases, library E001 passes |
| 1.491 | internal discovery, public issuer | discovery may be internal, `OIDC_OP_ISSUER` stays public; PKCE + `client_secret_post` |
| 1.492 | TLS and encryption keys | `KEYCLOAK_VERIFY_SSL` on when deployed; `OIDC_TOKEN_ENCRYPTION_KEYS` parsed |
| 1.493 | strict CORS | instance origins only, no `*`, no localhost when deployed; `LEX_SEC_CORS=false` opt-out |
| 1.494 | CORS on the wire | foreign origin gets no CORS grant; allowed origin gets credentials |
| 1.495 | redirect targets | sign-in follows `next` only to instance hosts |
| 1.496 | `LEX_INSTANCE_HOSTS` | JSON, fallback, bad input |
| 1.497 | sign-out events visible | `event=oidc.session.*` on stdout at INFO |
| 1.498 | contract routes | `api/auth/session`, `oidc/auth-complete` routed, public |
| 1.499 | `lex init` keeps hardening | `attributes` merged, `frontchannelLogout` restored |
| 1.500 | no library migration drift | nothing planned for `oauth2_authcodeflow` |

**Scenario range:** 1.490 – 1.500. **Test file:** `lex/test_project/tests/init/test_1bd_auth_core_settings.py`. **Type:** U (1.490–1.493, 1.496–1.497, 1.499–1.500), I (1.494–1.495, 1.498). **Status:** ✅ Complete (2026-11-06). Batch: [1bd](batches.md).

### 1be. Streamlit dashboards sign in through the app (the Django-anchored hand-off) ✅

**What it tests:** plan "long-lived sessions" §6.3. A dashboard holds no Keycloak token of its own: with no `__Host-lex_dash` handle, its proxy sends the frame to the same-site app host's `oidc/handoff`; the app mints a single-use code for the browser's sign-in (or answers `login_required` -- never Keycloak in a frame); the proxy redeems it in-process into a `DashboardBinding` on the user's `OIDCSession`; every request and socket then gets a fresh token of that sign-in from the broker, and only that token and identity headers reach Streamlit. `LEX_STREAMLIT_AUTH` (legacy / dual / handoff) switches it, with legacy untouched.

**Why a regression matters:** dashboards that log out every five minutes, refresh tokens in customer code, Keycloak pages that cannot render in a frame, redirect loops when cookies are blocked, or a user who can name someone else's identity to Streamlit.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.501 | a framed dashboard hands off | 303 to `<app>/oidc/handoff?aud=streamlit&return&state`; nonce cookie `__Host-lex_dash_hs` with the plan's attributes; `lex_hs=1` on the return URL |
| 1.502 | the app host the user signed in on | framed: the frontend's own listed origin (`lex_app_origin`; Django's session cookie is host-only); standalone: the listed app host same-site with the dashboard; unlisted `lex_app_origin` ignored; an unlisted Host is a 400, never a redirect |
| 1.503 | the round trip | through the real `oidc/handoff`: handle cookie (HttpOnly; Secure; SameSite=None; Partitioned; Path=/; 30 d), nonce cleared, back on the requested view, binding on the user's sign-in |
| 1.504 | only token + identity upstream | marker stripped first; `Authorization` = the sign-in's current token; no refresh/id/other token headers |
| 1.505 | state binding, single use | foreign state never redeemed; a replay is refused and revokes the first binding |
| 1.506 | 60-second code | an older code signs nothing in; the frame gets the `required` page |
| 1.507 | ended sign-in | binding revoked at its next use; document → fresh hand-off, handle cleared; XHR → 401 `session_expired` |
| 1.508 | Keycloak down | still-valid token kept; then identity only + `X-Lex-Auth-Degraded`; never a 401; `/auth/token` 503 |
| 1.509 | WebSockets | token + identity only; no handle / ended → accept, then close 4401 |
| 1.510 | `/auth/token` | 200 for the frozen cookie (either name); 403 without the secret; 401 only without a handle or once ended |
| 1.511 | logout, sign_out | binding revoked; signed-out page; `sign_out` → app `oidc/total_logout`, foreign `rd` replaced |
| 1.512 | blocked cookies | a code without its nonce is never redeemed; second attempt → storage-access / new-tab page, no loop |
| 1.513 | `login_required` | v2 `required` message posted to the listed `lex_app_origin` only; never `*`, no token |
| 1.514 | `/auth/required` | the Streamlit recovery target posts `session_ended`; 404 in legacy |
| 1.515 | concurrent hand-offs | two frames both complete; at most five nonces kept |
| 1.516 | daily cookie re-set | no churn the same day; re-set for 30 days after a day; the handle never changes |
| 1.517 | dual mode | handle wins over a legacy session; legacy still works; no credential → hand-off, not `/auth/login` |
| 1.518 | handoff mode | `auth_token` ignored and dropped; `/auth/adopt` no-op 200; `/auth/login` → hand-off; `/auth/callback` 404 |
| 1.519 | legacy mode | `/auth/handoff`, `/auth/required` 404; a handle cookie is ignored |
| 1.520 | proxy-owned headers (BUG-037) | client copies of identity/token headers never reach Streamlit, HTTP and WS, legacy and hand-off |
| 1.521 | the flag at the proxy | unset → legacy; case-insensitive; a typo refuses to start; handoff keeps no token store |
| 1.522 | `lex streamlit` pre-flight | typo, missing app host, missing dashboard host refused; replicas without Redis fine in handoff, refused in dual; http warns |
| 1.523 | Streamlit: 401 vs 503 | 401 → recovery at once; 503 / unreachable → never; legacy keeps its grace window |
| 1.524 | Streamlit recovery | the dashboard document goes to `/auth/required` (embedded only), navigated by itself -- a sandboxed component frame may not navigate its parent (run under node against that rule); legacy message unchanged |
| 1.525 | no refresh token in Streamlit | header sync takes the access token only; hand-off sign-out → `/oauth2/sign_out` |
| 1.526 | Streamlit signs in a hand-off | identity and token from the proxy's headers, auth method `handoff` |
| 1.527 | component sandboxes | `allow-popups-to-escape-sandbox` in both; no `allow-top-navigation` |
| 1.528 | `lex_view` base | validated `lex_app_origin` is the base and event origin; foreign/malformed ignored; loopback only locally |
| 1.529 | `prune_dashboard_sessions` | deletes expired codes and revoked/ended/expired/unused bindings; keeps live ones; dry run; CASCADE |
| 1.530 | digests only | no code, state or handle in clear in the database |
| 1.531 | ALLOWED_HOSTS | every app host of `LEX_INSTANCE_HOSTS` (no port) is allowed; the custom domain reaches the hand-off |
| 1.532 | migration | nothing planned for `authentication` |
| 1.533 | cross-site WebSocket (BUG-039) | a socket from another origin or `null` → 4403 before any credential, after accept() with the hand-off, in the handshake in legacy; nothing upstream; own origin and no Origin relayed |
| 1.534 | dual: dead handle | falls through to the legacy session; the legacy answer clears the handle; `/auth/token` renews through legacy; socket relayed as legacy; dead handle alone → 401 |
| 1.535 | no off-origin target (BUG-040) | `/%2Fhost/`, `/%5Chost/`: marker redirect, hand-off `return`, cookie-blocked page targets, 503 refresh, legacy `auth_token` strip all stay on the dashboard origin |
| 1.536 | redeem lock | the one locking read is `FOR UPDATE OF` the code table; the sign-in row is read, never locked |
| 1.537 | daily re-set claimed only where it can be set | `/auth/token` and a WebSocket handshake leave `cookie_set_at`; the page re-sets for 30 days |
| 1.538 | pull cookie name | https proxy (`STREAMLIT_URL` or `SESSION_HTTPS_ONLY`): unprefixed `lex_dash` ignored, `__Host-lex_dash` works; plain http: unprefixed works |
| 1.539 | sign-in watcher | `/auth/status` 200 / 401 `session_expired` (binding revoked) / 401 `not_authenticated`, no-store, no cookie, 404 in legacy; every hand-off page carries the watcher, which runs in the dashboard document once, asks every minute while visible and on becoming visible, and on 401 goes to `/auth/required` (run under node) |
| 1.540 | deactivated user | binding revoked `user_inactive`; pull 401; socket 4401; status 401; document → fresh hand-off, handle cleared; nothing upstream |

**Scenario range:** 1.501 – 1.540. **Test file:** `lex/test_project/tests/init/test_1be_streamlit_handoff.py`. **Type:** U and I (transactional where the proxy's worker threads must see the rows). **Status:** ✅ Complete (2026-11-06). Batch: [1be](batches.md).

### 1bf. MCP embeds sign in with a single-use ticket, into a read-only cookie ✅

**What it tests:** plan "long-lived sessions" §6.5 (MCP embed). `lex_embed_view` used to put the MCP client's access token in the frame URL (`auth_token`). Now the URL carries `lex_embed_ticket` (single-use, 60 s); the token stays server-side in a refresh-less `OIDCSession`; a middleware redeems the ticket into `__Host-lex_embed`, which lives no longer than the token and may only read.

**Why a regression matters:** a bearer token back in URLs (history, logs, `Referer`), a replayed ticket signing someone in, or a `SameSite=None` cookie that can write -- a cross-site request forgery channel.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.541 | a ticket for a valid token | opaque ticket; token kept encrypted in a refresh-less sign-in; digest, `aud=embed`, frontend origin, 60 s |
| 1.542 | redeem | 302 to the URL without the ticket (other parameters kept); cookie attributes; Max-Age ≤ the token's life |
| 1.543 | once | a used ticket sets nothing; the replay ends the first embed |
| 1.544 | 60 seconds | an older ticket sets nothing |
| 1.545 | its own frontend | another host gets nothing; the ticket is spent |
| 1.546 | reads as the MCP user | `api/auth/session` with the token's roles; a login-protected read is served |
| 1.547 | never writes | POST/PUT/PATCH/DELETE → 403 `permission_denied` before the view; OPTIONS passes |
| 1.548 | dies with the token | 401 and the cookie removed |
| 1.549 | a real sign-in wins | the session user, not read-only |
| 1.550 | no ticket for bad tokens | forged, wrong audience/issuer, expiring, missing → nothing stored |
| 1.551 | the MCP tool | ticketed URL only in the result's `_meta` (the widget's); content, structured content and narration carry the clean `view_url`, no ticket, no token; caller `auth_token` dropped |
| 1.552 | back-channel logout | ends the embed |
| 1.553 | no redeem by a write | a POST never spends the ticket |
| 1.554 | ticket redirect stays on origin | paths decoding to `//host` or `\host` redirect to a path on the app origin, other parameters kept |
| 1.555 | the holder may render again | the frame holding the ticket's embed presents it again → ticket stripped, no new cookie, embed kept; anyone else's replay revokes |
| 1.556 | HEAD never redeems | no cookie, ticket unused, no binding; the GET then redeems |

**Scenario range:** 1.541 – 1.556. **Test file:** `lex/test_project/tests/init/test_1bf_mcp_embed_ticket.py`. **Type:** I (transactional). **Status:** ✅ Complete (2026-11-06). Batch: [1bf](batches.md).

### 1bg. Reflex dashboards stay signed in as long as Keycloak keeps the session ✅

**What it tests:** `LexKeycloakAuthState`, the Reflex Enterprise provider that keeps a dashboard's own Keycloak tokens (decision D5), hardened per plan "long-lived sessions" §6.4: the `at_hash` an ID token is checked against (where the tab checks one) comes from the access token the tab holds now; only `invalid_grant` signs the dashboard out (configuration errors keep the tokens with an ERROR, outages keep them and back off, and every refresh that keeps them re-arms the browser's timer; a userinfo 401 gets one refresh, a userinfo outage serves the same user's cached profile while the access token is valid); once the access token has expired and cannot be renewed, nobody is served -- no profile, permissions or token, `/login` says sign-in is temporarily unavailable -- yet the user is not signed out (the Reflex equivalent of the HTTP 503); Keycloak's answer is verified before it is stored (30 s leeway, one key-set refetch for an unknown `kid`); one refresh per refresh token across tabs (process memory, swept and capped) and replicas (Redis lock `lex:rx:refresh:{sha256(rt)}`, kept alive while its leader works; Fernet-encrypted set at `lex:rx:refreshed:{sha256(old rt)}` for 120 s, sealed for that refresh token and adopted only by the same user and Keycloak session); a second refresh within 30 s is suppressed (a clock that stepped back suppresses nothing); cookies last 30 days; Keycloak's back-channel logout signs the dashboard out through `lex:kc_sid_ended:{sid}`, audited once.

**Why a regression matters:** dashboards sign users out during a Keycloak blip, a misconfiguration, a clock skew or a key rotation, two tabs refresh each other's tokens once a second all day (armira, 2026-10-28), every tab hammers Keycloak, a dashboard stays signed in after the user was signed out everywhere else, or a dashboard serves an identity Keycloak no longer vouches for -- or another user's.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.561 | another tab's refresh is accepted | the plugin alone rejects B's refreshed pair (`at_hash`); lex accepts it and resolves the profile; one token call in all |
| 1.562 | a mismatched pair fails, no check invented | ID token of one exchange + access token of another fails (the plugin alone accepted it); a cookie-only tab keeps no at_hash |
| 1.563 | `invalid_grant` signs out | the scheduled refresh tells the browser `reset_auth`; INFO names `invalid_grant`; no back-off |
| 1.564 | configuration errors keep the tokens | `invalid_client`, `unauthorized_client`, `invalid_scope`, `invalid_request`, issuer `invalid_grant`: cookies unchanged, ERROR naming the client settings, no call within 300 s, a call after |
| 1.565 | outages keep the tokens and back off | 503 page, 502 `temporarily_unavailable`, 429, connect timeout, refused: tokens kept, WARNING, no call within the back-off, 5 s then 10 s, recovery clears it; never a sign-out |
| 1.566 | expired, Keycloak cannot renew (revised in review) | unreachable or `invalid_client`: no permissions (not even the grant cached for the expired token; `has_permission` refuses), no access token, no profile; cookies kept, no sign-out, `sign_in_unavailable`, refresh re-armed; Keycloak back → the same user, no new sign-in |
| 1.567 | userinfo 401 | exactly one refresh (the tab's refresh token), one retry with the new access token |
| 1.568 | userinfo outage | cached profile; a new tab gets its verified ID token's claims; no refresh, no sign-out |
| 1.569 | tabs refreshing at once | one token call; one `refreshed`, the others `adopted` the same new token through `_set_tokens` |
| 1.570 | the published set lives 120 s | a stale tab adopts it at 100 s without a call; at 130 s a stale tab asks Keycloak |
| 1.571 | the refreshing tab fails | the waiting tab keeps its tokens (`lock_wait`), then backs off with the failed refresh token; one call |
| 1.572 | cooldown | a second refresh 10 s later is `suppressed` (current token returned, no call, no sign-out); 31 s later it refreshes |
| 1.573 | 30-day cookies | lex's four cookies 30 d; the plugin's provider and module keep 7 d; the post-import check accepts lex's class, ERRORs on a short one |
| 1.574 | supported plugin release | 0.9.7 passes and is what `requirements.txt` pins; 0.9.8 logs a WARNING naming both and the module |
| 1.575 | Redis configured but down | tabs still share one refresh per round (process memory); one WARNING, not one per operation |
| 1.576 | across replicas (real Redis, opt-in) | one call; the set is in Redis under the frozen key, PTTL ≤ 120 s, a Fernet token with no token in clear; lock released; another replica adopts it |
| 1.577 | back-channel logout | the POST records `lex:kc_sid_ended:{sid}` (no Django sign-in matched); that session's tabs are signed out at validation and at the scheduled refresh without a Keycloak call; another session untouched |
| 1.578 | no stale-marker loop | tokens issued after the logout validate; a logout without `sid` records nothing |
| 1.579 | the marker in Redis (opt-in) | another Redis client reads it, TTL 90 d, value = the logout time |
| 1.580 | the profile cache is not a sign-in (review) | lex's per-event middleware keeps a valid profile, drops it once the access token expired; the next read renews silently: same user, one refresh, no new sign-in |
| 1.581 | `/login` waits for the renewal (review) | the page shows "Sign-in is temporarily unavailable. Retrying"; `start_login` re-arms the refresh, no Keycloak redirect, no button; on success the browser returns to `redirect_to` (`/fund`) |
| 1.582 | never another user's profile (review) | Ada's cached profile + Bob's tokens in the jar + userinfo 503: Bob's verified ID-token claims, Ada's profile no longer cached |
| 1.583 | clock skew (review, BUG-050) | Keycloak 2 s ahead: stored, signed in; 600 s ahead: refused before storing, tokens kept, ERROR names the clock, back-off, no sign-out |
| 1.584 | key rotation (review, BUG-051) | a new key published beside the old: one more key-set fetch, refresh stored, a new sign-in valid; an unpublished key: refused before storing, tokens kept, no second fetch within the minute |
| 1.585 | a kept refresh is retried (review) | 503, `invalid_client`, back-off and cooldown each send `trigger_access_token_refresh` |
| 1.586 | the lock outlives a slow leader (review) | lock 0.2 s, Keycloak 0.6 s, second tab at 0.3 s: one call; `refreshed` + `adopted`; no sign-out |
| 1.587 | planted sets are not adopted (review) | another user's set, a set sealed for another refresh token, another Keycloak session's set: Keycloak is asked, still Bob in `s-bob` |
| 1.588 | process memory is bounded (review) | 500 expired sets + one write → 1 entry; a store capped at 3 keeps the 3 expiring last |
| 1.589 | a clock stepped back (review) | refreshed, clock −1 h: the next refresh is made, not suppressed |
| 1.590 | one audit entry (review) | back-channel sign-out at the scheduled refresh: one `session_expired` (`backchannel_logout`), no token call |
| 1.591 | the Redis lock outlives a slow leader (review, opt-in Redis) | lock 0.2 s in Redis, still there at 0.45 s; one call; the other replica adopts; released afterwards |

**Scenario range:** 1.561 – 1.591 (1.592 – 1.600 unused). **Test file:** `lex/test_project/tests/init/test_1bg_reflex_session_hardening.py`. **Type:** U (1.561–1.576, 1.580–1.591), I (1.577–1.579). **Status:** ✅ Complete (2026-11-06; review fixes the same day). Batch: [1bg](batches.md).

### 1bh. The shipped sign-in helper for tests (`lex.lex_app.tests.auth`) ✅

**What it tests:** `sign_in(test_case, client, user, client_roles=..., uma_permissions=...)`, the supported way for lex's and downstream projects' tests to sign in under lex-app 2.5, where roles come only from the OIDC sign-in and a signed-in write asks Keycloak for UMA permissions before the view runs.

**Why a regression matters:** every downstream suite breaks on upgrade, or sends test tokens to the developer's real Keycloak.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.601 | roles reach lex | `api/user/` answers exactly the given client roles and the e-mail |
| 1.602 | writes never reach Keycloak | a signed-in POST reaches its view (405), the UMA stub answered once with the session's own token, no 401/503 |
| 1.603 | stubbed UMA is lex's answer | `api/user_permissions/` returns the given permissions in ra-rbac form |
| 1.604 | nothing outlives the test | after the cleanups: real UMA function, original `AUTHENTICATION_BACKENDS`, empty UMA cache |
| 1.605 | why it exists | `force_login` + old `session["oidc_userinfo"]` carries no roles in 2.5 |
| 1.606 | a method's own `@override_settings` does not leak | after a test whose method is decorated with `@override_settings` and calls `sign_in`: neither the method's setting nor the sign-in backend remains |

**Scenario range:** 1.601 – 1.606. **Test file:** `lex/test_project/tests/init/test_1bh_test_sign_in_helper.py`. **Type:** I. **Status:** ✅ Complete (2026-11-06).

### 1bi. The lex CLI answers a failing management command like manage.py ✅

**What it tests:** `lex <command>` for a forwarded Django management command that raises `CommandError` (`lex oidc_check` finding a problem, a missing argument).

**Why a regression matters:** operators run `lex oidc_check`, `lex oidc_cleanup` and friends from the sign-in docs and from the daily maintenance job; an expected answer must read as one line with an exit code, not as a crash.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.607 | one line and its exit code | `lex oidc_urls` without its host exits 1, stderr has `CommandError: Error: the following arguments are required: host`, no traceback |
| 1.608 | `--traceback` keeps the exception | `lex oidc_urls --traceback` lets the `CommandError` reach the caller |

**Scenario range:** 1.607 – 1.608. **Test file:** `lex/test_project/tests/init/test_1bi_cli_command_errors.py`. **Type:** I. **Status:** ✅ Complete (2026-11-06). Batch: [1bi](batches.md).

---

### 1bp. A frame another application put on screen does not get to move that tab ✅

**What it tests:** who the proxy's framed-401 page is allowed to navigate. The breakout exists because Keycloak refuses to be framed, so an unauthenticated frame must not be redirected to the IdP; it answers with a 401 page carrying three layers — an automatic top-level navigation, a `lex-auth-required` `postMessage`, and a `target="_top"` link. The automatic layer now runs only when `Sec-Fetch-Site` says this origin is also the one framing it (or when a client names no embedder, the pre-existing behaviour 1.214 pins). A frame on someone else's page keeps the 401, the message and the link, and takes nothing.

**Why a regression matters:** the top window belongs to the page the user is reading. A frame that cannot authenticate has learned something about itself, not about that page — and moving the window anyway is how a sidebar click inside an instance ended up parked on the dashboard host with an SSO round trip already completed. Narrowing it too far is the opposite failure: 1.669 and 1.670 are the counterweight, because withholding the navigation from everything strands the dashboard's own recovery.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.667 | the shell's frame leaves the shell's tab alone | `same-site` → no `window.top.location`; still 401, `lex-auth-required`, `target="_top"` |
| 1.668 | an unrelated embedder has no more claim | `cross-site` → the same |
| 1.669 | this origin's own frame still recovers | `same-origin` → the automatic navigation is kept |
| 1.670 | a client that names no embedder is unchanged | absent `Sec-Fetch-Site` → pre-existing behaviour |
| 1.671 | the embedder check is a header read | casing cannot defeat it |
| 1.672 | the frame the report builds is let in | the URL the real `Streamlit` report produces, loaded as a framed document against the real proxy app, banks the token, is redirected without it and ends on the dashboard's own bytes |
| 1.673 | the fault and the amplifier, observed together | the URL the report produces with no session token still 401s, and that 401 moves no window |

**Scenario range:** 1.667 – 1.673. **Test file:** `lex/test_project/tests/init/test_1bp_frame_does_not_take_the_tab.py`. **Type:** U. **Status:** ✅ Complete (2026-11-03). Batch: [1bp](batches.md).
### 1az — a machine endpoint on the dashboard origin cannot take over the user's tab

**What it tests:** the Streamlit proxy serves pages a person looks at and endpoints that exist only for code, on one host. Its re-auth machinery — whose purpose is to move the *top* window and then return the browser to whatever 401'd — may now only be reached by the first kind.

**Why a regression matters:** LEX-1477. A hidden, zero-sized `/_lex/theme-relay` frame 401'd on a proxy that did not serve that route yet, got the frame-breakout page, and sent the whole tab to `/auth/login?next=/_lex/theme-relay`; the OIDC round trip then parked it on a blank storage document. Intermittent, silent, and unconnectable to a theme shim by anyone looking at it.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.415 | a utility path is never a return target | `_safe_next_path` rejects `/_lex/*`, `/_stcore/*`, `/auth/token`, `/auth/adopt`; pages with query and fragment survive |
| 1.416 | a stashed utility path lands on `/` | `auth_callback` re-validates and falls back rather than honouring it |
| 1.417 | no return target for a top-level utility visit | the login redirect carries no `next` |
| 1.418 | a hidden utility frame gets a 401, not a breakout | JSON 401, no `window.top.location` anywhere in it |
| 1.419 | a framed dashboard still breaks out | the 401 HTML breakout, still carrying the view as `next` |
| 1.420 | a top-level visit is sent back to the frontend | 303 to the configured frontend origin |
| 1.421 | an unconfigured deployment does not bounce to localhost | the relay is served instead |
| 1.422 | the framed relay is untouched | 200, the shared key, `frame-ancestors <frontend>` |

**Scenario range:** 1.415 – 1.422. **Test file:** `lex/test_project/tests/init/test_1az_proxy_tab_takeover.py`. **Type:** U. **Status:** ✅ Complete (2026-10-26). Batch: [1az](batches.md). Frontend twin: `process-admin-general-client` batch F12u.
### 1ay — `ALLOWED_HOSTS` accepts the instance's own backend Service name

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.410 | short Service name accepted | `lex-backend-<instance>` is among the derived hosts |
| 1.411 | the three longer DNS forms accepted | `.<ns>`, `.<ns>.svc` and `.<ns>.svc.cluster.local` are all present |
| 1.412 | nothing added off-cluster | no instance identifier yields `[]`, whatever the namespace says |
| 1.413 | unreadable namespace degrades | an empty namespace yields exactly the short name, and does not raise |
| 1.414 | the namespace file is read safely | `_k8s_namespace` on a missing path returns `""` rather than raising |

**Scenario range:** 1.410 – 1.414. **Test file:** `lex/test_project/tests/init/test_1ay_allowed_hosts_in_cluster.py`. **Type:** U. **Status:** ✅ Complete (2026-10-25). Batch: [1ay](batches.md).

---

### 1bj. The initial-data load survives restarts and a second server process ✅

**What it tests:** the load `lex start` runs when every seed model is empty ends in one of two states, the whole seed or a clear report, however many server processes come and go during it. It runs in a non-daemon thread (a stopped process waits for it), one process decides at a time under a PostgreSQL advisory lock, and `lex_initial_data_load_state` records whether the last load finished.

**Why a regression matters:** a load cut off mid-write leaves rows the "models are empty" gate reads as existing data, and the seed is never loaded again, silently.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.609 | not a daemon | the load thread started from `lex-async-ready` has `daemon=False` and loads the seed |
| 1.610 | the second process waits | it decides only after the other load ended, and never loads a second copy |
| 1.611 | a killed load is reported | `interrupted` + ERROR, no load over partial rows |
| 1.612 | a stopping process gives up waiting | `abandoned` |
| 1.613 | MQ/Worker | inside `WaitForTasks` |
| 1.614 | the process waits for the load | a real interpreter exits only after the load |
| 1.615 | a failed load | recorded and reported at the next start |
| 1.616 | died before writing | loaded again |
| 1.617 | lock released | free after a load |
| 1.618 | existing data | the ordinary skip |

**Scenario range:** 1.609 – 1.618. **Test file:** `lex/test_project/tests/init/test_1bj_initial_data_load_restart.py`. **Type:** I. **Status:** ✅ Complete (2026-11-10). Batch: [1bj](batches.md).

---

### 1bk. The Streamlit handshake stays inside everyone's header budget ✅

**What it tests:** the auth proxy hands Streamlit the user's Keycloak access token in headers, so the token *is* a header line — and used to be three of them. Two limits sit on that line: `websockets` refuses one over `WEBSOCKETS_MAX_LINE_LENGTH` (8192 by default), and the ingress one over 16 KB. This batch covers the ceiling (`lex/ws_header_limits.py`, applied before anything can import `websockets`, reported when the installed release ignores it) and the single copy of the credential that now crosses to Streamlit.

**Why a regression matters:** the failure is silent. uvicorn's `websockets-sansio` handler neither answers the handshake nor closes the socket when the parse fails, so lex-1483 showed a dashboard that never loaded, an open connection, and no log line naming a header (LEX-894). The ceiling only works if it is installed before the library's first import, which nothing observable at runtime would reveal, and only if the installed library reads the variable at all — it has existed since websockets 13. Every one of these scenarios passes trivially with a small token and the old code, which is why they assert the mechanism rather than a size.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.619 | the ceiling is the default | importing `lex.ws_header_limits` with the variable unset leaves it at `65536`, well above the library's own 8192 |
| 1.620 | an operator's value wins | a configured `WEBSOCKETS_MAX_LINE_LENGTH` is never overwritten |
| 1.621 | applied in time | `lex/bin/lex.py` imports it before `uvicorn`, `lex/proxy.py` before `websockets` — asserted on the import statements, not on a mention |
| 1.622 | one copy, HTTP | a proxied request carries the token as `Authorization` only; `X-Forwarded-Access-Token` and `X-Streamlit-Access-Token` are gone |
| 1.623 | not two Authorizations | a caller's own `Authorization` never travels beside the proxy's |
| 1.624 | one copy, handshake | the WebSocket handshake carries it once, and `bearer_from_headers` still reads it |
| 1.625 | a ceiling not in force says so | a websockets release parsing below the configured limit produces a warning naming both numbers |

**Scenario range:** 1.619 – 1.625. **Test file:** `lex/test_project/tests/init/test_1bk_streamlit_header_budget.py`. **Type:** U. **Status:** ✅ Complete (2026-11-10). Batch: [1bk](batches.md).

### 1bm. Custom domains — every attached hostname is accepted, and a dashboard is framed same-site ✅

**What it tests:** an instance with a customer-owned domain attached answers on more than one hostname per role, and the pods behind the ingress have to agree. `lex/hosts.py` is the single place that knows which hostnames those are — read from `LEX_APP_HOSTS` / `LEX_STREAMLIT_HOSTS` / `LEX_REFLEX_HOSTS`, falling back to `DOMAIN_HOSTED` / `STREAMLIT_URL` / `REFLEX_URL` when nothing is configured. From there they reach Django's `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`, the Streamlit proxy's OIDC callback and token-renewal allow-list, and Reflex's websocket CORS. The second half is which hostname a dashboard is *framed* from: the one sharing a registrable domain with the page embedding it.

**Why a regression matters:** both halves fail silently and look like something else. A hostname missing from `ALLOWED_HOSTS` makes the customer's own domain answer "400 Bad Request" although DNS, Cloudflare and the ingress are all correct. A callback built from the canonical host while the user is on another one sets a host-only session cookie on a host the browser then leaves — an endless sign-in loop with every individual step succeeding. And a dashboard framed across registrable domains is a third-party iframe: it works in Chrome today and has never worked in Safari, which reads as "Streamlit is broken for this one customer".

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.632 | no custom domain, no change | each role reports its canonical host alone when no `LEX_*_HOSTS` is set |
| 1.633 | the list is parsed leniently | spacing, scheme, case and duplicates normalise away; the canonical host stays first |
| 1.634 | registrable domain | `customer.com`, a deep subdomain and `customer.co.uk` all reduce correctly |
| 1.635 | same-site dashboard | a viewer on `app.customer.com` gets `streamlit.`/`reflex.app.customer.com`; one on the platform host keeps the platform dashboard |
| 1.636 | fallback keeps scheme and port | an unmatched viewer gets the canonical URL; a local run keeps `http://localhost:8501/8502` |
| 1.637 | the middleware supplies the viewer | the request's host is the default, and does not outlive the request |
| 1.638 | the Streamlit report | iframe src is the same-site dashboard, still `?embed=true` |
| 1.639 | the Reflex report | iframe src is the same-site dashboard, still `?lex_embed=1` |
| 1.640 | Django accepts both hosts | both reach `ALLOWED_HOSTS`; both get an exact `https://` CSRF entry; the middleware is installed |
| 1.641 | nothing new is accepted | with no host list, `ALLOWED_HOSTS` is exactly what it has always been |
| 1.642 | the callback follows the user | `_external_base_url` / `_callback_url` name the hostname the request arrived on |
| 1.643 | a forged Host cannot steer it | an unrecognised `Host` falls back to the canonical URL |
| 1.644 | renewal from any attached host | every attached app and dashboard origin is trusted; `*` never is |
| 1.645 | Reflex websocket origins | every attached reflex host is an allowed origin, canonical first |
| 1.646 | a local Reflex run | no origins resolved, so Reflex keeps its own default |
| 1.647 | a hardened instance | `LEX_CORS_ALLOWED_ORIGINS` keeps the operator's list AND the instance's own hostnames |
| 1.648 | `lex_view()`'s frame | points at the app host on the dashboard's own domain; an explicit `REACT_APP_URL` still wins |
| 1.649 | the sign-in round trip | `/auth/login` through the whole app: the IdP redirect's `redirect_uri` is on the hostname the browser used |
| 1.650 | a forged `X-Forwarded-Host` | falls back to the canonical callback; the forged name appears nowhere in the IdP redirect |
| 1.651 | the renewal preflight | allowed and named from an attached app origin, with credentials; a foreign origin gets 403 |
| 1.652 | what Reflex resolves | `api_url` and the event URL stay on a host in Reflex's own `SAME_DOMAIN_HOSTNAMES`; CORS lists both hostnames |
| 1.653 | a malformed dashboard URL | an unparsable port degrades to the bare host instead of raising on every render |

**Scenario range:** 1.632 – 1.653. **Test file:** `lex/test_project/tests/init/test_1bm_custom_domain_hosts.py`. **Type:** U / I. **Status:** ✅ Complete (2026-11-10). Batch: [1bm](batches.md).

---

### 1bn. Scheduler bootstrap — the clock in the served backend, code-declared schedules, `run_scheduler` ✅

**What it tests:** Every instance gets a scheduler with no configuration and no extra pod: the clock starts only in the process serving the app, is on by default (off is a WARNING), survives failing passes; `@lex_job(schedule=...)` declarations become schedule rows kept in step with the code; `lex run_scheduler --once` does the same on demand; `ScheduledJob` is registered like any model and kept out of history.

**Why a regression matters:** Instances with no scheduler, clocks in the wrong processes, declared schedules drifting from the code, or a history table growing on every run.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.654 | only in the served backend | importing `lex_app.asgi` in a test run starts nothing; a served start starts one thread; a second start returns it; it stops |
| 1.655 | off is said out loud | `LEX_SCHEDULER_ENABLED=false` → no clock and a WARNING that no scheduled job will run |
| 1.656 | on by default | enabled, 30 s tick, one-hour grace without any `LEX_SCHEDULER_*` variable |
| 1.657 | survives failing passes | two raising ticks are logged and the clock keeps ticking |
| 1.658 | a declaration becomes a row | `managed_by_code`, function target, cron, zone, kwargs, enabled, scheduled, no run-as |
| 1.659 | code owns the schedule, the user the switch | a changed cron is applied; a user's `enabled=false` is kept |
| 1.660 | a removed declaration | switched off (not deleted) with a message; declared again, switched back on |
| 1.661 | a person's schedule is never taken over | same name created in the app: unchanged, conflict reported |
| 1.662 | one function per name | a second function is refused naming it; the same function again is fine; a never-firing schedule is refused |
| 1.663 | `run_scheduler --once` | syncs declarations, starts the due job, waits for it (SUCCESS), reports `fired=[...]` |
| 1.664 | registered, not history-tracked | in `processAdminSite.registered_models`; no `history` |

**Scenario range:** 1.654 – 1.664. **Test file:** `lex/test_project/tests/init/test_1bn_scheduler_bootstrap.py`. **Type:** U + E. **Status:** ✅ Complete (2026-11-10). Batch: [1bn](batches.md).

### 1bq. `lex init` writes migrations for the project only, never into site-packages ✅

**What it tests:** that `lex init` makes migrations for the project's own app, and that no installed app's models drift from the migrations it has, so nothing is written into site-packages and a new database can store the API keys the framework creates.

**Why a regression matters:** a migration written into an installed package's folder conflicts with that package's next migration under the same number, and `lex init` stops. Without the api-key widening, a new instance cannot create an API key.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.674 | no file in site-packages | with a project app installed, `lex init`'s migration step asks makemigrations about that app only; `project_app_label()` is the project folder's app when settings installed it |
| 1.675 | the command line still decides | an app named on `--makemigrations-args` is what makemigrations gets |
| 1.676 | a framework checkout | without a project app, makemigrations runs for every app, as before |
| 1.677 | no app drifts | `lex makemigrations --check --dry-run` for every installed app finds nothing to generate |
| 1.678 | wide enough for a real key | an API key created on the migrated test database is stored with its 145-character id and found again by its key |
| 1.679 | one history, not two | lex overrides none of the api-key fork's migrations (no `MIGRATION_MODULES` entry), and the fork's own `0002` widens `id` and `hashed_key` to 150 under the name `lex init` used to generate |
| 1.680 | the id its migrations made | oauth2_authcodeflow's app config (django-oauth2-codeflow 3.0's own) pins `default_auto_field` to `AutoField`, and `BlacklistedToken`'s id is one |

**Scenario range:** 1.674 – 1.680. **Test file:** `lex/test_project/tests/init/test_1bq_init_project_only_migrations.py`. **Type:** U / I. **Status:** ✅ Complete (2026-10-12). Batch: [1bq](batches.md).


---

### 1br. lex_view filters

| # | Scenario | What We Assert | Status |
|---|----------|----------------|--------|
| 1.681 | Filters reach the component | Not in the URL; normalised dict and matching token as arguments | ✅ |
| 1.682 | Filters select the component | No plain iframe when `filters` is given | ✅ |
| 1.683 | No filter_bar (spec Amendment 18) | Passing `filter_bar` is a TypeError, as for any unknown keyword; nothing renders | ✅ |
| 1.684 | on_filter | `emit_filter=true` | ✅ |
| 1.685 | Malformed arguments | TypeError at the call | ✅ |
| 1.686 | A filter change is not a new frame | Same URL, different token | ✅ |
| 1.687 | When the shim posts | Loaded, named and changed only; index.html uses the function | ✅ |
| 1.688 | A long filters token | Over 2,000 characters it stays out of the URL and is posted after load; at 2,000 it rides the URL | ✅ |
| 1.689 | Every load resets the frame | After a new load, host filters that differ from the URL's are posted again; equal ones are not | ✅ |

---

### 1bs. `LEX_EMBED_ALLOWED_ORIGINS` — named sites only may embed lex-app and use its filter bridge ✅

**What it tests:** that embedding lex-app in a frame/iframe, and reading its filter bridge events, can be restricted to an operator-named list of sites. Amendment 14 of the multi-value-filters design adds `LEX_EMBED_ALLOWED_ORIGINS`, a comma-separated list of origins that becomes a validated Django setting (`parse_embed_allowed_origins` in `lex/runtime_config.py`), a `Content-Security-Policy: frame-ancestors` directive, and a `window.REACT_APP_EMBED_ALLOWED_ORIGINS` value the frontend reads from `config.js`. The directive is applied in two places: `EmbedXFrameOptionsMiddleware` (for a deployment that registers it) and, since `serve_react` is `@xframe_options_exempt` and therefore never covered by Django's own `XFrameOptionsMiddleware` at all, `serve_react` itself — on its SPA-fallback and other real `.html` document responses, which is what actually restricts who may frame lex-app as this repo ships today.

**Why a regression matters:** the branch this lands on adds a `filter` bridge event that reports a row count with no user action. `serve_react`'s `@xframe_options_exempt` means any site can frame the SPA document and pick up that event unless the CSP directive lands there specifically — a passive data leak, not just clickjacking, and one a middleware-only fix would miss entirely while registered nowhere. Getting the CSP merge wrong is just as bad in the other direction: clobbering an existing `Content-Security-Policy` header would be a worse regression than the one being fixed. A security review of the first cut found two further ways the fix itself could fail open rather than closed: `urlsplit` alone does not make a host safe to put in a header (a crafted bracketed host can inject an extra CSP source token; a non-ASCII host breaks the header or silently drops the directive), and `LEX_EMBED_ALLOWED_ORIGINS` set to only invalid entries parsed to `[]` — indistinguishable from unset, so a typo'd wildcard silently reopened unrestricted framing.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.690 | CSP added on every exempt path (middleware) | An `embed=true`, an OIDC-path and a cookie-marked response each carry `frame-ancestors 'self' <origins>`; a non-exempt response gets no CSP; an existing CSP header keeps its other directives, and a stale `frame-ancestors` directive is replaced rather than duplicated; configured but nothing valid still gets exactly `frame-ancestors 'self'` (fail closed, not wide open) |
| 1.691 | Unset/empty is a no-op (middleware) | With `LEX_EMBED_ALLOWED_ORIGINS == []` and `LEX_EMBED_ORIGINS_CONFIGURED == False`, no CSP is ever added, and the pre-existing behaviour holds: `X-Frame-Options` is stripped and the session/CSRF cookies are still patched to `SameSite=None; Secure` |
| 1.692 | `config.js` exposes the list | `window.REACT_APP_EMBED_ALLOWED_ORIGINS` is the comma-joined, `json.dumps`-escaped list, or `""` when empty; a build whose `config.js` predates the placeholder is served unchanged |
| 1.693 | Validation, normalisation, the real setting, and the fail-closed boundary | A path, a wildcard, a non-http scheme, credentials, a query string, a fragment and garbage are all dropped with one WARNING naming them; so are a bracketed/IPv6-shaped host, the `[v1.x https:]` CSP-injection shape, and hosts carrying `;`, a space, a quote, a backslash or `%`; an internationalised domain is accepted as IDNA punycode; `:443`/`:80` normalise away and a lone trailing `/` is accepted; valid origins are case-normalised and de-duplicated (including duplicates port-normalisation reveals); a stray/trailing comma is skipped quietly; a wildcard-only value fails closed with its own WARNING; `lex.lex_app.settings.LEX_EMBED_ALLOWED_ORIGINS`/`LEX_EMBED_ORIGINS_CONFIGURED` are exactly what `parse_embed_allowed_origins`/`embed_origins_configured` compute, verified through a real settings-module reload |
| 1.694 | The SPA document itself carries `frame-ancestors` | `serve_react`'s SPA fallback (`index.html`) and a literal non-fallback `.html`/`.htm` file (`embed.html`, case-insensitively) both carry `frame-ancestors 'self' <origins>`; merging keeps an existing CSP header's other directives; a hashed asset and `config.js` get none; unset leaves the SPA fallback unchanged; configured but nothing valid still gets exactly `frame-ancestors 'self'` |

**Scenario range:** 1.690 – 1.694. **Test file:** `lex/test_project/tests/init/test_1bs_embed_allowed_origins.py`. **Type:** U. **Status:** ✅ Complete (2026-10-17). Batch: [1bs](batches.md).

---

### 1bt. RFDS in the Reflex dashboards — configuration, Keycloak permissions, chrome, host bridge ✅

**What it tests:** that a project's Reflex dashboards get RFDS with nothing configured by hand: RFDS's plugins in the order `rfds.install()` demands with lex-app's brand and locale, RFDS installed on lex-app's runtime (Keycloak as the only identity, Keycloak's grants as RFDS's permissions, headers that let only lex-app frame a dashboard), `@lex_page` pages in lex-app's chrome, and a browser bridge that follows lex-app's colour mode and reports the frame's sign-in state.

**Why a regression matters:** a wrong plugin order or a missing plugin stops every dashboard from compiling; RFDS's default `X-Frame-Options: DENY` blanks every dashboard inside lex-app's Analytics tab while a missing `frame-ancestors` lets any site frame it; a resolver that answers without fresh grants shows controls a user has no grant for; a bridge that obeys any origin lets a stranger restyle a dashboard.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.695 | `lex_config` lists RFDS after Radix, with the LEX brand | plugins are AuthPlugin, RadixThemesPlugin, RFDSPlugin in that order; brand is the LEX teal; badge and telemetry off; `rfds.bootstrap.validate_config` finds nothing |
| 1.696 | Locale, currency and time zone come from lex settings | defaults en-US / en / EUR / Django's time-zone default; each `LEX_*` variable overrides its field; a keyword overrides the environment |
| 1.697 | Conformance warns locally, fails in CI | warn by default; error under `CI`; `LEX_RFDS_CONFORMANCE` wins when valid; a typo falls back to the default |
| 1.698 | Only lex-app may frame a dashboard | app origins from `LEX_APP_HOSTS` as https, localhost wildcards locally; a response has no X-Frame-Options, an enforcing `frame-ancestors 'self' <origins>`, RFDS's report-only CSP without it, and nosniff |
| 1.699 | Grants become permission strings, model-wide only | `<app_label>.<Model>:<scope>` per model-wide scope; record-scoped and malformed grants ignored; `permission()` spells the same string and refuses a scope with a colon |
| 1.700 | The resolver answers from fresh grants and fails closed | remembered identity gets its strings; another subject with the same e-mail, an anonymous one, and the same identity after the TTL get nothing |
| 1.701 | `LexAccessState.load` loads grants, then RFDS's `AccessState` | signed-in user's grants remembered and the handler returns `AccessState.load`; nothing remembered for an anonymous visitor |
| 1.702 | `@lex_page` registers a signed-in page that loads grants first | `rx.page` gets the route, title and loads `[LexAccessState.load, own, ui_open]` (the lex.ui opener, carrying the route, ends every lex page's loads); the nav entry carries heading, icon and permission; the function is returned unchanged; a route without `/` is refused |
| 1.703 | Navigation lists the overview, then each heading | overview first, headings in registration order, a re-registered page listed once in its old place, no navigation without pages |
| 1.704 | The chrome hides inside lex-app and follows its theme | the shell, `LexThemeFollower`, the `restored` notice, the embedded class, the title, the logout condition; the CSS hides header/sidebar under the class and sets the navy chrome |
| 1.705 | The browser bridge obeys only lex-app and reports sign-in state | URL mode first, then only the parent's v1 messages at an allowed origin with a known mode; `restored` only after `required`, once, to the parent's exact origin, lex-auth v2 shape |
| 1.706 | The compiled app is RFDS on lex-app's runtime | `rfds.install` ran; identity resolver is `rxe_identity`, permission resolver lex-app's, nav checker set; head carries lex-app's styles; transformers: RfdsApi first, headers with no frame options, the framing policy; the Keycloak provider has RFDS's mixin |

**Scenario range:** 1.695 – 1.706. **Test file:** `lex/test_project/tests/init/test_1bt_reflex_design_system.py`. **Type:** U. **Status:** ✅ Complete (2026-11-17). Batch: [1bt](batches.md).

---

### 1bu. Model data in the Reflex dashboards — through lex-app's own API, as the signed-in user ✅

**What it tests:** that a dashboard's model data comes through lex-app's own REST API as the signed-in user: the requests lex-app's frontend would make, errors that never look like empty data, RFDS's table filters, sort, paging and search translated to lex-app's list parameters, a grid within RFDS's state budget, and a record state that only hands out records the API would show.

**Why a regression matters:** a dashboard reading the database around lex-app's API would show records and fields the grid hides; a write around it would skip validation, hooks, the audit log and calculations; a mistranslated filter or ordering silently shows the wrong rows; an error mistaken for an empty page tells a user there is nothing when there is.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.707 | Calls lex-app's own endpoints with the user's token | Bearer token on every call; list/read/create/update(PATCH)/delete on the model-entry routes, which resolve to lex-app's views; page/perPage/ordering and repeated filters in order; operation ids name model and action; both list shapes become `{count, results}` |
| 1.708 | Refusals and outages are errors, never empty data | 403/404/500/unreachable raise `LexApiError` with the status (0 unreachable); 401/403/404 are `denied`; no token, no API |
| 1.709 | `lex_api` uses the session's token and the configured base | the session's access token; base `LEX_API_URL`, else `https://DOMAIN_HOSTED`, else `http://localhost:8000` |
| 1.710 | Values travel as RFDS wire values | Decimals as exact strings, dates ISO, UUIDs strings, related instances their key, NaN `None`, nested values converted; mapping rows keep chosen fields |
| 1.711 | `lex_rows` reads a queryset with `values()` | real rows of chosen fields in queryset order; instances read field by field |
| 1.712 | Columns follow each field's type and skip credentials | id/boolean/instant/text kinds, verbose-name headers, `password` left out, per-field overrides, an unknown field refused; grid columns likewise |
| 1.713 | Table filters become lex list filters | each RFDS operator mapped to lex-app's lookups (`!`, repeated fields, `__gte`/`__lte`, `__icontains`, `__blank`); malformed names dropped; fixed filters skip empties and repeat lists |
| 1.714 | `lex_table` pages, sorts, filters and searches through the API | one state class per distinct table; mount passes the fixed filters as the state var; page 3 of 25, `-name,id`, fixed + table filters + `name__icontains`; wire rows and the total |
| 1.715 | `lex_grid` loads rows once, says when cut, hides on refusal | first page of `GRID_ROW_LIMIT` with fixed filters; wire rows, `truncated`, dataset version bumped; a 403 leaves no rows and `denied` |
| 1.716 | A record dashboard gets only records the API would show | API shows: instance, title, data, `ok`; 403: `None`, `denied`; 404 or no pk: `None`, `missing`; the instance is read only after the API showed the record |

**Scenario range:** 1.707 – 1.716. **Test file:** `lex/test_project/tests/init/test_1bu_reflex_model_data.py`. **Type:** U (1.711: I). **Status:** ✅ Complete (2026-11-17). Batch: [1bu](batches.md).

---

### 1bv. lex-app's pages and controls inside Reflex dashboards — one embed contract for both frameworks ✅

**What it tests:** that a Reflex dashboard frames lex-app's pages and controls exactly as a Streamlit one does -- the same URL for the same arguments, the same events, the same manifest -- from one framework-free contract, with the Reflex additions a compiled page needs: records and filters as state vars, events to handlers, and the frame opening lex-app where the user reached it.

**Why a regression matters:** a second copy of the contract drifts, and lex-app's React app would see two dialects; a frame that believes any origin hands a stranger the dashboard's event handlers; a record frozen at compile time opens the wrong record; and moving Streamlit's code could silently break every Streamlit dashboard that imports it.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.717 | Streamlit and Reflex open the same URL | both render `build_lex_view_url`'s URL (Reflex adding the filters token Streamlit's shim adds in the browser); old Streamlit imports are the same objects; discovery never imports `lex_app.embed` |
| 1.718 | Handlers ask for their events and receive them | an `on_create` handler sets only `emit_create` and is wired; `on_event` alone sets every flag; none sets nothing; only lex-app's origin is believed |
| 1.719 | A record named by a state var is joined in the browser | a Var path and an f-string embedding a var become a Var URL with the base, the path and the embed query; filters stay the state var, not frozen into the URL |
| 1.720 | lex-app is framed from the app address beside the dashboards | `REACT_APP_URL`; else the app host on the dashboards' registrable domain; else `http://localhost:8000` |
| 1.721 | Widgets post one validated manifest with runtime records | one `/embed.html?embed=true` frame, version-1 manifest, a Var pk, ids unique per widget, `on_status` wired, the default log dialog unless the page handles logs; empty, duplicate-id and unknown-option specs refused at build |
| 1.722 | A calculation's log opens over the page | `open_log` builds a one-widget log manifest for the run and opens the dialog; an incomplete request changes nothing |
| 1.723 | The frame speaks lex-app's contract and trusts only lex-app | JS filters token equals Python's; the page opens on the framing lex-app origin, never a stranger's; each load posts theme then the missing filters; duplicates, foreign origins, other windows and newer versions ignored; widget host gets manifest and theme on ready; status reaches `on_status` |

**Scenario range:** 1.717 – 1.723. **Test file:** `lex/test_project/tests/init/test_1bv_reflex_lex_view_and_widgets.py`. **Type:** U. **Status:** ✅ Complete (2026-11-17). Batch: [1bv](batches.md).

---

### 1bw. A consultant's tooling for Reflex dashboards — lex reflex add, lex reflex check, the reference example ✅

**What it tests:** that a consultant gets a working page for a model with one command, checks dashboards the way CI does with another, and copies a reference structure module that uses every feature and compiles.

**Why a regression matters:** a template that imports a name lex-app no longer exports breaks the first compile a consultant runs; a page that is not registered silently never appears; a check that differs from CI passes locally and fails in the pipeline; an example nobody compiles teaches an API that is gone.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.724 | `add` writes a page and registers it once | `_dashboards/` package and page; `_reflex_structure.py` created with `main()` and the import once; refused without `--force`; `--no-register` and `object_page` leave the structure alone; bad model, block or route exit non-zero |
| 1.725 | Every template is valid and uses only lex-app's surface | each block parses and imports only names `lex.lex_app.reflex` exports; list and overview are `@lex_page` routes gated on read; object page is a `ui.State` dashboard for `reflex_main`, whose suggested import names the project's package; the overview's database read is behind its `@ui.load`'s `requires=` |
| 1.726 | `check` lints the dashboards and runs the doctor | `lint --strict` over the structure module and the package, then `doctor --app-root`; non-zero when either fails; only the doctor when there is nothing to lint |
| 1.727 | The reference example uses every feature and compiles | imports every feature lex-app gives a dashboard (pages, chrome permissions, tables, grid, lex_view with flows, widgets, the ORM bridge) and writes its handlers with lex.ui (loads, actions, the API as the user, refusals, status); its pages are in the compiled app under one navigation heading; the compile ran conformance in strict CI mode |

**Scenario range:** 1.724 – 1.727. **Test file:** `lex/test_project/tests/init/test_1bw_reflex_developer_tooling.py`. **Type:** U. **Status:** ✅ Complete (2026-11-17). Batch: [1bw](batches.md).

---

### 1bx. Reflex dashboards sign in through lex-app's hand-off - no Reflex Enterprise, no Reflex account ✅

**What it tests:** that a Reflex dashboard signs in through lex-app's own sign-in, without Reflex Enterprise: the hand-off round trip and its cookies, the event-socket guard, the session middleware's outcomes (signed in, anonymous, ended, unreadable, blocked), RFDS's identity and lex_event's checks, the access token from Django's sign-in, the hand-off's error pages, sign-out, and export tickets bound to their owner.

**Why a regression matters:** without it a dashboard either cannot sign in without a Reflex account, or leaks its sign-in cookie into page-readable state, outlives a sign-out, runs a guarded handler for anyone, or hands one user's export to another.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.728 | A dashboard signs in through lex-app's hand-off | /auth/start: nonce cookie, 303 to <app>/oidc/handoff?aud=reflex with return=<backend><next>?lex_hs=1; lex-app's code; /auth/handoff: reflex binding, lex_rdash HttpOnly SameSite=Lax 30 days, nonce cleared, 303 to the frontend port (single port: the backend); https: __Host-, Secure, SameSite=None, Partitioned |
| 1.729 | The event socket carries the digest, never a cookie | /_event (WebSocket and HTTP): no Cookie header, X-Lex-Binding = sha256(handle), a browser's own X-Lex-Binding dropped; other paths keep cookies; POST to a sign-in route passes through |
| 1.730 | Anonymous sessions go through the hand-off, signed-in ones pass | signed in: passes, identity sub/e-mail/name/issuer, cached a minute; anonymous: page load of /auth/start?next=<page>, Reflex's own events pass; ended sign-in found at the next check, binding revoked; failed read = anonymous; lex_hs=2 -> /auth/blocked; marker cleanup keeps the page's own query |
| 1.731 | RFDS sees the user and lex_event checks run first | rfds current_identity = the binding's user; guarded handler denied without the grant, allowed with it; untagged allowed for signed-in users; anonymous -> sign_in; lex_event without auth = plain rx.event |
| 1.732 | The token comes from the sign-in and follows it | current_access_token = the sign-in's token, cached while valid; Keycloak unreachable -> '' and still signed in; ended -> '' and anonymous; no session, no token |
| 1.733 | Without a sign-in lex-app is told and nothing loops | login_required: 401 page posting lex-auth v2 required/surface reflex to lex-app's origins and marking the tab; a code without our nonce never redeemed; a replayed code refused; unlisted host 400; outage 503 retry; /auth/blocked offers its own tab |
| 1.734 | Signing out revokes the binding, then signs out of lex-app | LexUser.sign_out loads /auth/logout; binding revoked (logout), forgotten, cookie deleted, 303 to <app>/oidc/total_logout?next=<dashboard> |
| 1.735 | An export download answers only its owner | the state's principal is the binding's subject; only the owner's request names it; another user's names theirs; no cookie names nobody |

**Scenario range:** 1.728 – 1.735. **Test file:** `lex/test_project/tests/init/test_1bx_reflex_sign_in_handoff.py`. **Type:** I (transactional; 1.731 and 1.735 partly U). **Status:** ✅ Complete (2026-11-19). Batch: [1bx](batches.md).

---

### 1by. Reflex dashboards without Reflex Enterprise - nothing imports it, and lex-app's own one-port proxy ✅

**What it tests:** that nothing lex-app ships imports or requires Reflex Enterprise, and that lex-app's own one-port proxy passes pages, the hot-reload WebSocket, and their bodies and subprotocols through to the frontend server -- only in a one-port development run.

**Why a regression matters:** a regression brings back reflex login (or a paid tier) for every developer and deployment, or leaves a pod whose pages all 404 because nothing passes them on.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.736 | Nothing imports Reflex Enterprise or requires it | child interpreter refusing reflex_enterprise and rfds.enterprise: config, every lex.lex_app.reflex module and lex.ui import, the config is Reflex's own, no Enterprise module loaded; requirements pin reflex and rfds==1.0.0, no reflex-enterprise |
| 1.737 | The proxy runs only for a one-port development run | REFLEX_USE_SINGLE_PORT set, development, not backend-only -> on; unset, production or backend-only -> off; install registers the lifespan task only when on |
| 1.738 | Pages pass through to the frontend server | method, path, query, body on; Host the upstream's; hop-by-hop dropped; status, headers, body back; gzip decoded without Content-Encoding; a starting frontend retried with the body every time; never answering -> 502 |
| 1.739 | The hot-reload socket passes through with its subprotocol | accepted with vite-hmr; text and bytes both ways unchanged; no frontend -> the socket is refused |

**Scenario range:** 1.736 – 1.739. **Test file:** `lex/test_project/tests/init/test_1by_reflex_without_enterprise.py`. **Type:** U. **Status:** ✅ Complete (2026-11-19). Batch: [1by](batches.md).

---

### 1bz. The LEX look for Reflex dashboards ✅

**What it tests:** that a Reflex dashboard looks like lex-app: every RFDS colour, type, radius and chrome value comes from lex-app's design tokens in light and dark, wins over RFDS's own stylesheets wherever RFDS sets it, the accent is the LEX teal itself, the header, navigation, cards and buttons are lex-app's, and pages open in light mode as lex-app does.

**Why a regression matters:** a dashboard framed inside lex-app that reads as another product (RFDS's slate canvas, cyan-indigo accent, square bordered cards, another font) -- which is what the first cut shipped, because RFDS's brand sheet outranked lex-app's overrides.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.740 | Every colour, type and radius is a lex token | per mode: canvas, surfaces, text, link, lines, teal accent and focus, tag statuses, navy chrome, table header, Inter, radii = the tokens; no hex literal in the module's code; a changed token changes the stylesheet |
| 1.741 | lex values outrank RFDS and reach every Radix element | both mode blocks start at html:root:root (above the brand sheet's :root:root) and cover forced-mode regions, dark last; every re-declared variable the theme sets is forwarded from a per-mode copy; every other one RFDS re-declares reads an accent step the theme sets |
| 1.742 | The accent scale is the LEX teal, not RFDS's adjusted brand | indigo-9 = TEAL 500 both modes; hover, accent text, selection washes, on-solid text and page/panel backgrounds from the tokens; the brand passed to RFDS is the same teal |
| 1.743 | Header, navigation, cards and buttons are lex-app's | navy gradient header with teal glow, no stripe; navy side nav, teal wash + 3 px bar on the current page; 16 px cards with soft elevation; buttons 8 px / 600 / no uppercase / hover lift, none with reduced motion; primary navy gradient + white (light), teal gradient + dark text (dark); soft focus ring, no dashed title outline |
| 1.744 | Pages load Inter and the theme and open in light mode | lex_config default_color_mode light; head links Inter and inlines the theme then the embedded layout; the embedded layout file carries no colours |

**Scenario range:** 1.740 – 1.744. **Test file:** `lex/test_project/tests/init/test_1bz_reflex_lex_look.py`. **Type:** U. **Status:** ✅ Complete (2026-11-19). Batch: [1bz](batches.md).

---

### 1ca. A local run lets the dashboards' sign-in and sign-out send the browser back to them ✅

**What it tests:** that in a local run the dashboards' dev servers (Streamlit 8501, Reflex 8502 and 8503, or a moved Reflex port) are valid `next=` targets for lex-app's sign-in and sign-out, and that nothing else new is.

**Why a regression matters:** a developer cannot sign out of (or in to) a local dashboard -- the browser ends on "Redirect target not allowed." -- or, the other way, a local run or a deployed instance trusts origins it should not: an open redirect.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.745 | A local run trusts the dashboards' dev servers and no more | local: 8501, 8502, 8503 and a moved Reflex port trusted on localhost and 127.0.0.1, total_logout and authenticate redirect back to the dashboard; another loopback port and a foreign site still 400 REDIRECT_NOT_ALLOWED; deployed: no localhost; this local run's real settings carry the dashboards' origins |

**Scenario range:** 1.745 – 1.745. **Test file:** `lex/test_project/tests/init/test_1ca_local_dashboard_redirects.py`. **Type:** I. **Status:** ✅ Complete (2026-11-20). Batch: [1ca](batches.md).

---

### 1cb. lex-app's grids and dashboard pages take the page's width ✅

**What it tests:** that a grid built with `lex_grid`, and every dashboard page lex-app draws (`/` and the Analytics tab), fill the page's width instead of shrinking to their content.

**Why a regression matters:** a grid that shows one column and no visible rows, or a dashboard squeezed into a narrow strip -- what a start-aligned `rx.vstack` does to RFDS's grid and to a project's page.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.746 | Grids and dashboards fill the page width | lex_grid's stack stretches its children and RFDS's grid frame stays 100% wide; the stack directly inside the shell's main region stretches, so a project's page, tables and cards take the frame's width |

**Scenario range:** 1.746 – 1.746. **Test file:** `lex/test_project/tests/init/test_1cb_reflex_full_width.py`. **Type:** U. **Status:** ✅ Complete (2026-11-20). Batch: [1cb](batches.md).

---

### 1cc. lex.ui results and thread pools ✅

**What it tests:** the four values a handler may return or yield and how each becomes a browser event (an in-app path is a redirect, another site a whole-page navigation, a toast RFDS's toast, a download Reflex's download), and the two thread pools handler bodies run on, sized by `LEX_UI_ACTION_THREADS` (16) and `LEX_UI_JOB_THREADS` (8).

**Why a regression matters:** a handler whose result is silently dropped, a wrong value that is accepted instead of refused with the handler's name, or long jobs and page loads sharing one pool so that an export starves every other click.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.747 | A handler returns plain values and nothing else | goto, toast and download are results; progress is the progress report, clamped to 0..1; None is nothing; a wrong tone, an empty path, a download of nothing and any other object (a raw Reflex event) are refused with the handler's name |
| 1.748 | Values become browser events and are recorded for tests | an in-app path is Reflex's redirect, another site (a full URL, or //host) a whole-page navigation, the toast RFDS's toast of that tone, the download Reflex's download; with the test recorder on, the values themselves are recorded in order |
| 1.749 | Bodies run on sized pools with the caller's context | functions run off the calling thread on a thread named for their pool, and see the caller's context variables; the sizes come from LEX_UI_ACTION_THREADS and LEX_UI_JOB_THREADS (16 and 8 by default, at least 1); a full pool queues: on a one-thread pool a second call waits its turn and does not fail |

**Scenario range:** 1.747 – 1.749. **Test file:** `lex/test_project/tests/init/test_1cc_ui_results_and_pools.py`. **Type:** U. **Status:** ✅ Complete (2026-11-23). Batch: [1cc](batches.md).

---

### 1cd. lex.ui guard: requires values, the query block, the acting user ✅

**What it tests:** what `requires=` accepts (nothing, one value or a list, `ui.read(Model)`, `ui.signed_in`, a named resource) and how the user's model-wide Keycloak grants are checked against it; the block that refuses ORM queries in a handler that declared nothing; and the operation context that makes ORM writes name the signed-in user.

**Why a regression matters:** a dashboard showing rows the grid would hide (the ORM applies no hidden fields or row rules), a record-scoped edit grant treated as access to the whole model, an empty `requires=` that guards nothing, or created_by / edited_by naming nobody.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.750 | requires= values and the grant check | nothing declared is None; one value or a list is a tuple; ui.read(Group) holds; a record-scoped edit does not open the model; a list needs all; ui.signed_in always holds; a named resource works like a model; an empty list is refused |
| 1.751 | Queries are refused inside the block and work after it | inside block_queries a query raises UnguardedQuery naming the handler and the two ways out (self.api, requires=); after the block queries work again |
| 1.752 | The acting user is set for audit fields | inside acting_user lex-app's operation context carries a request whose user is authenticated and reads as the username (the e-mail when there is none, the user's id when there is neither); it is restored afterwards |

**Scenario range:** 1.750 – 1.752. **Test file:** `lex/test_project/tests/init/test_1cd_ui_guard.py`. **Type:** I. **Status:** ✅ Complete (2026-11-23). Batch: [1cd](batches.md).

---

### 1ce. lex.ui working copy: snapshot, restore, draft, merge ✅

**What it tests:** the snapshot of a state's own fields and its restore and reset, the draft a job body sees as `self` (fields, computed values, helpers, and the misuse it refuses), and the merge that writes back only what the draft changed.

**Why a regression matters:** a job overwriting the user's input with stale values, half-finished changes staying on screen after an error, a field the state cannot copy failing somewhere unrelated instead of by name, or a NaN or array value read as "changed".

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.753 | A snapshot holds the state's own fields and restores them | the snapshot holds deep copies of the class's own fields only; restore puts every changed field back; reset sets fields to their class defaults except the kept one; a field holding an uncopyable object makes snapshot raise a TypeError naming it |
| 1.754 | A draft reads and writes fields and reaches helpers | fields behave as on the state; a computed value and an underscore helper work on the draft's values; assigning an undeclared field and calling another event handler are refused with a message that says what to do; so is reading an inherited field |
| 1.755 | Merge writes only what the draft changed | the first merge writes progress and rows and leaves the user's note; the draft then sees the user's note; when both changed the same field the job's value wins; a NaN or a value whose != is not a bool is compared safely, not read as changed |

**Scenario range:** 1.753 – 1.755. **Test file:** `lex/test_project/tests/init/test_1ce_ui_working_copy.py`. **Type:** U. **Status:** ✅ Complete (2026-11-23). Batch: [1ce](batches.md).

---

### 1cf. lex.ui context: user, params, grants, the API as the user ✅

**What it tests:** the invocation a handler body reads its user, parameters and grants from, the bridge that waits on the event loop, and `self.api` (list with filters, search and ordering, get, create, update, delete) called as the user with a fresh token each time.

**Why a regression matters:** a handler acting as nobody or with a token that expired mid-job, a missing parameter that fails with an unhelpful error, a timed-out call that still completes later and duplicates a write, or a 403 that is not reported as a refusal.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.756 | User, params and grants are reachable from the body | the user's four names are there; a parameter reads as an attribute or with get(); a missing one is an AttributeError that says so; can() answers from the grants; outside a handler current() says it only works inside one; on_loop refuses the event loop's own thread, and on a timeout it cancels the coroutine so it never completes |
| 1.757 | The API is called as the user, with a fresh token each time | each call carries the token current at that moment as a bearer token; list sends the filters (a list as repeated values), the search on the model's text field and the ordering, and returns plain rows with the total count, trimmed to the fields asked for; get, create, update and delete hit lex-app's routes and return the row |
| 1.758 | A refusal is an API error and a stand-in replaces the API | 403 raises LexApiError with denied true; no token raises 401; with a stand-in, self.api is the stand-in itself |

**Scenario range:** 1.756 – 1.758. **Test file:** `lex/test_project/tests/init/test_1cf_ui_context.py`. **Type:** U. **Status:** ✅ Complete (2026-11-23). Batch: [1cf](batches.md).

---

### 1cg. ui.State and handler status ✅

**What it tests:** what `ui.State` adds to a Reflex state, how a run's life is recorded (started, progress, finished or failed, overlapping runs for different rows, the registry that lets one run per key and argument in), and the view helpers `running`, `failed` and `progress_of`.

**Why a regression matters:** a spinner that never stops, a button that stays disabled after a failure, a second row's run clearing the first's mark, or a project writing its own busy flags again.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.759 | ui.State adds fields and helpers but no event handlers of its own | ui.State is a real Reflex state with the status fields and the visit counter; user, api, params, can, state and tab_id are properties, not event handlers; the project's state inherits the status fields and keeps only its own as its own; those six names are reserved -- a project state declaring a field (with or without a default), a computed var or a method of one of them is refused when the class is defined, with a message naming the state and the name and saying to rename it |
| 1.760 | Status marks follow a run's life | running lists the rows in flight; progress holds the fraction and the message; finishing removes the row and the progress, records the failure message, and a new start clears the previous failure; the registry lets one run per key and argument in, and a cancel request reaches every run of that handler |
| 1.761 | Views read status with running, failed and progress_of | each is a Reflex expression over ui.State's status fields under the handler's key, with a default when nothing was recorded; the per-row form compares the row as text |

**Scenario range:** 1.759 – 1.761. **Test file:** `lex/test_project/tests/init/test_1cg_ui_state_and_status.py`. **Type:** U. **Status:** ✅ Complete (2026-11-23). Batch: [1cg](batches.md).

---

### 1ch. @ui.action: plain synchronous handlers and their failures ✅

**What it tests:** `@ui.action` end to end through `ui.testing`: the happy path, what the browser sees in order, a failure's discard and what the log and the user get, refusals and API answers shown in their own words, the ORM rule with and without `requires=`, and the event loop staying free while a body sleeps or is cancelled.

**Why a regression matters:** a slow click stalling every user, half-applied values after an error, an exception's text or a traceback reaching the browser, a state field that cannot be copied or a session that cannot be resolved leaving the handler marked running forever, or a database query running without a declared requirement.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.762 | A plain function runs off the loop on the live state | the body ran on an interactive pool thread and saw the user and the parameter; the fields changed and reached the browser; the toast was shown; nothing is running afterwards and no failure is recorded; an async def under @ui.action is refused |
| 1.763 | Running is shown first and each yield flushes | the browser first learns the handler is running, then sees steps=1 before the body has finished, then steps=2; running is cleared at the end; the goto is sent |
| 1.764 | A failure discards what was not shown and hides the detail | the fields are back at what the yield showed; the user gets an error toast with a reference and without the exception's text; the failure message is recorded for the view; the log holds the traceback by default and only the type with LEX_UI_LOG_ERROR_TEXT=false; an uncopyable field, an unresolvable session and a wrong yielded value each end as an unexpected error with nothing left running; a finally in the body runs before the restore. A body that calls another handler of its state (self.reload()) fails the action instead of silently doing nothing: its change is restored, the sibling never ran, and the log names both handlers and says to use an underscore method |
| 1.765 | Refusals and API answers are shown in their own words | a ui.Refuse message is shown as written, as a warning, and its changes are discarded; a 403 is the standard "not permitted" message; a validation error is shown with the API's detail -- lex-app's own refusal body by its detail alone, and a body without one as its fields' name: text pairs, never its code, error or traceback; none is reported as an unexpected error |
| 1.766 | The database is reachable only with requires | without requires= the query is refused and reported as an unexpected error whose log names the handler and the way out; with the grant the count is read; without the grant the body never runs, the user is told they are not permitted, that message is recorded as the failure and nothing is left running |
| 1.767 | The loop stays free and a slow action is called out | the event loop keeps ticking while a body sleeps; a 1.1 s run in development logs a warning that names the handler and says to make it a job; a cancelled body's thread finishes, nothing is left marked running, and a following action on the same tab still runs; a stopped body whose cleanup raises is logged as a warning, not swallowed |

**Scenario range:** 1.762 – 1.767. **Test file:** `lex/test_project/tests/init/test_1ch_ui_action.py`. **Type:** I. **Status:** ✅ Complete (2026-11-23). Batch: [1ch](batches.md).

---

### 1ci. @ui.job: long work on a working copy ✅

**What it tests:** `@ui.job` end to end: the user typing during a job, the job winning a same-field conflict, repeats ignored per tab and set of arguments, a full job pool queueing, cancel and stop-on-leave ending a job at its next yield with its cleanup, a cancellation during the wind-up, a failing job keeping what it had merged, and a job whose `requires=` is not met.

**Why a regression matters:** a frozen screen during an export, a job overwriting what the user typed, the same export running twice from repeated clicks, a Cancel that never takes effect or skips the job's cleanup, or a failed job that loses what it had already shown.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.768 | The user keeps working and their changes survive | the user's event returns at once; the job saw the old note until its next yield and the new one after it; at the end the job's fields and the user's note both stand; another state the job changed through self.state() is merged too; the toast is shown; the browser got progress at each yield |
| 1.769 | The job wins when both change the same field | a job that sets status and a user who sets it meanwhile: the job's value stands |
| 1.770 | One run at a time per tab and set of arguments | for "a" sent three times rapidly the job ran once and the repeats were ignored; "b" ran beside it; a later "a" after it finished ran again. A call with a different second argument runs beside the first (only the exact same arguments are a repeat) and the view still sees each run under its first argument; on a full one-thread job pool a second job waits its turn instead of failing |
| 1.771 | Cancel takes effect at the next yield | the job stops within a few steps, its finally block runs and it is no longer running; what the stopped body changed in its cleanup is never merged; ui.cancel(handler) is the event for a Cancel button. A job whose task is cancelled while its wind-up waits for the user's lock is still wound up: not left running, its failure recorded, its claim released |
| 1.772 | Stop on leave ends the job when the page changes | a job with stop_on_leave=True stops at its next yield when the user opens another page, and its cleanup runs |
| 1.773 | A failing job keeps what was merged and reports | what was merged at the yield stays, the later change is discarded, an error toast is shown, the failure message is readable with ui.failed, and it is no longer running. A job whose requires= is not met (under a store like Redis) never runs: the user is told they are not permitted, the message is recorded, the warning names the handler and the user's id, nothing is left running |

**Scenario range:** 1.768 – 1.773. **Test file:** `lex/test_project/tests/init/test_1ci_ui_job.py`. **Type:** I. **Status:** ✅ Complete (2026-11-23). Batch: [1ci](batches.md).

---

### 1cj. @ui.load: page loads, the opener, the error page ✅

**What it tests:** `@ui.load` for both kinds: the reset-then-fill order, the opener's order and permission check from the server's page registry, results that arrive after the user left, failures of required and optional loads, loads started on mount by a dashboard, and the wiring (`lex_page`, the error page, `create_app`).

**Why a regression matters:** a page flashing another record's data, a load starting before sign-in or under a permission the browser chose, a stale result overwriting a newer one, one broken region taking the whole page to the error page, or a dashboard whose data never lands because its mount event beat the opener.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.774 | A load resets the state, then fills it -- once per visit | the rows were emptied before the body ran, then filled from this visit's parameter; the kept field was not reset; the browser saw the empty rows first; within one visit the optional load does not reset what the required one filled, and the next visit's first load clears it. A dashboard's load started on mount lands after the opener (and after a navigation from another page), resets the state at every start, and leaves nothing running |
| 1.775 | The opener starts required loads, then optional ones | the on_load list is split, keeping handlers and leaving a plain Reflex handler in place; the opener takes only the route, checks the permission the page was registered with, starts a new visit, then the required load, then the optional one; a user lacking the permission or an unknown route starts nothing; each same-named twin page starts its own state's load. A load started on mount starts no optional load and leaves the opener's required load pending |
| 1.776 | Stale results are discarded | a result that arrives after the user opened another page is not written; a cancelled required load is not running, stays pending and starts no optional load. A load started on mount is dropped only when a newer run of itself starts (older finishing last or first, same argument overlapping); the newer run keeps its process record; a run whose browser moved on still fills its own state. A load whose task is cancelled while its wind-up waits for the user's lock is still wound up and not left running |
| 1.777 | A failed required load shows the error page, an optional one its region | a required failure records a reference and the page to retry (its query string kept, never the error page), sends the browser to the error page without the exception's text, ends the visit so a second failure changes nothing, and does nothing once the browser has moved on; an optional failure sends nobody anywhere and leaves its message for ui.failed. A dashboard's load fails in place: no redirect, no recorded error, the visit not ended, the message with a reference left for ui.failed; an earlier page's recorded error survives the next opener. "Try again" only ever returns to a path of this site (one leading slash, no backslash), else to /. A load the user may not run, under a store like Redis, never runs: the refusal is in ui.failed, the warning names the handler and the user's id, nothing is left running |
| 1.778 | lex_page adds the opener and the error page exists | a page's on_load is the access load, any plain handler, then the opener carrying only the route; the error page shows the message and a way to try again; create_app loads rfds.toast before it adds a page, so it is never first imported in the middle of an event; lex_page refuses a route whose dynamic argument is named like a ui.State helper, and a load declared with arguments; create_app, once the project's pages are declared, refuses any page route with such an argument |

**Scenario range:** 1.774 – 1.778. **Test file:** `lex/test_project/tests/init/test_1cj_ui_load.py`. **Type:** I. **Status:** ✅ Complete (2026-11-23). Batch: [1cj](batches.md).

---

### 1ck. lex.ui clears runs whose process is gone ✅

**What it tests:** the sweep that clears the runs of a process that is gone (and keeps those of a live one), and how liveness is decided: locally only this process, with Redis a heartbeat key with an expiry, failing open on a Redis that errors, hangs or cannot be built.

**Why a regression matters:** a button that stays disabled until the user opens a new tab after a backend restart, a live worker's run cleared by mistake, or a hanging Redis stalling every page open.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.779 | A sweep clears runs of a process that is gone | the dead process's run is cleared with its progress; this process's run stays; a process another worker reports alive keeps its run; an argument containing "|" is cleared completely; a dead process is asked about once however many runs it had; two runs under one key and argument keep their process record until the last finishes, and a sweep clears them all; a liveness check that hangs ends the sweep within its budget and leaves the marks; opening a page sweeps |
| 1.780 | Liveness is local without Redis and a heartbeat with it | without Redis only this process is alive; with Redis a process is alive while its heartbeat key exists, and the heartbeat writes this process's key with an expiry; a Redis that errors, hangs or cannot be built leaves a process counted alive; a failed beat does not end the heartbeat; ending it deletes the key and closes the one client; a forked child gets its own id |

**Scenario range:** 1.779 – 1.780. **Test file:** `lex/test_project/tests/init/test_1ck_ui_stale_runs.py`. **Type:** U. **Status:** ✅ Complete (2026-11-23). Batch: [1ck](batches.md).

---

### 1cl. @ui.custom and the lex.ui findings of lex reflex check ✅

**What it tests:** `@ui.custom` as an ordinary Reflex handler carrying a mark, and the static check over project code: errors for unmarked raw handlers and for undecorated public methods of a `ui.State`, recognised through import aliases and across files by inheritance; one error for a file that cannot be analysed; errors for a field, computed var or method named like a body helper and for `self.<handler>()` of a sibling handler; notes for custom handlers and `requires=ui.signed_in`; a warning for a handler that names a model manager without declaring what it requires; and the exit code of `run_check` (non-zero on an error, 0 on warnings and notes only).

**Why a regression matters:** raw Reflex handlers creeping back into project code with no one seeing, an unguarded model manager passing review, or `lex reflex check` returning success because RFDS's checks passed while lex.ui's found an error.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.781 | ui.custom is a marked Reflex handler | an async handler under @ui.custom on a ui.State is an ordinary Reflex event handler -- async allowed, background on request -- that carries the custom mark |
| 1.782 | The check fails on unmarked raw handlers and lists the rest | the raw handler is an error; the custom handler and the signed_in requirement are notes; the unguarded manager is a warning; the guarded one and the plain state raise nothing; the report returns 1, and run_check returns non-zero even when RFDS's own checks pass. Undecorated public methods of a ui.State are errors (helpers, properties, static and class methods and computed vars are not); handlers are recognised through import aliases; a state inheriting a ui state from another file is checked; a file that cannot be analysed is one error naming it; a field, computed var or method named like a body helper (user, api, params, can, state) is an error; self.<handler>() of the state's own or an inherited handler, from any method, is an error that says to use an underscore method; run_check returns 0 when only warnings and notes are found |

**Scenario range:** 1.781 – 1.782. **Test file:** `lex/test_project/tests/init/test_1cl_ui_custom_and_check.py`. **Type:** U. **Status:** ✅ Complete (2026-11-23). Batch: [1cl](batches.md).

---

### 1cm. The lex.ui namespace; templates and the reference example on the layer ✅

**What it tests:** the public `lex.ui` namespace against the implementation, the three templates `lex reflex add` writes, and the reference `_reflex_structure.py`: no async plumbing, every state a `ui.State`, nothing for either lint to report, and the example's behaviour for a viewer without, or with some, read grants.

**Why a regression matters:** a template or the reference example that teaches the old async plumbing again, a name missing or different from the implementation's, a dashboard that frames a record before it has arrived, or an export that gives out models the viewer may not read.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.783 | from lex import ui has every name | each public name is the implementation's own object, ui.ApiError is lex-app's API error, and ui.testing is the test helper module; nothing else is public beside the page names and the table and adoption names, which batches 1cu, 1cv and 1cy cover |
| 1.784 | The scaffold templates are written on the layer | none contains async, await, run_orm or lex_api (as a name or an attribute); every state with handlers is a ui.State; the object page and the overview use ui.State with @ui.load; neither the lex.ui check nor RFDS's strict lint reports an error or a warning on any of them; the object page shows its load's failure, else the loaded record, else a spinner; its load, started on mount, reports a refusal in place (in ui.failed, no redirect) |
| 1.785 | The reference example is written on the layer | outside RFDS's own async export hook it contains no async, await, run_orm or lex_api; every state with handlers is a ui.State; the lex.ui check reports no error and neither check a warning; the overview's load, started on mount, reports its refusal in place on `/` (in ui.failed, no redirect), with the export menu offered only while the load has not failed; a viewer who may not read the featured model is refused by the load (no redirect) and by the export; a viewer who may read some models sees the same counts on screen and in the export, only for those models; the record dashboard reads the model `?model=` names, refuses a missing or unknown one -- in ui.failed, with no redirect -- and shows failure, else the record, else a spinner; the edit page is a form submitted to one action, with no per-keystroke handler, and `save` writes the submitted values |

**Scenario range:** 1.783 – 1.785. **Test file:** `lex/test_project/tests/init/test_1cm_ui_namespace_and_examples.py`. **Type:** U. **Status:** ✅ Complete (2026-11-23). Batch: [1cm](batches.md).

---

### 1cn. lex.ui: a load says when it has finished; the page registry decides who owns the error page ✅

**What it tests:** A page shows a skeleton until its load has finished, so the layer says `loaded` (false before the load has started, true after it, and reset when the page is opened again), and where a load is registered, not its own `optional=`, decides whether its failure takes over the page (spec 5.2 and 6.4).

**Why a regression matters:** a page flashes its empty content before loading, a revisit shows the last visit's content, or a failed section replaces the whole page with the error page.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.786 | A load says when it has finished | ui.loaded(handler) is a view value that is false until the load has finished and true afterwards; opening the page again puts it back to false before the load runs, so a revisit shows the skeleton and not the last visit's content |
| 1.787 | Where a load is registered decides whether it owns the error page | a section's load that refuses puts its message in ui_failed and is not marked loaded, and neither the error page nor a redirect follows: the page stays, the section reports in place |

**Scenario range:** 1.786 – 1.787. **Test file:** `lex/test_project/tests/init/test_1cn_ui_loaded.py`. **Type:** I. **Status:** ✅ Complete (2026-11-23). Batch: [1cn](batches.md).

---

### 1co. lex.ui pages: parts, translated sentences, text / fact / status / message ✅

**What it tests:** A page is made of parts that only describe what is on it; lex-app builds the components, passes the author's sentence to RFDS's translation as both id and default, and refuses anything outside the vocabulary with a message that says what to write (spec 6.5, 6.8).

**Why a regression matters:** a raw component slipping into a slot, an untranslated label, or an error that does not say what to do.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.788 | The sentence is the message | each sentence reaches RFDS's translation as both the id and the English default, with its values; a state value is shown as it is, untranslated; a tone outside the five is refused when the part is declared |
| 1.789 | A value says what it is and who sees it | each kind goes through RFDS's own formatter for it; a whole number is shown without decimals and any other with two; money takes a currency; an unknown kind, and a currency without kind="money", are refused when the fact is declared. visible= takes a permission (RFDS's check, with the string a page's requires= gives), a list of them (all must hold), ui.signed_in (always shown), or a state value; anything else, and an empty list, is refused with what to write. No component of the vocabulary takes a styling argument |
| 1.790 | A slot names what it refuses and what to write | the error names the page and the slot, says what it got, and says what to write instead; a single part and a list are both accepted; nothing gives an empty list |
| 1.1124 | Facts side by side never run into each other | each fact is its own RFDS key-value list; a run of facts (a section's, a record page's) is RFDS's grid of tiles at least `size.panel.sm` wide, wrapping onto the next line, never RFDS's screen-sized columns where "USD 600,000,000.00" ran into the next label; a fact shown by state hides its whole tile |

**Scenario range:** 1.788 – 1.790, 1.1124. **Test file:** `lex/test_project/tests/init/test_1co_ui_page_parts.py`. **Type:** U. **Status:** ✅ Complete (2026-11-23; 1.1124 2026-11-26). Batch: [1co](batches.md).

---

### 1cp. lex.ui pages: links by page function; ui.link and ui.button ✅

**What it tests:** A link points at a page function, never a route string; its parameters are checked against the page's route and declared query parameters when the page is built, and the error names both pages. A button that opens a page follows the same rule, and an outside site is the only place an address is written out (spec 6.7).

**Why a regression matters:** a link that builds a wrong address without complaint, or an in-app link that opens a new tab.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.791 | An address is built from the page and its parameters | fixed values give a plain address; state values give an expression that joins them into it (a number is turned into text); a missing or unknown parameter is an error naming the linking page, the target page, its route and what it takes; a function that is not a page is refused with what to pass instead; a table's row link is the route with its one argument replaced by the row's key |
| 1.792 | A link leads to a page, a record or an outside site | to= stays in the app; record= opens lex-app's own page of that record; href= takes only a full outside address and opens it as external; exactly one of the three is required; among actions the same link is drawn as a button |
| 1.793 | A button runs a handler or opens a page | a handler button calls the handler on click; a to= button goes to the page's address; both or neither is refused; tone="danger" gives RFDS's danger intent; the first action of a page is the primary one; a menu entry carries the translated sentence and the same click |

**Scenario range:** 1.791 – 1.793. **Test file:** `lex/test_project/tests/init/test_1cp_ui_page_links.py`. **Type:** U. **Status:** ✅ Complete (2026-11-23). Batch: [1cp](batches.md).

---

### 1cq. lex.ui pages: sections with their own loading and failure; each, switch, custom_block ✅

**What it tests:** The author never writes a loading, failed or empty branch: a section with its own load shows a skeleton until that load has finished and its failure in place, and `ui.each` and `ui.switch` cover repetition and choice, while anything else goes through `ui.custom_block`, which must say why (spec 6.4, 6.6).

**Why a regression matters:** content shown before its data, a failed section that leaves a blank, or raw components entering a page unmarked.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.794 | A section with a load shows its skeleton, then its content or its failure | without a load the section is its content; with one, the content is shown only once ui.loaded says so, before that the failure message when there is one, else a skeleton (a table's, when the section is one table); on a page nothing is mounted (the opener starts the load); on a dashboard the load starts when the section mounts; a section's title is a sentence and comes first. Facts that follow one another form one run, each in a key-value list (1.1124); a section inside a section, and empty= without a table, are refused |
| 1.795 | each repeats and switch chooses | each item is rendered through the part the function returns; a function that returns a raw component is refused with what to return; switch shows the case matching the value and nothing otherwise; a case that is not a lex component is refused |
| 1.796 | Anything else goes through the marked way out | directly a raw component is refused, with the page, the slot and what to write; through ui.custom_block with a reason it is accepted and built as it is, and an error names it by its public name; without a reason, or with something that is not a component, custom_block is refused. A section hands its empty= sentence to a copy of its table, never to the author's part |
| 1.1125 | Buttons and badges keep their own width | buttons and badges that follow one another sit in one RFDS cluster, each as wide as its words, never stretched by the stack (a job's Start button, a status badge); a part between them starts a new row; a button shown by state keeps its row; a record page's badge is in a cluster |

**Scenario range:** 1.794 – 1.796, 1.1125. **Test file:** `lex/test_project/tests/init/test_1cq_ui_page_sections.py`. **Type:** U. **Status:** ✅ Complete (2026-11-23; 1.1125 2026-11-26). Batch: [1cq](batches.md).

---

### 1cr. lex.ui pages: ui.table over a model; rows that open a page ✅

**What it tests:** `ui.table(Model)` is lex-app's server-paged table through the API as the user, the same component and look everywhere, with the columns named by field, a row that opens a page named by its function, and a sentence for "nothing here" (spec 6.5, 6.7).

**Why a regression matters:** a table that reads all rows into the browser, a row link written as a string, or an empty table with no words.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.797 | ui.table(Model) is the server-paged table | it is RFDS's data table over lex-app's paged table state for that model, showing the named columns under the model's own field labels; something that is neither a model nor a @ui.rows handler is refused with what to pass |
| 1.798 | Rows open a page, an empty table says so, a column can be relabelled | each row links to the page's address with the row's key in place of the page's argument; the empty sentence is translated and shown by RFDS's empty state; the column carries the given label; open= a page without exactly one argument is refused |

**Scenario range:** 1.797 – 1.798. **Test file:** `lex/test_project/tests/init/test_1cr_ui_page_tables.py`. **Type:** U. **Status:** ✅ Complete (2026-11-23). Batch: [1cr](batches.md).

---

### 1cs. lex.ui pages: the record and list kinds ✅

**What it tests:** A page kind fixes where everything sits, on RFDS's own floorplan for that shape (the object page for one record, the list report for finding things), shows a skeleton until the page's load has finished, places the actions as RFDS's page header does, and refuses what does not belong in a slot (spec 6.3, 6.4).

**Why a regression matters:** a page that renders without its data, a slot that accepts anything, or actions in the wrong place.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.799 | A record page places status, facts and sections and waits for its load | it is RFDS's object page: the title in the page header, the status and the facts in the header area, each section under its translated heading; the whole page sits behind the load's loaded check, with a skeleton and the failure in place before it; the kind reports its page load and its sections' loads separately; tabs=True with two sections uses RFDS's tab navigation |
| 1.800 | A record page refuses what does not belong | each is a PageError naming the page and the slot and saying what to write -- also two sections with one title, a section hidden by a state value, a blank title, a title that is not words, two badges, and an action called Save (one fact or one section given without brackets is a list of one); a limit of RFDS's own (five tables on one page) names the page and quotes RFDS's sentence |
| 1.801 | Actions are placed as the page header places them | the first action is the primary button -- unless it is dangerous, which is never primary; exactly one further action is a button; two or more further actions are entries of the "More actions" menu, with their translated sentences and their tone; a primary action with visible= stays primary; the author's part is not changed; something that is not a button or a link is refused |
| 1.802 | A list page is a title, a table and its actions | it is RFDS's list report with the translated title, the table and the primary action; a table slot holding anything but a ui.table is refused |
| 1.1127 | A table's title shows once | the list page's own title (not its function's name) and a section's title caption its table; under a heading that already shows them (list page, record page section, a section with its heading) RFDS's caption and the narrow view's caption are `rfds-sr-only`; a section drawn without a heading shows its title as the caption |

**Scenario range:** 1.799 – 1.802, 1.1127. **Test file:** `lex/test_project/tests/init/test_1cs_ui_page_kinds.py`. **Type:** U. **Status:** ✅ Complete (2026-11-23; 1.1127 2026-11-26). Batch: [1cs](batches.md).

---

### 1ct. lex.ui pages: @ui.page, @ui.dashboard, registration once the module is loaded ✅

**What it tests:** A page function returns a page kind and may name pages declared below it, so it is not called when decorated; once the project's module is loaded, lex-app hands every declared page its chrome, its navigation entry, its permission and its loads, and `@ui.dashboard` builds the kind and starts its loads on mount (spec 6.2).

**Why a regression matters:** a page that cannot link forward, a page whose loads never start, or a navigation entry without words.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.803 | A page is declared without being called and may link forward | decorating calls neither function and returns it unchanged, with what a link needs (route, its arguments, its declared query parameters); registration builds each page in lex-app's chrome under its route, with the permission from requires= as RFDS's permission string and the opener last in its load events. A route that does not start with "/", a requires= that is not one permission, a params= given as one string, and a second function at a route are refused when the page is declared |
| 1.804 | Registration hands over the navigation entry and the loads | the navigation entry carries the kind's title; the kind's load is registered as the page's required load and the section's load as an optional one; registering twice adds nothing; a navigation page without a fixed title, a load= that is not a @ui.load handler, one load given twice, a page function that raises, a component refusing its arguments, something that is not a section in sections=, a function without return, and a function that does not return a kind, are each refused with the page named |
| 1.805 | A dashboard starts its loads on mount and create_app registers the pages | the dashboard returns the built page, a component, whose load starts when it mounts (a dashboard has no opener); it is not a link target; on a model it sits under @classmethod and receives the model; two of its loads on one state are refused, since each clears its state as it starts; create_app loads the project's module, then registers the declared pages, before it adds the home page |

**Scenario range:** 1.803 – 1.805. **Test file:** `lex/test_project/tests/init/test_1ct_ui_page_declare.py`. **Type:** U. **Status:** ✅ Complete (2026-11-23). Batch: [1ct](batches.md).

---

### 1cu. lex.ui pages: the namespace; a list and a record page end to end ✅

**What it tests:** A project writes `from lex import ui` and finds the page decorators, the kinds and the vocabulary beside the handler layer, and nothing that takes a styling argument; a list page that opens a record page builds, registers and loads exactly as a project's would (spec 6.1, 6.5).

**Why a regression matters:** a name missing from the namespace, a styling argument creeping into the vocabulary, or a page that builds but never loads.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.806 | One import gives the page kinds and the vocabulary | each name exists and is listed in __all__ -- except ui.list, the page kind, which a star import must not put in place of Python's list; no component or kind takes a styling argument |
| 1.807 | A list and a record page build, register and load | both build without one raw component in the page functions; the list links its rows to the record page; opening the record page runs the page load and then the section's load, both end loaded, and the state holds what they read |

**Scenario range:** 1.806 – 1.807. **Test file:** `lex/test_project/tests/init/test_1cu_ui_pages_namespace.py`. **Type:** I. **Status:** ✅ Complete (2026-11-23). Batch: [1cu](batches.md).

### 1cv. lex.ui tables: @ui.rows, a handler that returns a table's rows; ui.address; ui.refresh ✅

**What it tests:** A table over rows that are not a lex model gets them from a plain function on the page's state, read as the user on a read-only copy of the state; a row that leads to a page of its own carries an address built in Python; another state's handler makes a table read again with `ui.refresh` (spec 5.1, 5.4, 5.6).

**Why a regression matters:** a rows handler that changes the state it reads, runs without its declared permission, returns something a table cannot show without saying so, or a link built from a string in the data.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.808 | A rows handler is a plain function that tables read | a plain function with no argument, or with `search` alone, is a rows handler; a generator, an async function and any other argument are refused with what to write; the browser cannot send it as an event; `lex reflex check` accepts it |
| 1.809 | Rows are read as the user on a read only copy | the rows carry the user and the field; lex-app searches and filters a handler without `search`, and a handler with `search` gets the text; writing a field fails the read and leaves the field as it was; a dict is refused with what to return; a missing permission refuses the read (a PermissionError in a test); given the table, the rows come back as its browser gets them |
| 1.810 | An address is built in python from a page | the argument and the query value are encoded into the page's route; an empty key gives no address; a value the page does not take, a missing argument, and something that is not a page are refused |
| 1.811 | Refresh names rows handlers and becomes their tables events | the result is accepted beside ui.toast; it becomes the event that makes that table read again, and is itself that list of events for a raw Reflex handler; something that is not a rows handler is refused |

**Scenario range:** 1.808 – 1.811. **Test file:** `lex/test_project/tests/init/test_1cv_ui_rows_handler.py`. **Type:** I. **Status:** ✅ Complete (2026-11-23). Batch: [1cv](batches.md).

### 1cw. lex.ui tables: a table over a @ui.rows handler, end to end ✅

**What it tests:** lex-app generates the table's state; it reads every row as the user, searches, filters, sorts and pages them on the server, keeps only the visible page of the used fields in the browser's state, reads again after a handler of the same state, on `ui.refresh` and when its page opens again, totals per currency and exports what it shows (spec 5.5-5.8, 5.10).

**Why a regression matters:** a field the table does not show reaching the browser, a link built from data, a table that keeps showing what a handler has just changed, or a broken handler that breaks the page instead of the table.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.812 | The browser gets one page of the fields the table uses | its state holds the rows with only the columns' fields, the currency field, the key and the link field; the e-mail address stays on the server; the plain string is no link; the table's state is reachable for later reads |
| 1.813 | Search filters and sort run on the server | a search finds a row by its tag; each filter keeps the matching rows; the filter choices are the column's values after "All"; the first sort of a money column is high to low; clearing the filters clears the dropdowns; a filter the browser sends on a field the table does not show is refused |
| 1.814 | Totals per currency and export of what is shown | there is one totals row per currency over all matching rows; the export has the columns' labels and each amount's currency, the matching rows only, and tags joined; each exported column keeps its own cell type |
| 1.815 | A handler of the state or ui refresh makes the table read again | after each the table shows the new rows without being asked; a table that is not on screen does not read |
| 1.816 | Opening the page again and a list pages search in the address | the opener tells the page's table to read its first page again (not a table that appears only after a load, which reads when it appears); the list page's table starts with the address's search, and typing a search writes it back |
| 1.817 | A broken rows handler breaks only its table | a refusal shows its own words in the table; a failure shows a message with a reference and never its detail; a filter of more than 50 values is the table's error too (the advice to search goes to the log, with the reference) |

**Scenario range:** 1.812 – 1.817. **Test file:** `lex/test_project/tests/init/test_1cw_ui_rows_table.py`. **Type:** I. **Status:** ✅ Complete (2026-11-23). Batch: [1cw](batches.md).

### 1cx. lex.ui tables: what a column and a table refuse; a model table narrowed with where= ✅

**What it tests:** Everything about a table that can be checked before a row is read stops the app from starting with the page, the slot and what to write; a model table is narrowed with `where=` and read through lex-app's API (spec 5.2, 5.3, 5.11).

**Why a regression matters:** a table that breaks only in the browser, a column kind drawn differently from page to page, or a model table that cannot be narrowed without leaving the API.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.818 | A column says what it is and is checked when declared | each kind is accepted; a currency code and a currency field are told apart; tones go with status only; show= and kind= are not given together; a link field must be a field name; a wrong kind names the kinds |
| 1.819 | A table declared wrongly names the page the slot and what to write | each is a PageError naming the page and the slot, saying what it got and what to write |
| 1.820 | A model table is narrowed with where and searched through the api | the table's state receives the where= values when it appears (a state value included); the toolbar has a search box; a filter offers the field's choices after "All"; two tables narrowed differently never share a state; a column keeps its field's kind; the field a row button reads reaches the browser; building the same table twice finds one state class; its state takes only its where= keys and its own filters, while lex_table's own state still filters on any field; search covers a shown text column only |

**Scenario range:** 1.818 – 1.820. **Test file:** `lex/test_project/tests/init/test_1cx_ui_table_checks.py`. **Type:** U. **Status:** ✅ Complete (2026-11-23). Batch: [1cx](batches.md).

### 1cy. lex.ui adoption: a lex.ui part inside a raw page; the user's permissions in a body ✅

**What it tests:** A project written in raw Reflex moves to lex.ui one table at a time (`ui.embed`), and a handler body reaches the user's Keycloak permission list for the project's own logic (`self.user.permissions`).

**Why a regression matters:** a project that must convert a whole page before it can use one `@ui.rows` table, or a handler that cannot call the project's own logic.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.821 | A lex ui table sits inside a raw page | the table is RFDS's data table over its generated state, inside the raw page; a whole page kind and something that is not a lex.ui part are refused with what to write; a mistake in the embedded part names it by the name given |
| 1.822 | A handler body reads the users permission list | both see the user's Keycloak permissions as Keycloak lists them; outside a handler body reading them is refused |
| 1.1128 | An embedded table given no name shows no made-up caption | `ui.embed` without `name=`: no caption shown (never "Embedded"), named for a screen reader by its rows ("Adoption items", "Portfolio holdings"); a name given is shown; an embedded section's title is its table's caption, shown |

**Scenario range:** 1.821 – 1.822, 1.1128. **Test file:** `lex/test_project/tests/init/test_1cy_ui_adoption.py`. **Type:** I. **Status:** ✅ Complete (2026-11-23; 1.1128 2026-11-26). Batch: [1cy](batches.md).

### 1cz. lex.ui tables: a table that leaves the screen keeps none of its rows ✅

**What it tests:** A table's rows - often people, read for one user from another system - stay in the tab's state only while the table is on screen; once it leaves, its page, count, totals and filter choices are gone.

**Why a regression matters:** a person's data left in a state nobody looks at any more, which Reflex keeps for an hour and pickles to Redis with two workers.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.823 | A table that leaves the screen keeps none of its rows | once it has left, its state holds no row, no count, no totals and no filter choice; when it appears again it reads its rows afresh |

**Scenario range:** 1.823. **Test file:** `lex/test_project/tests/init/test_1cz_ui_table_close.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1cz](batches.md).

### 1da. lex.ui links: a raw Reflex page as somewhere a link may lead ✅

**What it tests:** A project moving to lex.ui a table at a time keeps its pages in raw Reflex for a while; `ui.reflex_page("/route")` declares one as a link target, so `ui.address`, a table's `open=`, `ui.link(to=)` and `ui.button(to=)` lead to it as to a `@ui.page`.

**Why a regression matters:** a converted table whose rows can no longer be opened (or opened in a new tab), or a row link built from a string.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.824 | A raw Reflex page is somewhere a link may lead | the address is the route with its value encoded as one piece, and is the kind of address a table follows; the table's rows link by their key; the link and the button lead there; a missing or unknown value, and a route that is no route, are refused with what to write; an app without a declared page does not start, naming the route |

**Scenario range:** 1.824. **Test file:** `lex/test_project/tests/init/test_1da_ui_reflex_page.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1da](batches.md).

### 1db. lex.ui's part of lex-app's app, and every page in lex-app's chrome ✅

**What it tests:** `create_app` hands lex.ui's pages to the app in one internal step (the declared `@ui.page` pages, `/ui-error`, the jobs' clock, the route check), and every `@ui.page` is in lex-app's chrome after the user's grants. lex.ui has no hook for a project's own frame or gate (the 2026-11-24 `ui.chrome`/`ui.install` was withdrawn after review).

**Why a regression matters:** a page registered twice, without its error page, or outside lex-app's chrome.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.825 | Create app hands lex ui its pages in one step | the declared page is registered once; the error page is added after the user's grants; the jobs' clock is registered once; the routes are checked after the pages; create_app runs the step, and lex.ui offers no app or chrome hook |
| 1.826 | Every page is in lex apps chrome after the grants | a page and the error page are in lex-app's chrome; the page's load events are the grants, then the opener - nothing of the project's between them |
| 1.1123 | A page function runs once per start | after lex-app takes the declared pages, the first compile gets the build checked at the start (one run, in lex-app's chrome); a later compile runs the function again |

**Scenario range:** 1.825 – 1.826, 1.1123. **Test file:** `lex/test_project/tests/init/test_1db_ui_install.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24; 1.1123 2026-11-25). Batch: [1db](batches.md).

### 1dc. lex.ui handlers declared on a state mixin are each state's own ✅

**What it tests:** A handler shared through a Reflex state mixin keeps its running status and its repeat guard per state that uses the mixin.

**Why a regression matters:** a button that stays busy, or a press that silently does nothing, because another state is running "the same" handler.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.827 | A handler from a mixin is each states own | each state keeps the handler under its own name, so a view of one state's running export does not show the other's; the second export runs too instead of being ignored as a repeat; a handler written on the state itself keeps its name |

**Scenario range:** 1.827. **Test file:** `lex/test_project/tests/init/test_1dc_ui_mixin_handlers.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1dc](batches.md).

### 1dd. lex.ui tables: a date column is filtered by a range of days ✅

**What it tests:** `filters=` names columns; a `date` or `datetime` column of a `@ui.rows` table is filtered by a range of days, any other by a dropdown of its values - on the server, over every row, only on the fields the table offers.

**Why a regression matters:** a list that cannot be narrowed to a month, a range that drops its last day, or a filter on a field the table does not offer.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.828 | A date column is filtered by a range of days | the kind column has a dropdown and the date column a date-range picker; a month keeps its first to last day (a datetime on the last evening included, an undated row never); an open start or end; the range and the dropdown together; clearing empties the picker; a range for a field that is no date filter and a date that is not a day change nothing |

**Scenario range:** 1.828. **Test file:** `lex/test_project/tests/init/test_1dd_ui_table_filters.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1dd](batches.md).

### 1de. lex.ui handlers may hand on to another state's handler ✅

**What it tests:** A handler body returns or yields another state's handler among its lex.ui results; the browser runs it in order. Reflex's own raw events stay in the custom region.

**Why a regression matters:** a handler that cannot chain to another state, a result order the browser does not keep, or a browser script slipping out of an ordinary handler.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.829 | A handler hands on to another states handler | the other state's handlers are results like the toast, in the order written, and reach the browser as they are; a browser script and a redirect are handed on as they are (2026-11-30, family F, F-4); a plain object is refused with the handler's name and what a handler returns | (2026-11-25: a handler of the same state is handed on too; only a `@ui.rows` handler is refused)

**Scenario range:** 1.829. **Test file:** `lex/test_project/tests/init/test_1de_ui_reflex_events.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1de](batches.md).

### 1df. lex.ui: a button that says why it cannot be pressed; a download the browser can place ✅

**What it tests:** `ui.button(disabled=<reason or row field>)` keeps a blocked button in place with its reason; `ui.download` tells the browser what a file built from data is, from its name.

**Why a regression matters:** a button that vanishes or stays pressable for a row it cannot act on, a yes/no value shown as a reason, or a PDF the browser treats as text.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.830 | A button says why it cannot be pressed | each row's button is blocked exactly when its row has a reason, stays focusable and shows it; a fixed reason is shown; a yes/no field and True are refused with what to give instead |
| 1.831 | A download tells the browser what the file is | a file built from data carries the media type its name says; a download by URL carries none |

**Scenario range:** 1.830 – 1.831. **Test file:** `lex/test_project/tests/init/test_1df_ui_button_disabled.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1df](batches.md).

### 1dg. Reflex config: every npm package RFDS's browser code imports is installed ✅

**What it tests:** `lex_config()` installs every npm package RFDS's `rfds_form.js` imports (a lex.ui table's clearable search box loads it), pinned to RFDS's version, beside a project's own frontend packages.

**Why a regression matters:** a project whose dashboards stop building (a blank page) because RFDS's browser code imports a package nobody installs, or one that lists its own packages and silently loses lex-app's.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.832 | The packages behind a table's search box are installed | every package `rfds_form.js` imports is one Reflex installs, Radix, or one of `lex_config`'s frontend packages at RFDS's version; a project's own packages sit beside lex-app's |

**Scenario range:** 1.832. **Test file:** `lex/test_project/tests/init/test_1dg_reflex_frontend_packages.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24; recorded in the shards 2026-12-01). Batch: [1dg](batches.md).

### 1dh. lex.ui forms: what was entered reaches the handler as Python values, or as a message at its field ✅

**What it tests:** a field's value turned into its kind's Python value, or a sentence for its field; one set of fields per handler; `ui.fact` takes the form kinds.

**Why a regression matters:** a text where a number was promised, a wrong value reaching the handler's body, a message nobody can act on, or one handler silently receiving two sets of fields.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.833 | Each kind reaches the handler as its Python value | text stripped; number int or Decimal; money and percent Decimal; date; date and time in the app's zone; year int; box bool; choice text; empties are "", False or None; undeclared fields dropped |
| 1.834 | A wrong or missing value is a message for its field | required, not a number, NaN, infinity, not a date, not four digits, a choice outside its options (fixed or a state field) each have their sentence |
| 1.835 | A handler receives one set of fields | the same fields again are accepted; others are refused naming the handler and where the first set was declared |
| 1.836 | A fact shows the kinds a field takes | date formatted by RFDS, year without separator, bool as Yes/No, choice as it is; an unknown kind lists the kinds |

**Scenario range:** 1.833 – 1.836. **Test file:** `lex/test_project/tests/init/test_1dh_ui_form_values.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1dh](batches.md).

### 1di. lex.ui forms: the handler runs once, with checked values; the page follows what it did ✅

**What it tests:** through Reflex's own event processor: values checked before the body, the result flag, a job's progress, a wizard's steps, a new visit.

**Why a regression matters:** a body that runs on unchecked values, a result that outlives the input it belongs to, or a wizard that runs its handler once per step.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.837 | The values are checked before the handlers body runs | with problems the body does not run and each field has its message; filled in, it runs once with a Decimal and the result flag is set |
| 1.838 | A refusal and a failure are shown and no result appears | a refusal in its own words, a failure with a reference, neither sets the result; sending again takes the old result away, also when refused at a field |
| 1.839 | A job reports its progress and then its result | an empty year does not start the job; progress before the result; rows stay on the server; a refused job shows no result |
| 1.840 | A wizard sends one form and runs its handler once | an empty step stays with its message; a filled one moves on; Back; only the last step runs the body with every value; an earlier problem returns there |
| 1.841 | A new visit starts the form over | the opener clears messages, steps, results and an open dialog |

**Scenario range:** 1.837 – 1.841. **Test file:** `lex/test_project/tests/init/test_1di_ui_form_submit.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1di](batches.md).

### 1dj. lex.ui pages: the form kind -- fields, one submit, a result; a wizard; a tool ✅

**What it tests:** the form page built from RFDS's page header, form and inputs; a tool with a job and a result; a wizard; load= and @ui.page; every build-time error.

**Why a regression matters:** a field sent while the user types, a submit button that can be pressed twice, a result shown before there is one, or an error that does not say the page, the slot and what to write.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.842 | A form page draws each field and sends the form once | RFDS's input per kind, labels, help, required mark, the server's message per field, dropdown or type-ahead, the submit button after the handler showing it running; one event: the submit |
| 1.843 | A tool is a form with a result | a job's progress and Stop; the result behind its flag, full width, with its table, section and download; one primary button |
| 1.844 | Steps make the same form a wizard | RFDS's stepper, one form with the other steps hidden, Continue then the handler's name, Back |
| 1.845 | A form waits for its load and is a page like any other | registered with its load; skeleton until loaded; a field starts from the state; a result section's load is a part load |
| 1.846 | A form declared wrongly says the page, the slot and what to write | twenty refusals read word for word: key twice, unknown kind, file, options misplaced or wrong, other state, currency, fields/steps, submit, values argument, a handler with other fields; a field in a section |

**Scenario range:** 1.842 – 1.846. **Test file:** `lex/test_project/tests/init/test_1dj_ui_form_page.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1dj](batches.md).

### 1dk. lex.ui: a button that asks first -- confirm=, ask= -- and that shows its handler running ✅

**What it tests:** RFDS's confirmation and dialog opened from a button, one per button as written; a dangerous button must ask; ask= values checked like a form's; every button shows its handler running.

**Why a regression matters:** a dangerous action that runs on one click, a dialog per table row, a reason reaching the handler unchecked, or a button pressable again while its handler runs.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.847 | Confirm asks before the handler runs | the button opens RFDS's confirmation beside the page; agreeing closes it, then runs the handler; vague questions refused |
| 1.848 | A dangerous button must ask | refused as a button, a menu entry and a row action, with what to write; one dialog per table, with the row's key |
| 1.849 | Ask opens a small dialog and hands its values to the handler | RFDS's dialog with RFDS's form; empty: stays open with the message; filled: closes and the body gets the key and the values; wrong handler or fields refused |
| 1.850 | A button shows its handler running | action and job buttons load while running; a row's button only for its key; a raw handler or a page link not |
| 1.851 | The dialog is opened and closed on the server | asking records the dialog and values; dismissing forgets them |

**Scenario range:** 1.847 – 1.851. **Test file:** `lex/test_project/tests/init/test_1dk_ui_button_confirm_ask.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1dk](batches.md).

### 1dl. lex.ui forms: a field where the user chooses several of a list of options ✅

**What it tests:** `ui.field(kind="choices", options=...)` -- RFDS's checkbox group or multi-select, a `list[str]` in the order of the options checked on the server, in a form, a step and a button's ask=; `ui.fact` shows the kind.

**Why a regression matters:** a text where a list was promised, a value that is no option reaching the body, a required field passing with nothing ticked, or a field that calls the server on every tick.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.852 | Several choices reach the handler as a list of the options | a list of texts in the options' order, each once; one value alone, `[]`, `None`, `""`, `False`; required: at least one; no option, or not texts: refused; options from the state |
| 1.853 | The field is RFDS's input for several and sends nothing while picking | checkbox group up to 12 fixed options, multi-select above or from the state; label, help, required mark, the server's message; `value=` a list or a state value; one event: the submit; compiled with Reflex's page compiler; in a step and in ask= |
| 1.854 | A run hands the body the checked list | through Reflex's event processor and `ui.testing.run`: the list in option order; nothing ticked or no option is a message at the field and no run; a wizard's last step; a dialog's row key and list |
| 1.855 | Several choices declared wrongly, and shown | no options, non-text options, a start that is no list, options on another kind, the kinds listed; `ui.fact(kind="choices")` joined by commas |

**Scenario range:** 1.852 – 1.855. **Test file:** `lex/test_project/tests/init/test_1dl_ui_form_choices.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1dl](batches.md).

### 1dm. lex.ui: a job reports progress from a callback -- self.progress(fraction, message) ✅

**What it tests:** `self.progress(fraction, message)` in a `@ui.job`, handed to a library as its progress callback and called from the library's own thread: the page shows it as a `yield ui.progress(...)`; Stop reaches the library through it; anywhere else it says it belongs in a job; `progress` is a reserved name.

**Why a regression matters:** a progress bar frozen while a library works, a Stop button the library never hears, half-finished fields written from a foreign thread, or a field called `progress` that silently hides the helper.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.856 | A callback on the library's thread shows the job's progress | each fraction and message reaches the browser in order, as a yield's; the callback ran on the library's thread; a report carries no other field; the job ends with its result; `self.progress` on the body's thread beside `yield ui.progress` |
| 1.857 | After Stop the next report raises the stop a yield would | Stop and leaving a `stop_on_leave` page: `ui.Stopped` (a `GeneratorExit`) in the calling thread; the library stops; the body's cleanup runs; changes since the last yield discarded; no error; nothing running |
| 1.858 | Elsewhere self.progress says it belongs in a job | an action, a load, a job that has ended: `RuntimeError` naming `self.progress` and `@ui.job`; nothing reported |
| 1.859 | progress is a name a ui.State reserves | a property the browser cannot call; a field, computed var or method named `progress` refused when the class is defined; the route argument `[progress]` refused; `lex reflex check` reports it |
| 1.914 | A flood of reports never waits, and the page gets the latest | 200 self.progress calls from a library's thread return at once; the browser gets at most about four reports a second, in order, always the last; a call after the job ended says the job has ended |

**Scenario range:** 1.856 – 1.859, 1.914. **Test file:** `lex/test_project/tests/init/test_1dm_ui_job_progress_callback.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1dm](batches.md).

### 1dn. lex.ui forms: a text field of several lines -- ui.field(key, lines=6) ✅

**What it tests:** `ui.field(key, lines=6)` -- RFDS's text area for notes, a comment or a pasted list; the handler gets a `str` with its line breaks, trimmed at the ends; `lines=` only with text, and only a number of lines.

**Why a regression matters:** a pasted list squashed onto one line, a field that calls the server on every keystroke, or `lines=` silently ignored on a number.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.860 | Lines makes the field RFDS's text area, and it sends nothing while typing | RFDS's textarea with that many rows, full width; label, help, required mark, the server's message; `value=` a text or a state value; without `lines=` still the one-line input; one event: the submit; compiled with Reflex's page compiler; in a step and in ask= |
| 1.861 | The handler gets the text with its line breaks, trimmed at the ends | through Reflex's event processor and `ui.testing.run`: the lines as typed, blank space at the ends gone; only blank lines on a required field is a message and no run; a pasted list splits into its lines in a wizard; a dialog's row key and text |
| 1.862 | lines= belongs to text and is a number of lines | number, date, yes/no, choice and choices refuse it, naming the page, the slot and the field; `kind="text"` takes it; 1, 0, a text, `True`, 2.5 refused when declared, saying to leave it out for one line |

**Scenario range:** 1.860 – 1.862. **Test file:** `lex/test_project/tests/init/test_1dn_ui_form_lines.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1dn](batches.md).

### 1do. lex.ui: a state field named like a route argument stops the app at start-up, not the frontend build ✅

**What it tests:** the start-up route check refuses a dynamic route argument that has the name of a field or computed var of any state -- what Reflex refuses only when it builds the frontend -- with a sentence naming the field, the state and the route; and refuses nothing Reflex lets through.

**Why a regression matters:** a project whose tests are green and whose deploy fails on a frontend build error, or a start-up that refuses an app Reflex would build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.863 | A field named like a route argument stops the app with a sentence | a lex.ui field and computed var, a plain Reflex field, an inherited one; a page the app added, a declared one, an optional argument, a route without its leading slash: a `ValueError` naming the field, its state and module and the route, saying to rename the field; Reflex itself refuses each name |
| 1.864 | What Reflex lets through starts | an argument named like a backend field, an event handler, a static part of a path, or nothing any state has: the app starts; Reflex lets each through too |
| 1.865 | The route check runs before the pages are built | `ui.install` calls `check_app_routes`, which checks the state fields; a helper's name (`[user]`) is still refused first, with its own sentence |
| 1.916 | A route argument named like a table's field says to rename the argument | a ui.table's own state (page, view_columns) seen at start-up: the sentence says to rename the route argument (/regions/[page_key]) and whose the field is, never to rename it; @ui.page pages are built before the check; 1.863's sentence now offers the argument first |

**Scenario range:** 1.863 – 1.865, 1.916. **Test file:** `lex/test_project/tests/init/test_1do_ui_route_argument_fields.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1do](batches.md).

### 1ds. lex.ui forms: a choice searched on the server ✅

**What it tests:** `ui.field(key, options=State.rows_handler)` -- RFDS's server-search combobox over a `@ui.rows` handler; a page of `{value, label}` matches; the value checked against what the tab was offered; in a form, a step and a button's ask=.

**Why a regression matters:** every customer in the page, a row's other fields (an e-mail address) in the browser, a forged id reaching the handler's body, or an empty box until the user types.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.900 | A search offers a page of matches and nothing else of the rows | the tidied text; at most `MATCHES` `{value, label}`; no other field reaches the browser; labels matched when the handler does not search; rows without a label fail as a table's; an unknown field ignored |
| 1.901 | The server accepts only a value it offered to the tab | the row's id for the body; unoffered or forged ids refused at the field; required; earlier searches' values kept |
| 1.902 | The field is RFDS's combobox searching on the server | server-search mode over `ui_matches`; `ui_search` on typing and opening; the id sent, the label shown; compiled; in a step and ask= |
| 1.903 | A searched choice declared wrongly | several, a start value, an action as options, two rows handlers for one field |
| 1.912 | Two searched fields on one form never cancel each other | through Reflex's event processor: a field's matches arrive while another field's slow search runs, another button works meanwhile, and the slow, older search ending after a newer one does not replace the newer matches |
| 1.917 | A choice reaches the handler as the option's own value | fixed ints, a dict with int keys, a state field of ints, several ints and a searched row whose id is a UUID each reach the handler as their own value, of their own type; a value that is no option is refused; 1.8xx int-option refusals now refuse floats |
| 1.918 | What was offered to one user is not kept for the next | another user on the tab is refused a value offered to the previous one, and finds neither its matches nor its offers in the state; a new visit drops the matches; the same user's offers stay (1.935) |
| 1.1109 | One search at a time per field, and the newest follows | while a slow search runs nothing else of the field runs; then only the newest of twenty texts, after the interval; its matches shown |

**Scenario range:** 1.900 – 1.903, 1.912, 1.917, 1.918. **Test file:** `lex/test_project/tests/init/test_1ds_ui_form_searched_choice.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1ds](batches.md).

### 1dt. lex.ui: a refusal shown above a form's submit button, with a title ✅

**What it tests:** `ui.Refuse(message, title=)` -- in a form, and in an action's ask= dialog, RFDS's inline message above the submit button until the form is sent again; elsewhere a toast headed by the title.

**Why a regression matters:** a refusal the user never sees, one that stays after the form was sent again, the same sentence twice, or a title that is lost.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.904 | Outside a form a refusal is a toast headed by its title | the title first, the sentence as the description; without a title as before; nothing kept in place |
| 1.905 | In a form the refusal stays above the button until the form is sent again | kept per handler, no toast; cleared by every send and a new visit; API refusals too; errors stay toasts; jobs too |
| 1.906 | The form shows it above its submit button | RFDS's inline message before the action bar, warning, announced, titled; compiled; a wizard too |
| 1.907 | A dialog that asked stays open with the refusal | an action's dialog keeps it and closes on success; a job's dialog closed, its refusal a toast |

**Scenario range:** 1.904 – 1.907. **Test file:** `lex/test_project/tests/init/test_1dt_ui_refuse_in_place.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1dt](batches.md).

### 1du. lex.ui: a toast that offers to open the result elsewhere ✅

**What it tests:** `ui.toast(..., link=ui.link(...))` -- the targets and checks of every link, run when the handler makes the toast; RFDS's toast with one action.

**Why a regression matters:** a toast without its button, a button that leads to the wrong page, or a link whose mistake is found only when a user presses it.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.908 | A toast link leads where a ui.link leads | page, raw page, record, outside address |
| 1.909 | The toast is RFDS's toast with its action | one action, worded as the link, redirecting; longer duration |
| 1.910 | A toast link written wrongly is refused where it is written | each mistake says what to write |

**Scenario range:** 1.908 – 1.910. **Test file:** `lex/test_project/tests/init/test_1du_ui_toast_link.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1du](batches.md).

### 1dy. lex.ui tables: the name pinned and given room, a code kept narrow, the Columns menu, every row at once, totals that say what they sum ✅

**What it tests:** `ui.column(kind="name"|"code")`, the first column always in place, `ui.table(choose_columns=True, page_size=N, totals={...: "sum"}, totals_of_all=True)` -- RFDS's sticky column, field widths, column chooser, pagination and totals, on rows and model tables.

**Why a regression matters:** a name that scrolls away, a user's column choice that hides the row's name, a row beyond 200 out of reach, or a total whose meaning changes silently when the user searches.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.940 | The name stays in place and has room; a code stays narrow | sticky start, entity kind at the wide width, identifier at the narrow width; model fields too |
| 1.941 | A column takes no width | no width argument; the kinds name and code set the room (pin= removed: 1.955) |
| 1.942 | The user chooses, orders and sizes the columns | RFDS's column chooser; the first column always shown and first; widths 40-1,200 px |
| 1.943 | `page_size=` sets the rows a page, up to every row | 50; default 25; 200 for every row of a file; 0, 201, None and others refused (the pager: 1.954) |
| 1.944 | Every row in one scroll, and past 200 the rest is reached | 150 on one page; 250 as 200 + 50 |
| 1.945 | A totals row says what it sums and can sum every row | "Total", "Total of matching rows", "Total of all rows" (totals_of_all=True, 1.953); another word refused |
| 1.946 | A table with all of it compiles | Reflex's page compiler |
| 1.953 | A total of every row is one table option, read once | totals={...: "sum"}, totals_of_all=True over a handler that searches itself: Total of all rows while searching, every row read once and not on each keystroke; the old "sum of all rows" sentence, totals_of_all without totals, and a non-bool refused with what to write |
| 1.954 | The pager shows only when the rows do not fit one page | rows and model tables, default and page_size=200: no always-on pager; RFDS's pagination with its rows-per-page choice under a condition on total_rows > page_size; page_size=None refused saying to write page_size=200; 1.943 now checks 1-200 |
| 1.955 | The first column always stays in place, and pin= is gone | rows and model tables with nothing written: the first column is RFDS's start-sticky column and no other; ui.column(pin=) is no argument; 1.940 and 1.941 rewritten without pin= |
| 1.956 | The user's column choice lasts until the tab is closed | a choice from the Columns menu survives a new visit and the table appearing again; ChosenColumns' docstring says so (it claimed a new visit starts from the table as declared) |
| 1.957 | A built table's state is held only while the table is | 200 tables built and dropped leave the note (a weak map keyed by the part); a never-built table is not taken for a dropped one at the same address |
| 1.1126 | A row's actions are RFDS's row actions | the first two plain actions are RFDS's small ghost buttons (tertiary, size sm) in the order written, each showing that row's run; a dangerous action is a danger entry of the row's "More actions" menu that still asks first and says the row's reason (doing nothing then); a third plain action goes into the menu; a link in a row is a small ghost button |
| 1.1129 | The export split button is one control | the table's Export is RFDS's attached export group (Export = CSV, the menu of every format behind "More export formats") with both halves the same secondary button, never a bare ghost half |
| 1.1130 | A number column's header stands level with the others | a rows table and a model's table each carry the rule that sets RFDS's sort buttons on the header cell's bottom, so a number column's label no longer sits 6 px above the text columns' |

**Scenario range:** 1.940 – 1.946, 1.953, 1.954, 1.955, 1.956, 1.957, 1.1126, 1.1129, 1.1130. **Test file:** `lex/test_project/tests/init/test_1dy_ui_table_columns_rows.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24; 1.1126 2026-11-26; 1.1129 2026-11-27). Batch: [1dy](batches.md).

### 1dz. lex.ui pages: a section closed until the user opens it, saying how many rows it holds ✅

**What it tests:** `ui.section(title, ..., collapsed=True)` -- RFDS's section as a native disclosure, closed at first, its title counting its table's rows; in a form's `result=` and `ui.embed`; refused on a record page.

**Why a regression matters:** a detail that shows open and buries the result, a count that is wrong or shows before the rows are read, or a closed section where RFDS cannot close one.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.947 | A closed section opens in the browser and says how many rows it holds | RFDS's collapsible section, closed; the count once loaded; no table: title alone; model tables; embed |
| 1.948 | A closed section compiles | Reflex's page compiler |
| 1.949 | A closed section where RFDS cannot close one is refused | record page; not a bool |

**Scenario range:** 1.947 – 1.949. **Test file:** `lex/test_project/tests/init/test_1dz_ui_section_collapsed.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1dz](batches.md).

### 1ea. lex.ui pages: a tool's result as tabs -- one section at a time, as on a record page ✅

**What it tests:** `ui.form(..., tabs=True)` -- the result's sections as RFDS's tabs, each title its tab, the parts they share above; the record page's `tabs=True`, the same argument.

**Why a regression matters:** a second way to write tabs, a tab whose content is lost, a tab a user may not see drawn anyway, or a mistake that only shows in the browser.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.950 | The result's sections are tabs, each title its tab | RFDS's tabs; shared parts above; without `tabs=` as before |
| 1.951 | Tabs compile and keep who may see a tab | Reflex's page compiler; RFDS's tab permission; part loads |
| 1.952 | Tabs written wrongly say what to write | seven refusals |

**Scenario range:** 1.950 – 1.952. **Test file:** `lex/test_project/tests/init/test_1ea_ui_form_result_tabs.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1ea](batches.md).

### 1eb. lex.ui frame: the navigation in areas, in the project's order, and the way to sign out ✅

**What it tests:** `ui.frame(nav=[...], sign_out=)` once in the dashboard module; `nav=` on `@ui.page` names the page's area, on `ui.reflex_page(nav=, title=, icon=, requires=)` too; a page with route arguments is in its area unlisted; the current entry's area marked; compiled with Reflex's page compiler.

**Why a regression matters:** Areas in import order, an area made by a typo, a raw page that cannot be listed, a second frame from another module, or a sign-out to an unchecked address.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.960 | Areas come in the project's order and pages in theirs | ui.frame(nav=) order; declaration order with a raw page among them; a record page in its area unlisted; without ui.frame first-declared order; a typo'd area stops the start naming the page and the areas |
| 1.961 | The frame is configured once, with checked arguments | a reload replaces it; another module refused naming the first; a single area as text, an area twice, an empty name refused |
| 1.962 | A raw Reflex page joins an area with the same words | nav=, title=, icon=, requires= make its entry; still a link target; nav= without title=, title=/icon=/requires= without nav= refused |
| 1.963 | The current entry and its area are marked in a compiled page | Reflex's page compiler; aria-current per entry; lex-app's stylesheet marks the area heading |
| 1.964 | The user menu signs out where the project says | /logout by default; an https:// address or a page's route; a route as text, http:// and a page needing values refused; the title is still LEX_DASHBOARD_TITLE |
| 1.1102 | Signing out gives the tab a new client token | LexUser.sign_out forgets sessionStorage's token before leaving; the key is the one Reflex's state.js reads |
| 1.1112 | The frame's words read as one table and one rule | ui.frame's docstring: four groups, each argument once, one rule, actions the parts at the top right, nav= a dict, no ui.section; lex.ui's first example a @ui.rows handler; no line past 110 |

**Scenario range:** 1.960 – 1.964. **Test file:** `lex/test_project/tests/init/test_1eb_ui_frame_nav.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1eb](batches.md).

### 1ec. lex.ui frame: breadcrumbs from the area and the page, written by no page ✅

**What it tests:** The frame shows RFDS's breadcrumbs: the area, the listed page whose table opens the page (else whose button or link leads to it), the page with a state title.

**Why a regression matters:** A page that loses its trail, a parent that is the wrong list, or a record title that breaks the page.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.965 | The trail comes from the area, the parent and the page | a listed page; a record opened by the list's table; a form a button leads to; no area, no trail |
| 1.966 | A table that opens a page is its parent before a link | an earlier link loses to the list's table; a page's own nav= is its area, its list still the parent |
| 1.967 | The frame draws the trail and it compiles | Reflex's page compiler; area text, parent link, state title; a raw @lex_page in an area; none without an area or a route |
| 1.979 | A calculation page in an area, and its run's view under it | listed in its area by its title; the trail is the area and the page; while ?run= is open the page links back to its form and the run's name (its key until named) is the last crumb; compiled in lex-app's frame; a page with one view keeps the plain trail |

**Scenario range:** 1.965 – 1.967, 1.979. **Test file:** `lex/test_project/tests/init/test_1ec_ui_breadcrumbs.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1ec](batches.md).

### 1ed. lex.ui frame: a project's no-access sentence and way out, and its own access rules ✅

**What it tests:** `ui.frame(denied=, request_access=)` words RFDS's access-denied notice on refused pages and /ui-error; `@ui.rule` in `requires=` on pages and handlers, asked on the server on a worker thread once per event, failing closed.

**Why a regression matters:** A refused page that strands the user, lex-app's sentence where the project gave one, a rule the browser decides, a rule asked twice per event, or a rule that fails open.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.968 | A refused page says the project's sentence and offers its way out | RFDS's notice by default; the project's sentence, request page, mailto and sign-out; wrong targets refused |
| 1.969 | The page a refused load goes to offers the same way out | /ui-error's denied branch is the notice; other failures keep Try again |
| 1.970 | A handler guarded by a rule runs only when it grants | granted, refused with lex-app's sentence, refused with the rule's; user and values given; on a worker thread |
| 1.971 | A rule is asked once per event and fails closed | named twice, asked once per press; raising or answering wrongly refuses with the standard error |
| 1.972 | A page guarded by a rule is decided by the opener | compiled cond on ui_access with the notice; granted starts the load, refused none and keeps its sentence; a list with a permission hides the entry |
| 1.973 | A rule written wrongly is refused with what to write | wrong arguments; a plain function in requires=; a rule in visible=; a raw page's requires=; still callable |
| 1.1090 | A rule reads the user's permissions | `user.permissions` on the rule's worker thread: granted by a held permission, refused with the rule's sentence, never a failure |
| 1.1104 | A refused user reads no rows by sending a table's events | on a rule-guarded page a model table, a rows table without requires= and a calculation's past runs read nothing for a refused user (API and handler never called) and show the rule's sentence; the team's user reads |

**Scenario range:** 1.968 – 1.973. **Test file:** `lex/test_project/tests/init/test_1ed_ui_access.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1ed](batches.md).

### 1ee. lex.ui frame: a project's function runs when a page has opened -- ui.frame(opened=) ✅

**What it tests:** `opened(user, page)` after the page's required loads (at once without them), on a worker thread, not awaited; the page's route, address, title as the load left it, area and values; not for a refused or failed page; failures logged.

**Why a regression matters:** A page that waits for the bookkeeping, an entry for a refused or failed page, or a recently-used entry without the record's name.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.974 | The project's function runs after the loads and never holds the page | not before the load; the load finishes while it waits; route, address, state title, area, values; worker thread |
| 1.975 | Not for a refused or failed page, and a failure is only logged | a page without loads at once; a rule-refused page and a failed load not; a raising function logged with the route |
| 1.976 | The function is checked when the frame is configured | text, one argument and async refused with what to write |
| 1.977 | A reconnect of the same page does not open it again | with the frame's opened= and the review's same visit: a reconnect runs the page's load again but calls the function once a visit; a link to the same page is a new opening; a page without loads likewise |
| 1.1091 | The project's function reads the user's permissions | `ui.frame(opened=)` gets `user.permissions` on its worker thread; no error in the log |

**Scenario range:** 1.974 – 1.977. **Test file:** `lex/test_project/tests/init/test_1ee_ui_page_opened.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1ee](batches.md).

### 1dv. lex.ui: a result held privately on the server -- ui.private ✅

**What it tests:** `ui.private()` -- a state field whose value stays in the server process's memory, bound to its tab and user, for a while; never in a state pickle or the browser; a plain refusal once it is gone.

**Why a regression matters:** personal data in Redis or the browser, one user's value read by another, a value that outlives its limits, or a page that shows nothing or old data where it was.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.920 | The value stays in memory, never in a pickle or the browser | an action, a job and a table's rows read it; every state pickled as Reflex's Redis and disk managers do, the state as the browser gets it, and every update hold no part of it; only a stamp; nothing kept is the empty value |
| 1.921 | Another user or another process never sees it | another user signed in on the tab is refused with the sentence and gets nothing; a process that never held it says the same; the page keeps what it had |
| 1.922 | It leaves after its idle time and its maximum age | reads within the idle time keep it; past the maximum age or the idle time it is gone; the lex.ui clock drops it from memory; LEX_UI_PRIVATE_VALUES bounds memory, least recently used first |
| 1.923 | A new visit drops it unless kept | the opener drops a value not kept (reading says so); keep=True stays; a load resets the one not kept and keeps the kept; a kept value that is gone is reset by the load: no error-page loop |
| 1.924 | What the user sees when it is gone | an action and a job are refused with the sentence (toast; ui.failed for a job); a table's message is the sentence; a failed action leaves it gone, and restores a kept value |
| 1.925 | ui.testing seeds and reads it like any field | fields= seeds it; result.fields reads it; ui.testing.GONE seeds a gone value and is what result.fields holds; GONE copies and pickles as itself |
| 1.926 | A private field declared wrongly says what to write | a public name, no type, a plain Reflex state, a limit of 0 or True, keep= not a bool; the empty value from the type; neither a backend var nor a var |
| 1.911 | A computed var reading a private field is refused when the class is defined | a cached var, a cache=False var and one reading it through a helper method are refused with the var, the field, @ui.rows and copying into a field; one over a backend field stays |
| 1.913 | One user cannot fill the memory, and signing out drops their values | with LEX_UI_PRIVATE_MB_PER_USER=1 a user's own least recently used value goes, never another user's older one; a value larger than the allowance is refused with a sentence naming the setting and not kept; LexUser.sign_out drops every value of that user only |
| 1.938 | An inherited private field is one value in every handler | a child state's action and job read and write the parent's private field alike as self._lines; the parent sees the child's write; the child's load does not reset it; the value is kept under the declaring state |

**Scenario range:** 1.920 – 1.926, 1.911, 1.913, 1.938. **Test file:** `lex/test_project/tests/init/test_1dv_ui_private.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1dv](batches.md).

### 1dw. lex.ui: a limit on how many runs of a job go at once -- @ui.job(limit=) ✅

**What it tests:** `@ui.job(limit=N)` -- at most N runs of a job at once in the server process; a further press is refused at once with a sentence, not queued.

**Why a regression matters:** an expensive job run more often than allowed, a refused press that changes the page, or a lost place that locks the job for everyone.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.927 | Beyond the limit a press is refused at once | two run at once; the third is refused before the others end, with the sentence, as a toast and in ui.failed; its body never runs; afterwards it runs |
| 1.928 | A place is given back however the run ends | a failure, a body's refusal, a cancel and a form's wrong field each free the place; a run reporting through self.progress from a library's thread holds its place while it reports and gives it back when stopped; a refused press of a form's job leaves no field message and is a toast, not above the submit button; limit=1 has its own sentence |
| 1.929 | The limit is declared as a whole number | 0, True, 2.5 and "2" refused with what to write; the handler carries its limit, also into a mixin's copy |
| 1.915 | Two jobs of the same name in two modules have their own places | Exports.run with limit=1 in two modules: the second runs beside the first, neither refused, both places given back |
| 1.919 | The limit sentence uses the button's words and leaves with the visit | a third press of a job run by a button saying "Export to CSV" is refused naming it so; a form's job as its submit button; after a new visit the refusal is no longer in ui.failed, also for a kept form |

**Scenario range:** 1.927 – 1.929, 1.915, 1.919. **Test file:** `lex/test_project/tests/init/test_1dw_ui_job_limit.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1dw](batches.md).

### 1dx. lex.ui forms: a result kept across visits -- ui.form(keep=True) ✅

**What it tests:** `ui.form(..., keep=True)` -- a form's result shown again when the user comes back, while what it shows is kept; said plainly when it is not.

**Why a regression matters:** a user who comes back to an empty form after a long job, a result shown over data that is gone, or a failure while away that is never shown.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.930 | A kept form shows what its job found after the user was away | back while the job runs: running and its progress; back after: the result flag and the rows; the field starts from what was typed; a form not kept starts over |
| 1.931 | A kept result whose data is gone says so | within the private idle time the result shows; past it, no result and the sentence under the form; a second private field of the state is kept too (1.937); a failure while away stays to be shown; sending again clears it |
| 1.932 | The kept form page compiles and shows its failure in place | RFDS's inline message bound to ui.failed for a kept form only; the field's start from the state; compiled with Reflex's page compiler; registered with its state; keep= True or False only |
| 1.933 | A kept form with a load keeps what the load keeps | after a revisit and the load: the kept private result and the field in the load's keep= survive; what the load does not keep is reset |
| 1.934 | A kept form keeps its refusal above its submit button | a ui.Refuse with a title stays above the button across a visit for a kept form and leaves for a form not kept; the line under a kept form does not repeat it; sending again clears both |
| 1.935 | A kept form with tabs and a searched choice | keep=True with tabs=True compiles with its search; back within the idle time the tab's table reads the kept private value; a customer offered before the visit is still accepted; past the idle time the form and the tab's table say it is gone |
| 1.936 | A reconnect is not a new visit | hydrate and on_load again on a new connection for the same address keep the visit count, a private value not kept and both forms' results, and run the loads without resetting; a link to the same page on the same connection, and a reconnect on another address, are new visits |
| 1.937 | One keep=True keeps what the result shows | with no keep on the state, a private result and a field shown come back after a visit and the page's load of the same state; a result showing another state's field the page's load resets is refused at page build with @ui.load(keep=(...)) to write |
| 1.939 | The docstrings a reader learns from say what the code does | ui.State names self.tab_id and self.progress as the only helper safe from another thread; ui.form says one keep=True is enough and a computed var never reads a private field; the field summary names currency= and lines=; no docstring line past 110 characters |
| 1.1101 | A kept result is not shown to the next user of the tab | the same user finds the kept result; another user's form starts over: no result, refusal or failure |

**Scenario range:** 1.930 – 1.935, 1.936, 1.937, 1.939. **Test file:** `lex/test_project/tests/init/test_1dx_ui_form_keep.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1dx](batches.md).

### 1ef. lex.ui calculation pages: the page kind, its form, a run started as the user -- ui.calculation ✅

**What it tests:** `ui.calculation(Model, ...)`: the kind and its build-time checks; the form's values created as a record and its run started through lex-app's API as the user, with Celery off and on; `self.api.calculate` and `self.api.log`.

**Why a regression matters:** a record created past the model's permissions, a run nobody can trace to its user, a page that blocks while the run goes, or a run whose log the grid cannot find.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.980 | The page is declared with form words and checked against the model | compiles to RFDS's form with a Calculate button; one state per page; lex-app's load; a model that is no calculation, an unknown field, a needed field left out, the status as an input, no fields: refused with what to write |
| 1.981 | The form creates the record as the user and starts its run in-process | the record's values; create view then Calculate request; the browser at ?run=<key>; SUCCESS with what calculate() computed; the log under the grid's run id |
| 1.982 | A user the model does not let create is refused above the button | no record; the refusal in ui_refused of the form's handler; the browser stays |
| 1.983 | With Celery on the run goes to a worker and the page does not wait | dispatched once, never in-process; the record IN_PROGRESS; the browser already at the run |
| 1.984 | self.api.calculate and self.api.log are the grid's Calculate and log | [] before a run; IN_PROGRESS at once; the run's Markdown log after; its newest line |
| 1.978 | A rule on the page guards the calculation's own handlers | @ui.page(requires=a @ui.rule) on ui.calculation: the granted user's run starts as before; the refused user's page says the rule's sentence and calculate, the load, Stop, the download and the following sent by name are each refused with it before lex-app's API is called; the guarded page has its own state |
| 1.1105 | The handlers require the page that builds the calculation | a kind made at module level and returned by a rule-guarded @ui.page refuses bob's Calculate with the rule's sentence before the API; on a @ui.dashboard refused with what to write |
| 1.1107 | A model that calculates on create is started once | calculate_on_create with a run that ends before the create answers: only the create's POST, no Calculate PATCH; computed once; the browser goes to the run |
| 1.1115 | The run is found by the page and the record it names | Calculate goes to the page's route though the browser reported another path; the log asked by the model's key, [] for another record's answer; a state's name from what the page is |

**Scenario range:** 1.980 – 1.984, 1.978. **Test file:** `lex/test_project/tests/init/test_1ef_ui_calculation_start.py`. **Type:** E. **Status:** ✅ Complete (2026-11-24). Batch: [1ef](batches.md).

### 1eg. lex.ui calculation pages: one run, followed until it ends -- its result, its error, its log ✅

**What it tests:** a calculation page's run view: following a run with Celery off and on, its result with the model's fields, its error, its log, a reader the model refuses, leaving.

**Why a regression matters:** a page that says running for ever, a result shown before the run ended, a traceback shown to a user, or a run shown to a reader the model refuses.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.985 | The run's view shows the model's fields as the run's values | compiles; a field alone is a fact with the model's label; no descriptor reaches the page; badge, progress that follows, error, log; another model's field refused |
| 1.986 | A run in lex-app's process is followed until it ends | IN_PROGRESS then SUCCESS; the newest logged line or Running as progress; the run's values and log; the following ends by itself |
| 1.987 | A run on a worker is followed until the worker reports | still IN_PROGRESS and followed while the worker has not reported; SUCCESS and the worker's values after its success callback |
| 1.988 | A failed run shows its error in its own words | ERROR; the exception's text without the traceback; the failed run's log kept |
| 1.989 | A run the reader may not read is no run to them | nothing of the run in the state; the error page says There is no run N., as for a missing key |
| 1.990 | Leaving stops the watching, never the run | the follow job ends on a new visit; the run still ends in SUCCESS |
| 1.999 | A reconnect keeps following the run and does not open the page again | the socket reconnects on a followed run's address: same visit, the following goes on and the re-sent follow is a repeat; the load reads the run again; ui.frame(opened=) called once; the one following ends with SUCCESS |
| 1.1116 | Following a run reads its log every few readings | ten IN_PROGRESS readings: the record each time, the log every LOG_EVERY and at the end; the newest line shown |

**Scenario range:** 1.985 – 1.990, 1.999. **Test file:** `lex/test_project/tests/init/test_1eg_ui_calculation_run.py`. **Type:** E. **Status:** ✅ Complete (2026-11-24). Batch: [1eg](batches.md).

### 1eh. lex.ui calculation pages: the past runs -- a model table, each row opening its run ✅

**What it tests:** a calculation page's past runs: `history=ui.table(Model, ...)` completed by lex-app (status, row link, newest first), its refusals, and its rows read as the user.

**Why a regression matters:** a past run nobody can open, a list that starts with the oldest run, or runs shown that the model would not show the reader.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.991 | The past runs are a model table lex-app completes | compiled under Past runs; the status column added last, in the badge's words; each row a link to ?run=<key>; -id first; the author's search kept; the author's table unchanged |
| 1.992 | Past runs written wrongly say what to write | another model, open=, where=, not a table |
| 1.993 | The past runs are read as the user, newest first | three runs, newest first with their status, through lex-app's list view; none for a reader the model's permission_read refuses |
| 1.998 | The past runs follow the table's paging and first column | history= with page_size=10 and choose_columns: the author's first column in place, the added status not; opens at 10, RFDS's pager only while the runs do not fit; totals= and totals_of_all= refused in the history slot; pin= and page_size=None no words |

**Scenario range:** 1.991 – 1.993, 1.998. **Test file:** `lex/test_project/tests/init/test_1eh_ui_calculation_history.py`. **Type:** E. **Status:** ✅ Complete (2026-11-24). Batch: [1eh](batches.md).

### 1ei. lex.ui calculation pages: a file the run produced, and stopping a run ✅

**What it tests:** a calculation page's file download and Stop, and the whole page declared with `@ui.page`.

**Why a regression matters:** a file downloaded past lex-app's checks, a Stop that pretends to stop a run that goes on, or a page left saying running after a stop.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.994 | A file the run produced is downloaded as the user | a button labelled as the model labels the field; the run's CSV and stored name through lex-app's download view; a forged field refused |
| 1.995 | Stop cancels a run on a worker and the page says so | the worker's task revoked; the record and the page CANCELLED; following ended; no failure |
| 1.996 | A run in lex-app's process cannot be stopped and the page says so | refused in words; the run still ends in SUCCESS; a later Stop: already ended |
| 1.997 | The whole page declared with ui.page compiles | registered with lex-app's load; compiled with the form, the past runs, the progress and Stop asking Stop this run? behind the edit permission |

**Scenario range:** 1.994 – 1.997. **Test file:** `lex/test_project/tests/init/test_1ei_ui_calculation_file_stop.py`. **Type:** E. **Status:** ✅ Complete (2026-11-24). Batch: [1ei](batches.md).

### 1ej. lex.ui frame: what a user may see in the navigation, decided on the server ✅

**What it tests:** Every guarded navigation entry -- a listed page's `requires=` (permissions and `@ui.rule`s), a raw page's `requires=` -- is drawn only on the server's answer, decided when a page opens (the shell's mount, a background event) from Keycloak's grants with the user's token and the rules on worker threads; compiled with Reflex's page compiler and through lex-app's start-up step.

**Why a regression matters:** An entry the user may not open drawn anyway, a rule's page still listed, the browser deciding what is listed, or a failing rule that shows its entry.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1000 | A guarded entry is drawn only on the server's answer | every guarded entry carries its route as key; compiled under ui_frame_shown; the shell's mount asks; no permission string in the navigation; nothing to decide, nothing asked |
| 1.1001 | The server decides permissions and rules for the user | anna: Reports, Reviews, Audit; carl: nothing; ben: a failing rule hides its entries, logged; the rule asked once per event, on a worker thread, without values |
| 1.1002 | What the browser was told does not decide | the resolver behind the browser's permissions claims grants: nothing listed; a fresh tab's first page answered at once |
| 1.1003 | lex-app's start-up draws the decided navigation | declare.install then compile: the answer's var and the mount's event; a raw page's requires= takes a list; a plain function refused naming @ui.rule |
| 1.1022 | The whole frame through lex-app's start-up | every part configured at once in a dashboard module; declare.install; the compiled page holds each part and asks on mount; the server fills anna's counts, banner words and per-user links; a rule's page refused as missing |
| 1.1100 | The next user of a tab starts without the last one's answers | another user signing in on the tab finds no listed entry, no granted page of the last; a decision for the last user arriving late is not written |
| 1.1108 | One decision of the frame at a time, and not again at once | twenty events at once decide once; one just after decides nothing; after the interval once; another user on the tab at once |

**Scenario range:** 1.1000 – 1.1003, 1.1022. **Test file:** `lex/test_project/tests/init/test_1ej_ui_frame_decided.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1ej](batches.md).

### 1ek. lex.ui frame: navigation beyond the declared pages -- sections of links, counts, per-user entries, a foot ✅

**What it tests:** `ui.frame(nav=[ui.section(...), ...], nav_footer=)`: sections of `ui.link`s (a page, a raw page, a record page's address, an outside address) beside the areas or joining one; `badge=` on links, pages and raw pages from a function of the user; a per-user section from one function of the user; guarded links decided on the server; a link or text at the navigation's foot; the frame's link words refused in a page.

**Why a regression matters:** A lost section, a count computed in the browser or shown to the wrong user, a per-user entry another user sees, a link the user may not open drawn anyway, or a frame word that silently does nothing in a page.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1004 | A section of links joins the navigation | sections in nav='s order; an area's section holds its pages then its link with its icon; outside, raw page and record address links; compiled; an area twice, an empty section, a state value, a part that is not a link, a function beside links, collapsed= refused |
| 1.1005 | A count beside an entry is a function of the user | RFDS's badge from ui_frame_counts; anna 3, 3 and 1; one call per event on a worker thread; a failing function and a wrong answer logged, no count; badge= without nav= and a function without the user refused |
| 1.1006 | A per-user section lists what its function returns | compiled under the heading from ui_frame_links; anna's page address with its value and an outside address, words as they are; a link with requires= left out and logged; carl: none |
| 1.1007 | A link the user may not open is not drawn | a link's requires=, the page it leads to, a rule asked with the link's values: all three for anna, none for carl |
| 1.1008 | A link at the foot, and the frame's words in a page | RFDS's navigation footer with a link or a text; a button refused; badge=, requires=, icon= on a link in a page refused with what to write |
| 1.1110 | A per-user section named like an area with pages is refused | nav={"Orders": favourites} beside a page in Orders -- declared before the frame, after it, or a raw page -- refused naming page, area and function; a section of its own name drawn after the area |
| 1.1118 | User links are guarded and permissions are read when needed | a per-user link to a page the user may not open is left out, a rule-guarded one asked with its value; a fixed frame reads no permissions; badge= on a route-argument page refused |

**Scenario range:** 1.1004 – 1.1008. **Test file:** `lex/test_project/tests/init/test_1ek_ui_frame_nav_links.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1ek](batches.md).

### 1el. lex.ui frame: the header band -- a search box, a status hint, a bell with a count ✅

**What it tests:** `ui.frame(actions=[...])`: `ui.link` (icon, count, guard), `ui.button`, `ui.status` and `ui.text` (words from a function of the user), `ui.custom_block` in RFDS's header actions slot before the user menu; `ui.frame(search=page)`: RFDS's search box in the header's search slot, Enter opening the page with what was typed in its one query parameter.

**Why a regression matters:** A header that drops them, a search that leads where the browser says, a count or a hint computed in the browser, or a header link drawn for a user who may not open it.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1009 | The header's actions are lex.ui parts | compiled in rfds-header-actions before the user menu; anna's status Sync delayed, count 4, the bell hers; ben's failing status logged, no bell; ui.fact and ui.section refused naming ui.custom_block |
| 1.1010 | The search box opens the project's search page | RFDS's search box in the header's search slot; Enter redirects to /search?q=north%20east%20%26%20co; an empty box to the page without it |
| 1.1011 | A search page must take one value | no parameter, two, a route argument, a route as text refused with what to write; a raw page with params= accepted |
| 1.1117 | The search box and a header button follow who may use them | search box and a requires= button drawn on ui_frame_shown; anna (reader) gets both, ben neither; the typed text is a client state sent with Enter, no per-key event |

**Scenario range:** 1.1009 – 1.1011. **Test file:** `lex/test_project/tests/init/test_1el_ui_frame_header.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1el](batches.md).

### 1em. lex.ui frame: the user menu's entries above Sign out ✅

**What it tests:** `ui.frame(user_menu=[ui.link(...)])`: RFDS's user menu entries above Sign out, in their order, each drawn on the server's answer for its `requires=` and the page it leads to.

**Why a regression matters:** A menu that drops the user's own pages, an entry below Sign out, or an entry drawn for a user who may not open it.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1012 | The user menu lists the project's entries above Sign out | Account, Settings, Help in order above Sign out; Settings (its page's permission) and Help (its own requires=) on the server's answer: anna both, carl neither |
| 1.1013 | The user menu takes links | a button, a text, a link with badge=, a link with a state value refused with what to write |

**Scenario range:** 1.1012 – 1.1013. **Test file:** `lex/test_project/tests/init/test_1em_ui_frame_user_menu.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1em](batches.md).

### 1en. lex.ui frame: a banner across the top of every page ✅

**What it tests:** `ui.frame(banner=ui.message(...))`: RFDS's banner in the shell's banner region on every page, in the message's tone, shown while its sentence -- fixed, a state value, or a function of the user decided on the server -- is not empty; not hidden inside lex-app's frame.

**Why a regression matters:** A banner that never shows, one shown to a user it is not about, an empty banner, or a failing function that breaks the page.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1014 | The banner says what the project says, to whom it concerns | RFDS's banner in the shell's banner region, tone warning; anna's sentence; carl none; ben's failing function logged, none; a state value and a fixed sentence; not hidden in lex-app's frame |
| 1.1015 | The banner is one message | text, ui.text, a list, a function without the user refused with what to write |

**Scenario range:** 1.1014 – 1.1015. **Test file:** `lex/test_project/tests/init/test_1en_ui_frame_banner.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1en](batches.md).

### 1eo. lex.ui frame: a page the user may not open looks like a missing one -- refused_as_missing ✅

**What it tests:** `ui.frame(refused_as_missing=True)`: a page refused by a permission or a rule shows lex-app's not-found body, its breadcrumbs and its tab title waiting for the opener's server-side answer; an area whose entries are all guarded waits for one; a refused load's /ui-error says not found; lex-app adds its own not-found page at Reflex's 404 route in its frame, with the same body.

**Why a regression matters:** A refused page that still says no access or shows its title or breadcrumbs, a permitted user who sees not found, or a missing page that looks different from a refused one.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1016 | A refused page is drawn as a missing one | no access-denied notice; the not-found body and the breadcrumbs under the opener's answer; the tab title a Var falling back to 404; an all-guarded area waits for one entry; without the switch the notice and the title stay |
| 1.1017 | The opener decides a permission page on the server | carl refused: no, no load; anna granted: yes, her load ran; a rule's page refused for carl |
| 1.1018 | lex-app's not-found page looks the same | the 404 page in lex-app's frame with the same body; /ui-error's refusal says not found, other failures keep Try again; create_app adds it unless the project has a 404 page |
| 1.1019 | refused_as_missing written wrongly | a non-bool refused; beside denied= or request_access= refused, saying the notice is never shown |
| 1.1111 | The switch is named like the other denied words | denied_as_missing=True is the switch; refused_as_missing= refused with denied_as_missing=True written out |

**Scenario range:** 1.1016 – 1.1019. **Test file:** `lex/test_project/tests/init/test_1eo_ui_frame_refused_as_missing.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1eo](batches.md).

### 1ep. lex.ui frame: the project's mark in the header, leading home ✅

**What it tests:** `ui.frame(logo=, logo_label=)`: the mark (an asset address or https://) in RFDS's header logo slot beside the product's name, decorative unless named; mark and name one link home, in the chrome band's colours; the product's name still the deployment's.

**Why a regression matters:** A header without the mark, a mark that does not lead home, a screen reader reading the name twice, or an address lex-app did not check.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1020 | The project's mark leads home | without a logo the name leads home; with one, rfds-header-logo with alt="" and the name, one link home; named, read as its label; the name is LEX_DASHBOARD_TITLE; the stylesheet colours the brand on the band |
| 1.1021 | The mark's address is checked | a relative address, http://, a label without a logo, a label that is not text refused with what to write |

**Scenario range:** 1.1020 – 1.1021. **Test file:** `lex/test_project/tests/init/test_1ep_ui_frame_logo.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1ep](batches.md).

### 1eq. lex.ui: a search through self.api matches the model's own text, never created_by ✅

**What it tests:** `self.api.list(Model, search=)` searches the first plain text field the model itself declares, never the `created_by` audit field every LexModel inherits; lex_table's default and a model table's search column follow; a model without its own text field is refused with what to write.

**Why a regression matters:** Every search on a LexModel silently found nothing.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1023 | A search matches the model's own text, not created_by | customer/region/name icontains for a LexModel, a calculation, a LexModel and a Django model; lex_table's default; a model table showing created_by first searches customer; no own text field refused with filters= advice |

**Scenario range:** 1.1023. **Test file:** `lex/test_project/tests/init/test_1eq_ui_api_search_field.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1eq](batches.md).

### 1er. lex.ui tables: the rows a table shows reach the browser and are never stored with the state ✅

**What it tests:** a table over a `ui.private` value shows its page; every state of the tab, serialised as Reflex stores it and pickled, holds no row value, total or filter choice, while the browser's updates carry them; a stored table is marked and reads its rows again on `restore` (sent by the page's opener); every `ui.table` (model tables too) is not stored, `lex_table` is; a row's own link still opens after its address was left out.

**Why a regression matters:** Persons' names and amounts in Redis and in state pickles, defeating `ui.private`; or a table that shows nothing after its state was stored.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1024 | A table's rows reach the browser and no stored state | the browser's updates carry name, pay, team; no BaseStateToken.serialize or pickle of any state of the tab holds them or the total; stored: no rows, count kept, _rows_dropped; restore reads nothing when not dropped, reads again when dropped |
| 1.1025 | Every ui.table is not stored; a row link survives the store | a ui.table model table is rows_not_stored and told to restore by its page; lex_table's state is not; a row's own address left out of the pickle, the click still redirects to it |
| 1.1103 | A searched field's matches reach no stored state | a match read from a private value reaches the browser, no Redis/disk serialisation or pickle; the offered ids still accept the value |
| 1.1106 | A table on a dashboard or in a raw page restores its rows | ui.embed in a raw page, a @ui.dashboard and an embedded model table each compile a hook that sends their restore whenever is_hydrated turns on; restore reads the rows again |

**Scenario range:** 1.1024 – 1.1025. **Test file:** `lex/test_project/tests/init/test_1er_ui_table_rows_not_stored.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1er](batches.md).

### 1es. lex.ui: a foreign key shows the related record's name, in a model table, a run's history and its facts ✅

**What it tests:** a model table's foreign-key column shows `<fk>__short_description` from lex-app's real list view, keeps the id in the row, sorts by the key; lex_columns and the grid's columns too; `self.api.list(fields=[fk])` keeps the name; a calculation's past runs and its run's facts read the name.

**Why a regression matters:** A bare id where a person reads a customer's name, or a sort the API refuses.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1026 | A model table's foreign key shows the related record's name | column field customer__short_description headed Customer; rows carry names and ids through the real list view; desc sort sends -customer and returns beta first; lex_columns/lex_grid_columns; Api.list(fields=[customer]) keeps the name |
| 1.1027 | A calculation's history and run show the customer's name | the past runs' column is customer__short_description; the run's input fact and result fact read run[customer__short_description] |

**Scenario range:** 1.1026 – 1.1027. **Test file:** `lex/test_project/tests/init/test_1es_ui_foreign_key_names.py`. **Type:** E. **Status:** ✅ Complete (2026-11-24). Batch: [1es](batches.md).

### 1et. lex.ui: every record through self.api.all, and a model table filtered by a range of days ✅

**What it tests:** `self.api.all` reads every row once across pages of 1,000 ordered by the asked order then the key, refuses past the ceiling after one page, and feeds a rows table with export and totals; a model table's refusal points to it; a model table's date filter sends the API's `__date__gte`/`__lte` and clears.

**Why a regression matters:** Rows read twice or missed, an unbounded read into memory, or a date filter the API never receives.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1028 | self.api.all reads every record in a stable order up to a ceiling | 2,345 rows once and in order; pages 1-3 of 1,000 with ordering amount,id; count; ALL_LIMIT refusal after the first page with the count; a rows table over it builds with export and totals; a model table's totals refusal names self.api.all |
| 1.1029 | A model table filters a date field by a range of days | date_lookups event_at -> event_at__date; the picker in the toolbar; event_at__date__gte/lte sent; a field that is no date filter ignored; a malformed day dropped; clear_filters removes the range |
| 1.1114 | Page turns, sorts, filters and searches read the kept rows | 60 rows: the handler asked on open, after a handler of its state, on a new visit and after the idle time, never per page/sort/filter/search among rows; a searching handler once per search; rows in no stored state |

**Scenario range:** 1.1028 – 1.1029. **Test file:** `lex/test_project/tests/init/test_1et_ui_api_all_and_model_dates.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1et](batches.md).

### 1eu. lex.ui frame: areas nav= does not list follow the listed ones; a typo is still refused ✅

**What it tests:** with `ui.frame(nav=["Orders"])`, raw pages in Admin and Tools start the app and follow Orders in declaration order; a `@ui.page` joins a raw area; a `@ui.page` area neither listed nor a raw page's (with or without route arguments) is refused naming the choices.

**Why a regression matters:** An app that does not start because an old page's area is unlisted, or a typo that silently makes a new area.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1030 | Unlisted areas follow; a typo is still refused | finalize goes on with raw areas Admin, Tools unlisted; sections Orders, Admin, Tools; a ui.page in Admin listed there; nav=Ordres and a record page in Reprots refused, naming Orders, Admin, Tools |

**Scenario range:** 1.1030. **Test file:** `lex/test_project/tests/init/test_1eu_ui_frame_unlisted_areas.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1eu](batches.md).

### 1ev. lex reflex check follows the project's own imports from its dashboards ✅

**What it tests:** `check_paths` adds every project module the structure module and the dashboards import, transitively (absolute, relative, a package's `__init__`), and nothing outside the project or not imported; the imported module's undecorated public method is reported.

**Why a regression matters:** A handler the browser can call without lex.ui's guard, in a module the check never read.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1031 | The check follows the project's imports | paths: _dashboards, _reflex_structure.py, helpers.py, orders/__init__.py, orders/pages/__init__.py, orders/pages/tickets.py (not unused.py, not os/reflex/lex); one error in tickets.py: TicketsState.approve has no lex.ui decorator |
| 1.1122 | RFDS's lint reads only the modules that draw | lint --strict given the files importing reflex, rfds or lex.ui; a plain helper still read by lex.ui's checks |

**Scenario range:** 1.1031. **Test file:** `lex/test_project/tests/init/test_1ev_reflex_check_follows_imports.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1ev](batches.md).

### 1ew. lex.ui pages: a closed section mounts what it holds when opened; a title from the state; actions ✅

**What it tests:** a closed section's chart sits under a condition on its client-side opened state (set by a click), its table does not; an open section mounts at once; a state title and actions in a form's result compile into RFDS's section; a record page, a tab and the navigation refuse them with what to write.

**Why a regression matters:** A chart drawn at zero size, a closed section's count lost, or a title or an action silently dropped.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1032 | A closed section mounts its content when opened, its table at once | the chart under a cond on rfdsLexopened; the data table not; onClick sets it; an open section's chart not under the cond |
| 1.1033 | A section's title may be a state value, and it takes actions | form result: lines_title and rfds-section-actions with the button; record title, record actions, tab actions, a text in actions refused; nav section state title refused; a number title refused |

**Scenario range:** 1.1032 – 1.1033. **Test file:** `lex/test_project/tests/init/test_1ew_ui_section_opened_title_actions.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1ew](batches.md).

### 1ex. lex.ui: a handler brings a section or a table into view -- ui.scroll_to ✅

**What it tests:** the ids `ui.scroll_to(title)` and `ui.scroll_to(State.rows)` name are the ids the form's section, a record page's section and the rows table are built with; a handler's results keep their order; the events are Reflex's scroll_to of those ids; anything else is refused with what to write.

**Why a regression matters:** A scroll that goes nowhere because the result's id and the part's id differ.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1034 | A handler brings a section or a table into view | errors-found on a form's section and a record page's; the table's box id; run() results Toast then ScrollTo; to_events are scroll events with those ids; empty string, a number, an action refused |
| 1.1120 | Two sections of one title have two ids | errors-found and errors-found-2 once each; ui.scroll_to reaches the first |

**Scenario range:** 1.1034. **Test file:** `lex/test_project/tests/init/test_1ex_ui_scroll_to.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1ex](batches.md).

### 1ey. lex.ui pages: a tab shown only while the state says so -- visible= a state value on a tab ✅

**What it tests:** a later tab with `visible=` a state value has its trigger and panel under a condition on it, on a form's result and on a record page with tabs; the first tab is never hidden; a record page without tabs still refuses, pointing to tabs=True.

**Why a regression matters:** A tab shown with nothing to say, or a hidden tab the user can still open.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1035 | A tab is drawn only while its state value is true | form tabs: figures trigger and panel under cond on has_figures, summary not; compiles; record tabs the same; record without tabs refused pointing to tabs=True |
| 1.1121 | The open tab falls back, and a changed RFDS is said | the tabs' value is the first tab while the open one's state is false; a component without RFDS's tabs refused loudly |

**Scenario range:** 1.1035. **Test file:** `lex/test_project/tests/init/test_1ey_ui_tab_shown_by_state.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1ey](batches.md).

### 1fa. lex.ui pages: more than four tables on a record page refused in lex.ui's words, with the way out ✅

**What it tests:** four tables on a record page compile; five, with or without tabs, are refused before RFDS is asked, naming the count, the sections, that tabs do not lift it, and a page of its own led to by a link; RFDS's pointer to tab navigation is not repeated.

**Why a regression matters:** A page past RFDS's rule accepted, or a refusal that sends the author to tabs, which do not help.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1037 | More than four tables is refused with the way out | four compile; five refused with and without tabs: slot sections, 5 tables in Lines (2), Invoices, Payments, Shipments, at most 4, with tabs=True too, a page of their own, ui.link to order_invoices; no 'use tab navigation' |
| 1.1119 | Tables inside a switch or an each are counted | every switch case counts as RFDS counts it: 7 refused in lex.ui's words, 3 built; a table per item of ui.each refused as any number |

**Scenario range:** 1.1037. **Test file:** `lex/test_project/tests/init/test_1fa_ui_record_table_limit.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1fa](batches.md).

### 1ez. lex.ui forms: a field of several choices can be emptied at once -- its Clear ✅

**What it tests:** each several-choice field (multi-select past twelve options, checkbox group below) has a Clear under a condition on something being chosen, which sets the field's browser value to the empty list; a single choice has none.

**Why a regression matters:** A long choice that can only be undone one option at a time, or a Clear that leaves values behind.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1036 | Several choices can be emptied at once | Clear for regions (multi-select) and kinds (checkbox group) under a cond, none for main; the multi-select compiled; onClick sets the client state to []; .length > 0 |

**Scenario range:** 1.1036. **Test file:** `lex/test_project/tests/init/test_1ez_ui_choices_clear.py`. **Type:** U. **Status:** ✅ Complete (2026-11-24). Batch: [1ez](batches.md).

### 1fb. ui.testing: drive a searched field, seed a private value as gone, test against lex-app's API in-process ✅

**What it tests:** `ui.testing.search` returns the matches a searched field offers, as the browser gets them, and refuses a field that is not searched; seeding `ui.testing.GONE` logs nothing and the handler is refused in plain words, a seeded value is read; `ui.testing.lex_api(client)` answers `self.api` with lex-app's real list view in-process.

**Why a regression matters:** Project tests that reach into lex.ui's private modules, noisy logs, or a stand-in API that tests what lex-app does not do.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1038 | A test drives a searched field | matches Customer 001..009 with value and label only; an unsearched key refused |
| 1.1039 | A private value is seeded as gone without a logged error | no WARNING log while seeding GONE; refused with the gone sentence; a seeded value read |
| 1.1040 | self.api is answered by lex-app's views in-process | Acme Ltd, Gamma Ltd from a real list with search; calls == GET /api/model_entries/uicustomer/list |
| 1.1113 | The handler's user is the user the API acts as | lex_api(client) with user= another than the client's: the first call refused with user='e2e_user' to write; the same user answered |

**Scenario range:** 1.1038 – 1.1040. **Test file:** `lex/test_project/tests/init/test_1fb_ui_testing_search_gone_api.py`. **Type:** U (1.1038-1.1039), E (1.1040). **Status:** ✅ Complete (2026-11-24). Batch: [1fb](batches.md).

### 1fc. ui.testing: an event that cannot run fails the test instead of hanging it ✅

**What it tests:** `Harness.send` returns a future whose `await` and `wait_all()` raise the exception of Reflex's dead queue task at once, or an `AssertionError` naming the event after `SEND_TIMEOUT_SECONDS`.

**Why a regression matters:** A handler that passes on an event the harness does not know kills Reflex's queue task and the awaiting test blocks forever, freezing the whole run instead of failing with the reason.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1131 | A dead processor fails the awaiting test | the queue task has died with a KeyError: awaiting the event's future raises that KeyError within 5 s |
| 1.1132 | A stuck event fails after SEND_TIMEOUT_SECONDS | with the timeout at 0.2 s, await and wait_all both raise AssertionError "State.never did not finish within 0.2 s" |

**Scenario range:** 1.1131 – 1.1132. **Test file:** `lex/test_project/tests/init/test_1fc_ui_harness_fails_fast.py`. **Type:** U. **Status:** ✅ Complete (2026-11-28). Batch: [1fc](batches.md).

### 1fd. ui.workspace: an area per tab and person, reached from handlers, dropped on the private rules and never while pinned ✅

**What it tests:** `ui.workspace` declares a tool's holding area once; `self.workspace(WS)` gives a dict-like area per (tab, person, workspace) from an action, a job or a load; areas leave on idle time, maximum age, sign-out, another person on the tab, the shared `LEX_UI_PRIVATE_MB_PER_USER` budget and `area.drop()`, never while pinned.

**Why a regression matters:** One person's working data shows to another, data outlives its time, or an area is dropped under a running operation.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1133 | Two modules declaring one workspace name stop start-up | ValueError naming this module and the other one |
| 1.1134 | Bad limits are refused | max_mb=0, idle_minutes=True and max_hours=-1 each raise ValueError naming the option |
| 1.1135 | An area is reached from an action, a job, a load and a @ui.rows handler | choose("Q4") then show, read_in_job and read_in_load each read "Q4"; the state's @ui.rows handler returns [{"plan": "Q4"}] |
| 1.1136 | Reaching an area outside a handler says where it belongs | RuntimeError mentioning self.workspace(...) and @ui.action |
| 1.1137 | Another person on the tab gets a fresh area | bob on anna's tab is refused with the gone sentence; anna's area is gone from the store |
| 1.1138 | A missing key reads as gone; get() is optional | show refused with the gone sentence; show_optional reads "none" |
| 1.1139 | The sweep drops idle areas, never a pinned one | after 121 s one area is swept, the pinned one stays; after unpin and a sweep it is dropped and reads as gone |
| 1.1140 | Sign-out drops the person's areas | forget(anna) drops her unpinned area at once, the pinned one on unpin; bob's stays |
| 1.1141 | drop() drops now; another page does not | ui_open of another page keeps "Q4"; after finish (drop) show is refused as gone |
| 1.1142 | Area values share the person's budget | with 1 MB, the newer 0.6 MB write drops the older unpinned area; a 1.2 MB value is refused naming LEX_UI_PRIVATE_MB_PER_USER |

**Scenario range:** 1.1133 – 1.1142. **Test file:** `lex/test_project/tests/init/test_1fd_ui_workspace_areas.py`. **Type:** U. **Status:** ✅ Complete (2026-11-28). Batch: [1fd](batches.md).

### 1fe. ui.workspace claims: one operation at a time in a tab or across a person's tabs; re-entrant, waiting, pinning ✅

**What it tests:** `area.claim(name, wait=, scope=)` lets one operation at a time hold a name in a tab's area or across a person's tabs; the holder may claim again, a waiting claim is granted on release or refused after `wait`, and a claim pins its area.

**Why a regression matters:** A tool's write runs twice at once over the same working data, a handler blocks on itself, or the area is dropped under a running write.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1143 | A claim excludes its own name, not another name | B refused "write" with the tab sentence; "read" granted |
| 1.1144 | wait= waits for the release, then grants | B claims with wait=2 while A releases after 0.2 s: granted after 0.1-1.5 s |
| 1.1145 | scope="user" spans the person's tabs | anna's other tab is refused with the other-tabs sentence; bob's area is granted |
| 1.1146 | The holder may claim again | a nested claim by A is granted, B stays refused after the inner block, and is granted after the outer one |
| 1.1147 | A claim pins its area | the area survives a sweep past its idle time during the claim and is dropped by the next sweep after release |

**Scenario range:** 1.1143 – 1.1147. **Test file:** `lex/test_project/tests/init/test_1fe_ui_workspace_claims.py`. **Type:** U. **Status:** ✅ Complete (2026-11-28). Batch: [1fe](batches.md).

### 1ff. ui.workspace staged files: private 0700 directories, max_mb in words, gone with the area, dead processes swept at start-up; the one-process warning ✅

**What it tests:** `area.stage_file(...)` keeps a file in the area's own 0700 directory under `LEX_UI_WORKSPACE_DIR` (never Reflex's upload folder), refuses one over `max_mb` in plain words, and deletes files with their area; start-up removes the directories of processes that ended, and one warning names several backend processes.

**Why a regression matters:** A person's export is served to anyone, survives a sign-out or a restart on disk, fills the disk past its limit, or a tool loses its area on reload with no word why.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1148 | Three input kinds are staged alike | bytes, a binary file and an iterator give the right name, size and bytes back; files lists all three |
| 1.1149 | Private directories outside Reflex's uploads; a link or foreign root refused | a symlinked or foreign-owned root raises naming LEX_UI_WORKSPACE_DIR; path is LEX_UI_WORKSPACE_DIR/<process>/<area>/<file>; area, process and root directories are 0700; not in rx.get_upload_dir() |
| 1.1150 | max_mb refused in words, nothing left; two writers cannot both take the room | of two simultaneous 0.6 MB writes exactly one is refused; a second 0.6 MB file is refused with the over-its-limit-of-1-MB sentence, no partial file; replacing the same name is allowed |
| 1.1151 | Names never carry path parts | ../x, a/b, a\\b, empty and .. raise ValueError; nothing is written |
| 1.1152 | Files leave with their area | remove_file deletes one file; drop() deletes the area's directory; a write in progress when its area is dropped is refused as gone and leaves no file; the drop removes the folder the area made, creates nothing, and cannot raise |
| 1.1153 | Start-up sweep removes dead processes' directories | a folder whose `.alive` lock is held stays although the heartbeat says dead; an old dead one is removed; live, fresh and own stay |
| 1.1154 | One warning for several backend processes | none with 1 worker; one naming 5 backend processes and the reload with 5; an unreadable count is no warning and no failure |

**Scenario range:** 1.1148 – 1.1154. **Test file:** `lex/test_project/tests/init/test_1ff_ui_workspace_files.py`. **Type:** U. **Status:** ✅ Complete (2026-11-28). Batch: [1ff](batches.md).

### 1fg. ui.download(file=): a staged file streamed to its owner only; 404 for anyone else, an expired link or a dropped area ✅

**What it tests:** `ui.download(file=handle)` sends the browser a link to `/_lex/ui/files/<id>`; the route streams the staged file to the area's person only, as an attachment with `Cache-Control: no-store`, for at most 15 minutes and while the area lives.

**Why a regression matters:** One person's export is handed to another, stays reachable after sign-out, a 404 reveals that the file exists, or a large file is loaded whole into the server's memory.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1155 | The owner gets the bytes, streamed, as an attachment | 200, the bytes, Content-Disposition attachment with the name, Cache-Control no-store |
| 1.1156 | Anyone else gets 404 with an empty body | another person and an anonymous request: 404, empty body, no-store |
| 1.1157 | Expired, unknown and dropped links 404 | past 15 minutes, an id never issued, and a link of an area dropped at sign-out each 404; the dropped area's links are forgotten |
| 1.1158 | ui.download(file=handle) from a handler | one download whose url holds the FILES_PREFIX link and whose filename is the staged name; the link serves its owner |
| 1.1159 | ui.download takes one form | a name instead of a handle raises TypeError; file= with url= raises ValueError; file= with filename= raises ValueError |

**Scenario range:** 1.1155 – 1.1159. **Test file:** `lex/test_project/tests/init/test_1fg_ui_workspace_downloads.py`. **Type:** E. **Status:** ✅ Complete (2026-11-28). Batch: [1fg](batches.md).

### 1fh. ui.Stopped: Stop raised into a job's body between units; caught, re-raised, never swallowed; no yield after it ✅

**What it tests:** once a job is stopped, its next `yield` or `self.progress(...)` raises `ui.Stopped` into the body. The body may catch it, record what it did not reach and return (a sentence becomes an info toast) or re-raise; either way the run ends stopped. `ui.Stopped` is a `GeneratorExit`, so `except Exception` does not swallow it; a body that yields again fails.

**Why a regression matters:** A job that writes in units loses track of what it did not write, a stop is swallowed and the job runs on, or a stopped job is shown as failed.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1160 | Caught and recorded | the body records how many units it did not reach (1-49), returns a sentence shown as an info toast; the run is not running and not failed |
| 1.1161 | Re-raised, and not swallowed by `except Exception` | re-raising ends the run stopped, not failed; a body catching Exception never sees the stop; ui.Stopped subclasses GeneratorExit |
| 1.1162 | No yield after the stop | a body that yields again fails with "Something went wrong" and a reference; the log says it went on after it was stopped |
| 1.1163 | self.progress raises ui.Stopped | a plain body reporting through self.progress catches ui.Stopped, records the step, returns a sentence shown as an info toast; not failed |

**Scenario range:** 1.1160 – 1.1163. **Test file:** `lex/test_project/tests/init/test_1fh_ui_job_stopped.py`. **Type:** U. **Status:** ✅ Complete (2026-11-28). Batch: [1fh](batches.md).

### 1fi. @ui.job(workspace=, claim=, one_at_a_time=, wait=): the area pinned while it runs; claims refused in the job's words; bad combinations stop start-up ✅

**What it tests:** `@ui.job(workspace=WS)` pins the job's area while it runs, so sign-out drops it only after the run. `claim=` takes that claim in the area at each start: jobs naming the same claim exclude each other, in the tab or with `one_at_a_time="user"` across the person's tabs. A start waits up to `wait=` seconds, then is refused in words naming the running job. `claim=` without `workspace=`, a bad `one_at_a_time=` or `wait=` stop start-up.

**Why a regression matters:** A write job loses its working data mid-run, a read pass runs beside the write over the same data, the person is told nothing useful about why a press did nothing, or a claim stays taken and every later start is refused.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1164 | Pinned while it runs | sign-out mid-run leaves the job's area and its values in place; the body's self.workspace(TOOL) is that pinned area, its read and write succeed and the run does not fail; the area is dropped when the run ends |
| 1.1165 | A shared claim is refused in the job's words | a read job naming the write's claim is refused "Send the plan is running in this tab. Try again when it has finished." and does not run; the refused start let go of its pin, and nothing pins the area after the end |
| 1.1166 | one_at_a_time="user" spans tabs | the same job pressed in the person's second tab is refused "... is running in another of your tabs" |
| 1.1167 | wait= waits; the claim is released | a start with wait=2 runs once the write ends; afterwards the claim is free; a failing body also releases its pin and claim |
| 1.1168 | Bad combinations stop start-up | claim= without workspace=, one_at_a_time="all", wait=-1 and a workspace= that is not a ui.workspace each raise, naming the option; a workspace= or confirm= job whose qualified name another module's job already has raises ValueError naming both modules, the same module again is allowed |

**Scenario range:** 1.1164 – 1.1168. **Test file:** `lex/test_project/tests/init/test_1fi_ui_job_workspace_claims.py`. **Type:** U. **Status:** ✅ Complete (2026-11-28). Batch: [1fi](batches.md).

### 1fj. @ui.job outcomes: done, failed, stopped and interrupted recorded in the area, shown by ui.outcome without being stored, handed to on_end ✅

**What it tests:** A `@ui.job(workspace=)` run that started records how it ended in its area: done (the returned toast's words), failed (the words the person was shown, with the incident reference) or stopped (the body's sentence), with the time in UTC. `ui.outcome(Job)` shows the latest through `OutcomeView`, a `data.RowsNotStored` state, so the message is never stored with the state and is read again after a reconnect. `on_end=` runs after each recorded end with the ending as a dict. A run cut short by a server restart shows "This run was interrupted when the server restarted."; on_end does not run for it. `ui.outcome` of a job without `workspace=` stops start-up.

**Why a regression matters:** The person coming back to a long write cannot tell how it ended, a personal message lands in Redis, the tool's follow-up never runs, or a restart leaves the page silent about a run that never finished.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1169 | A done run is recorded with its message | status "done", the returned toast's words "All 12 units sent.", no reference, ended in UTC |
| 1.1170 | A failed run keeps its reference; a refusal its own words | an error: status "failed", the message the person was shown, with the incident reference inside it; a ui.Refuse in the body: "failed", "Nothing to send.", no reference |
| 1.1171 | on_end runs after each end | on_end="after" gets a dict (status, message, reference, ended in UTC) after a done and a failed end, in order; a claim= job's on_end runs once the run is wound up (not running, claim free); a state whose job's on_end names no @ui.action of it is refused at class creation with a TypeError naming the job and the name |
| 1.1172 | ui.outcome's state reads it and never stores it | OutcomeView.load shows the ending's message and status; the pickled state does not contain the message; restore after a reconnect reads it again |
| 1.1173 | A stopped run keeps the body's words | a body catching ui.Stopped and returning "Stopped. The rest was not sent." is recorded "stopped" with those words; on_end gets one "stopped" entry; the job is neither failed nor running |
| 1.1174 | The restart notice | runs.sweep of a gone boot records "This run was interrupted when the server restarted." for the workspace job only; OutcomeView shows it as "interrupted"; on_end does not run; the next start clears the notice |
| 1.1175 | ui.outcome needs workspace= | ui.outcome of a job without workspace= raises a TypeError naming workspace= and ui.failed/ui.running; ui.outcome of a workspace job builds inside a section; on_end=print raises a TypeError naming @ui.action |

**Scenario range:** 1.1169 – 1.1175. **Test file:** `lex/test_project/tests/init/test_1fj_ui_job_outcome.py`. **Type:** U. **Status:** ✅ Complete (2026-11-28). Batch: [1fj](batches.md).

### 1fk. @ui.job(confirm=ui.review(...)): facts from the server, boxes and word checked there, a one-time key spent once; nothing runs without it ✅

**What it tests:** `@ui.job(confirm=ui.review(title, summary="_method", acknowledge=[...], type_word=..., snapshot=...))`. Every button of the job opens a review: the summary runs on the server as the person and its facts reach the browser through `ReviewView`, a `data.RowsNotStored` state. Opening issues a one-time key bound to the tab, the person, the job and its arguments, valid 15 minutes or until cancelled; Confirm arms it only when the server finds every box ticked and the word typed; the job checks it before it takes anything and spends it as the run starts, so a start refused as busy keeps it. A second start with the spent key is ignored; a stale, foreign, made-up or missing key is refused "This review is no longer current. Open it again.". With `snapshot=True` the summary's value waits in the job's area and the body receives it as `reviewed=`.

**Why a regression matters:** A write to another system runs twice from one review, runs from a forged or stale key or with no review at all, or runs something other than what the person was shown.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1176 | The review's facts come from the server | opening the review runs the summary as the person (in her area) and shows facts [("Plan","P-7"),("Units","3")], one box, the word SEND; not ready until both; the facts are left out of the stored state; a failing summary is a toast and its dialog stays closed |
| 1.1177 | Confirm runs once, with what was reviewed | the box, SEND, Confirm: the job runs once with reviewed={"plan": "P-7", "units": [1, 2, 3]}; the dialog closes; the snapshot held in the area under the key is gone; an int-hinted job reviewed with "7" runs once with 7 |
| 1.1178 | The server checks the box and the word | Confirm with no tick, then with "send": nothing runs and the review stays open; the box and SEND then run it once |
| 1.1179 | A second press with the spent key is ignored | a Confirm refused as busy (another holder of the claim) runs nothing and ends the review: its snapshot leaves the area and its key is then refused as no longer current; a new review runs the job once; a second queued Confirm and the job's event sent twice with the spent ui_review key run nothing, show no toast or failure, leave nothing running and the claim free |
| 1.1180 | Stale, another person's and made-up keys are refused | a key 15 minutes and a second old, a key armed for bob on anna's tab and "made-up", each sent straight to the server: nothing runs; ui_failed is "This review is no longer current. Open it again."; Confirm on the late review says so and closes it |
| 1.1181 | No key, no run | the job's event with no ui_review, with a forged reviewed=, and with a key armed for other arguments is refused in the same words; nothing runs; the claim is free |
| 1.1182 | Cancelling ends the key | after cancel the key cannot be armed or spent, the job sent with it is refused, the snapshot left the area, Confirm runs nothing; a review cancelled while its slow summary runs never opens, and its key and snapshot are gone |
| 1.1183 | Bad combinations stop start-up; the button opens the review | snapshot=True without workspace= or on a body without reviewed, a handler as summary=, and confirm="Send it?" on the job raise TypeErrors naming workspace=, reviewed=, the method's name and ui.review; a button confirm= on a reviewed job is a PageError naming the button and ui.review; a danger button without confirm= builds, opens ReviewView.open with its dialog id, Confirm bound to ready, and never sends the job itself |

**Scenario range:** 1.1176 – 1.1183. **Test file:** `lex/test_project/tests/init/test_1fk_ui_job_review.py`. **Type:** U. **Status:** ✅ Complete (2026-11-28). Batch: [1fk](batches.md).

### 1fl. ui.workspace against a real server: a 300 MB download under 50 MB memory growth; a reload re-attaches to a running job ✅

**What it tests:** a staged file's link served by lex-app's own ASGI layer under uvicorn, in a process of its own, sends 300 MB over a real socket while that process's resident memory grows less than 50 MB; and a reload while a workspace job runs (the same tab token hydrating again on a new socket, the page's opener again -- simulated without a browser) still shows the job running with its progress and its Stop, which ends it stopped, and `ui.outcome`'s view then shows "stopped" with the job's words.

**Why a regression matters:** A large export read whole into memory takes the server down under a few people's downloads; a reload that loses a running job leaves a person unable to see or stop a write to another system.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1184 | A 300 MB staged file downloads with less than 50 MB of server memory growth | 300 MB staged from 1 MB chunks in the server process; an anonymous request gets 404 and an empty body; anna's download is 200 with 300 * 1024 * 1024 bytes read in 1 MB chunks; peak VmRSS minus VmRSS before the download < 50 MB |
| 1.1185 | A reload while a job runs shows its progress and its Stop, then its outcome | once "Step 2" shows, the tab reloads (same token, new socket, hydrate and ui_open again): the job is still in ui_running, its progress not below what was shown and its "Step N" message kept, not failed; ui_cancel stops it: not running, not failed; OutcomeView.load shows status "stopped" with the job's words |

**Scenario range:** 1.1184 – 1.1185. **Test file:** `lex/test_project/tests/init/test_1fl_ui_workspace_real_server.py`. **Type:** E / U. **Status:** ✅ Complete (2026-11-28). Batch: [1fl](batches.md).

### 1fm. A lex.ui page drops what it showed when the tab opens another page; shared, kept and job-held states stay ✅

**What it tests:** when a tab opens another page, the states the left page's parts used -- its loads, its tables' rows handlers, raw Reflex in a custom block -- go back to their defaults, after the page's `on_leave` action; a state the next page shows, `keep=True` pages and states, kept private values and fields a load keeps stay; a state with a running job is reset at the job's end if the tab is still elsewhere; a reload, a reconnect and the same route again are no leave; a raw page is an open and drops nothing; a workspace area is untouched.

**Why a regression matters:** Personal data stays in the stored state for its idle lifetime after the person moved on, or a state the next page shows, a kept draft or a running job's state is wiped under the person.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1186 | A leave resets what the left page showed | after the funds page's load, a raw counter press and changed rows-handler fields, opening the calm page leaves FundsView's field, list and backend field at their defaults, its private value empty, the raw counter 0 and the rows handler's state empty; a field the load keeps stays |
| 1.1187 | A state the next page shows stays | Shared.region stays "North" on the regions page that shows it; FundsView is reset |
| 1.1188 | keep=True on a page, a state class, a private field | the keep=True page's DraftView, the keep=True KeptSums and the ui.private(keep=True) value stay; keep= that is not True or False is refused on the class and the page |
| 1.1189 | A running job delays the reset | Sender keeps sent=1 while its job runs after the leave and is reset (0) at the job's end; when the tab came back first, the end leaves sent=2 |
| 1.1190 | on_leave runs once, before the reset | tidy runs once and sees "North Fund"; leaving a page without on_leave runs nothing; a load, a job, a lambda and a name are refused as on_leave= |
| 1.1191 | A reload, a reconnect or the same page is no leave | the raw counter keeps 1 over a new socket and on the same route again; on_leave never ran |
| 1.1192 | Coming back loads again | FundsView.name is "" after the leave and "North Fund" after opening the funds page again |
| 1.1193 | A raw lex_page is an open; a workspace area stays | opening the raw page resets the funds page's own raw counter but keeps FundsView, which the raw page shows; leaving the raw page resets nothing; the tool's area still holds the plan |

**Scenario range:** 1.1186 – 1.1193. **Test file:** `lex/test_project/tests/init/test_1fm_ui_leave.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1fm](batches.md).

### 1fn. A load or table still reading after slow_after says so, with Try again; a failure in place has Try again ✅

**What it tests:** a load still running after its page's or section's `slow_after` is marked slow and its part says "This is taking longer than usual." with Try again; Try again starts that load only, over, and the older run's result is dropped; a section's failure shows its reference and Try again reruns it; on a dashboard Try again is the load itself; a table shows RFDS's deferred notice and its retry reads again.

**Why a regression matters:** A person waits at a skeleton with no word, a Try again restarts the whole page or lets an old run overwrite the new one's data, or a forged event starts a load the page does not have.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1194 | The slow notice comes after slow_after | no mark at 0.1 s; ui_slow["SlowReport.open"] true past 0.2 s; gone, and the page loaded, once the load finished |
| 1.1195 | Try again restarts only that load | ui_retry with the load's id starts run 2; run 2's "run 2" stays after run 1 finishes later; no slow mark left; the section's load ran once; ui_retry naming another page's load starts nothing |
| 1.1196 | A failure in place has its reference and Try again | the section's failure is "Something went wrong. Reference: ..."; ui_retry clears it, the value is there and the load is loaded |
| 1.1197 | The built page says it and offers Try again | the page has the translated notice shown from ui_slow, Try again sending ui_retry with the page's and the section's load ids; on a dashboard Try again is the load; slow_after= 0, -1, "30", True are refused on the page and on the section |
| 1.1198 | A table says it and reads again | the table carries RFDS's deferred view with delayMs 12000 (section slow_after=12), the notice, Try again sending retry, keyed by retries; retry counts 1 and the rows handler is read again |

**Scenario range:** 1.1194 – 1.1198. **Test file:** `lex/test_project/tests/init/test_1fn_ui_load_slow_retry.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1fn](batches.md).

### 1fo. Feedback parts: status and message tones from state, ui.messages, ui.note, ui.help and help=, ui.stat(s) ✅

**What it tests:** `ui.status(value, tones=, words=)` picks tone and word per value on the rule a table's status column uses; `ui.message(tone=<state>)` shows the tone named, neutral otherwise; `ui.messages` shows one RFDS inline message per line; `ui.note` is RFDS's hint text; `ui.help` and `help=` are RFDS's toggletip; `ui.stat` is RFDS's KPI tile and stats in a row are one metrics bar.

**Why a regression matters:** A page shows a tone its value does not have, a raw code where a word was given, drops a notice line, or a "?" ends up in a menu where it cannot be seen.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1199 | A status takes its tone from the value | cases for open/late with info/warning and their translated words, neutral otherwise; the table's status column has the same cases; the fixed form is one lozenge; tone= with tones=, a tone outside the five and words that are no dict are refused |
| 1.1200 | A message takes its tone from the state | a case per tone with RFDS's inline message in it, neutral otherwise; a fixed "blue" is refused |
| 1.1201 | Messages show one notice per line | the state's list is repeated in the browser with each line's text and tone, nothing while empty; fixed lines are translated in order; bad lines and a non-list are refused |
| 1.1202 | A note and a help | the note is RFDS's field-hint text with its value; the help is a toggletip named Help; their signatures are sentence, visible, values |
| 1.1203 | help= beside a fact, a button, a section | each has a toggletip named About <label>; the section's in its heading row, the record section's at its top; a field's help= stays the hint line; a third action with help= is refused |
| 1.1204 | Key figures | a stat is RFDS's KPI tile with its help; ui.stats is one metrics bar of two named by its label; two stats in a section are one bar; seven are refused; kind="bool", currency= without money and a list of facts are refused |

**Scenario range:** 1.1199 – 1.1204. **Test file:** `lex/test_project/tests/init/test_1fo_ui_feedback_parts.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1fo](batches.md).

### 1fp. ui.NotFound in a load: lex-app's not-found page for that address; in place or a toast elsewhere ✅

**What it tests:** `raise ui.NotFound("...")` in a page's load sends the browser to the error page as kind "missing" with the sentence and the address, logged as no error; lex-app's sentence without one; in a section's load in place; in an action a warning toast; the error page draws lex-app's not-found notice.

**Why a regression matters:** A page about a record that is not there shows an error with an incident reference, or projects keep sending the browser to /404 by hand.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1205 | A page load that finds nothing shows the not-found page | ui_error is kind missing, the sentence, path /t1fp/reports/7; the browser goes to /ui-error; the outcome is missing with no reference |
| 1.1206 | Elsewhere it is said in place or as a toast | ui.NotFound() says "This does not exist, or no longer does."; an optional load's sentence is its failure in place and nothing redirects; an action's is a warning toast; ui.NotFound is a ui.Refuse |
| 1.1207 | The error page draws lex-app's not-found page | "Page not found", the not-found notice and Overview, the stored message, and "Try again" for errors |

**Scenario range:** 1.1205 – 1.1207. **Test file:** `lex/test_project/tests/init/test_1fp_ui_not_found.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1fp](batches.md).

### 1fq. The leave reset, as reviewed: browser-stored fields and states the project does not own stay, raw pages are learned on first open, leaves reset in order, a late load is dropped ✅

**What it tests:** the review's rulings on the leave reset: fields the browser stores are never reset; a raw state is
reset only when the project defines it and never when given to `ui.keep`; a raw `lex_page` is learned from its function
the first time a tab opens it, and a page that cannot be learned makes its leave reset nothing; each leave is numbered
and reset by its own `ui_left`, after its own `on_leave`, also when two pages open before the first reset; a load
still running for a reset state is dropped when it ends.

**Why a regression matters:** A user's stored preference is overwritten, a library's state is wiped, what the next
page shows is reset, a left page keeps its data in the stored state, or a late load brings it back.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1208 | A leave never touches what the browser stores | Prefs.theme (local storage), panel (session storage) and seen (cookie) keep light, narrow, yes; note is reset |
| 1.1209 | A raw page that cannot be learned resets nothing | a lex_page whose function raises, never compiled: opening it from page A resets nothing of A, A's on_leave ran once, the failure is logged once at debug |
| 1.1210 | Two navigations before the first reset | B and C opened back to back: A's on_leave saw a-words and B's saw b-words, once each, before their resets; AView and BView reset, CView kept |
| 1.1211 | ui.keep and states the project does not own | @ui.keep Pinned, ui.keep(Remembered) and a site-packages LibCounter keep 4; the project's ProjectRaw is reset; ui.keep of a string, an object or a number is refused |
| 1.1212 | A load still running does not write after the reset | Mounted.open started on mount, the tab opens C, the load then ends with "late": Mounted.value stays "" |

**Scenario range:** 1.1208 – 1.1212. **Test file:** `lex/test_project/tests/init/test_1fq_ui_leave_review_fixes.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1fq](batches.md).

### 1fr. ui.dialog and ui.button(opens=): a dialog declared once, checked on the server before it opens, its submit checked as a form's ✅

**What it tests:** a dialog declared with ui.dialog is drawn once beside the page and opened by `ui.button(opens=)`; its check action runs on the server first and may refuse; its fields are checked as a form's and its submit receives the button's values then `values`; a refusal stays in the dialog; success closes it.

**Why a regression matters:** A dialog opens on a record the check refused, on another row's values, lets a value reach the submit unchecked, or closes on a refusal.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1213 | A declared dialog is drawn once and opened by its button | RFDS dialog titled, the note, the field, Save and Cancel; the form sends the row's value then the form; the field reset on mount; an information dialog has one Close; one dialog per button as written |
| 1.1214 | The check runs on the server before the dialog opens | row 2: check ran with 2, deadline 2026-12-02, open; row 9: the refusal is a toast, closed, ui.failed holds it; an unknown id opens nothing |
| 1.1215 | The submit is checked as a form and closes on success | empty: field message, still open; refused: in the dialog, still open; good: saved key and date, closed; a job's dialog closes when it starts |
| 1.1216 | A dialog declared wrongly is refused with what to write | no title, fields without submit, submit without fields, a job as check, opens= with to=/confirm=, opens= of something else, a button in the body, a submit without values |
| 1.1217 | In a page header menu the entry opens the same dialog | two dialog ids sent by the record's menu entries; two dialogs beside the page |

**Scenario range:** 1.1213 – 1.1217. **Test file:** `lex/test_project/tests/init/test_1fr_ui_dialog.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1fr](batches.md).

### 1fs. ui.confirm: a button's question with what will happen, "This cannot be undone." and ticks the server counts ✅

**What it tests:** `confirm=ui.confirm(...)` draws the body and the irreversible line in the danger tone; acknowledgements are a form whose ticks the server counts before it hands on the button's handler with the values held for the open dialog; a plain question is unchanged.

**Why a regression matters:** A handler runs with a box unticked, runs for a dialog that is not open, or a plain question changes.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1218 | The question shows what will happen and that it cannot be undone | the plain question as before; the note, "This cannot be undone." and the danger tone |
| 1.1219 | The ticks are counted on the server before the handler runs | one box: nothing deleted, open, the missing box's message; both: row 2 deleted once, closed; a confirm for a dialog not open runs nothing |
| 1.1220 | A confirm declared wrongly is refused | no question mark, "Are you sure?", empty acknowledgement, irreversible not a bool, a button in the body, acknowledge= with ask= |

**Scenario range:** 1.1218 – 1.1220. **Test file:** `lex/test_project/tests/init/test_1fs_ui_confirm.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1fs](batches.md).

### 1ft. A richer ui.review (value parts, a skipped fold, a note kept with the key) and ui.results, recorded with the outcome ✅

**What it tests:** a review summary shows facts first and then other value parts, a closed fold of skipped items and a note field; the note is checked on the server, kept with the key and handed to the job; `ui.results` opens a dialog after the run, never stored, and is recorded with the job's outcome.

**Why a regression matters:** The job receives a note the browser made up, runs without a required note, the summary's lines are stored with the state, or the result list is lost.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1221 | The summary shows any value parts and a skipped fold | facts Plan and Bank; items message, stat, note, message in order; skipped Invoice 3; none stored; the fold and the note field drawn |
| 1.1222 | The note is required and handed on from the key | empty: note_error, nothing sent; with the note: sent once with it; the job's straight event with a made-up note runs nothing; missing parameter and non-text note refused |
| 1.1223 | Results open a dialog and are recorded with the outcome | ResultsView open with title and items, not stored; ending done with the items; OutcomeView shows them; an action's results; a load's results fail; bad items refused |
| 1.1224 | lex-app's frame holds the results dialog once | one ResultsView dialog with its title and Close in lex_chrome |

**Scenario range:** 1.1221 – 1.1224. **Test file:** `lex/test_project/tests/init/test_1ft_ui_review_body_results.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1ft](batches.md).

### 1fu. exclusive=True: one operation at a time on a page, other presses refused and greyed with the reason, a working line after a second ✅

**What it tests:** while an exclusive run goes, any other action or job pressed on its page in the tab is refused with "Please wait: ... is running."; the mark turns to working after a second and is gone after the run; another page is not held; a page holding such a handler greys its other buttons with the reason.

**Why a regression matters:** A second write starts beside the first, another page is held, the page stays held after the run, or pages without an exclusive handler change.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1225 | Other presses are refused while it runs | ui_exclusive names Send the plan; Rename, Export and the Note dialog refused with the toast; nothing ran; after the run {} and Rename runs |
| 1.1226 | The working line comes after a second | working "" at once, "yes" after 1.3 s; an exclusive action holds then frees the page |
| 1.1227 | Another page of the tab is not held | on /other ui_exclusive {} and Rename runs; back on /plan the hold shows again |
| 1.1228 | The page greys its other buttons with the reason | the reason sentence, each button's key compared, the working line; none on a page without; bad exclusive= refused |

**Scenario range:** 1.1225 – 1.1228. **Test file:** `lex/test_project/tests/init/test_1fu_ui_exclusive.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1fu](batches.md).

### 1fv. ui.lines: success only is one toast; other lines wait in the page under the button's section, never stored, gone with the next run or visit ✅

**What it tests:** a handler's success-only lines are one toast; other lines are kept for `ui.lines_of` (never stored), dropped by the handler's next run and a new visit; a job may yield them; a load's are toasts; sections and pages place them for their buttons.

**Why a regression matters:** Lines are stored with the state, an old run's lines stay after a new run or visit, or a warning becomes a toast.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1229 | Lines that are all success are one toast | one success toast; nothing waits in the page |
| 1.1230 | Other lines wait in the page until the next run or visit | three lines (error as danger), no toast, not stored; gone after a quiet run and after a new visit |
| 1.1231 | A job yields lines and a load toasts them | the job's warning under its key; the load's line a warning toast |
| 1.1232 | Sections and pages place the lines of their buttons | a section shows its button's lines once at its top, not twice when placed by hand; a record's header both handlers'; none without buttons; bad arguments refused |

**Scenario range:** 1.1229 – 1.1232. **Test file:** `lex/test_project/tests/init/test_1fv_ui_lines.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1fv](batches.md).

### 1fw. latest=True: a new start stops the running run and discards it; only the newest writes ✅

**What it tests:** a newer start supersedes the running run, which stops at its next yield and writes nothing more (no fields, toast or outcome); the same values restart; a body that never yields is discarded at its end; without latest= a repeat is still ignored.

**Why a regression matters:** An older run's result overwrites the newer, is toasted or recorded, or a restart is ignored.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1233 | A newer run stops the older and only it writes | result b, one toast Found b, outcome done Found b, nothing running |
| 1.1234 | A restart with the same values is not ignored | two starts of a; quiet_search: result y, one toast Found y |
| 1.1235 | Without latest a repeat is still ignored | one run of plain; latest= not a bool refused |

**Scenario range:** 1.1233 – 1.1235. **Test file:** `lex/test_project/tests/init/test_1fw_ui_job_latest.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1fw](batches.md).

### 1fx. ui.toast(action=ui.button(...)): a toast's button runs a handler with its values, as the button would ✅

**What it tests:** a toast carries the button's words, handler and values; RFDS's toast sends the handler with them and stays 10 s; the handler's requires= holds for the press; a button that asks, opens or hides is refused.

**Why a regression matters:** The toast loses the handler or the row's value, an Undo asks first, or its press skips requires=.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1236 | The toast carries the handler with the row's value | (Undo, restore, (7,)); RFDS action with restore and 10000 ms; with the permission 7 restored, without it denied |
| 1.1237 | A toast button that cannot work is refused | a link, to=, confirm=, opens=, visible=; link= and action= together |

**Scenario range:** 1.1236 – 1.1237. **Test file:** `lex/test_project/tests/init/test_1fx_ui_toast_action.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1fx](batches.md).

### 1fy. ui.menu, ui.reveal and ui.section(hidden=True): a "More" menu and panels shown on demand, per visit ✅

**What it tests:** a menu is RFDS's menu button with an entry per button, link and reveal; a hidden section is drawn only while revealed, with a Close; a reveal scrolls to it; a new visit hides it; a menu in page actions or a row, and a hidden section on a record page, are refused.

**Why a regression matters:** A hidden panel shows before it is asked for, stays shown on the next visit, or an entry loses its handler or question.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1238 | A menu holds buttons, links and reveals | RFDS menu, trigger More, four entries: handler, question, link, ui_reveal; in actions= too; refused in page actions, in a row, with wrong items |
| 1.1239 | A hidden section shows when revealed and hides again | drawn while ui_revealed holds corrections, Close sends ui_conceal; reveal, conceal, new visit |
| 1.1240 | Hidden and reveal refuse what cannot work | a record's hidden section, a state title, collapsed=, an empty reveal refused; a page's reveal sends ui_reveal |

**Scenario range:** 1.1238 – 1.1240. **Test file:** `lex/test_project/tests/init/test_1fy_ui_menu_reveal.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1fy](batches.md).

### 1fz. Family B as reviewed: guarded dialogs and confirmations run only by a one-time key, the page hold under load and per page, lines that survive storage or become toasts ✅

**What it tests:** a dialog with check= and a ui.confirm(acknowledge=) run their handler only by spending a key the server armed after checking again; the exclusive hold is checked again where it is taken and kept per page; a failing or stopped run frees it; inert latest= combinations are refused and the holder's repress is ignored; lines keep their keys stored and their text in memory, and become toasts where the page has no place for them.

**Why a regression matters:** A guarded write runs from an event sent straight or after its check stopped holding, two exclusive runs start, one page frees another's hold, a page stays held after a failure, or a handler's lines are lost.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1241 | A guarded handler runs only by its dialog's key | straight submit: nothing saved, the stale sentence; through the dialog: saved once; repeat ignored; check refusing when sent: nothing, closed; ui_ask opens no ui.dialog; Purge straight nothing, confirmed once, again nothing |
| 1.1242 | Two quick presses start one exclusive run | the job that waited for a claim past its first look is refused "Please wait: Second is running." |
| 1.1243 | Each page keeps its own hold | /b's run starts and ends; /a still held by first() and shown on /a |
| 1.1244 | Lines survive a stored round trip | keys stored without text; a clear after storage sends ui_lines without Say one, with Say two's |
| 1.1245 | Lines without a place are toasts | a row action's warning and info lines are two toasts, nothing in ui_lines; a calm action has its slot |
| 1.1246 | Inert combinations are refused and the holder is ignored | latest= with exclusive=, limit=1, claim= refused saying why; first(2) while first(1) holds: nothing |
| 1.1247 | The hold ends however the run ends | after a failing and a stopped exclusive run: no hold, none shown |

**Scenario range:** 1.1241 – 1.1247. **Test file:** `lex/test_project/tests/init/test_1fz_ui_actions_review_fixes.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1fz](batches.md).

### 1ga. Family B as re-reviewed: lines only where the page has a place for them, guarded handlers never shared, a used review refused late says to open it again ✅

**What it tests:** every page lex.ui builds is registered, parts without a route nowhere: lines go to the page only where it has a place for the handler, toasts anywhere else; a handler guarded by a dialog's check or a confirmation's ticks is refused for any other use when declared, whatever comes first; a reviewed job refused at its last check after its review was spent says to open the review again.

**Why a regression matters:** Lines land where nothing shows them, a plain button runs a guarded write, or a person is left with a used review and no word.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1248 | Lines go only to a page that has a place for them | on a row-action page and on a raw page: two toasts, ui_lines empty; on the page with the section: in ui_lines under the handler's key |
| 1.1249 | A guarded handler is never shared, whatever comes first | plain then dialog, dialog then button/form/ask=/toast action, two checks, ticks then plain, plain then ticks: each refused saying what to write; the same check or confirmation twice allowed |
| 1.1250 | A used review refused at the last check says to open it again | send never starts; "Please wait: Rebuild is running. Open the review again." |

**Scenario range:** 1.1248 – 1.1250. **Test file:** `lex/test_project/tests/init/test_1ga_ui_actions_second_review.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1ga](batches.md).

### 1gb. ui.field(kind="file"): a file sent in chunks into the person's workspace area, checked, handed to the handler ✅

**What it tests:** the field is a drop zone wired to the chunked upload; a dropped file is staged in the person's area, listed, handed to the handler and gone after; each problem is a sentence at the field and leaves nothing; Remove, a refusal and a missing file; a new visit, a gone visit and another person leave nothing; several files and the form's own workspace; misdeclarations refused.

**Why a regression matters:** An upload is written where anyone can fetch it, one person's file reaches another, a file left behind is kept, or a wrong file gets through.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1251 | The field is RFDS's drop zone sending chunks | accept map, size and count limits, chunked upload of State.ui_upload with the field id and the visit, progress bar, Remove, the server's message; lex.ui's own area or the form's workspace |
| 1.1252 | A dropped file is staged, listed and handed over | 202; listed with its size; nothing in Reflex's folder; under lex.ui's own name; the handler gets a StagedFile and reads its bytes; the field empties and the file is deleted after |
| 1.1253 | Each problem is a sentence at the field | wrong ending, too large, empty, refused by check (large and small), two files for one: each message, nothing listed or kept |
| 1.1254 | Remove, a refusal, a missing file | "Choose a file."; a refusal keeps the file listed and on disk; Remove deletes it |
| 1.1255 | A visit and a person own an upload | a new visit, a drop for an earlier visit, a drop ending after the page was opened again, another person on the tab: nothing listed, nothing on disk, nothing sent |
| 1.1256 | Several files, the form's own workspace | two taken, a third refused; the handler gets a list; the files stay in the tool's area |
| 1.1257 | A file field declared wrongly is refused | no accept=, options=, value=, accept= on text, a one-argument check, max_files=0, workspace= not a ui.workspace |

**Scenario range:** 1.1251 – 1.1257. **Test file:** `lex/test_project/tests/init/test_1gb_ui_file_field.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1gb](batches.md).

### 1gc. ui.preview and the preview route: a staged PDF or image inline, to its owner only ✅

**What it tests:** the route serves PDFs and images inline to the owner only, never HTML or SVG, nothing after the area went; ui.preview draws a frame or a picture from the state's staged file.

**Why a regression matters:** One person's file is shown to another, a file is served after its area went, or a planted HTML file runs inline.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1258 | Inline to the owner only | PDF and PNG inline with nosniff and no-store; HTML and SVG 404; another person, nobody, an unknown or dropped area: the same empty 404 |
| 1.1259 | ui.preview draws the state's file | backend origin, the route, area and stored name; iframe for a PDF, img for an image; a plain value refused |

**Scenario range:** 1.1258 – 1.1259. **Test file:** `lex/test_project/tests/init/test_1gc_ui_preview.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1gc](batches.md).

### 1gd. ui.repeat: rows the user adds and removes, checked per row, a list of dicts ✅

**What it tests:** rows drawn up to max= and shown by the browser's list with Add, Remove and grow; the handler gets typed dicts, empty rows skipped, messages at the row's field, min and max counted; misdeclarations refused.

**Why a regression matters:** A row is dropped, a removed row is kept, an empty row is checked, or more rows than allowed are taken.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1260 | Rows drawn, shown by the browser | three rows named key.row.field with their messages; a hidden row disabled; Add stops at max; Remove above min; grow |
| 1.1261 | A list of dicts checked per row | two typed dicts; Enter a value. at holders.2.holder; Fill in at least one row.; At most 3 rows.; a wizard keeps the rows' step |
| 1.1262 | Rows declared wrongly are refused | no fields, a file, two keys alike, min above max, max above 50, a private key |

**Scenario range:** 1.1260 – 1.1262. **Test file:** `lex/test_project/tests/init/test_1gd_ui_repeat.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1gd](batches.md).

### 1ge. visible_when= and a searched choice narrowed by the form's values ✅

**What it tests:** a dependent field shown and enabled by the held value; the server drops a hidden value and does not require it; a rows handler gets the form's values, checked; misdeclarations refused.

**Why a regression matters:** A hidden field is asked as required, its value gets through, or a choice offers what another field ruled out.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1263 | Shown by the value the browser holds | a fieldset per dependent field, the values named, disabled while hidden |
| 1.1264 | The server drops a hidden field | hidden values empty and not required; shown ones required |
| 1.1265 | A searched choice narrowed by the form | south's cities, none for a value the form refuses; values sent with each search; a change searches again |
| 1.1266 | A dependency declared wrongly is refused | a later field, a text field, itself, not a pair, a rows handler with other arguments |

**Scenario range:** 1.1263 – 1.1266. **Test file:** `lex/test_project/tests/init/test_1ge_ui_field_depends.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1ge](batches.md).

### 1gf. allow_new=True: a choice that keeps what the user typed, with its mark ✅

**What it tests:** fixed and searched choices hand {value, new}; RFDS's combobox offers the typed text; misdeclarations refused.

**Why a regression matters:** A typed name is taken for an option, an option for a new value, or a new value is refused.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1267 | An option or what was typed, marked | goods/False; Rental cars/True; 7/False; Gamma/True; 8 typed/True; combobox with Use; company__new |
| 1.1268 | allow_new where it cannot work is refused | text, several choices, not a bool |

**Scenario range:** 1.1267 – 1.1268. **Test file:** `lex/test_project/tests/init/test_1gf_ui_allow_new.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1gf](batches.md).

### 1gg. ui.form(guard=True) and dates: leaving unsent input asks first; a day and a time arrive typed ✅

**What it tests:** RFDS's guard on the form's id with lex.ui's words, snapshot again when sent and per visit; none without guard=; dates typed.

**Why a regression matters:** A form asks on every leave, never asks, or keeps asking after it was sent; a date arrives untyped.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1269 | guard=True draws RFDS's guard | RfdsUnsavedChangesGuard, form id, Leave without sending?, Keep editing, Leave, ui_running and ui_visit; none on a plain form; guard= a bool |
| 1.1270 | Dates arrive typed | RFDS date input and datetime-local; date and aware datetime; Enter a date. |

**Scenario range:** 1.1269 – 1.1270. **Test file:** `lex/test_project/tests/init/test_1gg_ui_form_guard_dates.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1gg](batches.md).

### 1gh. ui.steps, ui.step(body=), ui.next_bar: a process on one page, the open step in the address, locked steps refused ✅

**What it tests:** the stepper with marks, one body, reasons and the sticky bar; ?step= opens a step on the server, a locked one is refused and put back, a step change is not a visit; the address helpers; misdeclarations refused.

**Why a regression matters:** A locked step opens from a link or a click, a reload loses the step, every step starts the page over, or a wizard's and a page's steps mix.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1271 | Steps, marks, one body, the bar | stepper, ui_step_open, ui_steps per route, locked and done marks, bodies by id, reasons, sticky bar with the sentence and Continue |
| 1.1272 | The address opens a step on the server | locked link and click refused with the reason and the address put back; opened once chosen; unknown kept; the same visit |
| 1.1273 | Only the step parameter moves | only_moved and address keep other parameters |
| 1.1274 | Steps declared wrongly are refused | fields and body, neither, a wizard step with done=, one step, two titles, a wizard step in ui.steps, done= not a state value, no address, a second ui.steps, a page step in a form |

**Scenario range:** 1.1271 – 1.1274. **Test file:** `lex/test_project/tests/init/test_1gh_ui_page_steps.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1gh](batches.md).

### 1gi. Family D as reviewed: a drop all or nothing on its own page for whom its handler lets in, a step opened by its address and its handlers gated, reviewed jobs told apart by module ✅

**What it tests:** a cut drop leaves nothing; a drop only on its page and for whom its handler lets in; a click asks for the address only; a locked step's handler refused on the server; two modules' reviewed jobs apart; the minors.

**Why a regression matters:** A half upload is kept, a file is taken for a page the person is not on or a handler they may not run, a locked step opens or its handler runs, or one module's review starts another module's job.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1275 | A drop the browser abandons leaves nothing | two files, cut while the second arrives: nothing listed, no file in the area, nothing on disk |
| 1.1276 | A drop only on its page, for whom its handler lets in | another page's field: nothing; bob refused with the rule's sentence; anna taken |
| 1.1277 | A click on a step asks for the address only | the step stays until the address arrives, then opens |
| 1.1278 | A locked step's handler is refused on the server | approve refused with the reason, runs once the plan is chosen |
| 1.1279 | Reviewed jobs told apart by module | each confirm starts its own job; the twin's key never starts this one |
| 1.1280 | A drop dirties the guard; a running job keeps its file | hidden ids, ui_sent snapshot, zone disabled while running; the file survives a new visit and goes after the job |
| 1.1281 | The minors | guard props, check compared by name, rows past max not read, options None is new, preview sandboxed |

**Scenario range:** 1.1275 – 1.1281. **Test file:** `lex/test_project/tests/init/test_1gi_ui_forms_review_fixes.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1gi](batches.md).

### 1gj. Family D as re-reviewed: every holding step counts for the gate and a lockable step's handler lives in its steps, PDFs unsandboxed, handed-over files cleaned up, a job form sent when accepted ✅

**What it tests:** a handler in an open and a locked step runs; shared placements refused at build in either order; preview headers per kind; a handed-over file no field holds goes at the run's end; a job form counts as sent when accepted.

**Why a regression matters:** An open step's handler is refused, a locked step's handler is reached from elsewhere, the PDF preview breaks, a handed-over file leaks, or the guard asks once a job runs.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1282 | Any open holding step lets the handler run; no sharing | note_it runs, locked_only refused with the reason; another page, the bar, a page first: refused |
| 1.1283 | Preview headers per kind | both inline, typed, nosniff, no-store; PNG sandboxed, PDF not |
| 1.1284 | A handed-over file not held any more goes | a refusal keeps it; after a new visit during the run, deleted at its end |
| 1.1285 | A job form sent when accepted | ui_sent 1 while go_on_job runs; 0 for stop_on_leave |

**Scenario range:** 1.1282 – 1.1285. **Test file:** `lex/test_project/tests/init/test_1gj_ui_forms_second_review.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1gj](batches.md).

### 1gk. Family D follow-ups: a job form sent once its run is marked running, a rebuilt page records its steps anew ✅

**What it tests:** a guarded job form refused late (after its values passed) stays unsent; a page compiled again forgets its old steps and handler places.

**Why a regression matters:** A refused job's form counts as sent and the guard stops asking, or a rebuilt page is refused or gated by places it no longer has.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1286 | A late-refused job form stays unsent | send_form refused by the late exclusive check after the claim; never runs; ui_sent 0 |
| 1.1287 | A page built again records its steps anew | second compile not refused; new steps recorded; the moved handler no longer gated and runs |

**Scenario range:** 1.1286 – 1.1287. **Test file:** `lex/test_project/tests/init/test_1gk_ui_forms_follow_ups.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1gk](batches.md).

### 1gl. ui.column(digits=, label=<state>), ui.table(total_row=, sticky_header=): column details ✅

**What it tests:** decimals per column, a header from the state, the data's own total row read with the rows and never stored, a table that grows with the page.

**Why a regression matters:** A rate is rounded to RFDS's default, a header is frozen, the total is summed or stored in Redis, or an existing table changes.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1288 | digits= and a state label | RFDS spec digits 4; the header reads the state value; export header from the field; wrong uses refused |
| 1.1289 | The data's own total row | RFDS total row from the handler; read once with the rows; not pickled; two rows an error; misuses refused |
| 1.1290 | sticky_header=False | default sticky in 70vh; False drops both; a non-bool refused |

**Scenario range:** 1.1288 – 1.1290. **Test file:** `lex/test_project/tests/init/test_1gl_ui_table_column_details.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1gl](batches.md).

### 1gm. ui.table(select=, select_if=, actions=[ui.button(..., needs=)]): ticked rows acted on, keys checked on the server ✅

**What it tests:** a tick column and a toolbar whose actions say why they wait; the handler given ticked keys checked against the rows now; refusals; ticks per visit; misdeclarations.

**Why a regression matters:** A handler trusts the browser's keys, runs with nothing ticked, ticks survive a new visit, or a table without select= changes.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1291 | The tick column and the toolbar | RFDS ticks on the table state; select_if greys; reasons from the count; the token, never a key |
| 1.1292 | Ticked keys reach the handler | made-up and select_if rows never ticked; remind and the job get [1, 2]; the page tick likewise |
| 1.1293 | Refusals before the handler | nothing ticked, two for one, a straight call, a gone row: each refused; gone ticks dropped |
| 1.1294 | One means one; the ticks belong to the visit | one tick at a time; reopen and close clear |
| 1.1295 | Misdeclarations refused | needs without select, select_if alone, no keys parameter, outside a toolbar, model table, needs values |

**Scenario range:** 1.1291 – 1.1295. **Test file:** `lex/test_project/tests/init/test_1gm_ui_table_select.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1gm](batches.md).

### 1gn. ui.table(group_by=, group_actions=, more_after=): group rows on the server, a group's action checked ✅

**What it tests:** group rows with counts, opened, closed and shown in full per visit; a group action given a group the table holds.

**Why a regression matters:** A long group shows every row, the count is wrong, paging breaks, or a group action gets a made-up group.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1296 | Group rows drawn with their actions | toggle_group, show_all, aria-expanded, token|value, matching_rows count |
| 1.1297 | Groups open, close and show more | first two and Show 2 more; in full; closed; empty value a group; new visit resets |
| 1.1298 | A group action gets a held group | Contracts approved; made-up group and straight call refused; misdeclarations refused |

**Scenario range:** 1.1296 – 1.1298. **Test file:** `lex/test_project/tests/init/test_1gn_ui_table_groups.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1gn](batches.md).

### 1go. ui.table(expand=): parts over the row, or details read on the server for a checked key and never stored ✅

**What it tests:** RFDS's disclosure with lex.ui parts; details read for a held key, never stored, read again after the store; per page; errors in place.

**Why a regression matters:** Details are read for a made-up key, stored in Redis, kept open on another page, or lost after a reconnect.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1299 | Parts over the row | RFDS disclosure, the fact, its field sent, an unused field not; a wrong part refused |
| 1.1300 | Details from the server | asked for held keys only; item and amount; failure with a reference; not pickled; restored; closed; per page |
| 1.1301 | Misdeclared details refused | no key, no expand_columns, columns without expand, a number; key with search |

**Scenario range:** 1.1299 – 1.1301. **Test file:** `lex/test_project/tests/init/test_1go_ui_table_expand.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1go](batches.md).

### 1gp. ui.chips, ui.switch_filter, ui.table(remember="browser"): the rows handler's view, kept in the browser per table ✅

**What it tests:** chips with counts and a switch in the toolbar; the handler asked with the view; made-up values ignored; the view kept in the browser and checked on return.

**Why a regression matters:** The handler is asked without the choice, a made-up choice is accepted, the view is forgotten, or a tampered stored filter is trusted.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1302 | Chips and a switch above the table | RFDS chips with counts, set_chip, RFDS switch, the dropdown; no view refused |
| 1.1303 | The handler is asked for the view | all/off first, then mine, then closed on; made-up values ask nothing |
| 1.1304 | Remembered per table, checked on return | kept text; dropdown and chip come back; tampered entries dropped; stable name |

**Scenario range:** 1.1302 – 1.1304. **Test file:** `lex/test_project/tests/init/test_1gp_ui_table_chips_remember.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1gp](batches.md).

### 1gq. ui.cards, ui.toggle: RFDS cards over a server-paged state, a switch whose key is checked ✅

**What it tests:** a card per row under rx.foreach with heading, facts, status, actions and a switch; rows never stored; the toggle's key checked; misdeclarations.

**Why a regression matters:** Items are stored with the state, a key from the browser is trusted, or a fixed number of card slots is drawn.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1305 | Cards over a server-paged state | RFDS card per row, facts, status tone, Edit, switch with token|key; not pickled; a list page takes cards |
| 1.1306 | The switch gets a held key | set_enabled("2", True), cards read again; made-up key and straight call refused |
| 1.1307 | Misdeclared cards refused | no title, seven facts, wrong status, toggle handler, not ui.toggle, a model |

**Scenario range:** 1.1305 – 1.1307. **Test file:** `lex/test_project/tests/init/test_1gq_ui_cards.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1gq](batches.md).

### 1gr. Family C as reviewed: a failed read is a classified failure, a table's handler lives only in its table and is forgotten on a rebuild, kept filters named by the declaration and bound to the person ✅

**What it tests:** a failed read of a table's rows during its action; held handlers per route, forgotten on a rebuild, refused elsewhere at build; the kept filters' name and owner; confirm=/ask= on needs= buttons; view/key handlers only where given; another table's token; the guarded builder swap.

**Why a regression matters:** An exception escapes an action, a handler is refused at run time where it was placed, a person sees another's kept filters, or an RFDS upgrade draws tables wrongly unnoticed.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1308 | A failed read of the table's rows | act and act_later: error outcomes with references; nothing ran |
| 1.1309 | A rebuilt page forgets what its tables held | second compile not refused; the moved handler runs plainly |
| 1.1310 | A table's handler is used nowhere else | toolbar, group and card handlers placed elsewhere: refused, both orders |
| 1.1311 | The kept filters' name in every process | same name in a second process; no path, no class counter |
| 1.1312 | Kept filters bound to the person | bob's table opens unfiltered; anna's with kind a |
| 1.1313 | confirm= and ask= on a needs= button | keys, then values checked in place; the job's spinner keyed by its token |
| 1.1314 | view and key only where given | table, cards, searched field refused; ui.testing.rows(view=, key=) |
| 1.1315 | Another table's token | both refused; nothing ran |
| 1.1316 | RFDS's builder swapped only as read | a data_table without _Builder stops the build; put back; locked |

**Scenario range:** 1.1308 – 1.1316. **Test file:** `lex/test_project/tests/init/test_1gr_ui_tables_review_fixes.py`. **Type:** U. **Status:** ✅ Complete (2026-11-29). Batch: [1gr](batches.md).

### 1gs. Family C follow-ups: a re-entrant builder swap, the action's table hold named apart, kept filters bound by a keyed digest ✅

**What it tests:** a nested builder swap in one thread; an exclusive action a table holds; the kept filters' person digest keyed with the server's secret.

**Why a regression matters:** A compile hangs on a table inside a table, the page stays held after an exclusive table action, or anyone who knows a user id can make the digest that binds kept filters.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1317 | A nested swap in one thread | a select_if table built while its thread holds the swap finishes; builder put back |
| 1.1318 | An exclusive action a table holds | runs once with the ticked key; no hold and nothing running after |
| 1.1319 | Kept filters bound by a keyed digest | HMAC of the user id with SECRET_KEY; another secret differs; an old SHA-256 entry does not apply |

**Scenario range:** 1.1317 – 1.1319. **Test file:** `lex/test_project/tests/init/test_1gs_ui_tables_follow_ups.py`. **Type:** U. **Status:** ✅ Complete (2026-11-30). Batch: [1gs](batches.md).

### 1gt. @ui.queue and ui.queue_table: a function per row of a @ui.rows source, one at a time, each row's status kept outside the stored state, Stop, Retry ✅

**What it tests:** the queue's runs over the rows, each row's status and words, the statuses never stored and bound to the person, Stop then Continue, Retry one and all failed, one run per tab, the outcome with a workspace, the table as built and what is refused.

**Why a regression matters:** A queue stores personal rows, leaks an exception's text, runs twice at once, trusts the row the browser names, or loses the rows a stop did not reach.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1320 | Each row in order with its status | Done with words, Failed in words, Failed with a reference; counts; the end's toast |
| 1.1321 | Never stored, bound to the person | pickle without rows; restore reads again; another person's open is all Waiting |
| 1.1322 | Stop between rows, then Continue | the row in hand finishes, the rest Stopped; Continue runs only those |
| 1.1323 | Retry a failed row and every failed row | row:b.txt runs one; a done row refused; rest runs the failed |
| 1.1324 | One run per tab | presses while it runs are ignored; each row ran once |
| 1.1325 | The end as an outcome | workspace=: a done ending with the summary; ui.outcome accepted |
| 1.1326 | The table, and what is refused | rows Waiting on open; Start words, Stop, Retry, Continue; misdeclarations refused; a keyless row said with a reference |

**Scenario range:** 1.1320 – 1.1326. **Test file:** `lex/test_project/tests/init/test_1gt_ui_queue.py`. **Type:** U. **Status:** ✅ Complete (2026-11-30). Batch: [1gt](batches.md).

### 1gu. ui.section(live=), ui.table(live=) and ui.follow: a part read again while watched, Pause updates, the last data kept on a failure, a run followed from another tab ✅

**What it tests:** the live section's ticker and switch as built; a refresh without reset or skeleton; a failed refresh keeping the data, pause, Try again, a load that is not live; a live table's refresh, failure and pause; following a run in another tab, Stop, its end; nothing to follow, another person, ui.follow outside a load.

**Why a regression matters:** A live part flickers to a skeleton, resets the page's fields, blanks on a network blip, ignores the pause, or a page shows another person's run or a run that has ended.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1327 | A live section as built | setInterval 5000 ms gated on visibility and on screen; ui_refresh; the switch; misdeclarations refused |
| 1.1328 | A refresh keeps the page as it is | new value; the person's field kept; never shown as loading |
| 1.1329 | A failed refresh keeps the data; pause | last data and its reference; paused reads nothing; Try again reads; not-live load ignored; new visit unpaused |
| 1.1330 | A live table | rows read again; failure keeps rows with live_error; pause; Try again; model table refused; plain table unchanged |
| 1.1331 | Following a run in another tab | running with its progress here; Stop reaches it; at its end the mark goes and the load reads again |
| 1.1332 | Only the person's runs, only from a load | nothing to follow shows nothing; bob sees none; an action's ui.follow is an error; ui.follow of a load refused |

**Scenario range:** 1.1327 – 1.1332. **Test file:** `lex/test_project/tests/init/test_1gu_ui_live_and_follow.py`. **Type:** U. **Status:** ✅ Complete (2026-11-30). Batch: [1gu](batches.md).

### 1gv. ui.export: Prepare, progress, Download and Prepare again, from the job's outcome and the staged file ✅

**What it tests:** the card as built and what is refused; prepared then downloaded by its person only; a failure in words and Prepare again; a removed file or a gone area no longer offered.

**Why a regression matters:** A prepared file downloads by itself, a stale card offers a file that is gone, or a link serves another person's file.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1333 | The card as built | title, about, Prepare, Prepare again, Download with the job's key, Stop; plain job, action, empty title refused |
| 1.1334 | Prepared, then downloaded by its person | nothing sent at the end; ending done with name and size; not stored; anna gets the bytes, bob 404 |
| 1.1335 | A failure in words, then Prepare again | failed with the job's words and no file; then done with the file |
| 1.1336 | A file that has gone | removed: no file, Download refused in words; area dropped: no ending |

**Scenario range:** 1.1333 – 1.1336. **Test file:** `lex/test_project/tests/init/test_1gv_ui_export.py`. **Type:** U. **Status:** ✅ Complete (2026-11-30). Batch: [1gv](batches.md).

### 1gw. Family E as reviewed: piled refreshes stay refreshes, a visit starts clean, a queue hands on a few times a second, guarded per page, a broken run marks its rows ✅

**What it tests:** piled live ticks, a stranded refresh and follow across a visit, a fast queue's hand-ons, a queue table's requirements per page, a broken run's rows, a running entry kept and finished rows trimmed, the queue's refusals, another state's rows and a mixin queue, a fresh link per press, another person's run.

**Why a regression matters:** A live part blanks on a second tick, a page floods with updates, rows are read for a page that refuses the person, rows stay running forever, or one person sees another's run.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1337 | Two ticks queued are one refresh | one extra read; never shown as loading |
| 1.1338 | A visit starts clean | skeleton shown; no refresh or follow left; a followed run's marks gone and the left page reset (final review) |
| 1.1339 | A fast queue hands on a few times | at most 3 hand-ons for 50 rows; all done; a held row seen Running (final review) |
| 1.1340 | A queue table guarded per page | refused on the guarded page; read on the other |
| 1.1341 | A failed run leaves no row running | a wrong return fails its row only (final review); a broken run: done, failed, stopped, an error |
| 1.1342 | A running entry kept, a finished one trimmed | late put returns the run's entry; key and name only after |
| 1.1343 | What a queue refuses | 1,001 rows in words; two keys with a reference; job options; a second module |
| 1.1344 | Another state's rows and a mixin queue | Source's rows taken; MixedA.handle its own |
| 1.1345 | A fresh link per press | two Downloads, two links |
| 1.1346 | Another person's run is not followed | bob's tab follows nothing, marks nothing |

**Scenario range:** 1.1337 – 1.1346. **Test file:** `lex/test_project/tests/init/test_1gw_ui_long_work_review_fixes.py`. **Type:** U. **Status:** ✅ Complete (2026-11-30). Batch: [1gw](batches.md).

### 1gx. The final review, dialogs and reviews: a reviewed job only where its review opens, dialog ids the same in every process, a dialog sent twice runs once, a new visit closes a review ✅

**What it tests:** a reviewed job at each place that would run it straight, dialog ids and table state names across build orders and processes, a dialog sent twice, a review left open across visits.

**Why a regression matters:** A reviewed write runs unreviewed, another process opens the wrong dialog or none, a guarded write runs twice, or a review's key outlives the visit.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1347 | A reviewed job is refused where its review cannot open | dialog/form submit, toast action, toggle, group action refused when written; `needs=` at build; a page's button opens the review |
| 1.1348 | Dialog ids are the same in every process | two build orders and a second process give the same ids and table names; the dialog and the confirmation found by them |
| 1.1349 | A dialog sent twice runs once | saved once; of two keys armed for one call, one spend is ok, the next spent |
| 1.1350 | A new visit closes an open review | nothing asked, no facts, the key no longer live |

**Scenario range:** 1.1347 – 1.1350. **Test file:** `lex/test_project/tests/init/test_1gx_ui_final_review_dialogs.py`. **Type:** U. **Status:** ✅ Complete (2026-11-30). Batch: [1gx](batches.md).

### 1gy. The final review, long work and bookkeeping: a queue table asks first and retries only failed rows, a wrong row fails alone, bounded memory, a mixin queue on its own, a rebuilt part forgets, one busy wording ✅

**What it tests:** a queue table's question and Retry all failed, a wrong row return, review keys and queue entries bounded, a mixin queue alone, main() built again, the busy wording.

**Why a regression matters:** A queue runs unasked or reruns rows that did not fail, one row ends the run, memory grows without bound or a running queue is dropped, a rebuilt part is refused, or a busy job is worded three ways.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1351 | A queue table asks first and retries only failed rows | 4 questions; straight runs nothing, confirmed runs every row; only the failed row reruns; the queue's refusal points at the table |
| 1.1352 | Review keys bounded and found by tab | 5 of 8 kept, the oldest gone; a spend reads only the tab's keys |
| 1.1353 | Queue memory keeps running runs; a wrong row fails alone | the running entry kept; done, failed with a reference, done; 2 of 3 done, 1 failed |
| 1.1354 | A queue from a mixin works on its own | each state's rows under its own key, done in the mixin's words |
| 1.1355 | The main() dashboard built again forgets its last build | no refusal for the handler the table held; the old dialog unregistered; an embed under a reused name forgets nothing |
| 1.1356 | One wording for a busy job | limit 1 and 2, claims here and in another tab, exclusive refusal, greyed reason and working line |

**Scenario range:** 1.1351 – 1.1356. **Test file:** `lex/test_project/tests/init/test_1gy_ui_final_review_long_work.py`. **Type:** U. **Status:** ✅ Complete (2026-11-30). Batch: [1gy](batches.md).

### 1gz. Raw components open lex.ui's dialogs: ui.opens and ui.asks, placed beside the page, the server's rules a ui.button's ✅

**What it tests:** Raw components open lex.ui's dialogs: ui.opens and ui.asks, placed beside the page, the server's rules a ui.button's.

**Why a regression matters:** The dialog off the page, a raw event running a guarded handler, a guarded handler shared with a plain use, or a raw page's dialog missing in a production process.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1357 | A raw component opens lex.ui dialogs placed beside the page | 1 ui.dialog, 3 asks, 1 review event under the page's ids; the dialogs on the page; the same ids built again; the check refuses a locked entry |
| 1.1358 | The server rules are the button's | the dialog's submit, the ticked confirmation and the review run once; straight events for other values refused as no longer current |
| 1.1359 | A raw use counts as the button would | a guard after a plain raw use and a plain use after a raw guard refused; nothing to ask, no dialog, outside a page and a reviewed job given a question refused |
| 1.1360 | A raw page places and registers its dialogs wherever it is built | the dialog after the body, its id named for the page; the leave's learning build registers it again in a fresh process |

**Scenario range:** 1.1357 – 1.1360. **Test file:** `lex/test_project/tests/init/test_1gz_ui_raw_opens_asks.py`. **Type:** U. **Status:** ✅ Complete (2026-11-30). Batch: [1gz](batches.md).

### 1ha. ui.embed takes any part, with its dialogs, its working line, and in a lex_page a place for its lines and steps ✅

**What it tests:** ui.embed takes any part, with its dialogs, its working line, and in a lex_page a place for its lines and steps.

**Why a regression matters:** A part refused, its dialog dropped, lines with a place shown as toasts, or a step's address lost.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1361 | Every part embeds; page kinds and dialogs are refused | 12 parts become components; ui.record refused; ui.dialog refused pointing to ui.opens |
| 1.1362 | An embed places its dialogs and its working line | a button's and a menu entry's question inside; a form drawn; the working line only with an exclusive part |
| 1.1363 | Lines of an embedded section show in a raw lex_page | the raw page's address has the slot, elsewhere none; on the raw page the line is written for the page, elsewhere a toast |
| 1.1364 | Steps embedded in a raw page keep their step in its address | the steps known under the raw page's address; elsewhere refused naming a raw lex_page |

**Scenario range:** 1.1361 – 1.1364. **Test file:** `lex/test_project/tests/init/test_1ha_ui_embed_any_part.py`. **Type:** U. **Status:** ✅ Complete (2026-11-30). Batch: [1ha](batches.md).

### 1hb. Raw code reaches lex.ui's server pieces: ui.area_of, ui.area_for_request, ui.private.read ✅

**What it tests:** Raw code reaches lex.ui's server pieces: ui.area_of, ui.area_for_request, ui.private.read.

**Why a regression matters:** Another tab's or person's area reached, areas made for any request, or a private value read after it went.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1365 | A raw handler reaches the tab and person's area | the action sees the raw handler's folder; another tab and another person none; nobody signed in refused, no area made |
| 1.1366 | A block route reads the person's area named by the tab | anna's area by header and by ?lex_tab=; another person, nobody, no tab, no area: None; no area made; a dropped area gone |
| 1.1367 | A raw handler reads a private value | the report read; once gone refused in the field's words; a wrong name lists the private fields |

**Scenario range:** 1.1365 – 1.1367. **Test file:** `lex/test_project/tests/init/test_1hb_ui_server_pieces_from_raw.py`. **Type:** U. **Status:** ✅ Complete (2026-11-30). Batch: [1hb](batches.md).

### 1hc. Raw events handed on: from lex.ui handlers, ui.script, on_end= a raw handler, on_leave= with to ✅

**What it tests:** Raw events handed on: from lex.ui handlers, ui.script, on_end= a raw handler, on_leave= with to.

**Why a regression matters:** A raw event refused or out of order, a script's value lost, a raw follow-up refused, or on_leave without where the tab went.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1368 | A lex.ui handler hands on Reflex events in order | toast, clipboard, script, a raw state's handler in order; a job's redirect then its script; a number refused naming ui.script |
| 1.1369 | ui.script runs a script and hands its value on | one call_script event with the callback; empty code, a non-handler and a rows handler refused |
| 1.1370 | A job's end is followed by a raw handler | a raw @rx.event and a @ui.custom by name each get the outcome; a rows handler, a raw handler taking nothing and a missing name refused |
| 1.1371 | on_leave learns where the tab went | on_leave got the sibling's address with its query once; an action taking another value refused naming to |

**Scenario range:** 1.1368 – 1.1371. **Test file:** `lex/test_project/tests/init/test_1hc_ui_raw_events.py`. **Type:** U. **Status:** ✅ Complete (2026-11-30). Batch: [1hc](batches.md).

### 1hd. Group rows with cells, a second line and a tick; ui.column(hidden=) and visible= ✅

**What it tests:** Group rows with cells, a second line and a tick; ui.column(hidden=) and visible=.

**Why a regression matters:** A group summed over the page only, two currencies in one sum, a forbidden row ticked, or a hidden column shown.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1372 | A group row shows its own cells and a second line | cells and label drawn; 35.00 EUR, 3 rows, 2026-01-15 and the path from all rows; two currencies: no sum; five declarations refused |
| 1.1373 | A group tick ticks the group's rows on the server | two tickable rows ticked (all), one unticked (some), all, none; a made-up group nothing; cleared; tickable counts; no tick for select=one |
| 1.1374 | A column starts hidden or follows a switch | the default list without the hidden column; the switched column filtered by the flag; a table without them as before; five refusals |

**Scenario range:** 1.1372 – 1.1374. **Test file:** `lex/test_project/tests/init/test_1hd_ui_group_cells_columns.py`. **Type:** U. **Status:** ✅ Complete (2026-11-30). Batch: [1hd](batches.md).

### 1he. Family F fix round: raw pages learned in every process, opt-in group tick, small rulings ✅

These tests fail when a raw page's guard, step gate or table hold is open until a tab opens that page, a page that cannot be built lets what it held run, a grouped multi-select table gets an unasked tick, a group's sum covers the page, a group tick passes the cap, on_leave runs without the address, or a function's key follows its file's path.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1375 | A raw page's guard holds before any tab opens the page | nothing guarded before the start; `declare.install` learns the page; the guarded handler sent straight runs nothing |
| 1.1376 | A raw page's step gate and table hold hold before any tab opens it | a locked step's handler refused with its reason, a table's action refused as working on its table's rows; nothing runs |
| 1.1377 | A raw page that cannot be built is logged once and what it held runs nowhere | one warning for two starts and a reconnect; the page unknown; the guarded handler and an open step's handler refused |
| 1.1378 | A group tick is something a table asks for | no tick, no `_tickable`, no `tick_group` without `group_tick=True`; the tick with it; wrong combinations refused |
| 1.1379 | A group's cells and tick follow every row, not the page, and the cap | page of two over a group of three: sum 35.00; the cap of one keeps the tick to one row, shown "some" |
| 1.1380 | A leave passes `to` by name, a custom follow-up takes the outcome | `to=` the address, `""` without one; `on_end=` a `@ui.custom` taking nothing refused |
| 1.1381 | A function's key is its module and name, not its file's path | the same code from two paths: equal keys; other code or another module differs |

**Scenario range:** 1.1375 – 1.1381. **Test file:** `lex/test_project/tests/init/test_1he_ui_family_f_fix_round.py`. **Type:** U. **Status:** ✅ Complete (2026-11-30). Batch: [1he](batches.md).

### 1hf. Family G: reviewed table actions, summary_writes, stat tone, help parts ✅

These tests fail when a reviewed table action is refused at build, opens its review with the table's token, runs with other rows than the review showed, lets a key armed for one selection start another, writes state from a read-only summary, draws a stat's tone with a class name, or refuses a help made of lines, text or a state list.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1382 | A reviewed job builds as a table's ticked-rows and group action | three review dialogs, the click names the table; a dialog's submit still refused |
| 1.1383 | The review shows facts for the ticked rows and never the token | summaries got ["1","2"], "3" and "x"; the facts show them |
| 1.1384 | The job runs with exactly the reviewed keys | pay ["1","2"], pay_one "3", pay_group "y"; once each |
| 1.1385 | A key armed for one selection cannot start another | selection changed while open, and a forged call with the old key: nothing runs, "no longer current" |
| 1.1386 | A row gone between review and confirm is refused | "A row you chose is no longer in the table."; nothing runs; the key ended |
| 1.1387 | A summary writes its state only when declared to | read-only writes nothing; summary_writes=True writes once as the review opens; a failed summary writes nothing |
| 1.1388 | summary_writes is a boolean | a non-bool is a TypeError; default False |
| 1.1389 | A stat takes a tone from RFDS's tokens | data attribute, state value bound, none without, bad tone refused, stylesheet uses the status tokens |
| 1.1390 | A help takes lines, text and a list from the state | sentence, list, ui.text, ui.each over a state list, a mixed list |
| 1.1391 | A help refuses what it cannot show | empty list, a button, a number |
| 1.1392 | The same rows ticked in another order are one review | keys sorted; summary and job got ["1","2"] |
| 1.1393 | Another table's selection cannot spend the key | refused as no longer current; the review ended |
| 1.1394 | A forged or vanished group is refused | no review for "nope"; a vanished group runs nothing and ends its review |
| 1.1395 | A start without a key or from no table runs nothing | no key, a made-up key and a token naming no table: refused |
| 1.1396 | needs="one" with two ticked opens no review | "Choose one row."; the summary never ran |
| 1.1397 | A spent key started again runs nothing | pay ran once |
| 1.1398 | A summary may not write lex.ui's own fields | ui_ field: a toast, no review, nothing written |
| 1.1399 | A button inside a help's each is refused at build | ui.text builds; ui.button names the help |

**Scenario range:** 1.1382 – 1.1399. **Test file:** `lex/test_project/tests/init/test_1hf_ui_adoption_gaps.py`. **Type:** U. **Status:** ✅ Complete (2026-11-30). Batch: [1hf](batches.md).

### 1hg. Family H: overlays, table job progress, choice buttons, chips for table actions, emphasis, summary hand-on, raw_build, progress cell ✅

These tests fail when an overlay's grid counts as a page table, a table's job shows no progress, a choice button cannot grey itself from a state value, a table action takes `view` from the browser or a review ignores a changed chip, a sentence reads HTML as markup, a handed-on event runs for a refused review, a hand-registered raw page has no dialogs, or a progress cell is not drawn.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1400 | Overlays sit beside a page and are not page tables | a record with four tables and a raw dialog holding a table compiles; a fifth table in a section is still refused; a part given as an overlay is refused |
| 1.1401 | Every page kind takes overlays and places them once | list, form and record: the marker once; none without; calculation takes overlays= |
| 1.1402 | A job started from a table shows its progress in the toolbar | the toolbar's and the group's job each show a bar and Stop bound to its own key; an action-only table shows none |
| 1.1403 | A choice button greys itself while a state value holds | disabled=(state value, reason) says the reason; other forms as before; four wrong pairs and a bool refused |
| 1.1404 | A toolbar and group action read the chips from the server | view is what the server holds; a forged view is overwritten; a handler without view gets its rows only |
| 1.1405 | A review summary and its key see the chips | the summary got the chip; a chip changed while it was open ends the review (nothing ran); the same chip runs with it |
| 1.1406 | view needs a table with chips | a table action taking view on a table without chips is refused naming ui.chips |
| 1.1407 | A sentence carries bold and code and nothing else | strong and code elements with data attributes in ui.text and ui.help; HTML, `&`, a link and a script are text; stylesheet styles both |
| 1.1408 | Marks are read in written sentences only | a state value is never parsed; an unpaired and an empty pair stay as written; a sentence without marks builds as before |
| 1.1409 | A summary hands events on only once the review is open | the raw state's handler ran once and holds the plan; a read-only review is refused and a failing summary tells and nothing ran; a wrong then= is refused |
| 1.1410 | A hand-registered raw page uses asks and opens | called as it is: refused; through ui.raw_build the dialog is placed and the page learned; wrong arguments refused |
| 1.1411 | A progress column draws a bar in rows and group cells | bar cut to 0..100 in the cells; the group row's share is 0.5 on the server; the first column refused; export kind ratio |

**Scenario range:** 1.1400 – 1.1411. **Test file:** `lex/test_project/tests/init/test_1hg_ui_adoption_gaps_2.py`. **Type:** U. **Status:** ✅ Complete (2026-11-30). Batch: [1hg](batches.md).

### 1hh. Final review fix B1: identity on the tab, the /auth pages, sign-out by POST, one host registry ✅

These tests fail when an anonymous page load or another person's first event receives the last person's states, a superseded job writes or toasts into another person's tab, a reconnect as another person continues the last visit, a staged file opens for someone else, an /auth page runs script from next= or lacks its headers, a GET or a foreign POST signs out, or the event socket and the framing policy read another host list than the sign-in.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1412 | An anonymous page load gets no state and goes to sign-in | a tab Ada filled, her sign-in ended: the hydrate sends no delta and navigates to /auth/start; its own event runs nothing |
| 1.1413 | Another person on the tab finds a clean state tree | Ada renewed keeps her raw and ui.State fields; Bob's hydrate carries none of them and both states hold defaults |
| 1.1414 | The last person's running job writes and says nothing to the next | Ada's job ending after Bob signed in: no field, no private value, no toast, no running mark on Bob's tab |
| 1.1415 | Another person at the same address is a new visit | a resolver of the project's own: Bob's page open on a new connection is a new visit; Ada's pick and line are gone; the load ran for Bob |
| 1.1416 | A staged file's handle opens only for its owner | Ada reads her file; Bob's handler holding the handle is told it is gone and reads nothing |
| 1.1417 | The /auth pages never run what next= carries and carry their own headers | 503 hand-off page with a closing script tag in next=: no tag, nonce CSP, nosniff, frame-ancestors; /auth/start, /auth/blocked and the 401 page too; < > " give / |
| 1.1418 | Sign-out ends the session only on the dashboard's own POST | GET shows a posting button and revokes nothing; a foreign POST is 403; the dashboard's POST revokes, deletes the cookie, goes to total_logout; LexUser.sign_out posts a form |
| 1.1419 | The hand-off counter leaves the address on any page | a signed-in raw page's hydrate replaces the address without lex_hs; none without the counter |
| 1.1420 | One host list decides socket origins and framers | LEX_INSTANCE_HOSTS alone, deployed: CORS = dashboard origins, framers = app origins; none named: a .invalid origin, never *, no framers; local: Reflex default, localhost framers |
| 1.1421 | Sign-in and sign-out go to the origin the page was reached on | single-port behind a proxy: the listed Origin, never the rewritten Host; an unlisted Origin gives a path |

**Scenario range:** 1.1412 – 1.1421. **Test file:** `lex/test_project/tests/init/test_1hh_ui_identity_on_the_tab.py`. **Type:** I. **Status:** ✅ Complete (2026-11-30). Batch: [1hh](batches.md).

### 1hi. Final review fix B1, fix round 1: every path of a run guarded, an anonymous session runs nothing, the sign-out token, the owner record's lifetime, shared links, one host registry with two sources ✅

These tests fail when a failing or succeeding run of the last person in another backend process reaches the next person's tab, an anonymous framework event carries a computed value, the GET sign-out page's own button is refused or its way to Keycloak is blocked, the same person's tree is reset after a quiet hour, the last person's shared-state link survives, an empty subject switches the person check off, or the dashboards read another host list than lex-app.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1422 | A failing run of another worker reaches the next person by no path | forget_tab out of reach (another process): Ada's failing job with on_end leaves no toast, refusal, ending card, on_end or delta on Bob's tab |
| 1.1423 | A succeeding run of another worker reaches the next person by no path | its progress, field, toast and line never reach Bob's tab; nothing shows it running |
| 1.1424 | An anonymous session runs no event and gets no value | hydrate, set_is_hydrated and client storage each get the hand-off; no delta, not even an uncached computed var |
| 1.1425 | The sign-out page's button works and goes on to the identity provider | Origin null + the page's token signs out (303 to total_logout); missing, forged or foreign: 403; form-action allows lex-app, Keycloak, the dashboard; LexUser.sign_out carries the token |
| 1.1426 | The record of whose tab it is lives as long as the tab | an owner's event writes the record again; a lost record over data starts over; a fresh tree is taken as the person's without starting over |
| 1.1427 | The last person's shared-state links end with the person | Bob's tab is linked to nothing; the room no longer sends to the tab; the room's value stays |
| 1.1428 | A binding without a subject is nobody | a page load and an event under an identity with an empty sub go through sign-in; nothing of Ada's is sent |
| 1.1429 | One registry reads both host sources | LEX_INSTANCE_HOSTS only, LEX_<ROLE>_HOSTS only, both, neither: sign-in, socket, framers and lex.hosts.public_hosts agree |
| 1.1430 | The same-process failure says nothing to the next person | the supersede path and the per-write guard agree: no toast, no ending, no on_end |
| 1.1431 | A cached computed value starts over with the person | Bob's hydrate carries his value of a cached @rx.var that reads outside the fields, never Ada's; a filled cache counts as data for a tree without a record |

**Scenario range:** 1.1422 – 1.1431. **Test file:** `lex/test_project/tests/init/test_1hi_ui_identity_fix_round.py`. **Type:** I. **Status:** ✅ Complete (2026-11-30). Batch: [1hi](batches.md).

### 1hj. Final review fix B2: everything lex-app builds learned at the start in every process, fail-closed; embedded tables take the page's requires= ✅

These tests simulate a production backend (install, no compile, `/` never evaluated) and fail when main()'s, a model hook's, the header's or a ui.raw_build page's guarded handler or table action runs from an event sent straight, their dialogs or confirmations do nothing there, a part that fails at the start crashes it or leaves what it held open, a table embedded in a @ui.page's custom block or overlay reads for a refused user, ui.opens in ui.each is refused, raw_build takes a reserved or mismatched route, or a compiling process builds main() twice.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1432 | main() is learned at the start in a backend that never builds it | no database, no log; Wipe (ui.confirm(acknowledge=)) and the table's Archive sent straight run nothing; the ticked Wipe runs once with the page's value; Rename's dialog opens |
| 1.1433 | A model's dashboard hook is learned at the start | its guarded Purge sent straight runs nothing; ticked and confirmed it runs once |
| 1.1434 | The frame's header buttons are learned at the start | the header's ticked Flush runs; its Relabel dialog opens |
| 1.1435 | A page handed to add_page after the start is learned at once | ui.raw_build after install: learned; its guarded Shred and its embedded table's Drop sent straight are refused and run nothing |
| 1.1436 | A part that fails at the start is logged and what it held runs nowhere | main() and a hook that raise: the start goes on, one error each naming the part; Erase (guarded) and Expel (its unbuilt table's action) are refused; another hook still works |
| 1.1437 | An embedded table reads only for users the page grants | a refused user's reads of a section's, a custom block's and an overlay's table give no row and the rule's sentence |
| 1.1438 | A raw part made by the page's build may open a dialog | ui.opens in ui.each's function builds on a @ui.page and a @ui.dashboard and registers the dialog |
| 1.1439 | ui.raw_build checks its route | a route argument named like a ui.State helper is refused at once; a page added at another route is refused when built, naming both |
| 1.1440 | A compiling process builds main() and the hooks once per start | the compile of `/` uses the start's build; a later compile builds again |

**Scenario range:** 1.1432 – 1.1440. **Test file:** `lex/test_project/tests/init/test_1hj_ui_learned_at_start.py`. **Type:** I. **Status:** ✅ Complete (2026-12-01). Batch: [1hj](batches.md).

### 1hk. Final review fix B2, fix round 1: every page the app holds learned at the start, real fail-closed, routes as Reflex keys them ✅

These tests fail when a documented ui.raw_build page stops Reflex's own compile, an embedded confirmation or a function-declared dialog of a plain app.add_page page can be bypassed in a backend, a handler a failed main() never reached runs, a reconnect learns nothing, a real backend start leaves a guarded handler unlearned, a backend keeps page trees, or a module-level embedded table shows on a page with requires=.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1441 | A documented raw_build page builds under Reflex's own compile | a real rx.App: `add_page(ui.raw_build(fn, route=r), route=r)` for a plain route and one with a route argument builds with its dialog; a page added at another route is refused when built, naming it with its slash |
| 1.1442 | A plain page's embedded confirmation and dialog are learned when the app is served | `app.add_page(fn)` after create_app; once the server makes the app, Zap (ui.confirm(acknowledge=)) and a function-declared dialog's submit sent straight run nothing; the ticked Zap runs once; the dialog opens |
| 1.1443 | A handler no build has shown runs nowhere once a part failed | main() raises before its button: one error says what is refused; Nuke sent straight is refused ("A page of this app could not be started"); with no failure an unseen plain action runs |
| 1.1444 | A tab's reconnect learns what was added since the start | a plain page added after the start is not learned until a tab reconnects on it; then its embedded confirmation's handler sent straight runs nothing |
| 1.1445 | A backend started as production starts it has learned | a subprocess imports the app, adds a plain page, and Reflex makes the app with its compile skipped and no stateful page: no page evaluated; main()'s and the plain page's handlers are guarded |
| 1.1446 | A backend keeps no page tree it will never compile | with the compile skipped the start learns a @ui.page and main() and keeps neither tree |
| 1.1447 | An embedded table made outside the page function is refused on a guarded page | a module-level ui.embed table in a custom block: refused at the start on a page with requires=, built on one without |

**Scenario range:** 1.1441 – 1.1447. **Test file:** `lex/test_project/tests/init/test_1hk_ui_learned_at_start_round_1.py`. **Type:** I. **Status:** ✅ Complete (2026-12-01). Batch: [1hk](batches.md).

### 1hl. Final review fix B2, fix round 2: learning off the event loop and at the first event; follow-ups and raw buttons in refusal mode; loose embeds held weakly ✅

These tests fail when a page that reads the database is built on the event loop and turns the worker to refusals, the first event leaves a plain page unlearned after the transformers were replaced, refusal mode refuses a job's on_end= or a summary's then=, an action a raw page's build sends is not marked shown, or a dropped plain page's embed is kept.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1448 | A page that reads the database is learned when the app is made inside a running loop | as uvicorn's factory: a plain page counting rows with the ORM is built off the loop, its handler guarded, nothing logged, no refusal mode |
| 1.1449 | The first event learns when the server did not | transformers replaced: making the app learns nothing; the first event through LexSessionMiddleware learns the page; the second learns nothing again |
| 1.1450 | lex.ui's own follow-ups of an allowed handler are never refused | in refusal mode a shown job runs and its on_end= action runs; a review opens and its summary's then= action runs |
| 1.1451 | An action a learned raw page sends runs in refusal mode | a raw lex_page's on_click=RawDesk.act(3) is shown by its build: Act runs although another raw page failed at the start |
| 1.1452 | Loose embeds are not kept | a plain page's embedded table is listed while the page exists and gone once it is dropped |

**Scenario range:** 1.1448 – 1.1452. **Test file:** `lex/test_project/tests/init/test_1hl_ui_learned_at_start_round_2.py`. **Type:** I. **Status:** ✅ Complete (2026-12-01). Batch: [1hl](batches.md).

### 1hm. Final review fix B3: server checks decide by the outcome, never by words or a guessed expression ✅

These tests fail when a dialog opens or its submit runs after a check refused without words, an empty refusal crashes or is lost, a file drop refused without words is taken, a step lock or a choice's options written as an expression are accepted (the server would read the first field), ui.confirm(acknowledge=) is accepted on a handler nothing guards, opened= reports a title guessed from an expression, or a queue row is refused without words.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1453 | A check refusing without words keeps its dialog closed and its submit unrun | production backend (install, no compile): Refuse("", title=) and Refuse("") checks keep their dialogs closed, told by the title or "This cannot be done."; submits sent straight or after the check refused again run nothing; a passing check opens and the submit runs once |
| 1.1454 | An empty refusal says the standard sentence in every handler | ui.testing.run: an action's Refuse("") is a warning toast "This cannot be done."; a job's title-only refusal is said once; a load's is kept as its failure; none crashes |
| 1.1455 | A drop refused without words is refused | a rule raising Refuse("") on the receiving handler: the drop stages nothing and the field says the standard sentence |
| 1.1456 | A step's lock or mark the server cannot read is refused at the start | locked= rx.cond / dict item / bool field and done= comparison / rx.cond / text field each stop the start, naming a computed var; computed vars start |
| 1.1457 | A computed var lock is read as the browser shows it (guard) | production backend: ?step=send and Send sent straight are refused with the reason while there are no rows; after a row both open and run |
| 1.1458 | Ticks are accepted only where the server counts them | ui.button and ui.asks refuse acknowledge= on @ui.custom, raw @rx.event and a bound call; a page holding one stops the start; @ui.action/@ui.job and boxless confirmations stay accepted |
| 1.1459 | Options from the state are a field or a computed var | options= rx.cond / dict item / slice stop the start; computed var options start and only a value they hold is taken |
| 1.1460 | opened= gets a state title only when the server reads it as shown | a computed var title is reported as the load left it; an rx.cond title is reported as "", never its first field's value |
| 1.1461 | A queue row refused without words says why | a row raising Refuse("") fails with "This cannot be done."; one returning Refuse("", title="Skipped") with its title |

**Scenario range:** 1.1453 – 1.1461. **Test file:** `lex/test_project/tests/init/test_1hm_ui_server_checks.py`. **Type:** I. **Status:** ✅ Complete (2026-12-01). Batch: [1hm](batches.md).

### 1hn. Final review fix B3, fix round 1: file checks and dialog checks decide by the outcome, in their own body ✅

These tests fail when a file field's check that returns an empty refusal or "" lets the file in, a raised ui.Refuse is shown as a failed check, a dialog opens because its check handed the decision on to another handler, or a dialog opens because its check wrote no failure though it never ran (the decision read from ui_failed instead of the run's outcome).

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1462 | A file check takes a file only when it returns None | returned Refuse("", title=) / "" / Refuse("") and a raised Refuse each refuse the drop in its words or the standard sentence, nothing logged; None stages the file |
| 1.1463 | A dialog check that hands its decision on keeps the dialog closed | production backend: a check returning RulesDesk.may_edit(key): dialog closed, standard refusal, the hand-on not run, one error naming both; submits sent straight run nothing |
| 1.1464 | A dialog check that ran nothing keeps the dialog closed | a check that is also a form's submit is stopped by its receive: no failure written, the dialog stays closed |

**Scenario range:** 1.1462 – 1.1464. **Test file:** `lex/test_project/tests/init/test_1hn_ui_server_checks_round_1.py`. **Type:** I. **Status:** ✅ Complete (2026-12-01). Batch: [1hn](batches.md).

### 1ho. Final review fix B4: form values and other browser numbers read by one strict rule ✅

These tests fail when a number past 30 digits before the point or 12 after it, an exponent, "_" or other digits is accepted or takes long to refuse, a year 0000, a compact or week day or a short time is accepted, a time with an offset keeps it, a made-up repeat row fails or counts, a state-field options= holding None accepts a value, a datetime start shows another zone's wall time or the raw text, a made-up event number or hand-off counter fails, or a date filter takes other digits.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1465 | A hostile number is refused at once, in a submit and in a search | own process, 180 s timeout: "1e10000000", a million digits, 31 digits, 13 decimals, "1_000", Arabic-Indic digits, Infinity, NaN, 0x10 in number/money/percent each refused at the field within 50 ms, the handler not run; in a search's values the value is left out, the good one kept |
| 1.1466 | Numbers within the bounds arrive exactly | "-42", " 1250.50 ", "+.5", "12.", 30 nines, 12 decimals, "0.0525", a float and a Decimal arrive exact (int when whole); "1e3" refused |
| 1.1467 | Years, days and times take one form each | Europe/Berlin: 2026 / 2026-11-30 / 10:00 Berlin; 0000, 20261130, 2026-W48-1, T1000, T10 refused; "+00:00" arrives as the same instant in Berlin's zone |
| 1.1468 | A repeat row is named by ASCII digits only | rows "²", Arabic-Indic three, "1000", "x" ignored: only row 0 arrives, no failure, no field refused |
| 1.1469 | Options a state field does not hold yet accept nothing | options= field None: choice "Choose one of the options.", several "Choose from the options.", handler not run; allow_new keeps the text as new; once loaded "Oak" is taken |
| 1.1470 | A fixed date and time starts as app-zone wall time | Berlin: 10:00 UTC shows 11:00, a naive 09:30:15 shows 09:30; sent back unchanged each is its instant (to the minute) |
| 1.1471 | A date and time from the state shows as app-zone wall time | the built page's expression under node: aware, naive with microseconds, summer, None and text show 11:00, 09:30, 12:00, "" and ""; 11:00 sent back is 10:00 UTC |
| 1.1472 | Made-up numbers in lex.ui's events are ignored | ui_step_open with a dict / infinity / "-1", ui_left and ui_search_run with a list / dict / text, a drop with a dict visit: no failure, nothing staged |
| 1.1473 | The hand-off counter takes ASCII digits only | lex_hs=² or 5,000 digits: the middleware sends the hand-off, /auth/start answers 303 with lex_hs=1 |
| 1.1474 | A date filter takes ASCII days only | a rows table's range from Arabic-Indic digits leaves the filter empty and both rows; 2026-04-01 keeps April |

**Scenario range:** 1.1465 – 1.1474. **Test file:** `lex/test_project/tests/init/test_1ho_ui_form_values.py`. **Type:** I. **Status:** ✅ Complete (2026-12-01). Batch: [1ho](batches.md).

### 1hp. Final review fix B4, fix round 1: edge dates refused, unchanged dates kept exactly, kept filters read safely ✅

These tests fail when a date and time with an offset at the year 1 or 9999 edge fails a submit or a search instead of being refused at its field, an unchanged datetime loses its seconds or moves out of a repeated autumn hour, a carried start that disagrees with what was sent is taken, or a hostile value a browser stored for remember="browser" fails the table.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1475 | An offset at the year edges is refused at the field | Berlin: 9999-12-31T23:30Z, 0001-01-01T00:30+01:00, 0001-01-01T00:00+23:59 in a submit: "Enter a date and a time.", nothing run; in a search's values: the search runs with the value left out; no failure logged |
| 1.1476 | An unchanged date and time comes back exactly | a state start carries its value; sent back with the carry, 10:00:15.123456Z arrives with its seconds and fraction and 01:30Z (the second 02:30) with fold 1; a carry disagreeing with 11:01 is ignored; the wall time alone is its first occurrence; a repeat row carries too |
| 1.1477 | A hostile kept value is ignored and the table opens | remember="browser" with 30,000 or 200,000 nested brackets or a 100,000-character string: both rows, no failure; the person's real kept value still filters |

**Scenario range:** 1.1475 – 1.1477. **Test file:** `lex/test_project/tests/init/test_1hp_ui_form_values_round_1.py`. **Type:** I. **Status:** ✅ Complete (2026-12-01). Batch: [1hp](batches.md).

### 1hq. Final review fix B5: reviews, one-time keys and the table hand-over ✅

These tests fail when a confirmed review never runs because its key was computed another way than the job's start (a type hint, a parameter not sent, a first parameter not called self), a review summary is called by position, a confirmed review that cannot start says nothing or leaves its key and snapshot, a table's second press with other rows is swallowed, a key outlives 15 minutes or an armed one 30 seconds, one person's keys push out another's, a plain button taking `view` builds, or a handed-over file is never released.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1478 | A reviewed table job with a type hint runs once confirmed | needs="one" `pay_one(self, key: int)`, Grace ticked: the summary got "2", the job ran once with "2", no "no longer current" |
| 1.1479 | A reviewed table job with a note and `view` last runs; its summary takes names | `send(self, keys, note="", view=None)`, summary `_sent(self, view, keys)`: facts Scope mine / People 1; the job ran with ["1"], "hello", {"scope": "mine"} |
| 1.1480 | A guarded handler whose first parameter is not `self` runs once confirmed | `purge(this, key: int)` behind ui.confirm(acknowledge=): ticked and confirmed, it ran once with 3; no "This dialog is no longer current" |
| 1.1481 | An exclusive reviewed job confirmed while it runs is told; its review ends | send_plan (exclusive, snapshot) running for P-1; its review for P-2 confirmed: nothing more ran, "... is running. Open the review again when it has finished.", the key and its snapshot gone |
| 1.1482 | A reviewed job confirmed again for the same values is told; a spent key is ignored | pay running for P-1, confirmed again for P-1: told, the second key gone; the first (spent) key's event again: no toast; ran once |
| 1.1483 | A reviewed job confirmed while another holds the page is told to open the review again | hold (exclusive) running; pay's review confirmed: pay did not run, "Hold is running. Open the review again when it has finished.", its key gone |
| 1.1484 | A second press with other rows is another run; the same rows a repeat | export running for Ada; Grace ticked instead and pressed: a run for ["2"]; pressed again with Grace: ignored |
| 1.1485 | A review whose later step fails leaves no key | snapshot value over the person's room: a toast, the review closed, no key of the tab left |
| 1.1486 | A review key lives 15 minutes from opening | review._now moved: confirmed at 14:59 runs; at 15:01 "This review is no longer current. Open it again.", not run |
| 1.1487 | An armed key lives 30 seconds | the clock moved after arming: a review's job event 31 s late is stale (29 s runs); a confirmation's handler event 31 s late is "This dialog is no longer current" (29 s runs) |
| 1.1488 | A key is armed only by its own tab and person | anna's review key armed for bob, for another tab: refused; for anna on her tab: armed |
| 1.1489 | One person's keys never push out another's | room for 8, 4 per person: after mallory's 10 keys anna's is live, mallory holds her 4 newest |
| 1.1490 | A plain toolbar or row button taking `view` is refused at build | toolbar `export_all(self, view=None)` without needs=, row `peek(self, key, view=None)`: PageError naming `view` and needs=; needs= and group actions with view build |
| 1.1491 | A file handed to a job refused late can be removed | a form job waiting for its claim receives a.pdf and is refused by an exclusive run that took the page: never ran, the file stays listed; Remove deletes it from the area |
| 1.1492 | An export's file handed over before its run failed is removed | build_broken yields a staged broken.zip then fails: the area holds only fine.zip (from build_fine) |
| 1.1493 | `_drive` forgets its reporter when cancelled while the body cleans up | the consumer cancelled twice, the second time while it waits for the body's cleanup: no reporter left once the body ended |

**Scenario range:** 1.1478 – 1.1493. **Test file:** `lex/test_project/tests/init/test_1hq_ui_reviews_keys_handover.py`. **Type:** U. **Status:** ✅ Complete (2026-12-01). Batch: [1hq](batches.md).

### 1hr. Final review fix B5, fix round 1: a replayed start, a told Confirm, a button's own view ✅

These tests fail when a replayed reviewed job event ends the key its first start is about to spend, a Confirm told "... is running" leaves those words as the job's failure after its run succeeded, or a plain table button that passes `view` itself is refused at build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1494 | A replayed start is ignored and the first start runs | book (reviewed, claim "write", wait=5) confirmed while hold_slot holds the claim; the same event with the same key sent again; claim freed: book ran once, no "... is running", no "no longer current" |
| 1.1495 | A told Confirm is no failure once the run succeeds | pay confirmed again for P-1, send (exclusive) confirmed for P-2 while running: each told "... Open the review again when it has finished."; after both ran done neither is in ui_failed |
| 1.1496 | A plain button passing `view` itself builds | toolbar ui.button("Grid", show, "grid") and row ui.button("Open", open_as, row["id"], "detail") build; ui.button("Show", show) stops the build naming `view` |

**Scenario range:** 1.1494 – 1.1496. **Test file:** `lex/test_project/tests/init/test_1hr_ui_reviews_keys_round_1.py`. **Type:** U. **Status:** ✅ Complete (2026-12-01). Batch: [1hr](batches.md).

### 1hs. Final review fix B6: grants that grant, a bounded and fault-tolerant session layer, safe targets ✅

These tests fail when a handler guarded by a permission string refuses a user Keycloak grants it, grants are refreshed after RFDS's policy, RFDS's requires() is accepted by lex_event, a token without a subject receives another user's last grants, made-up cookies grow the binding cache, a database fault sends a signed-in user through the sign-in, an upload with another person's sign-in reaches a tab, a record is read for a non-reader, ui.goto/ui.link/ui.download take a non-path, non-http(s) address, a return address leaves the dashboards, or the log dialog frames a non-lex-app origin.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1497 | A handler guarded by a permission string grants to whom Keycloak grants it | the compiled app's middlewares in order; `lex_event(auth=access.requires(permission(Fund, "edit")))`: runs with a fresh grant and with grants remembered six minutes ago; refused with RFDS's denied toast once Keycloak grants only read |
| 1.1498 | Grants are refreshed before the checks; RFDS's requires() is refused when written | LexSession < GrantsRefresh < Policy in the app; a check asking RFDS's resolver passes with six-minute-old grants; `lex_event(auth=rfds.auth.requires(...))` (alone or in a list) raises TypeError naming access.requires; `access.requires` refuses non-permissions, honours `any_of`, denies nobody |
| 1.1499 | A token without a subject never receives another user's grants | two sub-less tokens: the admin's answered, the clerk's Keycloak lookup fails: the clerk gets [] and `has_permission` denies; Ada's renewed token (with sub) keeps her last grants |
| 1.1500 | Made-up cookies and many sign-ins keep the binding memory bounded | 5,000 events with random handles through LexSessionMiddleware: each sent through the sign-in, none remembered; 200 signed-in bindings with `STANDINGS_LIMIT` 50: at most 50 kept, the newest kept, no token outlives its standing |
| 1.1501 | A database fault keeps the person or refuses one event | Ada's standing two minutes old, `_load_standing` raising: her handler runs, no /auth/start; a binding never checked: nothing runs, "could not be checked" toast, no /auth/start |
| 1.1502 | An upload reaches a tab only from the person signed in on it | through `session.transformer` and Reflex's upload route, one port: Ada's own file staged; Bob's cookie with her token and a cookie-less one not staged; her next within the minute refused too |
| 1.1503 | A record the user may not read is not read; missing tells nothing | edit-only grant, the manager's `filter` failing if called: `current_record` None (also pinned); `resolve` "missing_record" for pk 1 and 999999 alike |
| 1.1504 | goto, link and download take a path or an http(s) address only | javascript:/JavaScript:/ javascript:, data:, vbscript:, mailto:, //host, /\host, tab/newline, https: without host, relative, a tab in the host: ValueError from ui.goto, ui.download(url=), ui.link(href=); paths, ?query, http(s) pass; an outside goto is a full navigation, a path with an address in its query is not |
| 1.1505 | Return addresses from the browser stay on the dashboards | a failing load opened at /hs/broken?x=1 returns there; at "/\t/evil.example" and "/\\evil.example" "Try again" is "/"; a steps page at "/\\evil.example/x?step=nope" is sent back to /hs/steps?step=...; /auth/start with such next= returns to "/" |
| 1.1506 | The log dialog frames only a lex-app origin | lex_app_origins patched: https://evil.example, javascript:, a look-alike host, localhost.evil dropped; a listed origin with a path kept as its origin; http://localhost:3000 kept |

**Scenario range:** 1.1497 – 1.1506. **Test file:** `lex/test_project/tests/init/test_1hs_ui_grants_sessions_targets.py`. **Type:** I/U. **Status:** ✅ Complete (2026-12-01). Batch: [1hs](batches.md).

### 1ht. Final review fix B6, fix round 1: a bounded fault fallback, per-person bindings, raw uploads, nested requires ✅

These tests fail when a long-unchecked or ended sign-in is honoured during a database fault, one person's bindings push out another's or one in use, raw Reflex uploads fill lex.ui's upload guard, or RFDS's requires() hidden in an auth expression is accepted.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1507 | A database fault honours only a recent sign-in, never an ended one | `_load_standing` raising: standing 3 days old -> nothing runs, "could not be checked", no /auth/start; 90 s old -> runs as Ada; ended binding with a revoke failing (read-only database) -> nothing runs, /auth/start, standing has no identity |
| 1.1508 | One person's flood pushes out only their own, never a binding in use | Mallory's 200 bindings: at most `STANDINGS_PER_PERSON`, her newest kept, Bob's kept; `STANDINGS_LIMIT` 20 while Bob's background handler runs and 200 other people's bindings are checked: the handler still reads "bob" |
| 1.1509 | Raw Reflex uploads never fill the upload guard | one port, Ada's tab: 30 uploads to a raw chunked `rx.UploadChunkIterator` handler all 202 and received; then a lex.ui field stages receipt.pdf |
| 1.1510 | RFDS requires() refused wherever it appears | `all_of(requires)`, `all_of(browser_only, all_of(requires))`, a project function closing over one, a list holding `all_of(requires)`: TypeError naming access.requires; `all_of(access.requires(...), browser_only)`, `has_permission`, `[browser_only]` accepted |

**Scenario range:** 1.1507 – 1.1510. **Test file:** `lex/test_project/tests/init/test_1ht_ui_grants_sessions_round_1.py`. **Type:** I/U. **Status:** ✅ Complete (2026-12-01). Batch: [1ht](batches.md).

### 1hu. Final review fix B7: long work's lifecycle -- a follow's own mark, a stop_on_leave run per visit, the calculation view as a live part, a queue running elsewhere ✅

These tests fail when a followed run's mark stays for ever after the tab ran the job itself, a stop_on_leave job started in a new visit is ignored as a repeat, a calculation's run view follows on a jobs-pool thread or loses the second run's address, a queue running in another process offers Start or runs its rows twice, a model table's class name depends on the building order, a failed merge leaves half a step's writes, or process memory never lets go of lines and queue rows.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1511 | A followed mark goes once the tab ran the job itself | anna's export in tab-2 followed here (`[""]`); row 7 pressed here: `"7"` marked beside it; the tick lands; both end: `ui_running` {} and nothing followed; two other pages opened: the left page reset, nothing pending |
| 1.1512 | A stop_on_leave job started again in a new visit runs | `/t1hu/watch?run=1` running and waiting before its yield; `?run=2` opened and the job started: two starts of the body; the old run stops; at the end `ui_running` {} |
| 1.1513 | From one run's address to another, the second is watched to its end | the built calculation page sends on its own only `on_tick` `ui_refresh(load=<open's id>)`, nothing of its state on mount; ?run=1 then ?run=2 with ticks; run 2 ends: ticks read it again, SUCCESS, its log, `ui_running` {} |
| 1.1514 | A run view holds no thread of the jobs pool | `LEX_UI_JOB_THREADS=1`; a stuck run's view opened, mounted, ticked once; another tab's plain job starts and ends within 3 s; `ui_running` {}; the hooks hold setInterval, visibilityState, ui_refresh, 2000 |
| 1.1515 | A queue running elsewhere offers no Start and runs no row again | the built table: Start, Retry all failed, Continue and a row's Retry each drawn under `!(... ui_running["HuLetters.send"] ... .length > 0)`; the stored mark set under another process's id; Start sent: no row run, "is running" toast, the mark kept |
| 1.1516 | Model table class names do not depend on the building order | two filtered tables of one model built north-then-south and south-then-north, each in its own registry fork and cache: the same two names, and different from each other |
| 1.1517 | A step whose fields cannot all be written writes none | a step setting `count = 5` and a private value over `per_user()`: the run failed, `count` 0, no private value kept |
| 1.1518 | Many processes are warned of for queues and reviews too | no workspace declared, a queue and a reviewed job declared: two workers warn once naming queue and review; one worker: no warning |
| 1.1519 | Process memory leaves with the clock and sign-out | `private.forget("anna")` drops her queue rows, not bob's; past `queues.IDLE_SECONDS` on the lex.ui clock: bob's idle rows and an idle tab's lines go, a running queue's rows stay |

**Scenario range:** 1.1511 – 1.1519. **Test file:** `lex/test_project/tests/init/test_1hu_ui_long_work_lifecycle.py`. **Type:** I/U. **Status:** ✅ Complete (2026-12-01). Batch: [1hu](batches.md).

### 1hv. Final review fix B7, fix round 1: a follow marked once, a run view's reading in place and paused when settled, one stop_on_leave run per tab, a leave reset after every write ✅

These tests fail when a reconnect while following leaves a phantom running mark, one failed or refused reading of a calculation run sends the person to the error page, the run view's ticker re-reads a finished run, stop_on_leave runs stack in a tab, the queue memory cap is not applied, or a left page's state keeps a job's or its on_end's last write.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1520 | A follow is marked once however often its load runs | anna's run in tab-2 followed here; a reconnect (same address, new socket) runs the load again: `[""]` before and after; the run ends, the tick lands: `ui_running` {}, nothing followed; a leave waits for nothing |
| 1.1521 | A failed reading stays in the run view | the page's ticker load (read from the built page); one tick answered 502: `ui_error` {}, the visit unchanged, the read's `ui_failed` "Something went wrong...", run_status kept; the next tick clears it |
| 1.1522 | The ticker ticks only while a shown run goes | compiled page: the interval's `if (...) return undefined;` names run_id, run_status and "IN_PROGRESS"; every `ui_refresh` load is `watch`; a SUCCESS run: record and log read once at open, three ticks read nothing |
| 1.1523 | A new visit's start waits for the last visit's run | watch page ?run=1 held; ?run=2 and the job again: one body start while the old run goes; the old run stops: two starts, `ui_running` {} |
| 1.1524 | A new visit's start is refused when the old run does not stop | `STOPPING_WAIT_SECONDS` 0.2, the old run held: "Watch is still stopping on the page you left. Try again in a moment.", one body start, `ui_running` {} at the end |
| 1.1525 | The queue rows in memory are bounded in size | `MAX_MB` scaled to about 3.5 entries, one running: of four more tabs the two oldest go, the running entry stays |
| 1.1526 | A revoked grant is said in the run view | a guarded calculation (`@ui.rule`); the rule refuses, a tick: the read's `ui_failed` is the rule's sentence, `ui_error` {}, no record read |
| 1.1527 | A state a job writes is reset after the job | HvWriter's job wrote "first" into HvShown and waits; the page is left; the job writes "second" and ends: HvShown.text "", nothing pending or drafting |
| 1.1528 | A job's state is reset after its on_end | a workspace job with on_end; the page is left; the job ends: on_end ran ("done"), HvEnding.note "", nothing pending or held |

**Scenario range:** 1.1520 – 1.1528. **Test file:** `lex/test_project/tests/init/test_1hv_ui_long_work_lifecycle_round_1.py`. **Type:** I/U. **Status:** ✅ Complete (2026-12-01). Batch: [1hv](batches.md).

### 1hw. Final review fix B8: the data layer and the check -- every handler kind known, no control parameter from a browser, form values and keys sent as lex-app reads them, an area's disk bounded ✅

These tests fail when `lex reflex check` reports a correct `@ui.queue` (or any handler kind) as an error or misses a sibling call to one, a reserved name is missing where it is said, a browser's filter on a raw `lex_table`/`lex_grid` reaches the list API as `perPage`, `page`, `ordering`, `as_of`, `serializer` or `pk_only`, `self.api.list` takes one as a filter, a form's Decimal or date cannot be written through `self.api`, a record's key changes the API path, a proxy's page or a 401 is shown as lex-app's words, files staged at once take more than `max_mb` on disk, a vanished download is a 500, a dropped area's folder is deleted under the lock, or a dead process's folder waits for the next start.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1529 | Every handler kind is known to the check | a state with `@ui.load`, `@ui.action`, `@ui.job`, `@ui.rows`, `@ui.custom`, `@ui.queue(rows="files")`: no "no lex.ui decorator" finding; a subclass action calling each: six sibling-call errors; the custom note; `HANDLER_DECORATORS` is the six; the undecorated-method error names each |
| 1.1530 | The reserved names are one list everywhere | a field of each `context.RESERVED` name: each an error; the check's docstring, what-code-knows.md, check.md and addresses.md name all eight (`workspace` too); the helper table lists `self.workspace(` |
| 1.1531 | A raw lex_table's browser never sets a control parameter | 30 books; `open` with perPage=-1, as_of, serializer, pk_only, page, `perPage!`, ordering, an unknown field and `vintage`; apply_filter perPage/serializer/ordering, then `name` contains: every list request one `page`, one `perPage` 25, no other control parameter, no unknown field, no ordering; the API answered ≤ 25 rows each time; the scope keeps `vintage`; no control filter stored; `name__icontains` sent |
| 1.1532 | A raw lex_grid's browser never sets a control parameter | `open` with perPage=-1, pk_only, as_of, serializer, an unknown field, `currency`: the request is `currency`, `page`, `perPage` (2,000); the scope keeps `currency`; 30 rows answered |
| 1.1533 | self.api.list refuses a control parameter in words | filters perPage, as_of, pk_only, page, `perPage!`; per_page -1 and 0: each run an error whose logged exception says "lex-app's own" or "page size", nothing reached the API; `{"name": "Oak 07"}` lists one book |
| 1.1534 | The forms docs' first example writes through lex-app's API | the form (name, year, choice, money, date, datetime) built; submitted Oak/2025/EUR/1250.50/2026-11-30/2026-12-15T09:30 through the in-process API; the handler got Decimal, date, datetime; the record: 2025, EUR, open, size 2501.00 after the update, signed_on 2026-12-01, the instant, 17:30, the UUID; "Oak (2025, EUR)"; the success toast; no failure |
| 1.1535 | A record's key is quoted in every API path | keys `<b>?x=1`, `<b>#top`, `<a>/../<b>`, `a/b` for get, update, delete: each refused, b never read; each path ends with the quoted key; b still "B"; b's own key reads it |
| 1.1536 | An API refusal is said in words for people | 413 HTML: refused, the status said, no `<`; 401: "sign-in has ended"; 400 `{"detail"}`: refused with lex-app's words; 502: an error with a reference |
| 1.1537 | Files staged at the same time never exceed max_mb on disk | max_mb 0.1; two 60 KB files written in turns: one refused while written ("over its limit"), the folder never over the limit, the other committed whole; then room again; three 60 KB drops through the upload route at once: the disk's peak ≤ the limit, at most one kept |
| 1.1538 | A download whose file went is a 404 | the link and the preview, answered with the file there: 200 and the bytes; the file removed before the answer is sent: 404 and an empty body |
| 1.1539 | A dropped area's folder is deleted without holding up others | anna's sign-out while her folder's deletion is slow: the drop returns in < 1.5 s, her folder is gone from its place, bob stages and lists within 1 s; her files are deleted once the deletion goes on |
| 1.1540 | Ended processes' folders are swept while the server runs | the heartbeat with `SWEEP_DIRS_SECONDS` 0.05; a dead process's folder too young at start-up stays, then aged: removed while the heartbeat runs; this process's folder stays |

**Scenario range:** 1.1529 – 1.1540. **Test file:** `lex/test_project/tests/init/test_1hw_ui_data_layer_and_checks.py`. **Type:** U/E. **Status:** ✅ Complete (2026-12-01). Batch: [1hw](batches.md).

### 1hx. Final review fix B9: tables -- details read with the rows, rows kept once per search, every column exported, group functions on the server's values, ids of any length ✅

These tests fail when an open row keeps details read before an action, a live refresh, reread or reopen, a failed live refresh is not logged with its reference, a self-searching handler's rows are kept per search typed, an export loses a currency or a shared label's column, a `group_cells=` function gets the browser's text, a long group name or row key cannot be ticked, closed or acted on, the header tick counts group or greyed rows, a tags search ignores accents, a dropdown stores a made-up value or refuses a long real one, or the outcome view keeps a key no job has.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1541 | An open row's details are read with the rows | a live orders table, order 1 open (lines v1); an action of the state, a live refresh, reread: v2, v3, v4; reopen closes every row, opened again v5; a failed detail read is said, the next live refresh shows v6 and no error |
| 1.1542 | A failed live refresh is logged with a reference | a group sum over a value that is no number: the live error says "Reference", the handlers log holds the same reference |
| 1.1543 | A self-searching handler's rows are kept once | `totals_of_all=True`; forty searches: at most two kept entries ("" and "q39"); a page turn reads no handler |
| 1.1544 | An export holds every column | two money columns (EUR, CHF), two columns labelled "Value": seven distinct headers; the CSV `Name,Commit,Currency (Commit),Called,Currency (Called),Value,Value (2)` / `a,10,EUR,5,CHF,1,9` |
| 1.1545 | A group_cells function gets the server's values | Decimal amounts and dates, functions summing and taking the earliest: the functions saw `Decimal` and `date`; no error; open 4.00 / 2026-01-15, closed 3 / 2026-02-01 |
| 1.1546 | Long group names tick, close and act | folders of 143 and 250 characters: every page id ≤ 128; the page tick with every page id ticks 1, 3, 4, 5, 6; the 250-character group closes and opens; its tick ticks 3, 4; its action gets the whole name |
| 1.1547 | A long row key is ticked and acted on | a 130-character key: toggle ticks it, "Send" gets it, toggle unticks it, the page tick ticks both rows |
| 1.1548 | The header tick counts the rows that may be ticked | grouped files with `select_if=`: `page_tickable` is 1, 3, 4, 5, 6 (no group row, not file 2); sent, all ticked; the built table's header tick reads `page_tickable` |
| 1.1549 | A search with a tags column folds accents | "zurich" finds "Zürich", "strasse" finds "Straße", as without a tags column |
| 1.1550 | Browser-named values are checked | a 100,000-character made-up dropdown value: nothing stored; a 250-character fund: taken, filters to its row; `remember="browser"` recalls it whole; `OutcomeView.load` keeps the workspace job's key, not a made-up one |

**Scenario range:** 1.1541 – 1.1550. **Test file:** `lex/test_project/tests/init/test_1hx_ui_tables_review.py`. **Type:** U. **Status:** ✅ Complete (2026-12-01). Batch: [1hx](batches.md).

### 1hy. Final review fix B10: the page vocabulary -- a button sends only the values written, a dialog's check takes them, a guarded form is clean before it is left, a looped dialog has fixed words, a refused page looks missing in any order ✅

These tests fail when a button hands Reflex's click to a parameter it leaves out, a parameter without a default the button does not give builds, a dialog's check takes other values than its button passes, `opens=` with a handler is accepted, a guarded form's goto reaches the browser before the form is marked sent, a looped dialog uses an item's words, a refused raw page's title depends on the import order, a refused load's words reach the browser under `denied_as_missing`, or the docs tell another placement of page actions or promise `?q=` for a model table.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1551 | A button never hands the click to its handler | `export(fmt="csv")` bare, typed `fmt: str = "csv"`, `approve(key, note="")` with "k1", `export` with `confirm=`: the typed page builds; no compiled event has `client_x` or a key for a left-out parameter; pressed as compiled: "csv", "csv", ("k1", "") |
| 1.1552 | A parameter the button does not give stops the start | `delete(self, key)` bare or with two values: `PageError` naming the button, `delete`, `key`, "after the handler"; with one value it builds |
| 1.1553 | A dialog's check takes the button's values | a check taking no value opened with a key, one taking `key` opened with none: `PageError` naming the check and "the button's values"; check and submit taking `key`, opened with one: builds |
| 1.1554 | opens= with a handler is refused where written | a handler or a handler's call among the values with `opens=`: `TypeError` "leave the handler out" |
| 1.1555 | A guarded form sending the person on is clean first | `guard=True` forms whose action / `stop_on_leave` job returns `ui.goto`: the update changing `ui_sent` comes before the one carrying `_redirect` |
| 1.1556 | A looped button's dialog has fixed words | `ui.each` item label with `confirm=`, a table row label with `ask=`, an item in `ui.confirm(body=)`: `PageError` "fixed words"; fixed words with the item's key build, one dialog as for a single button |
| 1.1557 | A refused raw page's tab title in any order | a raw `lex_page` behind a permission declared before `ui.frame(denied_as_missing=True)`, then `declare.install`: its registered title is a Var holding the not-found title and its own; `/ui-error`'s title holds the not-found title |
| 1.1558 | A refused load reaches the browser as a missing page | `denied_as_missing=True`, a page load requiring Group:read, carl: outcome "denied", `ui_error` = kind "missing", no title, no message, the path; without the switch "denied" with the refusal's sentence |
| 1.1559 | Page actions are placed as RFDS draws them, and the docs say so | [export, remind]: Button + Fragment; three: Button + 2 menu entries; [danger, export] and [link, export]: 2 menu entries; "besides the primary one" in `ui.record`'s docstring, one-record.md, list.md, buttons-and-links.md; no "after the first two" |
| 1.1560 | A list page's search in the address is a rows table's | a list over a `@ui.rows` handler with search: `query_param` "q"; list.md says so for `@ui.rows`/`ui.cards` and that a model table's search is not kept |

**Scenario range:** 1.1551 – 1.1560. **Test file:** `lex/test_project/tests/init/test_1hy_ui_page_vocabulary.py`. **Type:** U. **Status:** ✅ Complete (2026-12-01). Batch: [1hy](batches.md).

### 1hz. Final review fix B9, fix round 1: a browser's row ids cost time in their number, never its square; a model table's dropdown value is bounded ✅

These tests fail when a large list of row ids holds the event loop, a list far longer than the table may tick is taken, or a model table's dropdown stores a value of any length.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1561 | Too many ids are refused at once | 100,000 distinct ids to `select_page` and `set_selection` of a five-row table: each event < 2 s under a 30 s hard timeout, nothing ticked; a real row still ticks |
| 1.1562 | A list naming ids over and over is bounded | rows 1-3 named 150,000 times: < 2 s, refused, nothing ticked; 4,000 entries (rows 1-3 and 1,997 unknown ids, each twice): rows 1, 2, 3 ticked once |
| 1.1563 | A model table's dropdown value is bounded | a model table filtered by `name`: a 100,000-character value ignored (no choice, no filter); 1,000 characters (`data.CHOICE_MOST`) and "Admins" taken |

**Scenario range:** 1.1561 – 1.1563. **Test file:** `lex/test_project/tests/init/test_1hz_ui_tables_review_round_1.py`. **Type:** U. **Status:** ✅ Complete (2026-12-01). Batch: [1hz](batches.md).

### 1ia. Final review fix B11: ui.testing behaves as a browser tab does, and the suite runs in any order ✅

These tests fail when one test's tab leaks into the next, run() reads a result before a hand-on ended, arguments skip JSON, the router does not know the tab, two harnesses share one person, the browser's events are not public, a grant without its scope passes, a refused person's drop is staged, ui.testing.rows takes what it should refuse, or a state or URLconf imported by one test breaks the next.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1564 | Each run is a fresh tab; a closed Harness leaves nothing | a run writes a workspace plan and a private report, the next run sees "nothing\|no report"; two runs, two tab ids; a Harness `token="tab-b11"` writes them, a new Harness with the same token sees nothing |
| 1.1565 | run() waits for every hand-on | first → second_slow (0.3 s) → third: `done == "third ran"` |
| 1.1566 | Arguments arrive as a browser sends them | a date → `str:2026-11-30` (a `date`-typed parameter → `date:2026-11-30`); a Decimal → `float:1.0`, adding a Decimal fails (`result.error`); int keys → str; `object()` → `TypeError` naming `when` and "browser" |
| 1.1567 | The router knows the tab and the page | a page at `/b11/orders/[key]`, the tab on `/b11/orders/7?view=all`: `tab_id == client_token == h.token`; `page.path == "/b11/orders/[key]"`, `raw_path` the address |
| 1.1568 | One Harness at a time; its tabs are their own | a second Harness raises naming `h.tab(`; anna, bob (`h.tab(user="bob")`), anna run as themselves in their tabs; bob's refusal only in bob's outcomes; bob's change only in bob's updates |
| 1.1569 | What the browser is told to do is public | `ui.goto` → `result.events` and `h.events` hold the navigation (names start with `_`); `h.sent` has updates with fields, with events, and per-state changes |
| 1.1570 | A grant without its scope is refused | `grants=["auth.Group"]` → `ValueError` naming `:scope` |
| 1.1571 | A drop after the page's grant or rule changed stages nothing | anna opened `/b11/permitted` (auth.Group:read) and `/b11/ruled` (filing open); grant gone (`h.sign_in("anna")`) / filing closed: field says "You are not permitted to do this." / "Statements are closed for today.", lists nothing, nothing on disk; controls taken |
| 1.1572 | ui.testing.rows refuses what it promises | a table over another handler → "must read that handler"; `filters={"colour": ...}` → names colour and kind; `filters={"kind": "a"}` → One |
| 1.1573 | A failed test leaves no Harness open | a `KeyError` inside a Harness; the next `run` opens and runs |
| 1.1574 | Rebuilt URLs leave the URLconf importable | URLconf not imported, Django's own `register_converter`: `_rebuild_urls`, then importing the URLconf succeeds (was "Converter 'model' is already registered") |
| 1.1575 | A state first defined in one test does not break the next | a state with a computed var on the router, defined inside one Harness: the next Harness moves its tab and runs a handler; the state follows the address (was "Invalid path") |
| 1.1576 | Another person signs in on the same tab | `h.sign_in("bob")` after anna chose a plan: bob runs in the same tab id; anna's plan not in his area; her private report "This is no longer available" |

**Scenario range:** 1.1564 – 1.1576. **Test file:** `lex/test_project/tests/init/test_1ia_ui_testing_a_real_tab.py`. **Type:** U. **Status:** ✅ Complete (2026-12-01). Batch: [1ia](batches.md).

### 1ib. Final review fix B10, fix round 1: a guarded form leaves cleanly, every loop's dialogs have fixed words, a button's values bind as Reflex binds them ✅

These tests fail when a guarded form can be asked "Leave without sending?" after a success, a table's details show a row's words in a dialog drawn once, a refusal prints a Var's raw text, a keyword-only handler is refused or a `*args` handler builds, or a form's news waits for its end.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1577 | A guarded form sends the person on after its snapshot | guarded action and `stop_on_leave` job returning `ui.goto`: no `_redirect` in the run's updates; the `ui_sent` change, then a `_call_script` (`requestAnimationFrame`, callback `ui_go`); `State.ui_go` → `_redirect` to /b10r/orders, a second → nothing; an unguarded form's `_redirect` after its mark |
| 1.1578 | A button in a table's details has fixed words | `expand=lambda row: [ui.button(row["name"], ..., confirm=...)]` and a `ui.confirm` body with the row's name: `PageError` "fixed words"; fixed words with `row["id"]` build |
| 1.1579 | The loop refusal names the button readably | `ui.each` button labelled `item["name"]`: no `<reflex.Var>`, no `_rx_state_`; "whose label comes from the item", names `approve` |
| 1.1580 | A button's values bind as Reflex binds them | `kw(self, *, mode="x")` bare and with "a", `kw_required(self, key, *, mode)` with "k", "m": build, compiled payloads `{}`/`{mode}`/`{key, mode}`, pressed → 'x', 'a', ('k', 'm'); `star(self, *keys)` with values: `PageError` naming `*keys`, "Name the parameters" |
| 1.1581 | A form's action shows its news as it goes | a guarded form's action yields a toast and a download, waits, then `ui.goto`: while it waits the browser has the download and the toast, no `_redirect`, the form not yet marked sent |

**Scenario range:** 1.1577 – 1.1581. **Test file:** `lex/test_project/tests/init/test_1ib_ui_page_vocabulary_round_1.py`. **Type:** U. **Status:** ✅ Complete (2026-12-01). Batch: [1ib](batches.md).

### 1id. Final review fix B12: build checks, ids, accessibility, family-H polish ✅

What a page build refuses, the ids it gives, what screen readers hear, a table job's Stop, a progress cell, a
sentence's marks and the scaffold's escaping (R47, R48, R49, R52, R56, R57).

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1582 | Rows that could never be sent are refused | `ui.repeat(min=25)`, `min=21` without `max=` → `TypeError` naming 20 and `max=`; `min=20` taken |
| 1.1583 | A reveal and its hidden section come in pairs | a tool with hidden "Corrections" and its reveal builds; a reveal of "Correction" → `PageError` naming it and `` `Corrections` ``; a hidden section without a reveal → `PageError`; a record page's reveal refused |
| 1.1584 | A title without Latin letters has an id of its own | "История", "Исправления": `ui.scroll_to(title).target` differ, not `section-<n>`; each is the section's `id`, its reveal's value and its `.includes(...)` |
| 1.1585 | A revealed section scrolls once it is drawn | the drawn section's mount scrolls to `corrections`; the first `ui_reveal` sends no `scrollIntoView`, a second (shown) does |
| 1.1586 | A model table refuses every row option | `group_actions=`, `select_if=`, `more_after=`, `group_tick=`, `group_cells=`, `group_label=`, `expand_columns=` each → `PageError` naming it and `@ui.rows`; without them it builds |
| 1.1587 | Cards are not counted among a record page's tables | four tables + `ui.cards` build; five tables → "5 tables" |
| 1.1588 | Two tables over one rows handler have two ids | two live tables over `B12Desk.lines`: two `id`s, the first `ui.scroll_to(handler)`'s, each ticker's `lexId` its own |
| 1.1589 | The frame's banner takes no state value | `tone=State.tone`, a value `region=State.region`, `visible=State.shown` → `TypeError` "state value" |
| 1.1590 | Repeated controls say which row or file | three rows: `role:"group"` with "Row {number}", Remove "Remove row {number}", number `indexOf(n) + 1`; a file's Remove "Remove {file}" |
| 1.1591 | The scaffold writes valid Python | a title and nav with `"`, `\` and a newline: each block compiles and holds them as given; routes with a quote, a space or a newline → `ValueError`; `/funds/[key]/overview-2` compiles |
| 1.1592 | A table's job shows Stop only when it can stop | toolbar: plain job → progress, no `ui_cancel`; yielding, `self.progress` and a dialog's job → progress and `ui_cancel`; Stop named "Stop {job}"; `runs.can_stop` True/True/False |
| 1.1593 | A progress cell that is no number shows the empty mark | the cell's condition holds `!isNaN(Number(...))`; RFDS's empty mark otherwise |
| 1.1594 | Marks never inside a plural, between digits, or translated as code | a plural with `**` inside: one message, no strong; `2**10 and 3**2`: no strong; `` `--force` `` literal (no `rfdsI18n.t("--force"`); a mark outside a plural still read |

**Scenario range:** 1.1582 – 1.1594. **Test file:** `lex/test_project/tests/init/test_1id_ui_build_checks_ids_a11y.py`. **Type:** U. **Status:** ✅ Complete (2026-12-01). Batch: [1id](batches.md).

### 1ie. Final review fix B12: the parked Minor findings and the unpinned server checks ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1608 | A reconnect learns off the event loop | calm page, reconnect (new sid): `declare.learn_all` called once, with no running loop in its thread |
| 1.1609 | A check that hands on and then refuses runs nothing it handed on | production backend: Amount's check yields `B12Rules.note_it(7)` then refuses: dialog closed, toast "The ledger is closed.", `HANDED == []`, nothing saved |
| 1.1610 | A new visit's start says it waits for the last run | `stop_on_leave` watch at ?run=2 while ?run=1's run waits: two running marks, `ui_progress_message` = `runs.WAITING`, sent to the browser; then two starts, nothing running or waiting |
| 1.1611 | A dead process's working copy does not hold a left page's reset | writer job wrote "first" through `self.state(...)`; page left (held); `runs.BOOT` another process, next page open: `B12Shown.text == ""` |
| 1.1612 | A key of dots is asked for by its key | keys "." and "..": peek/rename/drop not found, never a failure; each path ends `/one/%2E` / `/one/%2E%2E` |
| 1.1613 | format and api_key are never a filter | `{"format": ...}`, `{"api_key": ...}`, `{"format!": ...}`: error logged "lex-app's own", no request |
| 1.1614 | A private value is read only by the copy that wrote it | written "Ada", "Bea"; the state's stamps as a copy stored before the second write: read refused "This is no longer available…" |
| 1.1615 | A link planted in a staged file's place is never served | download link and preview: 200 for the file; the file replaced by a symlink to another file → `(404, b"")` |
| 1.1616 | A tab never follows its own run | export running in this tab, page opened here: `ui_following == []`, one running mark; running in her other tab: followed |
| 1.1617 | A grant on one model never meets another's requires= | `requires=ui.read(Group)`: `(Permission, "read")`, `(Group, "edit")` denied, body not run; `(Group, "read")` runs |
| 1.1618 | A handler reads the router as in the app | `/b12/orders/7?x-y=1` → `/b12/orders/[key]`, `{"key": "7", "x_y": "1"}`; `/` → `/index`; unknown → `/404` |
| 1.1619 | NaN and Infinity arrive as a browser sends them | NaN, inf, -inf → `None`; 1.5 → 1.5 |
| 1.1620 | A handler taking values before a slash is refused a button | `def by_position(self, key, /)` with 7 and with nothing: `PageError` naming `` `key` `` and "drop the `/`" |
| 1.1621 | A plain table waits for another build's builder swap | with `table_parts._SWAP` held, a plain table's build in a thread waits 0.5 s, then builds without error |
| 1.1622 | A drop for an earlier visit of the same page stages nothing | statement page opened twice; a drop naming the first visit: its check never runs, nothing listed or on disk; a current drop listed and sent |

**Scenario range:** 1.1608 – 1.1622. **Test file:** `lex/test_project/tests/init/test_1ie_ui_parked_minor_fixes.py`. **Type:** I, E, U. **Status:** ✅ Complete (2026-12-01). Batch: [1ie](batches.md).

### 1ic. lex.ui drawn as designed: one toolbar line, status tones by meaning, a queue as a table, paired card facts, the explainer's measures ✅

These tests fail when a part stops looking as its design draws it: filters split over rows or labelled above, a status grey for want of tones=, a queue drawn as a bare grid, a card's facts in one column, a switch pushed aside, or a measure lost from the stylesheet.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1601 | A table's filters stand on one line, each named beside it | toolbar marked `data-lex-toolbar`; one `rfds-filter-bar` holding the dropdown, the chips, the switch in order; dropdown and chips side-labelled; switch top-labelled; stylesheet centres toolbar, filter bar and one-line switches |
| 1.1602 | A status word takes the tone its meaning has | Done/Approved success, Waiting/PENDING warning, Failed danger, In_Progress info, investing neutral; tones= and tone= win; a state value and a status column look the meaning up in the browser, one badge per tone; pills marked |
| 1.1603 | Headers, cells and group rows as designed | number header's sort mark after its words, centred; cells on one line (details wrap); group rows a soft band, toggle with a chevron, in line with the first column |
| 1.1604 | A queue is drawn as a table | `rfds-data-table` > scroll > Radix table root, header and body; number header `rfds-num`; header cells padded; "n of m done" before the buttons |
| 1.1605 | A card pairs its facts and lines up its parts | title, then status and switch; facts as label/value grid; actions marked; 16rem columns; no rule under the switch |
| 1.1606 | A live part's switch and a file field line up | "Pause updates" top-labelled (no side column); the file drop zone `data-rfds-width` full |
| 1.1607 | Record page, key figures, notices and pills at the design's measures | record page container query at 52rem; header facts full width; tiles and bar marked and measured; message compact and marked; pill radius full, caption size, no icon |

**Scenario range:** 1.1601 – 1.1607. **Test file:** `lex/test_project/tests/init/test_1ic_ui_drawn_as_designed.py`. **Type:** U. **Status:** ✅ Complete (2026-12-01). Batch: [1ic](batches.md).

### 1if. lex.ui family I1: live fields, files read on drop, a counted length, rows from the state, dialogs that name their record, tick what was found and follow up a handler ✅

These tests fail when a live handler gets a value its field's rules did not read or runs for a field that did not change, a live handler marks the form, a drop is capped at 20 files, a text over `max_length` reaches the handler, `ui.repeat(value=)` skips the server's checks, a dialog's boxes are counted against anything but the server's copy, a review ignores its summary's boxes, or a follow-up dialog opens with values a browser named or off its page.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1630 | A text longer than max_length is refused on the server | `ui.field("note", max_length=5)`: "  hello  " reaches the handler as "hello"; "hello!" → "At most 5 characters." at the field, handler not run; `max_length=` on a number, with options, 0, True, 100001, "5" → `TypeError` |
| 1.1631 | The limit and a live count are drawn | one-line and `lines=` fields: `maxLength` 40 / 280, `rfdsCountChars(e.target` on input, counters "/ 40" and "/ 280"; a field without it has neither |
| 1.1632 | A drop takes up to 500 files within the field's limits | `max_files=40`: 30 files → 202, 30 listed; 11 more → 400, "Choose at most 40 files.", still 30; `max_files=500` builds, 501 → `TypeError` "1 to 500" |
| 1.1633 | A changed field runs its handler with checked values | live form start runs nothing; region Asia → `region_changed` once (city None, year None), cities follow; same values → nothing; year "20" → None, "2026" → 2026 |
| 1.1634 | A live handler marks nothing and says no in a toast | `year_changed` sent straight with "abc"/"Mars" → None/None; a refusing `code_changed` → toast; no `ui_invalid`, `ui_sent`, `ui_done`, `ui_refused` for the state |
| 1.1635 | on_change is declared rightly or refused | a job, a plain function → `TypeError`; (key, values), the form's own submit, a repeat row's field, a button's `ask=` → `PageError` naming `on_change=`; a plain form has no `ui_form_live`, a live one sends it debounced 300 ms |
| 1.1636 | A still-missing line worked out on the server | `missing=True`: start → [region, name]; Asia → [reason, name] (shown by `visible_when=`); filled → []; the page draws "Still missing:" from `ui_missing` |
| 1.1637 | In a live form a field follows its state value | `data-lex-follows` on name (text) and start (choice), keyed by the state value; not in a form that is not live; region change sets the title the name field shows |
| 1.1638 | A dropped file is read by its field's handler | `.txt` drop → `read_bundle` once with the staged file's bytes, title set; unchanged values and a refused `.pdf` drop run nothing |
| 1.1639 | Rows start from the state and are still checked | `ui.repeat(value=IfText.lines)`: rows and cells from the state value; a bad quantity refused at `lines.1.qty`, good rows typed; `value=` a text, numbers, an unknown key → `TypeError` |
| 1.1640 | A dialog title from the state | the title reads `notify_title`, not a translated sentence; the dialog id is the same in two builds; title 12 or "" refused |
| 1.1641 | A handler opens a dialog as its follow-up | `ui.open_dialog(NOTIFY, 7)` from Add (NOTIFY in `overlays=`): check ran with 7, title names order 7, open holding [7]; submit receives 7 and the note (check again with 7), closed |
| 1.1642 | A follow-up never takes values from the browser | `ui_dialog_next` sent straight opens nothing; a dialog not on the page → nothing, "This cannot be done.", error logged naming it; a refused check → toast; a load's `ui.open_dialog` and a non-dialog → `TypeError` |
| 1.1643 | A dialog's boxes come from its check, counted on the server | `acknowledge=IfDialogs.findings`: the server copied two findings (`ui_asking_ticks`); one tick → "Tick each box to continue.", merge not run; both → merge(1) |
| 1.1644 | A changed list or a wrong declaration runs nothing | a third finding before sending → stale, closed; 51 findings → closed, "This cannot be done."; `acknowledge=` without check, as a text, and `ui.confirm(acknowledge=State.x)` → `TypeError` |
| 1.1645 | A review's summary works out more boxes | fixed box + two from `ui.summary(acknowledge=)`: three shown; two ticked → still open, nothing sent; three → the job runs once; 51 boxes → error outcome, no review; a non-text box → `TypeError` |
| 1.1646 | ui.testing fill reaches the form as the browser would | `h.fill` for a handler without a live form → `ValueError` "page"; `ui_form_live` for an unknown form id → nothing ran, `ui_missing` empty |
| 1.1647 | A wizard lists what is missing up to its open step | two steps, `missing=True`: start → [name] only |

**Scenario range:** 1.1630 – 1.1647. **Test file:** `lex/test_project/tests/init/test_1if_ui_fields_forms_dialogs.py`. **Type:** I. **Status:** ✅ Complete (2026-12-01). Batch: [1if](batches.md).

### 1ig. lex.ui family I2: tables, pages and the rest ✅

These tests fail when a page shows another record's file, runs a pick for an item the state does not hold, trusts a browser's claims, loads a picture from any address, searches a table a browser names, or lets a shortcut take the browser's or screen reader's keys.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1680 | A status takes its tone from the state | `ui.status(I2Fund.stage, tone=I2Fund.tone, words=...)`: compiled page draws each of the five tones' badges and the code's word; `tones=` with a state tone: `ValueError` "not both"; a fixed tone is RFDS's lozenge |
| 1.1681 | A handler's notices carry bold and code only when marked | `ui.messages(lines, marked=True)`: split in the browser, `data-lex-strong`/`data-lex-code`, no HTML; unmarked: no split; a fixed list marked draws strong; `marked="yes"`: `TypeError` |
| 1.1682 | An export's file belongs to the record shown | report on /i2/funds/7: report-7.pdf offered; on /i2/funds/8: no outcome, the file removed, Download "no longer there"; back on 7: dropped; the job ran once |
| 1.1683 | A tab's parameters come from its address | /i2/funds/7?tab=notes: key 7, tab notes; /i2/funds/8: key 8; `params=` wins |
| 1.1684 | A file stored earlier is offered without the job | card opens twice: `_stored_report` ran once, as anna, for 7; done with stored-7.pdf; its writes dropped; Download hands out stored-7.pdf |
| 1.1685 | A stored file is read under the job's rules | bob without the grant: nothing read; anna: minutes.pdf; a failing method: failed outcome with a reference, not its words; nothing stored: no outcome, asked once per open |
| 1.1686 | stored= and record= are checked where written and where sent | public name, a handler, `record="fund key"`: `TypeError`; two record parameters: `ValueError`; a missing method: `PageError` "names no method"; OutcomeView.stored for another job: nothing read |
| 1.1687 | A record section is shown by the state | "Closed" section and its "On this page" entry each under a condition on `I2Fund.gone`; "Details" under none; tabs build |
| 1.1688 | A record section holds buttons in its heading | "Archive" in the section header's last child (`rfds-section-actions`); with tabs at the tab's top; a text refused |
| 1.1689 | A pick reaches its handler with a key and value the server checked | decide(2, drop) and include(2, True) run; decide(9, ...) "This item is no longer here."; decide(1, burn) and include(1, "yes") "That choice is not offered." |
| 1.1690 | A pick is refused where its key cannot be checked | outside a keyed each, a keyed each over a non-state list, a job, a one-value handler, a handler given two lists: refused |
| 1.1691 | A table's ticks are a field the server sets and keeps | chosen [1, 3, 9] opens as [1, 3] (field too); tick 2 written back; a handler's [2] is the ticks; clear empties the field |
| 1.1692 | ticked= takes a list field of the rows state | without select, another state's field, an int field: `PageError`; a list: `TypeError` |
| 1.1693 | A raw page sends lex-app's opener | real rx.App: /i2raw's load events end with ui_open("/i2raw") after its own; a page sending it keeps one; the error page has none |
| 1.1694 | Leaving for a raw page runs on_leave | /i2/draft then ui_open(/i2raw): on_leave once with to="/i2raw"; the draft kept |
| 1.1695 | A handler and a rule read the token's claims | claims, roles [admin, editor] (realm first, the app's client), auth_time UTC; none: {}, [], None; a rule over roles admits the admin only; `claims=[...]`: `TypeError` |
| 1.1696 | The claims are the server's verified token's | verified once per token, a copy each time; a failing one {}; no token {}; an expired one never kept; the resolver reads the session's own token |
| 1.1697 | A card shows a safe picture, an icon and is one link | pictures: /static and https kept, javascript: and // dropped on the server; only addresses open; `data-lex-card-link`, `alt=""`, the stylesheet's stretched link; unknown icon, bad field refused |
| 1.1698 | One box searches several tables, each on the server | "ada": the handler asked for ada, the other matched (Ada-7); one search box on the page; an unknown feed nothing; 300 chars cut to 200; a table opened later starts with the text |
| 1.1699 | Shortcuts press a region's buttons and never the browser's keys | group, `aria-keyshortcuts`, modifier, field, list box and Enter-on-control guards, disabled skip; Tab, Escape, Space, Home, PageDown, ctrl+s, F5, two letters, a key twice, a link, no label: refused |
| 1.1700 | A shortcut's button keeps its server rules | a region over the rule-guarded purge builds with its event; purge runs for the admin only |
| 1.1701 | A page without the record leaves the file | report-7.pdf prepared on fund 7; /i2/funds and /i2/tools/3: still in the area; back on fund 7: offered |
| 1.1702 | A record-bound export outside a page lex-app builds is refused | no route or address: `PageError` naming ui.raw_build and "leave `record=` out"; with an address: builds, its route learned |

**Scenario range:** 1.1680 – 1.1702. **Test file:** `lex/test_project/tests/init/test_1ig_ui_family_i2.py`. **Type:** U. **Status:** ✅ Complete (2026-12-01). Batch: [1ig](batches.md).

### 1ih. Final review fix B13: a filtered column with too many values drops its dropdown, not the table ✅

A `@ui.rows` table whose filtered column comes to hold more than 50 values (R60, decision S6-DC2).

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1750 | Too many values drop the dropdown, not the table | 60 funds filtered by `fund` and `status`: open and two rereads show 60 rows (25 on the page), no failed outcome; `choices` has `status` (All, closed, open) and no `fund`; `crowded == ["fund"]`; one warning naming `CrowdedB13.funds` and "'fund' has 60 different values" |
| 1.1751 | A choice on the grown column is let go | 10 funds: `status=open`, `fund="Fund 003"` → "Row 3"; grown to 60 and reread → 30 rows, `chosen == {"status": "open"}`, filters `["status"]`, `crowded == ["fund"]`; shrunk to 10 and reread → `crowded == []`, 11 fund options, 5 rows |
| 1.1752 | The dropdown is drawn only while its column offers it | the built table: `filter_fund` and `filter_status` each inside a `Cond` on the state's `crowded` |

**Scenario range:** 1.1750 – 1.1752. **Test file:** `lex/test_project/tests/init/test_1ih_ui_crowded_filter.py`. **Type:** U. **Status:** ✅ Complete (2026-12-01). Batch: [1ih](batches.md).

### 1ii. Final review fix B12, fix round 1: the B12 review's minor findings ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1821 | Reveal pairs are checked on a page with a dialog | a tool whose "Note" button opens a `ui.dialog`: the pair builds with the dialog; a typo'd reveal → `PageError` naming "Correction" and `` `Corrections` ``; a hidden section without a reveal → `PageError` naming `ui.reveal` |
| 1.1822 | Coming back after a dead process keeps what the job wrote | writer job wrote "first" into `B12rShown`; calm page opened (reset waits); `runs.BOOT` another process, writer page opened again: still "first" |
| 1.1823 | Stop for a job that stops through its state's methods | `return self._steps()` (generator method), a helper calling `self.progress`, a helper's helper: `can_stop` True and `ui_cancel` drawn; a helper doing neither: False, no `ui_cancel` |
| 1.1824 | A code piece holding a name is filled, never translated | "Run `lex {cmd}` now." with "check" and with a state value: no `rfdsI18n.t("lex {cmd}"`, `"lex "` and the value inside the code, the words around translated |
| 1.1825 | A held reset waits at most HOLDING_SECONDS | a `_ui_holding` stamp: kept at an open HOLDING_SECONDS - 60 later, cleared at HOLDING_SECONDS + 1 |
| 1.1826 | A catch-all reaches a handler as a browser sends it | `/b12r/docs/[[...splat]]`: `/b12r/docs/a/b` → `{"splat": ["a", "b"]}`, `/b12r/docs/x` → `{"splat": ["x"]}`, `/b12r/docs` → no `splat` |

**Scenario range:** 1.1821 – 1.1826. **Test file:** `lex/test_project/tests/init/test_1ii_ui_b12_review_round_1.py`. **Type:** U. **Status:** ✅ Complete (2026-12-01). Batch: [1ii](batches.md).

### 1ij. Final review fix B13, fix round 1: Stop only for a job whose own run can stop ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1827 | Stop only for a job whose own run can stop | `for chunk in self._chunks()`, `",".join(self._names())`, `list(self._chunks())`: `can_stop` False, no `ui_cancel` drawn; `return self._chunks()`, `return self._delegate()` (returning `self._chunks()`), a loop over `_ticking` (which calls `self.progress`), a yielding body: `can_stop` True, `ui_cancel` drawn |

**Scenario range:** 1.1827. **Test file:** `lex/test_project/tests/init/test_1ij_ui_b13_review_round_1.py`. **Type:** U. **Status:** ✅ Complete (2026-12-01). Batch: [1ij](batches.md).

### 1ik. Family I1, fix round 1: follow-ups only from their handler, values on the server, live forms after a navigation ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1828 | A follow-up dialog opens only from its handler | raw `ui_dialog` on TELL's/NOTE's overlay id with the browser's values: nothing opens, no check; NOTE's submit (dialog and straight): nothing; Note pressed → NOTE opens, submit receives ("secret-key-42", note) once; sent straight again: nothing |
| 1.1829 | A backend that only learned the page refuses the browser too | main() with DESK_NOTE (no check) in overlays=, compiled elsewhere, learned at `declare.install`: raw `ui_dialog` on the compiled id and the submit sent straight run nothing; Add's follow-up opens that id, submit receives 7 |
| 1.1830 | A follow-up's values never reach the browser | no update holds "secret-key-42"; `ui_asking_args` [] for NOTE and TELL |
| 1.1831 | A dialog field named ack keeps its value | ACK (field `ack`, no acknowledge=) and MERGE (field `ack` + one box): both submits receive `ack` as entered; `dialogs.TICKS` starts with `_` |
| 1.1832 | The first change after a navigation runs its handler | mount start before `ui_open`: missing [region, name] kept, Asia runs region_changed, line [name]; a visit without a start: Europe runs it (empty-form baseline) |
| 1.1833 | Line breaks count as the browser counts them | `max_length=5`: "ab\r\ncd" reaches the handler as sent; "ab\r\ncde" → "At most 5 characters." |
| 1.1834 | A live handler never receives more rows than max | `max=2`: four rows → `[]`; two rows → the two |
| 1.1835 | Each live form waits on a timer of its own | two live forms: no `debounce` on `ui_form_live`; `lexLiveTimers[<form id>]`, one per form, different, 300 ms |
| 1.1836 | Rows and counters show what the state holds | repeat cells: choice `String(value)`, date `.slice(0, 10)`, datetime `lexWallTime`; counter `String((note) ?? '').length` |
| 1.1837 | Follow-ups matched by name; registries follow the build | a page function declaring its dialog anew: both builds pass, a third copy opens; SECOND (same title, fields and submit, another body) opens, not FIRST; a live form's page rebuilt without it: `Harness.fill` raises |
| 1.1838 | A live handler in a dialog knows the dialog's record | PICK on row 5: `fund_changed(5, values)` sets classes [B5]; submit (5, values); `on_change=` taking only values behind a button passing one → PageError |
| 1.1839 | A review's boxes are worked out again at Confirm | P-1: a finding appears before Confirm → job not run, review closed, "This review is no longer current. Open it again."; P-2 unchanged → runs once |
| 1.1840 | A big file field has an area of its own | `max_files=500`: own area (5000 MB), shared forms area stays 200 MB, two files dropped land in the field's area; a small field uses the shared area |
| 1.1841 | A dialog titled by an empty state value still has a name | `rx.cond(heading != "", heading, "Save the heading")` |
| 1.1842 | One harness's failed start does not refuse the next one's handlers | a raw page failing at `learn_all_raw` inside a harness: `poke` refused there; runs in the next harness; `leave` start verdicts as before |
| 1.1843 | A follow-up's submit is never shared with a plain use | SHARED (no check) in overlays= with its submit also on a button's ask= → PageError naming ui.open_dialog |

**Scenario range:** 1.1828 – 1.1843. **Test file:** `lex/test_project/tests/init/test_1ik_ui_family_i1_fix_round.py`. **Type:** I (U for the build checks). **Status:** ✅ Complete (2026-12-02). Batch: [1ik](batches.md).

### 1il. Family I1, fix round 2: a follow-up's values are the server's through a button, a live handler and the page ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1844 | A check-less follow-up behind a button with page values is refused | FIRST: overlays= page then a button passing `IlDesk.picked` → PageError; SECOND: the button page then the overlays= page → PageError; both name check= and ui.open_dialog |
| 1.1845 | A button opens a follow-up only with its own values | PINNED (no check) in overlays= and behind `ui.button("Note", "k-3", opens=)`: `ui_dialog` with "k-999" opens nothing, with "k-3" opens it, submit receives "k-3"; CHECKED (check=) behind a state-value button builds |
| 1.1846 | A dialog's live handler runs only for the open dialog, with its values | PICK open for 5: `fund_changed` sent straight with 999 runs with 5; with 777 after the close: nothing; open again, bob signs in on the tab: nothing |
| 1.1847 | A follow-up's value never shows while its submit runs | SECRET opened with "secret-run-7" and sent: submit received it; `ui_running` was sent, no update holds the value |
| 1.1848 | A follow-up left for one person never opens for another | the handler's run another person's than the tab's (`handlers.context.user_id_of` → "someone-else"): nothing opens; the tab's own person: OWNED opens |

**Scenario range:** 1.1844 – 1.1848. **Test file:** `lex/test_project/tests/init/test_1il_ui_family_i1_fix_round_2.py`. **Type:** I (U for the build refusals). **Status:** ✅ Complete (2026-12-02). Batch: [1il](batches.md).

### 1im. Family J: row handlers, a form's second button, forms in steps and sections, server rows, a search the address starts ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1849 | A row field's handler runs for the rows that changed | order lines: Paper → `item_changed(0)`; a customer change → nothing; rows 1 (empty) and 2 → `item_changed(1)`, `qty_changed(1)` with None; row 0 emptied → nothing; two rows at once → 0 then 1 |
| 1.1850 | A row handler sent straight runs only for a row the values hold | row 5, "0; x", -1, True → nothing; row 0 → runs with qty None; on_change= taking only values, the submit, in a dialog → PageError |
| 1.1851 | A form's button acts on what it holds without sending it | valid → `save_template` typed, nothing sent/done/refused; "two" and an empty customer marked at their fields (submit's key), handler not run; cleared by the next; Refuse → toast |
| 1.1852 | The buttons are drawn, declared rightly, and leave the files | two `data-lex-form-button`s with `rfdsFormEntries`; job, (key, values), the submit, confirm=, a link, a wizard → PageError naming buttons=; Peek reads a.txt, the submit still takes it |
| 1.1853 | ui.fields in a step is live and takes files | Set up: missing [fund] → []; `fund_changed` sets the note; jan.txt read on drop; submit takes North and goes to ?step=decide |
| 1.1854 | A locked step's form refuses its handlers and its drops | Decide locked: drop refused at the field with the reason, nothing staged; submit, button, on_change → toasts, nothing ran; set up → drop 202 and read, draft and decision saved |
| 1.1855 | ui.fields in a record section; refused where it cannot be | live form with "Save" and missing line; region_changed; name marked then saved; no submit, a reviewed job → TypeError; key twice, in ui.each, in a dialog body → PageError |
| 1.1856 | Server rows edited in place and checked per row | 20 slots with `steps.N` and `steps.N.__key`; `{valuation: date, basis, note, copies: 3, final: True, year: 2026}` in order; empty date, "Other", "three" marked at their rows |
| 1.1857 | Rows that moved or are malformed are never filed under another row | swapped or missing key → "These rows changed..." and nothing saved; a key with a space, kind file, a key twice, more rows than max= → 4 toasts; other state, a list, max=51, in a repeat → refused |
| 1.1858 | A setup, decisions and a confirmation are one page | two forms, the `choices.0` slot, the question; Send before deciding → "Decide each statement first."; after → job runs for South |
| 1.1859 | A search box starts from the address and writes it back | `/t1im/find?q=Ada` → ui_found Ada, table query Ada, handler asked; Grace → a script setting q; a visit without q → {}; 300 characters → 200 |
| 1.1860 | Parts follow the search box | hint under `rx.cond` on the box's text; People mounted while searching, drawn once `total_rows` > 0 ("contents"); a box not shown, a table not searched, one built later, a tab → PageError; found_in("people") → TypeError |
| 1.1861 | Server rows in a live form | missing [steps] while the required date is empty, then []; the live handler gets copies None and every other row as typed |

**Scenario range:** 1.1849 – 1.1861. **Test file:** `lex/test_project/tests/init/test_1im_ui_family_j.py`. **Type:** I (U for the build refusals). **Status:** ✅ Complete (2026-12-02). Batch: [1im](batches.md).

### 1in. Family J, fix round 1: a form's checks read the submit's state, typing keeps the visit, dropped and malformed rows ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1862 | A button on another state is checked as the submit | `InTemplates.save_template` beside `InClose.close`: empty required row, "zz", a basis only InTemplates offers → marked at `InClose.close|rows.0/rows.1/basis`, nothing saved; valid → the submit's rows typed |
| 1.1863 | Live handlers on another state read the submit's rows and options | `basis_changed`: "Liquidation" → None, "Fair value" → kept, the submit's rows typed; `line_changed(0)`: None, then "Fair value" |
| 1.1864 | Typing in a query= box, then moving a step, keeps the visit | "Grace H*" typed; step two clicked: the redirect keeps q, `ui_visit` unchanged, file, field message, revealed section and box text held |
| 1.1865 | Typing, then a reconnect, keeps the visit | "Ada*" typed, browser `?q=Ada*` vs server `%2A`; hydrate + ui_open on a new socket: same visit, all held |
| 1.1866 | A page rebuilt without query= forgets its box parameter | `forget_built` + rebuild without query=: `?q=Ada` → box empty; typing writes no replaceState |
| 1.1867 | Rows the server dropped refuse the field | last row gone → "These rows changed..."; a key under slot "x" → same; nothing saved until sent as drawn |
| 1.1868 | Malformed rows in a live form are refused by outcome | key "a b": no raise, `ui_missing` [], log names the form; submit → nothing ran, one toast |
| 1.1869 | A row handler runs at most once per changed row, up to max= | three rows → runs 0, 1, 2; four rows (max=3) → nothing |
| 1.1870 | A form's button marks nothing under its own key | Keep runs; `ui_done`/`ui_sent` empty for the submit's and the button's keys |
| 1.1871 | A form's button sits where any button may | a part failed at start (`leave._UNKNOWN`): Share (built in buttons=) runs; a handler no page shows → one toast, nothing ran; Keep in a locked step's `ui.fields` and in another form's buttons= → PageError in both orders |

| 1.1872 | A step clicked before the search reaches the address keeps the visit | "Grace" typed, step two clicked from the address without q: the redirect carries q=Grace, same visit, all held; then the locked third step (q in the address) → toast, step two stays; `?…&fund=7` → a new visit (re-review R1-1) |

| 1.1873 | A link to the same steps page with another search is followed by the box | opened at `?q=Ada` → box and table Ada; link `?q=Bob` → box and table Bob, same visit, revealed kept; `?step=two` → Bob kept; a steps page without a box at `?q=x&step=two` → a new visit; a box page without steps reconnecting at `?q=Cy` → same visit, box Cy (re-review R2-1) |

**Scenario range:** 1.1862 – 1.1873. **Test file:** `lex/test_project/tests/init/test_1in_ui_family_j_fix_round.py`. **Type:** I. **Status:** ✅ Complete (2026-12-02). Batch: [1in](batches.md).

### 1io. Family K: a job's bar where the page places it, items and rows of several parts, a button that is the item's value, a search that says it found nothing ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1874 | A job's bar follows the run another handler started | `ui.job_progress(KoBar.prepare, label=)` built with its key, label and `ui_cancel`; an action hands on to the job: the tab's run ("Part 1 of 4") is still there after a reload, absent in another tab; Stop ends it at its next yield (`prepared` stays False), nothing left running |
| 1.1875 | A job's bar is one per job and only for a job | a job without a yield: no Stop, "Working"; an action, a queue, a blank label → TypeError; in `ui.each` → PageError "one per job" |
| 1.1876 | An item's parts are one group checked against the items | one `data-lex-item` group keyed by id, the item's lines; Open, Note (ask=), Archive (a job, confirm=) run for "b"; "gone", a dropped "a" and a pick for "gone" → "This item is no longer here." (5), nothing ran |
| 1.1877 | An item's group is a list of parts | an empty list, a list in the list, a section, a string → PageError; one handler keyed by two lists → PageError "another list" |
| 1.1878 | A row's parts sit beside its input, checked against the rows | one `data-lex-row-beside` foreach, the rows grid, 20 slots, slots keyed by key/kind/value/options; Remind and Accept run for "valuation", "gone" → "This item is no longer here." (2) |
| 1.1879 | A hidden row is still saved and checked, its problem named | hidden copies 3 saved with the date; "x" → slot marked and "Rows the filter hides need attention: Copies.", nothing saved; shown → slot only; the filter hides "copies"; hidden "yes" → one toast |
| 1.1880 | A button that is the item's value opens its dialog for that item | `data-lex-value-button`, the title as fallback words and name, "{title}: {value}", one dialog; opened for "b": check ran for "b" only, North saved for "b"; a table cell's `show=` button; confirm= with the item's label → PageError naming opens= |
| 1.1881 | A search that found nothing says so in the part's place | `data-lex-nothing-found` with the sentence and the box's text, reading the table's loading/error/loaded_at/query/total_rows; "Zed" searched → query Zed, 0 rows, read, no error |
| 1.1882 | Nothing found on a record section; what otherwise= takes | the line in the section's place; " ", 3 → TypeError; "{who}" → ValueError |
| 1.1883 | A cell holds a tag beside its text | tags on the identity cell (table and card) and the city; the tag field reaches the browser, not searched; a model table → PageError; a number, a show= column, its own field, "the records" → ValueError |

| 1.1884 | A value button's dialog opens and submits only for an item the list holds | no `check=`: "zzz" → nothing opens, "This item is no longer here."; "b" opens, South saved for "b"; "a" sent after it left → nothing ran; the submit sent straight for "zzz" → nothing ran (review K-1) |
| 1.1885 | A keyed list's handler used anywhere else stops the build | keyed then a plain button on another page, plain then keyed, a keyed `opens=` dialog then a plain button opening it → PageError naming the list and both places; the same page again → no clash (review K-2) |
| 1.1886 | A page built again forgets its keyed lists | "zzz" refused; `forget_built` + rebuild unkeyed → "zzz" runs; a plain button elsewhere builds (review n-1) |
| 1.1887 | otherwise= fills {text} only | "No {0} or { text } for “{text}”, it's {who}." builds and formats (RFDS ICU) to "No {0} or { text } for “Ada”, it's {who}." (review m-1) |

| 1.1888 | A table cell's button acts only on a row the table holds | no `check=`: "zzz" → nothing opens; "a" opens, South saved for "a"; the submit sent straight for "zzz" → nothing ran, 2 refusals; a cell's button on a model table → PageError (re-review R1-1) |

| 1.1889 | A cell button of a table keyed by another field is checked by that key | `key="code"`, buttons passing `row["code"]` and `row["id"]`, no `check=`: "zzz" → nothing opens, straight sends run nothing (4 refusals); "N-1" opens and saves for both (re-review R2-1) |

**Scenario range:** 1.1874 – 1.1889. **Test file:** `lex/test_project/tests/init/test_1io_ui_family_k.py`. **Type:** I (U for the build refusals). **Status:** ✅ Complete (2026-12-02). Batch: [1io](batches.md).

### 1ir. Batch L: a state's value in date and percent fields, another state in a search, money in a review, a search's values in a test, a foreign key's label ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1950 | A state's value in date, percent and number fields renders and round-trips | `ui.fields` (date, percent, number `value=State.x`) and `ui.repeat(value=State.rows)` compiled through Reflex's page plugins and memo modules: no component reads a state before declaring it; sent back → a date and numbers, the rows by row |
| 1.1951 | A searched choice's rows handler reads another state | `self.state(IrDesk).favourites` in the background search: matches with the favourite first, no failure at the field, the other state unchanged |
| 1.1952 | A review's money and numbers are formatted as everywhere else | facts carry `value`/`shape`/`currency`: money EUR, money home (""), percent, whole, number, date, bool, text in a money fact as text; a money `ui.stat` too; the dialog draws `rfds-money`/`rfds-number`/`rfds-percent` |
| 1.1953 | Harness.search sends the form's values as the browser does | `values={"region": "south"}` → Cedar, handler got {region: south}; after `fill` (north) → Birch, Alder, no note; a text box or a later box in values= → ValueError; values= for a handler without `values` → ValueError |
| 1.1954 | A foreign key column shows a field or a function of the related record | `related="code"` → ACM, BET (key kept, sorted by key); a function → "ACM: Acme Ltd"; none → str(record); not a foreign key, no such field, a rows table, with kind= → refused |

**Scenario range:** 1.1950 – 1.1954. **Test file:** `lex/test_project/tests/init/test_1ir_ui_batch_l.py`. **Type:** U (1.1950), I (1.1951-1.1953), E (1.1954). **Status:** ✅ Complete (2026-12-02). Batch: [1ir](batches.md).

### 1is. Batch L, the bare look: the frame's name, page margins, a fact's label, a card's labels, a locked step's line, a card's link, the light frame ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1955 | The frame's product name is drawn in the chrome's colour | `.rfds-header-product` in `.lex-header-home`; `html .rfds-header .lex-header-home` rules; the name inherits the chrome's colour |
| 1.1956 | A record and a list page stand in RFDS's page margins | both start with `rfds-page-content` |
| 1.1957 | A fact's label keeps its words and its help on one line | `data-lex-fact` ×2, `minmax(0, max-content)` (not 40%), label text nowrap; the record header takes the page header's width |
| 1.1958 | A card's labels never break inside a word; its status shows once | dl `minmax(min-content, max-content) minmax(0, 1fr)`, dt no breaking, dd wraps; no "State" fact |
| 1.1959 | One quiet line says why the next locked step waits | one `data-lex-step-locked="next"`, both reasons in it, each counted while the open step is before it; the stepper's 'locked' marks |
| 1.1960 | A card's link reads as a link; a row's stays a small button | `rfds-link` among the card's actions; none in a table row's |
| 1.1961 | The frame opens light whatever the browser prefers, and says so | `default_color_mode` light; look.md says the preference is not consulted |

**Scenario range:** 1.1955 – 1.1961. **Test file:** `lex/test_project/tests/init/test_1is_ui_batch_l_look.py`. **Type:** U. **Status:** ✅ Complete (2026-12-02). Batch: [1is](batches.md).

### 1it. Batch L, review round 1: a state's value in every field of every form, a foreign key's label the person may not read or see ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1962 | Every field kind in every form declares the states it reads | text, number, money, percent, date, datetime, year, bool, choice, choices with `value=State.x` in a form, a wizard step, `ui.fields` (section, page step), `ui.repeat(value=)`, `ui.field_rows`, a dialog: no component reads a state undeclared or before its declaration at render; a component reading the state only through a bound setter declares it |
| 1.1963 | A field the person may not see, or a failing function, keeps the name | `related="code"`: OPN; the vendor read without its code → its name; a function raising on OPN → its name, a warning naming ValueError (not the text), the read goes on |
| 1.1964 | An unreadable related record keeps its name | the vendor the person may not read → its name, never HIDDEN; the readable one → OPN |
| 1.1965 | Sort and search stay the key's and the model's own text, and the docs say so | search_field `note`; "OPN" finds 0, "order 2" finds 1; sorted by the key; tables.md's sentence |

**Scenario range:** 1.1962 – 1.1965. **Test file:** `lex/test_project/tests/init/test_1it_ui_batch_l_review.py`. **Type:** U (1.1962), E (1.1963-1.1965). **Status:** ✅ Complete (2026-12-02). Batch: [1it](batches.md).

### 1iu. Batch M: a refusal shown in place offers its button; one section, a wide table, a searched grid ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1966 | A refusal's button is checked, and a press's toast carries it | `Refuse(action=)` holds ("Reload page", the handler, ()); a link, a button that asks first, a hidden one, a value that is no plain value are refused naming `ui.Refuse(action=)`; the toast: title, sentence, the button sending the handler |
| 1.1967 | A table's refused read offers the button; the server runs it | `error` the sentence, `refused_offer` "Reload page", the handler only in `_refused_offer`; `run_offer` runs it; a read that succeeds clears both and `run_offer` runs nothing; the built table draws Try again and the button bound to `run_offer` |
| 1.1968 | A part's refused load offers a button run under its own requires= | `ui_failed`/`ui_offers` at the load's key, `[id, [7]]` in `_ui_offers`; `ui_offered` runs `restore(7)` with the permission, is denied without it; an unknown place runs nothing; a new run clears; the section draws it beside Try again |
| 1.1969 | A form's refusal shows its button above the submit | `ui_refused` kept, `ui_offers` at the handler's key, no toast; `ui_offered` runs `reload_page`; the button inside the refusal, before the form's actions |
| 1.1970 | A rule's ui.Refuse(action=) on a page's notice and a guarded press | compiled page: the notice and the button; south (returned) and east (raised): the rule's sentence and "Reload page" at `page:<route>`; the press runs `reload_page`; north: nothing; the guarded press denied, its toast offering the button; a model table and a rows table on the page refused by the rule: the sentence, the button, `run_offer` runs it |
| 1.1971 | A record of one section draws no "On this page" | one section: no `rfds-object-nav`; one shown by a state value builds; two sections keep it |
| 1.1972 | A wide table's text columns share the width before it scrolls | text cells `white-space: normal` (no break inside a word); `rfds-num` cells nowrap; the all-cells nowrap rule gone |
| 1.1973 | A searched grid that found nothing says one line | the grid's "Nothing matches “{text}”." under the search's text; with a `found_in(otherwise=)` part only that part's sentence; an unsearched grid keeps "Nothing has been added here yet." |
| 1.1974 | The docs say it | clicks.md (the button where refusals show, the error page leaving it out, its own requires=), on-open.md, permissions.md, one-record.md, tables.md, list.md |
| 1.1975 | An offer goes with its visit, runs once and only on its page | a part's button pressed twice runs once; a new visit keeps only a kept form's offer; pressed from another page nothing runs (taken); back on its page once, then nothing |
| 1.1976 | A toast's offer lives as long as the toast | no offer at the refused press's key; `toast:1` runs once; a newer refusal toast replaces it; the next press and `ui_offer_drop` take it; a close names a toast's place only; the toast sends the place, `onDismiss` drops it |
| 1.1977 | A table's offer runs once for its person on its page | two presses run once; another person (`context.set_user_id_of`) runs nothing and the offer drops; another page runs nothing |

**Scenario range:** 1.1966 – 1.1977. **Test file:** `lex/test_project/tests/init/test_1iu_ui_batch_m.py`. **Type:** U. **Status:** ✅ Complete (2026-12-03). Batch: [1iu](batches.md).

### 1iv. Batch T: the reference design as lex.ui's default look ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.2000 | The stylesheet carries the reference tokens, light and dark | each mode's block: canvas, panels, ink, muted, line, soft, accent, its ink, link, focus, selection, the statuses and tints, the table header = the reference's values; `--lex-*` copies of every token; no colour in theme.py, lex_rfds.css or lex.ui's page modules |
| 1.2001 | No teal accent anywhere lex.ui draws | no LEX teal / RFDS cyan in the stylesheet or the embedded layout; ticks, selected rows, chips, progress, primary button, focus, indicator and track read the accent; RFDS's brand is the accent; the docs frame's accent is the blue, no teal |
| 1.2002 | Inter and IBM Plex Mono at the reference's sizes | Google Fonts stylesheet (Inter 400-700, IBM Plex Mono) in every page's head; RFDS and Radix families; body 15px/1.55; tabular numbers; table header 0.75rem semibold |
| 1.2003 | Frame, cards, buttons, inputs, tables and badges take the reference's shapes | white header; soft navigation with a white semibold pill (no bar); 1px line, 10px, no elevation; buttons 7px, 11px, 0.84rem 500, white with a line, 45% greyed; inputs 7px with a line; tables 8px, group rows soft semibold; round chips; the shape tokens |
| 1.2004 | Notices, steps, switches, progress, dialogs and toasts take the reference's look | the tone's words on its tint (notice, badge); step boxes (ok, accent, faint); the next bar a line, no band; switch 28x16 accent/line; progress 6px; a fact's label above its value; dialog 12px with the shadow; toast tint |
| 1.2005 | LEX_UI_ACCENT changes the accent and nothing else | accent, hover and tint follow `#7a3ed6` in both modes (dark: `LEX_UI_ACCENT_DARK` when given); the brand too; other tokens the reference's; `purple` refused with the way to write it |
| 1.2006 | look.md documents the tokens, dark mode and the override | the token module's path; every token with its light and dark value; Inter, IBM Plex Mono, 15px; the shapes; LEX_UI_ACCENT(_DARK); no navy |
| 1.2007 | A status word a row does not carry draws nothing instead of throwing | the browser's tone lookup and "is there a word" on an undefined value (node): "neutral", false, no throw; every toLowerCase a grouped status/tag table draws reads `String(... ?? "")`; no card of dashes for a group row in the narrow view |
| 1.2008 | Cancel and the other buttons first, the primary last, on the right | `forms.footer`: others before the primary, `data-lex-footer` dialog/form; no page module calls `form_actions` directly (next bar aside); dialog footer right-aligned, a form's primary at the right end |
| 1.2009 | A value refused in a form or dialog is red, a refused press stays amber | the form/dialog refusal is RFDS's danger message, never warning; look.md says the rule |
| 1.2010 | The selection toolbar reads "N selected · Clear", its first action primary | Clear named "Clear selection" for a screen reader, the dot; one primary action on the ticked rows, the first; count semibold, Clear in the accent |
| 1.2011 | A navigation entry shows an icon only when its page gives one | no letter while the words show; 768-1279px the navigation stays open with its words |
| 1.2012 | A toast's close sits on the right inside it | a plain x in the toast's colour, right: 8px, room left for it |
| 1.2013 | A danger button's words read at 4.5:1 in both modes | WCAG contrast of `on-bad` on `bad`, light and dark; the rule draws them so |
| 1.2014 | A locked step's words read at 4.5:1 with its lock | the muted colour, no opacity on any locked rule; the lock (marker) muted; muted on panel ≥ 4.5:1 light and dark |
| 1.2015 | A project's accent reads at 4.5:1 in both modes, or the log says so | `#7a3ed6` alone: a worked-out dark accent ≥ 4.5:1 on dark panel and canvas, buttons' words white or ink ≥ 4.5:1, no warning; `#c9dcff`: used as given, ink words, one warning naming LEX_UI_ACCENT and its ratio; a too-dark LEX_UI_ACCENT_DARK named; look.md's sentences |
| 1.2016 | An input's focus is a 2px accent outline at 3:1 | the focus rule's outline is the accent, not its tint; accent on panel ≥ 3:1 both modes |
| 1.2017 | A group is a heading card in the narrow view | the cards hold the group's card, tick, toggle, own cell, action and "Show N more" card; no rule hides a group's card |
| 1.2018 | look.md says where the fonts come from and how to self-host | Google Fonts (fonts.googleapis.com); "Self-hosting is not a setting yet"; `@font-face` |

**Scenario range:** 1.2000 – 1.2018 (1.2014 – 1.2029 reserved for this batch's review rounds). **Test file:** `lex/test_project/tests/init/test_1iv_ui_theme_look.py`. **Type:** U. **Status:** ✅ Complete (2026-12-03; rounds 2 and 3 the same day). Batch: [1iv](batches.md).

### 1iw. Batch S: what a bare lex.ui app showed the day before a showcase ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.2030 | A guarded page waits for the server's decision and still refuses | until the opener answered: a loading state, neither the page nor the notice; RFDS's check inside; yes for a person with the grant (her load ran), no without (no load); another page's answer dropped; the navigation's placeholder until `ui_frame_decided` |
| 1.2031 | The overview draws the project's dashboard without a round trip | `main()` under `LexDashboardState.overview` (no model in the address, false before the address is known); its load on mount; a model's view still waits for resolve |
| 1.2032 | A date-time shows its day in lex-app's time zone | a date column's cells (offset text, aware datetime, no offset, a date) are days, 23:00 UTC is the next day in Berlin; UTC; the browser's day (node); a fact and a stat |
| 1.2033 | `fields=` keeps the record's key | `self.api.list/all(fields=["name"])` keep `id`; a table keyed on id reads them |
| 1.2034 | No count and no rounding note while the rows load | the toolbar's count and RFDS's footnote drawn only once `loaded_at` is set |
| 1.2035 | A record opened from cards has its parent, a run its name | `open="page"` cards' record under the list its route extends; the run's crumb: lex-app's name, the first past-runs column, "Run {run}" |
| 1.2036 | Text columns take the free width, short ones their content | no fixed width for a name; `rfds-num` cells 1%; the row's name keeps a least width; a code stays narrow |
| 1.2037 | Whole numbers show no decimals; a small money stat reads compact | `digits_of` per value (node); a number column and a fact; `digits=` wins; a money stat under 1,000 whole |
| 1.2038 | A step's main action is primary; a danger beside the primary is quiet | the step's first button primary (a copy); a step's form keeps one primary; the header's danger outlined |
| 1.2039 | A calculation's form stands in line with its past runs | no narrow form column on a calculation page; a plain form stays narrow |
| 1.2040 | The toolbar keeps the order filters were written in | chips, then the dropdown, then the switch |
| 1.2041 | A field taking one file is worded for one | "Drag a file here or choose one", "Choose a file", "One file, up to {size} MB"; several keep the plural |
| 1.2042 | The header status gives way on a phone; figures wrap evenly | `data-lex-header-status` hidden below 520 px; `data-lex-stats-of` and the container rules (4, 2+2, 1) |
| 1.2043 | A card's status stays top right; cards in a row are even | `data-lex-card-top` no-wrap row, the status kept at its size, each card fills its row |
| 1.2044 | A section's help stands after its title; a progress cell has no label | `data-lex-titled` (record and alone); no `rfds-progress-bar-label` in a cell, the bar keeps its name |
| 1.2045 | An empty search box offers nothing to clear | the clear slot drawn only while the box holds text (a box, a table's) |
| 1.2046 | A watching job's bar hides Stop; on_end runs without a workspace | `stop=False` no Stop; `stop=` takes True/False; `on_end` ran with "done" |
| 1.2047 | A refusal in place is amber, a failure red | `ui_failed_refused`; a section's warning and danger branches; a table's `refused_read` true for a refusal, false for a failure |
| 1.2048 | A reload waits for a fresh answer | the browser's answer counts only on its own connection (`ui_access_for` against the router's session id); a second connection is answered again |
| 1.2049 | A guarded page always gets an answer | a requirement that is no permission string refused when declared; a guarded page answered "no" for a person without the grant |
| 1.2050 | A page load reads the grants once | one read; RFDS's `ui_permissions` filled in the same event; no second hand-off |

**Scenario range:** 1.2030 – 1.2050 (1.2048 – 1.2050: the review's minors). **Test file:** `lex/test_project/tests/init/test_1iw_ui_batch_s.py`. **Type:** U. **Status:** ✅ Complete (2026-12-03). Batch: [1iw](batches.md).

### 1ix. Batch N: forms, field rows, files and four small parts an internal tool needed ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.2051 | A side button needs only the fields it names | `ui.button(needs=["title"])` in `buttons=` runs with the title alone (other required fields empty, no rows); no title is marked at it; a bad date still marked by its kind; "Still missing:" drawn; an unknown name stops the build |
| 1.2052 | Enter does not send a form that says so | `enter_submits=False` on `ui.form` and `ui.fields` draws the key handler; node: Enter stopped in a one-line input only |
| 1.2053 | A repeat takes the app's cap and says it | `max=120` takes 120 rows, refuses 121 in words at the rows; "At most N rows." beside Add (20 by default); `max=501` refused |
| 1.2054 | A row's choice keeps what the person typed | `"allow_new": True` draws the combobox that offers it; the option saved as itself, the text with spaces collapsed; over 200 characters marked |
| 1.2055 | A refusal marks the fields it names | `ui.Refuse("", fields={...})`: a row slot and a field carry the server's words; an unknown name marks nothing; "Check the marked fields." above the submit |
| 1.2056 | A menu may open from an icon | `ui.menu(icon="ellipsis")` is RFDS's icon button named by its words; without, the labelled button; `icon=` checked |
| 1.2057 | A key figure carries a note and may span two columns | `note=` is RFDS's footnote; `wide=True` marked and spanned by the stylesheet; `wide=` checked |
| 1.2058 | A tool's lists, captions and preformatted lines | `ui.messages(marked=True)` draws list, caption and pre blocks (written and state lines); node's splitter and the server's agree; unmarked lines are not split |
| 1.2059 | Raw code and lex.ui run one at a time | `ui.hold.take` granted then refused while held; a lex.ui action refused in the hold's words, run once released; the raw side sees an exclusive job's words; `ui.hold.shown` a browser value |
| 1.2060 | A row is its value as a button that opens its dialog | `ui.field_rows(opens=)`: one dialog over the rows; an empty required dialog row marked "Fill this in."; the dialog writes the value the handler gets (never the browser's); an unknown key opens nothing |
| 1.2061 | A file limit follows a value the server holds | `max_mb=State.limit_mb`: the hint says it; a drop over it refused in words, taken once the value grew; the send refuses it once the value shrank; another state's value stops the build |
| 1.2062 | A whole file is checked with its SHA-256 | `check_file(file, held)` gets each whole file with `.sha256` and the held files; a duplicate refused in its words; the handler gets the files with their SHA-256 |
| 1.2063 | Leaving may Save and continue | `guard="save"` draws lex-app's guard with three answers fed the form's sends and answer; node: sent leaves, a new answer or 30 s stays, else waits; a job's form refused; `guard=` checked |
| 1.2064 | A draft is kept for its tab, person and page only | `ui_draft_keep/ask/drop`: only the draft fields come back (no `draft=False` field, file or stranger name); another tab, page or person gets nothing; a refused send keeps it, a sent one and Discard drop it; over 256 KB not kept |
| 1.2065 | Each file of a drop is the field's as it arrives | `one_by_one=True`: the browser told 1, 2, 3 files as they arrive; a wrong fourth refused, the three stay; without it the drop is refused whole; one file refused |
| 1.2066 | A dialog's check refuses and offers a reload | `ui.dialog(check=)` raising `ui.Refuse(action=ui.button("Reload page", ...))`: the dialog stays closed, the toast offers the button by its place (`ui_offered`), the server runs the handler, the next opening opens |
| 1.2067 | An e-mail field takes an address and refuses anything else | `kind="email"`: the browser's e-mail input (type, inputmode, autocomplete); the address saved trimmed; four wrong shapes marked in the kinds' words; empty and required "Enter a value." |
| 1.2068 | Every draft ask is answered; a draft stays at its address | between two records of one route: the first ask hands the draft with its address, the second null with its own; node: a slot of another path is not read; null empties the slot; typed input wins |
| 1.2069 | A keep after a send or from another address is ignored | `ui_draft_keep(form, values, sent, path)`: a keep older than the last send and one of another address are ignored, a fresh one kept; the keeper stops its timer on submit |
| 1.2070 | Save and continue never hangs | node: `lexSaveStep` waits for the same answer only until `LEX_SAVE_WAIT`, lets go on typing or a new block, leaves on sent; the component resets the blocker before it sends |
| 1.2071 | A hold is freed by its ticket or by leaving its page | `ui.hold.take` returns a ticket; leaving the page frees it; a stranger's ticket frees nothing; its own does; `release` takes only a ticket |
| 1.2072 | `async with ui.hold` around a background handler's work | a `@ui.custom(background=True)` handler holds the page while it works: lex.ui refused in its words, run once it ends |
| 1.2073 | A job's refusal marks its field | `@ui.job` submit raising `ui.Refuse(fields=)` |
| 1.2074 | A dialog's submit refusal marks its field | `ui.dialog` submit raising `ui.Refuse(fields=)` |
| 1.2075 | A side button's refusal marks the form's field | `buttons=` handler raising `ui.Refuse(fields=)`, marked under the submit's key |
| 1.2076 | Only a `ui.Refuse` marks a field | an ordinary exception with a dict or a list `fields` marks nothing, leaks nothing, breaks nothing; a toast tells it |
| 1.2077 | Ten drafts a tab, each for its own time, none after sign-out | eleven addresses: the oldest gone; an hour without use: gone, a newer one kept; `LexUser.sign_out`: gone |
| 1.2078 | A following limit stops at its ceiling | `max_mb=(State.limit_mb, 0.002)`: a larger state value is held to the ceiling; infinity and 0 take no file ("No file can be added now."); a bad ceiling refused |
| 1.2079 | A check refusing a file mid-drop keeps the earlier ones | `one_by_one=True` + `check_file`: the first file stays, the duplicate refused, the one after it not taken |
| 1.2080 | A check cut off leaves no file | `check_file` cancelled: nothing stays in the area |
| 1.2081 | A dialog row's button opens only its own dialog | the dialog opened for a text row's key opens nothing; for the dialog row it opens |
| 1.2082 | An e-mail address holds no invisible characters | a NUL, a zero-width space, a direction mark: refused; a plain address taken |
| 1.2083 | Only dash lines are a list | `* ` and indented `- ` lines stay text, on the server and in node |
| 1.2084 | A draft skips draft=False fields and reads as the submit | the keeper is told to skip them and reads with `rfdsFormEntries`; node: no `draft=False` or file names; 1,500 names kept |
| 1.2085 | Declarations are checked; rows stand apart | `ui.stat(note=12)` refused; the rows' legend spaced by a token; infinity takes no bytes |
| 1.2086 | An ask before the page opened answers the address asked for | `ui_draft_ask(form, "/t1ix/rec/2")` before `ui_open` after a move from rec/1: null for rec/2, never rec/1's input |
| 1.2087 | A raw hold stays when the person leaves and comes back | take on the desk, leave, come back: Approve refused in the hold's words; given back by its ticket, it runs |
| 1.2088 | Save and continue counts only its own send; Back goes back | node: a save during an earlier running send waits for it, the earlier success does not leave, Save's own does; `lexGoArgs`: POP back, REPLACE replaces, PUSH pushes; the guard is told when a send runs |
| 1.2089 | One address source, also under a base path | a keep and an ask with the browser's path under /app find each other; another record gets nothing; the browser reads its own path for the slot |
| 1.2098 | A raw hold of a gone process is freed by the sweep | a raw hold naming a gone process, no run in the tab: the page opener frees it and Approve runs |
| 1.2099 | A live raw hold survives the clearing of an unrelated dead run | a raw hold of this process while another run of a gone process is cleared: Approve still refused in its words; the browser never sees the hold's process |
| 1.2100 | A draft path is bounded and a base path stripped, not matched | a 3,000-character path and one with a NUL are no address (keep ignored, ask null); "/x/" is not "/"; under /app, "/app" is "/" and another prefix is not |
| 1.2101 | A blocked Forward is replayed as Forward | node: `lexPopDelta` -1 / +1 / unknown; `lexGoArgs` goes the same way, stays when unknown |

**Scenario range:** 1.2051 – 1.2089 and 1.2098 – 1.2105 (1.2068 – 1.2085: review round 1; 1.2086 – 1.2089: round 2; 1.2098 – 1.2101: round 3, 1.2102 – 1.2105 free; 1.2090 – 1.2097 are batch P's 1iy). **Test files:** `lex/test_project/tests/init/test_1ix_ui_batch_n.py`, `test_1ix_ui_batch_n_review.py`. **Type:** U. **Status:** ✅ Complete (2026-12-03). Batch: [1ix](batches.md).

### 1iy. Batch P: a crumb said once, level facts, no empty band, the accent's words, quiet table links, a title said once ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.2090 | An area named as its list is one crumb | the list's trail one crumb; its record's and its form's two (the list a link back); an area named otherwise keeps its crumb; the page's area unchanged |
| 1.2091 | A fact's help adds no height to its label | the "?" is RFDS's toggletip in the label; its block margins leave a box no taller than the label's line (18.6px) |
| 1.2092 | A header with nothing under its title draws no band | a bare record's header slot empty, a record's parts one `data-lex-head` stack; the slot hidden when empty; a list's table 16px under its title |
| 1.2093 | A primary button and a nav count read at 4.5:1 in both modes | the button's rule on `--lex-accent`/`--lex-accent-ink`; RFDS's count on accent-solid/on-solid, set from the same tokens and forwarded; each mode at 4.5:1 or more |
| 1.2094 | Links in a table have a quiet underline, strong on hover and focus | the cell an `rfds-link` in the data table; underline kept at `--lex-link-line`, `--lex-link-offset`, the link's colour at `--lex-link-rest`; hover and focus `currentColor` at `--lex-link-strong`; values from `look.LINK`, no colour written |
| 1.2096 | A first section named as the page says its name once | no section heading under the title; `aria-labelledby="rfds-page-title"`; with two sections both "On this page" entries and the other heading stay; a later or otherwise named section, one with `help=`, and tabs keep theirs; one-record.md says it |
| 1.2097 | A resting underline reads at 3:1 and is no stronger than it needs | the link's colour beside the ink under 3:1; `look.LINK["rest"]` over the panel, the soft band and a ticked row (`info-bg`) at 3:1 or more in both modes, worked out from look.py; one percent less fails somewhere |
| 1.2095 | The docs describe the crumb, the band and the links | navigation.md `Orders / A-1007`, never `Orders / Orders`; look.md "stand level", "no empty band", "quiet underline" |

**Scenario range:** 1.2090 – 1.2097 (1.2051 – 1.2089 reserved for batch N). **Test file:** `lex/test_project/tests/init/test_1iy_ui_batch_p.py`. **Type:** U. **Status:** ✅ Complete (2026-12-03). Batch: [1iy](batches.md).

### 1iz. Batch O: a dialog's buttons and second write, a searched choice that speaks, a small reviewed value, a job's own follow-up ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.2106 | A dialog's button runs its handler with the server's values | `State.ui_dialog_press` drawn; each button's handler runs with the opening's key, the dialog stays open, nothing is saved; a straight event, an unknown place, a closed dialog and a refused check run nothing |
| 1.2107 | Parts between the fields; a wrong dialog button is refused | a note and a button after the field, in order; a button with values, `confirm=`, `opens=` or a reviewed job is a TypeError |
| 1.2108 | A dialog reads what it reaches and reads again | `load=` runs after the check with the server's value and fills the body; a button with the same handler reads again without closing; the straight event runs nothing |
| 1.2109 | A second write runs once and keeps its results | a second send and a button after the write run nothing; the dialog stays open, written, with its result lines (not the results dialog); Close empties them; `once=True` without `check=` behind a button is refused |
| 1.2110 | A slow read and a job write show their progress in the dialog | the read's progress and the greyed submit drawn; a send while it reads refused "Still checking." and writes nothing; the job write keeps the dialog open with its result line |
| 1.2111 | A searched choice speaks and a disabled option is refused on the server | the line under the field and the headings drawn; matches carry the heading once per group, the second line and the disabled reason; an earlier offer withdrawn and refused at the field in the reason's words |
| 1.2112 | A small reviewed value is kept in the review's own key | `reviewed=` as shown without `workspace=`; a value over 64 KB is the summary's failure; a person's oldest kept values go first, never another person's |
| 1.2113 | A job declares the dialog it opens after it | the page holding only the job's button holds the dialog; the run opens it with its value; its button leads elsewhere with that value; a browser naming it opens nothing; a wrong `opens_after=` is a TypeError |
| 1.2114 | A field-less confirmation runs only from its dialog | the body lists what the check worked out; the submit runs once with `{}`; its straight event runs nothing; without `check=` behind a button it is refused |
| 1.2115 | A dialog's words follow state values | the submit's words and the title are the state values, the handler's name while empty |
| 1.2116 | The docs name each new part | lex.ui's docstring; the dialogs, fields and job pages |
| 1.2117 | A once=True job write runs once whatever the timing | a start armed between the first start's spend and its "written" writes nothing (also after Close); one armed after the write while open writes nothing; the opening's key is spent |
| 1.2118 | A send before the load has started is refused | the dialog reads from the dispatch (`ui_dialog_reading`); a send while the load waits in its rule writes nothing and says "Still checking."; the mark goes when the load ends; the submit greyed by it |
| 1.2119 | A disabled option is refused as typed text too | with `allow_new=True` its value and label, any spacing or case, refused in the reason's words; other text kept as typed |
| 1.2120 | A disabled reason is not stored | neither the reason nor the label in `__getstate__`; the option still refused in the reason's words |
| 1.2121 | A job's follow-up is built wherever it runs | a form's submit, a dialog's submit and a dialog's button each build their job's `opens_after=` dialog; the form's job opens it; job-options.md says so |
| 1.2122 | The process cap drops the oldest kept value | past `SNAPSHOT_PROCESS_BYTES` the oldest value in the process goes, others stay, a key without a value is kept (a guard) |
| 1.2123 | A value past the limit is not pickled whole | ValueError naming `workspace=`; the pickling stops long before the last part |
| 1.2124 | A load whose process is gone ends the reading | the sweep clears the dead run and the dialog's `ui_dialog_reading`; a live process's run and reading stay |
| 1.2125 | A label shared with a disabled option is refused as typed text | in either row order the typed label is refused in the reason's words; the enabled option picked is taken |

**Scenario range:** 1.2106 – 1.2125 (1.2117 – 1.2123: review round 1; 1.2124 – 1.2125: round 2). **Test files:** `lex/test_project/tests/init/test_1iz_ui_batch_o.py`, `test_1iz_ui_batch_o_review.py`, `test_1iz_ui_batch_o_review_2.py`. **Type:** U. **Status:** ✅ Complete (2026-12-03). Batch: [1iz](batches.md).

### 1ja. Batch Q: a job's own words, rules across fields, a repeat drawn once, viewing as someone ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.2126 | A job says its own words, not its first button's | `@ui.job(words=)`: the hold, `ui.hold.words` and the refusal say "Sending the plan" (never "Send"); its bar names it; a `limit=` refusal says "Exporting the readers is running."; `@ui.action(words=)` taken; a bad `words=` is a TypeError |
| 1.2127 | A rule across fields stops the press at its field | `ui.check` marks its words at its first field and the handler does not run; kept, it runs; a rule over rows; `needs=` judges only the rules it needs; `ui.fields(checks=)`; a rule that raises takes nothing (logged) |
| 1.2128 | A rule joins the live "Still missing:" line | listed (`check.<n>`) after the empty fields; not judged on an empty or wrong field; gone once kept; the line words it; wrong declarations refused |
| 1.2129 | A repeat weighs the same for 20 rows or 500 | compiled pages within 1 KB of each other; the row drawn once; no hook outside the loop reads the row; node parses the page |
| 1.2130 | Each row drawn is named by its own number | names, problem keys and draft keys `items."+String(n)+".<field>`; no quoted placeholder left; Add greyed by the rows shown; grow below the cap |
| 1.2131 | Rows numbered past the cap are checked as any | rows 4, 37, 912 arrive in order; a row's problem at its name; a fourth row refused "At most 3 rows."; a side button's kind check at its row; `on_change=` for row 912's place |
| 1.2132 | The docs name G78-G80 | lex.ui's docstring; forms.md (`ui.check(`, `checks=`, "drawn once"); jobs.md (`words=`) |
| 1.2133 | Viewing as someone reads as them and changes nothing | a load runs as the signed-in person (id, roles, token) with the acting person beside; actions, jobs and `self.api` writes refused in words, never reaching the API; reads go through; the end restores |
| 1.2134 | The acting person never widens anything | `may=` refuses in its words; viewing as yourself refused; another tab acts for nobody; another person signing in finds no view; a revoked rule: reads act for nobody, writes refused until the end; wrong declarations refused |
| 1.2135 | The user menu opens a dialog; the banner holds a button | `ui.button(opens=)` in `user_menu=` and its dialog in the page; a guarded entry decided by its handler's `requires=`; `banner_action=` and `ui.view_as.said` drawn; wrong parts refused |
| 1.2136 | The docs name G81-G83 | lex.ui's docstring; navigation.md (`ui.view_as(`, `while_viewing=True`, `banner_action=`, a menu button opening a dialog) |
| 1.2137 | A lost view never lets a write through | emptied process memory: the view (in the tab's state) still refuses the write; an unreadable record ends it: the write refused "has ended", the banner cleared, reads act for nobody, the next write runs |
| 1.2138 | An expired, refused or unreachable view fails closed | past its idle time the write is refused and the banner clears; `may=` no longer granting clears the banner at the next event and the write is told; an unreachable record refuses writes ("cannot be checked"), reads run with nobody acting |
| 1.2139 | Reads run while viewing; nothing crosses a switch | a dialog's `check=` and `load=` and a field's `on_change=` run while viewing; a job started before the view has its `self.api` write refused; `begin` closes a dialog opened before |
| 1.2140 | A file drop is refused while viewing | the second drop not staged, refused at the field in words |
| 1.2141 | A rule copies the values and is logged once | a rule appending to the rows leaves the handler's rows; a raising rule logged once over three live sends |
| 1.2142 | Add takes the lowest free number; a reused row starts new | the lowest number no shown row holds; Add greyed by rows shown only; Remove remembers the number and forgets the browser's values; a reused number starts as a new row |
| 1.2144 | A once=True job's refusal stands in the dialog | the dialog stays written with the refusal as its own, in its words; no toast; no "Done." |
| 1.2145 | A submit waits on a state condition, on the server too | greyed with the reason; a send while locked refused in its words, nothing moved; unlocked it moves once; a wrong `disabled=` is a TypeError |
| 1.2146 | Cancel says its own words | `cancel_label="Keep editing"` drawn, no "Cancel"; an empty one is a TypeError |
| 1.2147 | A dismissed dialog runs its handler | Cancel/X/Escape and a page left run `on_dismiss=` once each; a successful send does not; a job or a handler taking values is a TypeError |
| 1.2148 | The dialogs page names the new arguments | dialogs.md: `disabled=(`, `cancel_label=`, `on_dismiss=`, a once job's refusal; lex.ui's docstring |
| 1.2149 | A held-back submit sent straight runs nothing | a plain dialog's action and job submits sent straight while locked are refused in the reason's words; nothing moves |
| 1.2150 | A dismissal never follows a write | Send then Escape before the submit runs: never both the move and the drop; `on_dismiss=` without `check=` refused at build |
| 1.2151 | A process without the declaration keeps a view and refuses writes | the write refused ("cannot be checked"), the record kept, the banner still says the view |
| 1.2152 | A removed row's number starts clean | Remove sends `ui_row_removed`; that row's problems and live digests go, others stay |
| 1.2153 | A dialog's check is a read only as the check | it runs as the dialog's check while viewing; pressed on a page it is refused |
| 1.2154 | The docs say when a dismissal runs | dialogs.md: ends a send not started, skipped while it runs, needs `check=`, `disabled=` read on every path; navigation.md: a check only as the check |
| 1.2155 | A dismissal while a job submit is on its way skips `on_dismiss=` | the job has spent its key and waits for its claim; Escape then; the claim freed: no drop, the move made exactly once |
| 1.2156 | The docs say where `disabled=` reaches and how a kept view ends | dialogs.md and `ui.dialog`: refused wherever that handler is used, a form's submit elsewhere; navigation.md and `ui.view_as`: writes refused until `end` runs or the state expires |
| 1.2143 | The docs list what is not guarded | navigation.md: the ORM, `@ui.custom`, raw Reflex handlers, `LexApi`, `self.api._call`, "has ended", a file dropped, "fails closed"; `while_viewing=`'s docstring |

**Scenario range:** 1.2126 – 1.2156 (1.2137 – 1.2143: review round 1; 1.2144 – 1.2148: dialogs; 1.2149 – 1.2154: review round 2; 1.2155 – 1.2156: review round 3). **Test files:** `lex/test_project/tests/init/test_1ja_ui_batch_q.py`, `test_1ja_ui_batch_q_review.py`, `test_1ja_ui_batch_q_dialogs.py`, `test_1ja_ui_batch_q_review_2.py`, `test_1ja_ui_batch_q_review_3.py`. **Type:** U. **Status:** ✅ Complete (2026-12-14). Batch: [1ja](batches.md).

### 1jb. Batch R: Enter in a dialog, one handler for several dialogs, a job's refusal in its dialog, a switch for one chip ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.2157 | Enter in a dialog's field does not send it | `ui.dialog(enter_submits=False)`: the form carries lex.ui's Enter handler (`data-lex-enter="off"`); a dialog without it does not; a non-bool refused |
| 1.2158 | One handler learns its dialog from the server | `name=` read as `self.dialog_name` by the shared check and submit in each dialog, by a job's body after its dialog closed; `""` from a page button; `dialog_name` reserved; a wrong `name=` refused |
| 1.2159 | A job's refusal stands in the open dialog | `stays_open=True`: the job's bar drawn in the dialog; a `ui.Refuse` keeps it open with its words and at the field, no toast; the next send's success closes it |
| 1.2160 | Only the opening that sent it, one send at a time | a second send while the job runs runs nothing; dismissed meanwhile, the refusal is a toast; closed and opened again, the job's success leaves the new opening open; on an action or with `once=True` refused |
| 1.2161 | A switch belongs to one chip | `ui.switch_filter(visible_when=("queue", "open"))`: drawn for that chip; the handler reads it off for another chip whatever was sent; chips or values the table lacks refused |
| 1.2162 | An empty table says what its switch hides | `hidden="{count} closed hidden"`: the handler asked once more with the switch on, the count (`view_hidden`) 3 under `empty=`; 0 with the switch on; without `{count}`, without `empty=`, or on two switches refused |
| 1.2163 | The docs name batch R | dialogs.md, tables.md, what-code-knows.md, lex.ui's docstring |

**Scenario range:** 1.2157 – 1.2163. **Test files:** `lex/test_project/tests/init/test_1jb_ui_batch_r.py`. **Type:** U. **Status:** ✅ Complete (2026-12-14). Batch: [1jb](batches.md).

### 1jc. Batch R part 2: a part's leave question, a finding at a row, headings and zebra rows, sections ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.2164 | A part's form asks before the page is left | `ui.fields(guard=True)` draws the leave question on its form, guarded navigation; `guard="save"` Save and continue; no page heading; on a job refused when built; a wrong value refused |
| 1.2165 | A finding stays at its row | a row's `"finding"` is the slot's error while the send left no problem there (`ROW_PROBLEM_JS`, run by node); it does not stop a send; not text or over 300 characters: the handler does not run |
| 1.2166 | Rows show column headings and zebra stripes | `headings=` over the input and `beside=` columns; `zebra=True` stripes every second shown row (`STRIPE_JS`, run by node; a hidden row counts for nothing) with `var(--lex-stripe)`; a wrong number of headings or a non-bool zebra refused |
| 1.2167 | The stripe is a token of the look | `look` light and dark `stripe`, apart from the panel; ink and muted at 4.5:1 on it; `--lex-stripe` in both modes |
| 1.2168 | A rows list the server hides sends and checks nothing | `visible=State.flag`: drawn under it; off at the send, the handler gets `{}` and a required row is not checked; on, the rows are read as always; a non-state value refused |
| 1.2169 | One dialog serves several rows lists | `opens=` on two rows lists of one state: the page builds, the dialog opens and saves for the second list's row; a key neither holds opens and runs nothing; a handler shared with a `ui.each` list still refused |
| 1.2170 | The docs name batch R part 2 | forms.md (guard=, "finding", headings=, zebra=, visible=, several rows lists, no placeholder), the spec's Part 2 with G92, roadmap 79 |
| 1.2171 | A send ignored while the shared job runs says why | two `stays_open=True` dialogs sharing one job: the second's send while the first's job runs runs nothing and toasts "... is running" (R-2) |
| 1.2172 | A kept-open job's dismissal on its way skips on_dismiss | `stays_open=True` with `on_dismiss=`: a dismissal after the key is spent and before the run never runs `on_dismiss=`; the write once (R-3) |
| 1.2173 | The docs say where a dialog's name reaches | dialogs.md and `ui.dialog`'s docstring: a check-less dialog's submit sent on its own reads its name, never another dialog's (R-1) |
| 1.2174 | The docs say an empty table reads twice | tables.md: the hidden count reads the rows handler a second time (R-4) |
| 1.2175 | A hidden list's rows open nothing and run nothing | `visible=` false: its dialog stays closed, its submit and `beside=` handler run nothing ("no longer here"); shown, both run (R2-1) |
| 1.2176 | A key two shared lists hold is refused | the shared dialog opens nothing and the shared handler runs nothing for it; a toast says two lists, the log names the key; a key one list holds runs (R2-2) |
| 1.2177 | A bad finding is dropped, the send goes on | a finding not text, or of 301 characters: saved anyway, logged; the browser draws none over 300 characters (R2-3) |
| 1.2178 | The docs say a refused job's dismissal leaves the hold | dialogs.md: refused or failed before it ran, `on_dismiss=` never ran, what it held stays held (R2-4) |
| 1.2179 | The light stripe shows | light stripe at 1.15:1 or more against canvas and panel; ink, muted and red at 4.5:1 or more on it (R2-5) |

**Scenario range:** 1.2164 – 1.2179 (1.2171 – 1.2174: review of part 1; 1.2175 – 1.2179: review round R2). **Test files:** `lex/test_project/tests/init/test_1jc_ui_batch_r2.py`, `test_1jc_ui_batch_r_review.py`, `test_1jc_ui_batch_r2_review.py`. **Type:** U. **Status:** ✅ Complete (2026-12-14). Batch: [1jc](batches.md).
