"""
Shared models for Cluster 14 — AG Grid Query Endpoint.

``QueryItem`` carries one field per "interesting" filter type so a
single model covers the full AG Grid filter contract:

    * ``name``              CharField            → text filter
    * ``amount``            DecimalField         → number filter + Decimal coercion
    * ``count``             IntegerField         → number filter + int coercion
    * ``is_active``         BooleanField         → bool coercion
    * ``status``            CharField(choices)   → set filter + ``__in``
    * ``created_on``        DateField            → date filter + ``_parse_ag_date``
    * ``created_at_ts``     DateTimeField        → date-with-time filter
                                                    + ``_parse_ag_datetime``
                                                    + ``_ag_filter_has_time``
    * ``metadata``          JSONField            → JSON lookup path
    * ``category``          ForeignKey           → group / pivot / sort through
                                                    a relational field
    * ``note``              CharField(null=True) → blank-folding ("" and NULL
                                                    are the same bucket)
    * ``ratio``              FloatField           → refused by filter_values
                                                    (continuous, no value list)
    * ``api_key``           CharField             → credential-shaped name,
                                                    refused by filter_values
                                                    whatever the serializer
    * ``summary``           TextField             → long text: a text condition
                                                    only, no value list

``QueryMaskedItem`` overrides ``can_read`` to hide ``category`` per row
(cluster 14g's per-row field-masking fixture: 14.62, 14.65).

``QueryOpenItem`` overrides neither ``permission_read`` nor ``can_read`` at
all -- cluster 14g's "default permissions" fixture (14.64, 14.68, 14.69):
the read filter and the serializer both fall through to allow-everything, so
a database count is exact without any row-by-row check.

``QueryLedgerEntry`` points at ``QueryLedger`` through ``to_field="number"``,
so its foreign-key column stores a ledger's number, not its primary key
(14.76).

Rule #3: no cross-cluster imports — stood up fresh here.
"""

from __future__ import annotations

from django.db import models
from lex.core.models.LexModel import LexModel, PermissionResult

QUERY_STATUS_ACTIVE = "active"
QUERY_STATUS_ARCHIVED = "archived"
QUERY_STATUS_DRAFT = "draft"
QUERY_STATUS_CHOICES = [
    (QUERY_STATUS_ACTIVE, "Active"),
    (QUERY_STATUS_ARCHIVED, "Archived"),
    (QUERY_STATUS_DRAFT, "Draft"),
]


class QueryCategory(LexModel):
    """FK target used by grouping / pivot / sort scenarios."""

    name = models.CharField(max_length=64)

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return f"QCat<{self.name}>"

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 14: category read-open")

    def permission_edit(self, uc):
        return PermissionResult.allow_all("cluster 14: category edit-open")

    def permission_create(self, uc):
        return True

    def permission_delete(self, uc):
        return True

    def permission_list(self, uc):
        return True


class QueryItem(LexModel):
    """Wide row — one field per filterable type."""

    name = models.CharField(max_length=200)
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    count = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)
    status = models.CharField(
        max_length=16, choices=QUERY_STATUS_CHOICES, default=QUERY_STATUS_ACTIVE,
    )
    created_on = models.DateField(null=True, blank=True)
    created_at_ts = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    category = models.ForeignKey(
        QueryCategory,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="items",
    )
    note = models.CharField(max_length=200, null=True, blank=True, default="")
    ratio = models.FloatField(default=0.0)
    api_key = models.CharField(max_length=64, blank=True, default="")
    summary = models.TextField(blank=True, default="")

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return self.name

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 14: item read-open")

    def permission_edit(self, uc):
        return PermissionResult.allow_all("cluster 14: item edit-open")

    def permission_create(self, uc):
        return True

    def permission_delete(self, uc):
        return True

    def permission_list(self, uc):
        return True


class QueryMaskedItem(LexModel):
    """``category`` is hidden via ``can_read`` whenever ``visible`` is False.

    Cluster 14g's per-row field-masking fixture: ``permission_read`` is kept
    permissive (every row stays visible to the grid) while ``can_read`` --
    which ``to_representation`` always tries first -- excludes ``category``
    on masked rows. This is what ``filter_values`` must mirror: masked rows
    must not contribute to ``category``'s counts, and a foreign key only a
    masked row refers to must not get that row's name as its label.
    """

    name = models.CharField(max_length=200)
    visible = models.BooleanField(default=True)
    category = models.ForeignKey(
        QueryCategory,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="masked_items",
    )

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return self.name

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 14g: masked item read-open")

    def can_read(self, request):
        if self.visible:
            return True
        return {"id", "name", "visible"}  # category excluded on masked rows

    def permission_edit(self, uc):
        return PermissionResult.allow_all("cluster 14g: masked item edit-open")

    def permission_create(self, uc):
        return True

    def permission_delete(self, uc):
        return True

    def permission_list(self, uc):
        return True


