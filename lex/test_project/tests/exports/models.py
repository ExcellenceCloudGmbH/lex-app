"""
Shared models for Cluster 13 — Export Endpoint.

Three models, each carrying exactly one slice of the export
contract:

* :class:`ExportCategory` — FK target with a distinctive
  ``__str__`` so FK-display-name assertions in the exported
  spreadsheet are unambiguous (``Cat<...>`` rather than a default
  integer-looking repr).
* :class:`ExportItem` — main row under test. Default
  ``permission_export`` so :meth:`ModelExportView._has_default_
  export_permissions` returns ``True`` and the fast / uniform-mask
  paths activate.
* :class:`ExportMaskedItem` — same shape, but
  ``permission_export`` returns ``allow_fields({"id", "name"})``
  for non-admins. Pins the field-level export-mask contract.

Rule #3: no cross-cluster imports — stood up fresh here.
"""

from __future__ import annotations

from django.db import models
from django.utils.functional import cached_property
from lex.core.fields.PDF_field import PDFField
from lex.core.fields.XLSX_field import XLSXField
from lex.core.models.CalculationModel import CalculationModel
from lex.core.models.LexModel import LexModel, PermissionResult

EXPORT_STATUS_ACTIVE = "active"
EXPORT_STATUS_ARCHIVED = "archived"
EXPORT_STATUS_CHOICES = [
    (EXPORT_STATUS_ACTIVE, "Active"),
    (EXPORT_STATUS_ARCHIVED, "Archived"),
]


class ExportCategory(LexModel):
    """FK target; distinctive ``__str__`` for display-name assertions."""

    name = models.CharField(max_length=64)

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return f"Cat<{self.name}>"

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 13: category read-open")

    def permission_edit(self, uc):
        return PermissionResult.allow_all("cluster 13: category edit-open")

    def permission_export(self, uc):
        # Opt in to the default-export fast path — the framework's
        # default ``permission_export`` denies without a Keycloak
        # ``export`` scope, which our session-authenticated test user
        # does not carry. Customers configure this explicitly.
        return PermissionResult.allow_all("cluster 13: category export-open")

    def permission_create(self, uc):
        return True

    def permission_delete(self, uc):
        return True

    def permission_list(self, uc):
        return True


class ExportItem(LexModel):
    """Main export subject — default ``permission_export`` (uniform mask)."""

    name = models.CharField(max_length=200)
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    status = models.CharField(
        max_length=16, choices=EXPORT_STATUS_CHOICES, default=EXPORT_STATUS_ACTIVE,
    )
    category = models.ForeignKey(
        ExportCategory,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="items",
    )

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return self.name

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 13: item read-open")

    def permission_edit(self, uc):
        return PermissionResult.allow_all("cluster 13: item edit-open")

    def permission_export(self, uc):
        # Opt in to the default-export fast path — see ExportCategory.
        return PermissionResult.allow_all("cluster 13: item export-open")

    def permission_create(self, uc):
        return True

    def permission_delete(self, uc):
        return True

    def permission_list(self, uc):
        return True


class ExportMaskedItem(LexModel):
    """Field-level masked export — ``permission_export`` allows ``{id, name}`` only."""

    name = models.CharField(max_length=200)
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    status = models.CharField(
        max_length=16, choices=EXPORT_STATUS_CHOICES, default=EXPORT_STATUS_ACTIVE,
    )

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return self.name

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 13: masked read-open")

    def permission_edit(self, uc):
        return PermissionResult.allow_all("cluster 13: masked edit-open")

    def permission_export(self, uc):
        if uc.is_superuser or "admin" in uc.groups:
            return PermissionResult.allow_all("admin exports everything")
        return PermissionResult.allow_fields(
            {"id", "name"},
            "non-admins may only export id + name (amount / status masked)",
        )

    def permission_create(self, uc):
        return True

    def permission_delete(self, uc):
        return True

    def permission_list(self, uc):
        return True


