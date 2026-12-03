---
title: "Review, claim and record a job"
description: "A job that changes something outside: a review the server enforces, one run at a time, stopping between units, and its outcome."
api:
  - "ui.review"
  - "ui.summary"
  - "ui.Stopped"
  - "ui.outcome"
  - "ui.results"
---

A plain `@ui.job` runs long work while the person keeps working. For a job that changes something outside, such
as sending a plan to another system, lex.ui offers a few more options. Every option is optional, and a job that
uses none of them behaves as before.

## The whole picture

```python
from lex import ui
from myproject.sync import outside_send

SYNC = ui.workspace("sync")


class SyncState(ui.State):
    def _plan_summary(self):
        plan = self.workspace(SYNC)["plan"]
        return ui.summary(
            ui.fact("Units to send", len(plan)),
            ui.fact("Total", sum(unit["amount"] for unit in plan)),
            value=list(plan),
        )

    @ui.job(
        workspace=SYNC,
        claim="write",
        one_at_a_time="user",
        confirm=ui.review(
            "Send the plan",
            summary="_plan_summary",
            acknowledge=["I checked the amounts"],
            type_word="SEND",
            snapshot=True,
        ),
        on_end="after_send",
    )
    def send(self, reviewed):
        if not reviewed:
            return ui.toast("There is nothing to send.")
        done = 0
        try:
            for unit in reviewed:
                outside_send(unit)
                done += 1
                yield ui.progress(done / len(reviewed), f"{done} of {len(reviewed)} sent")
        except ui.Stopped:
            self.workspace(SYNC)["not_sent"] = reviewed[done:]
            return "Stopped. The rest was not sent."
        return ui.toast("The plan was sent.")

    @ui.action
    def after_send(self, outcome: dict):
        # Decide on the area, kept on the server, not on the outcome the browser sent back.
        if self.workspace(SYNC).get("not_sent"):
            return ui.toast("Part of the plan was not sent. Review it and send again.")


@ui.page("/sync", requires=ui.signed_in)
def sync():
    return ui.record(
        title="Sync",
        sections=[ui.section("Last run", ui.outcome(SyncState.send))],
        actions=[ui.button("Send the plan", SyncState.send)],
    )
```

The pieces, one at a time.

## A job a table starts

