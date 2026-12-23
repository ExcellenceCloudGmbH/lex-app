## 2. CRUD via REST API

**What it tests:** The full CRUD lifecycle **as a customer performs it** — through authenticated HTTP requests to the REST API. This is how the frontend, integrations, and API clients actually talk to the framework.

**Why second:** After setup, the first thing a customer does is open the UI or hit the API to create/edit/delete records. If CRUD over HTTP is broken, the product is unusable even if the ORM works.

**Why API-first (not ORM-first):** Customers never call `instance.save()` directly. They click a button in the UI → frontend sends a PATCH → the framework routes it through the serializer, permission layer, hooks, and audit system. Testing the ORM in isolation misses every bug in that chain. We test the chain.

**Models needed:**
- `SimpleItem` — plain `LexModel` (name, value, description)
- `TrackedItem` — `LexModel` used to verify `created_by`/`edited_by` actor resolution over API

**Test setup:** All tests use `APIClient` with a force-logged-in user and the `process_admin_rest_api` URL namespace (same path the frontend uses).

### 2a. Create (POST)

| # | Scenario | What We Assert |
|---|----------|----------------|
| 2.1 | POST creates a record (**CI showcase test**) | Response 201, body includes `id`, record in DB. This is the CRUD showcase scenario driven by `.github/workflows/showcase_tests.yml`. |
| 2.3 | POST with missing required field | Response 400, error names the missing field, no record created |
| 2.4 | POST with invalid field type | Response 400, no record created |
| 2.5 | POST with extra unknown fields | Unknown fields ignored, record created with known fields only |
| 2.6 | POST while unauthenticated | Response 401 or redirect, no record created |
| 2.7 | POST via API key | `created_by` = `"Technical User"` |

### 2b. Read (GET)

| # | Scenario | What We Assert |
|---|----------|----------------|
| 2.8 | GET detail returns the record | Response 200, all readable fields present with correct values |
| 2.9 | GET detail for non-existent id | Response 404 |
| 2.10 | GET list returns all records | Response 200, count matches DB |
| 2.11 | GET list respects pagination | `results` and count/next/previous keys present when paginated |
| 2.12 | GET while unauthenticated | Response 401 or redirect |

### 2c. Update (PATCH / PUT)

| # | Scenario | What We Assert |
|---|----------|----------------|
| 2.13 | PATCH updates only specified fields | Response 200, changed field updated, other fields untouched |
| 2.15 | PATCH with invalid value | Response 400, record in DB unchanged |
| 2.16 | PUT replaces the record | Response 200, all fields match request body |
| 2.17 | PATCH non-existent id | Response 404 |
| 2.18 | PATCH while unauthenticated | Response 401 or redirect, record unchanged |

### 2d. Delete (DELETE)

| # | Scenario | What We Assert |
|---|----------|----------------|
| 2.19 | DELETE removes the record | Response 204 (or 200), record gone from DB |
| 2.20 | DELETE non-existent id | Response 404 |
| 2.21 | DELETE while unauthenticated | Response 401, record still in DB |
| 2.22 | DELETE then GET returns 404 | Confirms deletion propagated through the read path |

### 2e. Bulk operations (Many endpoint)

| # | Scenario | What We Assert |
|---|----------|----------------|
| 2.23 | DELETE to `many/` removes selected records | Response 200, body lists deleted ids, selected rows gone from DB |
| 2.24 | DELETE to `many/` leaves unselected records | Rows not named by repeated `ids` query params remain untouched |
| 2.25 | DELETE to `many/` with unknown ids | Stale/unknown ids are ignored safely; only existing selected rows are reported/deleted |

### 2i. Cancel-calculation REST endpoint ✅

