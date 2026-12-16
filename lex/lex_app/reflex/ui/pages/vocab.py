"""The vocabulary: the components a slot accepts. None takes a styling argument."""

from __future__ import annotations

import dataclasses
import json
import re
from typing import Any, Callable

import reflex as rx

from lex.lex_app.reflex.ui.pages import links
from lex.lex_app.reflex.ui.pages.parts import Build, NotASentence, Part, called, say, shown

TONES = ("neutral", "info", "success", "warning", "danger")
#: What a value can be, for display and for input alike (a form's fields take the same words).
KINDS = ("text", "number", "money", "percent", "date", "datetime", "year", "bool", "choice", "choices")


def _tone(tone: str) -> str:
    if tone not in TONES:
        raise ValueError(f"tone= must be one of {', '.join(TONES)}; got {tone!r}")
    return tone


def _whole(value: Any) -> bool:
    """Whether ``value`` is a whole number: an int, or a state value typed int."""
    if isinstance(value, rx.Var):
        return value._var_type is int
    return isinstance(value, int) and not isinstance(value, bool)


def day_in_browser(value: rx.Var) -> rx.Var:
    """A state or row value as a date shows it, worked out in the browser: ISO date-time text (lex-app's API answers
    ``"2024-03-30T23:00:00+00:00"``) is its day in lex-app's time zone, ``"YYYY-MM-DD"`` -- 23:00 UTC is already the
    next day in Berlin; a date-time without an offset is the day it says; anything else is handed on unchanged
    (batch S, S3)."""
    from lex.lex_app.reflex.data import time_zone

    zone = json.dumps(time_zone())
    js = ("((v) => { if (typeof v !== \"string\" || v.length <= 10 || !\"T \".includes(v[10])) return v; "
          "if (!/([zZ]|[+-]\\d\\d:?\\d\\d)$/.test(v)) return v.slice(0, 10); "
          "const d = new Date(v); if (isNaN(d.getTime())) return v; "
          f"const p = Object.fromEntries(new Intl.DateTimeFormat(\"en-US\", {{timeZone: {zone}, year: \"numeric\", "
          "month: \"2-digit\", day: \"2-digit\"}).formatToParts(d).map((x) => [x.type, x.value])); "
          f"return p.year + \"-\" + p.month + \"-\" + p.day; }})({value!s})")
    return rx.Var(_js_expr=js, _var_type=str, _var_data=value._get_all_var_data())


def day_of(value: Any) -> Any:
    """``value`` (a date, a date-time, ISO text or a state value) as the ``"YYYY-MM-DD"`` a date shows."""
    if isinstance(value, rx.Var):
        return day_in_browser(value)
    from lex.lex_app.reflex.data import local_day

    return local_day(value)


def digits_of(value: Any) -> Any:
    """The decimals a plain number shows: none for a whole number, two otherwise -- decided per value, in the browser
    for a state value (batch S, S8: a whole number is never "14.00", in a fact, a column or a stat alike)."""
    if isinstance(value, rx.Var):
        if value._var_type is int:
            return 0
        return rx.Var(_js_expr=f"(Number.isInteger(Number({value!s})) ? 0 : 2)", _var_type=int,
                      _var_data=value._get_all_var_data())
    if _whole(value):
        return 0
    try:
        return 0 if not isinstance(value, bool) and float(value).is_integer() else 2
    except (TypeError, ValueError):
        return 2


def shape(value: Any, kind: str, currency: Any = None) -> Any:
    """``value`` shown as its ``kind``, formatted for the user's locale."""
    import rfds

    if kind in ("text", "choice"):
        return value
    if kind == "choices":               # several chosen: "north, south"
        if isinstance(value, rx.Var):
            return value.to(list[str]).join(", ")
        return ", ".join(str(one) for one in value or ())
    if kind == "year":                  # a year is not a quantity: no thousands separator
        return value.to(str) if isinstance(value, rx.Var) else str(value)
    if kind == "bool":
        return rx.cond(value, say("Yes"), say("No"))
    if kind == "date":
        from rfds import fmt_js

        return fmt_js.date(day_of(value))
    if kind == "number":
        return rfds.number(value, digits=digits_of(value))
    if kind == "money":
        return rfds.money(value, currency)
    if kind == "percent":
        return rfds.percent(value)
    if kind == "datetime":
        return rfds.timestamp(value)
    raise ValueError(f"kind= must be one of {', '.join(KINDS)}; got {kind!r}")


def help_tip(subject: Any, sentence: Any, **values: Any) -> rx.Component:
    """RFDS's toggletip: a small "?" that opens ``sentence``; named "About <subject>" (or "Help") for screen readers."""
    import rfds

    about = say("Help") if subject is None else say("About {subject}", subject=say(subject))
    return rfds.toggletip(about, rx.el.p(marked(sentence, **values)), icon="help")


def badge(label: Any, tone: Any = "neutral") -> rx.Component:
    """A status word as lex.ui draws it: RFDS's lozenge in its tone, marked so lex-app's stylesheet gives it the
    design's pill (round ends, small semibold words, no icon: the word says the state, the colour repeats it)."""
    import rfds

    return rfds.lozenge(label, tone=tone, custom_attrs={"data-lex-status": "true"})


def notice(*body: Any, tone: Any = "info", **props: Any) -> rx.Component:
    """A notice in place as lex.ui draws it: RFDS's compact inline message, its actions on the same line, marked so
    lex-app's stylesheet gives it the design's padding and type size."""
    import rfds

    return rfds.inline_message(*body, tone=tone, compact=True, custom_attrs={"data-lex-notice": "true"},
                               **props)


#: The tone a status word has by what it means, when the page gives it none (``tones=`` wins, word by word): the
#: state of a thing for the system -- done, waiting on someone, failed, under way -- never whether it is good news.
#: Matched without regard to case, with ``_`` and ``-`` read as spaces ("IN_PROGRESS" is "in progress"); any
#: other word is neutral. A page that wants one of them otherwise says so: ``tones={"open": "neutral"}``.
MEANINGS: dict[str, tuple[str, ...]] = {
    "success": ("done", "complete", "completed", "finished", "succeeded", "success", "ok", "approved", "accepted",
                "confirmed", "verified", "valid", "matched", "ready", "active", "paid", "settled", "signed", "sent",
                "delivered", "published", "resolved", "passed"),
    "warning": ("waiting", "pending", "on hold", "in review", "to review", "needs review", "to check", "review",
                "awaiting approval", "partial", "incomplete", "late", "overdue", "expiring", "stale", "stopped",
                "paused"),
    "danger": ("failed", "failure", "error", "rejected", "declined", "refused", "blocked", "invalid", "expired",
               "missing"),
    "info": ("running", "in progress", "processing", "started", "queued", "scheduled", "submitted", "open", "new",
             "importing", "exporting", "sending", "uploading"),
}
_MEANT: dict[str, str] = {word: tone for tone, words in MEANINGS.items() for word in words}


def meant(word: Any) -> str:
    """The tone a status word has by its meaning (:data:`MEANINGS`), ``"neutral"`` for any other."""
    return _MEANT.get(" ".join(str(word).lower().replace("_", " ").replace("-", " ").split()), "neutral")


def toned(value: Any, tones: dict, words: dict, empty: Any = None) -> rx.Component:
    """A status word with the tone its value has: the one rule of ``ui.status`` and a table's status column.

    ``tones`` maps a value to its tone and ``words`` to the sentence shown for it (translated); a value ``tones``
    does not name takes the tone its word means (:data:`MEANINGS`: done success, waiting warning, failed danger,
    running info), any other shows neutral, as it is. A state value is matched in the browser; ``""`` shows
    ``empty`` (nothing).
    """
    import rfds

    if not isinstance(value, rx.Var):
        return badge(say(words.get(value, value)), tone=tones.get(value) or meant(value))
    word = value.to(str)
    known = list(dict.fromkeys([*tones, *words]))
    tone = meant_in_browser(value)
    plain = rx.match(tone, *[(one, badge(word, tone=one)) for one in TONES if one != "neutral"],
                     badge(word, tone="neutral"))
    drawn = rx.match(word, *[(one, badge(say(words.get(one, one)), tone=tones.get(one) or meant(one)))
                             for one in known], plain) if known else plain
    return rx.cond(present_in_browser(value), drawn, rx.fragment() if empty is None else empty)


def _text_in_browser(value: rx.Var) -> str:
    """The value as text in the browser, ``""`` for a value the row does not carry (``null`` / ``undefined``)."""
    return f"String(({value}) ?? \"\")"


def present_in_browser(value: rx.Var) -> rx.Var:
    """Whether a state or row value holds a word: not ``""``, not missing.

    A table's narrow view draws every row as a card -- its group rows too, which carry no status -- so the value may
    be ``undefined`` there, never only ``""``."""
    return rx.Var(_js_expr=f"({_text_in_browser(value)} !== \"\")", _var_type=bool,
                  _var_data=value._get_all_var_data())


def meant_in_browser(value: rx.Var) -> rx.Var:
    """The tone a state or row value's word means (:data:`MEANINGS`), worked out in the browser: the lower-case word
    with "_" and "-" as spaces -- one badge per tone, not one per word. A missing value (a group row's) means
    ``"neutral"``; it never reaches ``toLowerCase`` (batch T: "Cannot read properties of undefined")."""
    plain = f"{_text_in_browser(value)}.toLowerCase().replaceAll(\"_\", \" \").replaceAll(\"-\", \" \")"
    return rx.Var(_js_expr=f"(({json.dumps(_MEANT)})[{plain}] ?? \"neutral\")", _var_type=str,
                  _var_data=value._get_all_var_data())


def toned_message(body: Any, tone: Any) -> rx.Component:
    """RFDS's inline message in the tone a state value names; a value that is no tone shows neutral."""
    import rfds

    return rx.match(tone, *[(one, notice(body, tone=one)) for one in TONES if one != "neutral"],
                    notice(body, tone="neutral"))


@dataclasses.dataclass(eq=False)
class Text(Part):
    sentence: Any
    values: dict
    visible: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        return rx.text(marked(self.sentence, **self.values))


def text(sentence: Any, *, visible: Any = None, **values: Any) -> Text:
    """A sentence or a paragraph, written in English; it is translated for the user.

    ``{name}`` in it is filled from ``values`` (a value cannot be called ``visible``). A state
    value is shown as it is. ``**bold**`` and `` `code` `` in a written sentence are drawn bold and as code (see
    :func:`marked`); every other character is text, and a state value is never read for them.
    """
    return Text(sentence, values, visible)


#: ``**bold**`` -- its stars not touching a letter or digit outside (``2**10`` is a power), its words not starting or
#: ending with a space -- or `` `code` ``.
_MARKED = re.compile(r"(?<![\w*])\*\*(?=\S)([^*\n]*?[^*\s])\*\*(?![\w*])|`([^`\n]+)`")


def _depths(sentence: str) -> list[int]:
    """How deep inside ``{...}`` each character of ``sentence`` stands (an ICU argument, plural or select)."""
    out, depth = [], 0
    for char in sentence:
        if char == "}":
            depth = max(0, depth - 1)
        out.append(depth)
        if char == "{":
            depth += 1
    return out


def _balanced(text: str) -> bool:
    depth = 0
    for char in text:
        depth += {"{": 1, "}": -1}.get(char, 0)
        if depth < 0:
            return False
    return depth == 0


