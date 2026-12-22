import logging
from io import BytesIO

import pandas as pd
from django.core.files.storage import default_storage
from lex.core.fields import XLSXField
from pandas.api.types import is_datetime64_any_dtype as is_datetime

logger = logging.getLogger(__name__)


def convert_dfs_in_excel(path, data_frames, sheet_names=None, merge_cells=False, formats={}, index=True):
    """
    :param path: string to storage location of xlsx file
    :param data_frames: list of dataframes that will be inserted into an Excel tab each
    :param sheet_names: list of sheet names corresponding to the data_frames
    :rtype: None
    """
    if sheet_names is None:
        sheet_names = ['Sheet']
    excel_file = BytesIO()
    writer = pd.ExcelWriter(excel_file, engine='xlsxwriter')
    df: pd.DataFrame
    for df, sheet_name in zip(data_frames, sheet_names):
        if df is not None:
            if index:
                idx_length = df.index.nlevels
            else:
                idx_length = 0
            df.to_excel(writer, sheet_name=sheet_name, merge_cells=merge_cells, freeze_panes=(1, idx_length), index=index)

            worksheet = writer.sheets[sheet_name]  # pull worksheet object
            cell_formats = {}
            for format in formats:
                cell_formats[format] = writer.book.add_format({'num_format': formats[format]})
            if index:
                index_frame = df.index.to_frame()
                for idx, col in enumerate(index_frame):  # loop through all columns
                    series = index_frame[col]
                    max_len = max((series.astype(str).str.len().max(skipna=True) or 0, len(str(series.name)))) + 1  # adding a little extra space
                    if is_datetime(series):
                        max_len = 22
                    worksheet.set_column(idx, idx, max_len)  # set column width

            for idx, col in enumerate(df):  # loop through all columns
                series = df[col]
                max_len = max((
                    series.astype(str).str.len().max(skipna=True) or 0, len(str(series.name)))) + 1  # adding a little extra space
                worksheet.set_column(idx + idx_length, idx + idx_length, max_len)  # set column width
                # set Cell format
                if col in formats:
                    worksheet.set_column(idx + idx_length, idx + idx_length, max_len, cell_format=cell_formats[col])
                elif is_datetime(df[col]):
                    pass
                else:
                    worksheet.set_column(idx + idx_length, idx + idx_length, max_len, cell_format=writer.book.add_format({'num_format': XLSXField.cell_format}))
            # Add autofilter:
            worksheet.autofilter(0, 0, len(df), idx_length + len(df.columns))

    writer.save()
    writer.close()

    # Extract the Excel file contents from BytesIO
    excel_file_contents = excel_file.getvalue()

    # Save the Excel file contents to the specified path
    with default_storage.open(path, 'wb') as output_excel_file:
        output_excel_file.write(excel_file_contents)



from datetime import date, datetime, time
from decimal import Decimal
from uuid import UUID

from django.apps import apps
from django.db.models import Model
from django.db.models.fields import DateField, DateTimeField, TimeField

from lex.audit_logging.utils.content_types import safe_get_content_type

ISO_PARSE = ("%Y-%m-%dT%H:%M:%S",)

_MODEL_LOOKUP = None
_FIELD_MAP_CACHE = {}


def _parse_value(field, value):
    if value is None:
        return None

    # Handle foreign key relationships stored as dictionaries
    from django.db.models import ForeignKey

    if isinstance(field, ForeignKey) and isinstance(value, dict):
        # Extract the ID from foreign key dictionary representation
        if "id" in value:
            return value["id"]  # Return just the ID for foreign key assignment
        return None

    if isinstance(field, DateTimeField):
        try:
            return datetime.fromisoformat(value)
        except Exception:
            return None
    if isinstance(field, DateField):
        try:
            return date.fromisoformat(value)
        except Exception:
            return None
    if isinstance(field, TimeField):
        try:
            return time.fromisoformat(value)
        except Exception:
            return None
    # Accept JSON primitives for other field types; Decimal/UUID as strings
    if isinstance(value, str):
        try:
            return UUID(value)
        except Exception:
            pass
        try:
            return Decimal(value)
        except Exception:
            pass
    return value


