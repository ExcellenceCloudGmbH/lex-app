---
title: "Steps, and confirmations"
description: "A form shown one step at a time, a page walked through in steps, and a button that confirms or asks first."
api:
  - "ui.step"
  - "ui.steps"
  - "ui.next_bar"
  - "ui.fields"
---

A [form](/let-people-act/forms) can be shown a step at a time, a tool page can walk the person
through the stages of its work, and a single button can ask a question, or ask for values, before
its handler runs.

## A form in steps

`steps=` instead of `fields=` makes a wizard: one form shown a step at a time. **Next** checks the
step's fields on the server; the handler runs once, on the last step, with the values of every step.

```python
@ui.page("/orders/new", nav="New order")
def new_order():
    return ui.form(
        title="New order",
        steps=[
            ui.step("Customer", fields=[ui.field("customer", required=True)]),
            ui.step("Lines", fields=[ui.field("amount", kind="money", required=True),
                                     ui.field("due", kind="date")]),
        ],
        submit=OrderState.create,
    )
```

## Steps on a page

Some tools work in stages the person comes back to: choose a plan, review it, send it. `ui.steps`
lays such a page out: the steps with their marks, the open step's body, and a bar at the bottom
that says what to do next. You write no step counter and no guard on each step's handlers.

```python exec
from lex import ui


class Plan(ui.State):
    plan: str = ""
    chosen: bool = False
    reviewed: bool = False
    why_review_waits: str = "Choose a plan first."
    why_sending_waits: str = "Review the plan first."
    next_words: str = "Choose a plan to go on."

    @ui.action
    def choose(self, plan: str):
        self.plan, self.chosen, self.why_review_waits = plan, True, ""
        self.next_words = f"The {plan} plan is chosen: review it."
        return ui.goto("?step=review")

    @ui.action
    def approve(self):
        self.reviewed, self.why_sending_waits = True, ""
        self.next_words = "The plan is reviewed: send it."
        return ui.goto("?step=send")

    @ui.action
    def go_on(self):
        if not self.chosen:
            raise ui.Refuse("Choose a plan first.")
        return ui.goto("?step=send" if self.reviewed else "?step=review")

    @ui.action
    def send(self):
        return ui.toast(f"The {self.plan} plan was sent.", tone="success")
```

```python
from lex import ui


class Plan(ui.State):
    plan: str = ""
    chosen: bool = False
    reviewed: bool = False
    why_review_waits: str = "Choose a plan first."
    why_sending_waits: str = "Review the plan first."
    next_words: str = "Choose a plan to go on."

    @ui.action
    def choose(self, plan: str):
        self.plan, self.chosen, self.why_review_waits = plan, True, ""
        self.next_words = f"The {plan} plan is chosen: review it."
        return ui.goto("?step=review")

    @ui.action
    def approve(self):
        self.reviewed, self.why_sending_waits = True, ""
        self.next_words = "The plan is reviewed: send it."
        return ui.goto("?step=send")

    @ui.action
    def go_on(self):
        if not self.chosen:
            raise ui.Refuse("Choose a plan first.")
        return ui.goto("?step=send" if self.reviewed else "?step=review")

    @ui.action
    def send(self):
        return ui.toast(f"The {self.plan} plan was sent.", tone="success")
```

```python
@ui.page("/plans/send", nav="Plans")
def send_plan():
    return ui.record(title="Send a plan", sections=[ui.section("Plan", ui.steps(
        [
            ui.step("Choose the plan", done=Plan.chosen, body=[
                ui.button("North", Plan.choose, "north"), ui.button("South", Plan.choose, "south")]),
            ui.step("Review", done=Plan.reviewed, locked=Plan.why_review_waits, body=[
                ui.fact("Plan", Plan.plan), ui.button("Approve", Plan.approve)]),
            ui.step("Send", locked=Plan.why_sending_waits, body=[ui.button("Send the plan", Plan.send)]),
        ],
        bar=ui.next_bar(Plan.next_words, ui.button("Continue", Plan.go_on)),
    ))])
```