def _filled(code: str, values: dict) -> list:
    """A code piece's text with each ``{name}`` given in ``values`` put in -- a state value as its text -- and nothing
    sent for translation; a ``{name}`` not given stays as written."""
    out: list = []
    at = 0
    for found in re.finditer(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", code):
        if found.group(1) not in values:
            continue
        if found.start() > at:
            out.append(code[at:found.start()])
        value = values[found.group(1)]
        out.append(value.to(str) if isinstance(value, rx.Var) else str(value))
        at = found.end()
    if at < len(code):
        out.append(code[at:])
    return out or [code]


def marked(sentence: Any, **values: Any) -> Any:
    """A written sentence with its emphasis drawn: ``**bold**`` as RFDS's semibold and `` `code` `` in its mono face.

    The minimal markup of ``ui.text`` and ``ui.help``, and only these two marks: a pair of ``**`` round at least
    one character (not starting or ending with a space, its stars not touching a letter or digit outside: ``2**10``
    is a power), a pair of backticks too, no nesting; an unpaired mark stays as written. Marks are read only at the
    sentence's own level, never inside ``{...}`` (a plural or a select stays one message, untouched). Everything
    else -- ``<``, ``&``, a link -- is plain text, never markup. Each piece between the marks is a sentence of its
    own for the translation (keep a marked piece to a word or a name), and ``{name}`` is filled in each; a code
    piece is shown as written, never translated (``{name}`` in it is filled). A state value is shown as it is: its
    characters are never read as markup. A sentence without a mark is :func:`say`'s, unchanged.
    """
    if not isinstance(sentence, str) or not _MARKED.search(sentence):
        return say(sentence, **values)
    depths = _depths(sentence)
    found_all = [found for found in _MARKED.finditer(sentence)
                 if depths[found.start()] == 0 and _balanced(found.group(0))]
    if not found_all:
        return say(sentence, **values)
    pieces: list = []
    at = 0
    for found in found_all:
        if found.start() > at:
            pieces.append(say(sentence[at:found.start()], **values))
        if found.group(1) is not None:
            pieces.append(rx.el.strong(say(found.group(1), **values), custom_attrs={"data-lex-strong": "true"}))
        else:
            code = found.group(2)       # never translated: a {name} in it is filled as written
            pieces.append(rx.el.code(*_filled(code, values), custom_attrs={"data-lex-code": "true"}))
        at = found.end()
    if at < len(sentence):
        pieces.append(say(sentence[at:], **values))
    return rx.fragment(*pieces)


@dataclasses.dataclass(eq=False)
class Fact(Part):
    label: Any
    value: Any
    kind: str = "text"
    visible: Any = None
    currency: Any = None
    help: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        import rfds

        label = say(self.label)
        if self.help is not None:                       # the "?" beside the label
            label = rx.fragment(label, help_tip(self.label, self.help))
        return rfds.kv_item(label, shape(self.value, self.kind, self.currency))

    def _wrap(self, ctx: Build, component: rx.Component) -> rx.Component:
        """The fact as its own RFDS key-value list, which :func:`facts` places beside the others: its label column as
        wide as the label (and its "?"), the value beside it -- RFDS's 40% broke a label of two words in a tile."""
        import rfds

        return shown(ctx, rfds.key_value(component, label_width="max-content",
                                         custom_attrs={"data-lex-fact": "true"}), self.visible)


#: The least width of a fact beside others: RFDS's label takes 40% of it and the value the rest, room for
#: an amount such as "USD 600,000,000.00", which RFDS never wraps.
FACT_WIDTH = "size.panel.sm"


def facts(ctx: Build, parts: list) -> rx.Component:
    """Facts that follow one another, side by side while the width allows and onto the next line where it
    does not: each at least :data:`FACT_WIDTH` wide (RFDS's grid of tiles), so a value never runs into the
    next fact's label -- what RFDS's key-value columns, sized by the screen and not by their place, let happen."""
    import rfds

    return rfds.grid(*build_all(ctx, parts), min_col_width=FACT_WIDTH, gap="layout.gap.module", row_gap="2")


def fact(label: Any, value: Any, *, kind: str = "text", currency: Any = None, visible: Any = None,
         help: Any = None) -> Fact:  # noqa: A002 - the design's word
    """A label and its value.

    ``kind`` says what the value is, and lex-app formats it for the user's locale:
    ``"number"`` (a whole number without decimals, any other with two), ``"money"`` (in
    ``currency=``, a code such as ``"EUR"`` or a state value; else the home currency),
    ``"percent"`` (a ratio: 0.6 shows 60%), ``"date"``, ``"datetime"`` (an instant with its time
    zone, shown in the user's), ``"year"`` (no thousands separator), ``"bool"`` (Yes or No),
    ``"choice"`` or ``"text"`` (shown as they are), ``"choices"`` (a list, shown joined by commas).
    A form's fields take the same words.

    ``help="The year of the fund's first close."`` puts a "?" beside the label that opens the sentence (RFDS's
    toggletip): for what the label alone does not say.
    """
    if kind not in KINDS:
        raise ValueError(f"kind= must be one of {', '.join(KINDS)}; got {kind!r}")
    if currency is not None and kind != "money":
        raise ValueError(f"ui.fact(currency=) goes with kind=\"money\"; got kind={kind!r}")
    return Fact(label, value, kind, visible, currency, help)


@dataclasses.dataclass(eq=False)
class Status(Part):
    word: Any
    tone: str | None = None
    visible: Any = None
    tones: tuple = ()
    words: tuple = ()

    def _render(self, ctx: Build) -> rx.Component:
        import rfds

        if isinstance(self.tone, rx.Var):                  # the tone a handler worked out, read in the browser
            return toned_lozenge(self.word, self.tone.to(str), dict(self.words))
        if self.tone is None:                   # no tone given: each value's, then its word's meaning
            return toned(self.word, dict(self.tones), dict(self.words))
        return badge(say(self.word), tone=self.tone)


def toned_lozenge(word: Any, tone: Any, words: dict) -> rx.Component:
    """lex.ui's status badge (:func:`badge`) in the tone a state value names (a value that is no tone: neutral);
    ``words`` names a code's word. An empty state word shows nothing."""
    if isinstance(word, rx.Var):
        text = word.to(str)
        shown = rx.match(text, *[(one, say(words[one])) for one in words], text) if words else text
    else:
        text, shown = None, say(words.get(word, word))
    drawn = rx.match(tone, *[(one, badge(shown, tone=one)) for one in TONES if one != "neutral"],
                     badge(shown, tone="neutral"))
    return drawn if text is None else rx.cond(text != "", drawn, rx.fragment())


def status(word: Any, *, tone: Any = None, tones: dict | None = None, words: dict | None = None,
           visible: Any = None) -> Status:
    """A small badge: one word about the thing's state, in a tone: neutral, info, success, warning, danger.

    Use it for a record's state in its header or beside a fact; a table's column is
    ``ui.column(kind="status")``. ``tone=`` is fixed. For a state value, ``tones=`` gives each value its tone and
    ``words=`` the sentence shown for it -- the rule a table's status column follows::

        ui.status(OrderState.stage, tones={"open": "info", "late": "warning"},
                  words={"open": "Open", "late": "Late"})

    Without ``tone=``, a value ``tones=`` does not name takes the tone its word means -- "Done" and "Approved"
    success, "Waiting" and "Pending" warning, "Failed" danger, "Running" info (``MEANINGS`` in
    ``lex.lex_app.reflex.ui.pages.vocab``); any other word shows neutral, as it is, and ``tones={"open":
    "neutral"}`` takes a word's meaning back. When a handler works out the tone itself, ``tone=`` takes a state
    value holding one (``tone=OrderState.tone``), as ``ui.message(tone=)`` does; a value that is no tone shows
    neutral. An empty value shows nothing. For a badge RFDS draws otherwise, put ``rfds.lozenge(...)`` in a
    ``ui.custom_block``.
    """
    if isinstance(tone, rx.Var):
        if tones is not None:
            raise ValueError("ui.status() takes its tone from a state value (tone=State.tone) or from tones= (a tone "
                             "per value), not both.")
        if words is not None and not isinstance(words, dict):
            raise TypeError(f"ui.status(words=) takes a dict from each value to its word; got {words!r}")
        return Status(word, tone, visible, (), tuple(dict(words or {}).items()))
    if tones is not None and tone is not None:
        raise ValueError("ui.status() takes tone= (one tone) or tones= (a tone per value), not both.")
    for name, given in (("tones", tones), ("words", words)):
        if given is not None and not isinstance(given, dict):
            raise TypeError(f"ui.status({name}=) takes a dict from each value to its {name[:-1]}; got {given!r}")
    wrong = [one for one in dict(tones or {}).values() if one not in TONES]
    if wrong:
        raise ValueError(f"ui.status(tones=) takes the tones {', '.join(TONES)}; got {wrong[0]!r}")
    return Status(word, None if tone is None else _tone(tone), visible, tuple(dict(tones or {}).items()),
                  tuple(dict(words or {}).items()))


@dataclasses.dataclass(eq=False)
class Message(Part):
    sentence: Any
    values: dict
    tone: str = "info"
    visible: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        import rfds

        if isinstance(self.tone, rx.Var):
            return toned_message(say(self.sentence, **self.values), self.tone.to(str))
        return notice(say(self.sentence, **self.values), tone=self.tone)


def message(sentence: Any, *, tone: Any = "info", visible: Any = None, **values: Any) -> Message:
    """A notice in place. ``{name}`` in the sentence is filled from ``values`` (not ``tone`` or ``visible``).

    ``tone`` is one of the tones, or a state value holding one (``tone=ImportState.outcome_tone``); a value that
    is no tone shows neutral. For several notices a handler writes, use ``ui.messages``; for one with a title or
    buttons of its own, ``rfds.inline_message(...)`` in a ``ui.custom_block``.
    """
    return Message(sentence, values, tone if isinstance(tone, rx.Var) else _tone(tone), visible)


@dataclasses.dataclass(eq=False)
class Messages(Part):
    lines: Any
    visible: Any = None
    marked: bool = False

    def _render(self, ctx: Build) -> rx.Component:
        import rfds

        if isinstance(self.lines, rx.Var):
            lines = self.lines.to(list[dict[str, str]])
            text = marked_blocks if self.marked else (lambda one: one)
            each = rx.foreach(lines, lambda line: toned_message(text(line["text"].to(str)), line["tone"].to(str)))
            return rx.cond(lines.length() > 0, rfds.stack(each))
        if not self.lines:
            return rx.fragment()
        written = written_blocks if self.marked else say
        return rfds.stack(*[notice(written(one["text"]), tone=one["tone"]) for one in self.lines])


#: A tool's lines in a marked message (G67), worked out in the browser for a state value's text -- the same as
#: :func:`blocks` on the server: ``- `` lines are a list's items, a ``_line_`` a caption, lines between two ```` ``` ````
#: preformatted, every other line a paragraph. Each block is ``{"k": "p"|"ul"|"cap"|"pre", "t": text, "i": items}``.
BLOCKS_JS = r"""((text) => {
  const out = []; let pre = null;
  for (const line of String(text ?? '').split(/\r?\n/)) {
    if (pre !== null) {
      if (line.trim() === '```') { out.push({k: 'pre', t: pre.join('\n'), i: []}); pre = null; } else pre.push(line);
      continue;
    }
    if (line.trim() === '```') { pre = []; continue; }
    const item = /^- (.*)$/.exec(line);
    if (item) {
      const last = out[out.length - 1];
      if (last && last.k === 'ul') last.i.push(item[1]); else out.push({k: 'ul', t: '', i: [item[1]]});
      continue;
    }
    const caption = /^_([^_].*)_$/.exec(line.trim());
    if (caption) { out.push({k: 'cap', t: caption[1], i: []}); continue; }
    if (line.trim() !== '') out.push({k: 'p', t: line, i: []});
  }
  if (pre !== null) out.push({k: 'pre', t: pre.join('\n'), i: []});
  return out;
})"""

_ITEM = re.compile(r"^- (.*)$")
_CAPTION = re.compile(r"^_([^_].*)_$")


def blocks(text: str) -> list[dict]:
    """A marked line's blocks, as :data:`BLOCKS_JS` works them out in the browser."""
    out: list[dict] = []
    pre: list | None = None
    for line in re.split(r"\r?\n", str(text or "")):
        if pre is not None:
            if line.strip() == "```":
                out.append({"k": "pre", "t": "\n".join(pre), "i": []})
                pre = None
            else:
                pre.append(line)
            continue
        if line.strip() == "```":
            pre = []
            continue
        item = _ITEM.match(line)
        if item:
            if out and out[-1]["k"] == "ul":
                out[-1]["i"].append(item.group(1))
            else:
                out.append({"k": "ul", "t": "", "i": [item.group(1)]})
            continue
        caption = _CAPTION.match(line.strip())
        if caption:
            out.append({"k": "cap", "t": caption.group(1), "i": []})
        elif line.strip():
            out.append({"k": "p", "t": line, "i": []})
    if pre is not None:
        out.append({"k": "pre", "t": "\n".join(pre), "i": []})
    return out


def _block_parts(kind: str) -> dict:
    return {"ul": {"data-lex-list": "true"}, "cap": {"data-lex-caption": "true"}, "pre": {"data-lex-pre": "true"}}[kind]


def written_blocks(text: str) -> Any:
    """A written marked line: one line as :func:`marked` draws it; with a list, a caption or a preformatted block,
    each block in its element -- every character text, never markup."""
    found = blocks(text)
    if len(found) <= 1 and (not found or found[0]["k"] == "p"):
        return marked(text)
    drawn: list = []
    for one in found:
        if one["k"] == "ul":
            drawn.append(rx.el.ul(*[rx.el.li(marked(item)) for item in one["i"]], custom_attrs=_block_parts("ul")))
        elif one["k"] == "cap":
            drawn.append(rx.el.p(one["t"], class_name="rfds-field-hint", custom_attrs=_block_parts("cap")))
        elif one["k"] == "pre":
            drawn.append(rx.el.pre(one["t"], custom_attrs=_block_parts("pre")))
        else:
            drawn.append(rx.el.div(marked(one["t"])))
    return rx.el.div(*drawn, custom_attrs={"data-lex-blocks": "true"})


def marked_blocks(text: Any) -> rx.Component:
    """A state value's marked line, its blocks worked out in the browser (:data:`BLOCKS_JS`), each drawn as
    :func:`written_blocks` draws them; ``**bold**`` and `` `code` `` in a paragraph or an item."""
    found = rx.Var(_js_expr=f"{BLOCKS_JS}({text})", _var_type=list[dict[str, Any]], _var_data=text._get_all_var_data())

    def block(one: Any) -> rx.Component:
        items = one["i"].to(list[str])
        return rx.match(
            one["k"].to(str),
            ("ul", rx.el.ul(rx.foreach(items, lambda item: rx.el.li(marked_text(item))),
                            custom_attrs=_block_parts("ul"))),
            ("cap", rx.el.p(one["t"].to(str), class_name="rfds-field-hint", custom_attrs=_block_parts("cap"))),
            ("pre", rx.el.pre(one["t"].to(str), custom_attrs=_block_parts("pre"))),
            rx.el.div(marked_text(one["t"].to(str))))

    return rx.el.div(rx.foreach(found, block), custom_attrs={"data-lex-blocks": "true"})


#: The two marks of :func:`marked`, as the browser splits a state value's text on them (the capture keeps the marks).
_MARKS_JS = "/(\\*\\*[^*\\n]+\\*\\*|`[^`\\n]+`)/"


def marked_text(text: Any) -> rx.Component:
    """A state value's text with ``**bold**`` and `` `code` `` drawn: split in the browser on the marks
    :func:`marked` reads, each piece a text node, a ``strong`` or a ``code`` -- never markup (React escapes it)."""
    data = text._get_all_var_data()
    pieces = rx.Var(_js_expr=f"String({text} ?? '').split({_MARKS_JS})", _var_type=list[str], _var_data=data)

    def piece(one: Any, index: Any) -> rx.Component:
        def js(expr: str, kind: type) -> Any:
            return rx.Var(_js_expr=expr.format(one=one, index=index), _var_type=kind,
                          _var_data=rx.vars.VarData.merge(one._get_all_var_data(), index._get_all_var_data()))

        # split() with a capture puts what the pattern matched at the odd places, and only there: a piece at an even
        # place is text whatever it looks like (``**a*b**`` matched nothing), as vocab.marked reads it on the server.
        bold = js("(({index}) % 2 === 1 && ({one}).startsWith('**'))", bool)
        code = js("(({index}) % 2 === 1 && ({one}).startsWith('`'))", bool)
        return rx.cond(bold, rx.el.strong(js("({one}).slice(2, -2)", str), custom_attrs={"data-lex-strong": "true"}),
                       rx.cond(code, rx.el.code(js("({one}).slice(1, -1)", str), custom_attrs={"data-lex-code": "true"}),
                               js("({one})", str)))

    return rx.fragment(rx.foreach(pieces, piece))


def messages(lines: Any, *, visible: Any = None, marked: bool = False) -> Messages:
    """Several notices in place, one RFDS inline message each, in order: what a handler has to say.

    ``lines`` is a state value holding a list of ``{"tone": ..., "text": ...}`` (a tone of the five; the text
    shown as it is), which a handler writes; an empty list shows nothing::

        class ImportState(ui.State):
            lines: list[dict[str, str]] = []

            @ui.action
            def check(self):
                self.lines = [{"tone": "success", "text": "12 rows read."},
                              {"tone": "warning", "text": "2 rows have no date."}]

        ui.messages(ImportState.lines)

    ``marked=True`` draws ``**bold**`` and `` `code` `` in each line, as ``ui.text`` draws a written sentence (the
    same two marks; every other character stays text, never markup). Use it for lines whose marks the handler wrote
    on purpose: a line holding someone's data could be emphasised by that data. Without it a line is plain text.
    A marked line may also hold a tool's blocks, one per line of its text: lines starting with ``- `` (first on the
    line; ``* `` stays text) are a list's
    items, a line written ``_like this_`` is a caption (small and muted), and the lines between two lines of
    ```` ``` ```` are preformatted (as written, in the mono font). That small set is all: no links, no HTML -- every
    other character is text.

    For one notice use ``ui.message``; for a notice that goes away by itself, a handler returns ``ui.toast``.
    A fixed list of such dicts is written in English and translated. Notices drawn otherwise (a title, buttons)
    are ``rfds.inline_message(...)`` in a ``ui.custom_block``.
    """
    if not isinstance(marked, bool):
        raise TypeError(f"ui.messages(marked=) is True or False; got {marked!r}")
    if isinstance(lines, rx.Var):
        return Messages(lines, visible, marked)
    if not isinstance(lines, (list, tuple)):
        raise TypeError(f"ui.messages() takes a state value holding a list of {{\"tone\", \"text\"}}, or such a "
                        f"list; got {lines!r}")
    for one in lines:
        if not (isinstance(one, dict) and isinstance(one.get("text"), str) and one.get("tone") in TONES):
            raise ValueError(f"ui.messages(): each line is {{\"tone\": one of {', '.join(TONES)}, \"text\": a "
                             f"sentence}}; got {one!r}")
    return Messages(tuple(lines), visible, marked)


@dataclasses.dataclass(eq=False)
class Note(Part):
    sentence: Any
    values: dict
    visible: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        return rx.el.p(say(self.sentence, **self.values), class_name="rfds-field-hint")


@dataclasses.dataclass(eq=False)
class LinesOf(Part):
    ui_name = "lines_of"

    key: str
    visible: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        from lex.lex_app.reflex.ui.state import State

        slot(ctx, self.key)
        return Messages(State.ui_lines.get(self.key, []))._render(ctx)


def lines_of(handler: Any, *, visible: Any = None) -> LinesOf:
    """The lines (``ui.lines``) the last run of ``handler`` said, one RFDS inline message each; nothing before.

    ``ui.lines_of(ImportState.check)``. Without it, a section has a place for the lines of each of its buttons'
    handlers at its top, a page for its actions' under its header, a form for its submit's under the form; on a
    page with no place for a handler (a table's row actions, a ``ui.each``), its lines are toasts, one each, as
    they are in a part in a raw page or a ``@ui.dashboard``, whose page lex.ui does not know. Write it to show them
    in a ``@ui.page`` anyway, or elsewhere on it. The lines leave with a new visit and the handler's next run,
    and are never stored with the state. A notice of your own is ``ui.message``; notices a handler keeps in a field
    of its state, ``ui.messages``. Lines drawn otherwise: read ``State.ui_lines`` (handler key -> ``{"tone",
    "text"}`` list) in a ``ui.custom_block``.
    """
    from lex.lex_app.reflex.ui import runs

    if getattr(getattr(handler, "fn", None), "__ui_kind__", "") not in ("action", "job"):
        raise TypeError(f"ui.lines_of() takes a @ui.action or @ui.job, whose ui.lines it shows; got {called(handler)}")
    return LinesOf(runs.key_of(handler), visible)


#: Page route -> the keys of the handlers whose lines it has a place for. Every page lex.ui builds is registered
#: (with no key when it has no place), and a part embedded in a page lex-app builds (``ui.embed`` in a raw
#: ``lex_page``) under that page's address; a part built without either (a ``@ui.dashboard``, an embed in a page
#: lex-app does not build) registers nowhere: lex.ui does not know the page that holds it, so its lines are toasts.
_SLOTS: dict[str, set] = {}


def page_built(ctx: Build) -> None:
    """The page ``ctx`` builds is one lex.ui knows: a handler without a place on it says its lines as toasts."""
    if ctx.route or ctx.address:
        _SLOTS.setdefault(ctx.route or ctx.address, set())


def slot(ctx: Build, key: str) -> None:
    """The page ``ctx`` builds has a place for ``key``'s lines: a ``@ui.page``'s route, or the address of the page
    lex-app builds that holds an embedded part (``ui.embed`` in a raw ``lex_page``); nothing for a part built
    without either (a ``@ui.dashboard``, an embed in a page lex-app does not build)."""
    if ctx.route or ctx.address:
        _SLOTS.setdefault(ctx.route or ctx.address, set()).add(key)


def has_slot(page: str, key: str) -> bool:
    """Whether the page ``page`` (the route the tab shows) has a place for ``key``'s lines: a page lex.ui built that
    holds one. Anything else -- another page, a raw page, no page -- is ``False``: the lines are toasts."""
    return bool(page) and key in _SLOTS.get(page, ())


def said_by(parts: Any) -> list[str]:
    """The keys of the handlers the buttons among ``parts`` run (a menu's too), in order, each once."""
    from lex.lex_app.reflex.ui import runs

    found: list[str] = []
    for part in parts:
        handlers = [one.runs_handler for one in part.items if isinstance(one, Button)] if isinstance(part, Menu) \
            else [part.runs_handler] if isinstance(part, Button) else []
        for handler in handlers:
            if handler is None:
                continue
            key = runs.key_of(handler)
            if key not in found:
                found.append(key)
    return found


def lines_for(parts: Any, given: Any = ()) -> list:
    """A place for the lines of each handler the buttons among ``parts`` run, except those ``given`` already has."""
    shown = {one.key for one in given if isinstance(one, LinesOf)}
    return [LinesOf(key) for key in said_by(parts) if key not in shown]


def note(sentence: Any, *, visible: Any = None, **values: Any) -> Note:
    """A small muted line under a heading or a control: what the reader should know in passing.

    ``ui.note("Figures in thousands of euros.")`` -- RFDS's hint text, the line a form field has under its
    label. ``{name}`` is filled from ``values``; a state value is shown as it is. For a notice that matters, use
    ``ui.message``; for an explanation the reader opens, ``ui.help``; for text set otherwise, RFDS's or Reflex's
    component in a ``ui.custom_block``.
    """
    return Note(sentence, values, visible)


@dataclasses.dataclass(eq=False)
class Help(Part):
    ui_name = "help"

    sentence: Any
    values: dict
    visible: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        import rfds

        if isinstance(self.sentence, (str, rx.Var)):
            return help_tip(None, self.sentence, **self.values)
        lines = list(self.sentence) if isinstance(self.sentence, (list, tuple)) else [self.sentence]
        body = [_help_part(ctx, part) if isinstance(part, Part) else rx.el.p(marked(part, **self.values))
                for part in lines]
        return rfds.toggletip(say("Help"), *body, icon="help")


def _help_parts() -> tuple:
    """What ``ui.help`` shows besides a sentence: a ``ui.text``, a ``ui.note``, a ``ui.each`` over a state list."""
    return (Text, Note, Each)


def _help_part(ctx: Build, part: Part) -> rx.Component:
    """A help's part, built; a ``ui.each`` is built with its function's parts checked as it makes them."""
    if isinstance(part, Each):
        inner = part

        def render(item: Any) -> Part:
            made = inner.render(item)
            if not isinstance(made, _help_parts()):
                raise ctx.fail(f"the function given to `ui.each` inside a `ui.help` returned {called(made)}.",
                               "A help shows sentences: return `ui.text(...)` or `ui.note(...)`.")
            return made

        part = Each(part.items, render, part.visible)
    return part.build(ctx)


def help_(sentence: Any, *, visible: Any = None, **values: Any) -> Help:
    """A "?" that opens an explanation: RFDS's toggletip, for what a label or heading alone does not say.

    ``ui.help("Net of fees, before carried interest.")`` sits where it is placed. The explanation may be longer than
    a sentence: a list of lines (``ui.help(["Rows without a date are skipped.", "Fix them in the file."])``, a
    paragraph each), a ``ui.text`` or ``ui.note``, a ``ui.each`` over a list in the state
    (``ui.help(ui.each(Check.hints, lambda line: ui.text(line)))``), or a list mixing them. Beside a fact, a button
    or a section's heading, give that part ``help="..."`` instead: the "?" then names what it explains for screen
    readers. A line may carry ``**bold**`` and `` `code` `` (``ui.help("Use **Retry** or `--force`.")``), drawn in
    RFDS's text styles; anything else in it is plain text. A form field's ``help=`` is the hint line under it. For text that is always shown, ``ui.note``; for a
    "?" with a title or links, ``rfds.toggletip(...)`` in a ``ui.custom_block``.
    """
    if isinstance(sentence, (list, tuple)):
        if not sentence:
            raise ValueError("ui.help([...]) takes at least one line")
        given = list(sentence)
    else:
        given = [sentence]
    for one in given:
        if isinstance(one, Part):
            if not isinstance(one, _help_parts()):
                raise TypeError(f"ui.help() shows sentences, ui.text, ui.note and ui.each over a list; got "
                                f"{type(one).__name__}. A fact or a button goes in the page, beside the \"?\".")
        elif not isinstance(one, (str, rx.Var)):
            raise TypeError(f"ui.help() takes a sentence, a list of lines or ui.text / ui.note / ui.each; got {one!r}")
    return Help(sentence, values, visible)


#: What ``ui.stat`` takes as ``kind=``, and RFDS's KPI tile kind for it.
_STAT_KINDS = {"number": "number", "money": "amount", "percent": "ratio", "date": "date", "datetime": "instant",
               "year": "identifier", "text": "identifier"}
#: The most figures RFDS's metrics bar holds.
MAX_STATS = 6


#: What ``ui.stat(tone=)`` takes (RFDS's status tones, without neutral).
STAT_TONES = ("success", "warning", "danger", "info")


@dataclasses.dataclass(eq=False)
class Stat(Part):
    label: Any
    value: Any
    kind: str = "number"
    currency: Any = None
    help: Any = None
    visible: Any = None
    tone: Any = None
    note: Any = None
    wide: bool = False

    def _render(self, ctx: Build) -> rx.Component:
        import rfds

        kind = "count" if self.kind == "number" and _whole(self.value) else _STAT_KINDS[self.kind]
        extra: dict[str, Any] = {} if self.help is None else {"info": say(self.help)}
        if self.currency is not None:
            extra["currency"] = self.currency
        if self.note is not None:       # RFDS's footnote under the figure (G66)
            extra["footnote"] = self.note if isinstance(self.note, rx.Var) else say(self.note)
        # Marked for lex-app's stylesheet: the design's compact tile; a tone colours its value with RFDS's token; a
        # wide tile spans two columns of its bar.
        extra["custom_attrs"] = {"data-lex-stat": "true",
                                 **({"data-lex-stat-tone": self.tone} if self.tone is not None else {}),
                                 **({"data-lex-stat-wide": "true"} if self.wide else {})}
        value = day_of(self.value) if self.kind == "date" else self.value      # a date-time: its day (batch S, S3)
        tile = rfds.kpi_tile(label=say(self.label), value=value, kind=kind, **extra)
        if self.kind == "money":
            self._compact_below_thousand(tile)
        return tile

    def _compact_below_thousand(self, tile: rx.Component) -> None:
        """A money figure under 1,000 in the compact style its larger neighbours have: "€0", "€512" -- never "€0.00"
        beside "€66.8M" (batch S, S8). RFDS's tile shows such an amount with its currency's decimals."""
        import rfds

        from lex.lex_app.reflex.ui.pages import tree

        value = self.value
        small = rfds.money(value, self.currency, digits=0, class_name="rfds-value rfds-num rfds-kpi-tile-number")
        if isinstance(value, rx.Var):
            below = rx.Var(_js_expr=f"(Math.abs(Number({value!s})) < 1000)", _var_type=bool,
                           _var_data=value._get_all_var_data())
        else:
            try:
                below = abs(float(value)) < 1000
            except (TypeError, ValueError):
                return

        def shown(node: Any) -> Any:
            first = node.children[0]
            if isinstance(below, bool):
                node.children[0] = small if below else first
            else:
                node.children[0] = rx.cond(below, small, first)
            return node

        tree.replace(tile, tree.has_class("rfds-kpi-tile-value"), shown, what="a key figure's value")


def stat(label: Any, value: Any, *, kind: str = "number", currency: Any = None, help: Any = None,  # noqa: A002
         visible: Any = None, tone: Any = None, note: Any = None, wide: bool = False) -> Stat:
    """One key figure as RFDS's KPI tile: its label, its value large, ``help=`` behind a "?".

    For the few numbers a page is about ("Net asset value", "Open orders"); several in a row -- in a section,
    or ``ui.stats([...])`` -- are one RFDS metrics bar. ``kind`` is number (the default; a whole number without
    decimals, a large one shortened: "1.2K"), money (in ``currency=``), percent (a ratio: 0.6 shows 60%), date,
    datetime, year or text::

        ui.stat("Net asset value", FundState.nav, kind="money", currency="EUR", help="After fees.")

    ``tone=`` colours the figure with RFDS's status colour -- ``"success"``, ``"warning"``, ``"danger"`` or
    ``"info"`` -- for a figure that says how things stand (``ui.stat("Rows without a date", 2, tone="warning")``).
    It may be a state value (``tone=Check.gaps_tone``); a value that is no tone (``""``) leaves the figure plain.
    The tones say how things stand for the system, not whether a number is good news. ``note="Above last year"``
    is a line under the figure (RFDS's footnote; a sentence or a state value); ``wide=True`` spans two columns of
    its metrics bar, for a figure that needs the room. A detail among others is a
    ``ui.fact``; a tile RFDS draws otherwise (a trend line, a target) is ``rfds.kpi_tile(...)`` in a
    ``ui.custom_block``.
    """
    if kind not in _STAT_KINDS:
        raise ValueError(f"ui.stat(kind=) is one of {', '.join(_STAT_KINDS)}; got {kind!r}")
    if currency is not None and kind != "money":
        raise ValueError(f"ui.stat(currency=) goes with kind=\"money\"; got kind={kind!r}")
    if tone is not None and not isinstance(tone, rx.Var) and tone not in STAT_TONES:
        raise ValueError(f"ui.stat(tone=) is one of {', '.join(STAT_TONES)} (or a state value holding one); "
                         f"got {tone!r}")
    if not isinstance(wide, bool):
        raise TypeError(f"ui.stat(wide=) is True or False; got {wide!r}")
    if note is not None and not isinstance(note, rx.Var) and not (isinstance(note, str) and note.strip()):
        raise TypeError(f"ui.stat(note=) is a sentence under the figure, or a state value holding one; got {note!r}")
    return Stat(label, value, kind, currency, help, visible, tone, note, wide)


def stats_bar(ctx: Build, parts: list, label: Any) -> rx.Component:
    """Key figures side by side: RFDS's metrics bar, named ``label`` for screen readers."""
    import rfds

    if len(parts) > MAX_STATS:
        raise ctx.fail(f"{len(parts)} key figures stand in one row, and RFDS's metrics bar holds at most "
                       f"{MAX_STATS}.",
                       "Show the most important ones; put the rest in a section of `ui.fact(...)`, or in a table.")
    bar = rfds.metrics_bar(*build_all(ctx, parts), label=say(label), custom_attrs={"data-lex-stats": "true"})
    # Their count, for lex-app's stylesheet: four figures wrap two and two, never three and one (batch S, S13).
    return rx.el.div(bar, custom_attrs={"data-lex-stats-of": str(len(parts))})


@dataclasses.dataclass(eq=False)
class Stats(Part):
    items: tuple
    label: Any = "Key figures"
    visible: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        return stats_bar(ctx, list(self.items), self.label)


def stats(items: Any, *, label: Any = "Key figures", visible: Any = None) -> Stats:
    """Key figures in one row: RFDS's metrics bar of ``ui.stat`` tiles (at most six), named ``label``.

    ``ui.stats([ui.stat("Funds", S.funds), ui.stat("Net asset value", S.nav, kind="money")],
    label="Fund figures")``. Stats that follow one another in a section are put in one bar without it;
    ``ui.stats`` gives the group its name. A bar RFDS draws otherwise is ``rfds.metrics_bar(...)`` in a
    ``ui.custom_block``.
    """
    given = list(items) if isinstance(items, (list, tuple)) else None
    if not given or not all(isinstance(one, Stat) for one in given):
        raise TypeError(f"ui.stats() takes a list of ui.stat(...); got {items!r}")
    return Stats(tuple(given), label, visible)


def _marked(inner: rx.Component, wrapper: rx.Component) -> rx.Component:
    """``wrapper`` carrying the RFDS metadata of the control it wraps.

    The one place lex.ui reaches into RFDS's private metadata. RFDS's page header reads a
    control's kind and intent from it -- which action is the primary one, what is a menu entry --
    and a ``visible=`` wrapper has none of its own, so the control would lose its role.
    """
    from rfds.components.actions._common import get_meta, set_meta

    return wrapper if wrapper is inner else set_meta(wrapper, **get_meta(inner))


@dataclasses.dataclass(eq=False)
class Link(Part):
    label: Any
    to: Any = None
    values: dict = dataclasses.field(default_factory=dict)
    record: Any = None
    href: str | None = None
    visible: Any = None
    icon: str | None = None             # in lex-app's frame: the entry's icon
    badge: Any = None                   # in lex-app's frame: a count beside the entry
    requires: tuple | None = None       # in lex-app's frame: who the entry is drawn for

    def target(self, ctx: Build) -> tuple[Any, bool]:
        """Where the link leads, and whether that is an outside site."""
        if self.to is not None:
            return links.href(ctx, self.to, self.values), False
        if self.record is not None:
            from lex.lex_app.reflex.embed import lex_app_base_url

            model, pk = self.record
            return (lex_app_base_url().rstrip("/") + "/" + model._meta.model_name + "/"
                    + links.piece(ctx, "pk", pk, instead="Write `record=(Model, row.id)`.") + "/show"), True
        return self.href, True

    def click(self, ctx: Build) -> Any:
        self.in_page(ctx)
        where, outside = self.target(ctx)
        return rx.redirect(where, is_external=outside)

    def in_page(self, ctx: Build) -> None:
        """Refuse the frame's words (``badge=``, ``requires=``, ``icon=``) on a link in a page."""
        if self.badge is not None:
            raise ctx.fail(f"the link `{self.label}` has `badge=`, a count beside an entry of lex-app's frame.",
                           "Show a count in a page with a state value: `ui.text(\"{count} waiting\", count=State.waiting)`.")
        if self.requires is not None:
            raise ctx.fail(f"the link `{self.label}` has `requires=`, which decides an entry of lex-app's frame on the "
                           "server.", "In a page, `visible=` decides what is shown -- `visible=ui.read(Model)` or a "
                           "state value -- and the page's handlers what is allowed.")
        if self.icon is not None:
            raise ctx.fail(f"the link `{self.label}` has `icon=`, the icon of an entry of lex-app's frame.",
                           "In a page a link is its words; a button has an icon: `ui.button(\"Search\", to=page, "
                           "icon=\"search\")`.")

    def menu_entry(self, ctx: Build) -> rx.Component:
        return menu_entry(ctx, self.label, self.click(ctx), self.visible)

    def _wrap(self, ctx: Build, component: rx.Component) -> rx.Component:
        return _marked(component, shown(ctx, component, self.visible))

    def _render(self, ctx: Build) -> rx.Component:
        import rfds

        self.in_page(ctx)
        where, outside = self.target(ctx)
        if ctx.place == "actions":
            return rfds.button(say(self.label), intent="secondary", on_click=rx.redirect(where, is_external=outside))
        if ctx.place == "row":          # an action of a table's row: RFDS's small ghost button, as a button's there
            return rfds.button(say(self.label), intent="tertiary", size="sm",
                               on_click=rx.redirect(where, is_external=outside))
        return rfds.link(say(self.label), href=where, external=outside)


def link(label: Any, *, to: Any = None, record: Any = None, href: str | None = None, visible: Any = None,
         icon: str | None = None, badge: Any = None, requires: Any = None, **values: Any) -> Link:
    """Goes somewhere: ``to=`` a page (with its parameters by name), ``record=(Model, pk)``, or ``href=`` an outside site.

    In lex-app's frame (``ui.frame``: the navigation, the user menu, the header) a link is an entry and
    takes three words more: ``icon=`` (an RFDS icon), ``badge=`` (a count beside it: a function of the
    user, or a whole-number state value) and ``requires=`` (what ``requires=`` takes everywhere: the
    entry is drawn only for users who meet it, decided on the server; a link to a page that has a
    ``requires=`` is guarded by it as well). In a page they are refused: there ``visible=`` decides what
    is shown, and the handlers what is allowed.
    """
    given = [name for name, value in (("to", to), ("record", record), ("href", href)) if value is not None]
    if len(given) != 1:
        raise ValueError("ui.link() takes exactly one of to=, record= or href=; got " + (", ".join(given) or "none")
                         + ". Write `ui.link(\"Open\", to=some_page, key=...)`.")
    if values and to is None:
        raise ValueError(f"ui.link(): {', '.join(values)} can only be given with to=, as the page's parameters.")
    if href is not None and not (isinstance(href, str) and links.safe_target(href) is not None
                                 and not href.startswith(("/", "?"))):
        raise ValueError(f"ui.link(href=) is for an outside site and takes a fixed address starting with https://; "
                         f"got {href!r}. For a page of the dashboards use to=. Mail and phone links are not supported yet.")
    if record is not None and not (isinstance(record, tuple) and len(record) == 2 and hasattr(record[0], "_meta")
                                   and record[1] is not None):
        raise ValueError("ui.link(record=) takes (Model, pk): `record=(Fund, row.id)`.")
    if icon is not None and (not isinstance(icon, str) or not icon):
        raise ValueError(f"ui.link(icon=) takes the name of an RFDS icon, such as icon=\"search\"; got {icon!r}.")
    if requires is not None:
        from lex.lex_app.reflex.ui import guard

        try:
            requires = guard.normalise(requires)
        except (TypeError, ValueError) as wrong:
            raise TypeError(f"ui.link(requires=): {wrong}") from None
    return Link(label, to, values, record, href, visible, icon, badge, requires)


@dataclasses.dataclass(eq=False)
class Button(Part):
    label: Any
    handler: Any = None
    to: Any = None
    values: dict = dataclasses.field(default_factory=dict)
    tone: str = "neutral"
    icon: str | None = None
    visible: Any = None
    primary: bool = False               # set by the kind: the first action of a page
    args: tuple = ()                    # values passed to the handler (a row's key)
    disabled: Any = None                # why it cannot be pressed now ("" or None: it can)
    confirm: Any = None                 # the question asked before the handler runs
    ask: tuple = ()                     # the fields of a small dialog whose values go to the handler
    help: Any = None                    # a "?" beside it, opening this sentence
    opens: Any = None                   # the ui.dialog it opens, with ``args`` as the dialog's values
    needs: Any = None                   # "one"/"many": ticked rows; a tuple: a side button's fields
    quiet: bool = False                 # set by the kind: a danger action beside the primary, outlined (batch S, S9)

    @property
    def runs_handler(self) -> Any:
        """The lex.ui handler pressing it runs: its own, or the submit of the dialog it opens (else ``None``)."""
        if self.opens is not None:
            return self.opens.submit
        return self.handler if getattr(getattr(self.handler, "fn", None), "__ui_kind__", "") in ("action", "job") \
            else None

    def click(self, ctx: Build) -> Any:
        if self.to is not None:
            return rx.redirect(links.href(ctx, self.to, self.values))
        from lex.lex_app.reflex.ui.pages import steps

        if isinstance(self.needs, tuple):
            raise ctx.fail(f"the button `{self.label}` has `needs={list(self.needs)!r}` outside a form's `buttons=`.",
                           "A list of fields goes with a button beside a form's submit: `ui.form(..., buttons=["
                           "ui.button(\"Save draft\", State.save_draft, needs=[\"title\"])])`.")
        if self.needs is not None and ctx.place != "toolbar":
            raise ctx.fail(f"the button `{self.label}` has `needs=\"{self.needs}\"` outside a table's toolbar.",
                           "A button that needs ticked rows goes in the table's actions: `ui.table(State.rows, "
                           "select=\"many\", actions=[ui.button(\"Send\", State.send, needs=\"many\")])`.")
        # a locked step's handler, a keyed list's handler, sit nowhere else
        steps.placed(ctx, self.handler, keyed=self.keyed(ctx) if self.runs_handler is not None else None)
        self.takes_values(ctx)
        from lex.lex_app.reflex.ui import handlers as ui_handlers
        from lex.lex_app.reflex.ui import review as reviews

        if self.opens is None and reviews.dialog_button(self.handler):
            raise ctx.fail(f"the button `{self.label}` runs `{getattr(self.handler.fn, '__qualname__', '')}`, which "
                           f"a dialog's button or load= runs with the values the server holds for that dialog.",
                           "Give this button a handler of its own (both may call a method of the state, "
                           "self._...(...)), or place it inside the dialog.")

        for after in ui_handlers.opens_after(self.runs_handler):     # @ui.job(opens_after=): built beside it (G75)
            from lex.lex_app.reflex.ui.pages import dialogs

            dialogs.follow_up(ctx, after)
        if self.opens is not None:
            from lex.lex_app.reflex.ui.pages import dialogs

            return dialogs.opened(ctx, self)
        from lex.lex_app.reflex.ui import review as reviews

        options = getattr(getattr(self.handler, "fn", None), "__ui_options__", None) or {}
        if isinstance(options.get("confirm"), reviews.Review):     # the job's review is its question
            if self.confirm is not None or self.ask:
                raise ctx.fail(f"the button `{self.label}` has `{'confirm' if self.confirm is not None else 'ask'}=` "
                               f"and its job is reviewed (`@ui.job(confirm=ui.review(...))`).",
                               "Leave the button's question out: the job's review asks before it runs.")
            from lex.lex_app.reflex.ui.pages import jobparts

            return jobparts.review_dialog(ctx, self)
        if self.confirm is not None or self.ask:
            from lex.lex_app.reflex.ui.pages import forms

            return forms.dialog(ctx, self)
        if self.tone == "danger":
            raise ctx.fail(f"the button `{self.label}` has `tone=\"danger\"` and no `confirm=`.",
                           "Ask before it runs, naming the action and its object: "
                           "`ui.button(\"Close order\", State.close, tone=\"danger\", confirm=\"Close this order?\")`.")
        if not self.args and getattr(getattr(self.handler, "fn", None), "__ui_options__", {}).get("queue"):
            return self.handler("")             # a queue's Start: every row
        from reflex_base.event import EventHandler

        if isinstance(self.handler, EventHandler):
            return self.handler(*self.args)     # the values written; a parameter left out receives its default
        return self.handler(*self.args) if self.args else self.handler

    def keyed(self, ctx: Build) -> Any:
        """The list (``picks.Held``) whose item's key this button hands on first, in a keyed item (``ui.each(key=)``,
        ``ui.field_rows(beside=)``), else ``None``. Its handler -- or, with ``opens=``, its dialog's submit -- then
        takes that list's keys only, checked on the server against the items the state holds now, and sits nowhere
        else (:func:`picks.place_key`), learned by this build in every process."""
        return keyed_by(ctx, self.args)

    def takes_values(self, ctx: Build) -> None:
        """Refuse the build when the handler's parameters do not take the button's values.

        A parameter without a default needs its value after the handler; one with a default may be left out and
        receives it. A table's own buttons (``needs=``, group actions) are given their values by the table, an
        ``ask=`` button the dialog's values too: checked where those are given.
        """
        import inspect

        from reflex_base.event import EventHandler

        handler = self.handler
        if not isinstance(handler, EventHandler) or handler.state is None or self.ask or self.needs is not None \
                or ctx.table_held:
            return
        if not self.args and getattr(getattr(handler, "fn", None), "__ui_options__", {}).get("queue"):
            return                              # a queue's Start is given "" (every row)
        try:
            signature = inspect.signature(handler.fn)
        except (TypeError, ValueError):
            return
        body = getattr(handler.fn, "__ui_fn__", handler.fn)
        params = list(signature.parameters.values())[1:]
        spread = next((one for one in params if one.kind is inspect.Parameter.VAR_POSITIONAL), None)
        if spread is not None and self.args:
            raise ctx.fail(f"the button `{self.label}` gives `{body.__name__}` values, and it takes them as "
                           f"`*{spread.name}`: the browser hands each value to a parameter by its name, so "
                           f"`*{spread.name}` would get one value under its name and the call would fail.",
                           f"Name the parameters the values go to: `def {body.__name__}(self, key, note=\"\")`.")
        only = [one for one in params if one.kind is inspect.Parameter.POSITIONAL_ONLY]
        if only and (self.args or any(one.default is inspect.Parameter.empty for one in only)):
            names = ", ".join(f"`{one.name}`" for one in only)
            raise ctx.fail(f"the button `{self.label}` runs `{body.__name__}`, whose {names} come before `/` "
                           f"(positional-only): the browser hands each value to a parameter by its name, so the "
                           f"call would fail.",
                           f"Take the values by name: drop the `/` from `def {body.__name__}(...)`.")
        # As Reflex hands a button's values on: in order, to the parameters by name -- keyword-only ones too.
        named = [one for one in params if one.kind in (inspect.Parameter.POSITIONAL_OR_KEYWORD,
                                                       inspect.Parameter.KEYWORD_ONLY)]
        left = named[len(self.args):]
        if len(self.args) > len(named) or any(one.default is inspect.Parameter.empty for one in left):
            names = list(signature.parameters)[1:]
            given = len(self.args)
            raise ctx.fail(f"the button `{self.label}` runs `{body.__name__}`, which takes "
                           f"({', '.join(['self', *names])}); the button gives it {given} "
                           f"value{'' if given == 1 else 's'}.",
                           f"Give each value after the handler, in order: `ui.button(\"{self.label}\", "
                           f"State.{body.__name__}, row[\"id\"])`. A parameter with a default may be left out: it "
                           "receives its default, never the browser's click.") from None

    def menu_entry(self, ctx: Build) -> rx.Component:
        if self.help is not None:
            raise ctx.fail(f"the button `{self.label}` has `help=`, and it is shown as an entry of a menu, which "
                           "has no room for its \"?\".",
                           "Make it one of the first two actions, or explain it where the page shows it: "
                           "`ui.note(...)` or `ui.help(...)` in a section.")
        click, why_not = self.click(ctx), self._why_not(ctx)
        if isinstance(why_not.get("disabled"), rx.Var):
            # RFDS's entry does nothing while a state value disables it by conditioning one event: the event
            # that opens a dialog, or the handler. More (a dialog's fields set first) it cannot condition, so
            # the entry is then disabled without saying why.
            events = click if isinstance(click, list) else [click]
            if len(events) == 1:
                click = events[0]
            else:
                why_not.pop("disabled_reason")
        return menu_entry(ctx, self.label, click, self.visible, tone=self.tone, icon=self.icon, **why_not)

    def _wrap(self, ctx: Build, component: rx.Component) -> rx.Component:
        if self.help is not None:                       # the "?" beside it, carrying the button's role
            component = _marked(component, rx.fragment(component, help_tip(self.label, self.help)))
        return _marked(component, shown(ctx, component, self.visible))

    def _why_not(self, ctx: Build) -> dict[str, Any]:
        """RFDS's ``disabled`` and ``disabled_reason`` for ``disabled=``: nothing while it can be pressed."""
        if isinstance(self.disabled, tuple):            # (state value, reason): greyed while the value holds
            flag, reason = self.disabled
            return exclusive_why_not(ctx, self.runs_handler,
                                     {"disabled": flag, "disabled_reason": rx.cond(flag, say(reason), None)})
        if isinstance(self.disabled, rx.Var):           # a reason per row, or from the state; "" lets it be pressed
            if self.disabled._var_type in (bool, int, float):
                raise ctx.fail(f"a button's `disabled=` is a {self.disabled._var_type.__name__} from the state.",
                               "Give the reason as text: a field holding the sentence, and \"\" when the "
                               "button can be pressed -- or a yes/no value with its sentence, "
                               "disabled=(State.flag, \"Why it cannot be pressed.\").")
            reason = self.disabled.to(str)
            return exclusive_why_not(ctx, self.runs_handler,
                                     {"disabled": reason != "", "disabled_reason": rx.cond(reason != "", reason, None)})
        if self.disabled:
            return {"disabled": True, "disabled_reason": say(self.disabled)}
        return exclusive_why_not(ctx, self.runs_handler, {})

    def _render(self, ctx: Build) -> rx.Component:
        import rfds

        intent = "danger" if self.tone == "danger" else "primary" if self.primary else "secondary"
        extra: dict[str, Any] = {}
        if ctx.place == "row":          # RFDS's action in a table's row: a small ghost button (a danger one is a menu entry)
            intent = "danger" if self.tone == "danger" else "tertiary"
            extra["size"] = "sm"
        elif ctx.place == "cell":       # a table's cell (``ui.column(show=)``): a small button, the cell's own value
            extra["size"] = "sm"
        if self.opens is None and self.runs_handler is not None:
            from lex.lex_app.reflex.ui import runs

            runs.name_job(self.handler, self.label)     # its refusals name the job as this button does
            # The button knows its handler: it shows it running -- for a row's button this row's run, not another's.
            extra["loading"] = runs.running(self.handler, *self.args[:1])
        elif self.opens is not None and self.opens.submit is not None:
            from lex.lex_app.reflex.ui import runs

            extra["loading"] = runs.running(self.opens.submit, *self.args[:1])
        extra.update(self._why_not(ctx))
        label = say(self.label)
        if self.opens is not None and isinstance(self.label, rx.Var):
            # A value as the button that changes it: never blank (the dialog's title while it is empty), and named
            # by what it opens and the value ("Choose a region: North").
            from lex.lex_app.reflex.ui.pages import dialogs

            value, title = self.label.to(str), dialogs._title(self.opens)
            label = rx.cond(value != "", value, title)
            extra["custom_attrs"] = {"aria-label": rx.cond(value != "", say("{title}: {value}", title=title,
                                                                             value=value), title),
                                     "data-lex-value-button": "true"}
        drawn = rfds.button(label, intent=intent, icon=self.icon, on_click=pressed(self.click(ctx)), **extra)
        if self.quiet and intent == "danger":
            quiet_danger(drawn)
        return drawn


def quiet_danger(drawn: rx.Component) -> rx.Component:
    """RFDS's danger button outlined instead of filled: a page's one loud action is its primary, and a danger beside
    it ("Start over") keeps its red words and line without a second filled button (batch S, S9)."""
    from lex.lex_app.reflex.ui.pages import tree

    def outlined(node: Any) -> Any:
        node.variant = rx.Var.create("outline")
        return node

    if "rfds-button" in tree.classes(drawn):
        return outlined(drawn)
    tree.replace(drawn, tree.has_class("rfds-button"), outlined, what="a danger button")
    return drawn


def keyed_by(ctx: Build, args: tuple) -> Any:
    """The list (``picks.Held``) a button's values hand on the key of: in a keyed item, when its first value is the
    item's key (``item["id"]``); else ``None``."""
    if not ctx.each or not args:
        return None
    owner, field, key_name, *rest = ctx.each
    item, where = rest[-1], (rest[0] if len(rest) == 2 else ())     # where: what else the item must hold
    from lex.lex_app.reflex.ui import picks

    rows = picks.ROWS in tuple(where)                               # a ui.field_rows list (G95)
    shown = next((one[1] for one in where if one[0] == picks.SHOWN), "")   # its visible= field (R2-1)
    where = tuple(one for one in where if one != picks.ROWS and one[0] != picks.SHOWN)
    # A table's cell (no field): the row's key is its own key field, and also "id", which holds that same key in the
    # browser (``rows_table._wire``) -- either names the row.
    names = {str(item[key_name])} | ({str(item["id"])} if not field else set())
    if not isinstance(args[0], rx.Var) or str(args[0]) not in names:
        return None
    return picks.Held(owner.get_full_name(), field, key_name, None, tuple(where), rows=rows, shown=shown)


def pressed(events: Any) -> Any:
    """``events`` for a button's ``on_click``, which never hands them the browser's click.

    Reflex gives a clicked button's handler the pointer event in every parameter its event leaves out
    (``def export(self, fmt="csv")`` placed bare received ``fmt={"button": 0, ...}``; with ``fmt: str`` the page did
    not build). Sent from a function taking nothing, the events carry only the values written: a parameter left out
    receives its default on the server. A menu entry's ``on_select`` hands nothing, so a menu takes the events as
    they are (and can grey them out with ``rx.cond``, which a function cannot be).
    """
    from reflex_base.event import EventHandler, EventSpec

    if isinstance(events, EventHandler):
        events = events()
    if isinstance(events, EventSpec) or (
            isinstance(events, list) and events and all(isinstance(one, EventSpec) for one in events)):
        return lambda: events
    return events


def button(label: Any, handler: Any = None, *args: Any, to: Any = None, confirm: Any = None, ask: Any = (),
           tone: str = "neutral", icon: str | None = None, visible: Any = None, disabled: Any = None,
           help: Any = None, opens: Any = None, needs: Any = None,
           **values: Any) -> Button:  # noqa: A002 - the design's word
    """Runs a handler, or opens a page (``to=``, with the page's parameters by name).

    A button shows its handler running. ``confirm="Close this order?"`` asks that question before
    the handler runs; a ``tone="danger"`` button must ask first (``confirm=``, ``ask=``, ``opens=`` or a
    job reviewed with ``@ui.job(confirm=ui.review(...))``). ``ask=[ui.field("reason",
    required=True)]`` opens a small dialog with those fields; the handler receives what was
    entered as its last argument, ``values``, checked as a form's values are::

        @ui.action
        def decline(self, key, values):
            orders.decline(key, values["reason"])

        ui.button("Decline", OrdersState.decline, row["id"], ask=[ui.field("reason", required=True)])

    Values after the handler are passed to it: in a table's ``row_actions``,
    ``ui.button("Approve", State.approve, row["id"])``; the button then shows that row's run.
    The values come back from the browser: check them in the handler. The handler receives those
    values and never the browser's click: a parameter with a default the button leaves out receives
    its default (``def export(self, fmt="csv")`` placed bare runs with ``"csv"``); one without a
    default needs its value here, or the page stops when it is built. In ``ui.each`` or a table's
    rows, a button with ``confirm=`` or ``ask=`` has fixed words: its one dialog serves every item.

    ``disabled=`` says why it cannot be pressed now: the button stays in its place, greyed, and
    shows the reason when pointed at or focused. Give the sentence, or a field holding it -
    ``disabled=row["blocked"]``, where ``""`` lets that row's button be pressed -- or, while a state value
    holds, a pair: ``disabled=(Mine.scope == "mine", "This is shown.")`` greys the button while the value is
    true (the current choice of a row of buttons). Like ``visible=``, it decides what is shown: the handler
    still checks.

    ``help="Sends the plan to the bank; it cannot be taken back."`` puts a "?" beside the button that opens the
    sentence. A button shown as an entry of a "More actions" menu has no room for it.

    ``opens=EDIT`` opens a dialog declared with ``ui.dialog``; the values after the label are the dialog's (its
    check's and its submit's, which take as many): ``ui.button("Change deadline", row["id"], opens=EDIT)``. The
    dialog's submit runs, so a handler among the values is refused.

    ``needs=["title"]`` on a button in ``ui.form(buttons=)`` names the fields it needs filled (the others may be
    empty for it). ``needs="many"`` (or ``"one"``) makes it a table's action for the rows ticked in it, in
    ``ui.table(select=..., actions=[...])``: greyed until rows are ticked, its handler taking ``keys``
    (``"one"``: ``key``), checked on the server against the table's rows.
    """
    disabled = _disabled(disabled)
    if isinstance(needs, (list, tuple)):    # a button beside a form's submit: the fields it needs (``ui.form(buttons=)``)
        if not needs or not all(isinstance(one, str) and one.isidentifier() for one in needs):
            raise ValueError(f"ui.button(needs=[...]) names the form's fields the button needs filled, by their keys: "
                             f"`needs=[\"title\"]`; got {needs!r}")
        needs = tuple(needs)
    elif needs is not None:
        if needs not in ("one", "many"):
            raise ValueError(f"ui.button(needs=) is \"one\" or \"many\": how many ticked rows the action takes; "
                             f"got {needs!r}")
        if getattr(getattr(handler, "fn", None), "__ui_kind__", "") not in ("action", "job"):
            raise TypeError("ui.button(needs=) runs a @ui.action or a @ui.job for the ticked rows: "
                            "`ui.button(\"Send\", State.send, needs=\"many\")`.")
        if args or values or to is not None or opens is not None or disabled is not None:
            given = ("values after the handler" if args else "to=" if to is not None else "opens=" if opens is not None
                     else "disabled=" if disabled is not None else ", ".join(values))
            raise ValueError(f"ui.button(needs=) takes the ticked rows' keys, and {given} does something else: the "
                             "table gives the handler `keys` (needs=\"one\": `key`) and greys the button with the "
                             "reason until rows are ticked.")
    if opens is not None:
        from lex.lex_app.reflex.ui.pages import dialogs

        if not isinstance(opens, dialogs.Dialog):
            raise TypeError(f"ui.button(opens=) takes a ui.dialog(...) declared once: `EDIT = ui.dialog(...)`, then "
                            f"`ui.button(\"Edit\", opens=EDIT)`; got {called(opens)}")
        if to is not None or confirm is not None or ask:
            given = "to=" if to is not None else "confirm=" if confirm is not None else "ask="
            raise ValueError(f"ui.button(): opens= opens a dialog, and {given} does something else; give one of "
                             f"them. The dialog asks its own question: write it in its body.")
        if values:
            raise ValueError(f"ui.button(): {', '.join(values)} can only be given with to=, as the page's parameters.")
        from reflex_base.event import EventHandler, EventSpec

        if any(isinstance(one, (EventHandler, EventSpec)) for one in (handler, *args)):
            raise TypeError(f"ui.button({label!r}, opens=) runs the dialog's submit "
                            f"({called(opens.submit) if opens.submit is not None else 'it has none'}): leave the "
                            f"handler out. The values after the label are the dialog's: "
                            f"`ui.button({label!r}, row[\"id\"], opens=EDIT)`.")
        if handler is not None:             # ui.button("Edit", row["id"], opens=EDIT): the values follow the label
            args = (handler, *args)
        return Button(label, None, None, {}, _tone(tone), icon, visible, False, tuple(args),
                      disabled if isinstance(disabled, rx.Var) else (disabled or None), None, (), help, opens)
    if args and handler is None:
        raise ValueError("ui.button(): values after the label go to a handler; give the handler first.")
    if (handler is None) == (to is None):
        raise ValueError("ui.button() takes a handler or to=, one of them: `ui.button(\"Close fund\", State.close)` "
                         "or `ui.button(\"New fund\", to=new_fund)`.")
    if values and to is None:
        raise ValueError(f"ui.button(): {', '.join(values)} can only be given with to=, as the page's parameters.")
    asked = () if ask is None else tuple(ask) if isinstance(ask, (list, tuple)) else (ask,)
    if (confirm is not None or asked) and handler is None:
        raise ValueError("ui.button(): confirm= and ask= come before a handler runs; a button with to= opens a page.")
    if confirm is not None and not isinstance(confirm, Confirm) and not (
            isinstance(confirm, (str, rx.Var)) and (isinstance(confirm, rx.Var) or confirm.strip())):
        raise TypeError(f"ui.button(confirm=) takes the question to ask: `confirm=\"Close this order?\"`, or "
                        f"`ui.confirm(...)`; got {confirm!r}")
    lex_handler = getattr(getattr(handler, "fn", None), "__ui_kind__", "") in ("action", "job")
    if isinstance(confirm, Confirm) and confirm.acknowledge and not lex_handler:
        raise TypeError(f"ui.button({label!r}): ui.confirm(acknowledge=) is enforced on the server for a @ui.action "
                        f"or @ui.job -- its event sent straight runs nothing -- and {called(handler)} is not one, so "
                        f"nothing would count the ticks. Use a plain confirm=ui.confirm(...) (without acknowledge=) "
                        f"and check what matters in the handler, or give the button a @ui.action or @ui.job handler "
                        f"(not a call of one with its values: put the values after it).")
    if lex_handler:
        from lex.lex_app.reflex.ui import review

        if isinstance(confirm, Confirm) and confirm.acknowledge:     # it runs only from this confirmation
            review.guard(handler, "confirm")
        else:
            review.plain(handler, "a ui.button" + (" with ask=" if asked else ""))
    return Button(label, handler, to, values, _tone(tone), icon, visible, False, tuple(args),
                  disabled if isinstance(disabled, rx.Var) else (disabled or None), confirm, asked, help, needs=needs)


def _disabled(disabled: Any) -> Any:
    """``ui.button(disabled=)`` checked: a sentence, a state value holding one, or ``(state value, sentence)``."""
    if disabled is None or isinstance(disabled, (str, rx.Var)):
        return disabled
    if isinstance(disabled, tuple) and len(disabled) == 2 and isinstance(disabled[0], rx.Var) \
            and isinstance(disabled[1], str) and disabled[1].strip():
        return disabled
    raise TypeError(f"ui.button(disabled=) takes why it cannot be pressed: a sentence, a field holding one, or a "
                    f"state value with the sentence -- `disabled=(Mine.scope == \"mine\", \"This is shown.\")`; "
                    f"got {disabled!r}")


@dataclasses.dataclass(frozen=True)
class Confirm:
    """What ``ui.confirm`` returns: a button's question with what will happen and the boxes to tick."""

    question: str
    body: tuple = ()
    irreversible: bool = False
    acknowledge: tuple = ()


def check_question(question: str) -> str | None:
    """What is wrong with ``question`` as a confirmation's title, or ``None``: it names the action, as a question."""
    if not question.rstrip().endswith("?"):
        return "ends with a question mark"
    if "are you sure" in question.lower():
        return "names the action"
    return None


def confirm(question: str, *, body: Any = (), irreversible: bool = False, acknowledge: Any = ()) -> Confirm:
    """A question before a button's handler runs, with what will happen: ``ui.button(..., confirm=ui.confirm(...))``.

    ::

        ui.button("Delete draft", DraftState.delete, row["id"], confirm=ui.confirm(
            "Delete this draft?", body=[ui.note("Its attachments go too.")], irreversible=True,
            acknowledge=["I told the customer"]))

    ``body`` is what a section holds (``ui.note``, ``ui.text``, ``ui.fact``, ``ui.message``...), never a button.
    ``irreversible=True`` adds "This cannot be undone." and RFDS's danger tone. ``acknowledge=`` are boxes to tick,
    enforced on the server: the ticks are counted when the dialog is sent, a one-time key is armed for the values
    held for the open dialog, and the handler starts only by spending it -- its event sent straight to the server
    runs nothing ("This dialog is no longer current. Open it again."), a second press is ignored. Such a handler
    runs only from its confirmation, on every page. Only an ``@ui.action`` or ``@ui.job`` can be guarded so:
    ``acknowledge=`` on a button whose handler is ``@ui.custom``, raw Reflex or a call with values
    (``State.close(3)``) is refused when the button is declared -- nothing would count its ticks. A plain string,
    ``confirm="Delete this draft?"``, stays the short form, and is a question in the browser only: there the
    handler checks what matters.

    A job that must show facts the server computed before it runs is ``@ui.job(confirm=ui.review(...))``. A
    confirmation drawn otherwise is ``rfds.confirm_dialog(...)`` in a ``ui.custom_block``.
    """
    if not isinstance(question, str) or not question.strip():
        raise TypeError(f"ui.confirm() takes the question first: ui.confirm(\"Delete this draft?\"); got {question!r}")
    wrong = check_question(question)
    if wrong == "ends with a question mark":
        raise ValueError(f"ui.confirm({question!r}): the question ends with a question mark and names the action and "
                         f"its object: \"Delete this draft?\".")
    if wrong:
        raise ValueError(f"ui.confirm({question!r}): ask what is about to happen, naming the action and its object: "
                         f"\"Delete this draft?\".")
    if not isinstance(irreversible, bool):
        raise TypeError(f"ui.confirm(irreversible=) is True or False; got {irreversible!r}")
    if isinstance(acknowledge, rx.Var):
        raise TypeError("ui.confirm(acknowledge=) is a fixed list of sentences: nothing works a list out when a "
                        "confirmation opens. Boxes that depend on what was found are a ui.dialog(..., check=..., "
                        "acknowledge=State.findings) -- its check works them out as it opens -- or a review's summary "
                        "returning ui.summary(..., acknowledge=[...]).")
    lines = tuple(acknowledge) if isinstance(acknowledge, (list, tuple)) else (acknowledge,)
    if not all(isinstance(line, str) and line.strip() for line in lines):
        raise TypeError("ui.confirm(acknowledge=) is a list of sentences to tick: [\"I told the customer\"]")
    parts = tuple(body) if isinstance(body, (list, tuple)) else (body,)
    return Confirm(question, parts, irreversible, lines)


def exclusive_why_not(ctx: Build, handler: Any, why_not: dict) -> dict:
    """``why_not`` (RFDS's ``disabled``/``disabled_reason``) also saying "... is running" while another handler
    declared ``exclusive=True`` runs on the page. Unchanged on a page that holds no exclusive handler."""
    if not ctx.exclusive or handler is None:
        return why_not
    from lex.lex_app.reflex.ui import runs
    from lex.lex_app.reflex.ui.state import State

    words = State.ui_exclusive.get("words", "").to(str)
    other = (words != "") & (State.ui_exclusive.get("key", "").to(str) != runs.key_of(handler))
    wait = say("{words} is running. Try again when it has finished.", words=words)
    if "disabled" not in why_not:
        return {"disabled": other, "disabled_reason": rx.cond(other, wait, None)}
    return {"disabled": other | why_not["disabled"], "disabled_reason": rx.cond(other, wait, why_not["disabled_reason"])}


def holds_exclusive(part: Any) -> bool:
    """Whether ``part`` (a page kind, a section...) has a button whose handler is declared ``exclusive=True``: its
    buttons then say "... is running" while such a run goes. A table's ``row_actions`` are asked for one row."""
    from reflex.event import EventHandler, EventSpec

    seen: set[int] = set()

    def walk(one: Any) -> bool:
        if isinstance(one, (list, tuple)):
            return any(walk(item) for item in one)
        if isinstance(one, EventSpec):
            one = one.handler
        if isinstance(one, EventHandler):
            return bool(getattr(one.fn, "__ui_options__", {}).get("exclusive"))
        if not dataclasses.is_dataclass(one) or isinstance(one, (type, rx.Var, rx.Component)) or id(one) in seen:
            return False
        seen.add(id(one))
        for field in dataclasses.fields(one):
            value = getattr(one, field.name)
            if field.name == "row_actions" and callable(value):
                try:
                    value = value(rx.Var("lexRow", _var_type=dict))
                except Exception:  # noqa: BLE001 - not a row it can answer here: its server still refuses
                    continue
            if walk(value):
                return True
        return False

    return walk(part)


def menu_entry(ctx: Build, label: Any, click: Any, visible: Any, *, tone: str = "neutral",
               icon: str | None = None, **why_not: Any) -> rx.Component:
    """An action as an entry of a "More actions" menu (a page header's, a table row's).

    ``why_not`` is a button's ``disabled`` and ``disabled_reason``: the entry stays, says why, and does nothing.
    """
    from rfds.components.actions.menu import menu_item

    try:
        words = say(label)
    except NotASentence:
        raise ctx.fail(f"an action's label is {called(label)}.",
                       "Write the words: `ui.button(\"Close fund\", ...)`.") from None
    entry = menu_item(words, on_select=click, icon=icon, tone="danger" if tone == "danger" else "neutral", **why_not)
    return _marked(entry, shown(ctx, entry, visible))


@dataclasses.dataclass(eq=False)
class Reveal(Part):
    title: str
    words: Any = None
    visible: Any = None

    @property
    def label(self) -> Any:
        """What it says: its own words, else the section's title."""
        return self.words if self.words is not None else self.title

    def click(self, ctx: Build) -> Any:
        from lex.lex_app.reflex.ui.pages.kinds import REVEALS, section_anchor
        from lex.lex_app.reflex.ui.state import State

        anchor = section_anchor(self.title)
        ctx.asked.setdefault(REVEALS, {}).setdefault(anchor, self.title)     # checked against the page's hidden ones
        return State.ui_reveal(anchor)

    def menu_entry(self, ctx: Build) -> rx.Component:
        return menu_entry(ctx, self.label, self.click(ctx), self.visible)

    def _wrap(self, ctx: Build, component: rx.Component) -> rx.Component:
        return _marked(component, shown(ctx, component, self.visible))

    def _render(self, ctx: Build) -> rx.Component:
        import rfds

        if ctx.place == "row":
            raise ctx.fail(f"`ui.reveal(\"{self.title}\")` is among a table row's actions, and a hidden section is "
                           "the page's, not a row's.",
                           "Put it in a section or the page's `actions=`; a row's details belong to a page of their "
                           "own, or `ui.button(..., opens=ui.dialog(...))`.")
        return rfds.button(say(self.label), intent="secondary", on_click=self.click(ctx))


def reveal(title: str, *, label: Any = None, visible: Any = None) -> Reveal:
    """Shows the page's hidden section titled ``title`` (``ui.section(title, ..., hidden=True)``) and scrolls to it.

    ``ui.menu("More", [ui.button(...), ui.reveal("Corrections")])``, or on its own as a button, in a section or
    the page's ``actions=``. ``label=`` are its words when the title is not (the title by default). The section's
    Close hides it again; a new visit starts with it hidden. A reveal naming no hidden section of its page, and a
    hidden section nothing on the page reveals, stop the page when it is built. Which sections are shown is lex.ui's own (per visit):
    no flag in the project's state. For a section the user opens and closes in place, ``collapsed=True``. A panel
    shown otherwise: a field of your state, a ``@ui.action`` that sets it, and ``visible=State.field`` on the
    section (or raw Reflex's ``rx.cond`` in a ``ui.custom_block``).
    """
    if not isinstance(title, str) or not title.strip():
        raise TypeError(f"ui.reveal() takes the title of the hidden section it shows; got {title!r}")
    return Reveal(title, label, visible)


@dataclasses.dataclass(eq=False)
class Menu(Part):
    label: Any
    items: tuple
    visible: Any = None
    icon: str | None = None

    def _wrap(self, ctx: Build, component: rx.Component) -> rx.Component:
        return _marked(component, shown(ctx, component, self.visible))

    def _render(self, ctx: Build) -> rx.Component:
        import rfds

        if ctx.place == "actions" and ctx.slot == "actions":
            raise ctx.fail(f"`ui.menu(\"{self.label}\")` is in the page's `actions=`, whose further actions already "
                           "go into RFDS's \"More actions\" menu.",
                           "Give the page its entries directly: `actions=[ui.button(...), ui.reveal(\"...\")]`.")
        if ctx.place == "row":
            raise ctx.fail(f"`ui.menu(\"{self.label}\")` is among a table row's actions, which RFDS already folds "
                           "into a menu.", "Give the row its buttons directly.")
        at = ctx.at(f"{ctx.slot}.menu" if ctx.slot else "menu")
        entries = [item.menu_entry(at) for item in self.items]
        if self.icon is not None:       # an icon alone: its words are its accessible name and tooltip (G65)
            trigger = rfds.icon_button(self.icon, label=say(self.label), intent="tertiary")
        else:
            trigger = rfds.button(say(self.label), intent="secondary", icon="chevron_down", icon_position="end")
        return rfds.menu(trigger, *entries, label=say(self.label))


def menu(label: Any, items: Any, *, visible: Any = None, icon: str | None = None) -> Menu:
    """RFDS's menu button: ``label`` opens a list of entries -- ``ui.button``, ``ui.link`` and ``ui.reveal``.

    ``ui.menu("More", [ui.button("Export", State.export), ui.reveal("Corrections")])`` in a section or in a
    section's ``actions=``. An entry runs as its button would (``confirm=``, ``opens=``, ``disabled=``); a button
    with ``help=`` has no room for its "?" there. A page's own ``actions=`` already fold the actions after the
    first two into "More actions": give them the entries directly. A menu drawn otherwise is ``rfds.menu(...)`` in a
    ``ui.custom_block``. ``icon="ellipsis"`` draws the menu as RFDS's icon button (a page header's "..."): its
    words stay its accessible name and its tooltip.
    """
    if icon is not None and not (isinstance(icon, str) and icon.strip()):
        raise TypeError(f"ui.menu(icon=) is an icon's name, such as icon=\"ellipsis\"; got {icon!r}")
    given = list(items) if isinstance(items, (list, tuple)) else None
    if not given or not all(isinstance(one, (Button, Link, Reveal)) for one in given):
        raise TypeError(f"ui.menu(label, items) takes a list of ui.button, ui.link and ui.reveal; got {items!r}")
    try:
        say(label)
    except NotASentence:
        raise TypeError(f"ui.menu() takes its words first, a sentence: ui.menu(\"More\", [...]); got {label!r}") \
            from None
    return Menu(label, tuple(given), visible, icon)


@dataclasses.dataclass(eq=False)
class CustomBlock(Part):
    ui_name = "custom_block"

    component: Any
    reason: str
    visible: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        from lex.lex_app.reflex.ui.pages import raw

        raw.refuse_loose(ctx, self.component)       # an embedded table made outside the page function
        return self.component


def custom_block(component: Any, *, reason: str, visible: Any = None) -> CustomBlock:
    """The marked way out: a raw component, with one sentence saying why the vocabulary did not do."""
    if not isinstance(component, rx.Component):
        raise TypeError(f"ui.custom_block() takes a component, got {type(component).__name__}")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("ui.custom_block() needs reason=: one sentence saying why the vocabulary did not do")
    return CustomBlock(component, reason.strip(), visible)


@dataclasses.dataclass(eq=False)
class Each(Part):
    items: Any
    render: Callable[[Any], Part]
    visible: Any = None
    key: str | None = None

    def _render(self, ctx: Build) -> rx.Component:
        held: tuple = ()
        if self.key is not None:
            from lex.lex_app.reflex.ui.pages.parts import state_field

            found = state_field(self.items)
            kind = getattr(getattr(found[0], found[1], None), "_var_type", None) if found else None
            if found is None or getattr(kind, "__origin__", kind) is not list:
                raise ctx.fail(f"`ui.each(..., key={self.key!r})` got {called(self.items)} as its items.",
                               "A keyed list is a list field of a state, read on the server too: "
                               "`ui.each(ReviewState.documents, render, key=\"id\")`.")
            held = (found[0], found[1], self.key)

        def one(item: Any) -> rx.Component:
            return item_parts(ctx, self.render(item), item, held, "ui.each")

        items = self.items
        if isinstance(items, rx.Var) and items._var_type is Any:      # an item's field (``row["findings"]``)
            items = items.to(list[dict[str, Any]])
        return rx.foreach(items, one)


def item_parts(ctx: Build, given: Any, item: Any, held: tuple, where: str, *, across: bool = False) -> rx.Component:
    """What a function of one item returned (``ui.each``, ``ui.field_rows(beside=)``), built as that item's: one part,
    or a list of parts drawn as the item's group (RFDS's stack, keyed by the item's key when it has one; ``across``:
    side by side, RFDS's cluster). ``held``: (the items' state, their field, the key's field), for a ``ui.pick`` and a
    keyed button there."""
    import rfds

    group = isinstance(given, (list, tuple))
    parts = list(given) if group else [given]
    if group and not parts:
        raise ctx.fail(f"the function given to `{where}` returned an empty list.",
                       "Return the item's parts -- one `ui.*` component, or a list of them -- or leave the item "
                       "out of the items.")
    for part in parts:
        if isinstance(part, (list, tuple)):
            raise ctx.fail(f"the function given to `{where}` returned a list inside its list.",
                           "Return one flat list of the item's parts: `lambda item: [ui.text(...), ui.button(...)]`.")
        if not isinstance(part, Part):
            raise ctx.fail(f"the function given to `{where}` did not return a lex component (it returned "
                           f"{called(part)}).",
                           "Return one of the `ui.*` components, a list of them, or `ui.custom_block(...)`.")
        _fits(ctx, part, where)
    # An unkeyed list inside a keyed item (a row's findings) keeps that item: its buttons hand on the item's key.
    here = dataclasses.replace(ctx, loop=(*ctx.loop, str(item)), each=(*held, item) if held else ctx.each)
    if not group:
        return parts[0].build(here)
    props: dict[str, Any] = {"custom_attrs": {"data-lex-item": "true"}}
    if held:
        props["key"] = item[held[2]].to(str)
    built = [part.build(here) for part in parts]
    return rfds.cluster(*built, gap="2", **props) if across else rfds.stack(*built, gap="2", **props)


def each(items: Any, render: Callable[[Any], Part], *, key: str | None = None, visible: Any = None) -> Each:
    """Repeats ``render`` for every item: a function of one item that returns a ``ui.*`` component, or a list of
    them -- the item's parts, drawn in order as one group (a tick, its lines each in its tone, a choice, a button)::

        ui.each(Review.documents, lambda doc: [
            ui.pick("Include", Review.include, value=doc["included"]),
            ui.messages(doc["lines"]),
            ui.button("Open", Review.open_document, doc["id"]),
        ], key="id")

    A button there with ``confirm=`` or ``ask=`` has one dialog for every item, drawn beside the page: give it
    fixed words and the item's values after the handler (``ui.button("Remove", State.remove, item["id"],
    confirm="Remove this item?")``); a dialog that would show an item's words stops the page when it is built.

    ``key="id"`` names the field that tells the items apart, for a ``ui.pick`` on each item: ``items`` is then a
    list field of a state, which the server reads to check the key a pick sends. A ``ui.button`` whose first value
    is the item's key (``doc["id"]``) is checked the same way: its ``@ui.action`` or ``@ui.job`` runs only for a key
    the state holds now ("This item is no longer here." otherwise), so such a handler takes that list's keys only:
    placed anywhere else too (another list's or page's button, a form's submit), the page stops when it is built.
    A handler that hands on to it passes a key the list holds.
    """
    if not callable(render):
        raise TypeError("ui.each(items, render) takes a function that returns a `ui.*` component for one item; "
                        f"got {type(render).__name__}")
    if key is not None and not (isinstance(key, str) and key.isidentifier()):
        raise TypeError(f"ui.each(key=) names the items' field that tells them apart (key=\"id\"); got {key!r}")
    return Each(items, render, visible, key)


@dataclasses.dataclass(eq=False)
class Pick(Part):
    label: Any
    handler: Any
    value: Any
    options: tuple | None = None
    visible: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        from lex.lex_app.reflex.ui import picks, review

        if not ctx.each:
            raise ctx.fail(f"`ui.pick({self.label!r}, ...)` is outside a keyed `ui.each`.",
                           "A pick sends its handler the item's key: put it in `ui.each(State.items, render, "
                           "key=\"id\")`'s render function.")
        owner, field, key_name, *rest = ctx.each
        item = rest[-1]
        review.plain(self.handler, "a ui.pick")             # shown by this build; never a guarded handler
        picks.hold(self.handler, picks.Held(owner.get_full_name(), field, key_name,
                                            None if self.options is None else tuple(k for k, _ in self.options)),
                   "this ui.pick")
        key = item[key_name].to(str)
        handler = self.handler
        if self.options is None:                          # a tick: Radix's checkbox, labelled by its words
            return rx.checkbox(say(self.label), checked=self.value.to(bool),
                               on_change=lambda on: handler(key, on), custom_attrs={"data-lex-pick": "tick"})
        choices = [rx.el.option(say(word), value=value) for value, word in self.options]
        return rx.el.label(
            rx.el.span(say(self.label)),
            rx.el.select(*choices, value=self.value.to(str), on_change=lambda chosen: handler(key, chosen)),
            custom_attrs={"data-lex-pick": "choice"},
            style={"display": "inline-flex", "gap": "var(--rfds-space-2)", "alignItems": "center"})


def pick(label: str, handler: Any, *, value: Any, options: Any = None, visible: Any = None) -> Pick:
    """An input on one item of a keyed ``ui.each``: a tick box, or with ``options=`` a choice, sent to ``handler``.

    For a decision per item -- keep or drop each document, include each person -- where a form would be too much::

        class Review(ui.State):
            documents: list[dict[str, str]] = []          # {"id", "name", "decision"}

            @ui.action
            def decide(self, key, value):
                self.documents = [{**one, "decision": value} if one["id"] == key else one for one in self.documents]

        ui.each(Review.documents, lambda doc: ui.pick(doc["name"], Review.decide, value=doc["decision"],
                                                      options={"keep": "Keep", "drop": "Drop"}), key="id")

    The handler is a ``@ui.action`` taking two values: the item's key (as text) and the new value (``True``/``False``
    for a tick, one of ``options``' keys for a choice). Before it runs, the server checks the key is an item the state
    holds now and the value one the pick offers; otherwise the person is told ("This item is no longer here.") and
    nothing runs. ``value`` is the item's field that shows the current value. For several fields filled together, use
    ``ui.form``; for a row of a table, ``ui.table(select=)`` or ``row_actions``. The way out: raw inputs in a
    ``ui.custom_block`` with an ``@ui.action`` of your own that checks what it gets.
    """
    fn = getattr(handler, "fn", handler)
    if getattr(fn, "__ui_kind__", "") != "action":
        raise TypeError(f"ui.pick() sends its value to a @ui.action taking the item's key and the value; got "
                        f"{handler!r}")
    body = getattr(fn, "__ui_fn__", fn)
    import inspect

    given_params = list(inspect.signature(body).parameters.values())[1:]
    if len(given_params) != 2 or any(one.kind is not inspect.Parameter.POSITIONAL_OR_KEYWORD for one in given_params):
        raise TypeError(f"ui.pick()'s handler {body.__qualname__} takes the item's key and the value, and nothing "
                        f"else (a browser could send any further value unchecked): "
                        f"def {body.__name__}(self, key, value).")
    if not isinstance(value, rx.Var):
        raise TypeError(f"ui.pick(value=) is the item's field holding the current value (value=doc[\"decision\"]); "
                        f"got {value!r}")
    given = None
    if options is not None:
        if not isinstance(options, dict) or not options or not all(isinstance(k, str) for k in options):
            raise TypeError(f"ui.pick(options=) is a dict from each value (text) to its words; got {options!r}")
        given = tuple((k, str(v)) for k, v in options.items())
    return Pick(label, handler, value, given, visible)


@dataclasses.dataclass(eq=False)
class Switch(Part):
    value: Any
    cases: dict
    visible: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        for part in self.cases.values():
            if not isinstance(part, Part):
                raise ctx.fail("a case of `ui.switch` is not a lex component.",
                               "Give each case one of the `ui.*` components, or `ui.custom_block(...)`.")
            _fits(ctx, part, "ui.switch")
        return rx.match(self.value, *[(key, part.build(ctx)) for key, part in self.cases.items()], rx.fragment())


def switch(value: Any, cases: dict, *, visible: Any = None) -> Switch:
    """Shows the case whose key equals ``value``; nothing when none does. The keys are fixed values."""
    if not cases:
        raise ValueError("ui.switch(value, cases) needs at least one case: `{\"open\": ui.text(...)}`")
    return Switch(value, dict(cases), visible)


def _fits(ctx: Build, part: Part, where: str) -> None:
    """Refuse a part that cannot sit inside a section, when `ui.each` or `ui.switch` produced it."""
    if not type(part).nests:
        raise ctx.fail(f"`{where}` produced {called(part)}, and sections do not nest.",
                       "Give the page each section itself, in `sections=[...]`.")


@dataclasses.dataclass(eq=False)
class Preview(Part):
    file: Any
    visible: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        from reflex_base.constants import Dirs
        from reflex_base.utils.imports import ImportVar

        from lex.lex_app.reflex.ui import workspace

        given = self.file
        if not isinstance(given, rx.Var) or given._get_all_var_data() is None:
            raise ctx.fail(f"`ui.preview` got {called(given)}.",
                           "Give it a state value holding a staged file: `ui.preview(StatementState.statement)`, "
                           "set in a handler with `self.statement = values[\"statement\"]`.")
        handle = given.to(dict)
        data = rx.vars.VarData.merge(handle._get_all_var_data(), rx.vars.VarData(imports={
            f"$/{Dirs.STATE_PATH}": "getBackendURL", "$/env.json": ImportVar(tag="env", is_default=True)}))
        name = rx.Var(_js_expr=f"String(({handle})?.name ?? '')", _var_type=str, _var_data=data)
        source = rx.Var(
            _js_expr=f"(getBackendURL(env.PING).origin + {workspace.PREVIEW_PREFIX!r} + "
                     f"encodeURIComponent(String(({handle})?.area ?? '')) + '/' + "
                     f"encodeURIComponent(String(({handle})?.stored || ({handle})?.name || '')))",
            _var_type=str, _var_data=data)
        ending = rx.Var(_js_expr=f"({name}).toLowerCase().split('.').pop()", _var_type=str, _var_data=data)
        pdf = ending == "pdf"
        image = rx.Var(_js_expr=f"['png', 'jpg', 'jpeg', 'gif', 'webp'].includes({ending})", _var_type=bool,
                       _var_data=data)
        page = rx.el.iframe(src=source, title=name, custom_attrs={"data-lex-preview": "pdf"},
                            style={"width": "100%", "height": "70vh", "border": "0"})
        picture = rx.el.img(src=source, alt=name, custom_attrs={"data-lex-preview": "image"},
                            style={"maxWidth": "100%", "height": "auto"})
        other = rx.el.p(say("{name} cannot be shown here.", name=name), class_name="rfds-field-hint")
        return rx.cond(name != "", rx.cond(pdf, page, rx.cond(image, picture, other)))


def preview(file: Any, *, visible: Any = None) -> Preview:
    """A staged PDF or image shown in the page: ``ui.preview(StatementState.statement)``.

    ``file`` is a state field holding a ``ui.StagedFile`` -- what a file field handed the handler, or what
    ``area.stage_file`` returned -- set in a handler (``self.statement = values["statement"]``); nothing shows while
    it is ``None``. lex-app serves it inline, from the server's memory of the area, to the person whose area it is
    only (anyone else, and an area or file that has gone, get "not found"). A PDF opens in the browser's viewer, an
    image (PNG, JPEG, GIF, WebP) as a picture; another kind says it cannot be shown -- offer it with
    ``ui.download(file=)`` instead. Keep the file in a ``ui.workspace`` the page knows (``ui.form(workspace=)``):
    lex-app's own area for forms deletes a sent file once its handler has finished. The way out: an ``rx.el.iframe``
    in a ``ui.custom_block`` over a link of your own.
    """
    return Preview(file, visible)


from lex.lex_app.reflex.ui.pages.jobparts import JobProgress, Outcome  # noqa: E402 - a job's parts sit where text would

from lex.lex_app.reflex.ui.pages.steps import Steps  # noqa: E402 - a page's steps sit where a section's content would

from lex.lex_app.reflex.ui.pages.queueparts import QueueTable  # noqa: E402 - a queue's rows sit where a table would

from lex.lex_app.reflex.ui.pages.exportparts import Export  # noqa: E402 - a prepared file's card sits in a section

from lex.lex_app.reflex.ui.pages.finds import Find  # noqa: E402 - a search box for several tables sits in a section


#: The keys a region's shortcut may use (``ui.keys``): none of them is a browser's or a screen reader's own there.
SHORTCUT_KEYS = ("Enter", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight")

#: The region's key handler: a key presses its button only with no modifier held, never in a field, a list box or a
#: menu, and Enter never on a control Enter already operates; a disabled button is never pressed. A letter or digit
#: follows the person's single-key preference (RFDS's ``rfds.shortcuts``, WCAG 2.1.4): "off" turns it off; else it
#: acts only while the focus is in the region, which this handler is always. ``{pref}`` is that preference.
_KEYS_JS = (
    "((e) => { if (e.defaultPrevented || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || e.isComposing) return;"
    " const region = e.currentTarget; const t = e.target;"
    " const key = e.key && e.key.length === 1 ? e.key.toLowerCase() : e.key;"
    " if (key && key.length === 1 && String({pref} ?? '') === 'off') return;"
    " if (t && t.closest && t.closest('input, textarea, select, [contenteditable=\"\"], [contenteditable=\"true\"],"
    " [role=\"textbox\"], [role=\"combobox\"], [role=\"listbox\"], [role=\"menu\"], [role=\"menubar\"], [role=\"grid\"],"
    " [role=\"tree\"], [role=\"slider\"], [role=\"spinbutton\"], [role=\"dialog\"]')) return;"
    " if (key === 'Enter' && t !== region && t.closest && t.closest('button, a[href], summary, [role=\"button\"],"
    " [role=\"link\"], [role=\"checkbox\"], [role=\"switch\"], [role=\"tab\"]')) return;"
    " const place = Array.from(region.querySelectorAll('[data-lex-key]')).find((one) =>"
    " one.closest('[data-lex-keys]') === region && one.getAttribute('data-lex-key') === key);"
    " const button = place && place.querySelector('button');"
    " if (!button || button.disabled || button.getAttribute('aria-disabled') === 'true') return;"
    " e.preventDefault(); button.click(); })")


def _keys_handler() -> rx.Var:
    """:data:`_KEYS_JS` reading the person's single-key preference from RFDS's preferences state."""
    from rfds.state.preferences import PreferencesState

    pref = PreferencesState.shortcuts
    return rx.Var(_js_expr=_KEYS_JS.replace("{pref}", str(pref)), _var_data=pref._get_all_var_data())


@dataclasses.dataclass(eq=False)
class Keys(Part):
    part: Any
    keys: tuple
    label: Any
    visible: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        from lex.lex_app.reflex.ui.pages import tables

        if not isinstance(self.part, (*CONTENT, tables.Table)) or isinstance(self.part, Keys):
            raise ctx.fail(f"`ui.keys` got {called(self.part)}.",
                           "Give it the part the keys act in -- a `ui.each`, a `ui.table`, a `ui.text` -- and the "
                           "buttons they press: `ui.keys(ui.each(...), keys={\"ArrowDown\": ui.button(...)}, "
                           "label=\"Documents\")`.")
        from rfds.a11y.regions import hotkey_region

        from lex.lex_app.reflex.ui.pages.parts import digest

        place = ctx.at("keys")
        presses = [rx.el.span(button.build(place), custom_attrs={"data-lex-key": key}) for key, button in self.keys]
        names = " ".join(key if len(key) > 1 else key.upper() for key, _ in self.keys)
        inner = rx.el.div(
            self.part.build(ctx),
            rx.el.div(*presses, hidden=True, custom_attrs={"data-lex-keys-buttons": "true"}),
            tab_index=0,
            custom_attrs={"data-lex-keys": "true", "aria-keyshortcuts": names, "onKeyDown": _keys_handler()})
        # RFDS's region names the part once (a labelled landmark, a stop of its mod+F6 cycle); the inner element only
        # takes the focus and says the keys. Its id: the page and the words, the same in every process, a second
        # region of the same words on the page "-2" in build order.
        base = "lex-keys-" + digest(ctx.route or ctx.page, self.label)
        ident, count = base, 1
        while ident in ctx.anchors:
            count += 1
            ident = f"{base}-{count}"
        ctx.anchors.append(ident)
        return hotkey_region(inner, id=ident, label=say(self.label))


def keys(part: Any, *, keys: dict, label: str, visible: Any = None) -> Keys:  # noqa: A002 - the design's word
    """Keyboard shortcuts in one region of a page: while the focus is inside ``part``, a key presses its button.

    For a list a person works through beside a preview -- Enter opens, the arrows move::

        ui.keys(ui.each(Inbox.documents, lambda doc: ui.text(doc["name"])),
                keys={"ArrowDown": ui.button("Next", Inbox.next), "ArrowUp": ui.button("Previous", Inbox.previous),
                      "Enter": ui.button("Open", Inbox.open_current)},
                label="Documents")

    A key presses the same ``ui.button`` a click would -- its handler's ``requires=``, ``exclusive=``, its
    confirmation or dialog all hold, on the server -- so a shortcut never does what the person may not. The keys are
    Enter, the four arrows, and single letters and digits; Tab, Escape, Space, Home/End, the page keys and anything with
    Ctrl, Alt, Meta or Shift are refused, as they are the browser's and the screen reader's. A key does nothing in a text
    field, a select, a list box or a menu, and Enter does nothing on a control Enter already operates (a button, a
    link). A letter or digit follows the person's single-key preference (RFDS's ``rfds.shortcuts``: "off" turns them
    off); RFDS's reserved keys are refused. The region is RFDS's ``hotkey_region``, which names the part once (a
    labelled landmark, a stop of its mod+F6 cycle); inside it the element that takes the focus says its shortcuts
    (``aria-keyshortcuts``). Two regions of the same words on a page get ids of their own. Its buttons are not shown
    -- say the keys on the page (a ``ui.note``), as nothing else does. RFDS's own ``hotkeys`` are not used: they cancel every key they
    match, so Enter on a focused button inside the region would no longer press it. The way out: an ``on_key_down``
    of your own in a ``ui.custom_block``.
    """
    if not isinstance(label, str) or not label.strip():
        raise TypeError(f"ui.keys(label=) names the region for screen readers (label=\"Documents\"); got {label!r}")
    if not isinstance(keys, dict) or not keys:
        raise TypeError(f"ui.keys(keys=) maps each key to the ui.button it presses; got {keys!r}")
    given = []
    for key, button in keys.items():
        single = isinstance(key, str) and len(key) == 1 and key.isascii() and key.isalnum()
        if not (single or key in SHORTCUT_KEYS):
            raise ValueError(f"ui.keys(keys=) takes Enter, ArrowUp, ArrowDown, ArrowLeft, ArrowRight, or one letter or "
                             f"digit; got {key!r}. Other keys -- Tab, Escape, Space, Home, End, the page keys, anything "
                             f"with Ctrl, Alt, Meta or Shift -- belong to the browser and the screen reader.")
        from rfds.a11y.keymap import is_reserved

        if is_reserved(key):                     # RFDS's list of the browser's and assistive technology's keys
            raise ValueError(f"ui.keys(keys=) got {key!r}, a key RFDS keeps for the browser or assistive technology.")
        if not isinstance(button, Button) or button.handler is None:
            raise TypeError(f"ui.keys(keys={{{key!r}: ...}}) takes the ui.button the key presses, with its handler; "
                            f"got {called(button)}")
        given.append((key.lower() if single else key, button))
    if len({one for one, _ in given}) != len(given):
        raise ValueError("ui.keys(keys=) names one key twice (a letter in two cases).")
    return Keys(part, tuple(given), label.strip(), visible)


CONTENT = (Text, Fact, Status, Message, Messages, Note, Help, Stat, Stats, Link, Button, CustomBlock, Each, Switch,
           Outcome, JobProgress, LinesOf, Menu, Reveal, Preview, Steps, QueueTable, Export, Pick, Find, Keys)


def build_all(ctx: Build, parts: list) -> list:
    return [part.build(ctx) for part in parts]