def _get_model_lookup() -> dict[str, type[Model]]:
    global _MODEL_LOOKUP
    if _MODEL_LOOKUP is None:
        lookup = {}
        for model in apps.get_models():
            model_name_key = model._meta.model_name.lower()
            class_name_key = model.__name__.lower()
            if model_name_key not in lookup:
                lookup[model_name_key] = model
            if class_name_key not in lookup:
                lookup[class_name_key] = model
        _MODEL_LOOKUP = lookup
    return _MODEL_LOOKUP


def _get_field_map(model_class: type[Model]):
    field_map = _FIELD_MAP_CACHE.get(model_class)
    if field_map is None:
        field_map = {f.name: f for f in model_class._meta.concrete_fields}
        _FIELD_MAP_CACHE[model_class] = field_map
    return field_map


def _get_default_read_permission_cache(request):
    if request is None:
        return {}

    cache = getattr(request, "_audit_log_default_read_permission_cache", None)
    if cache is None:
        cache = {}
        setattr(request, "_audit_log_default_read_permission_cache", cache)
    return cache


def _get_default_read_permission_scope(request, model_class):
    cache = _get_default_read_permission_cache(request)
    if model_class in cache:
        return cache[model_class]

    from lex.core.security_flags import strict

    try:
        from lex.core.models.LexModel import LexModel

        if not (isinstance(model_class, type) and issubclass(model_class, LexModel)):
            cache[model_class] = None
            return cache[model_class]

        if getattr(model_class, "permission_read", None) is not LexModel.permission_read:
            cache[model_class] = None
            return cache[model_class]

        inherited = any(getattr(relation, "parent_link", False) for relation in model_class._meta.related_objects)
        if (inherited or model_class.can_read is not LexModel.can_read) and strict("READ_SURFACES"):
            # The rule for a single record may hide what the grants allow: each entry is judged by it.
            cache[model_class] = None
            return cache[model_class]
    except Exception:
        cache[model_class] = None
        return cache[model_class]

    resource_name = f"{model_class._meta.app_label}.{model_class.__name__}"
    user_permissions = getattr(request, "user_permissions", ()) or ()

    has_global_read = False
    allowed_ids = set()
    for perm in user_permissions:
        if not isinstance(perm, dict):
            continue
        if perm.get("rsname") != resource_name:
            continue

        scopes = perm.get("scopes") or ()
        if "read" not in scopes:
            continue

        resource_set_id = perm.get("resource_set_id")
        if resource_set_id is None:
            has_global_read = True
            break
        allowed_ids.add(str(resource_set_id))

    cache[model_class] = has_global_read, frozenset(allowed_ids)
    return cache[model_class]


def _can_read_with_default_permission_scope(request, model_class, payload) -> bool | None:
    permission_scope = _get_default_read_permission_scope(request, model_class)
    if permission_scope is None:
        return None

    has_global_read, allowed_ids = permission_scope
    if has_global_read:
        return True

    raw_id = None
    if isinstance(payload, dict):
        pk_name = model_class._meta.pk.name
        raw_id = payload.get(pk_name)
        if raw_id is None:
            raw_id = payload.get("id")

    if raw_id is None:
        return False

    return str(raw_id) in allowed_ids


def get_default_read_permission_scope(request, model_class):
    return _get_default_read_permission_scope(request, model_class)


def can_read_with_default_permission_scope(request, model_class, payload) -> bool | None:
    return _can_read_with_default_permission_scope(request, model_class, payload)