The page opens on **Choose the plan**; **Review** and **Send** are marked locked, and one quiet
line under the list says why the next of them waits ("Review: Choose a plan first."); a click on a
locked step says its own reason. Press **North**: the handler moves on with `ui.goto("?step=review")`, the first
step is marked done, and the address reads `/plans/send?step=review`. Reload, or share the
address: the review opens again. Edit the address to `?step=send` before approving: the server
refuses it, keeps the review open, puts the address back and says why in a toast.

- **`ui.step(title, body=[...])`** is a page's step: its body holds what a section holds. Its id in
  the address is its title in lower case, joined by dashes ("Choose the plan" is
  `choose-the-plan`). `ui.step(title, fields=[...])` stays a wizard's step: one step with both is
  refused.
- **`done=`** is a state value that is true once the step is done: its mark in the list.
  **`locked=`** is a state value holding why the step cannot be opened yet, `""` once it can.
  Each is a field or a computed var of a state - `locked=` of text, `done=` of yes/no - because the
  server reads the lock exactly as the browser shows it. A value worked out from others (an `rx.cond`,
  a comparison such as `Plan.rows > 0`, an item of a dict) is refused when the page is built: write a
  computed var instead, `@rx.var def why_sending_waits(self) -> str`, returning `""` once rows were
  added and "Add a row first." before.
- **The open step is the server's.** It comes from the address (`query=` names the parameter,
  `step` by default), and the server refuses a locked step however it is asked for: a click in the
  list, a link, `ui.goto`, Back. A step that is open while it becomes locked shows its reason
  instead of its body.
- **Changing the step is not a new visit:** the page's loads do not run again and the state is
  kept. Only the open step's body is drawn, though: what was typed into a step -- a dialog's or a
  button's `ask=` fields -- starts over when its step closes, and a guarded form
  (`ui.form(guard=True)`) asks before a step change while it holds what was not sent.
- **A locked step's handlers are refused on the server.** Every action and job a step's body holds
  -- its buttons, the dialogs they open, a table's row actions -- runs only while a step holding it is
  not locked; sent any other way, it is refused with the step's reason. So `approve` and `send`
  above need no check of their own that a plan was chosen or reviewed. Such a handler belongs to its
  steps: placed on another page, or outside the steps on this one, the page is refused when it is
  built -- give the step its own handler. Not gated: the `bar=` button (it is outside the steps, so
  give it a handler no locked step holds, as `go_on` above) and raw Reflex handlers in a
  `ui.custom_block` (an `@ui.custom` handler checks for itself).
- **The person moves** by clicking a done step or the open one in the list -- the click asks for
  the step's address, and the server opens it when the address arrives; a handler moves on with
  `return ui.goto("?step=...")`.
- **`bar=ui.next_bar(sentence, button)`** is RFDS's sticky bar at the page's bottom: a sentence
  (fixed, or a state value such as "3 of 5 reviewed") and one button, drawn as the page's primary
  action. More actions belong in the step's body. Without a bar, a step's first button (not a danger) is drawn as
  its primary: one primary per step; a step holding a form keeps its submit as that one.
