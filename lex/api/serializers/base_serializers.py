import functools
import logging
from collections.abc import Mapping
from datetime import datetime, date, time

from django.apps import apps
from django.core.exceptions import ObjectDoesNotExist
from django.db import models
from django.db.models import Model, ForeignKey
from django.db.models.fields import DateTimeField, DateField, TimeField
from django.utils.functional import cached_property
from lex.api.serializers.related_fields import (
    hides, judge_related, left_out, own_code_writes, written_by_project,
)
from lex.api.utils.field_sources import field_behind, related_path, source_of
from lex.api.utils.helpers import can_read_with_default_permission_scope, changed_record
from lex.audit_logging.utils.content_types import safe_get_content_type
from lex.audit_logging.utils.latest_calculation import is_calculation_model
from lex.core.calculation_closing import calculation_closed_reason
from lex.core.models.LexModel import LexModel, UserContext
from rest_framework import serializers, viewsets
from rest_framework.exceptions import ErrorDetail
from rest_framework.relations import ManyRelatedField

logger = logging.getLogger(__name__)

from lex.api.serializers.list_ui_columns import build_column_options

# Field-names that React-Admin expects
from lex.api.serializers.sensitive_fields import (
    filter_sensitive_field_names,
    strip_sensitive_fields,
)
from lex.api.utils.filterable_fields import _KEEPS_FIELD_VALUES

ID_FIELD_NAME = "id_field"
SHORT_DESCR_NAME = "short_description"
LEX_SCOPES_NAME = "lex_reserved_scopes"
# The newest run a calculation row started, and whether it has one. Declared
# only on serializers of CalculationModel subclasses; see _calculation_run_fields.
CALCULATION_ID_NAME = "lex_reserved_calculation_id"
HAS_CALCULATION_LOG_NAME = "lex_reserved_has_calculation_log"
# Why a calculation row is closed (calculation_closed_reason()), or null: the
# frontend shows it on the greyed Calculate button.
CALCULATION_CLOSED_REASON_NAME = "lex_reserved_calculation_closed_reason"

# --- MODULE-LEVEL CACHES (populated lazily, persist for process lifetime) ---

# Cache: LexModel base field names (identical for every LexModel subclass)
_lexmodel_fields: set | None = None


def _get_lexmodel_fields() -> set:
    """Return the cached set of LexModel base field names."""
    global _lexmodel_fields
    if _lexmodel_fields is None:
        try:
            _lexmodel_fields = {f.name for f in LexModel._meta.fields}
        except Exception:
            _lexmodel_fields = set()
    return _lexmodel_fields


def _calculation_run_fields(model) -> dict:
    """The calculation-only row fields, for calculation models only.

    The two latest-run values are read from attributes the list view sets for
    a whole page at once (``annotate_latest_calculation``); nothing there
    queries per row. The closed reason asks the model's own
    ``calculation_closed_reason()``.
    """
    if not is_calculation_model(model):
        return {}
    # Explicit method names, deliberately not the get_<field> defaults:
    # _wrap_custom_serializer builds (LexSerializer, custom_cls), so a method
    # named get_lex_reserved_has_calculation_log on LexSerializer would come
    # first in the MRO and shadow AuditLogDefaultSerializer's own getter.
    return {
        CALCULATION_ID_NAME: serializers.SerializerMethodField(
            method_name="_lex_latest_calculation_id"
        ),
        HAS_CALCULATION_LOG_NAME: serializers.SerializerMethodField(
            method_name="_lex_has_latest_calculation_log"
        ),
        CALCULATION_CLOSED_REASON_NAME: serializers.SerializerMethodField(
            method_name="_lex_calculation_closed_reason"
        ),
    }


# Cache: model-name -> model-class lookup for _resolve_target_model
_model_lookup: dict | None = None


def _get_model_lookup() -> dict:
    """Return a lazily-built { lower_name: model_class } dict."""
    global _model_lookup
    if _model_lookup is None:
        _model_lookup = {}
        for m in apps.get_models():
            _model_lookup[m._meta.model_name.lower()] = m
            _model_lookup[m.__name__.lower()] = m
    return _model_lookup


# Cache: model_class -> capability flags (avoids repeated hasattr per record)
_capability_cache: dict = {}


def _fail_closed() -> bool:
    from lex.core.security_flags import strict

    return strict("FAIL_CLOSED")


def _auth_outage(exc: BaseException) -> bool:
    """An auth outage (503/401) is re-raised, never turned into a withheld record."""
    from lex.api.security import is_auth_outage

    return is_auth_outage(exc)


def _lex_model_can_read():
    """LexModel's own can_read wrapper (which delegates to permission_read)."""
    from lex.core.models.LexModel import LexModel

    return LexModel.can_read


def _left_out_values(root, version, fields) -> dict:
    """The values of ``fields``, which the history of ``root`` leaves out (``excluded_fields``).

    A rule may decide by them, so they come from the record as it is now; ``LookupError`` when it is gone. A model
    without a rule of its own is not asked by value: the fields have their defaults.
    """
    from lex.core.security_flags import strict

    values = {field.attname: field.get_default() for field in fields}
    hooks = ("permission_read", "can_read", "permission_export", "can_export")
    if not fields or all(getattr(root, hook, None) is getattr(LexModel, hook) for hook in hooks):
        return values
    pk = getattr(version, root._meta.pk.attname)
    stored = root._base_manager.filter(pk=pk).values(*values).first()
    if stored is None and strict("FAIL_CLOSED"):
        raise LookupError(f"The history of {root.__name__} leaves out {sorted(values)}, and record {pk} is gone.")
    return stored or values


def _strict_read_surfaces() -> bool:
    from lex.core.security_flags import strict

    return strict("READ_SURFACES")


def _keeps_lex_model_can_read(instance) -> bool:
    """Whether ``instance`` reads through LexModel's own ``can_read``.

    False for an override, and for a model that declares no ``can_read`` at all
    (a plain Django model), which the read-once check must not assume has one.
    """
    return getattr(type(instance), "can_read", None) is _lex_model_can_read()


def _get_capabilities(model_class: type) -> dict:
    """Return cached capability flags for a model class."""
    caps = _capability_cache.get(model_class)
    if caps is None:
        caps = {
            'has_permission_edit': hasattr(model_class, 'permission_edit'),
            'has_permission_delete': hasattr(model_class, 'permission_delete'),
            'has_permission_export': hasattr(model_class, 'permission_export'),
            'has_permission_read': hasattr(model_class, 'permission_read'),
            'has_can_read': hasattr(model_class, 'can_read'),
            'has_can_edit': hasattr(model_class, 'can_edit'),
            'has_can_delete': hasattr(model_class, 'can_delete'),
            'has_can_export': hasattr(model_class, 'can_export'),
        }
        _capability_cache[model_class] = caps
    return caps


# --- FOREIGN-KEY DISPLAY-NAME HELPERS ---
# The list/detail serializers emit a foreign key as its raw primary-key id
# (DRF's default for ``fields = "__all__"``). That id is what filtering and
# editing need, so it stays untouched — but a grid rendering a bare "79" in a
# "Fund" column is useless to a customer. These helpers add an *additive*
# companion key ``<fk>__short_description`` carrying ``str(related)`` (the model
# author's ``__str__``/short_description — the documented customization point),
# mirroring the resolution ModelExport already does for exported files
# (``_apply_foreign_key_display_names``). Purely additive: the raw id column is
# never replaced, so nothing that reads the id breaks.

# Cache: model_class -> [(fk_field_name, remote_model), …] for single-valued
# relations only. Reverse relations and many-to-many are excluded (DRF doesn't
# emit reverse rels under these names, and an M2M value is a list, not one id —
# ModelExport leaves those unresolved too).
_fk_display_fields_cache: dict = {}


def _get_fk_display_fields(model) -> list:
    """Return cached ``[(field_name, remote_model), …]`` for a model's
    single-valued foreign keys (FK / OneToOne). Best-effort — an unresolvable
    model yields an empty list rather than raising."""
    cached = _fk_display_fields_cache.get(model)
    if cached is not None:
        return cached
    fields = []
    try:
        # Lazy import: avoids a settings-time circular import between the
        # serializer layer and process_admin.models (which pulls in core models).
        from lex.process_admin.models.utils import get_relation_fields
        for field in get_relation_fields(model):
            if getattr(field, "many_to_many", False):
                continue
            remote_model = getattr(getattr(field, "remote_field", None), "model", None)
            name = getattr(field, "name", None)
            if remote_model is not None and isinstance(name, str) and name:
                fields.append((name, remote_model))
    except Exception:
        fields = []
    _fk_display_fields_cache[model] = fields
    return fields


