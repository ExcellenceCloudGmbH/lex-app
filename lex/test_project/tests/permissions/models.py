"""
Shared models for Cluster 4 — Permissions.

Each model exercises one slice of the permission contract:

* :class:`ProtectedItem` — action-level overrides (``permission_create`` /
  ``permission_delete`` / ``permission_edit``). DELETE/POST must be
  rejected for non-admins; PATCH to the ``secret`` field must be ignored
  or rejected.
* :class:`FieldLevelItem` — field-level overrides using
  ``PermissionResult.allow_fields`` and ``allow_all_except``. API
  responses must only include fields the customer is actually allowed
  to read.
* :class:`KeycloakItem` — **no** overrides; the default implementation
  falls back to the Keycloak scope set on the :class:`UserContext`.

Rule #3: no cross-cluster imports — these models are defined once here
and imported by the sub-cluster test modules.
"""

from __future__ import annotations

from django.db import models
from lex.core.models.LexModel import LexModel, PermissionResult


class ProtectedItem(LexModel):
    """Action-level permission overrides. Admins may create/delete; others may not."""

    name = models.CharField(max_length=200)
    secret = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return self.name

    # Non-admins may still read everything, so permission tests can
    # observe the record after a restricted write attempt.
    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 4: protected-item read-open")

    def permission_edit(self, uc):
        # Admins may edit everything. Non-admins may edit ``name`` only.
        if uc.is_superuser or "admin" in uc.groups:
            return PermissionResult.allow_all("admin may edit all fields")
        return PermissionResult.allow_fields(
            {"name"}, "non-admins may only edit name (not secret)",
        )

    def permission_create(self, uc):
        return uc.is_superuser or "admin" in uc.groups

    def permission_delete(self, uc):
        return uc.is_superuser or "admin" in uc.groups

    def permission_list(self, uc):
        return True


class FieldLevelItem(LexModel):
    """Field-level permission overrides using allow_fields / allow_all_except."""

    public_name = models.CharField(max_length=200)
    sensitive_salary = models.IntegerField(default=0)
    pii_ssn = models.CharField(max_length=32, blank=True, default="")

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return self.public_name

    def permission_read(self, uc):
        if uc.is_superuser:
            return PermissionResult.allow_all("superuser sees everything")
        if "hr" in uc.groups:
            # HR sees salary but not SSN.
            return PermissionResult.allow_all_except(
                {"pii_ssn"}, "hr sees everything except ssn",
            )
        # Regular users see only the public name.
        return PermissionResult.allow_fields(
            {"id", "public_name"}, "regular user — public fields only",
        )

    def permission_edit(self, uc):
        if uc.is_superuser:
            return PermissionResult.allow_all("superuser may edit all")
        return PermissionResult.allow_fields(
            {"public_name"}, "regular users may only edit public_name",
        )

    def permission_create(self, uc):
        return True

    def permission_delete(self, uc):
        return uc.is_superuser

    def permission_list(self, uc):
        return True

    # Legacy API — still used by some code paths (scenario 4.9).
    def can_read(self, request):
        from lex.core.models.LexModel import UserContext
        uc = UserContext.from_request(request, self)
        return self.permission_read(uc).get_fields(
            {f.name for f in self._meta.get_fields() if hasattr(f, "name")}
        )


class KeycloakItem(LexModel):
    """No permission overrides — falls back to Keycloak scopes on ``UserContext``."""

    label = models.CharField(max_length=200)

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return self.label


class FilterBackendItem(LexModel):
    """
    Row-level visibility for Cluster 4e.

    Drives :class:`UserReadRestrictionFilterBackend` through three
    profiles selected by the caller's Django groups:

    * ``"admin"`` → :meth:`PermissionResult.allow_all` (whole queryset
      passes through unchanged — exercises the ``return queryset`` /
      ``not excluded`` branch).
    * ``"deny_all"`` → :meth:`PermissionResult.deny` on every row
      (every row is excluded — exercises the "empty result" path).
    * default → allow non-secret rows, deny secret rows row-by-row
      (exercises ``queryset.iterator()`` + ``excluded.append``).
    """

    name = models.CharField(max_length=200)
    is_secret = models.BooleanField(default=False)

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return self.name

    def permission_read(self, uc):
        if uc.is_superuser or "admin" in uc.groups:
            return PermissionResult.allow_all(
                "cluster 4e: admin/superuser sees every row"
            )
        if "deny_all" in uc.groups:
            return PermissionResult.deny(
                "cluster 4e: deny-all profile — no rows visible"
            )
        if self.is_secret:
            return PermissionResult.deny(
                "cluster 4e: secret row hidden from non-admin"
            )
        return PermissionResult.allow_all(
            "cluster 4e: non-secret row visible to everyone"
        )

    def permission_list(self, uc):
        return True


