---
title: "Say what is happening"
description: "Statuses, notices, notes, help and key figures: the few parts every page uses to say where things stand."
api:
  - "ui.status"
  - "ui.message"
  - "ui.messages"
  - "ui.note"
  - "ui.help"
  - "ui.stat"
  - "ui.stats"
---

A page says where things stand in a few standard parts: a status badge, a notice, a short note, a
"?" with an explanation behind it, and the key figures at the top. Each is RFDS's own part, drawn
the same way on every page, and none takes a styling argument: you say what to show, lex-app
decides how it looks.

## An import check

The state holds what a check found; an action writes it. The page shows the import's stage in the
tone it has, the check's notices, a note under the heading and the figures that matter.

```python exec
from lex import ui


class ImportCheck(ui.State):
    stage: str = "checked"
    outcome: str = "warning"
    lines: list[dict[str, str]] = [
        {"tone": "success", "text": "12 rows read."},
        {"tone": "warning", "text": "2 rows have no date: use **Fill dates** or `--skip`."},
    ]
    rows: int = 12
    amount: int = 1_250_000

    @ui.action
    def check(self):
        self.stage = "ready"
        self.outcome = "success"
        self.lines = [{"tone": "success", "text": "12 rows read, every row has a date."}]
```

```python
from lex import ui


class ImportCheck(ui.State):
    stage: str = "checked"
    outcome: str = "warning"
    lines: list[dict[str, str]] = [
        {"tone": "success", "text": "12 rows read."},
        {"tone": "warning", "text": "2 rows have no date: use **Fill dates** or `--skip`."},
    ]
    rows: int = 12
    amount: int = 1_250_000

    @ui.action
    def check(self):
        self.stage = "ready"
        self.outcome = "success"
        self.lines = [{"tone": "success", "text": "12 rows read, every row has a date."}]
```

```python demo
ui.record(
    title="Import of 3 June",
    status=ui.status(ImportCheck.stage, tones={"checked": "warning", "ready": "success"},
                     words={"checked": "Checked", "ready": "Ready"}),
    facts=[ui.fact("Source", "Bank statement", help="The file the bank sends every night.")],
    sections=[
        ui.section("Check",
                   ui.note("Amounts are in euros."),
                   ui.stat("Rows", ImportCheck.rows, help="Rows read from the file."),
                   ui.stat("Amount", ImportCheck.amount, kind="money", currency="EUR"),
                   ui.messages(ImportCheck.lines),
                   ui.button("Check again", ImportCheck.check)),
    ],
)
```

Press **Check again**: the badge turns to Ready in its success tone, and the two notices become one.

## A status from the state

`ui.status(word, tone=...)` is a small badge with a fixed tone. When the word comes from the state,
give each value its tone and, if the value is a code, the word to show:

```python
ui.status(ImportCheck.stage,
          tones={"checked": "warning", "ready": "success"},
          words={"checked": "Checked", "ready": "Ready"})
```

This is the rule a table's [status column](/show-your-data/tables) follows, so a record's badge and
the same value in a list always look alike. A value with no tone shows as it is, neutral; an empty
value shows nothing. The tones are neutral, info, success, warning and danger: they say how things
stand for the system, not whether a number is good news.

**A tone the handler worked out.** When the handler decides the tone itself - from a read, a rule, a
count - keep it in the state and give it as `tone=`:

```python demo
ui.status(ImportCheck.stage, tone=ImportCheck.outcome, words={"checked": "Checked", "ready": "Ready"})
```

The badge shows the stage's word in the tone `ImportCheck.outcome` holds; a value that is no tone shows
neutral. Use `tones=` when each value has one tone for good; `tone=State.value` when the tone is decided
case by case. Both at once is refused, as two answers to one question. A badge drawn otherwise is
`rfds.lozenge(...)` in a [custom block](/make-it-your-app/your-own-reflex).

## Notices

`ui.message("...", tone="warning")` is one notice in place. Its tone can come from the state too -
`ui.message("The check has finished.", tone=ImportCheck.outcome)` - and a value that is no tone
shows neutral.

`ui.messages(ImportCheck.lines)` shows a list of notices a handler wrote, one per line, in order:
each line is `{"tone": ..., "text": ...}`, and an empty list shows nothing. The handler decides what
to say and the page says it; there is no list to draw yourself. A notice that should go away by
itself is a [toast](/let-people-act/clicks) the handler returns instead.