def _fk_display_key(field_name: str) -> str:
    """Companion key carrying the resolved display name for a FK column."""
    return f"{field_name}__{SHORT_DESCR_NAME}"


# --- NEW FILTERING LIST SERIALIZER ---
class FilteredListSerializer(serializers.ListSerializer):
    """
    A custom ListSerializer that filters out items that, after serialization,
    result in an empty dictionary.
    """

    def to_representation(self, data):
        iterable = data.all() if isinstance(data, models.Manager) else data
        child = self.child
        # Suppress the child's per-instance FK name resolution while building
        # the list — we resolve names in a single batched query per FK below
        # (one query per FK field, not one per row) to stay N-safe.
        prev_skip = getattr(child, "_skip_fk_display_names", False)
        child._skip_fk_display_names = True
        try:
            representations = [
                r for r in (child.to_representation(item) for item in iterable) if r
            ]
        finally:
            child._skip_fk_display_names = prev_skip
        self._batch_add_fk_display_names(representations)
        return representations

    def _batch_add_fk_display_names(self, representations: list) -> None:
        """Add ``<fk>__short_description`` to every row, resolving each FK's
        display names in ONE ``pk__in`` query (mirrors
        ``ModelExport._apply_foreign_key_display_names``). Best-effort: on any
        failure the raw ids are left in place rather than breaking the response.
        The key is emitted whenever the raw FK column is present (``None`` when
        the FK is null) so the list row shape stays stable row-to-row."""
        if not representations:
            return
        try:
            model = getattr(getattr(self.child, "Meta", None), "model", None)
            if model is None:
                return
            for field_name, remote_model in _get_fk_display_fields(model):
                display_key = _fk_display_key(field_name)
                # Collect only the pks actually present on this page.
                referenced_pks = set()
                column_present = False
                for rep in representations:
                    if field_name not in rep:
                        continue
                    column_present = True
                    val = rep.get(field_name)
                    if val is not None and not isinstance(val, (list, tuple, set, dict)):
                        referenced_pks.add(val)
                if not column_present:
                    continue

                names = _resolve_fk_names(remote_model, referenced_pks, self.child.context.get("request"),
                                          _fk_target(model, field_name))
                for rep in representations:
                    if field_name not in rep:
                        continue
                    val = rep.get(field_name)
                    if val is None or isinstance(val, (list, tuple, set, dict)):
                        rep[display_key] = None
                    else:
                        rep[display_key] = names.get(val, names.get(str(val)))
        except Exception:
            pass


def _resolve_fk_names(remote_model, referenced_keys, request=None, by: str = "pk") -> dict:
    """Build ``{key: str(obj), str(key): str(obj)}`` for the referenced keys with a
    single query (mirrors ModelExport). ``by`` is the column the foreign key
    points at. Falls back to a bounded scan only if the keys are of
    mixed/incoercible types.

    With ``request``, a record the caller may not read has no name here
    (LEX_SEC_NOT_FOUND): its text may hold what they may not see."""
    from lex.api.security import names_any_record
    from lex.api.views.model_entries.filter_backends import apply_read_restriction
    from lex.core.security_flags import strict

    judged = request is not None and strict("NOT_FOUND") and not names_any_record(request, remote_model)
    names: dict = {}
    if not referenced_keys:
        return names

    def add(queryset) -> None:
        if judged:
            queryset = apply_read_restriction(queryset, request)
        for item in queryset.iterator(chunk_size=2000):
            key = getattr(item, by)
            names[key] = names[str(key)] = str(item)

    try:
        add(remote_model.objects.filter(**{f"{by}__in": referenced_keys}))
    except (TypeError, ValueError):
        add(remote_model.objects.all())
    return names


def _fk_target(model, field_name: str) -> str:
    """The column of the related model a foreign key's values are taken from."""
    return model._meta.get_field(field_name).target_field.attname


class LexClearableFileField(serializers.FileField):
    """FileField that accepts an empty string as an explicit "clear" marker.

    Multipart updates have no way to express file removal otherwise: omitting
    the key means "keep the current file" (DRF semantics), and DRF's stock
    FileField rejects ``""`` as "not a file". An empty string maps to Django's
    empty value for FileField storage, clearing the reference regardless of
    the column's null-ability. Clearing a required (``blank=False``) file is
    rejected the same way omitting it on create would be.

    Note: without ``allow_blank`` DRF's ``Field.get_value`` rewrites ``""``
    from HTML/multipart input into "field omitted" (or ``None`` when
    ``allow_null=True``) before validation ever runs, so the clear marker
    would silently degrade to keep-semantics. ``allow_blank = True`` makes
    ``get_value`` pass the empty string through to ``to_internal_value``.
    """

    # Let '' survive DRF's HTML-input empty-value rewriting (see docstring).
    allow_blank = True

    def to_internal_value(self, data):
        if data == "" or data is None:
            if self.required:
                self.fail("required")
            return ""
        # A file too large for one request body arrives in pieces first and
        # is referred to here by its upload token (see ChunkedUpload.py).
        from lex.api.views.file_operations.ChunkedUpload import (
            ChunkedUploadError,
            is_upload_token,
            resolve_upload_token,
        )

        if is_upload_token(data):
            request = self.context.get("request")
            if request is None:
                raise serializers.ValidationError("A chunked upload needs a request context.")
            try:
                data = resolve_upload_token(data, request)
            except ChunkedUploadError as exc:
                raise serializers.ValidationError(str(exc)) from exc
        return super().to_internal_value(data)


class LexClearableImageField(LexClearableFileField, serializers.ImageField):
    """Image variant of :class:`LexClearableFileField` (same clear semantics)."""