class ExportDeniedItem(LexModel):
    """
    Cluster 4h: ``permission_export`` returns full deny.

    Drives :class:`ModelExportView`'s deny path:
    ``permission_export(...)`` returns
    :meth:`PermissionResult.deny` for any caller. Read is open so
    the row materialises; the export endpoint must produce a sheet
    in which **no** declared field carries data — only the framework
    identity columns (``id`` / ``created_by`` / ``edited_by``) the
    view force-unions onto every row survive.
    """

    name = models.CharField(max_length=200)
    payload = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return self.name

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 4h: read open so row appears")

    def permission_export(self, uc):
        return PermissionResult.deny("cluster 4h: export fully denied")

    def permission_list(self, uc):
        return True


class OwnedItem(LexModel):
    """Cluster 4i fixture for the ``allow_fields_if_owner`` helper.

    Carries an ``owner`` FK to ``auth.User`` plus a few payload fields.
    The helper itself is exercised directly from the test (no
    ``permission_read`` override on the model is required) so the test
    drives the behaviour of the helper in isolation.
    """

    owner = models.ForeignKey(
        "auth.User",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="+",
    )
    name = models.CharField(max_length=200)
    secret = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return self.name


class RowFieldItem(LexModel):
    """Cluster 4ab fixture: a field hidden on some rows, and some rows hidden entirely."""

    title = models.CharField(max_length=200)
    region = models.CharField(max_length=64, blank=True, default="")
    is_private = models.BooleanField(default=False)

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return self.title

    def permission_read(self, uc):
        if self.title.startswith("hidden"):
            return PermissionResult.deny("cluster 4ab: hidden row")
        if self.is_private:
            return PermissionResult.allow_all_except(
                {"region"}, "cluster 4ab: a private row hides its region",
            )
        return PermissionResult.allow_all("cluster 4ab: open row")

    def permission_edit(self, uc):
        return PermissionResult.allow_all("cluster 4ab: edit-open")

    def permission_create(self, uc):
        return True

    def permission_delete(self, uc):
        return True

    def permission_list(self, uc):
        return True


class ReadCheckRaisesItem(LexModel):
    """Cluster 4ac fixture: ``can_read`` raises for the row named "boom".

    ``permission_read`` admits every row, so the read filter -- which asks
    ``permission_read`` -- keeps "boom"; only the serializer's own read
    decision, which asks ``can_read`` first, meets the exception.
    """

    name = models.CharField(max_length=200)

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return self.name

    def can_read(self, request):
        if self.name == "boom":
            raise RuntimeError("cluster 4ac: can_read failed on purpose")
        return True

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 4ac: every row admitted")

    def permission_edit(self, uc):
        return PermissionResult.allow_all("cluster 4ac")

    def permission_create(self, uc):
        return True

    def permission_delete(self, uc):
        return True

    def permission_list(self, uc):
        return True


class RaisingReadItem(LexModel):
    """Cluster 4o: a permission_read that raises for one row ("boom")."""

    name = models.CharField(max_length=200)

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return self.name

    def permission_read(self, uc):
        if self.name == "boom":
            raise RuntimeError("cluster 4o: permission_read failed on purpose")
        return PermissionResult.allow_all("cluster 4o")

    def permission_edit(self, uc):
        return PermissionResult.allow_all("cluster 4o")

    def permission_create(self, uc):
        raise RuntimeError("cluster 4o: permission_create failed on purpose")

    def permission_list(self, uc):
        return True


class SecretDocument(LexModel):
    """Cluster 4o: a file on a record that may be hidden."""

    name = models.CharField(max_length=200)
    is_secret = models.BooleanField(default=False)
    attachment = models.FileField(upload_to="cluster4o/", blank=True, null=True)

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return self.name

    def permission_read(self, uc):
        if self.is_secret:
            return PermissionResult.deny("cluster 4o: secret document")
        return PermissionResult.allow_all("cluster 4o")

    def permission_list(self, uc):
        return True


class PartlySecretDocument(LexModel):
    """Cluster 4ai: ``state`` hides the attachment (``sealed``), or the whole record by ``can_read`` (``gone``)."""

    name = models.CharField(max_length=200)
    state = models.CharField(max_length=16, default="open")
    attachment = models.FileField(upload_to="cluster4ai/", blank=True, null=True)

    class Meta:
        app_label = "lex_app"

    def permission_read(self, uc):
        hidden = {"attachment"} if self.state == "sealed" else set()
        return PermissionResult.allow_all_except(hidden, "cluster 4ai")

    def can_read(self, request):
        return set() if self.state == "gone" else super().can_read(request)

    def permission_list(self, uc):
        return True


