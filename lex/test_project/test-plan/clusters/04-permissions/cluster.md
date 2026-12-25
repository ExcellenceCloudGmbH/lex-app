## 4. Permissions

**What it tests:** Field-level (`permission_read/edit/export` → `PermissionResult`) and action-level (`permission_create/delete/list` → `bool`) access control. This is how customers protect sensitive data.

**Why fourth:** After basic CRUD and validation, the customer asks "who can see what?" Permissions control the answer.

**Models needed:**
- `ProtectedItem` — `LexModel` with custom `permission_read/edit/delete` overrides
- `FieldLevelItem` — `LexModel` with `allow_fields()` / `allow_all_except()` patterns
- `KeycloakItem` — `LexModel` using default Keycloak scope-based permissions

**Test scenarios:**

| # | Scenario | What We Assert |
|---|----------|----------------|
| 4.1 | Superuser reads all fields | `permission_read` returns `allow_all` |
| 4.2 | Regular user reads allowed fields only | API response only includes permitted field names |
| 4.3 | `allow_all_except` hides sensitive fields | Excluded fields absent from API response |
| 4.4 | `permission_edit` restricts editable fields | PATCH to restricted field is rejected or ignored (BUG-010 resolved: 400 `EDIT_NOT_ALLOWED`) |
| 4.5 | `permission_delete` denies deletion | DELETE returns 403 |
| 4.6 | `permission_create` denies creation | POST returns 403 |
| 4.7 | Keycloak scope fallback — read scope present | Default `permission_read` allows all fields |
| 4.8 | Keycloak scope fallback — no scopes | Default `permission_read` denies |
| 4.9 | Legacy `can_read()` compatibility | `can_read(request)` returns same fields as `permission_read` |
| 4.10 | `UserContext.from_request` builds correct context | Groups, scopes, roles, email correctly populated |
| 4.11 | API key context | `client_roles` includes "api_key", scopes from key identity |
| 4.12 | `with_instance` resolves instance-specific Keycloak scopes | Scopes matched by `rsname` and `resource_set_id` |
| 4.40 | `permission_export` full deny at the export endpoint (sub-cluster 4h) | POST `/api/<model>/export` → 200 with rows present (read open) but every domain field blanked; only the framework's `{id, created_by, edited_by}` columns may carry data. Pins the union behaviour in `ModelExportView.get_exportable_fields_for_object` against both over-restrictive (rows dropped) and over-permissive (domain leaks) drift. |
| 4.41 | Full `permission_read` deny at the detail endpoint (sub-cluster 4e) | GET `/api/<model>/<id>/` for a row whose `permission_read` returns `deny` → 404 by default (LEX_SEC_NOT_FOUND); with `LEX_LEGACY_SECURITY=true` the old 200 with `{}` and no domain fields / `id` leakage. List endpoints already drop denied rows; this pins the serializer guard for guessed detail URLs. |

---

### 4m. `ApiKeyAwareLoginRequiredMiddleware` — instance API-key bypass ✅

**Gap:** PR #615 added a short-circuit to `ApiKeyAwareLoginRequiredMiddleware.check_login_required` so that requests authenticated with the instance API key (`is_instance_api_key_request`) bypass the OAuth2 login redirect, the same way DRF API-key requests already did. Without a regression gate, a refactor of the `or` chain (e.g. swapping evaluation order, mis-importing `is_instance_api_key_request`, or accidentally removing the branch) would silently revert all machine-to-machine requests to a login redirect with no framework-level signal.

**Scenario range:** 4.66 – 4.70. **Test file:** `lex/test_project/tests/permissions/test_4m_api_key_middleware.py`. **Type:** U. **Status:** ✅ Complete (Session 80 — June 18). Covers `lex/authentication/middleware.py`.

---

### 4n. Keycloak UMA permissions in Reflex dashboards ✅