# --- UPDATED PERMISSION-AWARE BASE SERIALIZER ---
class LexSerializer(serializers.ModelSerializer):
    """
    A custom ModelSerializer that controls field visibility and adds a
    `scopes` field to the output for each record.
    """
    # Define a new field to hold the scopes for each record.
    lex_reserved_scopes = serializers.SerializerMethodField()

    # Map model file fields (and subclasses like PDFField / XLSXField — DRF's
    # ClassLookupDict walks the MRO) to the clearable variants so multipart
    # updates can remove a stored file by sending an empty value.
    serializer_field_mapping = {
        **serializers.ModelSerializer.serializer_field_mapping,
        models.FileField: LexClearableFileField,
        models.ImageField: LexClearableImageField,
    }

    def to_internal_value(self, data):
        """The values, refusing a new link to a record the caller may not read (LEX_SEC_NOT_FOUND).

        The answer is the one for a record that does not exist. A link that is already there may stay.
        """
        from lex.core.security_flags import strict

        request = self.context.get("request")
        if request is None or not strict("NOT_FOUND") or not isinstance(data, Mapping):
            return super().to_internal_value(data)
        errors, values = {}, None
        try:
            values = super().to_internal_value(data)
        except serializers.ValidationError as exc:
            if not isinstance(exc.detail, dict):
                raise
            errors = dict(exc.detail)
        for field in self._writable_fields:
            if field.field_name not in errors:
                hidden = self._hidden_links(request, field, data, values)
                if hidden:
                    errors[field.field_name] = hidden
        if errors:
            # In the order of the fields, so that nothing tells the two kinds apart.
            order = {name: place for place, name in enumerate(self.fields)}
            raise serializers.ValidationError(dict(sorted(errors.items(), key=lambda one: order.get(one[0], -1))))
        return values

    def _hidden_links(self, request, field, data, values) -> list:
        """The message for the first record that ``field`` would newly point at and the caller may not read."""
        from lex.api.security import is_readable, names_any_record

        many = isinstance(field, serializers.ManyRelatedField)
        relation = field.child_relation if many else field
        if not isinstance(relation, (serializers.PrimaryKeyRelatedField, serializers.SlugRelatedField)):
            return self._hidden_key(request, field, values)
        if values is None:
            try:
                linked = field.run_validation(field.get_value(data))
            except (serializers.ValidationError, serializers.SkipField):
                return []
        else:
            linked = values.get(field.source)
        linked = [one for one in (linked if many else [linked]) or [] if isinstance(one, Model)]
        if not linked:
            return []
        stored = set()
        if isinstance(self.instance, Model) and self.instance.pk is not None:
            current = getattr(self.instance, field.source, None)
            stored = set(current.values_list("pk", flat=True)) if many else {getattr(current, "pk", None)}
        for one in linked:
            if one.pk not in stored and not names_any_record(request, type(one)) and not is_readable(request, one):
                value = relation.to_representation(one)
                message = relation.error_messages["does_not_exist"].format(
                    pk_value=value, value=value, slug_name=getattr(relation, "slug_field", "pk"))
                return [ErrorDetail(message, code="does_not_exist")]
        return []

    def _hidden_key(self, request, field, values) -> list:
        """:meth:`_hidden_links` for a plain field that writes a related record's key: ``boss_id``, ``boss.id``."""
        from lex.api.security import is_readable, names_any_record

        model, key, current, steps = getattr(self.Meta, "model", None), values, self.instance, field.source.split(".")
        if not values or model is None:
            return []
        link = None
        for place, step in enumerate(steps, start=1):
            behind = field_behind(model, step)
            found = model._meta.get_field(behind) if behind else None
            key = key.get(step) if isinstance(key, dict) else None
            current = getattr(current, step, None) if isinstance(current, Model) else None
            if place == len(steps):
                if isinstance(found, ForeignKey) and step == found.attname:
                    link = found
                elif link is None or behind != model._meta.pk.name:
                    return []
            elif not isinstance(found, ForeignKey):
                return []
            else:
                link, model = found, found.related_model
        model = link.related_model
        target = link.target_field.attname if step == link.attname else model._meta.pk.attname
        if key is None or isinstance(key, Model) or key == current or names_any_record(request, model):
            return []
        linked = model._base_manager.filter(**{target: key}).first()
        if linked is not None and is_readable(request, linked):
            return []
        message = serializers.PrimaryKeyRelatedField.default_error_messages["does_not_exist"].format(pk_value=key)
        return [ErrorDetail(message, code="does_not_exist")]

    # ------------------------------------------------------------------
    # Per-serializer caches (populated once, reused across all records)
    # ------------------------------------------------------------------
    _base_user_context = None  # Cached UserContext without keycloak scopes
    _read_context_is_api_key = None  # Cached: does the request carry an API key context?
    _meta_fields_cache: dict = {}  # { model_class: set_of_field_names }
    _concrete_field_map_cache: dict = {}  # { model_class: { field_name: field } }

    def _get_base_user_context(self, request):
        """Get or create a base UserContext cached on this serializer instance."""
        if self._base_user_context is None:
            # Serializers given one ``context`` answer one request: the user's groups are read once for all of them.
            kept = self.context.get("_lex_base_user_context")
            if kept is None or kept[0] is not request:
                kept = (request, UserContext.from_request_base(request))
                self.context["_lex_base_user_context"] = kept
            self._base_user_context = kept[1]
        return self._base_user_context

    def _get_user_context(self, request, target_instance, original_instance=None):
        """Create an instance-specific UserContext from the cached base.

        Args:
            request: The Django request.
            target_instance: The unwrapped LexModel instance.
            original_instance: The pre-unwrap instance (e.g. HistoricalQuarter)
                so keycloak scopes registered under either resource name are matched.
        """
        base = self._get_base_user_context(request)
        return base.with_instance(request, target_instance, original_instance=original_instance)

    def _get_can_read_context(self, request, target_instance, original_instance=None):
        """The context ``LexModel.can_read`` would build (``UserContext.from_request``),
        from the cached base: an API-key context as is — it carries the key's
        scopes and does not depend on the record — any other with the record's
        keycloak scopes."""
        base = self._get_base_user_context(request)
        if self._read_context_is_api_key is None:
            self._read_context_is_api_key = UserContext._api_key_context(request) is not None
        if self._read_context_is_api_key:
            return base
        return base.with_instance(request, target_instance, original_instance=original_instance)

    @classmethod
    def _get_cached_field_names(cls, model_class) -> set:
        """Return cached set of field names for a model class."""
        fields = cls._meta_fields_cache.get(model_class)
        if fields is None:
            fields = {
                f.name
                for f in model_class._meta.get_fields()
                if not (f.auto_created and not f.concrete)
            }
            cls._meta_fields_cache[model_class] = fields
        return fields

    @classmethod
    def _get_cached_concrete_field_map(cls, model_class) -> dict:
        field_map = cls._concrete_field_map_cache.get(model_class)
        if field_map is None:
            field_map = {f.name: f for f in model_class._meta.concrete_fields}
            cls._concrete_field_map_cache[model_class] = field_map
        return field_map

    @staticmethod
    def _normalize_field_names(fields) -> set[str]:
        """
        Normalize field collections returned by legacy/new permission APIs.
        """
        if fields is None:
            return set()
        if isinstance(fields, str):
            return {fields}
        if isinstance(fields, (set, frozenset, list, tuple)):
            return {f for f in fields if isinstance(f, str)}
        return set()

    @classmethod
    def get_list_ui_options(cls) -> dict:
        """
        Expose serializer-level frontend list options via ``Meta``.

        ``columns`` carries the per-column display defaults a project declares
        in ``Meta.lex_column_options`` -- the developer layer of the three that
        decide how a table looks (the user's own Settings panel and a saved
        view are the other two). See
        ``lex.api.serializers.list_ui_columns`` for the options and why
        an invalid one is dropped rather than raised.
        """
        meta = getattr(cls, "Meta", None)
        return {
            "hide_actions_column": bool(getattr(meta, "hide_actions_column", False)),
            "columns": build_column_options(meta),
        }

    # ------------------------------------------------------------------
    # Helper: unwrap history/meta wrappers to get the real model instance
    # ------------------------------------------------------------------
    @staticmethod
    def _unwrap_instance(instance):
        """The record a History / MetaHistory row describes, made from the row's own values.

        A version is judged by what it says itself: never by the row it points to, which may have been corrected or
        deleted since. An instance that is no such row is returned as it is. A row the record cannot be made from
        raises: the caller withholds it.
        """
        root = _resolve_history_source_model(type(instance))
        if root is None:
            return instance
        # As Django makes a record it read: every value by position, none new.
        fields = root._meta.concrete_fields
        left_out = _left_out_values(root, instance, [f for f in fields if not hasattr(instance, f.attname)])
        target = root.from_db(instance._state.db, [field.attname for field in fields], [
            left_out[field.attname] if field.attname in left_out else getattr(instance, field.attname)
            for field in fields
        ])
        # Every version has the record's key: a decision remembered for one must not answer for the others.
        target._lex_version_row = instance
        return target

    # ------------------------------------------------------------------
    # Latest calculation run — read through method_name, see _calculation_run_fields
    # ------------------------------------------------------------------
    def _lex_latest_calculation_id(self, instance):
        """The newest run started from this row, when the list resolved it."""
        return getattr(instance, "_lex_calculation_id", None)

    def _lex_has_latest_calculation_log(self, instance):
        """Whether that run exists. Unannotated rows answer False, never a query."""
        return bool(getattr(instance, "_has_calculation_log", False))

    def _lex_calculation_closed_reason(self, instance):
        """Why this record can't be calculated again, or None while it can."""
        return calculation_closed_reason(instance)

    # ------------------------------------------------------------------
    # Scopes computation
    # ------------------------------------------------------------------
    def get_lex_reserved_scopes(self, instance):
        """
        Compute per-record scopes using the new permission system.

        History rows (``Historical*``) tell a non-superuser ``edit: []`` and
        ``delete: false``: only superusers may write to history tables
        (``LEX_SEC_HISTORY_WRITE``), and the frontend hides the controls it
        reads from here.
        """
        request = self.context.get('request')
        if not request:
            return {}

        scopes = self._compute_lex_reserved_scopes(request, instance)
        if not instance.__class__.__name__.startswith('MetaHistorical') and self._history_write_closed(request, instance):
            export = scopes.get("export", True) if isinstance(scopes, dict) else True
            return {"edit": [], "delete": False, "export": bool(export)}
        return scopes

    @staticmethod
    def _history_write_closed(request, instance) -> bool:
        from lex.api.security import is_history_model
        from lex.core.security_flags import is_superuser, strict

        return strict("HISTORY_WRITE") and is_history_model(type(instance)) and not is_superuser(request)

    def _compute_lex_reserved_scopes(self, request, instance):
        """The scopes from the record's permission methods (before the history-write rule)."""
        try:
            if instance.__class__.__name__.startswith('MetaHistorical'):
                return {
                    "edit": [],
                    "delete": False,
                    "export": False,
                }

            caps = _get_capabilities(type(instance))

            # Resolve the underlying model instance for permission checks.
            # Keep a reference to the original instance so that keycloak
            # scopes registered under the historical resource name
            # (e.g. "core.HistoricalQuarter") are still matched after
            # unwrapping to the main model ("core.Quarter").
            original_instance = instance
            if not caps['has_permission_edit']:
                target_instance = self._unwrap_instance(instance)
                target_caps = _get_capabilities(type(target_instance))

                if not target_caps['has_permission_edit'] and not target_caps['has_can_edit']:
                    return {}
            else:
                target_instance = instance
                target_caps = caps

            # Create user context (reuses cached base)
            user_context = self._get_user_context(
                request, target_instance,
                original_instance=original_instance if original_instance is not target_instance else None,
            )

            # Get all field names (cached per model class)
            all_fields = self._get_cached_field_names(type(target_instance))

            # Get permissions
            if target_caps['has_permission_edit']:
                edit_result = target_instance.permission_edit(user_context)
                if hasattr(edit_result, "get_fields"):
                    edit_fields = self._normalize_field_names(edit_result.get_fields(all_fields))
                elif edit_result:
                    edit_fields = set(all_fields)
                else:
                    edit_fields = set()
            elif target_caps['has_can_edit']:
                raw_edit_fields = target_instance.can_edit(request)
                if raw_edit_fields is True:
                    edit_fields = set(all_fields)
                elif raw_edit_fields is False:
                    edit_fields = set()
                else:
                    edit_fields = self._normalize_field_names(raw_edit_fields)
            else:
                edit_fields = set()

            if target_caps['has_permission_delete']:
                delete_allowed = target_instance.permission_delete(user_context)
            elif target_caps['has_can_delete']:
                delete_allowed = target_instance.can_delete(request)
            else:
                delete_allowed = True

            if target_caps['has_permission_export']:
                export_result = target_instance.permission_export(user_context)
                export_allowed = export_result.allowed if hasattr(export_result, 'allowed') else bool(export_result)
            elif target_caps['has_can_export']:
                export_allowed = bool(target_instance.can_export(request))
            else:
                export_allowed = True

            # Remove internal LexModel fields and id
            lexmodel_fields = _get_lexmodel_fields()
            edit_fields -= (lexmodel_fields | {'id'})

            # A closed calculation record can't be calculated again: leaving
            # is_calculated out is what greys its Calculate button.
            if 'is_calculated' in edit_fields and calculation_closed_reason(target_instance):
                edit_fields.discard('is_calculated')

            # History records: make valid_from/valid_to editable
            if hasattr(instance, 'history_type') or hasattr(instance, 'history_id'):
                for f in ('valid_from', 'valid_to'):
                    if hasattr(instance, f):
                        edit_fields.add(f)

            return {
                "edit": sorted(edit_fields),
                "delete": bool(delete_allowed),
                "export": bool(export_allowed),
            }
        except Exception:
            return {}

    # ------------------------------------------------------------------
    # Shadow instance / audit-log helpers
    # ------------------------------------------------------------------
    @classmethod
    def _build_shadow_instance(cls, model_class: type[Model], payload: dict) -> Model | None:
        try:
            field_map = cls._get_cached_concrete_field_map(model_class)
            init_kwargs = {}
            for key, val in (payload or {}).items():
                if key in field_map:
                    field = field_map[key]
                    parsed_val = cls._parse_value_for_field(field, val)
                    if isinstance(field, ForeignKey) and not key.endswith('_id'):
                        init_kwargs[f"{key}_id"] = parsed_val
                    else:
                        init_kwargs[key] = parsed_val
            pk_name = model_class._meta.pk.name
            if pk_name in payload:
                init_kwargs[pk_name] = payload[pk_name]
            return model_class(**init_kwargs)
        except Exception:
            return None

    @classmethod
    def _get_audit_log_related_permission_cache(cls, request) -> dict:
        if request is None:
            return {}

        cache = getattr(request, "_audit_log_related_permission_cache", None)
        if cache is None:
            cache = {}
            setattr(request, "_audit_log_related_permission_cache", cache)
        return cache

    @classmethod
    def _can_read_related_payload_reference(
            cls,
            request,
            related_model,
            value,
            base_user_context=None,
    ) -> bool:
        if not isinstance(value, dict):
            return True

        related_id = value.get("id")
        if related_id is None:
            return True

        if request is not None:
            fast_path_result = can_read_with_default_permission_scope(request, related_model, value)
            if fast_path_result is not None:
                return fast_path_result

        cache_key = (related_model, str(related_id))
        cache = cls._get_audit_log_related_permission_cache(request)
        if cache_key in cache:
            return cache[cache_key]

        from lex.api.security import can_read_shows

        allowed = True
        try:
            related_obj = related_model.objects.get(pk=related_id)
        except Exception:
            # The related record is gone (or the id is malformed): nothing to judge.
            cache[cache_key] = True
            return True
        try:
            if hasattr(related_obj, "permission_read"):
                if base_user_context is not None:
                    user_context = base_user_context.with_instance(request, related_obj)
                else:
                    user_context = UserContext.from_request(request, related_obj)
                result = related_obj.permission_read(user_context)
                allowed = result.allowed if hasattr(result, "allowed") else bool(result)
                allowed = allowed and (not _strict_read_surfaces() or can_read_shows(request, related_obj))
            elif hasattr(related_obj, "can_read"):
                readable_fields = related_obj.can_read(request)
                if isinstance(readable_fields, (set, list, tuple)):
                    allowed = len(readable_fields) > 0
                else:
                    allowed = bool(readable_fields)
        except Exception as exc:
            if _auth_outage(exc):
                raise
            if _fail_closed():
                logger.exception(
                    "permission_read of %s raised on an audit-log payload reference; reference withheld",
                    related_model.__name__,
                )
                allowed = False
            else:
                allowed = True

        cache[cache_key] = allowed
        return allowed

    @classmethod
    def _filter_foreign_key_relations(
            cls,
            request,
            model_class,
            payload: dict,
            base_user_context=None,
    ) -> dict:
        """
        Filter foreign key relationships in payload based on individual permissions.

        Args:
            request: Django request object
            model_class: The main model class
            payload: The audit log payload dictionary

        Returns:
            Filtered payload with unauthorized foreign key relations removed
        """
        if not payload:
            return payload

        filtered_payload = payload.copy()

        # Get field map for the model
        field_map = cls._get_cached_concrete_field_map(model_class)

        for field_name, field_value in payload.items():
            if field_name in field_map:
                field = field_map[field_name]

                # Check if this is a foreign key field with dictionary representation
                if isinstance(field, ForeignKey) and isinstance(field_value, dict):
                    related_model = field.related_model
                    if not cls._can_read_related_payload_reference(
                            request,
                            related_model,
                            field_value,
                            base_user_context=base_user_context,
                    ):
                        filtered_payload.pop(field_name, None)
                        continue

        return filtered_payload

    @classmethod
    def _get_audit_log_payload_visible_fields(
            cls,
            request,
            model_class,
            payload,
            base_user_context=None,
            stored=None,
    ) -> set[str] | None:
        """The payload fields to show; ``stored`` is the record when the payload holds a part of it only."""
        if request is not None:
            fast_path_result = can_read_with_default_permission_scope(request, model_class, payload)
            if fast_path_result is not None:
                if not fast_path_result:
                    return set()
                return set(cls._get_cached_field_names(model_class))

        shadow = stored or cls._build_shadow_instance(model_class, payload)
        if shadow is None:
            return None

        if hasattr(shadow, "permission_read"):
            if base_user_context is not None:
                user_context = base_user_context.with_instance(request, shadow)
            else:
                user_context = UserContext.from_request(request, shadow)
            result = shadow.permission_read(user_context)
            if hasattr(result, "allowed") and not result.allowed:
                return set()

            all_fields = cls._get_cached_field_names(type(shadow))
            if hasattr(result, "get_fields"):
                visible = cls._normalize_field_names(result.get_fields(all_fields))
                if hasattr(shadow, "can_read") and not _keeps_lex_model_can_read(shadow) and _strict_read_surfaces():
                    shown = shadow.can_read(request)  # one that raises withholds the payload, see the caller
                    visible &= visible if shown is True else cls._normalize_field_names(shown or None)
                return visible
            if result:
                return set(all_fields)
            return set()

        if hasattr(shadow, "can_read"):
            raw_visible_fields = shadow.can_read(request)
            if raw_visible_fields is True:
                return set(cls._get_cached_field_names(type(shadow)))
            if raw_visible_fields is False:
                return set()
            return cls._normalize_field_names(raw_visible_fields)

        return None

    @staticmethod
    def _resolve_target_model(audit_log) -> type[Model] | None:
        # Prefer content_type if present
        content_type_id = getattr(audit_log, "content_type_id", None)
        if content_type_id:
            try:
                state = getattr(audit_log, "_state", None)
                ct = getattr(state, "fields_cache", {}).get("content_type") or safe_get_content_type(
                    content_type_id=content_type_id, using=getattr(state, "db", None))
                return ct.model_class()
            except Exception:
                pass
        # Fallback: O(1) lookup from cached dict
        resource = getattr(audit_log, "resource", None)
        if resource:
            return _get_model_lookup().get(resource.lower())
        return None

    @staticmethod
    def _parse_value_for_field(field, value):
        if value is None:
            return None

        # Handle foreign key relationships stored as dictionaries
        if isinstance(field, ForeignKey) and isinstance(value, dict):
            if 'id' in value:
                return value['id']
            return None

        try:
            if isinstance(field, DateTimeField):
                return datetime.fromisoformat(value)
            if isinstance(field, DateField):
                return date.fromisoformat(value)
            if isinstance(field, TimeField):
                return time.fromisoformat(value)
        except Exception:
            return None
        return value

    # System fields always allowed through visibility filtering
    _SYSTEM_FIELDS = frozenset({
        'history_id', 'history_date', 'history_type', 'history_user', 'history_change_reason',
        'valid_from', 'valid_to',
        'calculation_record', 'lex_reserved_scopes', 'id', 'id_field', SHORT_DESCR_NAME,
        # Without these two, to_representation's visibility filter strips the
        # run fields silently and the log button never appears.
        CALCULATION_ID_NAME, HAS_CALCULATION_LOG_NAME,
    })

    def _resolve_permission_target(self, instance):
        """The instance permission checks should run against, and its capability flags.

        Unwraps a History / MetaHistory wrapper when the wrapper class itself
        declares neither ``can_read`` nor ``permission_read`` (i.e. it isn't a
        LexModel), so permission checks always run against a real LexModel.
        """
        caps = _get_capabilities(type(instance))
        if not caps['has_can_read'] and not caps['has_permission_read']:
            target_instance = self._unwrap_instance(instance)
            target_caps = _get_capabilities(type(target_instance))
        else:
            target_instance = instance
            target_caps = caps
        return target_instance, target_caps

    def _resolve_target_and_visible_fields(self, instance, request):
        """Resolve the instance to check permissions against, and which
        model field names ``request`` may read on it.

        The one copy of the per-record read decision: ``to_representation``
        (every serialized row) and ``readable_field_names`` (``FilterValues``'
        per-row count) both call it, so a value list counts exactly the field
        values the grid shows. An empty set means the record is withheld.

        0. A ``permission_read`` result the read filter already computed for
           this request and record is reused when ``can_read`` is LexModel's
           own (BUG-011).
        1. Else ``can_read``. LexModel's own is ``permission_read`` +
           ``get_fields``, computed from this serializer's cached base context
           (``_get_can_read_context``, which keeps an API key's own scopes),
           so a scan over many rows queries the user's groups once. An
           override is called as is: ``False`` -> withheld, ``True`` -> all
           fields, else the names it returns.
        2. Else ``permission_read``: not ``allowed`` -> withheld; else
           ``get_fields`` (a bare truthy / falsy result -> all / none).
        3. Else all fields.

        A hook that raises withholds the record when ``LEX_SEC_FAIL_CLOSED``
        is on (the default) and propagates when it is off.
        """
        try:
            target_instance, target_caps = self._resolve_permission_target(instance)
        except Exception as exc:
            if _auth_outage(exc) or not _fail_closed():
                raise
            logger.exception("%s cannot be made from the values of %s %s; row withheld",
                             getattr(_resolve_history_source_model(type(instance)), "__name__", "The record"),
                             type(instance).__name__, instance.pk)
            return instance, set()

        visible_fields = None

        # 0. Already decided for this request (the list filter asked first; BUG-011)
        #
        # ``has_can_read`` is asked FIRST, and that order is the fix (LEX-1555):
        # ``type(...).can_read`` on a model that declares none raises
        # ``AttributeError``, and this branch runs before the two below that do
        # guard themselves. Not every model served through ``model_entries`` is a
        # ``LexModel`` — ``CalculationLog`` is a plain ``django.db.models.Model`` —
        # so every read of the calculation-log table, by id, by ids and through
        # the grid, answered 500 and the frontend's log tree, its Details tab and
        # the table page all broke at once.
        remembered = None
        if (
            request is not None
            and target_caps['has_can_read']
            and _keeps_lex_model_can_read(target_instance)
        ):
            from lex.api.security import recalled

            remembered = recalled(request, "read", target_instance)
        if remembered is not None:
            if not remembered.allowed:
                return target_instance, set()
            visible_fields = self._normalize_field_names(
                remembered.get_fields(self._get_cached_field_names(type(target_instance)))
            )

        # 1. Try Legacy 'can_read'
        elif target_caps['has_can_read']:
            try:
                if request is not None and _keeps_lex_model_can_read(target_instance):
                    # LexModel.can_read is permission_read with a context built from
                    # the request; build it from this serializer's cached base
                    # instead of querying the user's groups once per row (BUG-011).
                    result = target_instance.permission_read(self._get_can_read_context(request, target_instance))
                    raw_visible_fields = result.get_fields(target_instance._get_all_field_names())
                else:
                    raw_visible_fields = target_instance.can_read(request)
            except Exception as exc:
                if _auth_outage(exc):
                    raise
                if _fail_closed():
                    logger.exception("can_read raised for %s; record withheld", type(target_instance).__name__)
                    return target_instance, set()
                raise
            if raw_visible_fields is False:
                return target_instance, set()
            if raw_visible_fields is True:
                visible_fields = self._get_cached_field_names(type(target_instance))
            else:
                visible_fields = self._normalize_field_names(raw_visible_fields)

        # 2. Try New System 'permission_read'
        elif target_caps['has_permission_read']:
            user_context = self._get_user_context(request, target_instance)
            try:
                result = target_instance.permission_read(user_context)
            except Exception as exc:
                if _auth_outage(exc):
                    raise
                if _fail_closed():
                    logger.exception("permission_read raised for %s; record withheld", type(target_instance).__name__)
                    return target_instance, set()
                raise
            if hasattr(result, "allowed") and not result.allowed:
                return target_instance, set()  # Hide entirely

            all_fields = self._get_cached_field_names(type(target_instance))
            if hasattr(result, "get_fields"):
                visible_fields = self._normalize_field_names(result.get_fields(all_fields))
            elif result:
                visible_fields = set(all_fields)
            else:
                visible_fields = set()

        # 3. Fallback: All fields
        if visible_fields is None:
            visible_fields = self._get_cached_field_names(type(instance))
        else:
            visible_fields = self._normalize_field_names(visible_fields)

        return target_instance, visible_fields

    def readable_field_names(self, instance, request) -> set:
        """Which model field names ``request`` may read on ``instance``.

        See ``_resolve_target_and_visible_fields`` for the full decision;
        this is the half of it most callers (``FilterValues``) need. Call it
        on one serializer instance for a whole scan: the base user context is
        cached on the instance, not rebuilt per row.
        """
        _, visible_fields = self._resolve_target_and_visible_fields(instance, request)
        return visible_fields

    def run_validation(self, data=serializers.empty):
        """An update keeps the record's key, whoever writes and whatever the project's own validation makes of it.

        A whole form (PUT) also keeps the fields that the answer left out by the caller's rights.
        """
        from lex.api.security import key_denial, keep_key

        updated = self.instance if self.parent is None and isinstance(self.instance, Model) else None
        if updated is None or updated._state.adding or not isinstance(data, Mapping):
            return super().run_validation(data)
        denial = key_denial(updated, data, self)
        if denial is not None:
            raise serializers.ValidationError(denial.data)
        refused = self.refused_related(updated, data, self.partial)
        if refused:
            raise serializers.ValidationError(refused)
        kept = [] if self.partial else self._kept_fields(updated, data)
        for field in kept:
            field.read_only = True  # neither asked for, nor given its default, nor written
        try:
            values = super().run_validation(data)
        finally:
            for field in kept:
                field.read_only = False
        keep_key(updated, values)
        return values

    def refused_related(self, instance, data, partial: bool) -> dict:
        """``{name: [message]}`` of the related fields that can't be saved, as the caller is not shown all of them.

        They are those that the project's own code writes: it might take what the caller could not send for removed or
        emptied. A form (PUT) without such a field is refused as well, if an ``update`` of its own gets it (LEX_SEC_NOT_FOUND).
        """
        from lex.api.security import is_sent
        from lex.core.security_flags import strict

        request, refused, seen = self.context.get("request"), {}, None
        if request is None or not strict("NOT_FOUND"):
            return refused
        for name, field in self.fields.items():
            if field.read_only or field.write_only or not isinstance(
                    field, (serializers.RelatedField, ManyRelatedField, serializers.BaseSerializer)):
                continue
            sent = is_sent(name, field, data)
            if not (written_by_project(field) if sent else not partial and own_code_writes(field)):
                continue
            hidden = hides(field, instance)
            # A field that the record itself hides under its own name can't have been asked for (`_kept_fields`).
            if not hidden and (isinstance(field, serializers.BaseSerializer) if sent else name in self._renamed):
                seen = seen or self._resolve_target_and_visible_fields(instance, request)
                hidden = self._hidden_field(name, instance, seen, request)
            if hidden:
                refused[name] = ["Part of this field isn't shown to you, so it can't be saved here."]
        return refused

    def _hidden_field(self, name: str, instance, seen, request) -> bool:
        """Whether the answer leaves out the field ``name`` by the rule of ``instance``, whose visible fields are ``seen``."""
        target, visible = seen
        source = self._renamed.get(name)
        if source is not None:
            return not self.source_shown(instance, source, visible, request, target)
        return (name in self._get_cached_field_names(type(target)) and name not in visible
                and name not in self._SYSTEM_FIELDS)

    def _kept_fields(self, instance, data) -> list:
        """The fields that are missing in a whole form because the answer left them out by the caller's rights."""
        from lex.api.security import is_sent

        request = self.context.get("request")
        if request is None:
            return []
        seen = self._resolve_target_and_visible_fields(instance, request)
        return [field for name, field in self.fields.items()
                if not field.read_only and not field.write_only and not is_sent(name, field, data)
                and (left_out(field, instance) or self._hidden_field(name, instance, seen, request))]

    @cached_property
    def fields(self):
        fields = super().fields
        judge_related(self, self, fields)
        return fields

    @cached_property
    def _renamed(self) -> dict:
        """``{name: source}`` of the fields that stand for a model field of another name, or for a related record's."""
        return {name: source for name, field in self.fields.items() if (source := source_of(name, field))}

    def source_shown(self, instance, source: str, visible: set, request, target=None) -> bool:
        """Whether a field that reads ``source`` may be shown to a caller who sees the fields ``visible`` of ``instance``.

        A path into a related record follows that record's own rule, as in an export; its key is the value of the
        foreign key itself. What the project's own code works out is shown (:mod:`lex.api.utils.field_sources`).
        """
        target = instance if target is None else target
        name = field_behind(type(target), source)
        if name is not None and name not in self._SYSTEM_FIELDS and not self._names_shown(request, target, name, visible):
            return False
        step, _, rest = source.partition(".")
        if not rest:
            return True
        try:
            record = getattr(instance, step, None)
        except ObjectDoesNotExist:
            return True
        return self.shown_from(request, record, rest)

    def shown_from(self, request, record, path: str) -> bool:
        """Whether ``path`` may be shown of ``record``, which was reached from another one."""
        from lex.api.utils.export_columns import given_out

        steps = path.split(".")
        for place, step in enumerate(steps, start=1):
            if not isinstance(record, Model):
                return True  # no record: nothing of one is shown
            behind = field_behind(type(record), step)
            if place == len(steps) and behind == record._meta.pk.name:
                return True
            shown = self.fields_of_related(request, record)
            if shown is not None and behind is not None:
                if not self._names_shown(request, record, behind, shown):
                    return False
            elif shown is not None:
                if not shown or step != "__str__" and step not in given_out(type(record))[2] and (
                        not {field.name for field in record._meta.concrete_fields} <= shown):
                    return False  # worked out from the record, maybe from a field it hides
            if place < len(steps):
                try:
                    record = getattr(record, step, None)
                except ObjectDoesNotExist:
                    return True
        return True

    @staticmethod
    def _names_shown(request, record, name: str, visible: set) -> bool:
        """Whether the field ``name`` is among the ``visible`` ones, which name no many-to-many field."""
        from lex.api.security import read_result

        if name in visible or name == record._meta.pk.name:
            return True
        many = bool(visible) and request is not None and record._meta.get_field(name).many_to_many
        return many and name in read_result(request, record).get_fields({name})

    def fields_of_related(self, request, record) -> set | None:
        """The fields the caller sees on a record reached from another one; ``None`` for all. Judged once."""
        from lex.api.security import children_readable, names_any_record
        from lex.core.security_flags import strict

        if request is None or not strict("NOT_FOUND"):
            return None
        kept, model = self.context.setdefault("_lex_related_fields", {}), type(record)
        if model not in kept:
            kept[model] = names_any_record(request, model)
        if kept[model]:
            return None
        key = (model, record.pk)
        if key not in kept:
            kept[key] = self.readable_field_names(record, request) if children_readable(request, record) else set()
        return kept[key]

    def to_representation(self, instance):
        request = self.context.get('request')

        target_instance, visible_fields = self._resolve_target_and_visible_fields(instance, request)

        if not visible_fields:
            return {}

        representation = super().to_representation(instance)

        # Filter non-AuditLog outputs by visible fields
        model_field_names = self._get_cached_field_names(type(target_instance))
        serializer_only_fields = set(self.fields.keys()) - model_field_names
        allowed_non_model_fields = self._SYSTEM_FIELDS | serializer_only_fields

        for field_name in list(representation.keys()):
            source = self._renamed.get(field_name)
            if source is not None and not self.source_shown(instance, source, visible_fields, request, target_instance):
                representation.pop(field_name, None)
            elif field_name not in visible_fields and field_name not in allowed_non_model_fields:
                representation.pop(field_name, None)

        # LEX-702, the output boundary. The visible-fields filter above is
        # driven by can_read / permission_read, and a model that declares
        # neither falls through to "all fields" -- which is how a declared
        # `password` reaches a response even with the permission system
        # working correctly. This does not consult permissions at all: the
        # field name alone disqualifies it.
        strip_sensitive_fields(
            representation,
            model_label=getattr(type(instance)._meta, "label", None),
        )

        # AuditLog payload filtering using target model can_read
        from lex.api.security import reason_shown
        from lex.audit_logging.serializers.AuditLogSerializer import record_link, shown_texts

        try:
            if instance.__class__._meta.model_name.lower() == 'auditlog':
                payload = representation.get('payload') or getattr(instance, 'payload', None)
                if self._is_readable_file_operation_payload(instance):
                    # An export or download payload describes the request (file
                    # name, size, rows, filter), not field values of the record:
                    # whoever may read the entry reads it whole.
                    pass
                elif isinstance(payload, dict):
                    model_class = self._resolve_target_model(instance)
                    if model_class is not None:
                        base_user_context = self._get_base_user_context(request) if request else None
                        filtered_payload = self._filter_foreign_key_relations(
                            request,
                            model_class,
                            payload,
                            base_user_context=base_user_context,
                        )

                        target_visible = self._get_audit_log_payload_visible_fields(
                            request,
                            model_class,
                            filtered_payload,
                            base_user_context=base_user_context,
                            stored=changed_record(request, instance, model_class),
                        )
                        if target_visible is not None:
                            filtered_payload = self._without_hidden_sources(
                                request, model_class, filtered_payload, target_visible)
                            keep_always = {'id', 'id_field'}
                            if target_visible:  # the record's own text, for whoever may read the record
                                keep_always.add(SHORT_DESCR_NAME)
                            pruned = {k: v for k, v in filtered_payload.items() if
                                      k in target_visible or k in keep_always}
                            if "updates" in filtered_payload:
                                pruned_updates = {k: v for k, v in filtered_payload['updates'].items() if
                                                  k in target_visible or k in keep_always}
                                pruned['updates'] = pruned_updates

                            representation['payload'] = pruned
                        else:
                            representation['payload'] = filtered_payload
                        # What the entry says beside the payload follows the same decision.
                        if 'calculation_record' in representation:
                            representation['calculation_record'] = record_link(
                                instance, shown_texts(filtered_payload, model_class, target_visible))
                        if representation.get('error_traceback') and not reason_shown(model_class, target_visible):
                            representation['error_traceback'] = None
            elif (instance.__class__._meta.model_name.lower() == 'auditlogstatus'
                  and representation.get('error_traceback') and not self._entry_reason_shown(request, instance.audit_log)):
                representation['error_traceback'] = None
        except Exception as exc:
            if _auth_outage(exc):
                raise
            if _fail_closed():
                # The payload could not be judged: withhold it rather than show it unfiltered.
                logger.exception("Filtering the audit-log payload raised; payload withheld")
                if 'payload' in representation:
                    representation['payload'] = {}
                if 'calculation_record' in representation:
                    representation['calculation_record'] = record_link(instance, {})
                if 'error_traceback' in representation:
                    representation['error_traceback'] = None

        # Add FK display-name companions (<fk>__short_description) for the
        # detail / single-object path. During list serialization this is
        # suppressed (FilteredListSerializer batches it in one query per FK);
        # for a single object one query per FK is fine.
        if not getattr(self, "_skip_fk_display_names", False):
            self._add_fk_display_names_single(representation)

        return representation

    @staticmethod
    def _shows_whole(request, model_class, source: str, visible: set) -> bool:
        """Whether every record on the way of the dotted ``source`` is one of a model that hides nothing here."""
        from lex.api.filter_policy import hides_children, judged_by_record, readable_keys
        from lex.api.security import names_any_record

        steps, model = source.split("."), model_class
        for place, step in enumerate(steps[:-1]):
            behind = field_behind(model, step)
            link = model._meta.get_field(behind) if behind else None
            if place == 0 and behind not in visible or not isinstance(link, ForeignKey):
                return False
            model = link.related_model
            if not names_any_record(request, model) and (
                    judged_by_record(model) or readable_keys(model, request) is not None
                    or hides_children(model, request)):
                return False
        return len(steps) > 1

    @classmethod
    def _without_hidden_sources(cls, request, model_class, payload: dict, visible: set) -> dict:
        """``payload`` without the values a serializer gave another name than their field, unless that may be read.

        A value of a related record goes as well: the payload doesn't say which record it is from.
        """
        links = cls._get_cached_concrete_field_map(model_class)

        def is_key(name, source) -> bool:  # written as the foreign key's own value, by another serializer
            return source.endswith((".__str__", ".*")) and isinstance(payload.get(name), int) and isinstance(
                links.get(name), ForeignKey)

        hidden = {
            name for name, source in _renamed_by_the_project(model_class)
            if ("." in source or (field_behind(model_class, source) or name) not in visible)
            and not is_key(name, source) and not cls._shows_whole(request, model_class, source, visible)
        } - {"id"}
        if not hidden:
            return payload
        payload = {name: value for name, value in payload.items() if name not in hidden}
        if isinstance(payload.get("updates"), dict):
            payload["updates"] = {name: value for name, value in payload["updates"].items() if name not in hidden}
        return payload

    def _entry_reason_shown(self, request, entry) -> bool:
        """Whether the caller may read the traceback of the audit-log entry ``entry``, by the rule of its record."""
        from lex.api.security import reason_shown

        payload, model_class = entry.payload, self._resolve_target_model(entry)
        if model_class is None or not isinstance(payload, dict) or self._is_readable_file_operation_payload(entry):
            return True
        base_user_context = self._get_base_user_context(request) if request else None
        judged = self._filter_foreign_key_relations(request, model_class, payload, base_user_context=base_user_context)
        return reason_shown(model_class, self._get_audit_log_payload_visible_fields(
            request, model_class, judged, base_user_context=base_user_context,
            stored=changed_record(request, entry, model_class)))

    @staticmethod
    def _is_readable_file_operation_payload(instance) -> bool:
        """An export/download entry whose payload is not pruned (LEX_SEC_READ_SURFACES)."""
        from lex.core.security_flags import strict

        file_operation_actions = getattr(type(instance), "FILE_OPERATION_ACTIONS", ())
        return getattr(instance, "action", None) in file_operation_actions and strict("READ_SURFACES")

    def _add_fk_display_names_single(self, representation: dict) -> None:
        """Per-instance twin of ``FilteredListSerializer._batch_add_fk_display_names``.
        Emits ``<fk>__short_description`` for each single-valued FK present in the
        representation so the detail shape matches the list shape. Best-effort."""
        try:
            model = getattr(getattr(self, "Meta", None), "model", None)
            if model is None:
                return
            for field_name, remote_model in _get_fk_display_fields(model):
                if field_name not in representation:
                    continue
                display_key = _fk_display_key(field_name)
                val = representation.get(field_name)
                if val is None or isinstance(val, (list, tuple, set, dict)):
                    representation[display_key] = None
                    continue
                names = _resolve_fk_names(remote_model, {val}, self.context.get("request"),
                                          _fk_target(model, field_name))
                representation[display_key] = names.get(val, names.get(str(val)))
        except Exception:
            pass


