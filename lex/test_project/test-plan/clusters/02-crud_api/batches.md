## Cluster 2 — CRUD via REST API (existing 2a–2e)

### Batch 2f — Model-entry mixins & serialisers

| Property | Value |
| --- | --- |
| Scenario range | 2.40 – 2.55 |
| Type | I + E |
| Files covered | `mixins/ModelEntryProviderMixin.py`, `mixins/DestroyOneWithPayloadMixin.py`, `mixins/PermissionAwareSerializerMixin.py` |
| Test file | `lex/test_project/tests/crud_api/test_2f_model_entry_mixins.py` |
| Test classes | `TestModelClassResolution` (URL kwarg → ContentType → model), `TestDestroyOneReturnsPayload` (DELETE returns the deleted instance), `TestPermissionAwareSerializerStripsFields` (per-user field masking) |
| Fixtures | `ProtectedItem` (already exists in `permissions/models.py`); add `OwnedItem` if not present |
| Est. tests | ~14 |
| Coverage gain | +0.7 % |
| Prereqs | none |

### Batch 2g — One / Many / List + filter backends

| Property | Value |
| --- | --- |
| Scenario range | 2.56 – 2.78 |
| Type | E |
| Files covered | `views/model_entries/One.py`, `Many.py`, **partial** `List.py` (rest is in 14f), `filter_backends.py`, `api/filters/GenericFilters.py` |
| Test file | `lex/test_project/tests/crud_api/test_2g_one_many_filters.py` |
| Test classes | `TestOneEndpoint` (GET/PUT/PATCH/DELETE happy + 404), `TestManyEndpoint` (paginated GET, bulk POST), `TestListBasicShape` (defer AG-Grid specifics to 14f), `TestFilterBackendQueryParser`, `TestGenericFilterClasses` |
| Fixtures | `SimpleItem`, `TrackedItem` |
| Est. tests | ~22 |
| Coverage gain | +1.2 % |
| Prereqs | 2f |

### Batch 2h — Structure / fields / lex-API endpoints

| Property | Value |
| --- | --- |
| Scenario range | 2.79 – 2.92 |
| Type | E |
| Files covered | `views/ModelStructureObtainView.py`, `views/model_info/Fields.py`, `views/lex_api/LexAPI.py`, `api/utils/helpers.py`, `api/utils/Context.py`, `api/utils/api_key_requests.py` |
| Test file | `lex/test_project/tests/crud_api/test_2h_structure_and_lex_api.py` |
| Test classes | `TestModelStructureObtain`, `TestFieldsEndpoint` (per-model field metadata), `TestLexApiDispatcher`, `TestApiUtilHelpers` (U), `TestRequestContextObject` (U), `TestApiKeyAuthenticatedRequest` |
| Fixtures | API-key fixture (already in cluster 4) |
| Est. tests | ~15 |
| Coverage gain | +0.6 % |
| Prereqs | 2f |

### Batch 2i — Cancel-calculation REST endpoint (Session 67 — June 1)

| Property | Value |
| --- | --- |
| Scenario range | 2.93 – 2.96 |
| Type | E |
| Files covered | `lex/api/views/model_entries/One.py` (the new `cancel=true` short-circuit branch in `OneModelEntry.update`) |
| Test file | `lex/test_project/tests/crud_api/test_2i_cancel_endpoint.py` |
| Test classes | `TestCluster02i_CancelCalculationEndpoint` (PATCH with body `{"cancel":"true"}` → 202 on cancellable IN_PROGRESS, 409 on terminal state, 409 with `reason=sync_calculation_not_cancellable` when no Celery task_id, sibling fields ignored) |
| Fixtures | `AtomicCalc` (from cluster 7); patches `CalculationModel._revoke_celery_task` so no broker is needed |
| Est. tests | 4 |
| Coverage gain | +0.1 % |
| Prereqs | none |
| Status | ✅ Complete (Session 67 — 4 scenarios; passes locally for pure-logic, DB-needing scenarios require a CI-configured test DB) |

---

### Batch 2j — Instance API-key extraction and matching (Session 80 — June 18)

