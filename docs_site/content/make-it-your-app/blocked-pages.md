---
title: "Pages a user can't open"
description: "What a user sees on a page they may not open, a page that looks missing instead, and where Sign out leads."
api:
  - "ui.frame"
---

A few arguments of `ui.frame(...)` decide what a user sees on a page they may not open, and where
**Sign out** leads. The navigation, the header and the rest of the frame are on
[Navigation, header and menu](/make-it-your-app/navigation).

## When a user may not see a page

A page whose `requires=` the user does not meet shows RFDS's access-denied notice instead of its
content, inside the frame. Two arguments word it for your project:

- **`denied=`** is the sentence the user reads, instead of RFDS's. A rule that refuses with a
  sentence of its own shows that sentence instead.
- **`request_access=`** adds a **Request access** link: a page (a `@ui.page` or a
  `ui.reflex_page`, without route arguments), or an `https://` or `mailto:` address.

The notice's **Switch account** link, to sign in as someone else, goes to the sign-out address
(below). The page a refused load goes to shows the same notice, with the refusal's own sentence.

### Refused pages that look missing

Some applications must not even say that a page exists. With **`denied_as_missing=True`**, a
page the user may not open - by a permission or by a rule - looks exactly like a page that does
not exist: lex-app's "Page not found", with a link to the overview. The browser tab's title, the
breadcrumbs and the navigation entry give nothing away either.

```python
ui.frame(denied_as_missing=True)
```

- Whether the person may open the page is decided on the server, by the event that opens every lex.ui
  page as the browser arrives, and the browser is told only yes or no, never a rule's sentence.
- The tab's title is decided as lex-app starts the app, so it gives nothing away whatever the order
  your structure imports its raw `lex_page` modules and calls `ui.frame()` in.
- A refused load goes to lex-app's error page (`/ui-error`) as a record that is not found does
  (`ui.NotFound`): the browser is told only that the page is missing, never the refusal's sentence, and
  the page shows "Page not found" with the not-found page's sentence and tab title. So a refused load
  and a missing record look the same; the address is `/ui-error` for both.
- lex-app adds its own not-found page for addresses that match no page, so a missing page and a
  refused one look the same. A project that adds its own `404` page keeps it.
- `denied=` and `request_access=` word a notice this never shows, so they are refused beside it.
- The name shares its stem with `denied=`. The earlier name, `refused_as_missing=`, is refused
  with the argument to write.

```md alert warning
This hides a page from the screen, not from someone who reads the app's code: every page's code is
in the app the browser loads. What a page shows is still guarded by its loads' and handlers'
`requires=`.
```

## Where Sign out leads

**`sign_out=`** is where the user menu's **Sign out** leads, and where **Switch account** goes: a
page, or an `https://` address. By default it is lex-app's `/logout`, which ends the dashboard's
sign-in and lex-app's. An address of your own should end at lex-app's sign-out too, or the
dashboard's sign-in lasts until it expires.

A route is never written as text in `ui.frame`: `request_access="/help"` is refused, with a sentence
asking for the page itself.

### The next user of a browser tab

Reflex keeps a browser tab's states on the server under a client token that the tab keeps, and a
sign-in does not change it. So the server checks, before every event, whom the tab's states were
filled for. When it is another person, before their first event runs:

- **every state of the tab starts over** - lex.ui's and your own raw `rx.State` fields alike, such as
  a record a load filled, and the value a cached `@rx.var` computed for the last person. The tab's links to Reflex's shared states (`rx.SharedState`) end, so a
  shared state stops sending its changes to the tab; link again in a handler of the new person. The
  shared states themselves are shared by design and stay as they are;
- **the last person's running jobs stop** and write, say and mark nothing more on the tab - no
  progress, line, result, toast, refusal or ending card, no `on_end` - in whichever server process
  they run;
- **what the server kept for the tab goes**: [private values](/long-running-work/private-results)
  (`keep=True` ones too), [workspace](/long-running-work/workspace) areas and the files staged in
  them, open reviews, followed runs, a queue's rows, the lines handlers said and the rows a table
  kept;
- **the page opens as a new visit**, even at the same address.

This holds however the last sign-in ended: lex-app's `/logout`, a sign-out page of your own,
lex-app's own sign-out around a framed dashboard, or a sign-in that timed out. A page loaded with no
sign-in at all gets no state before the round trip through lex-app. The same person signing in
again keeps the tab as it was.

A sign-out page of your own should still end lex-app's sign-in, with one of:

- **`/logout`**: send the browser there last (a link to `/logout`, or the event `LexUser.sign_out`
  from `lex.lex_app.reflex`).
- **`session.navigate(url, new_tab_token=True)`** from `lex.lex_app.reflex`, returned from a
  handler, for a sign-out somewhere else: the tab forgets its token, then loads `url` as a whole
  page.

```python
import reflex as rx

from lex.lex_app.reflex import session


class PortalSignOut(rx.State):
    @rx.event
    def leave(self):
        return session.navigate("https://portal.example.com/sign-out", new_tab_token=True)
```