# --- UPDATED BASE TEMPLATE ---
class RestApiModelSerializerTemplate(LexSerializer):
    """
    The base template for all auto-generated and wrapped serializers.
    It inherits the new nested permission structure from LexSerializer.
    """
    short_description = serializers.SerializerMethodField()

    def get_short_description(self, obj):
        return str(obj)

    class Meta:
        model = None
        fields = "__all__"
        hide_actions_column = False
        # Use our custom list serializer for all list views.
        list_serializer_class = FilteredListSerializer


class RestApiModelViewSetTemplate(viewsets.ModelViewSet):
    queryset = None
    serializer_class = None


# --- HELPER FUNCTIONS (Unchanged) ---

def _internal_fields(model, run_fields, declared=()) -> list:
    """The fields every row carries beside the model's own. ``id`` only where the model has one: a model whose key has
    another name has none, and DRF refuses to build a serializer that names it (``id_field`` says the key's name).

    ``declared``: the fields a project's serializer declares itself; an ``id`` among them is written."""
    own_id = ["id"] if hasattr(model, "id") or "id" in declared else []
    return [ID_FIELD_NAME, SHORT_DESCR_NAME, *own_id, LEX_SCOPES_NAME, *run_fields]


def model2serializer(model, fields=None, name_suffix=""):
    if not hasattr(model, "_meta"):
        return None
    if fields is None:
        fields = [f.name for f in model._meta.fields]
    # LEX-702: never auto-publish a credential-shaped column. Applied to
    # caller-supplied lists too -- a project passing `fields` explicitly is
    # just as able to name `password` as `model._meta.fields` was.
    fields = filter_sensitive_field_names(
        fields, model_label=getattr(model._meta, "label", None)
    )
    model_name = model._meta.model_name.capitalize()
    class_name = (
        f"{model_name}{name_suffix.capitalize()}Serializer"
        if name_suffix
        else f"{model_name}Serializer"
    )

    # alias for model._meta.pk.name
    pk_alias = serializers.ReadOnlyField(default=model._meta.pk.name)

    # ensure our internal fields are always present
    run_fields = _calculation_run_fields(model)
    all_fields = list(fields) + _internal_fields(model, run_fields)

    return type(
        class_name,
        (RestApiModelSerializerTemplate,),
        {
            ID_FIELD_NAME: pk_alias,
            **run_fields,
            "Meta": type(
                "Meta",
                (RestApiModelSerializerTemplate.Meta,),
                {"model": model, "fields": all_fields},
            ),
        },
    )