**Bold and code in a handler's notices.** `ui.messages(ImportCheck.lines, marked=True)` draws `**bold**`
and `` `code` `` in each line, as a written sentence draws them below - the same two marks, and every
other character is text, never markup:

```python demo
ui.messages(ImportCheck.lines, marked=True)
```

Mark only lines whose marks the handler wrote on purpose (`f"Row {n}: use **Retry**."`). A line that carries
someone's data - a file name, a typed comment - could be emphasised by that data, so such lines stay
unmarked (the default). For a notice with a title or buttons, `rfds.inline_message(...)` in a custom block.

A marked line may also hold a tool's blocks, one per line of its text: lines starting with `- ` (a dash and a
space, first on the line; `* ` stays text) are a list's
items, a line written `_like this_` is a caption, small and muted, and the lines between two lines of three
backticks are preformatted - as written, in the mono font. That small set is all: no links, no headings, no HTML;
every other character is text.

A key figure may carry a line under it and take more room: `ui.stat("Tickets sold", Meeting.tickets, note="Above
last year", wide=True)` - the note is RFDS's footnote, and a wide tile spans two columns of its row (one on a phone).

## A note and a "?"

`ui.note("Amounts are in euros.")` is a small muted line - the hint text RFDS puts under a form
field - for what the reader should know in passing.

`help="..."` on `ui.fact`, `ui.button`, `ui.section` and `ui.stat` puts a "?" beside it that opens
the explanation; screen readers hear "About" and the label. `ui.help("...")` is the same "?" on its
own, where you place it. It holds more than a sentence: a list of lines (a paragraph each), a `ui.text` or
`ui.note`, a `ui.each` over a list in the state - `ui.help(ui.each(ImportCheck.hints, lambda line: ui.text(line)))`
- or a list mixing them. A fact or a button inside it - also one a `ui.each` makes - is refused when the page is built. A form field's `help=` is the hint line under the field, as forms have it.
A button that the page shows in its "More actions" menu has no room for a "?": lex-app says so when
the app starts.

**Bold and code in a sentence.** A sentence you write in `ui.text`, `ui.help`, and the `help=` of
`ui.fact`, `ui.button` and `ui.section` may carry `**bold**` and `` `code` ``:
``ui.help("Use **Retry** or `--force` to run it again.")`` draws "Retry" in RFDS's semibold and
`--force` in its monospace type. Only these two marks: a pair of `**` round at least one character, not
starting or ending with a space, a pair of backticks too; they do not nest, and an unpaired mark stays as
written. Stars that touch a letter or a digit outside them are no mark - `2**10 and 3**2` stays as written.
Marks are read only at the sentence's own level, never inside `{...}`: a plural or a select stays one
message. Everything else is plain text, never markup: `<b>`, `&` or a link written in a sentence show as
typed. A state value is shown as it is, so what a user typed into a field cannot bold anything. Each piece
between the marks is a sentence of its own for the translation, so keep a marked piece to a word or a name;
a code piece is shown as written and never translated. `ui.stat(help=)`, a form field's `help=` and the
texts of a review's summary are plain: marks there show as typed.

```python demo
ui.section(
    "Running it again",
    ui.text("A failed row keeps its **error**; `Retry` reads the file again."),
    ui.help("Use **Retry** or `--force` to run it again."),
)
```

## Key figures

`ui.stat(label, value, kind=...)` is one key figure, large, as RFDS's KPI tile: `kind` is number (the
default), money (with `currency=`), percent, date, datetime, year or text, and a large number is
shortened ("1.3M") with the exact value on hover. Stats that follow one another in a section stand
in one row, RFDS's metrics bar; `ui.stats([...], label="Import figures")` makes such a row anywhere
and names it. A row holds at most six.

`tone=` colours a figure with RFDS's status colour: `ui.stat("Rows without a date", ImportCheck.gaps, tone="warning")`.
The tones are success, warning, danger and info; the value may come from the state
(`tone=ImportCheck.gaps_tone`, `""` leaving the figure plain). The tone says how things stand for the system, not
whether the number is good news. Use stats for the few numbers a page is about; everything
else is a [fact](/show-your-data/one-record).

## When the parts are not enough

Every part here is RFDS's own, so the way out is RFDS's component in a
[custom block](/make-it-your-app/your-own-reflex): `rfds.kpi_tile(...)` with a trend line,
`rfds.lozenge(...)` with an icon of its own, `rfds.inline_message(...)` with a title.