def resolve_target_model(audit_log):
    """
    Resolve the Django model class from an audit log entry.

    Tries multiple approaches to find the correct model:
    1. Use content_type if available (most reliable)
    2. Match resource name to model name (fallback)
    3. Match resource name to model class name (additional fallback)

    Args:
        audit_log: Audit log instance with content_type or resource field

    Returns:
        Django model class or None if not found
    """
    # Prefer content_type when present (most reliable)
    content_type_id = getattr(audit_log, "content_type_id", None)
    if content_type_id:
        try:
            state = getattr(audit_log, "_state", None)
            # One that was read with the entry is as fresh as a new query.
            ct = getattr(state, "fields_cache", {}).get("content_type") or safe_get_content_type(
                content_type_id=content_type_id, using=getattr(state, "db", None))
            return ct.model_class()
        except Exception:
            pass

    # Fallback: map resource string to model
    resource = getattr(audit_log, "resource", None)
    if resource:
        return _get_model_lookup().get(resource.lower())

    return None


def build_shadow_instance(model_class: type[Model], payload: dict) -> Model | None:
    """
    Create a model instance from audit log payload data for permission checking.

    This creates a "shadow" instance that contains the field values from the audit log
    but is not saved to the database. It's used to check permissions against the
    data that was logged.

    Args:
        model_class: The Django model class to instantiate
        payload: Dictionary of field values from the audit log

    Returns:
        Model instance or None if creation fails
    """
    try:
        if not payload:
            return None

        field_map = _get_field_map(model_class)
        init_kwargs = {}

        for key, val in payload.items():
            if key in field_map:
                field = field_map[key]
                parsed_val = _parse_value(field, val)
                if parsed_val is not None or val is None:  # Allow explicit None values
                    # For foreign key fields, use the _id suffix
                    from django.db.models import ForeignKey

                    if isinstance(field, ForeignKey) and not key.endswith("_id"):
                        init_kwargs[f"{key}_id"] = parsed_val
                    else:
                        init_kwargs[key] = parsed_val

        # Ensure primary key if provided
        pk_name = model_class._meta.pk.name
        if pk_name in payload and pk_name not in init_kwargs:
            init_kwargs[pk_name] = payload[pk_name]

        return model_class(**init_kwargs)

    except Exception as e:
        # Log the error for debugging but don't raise
        import logging

        logger = logging.getLogger(__name__)
        logger.debug(f"Failed to build shadow instance for {model_class.__name__}: {e}")
        return None


def changed_record(request, audit_log, model_class) -> Model | None:
    """The stored record of an entry that names only the fields somebody wanted to change.

    A change that went through is recorded with the whole record, one that failed with the values that were
    sent: a shadow built from those is a blank record with one field set, and says nothing about who may
    read it. ``None`` for any other entry, and when the record no longer exists.
    """
    payload = getattr(audit_log, "payload", None)
    if getattr(audit_log, "action", None) != "update" or not isinstance(payload, dict) or "id_field" in payload:
        return None
    key = getattr(audit_log, "object_id", None)
    if key is None:
        key = payload.get(model_class._meta.pk.name, payload.get("id"))
    if key is None:
        return None
    cache = getattr(request, "_audit_log_changed_record_cache", None)
    if cache is None:
        cache = {}
        if request is not None:
            setattr(request, "_audit_log_changed_record_cache", cache)
    if (model_class, str(key)) not in cache:
        try:
            cache[model_class, str(key)] = model_class._default_manager.filter(pk=key).first()
        except (TypeError, ValueError):
            return None  # The payload holds no key of this model.
    return cache[model_class, str(key)]