| Property | Value |
| --- | --- |
| Scenario range | 2.97 – 2.107 |
| Type | U |
| Files covered | `lex/api/utils/api_key_requests.py` (`get_raw_api_key`, `is_instance_api_key_request`) |
| Test file | `lex/test_project/tests/crud_api/test_2j_instance_api_key.py` |
| Test classes | `TestCluster02j_GetRawApiKey` (2.97–2.103 — KeyParser hit, header fallback, prefix strip, empty candidate, no source, DRF wrapped request, non-ApiKey header), `TestCluster02j_IsInstanceApiKeyRequest` (2.104–2.107 — match, mismatch, no env var, no key in request) |
| Fixtures | none — `SimpleTestCase` with `patch` on `KeyParser` and `patch.dict("os.environ")` |
| Tests landed | 11 pass / 0 fail |
| Coverage gain | `lex/api/utils/api_key_requests.py` `get_raw_api_key` + `is_instance_api_key_request` branches |
| Status | ✅ Complete (Session 80 — June 18) |

---

### Batch 2k — A create that starts a calculation answers straight away ✅

| Property | Value |
| --- | --- |
| Scenario range | 2.108 – 2.109 |
| Type | E |
| Files covered | `lex/api/views/model_entries/One.py` (`OneModelEntry.create`) |
| Test file | `lex/test_project/tests/crud_api/test_2k_create_starts_calculation.py` |
| Test classes | `TestCluster02k_CreateStartsCalculation` — 2.108 the POST answers 201 with `is_calculated` IN_PROGRESS while `calculate()` is held open, and the run finishes in SUCCESS once released; 2.109 a calculation model without `calculate_on_create` answers NOT_CALCULATED, as before |
| Fixtures | `OnCreateCalc`, `OnCreateOffCalc` from `calculations/models.py` (cluster 7t) |
| Tests landed | **2 pass / 0 fail** |
| Status | ✅ Complete — paired with 7t |

---

### Batch 2l — A closed record: Calculate is refused with its reason, the rest stays editable ✅

| Property | Value |
| --- | --- |
| Scenario range | 2.110 – 2.116 |
| Type | E |
| Files covered | `lex/api/views/model_entries/One.py` (`OneModelEntry.update`, `perform_update`, `_closed_after_update`), `lex/core/calculation_closing.py` |
| Test file | `lex/test_project/tests/crud_api/test_2l_calculate_closed_record.py` |
| Test classes | `TestCluster02l_CalculateClosedRecord` — 2.110 the Calculate PATCH on a closed record answers 409 with the model's reason in `detail`, the record stays SUCCESS and no run is marked in progress; 2.111 an open record still gets 202 and its run finishes; 2.112 a method answering `True` gets the default message; 2.113 a closed record's other fields stay editable, and the edit keeps its status; 2.114 closing a record through an edit keeps its status; 2.115 reopening it resets it like any edit of an open record; 2.116 an open record's edit still resets it |
| Fixtures | `ClosableCalc`, `ClosedByTrueCalc` from `calculations/models.py` (cluster 7u) |
| Tests landed | **7 pass / 0 fail** |
| Status | ✅ Complete — paired with 7u and 12m |

**Why an edit keeps a closed record's status.** Every edit through the app resets a calculation record
to NOT_CALCULATED, since its inputs may have changed. A closed record can never be recalculated, so the
reset would strand it there for good, and closing a calculated record through an edit (setting the field
its `calculation_closed_reason()` reads) would flip it to NOT_CALCULATED in the same save. The edit asks on a copy carrying the incoming values: a record that is
closed once the edit is applied keeps its status; an open one, reopened ones included, is reset as
before. Nothing else about edits changes: closing stops only the calculation.

---

### Batch 2m — An API key in the `?api_key=` query parameter ✅