A job behind a table's toolbar button (`needs=` or plain) or a group action shows its progress bar in the
table's toolbar while it runs, as a form shows its submit's (a page's plain button shows only its spinner); see
[Tables](/show-your-data/tables#rows-people-tick-and-act-on).

**Stop** shows - beside a table's, a form's or an export card's progress - only for a job that can stop - one whose body yields, or calls `self.progress`, itself or in a method of its state it calls
(`return self._steps()` of a generator method counts). A body that does neither runs to its end whatever is
pressed, so it is offered no Stop. To make such a job stoppable between units, `yield` in it (any value, such as
`yield ui.progress(...)`), or `yield from` the method that works.

## `workspace=`: the job's area

`workspace=SYNC` pins the job's area while it runs, so it is not dropped halfway, even at sign-out. Inside the
body, `self.workspace(SYNC)` is that same area for the whole run. What the job writes there survives a stop, a
failure and a page reload, because area values are not part of the page's state and so are not thrown away with
a stopped job's changes. See [a tool's working data](/long-running-work/workspace).

## `claim=`, `one_at_a_time=` and `wait=`

`claim="write"` makes each start take the claim called `write` in the job's area. Other jobs and handlers that
name the same claim cannot run at the same time, so a pass that reads the plan and the write can be kept apart.
It needs `workspace=`.

`one_at_a_time` says how far the claim reaches: `"tab"` (the default) or `"user"`, the person across all their
tabs. `wait=` is how many seconds a start waits for the claim (default 0). When the claim is still taken, the
start is refused in words that name what is running, for example "Send the plan is running in another of your
tabs. Try again when it has finished." The person sees it as a toast.

When the body itself takes the job's claim again with `area.claim("write", scope="user")`, give it the same scope
as `one_at_a_time`. The default scope of `area.claim` is the tab.

## `confirm=ui.review(...)`: a review that the server enforces

`ui.review(title, summary=, acknowledge=, type_word=, snapshot=)` makes every button that runs the job open a
review first. A button that has its own `confirm=` text is not allowed on such a job.

Only a page's `ui.button` (or a menu entry) opens a review. Every other place that runs a handler runs it
straight, so a reviewed job is refused there when it is written: a `ui.dialog`'s or a `ui.form`'s `submit=`, a
toast's button (`ui.toast(action=)`) and a card's switch (`ui.toggle`) - "... runs a reviewed job, and its review
cannot open there.", with what to write instead. A table's ticked-rows action (`needs=`) and a group action
[do open it](/show-your-data/tables#a-reviewed-job-on-ticked-rows).

- `summary=` is the name of a method of the job's own state, or a plain function. Start the method's name with
  an underscore (`"_plan_summary"`) so that it is not something the browser can call. A handler is refused.
  It runs on the server, as the person, when the review opens, and only reads. It returns the facts to show, as
  `ui.fact(...)` items.
- The summary is called the way the job is. A page's button passes its values in order:
  `ui.button("Send", PlanState.send, plan.id)` calls `_plan_summary(plan_id)`. A table's action passes what the
  table gives **by name**: `keys=` (`key=`, `group=`) and `view=`, so the summary names its parameters as the job
  does, in any order (`def _payment_summary(self, keys, view)`). A table's values used to be passed in the
  job's order whatever the summary called them; a summary that named them otherwise is renamed (see
  [a reviewed job on ticked rows](/show-your-data/tables#a-reviewed-job-on-ticked-rows)). The summary never
  receives `note=`.
- `acknowledge=` lines become tick boxes; `type_word=` adds a field where the person types a word. Confirm is
  enabled when everything is ticked and typed, and the server checks the same again when Confirm arrives.
- Opening the review issues a one-time key, good for 15 minutes or until the person cancels. Confirm runs the job
  exactly once with that key: the key Confirm arms is good for 30 seconds, the time the job's start takes to arrive,
  so an event held back cannot run the job later, when what was checked may no longer hold. A second press is
  ignored; a stale or invented key is refused with "This review is no longer current. Open it again." The job
  cannot be started without a confirmed review, even by an event sent straight to the server. The key is bound to
  the values the job's body receives, by their names, so a parameter's type hint or a parameter the button does not
  pass never makes the review stale.
- The keys of reviews - and those of dialogs and confirmations - live in the memory of the backend process that
  issued them. With several backend processes, a Confirm that reaches another process (a reconnect in between) is
  refused as no longer current, and the person opens the review again: it fails safe, it never runs unreviewed.
  lex-app logs a warning at start-up when it runs in several processes and a review is declared.
- A start that is refused after Confirm (another run holds the claim, the page's exclusive run, a locked step, for
  example) ends that review - its key and its snapshot - and says so: press the button again to review again. That
  includes Confirm for a run of the job that is already going with the same values: "Send the plan is running.
  Open the review again when it has finished." (without a review such a repeat is ignored).
- With `snapshot=True`, the summary returns `ui.summary(*facts, value=...)`, and the
  job receives that value as `reviewed=`. What the person looked at is exactly what runs. With `workspace=` the
  value waits in the job's area; without it, the review's own one-time key keeps it, in the memory of the process
  that issued the key: pickled when the review opens, at most 64 KB (larger, or a value that cannot be pickled, is
  the summary's failure, naming `workspace=`), at most 4 MB for one person's open reviews and 64 MB for the
  process -- past those the oldest kept values go first, the person's own first, and their reviews are no longer
  current. The job receives a fresh copy once its key is spent; a cancelled or stale review drops it.

### More than facts: a warning, figures, what is left out, a note

The summary may return any part that shows a value - `ui.fact`, `ui.text`, `ui.note`, `ui.message`, a list given
to `ui.messages`, `ui.stat` - worked out when it runs. The facts are shown first, as one list, then the other
parts in order. `skipped=` lists what the job will leave out, each with its reason, behind a closed "Show the N
skipped":

```python
def _plan_summary(self, plan_id):
    plan = plans.read(self.user, plan_id)
    return ui.summary(
        ui.fact("Plan", plan.name),
        ui.stat("Invoices", len(plan.invoices)),
        ui.message("Two invoices are past due.", tone="warning"),
        skipped=[{"label": one.number, "reason": "No address."} for one in plan.without_address],
        value={"plan": plan.id},
    )
```

`ui.review(..., note=ui.field("note", label="Note for the bank", required=True))` - an argument of `ui.review`,
beside `summary=`, not of `ui.summary` - asks for a note under the summary. The server
checks it when Confirm arrives, keeps it with the review's key, and the job receives it as `note=` - never a
note sent with the job's own event. Give the body the parameter: `def send(self, plan_id, reviewed=None,
note="")`.

### What happened to each item: `ui.results`

A job (or an action) may end with `return ui.results(items, title="Plan sent")`, where each item is
`{"label": ..., "tone": ..., "text": ...}` - the thing, how it went (info, success, warning, error) and what
happened to it. A dialog lists them, one line each, once the run is over. With `workspace=` the items are
recorded with the run's outcome, and `ui.outcome` lists them under its status. They reach the browser and are
never stored with the state. For a sentence or two about the whole run, return
[`ui.lines`](/long-running-work/jobs#saying-how-it-went) instead.

## `opens_after=`: the dialog a job opens after it

A job that asks a follow-up question at its end (`return ui.open_dialog(NEXT, key)`) declares that
dialog with itself, so every page that runs the job builds the dialog beside it -- no page needs
`overlays=[NEXT]`. That holds wherever the job runs from: a button or a menu entry, a form's or a
dialog's submit, a dialog's button or its `load=`:

```python
NEXT = ui.dialog("Rooms booked", ui.text("The rooms are booked."),
                 ui.button("Open the rooms", Booking.go_to_rooms))


class Booking(ui.State):
    @ui.job(opens_after=NEXT)
    def book_all(self):
        book_every_room(self.params["event"])
        return ui.open_dialog(NEXT, self.params["event"])
```

The dialog follows the rules of a [dialog after the work](/let-people-act/dialogs#a-dialog-after-the-work):
it opens only from the job's run, with values only the server holds. Its buttons
([inside a dialog](/let-people-act/dialogs#buttons-inside-a-dialog-and-notes-between-its-fields))
may lead elsewhere: `go_to_rooms` returns `ui.goto(...)`.

## `ui.Stopped`: stopping between units

A job stops when the person presses Stop, calls `ui.cancel`, or leaves a page with `stop_on_leave=True`. The stop
takes effect at the body's next `yield` (of anything) or its next `self.progress(...)` call, so the unit in flight
always finishes. At that point
`ui.Stopped` is raised into the body. Catch it to record what was not reached, then return a sentence (it is
shown to the person) or raise it again; either way the run ends as stopped. `except Exception` does not catch it.
Do not yield again after it: the job fails with "the job went on after it was stopped".

## `ui.outcome` and `on_end=`: what happened last time

With `workspace=`, every run is recorded in the area when it ends: done, failed or stopped. Each record has the
status, a plain message and the time it ended (UTC). A failure also carries the reference the person was shown,
the same one written to the log. The message is the words the job returned when it was stopped, the first toast
it returned when it was done (otherwise "Done."), or lex.ui's standard words for a failure.

`ui.outcome(SyncState.send)` puts the latest outcome on a page: a status badge, the message and the reference.
It needs a job declared with
`workspace=`.

`on_end="after_send"` names an action of the job's state (or give another state's action itself). It runs after a
done, failed or stopped end - with `workspace=` or without one - and receives the outcome as a dictionary with
`status`, `message`, `reference` and `ended`. Use it for the follow-up that you would otherwise start from a hidden trigger. A start that was refused
before it ran records nothing.

`on_end` runs while the person's tab is open: the outcome goes to the page and the page sends the action back, so
a closed tab never runs it. Its argument is the browser's copy of the outcome, so decide nothing that matters on
it: read your own data on the server, such as the job's area, as `after_send` does above.

## A server restart

If the server restarts while a job runs, the run is gone and so is the area. When the page opens again,
`ui.outcome` shows "This run was interrupted when the server restarted." No code is needed for that. `on_end` does
not run for it, because no process saw the end. A tool that keeps its own durable records keeps reconciling those
itself.

## When not to use them

- **`ui.review`** is for a write the person must see the facts of first. A question that needs no facts is the
  button's `confirm=` or a [`ui.confirm(...)`](/let-people-act/buttons-and-links#a-question-that-says-what-will-happen); a check before a dialog's
  submit is the dialog's `check=` ([dialogs](/let-people-act/dialogs)).
- **`ui.outcome` and `on_end=`** are for what happened last time, across visits and tabs. A result shown right
  after the run is the job's own [`ui.lines`](/long-running-work/jobs#saying-how-it-went) or
  [`ui.results`](#what-happened-to-each-item-ui-results).
- **`ui.Stopped`** is caught only to record what was not reached. A body that yields nothing and never calls
  `self.progress` cannot be stopped, and its table shows no Stop.

## The way out to raw Reflex

- A raw component - an RFDS button of your own toolbar - opens a job's review with
  [`ui.asks(State.job, ...)`](/make-it-your-app/your-own-reflex#raw-components-open-lex-ui-s-dialogs), with nothing else to write.
- A raw page shows a job's outcome with [`ui.embed(ui.outcome(State.job), name=...)`](/make-it-your-app/your-own-reflex#parts-inside-a-raw-page).
- `on_end=` may name a raw state's `@rx.event` taking the outcome ([raw handlers](/make-it-your-app/your-own-reflex#raw-handlers)).