**Gap:** The user-facing abort button on a long-running `CalculationModel` row needs an HTTP surface to call. We extended the existing detail `PATCH` endpoint with a `{"cancel":"true"}` short-circuit (mirroring the established `calculate=true` trigger pattern, so no new URL route is required) that routes to `CalculationModel.cancel(instance, recursive=True)` and returns the report dict the cancel classmethod produces. 2i pins the four customer-visible behaviours: `202 Accepted` with the report when the row was cancellable; `409 Conflict` with `reason=not_in_progress` when the row already terminated; `409 Conflict` with `reason=sync_calculation_not_cancellable` when the row is IN_PROGRESS but was dispatched synchronously (no Celery task to revoke); and crucially, the short-circuit must return **before** any `serializer.save()`, so a request body `{"cancel":"true","name":"X"}` cannot silently apply the sibling `name` field while cancelling. A regression that let sibling fields ride along would convert "abort" into "abort and corrupt the row at the same time" — the worst possible compound bug.

**Scenario range:** 2.93 – 2.96. **Test file:** `lex/test_project/tests/crud_api/test_2i_cancel_endpoint.py`. **Type:** E. **Status:** ✅ Complete (Session 66 — June 1).

### 2j. Instance API-key extraction and matching ✅

**Gap:** PR #615 ("feat(calculations): expose active release warnings") introduced two helpers in `lex/api/utils/api_key_requests.py` that allow the framework to authenticate machine-to-machine requests using a shared secret stored in `LEX_API_KEY`: `get_raw_api_key()` extracts the raw key from a `KeyParser` or falls back to the `Authorization: ApiKey <token>` header; `is_instance_api_key_request()` compares the extracted key to the env var. If either helper regresses — e.g. header fallback stops working, or the env-var comparison becomes case-insensitive — silent auth bypasses or auth failures will appear in production without any framework-level guard.

**Scenario range:** 2.97 – 2.107. **Test file:** `lex/test_project/tests/crud_api/test_2j_instance_api_key.py`. **Type:** U. **Status:** ✅ Complete (Session 80 — June 18). Covers `lex/api/utils/api_key_requests.py`.

---

### 2k. A create that starts a calculation answers straight away ✅

**Gap:** with `calculate_on_create = True` on a model, a POST also starts the record's calculation. The POST must still answer as soon as the record exists: 201, with the record already IN_PROGRESS, while the run goes on in the background — not when the run ends, which is what an `AFTER_CREATE` hook did.

**Scenario range:** 2.108 – 2.109. **Test file:** `lex/test_project/tests/crud_api/test_2k_create_starts_calculation.py`. **Type:** E. **Status:** ✅ Complete. 2.108 answers 201 IN_PROGRESS while `calculate()` is held open; 2.109 a model without the flag answers NOT_CALCULATED as before. Covers `lex/api/views/model_entries/One.py`.

---

### 2l. A closed record: Calculate is refused with its reason, the rest stays editable ✅

**Gap:** a record whose `calculation_closed_reason()` answers a reason must not start a run from the Calculate button, and the user must see why. The PATCH answers 409 with the reason in `detail`, the key the frontend's error notice reads, before anything changes: the status stays, and no run is registered or announced. Closing stops only the calculation: the record's other fields stay editable, and an edit keeps its status, since nothing could recalculate it to set it again.

**Scenario range:** 2.110 – 2.116. **Test file:** `lex/test_project/tests/crud_api/test_2l_calculate_closed_record.py`. **Type:** E. **Status:** ✅ Complete. 2.110 409 with the reason, status unchanged, no run marked in progress; 2.111 an open record still gets 202; 2.112 `True` gets the default message; 2.113 a closed record's other fields stay editable and keep its status; 2.114 closing through an edit keeps the status; 2.115 reopening resets like any edit; 2.116 an open record's edit still resets. Covers `lex/api/views/model_entries/One.py`.

---

### 2m. An API key in the `?api_key=` query parameter ✅

**Gap:** an external system that can only be configured with a callback URL (no headers, no Basic auth — the Postident DataConnect backend callback) cannot send an API key. When a request carries no API-key header, Lex reads the key from the `api_key` query parameter, along the whole path: the OIDC login middleware, the view's `HasAPIKey` (now Lex's own subclass in `lex/api/utils/api_key_requests.py`), and the API-key identity. A header always wins: with a header present the query parameter is not consulted.