class QueryOpenItem(models.Model):
    """A plain Django model -- no ``LexModel``, so no ``permission_read`` /
    ``can_read`` at all, inherited or otherwise.

    Cluster 14g's "declares neither" fixture (14.64, 14.68, 14.69). This has
    to NOT be a ``LexModel`` subclass: a LexModel that simply skips
    overriding ``permission_read`` still has it, inherited and unchanged --
    which is the OTHER case ``uses_default_read_permission`` covers (the
    literal-identity one), and which the row filter's
    ``_get_default_permission_target`` fast path reads Keycloak UMA
    ``request.user_permissions`` for, excluding every row for a plain test
    user who carries none. Only a model with no such method at all --
    ``_get_capabilities`` reporting both flags False -- reaches
    ``_handle_lexmodel_default``'s generic "allow by default" fallthrough
    and ``LexSerializer.readable_field_names``'s "all fields" fallthrough:
    so a database aggregate already answers exactly what the grid shows,
    with no per-row scan and no permission-check warnings.
    """

    name = models.CharField(max_length=200)
    status = models.CharField(
        max_length=16, choices=QUERY_STATUS_CHOICES, default=QUERY_STATUS_ACTIVE,
    )

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return self.name


class QueryDefaultPermissionItem(LexModel):
    """A real LexModel that overrides NEITHER ``permission_read`` NOR
    ``can_read`` -- both stay the literal inherited default.

    Cluster 14g's "default permissions, through the real endpoint" fixture
    (14.69), distinct from ``QueryOpenItem``: that one has no such methods
    AT ALL (a plain Django model), which is ``uses_default_read_permission``'s
    OTHER True branch. This one exercises the identity branch -- the row
    filter's ``_get_default_permission_target`` fast path, keyed on Keycloak
    UMA ``request.user_permissions`` -- which needs a real-looking global
    read grant to show any rows at all for a test user who otherwise carries
    none; see ``_grant_global_read`` in the test file.
    """

    name = models.CharField(max_length=200)
    status = models.CharField(
        max_length=16, choices=QUERY_STATUS_CHOICES, default=QUERY_STATUS_ACTIVE,
    )
    category = models.ForeignKey(
        QueryCategory,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="default_perm_items",
    )

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return self.name


class QueryScopedFieldItem(LexModel):
    """``permission_read`` always allows the ROW but excludes
    ``secret_field`` unless the caller's Keycloak scopes include ``"read"``;
    ``can_read`` is left at the LexModel default (unoverridden).

    Cluster 14g's API-key parity fixture (14.75). ``permission_read`` being
    an override (not the literal default) keeps the row filter off its
    restrictive UMA fast path regardless of auth method -- ``allow_fields``
    always sets ``allowed=True``, so the row is never excluded either way --
    which isolates the thing actually under test: whether ``filter_values``
    counts ``secret_field`` for an API-key caller exactly where the list
    shows it. Both take the serializer's per-row read decision, which reuses
    the read filter's answer for the row.
    """

    name = models.CharField(max_length=200)
    secret_field = models.CharField(max_length=64, blank=True, default="classified")

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return self.name

    def permission_read(self, uc):
        if "read" in uc.keycloak_scopes:
            return PermissionResult.allow_all("cluster 14g: read scope present")
        return PermissionResult.allow_fields({"id", "name"}, "cluster 14g: read scope absent")

    def permission_edit(self, uc):
        return PermissionResult.allow_all("cluster 14g: scoped item edit-open")

    def permission_create(self, uc):
        return True

    def permission_delete(self, uc):
        return True

    def permission_list(self, uc):
        return True


class QueryLedger(LexModel):
    """A foreign-key target reached by ``number``, a unique column that is
    not its primary key. A ledger named ``unprintable`` has a ``__str__``
    that raises, as a broken project ``__str__`` would.
    """

    number = models.IntegerField(unique=True)
    name = models.CharField(max_length=64)

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        if self.name == "unprintable":
            raise ValueError("cluster 14g: this ledger cannot be printed")
        return f"Ledger<{self.name}>"

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 14g: ledger read-open")

    def permission_edit(self, uc):
        return PermissionResult.allow_all("cluster 14g: ledger edit-open")

    def permission_create(self, uc):
        return True

    def permission_delete(self, uc):
        return True

    def permission_list(self, uc):
        return True