**Gap:** a Streamlit dashboard reads the user's Keycloak UMA permissions from `st.session_state.permissions`, filled by the proxy. A Reflex dashboard has no proxy: `current_permissions(state)` fetches them through `KeycloakManager` for the session's access token, and `has_permission(Model, scope)` turns one into a Reflex Enterprise `auth=` check. Getting the cache wrong in one direction leaks a previous user's grants into a session; in the other, it asks Keycloak on every event or demotes a user whenever Keycloak blips.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 4.75 | one lookup per access token | asked once per token, again after a refresh; no token, no lookup; the session keeps a digest, never the token |
| 4.76 | failures degrade safely | the same user keeps their grants while Keycloak fails; another user never inherits them |
| 4.77 | sign-out forgets them | `_reset_auth` clears the grants with the tokens |
| 4.78 | `has_permission` | model-wide grants of the scope on `<app_label>.<ModelName>` only; fails closed |
| 4.79 | the access token | any state reaches the session's token and permissions |

**Scenario range:** 4.75 – 4.79. **Test file:** `lex/test_project/tests/permissions/test_4n_reflex_permissions.py`. **Type:** U. **Status:** ✅ Complete (2026-09-28). Covers `lex/lex_app/reflex/auth.py`. Batch: [4n](batches.md).

---

---

### 4o. Secure defaults on the generic REST endpoints ✅

**Gap:** permission methods were only enforced where the serializer happened to ask: a raising hook allowed, an unreadable record answered `200 {}`, `permission_edit` was ignored on writes (BUG-010), bulk delete and `run_step` skipped `permission_delete`/`permission_create`, and history, global search, export and file download ignored read permission. The hardening turns every one of these on by default (`lex/core/security_flags.py`; `LEX_LEGACY_SECURITY=true` or `LEX_SEC_<FLAG>=false` restore the old behaviour). No new denial answers 403 — the bundled frontend signs out on 403.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 4.80 | raising `permission_read` | the row is hidden; legacy lets it through and fails 500 |
| 4.81 | raising `permission_create` | the create is refused (500, nothing stored); legacy stores |
| 4.82 | unreadable record | 404; legacy `200 {}`; `LEX_SEC_NOT_FOUND=true` wins over the umbrella |
| 4.83 | PATCH/DELETE unreadable | 404, row unchanged |
| 4.84 | `/many` | GET drops unreadable ids (200); DELETE naming one answers 404 |
| 4.85 | disallowed field | 400 `{code: EDIT_NOT_ALLOWED, detail, error, fields}`; allowed field 200 |
| 4.86 | unchanged values | sending a disallowed field unchanged is not an edit |
| 4.87 | no edit right | every PATCH refused; legacy applies it |
| 4.88 | bulk PATCH | 400, nothing changed |
| 4.89 | bulk DELETE | `permission_delete` per row, 400 `DELETE_NOT_ALLOWED` with ids |
| 4.90 | ~~run_step~~ | **Retired 2026-10-22** — it pinned the ProcessFlow endpoint, removed with the Process feature; its absence is pinned by [10.97](../10-api_layer/cluster.md). The id is not reused. |
| 4.91 | history | 404 for an unreadable record |
| 4.92 | global search | only readable rows; legacy all |
| 4.93 | export | only readable rows |
| 4.94 | file download | 400 without params, 404 for non-file field or unreadable record, 200 bytes |
| 4.95 | HTML report | signed-in 200, anonymous not 200, unknown 404 |
| 4.96 | BUG-011 | `permission_read` once per row on a list |
| 4.97 | API key | the serializer decides a key's read with the key's own context |
| 4.98 | flags | defaults, umbrella, per-flag override, unknown name |
| 4.99 | `is_superuser_or_admin` | superuser or `admin` group only |
| 4.100 | signed out | the sign-in answer (302/401/403), never 404/200 |

**Scenario range:** 4.80 – 4.100. **Test file:** `lex/test_project/tests/permissions/test_4o_secure_defaults.py`. **Type:** E (4.98–4.99 U). **Status:** ✅ Complete (2026-10-18). Batch: [4o](batches.md).

---

### 4p. Internal tools, Django users, permission_list and history writes ✅