- One `ui.steps` per page, on a `@ui.page` or [embedded](/make-it-your-app/your-own-reflex#parts-inside-a-raw-page)
  in a raw `lex_page`: the address is where its open step lives, so a dashboard or a plain `rx.page`
  refuses them.

For input entered once, in steps, use a wizard (above). The way out: `rfds.stepper` in a
`ui.custom_block`, with an `@ui.custom` handler of your own.

## A form in a step

`ui.fields([...], submit=State.handler)` is a form as a part of a page: its fields and its submit
button, in a step's body or in any section. A tool whose first step is a live setup, whose second
asks for a decision per item and whose third confirms is then one page:

```python exec
FUNDS = ["Harbour Infrastructure", "Cedar Venture III"]


class StatementTool(ui.State):
    fund: str = ""
    periods: list[str] = []
    rows: list[dict] = []
    returned: list[str] = []
    decided: bool = False
    why_deciding_waits: str = "Choose the fund and drop its statements first."
    why_sending_waits: str = "Decide each statement first."

    @ui.action
    def fund_changed(self, values):
        self.periods = ["Q1", "Q2"] if values["fund"] == FUNDS[0] else ["Q1", "Q2", "Q3"]

    @ui.action
    def set_up(self, values):
        self.fund = values["fund"]
        self.rows = [{"key": f"s{n}", "label": f"{one.name} ({values['period']})", "kind": "choice",
                      "options": ["Accept", "Return"], "required": True}
                     for n, one in enumerate(values["statements"])]
        self.why_deciding_waits = ""
        return ui.goto("?step=decide")

    @ui.action
    def decide(self, values):
        self.returned = [key for key, choice in values["decisions"].items() if choice == "Return"]
        self.decided, self.why_sending_waits = True, ""
        return ui.goto("?step=send")

    @ui.action
    def send(self):
        return ui.toast(f"The statements of {self.fund} were sent.", tone="success")
```

```python
FUNDS = ["Harbour Infrastructure", "Cedar Venture III"]


class StatementTool(ui.State):
    fund: str = ""
    periods: list[str] = []
    rows: list[dict] = []
    returned: list[str] = []
    decided: bool = False
    why_deciding_waits: str = "Choose the fund and drop its statements first."
    why_sending_waits: str = "Decide each statement first."

    @ui.action
    def fund_changed(self, values):
        self.periods = ["Q1", "Q2"] if values["fund"] == FUNDS[0] else ["Q1", "Q2", "Q3"]

    @ui.action
    def set_up(self, values):
        self.fund = values["fund"]
        self.rows = [{"key": f"s{n}", "label": f"{one.name} ({values['period']})", "kind": "choice",
                      "options": ["Accept", "Return"], "required": True}
                     for n, one in enumerate(values["statements"])]
        self.why_deciding_waits = ""
        return ui.goto("?step=decide")

    @ui.action
    def decide(self, values):
        self.returned = [key for key, choice in values["decisions"].items() if choice == "Return"]
        self.decided, self.why_sending_waits = True, ""
        return ui.goto("?step=send")

    @ui.action
    def send(self):
        return ui.toast(f"The statements of {self.fund} were sent.", tone="success")
```

```python
@ui.page("/statements/send", nav="Statements")
def send_statements():
    return ui.record(title="Send statements", sections=[ui.section("Statements", ui.steps([
        ui.step("Set up", body=[ui.fields(
            [ui.field("fund", options=FUNDS, required=True, on_change=StatementTool.fund_changed),
             ui.field("period", options=StatementTool.periods, required=True),
             ui.field("statements", kind="file", accept=[".pdf"], max_files=20, required=True)],
            submit=StatementTool.set_up, submit_label="Continue", missing=True)]),
        ui.step("Decide", done=StatementTool.decided, locked=StatementTool.why_deciding_waits, body=[ui.fields(
            [ui.field_rows("decisions", StatementTool.rows)], submit=StatementTool.decide)]),
        ui.step("Send", locked=StatementTool.why_sending_waits, body=[
            ui.button("Send the statements", StatementTool.send, confirm="Send the statements to the investors?")]),
    ]))])
```

Choose a fund: its periods follow (`on_change=`, as in a [form](/let-people-act/forms#a-field-that-runs-a-handler-as-it-changes)).
Drop the statements and press **Continue**: the submit turns each file into a row of the next step,
and moves on. **Decide** asks Accept or Return per statement
([`ui.field_rows`](/let-people-act/forms#rows-the-server-gives-each-its-own-field)); **Send** asks
before it runs.

- **Its fields are a form's**: every kind, `on_change=`, file fields read as dropped, `ui.repeat`
  rows and `ui.field_rows`, each checked on the server as a form's. `submit=` is an `@ui.action` or
  `@ui.job` taking `values`; the button is named after it, or `submit_label=`. `buttons=`,
  `missing=True`, `workspace=` and `guard=` are `ui.form`'s: `guard=True` asks "Leave without
  sending?" before the page is left with unsent input in this form (`guard="save"` offers Save and
  continue), and the page keeps its own heading.
- **The step's lock holds for it.** Its submit, its `buttons=` and its fields' `on_change=` handlers
  are the step's: while the step is locked each is refused on the server with the step's reason, and
  a file dropped on one of its fields is refused at the field, with the same reason, before a byte is
  read. So `decide` above needs no check that the tool was set up.
- It goes in a step's body or any section, a [record page](/show-your-data/one-record#sections)'s
  too; not inside `ui.each` (one form per part) and not in a dialog's body (a dialog has `fields=`).

When not to use it: a page that is a form - a title, a result, a wizard, `keep=` or `draft=` - is a
[`ui.form`](/let-people-act/forms); one or two values before a click are a button's `ask=`. The way
out: RFDS's inputs in a `ui.custom_block` with an `@ui.custom` handler of your own, which checks what
it receives and its step's lock itself.

## Buttons that confirm or ask

The same checks work on a single button. `confirm=` asks a question first; `ask=` asks for values
in a dialog and passes them to the handler as `values`, after the row's own values:

```python
ui.button("Close", Orders.close, row["id"], tone="danger", confirm="Close this order?")
ui.button("Decline", Orders.decline, row["id"], ask=[ui.field("reason", required=True)])


class Orders(ui.State):
    @ui.action
    def decline(self, key, values):
        orders.decline(key, values["reason"])
```

A `tone="danger"` button must ask first: `confirm=`, `ask=`, `opens=` a dialog, or a job that is reviewed. A
question is written so it names the
action and ends in `?`: "Are you sure?" stops the page with an error. More in
[Buttons and links](/let-people-act/buttons-and-links).

A button repeated for every item - in `ui.each`, a table's `row_actions=` or `expand=` details, or a
card's `actions=` - has
one dialog for all of its copies, drawn once beside the page: the item's values travel with the open
dialog, but its words cannot. Give such a button fixed words - its label, its question, the body of
`ui.confirm`, its fields - and the item's values after the handler, as `row["id"]` above. A button
there whose dialog would show an item's words, such as `ui.button(item["name"], State.remove,
item["id"], confirm="Remove this item?")`, stops the page when it is built, saying to give the
button fixed words. To name the item in the question, ask on a page of its own.

## A review that works something out

The facts and figures a summary returns are formatted by their kind, as on a page:
`ui.fact("Contract value", value, kind="money", currency="EUR")` shows "€1,234,567.89" in the person's locale,
a share `kind="percent"` 2.2%, a date as a date; without `currency=` money is in the home currency.

A review's summary runs on the server when the review opens and only reads: what it assigns to `self` is thrown
away. A summary that works something out the page should keep showing - a plan, a count - says so with
`ui.review(..., summary_writes=True)`:

```python
@ui.job(confirm=ui.review("Send the plan", summary="_plan_summary", summary_writes=True))
def send(self, plan_id: str):
    ...

def _plan_summary(self, plan_id: str):
    self.plan = build_plan(plan_id)             # the page shows self.plan
    return [ui.fact("Units", len(self.plan))]
```

The fields the summary changed are written to the state once, as the review opens. A summary that fails, or a
review closed while it ran, writes nothing. Only the job's own state can be written; a field a summary did not
touch keeps the value the state has by then.

A summary that must re-plan into *another* state - a raw `rx.State` of a tool page - hands on events instead
of writing it: `ui.summary(*facts, then=[PlanTool.replan(plan_id)])`, with `summary_writes=True`.

```python
def _plan_summary(self, plan_id: str):
    return ui.summary(ui.fact("Units", count_units(plan_id)), then=[PlanTool.replan(plan_id)])
```

`then=` holds a raw state's handler, an `@ui.action` of another state or one of Reflex's own events, handed on as a
lex.ui handler hands them on. They run once the review is open, after its facts are shown, and never when the
summary fails, the review is refused (a summary that hands on events without `summary_writes=True` is refused
and nothing runs) or it is closed while the summary works. A summary itself writes only the job's own state.

### Boxes the summary works out

A review's `acknowledge=[...]` boxes are the same each time. When the boxes depend on what the summary finds -
one per late payment, one per investor without a contact - the summary returns them:
`ui.summary(*facts, acknowledge=[...])`. They come after the review's own boxes, and the review's one-time key
counts them all: Confirm starts the job only with every box ticked, checked on the server. Confirm also runs the
summary again: when the boxes it works out now are not the ones shown (a finding came or went), nothing runs and the
review closes, saying it is no longer current -- a finding is never confirmed unseen. So the summary must be safe to
repeat: it reads, and works out what to show.

```python exec
from lex import ui

LATE = {"P-7": ["Investor 12 paid the last call 40 days late."], "P-8": []}


class Calls(ui.State):
    sent: list[str] = []

    def _call_summary(self, plan: str):
        late = LATE.get(plan, [])
        return ui.summary(ui.fact("Plan", plan), ui.fact("Late payers", len(late), kind="number"),
                          acknowledge=[f"I have seen: {line}" for line in late])

    @ui.job(confirm=ui.review("Send the capital call", summary="_call_summary",
                              acknowledge=["The amounts match the plan"]))
    def send_call(self, plan: str):
        self.sent = [*self.sent, plan]
```

```python
from lex import ui

LATE = {"P-7": ["Investor 12 paid the last call 40 days late."], "P-8": []}


class Calls(ui.State):
    sent: list[str] = []

    def _call_summary(self, plan: str):
        late = LATE.get(plan, [])
        return ui.summary(ui.fact("Plan", plan), ui.fact("Late payers", len(late), kind="number"),
                          acknowledge=[f"I have seen: {line}" for line in late])

    @ui.job(confirm=ui.review("Send the capital call", summary="_call_summary",
                              acknowledge=["The amounts match the plan"]))
    def send_call(self, plan: str):
        self.sent = [*self.sent, plan]
```

```python demo
ui.section("Capital calls", ui.button("Send P-7", Calls.send_call, "P-7"), ui.button("Send P-8", Calls.send_call, "P-8"))
```

**Send P-7** asks for two boxes, the plan's and the late payment's; **Send P-8** for the plan's only. At most 50
boxes in all, of 500 characters each: more is the summary's failure (a toast, and no review). Boxes worked out by
a dialog's check, for a dialog that is no reviewed job, are
[`ui.dialog(acknowledge=State.findings)`](/let-people-act/dialogs#boxes-the-check-works-out).

## Saying more before it runs, and after

- [`confirm=ui.confirm(...)`](/let-people-act/buttons-and-links#a-question-that-says-what-will-happen) adds what
  will happen, "This cannot be undone." and boxes the server counts before the handler runs (an `@ui.action` or
  an `@ui.job`: on any other handler, boxes are refused when the button is declared).
- [`ui.dialog`](/let-people-act/dialogs) declares a dialog once, with its fields and a check on the server
  before it opens, for a button on every row.
- A job that changes another system takes a
  [review the server enforces](/long-running-work/job-options#confirm-ui-review-a-review-that-the-server-enforces):
  facts and figures, what it leaves out, a note; afterwards
  [`ui.results`](/long-running-work/job-options#what-happened-to-each-item-ui-results) lists what happened to each
  item.