class QueryLedgerEntry(LexModel):
    """Points at a ledger by its ``number`` (``to_field``), not its primary key."""

    name = models.CharField(max_length=64)
    ledger = models.ForeignKey(
        QueryLedger,
        to_field="number",
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="entries",
    )

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return self.name

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 14g: ledger entry read-open")

    def permission_edit(self, uc):
        return PermissionResult.allow_all("cluster 14g: ledger entry edit-open")

    def permission_create(self, uc):
        return True

    def permission_delete(self, uc):
        return True

    def permission_list(self, uc):
        return True


def _open(cls):
    cls.permission_read = lambda self, uc: PermissionResult.allow_all("cluster 14f")
    cls.permission_edit = lambda self, uc: PermissionResult.allow_all("cluster 14f")
    cls.permission_create = lambda self, uc: True
    cls.permission_delete = lambda self, uc: True
    cls.permission_list = lambda self, uc: True
    return cls


@_open
class PolicyOwner(LexModel):
    """Cluster 14f: related model; ``internal_code`` is never serialized."""

    name = models.CharField(max_length=200)
    is_active = models.BooleanField(default=True)
    internal_code = models.CharField(max_length=50, blank=True, default="")

    class Meta:
        app_label = "lex_app"


@_open
class PolicyItem(LexModel):
    """Cluster 14f: ``salary`` exists on the model but no serializer returns it."""

    name = models.CharField(max_length=200)
    salary = models.IntegerField(default=0)
    owner = models.ForeignKey(
        PolicyOwner, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="items", limit_choices_to={"is_active": True},
    )

    class Meta:
        app_label = "lex_app"


@_open
class PolicyOpenItem(LexModel):
    """Cluster 14f: opts out of the filter allow-list."""

    name = models.CharField(max_length=200)
    hidden_score = models.IntegerField(default=0)
    lex_filterable_fields = "__all__"

    class Meta:
        app_label = "lex_app"


from rest_framework import serializers as _drf  # noqa: E402


class _PolicyOwnerSerializer(_drf.ModelSerializer):
    class Meta:
        model = PolicyOwner
        fields = ["id", "name"]


class _PolicyItemSerializer(_drf.ModelSerializer):
    class Meta:
        model = PolicyItem
        fields = ["id", "name", "owner"]


class _PolicyOpenItemSerializer(_drf.ModelSerializer):
    class Meta:
        model = PolicyOpenItem
        fields = ["id", "name"]


PolicyOwner.api_serializers = {"default": _PolicyOwnerSerializer}
PolicyItem.api_serializers = {"default": _PolicyItemSerializer}
PolicyOpenItem.api_serializers = {"default": _PolicyOpenItemSerializer}


class QuerySealedItem(LexModel):
    """Cluster 14n: a record's ``state`` decides what it shows.

    ``open`` shows everything, ``sealed`` hides ``amount`` and ``region``, ``withheld`` may not be read at all, and
    for ``broken`` the rule raises. ``empty`` may be read but shows no field, which hides the record as well.
    """

    name = models.CharField(max_length=200)
    state = models.CharField(max_length=16, default="open")
    amount = models.IntegerField(default=0)
    region = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return self.name

    def permission_read(self, uc):
        if self.state == "broken":
            raise RuntimeError("cluster 14n: this rule cannot answer")
        if self.state == "withheld":
            return PermissionResult.deny("cluster 14n: withheld")
        if self.state == "empty":
            return PermissionResult.allow_fields(set(), "cluster 14n: empty")
        if self.state == "sealed":
            return PermissionResult.allow_all_except({"amount", "region"}, "cluster 14n: sealed")
        return PermissionResult.allow_all("cluster 14n: open")

    def permission_list(self, uc):
        return True


class QuerySealedOrder(LexModel):
    """Cluster 14n: readable whole, and points at a record that may not be."""

    name = models.CharField(max_length=200)
    item = models.ForeignKey(
        QuerySealedItem, null=True, blank=True, on_delete=models.SET_NULL, related_name="orders",
    )

    class Meta:
        app_label = "lex_app"

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 14n: order read-open")

    def permission_list(self, uc):
        return True


class QueryOwnCanReadItem(LexModel):
    """Cluster 14p: the default ``permission_read``, and a ``can_read`` of its own that hides whole records."""

    name = models.CharField(max_length=200)
    state = models.CharField(max_length=16, default="open")
    amount = models.IntegerField(default=0)

    class Meta:
        app_label = "lex_app"

    def can_read(self, request):
        return set() if self.state == "sealed" else True

    def permission_list(self, uc):
        return True