class RaisingParent(LexModel):
    """Cluster 4r: permission_read raises for the name "boom"; permission_edit always raises."""

    name = models.CharField(max_length=200)

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return self.name

    def permission_read(self, uc):
        if self.name == "boom":
            raise RuntimeError("cluster 4r: permission_read failed on purpose")
        return PermissionResult.allow_all("cluster 4r")

    def permission_edit(self, uc):
        raise RuntimeError("cluster 4r: permission_edit failed on purpose")

    def permission_list(self, uc):
        return True


class RaisingChild(LexModel):
    """Cluster 4r: a readable record whose audit payload names a RaisingParent."""

    name = models.CharField(max_length=200)
    parent = models.ForeignKey(RaisingParent, on_delete=models.CASCADE, null=True, blank=True)

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return self.name

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 4r")

    def permission_list(self, uc):
        return True


class RaisingExportItem(LexModel):
    """Cluster 4r: permission_export raises for the name "boom"."""

    name = models.CharField(max_length=200)

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return self.name

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 4r")

    def permission_export(self, uc):
        if self.name == "boom":
            raise RuntimeError("cluster 4r: permission_export failed on purpose")
        return PermissionResult.allow_all("cluster 4r")

    def permission_list(self, uc):
        return True


class CreateParent(LexModel):
    """Cluster 4q: a parent that is open or closed for new children."""

    name = models.CharField(max_length=200)
    is_open = models.BooleanField(default=True)

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return self.name

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 4q")

    def permission_create(self, uc):
        return True

    def permission_list(self, uc):
        return True


class ScopedCreateItem(LexModel):
    """Cluster 4q: whether a child may be created depends on its parent and its values.

    The blank record (no parent) is allowed, as a UI asks "may I create one at all";
    a filled record is refused under a closed parent or with the name "forbidden",
    and the check raises for the name "boom". Every record the hook sees is noted
    in ``SEEN`` so a scenario can tell what it was asked on.
    """

    SEEN: list = []

    name = models.CharField(max_length=200)
    parent = models.ForeignKey(CreateParent, on_delete=models.CASCADE, null=True, blank=True)

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return self.name

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 4q")

    def permission_edit(self, uc):
        return PermissionResult.allow_all("cluster 4q")

    def permission_create(self, uc):
        ScopedCreateItem.SEEN.append((self.pk, self.name, self.parent_id))
        if self.name == "boom":
            raise RuntimeError("cluster 4q: permission_create failed on purpose")
        if self.name == "forbidden":
            return False
        return self.parent_id is None or self.parent.is_open

    def permission_list(self, uc):
        return True


ALL_MODELS = [ProtectedItem, FieldLevelItem, KeycloakItem, FilterBackendItem, ExportDeniedItem, OwnedItem]
PARTLY_SECRET_DOCUMENT = "partlysecretdocument"
SECURE_DEFAULT_MODELS = [ProtectedItem, FieldLevelItem, KeycloakItem, FilterBackendItem, RaisingReadItem,
                         SecretDocument]

# URL names expected by process_admin_rest_api — lowercased model name.
PROTECTED = "protecteditem"
FIELD_LEVEL = "fieldlevelitem"
KEYCLOAK = "keycloakitem"
FILTER_BACKEND = "filterbackenditem"
EXPORT_DENIED = "exportdenieditem"
OWNED = "owneditem"
RAISING_READ = "raisingreaditem"
SECRET_DOCUMENT = "secretdocument"
READ_CHECK_RAISES = "readcheckraisesitem"
RAISING_SURFACE_MODELS = [RaisingParent, RaisingChild, RaisingExportItem, RaisingReadItem]
RAISING_PARENT = "raisingparent"
RAISING_CHILD = "raisingchild"
RAISING_EXPORT = "raisingexportitem"
CREATE_MODELS = [CreateParent, ScopedCreateItem]
SCOPED_CREATE = "scopedcreateitem"


class OutageItem(LexModel):
    """Cluster 4y: permission hooks that need the auth backend while it is down.

    While the class attribute ``outage`` holds an exception, every permission hook raises it
    -- what a hook does when it needs the sign-in's token or Keycloak and cannot get them.
    Otherwise everything is allowed.
    """

    name = models.CharField(max_length=200)

    #: Raised by every permission hook while set.
    outage = None

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return self.name

    def _check(self):
        if type(self).outage is not None:
            raise type(self).outage

    def permission_read(self, uc):
        self._check()
        return PermissionResult.allow_all("cluster 4y")

    def permission_list(self, uc):
        return True

    def permission_edit(self, uc):
        self._check()
        return PermissionResult.allow_all("cluster 4y")

    def permission_export(self, uc):
        self._check()
        return PermissionResult.allow_all("cluster 4y")

    def permission_create(self, uc):
        self._check()
        return True

    def permission_delete(self, uc):
        self._check()
        return True


OUTAGE = "outageitem"