**Gap:** operator endpoints were open to every signed-in user: anyone could delete unused storage files, write to the server log, read every calculation log (and its PDF) and edit Django's users through the generic API — including making themselves superuser. A model's own `permission_list` was ignored by the list endpoint. History rows could be "corrected" by anyone (`One.update`'s bitemporal correction). All on by default; `LEX_LEGACY_SECURITY=true` / `LEX_SEC_INTERNAL|NOT_FOUND|HISTORY_WRITE=false` restore the old behaviour. No new 403.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 4.101 | delete-unused-files | plain user 404 and no cleanup; `admin` client role and superuser 200; legacy 200 |
| 4.102 | POST api/logs | plain user 404 with `error`, nothing logged; superuser and legacy 201 |
| 4.103 | calculation-log tree | readable record's calculation 1, hidden 0, record-less 0, unfiltered 0; superuser and legacy all |
| 4.104 | calculation-log PDF | readable 200; hidden, record-less and unknown 404; superuser 200 for the record-less log |
| 4.105 | `auth.User` writes | PATCH, create, bulk delete → 400 `EDIT_NOT_ALLOWED`, nothing changes; superuser PATCH 200 |
| 4.106 | `permission_list` false | list 404; legacy 200; allowing 200 |
| 4.107 | PATCH/PUT history row | 400 `EDIT_NOT_ALLOWED` with `error`, history unchanged; superuser 200 |
| 4.108 | other history writes | DELETE, POST, bulk PATCH/DELETE, meta-history PATCH → 400 `EDIT_NOT_ALLOWED`, never 403 |
| 4.109 | opt-out | `LEX_SEC_HISTORY_WRITE=false` applies the correction (200) |
| 4.110 | main record | PATCH of the record itself still 200 |

**Scenario range:** 4.101 – 4.110. **Test file:** `lex/test_project/tests/permissions/test_4p_internal_tools_and_history.py`. **Type:** E. **Status:** ✅ Complete (2026-10-18). Batch: [4p](batches.md).

---

### 4r. A raising permission hook denies on the remaining surfaces ✅

**Gap:** 4o made a raising permission hook deny on the record endpoints, but four places still caught the exception and allowed: the audit-log list (`can_read_from_payload`), the audit-log payload's foreign-key references and its field filtering, the export's per-row field selection, and `PermissionAwareSerializerMixin`. Under `LEX_SEC_FAIL_CLOSED` (on by default) each denies; `LEX_SEC_FAIL_CLOSED=false` restores the allow.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 4.116 | audit entry, record's read raises | entry hidden; opt-out lists it |
| 4.117 | payload reference, referenced record's read raises | reference dropped from the payload; opt-out keeps it |
| 4.118 | payload filtering raises | payload `{}`; opt-out returns it unfiltered |
| 4.119 | export, row's export check raises | row left out; opt-out exports it |
| 4.120 | serializer mixin, edit/create check raises | `PermissionDenied`; opt-out validates |

**Scenario range:** 4.116 – 4.120. **Test file:** `lex/test_project/tests/permissions/test_4r_fail_closed_remaining_surfaces.py`. **Type:** E (4.118, 4.120 I). **Status:** ✅ Complete (2026-10-23). Batch: [4r](batches.md).

---

### 4q. permission_create on the record the request fills ✅

**Gap:** `POST …/create` asked `permission_create` only on a blank `model_class()`, before any request value was set. A rule that depends on the parent or a value ("may add an investor only to her own fund") could not be decided there, so projects re-checked creation in `pre_validation`. With `LEX_SEC_CREATE` (on by default) the hook is asked again on the record filled with the validated values, foreign keys set, before the audit entry and `pre_validation`. The blank check stays first (it is what a UI asks before offering a form). Refusal shape unchanged: 401/403 `{message}`.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 4.111 | refused under a closed parent | 403 `{message}`, nothing stored, no audit entry; open parent 201 |
| 4.112 | what the hook sees | blank record, then the filled unsaved record with values and FK |
| 4.113 | refused on a plain value | 403, nothing stored |
| 4.114 | hook raises on the filled record | 500 with the create check's error, nothing stored; `LEX_SEC_FAIL_CLOSED=false` stores |
| 4.115 | opt-out | `LEX_SEC_CREATE=false` and `LEX_LEGACY_SECURITY=true` store; blank check only |

**Scenario range:** 4.111 – 4.115. **Test file:** `lex/test_project/tests/permissions/test_4q_create_on_filled_record.py`. **Type:** E. **Status:** ✅ Complete (2026-10-23). Batch: [4q](batches.md).

### 4x. Per-user Keycloak calls stay with their user; forged tokens and look-alike paths get no access ✅

**Gap:** three ways the permission layer could hand access to the wrong party. (1) python-keycloak's `uma_permissions()`/`userinfo()` put the caller's token on the process-wide connection before sending, so concurrent requests could receive another user's permissions and profile (BUG-038). (2) The bearer path accepted HS256 signed with the OIDC client secret, which every instance holds (BUG-035). (3) Login exemptions were unanchored regular expressions, so `/api/user_permissions/` and any path containing `/health` skipped sign-in (BUG-036). Per-user calls now go through `lex/api/keycloak/uma_client.py` with the token on that one request; `OIDC_RP_SIGN_ALGOS_ALLOWED = ["RS256"]`; every exemption is anchored.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 4.138 | the middleware under concurrency | 240 concurrent requests for 12 users: each carries only its own permissions, profile and roles |
| 4.139 | `KeycloakManager` under concurrency | 250 concurrent `get_uma_permissions` calls (the Reflex, Streamlit and token-view path): each its own answer |
| 4.140 | `access_denied` | `[]` on the request and from `get_uma_permissions`; `set()` from `get_user_permissions` |
| 4.141 | token rejected | the request continues with `[]`/`{}`; `get_uma_permissions` → `None`; userinfo → `KeycloakUnauthorized` |
| 4.142 | Keycloak down | 502 HTML and unreachable: the request continues with the defaults; `KeycloakUnavailable`; no token in the logs |
| 4.143 | TLS and timeouts | `KEYCLOAK_VERIFY_SSL` (True, False, a CA path) and `(3.05, 10)` reach every call, with the caller's token on it |
| 4.144 | forged bearer token | HS256 signed with the client secret: no access and no user; RS256 from the IdP key: 200 |
| 4.145 | public endpoints | health, current user, active calculations, manifest and favicon (incl. `/api/api/...`) are not refused |
| 4.146 | look-alike paths | `/api/user_permissions/`, `/api/users/`, `.../healthx/...`, `.../health` are refused by the login middleware |
| 4.147 | anchors | every `OIDC_MIDDLEWARE_NO_AUTH_URL_PATTERNS` entry starts with `^` and ends with `$` or `(?:/\|$)` |

**Scenario range:** 4.138 – 4.147. **Test file:** `lex/test_project/tests/permissions/test_4x_keycloak_call_isolation.py`. **Type:** U (4.138–4.143), I (4.144–4.147). **Status:** ✅ Complete (2026-11-06). Batch: [4x](batches.md).

### 4y. The permission lookup is lazy, cached per token, single-flight and never a silent deny ✅

**Gap:** every request made two or more synchronous Keycloak calls (UMA + userinfo), and any failure became `[]` — a signed-in user saw "permission denied" during a Keycloak blip. Now `request.user_permissions` / `userinfo` / `client_roles` are lazy; profile and roles come from the sign-in (`request.oidc`, the access token's `resource_access`); UMA answers are cached per token digest (≤ min(60 s, token lifetime)), single-flight, behind their own breaker; `access_denied` is `[]`, a rejected token 401, an outage 503 — and every fail-closed site passes those through.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 4.148 | lazy | no UMA call until read; one then |
| 4.149 | cached per token | one call per token, never across users |
| 4.150 | TTL | ≤ min(60 s, token lifetime) |
| 4.151 | single flight | one call for concurrent requests, outcome shared |
| 4.152 | `access_denied` | `[]`, 403 `permission_denied`, still signed in |
| 4.153 | token rejected | 401 `session_expired`, before the view for writes |
| 4.154 | Keycloak down | 503 `auth_unavailable`, before the view for writes |
| 4.155 | UMA breaker | opens, blocks, recovers; issuer mismatch = config outage |
| 4.156 | roles from the sign-in | token roles, claims profile, no userinfo call |
| 4.157 | `guarded()` | auth outcomes re-raised in both modes |
| 4.158 | fail-closed sites | 503/401 instead of a denial or a grant |

**Scenario range:** 4.148 – 4.158. **Test file:** `lex/test_project/tests/permissions/test_4y_permission_lookup.py`. **Type:** U (4.148–4.151, 4.155–4.157), E (4.152–4.154, 4.158). **Status:** ✅ Complete (2026-11-06). Batch: [4y](batches.md).

### 4aa. The Streamlit token carries the caller's own Keycloak permissions ✅

**Gap:** `StreamlitTokenView` imported `KeycloakManager` from a module that does not exist; the error was swallowed and every Streamlit token carried no permissions.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 4.163 | the token view asks Keycloak with the caller's token | since lex-app 2.5: two signed-in callers each get exactly their own sign-in's access token, with their own client roles in it, and the view asks Keycloak for no permissions (before 2.5: the caller's bearer token reached `get_uma_permissions`) |

**Scenario range:** 4.163 – 4.163. **Test file:** `lex/test_project/tests/permissions/test_4aa_streamlit_token_permissions.py`. **Type:** E. **Status:** ✅ Complete (2026-11-12). Batch: [4aa](batches.md).


---

### 4z. A schedule can do no more than the person who saved it ✅

**What it tests:** A scheduled run has no request, so no Keycloak permissions to check when it fires; the check happens when the schedule is saved — the same checks the Calculate button passes — and the run then acts as that person. Schedules keep the framework's default permissions; code is trusted.

**Why a regression matters:** Anyone with access to schedules could calculate records they could never calculate themselves.

| Scenario | Title | Asserts |
| --- | --- | --- |
| 4.159 | a forbidden record | 400 on `target_model` saying the caller may not calculate it; nothing stored |
| 4.160 | every record of a forbidden model | 400 on `target_model`; nothing stored |
| 4.161 | code is trusted | a schedule created without a request for the same model is stored and scheduled |
| 4.162 | no access to schedules | creating one without the grant is refused (401/403); nothing stored |

**Scenario range:** 4.159 – 4.162. **Test file:** `lex/test_project/tests/permissions/test_4z_scheduled_job_permissions.py`. **Type:** E. **Status:** ✅ Complete (2026-11-10). Batch: [4z](batches.md).


### 4ab. filter_values and read permissions

| # | Scenario | What We Assert | Status |
|---|----------|----------------|--------|
| 4.164 | Field hidden on some rows | Counted only on rows that allow it | ✅ |
| 4.165 | Rows hidden by permission_read | Never counted, in any column | ✅ |
| 4.166 | Field readable on no row the other filters leave | 200 with an empty list | ✅ |
| 4.167 | Field the serializer does not expose | 400 "is not filterable" | ✅ |
| 4.168 | Write-only field (`extra_kwargs`, `HiddenField`) | 400 "is not filterable"; no stored value in the response | ✅ |
| 4.169 | Field class with its own `to_representation` or `get_attribute`; a nested serializer on an FK column | 400 for each; a class that only inherits DRF's methods is still listed | ✅ |
| 4.170 | Serializer class that rewrites its rows | No column listed through it; the default serializer still lists them | ✅ |
| 4.171 | Record-level read grant, database path | Only the granted row is counted; other rows' values never appear | ✅ |

**Scenario range:** 4.164 – 4.171. **Test file:** `lex/test_project/tests/permissions/test_4ab_filter_values_permissions.py`. **Type:** E. **Status:** ✅ Complete (2026-10-16). Covers `lex/api/views/model_entries/FilterValues.py`, `lex/api/utils/filterable_fields.py`, `lex/api/views/model_entries/filter_backends.py`. Batch: [4ab](batches.md).

---

---

### 4ac. filter_values under lex-app-v2's secure defaults ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 4.172 | raising `permission_read`, per row | the row is in neither the list nor the counts; `LEX_SEC_FAIL_CLOSED=false` still leaves it out of the counts |
| 4.173 | raising `can_read`, per row | the serializer withholds the record from the list and the counts |
| 4.174 | raising `permission_read`, database count | the read filter withholds the row from both; `LEX_SEC_FAIL_CLOSED=false` lists and counts it |
| 4.175 | field withheld on every record | 400 "is not filterable", no value in the body; `LEX_SEC_FILTERS=false` or `LEX_LEGACY_SECURITY=true` 200 empty; an hr member gets the values |
| 4.176 | fields endpoint | `value_list` false for the column; legacy and hr get it back |
| 4.177 | `permission_list` false | `filter_values` 404 like the list; `LEX_SEC_NOT_FOUND=false` or `LEX_LEGACY_SECURITY=true` 200 |

**Scenario range:** 4.172 – 4.177. **Test file:** `lex/test_project/tests/permissions/test_4ac_filter_values_secure_defaults.py`. **Type:** E. **Status:** ✅ Complete (2026-10-19). Batch: [4ac](batches.md).


---

### 4ad. `UserContext` immutable replacement via Python 3.13 `copy.replace` ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 4.283 | `with_instance` resolves live + historical scopes | Unions record-level and historical resource UMA scopes, keeps all base fields, and leaves base `UserContext` untouched |
| 4.284 | Subclass identity and extra fields preserved | `with_instance` on a `UserContext` subclass returns an instance of that subclass with subclass fields intact |
| 4.285 | `copy.replace` protocol + frozen immutability | Replacement produces updated `UserContext` / `PermissionResult` copies while direct mutation raises `FrozenInstanceError` |

**Scenario range:** 4.283 – 4.285. **Test file:** `lex/test_project/tests/permissions/test_4ad_user_context_replace.py`. **Type:** U. **Status:** ✅ Complete (2026-12-25). Batch: [4ad](batches.md).


---

### 4ae. PEP 649 deferred-annotation safety in `UserPermission` and `signature_utils` ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 4.286 | `can_be_modified` PEP 649 forward annotations | `PATCH`/`PUT` detects `request_data` on 4-arg hooks and omits it on 3-arg hooks without raising `NameError` |
| 4.287 | `can_be_deleted` PEP 649 forward annotations | `DELETE` forwards `request.data` and populates violation messages without raising `NameError` |
| 4.288 | `safe_signature` wrapper + `ForwardRef` handling | Preserves parameter order, defaults, and `follow_wrapped` while turning unresolved PEP 649 annotations into `ForwardRef`s |

**Scenario range:** 4.286 – 4.288. **Test file:** `lex/test_project/tests/permissions/test_4ae_pep649_permission_signatures.py`. **Type:** U. **Status:** ✅ Complete (2026-12-25). Batch: [4ae](batches.md).


---

### 4af. Python 3.15 `frozendict` `UserContext` permissions and `builtins.sentinel` API-key cache marker ✅

| Scenario | Title | Asserts |
| --- | --- | --- |
| 4.289 | Immutable `frozendict` UMA permission entries | Isolates caller mutations, serializes via `json.dumps` + DRF `JSONRenderer`, and rejects item mutation on Python 3.15+ |
| 4.290 | `_UNSET` negative API-key lookup caching | Caches `None` on invalid keys so `APIKey.objects.get_from_key` runs once per request |
| 4.291 | `builtins.sentinel` `_UNSET` identity + `repr` | Preserves `is _UNSET` across `copy`, `deepcopy`, and `pickle` on Python 3.15+ |

**Scenario range:** 4.289 – 4.291. **Test file:** `lex/test_project/tests/permissions/test_4af_python315_frozen_permissions_and_sentinel.py`. **Type:** U. **Status:** ✅ Complete (2026-12-25). Batch: [4af](batches.md).