def _can_read_file_operation(request, audit_log, model_class) -> bool | None:
    """Who may read an export or download entry (LEX_SEC_READ_SURFACES).

    Such a payload names no field of the record, so a shadow built from it is a
    blank record and says nothing about who may see it. Instead:

    * a download (``object_id`` set) is readable by whoever may read that
      record — the rule the download endpoint itself applies;
    * a model-wide export (no ``object_id``) is readable by whoever may export
      the model: its ``permission_list`` does not refuse the caller and its
      ``permission_export`` allows a blank record;
    * a superuser reads every entry.

    Returns ``None`` when the payload check applies instead: another action,
    the hardening switched off, or a record that no longer exists.
    """
    from lex.audit_logging.models.AuditLog import AuditLog
    from lex.core.security_flags import is_superuser, strict

    if getattr(audit_log, "action", None) not in AuditLog.FILE_OPERATION_ACTIONS:
        return None
    if not strict("READ_SURFACES"):
        return None
    if is_superuser(request):
        return True

    cache = getattr(request, "_audit_log_file_operation_cache", None)
    if cache is None:
        cache = {}
        setattr(request, "_audit_log_file_operation_cache", cache)

    object_id = getattr(audit_log, "object_id", None)
    key = (model_class, object_id)
    if key in cache:
        return cache[key]

    from lex.api.security import guarded, is_readable, list_denied
    from lex.core.models.LexModel import PermissionResult, UserContext

    if object_id is not None:
        instance = model_class._default_manager.filter(pk=object_id).first()
        result = None if instance is None else is_readable(request, instance)
    elif list_denied(request, model_class):
        result = False
    elif not hasattr(model_class, "permission_export"):
        result = True
    else:
        instance = model_class()
        export = guarded(
            instance.permission_export,
            UserContext.from_request(request, instance),
            deny=PermissionResult.deny("permission_export raised"),
            allow=PermissionResult.allow_all("permission_export raised (legacy allow)"),
            what=f"{model_class.__name__}.permission_export",
        )
        result = bool(export.allowed)

    cache[key] = result
    return result


def can_read_from_payload(request, audit_log, base_user_context=None) -> bool:
    """
    Check if user can read an audit log entry based on the target model's permissions.

    This function creates a shadow instance from the audit log payload and checks
    if the user has read permission for that type of record. An entry that holds only
    the values of a failed change is judged by the stored record (``changed_record``).

    Uses the new LexModel authorization system with fallback to legacy methods.
    """
    from lex.core.security_flags import strict

    model_class = resolve_target_model(audit_log)
    if not model_class:
        return True  # preserve allow-by-default behavior

    file_operation_result = _can_read_file_operation(request, audit_log, model_class)
    if file_operation_result is not None:
        return file_operation_result

    fast_path_result = _can_read_with_default_permission_scope(
        request,
        model_class,
        getattr(audit_log, "payload", None),
    )
    if fast_path_result is not None:
        return fast_path_result

    instance = changed_record(request, audit_log, model_class) or build_shadow_instance(
        model_class, getattr(audit_log, "payload", None))
    if instance is None:
        return True  # preserve allow-by-default behavior

    try:
        # Try new permission system first
        if hasattr(instance, "permission_read"):
            from lex.api.security import can_read_shows, children_readable
            from lex.core.models.LexModel import UserContext

            if base_user_context is not None:
                user_context = base_user_context.with_instance(request, instance)
            else:
                user_context = UserContext.from_request(request, instance)
            result = instance.permission_read(user_context)
            return result.allowed and (
                not strict("READ_SURFACES")
                or can_read_shows(request, instance) and children_readable(request, instance)
            )

        # Fallback to legacy method
        elif hasattr(instance, "can_read") and callable(instance.can_read):
            readable_fields = instance.can_read(request)
            # If can_read returns a set of fields, check if it's non-empty
            if isinstance(readable_fields, (set, list, tuple)):
                return len(readable_fields) > 0
            # If it returns a boolean, use that
            return bool(readable_fields)

        # No permission method found - allow by default
        return True

    except Exception as exc:
        from lex.api.security import is_auth_outage

        if is_auth_outage(exc):
            raise  # Keycloak could not answer, or the sign-in is gone: 503/401, not "hidden"
        if strict("FAIL_CLOSED"):
            logger.exception(
                "permission_read of %s raised on an audit-log entry; entry hidden (LEX_SEC_FAIL_CLOSED).",
                getattr(model_class, "__name__", model_class),
            )
            return False
        # Legacy (LEX_SEC_FAIL_CLOSED=false): allow on any error
        return True