class FastExportItem(LexModel):
    """Default-permissions export subject — triggers streaming fast paths.

    **Why this model exists separately from :class:`ExportItem`:**
    ``ModelExportView._has_default_export_permissions`` identity-
    compares ``permission_export`` / ``can_export`` against the
    :class:`~lex.core.models.LexModel.LexModel` defaults. The moment a
    subclass *overrides* ``permission_export`` (as ``ExportItem`` does —
    even to return ``allow_all``) that check returns ``False`` and the
    three streaming fast paths
    (``_try_stream_universal_fast_export``,
    ``_try_stream_flat_fast_export``,
    ``_try_build_flat_fast_export_dataframe``) all bail out.

    ``FastExportItem`` deliberately does **not** override
    ``permission_export`` so the identity check passes and the
    streaming paths run. Cluster-13e tests grant the
    ``export`` Keycloak scope to the test user at runtime (see
    ``test_13e_streaming_fast_export.py``) so the default
    ``LexModel.permission_export`` returns ``allow_all``.

    Field palette is deliberately varied (bool, int, Decimal, date,
    datetime, FK, JSON) so
    :meth:`ModelExportView._normalize_cell_value` is exercised across
    every type branch.
    """

    name = models.CharField(max_length=200)
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    count = models.IntegerField(default=0)
    active = models.BooleanField(default=True)
    happened_on = models.DateField(null=True, blank=True)
    happened_at = models.DateTimeField(null=True, blank=True)
    tags = models.JSONField(null=True, blank=True)
    category = models.ForeignKey(
        ExportCategory,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="fast_items",
    )

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return f"Fast<{self.name}>"

    @property
    def display_label(self) -> str:
        """Computed column — exercises ``_make_attr_resolver``."""
        return f"{self.name}::{self.amount}"

    #: The method of this model that an export may write as a column.
    lex_export_methods = ("compute_amount_times_count",)

    def compute_amount_times_count(self):
        """A method the model names as an export column."""
        return float(self.amount) * int(self.count)

    def permission_read(self, uc):
        return PermissionResult.allow_all("fast: read-open")

    def permission_edit(self, uc):
        return PermissionResult.allow_all("fast: edit-open")

    # NOTE: ``permission_export`` is intentionally NOT overridden —
    # see the class docstring.

    def permission_create(self, uc):
        return True

    def permission_delete(self, uc):
        return True

    def permission_list(self, uc):
        return True


class ExportSealedItem(LexModel):
    """Cluster 13k: a record's ``state`` decides what it shows, and the default export right applies.

    ``full`` shows everything, ``open`` hides ``secret``, ``sealed`` hides ``amount`` as well, and ``withheld`` may not
    be read at all. ``unsigned`` is ``open`` without who created and edited it.
    """

    name = models.CharField(max_length=200)
    state = models.CharField(max_length=16, default="open")
    amount = models.IntegerField(default=0)
    secret = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return f"Sealed<{self.name}>"

    @property
    def amount_label(self) -> str:
        """A computed column that tells the amount."""
        return f"{self.amount} EUR"

    def permission_read(self, uc):
        if self.state == "withheld":
            return PermissionResult.deny("cluster 13k: withheld")
        hidden = {
            "sealed": {"secret", "amount"}, "full": set(), "unsigned": {"secret", "created_by", "edited_by"},
        }.get(self.state, {"secret"})
        return PermissionResult.allow_all_except(hidden, "cluster 13k: by state")

    def permission_list(self, uc):
        return True


class ExportSealedOrder(LexModel):
    """Cluster 13k: readable and exportable whole, and points at a record that may not be."""

    name = models.CharField(max_length=200)
    item = models.ForeignKey(
        ExportSealedItem, null=True, blank=True, on_delete=models.SET_NULL, related_name="orders",
    )

    class Meta:
        app_label = "lex_app"

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 13k: order read-open")

    def permission_list(self, uc):
        return True


class ExportRuledItem(LexModel):
    """Cluster 13k: a read rule and an export rule that both vary by record.

    ``unread`` hides ``region`` from reading, ``unexported`` hides ``amount`` from exports, ``kept`` may be read but
    not exported.
    """

    name = models.CharField(max_length=200)
    state = models.CharField(max_length=16, default="open")
    amount = models.IntegerField(default=0)
    region = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        app_label = "lex_app"

    def permission_read(self, uc):
        return PermissionResult.allow_all_except({"region"} if self.state == "unread" else set(), "cluster 13k: read")

    def permission_export(self, uc):
        if self.state == "kept":
            return PermissionResult.deny("cluster 13k: kept")
        hidden = {"amount"} if self.state == "unexported" else set()
        return PermissionResult.allow_all_except(hidden, "cluster 13k: export")

    def permission_list(self, uc):
        return True