| Property | Value |
| --- | --- |
| Scenario range | 2.117 – 2.121 |
| Type | E |
| Files covered | `lex/api/utils/api_key_requests.py` (`get_raw_api_key`, `LexKeyParser`, `HasAPIKey`), `lex/api/views/model_entries/One.py`, `lex/authentication/middleware.py` (`ApiKeyAwareLoginRequiredMiddleware`, unchanged, exercised for real) |
| Test file | `lex/test_project/tests/crud_api/test_2m_api_key_query_param.py` |
| Test classes | `TestCluster02m_ApiKeyQueryParam` — 2.117 a valid `?api_key=` alone creates an entry stamped with the API-key audit actor; 2.118 a wrong `Api-Key` header is refused even with a valid query key; 2.119 a valid header key wins over a wrong query key; 2.120 a wrong query key is refused; 2.121 an empty or blank query key is refused |
| Fixtures | `SimpleItem` from `crud_api/models.py`; `E2ETestCase.authenticate_as_api_key` for a real `APIKey` row, header then cleared with `client.credentials()` |
| Tests landed | **5 pass / 0 fail**; 2.117 fails without the `HasAPIKey` swap (the middleware lets the request through, the view's stock `HasAPIKey` reads headers only) |
| Status | ✅ Complete |

The 2j unit fakes (`MagicMock` requests) now carry an empty `GET`, as every real request does, since `get_raw_api_key` reads the query string last.

---

### Batch 2o — What decides a write, and what the answer says ✅

| Property | Value |
| --- | --- |
| Scenario range | 2.135 – 2.138, 2.143 – 2.153 |
| Type | E |
| Files covered | `lex/api/security.py`, `lex/api/serializers/base_serializers.py`, `lex/api/utils/helpers.py`, `lex/api/views/model_entries/{One,Many}.py`, `mixins/DestroyOneWithPayloadMixin.py`, `lex/api/views/permissions/UserPermission.py` |
| Test file | `lex/test_project/tests/crud_api/test_2o_write_rules.py` |
| Test classes | `TestCluster2o_Fields` — 2.135 to 2.138; `TestCluster2o_RelatedRecords` — 2.143 to 2.146; `TestCluster2o_HiddenFieldsAndRecords` — 2.147 to 2.149; `TestCluster2o_WhoMayName` — 2.150 to 2.153 |
| Fixtures | `RuleDesk`, `RuleLink`, `RuleAsset`, `RuleHouse` in `rule_models.py`; `WriteTag` in `write_models.py`; `WriteCase` in `_write_case.py` |
| Tests landed | **15 pass / 0 fail** |
| Status | ✅ Complete — BUG-067 to BUG-071, BUG-075, BUG-076 |

---

### Batch 2p — Fields that a serializer gives another name ✅

| Property | Value |
| --- | --- |
| Scenario range | 2.154 – 2.161 |
| Type | E |
| Files covered | `lex/api/utils/field_sources.py`, `lex/api/security.py`, `lex/api/serializers/base_serializers.py`, `lex/api/filter_policy.py`, `mixins/PermissionAwareSerializerMixin.py` |
| Test file | `lex/test_project/tests/crud_api/test_2p_renamed_fields.py` |
| Test classes | `TestCluster2p_RenamedFields` |
| Fixtures | `RulePay` with `RulePaySerializer` in `rule_models.py`, and the models of 2o |
| Tests landed | **8 pass / 0 fail** |
| Status | ✅ Complete — BUG-077 |

---

### Batch 2q — Fields that show a related record ✅

| Property | Value |
| --- | --- |
| Scenario range | 2.162 – 2.170, 2.177 – 2.181 |
| Type | E |
| Files covered | `lex/api/serializers/related_fields.py`, `lex/api/serializers/base_serializers.py`, `lex/api/security.py`, `lex/api/utils/field_sources.py`, `mixins/PermissionAwareSerializerMixin.py` |
| Test file | `lex/test_project/tests/crud_api/test_2q_fields_that_show_a_related_record.py` |
| Test classes | `TestCluster2q_RelatedRecords` |
| Fixtures | the models of 2o and 2p, with serializers written in the tests |
| Tests landed | **14 pass / 0 fail** |
| Status | ✅ Complete — BUG-080 |

---

### Batch 2r — A record's key stays ✅

| Property | Value |
| --- | --- |
| Scenario range | 2.171 – 2.176 |
| Type | E |
| Files covered | `lex/api/security.py` (`changed_keys`, `key_denial`, `keep_key`), `lex/api/serializers/base_serializers.py` (`run_validation`), `lex/api/views/model_entries/{One,Many}.py` |
| Test file | `lex/test_project/tests/crud_api/test_2r_a_records_key_stays.py` |
| Test classes | `TestCluster2r_ARecordsKeyStays` |
| Fixtures | `RuleCode`, `RuleSubCode`, `RuleTicket`, `RuleNumbered` in `rule_models.py` |
| Tests landed | **6 pass / 0 fail** |
| Status | ✅ Complete — BUG-082 |

---