def _wrap_custom_serializer(custom_cls, model_class):
    meta = getattr(custom_cls, "Meta", type("Meta", (), {}))
    run_fields = _calculation_run_fields(model_class)
    existing_fields = getattr(meta, "fields", "__all__")
    if existing_fields != "__all__":
        existing = list(existing_fields)
        # make sure all internal fields are present, including lex_reserved_scopes
        for extra in _internal_fields(model_class, run_fields, getattr(custom_cls, "_declared_fields", ())):
            if extra not in existing:
                existing.append(extra)
        new_fields = existing
    else:
        new_fields = "__all__"
    NewMeta = type(
        "Meta",
        (meta,),
        {
            "model": model_class,
            "fields": new_fields,
            "list_serializer_class": FilteredListSerializer
        }
    )
    # Always declare ``id`` explicitly so the wrapped serializer's output
    # contains the model's primary-key value regardless of how the
    # developer's ``Meta.fields`` / ``Meta.exclude`` is shaped or whether
    # they declared a custom ``id`` field. The frontend SSRM datasource and
    # row-action handlers depend on this key to derive show/edit URLs and
    # to fire CRUD mutations (otherwise rows fall back to a synthetic
    # ``ssrm:groupPath:...`` id that breaks navigation and skips the
    # loading overlay).
    #
    # Edge case — non-``id`` primary key (e.g. django-simple-history's
    # ``HistoricalX`` whose PK is ``history_id`` while the source row's
    # ``id`` is preserved as a regular non-PK column): aliasing
    # ``id = ReadOnlyField(source=pk_attname)`` here would (a) replace the
    # natural ``id`` column from ``Meta.fields = "__all__"`` and (b) cause
    # ``Fields.py`` to resolve both ``id`` (now sourcing ``history_id``)
    # and the natural ``history_id`` field to the same Django column,
    # rendering the column twice and suppressing the source row's ``id``.
    # In that case we leave the natural ``id`` field intact and skip the
    # post-pass PK injection so the row's ``id`` value is the source row's
    # id, not the history PK. Frontends that need the history PK use
    # ``id_field`` (which already aliases to ``model._meta.pk.name``).
    pk_attname = model_class._meta.pk.attname
    pk_is_id = pk_attname == "id"

    attrs = {
        ID_FIELD_NAME: serializers.ReadOnlyField(default=model_class._meta.pk.name),
        SHORT_DESCR_NAME: serializers.SerializerMethodField(),
        "get_short_description": lambda self, obj: str(obj),
        **run_fields,
        "Meta": NewMeta,
    }
    # Use a bare ``ReadOnlyField()`` (DRF defaults ``source`` to the field
    # name) to avoid DRF's redundant-``source`` assertion when the field
    # name and source match. Only declared when the PK attname IS ``id``
    # so we don't collide with the natural ``id`` column on history-style
    # models whose PK attname is e.g. ``history_id`` (see comment above).
    if pk_is_id:
        attrs["id"] = serializers.ReadOnlyField()
    base_classes = (LexSerializer, custom_cls)
    wrapped_cls = type(
        f"{custom_cls.__name__}WithInternalFields", base_classes, attrs
    )

    # Post-pass: guarantee the row carries the model PK under ``id``. We do
    # this in addition to the declared ``id = ReadOnlyField(...)`` because
    # the developer's ``Meta.exclude`` or ``permission_read`` /
    # ``can_read`` result can drop declared fields during
    # ``LexSerializer.to_representation``'s visibility filter. The frontend
    # SSRM datasource and the show/edit/CRUD handlers rely on
    # ``record.id`` being the real PK — without it the row falls back to
    # a synthetic ``ssrm:groupPath:...`` id that breaks navigation and
    # suppresses the CRUD loading overlay.
    #
    # Skipped when the PK attname is not ``id`` (see comment above the
    # ``attrs`` block) — overwriting ``representation["id"]`` with the
    # non-``id`` PK value would clobber the natural ``id`` column carried
    # by history-style models that preserve the source row's id.
    if pk_is_id:
        _base_to_representation = wrapped_cls.to_representation

        def _to_representation_with_id(self, instance, _pk_attname=pk_attname):
            representation = _base_to_representation(self, instance)
            # Respect deny-all: ``LexSerializer.to_representation`` returns an
            # empty dict when ``can_read`` / ``permission_read`` denies the
            # row entirely. Injecting an ``id`` there would leak the PK.
            if isinstance(representation, dict) and representation and instance is not None:
                pk_value = getattr(instance, _pk_attname, None)
                if pk_value is not None:
                    representation["id"] = pk_value
            return representation

        # Only `id` is touched, so every other field keeps the value its
        # field class rendered (see filterable_fields.renders_rows_as_stored).
        # Framework-private mark -- see filterable_fields._KEEPS_FIELD_VALUES.
        setattr(_to_representation_with_id, _KEEPS_FIELD_VALUES, True)
        wrapped_cls.to_representation = _to_representation_with_id
    return wrapped_cls


