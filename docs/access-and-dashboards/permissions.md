---
title: Permissions
aliases:
  - "features/access-and-ui/permissions"
---

Lex App provides fine-grained access control through permission methods defined directly on your models. You can control which fields a user can view, edit, or export, which records they can see, and which actions they can perform — all integrated with [Keycloak](https://www.keycloak.org/documentation).

## The UserContext Object

All permission methods receive a `UserContext` dataclass with clean user information:

```python
@dataclass(frozen=True)
class UserContext:
    user: Any              # Django User object
    email: str             # User's email address
    is_authenticated: bool # Is user logged in?
    is_superuser: bool     # Is user a superuser?
    groups: Set[str]       # Group names, e.g. {'admin', 'finance'}
    keycloak_scopes: Set[str]  # Keycloak permission scopes
    user_permissions: tuple    # Keycloak UMA permissions of this request
    client_roles: FrozenSet[str]  # Roles on the app's Keycloak client, e.g. {'admin'}
```

`client_roles` come from the access token of the user's sign-in. A role granted or revoked in Keycloak shows up here
within one access-token lifetime (5 minutes), without signing in again. See
[[access-and-dashboards/sign-in and sessions#Roles and permission changes|Roles and permission changes]].

## Basic Example

```python title="MyModel.py"
from lex.core.models.LexModel import LexModel, UserContext, PermissionResult
from django.db import models


class MyModel(LexModel):
    name = models.CharField(max_length=100)
    sensitive_field = models.CharField(max_length=100)
    owner_email = models.EmailField()

    def permission_read(self, user_context: UserContext) -> PermissionResult:
        if user_context.is_superuser or 'admin' in user_context.groups:
            return PermissionResult.allow_all()
        return PermissionResult.allow_all_except({'sensitive_field'})

    def permission_delete(self, user_context: UserContext) -> bool:
        return user_context.is_superuser or self.owner_email == user_context.email
```

## Permission Methods

### Field-Level (return `PermissionResult`)

| Method                            | Purpose                          |
| --------------------------------- | -------------------------------- |
| `permission_read(user_context)`   | Which fields the user can view   |
| `permission_edit(user_context)`   | Which fields the user can modify |
| `permission_export(user_context)` | Which fields the user can export |

### Action-Level (return `bool`)

| Method                            | Purpose                                     |
| --------------------------------- | ------------------------------------------- |
| `permission_create(user_context)` | Can this user create new instances?         |
| `permission_delete(user_context)` | Can this user delete this instance?         |
| `permission_list(user_context)`   | Can this user list instances of this model? |

> [!note]
> When `permission_create` returns `False`, the API responds with **401 Unauthorized** for unauthenticated requests and **403 Forbidden** for authenticated-but-denied requests — not a generic 400. A 401 means "sign in" (`{"error": "not_authenticated" | "session_expired"}`), a 403 means "not allowed" (`{"code": "permission_denied"}`) and never ends the sign-in, and a 503 `auth_unavailable` means Keycloak could not be reached: retry. See [[access-and-dashboards/sign-in and sessions#For frontends and API clients|For frontends and API clients]].

### What a Create and a Change Check

A create asks `permission_create`, once for the model and once for the filled record; it does not ask `permission_edit`, so check the values a user may set on a new record in `permission_create`.

A change asks these rules:

- `permission_edit` decides about every field that changes, **many-to-many fields included**. Sending the stored value is no change, and the order of related records doesn't matter. A field the user may neither read nor edit is refused whatever value is sent.
- A record the user may not read answers *not found*, and can't be linked to either: a foreign key or a many-to-many field that points at it is answered as if it did not exist. A link that is already there may stay, but the record's name is not shown beside it.
- With multi-table inheritance, a record that is changed or deleted through its parent model keeps the rules of its own model as well.
- The audit entry of a change that failed is shown to whoever may read the record. When several records are changed together and one fails, the entries say so without the reason; the reason is in the server log.

Refusals and switches: see [[reference/Environment Variables#Security]].

### `PermissionResult` Factory Methods

| Method                                      | Behavior                          |
| ------------------------------------------- | --------------------------------- |
| `PermissionResult.allow_all()`              | Allow access to all fields        |
| `PermissionResult.allow_fields({'a', 'b'})` | Allow only specific fields        |
| `PermissionResult.allow_all_except({'x'})`  | Allow all except specified fields |
| `PermissionResult.deny()`                   | Deny access entirely              |
| `PermissionResult.deny_all(reason=None)`    | Deny access entirely with an optional reason string for logging |

### Built-in Helpers

For common patterns, `LexModel` provides ready-made helpers you can call directly from a permission method instead of building a `PermissionResult` by hand:

| Helper                          | What It Does                                                                 |
| ------------------------------- | ---------------------------------------------------------------------------- |
| `allow_all_if_superuser`        | Grant full access when `user_context.is_superuser` is true                   |
| `allow_all_if_in_groups`        | Grant full access when the user is in any of the given groups                |
| `allow_fields_if_owner`         | Grant a field subset when the user owns the record (configurable owner field) |
| `keycloak_fallback`             | Defer to a [Keycloak](https://www.keycloak.org/documentation) scope check    |
| `allow_all_except_sensitive`    | Allow everything except a configured set of sensitive fields                 |

See [[reference/LexModel Internals]] for the full signatures and parameter lists.

## Real-World Examples

### HR Salary Visibility

Only HR managers can see the salary field:

```python title="EmployeeContract.py"
class EmployeeContract(LexModel):
    name = models.CharField(max_length=100)
    role = models.CharField(max_length=100)
    salary = models.DecimalField(max_digits=10, decimal_places=2)

    def permission_read(self, user_context: UserContext) -> PermissionResult:
        if 'hr_manager' in user_context.groups or user_context.is_superuser:
            return PermissionResult.allow_all()
        return PermissionResult.allow_all_except({'salary'})
```

### Expense Reports — Record Ownership

Finance sees all reports, employees only see their own:

```python title="ExpenseReport.py"
class ExpenseReport(LexModel):
    employee_email = models.EmailField()
    amount = models.DecimalField(max_digits=10, decimal_places=2)

    def permission_read(self, user_context: UserContext) -> PermissionResult:
        if 'finance_manager' in user_context.groups:
            return PermissionResult.allow_all()
        if self.employee_email == user_context.email:
            return PermissionResult.allow_all()
        return PermissionResult.allow_fields(set())  # row hidden
```

## Fields Hidden on Some Records

`permission_read` can hide a field on some records and show it on others. The list then leaves the value out record by record. A filter, a sort or a total is different: it is worked out over all records at once, so its answer would depend on values the user may not see.

So a list uses a field in these ways only when the user may read it on **every record they can read**:

- filtering, sorting and ordering, in the grid and in the list's URL
- grouping, pivoting and totals
- [[reference/Grid Filter API|value lists]]
- exports that filter, sort, group or total by it

Otherwise the request is refused with `400` and the code `FILTER_NOT_ALLOWED`. Records the user can't read at all don't count, and neither do the request's own filters: the answer is the same whichever rows are asked for.

```python title="Bonus.py"
class Bonus(LexModel):
    employee = models.CharField(max_length=100)
    department = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    is_confidential = models.BooleanField(default=False)

    def permission_read(self, user_context: UserContext) -> PermissionResult:
        if self.is_confidential and 'hr_manager' not in user_context.groups:
            return PermissionResult.allow_all_except({'amount'})
        return PermissionResult.allow_all()
```

An HR manager can sort by `amount` and total it. For everyone else both are refused as long as there is one confidential bonus. They can still list, filter and group by `employee` and `department`.

A few cases follow from the same rule:

- **Paths through a foreign key**, such as `bonus__amount`: the user must be able to read every record of the other model, and the field on each. The foreign key itself (`bonus`, `bonus__id`) only needs its own field.
- **Sorting by a foreign key** also uses the other model's `Meta.ordering`.
- **`Meta.ordering`** by such a field is replaced by the primary key; nobody asked for it, so nothing is refused.
- **History tables and `as_of`** are judged by every version, so a version that hid the field counts. A field that the history leaves out (`excluded_fields`) is taken from the record as it is now; if that record is gone, the version is withheld.
- **The audit log** can't be filtered or sorted by `payload`.
- **A rule that raises** hides every field, unless `LEX_SEC_FAIL_CLOSED` is off.
- **The global search** looks only at fields the API gives out as they are stored, and finds a record only by text that the record shows to the user.
- **A record that shows the user nothing**, by `permission_read` or by an overridden `can_read`, is no record of theirs: it is in no count, group or total.
- **An order by the model's own key** always works, also when that key is a link to a parent model.

If your users need to total or sort by such a field, you can:

- hide the whole record instead of the field (`PermissionResult.deny()`), so that the remaining records can be totalled
- move the field to a model of its own, with its own `permission_read`
- decide by user, not by record: a rule that shows the field on every record lets the list use it

**What it costs:** a request that filters, sorts, groups or totals by a field asks your rule for every record of the model, once per request, and for a path through a foreign key for every record of the other model. 20,000 records take about 0.4 seconds with a simple rule. Keep `permission_read` free of queries, and prefer a rule that decides by user where the table is large. A list that only pages asks no more than before.

Models that keep the default `permission_read` and `can_read` are not affected. `LEX_SEC_FILTERS=false` switches the check off; see [[reference/Environment Variables#Security]].

## Records Reached Another Way

The rule for a record holds wherever the record appears, not only in its own table:

- **An overridden `can_read`** counts beside `permission_read`. A record it shows nothing of doesn't exist for the user: its page, its history and its audit entries answer as for a missing record, and lists and value lists show its key instead of its name.
- **A record of a model that inherits from another model** is also a row of that parent model. If the user may not read the record, the parent's list, page and history don't show it either.
- **A new link** to a record the user may not read is refused as if the record didn't exist. A link that is already there may stay.
- **Superusers and API keys** have no grants of their own in many projects. They may link to, see the names of and filter by related records whose own model keeps the default permissions. Only the rule of that model counts here, not the rule of a model that inherits from it.

`LEX_SEC_NOT_FOUND=false` switches this off, except for the audit entries, which follow `LEX_SEC_READ_SURFACES`.

## What an Export Contains

An export contains what the user may both **read and export**. `permission_export` narrows `permission_read`, it never widens it:

- A record the user may not read is left out.
- A record the user may read but not export comes with its key alone, and with `created_by` and `edited_by` where the user may read them. So without the export right, the file lists only the keys of records you may read. If none of the chosen columns is a key, it is added in front. Groups and totals leave such a record out.
- A cell is blank where its record hides the field from reading or from exports. If no record shows the field, a grid export leaves the column out.
- Columns through a foreign key, such as `bonus.amount`, go by the rules of the record they come from. A related record the user may not read and export is written as its key instead of its name. Where a related record may hide something, a column with the name of the key, such as `bonus_id`, holds the key; ask for `bonus` to get the name.
- Groups, pivots and totals by a field that some records keep out of exports are refused with `400` and `FILTER_NOT_ALLOWED`.
- A computed column (a property of the model, or a method named in `lex_export_methods`, that no serializer declares) is written only for records that hide nothing, because it may tell a hidden value.
- A property that returns another record follows that record's rules, as a foreign key does. A property that returns a plain value it took from another record is written as it is: your code decides what it tells. Return the record itself, or leave such a property out, if the value isn't for everyone.

History tables and `as_of` exports go by each version's own values. An export right on the history table counts for the versions, one on the model for both. `LEX_SEC_READ_SURFACES=false` lets the export right decide alone.

## Keycloak Integration

By default, permission methods fall back to Keycloak scopes. After running `lex init`, your project models are synced to Keycloak as Resources and your permission methods are registered as Scopes. Manage permissions at [Excellence Cloud](https://excellence-cloud.de).

Only models defined in your project are synced — Django built-ins (`auth`, `admin`, etc.), Lex framework models, and any third-party package models are automatically excluded.

Lex App also ignores Keycloak's built-in client-management roles during this sync. If an older version created policies for those roles, rerun `lex init` after upgrading and it will clean up the stale policies for you.

You can also use Keycloak scopes directly in your custom logic:

```python
def permission_read(self, user_context: UserContext) -> PermissionResult:
    if 'read' in user_context.keycloak_scopes:
        return PermissionResult.allow_all()
    return PermissionResult.deny("No read permission in Keycloak")
```

> [!note]- Migrating from V1?
> If you're coming from `ModificationRestriction`:
>
> | Aspect      | V1 (Old)                                 | Current                          |
> | ----------- | ---------------------------------------- | -------------------------------- |
> | Approach    | Separate `ModificationRestriction` class | Permission methods on your model |
> | User info   | Raw `user` object + `violations` list    | Clean `UserContext` dataclass    |
> | Granularity | Model-level only                         | Field-level and row-level        |
> | Keycloak    | Manual integration                       | Built-in scope resolution        |
>
> Remove `ModificationRestriction` class definitions, remove `modification_restriction = MyRestriction()`, and add `permission_*` methods directly to your model. Run `lex init` to sync to Keycloak.

## Authentication Architecture

Lex App uses [Keycloak](https://www.keycloak.org/documentation) as its identity provider. Users authenticate once via OIDC (OpenID Connect), and the session is shared across the entire application — including embedded [[access-and-dashboards/streamlit/index|Streamlit dashboards]]. How long a sign-in lasts, and what ends it, is on [[access-and-dashboards/sign-in and sessions|Sign-in & Sessions]].

The frontend authentication flow:

```mermaid
sequenceDiagram
    participant User
    participant App as Lex App Frontend
    participant API as Lex App Backend
    participant KC as Keycloak

    User->>App: Opens application
    App->>API: GET /api/user/
    alt Not authenticated
        API-->>App: 401 Unauthorized
        App->>KC: Redirect to OIDC login
        KC-->>App: Redirect back with session
        App->>API: GET /api/user/ (with session)
    end
    API-->>App: User info + roles + scopes
    App->>App: Render UI with permissions applied
```

The `SessionAuthGate` component handles this transparently — including redirect-loop protection, automatic retries, and a clear unauthorized page for users without assigned roles.

For non-browser clients (for example scripts, integrations, or dashboards calling the API directly), you can authenticate with an `Authorization: Bearer <access token>` header. Lex App will resolve roles and scopes from that token even when there is no browser session. Only access tokens are accepted; an ID token is refused.

For the embedded Quackback feedback widget, Lex App exposes `POST /api/quackback-widget-token` for logged-in users. It returns a short-lived (5-minute) `ssoToken` carrying the user's id, email, and name, signed with `QUACKBACK_WIDGET_SECRET`, so the widget can identify the user without a second login. The frontend wires this up automatically — you only need to set the secret.

### Access Scopes

Permissions are enforced across 6 scopes:

| Scope      | What It Controls                          |
| ---------- | ----------------------------------------- |
| **read**   | Which fields a user can view              |
| **edit**   | Which fields a user can modify            |
| **export** | Which fields appear in exports            |
| **create** | Whether a user can create new records     |
| **delete** | Whether a user can delete records         |
| **list**   | Whether a user can view the model's table |

These scopes are synced to Keycloak when you run `lex init`, enabling centralized policy management.

## In the Frontend

Permissions are enforced at every layer:

- **Grid cells** — fields the user can't read are hidden; fields they can't edit are read-only
- **Action buttons** — the Create and Delete buttons are hidden if the user doesn't have those permissions
- **Inline editing** — attempting to edit a restricted field shows it as disabled
- **Exports** — records the user can't read are left out of the file, and so are the values they can't both read and export

See [[using-the-app/the-grid/index|The Grid]] for how permissions appear in the user interface.
