## Cluster 1 — Init / Project Bootstrap (existing 1a–1n + new 1o)

> **Renumbering note (May 12):** the plan's original placeholder names (1d/1e/1f) collided with sub-clusters that already shipped (1d–1n exist). The next free letter is **1o**, the next free scenario ID is **1.110**. Future batches in this cluster: **1p**, **1q**, **1r**.

### Batch 1o — Lazy imports + sync-exclusion + history-config helpers ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.110 – 1.124 |
| Type | U |
| Files covered | `lex/process_admin/__init__.py`, `lex/lex_app/__init__.py`, `lex/lex_app/keycloak_exclusions.py`, `lex/lex_app/simple_history_config.py` |
| Test file | `lex/test_project/tests/init/test_1o_lazy_imports_and_helpers.py` |
| Test classes | `TestCluster01o_ProcessAdminLazyGetattr`, `TestCluster01o_KeycloakExclusions`, `TestCluster01o_SimpleHistoryConfig`, `TestCluster01o_LexAppPackageAlias` |
| Fixtures | none (synthetic models built with `type()` + `types.SimpleNamespace`) |
| Tests landed | **15 pass / 0 fail in 0.001s** |
| Coverage gain | +0.4 % (estimated; measured on next coverage run) |
| Status |  Complete (Session 53 — May 12) |

### Batch 1p — Settings / config / URLs / top-level views ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.125 – 1.146 |
| Type | U + I |
| Files covered | `lex/lex_app/settings.py`, `lex/lex_app/urls.py`, `lex/lex_app/views.py`, `lex/utilities/config/generic_app_config.py`, `lex/core/config.py` |
| Test file | `lex/test_project/tests/init/test_1p_settings_urls_views.py` |
| Test classes | `TestCluster01p_SettingsConstants`, `TestCluster01p_UrlConfResolves`, `TestCluster01p_HealthEndpoint`, `TestCluster01p_LexProjectConfig`, `TestCluster01p_GenericAppConfigHelpers` |
| Fixtures | `tempfile.TemporaryDirectory` for `lex_config.py` writing; no new models |
| Tests landed | **22 pass / 0 fail in 0.016s** |
| Coverage gain | +0.6 % (estimated; measured on next coverage run) |
| Status |  Complete (Session 54 — May 12). Note: `lex/lex_app/apps.py` AppConfig.ready surface deferred to **1q** — it requires real bootstrap fixtures. |

### Batch 1q — Migration file completeness release gate ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.147 – 1.147 |
| Type | U |
| Files covered | `lex/lex_app/migrations/*.py`, `lex/authentication/migrations/*.py`, `lex/audit_logging/migrations/*.py`, `lex/legacy_data/migrations/*.py` |
| Test file | `lex/test_project/tests/init/test_1q_migration_files_complete.py` |
| Test classes | `TestCluster01q_MigrationFilesComplete` |
| Fixtures | none |
| Tests landed | **1 pass / 0 fail in 2.42s** |
| Coverage gain | n/a (release-gate drift test) |
| Status | ✅ Complete (Session 70 — June 2) |

### Batch 1s — Log-noise cleanup + lex-namespace debug control (EXC-1787) ✅

> **Letter note (June 8):** letter **1r** was already taken on disk by an in-flight,
> untracked batch (`test_1r_lex_view_embed_helper.py`, Streamlit `lex_view` embed
> helper, scenarios up to 1.158) that is not yet documented in this plan. Per the
> never-renumber rule, this batch took the next free letter **1s** and the next free
> scenario ID after 1.158 → **1.159**.

| Property | Value |
| --- | --- |
| Scenario range | 1.159 – 1.168 |
| Type | U |
| Files covered | `lex/lex_app/settings.py` (urllib3 `InsecureRequestWarning` suppression gate `LEX_SUPPRESS_INSECURE_WARNING`; new `LEX_LOG_LEVEL` + `lex` logger entry; `CONSOLE_HANDLER_LEVEL` = `min(CONSOLE_LEVEL, LEX_LOG_LEVEL)` derivation; blanket `LEX_SUPPRESS_WARNINGS` → `warnings.filterwarnings("ignore")` gate) |
| Test file | `lex/test_project/tests/init/test_1s_log_cleanup_and_lex_debug.py` |
| Test classes | `TestCluster01s_InsecureWarningSuppression` (1.159 default-suppressed, 1.160 opt-out honoured, 1.161 opt-out case-insensitive), `TestCluster01s_LexNamespaceDebugLevel` (1.162 lex logger defaults INFO + propagate False, 1.163 `LEX_LOG_LEVEL=DEBUG` raises lex only while root stays INFO, 1.164 console handler drops to DEBUG for lex, 1.165 console handler stays INFO by default), `TestCluster01s_BlanketWarningSuppression` (1.166 default installs `filterwarnings("ignore")`, 1.167 opt-out skips it, 1.168 opt-out case-insensitive) |
| Fixtures | none (reloads `lex.lex_app.settings` under patched `os.environ`; `sentry_sdk.init` mocked across reloads; env restored in cleanup) |
| Tests landed | **10 pass / 0 fail in 0.26s** |
| Coverage gain | negligible (settings is import-time; pins env-var-driven branches) |
| Status | ✅ Complete (Session 75 — June 8) |

### Batch 1t — `DISABLE_SERVER_SIDE_CURSORS` placement (production cursor crash) ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.169 – 1.170 |
| Type | U |
| Files covered | `lex/lex_app/settings.py` (the flag was declared at module level, where Django ignores it; moved into each PostgreSQL `DATABASES` alias config dict — the only place `connection.settings_dict` reads it — so server-side cursors are actually disabled behind the `cloud-sql-proxy`/pgbouncer transaction-pooling proxy that otherwise causes `InvalidCursorName` on every `.iterator()`) |
| Test file | `lex/test_project/tests/init/test_1t_disable_server_side_cursors.py` |
| Test classes | `TestCluster01t_DisableServerSideCursors` (1.169 every Postgres alias carries the flag in its config dict, 1.170 the live `connections["default"].settings_dict` honours it on Postgres / engine-gated for SQLite) |
| Fixtures | none (introspects `settings.DATABASES` + `django.db.connections`) |
| Tests landed | **2 pass / 0 fail in 0.09s** |
| Coverage gain | negligible (settings is import-time; pins a config-placement contract) |
| Status | ✅ Complete (Session 78 — June 9) |

### Batch 1u — Fast ASGI health/readiness probes (coverage task #620) ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.171 – 1.175 |
| Type | U |
| Files covered | `lex/lex_app/fast_health.py`, `lex/lex_app/asgi.py` |
| Test file | `lex/test_project/tests/init/test_1u_fast_health_asgi.py` |
| Test classes | `TestCluster01u_FastHealthAsgi` (1.171 path helpers separate liveness/readiness, 1.172 health app drains request body and returns static Healthy payload, 1.173 readiness returns 200/503 based on DB readiness seam, 1.174 top-level HTTP ASGI app short-circuits probe paths before Django, 1.175 non-probe HTTP delegates to Django) |
| Fixtures | none — ASGI `receive`/`send` callables and `AsyncMock` seams only |
| Tests landed | **5 pass / 0 fail** (direct pytest) |
| Coverage gain | `fast_health.py` path helpers + health/readiness ASGI apps; `asgi.py` `http_application` health/readiness/Django routing branches |
| Status | ✅ Complete (Session 81 — June 18). `python -m lex pytest ...` blocked locally by no PostgreSQL service; pure U tests pass with `DJANGO_SETTINGS_MODULE=lex_app.settings python -m pytest ...`. |

---

### Batch 1x — Health exposes encrypted runtime metadata for the Instance Controller ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.187 – 1.194 |
| Type | U + I |
| Files covered | `lex/lex_app/runtime_health.py`, `lex/lex_app/fast_health.py`, `lex/lex_app/views.py` |
| Test file | `lex/test_project/tests/init/test_1x_runtime_health_metadata.py` |
| Test classes | `TestCluster01x_RuntimeHealthMetadata` (1.187 missing key → legacy payload, 1.188 deployed pod adds encrypted runtime token, 1.189 token is ciphertext not plaintext, 1.190 wrong key can't decrypt, 1.191 encryption failure never breaks health, 1.192 Django health route uses runtime payload, 1.193 fast ASGI health route uses runtime payload, 1.194 missing COMMIT_SHA marked unknown) |
| Fixtures | none — Fernet round-trip + `patch.dict` env seams |
| Status | ✅ Complete. **Renumbered 2026-07-07 (BUG-023):** this file previously shared letter `1u` and IDs 1.171–1.175 with `test_1u_fast_health_asgi.py`; moved to fresh letter `x` + fresh IDs 1.187–1.194 (old 1.171→1.187 … 1.178→1.194). No logic change. |

---

### Batch 1v — `TIME_ZONE`↔`USE_TZ` coupling for `django_celery_beat` DatabaseScheduler ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.179 – 1.183 |
| Type | U |
| Files covered | `lex/lex_app/settings.py` (USE_TZ↔TIME_ZONE coupling); guards the `django_celery_beat` `is_due` path |
| Test file | `lex/test_project/tests/init/test_1v_scheduler_tz_invariant.py` |
| Test classes | `TestCluster01v_TimezoneInvariant` (1.179 `USE_TZ=False ⟹ TIME_ZONE=="UTC"`, 1.180 `timezone.now()` naive frame within seconds of real UTC, 1.181 recovery `IntervalSchedule` due in live frame via `ModelEntry.is_due` replica, 1.182 future-edit `clocked(now+30s)` ~30s away not hours + past due, 1.183 naive-UTC round-trips exact vs naive-Berlin misread ≥3600s) |
| Fixtures | none — `celery.schedules.schedule` / `django_celery_beat.clockedschedule.clocked` against `lex.lex_app.celery.app` |
| Tests landed | **5 pass / 0 fail** (direct pytest) |
| Coverage gain | settings-level `TIME_ZONE` coupling under `USE_TZ=False`; pins the `maybe_make_aware` naive-as-UTC read for both the recovery interval sweep and future-edit clocked schedule |
| Status | ✅ Complete (Session 84 — June 26). Regression: history+init+settings 63 pass / 1 skip; celery_async+audit_logging 262 pass / 4 skip / 1 xfail. |

---

### Batch 1w — `LEX_TASK_RECOVERY_ENABLED` defaults OFF (stuck calc resets on restart) ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.184 – 1.186 |
| Type | U |
| Files covered | `lex/lex_app/settings.py` (`LEX_TASK_RECOVERY_ENABLED` default flipped `true` → `false`) |
| Test file | `lex/test_project/tests/init/test_1w_recovery_default_deployment_target.py` |
| Test classes | `TestCluster01w_RecoveryDefaultOff` (1.184 env unset ⟹ `False`; 1.185 explicit `=true` ⟹ `True` opt-in; 1.186 explicit `=false` ⟹ `False` + case-insensitive `TRUE` ⟹ `True`) |
| Fixtures | none — env-patch + `importlib.reload(lex.lex_app.settings)` harness (mirrors 1s), `sentry_sdk.init` mocked per reload |
| Tests landed | **3 pass / 0 fail** (direct pytest) |
| Coverage gain | settings-level recovery master-switch default resolution |
| Status | ✅ Complete (Session 90 — July 1). Default OFF keeps the startup sweep in blind-abort mode so a stuck `IN_PROGRESS` row is reset on restart when no recovery-supervisor pod runs (local/CI/un-provisioned deploys); prod opts back in explicitly. Verified nested-dispatch untouched: 7j/7q/8ab all pass. Pre-existing unrelated `test_15d` logging-chain failures reproduce identically with the old `=true` default. |

---

---

### Batch 1i — `rebase_incident_datetimes` maintenance command ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.195 – 1.200 |
| Type | E |
| Files covered | `lex/lex_app/management/commands/rebase_incident_datetimes.py` (new) |
| Test file | `lex/test_project/tests/init/test_1i_rebase_incident_datetimes.py` |
| Test model | `lex/test_project/tests/init/models.py` → `IncidentDatetimeItem` (user `event_at` + managed `created_at`/`edited_at`) |
| Test classes | `TestCluster01i_RebaseIncidentDatetimes` (1.195 `--apply` re-anchors in-window value & spares `created_at`; 1.196 dry-run writes nothing; 1.197 **pre-upgrade** row untouched — late-upgrader safety; 1.198 **post-fix** row untouched — window upper bound; 1.199 **DST-aware** winter value shifts −1h not −2h; 1.200 **DST-transition** value flagged for review) |
| Fixtures | none — seeds rows via `.update()` to stamp `created_at`/`event_at` directly |
| Tests landed | **6 pass / 0 fail** |
| Coverage gain | incident data-migration command (dry-run/apply, per-instance `[--cutoff, --until)` window, app-stamped exclusion, ambiguous-row + DST-transition reporting, DST-aware correction) |
| Status | ✅ Complete — ships with the `USE_TZ=True` cutover. Corrects only user-entered datetimes created in the **per-instance** window `[--cutoff, --until)` — `--cutoff` (that instance's rc212 upgrade) is **required**, no global default, because too-early over-corrects correct pre-upgrade rows; `--until` (that instance's aware-UTC fix, default now) stops post-fix correct rows being re-shifted. Framework-managed timestamps and out-of-window rows are provably left alone. PostgreSQL-only (`AT TIME ZONE`); not idempotent (run once per instance). |

---

---

### Batch 1r — Fetched datetimes return in the DB-session display zone ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.201 – 1.202 |
| Type | I |
| Files covered | `lex/lex_app/settings.py` (`DATABASES['default']['TIME_ZONE'] = TIME_ZONE`, Postgres-guarded) |
| Test file | `lex/test_project/tests/init/test_1r_fetched_datetime_zone.py` |
| Test model | reuses `IncidentDatetimeItem` (`event_at`) |
| Test classes | `TestCluster01r_FetchedDatetimeZone` (1.201 fetched value carries the display-zone offset & preserves the instant; 1.202 Berlin wall-clock reads 11:00 with no `localtime()`) |
| Fixtures | none |
| Tests landed | **2 pass / 0 fail** (stable over repeated runs) |
| Coverage gain | DB-session display zone on reads (the zero-refactor fix for UTC-looking `str()`/labels) |
| Status | ✅ Complete — running the Postgres session in `TIME_ZONE` makes every fetched `DateTimeField` come back aware-Berlin (`11:00+02:00`) instead of UTC, so `str()`, `.date()`, `.hour`, and model `__str__` render local **with no per-field or per-model changes** — storage stays UTC, instant unchanged. Django's date-part lookups inject an explicit `AT TIME ZONE`, so bitemporal/`as_of` raw SQL is unaffected (verified: history + serializers + init + exports **385 pass** with it live; calc/audit/crud/api **457 pass**, the one api_layer failure is a pre-existing ordering artifact that passes in isolation with or without this change). |

---

### Batch 1ae — Streamlit theme parity — tokens, native theme config, CLI wiring ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.274 – 1.299 |
| Type | U + I |
| Files covered | `lex/lex_app/streamlit/theme/{tokens,mapping,config_writer}.py`, `lex/bin/lex.py` (`_safe_theme_flags`), `lex/.streamlit/config.toml` (generated) |
| Phase 2 scope | Streamlit floor `>=1.58` only — the planned CSS layer was **dropped**; the native theme surface already covers the sidebar and dataframe header, and automatic CSS injection has no public hook (the `runpy` shim would break Streamlit's AST magic). Shipped theme therefore touches **no** Streamlit internals. See the design doc §7. |
| Test file | `lex/test_project/tests/init/test_1y_streamlit_theme.py` |
| Test classes | `TestCluster1y_Tokens`, `_Mapping`, `_StreamlitContract`, `_ConfigWriter`, `_Fonts`, `_LaunchFlags`, `_CommittedConfig` |
| Fixtures | none (pure data transforms; `tmp_path` for the file write) |
| Tests landed | **41 pass / 0 fail** |
| Coverage gain | Streamlit theme parity phase 1 — token source of truth, native theme mapping, CLI + file delivery, drift guard |
| Status | ✅ Complete — see the allocation note. Phase 1 of the design (`docs/superpowers/specs/2026-07-30-streamlit-theme-parity-design.md`); phases 2–4 (CSS layer, live host handshake, cross-repo tokens.json) are separate. |
### Batch 1y — IDE-aware setup run configurations ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.203 – 1.210 |
| Type | U |
| Files covered | `generate_pycharm_configs.py`, `lex/bin/lex.py`, `pyproject.toml` |
| Test file | `lex/test_project/tests/init/test_1y_ide_run_configs.py` |
| Test classes | `TestCluster01y_IdeRunConfigurations` |
| Fixtures | `tempfile.TemporaryDirectory`, Click `CliRunner`, controlled IDE environment markers; no database models |
| Tests landed | **8 pass / 0 fail, 10 subtests pass**; setup regression (`1a` + `1m`) **13 pass / 0 fail, 9 subtests pass** |
| Coverage gain | n/a — scaffolding module is outside configured `source = lex` and `lex/bin/lex.py` is explicitly omitted; tests pin IDE selection/fallback, VS Code parity, JSONC merge, idempotency, and setup output paths |
| Status | ✅ Complete — clear VS Code/PyCharm sessions generate their native format; unknown or conflicting sessions generate both; existing VS Code entries survive regeneration. See [2026-07-23 session](../../progress/sessions/2026-07-23-ide-run-configs.md). |

---

### Batch 1z — Streamlit auth proxy: iframe re-auth breakout (refused-to-connect fix) ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.211 – 1.216 |
| Type | U |
| Files covered | `lex/proxy.py` (`_unauthenticated_response`, `_is_iframe_document_request`) |
| Test file | `lex/test_project/tests/init/test_1z_proxy_iframe_breakout.py` |
| Test classes | `TestCluster01z_ProxyIframeBreakout` (1.211 iframe → 401 frame-breakout not IdP redirect, 1.212 `<frame>` also breaks out, 1.213 top-level HTML still redirects to `/auth/login`, 1.214 no `Sec-Fetch-*` keeps redirect, 1.215 non-HTML → 401 JSON, 1.216 `_is_iframe_document_request` case-insensitive + scoped) |
| Fixtures | none — minimal ASGI `Request` builder + `patch.object(proxy, "PUBLIC_URL", "")` |
| Tests landed | **6 pass / 0 fail** (`python -m lex pytest`) |
| Coverage gain | proxy deny-branch routing: `Sec-Fetch-Dest: iframe`/`frame` document loads break out to a top-level login instead of redirecting the frame into Keycloak's un-frameable login page (`frame-ancestors 'self'` → "refused to connect"); the top-level redirect and API-401 paths stay unchanged |
| Status | ✅ Complete (2026-07-21). Root cause: the embedded `auth_token` session is stored with no refresh token (`refresh_token: None`), so it dies at the 4h Keycloak SSO cap and the deny branch then redirected the iframe document to the IdP. Follow-up (separate change): give the embed path a refresh token for silent renewal. |

---

---

### Batch 1aa — Embedded Streamlit token renewal ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.280 – 1.285 |
| Type | U |
| Files covered | `lex/authentication/views/token_views.py` (`StreamlitTokenView.post`, `_access_token_expiry`), `lex/proxy.py` (`_persist_jwt_to_session_if_needed`) |
| Test file | `lex/test_project/tests/init/test_1aa_embedded_token_renewal.py` |
| Test classes | `TestCluster01aa_EmbeddedTokenRenewal` |
| Fixtures | none (fake session dicts + an in-memory token store) |
| Est. tests | 6 |
| Coverage gain | the renewal path of the embedded Streamlit auth flow |
| Prereqs | batch 1z (the breakout response this reacts to) |
| Status | ✅ Complete — 6 pass / 0 fail |
| Note | the breakout batch made the expiry a graceful re-login; this removes the re-login. Two defects had to be fixed for renewal to be possible at all: the token endpoint never published an expiry (the only code returning one, `_generate_new_token`, is unreachable **and** self-signs HS256, which the RS256/JWKS proxy would reject), and `_persist_jwt_to_session_if_needed` returned early whenever the stored token was still valid — so a token renewed *before* expiry, which is the only time renewal can arrive, was discarded and the session died at the original deadline anyway. 1.283 is the gate on that second one: it fails against the pre-fix proxy. A refresh token was deliberately **not** given to the embedded path — it would have to travel through the iframe URL into access logs, history and `Referer` headers. |

## Batch 1ac — Widget-host manifest construction and validation

- **Scenarios:** 1.251–1.258
- **Type:** U (pure; no Streamlit runtime, no DB, no browser)
- **Files covered:** `lex/lex_app/streamlit/widgets/spec.py`
- **Test file:** `lex/test_project/tests/init/test_1ac_widget_host_manifest.py`
- **Test class:** `TestCluster1ac_WidgetHostManifest`
- **Fixtures:** none
- **Status:** complete — **8 pass / 0 fail**

Companion to the `lex_widgets()` host (design:
`docs/superpowers/specs/2026-08-25-streamlit-widget-host-design.md`). The manifest is the
contract between Python and the embedded React host, and the failure it must not have is the
silent one — a widget absent from a dashboard because a key was misspelled, with a page that
renders cleanly and nothing logged. Validation therefore raises at the `page.calculation(...)`
call site so the traceback points at the author's line.

Frontend twin: PAC batch **12c** (`F12.23–F12.31`) validates the same manifest on the consuming
side, including the `?manifest=` base64url fallback that lets the route be opened in a browser
with no Streamlit at all.

## Batch 1ad — Streamlit theme follower

- **Scenarios:** 1.261-1.269, 1.1809-1.1820 (first 1.283-1.294; renumbered +1526 on 2026-12-01, they collided with 1ae)
- **Status:** complete (11 pass)
- **Source under test:** `lex/streamlit_theme.py`, wired by `lex/streamlit_app.py`
  (`render_theme_follower`) and `lex/proxy.py` (`/_lex/theme-relay`)
- **Test file:** `lex/test_project/tests/init/test_1ad_streamlit_theme_follower.py`
- **Test classes:** `TestCluster1ad_StreamlitThemeFollower`, `TestCluster1ad_ThemeFollowerEncoding`

Closes the loop on cross-origin theme sync. The relay writes the agreed mode into
the Streamlit origin's `localStorage`; every Streamlit tab on that origin — embedded
or standalone — gets a `storage` event and reloads with a corrected
`embed_options`, because Streamlit reads the theme only at boot.

What the scenarios protect:

| Scenario | Property |
|---|---|
| 1.261-1.262 | Both `embed_options` spellings parse — repeated params (documented) and comma-joined (what people actually type) |
| 1.263 | "No theme requested" ≠ "light requested", so a tab the user opened never reloads on a guess |
| 1.264 | A contradictory URL resolves the same way every time rather than raising into a void |
| 1.265 | No unreplaced `__KEY__` reaches the browser, where it would fail silently |
| 1.266 | The storage key has exactly one Python definition |
| 1.267 | The script uses `parent`, never `top` — `top` is cross-origin when lex-app embeds Streamlit and throws on every access |
| 1.268 | The mode is encoded as data, including against `</script>` |

**Closed gap (was: known gap).** The script's own logic — read the agreement,
compare, decide — cannot be proved by any assertion about a string, so it was
covered by a DOM-double harness run by hand. That harness lived in a temp
directory and was gone by the next session, and the reload loop it had already
proved fixed came back in a different form. It now lives at
`lex/test_project/tests/init/harness/theme_follower_harness.mjs` and runs under
pytest (scenario 1.280) when `node` is on the machine, skipping when it is not —
a missing JS runtime is a fact about the machine, not a defect in the code.

It models the one distinction a reload loop turns on: state that survives
`location.reload()` (`localStorage`, `sessionStorage`) and state that does not
(the window, its listeners, every flag on it). Eight cases, 18 checks.

### Batch 1ad addendum — the in-frame path (scenario 1.269)

The relay alone did not fix a real deployment: a light Streamlit page went on
hosting dark widgets. Cause: `localStorage` in a **cross-site** iframe is
partitioned by top-level site in current browsers, so the relay framed by lex-app
writes to a partition the standalone Streamlit page never reads. The relay is
still correct for same-site deployments; it is not sufficient.

The widgets are *children* of the Streamlit page, so that boundary needs no
storage at all:

```
widget frame (lex-app origin)  --postMessage 'theme'-->  shim (Streamlit origin)
                                                            |
                                              writes lex.theme.mode HERE
                                                            v
                                        follower in the page reloads with
                                            corrected embed_options
```

The shim is served by the Streamlit server, so it is same-origin with the page —
which is exactly why its write reaches the follower when the relay's does not.
Handled entirely in the shim: no `setComponentValue`, so no Python rerun, and the
author's `on_status` branch never sees a theme envelope.

Scenario 1.269 pins the three links, each silent when broken:

| Link | Failure if dropped |
|---|---|
| `render_widget_host` accepts and forwards `theme_storage_key` | shim has no key, returns without writing |
| both host call sites supply it (page **and** log dialog) | the dialog opens unthemed |
| the shim reads it from args | a second hardcoded copy, free to drift |

Frontend twin: F12.44–F12.45 (the emit side).

### Batch 1ad addendum 2 — lifetime of the follower (scenario 1.270)

Found by re-reading the follower against Streamlit's rerun model rather than by a
failing test. The install flag was on the **page** (persists across reruns); the
`storage` listener was on the **component iframe** (destroyed and recreated per
rerun). That pairing works for exactly one render:

```
render 1:  flag unset  -> install, listener on iframe A
rerun:     iframe A destroyed, iframe B created
render 2:  flag SET    -> return early, iframe B adds no listener
           => nothing is listening, nothing is logged
```

Both now live on the page. The initial read moved to the page's storage too,
which also handles the common ordering where an embedded widget announces its
theme *before* this block renders.

Also added: one `console.info` per decision (`[lex-theme] asked for … ; showing …`)
in the follower, and one in the shim on write. Three cross-context hops with no UI
of their own otherwise make "never arrived" and "arrived and was already correct"
look identical from the outside.

Harness re-run after the move: 7/7, including the new pre-existing-stored-value
case that covers the widget-writes-first ordering.

### Batch 1ad addendum 3 — shorten the embedded path (scenario 1.271)

Two rounds of debugging had been spent guessing which link in a five-link chain
was silent. The chain itself was the problem:

```
before:  widget -> shim -> localStorage -> storage event -> follower -> reload
after:   widget -> shim -> follower -> reload
```

The shim is already inside the Streamlit page's frame tree and same-origin with
it, so it never needed storage to reach the page. The follower now publishes
`host.__lexThemeFollow` and the shim calls it directly.

The storage route stays — it is the only way in for a writer holding no handle to
the page:

| Writer | Route |
|---|---|
| widget-host shim (embedded) | direct call, storage as backup |
| relay iframe (standalone page) | storage |
| a sibling Streamlit tab | storage |
| shim reporting before the follower rendered | storage, read at install |

Harness after the change: 8/8, covering the direct call, the storage route, the
pre-render ordering, and a mixed burst reloading once.

### Batch 1ad addendum 4 — the measurement was lying (scenario 1.272)

The bug that made every earlier fix in this batch look ineffective.

```
'rgba(0, 0, 0, 0)'  ->  old measurement says "dark"
```

Four zeroes pass a `length < 3` guard and compute a Rec. 601 luma of 0 — pure
black. So any page whose measured element painted no background of its own
reported **dark**. A light page asked to become dark then hit
`if (!now || now === mode) return;` and stopped, while logging that the page was
already correct.

Every previous round of debugging was downstream of a measurement that was
confidently wrong, which is why shortening the delivery chain changed nothing.

| Fix | Why |
|---|---|
| Guard on **alpha**, not component count | `rgba(0,0,0,0)` has four components — one *more* than the old guard required |
| Several candidate elements, in order | Which element carries the theme background is Streamlit's business and has moved between versions |
| OS preference as last resort | With no theme in the URL, that is what Streamlit itself follows — a reasoned answer, not a guess |

Harness: 10/10, including the exact regression (transparent `.stApp` on a light
page must still reload) and the inverse (transparent everywhere with an OS
preference of dark, told dark, must stay put).

### Batch 1ad addendum 5 — make it observable (scenario 1.273)

Four rounds of this were debugged by inference. The mechanism spans three
browsing contexts, the reports arrive as screenshots, and console output was not
reaching the diagnosis. So the state is now renderable in the page:

```
LEX_THEME_DEBUG=1
```

```
lex-theme diagnostics (LEX_THEME_DEBUG)
page showing: light   measured bg rgb(255, 255, 255)
url embed_options: (none)
stored on this origin: dark
widget last reported: dark via direct, 3s ago
follow entry point: function
reload already used: no
```

Each line answers one of the questions that previously needed a guess — in that
example, the theme arrived, the page measured correctly, and the reload had not
fired, which localises the fault to `follow()` rather than to delivery.

**Spliced, not gated.** When off, the panel code is *absent* rather than
present-and-skipped: no production page carries it, and no later edit to a
runtime guard can leak a debug box into a dashboard. 1.273 also pins that the
follower is byte-identical in both variants — diagnostics observe the mechanism,
they never alter it.

## Batch 1af — The mode switch and the branded theme compose (2026-08-28)

- **Scenario:** 1.300
- **Status:** complete (2 pass)
- **Source under test:** `lex/lex_app/streamlit/theme/` (batch 1ae) +
  `lex/streamlit_theme.py` (batch 1ad)
- **Test file:** `lex/test_project/tests/init/test_1af_theme_switch_preserves_brand.py`

Found by merging the two theme branches, not by either one alone.

Batch **1ae** brands Streamlit at launch from LEX design tokens. Batch **1ad**
switches mode at runtime by reloading with `?embed_options=light_theme|dark_theme`.
Read separately, 1ad looks like it *destroys* 1ae — the URL option seems to select
Streamlit's built-in palette, which would discard the branding on every follow.

It doesn't. In the 1.58 bundle the URL option is a preference **signal**, and the
resolver prefers the custom variant of that mode:

```js
Light: ["Custom Theme Light", "Light"]   // custom first, built-in as fallback
Dark:  ["Custom Theme Dark",  "Dark"]
```

`Custom Theme Light`/`Custom Theme Dark` exist **only** when the config supplies
both `[theme.light]` and `[theme.dark]`. A config with only the flat `[theme]`
section produces one unnamed custom theme that this table cannot reach — so the
switch would fall through to the built-in and the brand would vanish.

**So 1ad is safe because 1ae populates both mode sections** — a dependency neither
batch states. The config is generated, so collapsing it to a single flat section
would read as a harmless simplification: the theme would still look right until
someone switched mode.

Second half pins that the two mode vocabularies stay distinct — `"dark"`
internally, `"dark_theme"` in the URL — because Streamlit drops an unrecognised
embed option without complaint.

### Batch 1af addendum — `lex_view(theme=)`, the third mechanism (scenario 1.301)

Taken **selectively** from `origin/feat/lex-brand-tokens-and-theme-handshake`,
because most of that branch is superseded:

| Part of that branch | Taken? | Why |
|---|---|---|
| `_lex_view_component` theme handshake (+32) | **yes** | genuinely new; not on `lex-app-v2` |
| `embed.py` `theme=` parameter (+13) | **yes** | same |
| `lex_view callbacks.md` theme section | **yes** | documents the above |
| `design_system/lex_tokens.py` (733 lines) | **no** | `lex-app-v2` has 787 lines via #686, with a CI freshness gate — merging would be a 54-line regression |
| `.streamlit/config.toml` (+13) | **no** | batch 1ae's generated config is authoritative and byte-asserted |
| `tools/ai_faq.py`, `setup_with_ai.py`, CI workflow | **no** | superseded by #686 |

Direction matters. `lex_view(theme=)` pushes the host's mode **down** into an
embedded lex-app iframe. The theme follower (1ad) has lex-app own the mode and
Streamlit follow — the exact inverse authority. They coexist because the
envelopes differ by source tag (`lex-app-host` downward, `lex-app` upward) and
neither side listens to the other, so there is no loop.

**Documented gap, asserted not implied:** the React app reads neither `?theme=`
nor the inbound `theme` message, so `lex_view(theme=)` is inert on the frontend
today — while reading as if it works: it validates its input, appears in the URL,
and has no effect. The third assertion in 1.301 records that; it should be
deleted and replaced with an effect test when the consumer lands.

## Batch 1ag — SPA assets are cacheable, and responses are compressed (2026-08-28)

- **Scenarios:** 1.302-1.303
- **Status:** complete (4 pass)
- **Source under test:** `lex/react/views.py` (`serve_react`), `lex/lex_app/settings.py` (MIDDLEWARE)
- **Test file:** `lex/test_project/tests/init/test_1ag_spa_asset_caching.py`

Reported as "the loading speed... taking way too long". Measured, not guessed.

The built SPA is **one chunk of 6281 KB** (1895 KB gzipped), and `serve_react`
stamped **every** file with `no-store, no-cache, must-revalidate, max-age=0`.
`no-store` is the strongest form — the browser may keep no copy at all — so
nothing was reused across loads and nothing shared between a page and its
iframes:

| Page | Re-downloaded per load |
|---|---|
| main app + 1 widget iframe | 12.3 MB |
| main app + 3 widget iframes | 24.5 MB |
| main app + 13 widget iframes | 85.9 MB |

Hashed assets are content-addressed, so they are safe to cache forever and
same-origin iframes share one HTTP cache. `assets/…-<hash>.<ext>` now gets
`public, max-age=31536000, immutable`.

**The other half is tested just as hard**, because inverting the split is worse
than the original bug: a pinned `index.html` names hashed bundles a deploy has
replaced — blank app, 404s, no way to publish a correction. The hash is *required*
rather than inferred from the directory for the same reason.

`GZipMiddleware` added for the cold-cache path (6.3 MB → 1.9 MB), pinned near the
top of `MIDDLEWARE` since it compresses on the way out.

**Not fixed here — the next real win.** The 6 MB chunk itself. `src/index.tsx`
imports `ag-grid` at the entry, and `/embed/widgets` is registered *inside*
`<Admin>` beside six `<Resource>` declarations — so a Calculate button loads AG
Grid Enterprise, ten `ra-*` enterprise packages, `moment` and a markdown editor.
Route-level `React.lazy` cannot help, because the entry and `<Admin>` load first.
It needs a separate Vite entry mounting `<AdminContext>` only (no `AdminUI`, no
resources). The embed route's own import graph is **78 modules**.

## Batch 1ah — Per-user metadata is briefly cacheable (2026-08-28)

- **Scenarios:** 1.304-1.305
- **Status:** complete (9 pass)
- **Source under test:** `lex/api/views/ModelStructureObtainView.py`
- **Test file:** `lex/test_project/tests/init/test_1ah_metadata_cache_headers.py`

From the network log after batch 1ag landed: **171 requests** for one Streamlit
page, with `api/model-structure` fetched **five to six times**.

Nothing was looping. Each embedded lex-app frame is its own JS realm with its own
query cache, so six widget blocks meant six independent runtimes each wanting the
tree once. And that endpoint is expensive to *produce* — it deepcopies the
structure, then instantiates every model class and evaluates its list permission,
per request.

The browser HTTP cache **is** shared across same-origin frames, so
`private, max-age=30` collapses N fetches into one — no client-side coordination,
no shared-state machinery.

| Header | Why |
|---|---|
| `private` | The tree is permission-pruned. A shared cache serving it onward would disclose which models another user can see — a confidentiality bug, not a performance one |
| `max-age=30` | A staleness budget for permission changes, not a guess |
| `Vary: …, Cookie` | Extended, never overwritten — DRF sets `Vary` for content negotiation, and clobbering it misbehaves only under a cache |

`LEX_METADATA_CACHE_SECONDS=0` disables it. 1.305 pins that `0` means `no-store`
rather than silently falling back to the default (which would read as disabled
while still caching), and that a blank or malformed value cannot take the
endpoint down — it is an env var, so it will eventually be both.

Also applied to `model-styling`, the same class of per-user metadata.

## Batch 1ai — Component frames load without being scrolled to (2026-08-28)

- **Scenarios:** 1.306-1.307
- **Status:** complete (4 pass)
- **Source under test:** `lex/lex_app/streamlit/eager_frames.py`, wired from `lex/streamlit_app.py`
- **Test file:** `lex/test_project/tests/init/test_1ai_eager_component_frames.py`

Reported as "the components trigger when I scroll to them". The cause is
Streamlit's, not ours — `ComponentInstance` in 1.58:

```js
styled('iframe')(({ componentReady }) => ({
  display: componentReady ? 'initial' : 'none',
}))
<iframe data-testid="stCustomComponentV1" height={frameHeight ?? 0} ... />
```

A component's frame is `display: none` until the code **inside** it calls
`setComponentReady()` — which it can only do once loaded. Browsers deprioritise
hidden frames and commonly defer off-screen ones outright, so nothing fetches
until scrolling changes visibility. Streamlit's skeleton placeholder is what was
on screen.

`loading="eager"` on our inner iframe never had a chance: that frame lives
*inside* the hidden one.

The fix holds the frame open across its load — `display: block; height: 0`,
rendered but occupying nothing — and releases it the moment Streamlit writes a
height, which only happens after ready.

| Property | Why |
|---|---|
| Targets `stCustomComponentV1` only | A blanket iframe selector would force layout on elements hidden on purpose |
| Inline, never `!important` | Inline already beats the emotion class; `!important` would pin the frame at zero height *after* it loaded |
| One `release()` for all three exits | Ready, timeout, and detached. A frame left holding our styles is an **invisible** widget — worse than a slow one |
| MutationObserver | Streamlit rebuilds the tree each rerun; a one-shot sweep would only ever catch the first render |

Behaviour verified against DOM doubles (7 cases). No JS runner in this repo, so
that harness is not in CI — the Python scenarios pin the structural properties.

### Batch 1ad addendum 6 — following is switchable (scenario 1.274)

Reported: *"the streamlit is always in dark mode, you cannot change it."*

That is a direct consequence of how following works. It reloads with
`?embed_options=<mode>_theme`, and in Streamlit's resolver the URL is checked
**first** — above the stored theme, and above Streamlit's own theme menu. So a
followed page has lost its theme control from the user's side: the menu stops
responding, and `_streamlit_structure` cannot override it either, because a query
parameter is not something app code gets a say in.

Ruled out first: the launch flags merged in 1ae are **not** the cause — they emit
`backgroundColor=#ffffff` with proper `theme.light`/`theme.dark` blocks and no
`base` override.

**Default is on**, by product decision: the two surfaces are meant to read as one,
so lex-app decides the mode and Streamlit matches — rather than branded widgets
sitting on a mismatched page. The cost above is the accepted trade, and it is
stated in the API docstring rather than left to be discovered.

```bash
LEX_THEME_FOLLOW=0   # opt out where a page needs its own theme control
```

The escape hatch is **tested**, not just documented — in every spelling an
operator would reach for, and a blank value reads as *on*, because an unfilled
deployment template must not silently disable a default.

A page already pinned is freed by opening it once **without** `embed_options` in
the URL — with following off, nothing puts it back.

The eager-frames script (batch 1ai) is deliberately **not** gated on this. It
governs *when* component frames load and has nothing to do with the theme.

### Batch 1ad addendum 7 — light on first load (scenario 1.275)

Reported as *"both are always dark at first"*. Neither product chose it —
Streamlit falls back to `prefers-color-scheme` by design, and react-admin resolves
`defaultTheme || (prefersDarkMode && darkTheme ? 'dark' : 'light')`, so merely
*supplying* a `darkTheme` handed lex-app's default to the OS.

The follower now treats "nothing agreed yet" as **light** rather than leaving the
page on Streamlit's own default. lex-app sets `defaultTheme="light"` on both
`<Admin>` and `<AdminContext>` (frontend F12.48), so the two agree on first paint.

Cost: at most one reload, and only where the page was about to be the wrong
colour — on a light machine the measured mode already matches and `follow()`
returns without acting.

Verified against DOM doubles that it **terminates**: the reloaded page
re-evaluates with the mode now in its URL and stops. No loop.

A stored choice still wins on both sides. This decides the first load only.

### Batch 1ad addendum 8 — cooperate with Streamlit's theme menu (scenario 1.276)

The user opened Streamlit's Settings dialog, saw **Choose app theme → "Use system
setting"**, and said *"I think this is overriding the streamlit behaviour."*

That was the root cause, and everything in this batch before it was downstream of
it. Following used `?embed_options=<mode>_theme`, which sits at the top of
Streamlit's resolver — so the menu not only stopped applying, it stopped
**saving**:

```js
Cae = e => { if (!Pa() || (Rw(), xg() || Sg())) return; /* persist */ }
//                              ^^^^^^^^^^^^^ a URL theme is present
```

The follower now writes the key the **menu itself** writes:

```
stActiveTheme-<pathname>-v2   ->   JSON "Light" | "Dark" | "System"
```

so the two cannot disagree. The menu keeps working, shows the truth, and a choice
made there persists. A reload is still required — Streamlit reads the theme at
boot — but the URL is left alone, which is the whole difference.

**1.272 was rewritten, not deleted.** The luma measurement it pinned is *gone*
rather than fixed: the mode is now read from Streamlit's selection instead of
inferred from pixels, and "System"/unset both mean the OS decides, which
`prefers-color-scheme` answers exactly. Its job now is to stop anyone
reintroducing measurement.

A URL that already pins a theme makes the follower **stand down** and log how to
clear it — earlier versions put those parameters there, and a pinned tab would
otherwise spend its one reload per load, forever.

Harness after the rewrite: 8/8.

### Batch 1ai addendum — the frames the first fix missed (scenario 1.308)

Reported after the first version: *"some iframes load when we scroll to them."*
**Partial** success is the shape of a race, not a wrong mechanism.

Streamlit flips a component frame between hidden and shown by swapping the
emotion **class** — an attribute change, not a DOM insertion. The observer
watched `childList` only:

```
frame exists, not yet display:none  ->  first sweep checks it, skips it
Streamlit swaps the class           ->  attribute change, no callback
                                    ->  never looked at again
```

Those were the ones still waiting for a scroll.

| Change | Why |
|---|---|
| `attributes: true` with `attributeFilter: ["class", "style"]` | The class swap is the signal. Filtered, because *every* attribute would fire on each `height` write Streamlit makes as components report in |
| Bounded backstop re-sweep | Covers orderings not yet thought of — after two rounds of exactly that, worth paying for. Bounded, because an unbounded timer on a dashboard left open all day is a worse and quieter bug than the one it fixes |

Harness after the fix: **6/6**, including the exact regression — a frame hidden
*after* the first sweep, driven through an attribute mutation with no insertion.

## Batch 1aj — Streamlit sidebar chrome (2026-09-01)

- **Scenarios:** 1.309-1.314
- **Status:** complete (11 pass)
- **Source under test:** `lex/lex_app/streamlit/sidebar.py`, wired from `lex/streamlit_app.py`
- **Test file:** `lex/test_project/tests/init/test_1aj_streamlit_sidebar_chrome.py`

The sidebar was a teal link floating in an empty navy column. Teal is this
palette's accent — it reads as *primary action*, and logging out is not one.

It now carries lex-app's chrome: brand lockup, signed-in user with an initials
avatar on the active-item tint, hairlines, and a log-out row weighted like a
navigation item. Identity sits in the **sidebar** rather than a top bar — the
reverse of lex-app, and deliberate: lex-app puts the user menu top-right because
its sidenav is full of navigation, while a Streamlit page has no top bar of ours
and a mostly empty sidebar.

**Two boundaries, both asserted, because both are invisible when crossed:**

| Boundary | Why it needs a test |
|---|---|
| Owns the **container** only | Two components deciding a page's navigation means the author's loses quietly, depending on call order |
| Depends on **no Streamlit internals** | No `data-testid`, no emotion class — an upgrade renaming one would break this by looking slightly wrong rather than by raising |

**Accepted cost of the second, named rather than discovered:** the log-out row is
not truly bottom-pinned, because pinning needs exactly those selectors. It is
last in call order instead, which puts it at the bottom without touching
Streamlit's layout.

1.309 covers the real hazard rather than the styling: the display name comes from
the identity provider and is rendered through `unsafe_allow_html`, so a hostile
`preferred_username` would execute in the session of whoever opened the
dashboard. Name, subtitle and the sign-out href are all escaped.

Colours derive from the vendored `lex_tokens` (`NAVY`, `TEAL`) rather than being
retyped, so the sidebar cannot drift from the product it imitates — silently, in
the one place a user sees both side by side.

### Batch 1aj addendum — the real logo (scenario 1.311)

The text wordmark is replaced by lex-app's own `dark-lex-logo.svg` — the same
file its sidenav imports, white wordmark on teal, which is what a navy surface
needs.

| Decision | Why |
|---|---|
| Vendored into `lex/assets/` | Already declared package data. Referencing the frontend build instead would break at the next deploy — those filenames carry content hashes |
| Placed by `st.logo`, not by us | Reported as misplaced when hand-placed: the sidebar's *user content* begins below Streamlit's header, so the image sat under the collapse control with the header's whitespace above it. `st.logo` renders into the header slot — top of the sidebar, on the collapse control's line, exactly where lex-app puts its own |
| Guarded on the file existing | `st.logo` raises on a missing path; a packaging mistake should cost the logo, not the page |

**Known limit, stated rather than discovered:** `st.logo` also renders in the
app's upper-left when the sidebar is **collapsed**, and that surface follows the
page theme — so this white wordmark is hard to see on a light page there.
Choosing a variant would mean guessing a client-side value server-side, which is
the trap this session already fell into once.

**It also surfaced an older packaging bug**, unrelated to the logo:
`lex.lex_app.streamlit._widget_host_component` was missing from
`[tool.setuptools.package-data]`, so the widget-host shim's `frontend/` would
**not ship in a wheel** — `lex_widgets()` would fail to find its component on any
non-editable install. An editable install reads the source tree, which hides it
completely.

Now declared, and 1.311 asserts the *rule* rather than the instance: every
`_*_component` that ships a `frontend/` must appear in package-data.

### Batch 1aj addendum 2 — ordering (scenarios 1.310/1.311)

Marked up on a screenshot: logo to the very top, identity and log out to the
bottom. Streamlit's sidebar is:

```
stSidebarContent -> [ stSidebarHeader   (logo, collapse button) ]
                    [ stSidebarNav      (st.navigation's list)  ]
                    [ stSidebarUserContent                      ]
```

So `st.logo` already lands above even the page navigation — the logo appearing
mid-sidebar was a **stale module**, not a placement bug: `_streamlit_structure.py`
is watched and reloads, while `sidebar.py` is an installed package held in
memory. Only identity actually had to move.

It is now one **account block** — identity and the way out belong together —
rendered after `main()`, so the app's navigation sits above it with neither side
coordinating.

**One selector, and its bargain.** Call order alone puts that block under the nav,
not at the foot of the panel, and pinning genuinely needs a selector. So there is
exactly one:

| | |
|---|---|
| It is a `data-testid` | Streamlit's own testing surface — far more stable than a generated emotion class |
| It sets layout only | Asserted: no colour, visibility, or `!important`. A rule that did would fail *invisibly* and unattributably |
| It degrades | If it stops matching, the block sits in normal flow — where it would be anyway. Failure mode is "not pinned", not "broken" |

### Batch 1aj addendum 3 — one logo per background (scenario 1.312)

The previous round *named* this limit; this fixes it. `st.logo` fills two slots
with different backgrounds, and both were getting the dark file:

| Slot | Background | Variant |
|---|---|---|
| Sidebar | brand-navy in either mode | `dark-lex-logo.svg` — white wordmark |
| App upper-left (sidebar **collapsed**) | follows the page theme | `lex-logo.svg` — navy wordmark, via `icon_image` |

Reported as the collapsed logo being nearly invisible, which is exactly what a
white wordmark on a light page looks like.

**Two files rather than one adaptive SVG, on purpose.** An SVG can switch fills
on `prefers-color-scheme` — but that follows the *operating system*, while both
products deliberately default to light regardless of it. A dark-OS user on a
light page would get white on white: the same class of mismatch this cluster
spent 1.261–1.276 removing.

The test asserts the **fills**, not the filenames. The names differ by one word,
the files by three hex values, and swapping them yields a logo invisible on
exactly one surface — which no reviewer would catch and a filename assertion
would happily pass.

**Residual, still stated:** collapsed *and* dark gives navy on dark. `st.logo`
takes one image per slot, and choosing between them would mean reading a
client-side theme from Python.

### Batch 1ad addendum 9 — the reload loop (scenario 1.277)

Reported as the page flipping between light and dark without stopping. The guard
was on the wrong object:

```js
if (host.__lexThemeReloading) return;
host.__lexThemeReloading = true;
host.location.reload();          // destroys the window holding that flag
```

That stopped a second reload *within* one load and nothing across them. Two
independent inputs feed `follow()` — the stored agreement, and a widget reporting
its own palette — so when they disagree, each load flips the other way.

They disagree precisely when the widget frames can't see lex-app's storage
(third-party frames get partitioned storage) and fall back to the light default
while the agreement key says dark.

**The ledger now lives in `sessionStorage`** — it survives a reload and is scoped
to the tab, which is the lifetime a cross-reload guard actually needs. It records
what was last reloaded *for*, so a contradiction is recognisable rather than
merely repeatable. Bounded to two reloads per episode, then it refuses and says
why.

**The guard must not become the bug in turn**, so `follow()` now knows how it
heard:

| Reason | Treatment |
|---|---|
| `storage` | A fresh, deliberate change made elsewhere — clears the ledger, always honoured |
| `install` / `widget` | Re-reads of existing state — the two that can argue |

And the window expires, so sync doesn't work once per tab and then quietly stop.

Harness reproduces the loop directly — agreement `dark`, widgets reporting
`light`, twelve loads — and asserts it terminates in at most two: **5/5**.

### Batch 1aj addendum 4 — sizing and alignment

Both slots marked up: bigger in the sidebar, and the collapsed one lined up with
the page text.

**Size** comes from `st.logo`'s own `size="large"` rather than CSS — a native API
beats a rule that has to survive Streamlit's markup.

**Alignment can't**, because each slot sits flush against a different edge:

| Slot | Was | Now |
|---|---|---|
| Sidebar | further left than the navigation it heads | inset to match the nav items |
| App header (sidebar collapsed) | against the window edge, while the page text began well inside it | inset to the content column |

Both are pure inset corrections, so they join the bottom-pin under the same
**layout-only** limit — which the scenario now asserts across *every* rule in the
block, not just the pin. That limit is what keeps the whole selector dependency
cheap to lose: if it stops matching, the logo is merely back where Streamlit put
it.

The content inset is one named constant, in `rem` — an inset in `px` wouldn't
track text scaling, and lining up with text is the entire point.


### Batch 1ad addendum — the reloads that were left (scenarios 1.278-1.280)

1.277 bounded the loop. Reported again anyway:

> Streamlit reloads after a moment, so I'll be using it and it reloads by itself.

Bounding stopped the *flipping*. It did not stop the *interruptions* — a bounded
episode still restarts every time the ledger's window expires, and the
contradiction that starts it never heals on its own.

**The three inputs to `follow()` are not equals.** That is the whole fix:

| Reason | What it is | Reload? |
|---|---|---|
| `install` | the page is booting anyway | yes — costs nothing |
| `storage` | somebody just chose a theme | yes — acting is the point |
| `widget` | an embedded frame describing *itself* | **no** |

Only the third arrives while someone is using the page, and it is the one that is
merely an observation. A widget saying "I am light" is not a request to reload the
dashboard. The report is still written to the agreed key, so the next natural load
picks it up.

It is also why the disagreement was *permanent*: widget frames are cross-site and
get partitioned storage, so they cannot read lex-app's real preference and report
its **default** — forever. Which is why the memory of a contradiction is now
sticky for the tab rather than windowed like the ledger. The ledger still expires,
so a deliberate change an hour later is not mistaken for the tail of an old loop;
"these two disagree" does not expire, because it stays true until something
changes it.

**Silencing the direct route looked complete and was not.** The shim writes the
agreed key *before* calling the page, and a same-origin iframe's write reaches its
parent as a `storage` event — the same shape as a person switching theme in
another tab. The identical report simply took the other road:

```
widget → shim → localStorage.setItem(...)  ──storage event──▶  follower  (reloads!)
              └─────────── __lexThemeFollow(...) ───────────▶  follower  (silenced)
```

The shim now marks the write as its own before making it, and the follower reads
route as route, not as authority. Conversely a genuine `storage` change now
outranks *every* refusal below it, including one this load already made —
otherwise the escape hatch the stand-down message advertises ("change the theme in
lex-app or Streamlit's menu") would be closed by the refusal that suggests it.

Case 7 of the harness is this exact path. It fails against the pre-fix script and
passes after, which is the only reason to have it.

**Then 1.278 shipped inverted**, and broke theme following outright — reported as
"theme switch isn't working", a light page hosting a dark widget.

Refusing a widget report its reload is true of a *re-assertion* and false of a
*report*. In a **same-site** deployment the widget frame is the only messenger:

```
lex-app writes preference → widget frame (same origin, CAN read it) → shim → page
```

The relay cannot cover for it, because the shim already wrote that value and
`storage` does not fire for an unchanged one. The change was swallowed whole.

The error was generalising "widget frames cannot see lex-app's storage" from the
partitioned **cross-site** case to every case. It is false when the origins match
— which is the deployment we actually run.

The rule is now **act versus forget**:

| Input | May reload? | May clear the loop memory? |
|---|---|---|
| `install` | yes | no |
| `storage` (unclaimed) | yes | **yes** |
| `widget` | yes | **no** |

A widget re-asserts on every rerun, so letting an assertion *forget* wiped the
record of a contradiction several times a minute and restarted the bounded loop
— that was the mid-use reloading. Denying the right to forget fixes it; denying
the right to act does not, and breaks the carrier. The sticky stand-down was what
actually stopped the reloads all along.

**Why it shipped green through a suite built to catch this:** no harness case had
a widget report carrying real *news* — every case re-asserted a disagreement.
Case 9 adds it, and fails against the broken commit.

### Batch 1aj addendum 5 — the bottom pin, for real (scenario 1.313)

The account block was asked to the foot of the sidebar twice. The first attempt
shipped CSS that matched and did nothing:

```css
div:has(> div[data-lex-account]) { margin-top: auto; }   /* live, and inert */
```

The child combinator bound to the innermost wrapper Streamlit puts around markdown
output. That element is not a flex child of the column, so `auto` had no free space
to consume. No error, no warning, and invisible to a test asserting the selector is
present — which is what the batch had.

So 1.313 asserts the two things the pin actually needs, both of which the broken
version failed:

- a **descendant** match, since Streamlit's wrapping depth is not ours to predict;
- an unbroken **flex column** from the panel down, or `margin-top: auto` resolves
  to zero however well the selector matches.

**This spends a Streamlit dependency**, reversing the batch's original "no
internals" boundary. Named rather than discovered: call order cannot put a block
at the foot of a panel, and the foot is what was asked for. The terms are the same
ones the rest of this cluster uses — `data-testid`, not a generated emotion class —
under the layout-only limit, so a Streamlit upgrade can only ever make it *not
pinned*.

**And no magic number.** `min-height: calc(100vh - 9rem)` reserved the header and
nav with a constant that is right for exactly one app: the nav's height is however
many pages the author declared. Smaller nav → the block floats mid-panel; larger →
a scrollbar in a sidebar with no reason to scroll. `min-height: 100%` on a flex
column asks for the same thing knowing nothing, and grows instead of clipping when
the content genuinely overflows.

**And the pin may not squash its neighbours** — read from Streamlit's own styles,
not assumed. `stSidebarContent` is `position: relative; height: 100%; overflow:
auto`: a *scroll* container, and not a flex container until this CSS makes it one.
Its header carries `height: theme.sizes.headerHeight` — a fixed height on a block,
a starting point on a flex item, where the default `flex-shrink: 1` would let the
column take it back and squash the logo on a short sidebar. The navigation below
is the author's and no more ours to compress. Both are held at `flex: 0 0 auto`;
the account block alone flexes, and only *grows* (`1 0 auto`). Letting it shrink
would squeeze the way out of the app on exactly the sidebar that is already too
full, while the real scroll container sits one level up and would have handled it.

**One test-authoring fix rides along.** Three times in this cluster, an assertion
forbidding a property tripped on a *comment* explaining why that property was
rejected — training the author to write worse comments to keep the suite green.
`_rules_only()` strips comments before asserting.


### Batch 1aj addendum 6 — what running it found (scenario 1.314)

Every earlier scenario in this batch asserts on markup as a *string*. Rendering
the component in a real Streamlit page — no lex-app, no auth, just `st.logo` +
`st.navigation` + `render_account` — found something no string assertion would:

`st.markdown(..., unsafe_allow_html=True)` parses **markdown first**, and
markdown has opinions about whitespace that HTML does not:

- a blank line ends an HTML block
- a four-space indent is a code block

The pretty-printed markup satisfied both. With no subtitle, the placeholder left
a whitespace-only line; markdown read it as blank, closed the HTML block, and
rendered the following indented `</div>` **as literal text in a code box** — in
the sidebar, to the user.

It was invisible in every screenshot taken until then because every account
anyone had looked at *had* an email to put in the subtitle.

Both builders now emit one line. Joined with a **space**, not welded: HTML
attributes are whitespace-separated, so joining with nothing turns
`target="_top"` and `style="..."` into a single unparseable attribute — the bug
the obvious fix introduces. The scenario asserts no builder emits a newline at
all, so no future edit can reintroduce a blank line or an indent.


### Batch 1ad addendum — what running it found (scenarios 1.281-1.282)

Reported a third time as "the theme is not working, the switch never works."
Every previous fix in this batch reasoned about the emitted string. This one ran
the real follower inside a real Streamlit page — `st.navigation`, the generated
custom theme, no lex-app and no auth, because neither is part of the mechanism.

That immediately established what was **not** wrong: the storage key is exactly
right (`stActiveTheme-/tree-v2`, matching what Streamlit writes from its own
menu), the value format is right (`"Dark"`, not `"Custom Theme Dark"`, even with
a custom theme installed), the follower is same-origin with the page, and
`__lexThemeFollow('light')` from a widget correctly wrote the key and reloaded.

Then two silent failures, either one sufficient alone:

**1.281 — a stale URL pin disabled the sync permanently.** A theme in the page's
URL outranks both this key and Streamlit's own menu. The previous answer was to
stand down and log how to clear it. But *earlier versions of this script put that
parameter there* — so standing down converted our own past mistake into a
permanent, per-URL failure, carried by any bookmark, pinned tab or shared link,
with a single `console.info` as the only evidence. It now strips the theme values
and keeps every other embed option; the page self-heals in one load.

**1.282 — the first correction waited for a frame that never came.** Install ran
inside `requestAnimationFrame`, which does not fire while a document is not being
rendered. Anyone whose Streamlit page finished loading **unfocused** never got the
correction at all — and that is the normal case here, since people open lex-app
and the dashboard side by side and look at one of them.

A/B against a real page at `visibilityState: "hidden"`:

| | theme key | page |
|---|---|---|
| before | `null` | OS default (dark) |
| after | `"Light"` | corrected (white) |

Nothing in that path needs a frame — it reads storage and a media query.

**Note for the next person.** Three assertions in this batch have now tripped on
the script's own *comments* rather than its code, and a check written for this
very fix did it again. Grep the emitted JS, and strip comments first.


### Batch 1ad — the mechanism replaced (scenarios 1.1809-1.1815)

> "It's slow and unreliable, I can easily break it."

Correct, and structural. Every version until now wrote Streamlit's stored theme
key and **reloaded**, on the premise that Streamlit resolves its theme once at
boot so a reload was unavoidable.

**The premise was false.** Streamlit's own menu changes the theme *live* — dark
to light with no navigation — because it goes through React state, not storage.

The reload was the whole problem. Slow: a change cost a full page load, two when
the page booted wrong. Unreliable: the ledger, the sticky stand-down, self-report
marking and the one-reload flag existed *only* to make reloading survivable.
None of them addressed the theme; each could get stuck. Deleting the reload does
not fix those bugs — it makes them unreachable. Scenarios 1.277-1.280 and the
DOM-double harness are retired with it.

The new flow is **one-directional**, which is what removes the arguing:

```
lex-app theme change
        │  clicks Streamlit's OWN theme control (live, no reload)
        ▼
Streamlit page theme changes
        │  RENDER event carries {base: "light"|"dark", ...}
        ▼
      shim ──postMessage──▶ widget frames
```

Nothing reports upward any more, so there is nothing to contradict.

**The shim had listened for RENDER since it was written, read `args`, and thrown
`theme` away.** Every part of the old design was reconstructing, badly, a value
Streamlit was already handing over for free on every render.

Verified end to end against a real Streamlit page with the real shim:

| path | result |
|---|---|
| Streamlit menu → page → widget | ~1s, no reload |
| `lex.theme.mode` → driver → page → widget | ~1s, no reload |
| `menuEverVisible` | `false` |
| `popoverLeftOpen` | `false` |

The menu-DOM dependency is the accepted cost, and it fails **harmlessly**: the
theme is left alone with a log, because nothing reloads or overrides. 1.1811 pins
that the mask is removed on both exit paths — a mask left behind would hide the
real menu from the user permanently, which is worse than the flash it prevents.


### Batch 1ad — the actual root cause (scenario 1.1818)

Four rewrites of the theme sync, each verified, each reported as still broken.
The mechanism was never the problem.

**The reporting environment runs Streamlit 1.54. `requirements.txt` has said
`streamlit>=1.58` since the theme work landed.**

The sync reads and drives Streamlit's *own* surfaces, and both changed shape:

| | 1.54 | 1.58 |
|---|---|---|
| stored theme key | `stActiveTheme-<pathname>` | `stActiveTheme-<pathname>-v2` |
| theme control in menu | *none* | `stMainMenuItem-theme-Light\|Dark` |

So the write-and-reload versions wrote a key 1.54 never reads, and the driver
looks for a control 1.54 does not have. Silent, total failure — while every
probe against a supported build passed.

**The lesson is procedural.** I read Streamlit's internals out of `.venv-test`
(1.58) and never once checked the version the app under test actually runs. A
version mismatch and a bug present identically from the outside; only the
environment distinguishes them. Verify the environment before verifying the code.

A floor nothing checks is not a floor, so `lex streamlit` now warns at launch,
naming the cost and the cure. A warning rather than a refusal — the rest of the
app is unaffected, and blocking a launch over a theme is the worse trade.
| Note | the breakout batch made the expiry a graceful re-login; this removes the re-login. Two defects had to be fixed for renewal to be possible at all: the token endpoint never published an expiry (the only code returning one, `_generate_new_token`, is unreachable **and** self-signs HS256, which the RS256/JWKS proxy would reject), and `_persist_jwt_to_session_if_needed` returned early whenever the stored token was still valid — so a token renewed *before* expiry, which is the only time renewal can arrive, was discarded and the session died at the original deadline anyway. 1.220 is the gate on that second one: it fails against the pre-fix proxy. A refresh token was deliberately **not** given to the embedded path — it would have to travel through the iframe URL into access logs, history and `Referer` headers. |

---

### Batch 1ab — Ignored client-role self-cleanup (`client-admin` platform role, LEX-5) ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.223 – 1.229 |
| Type | U |
| Files covered | `lex/lex_app/management/commands/init.py` (`IGNORED_CLIENT_ROLES`, `strip_ignored_role_policies`, `delete_stale_ignored_role_policies`) |
| Test file | `lex/test_project/tests/init/test_1ab_ignored_role_policy_cleanup.py` |
| Test classes | `TestCluster01ab_IgnoredClientRolesSet` (1.223 ignore-set contents: `client-admin` in, `release-manager` gone), `TestCluster01ab_StripIgnoredRolePolicies` (1.224 stale `Policy - client-admin` removed from `auth_config`; 1.225 reference detached from a permission's `applyPolicies`, order preserved; 1.226 no-op when nothing stale), `TestCluster01ab_DeleteStaleIgnoredRolePolicies` (1.227 live delete by id via `get_client_authz_policies`/`delete_client_authz_policy`; 1.228 no-op when nothing live; 1.229 missing-id fail-fast, mirrors `delete_resources_individual`'s permission-id check) |
| Fixtures | `_make_sync_manager` (stubbed `kc_manager`, same pattern as cluster 1e/1g) |
| Tests landed | **7 pass / 0 fail** |
| Coverage gain | the LEX-5 admin-role-separation self-cleanup: `client-admin` replaces the abandoned `release-manager` in `IGNORED_CLIENT_ROLES`; a policy minted by an older lex-app for a now-ignored role is stripped from the in-memory `auth_config` (and detached from any permission's `applyPolicies`) before re-import, then deleted live from Keycloak once nothing references it |
| Status | ✅ Complete. Design: `local_wiki/projects/admin-role-separation-5/README.md`. The sync only ever ADDS `Policy - <role>` entries via Keycloak's `/authz/resource-server/import` endpoint (verified against the existing `ensure_client_role_policies`/`sync_standard_client_role_permissions` pattern — it never deletes what's absent from a re-imported payload), so the live delete of the stale policy is a separate step, run **after** `import_authorization_settings` succeeds so the detached `applyPolicies` reference has already landed in Keycloak and the policy-delete's referential-integrity check passes. Not independently verified against a live Keycloak instance (no cluster access from this change) — the live-delete ordering assumption is grounded in Keycloak's documented policy/permission referential-integrity behavior, not an in-repo test. |

### Batch 1ac — Streamlit session survival across an idle period ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.230 – 1.246 |
| Type | U |
| Files covered | `lex/proxy.py` (`internal_token`, `proxy` + `ws_proxy` credential precedence, `_jwt_user_payload`, `_session_user_payload`), `lex/streamlit_app.py` (`_adopt_header_token`, `_sync_tokens_from_headers`, `_pull_token_from_proxy`, `renew_access_token`, `authenticate_from_proxy_or_jwt`, `sync_keycloak_context_from_access_token`, `_token_refresher`, `start_token_refresh_thread_if_needed`, `_within_renewal_grace`), `lex/bin/lex.py` (`streamlit` — mints the shared secret) |
| Test file | `lex/test_project/tests/init/test_1ac_streamlit_session_survival.py` |
| Test classes | `TestCluster01ac_ProxyRenewalChannel` (1.230–1.235, 1.246), `TestCluster01ac_StreamlitTokenLifecycle` (1.236–1.245) |
| Fixtures | none — Starlette `TestClient` over the real `proxy.app`, a hand-signed SessionMiddleware cookie, capturing stand-ins for the HTTP and WebSocket upstreams, and a dict-backed `st.session_state` |
| Tests landed | **17 pass / 0 fail**; whole `init` cluster **315 pass / 13 skip, 87 subtests pass** |
| Coverage gain | the renewal path of a *running* dashboard, which had none: the pull endpoint and its secret guard, credential precedence on both the HTTP and WebSocket paths, and the Streamlit-side token lifecycle including the identity/expiry split |
| Prereqs | batches 1z (breakout) and 1aa (embedded renewal) — same auth path |
| Status | ✅ Complete — 14 of 17 scenarios fail against the pre-fix tree (the two pre-existing correct behaviours, 1.235 and 1.237, are kept as guards) |
| Note | Root cause was a lifetime mismatch nobody had named: `st.context.headers` is the handshake request, frozen for the life of a socket that Streamlit keeps open for hours, while the access token it carries lives minutes. Session auth then had local refresh *deliberately* disabled on the reasoning that the proxy manages it — true of the proxy's own traffic, but the proxy can only deliver a credential at handshake time, so nothing renewed the running script's copy. Three secondary defects compounded it: `auth_callback` sets `st_access` on every login and the cookie was consulted before the session, so a normal login reached Streamlit as `jwt` with `refresh_token: None`; `_sync_tokens_from_headers` adopted the header token on mere inequality, reverting each renewal on the next rerun; and the expiry path called `_invalidate_local_auth`, wiping identity and rendering "Missing user information" about headers that were present — sticky, because the next rerun re-read the same frozen headers. Renewal now pulls from the proxy, so the refresh token still has exactly one writer. |

### Batch 1ad — Streamlit's asset bundle served ungated, and session durability ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1753 – 1.1808 (first 1.247 – 1.302; renumbered +1506 on 2026-12-01, the range collided with five other batches) |
| Type | U |
| Files covered | `lex/proxy.py` (`_streamlit_static_dir`, `_build_static_routes`, `_apply_asset_cache_headers`, `_assert_static_bundle_present`, `PUBLIC_PROXY_PATHS`, `public_proxy`, `_get_upstream_client`, `_upstream_send`, `_iter_upstream`, `_build_proxied_response`, `_ensure_jwks_ready`, `_fetch_jwks_blocking`, `_get_jwks`, `_safe_next_path`, `_login_path`, `_login_url`, `_current_relative_path`, `_query_without_auth_token`, `_is_document_request`, `login`, `auth_callback`, `proxy`, and the `SESSION_SECRET` / `SESSION_SAMESITE` / `_build_token_store` startup guards), `lex/bin/lex.py` (`streamlit` launch args, `_warn_if_sessions_are_not_durable`) |
| Test file | `lex/test_project/tests/init/test_1ad_proxy_assets_and_session_durability.py` |
| Test classes | `TestCluster01ad_PublicAssetBundle` (1.1753–1.1757), `TestCluster01ad_AuthBoundary` (1.1758–1.1761), `TestCluster01ad_UpstreamForwarding` (1.1762–1.1765), `TestCluster01ad_JwksResilience` (1.1766–1.1769), `TestCluster01ad_LoginReturnPath` (1.1770–1.1773), `TestCluster01ad_BootstrapTokenHygiene` (1.1774–1.1775), `TestCluster01ad_SessionDurabilityGuards` (1.1776–1.1780), `TestCluster01ad_LaunchConfiguration` (1.1781–1.1782), `TestCluster01ad_ForwardingHardening` (1.1783–1.1788), `TestCluster01ad_StartupHardening` (1.1789–1.1792), `TestCluster01ad_RenewalDelivery` (1.1793–1.1798), `TestCluster01ad_StaleConnectionRecovery` (1.1799–1.1801), `TestCluster01ad_AccessLogging` (1.1802–1.1805), `TestCluster01ad_RefresherSurvivesReruns` (1.1806–1.1808) |
| Fixtures | none — Starlette `TestClient` over the real `proxy.app`, a streaming stub (`_RawStream`) over the `_upstream_send` seam, and `_reimport_proxy_with` to exercise import-time guards |
| Tests landed | **56 pass / 0 fail**, 42 subtests |
| Coverage gain | the asset path, which had none: what is public, what stays gated, and what the proxy does to a response on the way back. Plus the JWKS availability path, the login return path, and every startup guard |
| Prereqs | batches 1z (breakout), 1aa (embedded renewal), 1ac (idle survival) — same auth path |
| Status | ✅ Complete — **27 of the first 30 fail against the pre-fix tree**. The three that pass (1.1760 the authenticated boundary, 1.1761 the WebSocket deny, 1.1777 the permitted configurations still boot) are deliberate guards: they assert behaviour this change must *not* alter, and would be the first things to break if the public allowlist ever widened |
| Note | The three reports that prompted this — "session timeout resets my state", "starting Streamlit takes forever", "TypeErrors coming out of nowhere" — are one causal chain, and the arithmetic is the explanation. Streamlit 1.61 ships **365** JS chunks and names **107** in eager `modulepreload` tags, and the proxy authenticated all of them through a single catch-all whose deny happened before it looked at the path. So one credential-less moment is a hundred simultaneous 401s; a *lazily* imported chunk that 401s surfaces as `TypeError: Failed to fetch dynamically imported module` because Vite's dynamic `import()` has no other vocabulary for an HTTP error (hence `DownloadButton` and `DataFrame`, both lazy chunks, in the screenshots); and stripping `Content-Encoding` — which the old code had to do, having read the *decoded* body — inflated the eager set to 1.77 MB where 0.42 MB was enough. Two further defects had the same shape: `_get_jwks_sync` fetched inline with a **sync** client on the event loop *and* returned `None` on failure while holding valid keys, so one Keycloak blip after the hourly TTL lapse rejected every token in the cluster; and `SESSION_SECRET`/`TOKEN_STORE` both defaulted to per-process values, making a restart or a second replica indistinguishable from an expiry. Measured and explicitly **not** a cause: JWT validation at 0.045 ms/request, 16 ms across all 365 chunks. |

#### 1ad follow-up — scenarios 1.1783–1.1792

An adversarial review of the first pass (three independent finder angles over `lex/proxy.py`, `lex/bin/lex.py` and the React shell) found **ten further defects in the fix itself**, and these scenarios pin each one. Worth recording because the pattern repeats: every one lived in the *new* code, and four of them would have reproduced one of the three original symptoms by a different route.

| Scenario | Defect it pins |
| --- | --- |
| 1.1783 | the `auth_token` strip redirect set only the session cookie, so it handed over **fewer** credentials than the response it replaced — fatal wherever the frame cannot use that cookie (Safari ITP, third-party blocking), which is exactly the deployment the change targets |
| 1.1784 | a bodiless 304 yielded `b""`, which reaches GZipMiddleware as a body, skips its `minimum_size` guard, and gets a gzip header attached — uvicorn then raises "Response content longer than Content-Length". Real `aiter_raw()` yields zero chunks, so **only the test doubles took this branch** |
| 1.1785 | `stream=True` moved body-read failures outside the `try`, turning a mid-body upstream death into a truncated `200` — a silent `SyntaxError` in a Vite chunk rather than a retryable status |
| 1.1786 | `public_proxy` forwarded the client's `Content-Length` while sending an empty body, so a probe carrying a body answered 500 |
| 1.1787 | the pooled client was handed across event loops; `is_closed` says nothing about which loop its sockets belong to |
| 1.1788 | module-level `asyncio.Lock()`s bind on their first **contended** acquire, so they failed only under the concurrency the single-flight was written for |
| 1.1789 | a non-numeric `LEX_PROXY_REPLICAS` raised at import — in the uvicorn worker thread, killing the proxy while Streamlit kept serving |
| 1.1790 | the `/static` mount ignored `--server.baseUrlPath`, silently restoring the 401 storm with the bundle present so nothing warned |
| 1.1791 | the CLI pre-flight mirrored two of five import-time rules, so the SameSite raises still died in the worker thread — the failure it exists to prevent |
| 1.1792 | the pre-flight's `startswith("https://")` disagreed with proxy.py's case-normalising `httpx.URL(...).scheme`, so `HTTPS://host` passed the readable check and raised later |

Two more were fixed without a scenario: the lifespan JWKS warmup was awaited, and uvicorn runs lifespan startup **before** creating the listener, so it kept port 8501 closed for up to 10s while `lex streamlit` had already pointed the browser at it (now a background task); and `_reimport_proxy_with` restored `sys.modules["lex.proxy"]` but not the `lex.proxy` **package attribute**, leaving a later `from lex import proxy` bound to a throwaway module with a different `TOKEN_STORE`.

#### 1ad follow-up 2 — scenarios 1.1793–1.1796: the channel the other fixes needed

Freezing the iframe `src` is what stops a renewal destroying the Streamlit session. But it also removed the only way a renewed token could **reach** the proxy: `?auth_token=` in the iframe URL. So the two halves were mutually exclusive — deliver the token and lose the state, or keep the state and let the session die at the access token's own lifetime (~5 min, Keycloak's default), with the shell holding a fresh token it had nowhere to put.

Verified directly before fixing: bootstrap with a 3-second token, wait, and the next request is a **401** even though a valid renewal is sitting in React state. The only credential the proxy would accept was `?auth_token=`, i.e. an iframe reload.

`POST /auth/adopt` is the missing third option, and it reuses rather than replaces what was already there — `_persist_jwt_to_session_if_needed`'s strictly-newer adoption, whose comment already named the frontend as the intended source.

| Scenario | Asserts |
| --- | --- |
| 1.1793 | a strictly newer token POSTed from the shell is adopted, and the session then outlives the token it was bootstrapped with |
| 1.1794 | a foreign `Origin`, and no `Origin` at all, are both refused — the endpoint is credentialed so it can never answer `*`, and an unset `REACT_APP_URL` must close it rather than open it |
| 1.1795 | the token is still JWKS-validated: junk is 401, absent is 400. This is what stops the endpoint being a way to install arbitrary identity |
| 1.1796 | the CORS preflight succeeds for the allowed origin naming POST, and is refused for any other — without it the browser never sends the request, and the failure would be invisible except as a session that quietly stops renewing |

| 1.1797 | `DOMAIN_HOSTED` alone permits adoption, with no extra variable set — the reason the allowlist is derived rather than declared |
| 1.1798 | `DOMAIN_HOSTED=localhost` (the development default) yields the shell's real dev origins, not a trusted `https://localhost` |

The allowlist is **derived, not declared**, and that was the point: `settings.py` refuses to start without `DOMAIN_HOSTED` whenever `DEPLOYMENT_ENVIRONMENT` is set, and Django already builds `CORS_ORIGIN_WHITELIST` from it identically. A new *required* variable would have made the failure mode a dashboard that renews for five minutes and then quietly stops, with nothing in the logs — the class of bug this whole batch exists to remove.

The token travels in a request **body**, so unlike the bootstrap it never reaches the address bar, history, or a `Referer` — which also makes this strictly better than the mechanism `token_views.py` originally documented.

#### 1ad follow-up 3 — the guard that was worse than the bug

Scenario 1.1776 originally asserted that the proxy **refuses to boot** when `SESSION_SECRET` is unset on an https deployment. That shipped, and immediately stopped a running instance from starting:

```
Error: SESSION_SECRET is not set, but STREAMLIT_URL/BASE_URL is https, so this
looks like a real deployment. ...
```

The reasoning behind the refusal was that degrading into the symptom is what made the original bug hard to find. That is true of a *broken* configuration and false of a *degraded* one, and this was the second kind: `lex streamlit` runs one process, so a per-process key works perfectly until the next restart, at which point users are logged out once. A dashboard that starts and loses sessions on redeploy beats one that does not start.

The durable fix was to stop needing a new variable rather than to demand one — the same shape as the `DOMAIN_HOSTED` correction in follow-up 2. `DJANGO_SECRET_KEY` is generated by terraform's `random_password`, kept in state, and shipped in the `app-env-*` Secret, so it is stable across restarts and identical on every replica: exactly the property session cookies need, already present on every instance. The key is *derived* from it via HMAC with a fixed label, so a leaked cookie-signing key does not hand over Django's secret or vice versa, and the published `settings.py` fallback is explicitly excluded — deriving from that would give every lex-app instance in the world the same signing key, which is worse than a random one rather than better.

1.1776 now asserts the derivation, 1.1777 asserts that **no** session-secret configuration refuses to start, and 1.1782/1.1792 assert the CLI pre-flight warns rather than blocks. What still refuses is the set that is genuinely broken: replicas without a shared token store, and a `SameSite=None` cookie without `Secure` that browsers discard outright.

#### 1ad follow-up 4 — scenarios 1.1799–1.1801: the regression pooling introduced

Found in a production log, not by review. One connection-pool detail undid part of the fix:

```
httpx.RemoteProtocolError: Server disconnected without sending a response.
  File "lex/proxy.py", line 1628, in proxy
  File "lex/proxy.py", line 1346, in _upstream_send
```

It fired **exactly 5 seconds** after the previous upstream request — uvicorn's default keep-alive timeout. Streamlit closes the socket at that point; the pool hands the dead connection to the next request, and it fails before a byte is exchanged. `RemoteProtocolError` is neither `ConnectError` nor `TimeoutException`, so it escaped both handlers as *"Exception in ASGI application"* — which reaches the browser as a dropped request rather than a status.

The per-request client this replaced could never hit it, because it never reused a connection. That is the cost of pooling, and it has to be paid explicitly:

| Scenario | Asserts |
| --- | --- |
| 1.1799 | a request after the upstream's keep-alive expiry still succeeds, having opened a fresh connection — driven against a real socket server that answers and then closes, exactly as an expired keep-alive does |
| 1.1800 | the pool's own expiry undercuts uvicorn's 5s, so the race is rare rather than merely survivable, and the configured value actually reaches the client |
| 1.1801 | an upstream that never answers yields 502 on both the public and the authenticated path, instead of escaping |

**All three fail against the deployed `b7c1478a`.** The user-visible symptom this explains is *"Protokoll downloaden geht nicht"*: `/media/...` is proxied upstream, so a stale connection is a download that silently fails.

#### 1ad follow-up 5 — scenarios 1.1802–1.1805: the log that was missing

The production investigation in follow-up 4 stalled on a gap that is worth closing permanently: **the pod log contained no access-log lines at all.** A browser reporting `TypeError: Failed to fetch dynamically imported module` could not be traced to a status code, so "is the asset 200, 401 or 404?" — the one question that separates three completely different bugs — was unanswerable from the evidence available. It had to be answered afterwards by curling the live host.

Logged through the `lex` logger hierarchy rather than `uvicorn.access`, deliberately: two uvicorn servers run in this process (ours on 8501, Streamlit's own on 8080) and Django applies its own `dictConfig` after both, so whether `uvicorn.access` survives is not something this code can depend on. The `lex.*` loggers demonstrably emit in that same pod log, so that is what it uses.

| Scenario | Asserts |
| --- | --- |
| 1.1802 | 4xx/5xx are logged at **WARNING**, with method, path and status — WARNING so they survive a deployment running at `LEX_LOG_LEVEL=WARNING`, which is the whole point |
| 1.1803 | a *successful* static response is not logged unless `LEX_PROXY_ACCESS_LOG_STATIC=true`; 107 preloaded chunks per page would bury the one line anyone needs |
| 1.1804 | the query string is never written out — the embedded dashboard is bootstrapped with `?auth_token=<jwt>`, and an access log that echoed it would move the credential into log storage and every downstream shipper |
| 1.1805 | `LEX_PROXY_ACCESS_LOG=false` silences it without changing the response |

Also in this pass: the three remaining `print()` calls in `validate_jwt_token` now go through `logger`. They bypassed logging configuration entirely, which is why "JWT validation failed" never appeared alongside the records that would have explained it.

#### 1ad follow-up 6 — scenarios 1.1806–1.1808: the last live cause, found by the log we added

The access logging from follow-up 5 paid for itself on its first production log. That log showed the customer's whole session clean — no 4xx on any asset, upload 204, media 200, no `RemoteProtocolError` — and one thing left over:

```
Exception in thread token_refresher:
  File "lex/streamlit_app.py", line 298, in _refresher_should_stop
    return bool(st.session_state.get(stop_key, False)) or not _session_is_live(session_id)
streamlit.runtime.scriptrunner_utils.exceptions.StopException
```

The refresher carries a script run context so it can reach `st.session_state` at all. The cost is that a read goes through `SafeSessionState`, which raises `StopException` or `RerunException` to interrupt *the script* — and **both derive from `BaseException`, not `Exception`**, so the loop's `except Exception` could not catch them. The thread died with a traceback.

Why that is the original bug and not just noise: `start_token_refresh_thread_if_needed` replaces a dead thread, but only on the **next script run**. So if the interaction that killed it was the user's last, nothing restarts it, nothing renews the token, and the dashboard expires on the access token's own lifetime. It needs a rerun *followed by idleness* — which is exactly why it looked intermittent, and exactly the "left it open, came back, it was dead" report.

| Scenario | Asserts |
| --- | --- |
| 1.1806 | `StopException` and `RerunException` share `ScriptControlException` and are **not** `Exception` subclasses — the fact that made `except Exception` look correct |
| 1.1807 | a read interrupted by either is reported as "do not stop" and raises nothing |
| 1.1808 | a genuine stop flag is still obeyed — the guard swallows control exceptions, not the answer, so "always return False" cannot pass |

Also fixed here: a **duplicated block in this test file** that shadowed scenarios 1.1783–1.1792. Python keeps the later class definition, so 63 methods were defined and only 53 collected — ten scenarios silently not running. The two copies differed only in 1.1792's docstring; the kept one was the refined version, so deleting the shadowed copy loses nothing. `defined == collected` is now checked as part of running this batch.

## Batch 1ak — Widget keys and flow (record reconstructed)

| Property | Value |
| --- | --- |
| Scenario range | 1.316 – 1.326 |
| Test file | `lex/test_project/tests/init/test_1ak_widget_keys_and_flow.py` |
| Tests landed | **11 pass / 0 fail** (measured) |
| Status | ✅ Complete |
| Note | This batch landed with no row here and no entry in `allocation.yaml`: merge `3d14e959` truncated both shards. Range and count are measured from the file; the batch's own reasoning was never written down and is not invented here. |

## Batch 1al — The example dashboard runs when copied (record reconstructed)

| Property | Value |
| --- | --- |
| Scenario range | 1.327 – 1.330 |
| Test file | `lex/test_project/tests/init/test_1al_example_dashboard.py` |
| Tests landed | **4 pass / 0 fail** (measured) |
| Status | ✅ Complete |
| Note | As 1ak: reconstructed from the file after the shard truncation. |

## Batch 1am — Quackback launcher, exactly one per page (record reconstructed)

| Property | Value |
| --- | --- |
| Scenario range | 1.331 – 1.335 |
| Test file | `lex/test_project/tests/init/test_1am_quackback_launcher.py` |
| Tests landed | **6 pass / 0 fail** (measured) |
| Status | ✅ Complete |
| Note | As 1ak: reconstructed from the file after the shard truncation. |

### Batch 1an — HTTP/2-safe proxied response headers ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.336 – 1.341 |
| Type | U |
| Files covered | `lex/proxy.py` (`_SERVER_OWNED_RESPONSE_HEADERS`, `_REQUEST_DROP`, `_build_proxied_response`, the gzip scope in `_build_static_routes`) |
| Test file | `lex/test_project/tests/init/test_1an_proxy_http2_safe_headers.py` |
| Test classes | `TestCluster01an_Http2SafeResponseHeaders` (1.336–1.341) |
| Fixtures | none — a `_RawStream` stub shaped exactly like Streamlit's `/media` response, over the `_upstream_send` seam |
| Tests landed | **6 pass / 0 fail**, 2 subtests |
| Status | ✅ Complete — **4 of 6 fail against the unfixed tree**; 1.341 is the guard on the buffered branch and fails only when that branch's drop is removed |
| Note | Reported as: a download starts, sits at **0 bytes**, ends in a network error — while the proxy's own log shows nothing but `GET /media/....pdf -> 200`. Three defects combined, and **none is visible over HTTP/1.1**, which is why local development never saw it. (1) `Date` and `Server` were relayed from the upstream, so uvicorn's own copies made them duplicates — both are singleton fields (RFC 9110 5.5.2) and an HTTP/2 intermediary rejects a duplicated singleton by resetting the stream, which the browser reports as `ERR_HTTP2_PROTOCOL_ERROR` **against a 200**. (2) `Content-Length` was dropped from every proxied response, forcing `Transfer-Encoding: chunked` — forbidden outright in HTTP/2 (RFC 9113 8.2.2) — and leaving the browser no idea how big the download was, hence the literal "stays at 0 BYTE". (3) GZip wrapped the whole app, re-compressing already-compressed PDFs and ZIPs for no saving, on an event loop this process shares with the Streamlit script runner. The duplication **predated** the streaming change — verified against the pre-#750 proxy, which also emitted two of each — but the streaming change added the chunked framing and the re-compression that turned a tolerated violation into a fatal one. |
| Allocation note | First written as 1.300–1.305, which collided with `1af`/`1ag`/`1ah` on disk. The shard was reporting `max_scenario: 292` at the time because merge `3d14e959` had truncated the letters map — that truncation is also why `1ac`/`1ad` are each held by two batches. Renumbered to **1.336–1.341**, the first range free of everything on disk, and the letters map is restored in the same commit. The two double-allocated letters are recorded rather than renumbered (letters are never renumbered) and still need their owners to settle the overlap. |

**1.341 added on review.** `_build_proxied_response` treats its two branches differently — the streaming path *keeps* `Content-Length` deliberately, the buffered path must drop it — and 1.336–1.340 only exercised the streaming one (`_RawStream` exists to take that path). That left the branch where a stale header is **fatal** rather than merely wrong entirely uncovered, which was conspicuous next to the counter-guards already written for the other two asymmetries (1.339 for the gzip scope, 1.340 for the request side).

Both halves measured, and they fail for different reasons:

- a stale **length** — the compressed 40 against a decoded 5000 — makes a real uvicorn raise `RuntimeError: Response content longer than Content-Length`, and the client sees `http=200 bytes=0`. **That is the reported symptom verbatim**: a download that starts, sits at 0 bytes, and ends in a network error.
- a stale **encoding** raises `DecodingError: incorrect header check` in the client, which tries to gunzip bytes httpx already decoded.

Verified as a guard, not decoration: removing `drop | {"content-encoding", "content-length"}` from the consumed branch fails 1.341 and nothing else.

## Batch 1ao — a flow with an order

| | |
| --- | --- |
| Scenario range | 1.342 – 1.347 |
| Type | U |
| Files covered | `lex/lex_app/streamlit/embed.py` (`Flow` sequence builders, `Ref`/`ref`, `to_wire`, `__bool__`, `_check_resource`, the `lex_flow`/`lex_step` emission in `lex_view`) |
| Test file | `lex/test_project/tests/init/test_1ao_flow_composable_steps.py` |
| Test classes | `TestCluster1ao_TheSequence` (1.342), `TestCluster1ao_Ids` (1.343), `TestCluster1ao_Endings` (1.344), `TestCluster1ao_RefusedWhenWritten` (1.345), `TestCluster1ao_TheMappingIsUntouched` (1.346), `TestCluster1ao_TheCursorShips` (1.347) |
| Fixtures | none — `monkeypatch` over `render_lex_view_component` to capture the built URL, the seam 1.301 already uses |
| Tests landed | **29 pass / 0 fail** |
| Status | ✅ Complete |
| Note | Asked for as: `Table1_create -> Table2_create -> Table3(id=3)_update -> Table4_create -> Table4(that id)_update -> table view`, with `loop`/`loop_last` as alternative endings and without hand-writing `"resource/operation"` keys. 1.342 is that chain verbatim. Design: [`docs/superpowers/specs/2026-09-18-flow-composable-steps-design.md`](../../../../../docs/superpowers/specs/2026-09-18-flow-composable-steps-design.md). |

**Two scenarios exist because the implementation got them wrong first**, and both are the kind of
wrong that produces no error anywhere.

`Flow` subclasses `dict`, so a flow built entirely from steps has an empty mapping and inherits
`__bool__` as `False`. `lex_view` guards the parameter with `if flow:` — which meant the first
working build serialised a correct program and then discarded it at that line. 1.342's third half
pins the override.

The second was caught by **1.325**, which already existed. `update()` had to mean two things — the
step builder and `dict.update` — and the dispatch routed the mapping branch straight to
`dict.update`, putting rules in without passing `__setitem__`. That is precisely the bypass 1.325
was written to prevent, three batches earlier and for the previous shape of this class. It failed
immediately.

**The frontend half is not in this cluster.** The cursor runtime lives in
`process-admin-general-client` (`useEmbedContext.ts`) and is covered by vitest there. What 1.347
pins is the contract between them: that a sequence ships `lex_step=0` and a mapping ships no cursor
at all — the distinction the frontend reads as "is a flow live".

### Batch 1ap — `lex reflex`: the command, its ports, and its workers' Django ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.348 – 1.356 |
| Type | U |
| Files covered | `lex/bin/lex.py` (`reflex` command, `REFLEX_CONFIG_TEMPLATE`, `_ensure_reflex_config`, `_reflex_hot_reload_paths`, `_resolve_reflex_port_flags`, `_SKIP_BOOTSTRAP_COMMANDS`), `lex/tools/django_bootstrap.py`, `lex/tools/project_root.py` (`load_project_env_file`), `generate_pycharm_configs.py` (`Reflex` run configuration), `.run/Reflex.run.xml`, `.vscode/launch.json` |
| Test file | `lex/test_project/tests/init/test_1ap_reflex_cli.py` |
| Test classes | `TestCluster01ap_TheCommand` (1.348–1.350), `TestCluster01ap_HotReload` (1.351, 1.351b), `TestCluster01ap_Ports` (1.352–1.353), `TestCluster01ap_RunConfiguration` (1.354), `TestCluster01ap_WorkerBootstrap` (1.355, 1.355b, 1.356) |
| Fixtures | a temp project directory as `PROJECT_ROOT_DIR`; Reflex's CLI entry point patched to record the arguments it would run with, invoked through click's `CliRunner` inside a forked `RegistrationContext` |
| Tests landed | **11 pass / 0 fail** |
| Status | ✅ Complete |
| Pinned sets extended | 1m's `EXPECTED_FILES` gains `Reflex.run.xml` and its explicit-command set gains `reflex`; 1y's configuration names gain `Reflex` — both are exhaustive lists by design, so a new command must be added to them |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.348 | `lex reflex` alone | runs `reflex run`, and the CLI does not set Django up for it |
| 1.349 | arguments pass through | every argument, `--help` included, reaches Reflex untouched; a command that acts on no project (`--help`, `login`) writes no rxconfig.py; only `run` is given ports |
| 1.350 | rxconfig.py | written once from the template that calls `lex_config()`, never overwritten, and Reflex runs from the project root |
| 1.351 | hot reload | `REFLEX_HOT_RELOAD_OVERRIDE_PATHS` names the project's own top-level entries — never hidden ones, `.web`, a virtualenv, or an empty value |
| 1.352 | development ports | each missing port is supplied (8502 frontend, 8503 backend); one chosen by flag, `REFLEX_*_PORT` or config wins |
| 1.353 | one port per mode | backend-only gets only the backend port, frontend-only only the frontend's, a prod/preview run only the single port it serves on — and none once the caller chose one |
| 1.354 | run configuration | `lex setup` scaffolds a "Reflex" configuration for PyCharm and VS Code, running `reflex run` |
| 1.355 | a worker's environment | `prepare_environment()` sets what the CLI sets (settings module, project root, `.env`) without overriding what is already set; `setup_django()` is a no-op once Django is ready |
| 1.356 | one `.env` parser | the CLI and the workers parse `.env` identically — comments, quotes, invalid lines, existing values |

Why the CLI does not bootstrap Django here: Reflex compiles and serves from worker processes that
import `rxconfig.py` and `lex.reflex_app` themselves, so the parent's Django setup would be wasted
and the workers' would be missing. The template therefore calls `prepare_environment()` before it
imports anything from `lex.lex_app`, whose settings module reads the environment once, at import.

### Batch 1aq — Reflex dashboards: Keycloak sign-in, the Django ORM, and the `?model=&pk=` dispatch ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.357 – 1.369 |
| Type | U + I |
| Files covered | `lex/lex_app/reflex/` (`config.py`, `auth.py` — `LexKeycloakAuthState`, `LexUser` —, `django_orm.py`, `dashboards.py`, `app.py`, `Reflex.py`, `examples/_reflex_structure.py`), `lex/reflex_app.py`, `lex/utilities/config/generic_app_config.py`, `lex/lex_app/apps.py` (`ready()`, `register_models`), `lex/process_admin/utils/model_structure_builder.py`, `lex/core/models/LexModel.py` (`reflex_main` / `reflex_class_main`) |
| Test file | `lex/test_project/tests/init/test_1aq_reflex_dashboards.py` |
| Test classes | `TestCluster01aq_Config` (1.357, 1.357b, 1.357c), `TestCluster01aq_KeycloakProvider` (1.358, 1.359, 1.369), `TestCluster01aq_Orm` (1.360–1.361), `TestCluster01aq_Dispatch` (1.362–1.363), `TestCluster01aq_PageChrome` (1.364), `TestCluster01aq_DispatchPage` (1.365, 1.365b), `TestCluster01aq_TheCompiledApp` (1.366), `TestCluster01aq_Registration` (1.367), `TestCluster01aq_EventLoops` (1.368) |
| Fixtures | probe models `ReflexProbeFund` (both hooks), `ReflexProbeDefault` (`LexModel`, no overrides), `ReflexProbePlain` (plain Django model); a session's state tree built from Reflex's root `State`; `E2ETestCase` for the ORM and dispatch scenarios; subprocesses for 1.357c and 1.368 |
| Tests landed | **22 pass / 0 fail** (21 pass / 1 skip where reflex is not installed) |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.357 | `lex_config()` | an `rxe.Config` importing `lex.reflex_app`, signing in through the Lex Keycloak provider without `offline_access` (an offline token would outlive the Keycloak session), Radix explicit, telemetry and the sitemap off, no port configured; overrides win and extra scopes add; the app name is a valid identifier derived from the project; importing it — what rxconfig.py does — creates no Reflex state |
| 1.358 | where the provider's settings come from | `LEX_KEYCLOAK_*`, then `OIDC_*`, then Lex App's own `KEYCLOAK_URL`/`KEYCLOAK_REALM`(`_NAME`) and `OIDC_RP_CLIENT_ID`/`SECRET`; never `KEYCLOAK_CLIENT_ID`; a clear error when nothing is set |
| 1.359 | the proxy's settings | `OIDC_ISSUER` widens the accepted issuers, `OIDC_VERIFY_SSL=false` switches TLS verification off, the button reads "Login with Keycloak" |
| 1.360 | `run_orm` / `@orm` | synchronous Django code that raises `SynchronousOnlyOperation` on the loop runs through them, returns its result, and raises its own errors |
| 1.361 | a request's connection handling, per event | stale connections are retired before and after every event (and on the loop's thread under `DJANGO_ALLOW_ASYNC_UNSAFE`), never inside an open transaction |
| 1.362 | the URL contract | `?model=&pk=` → record, `?model=` → table, neither → the project's own; an unknown model, a missing or malformed pk, and a model with no hooks each resolve to their own error view, checked in Streamlit's order |
| 1.363 | from the router | `LexDashboardState.resolve` and `current_record` read the URL an event sees and fetch through the ORM |
| 1.364 | embed and logout | only a truthy `lex_embed` hides the top bar; sign-out shows unless `is_logout_enabled` is explicitly falsy |
| 1.365 | the dispatch page | only models that override a hook are compiled in; a hook that is not a classmethod/staticmethod or returns no component fails at compile; `_reflex_structure.py` may be absent but never silently broken |
| 1.366 | the compiled app | sign-in and popup routes, no Reflex Enterprise pages, `/ui-error` (where a failed `@ui.load` sends the browser), the guard running before `resolve` on `/` and then the lex.ui opener as every lex page's load events end, the connection middleware, the standard scopes without `offline_access`, the structure's pages and the models' dashboards |
| 1.367 | registration | the report frames `REFLEX_URL` (default `:8502`) with `lex_embed=1`; it and its sidebar entry exist only with `IS_REFLEX_ENABLED=true`; discovery skips `_reflex_structure.py` and `rxconfig.py`, and the `reflex` directory only inside lex's own packages |
| 1.368 | granian's uvloop | with uvloop's loop current, a downstream project's Django setup carries on and patches nothing, and `async_to_sync` works after it. It used to assert that `_apply_nest_asyncio` skipped uvloop and patched asyncio's own loop; it was rewritten for BUG-046 in batch 1bo (below) |
| 1.369 | `LexUser` | `username` is `preferred_username`; `display_name` the name, else the username, else the email; both empty signed out |

**1.361 was strengthened after a mutation run.** Its first form asserted only that a connection
inside an atomic block survived an event, and a middleware that closed it anyway still passed:
Django's `close()` inside a transaction marks the connection (`closed_in_transaction`,
`needs_rollback`) instead of dropping it. It now pins both flags and a query in the same
transaction. Letting discovery walk the Reflex package fails 1.367. (Removing
`_apply_nest_asyncio`'s guard used to fail 1.368. The function is gone since batch 1bo.)

**1.357c caught a shadowed export.** The package serves its API lazily (PEP 562), and
`orm` was both the `@orm` decorator and the name of the submodule defining it. Importing
a submodule sets the package attribute of that name, so after the first import of
`lex.lex_app.reflex.orm` — which the app always makes — `from lex.lex_app.reflex import orm`
returned the module. The check that every name in `__all__` resolves to its own object
found it; the module is now `django_orm.py`, and 1.360 uses the public import path.

**Two scenarios run the way Reflex constrains them.** The auth plugin binds itself to the process
on the first compile and refuses a second, so 1.366 compiles the real `lex.reflex_app` once in
`setUpClass` and every assertion reads that compile. 1.368 runs in a subprocess because it checks
process-wide asyncio state, which a regression would otherwise leave patched for the rest of the suite.

The browser half — Keycloak's redirect and callback, the dashboards rendering signed in, embed
mode, sign-out, and a cross-site frame signing in through the popup — was verified end to end
outside the suite, against a mock OIDC provider, because the suite has no Keycloak or browser.

### Batch 1ar — Reflex dashboards sign in by themselves: no click, and the Keycloak session carries over — retired 2026-11-19

> **Retired 2026-11-19** with Reflex Enterprise (Reflex without Reflex Enterprise, PR B): its subject, Reflex Enterprise's `/login` page and silent sign-in, went with Reflex Enterprise; dashboards sign in through lex-app's hand-off ([1bx](#batch-1bx)). Test file removed; letter and scenarios kept.

| Property | Value |
| --- | --- |
| Scenario range | 1.370 – 1.375 |
| Type | U |
| Files covered | `lex/lex_app/reflex/auth.py` (`LexKeycloakAuthState.start_login`, `_silent_login_redirect`, `_handle_auth_callback_error_response`, `_redirect_to_logout_payload`, `_set_tokens`; `lex_login_page`; `_report_oversized_token_cookies`), `lex/lex_app/reflex/config.py` (`LOGIN_PAGE`, `lex_auth_plugin`) |
| Test file | `lex/test_project/tests/init/test_1ar_reflex_automatic_sign_in.py` |
| Test classes | `TestCluster01ar_TheLoginPage` (1.370), `TestCluster01ar_TopLevel` (1.371–1.372), `TestCluster01ar_Framed` (1.373–1.374), `TestCluster01ar_Tokens` (1.375) |
| Fixtures | a session's state tree built from Reflex's root `State`, its router on `/login` or `/callback`; Keycloak's authorization endpoint patched in (no discovery over the network); the running app stubbed where building and rendering `/login` asks for it (1.366 compiles the real one), in a temporary working directory, since rendering copies Reflex's shared assets into it; the plugin's out-of-band toast stubbed where a failure pushes one |
| Tests landed | **6 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.370 | `/login` is lex-app's page | `lex_auth_plugin()` names `lex_login_page` by import path; the page renders "Signing you in…" and the "Login with Keycloak" button only under `login_needs_click`; on mount it runs `_LOGIN_PAGE_JS` and hands the answer to `start_login`; `login_page=` from the project wins; with any provider but lex-app's alone, exactly the plugin's palette |
| 1.371 | the top level | signed out, `start_login` returns the plugin's own redirect to the authorization endpoint — no `prompt`, the provider's client, callback and `state` — with `redirect_to` kept for after and the frame check recorded; signed in, a replacing redirect to `redirect_to`; the repeat of one visit returns nothing and leaves the running sign-in's nonce alone |
| 1.372 | never a loop | an attempt 5 s ago: the button, no redirect; one older than `AUTO_LOGIN_RETRY_SECONDS`: automatic; after `_redirect_to_logout_payload`: automatic at once; an authorization endpoint that raises: the button, with the plugin's error logged and its toast pushed |
| 1.373 | in a frame | the authorization endpoint with `prompt=none`, `response_type=code`, the provider's client and callback, its `state` nonce and the S256 challenge of its verifier; `redirect_to` kept; the frame recorded for the popup; after `_silent_login_failed`, the button without a second request; a request that cannot be built leaves nothing pending |
| 1.374 | "sign in first" | each of `login_required`, `interaction_required`, `consent_required` and `account_selection_required`, through `auth_callback`, redirects (replacing) to `login_url_for(<the page>)` with the button and no error message; `access_denied` after a silent request, and `login_required` without one, are reported by the plugin |
| 1.375 | storing tokens | `_set_tokens` clears `login_needs_click`, `_silent_login_failed` and `_silent_login_pending`; an access-token cookie over 4096 bytes logs one warning naming `_oidc_lex_keycloak_access_token_data_partitioned`, 4096 and "Full scope allowed"; the same cookie again, or tokens that fit, log nothing |

**Why `/login` signs in by itself.** A restart of the Reflex server kept asking a user who was
signed in to lex-app to click "Login with Keycloak". The plugin's palette waits for that click on
purpose — it does not bounce a visitor to a third party unasked — but lex-app has one provider, and
the visitor's Keycloak session answers without a form. The likeliest reason a restart lost the
session at all is a Keycloak access token larger than a cookie may be: the browser drops the cookie,
the new server finds only the ID token, and the page guard sends the visitor to `/login`. Signing in
by itself makes that a silent bounce through Keycloak, and 1.375's warning says what to change.

**Two guards were found in a browser, not by reasoning.** React's development mode mounts every
component twice, so `/login`'s check ran twice: the second call fell into the retry window and the
button flashed before every redirect — seen by watching the websocket, now pinned by 1.371's repeat.
And `start_login` first chained the plugin's `redirect_to_login`, which left it unable to see that the
redirect could not be built: the page would spin for ever. It calls it inline now, and 1.372 pins the
button that replaces the spinner.

**Thirteen mutations each fail a test here** — the repeat, the retry window and its reset on
sign-out, `prompt=none`, the silent-error branch, the button on a failed start, the tokens clearing
the click, the cookie warning's threshold and its once-only, the page's mount event, the signed-in
shortcut, the frame record, and the frame's fallback to the button.

The browser half was verified outside the suite, against the mock OIDC provider given a
Keycloak-like SSO session: an unsigned visit going straight to the provider's form; a visitor signed
in only to the provider signed in with no form; a restart, a dropped access-token cookie and a new tab
all signed in without a click; a frame signed in silently, and through one click when the frame could
not see the provider's session; the button, not a bounce, on coming back from the provider's form; and
the provider's form again, at once, after signing out.

### Batch 1as — Reflex dashboards: a Keycloak access token too large for its cookie is stored compressed — retired 2026-11-19

> **Retired 2026-11-19** with Reflex Enterprise (Reflex without Reflex Enterprise, PR B): the access-token cookie it compressed is gone: no token reaches the browser ([1bx](#batch-1bx)). Test file removed; letter and scenarios kept.

| Property | Value |
| --- | --- |
| Scenario range | 1.376 – 1.380 |
| Type | U |
| Files covered | `lex/lex_app/reflex/auth.py` (`LexKeycloakAuthState._set_tokens`, `_fit_access_token_cookie`, `_compress_token` / `_decompress_token`, `_read_access_token_cookie` installed as `AccessTokenMetadata.from_cookie_value`, `_report_oversized_token_cookies`) |
| Test file | `lex/test_project/tests/init/test_1as_reflex_token_cookie_compression.py` |
| Test classes | `TestCluster01as_TokenCookieCompression` (1.376–1.380) |
| Fixtures | JWTs shaped like Keycloak access tokens, with the user's roles in 3 to 160 clients under varied names (seeded); a session's state tree from Reflex's root `State`, its router carrying the `Cookie` header a browser sends; the ID token's signature check stubbed (it needs Keycloak's keys) where the plugin's own `_set_tokens` runs, the plugin's `_set_tokens` stubbed where only the value lex-app hands it matters |
| Tests landed | **5 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.376 | stored compressed, read as issued | through the plugin's own `_set_tokens`, a 30-client token's cookie is stored marked and under 4096 bytes; `_access_token` returns the token as issued; `_expected_at_hash` is `compute_at_hash` of it; the tab hash is its SHA-256; `expires_at` survives |
| 1.377 | only where needed | a 3-client token is handed to the plugin unchanged; a compressed value — also one still too large — is handed on as it came and restores; a random token is left as it is; an opaque compressible token is compressed whole and restores |
| 1.378 | read defensively | six forged values read as `None`, and a session receiving one from the browser holds no access token; unmarked values read exactly as the unpatched plugin function reads them |
| 1.379 | what the log says | one INFO with the size as issued for two stores; a 160-client token warns once, "even compressed"; a random token warns once, without it; both name the cookie and "Full scope allowed" |
| 1.380 | the browser's cookie | a session built from a `Cookie` header alone reads the token as issued, and `has_any_token` holds |

**Why compression, and why this way.** A browser refuses a cookie over 4096 bytes, and a Keycloak
access token with full scope carries every role a user holds, client by client. The plugin keeps
the session in cookies and keeps tabs in step through them, so a refused cookie cost the session
on every restart and in every new tab, and one tab's sign-in signed the others out — reproduced in
a browser with a token Chromium itself refused. With Keycloak's configuration out of reach, the
token has to be stored differently; compressing it inside its own cookie is the least of the ways,
since everything else the plugin does stays its own. A provider cannot override the var that reads
the cookie — the plugin's providers are mixins, and Reflex copies a mixin's vars over a subclass's —
so the plugin's `AccessTokenMetadata.from_cookie_value`, its one reader, is patched to restore a
marked token; unmarked values pass through unchanged, and 1.380 fails if the plugin ever reads the
cookie another way.

**1.375 (batch 1ar) changed its fixture.** It exercised the warning with `"a" * 5000`, which never
reached compression because it is not in the cookie's `access_token=…` form; it now uses a random
token in that form, which compression cannot shrink.

**Mutations: ten of eleven fail a test here.** No compression, compressing a token that fits,
keeping a compression that grew, not installing the reader, no inflation cap, accepting a truncated
stream, the warning without "even compressed", logging every time, restoring without the JWT
header, and letting a damaged value raise. The eleventh — dropping the "already compressed" check —
is equivalent while the "only if smaller" guard stands: deflating base64 of deflated data never
shrinks it, so the second compression is always discarded.

Verified in a browser outside the suite, with the mock OIDC provider issuing an 8.9 KB
Keycloak-like token (2.6 KB compressed): top level, reload, a new tab, a restart, two tabs side by
side, a frame with the provider's session, and a frame on the dashboards' own site with no provider
session at all all stayed signed in; before, the new tab and the second tab were signed out.

### Batch 1at — a Reflex development run behind one port: Reflex Enterprise's single-port proxy gets the Starlette app — retired 2026-11-19

> **Retired 2026-11-19** with Reflex Enterprise (Reflex without Reflex Enterprise, PR B): it repaired Reflex Enterprise's single-port proxy; lex-app's own proxy is tested in 1by. Test file removed; letter and scenarios kept.

| Property | Value |
| --- | --- |
| Scenario range | 1.381 – 1.383 |
| Type | U |
| Files covered | `lex/lex_app/reflex/config.py` (`_repair_single_port_proxy`, called by `lex_auth_plugin`) |
| Test file | `lex/test_project/tests/init/test_1at_reflex_single_port_proxy.py` |
| Test classes | `TestCluster01at_SinglePortProxy` (1.381–1.383) |
| Fixtures | a project directory holding the rxconfig.py `lex reflex` writes, or a hand-written one that keeps lex-app's sign-in, loaded in a fresh interpreter; Reflex Enterprise's proxy module reloaded as it ships and restored afterwards; a stand-in for Vite on a free port, answering with the path it was asked for; `get_config` patched in Reflex Enterprise's app and proxy modules to a single-port `rxe.Config` |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.381 | repaired as Reflex loads rxconfig.py | in a fresh interpreter, the rxconfig.py `lex reflex` writes and a hand-written one calling `lex_auth_plugin()` both load as the project's configuration and leave the proxy taking `starlette_app` |
| 1.382 | one port, both servers | Reflex Enterprise's own registration under a single-port config adds one lifespan task; run by Reflex's lifespan runner, `/ping` is the backend's answer and `/funds/42?tab=history` the frontend server's, path and query string |
| 1.383 | once, and only where needed | a second build leaves the repair as it is; a proxy taking `starlette_app`, one taking both names, and the stand-in without asgiproxy are left unchanged |

**Why a repair, and why there.** A pod exposes one port, and a development run has two servers, so
the platform starts the dashboards in Reflex Enterprise's single-port mode: the backend answers its
own routes and proxies every other path to Vite. On reflex-enterprise 0.9.6 with Reflex 0.9.12 that
mode never mounted. Reflex binds a lifespan task's parameters by name — `app` gets the Reflex app,
`starlette_app` the Starlette app — and the proxy, written for the Starlette app, names its
parameter `app`, so it found nothing to mount on, logged "Unable to find the base Starlette app", and
every page 404'd behind the one port. Both are the newest releases, so no upgrade fixes it. Reflex
Enterprise imports the proxy when it builds the app, after rxconfig.py has run, so replacing the
module's function from `lex_auth_plugin()` — which every project's rxconfig.py calls, `lex_config()`
included — is enough. A proxy without an `app` parameter is left alone, so a fixed release ends the
repair by itself.

**Mutations: four of four fail a test here.** No call from `lex_auth_plugin()`, no `starlette_app`
guard (a proxy taking both names is wrapped), no guard at all (the repair wraps itself), and a
replacement keeping the name `app`.

Verified outside the suite with the platform's start script — development mode, the backend and Vite
on two ports, the public origin as `REFLEX_URL`: pages, Vite's assets and its socket, a backend-served
image, and the event socket's state updates in a browser, all through the backend's one port.

**Follow-up (2026-10-02): mounted on the Reflex backend.** In production the repaired proxy still
404'd every page. Handed the Starlette app, Reflex Enterprise mounts on the outermost one, and
Reflex reaches its backend there through a catch-all `Mount("")`; armira's `api_transformer` wraps
the backend in ASGI middleware (RFDS's security headers, its sign-out guards), so the descent stops
at the wrapper and the proxy lands behind the catch-all. The replacement now takes the Reflex app
and hands the proxy `app._api`, where Reflex itself mounts a compiled frontend. 1.382 runs the
backend bare and wrapped in middleware under a catch-all mount; the wrapped case fails on v2.3.3's
repair with the production 404. 1.383 drops the cases a name check decided: the replacement is
marked instead.

### Batch 1au — `lex --version`: the version /health reports, answered from anywhere ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.384 – 1.385 |
| Type | U |
| Files covered | `lex/bin/lex.py` (the `lex` group's `--version` option; the set of arguments `main()` answers without setting Django up) |
| Test file | `lex/test_project/tests/init/test_1au_lex_version.py` |
| Test classes | `TestCluster01au_LexVersion` (1.384–1.385) |
| Fixtures | a temporary directory named `release-smoke`; the child process gets the suite's environment without `PROJECT_ROOT`, `DJANGO_SETTINGS_MODULE` and `LEX_APP_PACKAGE_ROOT`, with the suite's checkout first on `PYTHONPATH` |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.384 | the version /health reports | with `lex/_version.py` stamped after install, as a git-ref image is, `lex --version` through the console script's entry point prints `lex, version <stamped>` and exits 0 — not the package metadata's `0.0.0.dev0` |
| 1.385 | answered from anywhere | `python -m lex --version` in a directory that is no project, and that Django cannot load as an app, exits 0 with one `lex, version …` line |

**Why `lex._version` and not the package metadata.** `click.version_option(package_name="lex-app")`
reads the installed distribution's metadata, which is frozen at install time. An image built from a
git ref installs lex-app as `0.0.0.dev0` and then stamps `lex/_version.py` with the ref, and `/health`
reports that module — so the two would disagree on exactly the images where the version is hardest
to know any other way. The option takes `lex._version.__version__`.

**Mutations: two of two fail a test.** Reading the version from the package metadata fails 1.384
(`0.0.0.dev0` against the stamped label). Dropping `--version` from the set `main()` answers without
setting Django up fails both: Django setup crashes in `release-smoke`.

### Batch 1av — Startup hardening ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.386 – 1.392, 1.405 |
| Type | U (1.390–1.391 I) |
| Files covered | `lex/tools/project_root.py` (`find_project_root`), `lex/bin/lex.py` (module start), `lex/core/config.py` (`load_error`, `raw_values`, `validate_project_config`), `lex/lex_app/apps.py` (`_validate_project_configuration`, `async_ready`), `lex/helpers/cache_tables.py`, `lex/core/apps.py` (`post_migrate`), `lex/lex_app/settings.py` (`LEX_CORS_ALLOWED_ORIGINS`) |
| Test file | `lex/test_project/tests/init/test_1av_startup_hardening.py` |
| Test classes | `TestCluster01av_NestedProjectRoot`, `TestCluster01av_ConfigValidation`, `TestCluster01av_CacheTables`, `TestCluster01av_CorsOrigins` |
| Fixtures | temporary git monorepo with `backend/lex_config.py`; temporary `PROJECT_ROOT`s; the test database's cache tables dropped and recreated; fresh interpreters for the CLI and settings |
| Tests landed | **8 pass / 0 fail** |
| Status | ✅ Complete — see [session note](../../progress/sessions/2026-10-18-v2-security-hardening-internal-config.md) |

---

### Batch 1aw — a plain pytest run is set up like `lex pytest`: PyCharm's test tree works ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.393 – 1.404 |
| Type | U / I |
| Files covered | `lex/tools/pytest_plugin.py` (new); `lex/tools/django_bootstrap.py` (`prepare_environment(root)`); `lex/bin/lex.py` (`pytest_cmd`); `lex/tools/test_groups.py` (`collect_groups`); `generate_pycharm_configs.py` (test run configurations); `pyproject.toml` (the `pytest11` entry point) |
| Test file | `lex/test_project/tests/init/test_1aw_pytest_plugin.py` |
| Test classes | `TestCluster01aw_PlainRunIsSetUp` (1.393–1.396), `TestCluster01aw_MarkersAndFailures` (1.397–1.401), `TestCluster01aw_CopiedSetupCoexists` (1.402), `TestCluster01aw_LexPytestSharesThePlugin` (1.403), `TestCluster01aw_TestRunConfigurations` (1.404) |
| Fixtures | `pytest_plugin_targets/` — modules a child `python -m pytest` runs by explicit path, never collected by the suite; a temporary dist-info that registers the entry point; `DATABASE_DEPLOYMENT_TARGET=DOCKER-COMPOSE` with its variables removed, for a database that cannot be reached; a stand-in for a copied conftest, loaded through `PYTEST_PLUGINS` |
| Tests landed | **18 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.393 | the PyCharm way | `python -m pytest` on a model-importing, database-writing test passes with none of `lex pytest`'s environment; `prepare_environment(root)` loads that root's `.env`; a `UserWarning` stays unreported under the default warning policy and is reported with `LEX_SUPPRESS_WARNINGS=False` |
| 1.394 | inactive elsewhere | in a directory without `lex_test_config.yaml`, a test sees no settings module and unconfigured Django |
| 1.395 | the opt-out | `-p no:lex` brings back "settings are not configured" |
| 1.396 | the entry point | pyproject registers `lex = "lex.tools.pytest_plugin"`, which defines the three hooks |
| 1.397 | collect-only needs no database | against an unreachable database `--collect-only` lists the test and exits 0 |
| 1.398 | a database that cannot be set up | the same run for real exits 4 with "Could not set up the test database" and runs no test |
| 1.399 | groups are markers | a configured group raises no unknown-marker warning; an undeclared marker exits 4 |
| 1.400 | invalid test config | a payload without `tests_entrypoint` exits 4 with the loader's message |
| 1.401 | pytest-django alongside | the plugin refuses with a message naming `-p no:django`, registering nothing |
| 1.402 | a copied conftest | it stands down when the plugin went first; the plugin stands down when the environment was set up already |
| 1.403 | one implementation | `lex pytest` passes the module with `-p no:lex` and sets nothing up itself; `lex pytest-groups` passes it too |
| 1.404 | test run configurations | `Tests`, `Tests: <group>` as PyCharm pytest configurations and VS Code pytest launch entries; none without a test config |

**The warning policy.** The settings install lex's warning policy (`LEX_SUPPRESS_WARNINGS`,
on by default) when imported. pytest runs `pytest_load_initial_conftests` inside
`warnings.catch_warnings()`, so the filters the settings installed there were dropped when
the hook returned, and the plugin's runs reported warnings `lex pytest` never had (20 more on
`init` + `crud_api`). The plugin records the filters `django.setup()` adds and reinstalls them
at the start of `pytest_configure`, which pytest does not wrap; the two runs report the same
warnings again (3 and 3 on `init` + `crud_api`).

**Why `PYTEST_PLUGINS` for the copied conftest.** pytest registers `-p` plugins before
entry-point plugins and `PYTEST_PLUGINS` after them, as it registers conftests. Hooks are
called last-registered first, so a `-p` stand-in let the ordering pass with `tryfirst`
removed; through `PYTEST_PLUGINS` removing it fails 1.402.

**Mutations: every scenario fails one.** Dropping `django.setup()` fails 1.393; activating in
every directory fails 1.394; no collect-only skip fails 1.397; re-raising the database error
fails 1.398; not registering the groups fails both halves of 1.399; ignoring an invalid config
fails 1.400; no pytest-django check fails 1.401; removing `tryfirst` and removing the
`_TestState.saved_data` guard each fail one half of 1.402; not reinstalling the warning filters
fails 1.393's third half; the old `pytest_cmd` / `collect_groups` fail both halves of 1.403;
dropping `-m <group>`, leaving VS Code without the test entries, or writing them without a test
config each fail 1.404.

---

### Batch 1ax — the Process model feature removed from the public surface ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.406 – 1.409 |
| Type | I |
| Files covered | `lex/core/models/Process.py` (deleted), `lex/core/models/__init__.py` (`__all__`), `lex/process_admin/sites/process_admin_site.py` (process registry), `lex/process_admin/utils/model_registration.py` (Process branch, `_register_process_model`, `_RESERVED_CLASS_NAMES`), `lex/process_admin/models/utils.py` (structure node types) |
| Test file | `lex/test_project/tests/init/test_1ax_process_feature_removed.py` |
| Test classes | `TestCluster01ax_ProcessFeatureRemoved` (1.406–1.409) |
| Fixtures | a customer-shaped `Process(LexModel)` declared in the test module (`app_label="lex_app"`) — the name the framework gave back; `StructureProbeModel(LexModel)` and `StructureProbeReport(HTMLReport)` fed to a real `ModelCollection` with `auto_include_missing_models=False` |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.406 | not importable | `lex.core.models.Process` raises `ModuleNotFoundError`, `Process` left `__all__`, the five kept names are still advertised |
| 1.407 | no registry left | `processes`, `registerProcess`, `get_process_structure_func` and `_register_process_model` are all absent; `html_reports`, `registerHTMLReport`, `get_html_report_func` survive |
| 1.408 | the name is the project's again | `_validate_model_definition` accepts `class Process(LexModel)`; `LexModel` / `CalculationModel` / `HTMLReport` and the `Historical` prefix still raise `ValueError` |
| 1.409 | no `Process` node type | the `api/model-structure` payload types the model `Model`, the report `HTMLReport`, the branch `Folder`; no node anywhere carries `Process` |

**Why a regression matters:** a half-removed feature is worse than either state — a `registerProcess` that still collects classes looks like a working feature while `api/process/<name>` 404s, and a stale `Process` entry in the reserved-name set keeps rejecting a project's own model for a framework class that no longer exists.

---

### Batch 1bo — a project's startup leaves asyncio unpatched and `async_to_sync` usable (BUG-046) ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.665 – 1.666 (and 1.368 rewritten) |
| Type | U |
| Files covered | `lex/lex_app/apps.py` (`LexAppConfig.ready()`; `_apply_nest_asyncio` removed), `lex/bin/lex.py` (the environment the child starts from; the comment on the `lex streamlit` uvloop guard), `lex/lex_app/asgi.py` (imported inside a running loop for 1.666) |
| Test file | `lex/test_project/tests/init/test_1bo_bootstrap_leaves_asyncio_unpatched.py`; 1.368 in `test_1aq_reflex_dashboards.py` |
| Test classes | `TestCluster01bo_BootstrapLeavesAsyncioUnpatched` (1.665, 1.666); `TestCluster01aq_EventLoops` (1.368) |
| Fixtures | a minimal downstream project per scenario (a temporary folder named `cluster1bo_*` holding `lex_config.py`), set up in a fresh interpreter started from this checkout (`PYTHONPATH`), with a `faulthandler` watchdog around the two `async_to_sync` calls; no database |
| Tests landed | **2 pass / 0 fail** (1.368 passes too). On v2.4.2 the watchdog fires in all three, because the second `async_to_sync` call blocks |
| Status | ✅ Complete. BUG-046 resolved. |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.665 | set up with no running loop | after a downstream project's `django.setup()`, `asyncio.run` is the standard library's, and two `async_to_sync` calls with thread-sensitive work both return, each running its work on the calling thread |
| 1.666 | set up inside the server's loop | the same when `lex_app.asgi` (what `lex start` serves) is imported inside a running asyncio loop, as uvicorn does |
| 1.368 (rewritten) | granian's uvloop | with uvloop's loop current, setup carries on, `asyncio.run` is the standard library's, and both calls return. The child now gets `PYTHONPATH`. Without it, a checkout that is not pip-installed cannot import lex in the child, which is why the old 1.368 was a v2.4.2 baseline failure |

**Why nothing in lex needs nest_asyncio:** it was added when `ready()` called
`asyncio.run(self.async_ready(...))` directly, inside the loop uvicorn sets Django up in.
`async_ready` has since moved to a thread of its own, and the startup reset now runs on one too
(8d). Streamlit, Reflex, Celery and Channels never use it. Downstream code that relied on its side
effects, such as a nested `run_until_complete` or `get_event_loop()` creating loops in worker
threads, now has to apply it itself.
### Batch 1bc — deployed secret key, session lifetime and PKCE ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.481 – 1.489 |
| Type | U (1.481–1.486, 1.489), I (1.487–1.488) |
| Files covered | `lex/lex_app/settings.py` (`PUBLISHED_DEFAULT_SECRET_KEY` + deployed check, `SESSION_COOKIE_AGE`, `OIDC_MIDDLEWARE_SESSION_TIMEOUT_SECONDS`, `OIDC_RP_USE_PKCE`, `OIDC_RP_FORCE_SECRET_WITH_PKCE`), `lex/proxy.py` (OIDC client registration: `code_challenge_method`) |
| Test file | `lex/test_project/tests/init/test_1bc_auth_settings_hardening.py` |
| Test classes | `TestCluster01bc_DeployedSecretKey` (1.481–1.483), `TestCluster01bc_SessionLifetime` (1.484–1.486), `TestCluster01bc_DjangoSignInUsesPkce` (1.487–1.488), `TestCluster01bc_ProxySignInUsesPkce` (1.489) |
| Fixtures | fresh interpreters importing the settings; an RSA key pair per module; the token endpoint mocked at `oauth2_authcodeflow.auth.request_post`; authlib server metadata patched on the proxy's client |
| Tests landed | **9 pass / 0 fail** against django-oauth2-codeflow 2.1.0 |
| Status | ✅ Complete — see [session note](../../progress/sessions/2026-11-06-auth-hotfixes.md) |

**Allocation note:** Letter bc, not ay/az/ba/bb: those are held by in-flight branches (ay on fix/streamlit-report-frames-unauthenticated and others, az/ba on release/2.1.x, ba/bb on feat/fleet-metrics-calculation-events), which also claim scenarios up to 1.480. The same letter and scenario IDs are used on lex-app-v2 and release/2.1.x, so a merge between the lines is a no-op.

---

### Batch 1bd — lex-app 2.5 on django-oauth2-codeflow 3.0: settings, routes and bootstrap ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.490 – 1.500 |
| Type | U (1.490–1.493, 1.496–1.497, 1.499–1.500), I (1.494–1.495, 1.498) |
| Files covered | `lex/lex_app/settings.py` (`MIDDLEWARE`, `KEYCLOAK_INTERNAL_URL`, `OIDC_OP_DISCOVERY_DOCUMENT_URL`, `OIDC_OP_ISSUER`, `OIDC_RP_CLIENT_AUTH_METHOD`, `KEYCLOAK_VERIFY_SSL`, `OIDC_TOKEN_ENCRYPTION_KEYS`, `CORS_*`, `OIDC_ALLOWED_REDIRECT_HOSTS`, `OIDC_LOGIN_REQUIRED_EXEMPT_URL_PATTERNS`, `OIDC_SESSION_EXEMPT_URL_PATTERNS`, `LOGGING`), `lex/core/security_flags.py` (`CORS`), `lex/core/instance_hosts.py` (new), `lex/lex_app/urls.py`, `lex/process_admin/sites/process_admin_site.py`, `lex/lex_app/management/commands/init.py` (`SNAPSHOT_CLIENT_KEYS`, `_snapshot_client_settings`, `_restore_client_settings`) |
| Test file | `lex/test_project/tests/init/test_1bd_auth_core_settings.py` |
| Test classes | `TestCluster01bd_MiddlewareOrder` (1.490), `TestCluster01bd_KeycloakSettings` (1.491–1.492), `TestCluster01bd_StrictCors` (1.493), `TestCluster01bd_CorsOnTheWire` (1.494), `TestCluster01bd_RedirectTargets` (1.495), `TestCluster01bd_InstanceHosts` (1.496), `TestCluster01bd_EventLog` (1.497), `TestCluster01bd_ContractRoutes` (1.498), `TestCluster01bd_InitKeepsClientHardening` (1.499), `TestCluster01bd_NoLibraryMigrationDrift` (1.500) |
| Fixtures | fresh interpreters importing the settings with a controlled environment (deployed / local, Keycloak, `LEX_INSTANCE_HOSTS`); django-oauth2-codeflow's `FakeOP` for the sign-in redirect; a mocked Keycloak admin client for `lex init`; Django's migration autodetector in a fresh, `lex`-bootstrapped process |
| Tests landed | **11 pass / 0 fail** against django-oauth2-codeflow 3.0.0 |
| Also changed | 1bc 1.484–1.488 (3.0 has no library clock: no cap and no 2.x timeout setting; the PKCE verifier is read from the pending sign-in keyed by `state`; the code exchange is checked against `FakeOP`'s token endpoint; 1.486 uses the library's W003 check), 1aa 1.217–1.219 (the token comes from the sign-in via `create_oidc_session`, not from session keys; the issuer side moved into `TestCluster01aa_EmbeddedTokenIssuer`), 1av 1.392 (strict CORS by default; `LEX_CORS_ALLOWED_ORIGINS` adds origins). Intent unchanged in each. |
| Status | ✅ Complete — see [session note](../../progress/sessions/2026-11-06-auth-long-sessions-core.md) |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.490 | middleware order | Session → CORS → Common → CSRF → Auth → Bearer → OIDCSession → … → API-key login → permissions; no 2.x aliases; library E001 passes |
| 1.491 | internal discovery, public issuer | discovery on `KEYCLOAK_INTERNAL_URL`, `OIDC_OP_ISSUER` on `KEYCLOAK_URL`; PKCE + `client_secret_post`; no 2.x names |
| 1.492 | TLS and encryption keys | `KEYCLOAK_VERIFY_SSL` true when deployed, false locally, env wins (bool or CA path); `OIDC_TOKEN_ENCRYPTION_KEYS` list or None |
| 1.493 | strict CORS | exactly the instance origins + `LEX_CORS_ALLOWED_ORIGINS`, no localhost when deployed, no `*`, no allow-all; `LEX_SEC_CORS=false` allows all |
| 1.494 | CORS on the wire | an allowed origin is echoed with credentials; a foreign origin gets no `Access-Control-Allow-Origin` |
| 1.495 | redirect targets | `next` = a `LEX_INSTANCE_HOSTS` host or a path reaches Keycloak; a foreign site is refused with 400 |
| 1.496 | `LEX_INSTANCE_HOSTS` | JSON shape → hosts/origins; fallback to `DOMAIN_HOSTED`/`STREAMLIT_URL`/`REFLEX_URL`; bad input dropped without raising |
| 1.497 | sign-out events visible | `event=oidc.session.ended` reaches stdout at INFO with `LOG_LEVEL=WARNING`, deployed and local |
| 1.498 | contract routes | `api/auth/session`, `oidc/auth-complete` resolve to lex's views before `oidc/`, also in the process-admin site; login-exempt; look-alikes are not |
| 1.499 | `lex init` keeps hardening | snapshot holds `attributes` and `frontchannelLogout`; restore merges attributes, keeps new ones, one PUT, none when unchanged |
| 1.500 | no library migration drift | the autodetector plans nothing for `oauth2_authcodeflow` under lex's `BigAutoField` |

**Why a regression matters:** a wrong middleware order or issuer signs people out (or keeps them out); permissive CORS lets any website act as the signed-in user; an unparsed `LEX_INSTANCE_HOSTS` breaks the dashboard hand-off; and a sign-out that does not reach the log is invisible to the alerts built on it.

**Allocation note:** Letter bd: az, ba and bb are held by in-flight branches (see [1bc](#batch-1bc--deployed-secret-key-session-lifetime-and-pkce-)).

---

### Batch 1be — Streamlit dashboards sign in through the app (the Django-anchored hand-off) ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.501 – 1.540 (1.533 – 1.540: security review fixes, 2026-11-06) |
| Type | U (1.501–1.502, 1.512–1.514, 1.519, 1.521–1.528), I (1.503–1.511, 1.515–1.518, 1.520, 1.533–1.540 transactional; 1.529–1.532) |
| Files covered | `lex/proxy.py` (hand-off section: `_start_handoff`, `auth_handoff`, `auth_required`, `_handoff_auth`, `_proxy_with_handoff`, `_ws_refuse`, `_send_upstream`; `proxy`, `ws_proxy`/`_ws_relay`, `internal_token`, `adopt_token`, `login`, `auth_callback`, `oauth2_logout`, `oauth2_sign_out`, `_PROXY_OWNED_HEADERS`, `LEX_STREAMLIT_AUTH`, `_build_token_store`), `lex/authentication/dashboards/` (new: `modes`, `cookies`, `sites`, `handoff`, `broker`), `lex/authentication/models/_dashboards.py` + `migrations/0002_dashboard_handoff.py` (new), `lex/authentication/views/handoff_views.py` (new, through the round trip), `lex/authentication/management/commands/prune_dashboard_sessions.py` (new), `lex/streamlit_app.py` (`_pull_from_proxy`, `renew_access_token`, `needs_session_recovery`, `render_session_recovery`, `_sync_tokens_from_headers`, `_logout_href`; `_post_refresh` deleted), `lex/lex_app/streamlit/embed.py` (`validated_lex_app_origin`, `remember_lex_app_origin`, `_resolve_base_url`), both component `frontend/index.html`, `lex/bin/lex.py` (`_check_streamlit_auth_env`), `lex/lex_app/settings.py` (`_instance_app_hosts`, `ALLOWED_HOSTS`, exempt patterns). Review fixes: `lex/proxy.py` (`_ws_origin_allowed`, `auth_status` + `/auth/status`, `_handle_standing_blocking`, `_read_handle_any`, `_resolve_handle_blocking(can_set_cookie)`, `_relative`, `_current_relative_path`, dual fall-through in `proxy` and `internal_token`), `lex/authentication/dashboards/sites.py` (`local_path`), `broker.py` (`standing_problem`), `handoff.py` (`select_for_update(of=("self",))`), `lex/streamlit_app.py` (`_in_dashboard_document`, `_handoff_recovery_js`, `_auth_watch_js`, `render_theme_follower`) |
| Test file | `lex/test_project/tests/init/test_1be_streamlit_handoff.py` |
| Test classes | `TestCluster01be_HandoffStart` (1.501–1.502), `TestCluster01be_HandoffRoundTrip` (1.503–1.507, 1.509–1.511, 1.515–1.516), `TestCluster01be_KeycloakOutage` (1.508), `TestCluster01be_BlockedCookiesAndPages` (1.512–1.514), `TestCluster01be_Modes` (1.517–1.518, 1.520), `TestCluster01be_LegacyAndFlag` (1.519, 1.521–1.522), `TestCluster01be_StreamlitProcess` (1.523–1.526), `TestCluster01be_Frames` (1.527–1.528), `TestCluster01be_Housekeeping` (1.529–1.530), `TestCluster01be_SettingsAndMigration` (1.531–1.532), `TestCluster01be_ReviewHardening` (1.533–1.540) |
| Fixtures | the real proxy app through Starlette's `TestClient` (https dashboard host) and the real app through Django's test client (app host) with committed rows (`TransactionTestCase`), signed in with `lex.lex_app.tests.auth.sign_in`; `_upstream_send` / `ws_connect` stand in for Streamlit and record every header as sent; django-oauth2-codeflow's `FakeOP` answers 503 for the outage; fresh interpreters for the settings and the autodetector; `CaptureQueriesContext` for the redeem's lock (1.536); `_JS_HARNESS` runs the component scripts of 1.524 and 1.539 under node (when installed) against a stand-in of the browser's frame rules -- a sandboxed frame is refused when it navigates its parent, a `<script>` it adds to the same-origin dashboard document runs as that document's own |
| Tests landed | **40 pass / 0 fail** (32 + 8 review scenarios) |
| Also changed | 1ac 1.238 (guards the observable boundary -- no POST to Keycloak -- instead of patching the deleted `_post_refresh`) and 1ac 1.239 (now asserts the plan's replacement: a silent proxy is an outage, never a refresh of Streamlit's own). Both asserted the behaviour plan §6.3.5 removes. Review: 1.524 rewritten -- it pinned the recovery script navigating the dashboard document from its component frame (`d.location.replace`), which a browser refuses for a sandboxed frame; it now asserts the navigation the user gets, run against that rule. |
| Mutation check | accepting any `state`, forwarding client identity headers, no blocked-cookie stop, no `Partitioned`, treating 503 as ended, a broker that never revokes, ignoring the frontend's `lex_app_origin`: each fails its scenario (1.505, 1.520, 1.512, 1.501/1.503, 1.523, 1.507/1.509, 1.502). Review fixes, 15 mutants, all killed: no Origin check / only with the hand-off (1.533); no handle clear on the legacy answer / pull 401 on a dead handle in dual (1.534); raw path in `_relative` / in the legacy strip (1.535); `select_for_update()` without `of` (1.536); the pull claiming the re-set (1.537); unprefixed cookie read on https (1.538); `/auth/status` 200 for an ended binding, no watcher, a watcher ignoring 401, the watcher run in the component frame, the old recovery navigating its parent (1.539, 1.524); a broker ignoring `is_active` (1.540) |
| Not exercised | the JSON 503 and the WebSocket close 4503 on a database outage (the document's 503 page is, in 1.535), the plain-http cookie names end to end in a browser, the storage-access button's behaviour, the watcher in a real browser (node runs it against a stand-in; skipped where node is missing) |
| Review notes | Accepted without change (finding 10): concurrent hand-offs rewrite the whole nonce cookie -- at most five nonces, the frozen `__Host-lex_dash_hs` name kept, a lost nonce costs one more hand-off (1.512's counter). Finding 6 residual: the redeem's read and lock no longer touch the sign-in row, but its commit's deferred foreign-key check takes `FOR KEY SHARE` on it, which waits while the library holds the row `FOR UPDATE` across a refresh (measured: waits at `COMMIT` for the hold; 0.04 s when the holder uses `FOR NO KEY UPDATE`) -- the library's lock mode, reported to the coordinator. |
| Status | ✅ Complete — see [session note](../../progress/sessions/2026-11-06-lex-surfaces-streamlit.md) |

**Why a regression matters:** see [cluster.md § 1be](cluster.md). **Known bugs:** BUG-037 (resolved here; 1.520 is its regression gate), BUG-039 (cross-site WebSocket hijacking, shipped in v2.4.2; resolved, 1.533), BUG-040 (open redirect from the dashboard host, shipped in v2.4.2; resolved, 1.535).

---

### Batch 1bf — MCP embeds sign in with a single-use ticket, into a read-only cookie ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.541 – 1.556 (1.554 – 1.556: security review fixes, 2026-11-06; reserved to 1.560, 1.557 – 1.560 unused) |
| Type | I (transactional: the MCP tool issues tickets from a worker thread) |
| Files covered | `lex/core/middleware/embed_token_auth.py` (removed: 1.546 pins that a token in `?auth_token=` or an embed page's `Referer` signs nobody in), `lex/authentication/dashboards/embed.py` (new: `issue_embed_ticket`, `EmbedTicketMiddleware`; review: `_without_ticket` on-origin, GET-only redeem, the holder's handle passed to the redeem), `lex/authentication/dashboards/handoff.py` (`aud="embed"`; review: `holder_handle`), `lex/authentication/dashboards/broker.py`, `lex/authentication/dashboards/sites.py` (`local_path`), `lex/mcp_server/tools/embed.py` (`_embed_view_inner`, `_issue_embed_ticket`; review: `ToolResult` with the ticketed URL in `_meta`, the widget's `metaUrl`), `lex/lex_app/settings.py` (`MIDDLEWARE`) |
| Test file | `lex/test_project/tests/init/test_1bf_mcp_embed_ticket.py` |
| Test classes | `TestCluster01bf_TicketIssue` (1.541, 1.550), `TestCluster01bf_Redemption` (1.542–1.545, 1.553–1.556), `TestCluster01bf_TheCookie` (1.546–1.549, 1.552), `TestCluster01bf_McpTool` (1.551) |
| Fixtures | `FakeOP` signs the MCP tokens (and serves the JWKS they are validated with); Keycloak UMA stubbed (`stub_keycloak_uma`); the app through Django's test client on its own host; for 1.551, stand-ins for exactly the names the tool imports from modules this line does not ship (`lex.mcp_server.config/registry/context` live on an unmerged branch; `fastmcp` and the MCP SDK are not installed) -- the real ones are used when present |
| Tests landed | **16 pass / 0 fail** (13 + 3 review scenarios; 1.551 rewritten: the ticketed URL now lives only in the result's `_meta`, the stand-in `fastmcp.tools` gained `ToolResult`) |
| Mutation check | writes allowed, a cookie that outlives the token, the ticket left in the URL, no token validation, the tool forwarding `auth_token`: each fails its scenario (1.547, 1.542, 1.542, 1.550, 1.551). Review fixes, 4 mutants, all killed: the raw request path in the ticket redirect (1.554), revoking on the holder's own replay (1.555), HEAD redeeming (1.556), the ticketed URL in the model-visible structured content (1.551) |
| Review notes | Accepted without change (finding 13c): a ticket is not bound to a browser -- whoever opens the embed URL within its 60 seconds gets the read-only embed. The URL is only ever in the widget's `_meta`, single-use, and a second presenter revokes the embed. |
| Status | ✅ Complete — see [session note](../../progress/sessions/2026-11-06-lex-surfaces-streamlit.md) |

**Why a regression matters:** see [cluster.md § 1bf](cluster.md).

---

### Batch 1bg — Reflex dashboards stay signed in as long as Keycloak keeps the session — retired 2026-11-19

> **Retired 2026-11-19** with Reflex Enterprise (Reflex without Reflex Enterprise, PR B): the refresh guard, cross-tab single flight, cookie lifetimes and back-channel receiver served Reflex Enterprise's token cookies; Django's sign-in now refreshes once per sign-in and ends it ([1bx](#batch-1bx)). BUG-048 to BUG-051 note it. Test file removed; letter and scenarios kept.

| Property | Value |
| --- | --- |
| Scenario range | 1.561 – 1.591 (reserved to 1.600; 1.592 – 1.600 unused); 1.580 – 1.591 and the revised 1.566 from the security review of 2026-11-06 |
| Type | U (1.561–1.576, 1.580–1.591), I (1.577–1.579) |
| Files covered | `lex/lex_app/reflex/auth.py` (`LexKeycloakAuthState._verify_jwt`, `_validate_tokens`, `_refresh_access_token`, `_lex_try_refresh`, `_lex_refresh`, `_lex_refresh_with_keycloak`, `_lex_token_request`, `_lex_adopt`, `_lex_sign_out`, `_fetch_userinfo`, `_get_userinfo`, `_reset_auth`; since the review also `_lex_verify`, `do_access_token_refresh`, `_lex_check_token_set`, `_lex_kept`, `_lex_withhold_identity`, `_lex_expire_identity`, `_lex_recovered`, `_lex_userinfo_unavailable`, `start_login`, `_lex_uma_permissions`, the `sign_in_unavailable` var, `SignInExpiryMiddleware`, `lex_login_page`, `current_access_token`; `RefreshResult`, `UserinfoStatusError`; the 30-day cookie patch around the class), `lex/lex_app/reflex/_token_guard.py` (new; since the review the bounded `LocalStore`, the lock heartbeat `extend_if`, `may_refetch_keys`, the sealed-for payload, the cooldown's lower bound), `lex/lex_app/reflex/backchannel.py` (new), `lex/lex_app/reflex/app.py` (the middleware), `lex/lex_app/urls.py` (the receiver's import) |
| Test file | `lex/test_project/tests/init/test_1bg_reflex_session_hardening.py` |
| Test classes | `TestCluster01bg_AtHash` (1.561–1.562), `TestCluster01bg_RefreshErrors` (1.563–1.568), `TestCluster01bg_SingleFlight` (1.569–1.571), `TestCluster01bg_Cooldown` (1.572), `TestCluster01bg_CookiesAndVersion` (1.573–1.574), `TestCluster01bg_RedisFallback` (1.575), `TestCluster01bg_AcrossReplicas` (1.576, opt-in Redis), `TestCluster01bg_BackChannel` (1.577–1.579; 1.579 opt-in Redis), `TestCluster01bg_ReviewExpiredSignIn` (1.580–1.581), `TestCluster01bg_ReviewForeignProfile` (1.582), `TestCluster01bg_ReviewVerification` (1.583–1.584), `TestCluster01bg_ReviewRetries` (1.585–1.586), `TestCluster01bg_ReviewStore` (1.587–1.589), `TestCluster01bg_ReviewAudit` (1.590), `TestCluster01bg_ReviewLockAcrossReplicas` (1.591, opt-in Redis) |
| Fixtures | Keycloak faked at the plugin's HTTP-client boundary (`reflex_enterprise.auth.oidc.config.DEFAULT_HTTP_CLIENT`: discovery, JWKS, token and userinfo endpoints, scripted answers and delays; tokens signed with django-oauth2-codeflow's test key, so FakeOP and the dashboard agree); the browser recorded at `chain_event_out_of_band` / `call_event_from_computed_var`; the cookie-sync route registration stubbed (it lives on the running app); the guard's clocks movable; one Reflex root state per tab; `CELERY_BROKER_URL` overridden (none, an unreachable port, or `LEX_REFLEX_REDIS_TEST_URL`); FakeOP + the real `/oidc/backchannel-logout` for 1.577–1.579; since the review: lex's per-event middleware run before each simulated event, tokens issued with a chosen `iat` or signed with a second RSA key (`kid` `rotated`), the plugin's audit sink (`emit_audit`) recorded with its plugin guard patched, the lock's lifetime patched to 0.2 s |
| Tests landed | **28 pass / 3 skipped** in a default run (1.576, 1.579 and 1.591 need `LEX_REFLEX_REDIS_TEST_URL`); **31 pass / 0 fail** with it (`redis://127.0.0.1:6391/0`), 19 subtests. Before the review fixes: 17/2 and 19/0 |
| Mutation check | Removing the overrides one at a time (a throwaway pytest plugin) fails: `_verify_jwt` → 1.561–1.562; `_refresh_access_token`/`_get_userinfo`/`_fetch_userinfo` → 1.563–1.568 (all 10 subtests), 1.572, 1.577; `_validate_tokens` → 1.577. Review fixes, each undone in a scratch copy of the source (never the worktree): per-event middleware a no-op → 1.580; `_lex_access_valid` ignoring expiry → 1.566; `_lex_uma_permissions` or `current_access_token` without the expiry check → 1.566; `start_login` going to Keycloak, or no redirect back on recovery → 1.581; serving any cached profile → 1.582; `leeway=0` → 1.583; no key-set refetch → 1.584; storing without `_lex_check_token_set` → 1.583; no re-arm in `_lex_kept` → 1.585 (all 4 subtests); no lock heartbeat → 1.586; `RedisStore.extend_if` not extending → 1.591 (1.586 still passes: the Redis path is its own); no `for` check in `published` → 1.587; no sub/sid check in `_lex_adopt` → 1.587; no sweep → 1.588; no lower bound on the cooldown → 1.589; the back-channel outcome audited again → 1.590 |
| Status | ✅ Complete — see [session note](../../progress/sessions/2026-11-06-lex-surfaces-reflex-ws.md) |

**Why a regression matters:** dashboards sign users out during a Keycloak blip, a misconfigured client, a clock skew (BUG-050) or a key rotation (BUG-051), two tabs refresh each other's tokens once a second all day (BUG-048), every tab and replica asks Keycloak for its own refresh, sessions end after 7 days, a dashboard stays signed in after the user was signed out everywhere else, or serves an identity -- possibly another user's -- that Keycloak no longer vouches for.

**Also found:** reflex-enterprise's own `at_hash` check compares the ID token with the value the tab remembered, so it *accepts* an ID token from one exchange with the access token of another (1.562 fails without lex's override). Recorded with the loop as BUG-048; to be reported upstream with the other §6.4 items. The check is made only where the tab remembers an expected value (a tab that has stored tokens itself); a tab that has not checks no `at_hash`, as in the plugin -- accepted in the review (finding 12), BUG-048 says what is guaranteed. The review also found two shipped plugin defects, fixed for lex's provider: ID tokens checked with no clock leeway (BUG-050) and the key set cached for the life of the process (BUG-051).

---

### Batch 1bh — The shipped sign-in helper for tests ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.601 – 1.606 |
| Type | I |
| Files covered | `lex/lex_app/tests/auth.py` (new: `sign_in`, `create_sign_in`, `oidc_test_settings`, `stub_keycloak_uma`, `OIDC_BACKEND`, `UMA_FETCH`); `lex/test_project/tests/_e2e_test_case.py` and `lex/tests/e2e/_e2e_test_case.py` now re-export `OIDC_BACKEND`, `oidc_test_settings` and `sign_in` from it. `sign_in` undoes its settings only while they are still in force (`_override_for_test`), so a test method's own `@override_settings` no longer leaks into later tests (1.606) |
| Test file | `lex/test_project/tests/init/test_1bh_test_sign_in_helper.py` |
| Test classes | `TestCluster01bh_TestSignInHelper` (1.601–1.606) |
| Fixtures | Django `TestCase`; `APIClient`; Keycloak "configured" at `https://keycloak.invalid` through `os.environ` so a lookup that bypassed the stub would fail; a throwaway `unittest.TestCase` whose cleanups the test runs |
| Tests landed | **6 pass / 0 fail**; 1.606 fails against the old cleanup (a throwaway mutant plugin); the re-export users `test_10aa_auth_contract_v2.py` and `test_4y_permission_lookup.py` still pass (32 pass together, 43 subtests) |
| Status | ✅ Complete — see [session note](../../progress/sessions/2026-11-06-lex-test-sign-in-helper.md) |

**Why a regression matters:** downstream projects (atrium, armira, customer projects) update their tests for 2.5 with this helper; without it they hand-craft sessions that grant nothing, or call a real Keycloak with test tokens.

---

### Batch 1bi — The lex CLI answers a failing management command like manage.py ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.607 – 1.608 |
| Type | I |
| Files covered | `lex/bin/lex.py` (`_forward_to_django`: `CommandError` → `CommandError: <message>` on stderr and the command's exit code; `--traceback` re-raises) |
| Test file | `lex/test_project/tests/init/test_1bi_cli_command_errors.py` |
| Test classes | `TestCluster01bi_CliCommandErrors` (1.607–1.608) |
| Fixtures | Django `SimpleTestCase` (no database); Click's `CliRunner` on the `lex` group after `_install_dynamic_commands()` |
| Tests landed | **2 pass / 0 fail**; 1.607 fails against the old forwarding (a throwaway mutant plugin); `test_1m_cli_commands.py` still passes (9 pass, 1 skip without lex-mcp-local) |
| Status | ✅ Complete — see [session note](../../progress/sessions/2026-11-06-lex-cli-command-errors.md) |

**Why a regression matters:** the sign-in operating commands (`lex oidc_check`, `lex oidc_cleanup`, `lex oidc_rotate_keys`, `lex prune_dashboard_sessions`) report problems through `CommandError`; a traceback there reads as a crash in the maintenance job's log.

---

### Batch 1bp — a frame another application put on screen does not get to move that tab ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.667 – 1.673 |
| Type | U |
| Files covered | `lex/proxy.py` (`_frame_may_move_the_tab`, `_frame_breakout_response`, `proxy`), `lex/lex_app/streamlit/Streamlit.py` (`get_html`) at the join |
| Test file | `lex/test_project/tests/init/test_1bp_frame_does_not_take_the_tab.py` |
| Test classes | `TestCluster01bp_FrameDoesNotTakeTheTab` (1.667–1.671), `TestCluster01bp_TheReportedJourney` (1.672–1.673) |
| Fixtures | a hand-built Starlette `Request` parameterised by `Sec-Fetch-Site`; for the join, the real `Streamlit` report's own output driven against `proxy.app` through `TestClient`, with `validate_jwt_token` and `_upstream_send` stubbed (the Keycloak and Streamlit boundaries) |
| Tests landed | **7 pass / 0 fail** |
| Also run | cluster 1z (1.211–1.216), unchanged and still 6 pass — the breakout itself is not narrowed, only who may script the navigation |
### Batch 1az — a machine endpoint on the dashboard origin cannot take over the user's tab ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.415 – 1.422 |
| Type | U |
| Files covered | `lex/proxy.py` (`_NON_LANDING_PREFIXES`, `_NON_LANDING_PATHS`, `_is_landing_path`, `_safe_next_path`, `_unauthenticated_response`, `_is_top_level_document_request`, `theme_relay`, `_THEME_RELAY_CONFIGURED`) |
| Test file | `lex/test_project/tests/init/test_1az_proxy_tab_takeover.py` |
| Test classes | `TestCluster01az_WhereALoginMayReturnTo` (1.415–1.417), `TestCluster01az_WhoMayMoveTheTopWindow` (1.418–1.419), `TestCluster01az_LandingOnTheRelayAnyway` (1.420–1.422) |
| Fixtures | none — a hand-built Starlette `Request` per case; `PUBLIC_URL`, `_THEME_RELAY_CONFIGURED` and `_THEME_RELAY_ALLOWED` patched per scenario, `_put_tokens`/`oauth.oidc` stubbed for the callback |
| Tests landed | **8 pass / 0 fail** (13 subtests) |
### Batch 1ay — `ALLOWED_HOSTS` accepts the instance's own backend Service name ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.410 – 1.414 |
| Type | U |
| Files covered | `lex/lex_app/settings.py` (`K8S_NAMESPACE_FILE`, `BACKEND_SERVICE_PREFIX`, `_k8s_namespace`, `_cluster_service_hosts`, `ALLOWED_HOSTS`) |
| Test file | `lex/test_project/tests/init/test_1ay_allowed_hosts_in_cluster.py` |
| Test classes | `TestCluster1ay_AllowedHostsAcceptsTheInClusterService` (1.410–1.414) |
| Fixtures | none — the two helpers are pure, so no settings re-import and no environment patching is needed |
| Tests landed | **5 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.667 | the shell's frame leaves the shell's tab alone | `Sec-Fetch-Site: same-site` → no `window.top.location`, but still 401, still `lex-auth-required`, still `target="_top"` at this proxy's login |
| 1.668 | an unrelated embedder has no more claim | `Sec-Fetch-Site: cross-site` → the same |
| 1.669 | this origin's own frame still recovers | `Sec-Fetch-Site: same-origin` → the automatic navigation is kept |
| 1.670 | a client that names no embedder is unchanged | no `Sec-Fetch-Site` → pre-existing behaviour, as scenario 1.214 has it for the rest of this routing |
| 1.671 | the embedder check is a header read | `SAME-SITE` / `Cross-Site` refused, `same-origin` and absent allowed |
| 1.672 | the frame the report builds is let in | the URL the real `Streamlit` report produces, loaded as a framed document against the real proxy app, banks the token, is redirected without it and ends on the dashboard's own bytes |
| 1.673 | the fault and the amplifier, observed together | the URL the report produces with no session token still 401s, and that 401 moves no window |

**Why a regression matters:** this is the amplifier, not the fault. Batch 10r stops the Streamlit report framing its dashboard without a credential, so the 401 that started the reported tab takeover no longer happens — but any frame that cannot authenticate, for any reason, could still move a window belonging to the page the user was reading. LEX-1477 fixed this one path at a time (`/_lex/*`, `/_stcore/*`); naming the embedder fixes the class. The counterweight is 1.669 and 1.670: withhold the navigation from everything and the dashboard's own recovery goes with it.
| 1.415 | a utility path is never a return target | `_safe_next_path` rejects `/_lex/theme-relay`, `/_stcore/health`, `/_stcore/host-config`, `/auth/token`, `/auth/adopt` and `/_lex/theme-relay?mode=dark`; `/`, a deep view and one with query + fragment survive unchanged |
| 1.416 | a stashed utility path lands on `/` | `auth_callback` with `/_lex/theme-relay` in the session redirects to `/` |
| 1.417 | no return target for a top-level utility visit | an unauthenticated `Sec-Fetch-Dest: document` load of `/auth/token` redirects to a bare `/auth/login`, with no `next` |
| 1.418 | a hidden utility frame gets a 401, not a breakout | a framed load of each utility path returns `JSONResponse` 401 whose body carries no `window.top.location` |
| 1.419 | a framed dashboard still breaks out | a framed load of `/?model=Period` is still the 401 HTML breakout, still attempting top-nav, still carrying `next=%2F%3Fmodel%3DPeriod` |
| 1.420 | a top-level visit is sent back to the frontend | with `_THEME_RELAY_CONFIGURED`, `theme_relay` answers a `document` request with a 303 to that origin |
| 1.421 | an unconfigured deployment does not bounce to localhost | with nothing configured, the same request is served the relay (200), not redirected |
| 1.422 | the framed relay is untouched | a `Sec-Fetch-Dest: iframe` request still gets 200, the shared storage key, and `frame-ancestors <frontend>` |

**Why a regression matters:** this is LEX-1477, and the shape of the failure is why it took a customer to find it. Nothing errors. The frontend frames a hidden, zero-sized `/_lex/theme-relay`; on 2.1.11 the proxy had no such route (it arrived in 2.2.0 with `8780a119`), so that frame fell into the authenticated catch-all, 401'd, and was handed the frame-breakout page — whose entire purpose is `window.top.location = <login>`. Keycloak had a live SSO session, so the round trip returned immediately and `auth_callback` honoured `next=/_lex/theme-relay`. The result was a tab that, intermittently and only when clicking a model with an embedded dashboard, left the instance frontend and parked on a blank storage document at `https://<instance>-streamlit.../\_lex/theme-relay`, with no error, no log line the user could see, and nothing to connect it to a theme shim.

**Why the route existing is not the fix:** adding `/_lex/theme-relay` removes the one 401 that was observed. It does not remove the rule that produced the outcome — *whatever* 401s inside a frame may move the top window, and *whatever* path 401'd becomes where the browser is left afterwards. Both halves are now bounded by what the path is: only a page may escalate, and only a page may be returned to. 1.419 is the counterweight that keeps the narrowing honest — withhold the breakout from everything and an expired dashboard shows Keycloak's "refused to connect" wall again, which is the failure the breakout was written for in the first place (1.211).

**Frontend twin:** `process-admin-general-client` batch F12u (F12.104–F12.108) closes the same hole from the other side — the relay frame is sandboxed so nothing served there can navigate the tab at all, and the shell attributes a `lex-auth-required` message to the dashboard frame rather than to its origin, which is what let an invisible frame on that origin drive a full-page navigation.
| 1.410 | short Service name accepted | `lex-backend-<instance>` is among the derived hosts |
| 1.411 | the three longer DNS forms accepted | `.<ns>`, `.<ns>.svc` and `.<ns>.svc.cluster.local` are all present |
| 1.412 | nothing added off-cluster | no instance identifier yields `[]`, whatever the namespace says |
| 1.413 | unreadable namespace degrades | an empty namespace yields exactly the short name, and does not raise |
| 1.414 | the namespace file is read safely | `_k8s_namespace` on a missing path returns `""` rather than raising |

**Why a regression matters:** Django compares `Host:` against `ALLOWED_HOSTS` in `CommonMiddleware`, before any view, permission class or model code runs — so a Service name missing from the list is not a permission failure and not a routing failure, it is a `DisallowedHost` with nothing downstream reached. It breaks every service-to-service call an instance makes while leaving the browser-facing surface working, which is exactly how it was found: on a customer instance on 2026-10-25 every file write failed with `OSError` and the backend logged `Invalid HTTP_HOST header: 'lex-backend-armira-self-servi-prod-1492:7000'`, with a valid registered API key and a correct route. `POD_IP`, already in the list, does not cover it — it is the reading pod's own address, so it says nothing about how other pods address the backend by name, and a caller has no way to learn it.

**Why the namespace comes from a file:** `POD_NAMESPACE` is not set in the platform's pods (measured), while `/var/run/secrets/kubernetes.io/serviceaccount/namespace` is mounted in every pod with a service account. Reading it introduces no new required environment variable — which matters here, because `settings.py` already refuses to start when `DOMAIN_HOSTED` is missing, and a second such variable would turn a missing value into a crash-loop rather than a fix.

---

### Batch 1bj — the initial-data load survives restarts and a second server process ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.609 – 1.618 |
| Type | I (1.614 runs a child interpreter) |
| Files covered | `lex/lex_app/initial_data_load.py` (new: lock, state record, decision, non-daemon thread), `lex/lex_app/apps.py` (`async_ready` hands the decision and the load to it) |
| Test file | `lex/test_project/tests/init/test_1bj_initial_data_load_restart.py` |
| Test classes | `TestCluster01bj_StartupEntryPoint` (1.609, 1.613), `TestCluster01bj_OneProcessAtATime` (1.610–1.612, 1.617), `TestCluster01bj_RecordedOutcome` (1.615, 1.616, 1.618), `TestCluster01bj_ProcessExit` (1.614) |
| Fixtures | `SimpleItem` (E2E table); `_Seed`, a `ProcessAdminTestCase` naming `SimpleItem`; `_FakeLoad` in place of `load_data` (the seed body is 1f/1i's); `_OtherProcess`, a second database session holding the real advisory lock and either releasing it or dying with it |
| Tests landed | **18 pass / 0 fail**; 1av, 1c/1f/1i and 8j unchanged (55 pass / 1 skip together) |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.609 | not a daemon | `async_ready`, called from the daemon `lex-async-ready` thread, loads in `lex-initial-data-load` with `daemon=False`, outside `WaitForTasks`; state `completed` |
| 1.610 | the second process waits | while another session holds the lock and loads, nothing is decided here; afterwards the normal skip, the seed exists once |
| 1.611 | a killed load is reported | the holder writes part of the seed and its session dies: `interrupted`, an ERROR naming the recovery, no load over the partial rows |
| 1.612 | a stopping process gives up waiting | `abandoned`, nothing loaded |
| 1.613 | MQ/Worker | the load runs inside `WaitForTasks` in the same non-daemon thread |
| 1.614 | the process waits for the load | a child interpreter whose main thread returns mid-load exits only after the load finished |
| 1.615 | a failed load | recorded `failed` with the error; the next start reports it, does not load over it |
| 1.616 | died before writing | `running` with no rows is loaded again and recorded `completed` |
| 1.617 | lock released | another session can take the lock after a load |
| 1.618 | existing data | with no record or a `completed` one: the ordinary skip, no ERROR |

**Why a regression matters:** the "all referenced models empty" gate cannot tell a finished seed from half of one. A load cut off by a restart left production with 89 of 179 companies and a log that said the data already existed; every later start skipped the load.

---

### Batch 1bk — the Streamlit handshake stays inside everyone's header budget ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.619 – 1.625 |
| Type | U |
| Files covered | `lex/ws_header_limits.py` (new: `apply_websocket_header_limits`, `websockets_line_limit_shortfall`), `lex/bin/lex.py` (import order, the `streamlit` command's launch diagnostic), `lex/proxy.py` (import order, credential forwarding in `ws_proxy` and `proxy`), `lex/streamlit_app.py` (`bearer_from_headers`, read-side only) |
| Test file | `lex/test_project/tests/init/test_1bk_streamlit_header_budget.py` |
| Test classes | `TestCluster01bk_WebsocketHeaderLimit` (1.619–1.621, 1.625), `TestCluster01bk_SingleCredentialHeader` (1.622–1.624) |
| Fixtures | `_RawCapturingUpstream` — like 1ac's stub but keeping header names verbatim, because the case-only duplicate this batch guards is invisible to a dict keyed on the lowered name; `_FakeUpstreamWS` keeping the handshake list as sent; `patch.object(websockets.http11, "MAX_LINE", …)` for the shortfall check, so the result does not depend on the installed release |
| Tests landed | **7 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.619 | the ceiling is the default | with the variable unset, importing `lex.ws_header_limits` leaves `WEBSOCKETS_MAX_LINE_LENGTH` at `65536`, and at least twice the library's own 8192 |
| 1.620 | an operator's value wins | a pre-set `131072` survives the import — `setdefault`, not `set` |
| 1.621 | applied in time | `from lex import ws_header_limits` precedes `import uvicorn` in `lex/bin/lex.py` and `from websockets …` in `lex/proxy.py`, matched as import statements so `starlette.websockets` cannot anchor the check |
| 1.622 | one copy, HTTP | a proxied `/dashboard` request carries `Authorization: Bearer <token>` exactly once and neither `X-Forwarded-Access-Token` nor `X-Streamlit-Access-Token` |
| 1.623 | not two Authorizations | a request sending its own `Authorization` reaches the upstream with only the proxy's |
| 1.624 | one copy, handshake | the `/_stcore/stream` handshake carries one `Authorization`, no retired header, and `lex.streamlit_app.bearer_from_headers` returns that token |
| 1.625 | a ceiling not in force says so | `MAX_LINE` 8192 against a configured 65536 returns a sentence naming both; equal values return `None` |

**Why a regression matters:** the failure mode is an open socket and a blank page. uvicorn's `websockets-sansio` handler neither answers nor closes on a handshake parse error, so LEX-894 (instance lex-1483) presented as a Streamlit dashboard that never loaded, with nothing in any log naming a header. The root cause — a per-instance Keycloak client running with full scope, so every instance's token carried every other instance's roles and audience — is removed in LEX_TERRAFORM_MODULES (`modules/lex-keycloak`, LEX-898). This batch is the floor under it, and each half can be broken silently: a ceiling applied one import too late has no effect, a websockets below 13 ignores it outright, and either leaves the environment saying 65536 while the handshake still dies at 8 KB.

**Mutations against lex-app-v2 (the pre-change tree):** 1.621 fails for both modules, 1.622 and 1.624 fail for both retired headers. 1.619, 1.620, 1.623 and 1.625 pass there — 1.623 pins an invariant (`authorization` in `_HOP_BY_HOP`) that this change makes load-bearing rather than one it introduces, and the other three guard the new module against being weakened later.

**Letter:** taken at `bk` / 1.619–1.625 rather than the next free pair on `lex-app-v2` (`ay` / 1.410): open branches hold `ay` through `bj`, and the same step was taken for `bj`.

---

### Batch 1bl — more than one hostname per instance ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.630 – 1.631 |
| Type | U |
| Files covered | `lex/lex_app/settings.py` (`_lex_extra_allowed_hosts`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, the `DEPLOYMENT_ENVIRONMENT` guard) |
| Test file | `lex/test_project/tests/init/test_1bl_extra_allowed_hosts.py` |
| Test classes | `TestCluster01bl_ExtraAllowedHosts` (1.630–1.631) |
| Fixtures | none — each scenario imports the settings module in a fresh interpreter with `PYTHONPATH` on this checkout, because `ALLOWED_HOSTS` is built once at import |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.630 | the extra hosts land in both settings | unset, `ALLOWED_HOSTS` is the four entries it always held and `CSRF_TRUSTED_ORIGINS` the two; set, each name is appended trimmed and without a trailing slash, and reaches `CSRF_TRUSTED_ORIGINS` as `https://host` — a leading-dot host as `https://*.domain`, the only wildcard an origin may be written with; the baseline entries are byte-identical either way |
| 1.631 | a deployed instance refuses `*` | `DEPLOYMENT_ENVIRONMENT` set and `LEX_EXTRA_ALLOWED_HOSTS=*` raises `ImproperlyConfigured` naming the variable; a real hostname imports cleanly; off a deployed instance `*` is not the framework's business and startup is unaffected |

**Why a regression matters:** `DOMAIN_HOSTED` is one name, so before this every other hostname reaching the pod — a customer domain attached but not yet promoted, a vanity host in front of one public route — was routed by the ingress and then refused by Django with a 400 that names nothing. `USE_X_FORWARDED_HOST` is on, so Django judges the host the *client* asked for and no ingress-side rewrite (`upstream-vhost` and friends) can stand in for this list: drop it and the only remaining fix is one canonical hostname per instance. The `*` guard is the other half — a list that may be widened arbitrarily is a Host-header poisoning switch, and it has to fail at startup rather than at review.

---

### Batch 1bm — custom domains: every attached hostname accepted, dashboards framed same-site ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.632 – 1.653 |
| Type | U / I |
| Files covered | `lex/hosts.py` (new: `public_hosts`, `canonical_url`, `registrable_domain`, `same_site_host`, `same_site_url`, `host_of`, `CurrentHostMiddleware`), `lex/lex_app/settings.py` (`ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `MIDDLEWARE`), `lex/proxy.py` (`PUBLIC_HOSTS`, `_requested_host`, `_external_base_url`, `_callback_url`, `_frontend_origins`), `lex/lex_app/streamlit/Streamlit.py`, `lex/lex_app/reflex/Reflex.py`, `lex/lex_app/streamlit/embed.py` (`_resolve_base_url`), `lex/lex_app/reflex/config.py` (`public_origins`, `cors_allowed_origins`), `scripts/check_custom_domain_live.py` |
| Test file | `lex/test_project/tests/init/test_1bm_custom_domain_hosts.py` |
| Test classes | `TestCluster01bm_PublicHostList` (1.632–1.634), `TestCluster01bm_SameSiteDashboard` (1.635–1.639, 1.648, 1.653), `TestCluster01bm_DjangoAcceptsEveryAttachedHost` (1.640–1.641, 1.647), `TestCluster01bm_StreamlitProxyFollowsItsHost` (1.642–1.644), `TestCluster01bm_ReflexAcceptsEveryAttachedHost` (1.645–1.646), `TestCluster01bm_TheSignInRoundTripFollowsItsHost` (1.649–1.651), `TestCluster01bm_ReflexResolvesARewritableBackend` (1.652) |
| Fixtures | `ATTACHED_ENV` / `PLAIN_ENV` — one instance as the Instance Controller leaves it with and without a customer domain attached; `_Env` (set/remove env vars), `_request` (a Starlette request carrying a real `Host`), `_reimport_proxy_with` (the proxy resolves its hosts at import), `_django_host_settings` (a child process, because `ALLOWED_HOSTS` is resolved while `settings.py` imports), `_FakeKeycloak` (an OIDC discovery document on loopback, so authlib builds a real redirect), `_ingress_headers` |
| Tests landed | **22 pass / 0 fail** (21 pass / 1 skip where reflex is not installed) |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.632 | no custom domain, no change | `public_hosts` returns the canonical host alone for all three roles |
| 1.633 | lenient list parsing | spacing, scheme, case, duplicates and a trailing comma normalise away; canonical first |
| 1.634 | registrable domain | plain, deep and `co.uk` names; a customer domain and the platform's are different sites |
| 1.635 | same-site dashboard | the viewer's own registrable domain wins, for Streamlit and Reflex alike |
| 1.636 | fallback is verbatim | an unmatched viewer gets the canonical URL; `http://localhost:8501` / `:8502` keep scheme and port |
| 1.637 | `CurrentHostMiddleware` | the request's host is the default viewer, and `current_host()` is empty again afterwards |
| 1.638 | `Streamlit.get_html` | `src="https://streamlit.app.customer.com/?embed=true"` |
| 1.639 | `Reflex.get_html` | `src="https://reflex.app.customer.com/?lex_embed=1"` |
| 1.640 | Django host settings | both hosts in `ALLOWED_HOSTS`, both as exact `https://` CSRF origins, middleware installed |
| 1.641 | no widening | with no host list, `ALLOWED_HOSTS` is exactly `[DOMAIN_HOSTED, 127.0.0.1, localhost, POD_IP]` |
| 1.642 | callback follows the host | `_external_base_url` and `_callback_url` name the hostname the request arrived on |
| 1.643 | allow-list, not header trust | `Host: evil.example.net` falls back to the canonical URL; `_requested_host` is `""` |
| 1.644 | renewal origins | both app hosts and both dashboard hosts are trusted; `*` is not |
| 1.645 | Reflex CORS | every attached reflex host as an `https://` origin, canonical first |
| 1.646 | local Reflex | `public_origins()` is empty, so no `cors_allowed_origins` is set at all |
| 1.648 | `lex_view()`'s frame | the app host on the dashboard's own registrable domain; the platform host for an instance with no custom domain; an explicit `REACT_APP_URL` wins; a local run keeps `http://localhost:8000` |
| 1.649 | the sign-in round trip | through `TestClient(proxy.app)` with `X-Forwarded-Host`: `redirect_uri` is `https://<that host>/auth/callback`, for the attached host and the canonical one |
| 1.650 | forged forwarded host | the canonical callback is used; `evil.example.net` appears nowhere in the IdP redirect |
| 1.651 | renewal preflight | 204 + explicit `Allow-Origin` + `Allow-Credentials` from `https://app.customer.com`; 403 from a foreign origin |
| 1.652 | Reflex's own resolution | `lex_config().api_url` and `Endpoint.EVENT.get_url()` are on a host listed in the installed `state.js`'s `SAME_DOMAIN_HOSTNAMES`; `cors_allowed_origins` holds both hostnames |
| 1.653 | malformed dashboard URL | a port outside 0-65535, a negative one and a non-numeric one all degrade to `https://dash.example.com` rather than raising |
| 1.647 | hardened instance | `LEX_CORS_ALLOWED_ORIGINS` keeps the operator's entry and gains both of the instance's own origins; the permissive default stays closed |

**Live check:** `scripts/check_custom_domain_live.py` runs a real Streamlit server behind the real proxy under uvicorn, over loopback sockets, with the `X-Forwarded-*` headers the ingress sets — the layer no test here reaches. 12 checks: Streamlit's own health proxied on both hostnames, the frame-breakout page, and the sign-in redirect. On the base commit three of them fail, and they are the bug in full: the breakout sends the top window to the PLATFORM host's sign-in and the `redirect_uri` is the platform callback, so the browser returns to the attached hostname with no cookie and signs in again.

**Mutation check:** making `_requested_host` return `""` and deriving the renewal origins from `DOMAIN_HOSTED` alone — i.e. the code as it was — fails 1.642, 1.644, 1.649 and 1.651. The same four behaviours were also reproduced against the base commit by serving `lex/proxy.py` with uvicorn and reading the `Location` header: a browser on `streamlit.app.customer.com` was sent to the platform callback, and the renewal preflight from `https://app.customer.com` came back 403.

**Why a regression matters:** every failure here is silent and attributed to something else. A hostname absent from `ALLOWED_HOSTS` makes a correctly-delegated customer domain answer "400 Bad Request"; an OIDC callback built from the canonical host while the user is on another one loops the sign-in forever with every step succeeding; a dashboard framed across registrable domains is third-party and has never worked in Safari. The allow-list in 1.643 is the security edge: the request's host feeds the `redirect_uri`, so reading it straight off the header would let anyone able to set `Host` have Keycloak deliver an authorization code elsewhere.

---

### Batch 1bn — Scheduler bootstrap — the clock in the served backend, code-declared schedules, `run_scheduler` ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.654 – 1.664 |
| Type | U + E |
| Files covered | `lex/scheduling/loop.py`, `lex/scheduling/registry.py` (`lex_job`, `sync_code_jobs`), `lex/scheduling/apps.py`, `lex/scheduling/management/commands/run_scheduler.py`, `lex/lex_app/settings.py` (`LEX_SCHEDULER_*`, `INSTALLED_APPS`), `lex/lex_app/asgi.py`, `lex/utilities/config/generic_app_config.py` (untracked history) |
| Test file | `lex/test_project/tests/init/test_1bn_scheduler_bootstrap.py` |
| Test classes | `TestCluster01bn_SchedulerClock` (U, 1.654–1.657), `TestCluster01bn_CodeDeclaredSchedules` (E, 1.658–1.664) |
| Fixtures | `ScheduledJobTestCase`; jobs declared per test with `lex_job(...)` and removed with `unregister` |
| Tests landed | **11 pass / 0 fail** |
| Status | ✅ Complete (2026-11-10) — scheduled jobs, paired with the other five scheduling batches (8f, 7x, 10ac, 6v, 4z, 1bn) |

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

**Why a regression matters:** Instances with no scheduler, clocks in the wrong processes, declared schedules drifting from the code, or a history table growing on every run.

**Allocation note:** Allocated past the letters and scenario IDs that in-flight branches (feat/ext-*, feat/auth-long-sessions) already hold: the first letter absent from lex-app-v2 and every remote branch, and a range above the highest max_scenario on any branch, so neither side has to renumber on merge. Design: [`docs/superpowers/plans/2026-11-10-scheduled-jobs.md`](../../../../../docs/superpowers/plans/2026-11-10-scheduled-jobs.md).

### Batch 1bq — `lex init` writes migrations for the project only, never into site-packages ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.674 – 1.680 |
| Type | U / I |
| Files covered | `lex/lex_app/management/commands/init.py` (`project_app_label`, `execute_migrations`), `lex/lex_app/settings.py` (`INSTALLED_APPS`, `MIGRATION_MODULES`) |
| Test file | `lex/test_project/tests/init/test_1bq_init_project_only_migrations.py` |
| Test classes | `TestCluster01bq_InitMakesProjectMigrationsOnly` (1.674–1.676), `TestCluster01bq_NoAppDriftsFromItsMigrations` (1.677, 1.679, 1.680), `TestCluster01bq_ApiKeysFitTheirColumns` (1.678) |
| Fixtures | none; 1.677 runs `lex makemigrations --check --dry-run` in a child process, as 1.147 does; 1.678 uses the test database |
| Tests landed | **8 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.674 | no file in site-packages | with a project app installed, `lex init`'s migration step asks makemigrations about that app only; `project_app_label()` is the project folder's app when settings installed it |
| 1.675 | the command line still decides | an app named on `--makemigrations-args` is what makemigrations gets |
| 1.676 | a framework checkout | without a project app, makemigrations runs for every app, as before |
| 1.677 | no app drifts | `lex makemigrations --check --dry-run` for every installed app finds nothing to generate |
| 1.678 | wide enough for a real key | an API key created on the migrated test database is stored with its 145-character id and found again by its key |
| 1.679 | one history, not two | lex overrides none of the api-key fork's migrations (no `MIGRATION_MODULES` entry), and the fork's own `0002` widens `id` and `hashed_key` to 150 under the name `lex init` used to generate |
| 1.680 | the id its migrations made | oauth2_authcodeflow's app config (django-oauth2-codeflow 3.0's own) pins `default_auto_field` to `AutoField`, and `BlacklistedToken`'s id is one |

**Why the api-key widening matters.** Making migrations for the project only would leave new databases
with the fork's 100-character columns if nothing else widened them, and its keys need 145: an 8-character
prefix, a dot, and `"sha512$$"` before a 128-character digest. The widening used to come from the file
`lex init` wrote into site-packages. On its branch this batch shipped it from lex (`lex/lex_app/vendored`,
through `MIGRATION_MODULES`) and pinned oauth2_authcodeflow's `default_auto_field` with an app config of
its own. lex-app-v2 meanwhile moved to exc-djangorestframework-api-key 1.0.1, which ships the same
`0002_alter_apikey_hashed_key_alter_apikey_id`, and to django-oauth2-codeflow 3.0, whose app config pins
`AutoField`; so the merge dropped the vendored package, as its own note asked once the fork shipped the
widening. Keeping the override would have hidden the fork's next migration.

**Mutations (on the branch): four of four fail a test.** Not scoping makemigrations fails 1.674. Scoping
it even when the caller named an app fails 1.675. Dropping the widening fails 1.677 and 1.678, on a fresh
test database: the reused one keeps the widened columns.

**Allocation note:** Allocated as 1av (1.386 – 1.392) on its branch; renumbered on merging lex-app-v2,
where 1av was taken, to the first letter absent from lex-app-v2 and every remote branch, and a range
above the highest `max_scenario` on any branch.


## Batch 1br — lex_view filters and on_filter (1.681-1.689)

- **Type:** U
- **Files covered:** `lex/lex_app/streamlit/embed.py`, `lex/lex_app/streamlit/_lex_view_component/__init__.py`,
  `lex/lex_app/streamlit/_lex_view_component/frontend/filter_sync.js`, `…/frontend/index.html`
- **Test file:** `lex/test_project/tests/init/test_1br_lex_view_filters.py`
- **Test classes:** `TestCluster1ay_LexViewFilters`
- **Fixtures:** none
- **Status:** complete — 12 pass (node-dependent tests skip without node)
- **Final review (1.688-1.689):** every frame load resets what the frame is taken to hold to the
  filters its URL carried (`filter_sync.afterLoad`, run from one persistent load handler), so the
  host's filters are re-posted when they differ; a filters token over 2,000 characters stays out of
  the URL (`url_filters_token`) and is delivered by message only.
- **Native column filters (2026-10-20, spec Amendment 18):** the filter bar is withdrawn, so
  `lex_view` has no `filter_bar` parameter and sends no `filter_bar` URL parameter. 1.683 now pins
  that passing `filter_bar` is a `TypeError`, as for any unknown keyword, before anything renders (it
  pinned `filter_bar=a,b` in the URL); 1.685 lost its two `filter_bar` cases. 14 → 12 tests. See the
  [session note](../../progress/sessions/2026-10-20-native-column-filters.md).

---

### Batch 1bs — `LEX_EMBED_ALLOWED_ORIGINS`: named sites only may embed lex-app and use its filter bridge ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.690 – 1.694 |
| Type | U |
| Files covered | `lex/runtime_config.py` (`parse_embed_allowed_origins`, `_normalise_origin`, `embed_origins_configured`, `frame_ancestors_directive`, `merge_frame_ancestors`), `lex/lex_app/settings.py` (`LEX_EMBED_ALLOWED_ORIGINS`, `LEX_EMBED_ORIGINS_CONFIGURED`), `lex/core/middleware/embed_xframe.py` (`EmbedXFrameOptionsMiddleware.process_response`), `lex/react/views.py` (`serve_react`'s `config.js` rewrite and its own document responses' `_apply_embed_csp`) |
| Test file | `lex/test_project/tests/init/test_1bs_embed_allowed_origins.py` |
| Test classes | `TestCluster01bs_MiddlewareAddsFrameAncestors` (1.690), `TestCluster01bs_EmptyAllowListIsANoOp` (1.691), `TestCluster01bs_ConfigJsEmbedOrigins` (1.692), `TestCluster01bs_ParseEmbedAllowedOrigins` + `TestCluster01bs_SettingReadsEnvVar` (1.693), `TestCluster01bs_SpaDocumentCsp` (1.694) |
| Fixtures | `config_js_build` / `config_js_build_without_placeholder` / `spa_build` (`tmp_path`-based synthetic build dirs, matching the 1ag config.js/caching tests) |
| Tests landed | **38 pass / 0 fail** (9 subtests) |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.690 | CSP added on every exempt path | `embed=true`, the OIDC path, and the `_lex_embed` cookie path each get `Content-Security-Policy: frame-ancestors 'self' <origins>`; a non-exempt response gets none; merging preserves an existing header's other directives and replaces a stale `frame-ancestors` directive instead of duplicating it; **configured but nothing valid** still gets exactly `frame-ancestors 'self'` (fail closed) |
| 1.691 | Unset/empty changes nothing | With `LEX_EMBED_ALLOWED_ORIGINS == []` and `LEX_EMBED_ORIGINS_CONFIGURED == False`, no CSP is added, `X-Frame-Options` is still stripped, and the session/CSRF cookies are still patched to `SameSite=None; Secure` — the pre-existing contract, untouched |
| 1.692 | `config.js` carries the setting | `window.REACT_APP_EMBED_ALLOWED_ORIGINS` is the comma-joined list escaped with `json.dumps` (never breaking out of the JS string literal, even for an adversarial-looking value), `""` when empty, and absent entirely when the build predates the placeholder |
| 1.693 | Parsing, normalisation, and the real setting | A path, a wildcard, an `ftp` scheme, embedded credentials, a query string, a fragment, and plain garbage are each dropped; one WARNING names every dropped entry from a single call; valid origins are lower-cased and de-duplicated; a stray/trailing comma is skipped without logging; `lex.lex_app.settings.LEX_EMBED_ALLOWED_ORIGINS` is confirmed (via a real module reload, not just the helper) to equal `parse_embed_allowed_origins(os.getenv("LEX_EMBED_ALLOWED_ORIGINS"))`. **Security fix round:** an IDN host is accepted as punycode; a bracketed/IPv6-shaped host, the `[v1.x https:]` injection shape, and hosts carrying `;`, a space, a quote, a backslash or `%` are all rejected; `:443`/`:80` normalise away; a lone trailing `/` is accepted; a duplicate revealed by port-normalisation still collapses to one; a wildcard-only value fails closed with a dedicated WARNING naming the "limited to the app itself" outcome; `embed_origins_configured` and `LEX_EMBED_ORIGINS_CONFIGURED` are each proven directly |
| 1.694 | The SPA document itself carries `frame-ancestors` | The SPA fallback (`index.html`, reached by any client-routed path with no matching file) and a literal, non-fallback `.html`/`.htm` file (`embed.html`, case-insensitively) both get `Content-Security-Policy: frame-ancestors 'self' <origins>`; merging into an existing CSP header on that response preserves its other directives; a hashed asset and `config.js` get none; with the setting unset, the SPA fallback gets no added CSP; **configured but nothing valid** still gets exactly `frame-ancestors 'self'` |

**Settings access, corrected from the original note above.** `serve_react`'s two `LEX_EMBED_*`
lookups now read `django.conf.settings` (imported as `django_settings`), the same as the
middleware — not the plain `lex.lex_app.settings` module `settings.repo_name` still uses a few
lines away in the same function. The original note here said these were "three different
patterns" across the file requiring `mock.patch.object` for `serve_react`'s tests specifically;
that was true before this fix round and is not any more — every `LEX_EMBED_*`-related test in this
file now uses `override_settings`. `django.conf.settings._wrapped` and the `lex.lex_app.settings`
module remain two independently-imported objects in this codebase (confirmed empirically, not an
assumption), which is still why `TestCluster01bs_SettingReadsEnvVar` proves the setting's own
derivation by reloading `lex.lex_app.settings` after patching `os.environ` instead of using
`override_settings` there — that class is specifically testing what the module-level assignment in
`lex/lex_app/settings.py` computes, not what a deployment's `django.conf.settings` holds at
request time.

**Follow-up (1.694, same session): the SPA document, not the unregistered middleware, is what
actually makes lex-app frameable.** `serve_react` is decorated `@xframe_options_exempt`, which
bypasses Django's own `XFrameOptionsMiddleware` for every response that view returns — unrelated to
whether `EmbedXFrameOptionsMiddleware` is registered. A `frame-ancestors` restriction therefore has
to sit on `serve_react`'s own document responses to take effect at all, as this repo ships today.
`merge_frame_ancestors` moved out of the middleware module into `lex/runtime_config.py` (next to
`parse_embed_allowed_origins`, the other function this feature's two call sites share) so both the
middleware and `serve_react` merge the directive the same way instead of duplicating the logic.
`serve_react` applies it to exactly two response shapes — the SPA fallback (`index.html`) and any
other real `.html` file it serves (e.g. `embed.html`, a second Vite entry point) — and nowhere else:
hashed assets and `config.js` are not documents and keep behaving exactly as before. The middleware's
own CSP step (1.690/1.691) is unchanged, since it still matters for any deployment that does register
it.

**Known pre-existing gap (not this batch's scope, corrected from the original note above):**
`EmbedXFrameOptionsMiddleware` is not currently listed in `lex_app/settings.py`'s `MIDDLEWARE`, in
this repo or its docs. The original note here said this meant the middleware's CSP step "has no
effect" without saying what, if anything, filled the gap — in fact `serve_react`'s own
`@xframe_options_exempt` makes the SPA document frameable regardless of the middleware's
registration status, which is why 1.694 was added in the same session to put the restriction on
`serve_react` directly. The middleware remains unregistered and untouched beyond that; flagged for
whoever owns turning the embed feature on end to end at the middleware layer too (session cookies,
CSRF, the OIDC round-trip).

**Fix round 2, same session (security review): `urlsplit` alone was not safe to splice into a
header.** Two independent problems, both in `_normalise_origin`:

1. A non-ASCII host (`müller.de`) either produces non-ASCII header bytes (dropping the whole CSP)
   or, worse, a crafted bracketed host with an embedded space — `https://[v1.x https:]` — joins
   into the directive as a second, bare `https:` CSP source token, widening who may frame lex-app
   to *every* https site. `_normalise_origin` now rejects any bracketed host outright, IDNA-encodes
   the rest (`müller.de` → `xn--mller-kva.de`; a `UnicodeError` drops the entry), and checks the
   ASCII result against a strict lowercase hostname grammar — IDNA's nameprep step does not reject
   `;`, a space, a quote, a backslash or `%`, so the grammar check is what actually blocks them.
   Also added: the scheme's default port (`:443`/`:80`) is dropped to match a browser's own
   `location.origin`, and a lone trailing `/` is accepted (any further path is still invalid) —
   both needed so an origin written either way normalises to the same, single CSP entry.
2. `LEX_EMBED_ALLOWED_ORIGINS` set to only invalid entries (a wildcard, say) parsed to `[]`,
   indistinguishable from unset — framing silently went unrestricted the moment every configured
   origin happened to be invalid. A new `LEX_EMBED_ORIGINS_CONFIGURED` setting
   (`embed_origins_configured` in `runtime_config.py`) distinguishes "unset" from "set but nothing
   validated"; the latter now fails closed to `frame-ancestors 'self'` on both the middleware and
   `serve_react`, via a new shared `frame_ancestors_directive(origins)` (empty `origins` → `'self'`
   only). `parse_embed_allowed_origins` logs this case once, separately from the
   "dropping invalid origin(s)" warning, naming it explicitly ("framing is limited to the app
   itself").

Minors from the same review, folded into this batch rather than a separate one: `merge_frame_ancestors`
now matches a directive's name exactly (its first whitespace-separated token) instead of by prefix,
and documents that it does not support a comma-joined multi-policy CSP value;
`test_1_694_existing_csp_on_spa_fallback_keeps_other_directives`'s docstring now says plainly that
the state it mocks (`static_serve` returning a response with a CSP header already on it) cannot
occur through `serve_react`'s own normal flow — nothing runs between `static_serve` and
`_apply_embed_csp` — and that `_apply_embed_csp`'s own docstring records the real consequence: a
deployment enabling Django's native `SECURE_CSP` would have `ContentSecurityPolicyMiddleware` skip
its own header on every SPA document once this setting is configured, since one is already present
by the time that middleware's response phase runs; `serve_react`'s document check is now
case-insensitive and also matches `.htm`; the two `LEX_EMBED_*` lookups in `serve_react` moved from
the plain `lex.lex_app.settings` module to `django.conf.settings` so `override_settings` reaches
them, and every test that previously needed `mock.patch.object` to work around that was rewritten
to use `override_settings`; the middleware's own "why this CSP step exists" comment (previously
backwards about what stops what) and `settings.py`'s comment (previously naming only the
unregistered middleware as the mechanism) were both corrected.

No scenario IDs were added — 1.690 and 1.694 each gained one "configured but all invalid" case, and
1.693 gained cases for every invalid host shape plus the fail-closed warning and
`embed_origins_configured` itself, all under their existing numbers.

**Fix round 3, same session (re-review): one further host-validation gap.** Python's stdlib IDNA2003
codec and a browser's WHATWG/UTS46 (non-transitional) domain-to-ASCII disagree on four code points —
sharp s, final sigma, ZWJ and ZWNJ — each folding or dropping here in a way a browser does not, so
the two sides compute different Punycode for the same typed host (`fußball.de` → `fussball.de` here,
`xn--fuball-cta.de` in a browser). These previously passed with no warning. `_normalise_origin` now
rejects a host containing any of the four outright, before encoding — dropped and named in the
existing WARNING, no round-trip check added (one would reject valid Punycode input). Also:
`_HOSTNAME_RE` now uses `.fullmatch()` with no anchors instead of `.match()` + a trailing `$`, which
tolerates a newline immediately before it (verified: not independently reachable through
`_normalise_origin` today, since `urlsplit` already strips `\n`/`\r`/`\t` from the whole candidate
string before this point — the fix is correct defensive practice regardless of today's reachability).
Test fix: 1.693's `;`-carrying host case also carried a `*`, so the existing wildcard pre-check was
rejecting it before the grammar check ever ran; changed to a host with only the semicolon. One new
test (`test_1_693_idna_divergent_hosts_are_rejected`); 37 → 38. No new scenario IDs.

### Batch 1bt — RFDS in the Reflex dashboards — configuration, Keycloak permissions, chrome, host bridge ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.695 – 1.706 |
| Type | U |
| Files covered | `lex/lex_app/reflex/design.py`, `access.py`, `shell.py`, `host.py`, `app.py` (`create_app`), `config.py` (`lex_config`), `auth.py` (`LexKeycloakAuthState`'s RFDS mixin, `lex_login_page`'s notice), `_js/lex_host.jsx`, `_js/lex_rfds.css` |
| Test file | `lex/test_project/tests/init/test_1bt_reflex_design_system.py` |
| Test classes | `TestCluster01bt_DesignSystemConfig` (1.695–1.698), `TestCluster01bt_Access` (1.699–1.701), `TestCluster01bt_Chrome` (1.702–1.704), `TestCluster01bt_HostBridge` (1.705), `TestCluster01bt_TheCompiledApp` (1.706) |
| Fixtures | `_reflex_compiled.compiled_app()` (one compile per process, shared with 1aq); node for 1.705 (skipped without it) |
| Tests landed | **12 pass / 0 fail** |
| Status | ✅ Complete |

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

### Batch 1bu — Model data in the Reflex dashboards — through lex-app's own API, as the signed-in user ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.707 – 1.716 |
| Type | U (1.711: I) |
| Files covered | `lex/lex_app/reflex/data.py` (`LexApi`, `lex_api`, `api_base_url`, `wire_value`, `lex_rows`, `column_kind`, `visible_fields`, `lex_columns`, `lex_grid_columns`, `filter_params`, `scope_params`, `LexTableState`, `table_state`, `lex_table`, `LexGridState`, `lex_grid`, `LexRecordState`), `lex/lex_app/reflex/__init__.py` |
| Test file | `lex/test_project/tests/init/test_1bu_reflex_model_data.py` |
| Test classes | `TestCluster01bu_TheApi` (1.707–1.709), `TestCluster01bu_WireAndColumns` (1.710, 1.712, 1.713), `TestCluster01bu_RowsFromAQueryset` (1.711), `TestCluster01bu_TablesGridsAndRecords` (1.714–1.716) |
| Fixtures | a recording HTTP client standing in for lex-app's API; two `Group` rows for 1.711 |
| Tests landed | **18 pass / 0 fail** |
| Status | ✅ Complete |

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

### Batch 1bv — lex-app's pages and controls inside Reflex dashboards — one embed contract for both frameworks ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.717 – 1.723 |
| Type | U |
| Files covered | `lex/lex_app/embed/core.py`, `lex/lex_app/embed/widgets.py`, `lex/lex_app/embed/__init__.py`, `lex/lex_app/streamlit/embed.py` (`lex_view` over the shared core), `lex/lex_app/streamlit/widgets/spec.py` (re-export), `lex/lex_app/reflex/embed.py`, `lex/lex_app/reflex/_js/lex_frame.jsx`, `lex/utilities/config/generic_app_config.py` (`_LEX_PACKAGE_EXCLUDED_DIRS`) |
| Test file | `lex/test_project/tests/init/test_1bv_reflex_lex_view_and_widgets.py` |
| Test classes | `TestCluster01bv_OneContract` (1.717), `TestCluster01bv_ReflexLexView` (1.718–1.720), `TestCluster01bv_ReflexWidgets` (1.721–1.722), `TestCluster01bv_TheFrame` (1.723) |
| Fixtures | node for 1.723 (skipped without it), React's hooks stubbed |
| Tests landed | **7 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.717 | Streamlit and Reflex open the same URL | both render `build_lex_view_url`'s URL (Reflex adding the filters token Streamlit's shim adds in the browser); old Streamlit imports are the same objects; discovery never imports `lex_app.embed` |
| 1.718 | Handlers ask for their events and receive them | an `on_create` handler sets only `emit_create` and is wired; `on_event` alone sets every flag; none sets nothing; only lex-app's origin is believed |
| 1.719 | A record named by a state var is joined in the browser | a Var path and an f-string embedding a var become a Var URL with the base, the path and the embed query; filters stay the state var, not frozen into the URL |
| 1.720 | lex-app is framed from the app address beside the dashboards | `REACT_APP_URL`; else the app host on the dashboards' registrable domain; else `http://localhost:8000` |
| 1.721 | Widgets post one validated manifest with runtime records | one `/embed.html?embed=true` frame, version-1 manifest, a Var pk, ids unique per widget, `on_status` wired, the default log dialog unless the page handles logs; empty, duplicate-id and unknown-option specs refused at build |
| 1.722 | A calculation's log opens over the page | `open_log` builds a one-widget log manifest for the run and opens the dialog; an incomplete request changes nothing |
| 1.723 | The frame speaks lex-app's contract and trusts only lex-app | JS filters token equals Python's; the page opens on the framing lex-app origin, never a stranger's; each load posts theme then the missing filters; duplicates, foreign origins, other windows and newer versions ignored; widget host gets manifest and theme on ready; status reaches `on_status` |

### Batch 1bw — A consultant's tooling for Reflex dashboards — lex reflex add, lex reflex check, the reference example ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.724 – 1.727 |
| Type | U |
| Files covered | `lex/lex_app/reflex/scaffold.py` (`render`, `add_block`, `check_paths`, `run_check`), `lex/bin/lex.py` (`lex reflex add`, `lex reflex check`, `_reflex_add`), `lex/lex_app/reflex/examples/_reflex_structure.py` |
| Test file | `lex/test_project/tests/init/test_1bw_reflex_developer_tooling.py` |
| Test classes | `TestCluster01bw_Add` (1.724–1.725), `TestCluster01bw_Check` (1.726), `TestCluster01bw_TheExample` (1.727) |
| Fixtures | a temporary project root with `lex.bin.lex.PROJECT_ROOT_DIR` patched; RFDS's CLI recorded for 1.726; the shared compile for 1.727 |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.724 | `add` writes a page and registers it once | `_dashboards/` package and page; `_reflex_structure.py` created with `main()` and the import once; refused without `--force`; `--no-register` and `object_page` leave the structure alone; bad model, block or route exit non-zero |
| 1.725 | Every template is valid and uses only lex-app's surface | each block parses and imports only names `lex.lex_app.reflex` exports; list and overview are `@lex_page` routes gated on read; object page is a `ui.State` dashboard for `reflex_main`, whose suggested import names the project's package; the overview's database read is behind its `@ui.load`'s `requires=` |
| 1.726 | `check` lints the dashboards and runs the doctor | `lint --strict` over the structure module and the package, then `doctor --app-root`; non-zero when either fails; only the doctor when there is nothing to lint |
| 1.727 | The reference example uses every feature and compiles | imports every feature lex-app gives a dashboard (pages, chrome permissions, tables, grid, lex_view with flows, widgets, the ORM bridge) and writes its handlers with lex.ui (loads, actions, the API as the user, refusals, status); its pages are in the compiled app under one navigation heading; the compile ran conformance in strict CI mode |

### Batch 1bx — Reflex dashboards sign in through lex-app's hand-off - no Reflex Enterprise, no Reflex account ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.728 – 1.735 |
| Type | I (transactional; 1.731 and 1.735 partly U) |
| Files covered | `lex/lex_app/reflex/session.py`, `lex/lex_app/reflex/auth.py` (`current_access_token`, `current_permissions`, `has_permission`, `lex_event`, `LexUser`), `lex/lex_app/reflex/access.py` (marker cleanup), `lex/authentication/dashboards` (reflex audience end to end) |
| Test file | `lex/test_project/tests/init/test_1bx_reflex_sign_in_handoff.py` |
| Test classes | `TestCluster01bx_RoundTrip` (1.728), `_SocketGuard` (1.729), `_Middleware` (1.730), `_Checks` (1.731), `_Token` (1.732), `_Pages` (1.733), `_SignOut` (1.734), `_Exports` (1.735) |
| Fixtures | `lex.lex_app.tests.auth.sign_in`; the real `oidc/handoff` view; a recording ASGI app behind `session.transformer`; `reflex.config.get_config` patched to the two development ports |
| Tests landed | **8 pass / 0 fail** |
| Status | ✅ Complete |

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

### Batch 1by — Reflex dashboards without Reflex Enterprise - nothing imports it, and lex-app's own one-port proxy ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.736 – 1.739 |
| Type | U |
| Files covered | `requirements.txt`, `lex/lex_app/reflex/` (every module's imports), `lex/lex_app/reflex/devproxy.py` (`enabled`, `FrontendProxy`, `install`), `lex/lex_app/reflex/config.py`, `lex/lex_app/reflex/app.py` |
| Test file | `lex/test_project/tests/init/test_1by_reflex_without_enterprise.py` |
| Test classes | `TestCluster01by_NoEnterprise` (1.736), `_Switch` (1.737), `_Http` (1.738), `_WebSocket` (1.739) |
| Fixtures | a child interpreter refusing Reflex Enterprise; `httpx.MockTransport` for the frontend; a `websockets` sync server with the `vite-hmr` subprotocol |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.736 | Nothing imports Reflex Enterprise or requires it | child interpreter refusing reflex_enterprise and rfds.enterprise: config, every lex.lex_app.reflex module and lex.ui import, the config is Reflex's own, no Enterprise module loaded; requirements pin reflex and rfds==1.0.0, no reflex-enterprise |
| 1.737 | The proxy runs only for a one-port development run | REFLEX_USE_SINGLE_PORT set, development, not backend-only -> on; unset, production or backend-only -> off; install registers the lifespan task only when on |
| 1.738 | Pages pass through to the frontend server | method, path, query, body on; Host the upstream's; hop-by-hop dropped; status, headers, body back; gzip decoded without Content-Encoding; a starting frontend retried with the body every time; never answering -> 502 |
| 1.739 | The hot-reload socket passes through with its subprotocol | accepted with vite-hmr; text and bytes both ways unchanged; no frontend -> the socket is refused |

### Batch 1bz — The LEX look for Reflex dashboards - RFDS dressed in lex-app's design tokens ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.740 – 1.744 |
| Type | U |
| Files covered | `lex/lex_app/reflex/theme.py`, `lex/lex_app/reflex/design.py` (`lex_head_components`, `brand_spec`), `lex/lex_app/reflex/config.py` (`default_color_mode`), `lex/lex_app/reflex/_js/lex_rfds.css` |
| Test file | `lex/test_project/tests/init/test_1bz_reflex_lex_look.py` |
| Test classes | `TestCluster01bz_Tokens` (1.740), `_Precedence` (1.741), `_Accent` (1.742), `_Components` (1.743), `_Pages` (1.744) |
| Fixtures | none; 1.741 reads RFDS's generated `rfds.css` from the installed package |
| Tests landed | **5 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.740 | Every colour, type and radius is a lex token | per mode: canvas, surfaces, text, link, lines, teal accent and focus, tag statuses, navy chrome, table header, Inter, radii = the tokens; no hex literal in the module's code; a changed token changes the stylesheet |
| 1.741 | lex values outrank RFDS and reach every Radix element | both mode blocks start at html:root:root (above the brand sheet's :root:root) and cover forced-mode regions, dark last; every re-declared variable the theme sets is forwarded from a per-mode copy; every other one RFDS re-declares reads an accent step the theme sets |
| 1.742 | The accent scale is the LEX teal, not RFDS's adjusted brand | indigo-9 = TEAL 500 both modes; hover, accent text, selection washes, on-solid text and page/panel backgrounds from the tokens; the brand passed to RFDS is the same teal |
| 1.743 | Header, navigation, cards and buttons are lex-app's | navy gradient header with teal glow, no stripe; navy side nav, teal wash + 3 px bar on the current page; 16 px cards with soft elevation; buttons 8 px / 600 / no uppercase / hover lift, none with reduced motion; primary navy gradient + white (light), teal gradient + dark text (dark); soft focus ring, no dashed title outline |
| 1.744 | Pages load Inter and the theme and open in light mode | lex_config default_color_mode light; head links Inter and inlines the theme then the embedded layout; the embedded layout file carries no colours |

### Batch 1ca — A local run lets the dashboards' sign-in and sign-out send the browser back to them ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.745 – 1.745 |
| Type | I |
| Files covered | `lex/lex_app/settings.py` (`_LOCAL_DEV_PORTS`, `_local_dev_origins`, `_cors_allowed_origins`, `_redirect_hosts`), `lex/authentication/middleware.py` (`OidcRedirectGuardMiddleware`, through the views) |
| Test file | `lex/test_project/tests/init/test_1ca_local_dashboard_redirects.py` |
| Test classes | `TestCluster01ca_LocalDashboardRedirects` (1.745) |
| Fixtures | `oauth2_authcodeflow.testing.FakeOP`; the allowlists overridden as settings derives them |
| Tests landed | **1 pass / 0 fail** (6 subtests) |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.745 | A local run trusts the dashboards' dev servers and no more | local: 8501, 8502, 8503 and a moved Reflex port trusted on localhost and 127.0.0.1, total_logout and authenticate redirect back to the dashboard; another loopback port and a foreign site still 400 REDIRECT_NOT_ALLOWED; deployed: no localhost; this local run's real settings carry the dashboards' origins |

### Batch 1cb — lex-app's grids and dashboard pages take the page's width ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.746 – 1.746 |
| Type | U |
| Files covered | `lex/lex_app/reflex/data.py` (`lex_grid`), `lex/lex_app/reflex/dashboards.py` (`dashboard_page`) |
| Test file | `lex/test_project/tests/init/test_1cb_reflex_full_width.py` |
| Test classes | `TestCluster01cb_FullWidth` (1.746) |
| Fixtures | none (`lex_grid(Group)`, `dashboard_page` with no models) |
| Tests landed | **1 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.746 | Grids and dashboards fill the page width | lex_grid's stack stretches its children and RFDS's grid frame stays 100% wide; the stack directly inside the shell's main region stretches, so a project's page, tables and cards take the frame's width |

### Batch 1cc — lex.ui results and thread pools ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.747 – 1.749 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/results.py` (`goto`, `toast`, `download`, `progress`, `Refuse`, `split`, `to_events`), `lex/lex_app/reflex/ui/pools.py` (`size`, `pool`, `run`) |
| Test file | `lex/test_project/tests/init/test_1cc_ui_results_and_pools.py` |
| Test classes | `TestCluster01cc_Results` (1.747–1.748), `TestCluster01cc_Pools` (1.749) |
| Fixtures | none (the test recorder and the pool-size environment variables are patched per test) |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.747 | A handler returns plain values and nothing else | goto, toast and download are results; progress is the progress report, clamped to 0..1; None is nothing; a wrong tone, an empty path, a download of nothing and any other object (a raw Reflex event) are refused with the handler's name |
| 1.748 | Values become browser events and are recorded for tests | an in-app path is Reflex's redirect, another site (a full URL, or //host) a whole-page navigation, the toast RFDS's toast of that tone, the download Reflex's download; with the test recorder on, the values themselves are recorded in order |
| 1.749 | Bodies run on sized pools with the caller's context | functions run off the calling thread on a thread named for their pool, and see the caller's context variables; the sizes come from LEX_UI_ACTION_THREADS and LEX_UI_JOB_THREADS (16 and 8 by default, at least 1); a full pool queues: on a one-thread pool a second call waits its turn and does not fail |

### Batch 1cd — lex.ui guard: requires values, the query block, the acting user ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.750 – 1.752 |
| Type | I |
| Files covered | `lex/lex_app/reflex/ui/guard.py` (`normalise`, `Requirement`, `granted`, `block_queries`, `UnguardedQuery`, `acting_user`) |
| Test file | `lex/test_project/tests/init/test_1cd_ui_guard.py` |
| Test classes | `TestCluster01cd_Guard` (1.750–1.752) |
| Fixtures | `django.test.TestCase`; `auth.Group` as the guarded model; Keycloak grants as plain dictionaries |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.750 | requires= values and the grant check | nothing declared is None; one value or a list is a tuple; ui.read(Group) holds; a record-scoped edit does not open the model; a list needs all; ui.signed_in always holds; a named resource works like a model; an empty list is refused |
| 1.751 | Queries are refused inside the block and work after it | inside block_queries a query raises UnguardedQuery naming the handler and the two ways out (self.api, requires=); after the block queries work again |
| 1.752 | The acting user is set for audit fields | inside acting_user lex-app's operation context carries a request whose user is authenticated and reads as the username (the e-mail when there is none, the user's id when there is neither); it is restored afterwards |

### Batch 1ce — lex.ui working copy: snapshot, restore, draft, merge ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.753 – 1.755 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/workcopy.py` (`snapshot`, `restore`, `reset`, `Draft`, `merge`) |
| Test file | `lex/test_project/tests/init/test_1ce_ui_working_copy.py` |
| Test classes | `TestCluster01ce_WorkingCopy` (1.753–1.755) |
| Fixtures | small Reflex states (`_Parent`, `_Tickets`) and a plain stand-in for a live state; a value whose `!=` returns a list, as array types do |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.753 | A snapshot holds the state's own fields and restores them | the snapshot holds deep copies of the class's own fields only; restore puts every changed field back; reset sets fields to their class defaults except the kept one; a field holding an uncopyable object makes snapshot raise a TypeError naming it |
| 1.754 | A draft reads and writes fields and reaches helpers | fields behave as on the state; a computed value and an underscore helper work on the draft's values; assigning an undeclared field and calling another event handler are refused with a message that says what to do; so is reading an inherited field |
| 1.755 | Merge writes only what the draft changed | the first merge writes progress and rows and leaves the user's note; the draft then sees the user's note; when both changed the same field the job's value wins; a NaN or a value whose != is not a bool is compared safely, not read as changed |

### Batch 1cf — lex.ui context: user, params, grants, the API as the user ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.756 – 1.758 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/context.py` (`Session`, `Invocation`, `current`, `Api`), `lex/lex_app/reflex/session.py` (`access_token_of`), `lex/lex_app/reflex/auth.py` (`permissions_of`) |
| Test file | `lex/test_project/tests/init/test_1cf_ui_context.py` |
| Test classes | `TestCluster01cf_Context` (1.756–1.758) |
| Fixtures | a stand-in session (user, parameters, grants, a token source); `httpx.MockTransport` recording lex-app's API calls |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.756 | User, params and grants are reachable from the body | the user's four names are there; a parameter reads as an attribute or with get(); a missing one is an AttributeError that says so; can() answers from the grants; outside a handler current() says it only works inside one; on_loop refuses the event loop's own thread, and on a timeout it cancels the coroutine so it never completes |
| 1.757 | The API is called as the user, with a fresh token each time | each call carries the token current at that moment as a bearer token; list sends the filters (a list as repeated values), the search on the model's text field and the ordering, and returns plain rows with the total count, trimmed to the fields asked for; get, create, update and delete hit lex-app's routes and return the row |
| 1.758 | A refusal is an API error and a stand-in replaces the API | 403 raises LexApiError with denied true; no token raises 401; with a stand-in, self.api is the stand-in itself |

### Batch 1cg — ui.State and handler status ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.759 – 1.761 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/state.py` (`State`), `lex/lex_app/reflex/ui/runs.py` (`mark_started`, `mark_progress`, `mark_finished`, `running`, `failed`, `progress_of`, the run registry) |
| Test file | `lex/test_project/tests/init/test_1cg_ui_state_and_status.py` |
| Test classes | `TestCluster01cg_State` (1.759–1.761) |
| Fixtures | a project state inheriting `ui.State` (`_Board`); a stand-in status |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.759 | ui.State adds fields and helpers but no event handlers of its own | ui.State is a real Reflex state with the status fields and the visit counter; user, api, params, can, state and tab_id are properties, not event handlers; the project's state inherits the status fields and keeps only its own as its own; those six names are reserved -- a project state declaring a field (with or without a default), a computed var or a method of one of them is refused when the class is defined, with a message naming the state and the name and saying to rename it |
| 1.760 | Status marks follow a run's life | running lists the rows in flight; progress holds the fraction and the message; finishing removes the row and the progress, records the failure message, and a new start clears the previous failure; the registry lets one run per key and argument in, and a cancel request reaches every run of that handler |
| 1.761 | Views read status with running, failed and progress_of | each is a Reflex expression over ui.State's status fields under the handler's key, with a default when nothing was recorded; the per-row form compares the row as text |

### Batch 1ch — @ui.action: plain synchronous handlers and their failures ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.762 – 1.767 |
| Type | I |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`action`, `_drive`, `_classify`, `_detail_text`), `lex/lex_app/reflex/ui/testing.py` |
| Test file | `lex/test_project/tests/init/test_1ch_ui_action.py` |
| Test classes | `TestCluster01ch_Action` (1.762–1.767; transactional, the body runs on another thread with its own connection) |
| Fixtures | `django.test.TransactionTestCase`; `Board`, a `ui.State` with the actions under test; `ui.testing`'s harness and recorder; `auth.Group` rows |
| Tests landed | **7 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.762 | A plain function runs off the loop on the live state | the body ran on an interactive pool thread and saw the user and the parameter; the fields changed and reached the browser; the toast was shown; nothing is running afterwards and no failure is recorded; an async def under @ui.action is refused |
| 1.763 | Running is shown first and each yield flushes | the browser first learns the handler is running, then sees steps=1 before the body has finished, then steps=2; running is cleared at the end; the goto is sent |
| 1.764 | A failure discards what was not shown and hides the detail | the fields are back at what the yield showed; the user gets an error toast with a reference and without the exception's text; the failure message is recorded for the view; the log holds the traceback by default and only the type with LEX_UI_LOG_ERROR_TEXT=false; an uncopyable field, an unresolvable session and a wrong yielded value each end as an unexpected error with nothing left running; a finally in the body runs before the restore. A body that calls another handler of its state (self.reload()) fails the action instead of silently doing nothing: its change is restored, the sibling never ran, and the log names both handlers and says to use an underscore method |
| 1.765 | Refusals and API answers are shown in their own words | a ui.Refuse message is shown as written, as a warning, and its changes are discarded; a 403 is the standard "not permitted" message; a validation error is shown with the API's detail -- lex-app's own refusal body by its detail alone, and a body without one as its fields' name: text pairs, never its code, error or traceback; none is reported as an unexpected error |
| 1.766 | The database is reachable only with requires | without requires= the query is refused and reported as an unexpected error whose log names the handler and the way out; with the grant the count is read; without the grant the body never runs, the user is told they are not permitted, that message is recorded as the failure and nothing is left running |
| 1.767 | The loop stays free and a slow action is called out | the event loop keeps ticking while a body sleeps; a 1.1 s run in development logs a warning that names the handler and says to make it a job; a cancelled body's thread finishes, nothing is left marked running, and a following action on the same tab still runs; a stopped body whose cleanup raises is logged as a warning, not swallowed |

### Batch 1ci — @ui.job: long work on a working copy ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.768 – 1.773 |
| Type | I |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`job`, `_merge`), `lex/lex_app/reflex/ui/runs.py` (cancel, the run registry) |
| Test file | `lex/test_project/tests/init/test_1ci_ui_job.py` |
| Test classes | `TestCluster01ci_Job` (1.768–1.773) |
| Fixtures | `Export` and `Other`, `ui.State` classes with the jobs under test (bodies held at gates the test releases, and a foreground `hold` that keeps the user's lock); `ui.testing`'s harness; `_ui_harness_aids.py` (a state manager that, like Redis, does not store a block that raised; the lock's holder and waiters) |
| Tests landed | **9 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.768 | The user keeps working and their changes survive | the user's event returns at once; the job saw the old note until its next yield and the new one after it; at the end the job's fields and the user's note both stand; another state the job changed through self.state() is merged too; the toast is shown; the browser got progress at each yield |
| 1.769 | The job wins when both change the same field | a job that sets status and a user who sets it meanwhile: the job's value stands |
| 1.770 | One run at a time per tab and set of arguments | for "a" sent three times rapidly the job ran once and the repeats were ignored; "b" ran beside it; a later "a" after it finished ran again. A call with a different second argument runs beside the first (only the exact same arguments are a repeat) and the view still sees each run under its first argument; on a full one-thread job pool a second job waits its turn instead of failing |
| 1.771 | Cancel takes effect at the next yield | the job stops within a few steps, its finally block runs and it is no longer running; what the stopped body changed in its cleanup is never merged; ui.cancel(handler) is the event for a Cancel button. A job whose task is cancelled while its wind-up waits for the user's lock is still wound up: not left running, its failure recorded, its claim released |
| 1.772 | Stop on leave ends the job when the page changes | a job with stop_on_leave=True stops at its next yield when the user opens another page, and its cleanup runs |
| 1.773 | A failing job keeps what was merged and reports | what was merged at the yield stays, the later change is discarded, an error toast is shown, the failure message is readable with ui.failed, and it is no longer running. A job whose requires= is not met (under a store like Redis) never runs: the user is told they are not permitted, the message is recorded, the warning names the handler and the user's id, nothing is left running |

### Batch 1cj — @ui.load: page loads, the opener, the error page ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.774 – 1.778 |
| Type | I |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`load`, `page_loads`, `register_page`, `page_of`, `load_id`, `_return_path`), `lex/lex_app/reflex/ui/state.py` (`ui_open`, `error_page`, `check_route`, `check_app_routes`), `lex/lex_app/reflex/ui/testing.py` (`open_tab`, `navigate`, `mount`), `lex/lex_app/reflex/shell.py` (`lex_page`), `lex/lex_app/reflex/app.py` (`create_app`) |
| Test file | `lex/test_project/tests/init/test_1cj_ui_load.py` |
| Test classes | `TestCluster01cj_Load` (1.774–1.778) |
| Fixtures | `Page`, `Twin` (two same-named states in different modules, one in `_ui_load_twin.py`) and `Dash` as the states under test, their bodies held at gates the test releases (no fixed waits: the test awaits the events' futures); `ui.testing`'s harness, tab and mount helpers; `_ui_harness_aids.py` (a state manager that, like Redis, does not store a block that raised; the lock's holder and waiters); a child interpreter for the create_app import-order check |
| Tests landed | **12 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.774 | A load resets the state, then fills it -- once per visit | the rows were emptied before the body ran, then filled from this visit's parameter; the kept field was not reset; the browser saw the empty rows first; within one visit the optional load does not reset what the required one filled, and the next visit's first load clears it. A dashboard's load started on mount lands after the opener (and after a navigation from another page), resets the state at every start, and leaves nothing running |
| 1.775 | The opener starts required loads, then optional ones | the on_load list is split, keeping handlers and leaving a plain Reflex handler in place; the opener takes only the route, checks the permission the page was registered with, starts a new visit, then the required load, then the optional one; a user lacking the permission or an unknown route starts nothing; each same-named twin page starts its own state's load. A load started on mount starts no optional load and leaves the opener's required load pending |
| 1.776 | Stale results are discarded | a result that arrives after the user opened another page is not written; a cancelled required load is not running, stays pending and starts no optional load. A load started on mount is dropped only when a newer run of itself starts (older finishing last or first, same argument overlapping); the newer run keeps its process record; a run whose browser moved on still fills its own state. A load whose task is cancelled while its wind-up waits for the user's lock is still wound up and not left running |
| 1.777 | A failed required load shows the error page, an optional one its region | a required failure records a reference and the page to retry (its query string kept, never the error page), sends the browser to the error page without the exception's text, ends the visit so a second failure changes nothing, and does nothing once the browser has moved on; an optional failure sends nobody anywhere and leaves its message for ui.failed. A dashboard's load fails in place: no redirect, no recorded error, the visit not ended, the message with a reference left for ui.failed; an earlier page's recorded error survives the next opener. "Try again" only ever returns to a path of this site (one leading slash, no backslash), else to /. A load the user may not run, under a store like Redis, never runs: the refusal is in ui.failed, the warning names the handler and the user's id, nothing is left running |
| 1.778 | lex_page adds the opener and the error page exists | a page's on_load is the access load, any plain handler, then the opener carrying only the route; the error page shows the message and a way to try again; create_app loads rfds.toast before it adds a page, so it is never first imported in the middle of an event; lex_page refuses a route whose dynamic argument is named like a ui.State helper, and a load declared with arguments; create_app, once the project's pages are declared, refuses any page route with such an argument |

### Batch 1ck — lex.ui clears runs whose process is gone ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.779 – 1.780 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/runs.py` (`sweep`, `mark_finished`, `alive`, `heartbeat`), `lex/lex_app/reflex/ui/state.py` (`ui_open`) |
| Test file | `lex/test_project/tests/init/test_1ck_ui_stale_runs.py` |
| Test classes | `TestCluster01ck_StaleRuns` (1.779–1.780) |
| Fixtures | `_FakeRedis`, a stand-in that can error, hang or fail a set; the process record patched per test |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.779 | A sweep clears runs of a process that is gone | the dead process's run is cleared with its progress; this process's run stays; a process another worker reports alive keeps its run; an argument containing "|" is cleared completely; a dead process is asked about once however many runs it had; two runs under one key and argument keep their process record until the last finishes, and a sweep clears them all; a liveness check that hangs ends the sweep within its budget and leaves the marks; opening a page sweeps |
| 1.780 | Liveness is local without Redis and a heartbeat with it | without Redis only this process is alive; with Redis a process is alive while its heartbeat key exists, and the heartbeat writes this process's key with an expiry; a Redis that errors, hangs or cannot be built leaves a process counted alive; a failed beat does not end the heartbeat; ending it deletes the key and closes the one client; a forked child gets its own id |

### Batch 1cl — @ui.custom and the lex.ui findings of lex reflex check ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.781 – 1.782 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`custom`), `lex/lex_app/reflex/ui/checks.py`, `lex/lex_app/reflex/scaffold.py` (`run_check`) |
| Test file | `lex/test_project/tests/init/test_1cl_ui_custom_and_check.py` |
| Test classes | `TestCluster01cl_CustomAndCheck` (1.781–1.782) |
| Fixtures | a temporary project file with a `ui.State`, a raw `@rx.event`, a `@ui.custom`, `requires=ui.signed_in`, guarded and unguarded manager use, and a plain `rx.State`; files with undecorated public methods and non-handlers, import aliases, a ui state inherited across files, a file that does not parse, reserved field and method names and calls to sibling handlers (own and inherited); a project with only warnings and notes for `run_check` |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.781 | ui.custom is a marked Reflex handler | an async handler under @ui.custom on a ui.State is an ordinary Reflex event handler -- async allowed, background on request -- that carries the custom mark |
| 1.782 | The check fails on unmarked raw handlers and lists the rest | the raw handler is an error; the custom handler and the signed_in requirement are notes; the unguarded manager is a warning; the guarded one and the plain state raise nothing; the report returns 1, and run_check returns non-zero even when RFDS's own checks pass. Undecorated public methods of a ui.State are errors (helpers, properties, static and class methods and computed vars are not); handlers are recognised through import aliases; a state inheriting a ui state from another file is checked; a file that cannot be analysed is one error naming it; a field, computed var or method named like a body helper (user, api, params, can, state) is an error; self.<handler>() of the state's own or an inherited handler, from any method, is an error that says to use an underscore method; run_check returns 0 when only warnings and notes are found |

### Batch 1cm — The lex.ui namespace; templates and the reference example on the layer ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.783 – 1.785 |
| Type | U |
| Files covered | `lex/ui.py`, `lex/lex_app/reflex/scaffold.py` (the templates), `lex/lex_app/reflex/examples/_reflex_structure.py` |
| Test file | `lex/test_project/tests/init/test_1cm_ui_namespace_and_examples.py` |
| Test classes | `TestCluster01cm_Namespace` (1.783–1.785) |
| Fixtures | the three templates rendered into a temporary directory; the example's states run through `ui.testing` with `auth.Group` / `Permission` grants |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.783 | from lex import ui has every name | each public name is the implementation's own object, ui.ApiError is lex-app's API error, and ui.testing is the test helper module; nothing else is public beside the page names and the table and adoption names, which batches 1cu, 1cv and 1cy cover |
| 1.784 | The scaffold templates are written on the layer | none contains async, await, run_orm or lex_api (as a name or an attribute); every state with handlers is a ui.State; the object page and the overview use ui.State with @ui.load; neither the lex.ui check nor RFDS's strict lint reports an error or a warning on any of them; the object page shows its load's failure, else the loaded record, else a spinner; its load, started on mount, reports a refusal in place (in ui.failed, no redirect) |
| 1.785 | The reference example is written on the layer | outside RFDS's own async export hook it contains no async, await, run_orm or lex_api; every state with handlers is a ui.State; the lex.ui check reports no error and neither check a warning; the overview's load, started on mount, reports its refusal in place on `/` (in ui.failed, no redirect), with the export menu offered only while the load has not failed; a viewer who may not read the featured model is refused by the load (no redirect) and by the export; a viewer who may read some models sees the same counts on screen and in the export, only for those models; the record dashboard reads the model `?model=` names, refuses a missing or unknown one -- in ui.failed, with no redirect -- and shows failure, else the record, else a spinner; the edit page is a form submitted to one action, with no per-keystroke handler, and `save` writes the submitted values |

### Batch 1cn — lex.ui: a load says when it has finished; the page registry decides who owns the error page ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.786 – 1.787 |
| Type | I |
| Files covered | `lex/lex_app/reflex/ui/runs.py` (loaded), `ui/state.py` (ui_loaded, ui_open), `ui/handlers.py` (load) |
| Test file | `lex/test_project/tests/init/test_1cn_ui_loaded.py` |
| Test classes | `TestCluster01cn_Loaded` (1.786–1.787) |
| Fixtures | a small page state with two loads, one registered as required and one as optional, driven through `ui.testing` |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.786 | A load says when it has finished | ui.loaded(handler) is a view value that is false until the load has finished and true afterwards; opening the page again puts it back to false before the load runs, so a revisit shows the skeleton and not the last visit's content |
| 1.787 | Where a load is registered decides whether it owns the error page | a section's load that refuses puts its message in ui_failed and is not marked loaded, and neither the error page nor a redirect follows: the page stays, the section reports in place |

### Batch 1co — lex.ui pages: parts, translated sentences, text / fact / status / message ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.788 – 1.790, 1.1124 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/parts.py`, `ui/pages/vocab.py` (text, fact, status, message); `ui/pages/vocab.py` (`facts`, `FACT_WIDTH`), `ui/pages/kinds.py` (`_stacked`, the record header) (1.1124) |
| Test file | `lex/test_project/tests/init/test_1co_ui_page_parts.py` |
| Test classes | `TestCluster01co_PageParts` (1.788–1.790, 1.1124) |
| Fixtures | parts built on a stand-in page and slot, with a state value and RFDS's translation and formatters |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.788 | The sentence is the message | each sentence reaches RFDS's translation as both the id and the English default, with its values; a state value is shown as it is, untranslated; a tone outside the five is refused when the part is declared |
| 1.789 | A value says what it is and who sees it | each kind goes through RFDS's own formatter for it; a whole number is shown without decimals and any other with two; money takes a currency; an unknown kind, and a currency without kind="money", are refused when the fact is declared. visible= takes a permission (RFDS's check, with the string a page's requires= gives), a list of them (all must hold), ui.signed_in (always shown), or a state value; anything else, and an empty list, is refused with what to write. No component of the vocabulary takes a styling argument |
| 1.790 | A slot names what it refuses and what to write | the error names the page and the slot, says what it got, and says what to write instead; a single part and a list are both accepted; nothing gives an empty list |
| 1.1124 | Facts side by side never run into each other | each fact is its own RFDS key-value list; a run of facts (a section's, a record page's) is RFDS's grid of tiles at least `size.panel.sm` wide, wrapping onto the next line, never RFDS's screen-sized columns where "USD 600,000,000.00" ran into the next label; a fact shown by state hides its whole tile |

### Batch 1cp — lex.ui pages: links by page function; ui.link and ui.button ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.791 – 1.793 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/links.py`, `ui/pages/vocab.py` (link, button, menu_entry) |
| Test file | `lex/test_project/tests/init/test_1cp_ui_page_links.py` |
| Test classes | `TestCluster01cp_PageLinks` (1.791–1.793) |
| Fixtures | two stand-in pages, one with a route argument and a declared query parameter |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.791 | An address is built from the page and its parameters | fixed values give a plain address; state values give an expression that joins them into it (a number is turned into text); a missing or unknown parameter is an error naming the linking page, the target page, its route and what it takes; a function that is not a page is refused with what to pass instead; a table's row link is the route with its one argument replaced by the row's key |
| 1.792 | A link leads to a page, a record or an outside site | to= stays in the app; record= opens lex-app's own page of that record; href= takes only a full outside address and opens it as external; exactly one of the three is required; among actions the same link is drawn as a button |
| 1.793 | A button runs a handler or opens a page | a handler button calls the handler on click; a to= button goes to the page's address; both or neither is refused; tone="danger" gives RFDS's danger intent; the first action of a page is the primary one; a menu entry carries the translated sentence and the same click |

### Batch 1cq — lex.ui pages: sections with their own loading and failure; each, switch, custom_block ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.794 – 1.796, 1.1125 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/kinds.py` (section, states), `ui/pages/vocab.py` (each, switch, custom_block); `ui/pages/kinds.py` (`_stacked`, `_INLINE`) (1.1125) |
| Test file | `lex/test_project/tests/init/test_1cq_ui_page_sections.py` |
| Test classes | `TestCluster01cq_PageSections` (1.794–1.796, 1.1125) |
| Fixtures | sections, each, switch and custom_block built on a stand-in page and dashboard with a state value |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.794 | A section with a load shows its skeleton, then its content or its failure | without a load the section is its content; with one, the content is shown only once ui.loaded says so, before that the failure message when there is one, else a skeleton (a table's, when the section is one table); on a page nothing is mounted (the opener starts the load); on a dashboard the load starts when the section mounts; a section's title is a sentence and comes first. Facts that follow one another form one run, each in a key-value list (1.1124); a section inside a section, and empty= without a table, are refused |
| 1.795 | each repeats and switch chooses | each item is rendered through the part the function returns; a function that returns a raw component is refused with what to return; switch shows the case matching the value and nothing otherwise; a case that is not a lex component is refused |
| 1.796 | Anything else goes through the marked way out | directly a raw component is refused, with the page, the slot and what to write; through ui.custom_block with a reason it is accepted and built as it is, and an error names it by its public name; without a reason, or with something that is not a component, custom_block is refused. A section hands its empty= sentence to a copy of its table, never to the author's part |
| 1.1125 | Buttons and badges keep their own width | buttons and badges that follow one another sit in one RFDS cluster, each as wide as its words, never stretched by the stack (a job's Start button, a status badge); a part between them starts a new row; a button shown by state keeps its row; a record page's badge is in a cluster |

### Batch 1cr — lex.ui pages: ui.table over a model; rows that open a page ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.797 – 1.798 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/tables.py` (table, column), `lex/lex_app/reflex/data.py` |
| Test file | `lex/test_project/tests/init/test_1cr_ui_page_tables.py` |
| Test classes | `TestCluster01cr_PageTables` (1.797–1.798) |
| Fixtures | a throwaway model and two stand-in pages, one with exactly one route argument |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.797 | ui.table(Model) is the server-paged table | it is RFDS's data table over lex-app's paged table state for that model, showing the named columns under the model's own field labels; something that is neither a model nor a @ui.rows handler is refused with what to pass |
| 1.798 | Rows open a page, an empty table says so, a column can be relabelled | each row links to the page's address with the row's key in place of the page's argument; the empty sentence is translated and shown by RFDS's empty state; the column carries the given label; open= a page without exactly one argument is refused |

### Batch 1cs — lex.ui pages: the record and list kinds ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.799 – 1.802, 1.1127 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/kinds.py` (record, list_, Kind); `ui/pages/tables.py` (`_caption`, `_caption_unseen`), `ui/pages/parts.py` (`Build.headed`) (1.1127) |
| Test file | `lex/test_project/tests/init/test_1cs_ui_page_kinds.py` |
| Test classes | `TestCluster01cs_PageKinds` (1.799–1.802, 1.1127) |
| Fixtures | record and list pages built on stand-in pages with a state, a load and sections |
| Tests landed | **5 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.799 | A record page places status, facts and sections and waits for its load | it is RFDS's object page: the title in the page header, the status and the facts in the header area, each section under its translated heading; the whole page sits behind the load's loaded check, with a skeleton and the failure in place before it; the kind reports its page load and its sections' loads separately; tabs=True with two sections uses RFDS's tab navigation |
| 1.800 | A record page refuses what does not belong | each is a PageError naming the page and the slot and saying what to write -- also two sections with one title, a section hidden by a state value, a blank title, a title that is not words, two badges, and an action called Save (one fact or one section given without brackets is a list of one); a limit of RFDS's own (five tables on one page) names the page and quotes RFDS's sentence |
| 1.801 | Actions are placed as the page header places them | the first action is the primary button -- unless it is dangerous, which is never primary; exactly one further action is a button; two or more further actions are entries of the "More actions" menu, with their translated sentences and their tone; a primary action with visible= stays primary; the author's part is not changed; something that is not a button or a link is refused |
| 1.802 | A list page is a title, a table and its actions | it is RFDS's list report with the translated title, the table and the primary action; a table slot holding anything but a ui.table is refused |
| 1.1127 | A table's title shows once | the list page's own title (not its function's name) and a section's title caption its table; under a heading that already shows them (list page, record page section, a section with its heading) RFDS's caption and the narrow view's caption are `rfds-sr-only`; a section drawn without a heading shows its title as the caption |

### Batch 1ct — lex.ui pages: @ui.page, @ui.dashboard, registration once the module is loaded ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.803 – 1.805 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/declare.py` (page, dashboard, finalize), `lex/lex_app/reflex/app.py` (create_app) |
| Test file | `lex/test_project/tests/init/test_1ct_ui_page_declare.py` |
| Test classes | `TestCluster01ct_PageDeclare` (1.803–1.805) |
| Fixtures | stand-in pages declared in a scratch registry, the navigation and RFDS's page registry saved and restored |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.803 | A page is declared without being called and may link forward | decorating calls neither function and returns it unchanged, with what a link needs (route, its arguments, its declared query parameters); registration builds each page in lex-app's chrome under its route, with the permission from requires= as RFDS's permission string and the opener last in its load events. A route that does not start with "/", a requires= that is not one permission, a params= given as one string, and a second function at a route are refused when the page is declared |
| 1.804 | Registration hands over the navigation entry and the loads | the navigation entry carries the kind's title; the kind's load is registered as the page's required load and the section's load as an optional one; registering twice adds nothing; a navigation page without a fixed title, a load= that is not a @ui.load handler, one load given twice, a page function that raises, a component refusing its arguments, something that is not a section in sections=, a function without return, and a function that does not return a kind, are each refused with the page named |
| 1.805 | A dashboard starts its loads on mount and create_app registers the pages | the dashboard returns the built page, a component, whose load starts when it mounts (a dashboard has no opener); it is not a link target; on a model it sits under @classmethod and receives the model; two of its loads on one state are refused, since each clears its state as it starts; create_app loads the project's module, then registers the declared pages, before it adds the home page |

### Batch 1cu — lex.ui pages: the namespace; a list and a record page end to end ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.806 – 1.807 |
| Type | I |
| Files covered | `lex/ui.py`, `lex/lex_app/reflex/ui/pages/` |
| Test file | `lex/test_project/tests/init/test_1cu_ui_pages_namespace.py` |
| Test classes | `TestCluster01cu_PagesNamespace` (1.806–1.807) |
| Fixtures | a throwaway model; a list page and a record page registered and opened through `ui.testing` by a user with the grant |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.806 | One import gives the page kinds and the vocabulary | each name exists and is listed in __all__ -- except ui.list, the page kind, which a star import must not put in place of Python's list; no component or kind takes a styling argument |
| 1.807 | A list and a record page build, register and load | both build without one raw component in the page functions; the list links its rows to the record page; opening the record page runs the page load and then the section's load, both end loaded, and the state holds what they read |

### Batch 1cv — lex.ui tables: @ui.rows, a handler that returns a table's rows; ui.address; ui.refresh ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.808 – 1.811 |
| Type | I |
| Files covered | `lex/lex_app/reflex/ui/rows.py`, `ui/pages/links.py` (address), `ui/results.py` (refresh), `ui/testing.py` (rows) |
| Test file | `lex/test_project/tests/init/test_1cv_ui_rows_handler.py` |
| Test classes | `TestCluster01cv_RowsHandler` (1.808–1.811) |
| Fixtures | rows handlers on a throwaway state, read through `ui.testing.rows` as a user with and without a grant |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.808 | A rows handler is a plain function that tables read | a plain function with no argument, or with `search` alone, is a rows handler; a generator, an async function and any other argument are refused with what to write; the browser cannot send it as an event; `lex reflex check` accepts it |
| 1.809 | Rows are read as the user on a read only copy | the rows carry the user and the field; lex-app searches and filters a handler without `search`, and a handler with `search` gets the text; writing a field fails the read and leaves the field as it was; a dict is refused with what to return; a missing permission refuses the read (a PermissionError in a test); given the table, the rows come back as its browser gets them |
| 1.810 | An address is built in python from a page | the argument and the query value are encoded into the page's route; an empty key gives no address; a value the page does not take, a missing argument, and something that is not a page are refused |
| 1.811 | Refresh names rows handlers and becomes their tables events | the result is accepted beside ui.toast; it becomes the event that makes that table read again, and is itself that list of events for a raw Reflex handler; something that is not a rows handler is refused |

### Batch 1cw — lex.ui tables: a table over a @ui.rows handler, end to end ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.812 – 1.817 |
| Type | I |
| Files covered | `lex/lex_app/reflex/ui/pages/rows_table.py`, `ui/pages/tables.py` (the rows table), `ui/handlers.py` (reading again), `ui/state.py` (`ui_open`) |
| Test file | `lex/test_project/tests/init/test_1cw_ui_rows_table.py` |
| Test classes | `TestCluster01cw_RowsTable` (1.812–1.817) |
| Fixtures | rows tables built on a record page and a list page, driven through Reflex's own event processor with `ui.testing.Harness` |
| Tests landed | **6 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.812 | The browser gets one page of the fields the table uses | its state holds the rows with only the columns' fields, the currency field, the key and the link field; the e-mail address stays on the server; the plain string is no link; the table's state is reachable for later reads |
| 1.813 | Search filters and sort run on the server | a search finds a row by its tag; each filter keeps the matching rows; the filter choices are the column's values after "All"; the first sort of a money column is high to low; clearing the filters clears the dropdowns; a filter the browser sends on a field the table does not show is refused |
| 1.814 | Totals per currency and export of what is shown | there is one totals row per currency over all matching rows; the export has the columns' labels and each amount's currency, the matching rows only, and tags joined; each exported column keeps its own cell type |
| 1.815 | A handler of the state or ui refresh makes the table read again | after each the table shows the new rows without being asked; a table that is not on screen does not read |
| 1.816 | Opening the page again and a list pages search in the address | the opener tells the page's table to read its first page again (not a table that appears only after a load, which reads when it appears); the list page's table starts with the address's search, and typing a search writes it back |
| 1.817 | A broken rows handler breaks only its table | a refusal shows its own words in the table; a failure shows a message with a reference and never its detail; a filter of more than 50 values is the table's error too (the advice to search goes to the log, with the reference) |

### Batch 1cx — lex.ui tables: what a column and a table refuse; a model table narrowed with where= ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.818 – 1.820 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/tables.py` (column, table, the checks, the model table), `lex/lex_app/reflex/data.py` (the filter's choice) |
| Test file | `lex/test_project/tests/init/test_1cx_ui_table_checks.py` |
| Test classes | `TestCluster01cx_TableChecks` (1.818–1.820) |
| Fixtures | a throwaway state with a rows handler; Django's Group and User models |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.818 | A column says what it is and is checked when declared | each kind is accepted; a currency code and a currency field are told apart; tones go with status only; show= and kind= are not given together; a link field must be a field name; a wrong kind names the kinds |
| 1.819 | A table declared wrongly names the page the slot and what to write | each is a PageError naming the page and the slot, saying what it got and what to write |
| 1.820 | A model table is narrowed with where and searched through the api | the table's state receives the where= values when it appears (a state value included); the toolbar has a search box; a filter offers the field's choices after "All"; two tables narrowed differently never share a state; a column keeps its field's kind; the field a row button reads reaches the browser; building the same table twice finds one state class; its state takes only its where= keys and its own filters, while lex_table's own state still filters on any field; search covers a shown text column only |

### Batch 1cy — lex.ui adoption: a lex.ui part inside a raw page; the user's permissions in a body ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.821 – 1.822, 1.1128 |
| Type | I |
| Files covered | `lex/lex_app/reflex/ui/pages/declare.py` (embed), `lex/lex_app/reflex/ui/context.py` (`User.permissions`); `ui/pages/tables.py` (`_handler_words`) (1.1128) |
| Test file | `lex/test_project/tests/init/test_1cy_ui_adoption.py` |
| Test classes | `TestCluster01cy_Adoption` (1.821–1.822, 1.1128) |
| Fixtures | a throwaway state with a rows handler and an action, run through `ui.testing` with two grants |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.821 | A lex ui table sits inside a raw page | the table is RFDS's data table over its generated state, inside the raw page; a whole page kind and something that is not a lex.ui part are refused with what to write; a mistake in the embedded part names it by the name given |
| 1.822 | A handler body reads the users permission list | both see the user's Keycloak permissions as Keycloak lists them; outside a handler body reading them is refused |
| 1.1128 | An embedded table given no name shows no made-up caption | `ui.embed` without `name=`: no caption shown (never "Embedded"), named for a screen reader by its rows ("Adoption items", "Portfolio holdings"); a name given is shown; an embedded section's title is its table's caption, shown |

### Batch 1cz — lex.ui tables: a table that leaves the screen keeps none of its rows ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.823 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/rows_table.py` (`close`) |
| Test file | `lex/test_project/tests/init/test_1cz_ui_table_close.py` |
| Test classes | `TestCluster01cz_TableClose` (1.823) |
| Fixtures | the people table of batch 1cw, through `ui.testing.Harness` |
| Tests landed | **1 pass / 0 fail** |
| Status | ✅ Complete |

Found while moving the reviewed customer project's tables to lex.ui: `close` only marked the table hidden, so its last
page stayed in the tab's state. 1.815's hidden table now holds no row either.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.823 | A table that leaves the screen keeps none of its rows | once it has left, its state holds no row, no count, no totals and no filter choice; when it appears again it reads its rows afresh |

### Batch 1da — lex.ui links: a raw Reflex page as somewhere a link may lead ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.824 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/links.py` (`reflex_page`), `lex/ui.py` |
| Test file | `lex/test_project/tests/init/test_1da_ui_reflex_page.py` |
| Test classes | `TestCluster01da_ReflexPage` (1.824) |
| Fixtures | the rows handler of batch 1cw; two raw pages declared with `ui.reflex_page` |
| Tests landed | **1 pass / 0 fail** |
| Status | ✅ Complete |

Found while moving the reviewed customer project's tables to lex.ui: its pages are raw Reflex, and a converted table
could only link to `@ui.page` functions, so its rows lost their links. 1.783's namespace gains `reflex_page`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.824 | A raw Reflex page is somewhere a link may lead | the address is the route with its value encoded as one piece, and is the kind of address a table follows; the table's rows link by their key; the link and the button lead there; a missing or unknown value, and a route that is no route, are refused with what to write; an app without a declared page does not start, naming the route |

### Batch 1db — lex.ui's part of lex-app's app, and every page in lex-app's chrome ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.825 – 1.826, 1.1123 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/declare.py` (`install`), `lex/lex_app/reflex/app.py`, `lex/ui.py` |
| Test file | `lex/test_project/tests/init/test_1db_ui_install.py` |
| Test classes | `TestCluster01db_Install` (1.825–1.826, 1.1123) |
| Fixtures | `rx.page` and the app's `add_page` recorded |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

First built as a project-frame hook (`ui.chrome`, a public `ui.install`) for the reviewed customer project, then
withdrawn after an independent review (design note `2026-11-24-reflex-ui-project-chrome-design.md`); what stays is
`create_app`'s one internal step. 1.778 and 1.805 read `create_app`'s call of it.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.825 | Create app hands lex ui its pages in one step | the declared page is registered once; the error page is added after the user's grants; the jobs' clock is registered once; the routes are checked after the pages; create_app runs the step, and lex.ui offers no app or chrome hook |
| 1.826 | Every page is in lex apps chrome after the grants | a page and the error page are in lex-app's chrome; the page's load events are the grants, then the opener - nothing of the project's between them |
| 1.1123 | A page function runs once per start | after lex-app takes the declared pages, the first compile gets the build checked at the start (one run, in lex-app's chrome); a later compile runs the function again |

### Batch 1dc — lex.ui handlers declared on a state mixin are each state's own ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.827 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`own_handlers`), `lex/lex_app/reflex/ui/state.py`, `lex/lex_app/reflex/ui/rows.py` |
| Test file | `lex/test_project/tests/init/test_1dc_ui_mixin_handlers.py` |
| Test classes | `TestCluster01dc_MixinHandlers` (1.827) |
| Fixtures | a mixin with a job and an action, two states using it; `ui.testing.Harness` |
| Tests landed | **1 pass / 0 fail** |
| Status | ✅ Complete |

Found while moving the reviewed customer project's handlers to lex.ui: an export shared by every section of a page
showed every section busy while one exported, and ignored a second section's export as a repeat.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.827 | A handler from a mixin is each states own | each state keeps the handler under its own name, so a view of one state's running export does not show the other's; the second export runs too instead of being ignored as a repeat; a handler written on the state itself keeps its name |

### Batch 1dd — lex.ui tables: a date column is filtered by a range of days ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.828 | A date column is filtered by a range of days | the kind column has a dropdown and the date column a date-range picker; a month keeps its first to last day (a datetime on the last evening included, an undated row never); an open start or end; the range and the dropdown together; clearing empties the picker; a range for a field that is no date filter and a date that is not a day change nothing |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/tables.py` (the toolbar, filters by column kind), `lex/lex_app/reflex/ui/pages/rows_table.py` (`set_dates`, matching) |
| Test file | `lex/test_project/tests/init/test_1dd_ui_table_filters.py` |
| Test classes | `TestCluster01dd_TableFilters` (1.828) |
| Fixtures | a rows handler with dates of every shape; `ui.testing.Harness` |
| Tests landed | **1 pass / 0 fail** |
| Status | ✅ Complete |

First built as `ui.filter(kind="dates" | "text")`; after an independent review the filter's control follows the
column's kind (no new name), and the "contains" filter was dropped: `search=True` already does it.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.828 | A date column is filtered by a range of days | the kind column has a dropdown and the date column a date-range picker; a month keeps its first to last day (a datetime on the last evening included, an undated row never); an open start or end; the range and the dropdown together; clearing empties the picker; a range for a field that is no date filter and a date that is not a day change nothing |

### Batch 1de — lex.ui handlers may hand on to another state's handler ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.829 | A handler hands on to another states handler | the other state's handlers are results like the toast, in the order written, and reach the browser as they are; a browser script and a redirect are handed on as they are (2026-11-30, family F, F-4); a plain object is refused with the handler's name and what a handler returns |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/results.py` (`split`, `to_events`) |
| Test file | `lex/test_project/tests/init/test_1de_ui_reflex_events.py` |
| Test classes | `TestCluster01de_ReflexEvents` (1.829) |
| Fixtures | a raw Reflex state with two handlers |
| Tests landed | **2 pass / 0 fail** (the second: a @ui.rows handler or the running state's own handler is refused when returned) |
| Status | ✅ Complete |

First built to accept any Reflex event; after an independent review only another state's handler is accepted, so raw
events stay in the custom region. 1.747's docstring follows.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.829 | A handler hands on to another states handler | the other state's handlers are results like the toast, in the order written, and reach the browser as they are; a browser script and a redirect are handed on as they are (2026-11-30, family F, F-4); a plain object is refused with the handler's name and what a handler returns |

Changed 2026-11-25: a handler of the same state is handed on like any other (the refusal silently broke search fields and self-refreshing tables in a real project); only a `@ui.rows` handler is refused.

### Batch 1df — lex.ui: a button that says why it cannot be pressed; a download the browser can place ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.830 – 1.831 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/vocab.py` (`button(disabled=)`), `lex/lex_app/reflex/ui/results.py` (`download`) |
| Test file | `lex/test_project/tests/init/test_1df_ui_button_disabled.py` |
| Test classes | `TestCluster01df_ButtonDisabled` (1.830–1.831) |
| Fixtures | a rows handler with a reason per row |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

Found while converting the reviewed customer project: row actions disabled with a reason per row, downloads of PDFs and
workbooks, and flags that kept jobs from overlapping (and stuck when a job failed). 1.770's reserved names gain
`is_running`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.830 | A button says why it cannot be pressed | each row's button is blocked exactly when its row has a reason, stays focusable and shows it; a fixed reason is shown; a yes/no field and True are refused with what to give instead |
| 1.831 | A download tells the browser what the file is | a file built from data carries the media type its name says; a download by URL carries none |

### Batch 1dg — Reflex config: every npm package RFDS's browser code imports is installed ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.832 |
| Type | U |
| Files covered | `lex/lex_app/reflex/config.py` (`lex_config`) |
| Test file | `lex/test_project/tests/init/test_1dg_reflex_frontend_packages.py` |
| Test classes | `TestCluster01dg_ReflexFrontendPackages` (1.832) |
| Fixtures | RFDS's installed `rfds_form.js`, read for its imports; the environment cleared of `LEX_*` settings |
| Tests landed | **1 pass / 0 fail** (2026-11-24, session [2026-11-24-1dg](../../progress/sessions/2026-11-24-1dg-reflex-frontend-packages.md)) |
| Status | ✅ Complete. Block written 2026-12-01 (lex.ui review B13, S9-9): the file and its session existed, the letter was in no shard |

### Batch 1dh — lex.ui forms: what was entered reaches the handler as Python values, or as a message at its field ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.833 – 1.836 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/forms.py` (`clean`, `check`, `register`), `lex/lex_app/reflex/ui/pages/vocab.py` (`shape`: date, year, bool, choice) |
| Test file | `lex/test_project/tests/init/test_1dh_ui_form_values.py` |
| Test classes | `TestCluster01dh_FormValues` (1.833–1.836) |
| Fixtures | neutral order, invoice and ticket states |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

Step 2 of the pages design: forms (`ui.form`, `ui.field`, `ui.step`, `confirm=`, `ask=`). What building settled is
section 6.14 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.833 | Each kind reaches the handler as its Python value | text stripped; number int or Decimal; money and percent Decimal; date; date and time in the app's zone; year int; box bool; choice text; empties are "", False or None; undeclared fields dropped |
| 1.834 | A wrong or missing value is a message for its field | required, not a number, NaN, infinity, not a date, not four digits, a choice outside its options (fixed or a state field) each have their sentence |
| 1.835 | A handler receives one set of fields | the same fields again are accepted; others are refused naming the handler and where the first set was declared |
| 1.836 | A fact shows the kinds a field takes | date formatted by RFDS, year without separator, bool as Yes/No, choice as it is; an unknown kind lists the kinds |

### Batch 1di — lex.ui forms: the handler runs once, with checked values; the page follows what it did ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.837 – 1.841 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/forms.py` (`receive`, `done`), `lex/lex_app/reflex/ui/handlers.py` (`action`, `job`), `lex/lex_app/reflex/ui/state.py`, `lex/lex_app/reflex/ui/testing.py` (`Result.invalid`) |
| Test file | `lex/test_project/tests/init/test_1di_ui_form_submit.py` |
| Test classes | `TestCluster01di_FormSubmit` (1.837–1.841) |
| Fixtures | neutral order, invoice and ticket states |
| Tests landed | **5 pass / 0 fail** |
| Status | ✅ Complete |

Step 2 of the pages design: forms (`ui.form`, `ui.field`, `ui.step`, `confirm=`, `ask=`). What building settled is
section 6.14 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.837 | The values are checked before the handlers body runs | with problems the body does not run and each field has its message; filled in, it runs once with a Decimal and the result flag is set |
| 1.838 | A refusal and a failure are shown and no result appears | a refusal in its own words, a failure with a reference, neither sets the result; sending again takes the old result away, also when refused at a field |
| 1.839 | A job reports its progress and then its result | an empty year does not start the job; progress before the result; rows stay on the server; a refused job shows no result |
| 1.840 | A wizard sends one form and runs its handler once | an empty step stays with its message; a filled one moves on; Back; only the last step runs the body with every value; an earlier problem returns there |
| 1.841 | A new visit starts the form over | the opener clears messages, steps, results and an open dialog |

### Batch 1dj — lex.ui pages: the form kind -- fields, one submit, a result; a wizard; a tool ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.842 – 1.846 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/forms.py` (`field`, `step`, `form`), `lex/lex_app/reflex/ui/pages/kinds.py`, `lex/lex_app/reflex/ui/pages/declare.py` |
| Test file | `lex/test_project/tests/init/test_1dj_ui_form_page.py` |
| Test classes | `TestCluster01dj_FormPage` (1.842–1.846) |
| Fixtures | neutral order, invoice and ticket states |
| Tests landed | **5 pass / 0 fail** |
| Status | ✅ Complete |

Step 2 of the pages design: forms (`ui.form`, `ui.field`, `ui.step`, `confirm=`, `ask=`). What building settled is
section 6.14 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.842 | A form page draws each field and sends the form once | RFDS's input per kind, labels, help, required mark, the server's message per field, dropdown or type-ahead, the submit button after the handler showing it running; one event: the submit |
| 1.843 | A tool is a form with a result | a job's progress and Stop; the result behind its flag, full width, with its table, section and download; one primary button |
| 1.844 | Steps make the same form a wizard | RFDS's stepper, one form with the other steps hidden, Continue then the handler's name, Back |
| 1.845 | A form waits for its load and is a page like any other | registered with its load; skeleton until loaded; a field starts from the state; a result section's load is a part load |
| 1.846 | A form declared wrongly says the page, the slot and what to write | twenty refusals read word for word: key twice, unknown kind, file, options misplaced or wrong, other state, currency, fields/steps, submit, values argument, a handler with other fields; a field in a section |

### Batch 1dk — lex.ui: a button that asks first -- confirm=, ask= -- and that shows its handler running ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.847 – 1.851 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/vocab.py` (`button(confirm=, ask=)`), `lex/lex_app/reflex/ui/pages/forms.py` (`dialog`), `lex/lex_app/reflex/ui/pages/parts.py` (`with_overlays`), `lex/lex_app/reflex/ui/state.py` (`ui_ask`, `ui_ask_close`) |
| Test file | `lex/test_project/tests/init/test_1dk_ui_button_confirm_ask.py` |
| Test classes | `TestCluster01dk_ButtonAsks` (1.847–1.851) |
| Fixtures | neutral order, invoice and ticket states |
| Tests landed | **5 pass / 0 fail** |
| Status | ✅ Complete |

Step 2 of the pages design: forms (`ui.form`, `ui.field`, `ui.step`, `confirm=`, `ask=`). What building settled is
section 6.14 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.847 | Confirm asks before the handler runs | the button opens RFDS's confirmation beside the page; agreeing closes it, then runs the handler; vague questions refused |
| 1.848 | A dangerous button must ask | refused as a button, a menu entry and a row action, with what to write; one dialog per table, with the row's key |
| 1.849 | Ask opens a small dialog and hands its values to the handler | RFDS's dialog with RFDS's form; empty: stays open with the message; filled: closes and the body gets the key and the values; wrong handler or fields refused |
| 1.850 | A button shows its handler running | action and job buttons load while running; a row's button only for its key; a raw handler or a page link not |
| 1.851 | The dialog is opened and closed on the server | asking records the dialog and values; dismissing forgets them |

### Batch 1dl — lex.ui forms: a field where the user chooses several of a list of options ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.852 – 1.855 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/forms.py` (`KINDS`, `clean`, `check`), `lex/lex_app/reflex/ui/pages/forms.py` (`field`, `Field.check`, `Field.control`), `lex/lex_app/reflex/ui/pages/vocab.py` (`shape`: `choices`), `lex/lex_app/reflex/ui/testing.py` (`run` with a list among the values) |
| Test file | `lex/test_project/tests/init/test_1dl_ui_form_choices.py` |
| Test classes | `TestCluster01dl_FormChoices` (1.852–1.855) |
| Fixtures | a neutral funds state (regions, funds, orders) |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

`kind="choices"` on top of the forms of 1dh-1dk. What building settled is in section 6.14 of
`docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`. Existing tests 1.836 and 1.846 follow: the list of
kinds gains `choices`, and the message for options on a field that is no choice names it.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.852 | Several choices reach the handler as a list of the options | a list of texts in the options' order, each once; one value alone, `[]`, `None`, `""`, `False`; required: at least one; no option, or not texts: refused; options from the state |
| 1.853 | The field is RFDS's input for several and sends nothing while picking | checkbox group up to 12 fixed options, multi-select above or from the state; label, help, required mark, the server's message; `value=` a list or a state value; one event: the submit; compiled with Reflex's page compiler; in a step and in ask= |
| 1.854 | A run hands the body the checked list | through Reflex's event processor and `ui.testing.run`: the list in option order; nothing ticked or no option is a message at the field and no run; a wizard's last step; a dialog's row key and list |
| 1.855 | Several choices declared wrongly, and shown | no options, non-text options, a start that is no list, options on another kind, the kinds listed; `ui.fact(kind="choices")` joined by commas |

### Batch 1dm — lex.ui: a job reports progress from a callback -- self.progress(fraction, message) ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.856 – 1.859, 1.914 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`job`, `_drive`, `reporter`), `lex/lex_app/reflex/ui/state.py` (`State.progress`), `lex/lex_app/reflex/ui/context.py` (`RESERVED`), `lex/lex_app/reflex/ui/checks.py` (reserved names) |
| Test file | `lex/test_project/tests/init/test_1dm_ui_job_progress_callback.py` |
| Test classes | `TestCluster01dm_JobProgressCallback` (1.856–1.859, 1.914) |
| Fixtures | a neutral reports state, and a stand-in library that reports from its own worker thread |
| Tests landed | **5 pass / 0 fail** |
| Status | ✅ Complete |

`self.progress` beside `yield ui.progress(...)`, for libraries that report through a callback. What building
settled is in the `@ui.job` part of section 6.4 of `docs/superpowers/specs/2026-11-23-reflex-ui-action-state-layer-design.md`.
`progress` became a reserved name, so the job state of 1ci renames its field `progress` to `step`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.856 | A callback on the library's thread shows the job's progress | each fraction and message reaches the browser in order, as a yield's; the callback ran on the library's thread; a report carries no other field; the job ends with its result; `self.progress` on the body's thread beside `yield ui.progress` |
| 1.857 | After Stop the next report raises the stop a yield would | Stop and leaving a `stop_on_leave` page: `ui.Stopped` (a `GeneratorExit`) in the calling thread; the library stops; the body's cleanup runs; changes since the last yield discarded; no error; nothing running |
| 1.858 | Elsewhere self.progress says it belongs in a job | an action, a load, a job that has ended: `RuntimeError` naming `self.progress` and `@ui.job`; nothing reported |
| 1.859 | progress is a name a ui.State reserves | a property the browser cannot call; a field, computed var or method named `progress` refused when the class is defined; the route argument `[progress]` refused; `lex reflex check` reports it |
| 1.914 | A flood of reports never waits, and the page gets the latest | 200 self.progress calls from a library's thread return at once; the browser gets at most about four reports a second, in order, always the last; a call after the job ended says the job has ended |

### Batch 1dn — lex.ui forms: a text field of several lines -- ui.field(key, lines=6) ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.860 – 1.862 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/forms.py` (`field(lines=)`, `Field.check`, `Field.control`), `lex/lex_app/reflex/ui/forms.py` (`clean`: text) |
| Test file | `lex/test_project/tests/init/test_1dn_ui_form_lines.py` |
| Test classes | `TestCluster01dn_FormLines` (1.860–1.862) |
| Fixtures | a neutral order-notes state (notes, pasted codes, a row's reason) |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

`lines=` on the forms of 1dh-1dl. What building settled is in section 6.14 of
`docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.860 | Lines makes the field RFDS's text area, and it sends nothing while typing | RFDS's textarea with that many rows, full width; label, help, required mark, the server's message; `value=` a text or a state value; without `lines=` still the one-line input; one event: the submit; compiled with Reflex's page compiler; in a step and in ask= |
| 1.861 | The handler gets the text with its line breaks, trimmed at the ends | through Reflex's event processor and `ui.testing.run`: the lines as typed, blank space at the ends gone; only blank lines on a required field is a message and no run; a pasted list splits into its lines in a wizard; a dialog's row key and text |
| 1.862 | lines= belongs to text and is a number of lines | number, date, yes/no, choice and choices refuse it, naming the page, the slot and the field; `kind="text"` takes it; 1, 0, a text, `True`, 2.5 refused when declared, saying to leave it out for one line |

### Batch 1do — lex.ui: a state field named like a route argument stops the app at start-up, not the frontend build ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.863 – 1.865, 1.916 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/state.py` (`check_app_routes`, `check_route_fields`), `lex/lex_app/reflex/app.py` (`create_app` docstring) |
| Test file | `lex/test_project/tests/init/test_1do_ui_route_argument_fields.py` |
| Test classes | `TestCluster01do_RouteArgumentFields` (1.863–1.865, 1.916) |
| Fixtures | a neutral regions state (lex.ui) and orders states (plain Reflex) |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

Reflex refuses a dynamic route argument named like a field or computed var of any state
(`reflex/state.py`, `BaseState._check_overwritten_dynamic_args`, called from `setup_dynamic_args` when `App.add_page`
commits a page -- for `@rx.page` pages in `App._apply_decorated_pages`, at compile). The start-up check now finds the
same collisions; see section 6.2 of `docs/superpowers/specs/2026-11-23-reflex-ui-action-state-layer-design.md`. The raw
state of 1de renames its field `key` to `opened`: with 1da's `/orders/[key]` in the same process it is exactly
such a collision.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.863 | A field named like a route argument stops the app with a sentence | a lex.ui field and computed var, a plain Reflex field, an inherited one; a page the app added, a declared one, an optional argument, a route without its leading slash: a `ValueError` naming the field, its state and module and the route, saying to rename the field; Reflex itself refuses each name |
| 1.864 | What Reflex lets through starts | an argument named like a backend field, an event handler, a static part of a path, or nothing any state has: the app starts; Reflex lets each through too |
| 1.865 | The route check runs before the pages are built | `ui.install` calls `check_app_routes`, which checks the state fields; a helper's name (`[user]`) is still refused first, with its own sentence |
| 1.916 | A route argument named like a table's field says to rename the argument | a ui.table's own state (page, view_columns) seen at start-up: the sentence says to rename the route argument (/regions/[page_key]) and whose the field is, never to rename it; @ui.page pages are built before the check; 1.863's sentence now offers the argument first |

### Batch 1ds — lex.ui forms: a choice searched on the server ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.900 – 1.903, 1.912, 1.917, 1.918 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/forms.py` (`Expect.search`, `searched`, `search`, `check`, `clean`, `MATCHES`), `lex/lex_app/reflex/ui/pages/forms.py` (`field`, `Field.check`, `Field.expect`, `Field.control`), `lex/lex_app/reflex/ui/state.py` (`ui_search`, `ui_matches`, `_ui_offered`) |
| Test file | `lex/test_project/tests/init/test_1ds_ui_form_searched_choice.py` |
| Test classes | `TestCluster01ds_SearchedChoice` (1.900–1.903, 1.912, 1.917, 1.918) |
| Fixtures | a neutral orders state: 120 customers (with an e-mail each), regions, rows without a label |
| Tests landed | **8 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 7) |
| Status | ✅ Complete |

`options=` a `@ui.rows` handler, on top of the forms of 1dh-1dl. What building settled is section 6.15 of
`docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.900 | A search offers a page of matches and nothing else of the rows | the rows handler gets the tidied text; at most `MATCHES`, each `{value, label}`; no other field in any update; without `search` the labels are matched, folded; rows without a label: logged with what to write, a reference at the field; an unknown field ignored |
| 1.901 | The server accepts only a value it offered to the tab | an offered id reaches the body as the row gave it; an existing but unoffered or a forged id refused at the field; required; an earlier search's value still accepted; nothing offered, nothing accepted |
| 1.902 | The field is RFDS's combobox searching on the server | server-search mode (`shouldFilter:false`) over `ui_matches`; typing and opening send `ui_search`; the id under the key, the label shown; compiled; in a step and ask=, the dialog hands the key and the id |
| 1.903 | A searched choice declared wrongly | several from a search, a start value, an action as options, one field searching two rows handlers: each names page, slot and what to write |
| 1.912 | Two searched fields on one form never cancel each other | through Reflex's event processor: a field's matches arrive while another field's slow search runs, another button works meanwhile, and the slow, older search ending after a newer one does not replace the newer matches |
| 1.917 | A choice reaches the handler as the option's own value | fixed ints, a dict with int keys, a state field of ints, several ints and a searched row whose id is a UUID each reach the handler as their own value, of their own type; a value that is no option is refused; 1.8xx int-option refusals now refuse floats |
| 1.918 | What was offered to one user is not kept for the next | another user on the tab is refused a value offered to the previous one, and finds neither its matches nor its offers in the state; a new visit drops the matches; the same user's offers stay (1.935) |
| 1.1109 | One search at a time per field, and the newest follows | while a slow search runs nothing else of the field runs; then only the newest of twenty texts, after the interval; its matches shown |

### Batch 1dt — lex.ui: a refusal shown above a form's submit button, with a title ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.904 – 1.907 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/results.py` (`Refuse`), `lex/lex_app/reflex/ui/handlers.py` (`_classify`, `_toast`, `_in_place`, `action`, `job`), `lex/lex_app/reflex/ui/forms.py` (`receive`, `refused`, `done`), `lex/lex_app/reflex/ui/pages/forms.py` (`Form._page`, `dialog`), `lex/lex_app/reflex/ui/state.py` (`ui_refused`), `lex/lex_app/reflex/ui/testing.py` (`fields`) |
| Test file | `lex/test_project/tests/init/test_1dt_ui_refuse_in_place.py` |
| Test classes | `TestCluster01dt_RefuseInPlace` (1.904–1.907) |
| Fixtures | a neutral exports state: a form, a job form, row buttons that ask |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

What building settled is section 6.15 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`; the failures
table of the action-state design (6.5) gains the form's row.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.904 | Outside a form a refusal is a toast headed by its title | `Refuse(title=)` kept; RFDS's warning toast with the title first and the sentence as its description; without a title the sentence alone; nothing kept in place; a title that is no text refused |
| 1.905 | In a form the refusal stays above the button until the form is sent again | `ui_refused[key]` title and sentence, no toast; cleared by the next send, also one with a field problem, by a success and by a new visit; API "not permitted" kept too; an unexpected error a toast, not kept; a job's refusal kept |
| 1.906 | The form shows it above its submit button | RFDS's inline message inside the form, before the action bar; warning tone, `role="alert"`, the title line; compiled; a wizard too |
| 1.907 | A dialog that asked stays open with the refusal | the dialog's inline message above its buttons; an action's dialog stays open with it, closes on success; a job's dialog closed at the start, its refusal a titled toast |

### Batch 1du — lex.ui: a toast that offers to open the result elsewhere ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.908 – 1.910 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/results.py` (`toast`, `Toast.link`, `to_events`), `lex/lex_app/reflex/ui/pages/vocab.py` (`Link.target`), `lex/lex_app/reflex/ui/testing.py` (`Result.toasts`) |
| Test file | `lex/test_project/tests/init/test_1du_ui_toast_link.py` |
| Test classes | `TestCluster01du_ToastLink` (1.908–1.910) |
| Fixtures | a neutral export state (a job and an action that end with a linked toast); a page stand-in |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

What building settled is section 6.15 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.908 | A toast link leads where a ui.link leads | a page with encoded values and a parameter, a raw Reflex page, lex-app's record page, an outside address; which leave the dashboards |
| 1.909 | The toast is RFDS's toast with its action | through `ui.testing.run`: the toast with its link; RFDS's toast with one action worded as the link, redirecting (outside as outside); 10 s with an action; none without |
| 1.910 | A toast link written wrongly is refused where it is written | not a ui.link, a button, `visible=`, a missing or unknown page value, an empty key: each says what to write |

### Batch 1dy — lex.ui tables: the name pinned and given room, a code kept narrow, the Columns menu, every row at once, totals that say what they sum ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.940 – 1.946, 1.953, 1.954, 1.955, 1.956, 1.957, 1.1126, 1.1129, 1.1130 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/tables.py` (`column(kind="name"/"code", pin=)`, `table(page_size=, choose_columns=, totals=, export=)`), `lex/lex_app/reflex/ui/pages/rows_table.py` (page size, totals of all rows, their label), `lex/lex_app/reflex/data.py` (`ChosenColumns`); `ui/pages/tables.py` (`row_actions=`, `ROW_INLINE`), `ui/pages/vocab.py` (a row's button and link, `menu_entry` with `disabled`) (1.1126) |
| Test file | `lex/test_project/tests/init/test_1dy_ui_table_columns_rows.py` |
| Test classes | `TestCluster01dy_TableColumnsRows` (1.940–1.946, 1.953, 1.954, 1.955, 1.956, 1.957, 1.1126, 1.1129, 1.1130) |
| Fixtures | a neutral customers state (name, code, region, amount in two currencies); Django's `Group` as a model table |
| Tests landed | **15 pass / 0 fail** |
| Status | ✅ Complete |

Table needs found while rewriting dashboards. What building settled is section 5.14 of
`docs/superpowers/specs/2026-11-23-reflex-ui-tables-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.940 | The name stays in place and has room; a code stays narrow | the first column: RFDS's `sticky="start"`; `kind="name"`: RFDS's entity kind at its wide field width; `kind="code"`: RFDS's identifier at its narrow width; plain columns unchanged; model fields keep label and kind |
| 1.941 | A column takes no width | no `width=` argument (rule 6.1.4), the kinds documented (pin= removed: 1.955) |
| 1.942 | The user chooses, orders and sizes the columns | RFDS's column chooser in the toolbar; the table follows; the first column always shown and first; only the table's columns; widths 40-1,200 px; model tables too |
| 1.943 | `page_size=` sets the rows a page, up to every row | 50 opens at 50 and is offered; default 25; 200 for every row of a file; model tables too; 0, 201, None and others refused (the pager: 1.954) |
| 1.944 | Every row in one scroll, and past 200 the rest is reached | 150 rows on one page; of 250, 200 then 50 on the next page |
| 1.945 | A totals row says what it sums and can sum every row | "Total" with nothing narrowing; "Total of matching rows" / "Total of all rows" while a filter or search is on, per currency; another word refused (all rows: `totals_of_all=True`, 1.953) |
| 1.946 | A table with all of it compiles | Reflex's page compiler: sticky column, column chooser, pagination |
| 1.953 | A total of every row is one table option, read once | totals={...: "sum"}, totals_of_all=True over a handler that searches itself: Total of all rows while searching, every row read once and not on each keystroke; the old "sum of all rows" sentence, totals_of_all without totals, and a non-bool refused with what to write |
| 1.954 | The pager shows only when the rows do not fit one page | rows and model tables, default and page_size=200: no always-on pager; RFDS's pagination with its rows-per-page choice under a condition on total_rows > page_size; page_size=None refused saying to write page_size=200; 1.943 now checks 1-200 |
| 1.955 | The first column always stays in place, and pin= is gone | rows and model tables with nothing written: the first column is RFDS's start-sticky column and no other; ui.column(pin=) is no argument; 1.940 and 1.941 rewritten without pin= |
| 1.956 | The user's column choice lasts until the tab is closed | a choice from the Columns menu survives a new visit and the table appearing again; ChosenColumns' docstring says so (it claimed a new visit starts from the table as declared) |
| 1.957 | A built table's state is held only while the table is | 200 tables built and dropped leave the note (a weak map keyed by the part); a never-built table is not taken for a dropped one at the same address |
| 1.1126 | A row's actions are RFDS's row actions | the first two plain actions are RFDS's small ghost buttons (tertiary, size sm) in the order written, each showing that row's run; a dangerous action is a danger entry of the row's "More actions" menu that still asks first and says the row's reason (doing nothing then); a third plain action goes into the menu; a link in a row is a small ghost button |
| 1.1129 | The export split button is one control | the table's Export is RFDS's attached export group (Export = CSV, the menu of every format behind "More export formats") with both halves the same secondary button, never a bare ghost half |
| 1.1130 | A number column's header stands level with the others | a rows table and a model's table each carry the rule that sets RFDS's sort buttons on the header cell's bottom, so a number column's label no longer sits 6 px above the text columns' |

### Batch 1dz — lex.ui pages: a section closed until the user opens it, saying how many rows it holds ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.947 – 1.949 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/kinds.py` (`section(collapsed=)`, `Section.titled`, the record's refusal), `lex/lex_app/reflex/ui/pages/forms.py` (a form's `result=` sections), `lex/lex_app/reflex/ui/pages/declare.py` (`ui.embed` of a closed section) |
| Test file | `lex/test_project/tests/init/test_1dz_ui_section_collapsed.py` |
| Test classes | `TestCluster01dz_SectionCollapsed` (1.947–1.949) |
| Fixtures | a neutral import tool (orders, fields read); Django's `Group` as a model table |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

What building settled is section 6.16 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.947 | A closed section opens in the browser and says how many rows it holds | RFDS's collapsible section, closed; title and the table's count once loaded, via RFDS's translation; open sections unchanged; no table: title alone; model tables; `ui.embed` |
| 1.948 | A closed section compiles | Reflex's page compiler: the disclosure and the counting title |
| 1.949 | A closed section where RFDS cannot close one is refused | on a record page, with `tabs=True` offered; `collapsed=` not a bool |

### Batch 1ea — lex.ui pages: a tool's result as tabs -- one section at a time, as on a record page ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.950 – 1.952 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/forms.py` (`form(tabs=)`, `Form._result`, `Form._tabs`), `lex/lex_app/reflex/ui/pages/kinds.py` (the record's `tabs=`, unchanged) |
| Test file | `lex/test_project/tests/init/test_1ea_ui_form_result_tabs.py` |
| Test classes | `TestCluster01ea_FormResultTabs` (1.950–1.952) |
| Fixtures | a neutral region report tool; Django's `Group` as a model table behind a permission |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

Tabs existed on record pages (`ui.record(tabs=True)`); the same argument now works where sections also are, a
form's `result=`. What building settled is section 6.17 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.950 | The result's sections are tabs, each title its tab | RFDS's tabs; titles as tabs, not repeated as headings; shared parts above; without `tabs=` as before; the record's `tabs=True` unchanged |
| 1.951 | Tabs compile and keep who may see a tab | Reflex's page compiler; RFDS's tab permission: a refused tab and its table not drawn; a section's load stays a part load |
| 1.952 | Tabs written wrongly say what to write | no result, one section, a part after a section, two of one title, a closed section, a state `visible=`, not a bool |

### Batch 1dv — lex.ui: a result held privately on the server -- ui.private ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.920 – 1.926, 1.911, 1.913, 1.938 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/private.py`, `lex/lex_app/reflex/ui/workcopy.py` (`fields_of`, `snapshot`, `restore`, `reset`, `Draft`), `lex/lex_app/reflex/ui/state.py` (`_ui_private`, `ui_open`), `lex/lex_app/reflex/ui/context.py` (`user_id_of`), `lex/lex_app/reflex/ui/testing.py` (`GONE`), `lex/lex_app/reflex/ui/runs.py` (the clock's sweep) |
| Test file | `lex/test_project/tests/init/test_1dv_ui_private.py` |
| Test classes | `TestCluster01dv_Private` (1.920–1.926, 1.911, 1.913, 1.938) |
| Fixtures | a neutral payroll state (a report not kept, a draft kept) |
| Tests landed | **10 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 18) |
| Status | ✅ Complete |

`ui.private` for personal data in a tool's result. What building settled is section 6.11 of `docs/superpowers/specs/2026-11-23-reflex-ui-action-state-layer-design.md`. Test 1.783 follows: `ui.private` is a public name.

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

### Batch 1dw — lex.ui: a limit on how many runs of a job go at once -- @ui.job(limit=) ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.927 – 1.929, 1.915, 1.919 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`job`, `_limit_message`), `lex/lex_app/reflex/ui/runs.py` (`take_place`, `give_place`) |
| Test file | `lex/test_project/tests/init/test_1dw_ui_job_limit.py` |
| Test classes | `TestCluster01dw_JobLimit` (1.927–1.929, 1.915, 1.919) |
| Fixtures | a neutral export state (an export held at a gate, a report form, a job that stops) |
| Tests landed | **5 pass / 0 fail** |
| Status | ✅ Complete |

`limit=` on `@ui.job`. What building settled is section 6.12 of `docs/superpowers/specs/2026-11-23-reflex-ui-action-state-layer-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.927 | Beyond the limit a press is refused at once | two run at once; the third is refused before the others end, with the sentence, as a toast and in ui.failed; its body never runs; afterwards it runs |
| 1.928 | A place is given back however the run ends | a failure, a body's refusal, a cancel and a form's wrong field each free the place; a run reporting through self.progress from a library's thread holds its place while it reports and gives it back when stopped; a refused press of a form's job leaves no field message and is a toast, not above the submit button; limit=1 has its own sentence |
| 1.929 | The limit is declared as a whole number | 0, True, 2.5 and "2" refused with what to write; the handler carries its limit, also into a mixin's copy |
| 1.915 | Two jobs of the same name in two modules have their own places | Exports.run with limit=1 in two modules: the second runs beside the first, neither refused, both places given back |
| 1.919 | The limit sentence uses the button's words and leaves with the visit | a third press of a job run by a button saying "Export to CSV" is refused naming it so; a form's job as its submit button; after a new visit the refusal is no longer in ui.failed, also for a kept form |

### Batch 1dx — lex.ui forms: a result kept across visits -- ui.form(keep=True) ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.930 – 1.935, 1.936, 1.937, 1.939 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/forms.py` (`form` keep=, the failure under a kept form), `lex/lex_app/reflex/ui/forms.py` (`keep`, `kept`, `gone_message`), `lex/lex_app/reflex/ui/state.py` (`ui_open`) |
| Test file | `lex/test_project/tests/init/test_1dx_ui_form_keep.py` |
| Test classes | `TestCluster01dx_FormKeep` (1.930–1.935, 1.936, 1.937, 1.939) |
| Fixtures | a neutral invoice report state (a job held at a gate, a kept private result, a load that keeps the customer) |
| Tests landed | **10 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 9) |
| Status | ✅ Complete |

`keep=` on `ui.form`, after checking what `@ui.load(keep=)` already gave: the fields survived, the result flag did not. What building settled is section 6.18 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`. Test 1.841 (a new visit starts a form over) still holds for a form that is not kept.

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

### Batch 1eb — lex.ui frame: the navigation in areas, in the project's order, and the way to sign out ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.960 – 1.964 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/frame.py` (`frame`, `target`), `lex/lex_app/reflex/shell.py` (`list_in_nav`, `nav_sections`, `check_nav`, `check_area`, `sign_out_href`), `lex/lex_app/reflex/ui/pages/declare.py` (`page`, `finalize`), `lex/lex_app/reflex/ui/pages/links.py` (`reflex_page`), `lex/lex_app/reflex/_js/lex_rfds.css` |
| Test file | `lex/test_project/tests/init/test_1eb_ui_frame_nav.py` |
| Test classes | `TestCluster01eb_FrameNav` (1.960–1.964) |
| Fixtures | neutral orders, reports and regions pages; the frame's registries emptied per test |
| Tests landed | **7 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 5) |
| Status | ✅ Complete |

What building settled is section 6.19 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.960 | Areas come in the project's order and pages in theirs | ui.frame(nav=) order; declaration order with a raw page among them; a record page in its area unlisted; without ui.frame first-declared order; a typo'd area stops the start naming the page and the areas |
| 1.961 | The frame is configured once, with checked arguments | a reload replaces it; another module refused naming the first; a single area as text, an area twice, an empty name refused |
| 1.962 | A raw Reflex page joins an area with the same words | nav=, title=, icon=, requires= make its entry; still a link target; nav= without title=, title=/icon=/requires= without nav= refused |
| 1.963 | The current entry and its area are marked in a compiled page | Reflex's page compiler; aria-current per entry; lex-app's stylesheet marks the area heading |
| 1.964 | The user menu signs out where the project says | /logout by default; an https:// address or a page's route; a route as text, http:// and a page needing values refused; the title is still LEX_DASHBOARD_TITLE |
| 1.1102 | Signing out gives the tab a new client token | LexUser.sign_out forgets sessionStorage's token before leaving; the key is the one Reflex's state.js reads |
| 1.1112 | The frame's words read as one table and one rule | ui.frame's docstring: four groups, each argument once, one rule, actions the parts at the top right, nav= a dict, no ui.section; lex.ui's first example a @ui.rows handler; no line past 110 |

### Batch 1ec — lex.ui frame: breadcrumbs from the area and the page, written by no page ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.965 – 1.967, 1.979 |
| Type | U |
| Files covered | `lex/lex_app/reflex/shell.py` (`Place`, `place_of`, `breadcrumbs`, `lex_chrome`), `lex/lex_app/reflex/ui/pages/declare.py` (`leads_to`, `_place_pages`), `lex/lex_app/reflex/ui/pages/calculation.py` (`view_crumb`: a run's view under its page) |
| Test file | `lex/test_project/tests/init/test_1ec_ui_breadcrumbs.py` |
| Test classes | `TestCluster01ec_Breadcrumbs` (1.965–1.967, 1.979) |
| Fixtures | neutral orders, reports and regions pages; the frame's registries emptied per test |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

What building settled is section 6.19 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.965 | The trail comes from the area, the parent and the page | a listed page; a record opened by the list's table; a form a button leads to; no area, no trail |
| 1.966 | A table that opens a page is its parent before a link | an earlier link loses to the list's table; a page's own nav= is its area, its list still the parent |
| 1.967 | The frame draws the trail and it compiles | Reflex's page compiler; area text, parent link, state title; a raw @lex_page in an area; none without an area or a route |
| 1.979 | A calculation page in an area, and its run's view under it | listed in its area by its title; the trail is the area and the page; while ?run= is open the page links back to its form and the run's name (its key until named) is the last crumb; compiled in lex-app's frame; a page with one view keeps the plain trail |

### Batch 1ed — lex.ui frame: a project's no-access sentence and way out, and its own access rules ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.968 – 1.973 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/frame.py` (`denied=`, `request_access=`), `lex/lex_app/reflex/shell.py` (`denied_notice`, `_decided`, `lex_page`), `lex/lex_app/reflex/ui/state.py` (`error_page`, `ui_open`, `ui_access`), `lex/lex_app/reflex/ui/guard.py` (`Rule`, `rule`, `normalise`, `rules_of`), `lex/lex_app/reflex/ui/handlers.py` (`_refusal`, `rule_refusal`, `_classify`), `lex/lex_app/reflex/ui/context.py` (`Session.rules`), `lex/lex_app/reflex/ui/pages/declare.py` (`page` requires=), `lex/lex_app/reflex/ui/pages/parts.py` (`shown`) |
| Test file | `lex/test_project/tests/init/test_1ed_ui_access.py` |
| Test classes | `TestCluster01ed_NoAccess, TestCluster01ed_Rules` (1.968–1.973) |
| Fixtures | neutral orders, reports and regions pages; the frame's registries emptied per test |
| Tests landed | **8 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 6) |
| Status | ✅ Complete |

What building settled is section 6.19 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.968 | A refused page says the project's sentence and offers its way out | RFDS's notice by default; the project's sentence, request page, mailto and sign-out; wrong targets refused |
| 1.969 | The page a refused load goes to offers the same way out | /ui-error's denied branch is the notice; other failures keep Try again |
| 1.970 | A handler guarded by a rule runs only when it grants | granted, refused with lex-app's sentence, refused with the rule's; user and values given; on a worker thread |
| 1.971 | A rule is asked once per event and fails closed | named twice, asked once per press; raising or answering wrongly refuses with the standard error |
| 1.972 | A page guarded by a rule is decided by the opener | compiled cond on ui_access with the notice; granted starts the load, refused none and keeps its sentence; a list with a permission hides the entry |
| 1.973 | A rule written wrongly is refused with what to write | wrong arguments; a plain function in requires=; a rule in visible=; a raw page's requires=; still callable |
| 1.1104 | A refused user reads no rows by sending a table's events | on a rule-guarded page a model table, a rows table without requires= and a calculation's past runs read nothing for a refused user (API and handler never called) and show the rule's sentence; the team's user reads |

Added 2026-11-25: A rule, a frame function and `opened=` read `user.permissions` outside a handler body: lex-app gives the user its permissions first (1.1090).


### Batch 1ee — lex.ui frame: a project's function runs when a page has opened -- ui.frame(opened=) ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.974 – 1.977 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/frame.py` (`opened=`, `OpenedPage`, `page_opened`), `lex/lex_app/reflex/ui/state.py` (`ui_open`), `lex/lex_app/reflex/ui/handlers.py` (load wind-up, `register_page`) |
| Test file | `lex/test_project/tests/init/test_1ee_ui_page_opened.py` |
| Test classes | `TestCluster01ee_PageOpened` (1.974–1.977) |
| Fixtures | neutral orders, reports and regions pages; the frame's registries emptied per test |
| Tests landed | **5 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 4) |
| Status | ✅ Complete |

What building settled is section 6.19 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.974 | The project's function runs after the loads and never holds the page | not before the load; the load finishes while it waits; route, address, state title, area, values; worker thread |
| 1.975 | Not for a refused or failed page, and a failure is only logged | a page without loads at once; a rule-refused page and a failed load not; a raising function logged with the route |
| 1.976 | The function is checked when the frame is configured | text, one argument and async refused with what to write |
| 1.977 | A reconnect of the same page does not open it again | with the frame's opened= and the review's same visit: a reconnect runs the page's load again but calls the function once a visit; a link to the same page is a new opening; a page without loads likewise |

Added 2026-11-25: `opened=` reads `user.permissions` (1.1091).


### Batch 1ef — lex.ui calculation pages: the page kind, its form, a run started as the user -- ui.calculation ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.980 – 1.984, 1.978 |
| Type | E |
| Files covered | `lex/lex_app/reflex/ui/pages/calculation.py` (`calculation`, its checks, the form view), `lex/lex_app/reflex/ui/calculations.py` (the page's state, `calculate`), `lex/lex_app/reflex/data.py` (`LexApi.calculate`, `LexApi.log`), `lex/lex_app/reflex/ui/context.py` (`self.api.calculate`, `self.api.log`), `lex/lex_app/reflex/ui/pages/declare.py` (`page_requires`: the page's requires= for the kind's own handlers) |
| Test file | `lex/test_project/tests/init/test_1ef_ui_calculation_start.py` |
| Test classes | `TestCluster01ef_CalculationStart` (1.980–1.984, 1.978) |
| Fixtures | `UiRegionReport` (a calculation model with a gate and permission switches) and `UiRegionReportLine` in the cluster's models; `_ui_calc_aids.Session`: the harness with `self.api` = lex.ui's own API client answered by lex-app's real views through the signed-in `APIClient` |
| Tests landed | **9 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 6) |
| Status | ✅ Complete |

The calculation page kind of section 6.20 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`, first piece: the kind, its checks against the model, its form and the start of a run. The handlers run in `ui.testing.Harness` against lex-app's real views.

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

### Batch 1eg — lex.ui calculation pages: one run, followed until it ends -- its result, its error, its log ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.985 – 1.990, 1.999 |
| Type | E |
| Files covered | `lex/lex_app/reflex/ui/pages/calculation.py` (the run's view, the result written with the model's fields), `lex/lex_app/reflex/ui/calculations.py` (`open`, `follow`, `error_words`, `newest_line`), `lex/lex_app/reflex/ui/pages/frame.py` (`page_opened` once a visit) |
| Test file | `lex/test_project/tests/init/test_1eg_ui_calculation_run.py` |
| Test classes | `TestCluster01eg_CalculationRun` (1.985–1.990, 1.999) |
| Fixtures | the 1ef models and `_ui_calc_aids.Session`; lex-app's log cache left running (`e2e_unpatch`); a recorded worker whose report is lex-app's own task success callback |
| Tests landed | **8 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 7) |
| Status | ✅ Complete |

Second piece of the calculation page (section 6.20 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`). Found while building: lex-app answers a record outside the reader's permission_read with 404, so the page says "There is no run N." for both.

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

### Batch 1eh — lex.ui calculation pages: the past runs -- a model table, each row opening its run ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.991 – 1.993, 1.998 |
| Type | E |
| Files covered | `lex/lex_app/reflex/ui/pages/calculation.py` (`history=`, the status column), `lex/lex_app/reflex/ui/pages/tables.py` (a model table's row link and order set by its page kind; a status column's words), `lex/lex_app/reflex/data.py` (`LexTableState.default_ordering`) |
| Test file | `lex/test_project/tests/init/test_1eh_ui_calculation_history.py` |
| Test classes | `TestCluster01eh_CalculationHistory` (1.991–1.993, 1.998) |
| Fixtures | the 1ef models; `_ui_calc_aids.ViewsClient` for the table's rows read through lex-app's list view |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

Third piece of the calculation page (section 6.20 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`).

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.991 | The past runs are a model table lex-app completes | compiled under Past runs; the status column added last, in the badge's words; each row a link to ?run=<key>; -id first; the author's search kept; the author's table unchanged |
| 1.992 | Past runs written wrongly say what to write | another model, open=, where=, not a table |
| 1.993 | The past runs are read as the user, newest first | three runs, newest first with their status, through lex-app's list view; none for a reader the model's permission_read refuses |
| 1.998 | The past runs follow the table's paging and first column | history= with page_size=10 and choose_columns: the author's first column in place, the added status not; opens at 10, RFDS's pager only while the runs do not fit; totals= and totals_of_all= refused in the history slot; pin= and page_size=None no words |

### Batch 1ei — lex.ui calculation pages: a file the run produced, and stopping a run ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.994 – 1.997 |
| Type | E |
| Files covered | `lex/lex_app/reflex/ui/pages/calculation.py` (a FileField alone in `result=`, Stop), `lex/lex_app/reflex/ui/calculations.py` (`download`, `stop`), `lex/lex_app/reflex/data.py` (`LexApi.file`, `LexApi._send`), `lex/lex_app/reflex/ui/context.py` (`self.api.file`) |
| Test file | `lex/test_project/tests/init/test_1ei_ui_calculation_file_stop.py` |
| Test classes | `TestCluster01ei_CalculationFileAndStop` (1.994–1.997) |
| Fixtures | the 1ef models, `UiRegionReport.with_file` writing a CSV into `report_file` (deleted after each test); lex-app's record of running calculations left running (`e2e_unpatch`); a recorded worker task and revoke |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

Fourth piece of the calculation page (section 6.20 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`). lex-app cancels only runs on a worker (`CalculationModel.cancel` answers 409 `sync_calculation_not_cancellable` otherwise); the page words that refusal.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.994 | A file the run produced is downloaded as the user | a button labelled as the model labels the field; the run's CSV and stored name through lex-app's download view; a forged field refused |
| 1.995 | Stop cancels a run on a worker and the page says so | the worker's task revoked; the record and the page CANCELLED; following ended; no failure |
| 1.996 | A run in lex-app's process cannot be stopped and the page says so | refused in words; the run still ends in SUCCESS; a later Stop: already ended |
| 1.997 | The whole page declared with ui.page compiles | registered with lex-app's load; compiled with the form, the past runs, the progress and Stop asking Stop this run? behind the edit permission |

### Batch 1ej — lex.ui frame: what a user may see in the navigation, decided on the server ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1000 – 1.1003, 1.1022 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/frame.py` (`guards`, `decide`), `lex/lex_app/reflex/shell.py` (`nav_sections`, `lex_chrome`), `lex/lex_app/reflex/ui/state.py` (`ui_frame_open`, `ui_frame_shown`), `lex/lex_app/reflex/ui/pages/links.py` (`reflex_page(requires=)`), `lex/lex_app/reflex/ui/pages/declare.py` (`install`) |
| Test file | `lex/test_project/tests/init/test_1ej_ui_frame_decided.py` |
| Test classes | `TestCluster01ej_FrameDecidedOnTheServer` (1.1000–1.1003), `TestCluster01ej_WholeFrame` (1.1022) |
| Fixtures | pages declared per test (`FrameCase` from 1eb); `ui.testing.Harness` with grants per user; a rule recording its calls |
| Tests landed | **7 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 5) |
| Status | ✅ Complete |

Section 6.21 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1000 | A guarded entry is drawn only on the server's answer | every guarded entry carries its route as key; compiled under ui_frame_shown; the shell's mount asks; no permission string in the navigation; nothing to decide, nothing asked |
| 1.1001 | The server decides permissions and rules for the user | anna: Reports, Reviews, Audit; carl: nothing; ben: a failing rule hides its entries, logged; the rule asked once per event, on a worker thread, without values |
| 1.1002 | What the browser was told does not decide | the resolver behind the browser's permissions claims grants: nothing listed; a fresh tab's first page answered at once |
| 1.1003 | lex-app's start-up draws the decided navigation | declare.install then compile: the answer's var and the mount's event; a raw page's requires= takes a list; a plain function refused naming @ui.rule |
| 1.1022 | The whole frame through lex-app's start-up | every part configured at once in a dashboard module; declare.install; the compiled page holds each part and asks on mount; the server fills anna's counts, banner words and per-user links; a rule's page refused as missing |
| 1.1100 | The next user of a tab starts without the last one's answers | another user signing in on the tab finds no listed entry, no granted page of the last; a decision for the last user arriving late is not written |
| 1.1108 | One decision of the frame at a time, and not again at once | twenty events at once decide once; one just after decides nothing; after the interval once; another user on the tab at once |

### Batch 1ek — lex.ui frame: navigation beyond the declared pages -- sections of links, counts, per-user entries, a foot ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1004 – 1.1008 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/frame.py` (`nav=` sections, `nav_footer=`, `entries`, `decide`), `lex/lex_app/reflex/shell.py` (`nav_layout`, `side_nav`, `lex_chrome`), `lex/lex_app/reflex/ui/pages/vocab.py` (`ui.link(icon=, badge=, requires=)`), `lex/lex_app/reflex/ui/pages/declare.py` (`ui.page(badge=)`), `lex/lex_app/reflex/ui/pages/links.py` (`ui.reflex_page(badge=)`), `lex/lex_app/reflex/ui/state.py` (`ui_frame_counts`, `ui_frame_links`) |
| Test file | `lex/test_project/tests/init/test_1ek_ui_frame_nav_links.py` |
| Test classes | `TestCluster01ek_FrameNavLinks` (1.1004–1.1008) |
| Fixtures | pages declared per test (`FrameCase` from 1eb); `ui.testing.Harness` per user; functions of the user and a rule recording their calls |
| Tests landed | **7 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 5) |
| Status | ✅ Complete |

Section 6.21 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1004 | A section of links joins the navigation | sections in nav='s order; an area's section holds its pages then its link with its icon; outside, raw page and record address links; compiled; an area twice, an empty section, a state value, a part that is not a link, a function beside links, collapsed= refused |
| 1.1005 | A count beside an entry is a function of the user | RFDS's badge from ui_frame_counts; anna 3, 3 and 1; one call per event on a worker thread; a failing function and a wrong answer logged, no count; badge= without nav= and a function without the user refused |
| 1.1006 | A per-user section lists what its function returns | compiled under the heading from ui_frame_links; anna's page address with its value and an outside address, words as they are; a link with requires= left out and logged; carl: none |
| 1.1007 | A link the user may not open is not drawn | a link's requires=, the page it leads to, a rule asked with the link's values: all three for anna, none for carl |
| 1.1008 | A link at the foot, and the frame's words in a page | RFDS's navigation footer with a link or a text; a button refused; badge=, requires=, icon= on a link in a page refused with what to write |
| 1.1110 | A per-user section named like an area with pages is refused | nav={"Orders": favourites} beside a page in Orders -- declared before the frame, after it, or a raw page -- refused naming page, area and function; a section of its own name drawn after the area |
| 1.1118 | User links are guarded and permissions are read when needed | a per-user link to a page the user may not open is left out, a rule-guarded one asked with its value; a fixed frame reads no permissions; badge= on a route-argument page refused |

### Batch 1el — lex.ui frame: the header band -- a search box, a status hint, a bell with a count ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1009 – 1.1011 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/frame.py` (`search=`, `actions=`, `entries`, `decide`), `lex/lex_app/reflex/shell.py` (`header_actions`, `header_link`, `header_search`, `lex_chrome`), `lex/lex_app/reflex/ui/state.py` (`ui_frame_values`, `ui_frame_type`, `ui_frame_search`) |
| Test file | `lex/test_project/tests/init/test_1el_ui_frame_header.py` |
| Test classes | `TestCluster01el_FrameHeader` (1.1009–1.1011) |
| Fixtures | pages declared per test (`FrameCase` from 1eb); `ui.testing.Harness` per user, with the events the server sends captured; a `ui.State` with an action for a header button |
| Tests landed | **4 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 3) |
| Status | ✅ Complete |

Section 6.21 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1009 | The header's actions are lex.ui parts | compiled in rfds-header-actions before the user menu; anna's status Sync delayed, count 4, the bell hers; ben's failing status logged, no bell; ui.fact and ui.section refused naming ui.custom_block |
| 1.1010 | The search box opens the project's search page | RFDS's search box in the header's search slot; Enter redirects to /search?q=north%20east%20%26%20co; an empty box to the page without it |
| 1.1011 | A search page must take one value | no parameter, two, a route argument, a route as text refused with what to write; a raw page with params= accepted |
| 1.1117 | The search box and a header button follow who may use them | search box and a requires= button drawn on ui_frame_shown; anna (reader) gets both, ben neither; the typed text is a client state sent with Enter, no per-key event |

### Batch 1em — lex.ui frame: the user menu's entries above Sign out ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1012 – 1.1013 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/frame.py` (`user_menu=`, `entries`), `lex/lex_app/reflex/shell.py` (`user_menu_items`, `lex_chrome`) |
| Test file | `lex/test_project/tests/init/test_1em_ui_frame_user_menu.py` |
| Test classes | `TestCluster01em_FrameUserMenu` (1.1012–1.1013) |
| Fixtures | pages declared per test (`FrameCase` from 1eb); `decided` from 1ej (`ui.testing.Harness` per user) |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

Section 6.21 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1012 | The user menu lists the project's entries above Sign out | Account, Settings, Help in order above Sign out; Settings (its page's permission) and Help (its own requires=) on the server's answer: anna both, carl neither |
| 1.1013 | The user menu takes links | a button, a text, a link with badge=, a link with a state value refused with what to write |

### Batch 1en — lex.ui frame: a banner across the top of every page ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1014 – 1.1015 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/frame.py` (`banner=`, `entries`, `decide`), `lex/lex_app/reflex/shell.py` (`frame_banner`, `lex_chrome`), `lex/lex_app/reflex/_js/lex_rfds.css` |
| Test file | `lex/test_project/tests/init/test_1en_ui_frame_banner.py` |
| Test classes | `TestCluster01en_FrameBanner` (1.1014–1.1015) |
| Fixtures | one page per test (`FrameCase` from 1eb); `ui.testing.Harness` per user; a `ui.State` holding a notice |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

Section 6.21 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1014 | The banner says what the project says, to whom it concerns | RFDS's banner in the shell's banner region, tone warning; anna's sentence; carl none; ben's failing function logged, none; a state value and a fixed sentence; not hidden in lex-app's frame |
| 1.1015 | The banner is one message | text, ui.text, a list, a function without the user refused with what to write |

### Batch 1eo — lex.ui frame: a page the user may not open looks like a missing one -- refused_as_missing ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1016 – 1.1019 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/frame.py` (`refused_as_missing=`), `lex/lex_app/reflex/shell.py` (`lex_page`, `lex_chrome`, `side_nav`, `not_found_body`, `not_found_page`), `lex/lex_app/reflex/ui/state.py` (`_ui_start`, `error_page`), `lex/lex_app/reflex/app.py` (`create_app` adds lex-app's 404 page) |
| Test file | `lex/test_project/tests/init/test_1eo_ui_frame_refused_as_missing.py` |
| Test classes | `TestCluster01eo_RefusedAsMissing` (1.1016–1.1019; 1.1016 in two tests, with and without the switch) |
| Fixtures | pages declared per test (`FrameCase` from 1eb); `ui.testing.Harness` for the opener, with the opener's permission answer patched (RFDS's resolver needs a signed-in identity) |
| Tests landed | **6 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 5) |
| Status | ✅ Complete |

Section 6.21 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1016 | A refused page is drawn as a missing one | no access-denied notice; the not-found body and the breadcrumbs under the opener's answer; the tab title a Var falling back to 404; an all-guarded area waits for one entry; without the switch the notice and the title stay |
| 1.1017 | The opener decides a permission page on the server | carl refused: no, no load; anna granted: yes, her load ran; a rule's page refused for carl |
| 1.1018 | lex-app's not-found page looks the same | the 404 page in lex-app's frame with the same body; /ui-error's refusal says not found, other failures keep Try again; create_app adds it unless the project has a 404 page |
| 1.1019 | refused_as_missing written wrongly | a non-bool refused; beside denied= or request_access= refused, saying the notice is never shown |
| 1.1111 | The switch is named like the other denied words | denied_as_missing=True is the switch; refused_as_missing= refused with denied_as_missing=True written out |

### Batch 1ep — lex.ui frame: the project's mark in the header, leading home ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1020 – 1.1021 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/frame.py` (`logo=`, `logo_label=`), `lex/lex_app/reflex/shell.py` (`brand`, `lex_chrome`), `lex/lex_app/reflex/_js/lex_rfds.css` |
| Test file | `lex/test_project/tests/init/test_1ep_ui_frame_logo.py` |
| Test classes | `TestCluster01ep_FrameLogo` (1.1020–1.1021) |
| Fixtures | `FrameCase` from 1eb; `LEX_DASHBOARD_TITLE` patched |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

Section 6.21 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1020 | The project's mark leads home | without a logo the name leads home; with one, rfds-header-logo with alt="" and the name, one link home; named, read as its label; the name is LEX_DASHBOARD_TITLE; the stylesheet colours the brand on the band |
| 1.1021 | The mark's address is checked | a relative address, http://, a label without a logo, a label that is not text refused with what to write |

### Batch 1eq — lex.ui: a search through self.api matches the model's own text, never created_by ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1023 |
| Type | U |
| Files covered | `lex/lex_app/reflex/data.py` (`_default_search_field`, `_framework_fields`), `lex/lex_app/reflex/ui/context.py` (`Api.list(search=)`), `lex/lex_app/reflex/ui/pages/tables.py` (a model table's search column) |
| Test file | `lex/test_project/tests/init/test_1eq_ui_api_search_field.py` |
| Test classes | `TestCluster01eq_ApiSearchField` (1.1023) |
| Fixtures | httpx `MockTransport`; `_session`/`_in_thread` from 1cf |
| Tests landed | **1 pass / 0 fail** |
| Status | ✅ Complete |

Section 5.15 of `docs/superpowers/specs/2026-11-23-reflex-ui-tables-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1023 | A search matches the model's own text, not created_by | customer/region/name icontains for a LexModel, a calculation, a LexModel and a Django model; lex_table's default; a model table showing created_by first searches customer; no own text field refused with filters= advice |

### Batch 1er — lex.ui tables: the rows a table shows reach the browser and are never stored with the state ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1024 – 1.1025 |
| Type | U |
| Files covered | `lex/lex_app/reflex/data.py` (`RowsNotStored`, `rows_read`, `table_state(not_stored=)`), `lex/lex_app/reflex/ui/pages/rows_table.py` (`go`, `shown_on`, `restore_events`), `lex/lex_app/reflex/ui/pages/tables.py`, `lex/lex_app/reflex/ui/state.py` (`ui_open` sends `restore`) |
| Test file | `lex/test_project/tests/init/test_1er_ui_table_rows_not_stored.py` |
| Test classes | `TestCluster01er_TableRowsNotStored` (1.1024–1.1025) |
| Fixtures | `ui.testing.Harness`; Reflex's `BaseStateToken.serialize` (what Redis and disk store) and `pickle` |
| Tests landed | **4 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 2) |
| Status | ✅ Complete |

Section 5.15 of `docs/superpowers/specs/2026-11-23-reflex-ui-tables-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1024 | A table's rows reach the browser and no stored state | the browser's updates carry name, pay, team; no BaseStateToken.serialize or pickle of any state of the tab holds them or the total; stored: no rows, count kept, _rows_dropped; restore reads nothing when not dropped, reads again when dropped |
| 1.1025 | Every ui.table is not stored; a row link survives the store | a ui.table model table is rows_not_stored and told to restore by its page; lex_table's state is not; a row's own address left out of the pickle, the click still redirects to it |
| 1.1103 | A searched field's matches reach no stored state | a match read from a private value reaches the browser, no Redis/disk serialisation or pickle; the offered ids still accept the value |
| 1.1106 | A table on a dashboard or in a raw page restores its rows | ui.embed in a raw page, a @ui.dashboard and an embedded model table each compile a hook that sends their restore whenever is_hydrated turns on; restore reads the rows again |

### Batch 1es — lex.ui: a foreign key shows the related record's name, in a model table, a run's history and its facts ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1026 – 1.1027 |
| Type | E |
| Files covered | `lex/lex_app/reflex/data.py` (`shown_field`, `lex_columns`, `lex_grid_columns`, `LexTableState` ordering), `lex/lex_app/reflex/ui/pages/tables.py`, `lex/lex_app/reflex/ui/pages/calculation.py` (`_value`, `_inputs_shown`), `lex/lex_app/reflex/ui/context.py` (`Api.list(fields=)`) |
| Test file | `lex/test_project/tests/init/test_1es_ui_foreign_key_names.py` |
| Test classes | `TestCluster01es_ForeignKeyNames` (1.1026–1.1027) |
| Fixtures | `E2ETestCase` with `UI_FK_MODELS` (`UiCustomer`, `UiCustomerReport`, new in `tests/init/models.py`); `ViewsClient` from `_ui_calc_aids` |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

Section 5.15 of `docs/superpowers/specs/2026-11-23-reflex-ui-tables-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1026 | A model table's foreign key shows the related record's name | column field customer__short_description headed Customer; rows carry names and ids through the real list view; desc sort sends -customer and returns beta first; lex_columns/lex_grid_columns; Api.list(fields=[customer]) keeps the name |
| 1.1027 | A calculation's history and run show the customer's name | the past runs' column is customer__short_description; the run's input fact and result fact read run[customer__short_description] |

### Batch 1et — lex.ui: every record through self.api.all, and a model table filtered by a range of days ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1028 – 1.1029 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/context.py` (`Api.all`, `ALL_LIMIT`, `ALL_PAGE`), `lex/lex_app/reflex/data.py` (`LexTableState.set_dates`, `date_lookups`, `table_state(date_lookups=)`), `lex/lex_app/reflex/ui/pages/tables.py` (model date filters; the export/totals refusal) |
| Test file | `lex/test_project/tests/init/test_1et_ui_api_all_and_model_dates.py` |
| Test classes | `TestCluster01et_ApiAllAndModelDates` (1.1028–1.1029) |
| Fixtures | httpx `MockTransport`; `_session`/`_in_thread` from 1cf; `ui.testing.Harness`; a recording API stand-in patched over `data.lex_api` |
| Tests landed | **3 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 2) |
| Status | ✅ Complete |

Section 5.15 of `docs/superpowers/specs/2026-11-23-reflex-ui-tables-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1028 | self.api.all reads every record in a stable order up to a ceiling | 2,345 rows once and in order; pages 1-3 of 1,000 with ordering amount,id; count; ALL_LIMIT refusal after the first page with the count; a rows table over it builds with export and totals; a model table's totals refusal names self.api.all |
| 1.1029 | A model table filters a date field by a range of days | date_lookups event_at -> event_at__date; the picker in the toolbar; event_at__date__gte/lte sent; a field that is no date filter ignored; a malformed day dropped; clear_filters removes the range |
| 1.1114 | Page turns, sorts, filters and searches read the kept rows | 60 rows: the handler asked on open, after a handler of its state, on a new visit and after the idle time, never per page/sort/filter/search among rows; a searching handler once per search; rows in no stored state |

### Batch 1eu — lex.ui frame: areas nav= does not list follow the listed ones; a typo is still refused ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1030 |
| Type | U |
| Files covered | `lex/lex_app/reflex/shell.py` (`check_nav`, `check_area`, `_raw_areas`, `_areas`), `lex/lex_app/reflex/ui/pages/frame.py` (`nav=`), `lex/lex_app/reflex/ui/pages/declare.py` (`finalize`) |
| Test file | `lex/test_project/tests/init/test_1eu_ui_frame_unlisted_areas.py` |
| Test classes | `TestCluster01eu_FrameUnlistedAreas` (1.1030) |
| Fixtures | `FrameCase` and `_record` from 1eb |
| Tests landed | **1 pass / 0 fail** |
| Status | ✅ Complete |

Section 6.22 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1030 | Unlisted areas follow; a typo is still refused | finalize goes on with raw areas Admin, Tools unlisted; sections Orders, Admin, Tools; a ui.page in Admin listed there; nav=Ordres and a record page in Reprots refused, naming Orders, Admin, Tools |

### Batch 1ev — lex reflex check follows the project's own imports from its dashboards ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1031 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/checks.py` (`followed`, `_imported`, `_module_files`), `lex/lex_app/reflex/scaffold.py` (`check_paths`) |
| Test file | `lex/test_project/tests/init/test_1ev_reflex_check_follows_imports.py` |
| Test classes | `TestCluster01ev_CheckFollowsImports` (1.1031) |
| Fixtures | a project written into a temporary folder |
| Tests landed | **2 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 1) |
| Status | ✅ Complete |

Section 6.22 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1031 | The check follows the project's imports | paths: _dashboards, _reflex_structure.py, helpers.py, orders/__init__.py, orders/pages/__init__.py, orders/pages/tickets.py (not unused.py, not os/reflex/lex); one error in tickets.py: TicketsState.approve has no lex.ui decorator |
| 1.1122 | RFDS's lint reads only the modules that draw | lint --strict given the files importing reflex, rfds or lex.ui; a plain helper still read by lex.ui's checks |

### Batch 1ew — lex.ui pages: a closed section mounts what it holds when opened; a title from the state; actions ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1032 – 1.1033 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/kinds.py` (`section(title=, actions=)`, `Section.titled`, `_content`, `fixed`, `_render`), `lex/lex_app/reflex/ui/pages/forms.py` (a tab's section), `lex/lex_app/reflex/ui/pages/frame.py` (a navigation section) |
| Test file | `lex/test_project/tests/init/test_1ew_ui_section_opened_title_actions.py` |
| Test classes | `TestCluster01ew_SectionOpenedTitleActions` (1.1032–1.1033) |
| Fixtures | none |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

Section 6.22 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1032 | A closed section mounts its content when opened, its table at once | the chart under a cond on rfdsLexopened; the data table not; onClick sets it; an open section's chart not under the cond |
| 1.1033 | A section's title may be a state value, and it takes actions | form result: lines_title and rfds-section-actions with the button; record title, record actions, tab actions, a text in actions refused; nav section state title refused; a number title refused |

### Batch 1ex — lex.ui: a handler brings a section or a table into view -- ui.scroll_to ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1034 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/results.py` (`scroll_to`, `ScrollTo`, `split`, `to_events`), `lex/lex_app/reflex/ui/pages/kinds.py` (`section_anchor`, `table_anchor`, a titled section's id), `lex/lex_app/reflex/ui/pages/tables.py` (a rows table's id), `lex/ui.py` |
| Test file | `lex/test_project/tests/init/test_1ex_ui_scroll_to.py` |
| Test classes | `TestCluster01ex_ScrollTo` (1.1034) |
| Fixtures | none |
| Tests landed | **2 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 1) |
| Status | ✅ Complete |

Section 6.22 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1034 | A handler brings a section or a table into view | errors-found on a form's section and a record page's; the table's box id; run() results Toast then ScrollTo; to_events are scroll events with those ids; empty string, a number, an action refused |
| 1.1120 | Two sections of one title have two ids | errors-found and errors-found-2 once each; ui.scroll_to reaches the first |

### Batch 1ey — lex.ui pages: a tab shown only while the state says so -- visible= a state value on a tab ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1035 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/kinds.py` (`hide_tabs`, `tab_visible`, `Record._sections`), `lex/lex_app/reflex/ui/pages/forms.py` (`Form._tabs`) |
| Test file | `lex/test_project/tests/init/test_1ey_ui_tab_shown_by_state.py` |
| Test classes | `TestCluster01ey_TabShownByState` (1.1035) |
| Fixtures | none |
| Tests landed | **2 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 1) |
| Status | ✅ Complete |

Section 6.22 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1035 | A tab is drawn only while its state value is true | form tabs: figures trigger and panel under cond on has_figures, summary not; compiles; record tabs the same; record without tabs refused pointing to tabs=True |
| 1.1121 | The open tab falls back, and a changed RFDS is said | the tabs' value is the first tab while the open one's state is false; a component without RFDS's tabs refused loudly |

### Batch 1fa — lex.ui pages: more than four tables on a record page refused in lex.ui's words, with the way out ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1037 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/kinds.py` (`Record._at_most_tables`) |
| Test file | `lex/test_project/tests/init/test_1fa_ui_record_table_limit.py` |
| Test classes | `TestCluster01fa_RecordTableLimit` (1.1037) |
| Fixtures | none |
| Tests landed | **2 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 1) |
| Status | ✅ Complete |

Section 6.22 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1037 | More than four tables is refused with the way out | four compile; five refused with and without tabs: slot sections, 5 tables in Lines (2), Invoices, Payments, Shipments, at most 4, with tabs=True too, a page of their own, ui.link to order_invoices; no 'use tab navigation' |
| 1.1119 | Tables inside a switch or an each are counted | every switch case counts as RFDS counts it: 7 refused in lex.ui's words, 3 built; a table per item of ui.each refused as any number |

### Batch 1ez — lex.ui forms: a field of several choices can be emptied at once -- its Clear ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1036 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/forms.py` (`Field` input for `kind="choices"`) |
| Test file | `lex/test_project/tests/init/test_1ez_ui_choices_clear.py` |
| Test classes | `TestCluster01ez_ChoicesClear` (1.1036) |
| Fixtures | none |
| Tests landed | **1 pass / 0 fail** |
| Status | ✅ Complete |

Section 6.22 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1036 | Several choices can be emptied at once | Clear for regions (multi-select) and kinds (checkbox group) under a cond, none for main; the multi-select compiled; onClick sets the client state to []; .length > 0 |

### Batch 1fb — ui.testing: drive a searched field, seed a private value as gone, test against lex-app's API in-process ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1038 – 1.1040 |
| Type | U (1.1038-1.1039), E (1.1040) |
| Files covered | `lex/lex_app/reflex/ui/testing.py` (`search`, `Harness.search`, `Harness.set_fields`, `lex_api`, `LexViews`), `lex/test_project/tests/init/_ui_calc_aids.py` (`ViewsClient` is now `testing.LexViews`) |
| Test file | `lex/test_project/tests/init/test_1fb_ui_testing_search_gone_api.py` |
| Test classes | `TestCluster01fb_TestingHelpers`, `TestCluster01fb_LexApiInProcess` (1.1038–1.1040) |
| Fixtures | `E2ETestCase` with `UI_FK_MODELS` (1.1040) |
| Tests landed | **4 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 3) |
| Status | ✅ Complete |

Section 6.22 of `docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1038 | A test drives a searched field | matches Customer 001..009 with value and label only; an unsearched key refused |
| 1.1039 | A private value is seeded as gone without a logged error | no WARNING log while seeding GONE; refused with the gone sentence; a seeded value read |
| 1.1040 | self.api is answered by lex-app's views in-process | Acme Ltd, Gamma Ltd from a real list with search; calls == GET /api/model_entries/uicustomer/list |
| 1.1113 | The handler's user is the user the API acts as | lex_api(client) with user= another than the client's: the first call refused with user='e2e_user' to write; the same user answered |

### Batch 1fc — ui.testing: an event that cannot run fails the test instead of hanging it ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1131 – 1.1132 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/testing.py` (`Harness.send`, `_Watched`, `SEND_TIMEOUT_SECONDS`) |
| Test file | `lex/test_project/tests/init/test_1fc_ui_harness_fails_fast.py` |
| Test classes | `TestCluster01fc_HarnessFailsFast` (1.1131–1.1132) |
| Fixtures | `SimpleTestCase` with `ui.testing.Harness` |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-27 section 6.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1131 | A dead processor fails the awaiting test | the queue task has died with a KeyError: awaiting the event's future raises that KeyError within 5 s |
| 1.1132 | A stuck event fails after SEND_TIMEOUT_SECONDS | with the timeout at 0.2 s, await and wait_all both raise AssertionError "State.never did not finish within 0.2 s" |

### Batch 1fd — ui.workspace: an area per tab and person, reached from handlers, dropped on the private rules and never while pinned ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1133 – 1.1142 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/workspace.py`, `lex/lex_app/reflex/ui/private.py` (shared budget, forget), `lex/lex_app/reflex/ui/state.py` (`self.workspace`) |
| Test file | `lex/test_project/tests/init/test_1fd_ui_workspace_areas.py` |
| Test classes | `TestCluster01fd_WorkspaceAreas` (1.1133–1.1142) |
| Fixtures | `SimpleTestCase` with `ui.testing.Harness` and `ui.testing.run` |
| Tests landed | **12 pass / 0 fail** (1.1142 has three tests) |
| Status | ✅ Complete |

Spec 2026-11-27 section 4.3.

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

### Batch 1fe — ui.workspace claims: one operation at a time in a tab or across a person's tabs; re-entrant, waiting, pinning ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1143 – 1.1147 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/workspace.py` (`Operation`, `Area.claim`, `try_take`, `release`, `busy_message`) |
| Test file | `lex/test_project/tests/init/test_1fe_ui_workspace_claims.py` |
| Test classes | `TestCluster01fe_Claims` (1.1143–1.1147; 1.1147 has three tests: pinning, a doomed area, an expired area) |
| Fixtures | `SimpleTestCase` with `mock.patch` of `context.active` |
| Tests landed | **7 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-27 section 4.4.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1143 | A claim excludes its own name, not another name | B refused "write" with the tab sentence; "read" granted |
| 1.1144 | wait= waits for the release, then grants | B claims with wait=2 while A releases after 0.2 s: granted after 0.1-1.5 s |
| 1.1145 | scope="user" spans the person's tabs | anna's other tab is refused with the other-tabs sentence; bob's area is granted |
| 1.1146 | The holder may claim again | a nested claim by A is granted, B stays refused after the inner block, and is granted after the outer one |
| 1.1147 | A claim pins its area | the area survives a sweep past its idle time during the claim and is dropped by the next sweep after release |

### Batch 1ff — ui.workspace staged files: private 0700 directories, max_mb in words, gone with the area, dead processes swept at start-up; the one-process warning ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1148 – 1.1154 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/workspace.py` (`StagedFile`, `Area.stage_file/files/file/path_of/remove_file`, `root`, `sweep_dirs`, `warn_if_many_processes`), `lex/lex_app/reflex/ui/runs.py` (`heartbeat`) |
| Test file | `lex/test_project/tests/init/test_1ff_ui_workspace_files.py` |
| Test classes | `TestCluster01ff_StagedFiles` (1.1148–1.1154) |
| Fixtures | `SimpleTestCase` with a temporary `LEX_UI_WORKSPACE_DIR` (patched before anything is made); a disk lock (`.alive`) per process folder |
| Tests landed | **11 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-27 section 4.5.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1148 | Three input kinds are staged alike | bytes, a binary file and an iterator give the right name, size and bytes back; files lists all three |
| 1.1149 | Private directories outside Reflex's uploads; a link or foreign root refused | a symlinked or foreign-owned root raises naming LEX_UI_WORKSPACE_DIR; path is LEX_UI_WORKSPACE_DIR/<process>/<area>/<file>; area, process and root directories are 0700; not in rx.get_upload_dir() |
| 1.1150 | max_mb refused in words, nothing left; two writers cannot both take the room | of two simultaneous 0.6 MB writes exactly one is refused; a second 0.6 MB file is refused with the over-its-limit-of-1-MB sentence, no partial file; replacing the same name is allowed |
| 1.1151 | Names never carry path parts | ../x, a/b, a\\b, empty and .. raise ValueError; nothing is written |
| 1.1152 | Files leave with their area | remove_file deletes one file; drop() deletes the area's directory; a write in progress when its area is dropped is refused as gone and leaves no file; the drop removes the folder the area made, creates nothing, and cannot raise |
| 1.1153 | Start-up sweep removes dead processes' directories | a folder whose `.alive` lock is held stays although the heartbeat says dead; an old dead one is removed; live, fresh and own stay; nothing is swept or made when no workspace is declared |
| 1.1154 | One warning for several backend processes | none with 1 worker; one naming 5 backend processes and the reload with 5; an unreadable count is no warning and no failure |

### Batch 1fg — ui.download(file=): a staged file streamed to its owner only; 404 for anyone else, an expired link or a dropped area ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1155 – 1.1159 |
| Type | E |
| Files covered | `lex/lex_app/reflex/ui/workspace.py` (`issue_link`, `serve`, `FILES_PREFIX`, `LINK_SECONDS`), `lex/lex_app/reflex/ui/results.py` (`download`), `lex/lex_app/reflex/session.py` (`transformer`) |
| Test file | `lex/test_project/tests/init/test_1fg_ui_workspace_downloads.py` |
| Test classes | `TestCluster01fg_Downloads` (1.1155–1.1159) |
| Fixtures | `SimpleTestCase`, a temporary `LEX_UI_WORKSPACE_DIR`, lex-app's ASGI layer around an empty Starlette app through `TestClient` with `session._request_principal` replaced |
| Tests landed | **5 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-27 section 4.5.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1155 | The owner gets the bytes, streamed, as an attachment | 200, the bytes, Content-Disposition attachment with the name, Cache-Control no-store |
| 1.1156 | Anyone else gets 404 with an empty body | another person and an anonymous request: 404, empty body, no-store |
| 1.1157 | Expired, unknown and dropped links 404 | past 15 minutes, an id never issued, and a link of an area dropped at sign-out each 404; the dropped area's links are forgotten |
| 1.1158 | ui.download(file=handle) from a handler | one download whose url holds the FILES_PREFIX link and whose filename is the staged name; the link serves its owner |
| 1.1159 | ui.download takes one form | a name instead of a handle raises TypeError; file= with url= raises ValueError; file= with filename= raises ValueError |

### Batch 1fh — ui.Stopped: Stop raised into a job's body between units; caught, re-raised, never swallowed; no yield after it ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1160 – 1.1163 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`Stopped`, `_drive`, `_Reporter`, `_Return`, the action/load/job consumers), `lex/ui.py` (`Stopped`) |
| Test file | `lex/test_project/tests/init/test_1fh_ui_job_stopped.py` |
| Test classes | `TestCluster01fh_Stopped` (1.1160–1.1163) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, jobs working in 20 ms units, Stop sent with `ui_cancel` |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-27 section 5.4.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1160 | Caught and recorded | the body records how many units it did not reach (1-49), returns a sentence shown as an info toast; the run is not running and not failed |
| 1.1161 | Re-raised, and not swallowed by `except Exception` | re-raising ends the run stopped, not failed; a body catching Exception never sees the stop; ui.Stopped subclasses GeneratorExit |
| 1.1162 | No yield after the stop | a body that yields again fails with "Something went wrong" and a reference; the log says it went on after it was stopped |
| 1.1163 | self.progress raises ui.Stopped | a plain body reporting through self.progress catches ui.Stopped, records the step, returns a sentence shown as an info toast; not failed |

### Batch 1fi — @ui.job(workspace=, claim=, one_at_a_time=, wait=): the area pinned while it runs; claims refused in the job's words; bad combinations stop start-up ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1164 – 1.1168 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`job`: `workspace=`, `claim=`, `one_at_a_time=`, `wait=`, `_JOB_WORKSPACE`) |
| Test file | `lex/test_project/tests/init/test_1fi_ui_job_workspace_claims.py` |
| Test classes | `TestCluster01fi_JobClaims` (1.1164–1.1168) |
| Fixtures | `SimpleTestCase`, `testing.Harness` (two tabs for 1.1166), a threading gate holding the write job open |
| Tests landed | **5 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-27 sections 5.1-5.2.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1164 | Pinned while it runs | sign-out mid-run leaves the job's area and its values in place; the body's self.workspace(TOOL) is that pinned area, its read and write succeed and the run does not fail; the area is dropped when the run ends |
| 1.1165 | A shared claim is refused in the job's words | a read job naming the write's claim is refused "Send the plan is running in this tab. Try again when it has finished." and does not run; the refused start let go of its pin, and nothing pins the area after the end |
| 1.1166 | one_at_a_time="user" spans tabs | the same job pressed in the person's second tab is refused "... is running in another of your tabs" |
| 1.1167 | wait= waits; the claim is released | a start with wait=2 runs once the write ends; afterwards the claim is free; a failing body also releases its pin and claim |
| 1.1168 | Bad combinations stop start-up | claim= without workspace=, one_at_a_time="all", wait=-1 and a workspace= that is not a ui.workspace each raise, naming the option; a workspace= or confirm= job whose qualified name another module's job already has raises ValueError naming both modules, the same module again is allowed |

### Batch 1fj — @ui.job outcomes: done, failed, stopped and interrupted recorded in the area, shown by ui.outcome without being stored, handed to on_end ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1169 – 1.1175 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`job`: the recorded ending, `on_end=`; `Outcome.reference`), `lex/lex_app/reflex/ui/pages/jobparts.py` (`OutcomeView`, `ui.outcome`), `lex/lex_app/reflex/ui/workspace.py` (`Ending`, `record_ending`, `ending_of`), `lex/lex_app/reflex/ui/runs.py` (`sweep`, `mark_started`: `ui_interrupted`) |
| Test file | `lex/test_project/tests/init/test_1fj_ui_job_outcome.py` |
| Test classes | `TestCluster01fj_Outcome` (1.1169–1.1175) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, `runs.sweep` with a gone boot (1.1174) |
| Tests landed | **7 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-27 sections 5.5 and 5.7.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1169 | A done run is recorded with its message | status "done", the returned toast's words "All 12 units sent.", no reference, ended in UTC |
| 1.1170 | A failed run keeps its reference; a refusal its own words | an error: status "failed", the message the person was shown, with the incident reference inside it; a ui.Refuse in the body: "failed", "Nothing to send.", no reference |
| 1.1171 | on_end runs after each end | on_end="after" gets a dict (status, message, reference, ended in UTC) after a done and a failed end, in order; a claim= job's on_end runs once the run is wound up (not running, claim free); a state whose job's on_end names no @ui.action of it is refused at class creation with a TypeError naming the job and the name |
| 1.1172 | ui.outcome's state reads it and never stores it | OutcomeView.load shows the ending's message and status; the pickled state does not contain the message; restore after a reconnect reads it again |
| 1.1173 | A stopped run keeps the body's words | a body catching ui.Stopped and returning "Stopped. The rest was not sent." is recorded "stopped" with those words; on_end gets one "stopped" entry; the job is neither failed nor running |
| 1.1174 | The restart notice | runs.sweep of a gone boot records "This run was interrupted when the server restarted." for the workspace job only; OutcomeView shows it as "interrupted"; on_end does not run; the next start clears the notice |
| 1.1175 | ui.outcome needs workspace= | ui.outcome of a job without workspace= raises a TypeError naming workspace= and ui.failed/ui.running; ui.outcome of a workspace job builds inside a section; on_end=print raises a TypeError naming @ui.action |

### Batch 1fk — @ui.job(confirm=ui.review(...)): facts from the server, boxes and word checked there, a one-time key spent once; nothing runs without it ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1176 – 1.1183 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/review.py` (`review`, `summary`, `issue`, `arm`, `live`, `cancel`, `spend`), `lex/lex_app/reflex/ui/handlers.py` (`job`: `confirm=` validation, the key spent, `reviewed=`; `job_handler`), `lex/lex_app/reflex/ui/pages/jobparts.py` (`ReviewView`, `review_dialog`), `lex/lex_app/reflex/ui/pages/vocab.py` (`Button.click`) |
| Test file | `lex/test_project/tests/init/test_1fk_ui_job_review.py` |
| Test classes | `TestCluster01fk_Review` (1.1176–1.1183) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, `review._now` patched (1.1180), `kinds.record` built with `Build` (1.1183) |
| Tests landed | **8 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-27 section 5.3.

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

### Batch 1fl — ui.workspace against a real server: a 300 MB download under 50 MB memory growth; a reload re-attaches to a running job ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1184 – 1.1185 |
| Type | E (1.1184: a uvicorn process and httpx over 127.0.0.1), U (1.1185: `testing.Harness`) |
| Files covered | `lex/lex_app/reflex/ui/workspace.py` (`stage_file`, `issue_link`, `serve`), `lex/lex_app/reflex/session.py` (`transformer`), `lex/lex_app/reflex/ui/state.py` (`ui_open`, `ui_cancel`), `lex/lex_app/reflex/ui/handlers.py` (job progress and outcome), `lex/lex_app/reflex/ui/pages/jobparts.py` (`OutcomeView`) |
| Test file | `lex/test_project/tests/init/test_1fl_ui_workspace_real_server.py` (server: `_1fl_workspace_server.py`, not collected) |
| Test classes | `TestCluster01fl_RealServer` (1.1184–1.1185) |
| Fixtures | `SimpleTestCase`; 1.1184: a subprocess running uvicorn on a free port with `LEX_UI_WORKSPACE_DIR` in a temp dir, `session._request_principal` replaced in that process by a header check, killed and the 300 MB removed in a `finally`; 1.1185: `testing.Harness`, `handlers.register_page("/tool")` |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-27. No browser, no Chrome, no Playwright, no `reflex run` on this machine (a GPU reset kills its desktop): the reload in 1.1185 is simulated by re-hydrating the same tab token (`hydrate`, `set_is_hydrated`) on a new socket id and sending the page's `ui_open` again, as Reflex does on a reload. 1.1184 measured a server VmRSS of 254.9 MB before and 260.6 MB at peak (growth 5.7 MB) for 314572800 bytes; with `serve` changed to read the file whole the growth was 300 MB and the test failed.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1184 | A 300 MB staged file downloads with less than 50 MB of server memory growth | 300 MB staged from 1 MB chunks in the server process; an anonymous request gets 404 and an empty body; anna's download is 200 with 300 * 1024 * 1024 bytes read in 1 MB chunks; peak VmRSS minus VmRSS before the download < 50 MB |
| 1.1185 | A reload while a job runs shows its progress and its Stop, then its outcome | once "Step 2" shows, the tab reloads (same token, new socket, hydrate and ui_open again): the job is still in ui_running, its progress not below what was shown and its "Step N" message kept, not failed; ui_cancel stops it: not running, not failed; OutcomeView.load shows status "stopped" with the job's words |

### Batch 1fm — A lex.ui page drops what it showed when the tab opens another page; shared, kept and job-held states stay ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1186 – 1.1193 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/leave.py` (learning a page's states, `on_open`, `reset_left`, `after_job`), `lex/lex_app/reflex/ui/state.py` (`ui_open`, `ui_left`, `keep=` on the class), `lex/lex_app/reflex/ui/pages/declare.py` (`ui.page(keep=, on_leave=)`, `finalize`), `lex/lex_app/reflex/shell.py` (`lex_page`: a raw page's states), `lex/lex_app/reflex/ui/handlers.py` (job wind-up) |
| Test file | `lex/test_project/tests/init/test_1fm_ui_leave.py` |
| Test classes | `TestCluster01fm_Leave` (1.1186–1.1193) |
| Fixtures | `SimpleTestCase`, `testing.Harness` (pages opened with `ui_open` on a socket id; a reload is a new socket id), pages declared with `@ui.page` and registered by `declare.finalize`, a raw `lex_page` built as Reflex compiles it |
| Tests landed | **8 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family A). No browser, no `reflex run`: every scenario runs through `testing.Harness` or a page build.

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

### Batch 1fn — A load or table still reading after slow_after says so, with Try again; a failure in place has Try again ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1194 – 1.1198 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`load`: the slow mark, a newer run wins; `_drive(slow_after=)`), `lex/lex_app/reflex/ui/state.py` (`ui_retry`, `ui_slow`), `lex/lex_app/reflex/ui/pages/kinds.py` (`states`, `ui.section(slow_after=)`), `lex/lex_app/reflex/ui/pages/declare.py` (`ui.page(slow_after=)`), `lex/lex_app/reflex/ui/pages/tables.py` (`slow_notice`), `lex/lex_app/reflex/data.py` (`ReadAgain.retry`) |
| Test file | `lex/test_project/tests/init/test_1fn_ui_load_slow_retry.py` |
| Test classes | `TestCluster01fn_SlowAndRetry` (1.1194–1.1198) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, loads held by `threading.Event`s, pages declared with `@ui.page(slow_after=0.2)` and registered by `declare.finalize`; built parts rendered with `str()` |
| Tests landed | **5 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family A). No browser, no `reflex run`: every scenario runs through `testing.Harness` or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1194 | The slow notice comes after slow_after | no mark at 0.1 s; ui_slow["SlowReport.open"] true past 0.2 s; gone, and the page loaded, once the load finished |
| 1.1195 | Try again restarts only that load | ui_retry with the load's id starts run 2; run 2's "run 2" stays after run 1 finishes later; no slow mark left; the section's load ran once; ui_retry naming another page's load starts nothing |
| 1.1196 | A failure in place has its reference and Try again | the section's failure is "Something went wrong. Reference: ..."; ui_retry clears it, the value is there and the load is loaded |
| 1.1197 | The built page says it and offers Try again | the page has the translated notice shown from ui_slow, Try again sending ui_retry with the page's and the section's load ids; on a dashboard Try again is the load; slow_after= 0, -1, "30", True are refused on the page and on the section |
| 1.1198 | A table says it and reads again | the table carries RFDS's deferred view with delayMs 12000 (section slow_after=12), the notice, Try again sending retry, keyed by retries; retry counts 1 and the rows handler is read again |

### Batch 1fo — Feedback parts: status and message tones from state, ui.messages, ui.note, ui.help and help=, ui.stat(s) ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1199 – 1.1204 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/vocab.py` (`status`, `toned`, `message`, `toned_message`, `messages`, `note`, `help_`, `help_tip`, `stat`, `stats`, `stats_bar`, `fact(help=)`, `button(help=)`), `lex/lex_app/reflex/ui/pages/kinds.py` (`section(help=)`, stats in a row), `lex/lex_app/reflex/ui/pages/tables.py` (status column on the same rule) |
| Test file | `lex/test_project/tests/init/test_1fo_ui_feedback_parts.py` |
| Test classes | `TestCluster01fo_FeedbackParts` (1.1199–1.1204) |
| Fixtures | `SimpleTestCase`; parts built with `Build` and rendered with `str()` |
| Tests landed | **6 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family A). No browser, no `reflex run`: every scenario runs through `testing.Harness` or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1199 | A status takes its tone from the value | cases for open/late with info/warning and their translated words, neutral otherwise; the table's status column has the same cases; the fixed form is one lozenge; tone= with tones=, a tone outside the five and words that are no dict are refused |
| 1.1200 | A message takes its tone from the state | a case per tone with RFDS's inline message in it, neutral otherwise; a fixed "blue" is refused |
| 1.1201 | Messages show one notice per line | the state's list is repeated in the browser with each line's text and tone, nothing while empty; fixed lines are translated in order; bad lines and a non-list are refused |
| 1.1202 | A note and a help | the note is RFDS's field-hint text with its value; the help is a toggletip named Help; their signatures are sentence, visible, values |
| 1.1203 | help= beside a fact, a button, a section | each has a toggletip named About <label>; the section's in its heading row, the record section's at its top; a field's help= stays the hint line; a third action with help= is refused |
| 1.1204 | Key figures | a stat is RFDS's KPI tile with its help; ui.stats is one metrics bar of two named by its label; two stats in a section are one bar; seven are refused; kind="bool", currency= without money and a list of facts are refused |

### Batch 1fp — ui.NotFound in a load: lex-app's not-found page for that address; in place or a toast elsewhere ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1205 – 1.1207 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/results.py` (`NotFound`), `lex/lex_app/reflex/ui/handlers.py` (`_classify`, load wind-up, `_toast`), `lex/lex_app/reflex/ui/state.py` (`error_page`), `lex/lex_app/reflex/shell.py` (`not_found_notice`) |
| Test file | `lex/test_project/tests/init/test_1fp_ui_not_found.py` |
| Test classes | `TestCluster01fp_NotFound` (1.1205–1.1207) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, `testing.run`, pages registered with `handlers.register_page` |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family A). No browser, no `reflex run`: every scenario runs through `testing.Harness` or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1205 | A page load that finds nothing shows the not-found page | ui_error is kind missing, the sentence, path /t1fp/reports/7; the browser goes to /ui-error; the outcome is missing with no reference |
| 1.1206 | Elsewhere it is said in place or as a toast | ui.NotFound() says "This does not exist, or no longer does."; an optional load's sentence is its failure in place and nothing redirects; an action's is a warning toast; ui.NotFound is a ui.Refuse |
| 1.1207 | The error page draws lex-app's not-found page | "Page not found", the not-found notice and Overview, the stored message, and "Try again" for errors |

### Batch 1fq — The leave reset, as reviewed: browser-stored fields and states the project does not own stay, raw pages are learned on first open, leaves reset in order, a late load is dropped ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1208 – 1.1212 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/leave.py` (`_kept_fields`, `_in_project`, `keep`, `page`/`raw_page`/`unknown`, `on_open`, `reset_left(number)`), `lex/lex_app/reflex/ui/state.py` (`ui_left(number)`, `_ui_leaving`), `lex/lex_app/reflex/shell.py` (`lex_page` registers its function) |
| Test file | `lex/test_project/tests/init/test_1fq_ui_leave_review_fixes.py` |
| Test classes | `TestCluster01fq_LeaveReviewFixes` (1.1208–1.1212) |
| Fixtures | `SimpleTestCase`, `testing.Harness` (openers sent back to back for 1.1210), pages declared with `@ui.page` and registered by `declare.finalize`, a raw `lex_page` never compiled, a raw state in a module registered as installed in site-packages |
| Tests landed | **5 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family A), section 4, review rulings R1-R4 and M1. Batch 1fm's 1.1193 no longer builds the raw
page by hand: the page is learned on its first open, as in production. Follow-ups F1-F4 are asserted inside 1.1208
(a load keeps browser-stored fields), 1.1209 (a warning, once; a page never learned resets nothing) and 1.1210 (ten
leaves queued: the oldest dropped without its reset).

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1208 | A leave never touches what the browser stores | Prefs.theme (local storage), panel (session storage) and seen (cookie) keep light, narrow, yes; note is reset |
| 1.1209 | A raw page that cannot be learned resets nothing | a lex_page whose function raises, never compiled: opening it from page A resets nothing of A, A's on_leave ran once, the failure is logged once at debug |
| 1.1210 | Two navigations before the first reset | B and C opened back to back: A's on_leave saw a-words and B's saw b-words, once each, before their resets; AView and BView reset, CView kept |
| 1.1211 | ui.keep and states the project does not own | @ui.keep Pinned, ui.keep(Remembered) and a site-packages LibCounter keep 4; the project's ProjectRaw is reset; ui.keep of a string, an object or a number is refused |
| 1.1212 | A load still running does not write after the reset | Mounted.open started on mount, the tab opens C, the load then ends with "late": Mounted.value stays "" |

### Batch 1fr — ui.dialog and ui.button(opens=): a dialog declared once, checked on the server before it opens, its submit checked as a form's ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1213 – 1.1217 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/dialogs.py` (`Dialog`, `dialog`, `opened`, `registered`), `lex/lex_app/reflex/ui/state.py` (`ui_dialog`), `lex/lex_app/reflex/ui/pages/vocab.py` (`button(opens=)`, `Button.click`, `runs_handler`) |
| Test file | `lex/test_project/tests/init/test_1fr_ui_dialog.py` |
| Test classes | `TestCluster01fr_Dialog` (1.1213–1.1217) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, parts built with `ui.embed` and `ui.dashboard` |
| Tests landed | **5 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family B). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run` or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1213 | A declared dialog is drawn once and opened by its button | RFDS dialog titled, the note, the field, Save and Cancel; the form sends the row's value then the form; the field reset on mount; an information dialog has one Close; one dialog per button as written |
| 1.1214 | The check runs on the server before the dialog opens | row 2: check ran with 2, deadline 2026-12-02, open; row 9: the refusal is a toast, closed, ui.failed holds it; an unknown id opens nothing |
| 1.1215 | The submit is checked as a form and closes on success | empty: field message, still open; refused: in the dialog, still open; good: saved key and date, closed; a job's dialog closes when it starts |
| 1.1216 | A dialog declared wrongly is refused with what to write | no title, fields without submit, submit without fields, a job as check, opens= with to=/confirm=, opens= of something else, a button in the body, a submit without values |
| 1.1217 | In a page header menu the entry opens the same dialog | two dialog ids sent by the record's menu entries; two dialogs beside the page |

### Batch 1fs — ui.confirm: a button's question with what will happen, "This cannot be undone." and ticks the server counts ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1218 – 1.1220 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/vocab.py` (`Confirm`, `confirm`, `check_question`), `lex/lex_app/reflex/ui/pages/forms.py` (`dialog`, `_acknowledged`, `acknowledged`), `lex/lex_app/reflex/ui/state.py` (`ui_confirm`) |
| Test file | `lex/test_project/tests/init/test_1fs_ui_confirm.py` |
| Test classes | `TestCluster01fs_Confirm` (1.1218–1.1220) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, tables built with `ui.embed` |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family B). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run` or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1218 | The question shows what will happen and that it cannot be undone | the plain question as before; the note, "This cannot be undone." and the danger tone |
| 1.1219 | The ticks are counted on the server before the handler runs | one box: nothing deleted, open, the missing box's message; both: row 2 deleted once, closed; a confirm for a dialog not open runs nothing |
| 1.1220 | A confirm declared wrongly is refused | no question mark, "Are you sure?", empty acknowledgement, irreversible not a bool, a button in the body, acknowledge= with ask= |

### Batch 1ft — A richer ui.review (value parts, a skipped fold, a note kept with the key) and ui.results, recorded with the outcome ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1221 – 1.1224 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/review.py` (`summary(skipped=)`, `review(note=)`, `arm(note=)`, `note_of`), `lex/lex_app/reflex/ui/pages/jobparts.py` (`ReviewView`, `review_dialog`, `ResultsView`, `results_dialog`, `Outcome`), `lex/lex_app/reflex/ui/results.py` (`results`), `lex/lex_app/reflex/ui/handlers.py` (`_shown`, job `note=`), `lex/lex_app/reflex/ui/workspace.py` (`Ending.items`), `lex/lex_app/reflex/shell.py` (`lex_chrome`) |
| Test file | `lex/test_project/tests/init/test_1ft_ui_review_body_results.py` |
| Test classes | `TestCluster01ft_ReviewBodyResults` (1.1221–1.1224) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, `testing.run`, a `ui.workspace` area |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family B). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run` or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1221 | The summary shows any value parts and a skipped fold | facts Plan and Bank; items message, stat, note, message in order; skipped Invoice 3; none stored; the fold and the note field drawn |
| 1.1222 | The note is required and handed on from the key | empty: note_error, nothing sent; with the note: sent once with it; the job's straight event with a made-up note runs nothing; missing parameter and non-text note refused |
| 1.1223 | Results open a dialog and are recorded with the outcome | ResultsView open with title and items, not stored; ending done with the items; OutcomeView shows them; an action's results; a load's results fail; bad items refused |
| 1.1224 | lex-app's frame holds the results dialog once | one ResultsView dialog with its title and Close in lex_chrome |

### Batch 1fu — exclusive=True: one operation at a time on a page, other presses refused and greyed with the reason, a working line after a second ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1225 – 1.1228 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`action/job(exclusive=)`, `_exclusive_*`), `lex/lex_app/reflex/ui/state.py` (`ui_exclusive`, `_ui_exclusive`, `ui_open`), `lex/lex_app/reflex/ui/runs.py` (`sweep`), `lex/lex_app/reflex/ui/pages/vocab.py` (`exclusive_why_not`, `holds_exclusive`), `lex/lex_app/reflex/ui/pages/kinds.py` (`working_line`) |
| Test file | `lex/test_project/tests/init/test_1fu_ui_exclusive.py` |
| Test classes | `TestCluster01fu_Exclusive` (1.1225–1.1228) |
| Fixtures | `SimpleTestCase`, `testing.Harness` (a job held at a threading.Event), pages built with `ui.dashboard` |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family B). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run` or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1225 | Other presses are refused while it runs | ui_exclusive names Send the plan; Rename, Export and the Note dialog refused with the toast; nothing ran; after the run {} and Rename runs |
| 1.1226 | The working line comes after a second | working "" at once, "yes" after 1.3 s; an exclusive action holds then frees the page |
| 1.1227 | Another page of the tab is not held | on /other ui_exclusive {} and Rename runs; back on /plan the hold shows again |
| 1.1228 | The page greys its other buttons with the reason | the reason sentence, each button's key compared, the working line; none on a page without; bad exclusive= refused |

### Batch 1fv — ui.lines: success only is one toast; other lines wait in the page under the button's section, never stored, gone with the next run or visit ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1229 – 1.1232 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/results.py` (`line`, `lines`, `to_events`), `lex/lex_app/reflex/ui/handlers.py` (`_shown`, `_lines_shown`), `lex/lex_app/reflex/ui/runs.py` (`mark_started`), `lex/lex_app/reflex/ui/state.py` (`ui_lines`, `__getstate__`, `ui_open`), `lex/lex_app/reflex/ui/pages/vocab.py` (`LinesOf`, `lines_of`, `lines_for`), `lex/lex_app/reflex/ui/pages/kinds.py` (placement) |
| Test file | `lex/test_project/tests/init/test_1fv_ui_lines.py` |
| Test classes | `TestCluster01fv_Lines` (1.1229–1.1232) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, `testing.run`, parts built with `Build` |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family B). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run` or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1229 | Lines that are all success are one toast | one success toast; nothing waits in the page |
| 1.1230 | Other lines wait in the page until the next run or visit | three lines (error as danger), no toast, not stored; gone after a quiet run and after a new visit |
| 1.1231 | A job yields lines and a load toasts them | the job's warning under its key; the load's line a warning toast |
| 1.1232 | Sections and pages place the lines of their buttons | a section shows its button's lines once at its top, not twice when placed by hand; a record's header both handlers'; none without buttons; bad arguments refused |

### Batch 1fw — latest=True: a new start stops the running run and discards it; only the newest writes ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1233 – 1.1235 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`job(latest=)`, superseded runs), `lex/lex_app/reflex/ui/runs.py` (`Run.superseded`, `supersede`) |
| Test file | `lex/test_project/tests/init/test_1fw_ui_job_latest.py` |
| Test classes | `TestCluster01fw_Latest` (1.1233–1.1235) |
| Fixtures | `SimpleTestCase`, `testing.Harness` (runs held at threading.Events), a `ui.workspace` area |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family B). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run` or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1233 | A newer run stops the older and only it writes | result b, one toast Found b, outcome done Found b, nothing running |
| 1.1234 | A restart with the same values is not ignored | two starts of a; quiet_search: result y, one toast Found y |
| 1.1235 | Without latest a repeat is still ignored | one run of plain; latest= not a bool refused |

### Batch 1fx — ui.toast(action=ui.button(...)): a toast's button runs a handler with its values, as the button would ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1236 – 1.1237 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/results.py` (`toast(action=)`, `_toast_action`, `to_events`) |
| Test file | `lex/test_project/tests/init/test_1fx_ui_toast_action.py` |
| Test classes | `TestCluster01fx_ToastAction` (1.1236–1.1237) |
| Fixtures | `SimpleTestCase`, `testing.run`, `testing.Harness` |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family B). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run` or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1236 | The toast carries the handler with the row's value | (Undo, restore, (7,)); RFDS action with restore and 10000 ms; with the permission 7 restored, without it denied |
| 1.1237 | A toast button that cannot work is refused | a link, to=, confirm=, opens=, visible=; link= and action= together |

### Batch 1fy — ui.menu, ui.reveal and ui.section(hidden=True): a "More" menu and panels shown on demand, per visit ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1238 – 1.1240 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/vocab.py` (`Menu`, `menu`, `Reveal`, `reveal`), `lex/lex_app/reflex/ui/pages/kinds.py` (`section(hidden=)`, `titled`, `fixed`, `Kind._buttons`), `lex/lex_app/reflex/ui/state.py` (`ui_reveal`, `ui_conceal`, `ui_revealed`, `ui_open`) |
| Test file | `lex/test_project/tests/init/test_1fy_ui_menu_reveal.py` |
| Test classes | `TestCluster01fy_MenuReveal` (1.1238–1.1240) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, parts built with `ui.embed` and `ui.dashboard` |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family B). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run` or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1238 | A menu holds buttons, links and reveals | RFDS menu, trigger More, four entries: handler, question, link, ui_reveal; in actions= too; refused in page actions, in a row, with wrong items |
| 1.1239 | A hidden section shows when revealed and hides again | drawn while ui_revealed holds corrections, Close sends ui_conceal; reveal, conceal, new visit |
| 1.1240 | Hidden and reveal refuse what cannot work | a record's hidden section, a state title, collapsed=, an empty reveal refused; a page's reveal sends ui_reveal |

### Batch 1fz — Family B as reviewed: guarded dialogs and confirmations run only by a one-time key, the page hold under load and per page, lines that survive storage or become toasts ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1241 – 1.1247 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/review.py` (`guard`, `bound_call`, `arm_for`, `spend_bound`), `lex/lex_app/reflex/ui/state.py` (`ui_ask`, `ui_dialog`, `ui_dialog_submit`, `ui_confirm`, `_ui_exclusive` per page, `_ui_lines_keys`), `lex/lex_app/reflex/ui/handlers.py` (`_spend_guard`, `_exclusive_*`, job `latest=` checks, `_lines_shown`), `lex/lex_app/reflex/ui/runs.py` (`lines_write`, `lines_clear`, `lines_clear_all`), `lex/lex_app/reflex/ui/pages/vocab.py` (`slot`, `has_slot`) |
| Test file | `lex/test_project/tests/init/test_1fz_ui_actions_review_fixes.py` |
| Test classes | `TestCluster01fz_ReviewFixes` (1.1241–1.1247) |
| Fixtures | `SimpleTestCase`, `testing.Harness` (jobs held at threading.Events, a claim held by a third job, the state pickled and its lines left out as the store leaves them), `testing.run` |
| Tests landed | **7 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family B). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run` or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1241 | A guarded handler runs only by its dialog's key | straight submit: nothing saved, the stale sentence; through the dialog: saved once; repeat ignored; check refusing when sent: nothing, closed; ui_ask opens no ui.dialog; Purge straight nothing, confirmed once, again nothing |
| 1.1242 | Two quick presses start one exclusive run | the job that waited for a claim past its first look is refused "Please wait: Second is running." |
| 1.1243 | Each page keeps its own hold | /b's run starts and ends; /a still held by first() and shown on /a |
| 1.1244 | Lines survive a stored round trip | keys stored without text; a clear after storage sends ui_lines without Say one, with Say two's |
| 1.1245 | Lines without a place are toasts | a row action's warning and info lines are two toasts, nothing in ui_lines; a calm action has its slot |
| 1.1246 | Inert combinations are refused and the holder is ignored | latest= with exclusive=, limit=1, claim= refused saying why; first(2) while first(1) holds: nothing |
| 1.1247 | The hold ends however the run ends | after a failing and a stopped exclusive run: no hold, none shown |

### Batch 1ga — Family B as re-reviewed: lines only where the page has a place for them, guarded handlers never shared, a used review refused late says to open it again ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1248 – 1.1250 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/vocab.py` (`page_built`, `slot`, `has_slot`, `button` guard/plain), `lex/lex_app/reflex/ui/pages/kinds.py` (`Kind.build`), `lex/lex_app/reflex/ui/review.py` (`guard`, `plain`), `lex/lex_app/reflex/ui/pages/dialogs.py` (`dialog`), `lex/lex_app/reflex/ui/pages/forms.py` (`form`), `lex/lex_app/reflex/ui/results.py` (toast `action=`), `lex/lex_app/reflex/ui/handlers.py` (`_lines_shown`, `_late_refusal`) |
| Test file | `lex/test_project/tests/init/test_1ga_ui_actions_second_review.py` |
| Test classes | `TestCluster01ga_SecondReview` (1.1248–1.1250) |
| Fixtures | `SimpleTestCase`, `testing.Harness` (pages built with routes, a raw page never built, a claim held by another job), declarations in order |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family B). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run` or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1248 | Lines go only to a page that has a place for them | on a row-action page and on a raw page: two toasts, ui_lines empty; on the page with the section: in ui_lines under the handler's key |
| 1.1249 | A guarded handler is never shared, whatever comes first | plain then dialog, dialog then button/form/ask=/toast action, two checks, ticks then plain, plain then ticks: each refused saying what to write; the same check or confirmation twice allowed |
| 1.1250 | A used review refused at the last check says to open it again | send never starts; "Please wait: Rebuild is running. Open the review again." |

### Batch 1gb — ui.field(kind="file"): a file sent in chunks into the person's workspace area, checked, handed to the handler ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1251 – 1.1257 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/uploads.py`, `lex/lex_app/reflex/ui/state.py` (`ui_upload`, `ui_upload_remove`, `ui_open`), `lex/lex_app/reflex/ui/forms.py` (`check`, `receive`, `done`), `lex/lex_app/reflex/ui/pages/forms.py` (`kind="file"`, `form(workspace=)`), `lex/lex_app/reflex/ui/workspace.py` (`StagedFile.stored/open/read`, `Area.begin`, `Staging`), `lex/lex_app/reflex/ui/testing.py` (`Harness.upload`) |
| Test file | `lex/test_project/tests/init/test_1gb_ui_file_field.py` |
| Test classes | `TestCluster01gb_FileField` (1.1251–1.1257) |
| Fixtures | `SimpleTestCase`, `testing.Harness.upload` (Reflex's own upload route, multipart, in parts), a temporary workspace folder and Reflex upload folder |
| Tests landed | **7 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family D). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run`, Reflex's own upload route or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1251 | The field is RFDS's drop zone sending chunks | accept map, size and count limits, chunked upload of State.ui_upload with the field id and the visit, progress bar, Remove, the server's message; lex.ui's own area or the form's workspace |
| 1.1252 | A dropped file is staged, listed and handed over | 202; listed with its size; nothing in Reflex's folder; under lex.ui's own name; the handler gets a StagedFile and reads its bytes; the field empties and the file is deleted after |
| 1.1253 | Each problem is a sentence at the field | wrong ending, too large, empty, refused by check (large and small), two files for one: each message, nothing listed or kept |
| 1.1254 | Remove, a refusal, a missing file | "Choose a file."; a refusal keeps the file listed and on disk; Remove deletes it |
| 1.1255 | A visit and a person own an upload | a new visit, a drop for an earlier visit, a drop ending after the page was opened again, another person on the tab: nothing listed, nothing on disk, nothing sent |
| 1.1256 | Several files, the form's own workspace | two taken, a third refused; the handler gets a list; the files stay in the tool's area |
| 1.1257 | A file field declared wrongly is refused | no accept=, options=, value=, accept= on text, a one-argument check, max_files=0, workspace= not a ui.workspace |

### Batch 1gc — ui.preview and the preview route: a staged PDF or image inline, to its owner only ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1258 – 1.1259 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/workspace.py` (`serve_preview`, `previewed`), `lex/lex_app/reflex/session.py` (`transformer`), `lex/lex_app/reflex/ui/pages/vocab.py` (`Preview`, `preview`) |
| Test file | `lex/test_project/tests/init/test_1gc_ui_preview.py` |
| Test classes | `TestCluster01gc_Preview` (1.1258–1.1259) |
| Fixtures | `SimpleTestCase`, Starlette's `TestClient` over lex-app's ASGI layer, a temporary workspace folder |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family D). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run`, Reflex's own upload route or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1258 | Inline to the owner only | PDF and PNG inline with nosniff and no-store; HTML and SVG 404; another person, nobody, an unknown or dropped area: the same empty 404 |
| 1.1259 | ui.preview draws the state's file | backend origin, the route, area and stored name; iframe for a PDF, img for an image; a plain value refused |

### Batch 1gd — ui.repeat: rows the user adds and removes, checked per row, a list of dicts ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1260 – 1.1262 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/forms.py` (`Repeat`, `repeat`, `_fieldset`), `lex/lex_app/reflex/ui/forms.py` (`_rows`, wizard steps) |
| Test file | `lex/test_project/tests/init/test_1gd_ui_repeat.py` |
| Test classes | `TestCluster01gd_Repeat` (1.1260–1.1262) |
| Fixtures | `SimpleTestCase`, page builds, `testing.run` |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family D). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run`, Reflex's own upload route or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1260 | Rows drawn, shown by the browser | three rows named key.row.field with their messages; a hidden row disabled; Add stops at max; Remove above min; grow |
| 1.1261 | A list of dicts checked per row | two typed dicts; Enter a value. at holders.2.holder; Fill in at least one row.; At most 3 rows.; a wizard keeps the rows' step |
| 1.1262 | Rows declared wrongly are refused | no fields, a file, two keys alike, min above max, max above 50, a private key |

### Batch 1ge — visible_when= and a searched choice narrowed by the form's values ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1263 – 1.1266 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/forms.py` (`visible_when`, `_when`, `_check_when`, `_controls`, `_searched`), `lex/lex_app/reflex/ui/forms.py` (`_shows`, `ask`, `_given`, `search`), `lex/lex_app/reflex/ui/rows.py` (`values`) |
| Test file | `lex/test_project/tests/init/test_1ge_ui_field_depends.py` |
| Test classes | `TestCluster01ge_Depends` (1.1263–1.1266) |
| Fixtures | `SimpleTestCase`, page builds, `testing.run`, `testing.Harness` (`ui_search` with values) |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family D). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run`, Reflex's own upload route or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1263 | Shown by the value the browser holds | a fieldset per dependent field, the values named, disabled while hidden |
| 1.1264 | The server drops a hidden field | hidden values empty and not required; shown ones required |
| 1.1265 | A searched choice narrowed by the form | south's cities, none for a value the form refuses; values sent with each search; a change searches again |
| 1.1266 | A dependency declared wrongly is refused | a later field, a text field, itself, not a pair, a rows handler with other arguments |

### Batch 1gf — allow_new=True: a choice that keeps what the user typed, with its mark ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1267 – 1.1268 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/forms.py` (`allow_new`), `lex/lex_app/reflex/ui/forms.py` (`clean`, `check` of `__new`) |
| Test file | `lex/test_project/tests/init/test_1gf_ui_allow_new.py` |
| Test classes | `TestCluster01gf_AllowNew` (1.1267–1.1268) |
| Fixtures | `SimpleTestCase`, page builds, `testing.run`, `testing.Harness.search` |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family D). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run`, Reflex's own upload route or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1267 | An option or what was typed, marked | goods/False; Rental cars/True; 7/False; Gamma/True; 8 typed/True; combobox with Use; company__new |
| 1.1268 | allow_new where it cannot work is refused | text, several choices, not a bool |

### Batch 1gg — ui.form(guard=True) and dates: leaving unsent input asks first; a day and a time arrive typed ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1269 – 1.1270 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/forms.py` (`form(guard=)`, `_guard`, date controls), `lex/lex_app/reflex/ui/forms.py` (`clean`) |
| Test file | `lex/test_project/tests/init/test_1gg_ui_form_guard_dates.py` |
| Test classes | `TestCluster01gg_GuardDates` (1.1269–1.1270) |
| Fixtures | `SimpleTestCase`, page builds, `testing.run` |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family D). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run`, Reflex's own upload route or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1269 | guard=True draws RFDS's guard | RfdsUnsavedChangesGuard, form id, Leave without sending?, Keep editing, Leave, ui_running and ui_visit; none on a plain form; guard= a bool |
| 1.1270 | Dates arrive typed | RFDS date input and datetime-local; date and aware datetime; Enter a date. |

### Batch 1gh — ui.steps, ui.step(body=), ui.next_bar: a process on one page, the open step in the address, locked steps refused ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1271 – 1.1274 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/steps.py`, `lex/lex_app/reflex/ui/pages/forms.py` (`step` body=/done=/locked=), `lex/lex_app/reflex/ui/state.py` (`ui_steps`, `ui_step_open`, `ui_open`) |
| Test file | `lex/test_project/tests/init/test_1gh_ui_page_steps.py` |
| Test classes | `TestCluster01gh_PageSteps` (1.1271–1.1274) |
| Fixtures | `SimpleTestCase`, page builds with a route, `testing.Harness` (`navigate`, `ui_open`, `ui_step_open`) |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family D). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run`, Reflex's own upload route or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1271 | Steps, marks, one body, the bar | stepper, ui_step_open, ui_steps per route, locked and done marks, bodies by id, reasons, sticky bar with the sentence and Continue |
| 1.1272 | The address opens a step on the server | locked link and click refused with the reason and the address put back; opened once chosen; unknown kept; the same visit |
| 1.1273 | Only the step parameter moves | only_moved and address keep other parameters |
| 1.1274 | Steps declared wrongly are refused | fields and body, neither, a wizard step with done=, one step, two titles, a wizard step in ui.steps, done= not a state value, no address, a second ui.steps, a page step in a form |

### Batch 1gi — Family D as reviewed: a drop all or nothing on its own page for whom its handler lets in, a step opened by its address and its handlers gated, reviewed jobs told apart by module ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1275 – 1.1281 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/uploads.py` (`receive`, `FileField`, `declare`, `_on_page`, `_refusal`, `ended`), `lex/lex_app/reflex/ui/pages/steps.py` (`open_step`, `handlers_in`, `gate`), `lex/lex_app/reflex/ui/handlers.py` (`job_handler`, `_step_refusal`), `lex/lex_app/reflex/ui/pages/jobparts.py`, `lex/lex_app/reflex/ui/forms.py` (`_rows`, `clean`, `done`), `lex/lex_app/reflex/ui/pages/forms.py` (`_file`, `_guard`), `lex/lex_app/reflex/ui/workspace.py` (`serve_preview`), `lex/lex_app/reflex/ui/testing.py` (`Harness.upload(cut=)`) |
| Test file | `lex/test_project/tests/init/test_1gi_ui_forms_review_fixes.py` |
| Test classes | `TestCluster01gi_FormsReviewFixes` (1.1275–1.1281) |
| Fixtures | `SimpleTestCase`, `testing.Harness` (Reflex's upload route cut part way, pages with routes, a load counter), a twin module with a same-named reviewed job, Starlette's `TestClient` |
| Tests landed | **7 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family D). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run`, Reflex's own upload route or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1275 | A drop the browser abandons leaves nothing | two files, cut while the second arrives: nothing listed, no file in the area, nothing on disk |
| 1.1276 | A drop only on its page, for whom its handler lets in | another page's field: nothing; bob refused with the rule's sentence; anna taken |
| 1.1277 | A click on a step asks for the address only | the step stays until the address arrives, then opens |
| 1.1278 | A locked step's handler is refused on the server | approve refused with the reason, runs once the plan is chosen |
| 1.1279 | Reviewed jobs told apart by module | each confirm starts its own job; the twin's key never starts this one |
| 1.1280 | A drop dirties the guard; a running job keeps its file | hidden ids, ui_sent snapshot, zone disabled while running; the file survives a new visit and goes after the job |
| 1.1281 | The minors | guard props, check compared by name, rows past max not read, options None is new, preview sandboxed |

### Batch 1gj — Family D as re-reviewed: every holding step counts for the gate and a lockable step's handler lives in its steps, PDFs unsandboxed, handed-over files cleaned up, a job form sent when accepted ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1282 – 1.1285 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/steps.py` (`placed`, `gate`), `lex/lex_app/reflex/ui/pages/vocab.py` (`Button.click`), `lex/lex_app/reflex/ui/pages/forms.py`, `lex/lex_app/reflex/ui/pages/dialogs.py`, `lex/lex_app/reflex/ui/workspace.py` (`serve_preview`), `lex/lex_app/reflex/ui/uploads.py` (`ended`), `lex/lex_app/reflex/ui/handlers.py`, `lex/lex_app/reflex/ui/forms.py` (`accepted`) |
| Test file | `lex/test_project/tests/init/test_1gj_ui_forms_second_review.py` |
| Test classes | `TestCluster01gj_SecondReview` (1.1282–1.1285) |
| Fixtures | `SimpleTestCase`, `testing.Harness` (pages with steps, job forms with files), Starlette's `TestClient` |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family D). No browser, no `reflex run`: every scenario runs through `testing.Harness`, `testing.run`, Reflex's own upload route or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1282 | Any open holding step lets the handler run; no sharing | note_it runs, locked_only refused with the reason; another page, the bar, a page first: refused |
| 1.1283 | Preview headers per kind | both inline, typed, nosniff, no-store; PNG sandboxed, PDF not |
| 1.1284 | A handed-over file not held any more goes | a refusal keeps it; after a new visit during the run, deleted at its end |
| 1.1285 | A job form sent when accepted | ui_sent 1 while go_on_job runs; 0 for stop_on_leave |

### Batch 1gk — Family D follow-ups: a job form sent once its run is marked running, a rebuilt page records its steps anew ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1286 – 1.1287 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (job: `forms.accepted`), `lex/lex_app/reflex/ui/pages/steps.py` (`forget`), `lex/lex_app/reflex/ui/pages/declare.py` (`_build_page`) |
| Test file | `lex/test_project/tests/init/test_1gk_ui_forms_follow_ups.py` |
| Test classes | `TestCluster01gk_FormsFollowUps` (1.1286–1.1287) |
| Fixtures | `FrameCase` (`SimpleTestCase`), `testing.Harness` (a guarded job form, workspace claims, an exclusive job; a `@ui.page` compiled twice) |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete |

Family D follow-ups (forms/steps spec R18-R19). No browser, no `reflex run`: every scenario runs through `testing.Harness`, a table state's own events or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1286 | A late-refused job form stays unsent | send_form refused by the late exclusive check after the claim; never runs; ui_sent 0 |
| 1.1287 | A page built again records its steps anew | second compile not refused; new steps recorded; the moved handler no longer gated and runs |

### Batch 1gl — ui.column(digits=, label=<state>), ui.table(total_row=, sticky_header=): column details ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1288 – 1.1290 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/tables.py` (`column`, `Table._specs`, `_paging`), `lex/lex_app/reflex/ui/pages/rows_table.py` (`_read_total`, `_kept_total`), `lex/lex_app/reflex/ui/pages/table_parts.py` (`rows_options`, `model_refusals`) |
| Test file | `lex/test_project/tests/init/test_1gl_ui_table_column_details.py` |
| Test classes | `TestCluster01gl_ColumnDetails` (1.1288–1.1290) |
| Fixtures | `SimpleTestCase`, `testing.Harness` (a rows table's own events), page builds, pickle |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family C). No browser, no `reflex run`: every scenario runs through `testing.Harness`, a table state's own events or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1288 | digits= and a state label | RFDS spec digits 4; the header reads the state value; export header from the field; wrong uses refused |
| 1.1289 | The data's own total row | RFDS total row from the handler; read once with the rows; not pickled; two rows an error; misuses refused |
| 1.1290 | sticky_header=False | default sticky in 70vh; False drops both; a non-bool refused |

### Batch 1gm — ui.table(select=, select_if=, actions=[ui.button(..., needs=)]): ticked rows acted on, keys checked on the server ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1291 – 1.1295 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/table_parts.py` (`toolbar_actions`, `data_table`, `rows_options`), `lex/lex_app/reflex/ui/pages/rows_table.py` (`SelectRows`, `chosen_keys`, `current`, `_new_visit`), `lex/lex_app/reflex/ui/table_actions.py`, `lex/lex_app/reflex/ui/handlers.py`, `lex/lex_app/reflex/ui/pages/vocab.py` (`needs=`) |
| Test file | `lex/test_project/tests/init/test_1gm_ui_table_select.py` |
| Test classes | `TestCluster01gm_TableSelect` (1.1291–1.1295) |
| Fixtures | `SimpleTestCase`, `testing.Harness` (the table state's tick events, actions and a job sent as the browser sends them), page builds |
| Tests landed | **5 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family C). No browser, no `reflex run`: every scenario runs through `testing.Harness`, a table state's own events or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1291 | The tick column and the toolbar | RFDS ticks on the table state; select_if greys; reasons from the count; the token, never a key |
| 1.1292 | Ticked keys reach the handler | made-up and select_if rows never ticked; remind and the job get [1, 2]; the page tick likewise |
| 1.1293 | Refusals before the handler | nothing ticked, two for one, a straight call, a gone row: each refused; gone ticks dropped |
| 1.1294 | One means one; the ticks belong to the visit | one tick at a time; reopen and close clear |
| 1.1295 | Misdeclarations refused | needs without select, select_if alone, no keys parameter, outside a toolbar, model table, needs values |

### Batch 1gn — ui.table(group_by=, group_actions=, more_after=): group rows on the server, a group's action checked ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1296 – 1.1298 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/rows_table.py` (`GroupRows`, `_grouped`, `group_value`), `lex/lex_app/reflex/ui/pages/table_parts.py` (builder group and more rows), `lex/lex_app/reflex/ui/table_actions.py` |
| Test file | `lex/test_project/tests/init/test_1gn_ui_table_groups.py` |
| Test classes | `TestCluster01gn_TableGroups` (1.1296–1.1298) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, page builds |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family C). No browser, no `reflex run`: every scenario runs through `testing.Harness`, a table state's own events or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1296 | Group rows drawn with their actions | toggle_group, show_all, aria-expanded, token|value, matching_rows count |
| 1.1297 | Groups open, close and show more | first two and Show 2 more; in full; closed; empty value a group; new visit resets |
| 1.1298 | A group action gets a held group | Contracts approved; made-up group and straight call refused; misdeclarations refused |

### Batch 1go — ui.table(expand=): parts over the row, or details read on the server for a checked key and never stored ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1299 – 1.1301 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/table_parts.py` (`_parts`, `_details`, builder), `lex/lex_app/reflex/ui/pages/rows_table.py` (`OpenRows`, `_details_shown`), `lex/lex_app/reflex/ui/rows.py` (`key`) |
| Test file | `lex/test_project/tests/init/test_1go_ui_table_expand.py` |
| Test classes | `TestCluster01go_TableExpand` (1.1299–1.1301) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, page builds, pickle |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family C). No browser, no `reflex run`: every scenario runs through `testing.Harness`, a table state's own events or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1299 | Parts over the row | RFDS disclosure, the fact, its field sent, an unused field not; a wrong part refused |
| 1.1300 | Details from the server | asked for held keys only; item and amount; failure with a reference; not pickled; restored; closed; per page |
| 1.1301 | Misdeclared details refused | no key, no expand_columns, columns without expand, a number; key with search |

### Batch 1gp — ui.chips, ui.switch_filter, ui.table(remember="browser"): the rows handler's view, kept in the browser per table ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1302 – 1.1304 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/table_parts.py` (`chips`, `switch_filter`, `views_bar`), `lex/lex_app/reflex/ui/pages/rows_table.py` (`ViewRows`, `RememberRows`, `_view`, `remembered_name`), `lex/lex_app/reflex/ui/rows.py` (`view`) |
| Test file | `lex/test_project/tests/init/test_1gp_ui_table_chips_remember.py` |
| Test classes | `TestCluster01gp_ChipsRemember` (1.1302–1.1304) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, page builds |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family C). No browser, no `reflex run`: every scenario runs through `testing.Harness`, a table state's own events or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1302 | Chips and a switch above the table | RFDS chips with counts, set_chip, RFDS switch, the dropdown; no view refused |
| 1.1303 | The handler is asked for the view | all/off first, then mine, then closed on; made-up values ask nothing |
| 1.1304 | Remembered per table, checked on return | kept text; dropdown and chip come back; tampered entries dropped; stable name |

### Batch 1gq — ui.cards, ui.toggle: RFDS cards over a server-paged state, a switch whose key is checked ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1305 – 1.1307 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/cards.py` (`Cards`, `cards`), `lex/lex_app/reflex/ui/pages/table_parts.py` (`toggle`), `lex/lex_app/reflex/ui/table_actions.py`, `lex/lex_app/reflex/ui/pages/rows_table.py` (`row_key`) |
| Test file | `lex/test_project/tests/init/test_1gq_ui_cards.py` |
| Test classes | `TestCluster01gq_Cards` (1.1305–1.1307) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, page builds (a section, a list page), pickle |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family C). No browser, no `reflex run`: every scenario runs through `testing.Harness`, a table state's own events or a page build.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1305 | Cards over a server-paged state | RFDS card per row, facts, status tone, Edit, switch with token|key; not pickled; a list page takes cards |
| 1.1306 | The switch gets a held key | set_enabled("2", True), cards read again; made-up key and straight call refused |
| 1.1307 | Misdeclared cards refused | no title, seven facts, wrong status, toggle handler, not ui.toggle, a model |

### Batch 1gr — Family C as reviewed: a failed read is a classified failure, a table's handler lives only in its table and is forgotten on a rebuild, kept filters named by the declaration and bound to the person ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1308 – 1.1316 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/handlers.py`, `lex/lex_app/reflex/ui/table_actions.py` (`hold`, `placed`, `forget`, `given`), `lex/lex_app/reflex/ui/pages/steps.py` (`placed`), `lex/lex_app/reflex/ui/pages/declare.py`, `lex/lex_app/reflex/ui/pages/rows_table.py` (`remembered_name`, `RememberRows`), `lex/lex_app/reflex/ui/pages/table_parts.py` (`data_table`, `unasked`), `lex/lex_app/reflex/ui/pages/forms.py`, `lex/lex_app/reflex/ui/testing.py` (`rows`) |
| Test file | `lex/test_project/tests/init/test_1gr_ui_tables_review_fixes.py` |
| Test classes | `TestCluster01gr_TablesReviewFixes` (1.1308–1.1316) |
| Fixtures | `FrameCase` (`SimpleTestCase`), `testing.Harness`, page builds, a second Python process |
| Tests landed | **9 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family C, review rulings R1-R10). No browser, no `reflex run`.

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

### Batch 1gs — Family C follow-ups: a re-entrant builder swap, the action's table hold named apart, kept filters bound by a keyed digest ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1317 – 1.1319 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/table_parts.py` (`_SWAP`), `lex/lex_app/reflex/ui/handlers.py` (`action`), `lex/lex_app/reflex/ui/pages/rows_table.py` (`RememberRows._who`, `_secret`) |
| Test file | `lex/test_project/tests/init/test_1gs_ui_tables_follow_ups.py` |
| Test classes | `TestCluster01gs_TablesFollowUps` (1.1317–1.1319) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, page builds, a worker thread |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-29 (lex.ui family C, follow-ups F1-F3, made with family E). No browser, no `reflex run`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1317 | A nested swap in one thread | a select_if table built while its thread holds the swap finishes; builder put back |
| 1.1318 | An exclusive action a table holds | runs once with the ticked key; no hold and nothing running after |
| 1.1319 | Kept filters bound by a keyed digest | HMAC of the user id with SECRET_KEY; another secret differs; an old SHA-256 entry does not apply |

### Batch 1gt — @ui.queue and ui.queue_table: a function per row of a @ui.rows source, one at a time, each row's status kept outside the stored state, Stop, Retry ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1320 – 1.1326 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/queues.py`, `lex/lex_app/reflex/ui/pages/queueparts.py` (`QueueView`, `QueueTable`, `queue_table`), `lex/lex_app/reflex/ui/handlers.py` (`job`: one run per tab, the view read at the end), `lex/ui.py` |
| Test file | `lex/test_project/tests/init/test_1gt_ui_queue.py` |
| Test classes | `TestCluster01gt_Queue` (1.1320–1.1326) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, page builds |
| Tests landed | **7 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-30 (lex.ui family E, E-1, refinements Q1-Q12). No browser, no `reflex run`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1320 | Each row in order with its status | Done with words, Failed in words, Failed with a reference; counts; the end's toast |
| 1.1321 | Never stored, bound to the person | pickle without rows; restore reads again; another person's open is all Waiting |
| 1.1322 | Stop between rows, then Continue | the row in hand finishes, the rest Stopped; Continue runs only those |
| 1.1323 | Retry a failed row and every failed row | row:b.txt runs one; a done row refused; rest runs the failed |
| 1.1324 | One run per tab | presses while it runs are ignored; each row ran once |
| 1.1325 | The end as an outcome | workspace=: a done ending with the summary; ui.outcome accepted |
| 1.1326 | The table, and what is refused | rows Waiting on open; Start words, Stop, Retry, Continue; misdeclarations refused; a keyless row said with a reference |

### Batch 1gu — ui.section(live=), ui.table(live=) and ui.follow: a part read again while watched, Pause updates, the last data kept on a failure, a run followed from another tab ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1327 – 1.1332 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/live.py` (`Ticker`, `bar`, `follow_ticker`), `lex/lex_app/reflex/ui/pages/kinds.py` (`section`, `states`), `lex/lex_app/reflex/ui/state.py` (`ui_refresh`, `ui_pause`, `ui_follow_tick`, `ui_cancel`), `lex/lex_app/reflex/ui/handlers.py` (`load` refresh, `rerun`, job registry), `lex/lex_app/reflex/ui/follow.py`, `lex/lex_app/reflex/ui/pages/rows_table.py` (`LiveRows`), `lex/lex_app/reflex/ui/pages/tables.py`, `lex/lex_app/reflex/ui/results.py` (`follow`) |
| Test file | `lex/test_project/tests/init/test_1gu_ui_live_and_follow.py` |
| Test classes | `TestCluster01gu_LiveAndFollow` (1.1327–1.1332) |
| Fixtures | `SimpleTestCase`, `testing.Harness` (a second tab's token), page builds |
| Tests landed | **6 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-30 (lex.ui family E, E-2, refinements L1-L7). No browser, no `reflex run`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1327 | A live section as built | setInterval 5000 ms gated on visibility and on screen; ui_refresh; the switch; misdeclarations refused |
| 1.1328 | A refresh keeps the page as it is | new value; the person's field kept; never shown as loading |
| 1.1329 | A failed refresh keeps the data; pause | last data and its reference; paused reads nothing; Try again reads; not-live load ignored; new visit unpaused |
| 1.1330 | A live table | rows read again; failure keeps rows with live_error; pause; Try again; model table refused; plain table unchanged |
| 1.1331 | Following a run in another tab | running with its progress here; Stop reaches it; at its end the mark goes and the load reads again |
| 1.1332 | Only the person's runs, only from a load | nothing to follow shows nothing; bob sees none; an action's ui.follow is an error; ui.follow of a load refused |

### Batch 1gv — ui.export: Prepare, progress, Download and Prepare again, from the job's outcome and the staged file ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1333 – 1.1336 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/exportparts.py`, `lex/lex_app/reflex/ui/pages/jobparts.py` (`OutcomeView.load`, `OutcomeView.download`), `lex/lex_app/reflex/ui/handlers.py` (`job`: the prepared file kept), `lex/lex_app/reflex/ui/workspace.py` (`Ending.file`, `still_staged`), `lex/lex_app/reflex/ui/results.py` (`Download.file`) |
| Test file | `lex/test_project/tests/init/test_1gv_ui_export.py` |
| Test classes | `TestCluster01gv_Export` (1.1333–1.1336) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, the files route through Starlette's test client |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

Spec 2026-11-30 (lex.ui family E, E-3, refinements X1-X5). No browser, no `reflex run`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1333 | The card as built | title, about, Prepare, Prepare again, Download with the job's key, Stop; plain job, action, empty title refused |
| 1.1334 | Prepared, then downloaded by its person | nothing sent at the end; ending done with name and size; not stored; anna gets the bytes, bob 404 |
| 1.1335 | A failure in words, then Prepare again | failed with the job's words and no file; then done with the file |
| 1.1336 | A file that has gone | removed: no file, Download refused in words; area dropped: no ending |

### Batch 1gw — Family E as reviewed: piled refreshes stay refreshes, a visit starts clean, a queue hands on a few times a second, guarded per page, a broken run marks its rows ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1337 – 1.1346 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`rerun`, `load`), `lex/lex_app/reflex/ui/state.py` (`ui_open`), `lex/lex_app/reflex/ui/queues.py` (`queue`, `put`, `ended`, `_body`), `lex/lex_app/reflex/ui/pages/queueparts.py` (`QueueView.open`), `lex/lex_app/reflex/ui/pages/jobparts.py` (`OutcomeView.download`), `lex/lex_app/reflex/ui/follow.py`, `lex/lex_app/reflex/ui/pages/rows_table.py` (`RememberRows._who`) |
| Test file | `lex/test_project/tests/init/test_1gw_ui_long_work_review_fixes.py` |
| Test classes | `TestCluster01gw_LongWorkReviewFixes` (1.1337–1.1346) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, page builds, a temporary workspace folder |
| Tests landed | **10 pass / 0 fail** (corrected 2026-12-01 to the tests in the file; it said 18) |
| Status | ✅ Complete |

Spec 2026-11-30 (lex.ui family E, review rulings R1-R9). No browser, no `reflex run`.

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

### Batch 1gx — The final review, dialogs and reviews: a reviewed job only where its review opens, dialog ids the same in every process, a dialog sent twice runs once, a new visit closes a review ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1347 – 1.1350 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/review.py` (`no_review_here`, `refuse_unreviewed`, `arm_for`, `spend_bound`), `lex/lex_app/reflex/ui/pages/parts.py` (`dialog_id`), `lex/lex_app/reflex/ui/pages/dialogs.py`, `lex/lex_app/reflex/ui/pages/forms.py`, `lex/lex_app/reflex/ui/pages/jobparts.py`, `lex/lex_app/reflex/ui/pages/table_parts.py`, `lex/lex_app/reflex/ui/results.py` (`toast`), `lex/lex_app/reflex/ui/pages/rows_table.py` (`state_for`), `lex/lex_app/reflex/ui/state.py` (`ui_open`) |
| Test file | `lex/test_project/tests/init/test_1gx_ui_final_review_dialogs.py` |
| Test classes | `TestCluster01gx_FinalReviewDialogs` (1.1347–1.1350) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, page builds, a second Python process |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

Final cross-family review of lex.ui (2026-11-30; I-1, I-3, M1, M2). No browser, no `reflex run`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1347 | A reviewed job is refused where its review cannot open | dialog/form submit, toast action, toggle, group action refused when written; `needs=` at build; a page's button opens the review |
| 1.1348 | Dialog ids are the same in every process | two build orders and two other processes (other PYTHONHASHSEED) give the same ids and table names, with a set in a confirmation body and in a show= function (C-1); the dialog and the confirmation found by them; two dialogs behind the same words get two ids (M-1) |
| 1.1349 | A dialog sent twice runs once | saved once; of two keys armed for one call, one spend is ok, the next spent |
| 1.1350 | A new visit closes an open review | nothing asked, no facts, the key no longer live |

### Batch 1gy — The final review, long work and bookkeeping: a queue table asks first and retries only failed rows, a wrong row fails alone, bounded memory, a mixin queue on its own, a rebuilt part forgets, one busy wording ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1351 – 1.1356 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/queueparts.py` (`queue_table`), `lex/lex_app/reflex/ui/queues.py` (`targets`, `_one`, `put`, `queue`), `lex/lex_app/reflex/ui/review.py` (`MOST_KEYS`), `lex/lex_app/reflex/ui/pages/declare.py` (`forget_built`, `embed`), `lex/lex_app/reflex/ui/handlers.py` (`_limit_message`, `_exclusive_refusal`), `lex/lex_app/reflex/ui/workspace.py` (`busy_message`), `lex/lex_app/reflex/ui/pages/vocab.py`, `lex/lex_app/reflex/ui/pages/kinds.py` |
| Test file | `lex/test_project/tests/init/test_1gy_ui_final_review_long_work.py` |
| Test classes | `TestCluster01gy_FinalReviewLongWork` (1.1351–1.1356) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, page builds |
| Tests landed | **6 pass / 0 fail** |
| Status | ✅ Complete |

Final cross-family review of lex.ui (2026-11-30; M3, M4, M9, M10, the mixin queue). No browser, no `reflex run`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1351 | A queue table asks first and retries only failed rows | 4 questions; straight runs nothing, confirmed runs every row; only the failed row reruns; the queue's refusal points at the table |
| 1.1352 | Review keys bounded and found by tab | 5 of 8 kept, the oldest gone; a spend reads only the tab's keys |
| 1.1353 | Queue memory keeps running runs; a wrong row fails alone | the running entry kept; done, failed with a reference, done; 2 of 3 done, 1 failed |
| 1.1354 | A queue from a mixin works on its own | each state's rows under its own key, done in the mixin's words |
| 1.1355 | The main() dashboard built again forgets its last build | no refusal for the handler the table held; the old dialog unregistered; an embed under a reused name forgets nothing |
| 1.1356 | One wording for a busy job | limit 1 and 2, claims here and in another tab, exclusive refusal, greyed reason and working line |

### Batch 1gz — Raw components open lex.ui's dialogs: ui.opens and ui.asks, placed beside the page, the server's rules a ui.button's ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1357 – 1.1360 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/raw.py` (`opens`, `asks`, `building`, `page_body`), `lex/lex_app/reflex/ui/pages/declare.py` (`_page_kind`, `dashboard`), `lex/lex_app/reflex/shell.py` (`lex_page`), `lex/lex_app/reflex/ui/review.py` (`plain`, `guard`) |
| Test file | `lex/test_project/tests/init/test_1gz_ui_raw_opens_asks.py` |
| Test classes | `TestCluster01gz_RawOpensAsks` (1.1357–1.1360) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, `declare.finalize` and `lex_page` with `rx.page` patched |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

lex.ui family F (2026-11-30, raw Reflex and lex.ui working together). No browser, no `reflex run`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1357 | A raw component opens lex.ui dialogs placed beside the page | 1 ui.dialog, 3 asks, 1 review event under the page's ids; the dialogs on the page; the same ids built again; the check refuses a locked entry |
| 1.1358 | The server rules are the button's | the dialog's submit, the ticked confirmation and the review run once; straight events for other values refused as no longer current |
| 1.1359 | A raw use counts as the button would | a guard after a plain raw use and a plain use after a raw guard refused; nothing to ask, no dialog, outside a page and a reviewed job given a question refused |
| 1.1360 | A raw page places and registers its dialogs wherever it is built | the dialog after the body, its id named for the page; the leave's learning build registers it again in a fresh process |

### Batch 1ha — ui.embed takes any part, with its dialogs, its working line, and in a lex_page a place for its lines and steps ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1361 – 1.1364 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/declare.py` (`embed`), `lex/lex_app/reflex/ui/pages/raw.py` (`address`), `lex/lex_app/reflex/ui/pages/parts.py` (`Build.address`), `lex/lex_app/reflex/ui/pages/vocab.py` (`slot`, `page_built`), `lex/lex_app/reflex/ui/pages/steps.py` |
| Test file | `lex/test_project/tests/init/test_1ha_ui_embed_any_part.py` |
| Test classes | `TestCluster01ha_EmbedAnyPart` (1.1361–1.1364) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, `lex_page` with `rx.page` patched |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

lex.ui family F (2026-11-30, raw Reflex and lex.ui working together). No browser, no `reflex run`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1361 | Every part embeds; page kinds and dialogs are refused | 12 parts become components; ui.record refused; ui.dialog refused pointing to ui.opens |
| 1.1362 | An embed places its dialogs and its working line | a button's and a menu entry's question inside; a form drawn; the working line only with an exclusive part |
| 1.1363 | Lines of an embedded section show in a raw lex_page | the raw page's address has the slot, elsewhere none; on the raw page the line is written for the page, elsewhere a toast |
| 1.1364 | Steps embedded in a raw page keep their step in its address | the steps known under the raw page's address; elsewhere refused naming a raw lex_page |

### Batch 1hb — Raw code reaches lex.ui's server pieces: ui.area_of, ui.area_for_request, ui.private.read ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1365 – 1.1367 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/workspace.py` (`area_of`, `area_for_request`), `lex/lex_app/reflex/ui/private.py` (`read`) |
| Test file | `lex/test_project/tests/init/test_1hb_ui_server_pieces_from_raw.py` |
| Test classes | `TestCluster01hb_ServerPiecesFromRaw` (1.1365–1.1367) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, a Starlette request with an injected principal |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

lex.ui family F (2026-11-30, raw Reflex and lex.ui working together). No browser, no `reflex run`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1365 | A raw handler reaches the tab and person's area | the action sees the raw handler's folder; another tab and another person none; nobody signed in refused, no area made |
| 1.1366 | A block route reads the person's area named by the tab | anna's area by header and by ?lex_tab=; another person, nobody, no tab, no area: None; no area made; a dropped area gone |
| 1.1367 | A raw handler reads a private value | the report read; once gone refused in the field's words; a wrong name lists the private fields |

### Batch 1hc — Raw events handed on: from lex.ui handlers, ui.script, on_end= a raw handler, on_leave= with to ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1368 – 1.1371 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/results.py` (`split`, `to_events`, `script`), `lex/lex_app/reflex/ui/handlers.py` (`_on_end_handler`, `_follows_up`, `check_on_end`), `lex/lex_app/reflex/ui/leave.py` (`on_open`, `takes_to`), `lex/lex_app/reflex/ui/pages/declare.py` (`_check_on_leave`) |
| Test file | `lex/test_project/tests/init/test_1hc_ui_raw_events.py` |
| Test classes | `TestCluster01hc_RawEvents` (1.1368–1.1371) |
| Fixtures | `SimpleTestCase`, `testing.run`, `testing.Harness`, `declare.finalize` |
| Tests landed | **4 pass / 0 fail** |
| Status | ✅ Complete |

lex.ui family F (2026-11-30, raw Reflex and lex.ui working together). No browser, no `reflex run`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1368 | A lex.ui handler hands on Reflex events in order | toast, clipboard, script, a raw state's handler in order; a job's redirect then its script; a number refused naming ui.script |
| 1.1369 | ui.script runs a script and hands its value on | one call_script event with the callback; empty code, a non-handler and a rows handler refused |
| 1.1370 | A job's end is followed by a raw handler | a raw @rx.event and a @ui.custom by name each get the outcome; a rows handler, a raw handler taking nothing and a missing name refused |
| 1.1371 | on_leave learns where the tab went | on_leave got the sibling's address with its query once; an action taking another value refused naming to |

### Batch 1hd — Group rows with cells, a second line and a tick; ui.column(hidden=) and visible= ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1372 – 1.1374 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/table_parts.py` (`checked`, `rows_options`, `_group_cells`, the group row's builder), `lex/lex_app/reflex/ui/pages/rows_table.py` (`_grouped`, `_group_cells`, `_sum`, `_ticks_of_groups`, `TickGroups`, `SelectRows`), `lex/lex_app/reflex/ui/pages/tables.py` (`column`, `_shown`, `_paging`) |
| Test file | `lex/test_project/tests/init/test_1hd_ui_group_cells_columns.py` |
| Test classes | `TestCluster01hd_GroupCellsColumns` (1.1372–1.1374) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, page builds |
| Tests landed | **3 pass / 0 fail** |
| Status | ✅ Complete |

lex.ui family F (2026-11-30, raw Reflex and lex.ui working together). No browser, no `reflex run`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1372 | A group row shows its own cells and a second line | cells and label drawn; 35.00 EUR, 3 rows, 2026-01-15 and the path from all rows; two currencies: no sum; five declarations refused |
| 1.1373 | A group tick ticks the group's rows on the server | two tickable rows ticked (all), one unticked (some), all, none; a made-up group nothing; cleared; tickable counts; no tick for select=one |
| 1.1374 | A column starts hidden or follows a switch | the default list without the hidden column; the switched column filtered by the flag; a table without them as before; five refusals |

### Batch 1he — Family F fix round ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1375 – 1.1381 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/leave.py` (`learn_all_raw`, `page`, `unlearned`, `on_open`, `takes_to`), `lex/lex_app/reflex/ui/pages/declare.py` (`install`), `lex/lex_app/reflex/ui/handlers.py` (`_spend_guard`, `check_on_end`, `_takes_outcome`), `lex/lex_app/reflex/ui/table_actions.py` (`given`), `lex/lex_app/reflex/ui/pages/table_parts.py` (`checked`, `rows_options`), `lex/lex_app/reflex/ui/pages/rows_table.py` (`TickGroups`, `tick_group`), `lex/lex_app/reflex/data.py` (`stable`) |
| Test file | `lex/test_project/tests/init/test_1he_ui_family_f_fix_round.py` |
| Test classes | `TestCluster01he_FamilyFFixRound` (1.1375–1.1381) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, raw `lex_page`s registered and never compiled, registries cleared per test |
| Tests landed | **7 pass / 0 fail** |
| Status | ✅ Complete |

lex.ui family F fix round (2026-11-30; spec I17-I20). No browser, no `reflex run`. Scenario 1.1373 (batch 1hd) now
builds its table with `group_tick=True`; its other assertions are unchanged.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1375 | A raw page's guard holds before any tab opens the page | nothing guarded before the start; `declare.install` learns the page; the guarded handler sent straight runs nothing |
| 1.1376 | A raw page's step gate and table hold hold before any tab opens it | a locked step's handler refused with its reason, a table's action refused as working on its table's rows; nothing runs |
| 1.1377 | A raw page that cannot be built is logged once and what it held runs nowhere | one warning for two starts and a reconnect; the page unknown; the guarded handler and an open step's handler refused |
| 1.1378 | A group tick is something a table asks for | no tick, no `_tickable`, no `tick_group` without `group_tick=True`; the tick with it; `select="one"`, none and no `group_by=` refused; a non-bool refused |
| 1.1379 | A group's cells and tick follow every row, not the page, and the cap | page of two over a group of three: sum 35.00; the cap of one keeps the tick to one row, shown "some" |
| 1.1380 | A leave passes `to` by name, a custom follow-up takes the outcome | `to=` the address, `""` without one; a `**kwargs` handler is not given `to`; `on_end=` a `@ui.custom` taking nothing refused |
| 1.1381 | A function's key is its module and name, not its file's path | the same code from two paths: equal keys, no path in them; other code or another module differs |

### Batch 1hf — Family G: the gaps the second adoption pass found ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1382 – 1.1399 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/jobparts.py` (`ReviewView.open`), `lex/lex_app/reflex/ui/handlers.py` (`job`: `review_call`), `lex/lex_app/reflex/ui/review.py` (`review(summary_writes=)`), `lex/lex_app/reflex/ui/pages/table_parts.py` (`checked`, `rows_options`), `lex/lex_app/reflex/ui/pages/vocab.py` (`Stat.tone`, `Help`), `lex/lex_app/reflex/_js/lex_rfds.css` |
| Test file | `lex/test_project/tests/init/test_1hf_ui_adoption_gaps.py` |
| Test classes | `TestCluster01hf_AdoptionGaps` (1.1382–1.1399) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, a rows table built per test, review keys cleared per test |
| Tests landed | **18 pass / 0 fail** |
| Status | ✅ Complete |

lex.ui family G (2026-11-30; spec `2026-11-30-lex-ui-adoption-gaps-design.md`). No browser, no `reflex run`. Scenario
1.1347 (batch 1gx) no longer expects a refusal for a group action or a `needs=` button with a reviewed job: it expects
those two to build (1.1382).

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

### Batch 1hg — Family H: the gaps the third adoption pass found ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1400 – 1.1411 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/kinds.py` (`overlays=`), `lex/lex_app/reflex/ui/pages/table_parts.py` (job progress, `view` check), `lex/lex_app/reflex/ui/table_actions.py` (`view`), `lex/lex_app/reflex/ui/pages/vocab.py` (`disabled=` pair, `marked`), `lex/lex_app/reflex/ui/review.py` and `pages/jobparts.py` (`ui.summary(then=)`), `lex/lex_app/reflex/ui/pages/declare.py` (`raw_build`), `lex/lex_app/reflex/ui/pages/tables.py` (progress column), `lex/lex_app/reflex/_js/lex_rfds.css` |
| Test file | `lex/test_project/tests/init/test_1hg_ui_adoption_gaps_2.py` |
| Test classes | `TestCluster01hg_AdoptionGaps2` (1.1400–1.1411) |
| Fixtures | `SimpleTestCase`, `testing.Harness`, a rows table with chips built per test, a raw `rx.State` for the hand-on |
| Tests landed | **12 pass / 0 fail** |
| Status | ✅ Complete |

lex.ui family H (2026-11-30; spec `2026-11-30-lex-ui-adoption-gaps-2-design.md`). No browser, no `reflex run`.
`test_1cm` pins `raw_build` among the public names.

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

### Batch 1hh — Final review fix B1: identity on the tab ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1412 – 1.1421 |
| Type | I |
| Files covered | `lex/lex_app/reflex/session.py` (`LexSessionMiddleware`, `_page`/`_secured`, `_safe_next`, `/auth/logout` POST, `_backend_origin_of`, `navigate(post=)`), `lex/lex_app/reflex/auth.py` (`LexUser.sign_out`), `lex/lex_app/reflex/access.py`, `lex/lex_app/reflex/config.py` (`public_origins`), `lex/lex_app/reflex/design.py` (`lex_app_origins`), `lex/lex_app/reflex/ui/tabs.py` (new: `hand_over`, `start_over`, `forget_tab`), `ui/state.py` (`_answers_for`, `ui_open`), `ui/handlers.py` (`_theirs`), `ui/runs.py`, `ui/private.py`, `ui/workspace.py` (`forget_tab`, `StagedFile.open`), `ui/review.py`, `ui/follow.py`, `ui/queues.py` |
| Test file | `lex/test_project/tests/init/test_1hh_ui_identity_on_the_tab.py` |
| Test classes | `TestCluster01hh_IdentityOnTheTab` (1.1412–1.1421) |
| Fixtures | `SimpleTestCase`, `testing.Harness` with the real `LexSessionMiddleware` in Reflex's processor and the user read from the session (as deployed), standings for two people on one tab token, the session transformer driven over ASGI, environment patches for `LEX_INSTANCE_HOSTS`/`DEPLOYMENT_ENVIRONMENT` |
| Tests landed | **10 pass / 0 fail** (all ten failed at 05882653) |
| Status | ✅ Complete |

lex.ui final review, fix batch B1 (R2, R3, R4; 2026-11-30). No browser, no `reflex run`. Existing tests brought to the
new design: 1.734 and 1.1102 (sign-out is a POST; a GET ends nothing), 1.730 (its fake root state is built after `ui.State`
exists, as `session.install` now ensures), 1.645 and 1.698 (hosts named in `LEX_INSTANCE_HOSTS`, the one registry).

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

### Batch 1hi — Final review fix B1, fix round 1 ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1422 – 1.1431 |
| Type | I |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`_keeps_tab`, `_reaches_tab`: steps, results, post-loop, failure path, follow-ups, wind-up, loads), `ui/pages/jobparts.py` (`ReviewView.open`), `lex/lex_app/reflex/session.py` (anonymous sessions, `sign_out_token`, `sign_out_hops`, `/auth/logout`, `no_subject`), `lex/lex_app/reflex/auth.py`, `lex/lex_app/reflex/ui/tabs.py` (`hand_over` re-stamps, `holds_data`, `_unlink_shared`), `lex/core/instance_hosts.py` (`LIST_VARS` merged), `lex/hosts.py` (`public_hosts`) |
| Test file | `lex/test_project/tests/init/test_1hi_ui_identity_fix_round.py` |
| Test classes | `TestCluster01hi_IdentityFixRound` (1.1422–1.1431) |
| Fixtures | the 1hh harness (`_tab`: the real `LexSessionMiddleware` in Reflex's processor), `tabs.forget_tab` patched out to stand for another worker, the session transformer over ASGI with form bodies, an `rx.SharedState`, environment patches per host source |
| Tests landed | **10 pass / 0 fail** (7 failed at e703b1b2; 1.1431 failed at e855b4b0 (fix round 2, B1-9); 1.1423 and 1.1430 are guards that already passed; removing the per-write guard turns 1.1422 and 1.1423 red) |
| Status | ✅ Complete |

Review B1-1..B1-8 (2026-11-30). Test 1.730 now asserts that an anonymous session's Reflex events go through the hand-off too.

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

### Batch 1hj — Final review fix B2: learned at the start, fail-closed ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1432 – 1.1440 |
| Type | I |
| Files covered | `lex/lex_app/reflex/ui/pages/declare.py` (`install`, `learn_all`, `raw_build`, `_added_at`, `embed`, `_build` in `finalize`/rebuild/`dashboard`), `lex/lex_app/reflex/ui/leave.py` (`learn_part`, `page`), `lex/lex_app/reflex/dashboards.py` (`learn_dashboards`, `structure_main`, `_hook_component`), `lex/lex_app/reflex/ui/table_actions.py` (`expecting`, `expect`), `ui/pages/tables.py` (`Table.__post_init__`), `ui/state.py` (`ui_open` reconnect), `lex/lex_app/reflex/app.py` |
| Test file | `lex/test_project/tests/init/test_1hj_ui_learned_at_start.py` |
| Test classes | `TestCluster01hj_LearnedAtStart` (1.1432–1.1440) |
| Fixtures | a production backend simulated: the compile's ids taken from a build in a registry snapshot that is then thrown away, `declare.install` on a bare app (no compile, `/` never evaluated), `dashboards.load_structure`/`dashboard_models` patched to a structure with `main()` and plain model classes with hooks; `ui.testing.Harness` sends the events straight and through `ui_ask`/`ui_confirm`/`ui_dialog`; SimpleTestCase (no database) |
| Tests landed | **9 pass / 0 fail** (all nine failed at 776a6a06) |
| Status | ✅ Complete |

Review fix plan R1, R5, R51, R58 (S7-1..S7-3, S7-5, S2-3, S10-1, S10-4, S10-7). Test 1.1410 (1hg) now asserts the hand-registered page is learned when `ui.raw_build` is called.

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

### Batch 1hk — Final review fix B2, fix round 1 ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1441 – 1.1447 |
| Type | I |
| Files covered | `lex/lex_app/reflex/ui/pages/declare.py` (`_added_at`, `install`, `learn_all`, `_learn_app_pages`, `_learn_when_served`, `will_compile`, `finalize`, `embed`), `lex/lex_app/reflex/ui/leave.py` (`learn_part`, `_failed`, `seen`, `unstarted`, `_handler_state`), `ui/handlers.py` (`_spend_guard`, `UNSTARTED`), `ui/review.py`, `ui/table_actions.py`, `ui/pages/raw.py` (`loose`, `refuse_loose`), `ui/pages/vocab.py` (`CustomBlock`), `ui/pages/kinds.py` (overlays), `lex/lex_app/reflex/dashboards.py`, `lex/lex_app/reflex/shell.py`, `ui/state.py`, `lex/lex_app/reflex/app.py` |
| Test file | `lex/test_project/tests/init/test_1hk_ui_learned_at_start_round_1.py` |
| Test classes | `TestCluster01hk_LearnedAtStartRound1` (1.1441–1.1447) |
| Fixtures | a real `rx.App` and Reflex's `_compile_page` (1.1441); a bare app keyed like Reflex (`format_route`) whose `api_transformer` is applied as `app()` applies it; the compile's ids from a throwaway build; `ui.testing.Harness` with two sockets for the reconnect; a subprocess that imports `lex.reflex_app` in an empty project directory and calls `app()` with `__REFLEX_SKIP_COMPILE` and an empty stateful marker (1.1445); `environment.REFLEX_SKIP_COMPILE` set (1.1446) |
| Tests landed | **7 pass / 0 fail** (all seven failed at 40c42bd6) |
| Status | ✅ Complete |

Review B2-1..B2-7 (2026-12-01). Test 1.1436 (1hj) also counts the single error that says what is refused.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1441 | A documented raw_build page builds under Reflex's own compile | a real rx.App: `add_page(ui.raw_build(fn, route=r), route=r)` for a plain route and one with a route argument builds with its dialog; a page added at another route is refused when built, naming it with its slash |
| 1.1442 | A plain page's embedded confirmation and dialog are learned when the app is served | `app.add_page(fn)` after create_app; once the server makes the app, Zap (ui.confirm(acknowledge=)) and a function-declared dialog's submit sent straight run nothing; the ticked Zap runs once; the dialog opens |
| 1.1443 | A handler no build has shown runs nowhere once a part failed | main() raises before its button: one error says what is refused; Nuke sent straight is refused ("A page of this app could not be started"); with no failure an unseen plain action runs |
| 1.1444 | A tab's reconnect learns what was added since the start | a plain page added after the start is not learned until a tab reconnects on it; then its embedded confirmation's handler sent straight runs nothing |
| 1.1445 | A backend started as production starts it has learned | a subprocess imports the app, adds a plain page, and Reflex makes the app with its compile skipped and no stateful page: no page evaluated; main()'s and the plain page's handlers are guarded |
| 1.1446 | A backend keeps no page tree it will never compile | with the compile skipped the start learns a @ui.page and main() and keeps neither tree |
| 1.1447 | An embedded table made outside the page function is refused on a guarded page | a module-level ui.embed table in a custom block: refused at the start on a page with requires=, built on one without |

### Batch 1hl — Final review fix B2, fix round 2 ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1448 – 1.1452 |
| Type | I |
| Files covered | `lex/lex_app/reflex/ui/pages/declare.py` (`learn_off_loop`, `ensure_learned`, `learn_again`, `_learn_when_served`), `lex/lex_app/reflex/session.py` (`LexSessionMiddleware.preprocess`), `lex/lex_app/reflex/ui/handlers.py` (on_end follow-up), `ui/pages/jobparts.py` (`ReviewView.open` then=), `ui/pages/raw.py` (`_LOOSE`), `ui/state.py` (`ui_open`'s reconnect), `ui/leave.py` (`_handler_state`) |
| Test file | `lex/test_project/tests/init/test_1hl_ui_learned_at_start_round_2.py` |
| Test classes | `TestCluster01hl_LearnedOffTheLoop` (1.1448, a Django TestCase: the page reads the database), `TestCluster01hl_LearnedAtStartRound2` (1.1449–1.1452) |
| Fixtures | a bare app keyed like Reflex whose transformers are applied inside `asyncio.run` (uvicorn's factory); the real `LexSessionMiddleware.preprocess` with the binding patched to none; `ui.testing.Harness`; refusal mode set by a failed part or raw page; `gc.collect()` |
| Tests landed | **5 pass / 0 fail** (1.1448, 1.1449, 1.1450, 1.1452 failed at e6cc6aa2; 1.1451 fails with the raw handlers' `seen()` removed) |
| Status | ✅ Complete |

Re-review RB-1..RB-5 (2026-12-01).

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1448 | A page that reads the database is learned when the app is made inside a running loop | as uvicorn's factory: a plain page counting rows with the ORM is built off the loop, its handler guarded, nothing logged, no refusal mode |
| 1.1449 | The first event learns when the server did not | transformers replaced: making the app learns nothing; the first event through LexSessionMiddleware learns the page; the second learns nothing again |
| 1.1450 | lex.ui's own follow-ups of an allowed handler are never refused | in refusal mode a shown job runs and its on_end= action runs; a review opens and its summary's then= action runs |
| 1.1451 | An action a learned raw page sends runs in refusal mode | a raw lex_page's on_click=RawDesk.act(3) is shown by its build: Act runs although another raw page failed at the start |
| 1.1452 | Loose embeds are not kept | a plain page's embedded table is listed while the page exists and gone once it is dropped |

### Batch 1hm — Final review fix B3: server checks ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1453 – 1.1461 |
| Type | I |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`Outcome`, `refused_words`, `said`, `run_check`, action/job/load wind-up), `ui/runs.py` (`mark_finished`), `ui/state.py` (`ui_dialog`, `ui_dialog_submit`), `ui/uploads.py` (`_refusal`), `ui/queues.py` (`_one`), `ui/pages/parts.py` (`state_field`), `ui/pages/steps.py` (`_source`, `Steps`), `ui/pages/forms.py` (`choices`, `_acknowledged`), `ui/pages/frame.py` (`_title_of`), `ui/pages/vocab.py` (`button`) |
| Test file | `lex/test_project/tests/init/test_1hm_ui_server_checks.py` |
| Test classes | `TestCluster01hm_ServerChecks` (1.1453–1.1459, 1.1461), `TestCluster01hm_PageTitle` (1.1460) |
| Fixtures | a production backend (registries emptied, the compile's ids taken from a thrown-away build, `declare.install` with no compile); `ui.testing.Harness` and `ui.testing.run`; `Harness.upload` with a temporary workspace folder; `FrameCase` from 1eb |
| Tests landed | **9 pass / 0 fail** (8 failed at 02851777; 1.1457 is a guard) |
| Status | ✅ Complete |

Final review findings S2-1, S2-1b, S5-1, S5-2 (2026-12-01).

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

### Batch 1hn — Final review fix B3, fix round 1 ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1462 – 1.1464 |
| Type | I |
| Files covered | `lex/lex_app/reflex/ui/uploads.py` (`receive`'s `finish_check`), `ui/handlers.py` (`run_check`, `_handed_on`), `ui/state.py` (`ui_dialog`, `ui_dialog_submit`) |
| Test file | `lex/test_project/tests/init/test_1hn_ui_server_checks_round_1.py` |
| Test classes | `TestCluster01hn_ChecksRound1` (1.1462–1.1464) |
| Fixtures | 1hm's production backend (`_Backend`); `Harness.upload` with a temporary workspace folder; `assertLogs`/`assertNoLogs` |
| Tests landed | **3 pass / 0 fail** (1.1462, 1.1463 failed at a443bf89; mutations: ui_failed text in ui_dialog fails 1.1463/1.1464, a text file check fails 1.1462) |
| Status | ✅ Complete |

Review B3 N1-N3 (2026-12-01).

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1462 | A file check takes a file only when it returns None | returned Refuse("", title=) / "" / Refuse("") and a raised Refuse each refuse the drop in its words or the standard sentence, nothing logged; None stages the file |
| 1.1463 | A dialog check that hands its decision on keeps the dialog closed | production backend: a check returning RulesDesk.may_edit(key): dialog closed, standard refusal, the hand-on not run, one error naming both; submits sent straight run nothing |
| 1.1464 | A dialog check that ran nothing keeps the dialog closed | a check that is also a form's submit is stopped by its receive: no failure written, the dialog stays closed |

### Batch 1ho — Final review fix B4: form values ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1465 – 1.1474 |
| Type | I (1.1465 in its own process under a hard timeout) |
| Files covered | `lex/lex_app/reflex/ui/forms.py` (`_number`, `whole`, `zone_name`, `clean`, `_several`, `_rows`), `ui/pages/forms.py` (`Field._start`, `wall_time`), `ui/state.py` (`ui_left`, `ui_search_run`, `ui_upload`, `ui_step_open`), `reflex/session.py` (`_attempts`), `reflex/data.py` (`_iso_day`), `ui/pages/rows_table.py` (`set_dates`) |
| Test file | `lex/test_project/tests/init/test_1ho_ui_form_values.py` |
| Test classes | `TestCluster01ho_FormValues` (1.1465–1.1474) |
| Fixtures | `ui.testing.run` and `ui.testing.Harness` over forms built with `Build`; a subprocess (`setup_django`) with a 180 s timeout for the hostile values; `node` for the browser expression (skipped without it); `LEX_TIME_ZONE=Europe/Berlin`; `LexSessionMiddleware` and `/auth/start` through Starlette's `TestClient` |
| Tests landed | **10 pass / 0 fail** (all failed at 8adfab13: 1.1465 by its timeout, 1.1473 in its subtests) |
| Status | ✅ Complete |

Final review findings S4-1, S4-4, S4-5, S4-13 (docs), S4-14d, S5-6 (2026-12-01). One case of 1.833 (1dh) changed:
it checked a choice declared without options and so asserted the R9 defect (any value taken); it now declares the
option, as every built choice does.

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

Fix round 1 changed two of these: 1.1470 also sends the start the field carries and expects it exactly (seconds kept);
1.1472 asserts that a drop for the tab's visit is listed before asserting the forged one is not (review N3: its old
check read `held` outside the tab and could not fail; it now fails when a forged visit stages, by mutation).

### Batch 1hp — Final review fix B4, fix round 1 ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1475 – 1.1477 |
| Type | I |
| Files covered | `lex/lex_app/reflex/ui/forms.py` (`_in_zone`, `_unchanged`, `check`, `_rows`), `ui/pages/forms.py` (`Field._carried`, `control`), `ui/pages/rows_table.py` (`_recall`, `REMEMBERED_MOST`) |
| Test file | `lex/test_project/tests/init/test_1hp_ui_form_values_round_1.py` |
| Test classes | `TestCluster01hp_FormValuesRound1` (1.1475–1.1477) |
| Fixtures | `ui.testing.run` and `ui.testing.Harness` over forms and a `remember="browser"` table built with `Build`; `LEX_TIME_ZONE=Europe/Berlin`; `assertNoLogs` on Reflex's event processor |
| Tests landed | **3 pass / 0 fail** (all three failed at a6f73883, and 1.1470 with them) |
| Status | ✅ Complete |

Review B4 N1-N4 (2026-12-01).

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1475 | An offset at the year edges is refused at the field | Berlin: 9999-12-31T23:30Z, 0001-01-01T00:30+01:00, 0001-01-01T00:00+23:59 in a submit: "Enter a date and a time.", nothing run; in a search's values: the search runs with the value left out; no failure logged |
| 1.1476 | An unchanged date and time comes back exactly | a state start carries its value; sent back with the carry, 10:00:15.123456Z arrives with its seconds and fraction and 01:30Z (the second 02:30) with fold 1; a carry disagreeing with 11:01 is ignored; the wall time alone is its first occurrence; a repeat row carries too |
| 1.1477 | A hostile kept value is ignored and the table opens | remember="browser" with 30,000 or 200,000 nested brackets or a 100,000-character string: both rows, no failure; the person's real kept value still filters |

### Batch 1hq — Final review fix B5: reviews, one-time keys and the table hand-over ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1478 – 1.1493 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/review.py` (`call_of`, `ARMED_SECONDS`, `MOST_KEYS_PER_PERSON`, `arm`, `_verdict`), `ui/pages/jobparts.py` (`review_call`, `ReviewView.open`), `ui/handlers.py` (job start: `_claimed_as`, `_again_refusal`, `_review_call`, `review_pending`; `_spend_guard`; the prepared file; `_drive`), `ui/state.py` (`_guarded_call`), `ui/pages/table_parts.py` (`view_only_when_held`), `ui/pages/tables.py` (`_check`), `ui/uploads.py` (`_SENT` by run, `ended`, `sent`), `ui/forms.py` (`receive`/`done` `run=`) |
| Test file | `lex/test_project/tests/init/test_1hq_ui_reviews_keys_handover.py` |
| Test classes | `TestCluster01hq_ReviewsKeysHandover` (1.1478–1.1493) |
| Fixtures | `ui.testing.Harness` over rows tables built with `Build`, `ReviewView.open/confirm`, `State.ui_ask/ui_confirm`, a form with a file field (`Harness.upload`), `ui.export`; `review._now`/`arm`/`arm_for` patched to move the clock; `private.per_user` patched small; 1.1493 drives `handlers._drive` directly |
| Tests landed | **16 pass / 0 fail** (14 failed at f3b328a7; 1.1486 and 1.1488 pin right, untested behaviour) |
| Status | ✅ Complete |

Review findings S2-2, S2-4, S2-6, S2-7, S2-8, S2-10b/c/d, S3-13a/b, S4-6, S6-13, S9-7, S10-2, S10-3 (2026-12-01).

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

### Batch 1hr — Final review fix B5, fix round 1 ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1494 – 1.1496 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (job start: `_same_start`, `about_own`, the wind-up's `ui_failed`), `ui/runs.py` (`Run.review`, `active`), `ui/pages/table_parts.py` (`view_only_when_held`) |
| Test file | `lex/test_project/tests/init/test_1hr_ui_reviews_keys_round_1.py` |
| Test classes | `TestCluster01hr_ReviewsKeysRound1` (1.1494–1.1496) |
| Fixtures | `ui.testing.Harness` with `ReviewView.open/confirm`, a workspace claim held by a gated job, rows tables built with `Build` |
| Tests landed | **3 pass / 0 fail** (all three failed at 10708f65) |
| Status | ✅ Complete |

Review B5 N1, N2, N5 (2026-12-01); N3 is docs (tables.md), N4 documented already.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1494 | A replayed start is ignored and the first start runs | book (reviewed, claim "write", wait=5) confirmed while hold_slot holds the claim; the same event with the same key sent again; claim freed: book ran once, no "... is running", no "no longer current" |
| 1.1495 | A told Confirm is no failure once the run succeeds | pay confirmed again for P-1, send (exclusive) confirmed for P-2 while running: each told "... Open the review again when it has finished."; after both ran done neither is in ui_failed |
| 1.1496 | A plain button passing `view` itself builds | toolbar ui.button("Grid", show, "grid") and row ui.button("Open", open_as, row["id"], "detail") build; ui.button("Show", show) stops the build naming `view` |

### Batch 1hs — Final review fix B6: grants that grant, a bounded and fault-tolerant session layer, safe targets ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1497 – 1.1506 |
| Type | I (the compiled app's middlewares in Reflex's event processor, the ASGI layer) and U |
| Files covered | `lex/lex_app/reflex/access.py` (`requires`, `fresh_grants`, `GrantsRefreshMiddleware`), `reflex/auth.py` (`lex_event`, `permissions_of`), `reflex/app.py` (middleware order), `reflex/session.py` (`STANDINGS_LIMIT`, `_remember`, `_sweep`, `LexSessionMiddleware` on a fault, `_note_upload`, `upload_sent_by`, `transformer`, `_safe_next`), `ui/uploads.py` (`receive`), `reflex/dashboards.py` (`current_record`, `resolve_view(may_read=)`), `ui/pages/links.py` (`safe_target`), `ui/results.py` (`goto`, `download`, `_external`), `ui/pages/vocab.py` (`link(href=)`), `ui/handlers.py` (`_return_path`), `ui/pages/steps.py` (`address`), `reflex/embed.py` (`open_log`) |
| Test file | `lex/test_project/tests/init/test_1hs_ui_grants_sessions_targets.py` |
| Test classes | `TestCluster01hs_GrantsSessionsTargets` (1.1497–1.1506) |
| Fixtures | `ui.testing.Harness` whose processor runs the compiled app's middlewares (or `LexSessionMiddleware`) with the user read from the session; `auth._fetch_uma_permissions` as Keycloak; standings and tokens seeded; Reflex's upload route behind `session.transformer`; `design.lex_app_origins` patched |
| Tests landed | **10 pass / 0 fail** (all ten failed at fbb3b9a9) |
| Status | ✅ Complete |

Review findings S1-4, S1-5, S1-M1, S1-M2, S1-M6, S1-M7 (docs), S1-M10, S2-9, S4-10, S7-7 (2026-12-01). Existing tests
brought to the design: 1.363 (1aq) grants read on its probe models; 1.366 (1aq) expects GrantsRefresh before Policy;
1.722 (1bv) lists its customer origin; 1.730 (1bx) a database fault is a toast, not the sign-in (it asserted S1-M2);
1.748 (1cc) an outside goto is `http://`, `//host` being refused.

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

### Batch 1ht — Final review fix B6, fix round 1 ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1507 – 1.1510 |
| Type | I (Reflex's event processor with `LexSessionMiddleware`, the ASGI layer) and U (`lex_event`) |
| Files covered | `lex/lex_app/reflex/session.py` (`FAULT_GRACE_SECONDS`, `_load_standing`'s revoke, `STANDINGS_PER_PERSON`, `pin`, `_pinned`, `_sweep`, `_ui_upload_handler`), `reflex/auth.py` (`lex_event`, `_rfds_requires_in`) |
| Test file | `lex/test_project/tests/init/test_1ht_ui_grants_sessions_round_1.py` |
| Test classes | `TestCluster01ht_GrantsSessionsRound1` (1.1507–1.1510) |
| Fixtures | 1hs's harness helpers (`_tab`, `_Chain`, `_stand`); `DashboardBinding`, `broker.standing_problem` and `handoff.revoke` patched for a read-only database; a raw chunked upload handler behind `session.transformer` |
| Tests landed | **4 pass / 0 fail** (all four failed at 17fa5064) |
| Status | ✅ Complete |

Review B6 M1-M4 (2026-12-01).

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1507 | A database fault honours only a recent sign-in, never an ended one | `_load_standing` raising: standing 3 days old -> nothing runs, "could not be checked", no /auth/start; 90 s old -> runs as Ada; ended binding with a revoke failing (read-only database) -> nothing runs, /auth/start, standing has no identity |
| 1.1508 | One person's flood pushes out only their own, never a binding in use | Mallory's 200 bindings: at most `STANDINGS_PER_PERSON`, her newest kept, Bob's kept; `STANDINGS_LIMIT` 20 while Bob's background handler runs and 200 other people's bindings are checked: the handler still reads "bob" |
| 1.1509 | Raw Reflex uploads never fill the upload guard | one port, Ada's tab: 30 uploads to a raw chunked `rx.UploadChunkIterator` handler all 202 and received; then a lex.ui field stages receipt.pdf |
| 1.1510 | RFDS requires() refused wherever it appears | `all_of(requires)`, `all_of(browser_only, all_of(requires))`, a project function closing over one, a list holding `all_of(requires)`: TypeError naming access.requires; `all_of(access.requires(...), browser_only)`, `has_permission`, `[browser_only]` accepted |

### Batch 1hu — Final review fix B7: long work's lifecycle ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1511 – 1.1519 |
| Type | I (Reflex's event processor through `ui.testing.Harness`) and U (1.1516, 1.1518, 1.1519) |
| Files covered | `lex/lex_app/reflex/ui/follow.py` (`FOLLOWED`, `_show`, `_unmark`, `tick`, `leave_all`), `ui/handlers.py` (`_claimed_as(visit)`, `_queue_going`, `_REVIEWED`), `ui/calculations.py` (`open`, `TICK_SECONDS`, no `follow`), `ui/pages/calculation.py` (the run view's ticker), `ui/pages/queueparts.py` (Start/Retry hidden while running), `ui/queues.py` (`put(run=)`, `forget`, `sweep`, `MAX_MB`), `ui/runs.py` (`sweep_lines`, the heartbeat), `ui/workcopy.py` (`merge`), `ui/private.py` (`check_room`, `forget`), `ui/workspace.py` (`warn_if_many_processes`), `reflex/data.py` (`_state_for` names), `ui/testing.py` (`_load_app_states`) |
| Test file | `lex/test_project/tests/init/test_1hu_ui_long_work_lifecycle.py` |
| Test classes | `TestCluster01hu_LongWorkLifecycle` (1.1511–1.1519) |
| Fixtures | gated jobs (`threading.Event`), a stub API of runs (`_RunsApi`) with a resolver reading the address's parameters (`_CalcHarness`), the built page's mount and ticker events read from its components (`_screen_events`), `LEX_UI_JOB_THREADS=1`, a forked Reflex registry per "process" |
| Tests landed | **9 pass / 0 fail** (all nine failed at 3f306d9b) |
| Status | ✅ Complete |

Review findings S3-3, S3-4, S3-5, S3-6, S3-8, S3-9, S3-10, S4-9, S2-10e (2026-12-01); S3-11 deferred. Existing tests
brought to the design: 1.985, 1.986, 1.987, 1.990, 1.999, 1.1116 (1eg), 1.995 (1ei), 1.978 (1ef) send the run view's
ticker (`ui_refresh` with the page's load) instead of the removed `follow` job; 1.1153 (1ff) clears the queues and
reviews the start-up warning now names.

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

### Batch 1hv — Final review fix B7, fix round 1 ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1520 – 1.1528 |
| Type | I (Reflex's event processor through `ui.testing.Harness`) and U (1.1525) |
| Files covered | `lex/lex_app/reflex/ui/follow.py` (`start`), `ui/calculations.py` (`watch`, `open`), `ui/pages/calculation.py` (the ticker's pause, the failure line), `ui/handlers.py` (a refresh never page-bound, `_older_visits_stopped`, `STOPPING_WAIT_SECONDS`, the job's wind-up: drafts, on_end hold), `ui/runs.py` (`visit_of`, `older_visits`), `ui/leave.py` (`_job_running`, `after_job`), `ui/context.py` (`_draft_of`), `ui/state.py` (`_ui_drafting`, `_ui_holding`, `ui_after_job`), `ui/queues.py` (`MAX_MB`) |
| Test file | `lex/test_project/tests/init/test_1hv_ui_long_work_lifecycle_round_1.py` |
| Test classes | `TestCluster01hv_LongWorkLifecycleRound1` (1.1520–1.1528) |
| Fixtures | 1hu's helpers (`_open`, `_send_as`, `_CalcHarness`, `_RunsApi`, `_screen_events`); a flaky API (502 once); a `@ui.rule` switched off; a workspace with an on_end action |
| Tests landed | **9 pass / 0 fail** (eight failed at 86569496; 1.1525 pins the cap B7 added untested) |
| Status | ✅ Complete |

Review B7 I-1, I-2, I-3, m-1, m-2, m-4, m-5 (S3-11) (2026-12-01). Brought to the design: 1.1512 (1hu) waits for the
old run instead of starting beside it; 1.1513 (1hu) and the 1eg/1ei ticks send the run view's read (`watch`); 1.978
(1ef) counts five refusals again (the run view's read is refused with the rule's sentence).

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

### Batch 1hw — Final review fix B8: the data layer and the check ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1529 – 1.1540 |
| Type | U (the check, the workspace's disk and routes, the heartbeat) and E (lex-app's real views answer the API in-process: `ui.testing.lex_api`, a raw table's and grid's events through `ui.testing.Harness`) |
| Files covered | `lex/lex_app/reflex/ui/checks.py` (`_ui_handlers`, `_check_class`, the docstring), `ui/context.py` (`HANDLER_DECORATORS`, `Api.list`), `lex/lex_app/reflex/data.py` (`control_params`, `api_fields`, `api_value`, `LexApi.list/get/create/update/delete/calculate`, `_send`, `LexApiError.text`, `filter_params`, `scope_params`, `LexTableState`, `LexGridState`, `_state_for`), `ui/handlers.py` (`_classify`: 401, a body not lex-app's), `ui/workspace.py` (`Staging`, `Area._room`, `_delete_files`, `_staged_response`, `serve`, `serve_preview`, `sweep_dirs`), `ui/runs.py` (`heartbeat`, `SWEEP_DIRS_SECONDS`) |
| Test file | `lex/test_project/tests/init/test_1hw_ui_data_layer_and_checks.py` |
| Test classes | `TestCluster01hw_TheCheck` (1.1529–1.1530), `TestCluster01hw_ControlParameters` (1.1531–1.1533), `TestCluster01hw_WritesAndPaths` (1.1534–1.1536), `TestCluster01hw_WorkspaceDisk` (1.1537–1.1540) |
| Fixtures | `UiFundBook` (init models: a Decimal, a date, a date and time, a time, a UUID); a recording `ui.testing.LexViews` (each request's query and rows answered); a proxy answering 413/401/400/502; a slow `shutil.rmtree`; the heartbeat with its clocks shortened |
| Tests landed | **12 pass / 0 fail** (all twelve failed at baf8804f) |
| Status | ✅ Complete |

Review findings S2-5, S2-10a, S8-6 (R14), S4-2 (R22), S4-3, S4-12, S4-14a (R23), S4-7, S4-8, S4-14b, S4-14c, S4-14e
(R46) (2026-12-01). Brought to the design: 1.808 (1cv) reads the check's handler list through `checks._ui_handlers()`.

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

### Batch 1hx — Final review fix B9: tables ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1541 – 1.1550 |
| Type | U (a table's events through `ui.testing.Harness`, the page built) |
| Files covered | `lex/lex_app/reflex/ui/pages/rows_table.py` (`_new_rows`, `reread`, `reopen`, `LiveRows.live_refresh`, `ViewRows._view_changed`, `_details_shown`, `_all`, `_typed`, `_group_cells`, `_grouped`, `_short`, `_ids`, `SelectRows`, `TickGroups.tick_group`, `GroupRows.toggle_group/show_all/_is_group`, `set_choice`, `_offered`, `_matching`, `_fetch_page` (`page_tickable`), `RememberRows._recall`), `ui/pages/tables.py` (`_export_columns`, the `ui.table` docstring), `ui/pages/table_parts.py` (the builder's `select_all`), `ui/pages/jobparts.py` (`OutcomeView.load`) |
| Test file | `lex/test_project/tests/init/test_1hx_ui_tables_review.py` |
| Test classes | `TestCluster01hx_TablesReview` (1.1541–1.1550) |
| Fixtures | `TablesB9` (orders with lines, a self-searching list, money in two currencies, grouped files with a 143- and a 250-character folder, a 130-character key, cities with tags, funds with a 250-character name), `OutcomeB9` (a `workspace=` job); RFDS's `build_csv` |
| Tests landed | **10 pass / 0 fail** (all ten failed at 5a409fe1) |
| Status | ✅ Complete |

Review findings S6-1, S6-12 (R27), S6-2 (R28), S6-3 (R29), S6-4, S6-11 (R30), S6-5, S6-16 (R31), S3-7, S6-9 (R42),
S6-8, S6-10, S6-15 (R50) and S6-DC1 (docs) (2026-12-01).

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

### Batch 1hy — Final review fix B10: the page vocabulary ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1551 – 1.1560 |
| Type | U (pages built, their compiled events sent through `ui.testing.Harness`; `declare.install`) |
| Files covered | `lex/lex_app/reflex/ui/pages/vocab.py` (`Button.click`, `Button.takes_values`, `Button._render`, `pressed`, `button`, `Each`), `lex/lex_app/reflex/ui/pages/forms.py` (`dialog`, `_acknowledged`, `own_words`), `lex/lex_app/reflex/ui/pages/dialogs.py` (`opened`, `_check_takes`), `lex/lex_app/reflex/ui/pages/jobparts.py` (`review_dialog`), `lex/lex_app/reflex/ui/pages/tables.py` (`_row_actions`), `lex/lex_app/reflex/ui/pages/parts.py` (`Build.loop`), `lex/lex_app/reflex/ui/handlers.py` (the action's and the job's end), `lex/lex_app/reflex/shell.py` (`lex_page`, `decide_titles`), `lex/lex_app/reflex/ui/pages/declare.py` (`install`), `lex/lex_app/reflex/ui/state.py` (`error_title`, `error_page`), `lex/lex_app/reflex/ui/pages/kinds.py` (docstrings) |
| Test file | `lex/test_project/tests/init/test_1hy_ui_page_vocabulary.py` |
| Test classes | `TestCluster01hy_PageVocabulary` (1.1551–1.1560) |
| Fixtures | `ButtonsB10` (handlers with optional, typed and required parameters; checks and submits of four dialogs), `FormsB10` (a goto from an action and a `stop_on_leave` job), `LoopB10` (items and rows), `VaultB10` (a load requiring Group:read), `ActionsB10` (page actions, a rows list) |
| Tests landed | **10 pass / 0 fail** (all ten failed at a31f43f7) |
| Status | ✅ Complete |

Review findings S5-5, S5-7, S5-9 (R24), S5-3 (R25), S5-4 (R26), S7-4, S7-10 (R32), S8-1 (R33), S8-2 (R34) (2026-12-01).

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

### Batch 1hz — Final review fix B9, fix round 1: bounded ids and dropdown values ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1561 – 1.1563 |
| Type | U (a table's events through `ui.testing.Harness`, under a hard timeout) |
| Files covered | `lex/lex_app/reflex/ui/pages/rows_table.py` (`_ids`, `IDS_TEXT_MOST`, `SelectRows.select_page`, `set_selection`), `lex/lex_app/reflex/data.py` (`CHOICE_MOST`, `LexTableState.set_choice`) |
| Test file | `lex/test_project/tests/init/test_1hz_ui_tables_review_round_1.py` |
| Test classes | `TestCluster01hz_TablesReviewRound1` (1.1561–1.1563) |
| Fixtures | `TicksB9r` (five files, a `needs="many"` action), a model table over `Group` |
| Tests landed | **3 pass / 0 fail** (all three failed at 7eae84d3) |
| Status | ✅ Complete |

Review of B9: I-1, m-1, m-2 (2026-12-01).

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1561 | Too many ids are refused at once | 100,000 distinct ids to `select_page` and `set_selection` of a five-row table: each event < 2 s under a 30 s hard timeout, nothing ticked; a real row still ticks |
| 1.1562 | A list naming ids over and over is bounded | rows 1-3 named 150,000 times: < 2 s, refused, nothing ticked; 4,000 entries (rows 1-3 and 1,997 unknown ids, each twice): rows 1, 2, 3 ticked once |
| 1.1563 | A model table's dropdown value is bounded | a model table filtered by `name`: a 100,000-character value ignored (no choice, no filter); 1,000 characters (`data.CHOICE_MOST`) and "Admins" taken |

### Batch 1ia — Final review fix B11: ui.testing behaves as a browser tab does ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1564 – 1.1576 |
| Type | U (`ui.testing.run`/`rows`/`Harness`; 1.1574 the E2E test helper) |
| Files covered | `lex/lex_app/reflex/ui/testing.py` (`Harness`: `token`, `tab`, `sign_in`, `send`, `sent`, `events`, `updates`, `__aenter__`/`__aexit__`/`_close`, `_session`; `_ByTab`, `_TabRecord`, `Sent`, `_router_data`, `_route_of`, `_as_browser_sends`, `_registry_with_app`, `_keep_registered`, `_grants`; `run`, `rows`, `Result.events`), `lex/lex_app/reflex/ui/uploads.py` (`_refusal`, pinned), `lex/test_project/tests/_e2e_test_case.py` (`_rebuild_urls`) |
| Test file | `lex/test_project/tests/init/test_1ia_ui_testing_a_real_tab.py` |
| Test classes | `TestCluster01ia_TestingARealTab` (1.1564–1.1576) |
| Fixtures | `TabB11` (handlers reporting their tab, router, arguments; hand-ons; a file field; rows), `filing_open_b11` (a page rule), pages `/b11/orders/[key]`, `/b11/permitted`, `/b11/ruled` |
| Tests landed | **13 pass / 0 fail** (twelve failed at e4ac8820; 1.1572 pins refusals that held) |
| Status | ✅ Complete |

Review findings S9-1 (R35), S9-2..S9-6, S9-12 (R36), S9-8, S9-11, S9-14 (R38); the suite's order dependence found in
B3-B10 (2026-12-01). Existing tests brought to the design: 1.1166 (1fi), 1.1137 (1fd), 1.1309 and 1.1316 (1gr),
1.1352 (1gy), 1.980 (1ef), 1.1555 (1hy), 1hh, 1hs, 1el, 1gb, 1gi, 1gj, 1hw.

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

### Batch 1ib — Final review fix B10, fix round 1: leaving a guarded form, every loop, values as Reflex binds them ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1577 – 1.1581 |
| Type | U (pages built, their events through `ui.testing.Harness`) |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`_held_goto`, `_sending_on`, `AFTER_SNAPSHOT_JS`, the action's and the form job's ending), `lex/lex_app/reflex/ui/state.py` (`ui_go`, `_ui_going`), `lex/lex_app/reflex/ui/forms.py` (`GUARDED`, `guarded`), `lex/lex_app/reflex/ui/pages/forms.py` (`_guard`, `own_words`, `_button_named`), `lex/lex_app/reflex/ui/pages/table_parts.py` (`_parts`), `lex/lex_app/reflex/ui/pages/vocab.py` (`Button.takes_values`) |
| Test file | `lex/test_project/tests/init/test_1ib_ui_page_vocabulary_round_1.py` |
| Test classes | `TestCluster01ib_PageVocabularyRound1` (1.1577–1.1581) |
| Fixtures | `LeaveB10r` (guarded/unguarded submits returning `ui.goto`, a form action yielding a toast and a download, keyword-only and `*args` handlers, rows and items) |
| Tests landed | **5 pass / 0 fail** (all five failed at ee26b187) |
| Status | ✅ Complete |

Review of B10: I-1, I-2, m-1, m-2, m-3 (2026-12-01). 1.1555 (1hy) brought to the design.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1577 | A guarded form sends the person on after its snapshot | guarded action and `stop_on_leave` job returning `ui.goto`: no `_redirect` in the run's updates; the `ui_sent` change, then a `_call_script` (`requestAnimationFrame`, callback `ui_go`); `State.ui_go` → `_redirect` to /b10r/orders, a second → nothing; an unguarded form's `_redirect` after its mark |
| 1.1578 | A button in a table's details has fixed words | `expand=lambda row: [ui.button(row["name"], ..., confirm=...)]` and a `ui.confirm` body with the row's name: `PageError` "fixed words"; fixed words with `row["id"]` build |
| 1.1579 | The loop refusal names the button readably | `ui.each` button labelled `item["name"]`: no `<reflex.Var>`, no `_rx_state_`; "whose label comes from the item", names `approve` |
| 1.1580 | A button's values bind as Reflex binds them | `kw(self, *, mode="x")` bare and with "a", `kw_required(self, key, *, mode)` with "k", "m": build, compiled payloads `{}`/`{mode}`/`{key, mode}`, pressed → 'x', 'a', ('k', 'm'); `star(self, *keys)` with values: `PageError` naming `*keys`, "Name the parameters" |
| 1.1581 | A form's action shows its news as it goes | a guarded form's action yields a toast and a download, waits, then `ui.goto`: while it waits the browser has the download and the toast, no `_redirect`, the form not yet marked sent |

### Batch 1id — Final review fix B12: build checks, ids, accessibility, family-H polish ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1582 – 1.1594 |
| Type | U (pages built; `ui_reveal` through `ui.testing.Harness`) |
| Files covered | `lex/lex_app/reflex/ui/pages/forms.py` (`repeat`, `Repeat.control`, the file list, `job_progress`), `lex/lex_app/reflex/ui/pages/kinds.py` (`Kind.build`, `pairs`, `Section.titled`, `section_anchor`, `table_id`, `_section_ids`, `tables_in`), `lex/lex_app/reflex/ui/pages/vocab.py` (`Reveal.click`, `marked`), `lex/lex_app/reflex/ui/state.py` (`ui_reveal`), `lex/lex_app/reflex/ui/pages/table_parts.py` (`model_refusals`, `_job_progress`), `lex/lex_app/reflex/ui/pages/tables.py` (`_share_bar`, the table's id), `lex/lex_app/reflex/ui/pages/cards.py`, `lex/lex_app/reflex/ui/pages/frame.py` (`_banner`), `lex/lex_app/reflex/ui/runs.py` (`can_stop`), `lex/lex_app/reflex/scaffold.py` (`render`) |
| Test file | `lex/test_project/tests/init/test_1id_ui_build_checks_ids_a11y.py` |
| Test classes | `TestCluster01id_BuildChecksIdsA11y` (1.1582–1.1594) |
| Fixtures | `B12Desk` (rows, actions, a plain job, a yielding job, a `self.progress` job, a dialog's job), `NOTE` (a dialog), `UiFundBook` (a model table) |
| Tests landed | **13 pass / 0 fail** (all thirteen failed at 7c4ae875) |
| Status | ✅ Complete |

Final review R47, R48, R49, R52, R56, R57 (2026-12-01). Brought to the design: 1.1240 (1fy), 1.799 (1cs), 1.1402 (1hg).
Letter `ic` and 1.1601–1.1607 are the visual-polish branch's; 1.1595–1.1600 unused.

### Batch 1ie — Final review fix B12: the parked Minor findings and the unpinned server checks ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1608 – 1.1622 |
| Type | I (Reflex's event processor through `ui.testing.Harness`), E (lex-app's views in-process: 1.1612, 1.1613), U (download routes, builds) |
| Files covered | `lex/lex_app/reflex/ui/pages/declare.py` (`learn_again`), `lex/lex_app/reflex/ui/handlers.py` (`run_check`, `_older_visits_stopped`, the job's wind-up), `lex/lex_app/reflex/ui/runs.py` (`held`, `drop_held`, `sweep`, `WAITING`), `lex/lex_app/reflex/ui/state.py` (`ui_open`, `ui_after_job`), `lex/lex_app/reflex/ui/leave.py` (`_job_running`), `lex/lex_app/reflex/ui/context.py` (`_draft_of`), `lex/lex_app/reflex/data.py` (`_key`, `control_params`), `lex/lex_app/reflex/ui/private.py` (`peek`), `lex/lex_app/reflex/ui/workspace.py` (`serve`, `serve_preview`), `lex/lex_app/reflex/ui/follow.py`, `lex/lex_app/reflex/ui/guard.py` (`granted`), `lex/lex_app/reflex/ui/uploads.py` (`receive`), `lex/lex_app/reflex/ui/testing.py` (`_route_of`, `_route_values`, `_router_data`, `_as_browser_sends`), `lex/lex_app/reflex/ui/pages/vocab.py` (`Button.takes_values`), `lex/lex_app/reflex/ui/pages/table_parts.py` (`data_table`) |
| Test file | `lex/test_project/tests/init/test_1ie_ui_parked_minor_fixes.py` |
| Test classes | `TestCluster01ie_Lifecycle` (1.1608, 1.1610, 1.1611, 1.1614, 1.1616, 1.1617), `TestCluster01ie_DialogCheck` (1.1609), `TestCluster01ie_KeysAndParameters` (1.1612–1.1613), `TestCluster01ie_PlantedLinks` (1.1615), `TestCluster01ie_HarnessAndBuild` (1.1618–1.1621), `TestCluster01ie_DropForAnEarlierVisit` (1.1622) |
| Fixtures | `B12Watch` (`stop_on_leave` job), `B12Writer`/`B12Shown` (a working copy), `B12Export` (a followed job), `B12Secret` (a private value), `B12Groups`, `B12Ledger`/`B12Rules` (a check handing on), `B12Router`, `B12Lines`; `_Backend` (1hm), `_BookReader` (1hw), the statement form (1gb) |
| Tests landed | **15 pass / 0 fail** (nine failed at 7c4ae875; 1.1608, 1.1614, 1.1615, 1.1617, 1.1622 test only, each killed by a mutation of its check; 1.1616 pins the property: the own-tab exclusion is equivalent through the public entry) |
| Status | ✅ Complete |

Parked Minor findings of the reviews of B2, B3 (N4), B7 (n-1, n-2), B8 (R1, N1), B11 (m-1, m-3, n-1, n-2, n-5) and R38's
longer list (2026-12-01). Strengthened: 1.1401 (a calculation page's overlays built), 1.1408 (the sentence as one
message), 1.1409 (the failing summary's toast, a review cancelled while its summary works) in 1hg.

### Batch 1ic — lex.ui drawn as designed ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1601 – 1.1607 |
| Type | U (page builds through `ui.table`, `ui.status`, `ui.queue_table`, `ui.cards`, `ui.form`, `ui.stats`, `ui.message`; the stylesheet through `lex_head_components`) |
| Files covered | `lex/lex_app/reflex/ui/pages/tables.py` (`_toolbar`), `table_parts.py` (`views_bar`, `filter_row`, group toggle), `vocab.py` (`MEANINGS`, `meant`, `badge`, `notice`, `toned`, `status`, `Stat`, `stats_bar`), `queueparts.py`, `cards.py`, `live.py`, `forms.py` (file field), `kinds.py`, `exportparts.py`, `lex/lex_app/reflex/_js/lex_rfds.css` |
| Test file | `lex/test_project/tests/init/test_1ic_ui_drawn_as_designed.py` |
| Test classes | `TestCluster01ic_DrawnAsDesigned` (1.1601–1.1607) |
| Fixtures | `LookFunds` (rows taking `view`, a queue, actions) |
| Tests landed | **7 pass / 0 fail** |
| Status | ✅ Complete |

Visual pass against the lex.ui explainer's drawings (2026-12-01); screenshots before/after/target kept outside the repository.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 1.1601 | A table's filters stand on one line, each named beside it | toolbar marked `data-lex-toolbar`; one `rfds-filter-bar` holding the dropdown, the chips, the switch in order; dropdown and chips side-labelled; switch top-labelled; stylesheet centres toolbar, filter bar and one-line switches |
| 1.1602 | A status word takes the tone its meaning has | Done/Approved success, Waiting/PENDING warning, Failed danger, In_Progress info, investing neutral; tones= and tone= win; a state value and a status column look the meaning up in the browser, one badge per tone; pills marked |
| 1.1603 | Headers, cells and group rows as designed | number header's sort mark after its words, centred; cells on one line (details wrap); group rows a soft band, toggle with a chevron, in line with the first column |
| 1.1604 | A queue is drawn as a table | `rfds-data-table` > scroll > Radix table root, header and body; number header `rfds-num`; header cells padded; "n of m done" before the buttons |
| 1.1605 | A card pairs its facts and lines up its parts | title, then status and switch; facts as label/value grid; actions marked; 16rem columns; no rule under the switch |
| 1.1606 | A live part's switch and a file field line up | "Pause updates" top-labelled (no side column); the file drop zone `data-rfds-width` full |
| 1.1607 | Record page, key figures, notices and pills at the design's measures | record page container query at 52rem; header facts full width; tiles and bar marked and measured; message compact and marked; pill radius full, caption size, no icon |

### Batch 1if — lex.ui family I1: live fields, files, a counted length, rows from the state, dialogs that name, tick and follow up ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1630 – 1.1647 (family I1 holds 1.1630 – 1.1679) |
| Type | I (pages built, their events through `ui.testing.Harness`; U for the build checks) |
| Files covered | `lex/lex_app/reflex/ui/forms.py` (`Expect.most`, `Receives.live`, `clean`, `receive`, `_emptied`, `LiveForm`, `live`, `live_event`, `_missing`, `_seen`, `forget_live`), `lex/lex_app/reflex/ui/pages/forms.py` (`field(max_length=, on_change=)`, `Field.control/_counted/_kept/_held_control`, `repeat(value=)`, `Live`, `live_of`, `missing_line`, `form(missing=)`), `lex/lex_app/reflex/ui/pages/dialogs.py` (state-value title, `acknowledge=`, `ticks_of`, `all_ticked`, `follow_up`, `on_page`, `name_of`), `lex/lex_app/reflex/ui/state.py` (`ui_form_live`, `ui_dialog_next`, `_ui_opening`, `ui_dialog_submit`), `lex/lex_app/reflex/ui/results.py` (`open_dialog`), `lex/lex_app/reflex/ui/handlers.py` (`_shown`, live receives), `lex/lex_app/reflex/ui/review.py` (`summary(acknowledge=)`), `lex/lex_app/reflex/ui/pages/jobparts.py` (`ReviewView.open`), `lex/lex_app/reflex/ui/pages/kinds.py` (`overlaid`, `Kind.build`), `lex/lex_app/reflex/ui/testing.py` (`Harness.fill`, `fields`) |
| Test file | `lex/test_project/tests/init/test_1if_ui_fields_forms_dialogs.py` |
| Test classes | `TestCluster01if_FieldsFormsDialogs` (1.1630–1.1647) |
| Fixtures | `IfLive` (a live visit form), `IfFiles` (a bundle read on drop, a field of 40 files), `IfText` (lengths, rows), `IfDialogs` (follow-up, title, boxes), `IfReview` (a review whose summary adds boxes) |
| Tests landed | **18 pass / 0 fail** (all eighteen failed before the change: the module did not import) |
| Status | ✅ Complete |

Family I1 spec: `docs/superpowers/specs/2026-12-01-lex-ui-family-i1-design.md` (2026-12-01). `test_1cm` 1.783 gains `open_dialog`.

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

### Batch 1ig — lex.ui family I2: tables, pages and the rest ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1680 – 1.1702 |
| Type | U (pages built and compiled; events through `ui.testing.Harness` and `ui.testing.run`) |
| Files covered | `lex/lex_app/reflex/ui/pages/vocab.py` (status tone, `marked_text`, `Each(key=)`, `Pick`, `Keys`), `pages/exportparts.py`, `pages/jobparts.py` (`OutcomeView.load/stored/download`, `stored_file`), `workspace.py` (`Ending.record`, `drop_ending`), `handlers.py` (`export_record`, the pick check), `picks.py`, `pages/kinds.py` (`placed_sections`), `pages/table_parts.py`, `pages/rows_table.py` (`ticked_field`, `picture_address`, `search_feed`), `pages/tables.py`, `pages/cards.py`, `pages/finds.py`, `state.py` (`ui_find`, `ui_found`), `pages/declare.py` (`opens_raw_pages`), `context.py` + `auth.py` (claims), `testing.py` (params from the address, `claims=`), `_js/lex_rfds.css` |
| Test file | `lex/test_project/tests/init/test_1ig_ui_family_i2.py` |
| Test classes | `TestCluster01ig_FamilyI2` (1.1680–1.1702) |
| Fixtures | `I2Fund` (report job, `_stored_report`), `I2Guarded`, `I2Review` (documents, picks), `I2Pick` (`chosen`), `I2Find`, `I2Tiles`, `I2Claims` + rule `i2_admin`, `I2Keys`, `I2Leave`; pages /i2/funds/[key], /i2/tools/[tool] |
| Tests landed | **23 pass / 0 fail** |
| Status | ✅ Complete |

Family I2 (G20, G24, G25, G26, G31, G32, G34, G36-G40; 2026-12-01). 1.800 (1cs), 1.1033 (1ew) and 1.1035 (1ey) brought to the design.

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

Fix round 1 (review I2-1..I2-4, M1-M10): 1.1694 is now A -> raw page -> B with the opener lex-app added in a real served app (A reset on B, not on the raw page, nothing of A reset back on A); 1.1701 added (I2-2); 1.1681 (M1), 1.1686 and 1.1698 (M6), 1.1689/1.1690 (M2), 1.1691 (M3), 1.1693 (M9: lex-app's own pages get no opener), 1.1696 (M7), 1.1699 (M4: RFDS's hotkey region, the single-key preference) strengthened. Ten scenarios fail with the fix round's hunks reverted.

Fix round 2 (re-review R1-1..R1-4): 1.1693 adds a ui.raw_build page (gets the opener) and lex-app's not-found page (none); 1.1699 two regions of one label (distinct ids, named once); 1.1681 both mark conditions; 1.1689's docstring; 1.1702 added. Each new check fails with its hunk reverted.

### Batch 1ih — Final review fix B13: a filtered column with too many values drops its dropdown, not the table ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1750 – 1.1752 |
| Type | U (Reflex's event processor through `ui.testing.Harness`; a page build) |
| Files covered | `lex/lex_app/reflex/ui/pages/rows_table.py` (`_choices`, `_fetch_page`, `crowded`, `close`), `lex/lex_app/reflex/ui/pages/tables.py` (`_toolbar`) |
| Test file | `lex/test_project/tests/init/test_1ih_ui_crowded_filter.py` |
| Test classes | `TestCluster01ih_CrowdedFilter` (1.1750–1.1752) |
| Fixtures | `CrowdedB13.funds` (as many funds as `FUNDS["n"]`, each open or closed) |
| Tests landed | **3 pass / 0 fail** (all three failed at 14d79280, run on a snapshot of it) |
| Status | ✅ Complete |

Final review R60, decision challenge S6-DC2 accepted (2026-12-01). The same batch (B13, R55) made
`test_plan_aggregates.py validate` clean: two-letter file names read; 1dg (above) and cluster 8's 8aa–8ad recorded;
1ad's two batches renumbered where they collided (the asset bundle 1.247–1.302 → 1.1753–1.1808, the theme follower's
1.283–1.294 → 1.1809–1.1820); letters ic, if, ig reserved for the branches that hold them; twenty stale "Tests
landed" counts corrected.

### Batch 1ii — Final review fix B12, fix round 1: the B12 review's minor findings ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1821 – 1.1826 |
| Type | U (page builds; `ui_open` and handlers through `ui.testing.Harness`) |
| Files covered | `lex/lex_app/reflex/ui/pages/kinds.py` (`Kind.build`: `pairs` before `with_overlays`), `lex/lex_app/reflex/ui/state.py` (`ui_open`: the sweep's `after_job` after `leave.on_open`), `lex/lex_app/reflex/ui/runs.py` (`can_stop` through the state's own methods; `sweep`'s `HOLDING_SECONDS`), `lex/lex_app/reflex/ui/pages/vocab.py` (`marked`, `_filled`), `lex/lex_app/reflex/ui/testing.py` (`_route_values`: `splat`) |
| Test file | `lex/test_project/tests/init/test_1ii_ui_b12_review_round_1.py` |
| Test classes | `TestCluster01ii_B12ReviewRound1` (1.1821–1.1826) |
| Fixtures | `B12rDesk` (a form, a dialog, four jobs), `B12rWriter`/`B12rShown`/`B12rCalm` (the pages /b12r/writer and /b12r/calm), `B12rRouter` |
| Tests landed | **6 pass / 0 fail** (five failed at 14d79280 (1.1821, 1.1822, 1.1823's three stopping jobs, 1.1824, 1.1826; run on a snapshot of it); 1.1825 pins a bound that held, and fails there with the bound removed (a mutation of runs.sweep)) |
| Status | ✅ Complete |

B12 review m-1, m-2, m-4, n-1, n-2, n-3 (2026-12-01); the docs items m-3 (the Stop rule on every page showing Stop)
and n-4 (positional-only parameters) went with B13's docs. Decision X16 in the adoption-gaps-2 spec; roadmap row 55.
The whole-cluster run of this round found 1.817 (1cw) pinning the table error R60 (B13) replaced: brought to the design
(commit before this one).

### Batch 1ij — Final review fix B13, fix round 1: Stop only for a job whose own run can stop ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1827 |
| Type | U (`runs.can_stop`; a form's job progress built) |
| Files covered | `lex/lex_app/reflex/ui/runs.py` (`can_stop`: `reports`, `returned`, `hands_back`), `lex/lex_app/reflex/ui/pages/forms.py` (`job_progress`) |
| Test file | `lex/test_project/tests/init/test_1ij_ui_b13_review_round_1.py` |
| Test classes | `TestCluster01ij_B13ReviewRound1` (1.1827) |
| Fixtures | `B13rJobs` (seven jobs over the generator methods `_chunks`, `_names`, `_ticking` and `_delegate`) |
| Tests landed | **1 pass / 0 fail** (its looped, joined and listed subtests failed before the fix) |
| Status | ✅ Complete |

B13 review m-1, I-1, m-2, m-3 (2026-12-01). I-1: `.github/workflows/docs_site.yml` names its empty project
`no_project` (the folder's name is the project's Django app label; `no-project` is refused). m-2: "When not to use
it" and "The way out to raw Reflex" on addresses, clicks, jobs, on-open, testing, records and what-code-knows.
m-3: the renumbered 1ad tests' methods carry their scenario numbers (`test_1_1753_...`-`test_1_1808_...`,
`test_01_1809_...`-`test_01_1820_...`); BUG-033 cites `test_1_1787`/`test_1_1788`.

### Batch 1ik — Family I1, fix round 1: follow-ups only from their handler, values on the server, live forms after a navigation ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1828 – 1.1843 |
| Type | I (U for the build checks) |
| Files covered | `lex/lex_app/reflex/ui/state.py` (`ui_dialog`, `_ui_opening`, `ui_dialog_next`, `ui_dialog_submit`, `_ui_close_asking`, `ui_open`), `lex/lex_app/reflex/ui/pages/dialogs.py` (`follow_up`, `follow_only`, `keyed`, `on_page`, `name_of`, `_title`), `lex/lex_app/reflex/ui/review.py` (`plain_dialog`, `guard_follow_up`), `lex/lex_app/reflex/ui/handlers.py` (`_shown`), `lex/lex_app/reflex/ui/forms.py` (`clean`, `_emptied`, `live`, `live_on`, `forget_live`, `forget_built`, `live_event`), `lex/lex_app/reflex/ui/pages/forms.py` (`Live.watchers`, `live_of`, `Repeat._row_value`, `Field._counted`), `lex/lex_app/reflex/ui/uploads.py` (`forms_space`), `lex/lex_app/reflex/ui/pages/jobparts.py` (`ReviewView.confirm`, `recheck`, `_summarize`), `lex/lex_app/reflex/ui/testing.py` (`Harness` start verdicts) |
| Test file | `lex/test_project/tests/init/test_1ik_ui_family_i1_fix_round.py` |
| Test classes | `TestCluster01ik_FamilyI1FixRound` (1.1828-1.1843) |
| Fixtures | `IkFollow`/`TELL`/`NOTE` (follow-ups with and without check=), `IkDesk`/`desk` (main() learned at the start), `IkAck` (fields named ack), `IkLive`, `IkDialogLive`, `IkDrawn`, `IkReview`, `IkFiles`, `IkPlain`, `IkAgain`/`FIRST`/`SECOND`, `IkShared`/`SHARED` |
| Tests landed | **16 pass / 0 fail** (All 16 failed at 84b4b2f7 (run on a snapshot of it); 1if's 1.1642 fails with dialogs.on_page searching every page (a mutation).) |
| Status | ✅ Complete |

Review I1 (2026-12-02): I1-1 (Critical) a dialog in `overlays=` opens only as its handler's follow-up, and its submit
always spends the one-time key (guarded at build, in every process); I1-2 the values stay server-side; I1-3 the box
group is `_ack`; I1-4 a page's opening keeps its own live forms' baselines, a missing one is the empty form; I1-5 CRLF
counts as one; I1-6 1if's 1.1642 now builds ELSEWHERE on another page; M1-M9 as the scenarios say; M10 was already
fixed by the merge (session file, `lex/ui.py` line length); M11 a `Harness` puts back the process's start verdicts
when it closes, so the init files pass in any order.

### Batch 1il — Family I1, fix round 2: a follow-up's values are the server's through a button, a live handler and the page ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1844 – 1.1848 |
| Type | I (U for the build refusals) |
| Files covered | `lex/lex_app/reflex/ui/pages/dialogs.py` (`opened`, `follow_up`, `pinned`, `_BUTTONS`, `_PINNED`), `lex/lex_app/reflex/ui/state.py` (`ui_dialog`, `_ui_opening`, `_ui_dialog_for`, `ui_dialog_next`), `lex/lex_app/reflex/ui/forms.py` (`receive`: `live_dialog`, `dialog_values`, a guarded submit's argument key), `lex/lex_app/reflex/ui/pages/forms.py` (`live_of`) |
| Test file | `lex/test_project/tests/init/test_1il_ui_family_i1_fix_round_2.py` |
| Test classes | `TestCluster01il_FamilyI1FixRound2` (1.1844-1.1848) |
| Fixtures | `IlDesk` with FIRST, SECOND, PINNED, CHECKED, SECRET, OWNED; `IlLive`/PICK; `_Elsewhere` (the run's person another than the tab's) |
| Tests landed | **5 pass / 0 fail** (1.1844-1.1847 failed at 2d3d3867 (run on a snapshot of it); 1.1848 passed there (the binding held) and fails with the person check removed from ui_dialog_next (a mutation).) |
| Status | ✅ Complete |

Re-review I1 R1-1..R1-4 (2026-12-02): a check-less follow-up dialog may be opened by another page's button only with
values written in the page (pinned; a button with page values is refused at build, in either order); a dialog's live
handler runs only for the open dialog of the tab's person, with the server's values; a dialog-guarded submit has no
argument key in `ui_running`; 1.1848 binds the pending follow-up to its person.

### Batch 1im — Family J: row handlers, a form's second button, forms in steps and sections, server rows, a search the address starts ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1849 – 1.1861 |
| Type | I (U for the build refusals) |
| Files covered | `lex/lex_app/reflex/ui/forms.py` (`Receives.live_row/aside/marks`, `register`, `receive`, `LiveForm.rows`, `live`, `live_event`, `_rows_changed`, `_row_numbers`, `server_rows`, `row_expect`, `_field_rows`, `check`, `_missing`, `_seen`, `_emptied`), `lex/lex_app/reflex/ui/pages/forms.py` (`live_of` row handlers, `form_values`, `aside`, `Form.buttons`, `Fields`/`fields`, `FieldRows`/`field_rows`), `lex/lex_app/reflex/ui/handlers.py` (`_in_place`, marks), `lex/lex_app/reflex/ui/uploads.py` (`_refusal`: a step's gate), `lex/lex_app/reflex/ui/pages/steps.py` (`gate_of`, a body holding `ui.fields`), `lex/lex_app/reflex/ui/pages/kinds.py` (`Section._content`, `Record._sections`, `_drawn`, `_entry`, `pairs`), `lex/lex_app/reflex/ui/pages/finds.py` (`query=`, `Following`, `opening`, `written_back`, `check_followed`), `lex/lex_app/reflex/ui/pages/parts.py` (`shown`), `lex/lex_app/reflex/ui/state.py` (`ui_open`, `ui_find`, `ui_form_live`), `lex/ui.py` |
| Test file | `lex/test_project/tests/init/test_1im_ui_family_j.py` |
| Test classes | `TestCluster01im_FamilyJ` (1.1849-1.1861) |
| Fixtures | `ImRows` (order lines with row handlers and buttons=), `ImFiles`, `ImTool` (a three-step tool: ui.fields setup, field_rows decisions, a confirmed job; locks as computed vars), `ImDesk` (a record section's ui.fields), `ImSteps`/`ImElsewhere` (server rows of six kinds), `ImFind` |
| Tests landed | **13 pass / 0 fail** (each declares an API absent at 41785ff6; the row check, the drop gate and the moved-key check removed in turn made 1.1850, 1.1854 and 1.1857 fail) |
| Status | ✅ Complete |

Family J (G41-G44, 2026-12-02; spec `docs/superpowers/specs/2026-12-02-lex-ui-family-j-design.md`, roadmap decision
63): a `ui.repeat` row's field runs `def item_changed(self, row, values)` for each row that changed, worked out by
the server's per-row digests; `ui.form(buttons=)` acts on what the form holds, checked as a submit, marking nothing
else; `ui.fields` is a form in a section or a step, whose lock refuses its handlers and drops; `ui.field_rows` edits
the server's rows, each its own kind, refused whole when a key moved; `ui.find(query=)` starts from the address and
writes it back, `visible=FIND.searching` / `FIND.found_in(...)` follow it. Allocated "im" ("il" was taken).

### Batch 1in — Family J, fix round 1: a form's checks read the submit's state, typing keeps the visit, dropped and malformed rows ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1862 – 1.1873 |
| Type | I |
| Files covered | `lex/lex_app/reflex/ui/forms.py` (`Receives.owner`, `register`, `owner_of`, `receive`, `_field_rows`, `live_event`), `lex/lex_app/reflex/ui/handlers.py` (the action and job checks read the owner), `lex/lex_app/reflex/ui/pages/forms.py` (`aside`, `live_of`: the owner; `aside` places nothing of its own), `lex/lex_app/reflex/ui/state.py` (`ui_find`, `ui_open`'s reconnect test), `lex/lex_app/reflex/ui/pages/finds.py` (`carried`, `forget`), `lex/lex_app/reflex/ui/pages/steps.py` (`_without`, `same_address`), `lex/lex_app/reflex/ui/pages/declare.py` (`forget_built`) |
| Test file | `lex/test_project/tests/init/test_1in_ui_family_j_fix_round.py` |
| Test classes | `TestCluster01in_FamilyJFixRound` (1.1862-1.1873) |
| Fixtures | `InClose`/`InTemplates` (a closing whose button and live handlers sit on a templates state), `InWork` (a steps page with a query= box and a form with a file), `InRows`, `InBroken`, `InLines`, `InButton` |
| Tests landed | **12 pass / 0 fail** (1.1872 fails at 3081b188; 1.1873 fails without `finds.adopted`; each fix reverted in turn fails its scenario: the owner ignored → 1.1862, 1.1863; the address not carried → 1.1864, 1.1865; the reconnect compared as text → 1.1865; no `finds.forget` → 1.1866; no check past the rows → 1.1867; the live ValueError let through → 1.1868; the old marks test → 1.1870) |
| Status | ✅ Complete |

Review J (2026-12-02): J-1 every handler receiving a form's values is checked against the submit's state
(`Receives.owner`), chosen over refusing such buttons at build; J-2 `ui_find` keeps the visit's address in step with
what the box writes and the reconnect test decodes addresses; m-1 a key past the state's rows refuses the field; m-2
malformed live rows are logged, no missing line; m-3 the bound (max= runs per message) is kept and documented; m-4
the button's marks are pinned (1.1870), and `aside()`'s redundant `steps.placed` is dropped with where a button may
sit pinned (1.1871); n-1 a rebuilt page forgets its query= boxes; n-2 1.1860's docstring;
n-3 forms.md's walk-through.

Re-review round 1, R1-1 (2026-12-02): a step clicked within a round trip of a search, before the box's script wrote
`q` to the address, was still a new visit. `steps.only_moved` and the reconnect test (`steps.same_address`) now set
the page's own `query=` parameters aside (`finds.params_of`); every other parameter still counts, a locked step stays
locked and a person change still resets. `finds.carried` is removed (one mechanism). Scenario 1.1872 extends 1in.

Re-review round 2, R2-1 (2026-12-02): on a steps page a link to the same page with another `q` kept the old search
while the address showed the new one. The address and the box now agree: a step click's redirect carries the
server's search (`finds.with_texts`), and a same-visit `ui_open` (a step move, a reconnect) adopts a page `query=`
parameter the address holds that differs from the box (`finds.adopted`); an absent one keeps the box's text. It is
never a new visit. Scenario 1.1873 extends 1in; 1.1872 now asserts the redirect carries `q=Grace`.

### Batch 1io — Family K: a job's bar where the page places it, items and rows of several parts, a button that is the item's value, a search that says it found nothing ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1874 – 1.1889 |
| Type | I (U for the build refusals) |
| Files covered | `lex/lex_app/reflex/ui/pages/jobparts.py` (`JobProgress`, `job_progress`), `lex/lex_app/reflex/ui/pages/forms.py` (`job_progress(label=)`, `FieldRows.beside`/`_beside`, slots keyed by their input, hidden rows, `own_words`' hint), `lex/lex_app/reflex/ui/forms.py` (`server_rows`: hidden, `_field_rows`: hidden problems), `lex/lex_app/reflex/ui/pages/vocab.py` (`Each`, `item_parts`, `Button.keyed`, a value button's words and name, the cell place, `CONTENT`), `lex/lex_app/reflex/ui/picks.py` (`hold_key`, `keyed`, `key_checked`), `lex/lex_app/reflex/ui/handlers.py` (the key check of actions and jobs), `lex/lex_app/reflex/ui/pages/finds.py` (`found_in(otherwise=)`, `Following.placed`/`nothing_found`), `lex/lex_app/reflex/ui/pages/kinds.py` (`_drawn`, `_entry`), `lex/lex_app/reflex/ui/pages/tables.py` (`column(tag=)`, `show=` buttons, `tagged`), `lex/lex_app/reflex/ui/pages/table_parts.py` (`data_table`, `_builder.identity_cell`), `lex/ui.py` |
| Test file | `lex/test_project/tests/init/test_1io_ui_family_k.py` |
| Test classes | `TestCluster01io_FamilyK` (1.1874-1.1889) |
| Fixtures | `KoBar` (an action handing on to a stoppable job, a quiet job, a queue), `KoItems` (documents: a tick, lines, an owner choice, Open/Archive/Note), `KoRows` (closing steps with a state, findings, a hidden row, a filter), `KoChoose` + `CHOOSE` (lines whose region is the button, a checked dialog), `KoFind` (people searched, tagged rows) |
| Tests landed | **16 pass / 0 fail** (each declares an API absent at df90016d; the key checks in `handlers.py`, the hidden-row line and the identity cell's tag removed in turn made 1.1876, 1.1878, 1.1879 and 1.1883 fail) |
| Status | ✅ Complete |

Family K (G45-G49, 2026-12-02; spec `docs/superpowers/specs/2026-12-02-lex-ui-family-k-design.md`, roadmap decision
67): `ui.job_progress(State.job)` places a job's bar for a job another handler starts; `ui.each` returns a list as an
item's group, and in a keyed list a button whose first value is the item's key runs only for an item the state holds
now (actions and jobs); `ui.field_rows(beside=)` draws parts beside each row's input, built once over the rows, and a
row's `"hidden": True` keeps its input saved and checked (its problem named above the rows); a button labelled with an
item's value opens a shared `ui.dialog`, also as a table cell (`show=`), never blank; `FIND.found_in(rows,
otherwise=)` says nothing was found in the part's place; `ui.column(tag=)` draws a tag beside a cell's text. Allocated
"io", the next letter of this line.

Review K, fix round 1 (2026-12-02): K-1 a keyed item's `opens=` button opens its dialog only for a key the list
holds (`State.ui_dialog`, `dialogs._ITEMS`), with or without the project's `check=`, and the dialog's submit is that
list's handler (1.1884); K-2 a keyed list's handler placed anywhere else stops the build, in either order, naming
both places (`steps.placed(keyed=)`, `picks.place_key`/`place_plain`; hand-ons documented) (1.1885); n-1
`picks.forget` on rebuild (1.1886); m-1 `otherwise=` quotes every brace but `{text}` (1.1887); m-2 hidden rows
documented as reaching the browser; K-3 the session's tally replaced by a measured run. Scenarios 1.1884-1.1887
extend 1io; 1.1880's table cell now opens a dialog of its own (CHOOSE's submit belongs to the keyed list).

Re-review round 1, R1-1 (2026-12-02): a `@ui.rows` table's cell button (`ui.column(show=)`, first value `row["id"]`)
opened its dialog, and ran the submit, for a row the table never showed. The cell is now held like a keyed list whose
list is the table's rows: its handler, or its dialog's opening and submit, run only for a row the table holds for
this tab and person, checked by the table's own `row_key` (the check `table_actions.given` uses for a table's held
actions); a cell's button on a model table is refused at build. Scenario 1.1888 extends 1io.

Re-review round 2, R2-1 (2026-12-02): the cell check fixed the row's key to `id`, so a table with `key="code"` was not
checked. The cell's item now names the table's own key (`table.key or "id"`), and a cell button passing `row["id"]`
(the same key in the browser, `rows_table._wire`) counts too. Scenario 1.1889 extends 1io.

### Batch 1ir — Batch L: a state's value in date and percent fields, another state in a search, money in a review, a search's values in a test, a foreign key's label ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1950 – 1.1954 |
| Type | U (1.1950), I (1.1951-1.1953), E (1.1954) |
| Files covered | `lex/lex_app/reflex/ui/pages/forms.py` (`held_in_browser`: a field's and a repeat's client state), `lex/lex_app/reflex/ui/context.py` (`Invocation.state_of`, `_snapshot_of`), `lex/lex_app/reflex/ui/pages/jobparts.py` (`_shaped`, `_drawn_value`, the review's facts and figures), `lex/lex_app/reflex/ui/testing.py` (`Harness.search(values=)`, `fill`, `_held_fields`, `search(values=)`), `lex/lex_app/reflex/ui/pages/tables.py` (`ui.column(related=)`, `_related_labels`), `lex/lex_app/reflex/data.py` (`LexTableState.related_labels`, `related_labels`, `table_state(related=)`) |
| Test file | `lex/test_project/tests/init/test_1ir_ui_batch_l.py` |
| Test classes | `TestCluster01ir_BatchL` (1.1950-1.1953), `TestCluster01ir_RelatedLabel` (1.1954, E2E) |
| Fixtures | `IrPlan` (a plan's start day, discount, factor and instalments as state values), `IrDesk`/`IrTool` (favourites on another state; a company searched by region), `IrReview` (a reviewed sale), `UiCustomer` gains `code`; `compiled()`/`undeclared()` compile a page as `reflex run` does and find a component reading a state it has not declared |
| Tests landed | **5 pass / 0 fail**; each fix reverted to the base commit's file fails its scenario (mutation runs) |
| Status | ✅ Complete |

Batch L (2026-12-02; spec `docs/superpowers/specs/2026-12-02-lex-ui-batch-l-design.md`, roadmap decision 71): an
example app written with lex.ui alone crashed in the browser on a date or percent field whose value came from the
state ("ReferenceError: <state> is not defined": Reflex's client state merges only its start's own var data, and
lex.ui's converted start had none), could not read another state in a searched choice's rows handler, showed a raw
float in a review, could not test a search narrowed by the form, and could not choose a foreign key's label. Allocated
"ir" from 1.1950 at the brief's request (family K in parallel).

### Batch 1is — Batch L, the bare look ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1955 – 1.1961 |
| Type | U |
| Files covered | `lex/lex_app/reflex/_js/lex_rfds.css` (the header's product, the record header's width, a fact's label, a card's facts), `lex/lex_app/reflex/ui/pages/kinds.py` (record and list pages in `rfds.page`), `lex/lex_app/reflex/ui/pages/vocab.py` (`Fact._wrap`), `lex/lex_app/reflex/ui/pages/cards.py` (a card's link, its status once), `lex/lex_app/reflex/ui/pages/tables.py` (`_row_actions(links=)`), `lex/lex_app/reflex/ui/pages/parts.py` (the "card" place), `lex/lex_app/reflex/ui/pages/steps.py` (one quiet line), `docs_site/content/make-it-your-app/look.md` |
| Test file | `lex/test_project/tests/init/test_1is_ui_batch_l_look.py` |
| Test classes | `TestCluster01is_BatchLLook` (1.1955-1.1961) |
| Fixtures | `IsDesk` (suppliers as cards, steps with locked reasons), `suppliers()` (a record with facts, help, a status and cards) |
| Tests landed | **7 pass / 0 fail**; all seven fail with the base's files mounted over the fix |
| Status | ✅ Complete |

The bare look (V1-V7): the frame's name in the chrome's colour; record and list pages in RFDS's page margins; the
record header as wide as the page header and a fact's label on one line with its "?"; a card's labels whole and its
status once; one quiet line for the next locked step; a card's link as a link; the light frame under a dark
preference documented as lex-app's rule. Existing needles updated for the intended changes: 1ic 1.1605 (the card's
grid), 1gh 1.1271 (one quiet line), 1ft 1.1221 and 1gx 1.1350 (a fact or figure carries its shape). Before/after screenshots of a neutral
demo (made-up data, CPU-only sandboxed Chrome) in the batch's report.

### Batch 1it — Batch L, review round 1: a state's value in every field of every form, a foreign key's label the person may not read or see ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1962 – 1.1965 |
| Type | U (1.1962), E (1.1963-1.1965) |
| Files covered | `lex/lex_app/reflex/ui/pages/held.py` (`held_in_browser`), `lex/lex_app/reflex/ui/pages/forms.py`, `dialogs.py`, `kinds.py`, `lex/lex_app/reflex/shell.py` (every client state through `held_in_browser`), `lex/lex_app/reflex/data.py` (`related_labels`: a masked field, a failing function), `lex/lex_app/reflex/ui/pages/tables.py` (`ui.column` docs), `docs_site/content/show-your-data/tables.md` |
| Test file | `lex/test_project/tests/init/test_1it_ui_batch_l_review.py` |
| Test classes | `TestCluster01it_EveryFieldEveryForm` (1.1962), `TestCluster01it_RelatedLabelFallsBack` (1.1963-1.1965, E2E) |
| Fixtures | `ItAll` (every kind of start value, a repeat's rows, field_rows' rows, a handler per form), `DIALOG`; `UiVendor` (one readable, one not, one read without its code), `UiVendorOrder` (an order with a note); 1ir's `compiled()`/`undeclared()` |
| Tests landed | **4 pass / 0 fail**; each fails with its fix reverted or mutated (see the allocation note) |
| Status | ✅ Complete |

Review L (2026-12-02): L-1's compile flags in `ui.field_rows` and a dialog were reads in mount effects, which Reflex
writes above the component's `useContext` lines and runs after the render -- each component declares the state,
and the browser shows the rows with no error (neutral demo at 60dea513). The detector now tells a render-time read
from an effect's; every client state goes through `held_in_browser` (a setter bound to a state value already carries
its var data in Reflex: a component reading the state only that way declares it, pinned too). m-1 a masked field or a failing `related=` function keeps
the record's name; m-2 an unreadable related record keeps its name, tested; m-3 sort and search keep to the key and
the model's own text columns, documented. Letter "it", scenarios from 1.1962, as the brief asked.

### Batch 1iu — Batch M: a refusal shown in place offers its button; one section, a wide table, a searched grid ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.1966 – 1.1977 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/results.py` (`Refuse(action=)`, `_toast_action`), `lex/lex_app/reflex/ui/handlers.py` (`Outcome.action`, `_classify`, `_toast`, `_ask`, `_NotPermitted`, `check_page_requires`, `declared_handler`), `lex/lex_app/reflex/ui/offers.py` (new), `lex/lex_app/reflex/ui/state.py` (`ui_offers`, `_ui_offers`, `ui_offered`, `_ui_start`), `lex/lex_app/reflex/ui/runs.py`, `lex/lex_app/reflex/ui/rows.py` (`failure`), `lex/lex_app/reflex/data.py` (`ReadAgain.refused_offer`/`run_offer`, `_fetch_page`), `lex/lex_app/reflex/ui/pages/rows_table.py` (`_all`), `lex/lex_app/reflex/ui/pages/tables.py` (`read_failed`), `lex/lex_app/reflex/ui/pages/kinds.py` (`states`, `without_section_nav`), `lex/lex_app/reflex/shell.py` (`_decided`), `lex/lex_app/reflex/ui/pages/forms.py` (`_refusal`), `lex/lex_app/reflex/ui/pages/cards.py`, `lex/lex_app/reflex/ui/pages/finds.py` (`grid_says_nothing_found`), `lex/lex_app/reflex/ui/uploads.py`, `lex/lex_app/reflex/ui/guard.py`, `lex/lex_app/reflex/_js/lex_rfds.css`, `docs_site/content` (clicks, on-open, permissions, one-record, tables, list) |
| Test file | `lex/test_project/tests/init/test_1iu_ui_batch_m.py` |
| Test classes | `TestCluster01iu_RefusalOffers` (1.1966-1.1969), `TestCluster01iu_RuleOffers` (1.1970, FrameCase), `TestCluster01iu_BatchMLook` (1.1971-1.1974), `TestCluster01iu_OfferLifetime` (1.1975-1.1977) |
| Fixtures | `IuDesk` (a desk whose session can end: `reload_page`, `restore` requiring `lex_app.Order:restore`, a refusing press, form and rows handler), `IuLedger` (a load refused offering `restore(7)`), `session_alive` (a rule that grants, returns or raises `ui.Refuse(action=)`), `IuGuarded`; `ui.testing.Harness` |
| Tests landed | **12 pass / 0 fail**; each fails with the base commit's source and docs mounted over the fix, 1.1975-1.1977 at c7aeb33b (see the allocation note) |
| Status | ✅ Complete |

Batch M (2026-12-03; roadmap decision 72, spec `2026-12-03-lex-ui-batch-m-design.md`). G50: `ui.Refuse(action=)` --
raised by a handler or answered by a `@ui.rule` -- offers its button in a press's toast, a form's refusal, a table's
failed read, a part's failed load and under a page's no-access notice; the browser sends only the place, the server
runs the declared handler it noted, under that handler's own `requires=`. V8 a one-section record draws no "On this
page"; V9 text cells wrap between words before a table scrolls (the one-line rule of 1a24a646 replaced; 1ic 1.1603's
needle updated); V10 a searched grid that found nothing says one line. A form's refusal now holds the offered button's
event (drawn only while a refusal offers one): 1dj 1.842, 1dl 1.853 and 1dn 1.860 assert the submit plus exactly one
`ui_offered` (review round 1, m-1).

Review round 1 (review M, 2026-12-03): M-1 an offer lives only while its refusal is shown -- once, on its page, for its
person; a new visit keeps only a kept form's; a press's refusal keeps its offer with its toast only (`toast:<n>`, one
at a time, dropped by the toast's close, the next press and the next refusal toast); m-2 a table's offer is checked
against the person through lex.ui's resolver. Tests 1.1975-1.1977. Screenshots: `~/.cache/lex-rigs/batchM/shots/`.

### Batch 1iv — Batch T: the reference design as lex.ui's default look ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.2000 – 1.2018 (round 2: 1.2007 – 1.2013; round 3, review T: 1.2014 – 1.2018; 1.2014 – 1.2029 reserved for this batch) |
| Type | U |
| Files covered | `lex/lex_app/reflex/look.py` (new: the tokens, `colours()`, `LEX_UI_ACCENT`), `lex/lex_app/reflex/theme.py` (variables from the look, the parts' rules), `lex/lex_app/reflex/design.py` (`brand_spec`, `lex_head_components`), `docs_site/docs_site/theme.py` (the docs frame's accent), `docs_site/content/make-it-your-app/look.md`; round 2: `ui/pages/vocab.py` (`meant_in_browser`, `present_in_browser`), `ui/pages/forms.py` (`footer`, `_refusal`), `dialogs.py`, `jobparts.py`, `table_parts.py` (the selection toolbar), `_js/lex_rfds.css` (group rows in the narrow view) |
| Test file | `lex/test_project/tests/init/test_1iv_ui_theme_look.py` |
| Test classes | `TestCluster01iv_Tokens` (1.2000-1.2001), `TestCluster01iv_Type` (1.2002), `TestCluster01iv_Parts` (1.2003-1.2004), `TestCluster01iv_Override` (1.2005), `TestCluster01iv_Docs` (1.2006); round 2: `TestCluster01iv_Round2Tables` (1.2007, 1.2010), `TestCluster01iv_Round2Footers` (1.2008-1.2009), `TestCluster01iv_Round2Chrome` (1.2011-1.2013); round 3: `TestCluster01iv_Round3Contrast` (1.2014-1.2016), `TestCluster01iv_Round3Narrow` (1.2017-1.2018) |
| Fixtures | `REFERENCE` (the explainer's light and dark tokens), `TEALS`; `_mode_block`, `_rule` read the generated stylesheet; `TeeCalls` (a grouped table with a status and a tag column, two actions on the ticked rows), `_node` (the browser's expression run under node) |
| Tests landed | **19 pass / 0 fail**; 1.2000-1.2006 fail at the base commit's theme.py, design.py, docs theme and look.md; 1.2007-1.2013 fail at round 1's code (b7c488d9); 1.2014-1.2018 fail at round 2's (3da22e42) |
| Status | ✅ Complete |

Batch T (roadmap decision 73, spec `2026-12-03-lex-ui-batch-t-design.md`): the explainer's reference design became
lex.ui's default look -- the tokens in one module, the frame light with a white pill, one blue accent, no teal, Inter
and IBM Plex Mono, the reference's shapes for every part, light and dark, and `LEX_UI_ACCENT` for a project's accent.
Moved where the look intentionally changed: 1bz 1.740-1.744 (now the look's tokens: a white header, a soft
navigation, bordered cards, 7px buttons, the accent scale) and 1bt 1.695 (the brand is the accent), 1.704 (the chrome
is the white header). Before/after screenshots of a neutral demo with every part (made-up data, CPU-only sandboxed
Chrome), light and dark, 1440x1000 and 390 wide, beside the reference rendered the same way:
`~/.cache/lex-rigs/batchT/shots/`. Found, not fixed (layout, not look): a status column in a grouped table crashes
the narrow view on its group rows (present at the base commit; fixed in round 2). Letter "iv", scenarios from
1.2000, as the brief asked.

Round 2 (the lead's review of the comparison shots; 1.2007-1.2013, each test written first and failing at round 1):
the 390px crash of a grouped table with a status column -- the browser's tone lookup called `toLowerCase` on a group
row's missing word, the same error as the "reading 'toLowerCase'" frontend exception in the server log -- is fixed in
`vocab.toned` (`meant_in_browser`, `present_in_browser` make the value text first), and the narrow view no longer
draws a card of dashes for a group row; every dialog and form footer goes through `forms.footer`: Cancel and the
other buttons first, the primary last, on the right; a value refused inside a form or dialog is red, a refused press
stays amber (look.md says so); the selection toolbar reads "N selected · Clear" with its first action primary; a
navigation entry shows an icon only when its page gives one (no letter), and the 768-1279px navigation stays open;
a toast's close is a plain x on the right inside it; the dark danger button's words are dark (7.5:1). The duplicated
"Fund Alpha"/"Fund Beta" in the navigation were the demo's own pages (titled alike), not lex.ui. Shots:
`~/.cache/lex-rigs/batchT/shots/r2before-*`, `r2after-*`, and `r2-*.png` side by side.

Round 3 (review T, `~/.cache/lex-rigs/review-final/review-T.md`; 1.2014-1.2018, each test failing at round 2 first):
T-1 a locked step's words are the muted colour at full strength with its lock (no 70% opacity: 3.07:1 / 3.97:1
before, 5.8:1 / 6.7:1 now); T-2 `LEX_UI_ACCENT` alone works the dark accent out (lightened in 5% steps until 4.5:1 on
the dark panel and canvas, and its buttons' words), each mode's button words are white or ink by contrast, and a
project colour that cannot read at 4.5:1 is used as given with one start-up warning naming the setting and its ratio
(look.md says exactly this); m-1 an input's focus is a 2px accent outline (5.9:1 / 5.6:1 on the panel); m-2 the narrow
view draws a group as a heading card -- tick, toggle with name and count, its actions, its own cells -- and "Show N
more" as a card, replacing round 2's hiding; m-3 look.md says the fonts come from Google Fonts and how to self-host.
1.2004 and 1.2007 moved with T-1 and m-2, and 1hf 1.1382 counts four review dialogs instead of three: the group action is drawn on the wide table's group row and on the narrow view's group card, each a button with its dialog. Shots: `~/.cache/lex-rigs/batchT/shots/r3before-*`, `r3after-*`, `r3-*.png`.

### Batch 1iw — Batch S: what a bare lex.ui app showed the day before a showcase ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.2030 – 1.2050 (review minors 1.2048 – 1.2050; 1.2014 – 1.2029 reserved for batch T) |
| Type | U |
| Files covered | `lex/lex_app/reflex/shell.py` (`lex_page`, `_decided`, `deciding_notice`, `_any_shown`, `header_actions`, `header_search`), `access.py` (`LexAccessState.load`), `dashboards.py` (`overview`, `dashboard_page`), `data.py` (`local_day`, `time_zone`, `_fetch_page`, `ReadAgain.refused_read`), `ui/state.py` (`_ui_start`, `ui_frame_decided`, `ui_failed_refused`), `ui/context.py` (`record_keys`, `Api.list`), `ui/runs.py` (`note_failed`), `ui/rows.py`, `ui/handlers.py` (`on_end`), `ui/pages/tree.py` (new), `tables.py`, `rows_table.py`, `cards.py`, `finds.py`, `declare.py` (`_route_parent`), `calculation.py`, `vocab.py`, `kinds.py`, `steps.py`, `forms.py`, `jobparts.py`, `_js/lex_rfds.css`, `docs_site/docs_site/sandbox/api.py`, `docs_site/content` |
| Test file | `lex/test_project/tests/init/test_1iw_ui_batch_s.py` |
| Test classes | `TestCluster01iw_GrantsFirst` (1.2030), `TestCluster01iw_Overview` (1.2031), `TestCluster01iw_Dates` (1.2032), `TestCluster01iw_ApiKeys` (1.2033), `TestCluster01iw_RowsArrive` (1.2034), `TestCluster01iw_Crumbs` (1.2035), `TestCluster01iw_Columns` (1.2036-1.2037), `TestCluster01iw_Actions` (1.2038), `TestCluster01iw_CalculationForm` (1.2039), `TestCluster01iw_Toolbar` (1.2040-1.2041), `TestCluster01iw_Phone` (1.2042-1.2043), `TestCluster01iw_Quiet` (1.2044-1.2045), `TestCluster01iw_Jobs` (1.2046), `TestCluster01iw_InPlace` (1.2047) |
| Fixtures | `IwFunds` (invented funds: rows with date-times as lex-app's API answers them, a refused and a failing load and read, a watching job, a job with `on_end=`), `_ListApi` (lex-app's own `self.api` answering every field), `_conds`/`_guarded_by`/`_clear_slots` (walk the built tree), `_js` (node runs a browser expression), `FrameCase` |
| Tests landed | **18 pass / 0 fail**; all 18 fail with the base commit's source (d8687ec7) under the new test file. Cluster 1 (init, initial_data included): 1865 pass / 0 fail / 15 skipped; docs site 211 pass |
| Status | ✅ Complete |

Batch S (roadmap decision 74, spec `2026-12-03-lex-ui-batch-s-design.md`): the findings of a private example app
built only with lex.ui, the day before a showcase (S1-S18). A guarded page is decided on the server once the person's
grants are known and shows a loading state until then (RFDS's check kept inside; a person without the grant is still
refused and sees nothing first); lex-app's overview draws `main()` with the page; date columns show the day of a
date-time in lex-app's time zone; `fields=` keeps the key; count and rounding note wait for the rows; breadcrumbs for
records opened by their row's address and for runs; and the look items (columns, numbers, one primary, quiet danger,
filter order, one file, phone header and figures, cards, help, progress cells, search clear, `stop=False`, `on_end`
without `workspace=`, amber refusals in place). S2 was not a lex.ui stall in a real browser (2 s): the screenshot rig's
virtual time raced past the overview's extra round trip, which is gone now. Moved where the behaviour intentionally
changed: 1dy 1.940 (a name column has no fixed width), 1es 1.1026 (`fields=` keeps `id`), 1fo 1.1203 (a section's
"?" after its title, not in its actions). Before/after screenshots of a neutral demo (invented data, CPU-only
sandboxed Chrome): `~/.cache/lex-rigs/batchS/shots/`.

Review S (`~/.cache/lex-rigs/review-final/review-S.md`, approved with three Minors; 1.2048-1.2050, each failing at the
merge 407a9487 first): m-1 a guarded page's answer is tied to the connection it was given on (`State.ui_access_for`
against the router's session id), so a reload or a reconnect hydrating the stored "yes" waits for the opener's fresh
answer -- also on a step-only move of a reloaded page; m-2 a `lex_page` requirement that is no permission string is
refused when the page is declared, and the opener answers every page with permissions or rules (`State._ui_decide`);
m-3 `LexAccessState.load` reads the grants once and fills RFDS's copy in its own event, with no second hand-off
(1bt 1.701 moved). After the merge into feat/reflex-ui-lifecycle and these: cluster 1 1873 pass / 0 fail / 15 skipped; docs site 211 pass.

### Batch 1ix — Batch N: forms, field rows, files and small parts an internal tool needed ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.2051 – 1.2089, 1.2098 – 1.2101 (1.2068 – 1.2085: round 1; 1.2086 – 1.2089: round 2; 1.2098 – 1.2101: round 3; 1.2090 – 1.2097 are 1iy) |
| Type | U |
| Files covered | `lex/ui.py`, `ui/forms.py` (`needing`, `Expect.relaxed`, `row_expect`, `_row_value`, `mark_fields`, `_missing`, e-mail, `_drop_draft`), `ui/results.py` (`Refuse(fields=)`), `ui/handlers.py` (field marks on refusal, `ui.hold`), `ui/uploads.py` (`limit_of`, `bytes_within`, `check_file`, `one_by_one`), `ui/workspace.py` (`StagedFile.sha256`), `ui/drafts.py` (new), `ui/state.py` (`ui_draft_keep/ask/drop`), `ui/pages/forms.py` (`aside` needs, `Repeat` cap, `FieldRows` opens/allow_new, `Field` email/max_mb/check_file/draft/one_by_one, `Form` enter_submits/guard/draft, `_save_guard`, `_drafted`, `limits_said`), `ui/pages/vocab.py` (`button(needs=[...])`, `Menu.icon`, `Stat.note/wide`, `blocks`, `BLOCKS_JS`, `written_blocks`, `marked_blocks`), `_js/lex_forms.jsx` (new), `_js/lex_rfds.css`, `_js/__init__.py`, `docs_site/content`, `docs_site/docs_site/reference.py` |
| Test file | `lex/test_project/tests/init/test_1ix_ui_batch_n.py` |
| Test classes | `TestCluster01ix_SideButtons` (1.2051), `TestCluster01ix_Enter` (1.2052), `TestCluster01ix_RepeatCap` (1.2053), `TestCluster01ix_Rows` (1.2054-1.2055), `TestCluster01ix_SmallParts` (1.2056-1.2058), `TestCluster01ix_Hold` (1.2059), `TestCluster01ix_DialogRows` (1.2060), `TestCluster01ix_Files` (1.2061-1.2062), `TestCluster01ix_Leaving` (1.2063-1.2064), `TestCluster01ix_OneByOne` (1.2065), `TestCluster01ix_DialogsAndEmail` (1.2066-1.2067) |
| Fixtures | invented plans, meetings, venues, minutes, attendance sheets, notes and invitations (`IxPlan`, `IxMeeting`, `IxVenue`, `IxNotes`, `IxDesk`, `IxSteps`, `IxUpload`, `IxNote`, `IxBatch`, `IxInvite`); node runs the browser-side helpers |
| Tests landed | **17 pass / 0 fail**; all 17 fail with the base commit's source (5ee6cc22) under the new test file. Moved where the behaviour intentionally changed: 1cm 1.783 (`ui.hold` exported), 1dj 1.846 and 1dl 1.855 (the kinds name `email`), 1gd 1.1262 (`max=` up to 500). Cluster 1 (init, initial_data included): 1890 pass / 0 fail / 15 skipped; docs site 211 pass. |
| Status | ✅ Complete |

Batch N (roadmap decision 75, spec `2026-12-03-lex-ui-batch-n-design.md`): what an internal tool still kept raw (FAMILY-N G52-G70, R1; G52/G53 verified done in batch S, G69 batch M's behaviour pinned). Forms filled in over time (side buttons with `needs=`, `enter_submits=False`, `guard="save"`, `draft=True`), rows (the repeat's cap in words, a choice row keeping typed text, a row edited in a dialog, `ui.Refuse(fields=)`), files (a limit read from the state, `check_file` with a streamed SHA-256, `one_by_one`), `ui.hold`, `ui.menu(icon=)`, `ui.stat(note=, wide=)`, a tool's blocks in `ui.messages`, `kind="email"`. A real browser on the neutral demo (CPU-only, sandboxed) restored a typed draft after a reload and asked the three-answer leave question; before/after shots: `~/.cache/lex-rigs/batchN/shots/`.

Review round 1 (`~/.cache/lex-rigs/review-final/review-N.md`: 0 Critical, 6 Important, 14 Minor; 1.2068-1.2085 in `lex/test_project/tests/init/test_1ix_ui_batch_n_review.py`, each failing at 752beab9): I-1 every draft ask answered (null when none) and the browser's slot keyed by the address (`lexDraftSlot`), asked again on a move; I-2 a keep carries the form's sends and its address and the server ignores a late or foreign one, the keeper stops its timer on submit; I-3 Save and continue lets the blocker go at once, remembers the move and leaves only on a send (`lexSaveStep`, a real 15 s timer, typing and a new block let go); I-4 `ui.hold` tickets (page and key), leaving the page frees a raw hold, `async with ui.hold(...)` takes and gives back under the lock in a background handler; I-5 the missing paths (job, dialog, side button, sign-out, ten per tab, the ceiling, a refusal mid-drop); I-6 only a `ui.Refuse` marks a field. Minors: per-draft times (M-2), finite limits and "No file can be added now." (M-3), `max_mb=(State.value, ceiling)` (M-4), a cancelled check removes its file (M-5), `one_by_one` docs (M-6), a dialog row opens only its own dialog (`Held.where`, M-7), no control or format characters in an e-mail (M-8), only `- ` lines are a list (M-9), drafts read as the submit and skip `draft=False` names in the browser (M-10), 5,000 names a draft (M-11), typed input wins over a late draft (M-12), the repeat comment and docs (M-13), `ui.stat(note=)` checked (M-14), the rows' legend spaced (M-15). Moved within 1ix: 1.2059 (tickets), 1.2063 (the step machine), 1.2064 (an answer of null is no draft; slots by address). Round 1: 1ix 35 pass (17 of them fail at 752beab9; 1.2073-1.2075 and 1.2079 pin paths that already held); cluster 1 (init, initial_data included) 1908 pass / 0 fail / 15 skipped; docs site 211 pass. A real browser (CPU-only, sandboxed) on the neutral demo: a draft restored after a reload, the guard asked again after a refused Save and continue, Discard left.

Review round 2 (`~/.cache/lex-rigs/review-final/review-N-r1.md`; 1.2086-1.2089, each failing at ea2bbe8b): R-1 a draft ask answered for the address the browser asked for (an ask queued before the opener never gets the last record's draft); R-2 a raw `ui.hold` stays across navigation (round 1's free-on-leave reversed, `raw_holds_left` removed; 1.2071 now pins tickets only); R-3 Save and continue waits for an earlier running send and leaves only on its own, a blocked Back goes back; R-4 one address source in the browser and a base path accepted on the server. 1ix 39 pass; cluster 1 1912 pass / 0 fail / 15 skipped; docs site 211 pass.

Review round 3 (`~/.cache/lex-rigs/review-final/review-N-r2.md`; 1.2098-1.2101, each failing at 7aeb9f89; 1.2090-1.2097 are batch P's 1iy): N2-1/N2-2 a raw `ui.hold` names its process (`boot`, never shown to the browser) and the sweep frees it only when that process is gone, never through the "some run was cleared" rule; N2-3 a draft path bounded at 2,048 characters without control characters, the known base path stripped (`drafts.base_path`), "/" exact; N2-4 a blocked Forward replayed as Forward (`lexPopDelta`), an unknown way stays. 1ix 43 pass; cluster 1 1916 pass / 0 fail / 15 skipped; docs site 211 pass.

### Batch 1iy — Batch P: a crumb said once, level facts, no empty band, the accent's words, quiet table links ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.2090 – 1.2097 (1.2096: P6; 1.2097: review P-1; 1.2051 – 1.2089 reserved for batch N, letter 1ix) |
| Type | U |
| Files covered | `lex/lex_app/reflex/shell.py` (`breadcrumbs`, `_same_words`), `ui/pages/kinds.py` (`Record._page`: the marked header; `Record._sections`, `under_page_title`: a first section named as the page), `theme.py` (component rules: a fact's "?", the empty header slot, a list's table under its title, table links; `lex_variables`), `look.py` (`LINK`), `docs_site/content/make-it-your-app/look.md`, `navigation.md` |
| Test file | `lex/test_project/tests/init/test_1iy_ui_batch_p.py` |
| Test classes | `TestCluster01iy_Crumbs` (1.2090), `TestCluster01iy_Facts` (1.2091), `TestCluster01iy_Band` (1.2092), `TestCluster01iy_AccentWords` (1.2093), `TestCluster01iy_Links` (1.2094), `TestCluster01iy_Docs` (1.2095), `TestCluster01iy_SectionUnderTitle` (1.2096), `TestCluster01iy_UnderlineContrast` (1.2097) |
| Fixtures | `IyFunds` (invented investors), `FrameCase`, `_css`/`_rule` (lex-app's stylesheet and RFDS's own, read by rule) |
| Tests landed | **8 pass / 0 fail**; 1.2097 failed first at e35c2308; 1.2096 failed first at 066e24ee; five fail with the base commit's source (5ee6cc22) under the new test file, 1.2093 (a guard) passes there. Cluster 1 (init, initial_data included), after P-1: 1881 pass / 0 fail / 15 skipped; docs site 211 pass |
| Status | ✅ Complete |

Batch P (roadmap decision 76): five items from the screenshots of a private, bare lex.ui app before a showcase. An
area named as the crumb after it is said once ("Investors > Investors" is "Investors"; the list's crumb stays, the
area's goes). A fact's "?" adds no height to its label, so the facts of a record's header stand level (measured: the
value under a "?" sat 4px lower, now level). A header with nothing under its title draws no empty slot (the record's
8px gap, `data-lex-head` marking its parts), and a list page's table follows its title at 16px instead of RFDS's 32px
section gap (title to toolbar 44px before, 28px after). The default accent's words were measured in a browser before
any change: a primary button and a navigation count read 5.90:1 in light and 6.97:1 in dark, so no colour changed --
1.2093 guards it. A table's links keep their underline, thin (1px), 0.22em off the words and at 40% of the link's
colour at rest, the full colour at 2px on hover and focus (`look.LINK`). Before/after screenshots of a neutral demo
(invented data, CPU-only sandboxed Chrome): `~/.cache/lex-rigs/batchP/shots/`.

P6 (1.2096), seen in the after shot of a page titled "Investors" over a section "Investors": a record's first (or
only) section named as the page draws no heading of its own (`under_page_title`): the page's title says the name, and
the section is named by it for screen readers (`aria-labelledby="rfds-page-title"`, RFDS's h1). Its "On this page"
entry stays when there are several sections, the others keep their headings, and a section with `help=` or a tab
keeps its heading. one-record.md and look.md say it.

Review P (`~/.cache/lex-rigs/review-final/review-P.md`), P-1 Important (1.2097): a table link's colour beside the
other cells' ink is under 3:1 (2.78:1 light, 2.22:1 dark), so its underline is the cue, and at 40% that underline read
1.87:1 (light panel) and 2.10:1 (dark panel). `look.LINK["rest"]` is now 72%, the lowest whole percent at which the
underline reads at 3:1 against the panel, the soft band and a ticked row's tint (`info-bg`) in both modes (3.36, 3.12
and 3.07:1 light, 3.93, 3.69 and 3.65:1 dark; 70% left a ticked row at 2.96:1 in light); 1.2097 works the ratios out
from look.py's tokens and checks that 71% would not hold. look.md says it.


### Batch 1iz — Batch O: a dialog's buttons and second write, a searched choice that speaks, a small reviewed value, a job's own follow-up ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.2106 – 1.2116; review round 1: 1.2117 – 1.2123; round 2: 1.2124 – 1.2125 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/dialogs.py` (`dialog(load=, once=)`, buttons and parts among fields, `_pressing`, `_outcome`, the field-less confirmation and `once=True` refused without `check=`, `submit_label` as a value), `ui/state.py` (`ui_dialog_press`, `_ui_arm_guarded`, `ui_dialog_written`, `ui_dialog_results`, `ui_matches_said`, `_ui_unpickable`, the load after opening, a send while it reads), `ui/forms.py` (`writes_once`, `written_by`, `_offer` with groups, notes and disabled options, the reason at the field), `ui/rows.py` (`ui.matches`), `ui/pages/forms.py` (`grouped`, the line under a searched choice), `ui/review.py` (`issue(value=)`, `reviewed_of`, the snapshot bounds, `guard_dialog_button`, `dialog_button`), `ui/handlers.py` (`opens_after=`, `reviewed=` without a workspace, results kept in the dialog), `ui/pages/jobparts.py` (the review's value in its key), `ui/pages/vocab.py` (the follow-up built beside a job's button; a dialog's handler refused on a page), `_js/lex_rfds.css`, `lex/ui.py`, `docs_site/content/let-people-act/dialogs.md`, `forms.md`, `long-running-work/job-options.md`, `docs_site/docs_site/reference.py` |
| Test file | `lex/test_project/tests/init/test_1iz_ui_batch_o.py`, `test_1iz_ui_batch_o_review.py`, `test_1iz_ui_batch_o_review_2.py` |
| Test classes | `TestCluster01iz_DialogButtons` (1.2106-1.2107), `TestCluster01iz_SecondWrite` (1.2108-1.2110), `TestCluster01iz_SearchedChoice` (1.2111), `TestCluster01iz_ReviewedValue` (1.2112), `TestCluster01iz_OpensAfter` (1.2113), `TestCluster01iz_ConfirmAndWords` (1.2114-1.2115), `TestCluster01iz_Docs` (1.2116) |
| Fixtures | `IzRooms`, `IzMove`, `IzSlow`, `IzPick`, `IzReview`, `IzBook`/`IzAfter`, `IzCancel` (invented events, rooms, bookings and guests); `testing.Harness`; `GO` (a slow read held until set) |
| Tests landed | **20 pass / 0 fail** (11 + 7 of review round 1 + 2 of round 2); the first 11 fail with the base commit's source (ce020901), six of the seven at e5e017a7. Moved: 1cm 1.783, 1fk 1.1183, 1fr 1.1216. Cluster 1 (init, initial_data included): 1935 pass / 0 fail / 15 skipped; docs site 211 pass |
| Status | ✅ Complete |

Batch O (roadmap decision 77): what an internal tool still kept raw around dialogs and choices (G71-G77). A dialog's
body and fields hold buttons that run with the dialog's values without sending it, checked on the server and spent
by a one-time key, and notes between its fields (G73). A follow-up question whose answer is a second write (G71):
`load=` reads what it reaches once the dialog is open (a job off the tab's lock, its progress in the dialog, the
submit greyed and refused "Still checking."), a button reads again, `once=True` writes once per opening and keeps the
submit's `ui.results` in the dialog. A searched choice's `ui.matches(rows, note=)` line, group headings, second lines
and disabled options refused on the server in their reason's words (G72). A small reviewed value kept in the review's
own key without a workspace, bounded per value, person and process (G74). `@ui.job(opens_after=)` builds its
follow-up dialog beside every button running it (G75). A field-less confirmation keyed as a dialog's submit (G76).
`submit_label=` a state value (G77). Before/after screenshots of a neutral demo (invented data, CPU-only sandboxed
Chrome): `~/.cache/lex-rigs/batchO/shots/`.

Review round 1 (`~/.cache/lex-rigs/review-final/review-O.md`, 0 Critical, 1 Important, 6 Minor; 1.2117-1.2123 in
`test_1iz_ui_batch_o_review.py`, classes `TestCluster01iz_ReviewOnce`, `_ReviewReading`, `_ReviewDisabled`,
`_ReviewOpensAfter`, `_ReviewSnapshot`): O-1 a `once=True` write spends the opening's key and ends every start of the
submit armed on the tab when it is recorded, and the write refuses a written opening (`forms._written_once`,
`review.cancel_armed`); O-2 the dialog is reading from the load's dispatch (`State.ui_dialog_reading`, cleared by
`forms.read_ended` however the load ends), the submit greyed and sends refused; O-3 a disabled option's value or label
typed as text with `allow_new=True` is refused in its reason's words; O-4 only digests of disabled options are stored,
their reasons never (`_ui_unpickable_why`); O-5 `opens_after=` is built for a form's and a dialog's submit, a dialog's
button and its load (`forms.built_after`); O-6 the process cap is pinned (1.2122, a guard); O-7 a reviewed value is
pickled into a capped writer that stops at the limit. Six of the seven fail at e5e017a7. Cluster 1 after round 1:
1942 pass / 0 fail / 15 skipped; docs site 211 pass.

Review round 2 (`review-O-r1.md`, two Minors; 1.2124-1.2125 in `test_1iz_ui_batch_o_review_2.py`, classes
`TestCluster01iz_ReviewDeadLoad`, `TestCluster01iz_ReviewSharedLabel`): O-r1-1 the sweep that clears a dead run ends a
dialog's reading when the run was its load (`runs.sweep` -> `forms.read_ended`); O-r1-2 a label shared by a disabled
and an enabled option is refused as typed text whatever the rows' order (a disabled option's digest wins). Both fail
at a03751d5. Cluster 1 after round 2: 1944 pass / 0 fail / 15 skipped; docs site 211 pass.

### Batch 1ja — Batch Q: a job's own words, rules across fields, a repeat drawn once, viewing as someone ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.2126 – 1.2136 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/handlers.py` (`@ui.job(words=)`, `@ui.action(words=, while_viewing=)`, `_session` asking `viewing.settle`), `ui/runs.py` (`declare_words`, `declared_words`, `words_of`), `ui/forms.py` (`Check`, `failing`, `crossed`, `Receives.checks`, `receive`, `_missing`), `ui/pages/forms.py` (`ui.check`, `form/fields(checks=)`, `missing_line`, `Repeat.control` drawn over the browser's list, `_RowLoop`, `_RowHeld`, `_Numbered`, `ROW_SLOT`, `job_progress`), `ui/viewing.py` (new: `ui.view_as`, `ui.Person`, the read-only refusals, the private store), `ui/context.py` (`Session.acting`, `Api` writes refused while viewing, `api_of`), `ui/state.py` (`ui_viewing`, set when a page opens), `ui/pages/frame.py` (`user_menu=` buttons, `banner_action=`, `ui.view_as.said`), `lex/lex_app/reflex/shell.py` (menu entries and their dialogs, the banner's button), `lex/ui.py`, `docs_site/content/let-people-act/forms.md`, `long-running-work/jobs.md`, `make-it-your-app/navigation.md`, `docs_site/docs_site/reference.py` |
| Test file | `lex/test_project/tests/init/test_1ja_ui_batch_q.py` |
| Test classes | `TestCluster01ja_JobWords` (1.2126), `TestCluster01ja_Rules` (1.2127-1.2128), `TestCluster01ja_RepeatDrawn` (1.2129-1.2131), `TestCluster01ja_Docs` (1.2132), `TestCluster01ja_ViewAs` (1.2133-1.2134), `TestCluster01ja_FrameParts` (1.2135), `TestCluster01ja_DocsViewAs` (1.2136) |
| Fixtures | `JaDesk`, `JaMeeting`, `JaAgenda`, `JaSupport`, `JaAccount`, `NotesApi` (invented plans, meetings, agendas and people); `testing.Harness`; `GO` (a run held until set); `FrameCase` (1eb) |
| Tests landed | **16 pass / 0 fail**; all 11 fail with the base commit's source (db012ec6): the module cannot be collected there. Moved: 1cm 1.783 (`check`, `view_as`, `Person` are public), 1gd 1.1260, 1id 1.1590 and 1if 1.1639 (a repeat's row drawn once, over the browser's list, named by its number). Cluster 1 (lex/test_project/tests/init, initial_data included): 1955 pass / 0 fail / 15 skipped; 1ja 11 pass (all fail at the base commit db012ec6); docs site 211 pass Review round R2: 1.2175-1.2179 all fail at 977b0697. Cluster 1 (lex/test_project/tests/init, initial_data included): 1998 pass / 0 fail / 15 skipped; 1jc 16 pass (1.2175-1.2179 all fail at 977b0697); docs site 211 pass |
| Status | ✅ Complete |

Batch Q (roadmap decision 78): G78-G80, and the addendum G81-G83. `@ui.job(words=)` names the hold, the working line,
the refusals and the bar (G78). `ui.check(words, holds, fields=)` in `checks=`: a rule across fields judged on the
server -- at the press marked at its first field, live in "Still missing:" after the empty fields (G79). `ui.repeat`
draws its row once over the browser's list of row numbers: the compiled page of a nine-kind row measured 739,508 /
7,231,624 / 18,124,356 bytes at 20 / 200 / 500 rows before and 68,614 / 68,790 / 68,790 after; every server check is
unchanged (G80). `ui.view_as(may=)` names an acting person beside the signed-in one, who decides everything; the tab is
read-only while viewing (G81). A user-menu entry may be a button opening a dialog (G82); the banner may carry one button
(G83). The browser side of G80 was driven in CPU-only headless Chrome on a neutral demo (`~/.cache/lex-rigs/batchQ/qdemo`):
rows added, typed, picked, ticked, removed in the middle (the others keep their input), refused per row and drawn again
from a draft after a reload; no console error from the rows.

Review round 1 (`~/.cache/lex-rigs/review-final/review-Q.md`, 1 Critical, 2 Important, 5 Minor; 1.2137-1.2143 in
`test_1ja_ui_batch_q_review.py`, classes `TestCluster01ja_ReviewLostView`, `_ReviewReadsWhileViewing`,
`_ReviewUploads`, `_ReviewRules`, `_ReviewRowNumbers`, `_ReviewDocs`): Q-1/Q-3/Q-4 the view's record moved from a
process's private store to the tab's own stored state (`State._ui_view`, bound to the person and their sign-in, an hour
idle and eight hours at most); a view that cannot be resolved ends -- writes refused once in words, reads with nobody
acting, the banner cleared -- and an unreachable record refuses every write. Q-2 lex.ui's reads run while viewing (a
dialog's check and load, a field's on_change), `self.api` writes are asked of the tab's record at the write (a job
started before the view), `begin`/`end` close the open dialog and end the tab's one-time keys, the docs list the
unguarded paths. Q-5 a rule gets copied values; Q-6 a failing rule is logged once per form opening; Q-7 the lowest free
row number is used again, starting as a new row; Q-8 file drops refused while viewing. All 7 fail at 614db6eb. Moved:
1ja 1.2134. After round 1: cluster 1 (init, initial_data included) 1962 pass / 0 fail / 15 skipped; docs site 211 pass.

Dialogs (BUG-O1, G84-G86; 1.2144-1.2148 in `test_1ja_ui_batch_q_dialogs.py`, classes `TestCluster01ja_OnceRefusal`,
`_DialogControls`, `_DialogDocs`; fixture `JcRooms`): a once=True dialog's job refusal is recorded as the dialog's
refusal (`forms.written_by` in the job's refusal path), never a toast followed by "Done."; `ui.dialog(disabled=(State.flag,
"reason"))` greys the submit and `State.ui_dialog_submit` refuses in the reason's words; `cancel_label=`; `on_dismiss=`
run by `State.ui_ask_close(False)` and by a page opened while the dialog is open (`State._ui_dismissed`). All 5 fail at
eb5d1aad. After the dialogs: cluster 1 (init, initial_data included) 1967 pass / 0 fail / 15 skipped; docs site 211 pass.

Review round 2 (`review-Q-r1.md`, 2 Important, 3 Minor; 1.2149-1.2154 in `test_1ja_ui_batch_q_review_2.py`, classes
`TestCluster01ja_ReviewRound2`, `_ReviewRound2Docs`; fixture `JdRooms`): I-r1-1 a dialog's `disabled=` is read where its
submit runs (`handlers._held_back`, actions and jobs), so its event sent straight is refused too; I-r1-2 a dismissal ends
the submit's armed start (`review.cancel_armed`) and skips `on_dismiss=` while the submit runs, and `on_dismiss=` needs a
keyed submit (refused at build without `check=`); M-r1-1 a process without the declaration refuses writes for a tab
whose record says it views, and keeps the record; M-r1-2 Remove sends `State.ui_row_removed`, dropping that row's
problems and live digests; M-r1-3 a dialog's check is a read only while it runs as the check (`handlers._AS_CHECK`). All
6 fail at ebb5db2c. After round 2: cluster 1 (init, initial_data included) 1973 pass / 0 fail / 15 skipped; docs site 211 pass.

Review round 3 (`review-Q-r2.md`, 1 Minor, 2 notes; 1.2155-1.2156 in `test_1ja_ui_batch_q_review_3.py`, classes
`TestCluster01ja_ReviewRound3`, `_ReviewRound3Docs`; fixtures `JeRooms`, workspace `PLAN`): M-r2-1 `State.ui_dialog_submit`
marks a `@ui.job` submit as sending for the tab and person (`review.mark_sending`) before arming its key, the start that
spends the key takes the mark (`review.spend_bound`), the job's end ends it however it ended (`review.end_sending`), and
`State._ui_dismissed` skips `on_dismiss=` while a mark is left; dialogs.md, navigation.md and the `ui.dialog` /
`ui.view_as` docstrings say `disabled=` refuses its submit wherever that handler is used and that a kept view record
refuses writes until `end` runs or the state expires. Both fail at 79ae1ebb. After round 3: cluster 1 (init, initial_data included) 1975 pass / 0 fail / 15 skipped; docs site 211 pass.

### Batch 1jb — Batch R: Enter in a dialog, one handler for several dialogs, a job's refusal in its dialog, a switch for one chip ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.2157 – 1.2163 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/dialogs.py` (`enter_submits=`, `name=`, `stays_open=`, `running_for`, `kept_open`, `still_open`), `ui/handlers.py` (`_dialog_name`, `run_check(name=)`, a kept-open job's refusal and end), `ui/forms.py` (`receive`, `done`), `ui/state.py` (`dialog_name`, `_ui_dialog_opening`, `ui_dialog_submit`), `ui/context.py` (`RESERVED`, `Invocation.dialog`), `ui/pages/table_parts.py` (`switch_filter(visible_when=, hidden=)`, `checked`, `views_bar`, `rows_options`), `ui/pages/rows_table.py` (`_view`, `_switch_shown`, `set_switch`, `_read_hidden`, `view_hidden`), `ui/pages/tables.py` (`_empty`, `ui.table`), docs_site dialogs.md, tables.md, what-code-knows.md, check.md, addresses.md |
| Test file | `lex/test_project/tests/init/test_1jb_ui_batch_r.py` |
| Test classes | `TestCluster01jb_DialogEnterAndNames` (1.2157-1.2158), `TestCluster01jb_DialogStaysOpen` (1.2159-1.2160), `TestCluster01jb_SwitchForOneChip` (1.2161-1.2162), `TestCluster01jb_Docs` (1.2163) |
| Fixtures | `JbPlan`, `JbRequests` (invented plans, offices, requests); `testing.Harness`; `GATE` (a job held until set) |
| Tests landed | **7 pass / 0 fail**; all 7 fail with the base commit's source (17ae95c6): the module cannot be collected there. Cluster 1 (lex/test_project/tests/init, initial_data included): 1982 pass / 0 fail / 15 skipped; 1jb 7 pass (all fail at the base commit 17ae95c6); docs site 211 pass |
| Status | ✅ Complete |

Batch R (roadmap decision 79): G87-G90. `ui.dialog(enter_submits=False)` puts a form's Enter handler on the dialog's form
(G87). `ui.dialog(name=)` is read as `self.dialog_name` (`Invocation.dialog`): for the check, the name `run_check` is
given; for the submit, `load=` and buttons, the open dialog the server holds when the handler is one of its own, taken
under the tab's lock as the run starts; `dialog_name` is reserved (G88). `ui.dialog(stays_open=True)` keeps an `@ui.job`
submit's dialog open while the job runs (its bar in it): `forms.receive` does not close it, the job's `ui.Refuse` is
recorded as the dialog's refusal and its success closes the dialog only while the opening that sent it
(`State._ui_dialog_opening`, a random mark per opening) is still open; a second send while it runs runs nothing (G89).
`ui.switch_filter(visible_when=, hidden=)`: the switch drawn and read on only for its chips' values; an empty table asks
its handler once more with the `hidden=` switch on and keeps the count (`view_hidden`) for its empty state's line (G90).
A neutral demo (`~/.cache/lex-rigs/batchR/rdemo`, invented requests) was screenshotted CPU-only: "No open requests" /
"3 closed hidden" with "Show closed" beside the "Open" chip, and no switch beside "Mine".

### Batch 1jc — Batch R part 2: a part's leave question, a finding at a row, headings and zebra rows, sections ✅

| Property | Value |
| --- | --- |
| Scenario range | 1.2164 – 1.2179 |
| Type | U |
| Files covered | `lex/lex_app/reflex/ui/pages/forms.py` (`fields(guard=)`, `field_rows(headings=, zebra=, visible=)`, `ROW_PROBLEM_JS`, `STRIPE_JS`, `FieldRows._headings/_stripes`), `ui/forms.py` (`Expect.shown_field`, `server_rows`'s finding, `check`), `ui/picks.py` (`Held.rows`, `ROWS`, `place_key`, `key_held_any`), `ui/pages/vocab.py` (`keyed_by`), `ui/pages/dialogs.py` (`_ITEMS` per dialog, several lists), `ui/state.py` (`ui_dialog_submit`'s toast, `DIALOG_RUNNING`), `reflex/look.py` (`stripe`), docs_site forms.md, steps-and-confirmations.md, look.md, dialogs.md, tables.md |
| Test file | `lex/test_project/tests/init/test_1jc_ui_batch_r2.py`, `test_1jc_ui_batch_r_review.py`, `test_1jc_ui_batch_r2_review.py` |
| Test classes | `TestCluster01jc_FieldsGuard` (1.2164), `TestCluster01jc_Finding` (1.2165), `TestCluster01jc_HeadingsAndZebra` (1.2166-1.2167), `TestCluster01jc_Sections` (1.2168-1.2169), `TestCluster01jc_Docs` (1.2170), `TestCluster01jc_ReviewR` (1.2171-1.2172), `TestCluster01jc_ReviewRDocs` (1.2173-1.2174), `TestCluster01jc_ReviewR2` (1.2175-1.2177), `TestCluster01jc_ReviewR2DocsAndLook` (1.2178-1.2179) |
| Fixtures | `JcVenue`, `JcCatering`, `JcHelpers`, `JcSections`, `JcOther`, `JcRooms` (invented event set-up, venues, helpers, bookings); `testing.Harness`; node for the browser's expressions |
| Tests landed | **11 pass / 0 fail**; 1.2164-1.2170 fail at the base commit ff6ea066; of the review's, 1.2171, 1.2173 and 1.2174 fail there and 1.2172 passes (already covered). Cluster 1 (lex/test_project/tests/init, initial_data included): 1993 pass / 0 fail / 15 skipped; 1jc 11 pass (1.2164-1.2171, 1.2173, 1.2174 fail at the base commit ff6ea066; 1.2172 passes there); docs site 211 pass |
| Status | ✅ Complete |

Batch R part 2 (roadmap decision 79): G91, G93-G95; G92 declined. `ui.fields(guard=)` puts `ui.form`'s leave question
(`_guard` / `_save_guard`) on a part's form without a page heading (G91). A row's `"finding"` is the slot's error
while the last send left none there, checked by `server_rows` (text, at most 300 characters) (G93). `field_rows(headings=,
zebra=True)` draw headings on the grid's first line and a band per slot, the look's new `stripe` token (light #f0f2f5,
dark #1c222b; ink 14.6/13.4:1, muted 5.2/6.4:1) on every second shown row (G94). `field_rows(visible=)` hides a list,
read by the server at the send (`Expect.shown_field`: the list arrives `{}`, unchecked); a ui.field_rows list's keyed
items are marked (`picks.Held.rows`), so one dialog or `beside=` handler takes keys of several rows lists, each checked
(`key_held_any`), the dialog's lists kept per dialog (`dialogs._ITEMS`) (G95). A neutral demo
(`~/.cache/lex-rigs/batchR2/rdemo`, invented helper shifts) was screenshotted CPU-only before (ff6ea066) and after, light
and dark. Review of part 1: R-1 and R-4 are docs lines; R-2 toasts "... is running. Send it again when it has finished." for a send ignored while the shared job runs; R-3 was already covered by batch Q's sending mark, now pinned by 1.2172.

Review round R2 (review-R2.md): a list hidden by `visible=` holds no key for its dialog or `beside=` buttons
(`picks.Held.shown`, carried by `FieldRows._marks`, read by `key_held`) (R2-1); `picks.key_refusal` refuses and logs a
key two of a shared handler's lists hold, at the dialog's opening and at every keyed run (R2-2); a bad finding is dropped
and logged (`forms._finding_checked`), never stopping a send, and the browser draws none over 300 characters (R2-3);
dialogs.md says a job refused before it ran leaves what the dialog held (R2-4); the light stripe is #e5e7eb, 1.16:1
against the canvas and 1.24:1 against the panel, muted 4.7:1 on it (R2-5).