def _resolve_history_source_model(model_class):
    """Walk the ``instance_type`` chain to the originating non-history model.

    django-simple-history sets ``instance_type`` on every auto-generated
    historical model class (and ``MetaLevelHistoricalRecords`` chains it on
    the meta-history class), pointing back at the immediately tracked model.
    This helper walks that chain and returns the root non-history model so
    callers can mirror configuration (e.g. the ``api_serializers["default"]``
    override status) from the tracked source down to its history /
    meta-history tables.

    Returns ``None`` when ``model_class`` is itself the source (i.e. has no
    ``instance_type`` attribute or the chain does not advance past it).
    """
    if not hasattr(model_class, "instance_type"):
        return None
    seen = {model_class}
    current = model_class
    while True:
        nxt = getattr(current, "instance_type", None)
        if not isinstance(nxt, type) or nxt in seen:
            break
        seen.add(nxt)
        current = nxt
    return current if current is not model_class else None


def _renamed_by_the_project(model_class) -> tuple:
    """``(name, source)`` of every field that a serializer of the project gives another name than its source."""
    custom = getattr(model_class, "api_serializers", None)
    return _renamed_by(model_class, tuple(custom.values())) if isinstance(custom, dict) else ()


@functools.lru_cache(maxsize=1024)
def _renamed_by(model_class, serializer_classes: tuple) -> tuple:
    found = []
    for one in serializer_classes:
        try:
            fields = dict(_wrap_custom_serializer(one, model_class)().fields)
        except Exception:
            # It needs a request, or names a field that is missing. What it declares says the same.
            fields = dict(getattr(one, "_declared_fields", {}))
            extra = getattr(getattr(one, "Meta", None), "extra_kwargs", None) or {}
            found += [(name, given["source"]) for name, given in extra.items() if given.get("source")]
        for name, field in fields.items():
            source = related_path(name, field) or source_of(name, field)
            if source:
                found.append((name, source))
    return tuple(found)