class _AddedColumns(models.Manager):
    def get_queryset(self):
        return super().get_queryset().annotate(double=models.F("number") * 2)


class ExportActingItem(CalculationModel):
    """Cluster 13l: a model whose methods act. ``DONE`` is what ran, in order."""

    DONE: list = []

    name = models.CharField(max_length=200)
    number = models.IntegerField(default=1)
    order = models.ForeignKey(
        ExportSealedOrder, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
    )

    objects = _AddedColumns()
    lex_export_methods = ("named", "delete", "calculate")

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return f"Acting<{self.name}>"

    def save(self, *args, **kwargs):
        self.DONE.append("save")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        self.DONE.append("delete")
        return super().delete(*args, **kwargs)

    def calculate(self):
        self.DONE.append("calculate")

    def close_books(self):
        self.DONE.append("close_books")
        return "closed"

    @classmethod
    def close_all(cls):
        cls.DONE.append("close_all")

    @staticmethod
    def close_other():
        ExportActingItem.DONE.append("close_other")

    def named(self):
        return f"named {self.name}"

    @property
    def action(self):
        return self.close_books

    @property
    def label(self) -> str:
        return f"label {self.name}"

    @cached_property
    def cached(self) -> str:
        return f"cached {self.name}"

    @property
    def raises(self) -> str:
        raise ValueError("no such rate")

    @property
    def item(self):
        return self.order and self.order.item

    @property
    def items(self) -> list:
        return [self.item, self.item]

    @property
    def orders(self):
        return ExportSealedOrder.objects.filter(pk=self.order_id)

    @property
    def table(self):
        return ExportSealedOrder.objects

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 13l: read-open")

    def permission_export(self, uc):
        return PermissionResult.allow_all("cluster 13l: export-open")

    def permission_list(self, uc):
        return True


class ExportPointer(LexModel):
    """Cluster 13l: read-open, and points at a model whose rights are left to the grants."""

    name = models.CharField(max_length=200)
    item = models.ForeignKey(
        "lex_app.QueryDefaultPermissionItem", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
    )

    class Meta:
        app_label = "lex_app"

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 13l: read-open")

    def permission_list(self, uc):
        return True


SEALED_MODELS = [ExportSealedItem, ExportSealedOrder, ExportRuledItem]
SEALED = "exportsealeditem"
SEALED_ORDER = "exportsealedorder"
RULED = "exportruleditem"
ACTING = "exportactingitem"

ALL_MODELS = [ExportCategory, ExportItem, ExportMaskedItem, FastExportItem]

# URL names expected by ``process_admin_rest_api`` — lowercased model name.
CATEGORY = "exportcategory"
ITEM = "exportitem"
MASKED = "exportmaskeditem"
FAST = "fastexportitem"




class XlsxReportProbe(LexModel):
    """Report-file subject for Cluster 13h — the field-binding contract.

    Downstream apps declare report columns exactly like this — bare
    ``XLSXField(null=True, blank=True)``, no ``max_length`` — and then write
    them from ``calculate()``. Both spellings of the write must work:

    * ``XLSXField.create_excel_file_from_dfs(self.report, ...)`` — the
      historical unbound form used across every Lex app, and
    * ``self.report.create_excel_file_from_dfs(...)`` — the form that reads
      naturally and that customers reach for first.

    The bare declaration is the point: it is what makes ``max_length``
    default-driven rather than caller-supplied.
    """

    name = models.CharField(max_length=200, default="probe")
    report = XLSXField(null=True, blank=True)
    attachment = PDFField(null=True, blank=True)

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:  # pragma: no cover
        return f"XlsxReportProbe<{self.name}>"

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 13h: probe read-open")

    def permission_edit(self, uc):
        return PermissionResult.allow_all("cluster 13h: probe edit-open")