class QueryBothRulesItem(LexModel):
    """Cluster 14p: a ``permission_read`` that shows every record, and a ``can_read`` that hides whole records."""

    name = models.CharField(max_length=200)
    state = models.CharField(max_length=16, default="open")
    amount = models.IntegerField(default=0)

    class Meta:
        app_label = "lex_app"

    def permission_read(self, uc):
        return PermissionResult.allow_all("cluster 14p: open")

    def can_read(self, request):
        return set() if self.state == "sealed" else True

    def permission_list(self, uc):
        return True


class QueryAsset(LexModel):
    """Cluster 14p: ordered by name, which a sealed record hides together with its amount."""

    name = models.CharField(max_length=200)
    state = models.CharField(max_length=16, default="open")
    amount = models.IntegerField(default=0)

    class Meta:
        app_label = "lex_app"
        ordering = ["name"]

    def permission_read(self, uc):
        hidden = {"name", "amount"} if self.state == "sealed" else set()
        return PermissionResult.allow_all_except(hidden, "cluster 14p: by state")

    def permission_list(self, uc):
        return True


class QueryBuilding(QueryAsset):
    """Cluster 14p: its key is the link to its asset."""

    floors = models.IntegerField(default=1)

    class Meta:
        app_label = "lex_app"


class _Doubled(models.Manager):
    def get_queryset(self):
        return super().get_queryset().annotate(doubled=models.F("amount") * 2)


class QueryDoubledItem(LexModel):
    """Cluster 14p: its manager adds a value worked out from a field that some records hide."""

    name = models.CharField(max_length=200)
    state = models.CharField(max_length=16, default="open")
    amount = models.IntegerField(default=0)
    api_key = models.CharField(max_length=64, blank=True, default="")

    objects = _Doubled()

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return f"Doubled {self.pk}"

    def permission_read(self, uc):
        return PermissionResult.allow_all_except({"amount"} if self.state == "sealed" else set(), "cluster 14p")

    def permission_list(self, uc):
        return True


class QueryChoice(LexModel):
    """Cluster 14p: ``grade`` is hidden on a sealed record, and a gone one is not read at all."""

    name = models.CharField(max_length=20)
    grade = models.IntegerField(default=0)
    active = models.BooleanField(default=True)

    class Meta:
        app_label = "lex_app"

    def permission_read(self, uc):
        if self.name.startswith("gone"):
            return PermissionResult.deny("cluster 14p")
        return PermissionResult.allow_all_except({"grade"} if self.name.startswith("sealed") else set(), "cluster 14p")

    def permission_list(self, uc):
        return True


def _best_choices() -> dict:
    return {"grade": 77}


class QueryChooser(LexModel):
    """Cluster 14p: links to choices by a condition on the hidden field, written in the three ways Django knows."""

    choice = models.ForeignKey(QueryChoice, null=True, on_delete=models.CASCADE, related_name="+",
                               limit_choices_to={"grade__gte": 10, "active": True, "name__in": ["open", "sealed", "gone"]})
    best = models.ForeignKey(QueryChoice, null=True, on_delete=models.CASCADE, related_name="+",
                             limit_choices_to=_best_choices)
    other = models.ForeignKey(QueryChoice, null=True, on_delete=models.CASCADE, related_name="+",
                              limit_choices_to=models.Q(grade=88))

    class Meta:
        app_label = "lex_app"


ALL_MODELS = [
    QueryCategory, QueryItem, QueryMaskedItem, QueryOpenItem,
    QueryDefaultPermissionItem, QueryScopedFieldItem, QueryLedger, QueryLedgerEntry,
]
POLICY_MODELS = [PolicyOwner, PolicyItem, PolicyOpenItem]
SEALED_MODELS = [QuerySealedItem, QuerySealedOrder]
READ_RULE_MODELS = [QueryOwnCanReadItem, QueryBothRulesItem, QueryAsset, QueryBuilding, QueryDoubledItem,
                    QueryChoice, QueryChooser]
SEALED_ITEM = "querysealeditem"
SEALED_ORDER = "querysealedorder"
POLICY_ITEM = "policyitem"
POLICY_OWNER = "policyowner"
POLICY_OPEN = "policyopenitem"

# URL names expected by ``process_admin_rest_api`` — lowercased model name.
CATEGORY = "querycategory"
ITEM = "queryitem"
MASKED_ITEM = "querymaskeditem"
OPEN_ITEM = "queryopenitem"
DEFAULT_PERM_ITEM = "querydefaultpermissionitem"
SCOPED_FIELD_ITEM = "queryscopedfielditem"
LEDGER_ENTRY = "queryledgerentry"