def get_serializer_map_for_model(model_class, default_fields=None):
    serializers_map = {}

    auto_default = model2serializer(model_class, default_fields)

    custom = getattr(model_class, "api_serializers", None)
    has_custom_default_override = (
            isinstance(custom, dict) and "default" in custom
            and not getattr(model_class, "_lex_skip_serializer_alias", False)
    )

    # History / meta-history tables of tracked models do not carry their own
    # ``api_serializers`` registration, but conceptually inherit the alias
    # decision from their tracked source model: if the developer overrides
    # ``api_serializers["default"]`` on the source, the framework
    # auto-generated serializer should also be exposed under the configured
    # alias on every history table that mirrors that source. This keeps
    # foreign-key / detail / history-snapshot lookups consistent across the
    # source model and its bitemporal tables.
    inherits_default_override_from_source = False
    if not has_custom_default_override:
        source_model = _resolve_history_source_model(model_class)
        if source_model is not None:
            source_custom = getattr(source_model, "api_serializers", None)
            if isinstance(source_custom, dict) and "default" in source_custom:
                inherits_default_override_from_source = True

    should_register_alias = (
        has_custom_default_override or inherits_default_override_from_source
    )

    if auto_default is not None:
        serializers_map["default"] = auto_default

        # If the project explicitly overrides the framework's auto-generated
        # "default" serializer for this model (or for the tracked source of
        # this history table), additionally expose the framework-generated
        # serializer under the project-configured alias (see
        # ``DEFAULT_SERIALIZER_NAME`` / ``default_serializer_name`` in
        # ``lex_config.py`` or ``_authentication_settings.py``). Models that
        # do not override "default" — and whose tracked source does not
        # either — keep the historical behavior: only the auto-generated
        # serializer is registered, under the "default" key.
        if should_register_alias:
            try:
                from lex.core.config import (
                    DEFAULT_SERIALIZER_NAME,
                    get_configured_default_serializer_name,
                )

                configured_name = get_configured_default_serializer_name()
            except Exception:
                configured_name = "default"
                DEFAULT_SERIALIZER_NAME = "default"

            alias_collides_with_custom = (
                isinstance(custom, dict) and configured_name in custom
            )

            if (
                configured_name
                and configured_name != DEFAULT_SERIALIZER_NAME
                and not alias_collides_with_custom
            ):
                serializers_map[configured_name] = auto_default

    if isinstance(custom, dict) and custom:
        for name, cls in custom.items():
            try:
                serializers_map[name] = _wrap_custom_serializer(cls, model_class)
            except Exception as exc:
                logger.warning(
                    "Skipping serializer '%s' for model '%s' due to wrapping error: %s",
                    name,
                    getattr(model_class, "__name__", model_class),
                    exc,
                )
    return serializers_map


