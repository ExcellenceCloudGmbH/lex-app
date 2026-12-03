---
title: "Respond to a click"
description: "A handler that runs when the user clicks."
api:
  - "@ui.action"
  - "ui.keys"
---

`@ui.action` marks a short handler - under about a second - that runs when the user clicks a
button. You write a plain function; lex-app runs it as the user, checks what it requires, tells
the user when it fails, and refreshes the tables of its state when it succeeds.

## An action that can say no

```python exec
from lex import ui
from docs_site.sandbox.models import Fund


class Sizes(ui.State):
    @ui.rows
    def rows(self):
        return self.api.all(Fund, ordering="name")

    @ui.action(requires=ui.edit(Fund))
    def grow(self, pk: int):
        fund = self.api.get(Fund, pk)
        if fund["status"] == "closed":
            raise ui.Refuse(f"{fund['name']} is closed; its size cannot change.")
        self.api.update(Fund, pk, {"size": fund["size"] + 10_000_000})
        return ui.toast(f"{fund['name']} grew by 10 million.", tone="success")
```

```python
from lex import ui
from myproject.models import Fund


class Sizes(ui.State):
    @ui.rows
    def rows(self):
        return self.api.all(Fund, ordering="name")

    @ui.action(requires=ui.edit(Fund))
    def grow(self, pk: int):
        fund = self.api.get(Fund, pk)
        if fund["status"] == "closed":
            raise ui.Refuse(f"{fund['name']} is closed; its size cannot change.")
        self.api.update(Fund, pk, {"size": fund["size"] + 10_000_000})
        return ui.toast(f"{fund['name']} grew by 10 million.", tone="success")
```

```python demo
ui.table(
    Sizes.rows,
    columns=["name", "status", ui.column("size", kind="money", currency="currency")],
    row_actions=lambda row: [ui.button("Add 10 million", Sizes.grow, row["id"])],
)
```

Click **Add 10 million** on an open fund: a toast confirms it and the size in the table goes up.
On Northbridge Growth I, which is closed, the action raises `ui.Refuse`, and its sentence is shown
to you as written. As a Viewer, the action does not run at all: `requires=ui.edit(Fund)` is not
met, and the message says you are not permitted to do this.

## What `requires=` does

`requires=` names what the user must be granted for the handler to run: `ui.read(Model)`,
`ui.create(Model)`, `ui.edit(Model)`, `ui.delete(Model)`, `ui.permission(...)`, `ui.signed_in`, or
a list of them, all of which must hold. If the user lacks one, the body never runs.

It also decides whether the body may query the database directly. Without `requires=`, a handler
reaches data only through `self.api`, which applies lex-app's field and row rules as the user; a
direct query fails with an error that says so. With `requires=`, direct queries are allowed, and
records written that way name the user as their creator or editor.

## How it runs

- The body runs in a worker thread, not on the server's event loop, on the live state. While it
  runs, the same user's other clicks wait, so keep it short: work that takes longer belongs in a
  [`@ui.job`](/long-running-work/jobs). In development, an action that takes over a second logs a
  warning saying so.
- The values after the handler in `ui.button("Add 10 million", Sizes.grow, row["id"])` are passed
  to it. They come back from the browser, so check them in the handler.
- One handler cannot call another. Calling an action from a body (`self.grow(...)`) fails with
  an error saying so; calling a load or a job does nothing at all, and only `lex reflex check`
  reports it. Put shared work in a method whose name starts with `_` and call it from both.
- When it succeeds, the tables that read this state's `@ui.rows` handlers read again.

## When it fails

If the body raises, the state's fields go back to what the browser last saw, and the user is told:

- `raise ui.Refuse("...")` is an expected refusal. Its sentence is shown as written, and nothing
  is logged. `title=` adds a short heading: `ui.Refuse("No order in this region has an invoice.",
  title="Nothing to export")` is a warning toast whose first line is the title and whose second is
  the sentence. A form's handler shows its refusal in the form instead, above the submit button
  ([Ask for input with a form](/let-people-act/forms#when-the-handler-says-no)); an action that a button's `ask=` dialog runs
  shows it in the dialog, which stays open until the action succeeds. A refusal is a refusal whatever its words:
  `ui.Refuse("")` (a reason field that happens to be empty) says lex-app's standard sentence, "This cannot be
  done.", and `ui.Refuse("", title="Nothing to export")` says its title.
- **A refusal can offer a way on**: `ui.Refuse("Your session has ended.", action=ui.button("Reload page",
  Desk.reload_page))`. The button is drawn wherever the refusal shows: in the toast of a press, in a form's
  refusal above its submit button, in a table whose read it refused (beside **Try again**), in a section or a
  dashboard's part whose load it refused, and on a page a [rule](/who-can-do-what/permissions#a-rule-of-your-own)
  refused. It is written as a toast's button is ([a button in a toast](/let-people-act/buttons-and-links#a-button-in-a-toast)): an
  `@ui.action` or `@ui.job`, asking nothing first (no `confirm=`, `ask=` or `opens=`), its values plain - text,
  numbers, true/false. It runs as its button would, on the server: the browser sends only where the refusal is
  shown, the server runs the handler it noted with the refusal, and the handler asks its own `requires=`. A page's
  load that is refused goes to the error page, which shows the sentence and **Try again** and leaves the button
  out: the error page is not the page the button belongs to.

  The button lives only while its refusal is shown there. The server runs it **once**: the press takes it, and a
  second press runs nothing. It runs only on the page it was offered on and for the person it was offered to. Opening
  another page - or the same one anew - takes every button of the last page, except that of a form declared
  `ui.form(keep=True)`, whose refusal stays with it. A new run of the part's load, a table's read that succeeds, the
  form sent again and a page whose rule now grants take the button of that place. A toast's button lives as long
  as its toast, one at a time: closing the toast takes it, and so do the next press on the page (any action or job
  starting) and the next refusal shown as a toast. A toast closed without a word to the server (the tab closed) leaves
  it until one of those, or the next page opened - and still at most once.
- If lex-app's API refuses a call because the request is wrong (a 4xx answer), the API's reason
  is shown; if it refuses for lack of permission, the user is told they are not permitted to do
  this, and when their sign-in has ended (a 401), that it has ended and to sign in again. An answer
  that is not lex-app's own words (a proxy's page in front of it) is never shown: the user reads
  that the request was refused, with its status. `ui.ApiError` is that refusal, with `.status`,
  `.denied` and `.detail`, for a handler that wants to catch it.
- Anything else is logged, and the user sees "Something went wrong" with a reference to find the
  log entry by.

```md alert warning
Only the state's fields are put back. A record the handler already wrote through `self.api`
before it failed stays written.
```

## What it returns

An action returns nothing, or one or a list of these:

| Return | What happens |
| --- | --- |
| `ui.toast("Saved.", tone="success")` | a short message; tones are info, success, warning, error; `description=` adds a second line; `link=` adds a button ([below](/let-people-act/clicks#a-toast-that-opens-something)) |
| `ui.goto("/funds/7")` | the browser goes to that page; `replace=True` replaces the current entry in its history. It takes a path of the dashboards, a query of the page (`"?step=2"`) or an `http://`/`https://` address; anything else - `javascript:`, `mailto:`, `//host`, an address with a tab or newline - is refused when the handler returns it, so an address from your data never runs as script |
| `ui.download(data=..., filename="x.csv")` | the user gets a file, or `ui.download(url=...)` for one at an address (a path or `http(s)://`, as `ui.goto`); the file's name tells the browser what it is (`report.pdf` is a PDF) |
| `ui.refresh(Other.rows)` | the tables over another state's `@ui.rows` handler read again ([Keep other tables up to date](/let-people-act/keep-tables-current)) |
| `ui.scroll_to("Errors found")`, `ui.scroll_to(State.rows)` | the section with that title, or the table over that `@ui.rows` handler, comes into view ([Bringing a part into view](/long-running-work/tools#bringing-a-part-into-view)) |
| `ui.lines(ui.line("3 sent.", tone="success"), ui.line("2 had no address.", tone="warning"))` | how the run went, a sentence each: all success is one toast, anything else shows above the section of the button that ran it ([Saying how it went](/long-running-work/jobs#saying-how-it-went)) |
| `Other.reload`, `Other.open(key)` | another state's handler, which the browser runs next |
| `ui.script("window.print()")`, `rx.call_script(...)`, `rx.set_clipboard(...)` | a script, or another of Reflex's own events, handed on as it is ([Mix in your own Reflex](/make-it-your-app/your-own-reflex#raw-handlers)) |

Results in a list happen in the order written. Anything else fails the action with an error saying what may be
returned; a raw Reflex handler is marked `@ui.custom`. A handler can also
`yield` one of these partway through: what it changed so far reaches the browser at each `yield`.

## A toast that opens something

`ui.toast(..., link=ui.link(...))` puts one button in the toast, for a result the user may want to
open now: an export's page, a record, a report in another system. The link is written as every
[link](/let-people-act/buttons-and-links) is, with the same targets - `to=` a page with its values,
`record=(Model, pk)`, or `href=` an outside address:

```python
@ui.job
def export(self, region):
    export_id = exports.start(self.user.id, region)
    ...
    return ui.toast("Your export is ready.", tone="success",
                    link=ui.link("Open", to=export_page, key=export_id))
```

- The link is checked when the handler makes the toast: a page given a value it does not take,
  or missing one it needs, fails the handler with a sentence saying what to write, not the
  user's click.
- A success or info toast with a button stays open 10 seconds, so there is time to press it.
- The toast's button is always shown: `visible=` on its link is refused. What it opens should
  also be reachable on the page, for a user who misses the toast.

## One at a time on a page

`@ui.action(exclusive=True)` makes the action the only thing running on its page while it goes: the page's other
buttons that run an action or a job are greyed - "Save the plan is running. Try again when it has finished." - and
a press sent anyway is refused on the server in those words. It is for an action that must not overlap another
change on the same page; [One at a time on a page](/long-running-work/jobs#one-at-a-time-on-a-page) has the
details, with jobs.

## Seeing it run

In a page, `ui.running(Sizes.grow)` is true while the action runs, and `ui.failed(Sizes.grow)` is
the message of its last failure. A button in `row_actions` shows its own row's run as loading.

## Keys that press a button

A list a person works through - a document beside its preview - is quicker with keys: the arrows move, Enter opens.
`ui.keys` wraps one part of the page in a region where, while the focus is inside it, a key presses a button:

```python exec
class Reading(ui.State):
    at: int = 0
    names: list[str] = ["Fund I", "Fund II", "Fund III"]

    @ui.action
    def next(self):
        self.at = min(self.at + 1, len(self.names) - 1)

    @ui.action
    def previous(self):
        self.at = max(self.at - 1, 0)

    @ui.action
    def open_current(self):
        return ui.toast(f"Opening {self.names[self.at]}.")
```

```python
class Reading(ui.State):
    at: int = 0
    names: list[str] = ["Fund I", "Fund II", "Fund III"]

    @ui.action
    def next(self):
        self.at = min(self.at + 1, len(self.names) - 1)

    @ui.action
    def previous(self):
        self.at = max(self.at - 1, 0)

    @ui.action
    def open_current(self):
        return ui.toast(f"Opening {self.names[self.at]}.")
```

```python demo
ui.section("Funds",
           ui.note("Down and up move through the list; Enter opens the fund."),
           ui.keys(ui.each(Reading.names, lambda name: ui.text(name)),
                   keys={"ArrowDown": ui.button("Next", Reading.next),
                         "ArrowUp": ui.button("Previous", Reading.previous),
                         "Enter": ui.button("Open", Reading.open_current)},
                   label="Funds"))
```

Click into the list and press the down arrow, then Enter.

- **A key presses the same button a click would**: its handler's `requires=`, `exclusive=`, its confirmation or
  dialog all hold, on the server. A shortcut can do nothing a click could not.
- **The browser's and the screen reader's keys stay theirs.** A key is Enter, an arrow, or one letter or digit;
  Tab, Escape, Space, Home and End, the page keys, the function keys and anything with Ctrl, Alt, Meta or Shift are
  refused when the page is built. A key does nothing while the focus is in a text field, a select, a list box or a
  menu, and Enter does nothing on a button or a link, which Enter already presses.
- **The person decides about single keys.** A letter or digit follows the person's shortcut preference (RFDS's
  single-key setting, WCAG 2.1.4): set to "off", it does nothing. The arrows and Enter act only inside the region.
- **Say the keys.** The region is RFDS's hotkey region: it names the part once, by `label=`, and is a stop of its
  mod+F6 cycle; the element inside it that takes the focus tells screen readers its shortcuts (`aria-keyshortcuts`).
  Its buttons are not drawn, so put the keys in a `ui.note` beside the part, as above.

Leave keys out where nothing is repeated many times in a row: a button is always found, a shortcut must be learned.
The way out is a raw `on_key_down` in a [custom block](/make-it-your-app/your-own-reflex), which then has to keep
these rules itself.

## When not to use it

- **Work that takes longer than about a second, or that the person may want to stop**: a
  [`@ui.job`](/long-running-work/jobs), which reports its progress and can be cancelled.
- **Filling a page when it opens**: a [`@ui.load`](/show-your-data/on-open).
- **Going to another page**: a link, or `ui.button(to=page)` ([Buttons and links](/let-people-act/buttons-and-links));
  no handler is needed.
- **Several values entered before the click**: a [form](/let-people-act/forms), or the button's `ask=`.

## The way out to raw Reflex

- On a `ui.State`, a handler marked `@ui.custom` is plain Reflex, as `@rx.event`: lex.ui adds nothing to it - no
  `requires=` check, no message when it fails, no tables read again - so it checks its own values and permissions.
  `lex reflex check` lists every one for review ([Raw handlers](/make-it-your-app/your-own-reflex#raw-handlers)).
- A raw component in a section's
  [`ui.custom_block`](/make-it-your-app/your-own-reflex#a-raw-component-inside-a-lex-ui-page) runs an action itself:
  `on_click=State.handler`, every check of the action kept. To ask first, as a button's `confirm=` or `ask=`, give it
  [`ui.asks(State.handler, ..., confirm=...)`](/make-it-your-app/your-own-reflex#raw-components-open-lex-ui-s-dialogs).
- A raw `rx.State`'s `@rx.event` that changes what a lex.ui table shows returns `ui.refresh(State.rows)`.