**Scenario range:** 2.117 – 2.121. **Test file:** `lex/test_project/tests/crud_api/test_2m_api_key_query_param.py`. **Type:** E. **Status:** ✅ Complete. 2.117 a query key alone creates an entry as the API-key caller; 2.118 a wrong header key is refused despite a valid query key; 2.119 a valid header key wins over a wrong query key; 2.120 a wrong query key is refused; 2.121 an empty or blank one is refused. Covers `lex/api/utils/api_key_requests.py`, `lex/api/views/model_entries/One.py`.

---

### 2o. What decides a write, and what the answer says ✅

**Gap:** a rule holds for what is written. A field the person may not change is refused, a list of related records included, and the answer tells nobody a value or a name they may not read.

**Scenario range:** 2.135 – 2.138, 2.143 – 2.153. **Test file:** `lex/test_project/tests/crud_api/test_2o_write_rules.py`. **Type:** E. **Status:** ✅ Complete. 2.135 a many-to-many field is a field; 2.136 and 2.137 a refusal tells no hidden value or name; 2.138 a failed change's audit entry is read by who reads the record; 2.143 no link to a record one may not read; 2.144 its name is not shown; 2.145 a record written through its parent model keeps its own rules; 2.146 the same in the bulk endpoint; 2.147 a hidden field is answered the same whatever its value; 2.148 and 2.149 a record that can_read hides is not there; 2.150 API keys and superusers name the records the grants decide on; 2.151 a hidden record is not shown through its parent model; 2.152 an API key reads no table of a model left to the grants; 2.153 a parent model left to the grants doesn't show a hidden record of its child model.

---

### 2p. Fields that a serializer gives another name ✅

**Gap:** a rule names the model's fields, and a serializer may give one another name or give out a value of a related record.

**Scenario range:** 2.154 – 2.161. **Test file:** `lex/test_project/tests/crud_api/test_2p_renamed_fields.py`. **Type:** E. **Status:** ✅ Complete. 2.154 a change is judged by the field behind the name; 2.155 so is a link, by record and by number; 2.156 so is what is read; 2.157 a name the model uses for another field; 2.158 the decorator, and no more queries for a longer list; 2.159 a field of a related record follows that record's rule; 2.160 the same two records away; 2.161 the same for a record of a parent model.

---

### 2q. Fields that show a related record ✅

**Gap:** a serializer can show a related record by its text, by one of its values, or whole. What is shown must not depend on which of these it uses, and a form that sends back what it got must be saved.

**Scenario range:** 2.162 – 2.170, 2.177 – 2.181. **Test file:** `lex/test_project/tests/crud_api/test_2q_fields_that_show_a_related_record.py`. **Type:** E. **Status:** ✅ Complete. 2.162 a form sent back is saved, with fields of every kind; 2.163 a serializer that can't be built without a request; 2.164 one related record, by text, value, nested and `depth`; 2.165 several of them; 2.166 a related model left to the grants; 2.167 a nested serializer that writes; 2.168 every record on the way is asked, for many-to-many fields and inheriting models too; 2.169 no further queries for a longer list; 2.170 a serializer's own names in an audit entry; 2.177 nested rows of which something is hidden are shown like a list that only reads, and refused when they are sent; 2.178 what counts as hidden; 2.179 the same for values of related records; 2.180 a nested record that may not be changed is accepted with the values it was shown with; 2.181 the same in a list, with every ordinary way to write `update()`.

---

### 2r. A record's key stays ✅

**Gap:** a record stored under another key is a second record. An update never makes one, whoever sends it.

**Scenario range:** 2.171 – 2.176. **Test file:** `lex/test_project/tests/crud_api/test_2r_a_records_key_stays.py`. **Type:** E. **Status:** ✅ Complete. 2.171 another key is refused at its field; 2.172 the same key sent back is accepted; 2.173 a key that a serializer renames, and several records; 2.174 the key of a parent model; 2.175 a uuid; 2.176 a key called `id` that people give.

---