def resolve_default_serializer_name(serializers_map):
    """Return the key under which the framework auto-generated serializer
    lives in ``serializers_map``.

    When a project has configured ``DEFAULT_SERIALIZER_NAME`` in
    ``lex_config.py`` / ``_authentication_settings.py`` and the developer
    has overridden the model's ``"default"`` serializer, the framework
    auto-generated serializer is registered under that configured alias
    by :func:`get_serializer_map_for_model`. In that case the alias is
    returned; otherwise ``"default"`` is returned for backward compatibility.

    This is the canonical lookup used by framework-internal endpoints
    (history snapshots, foreign-key reference loaders, model_info/Fields,
    obj_serializer wiring, etc.) that need the framework's full-fidelity
    serializer regardless of any developer override.
    """
    if not isinstance(serializers_map, dict) or not serializers_map:
        return "default"
    try:
        from lex.core.config import (
            DEFAULT_SERIALIZER_NAME,
            get_configured_default_serializer_name,
        )

        configured_name = get_configured_default_serializer_name()
    except Exception:
        return "default"

    if (
            configured_name
            and configured_name != DEFAULT_SERIALIZER_NAME
            and configured_name in serializers_map
    ):
        return configured_name
    return "default"


def resolve_requested_serializer_name(serializers_map, requested_name):
    """Resolve a serializer name requested by an API consumer.

    When the consumer asks for ``"default"`` (either explicitly via
    ``?serializer=default`` or implicitly by omitting the parameter), this
    routes the request to the framework auto-generated serializer using
    :func:`resolve_default_serializer_name`. Any other explicit name is
    returned unchanged so developers can still target their custom
    serializers (including their own ``api_serializers["default"]``
    override via the configured alias name).
    """
    if requested_name == "default":
        return resolve_default_serializer_name(serializers_map)
    return requested_name
