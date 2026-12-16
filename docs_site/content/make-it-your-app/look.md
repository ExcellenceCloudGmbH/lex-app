---
title: "Your app's look"
description: "The look every lex.ui page has, its tokens, and the one thing a project changes: the accent."
---

A dashboard has its look without any work from you. Its components come from RFDS, a design
system for Reflex, and lex.ui dresses every one of them in one quiet look: a near-white canvas,
white panels with a thin line, dark ink text, one blue accent for whatever marks, selects or
leads, and soft tinted words for statuses and notices. You say what is on a page; lex.ui decides
how it looks, in light and in dark.

## What you get

```python exec
from lex import ui
```

```python demo
ui.section(
    "Harbour Infrastructure",
    ui.status("Investing", tone="info"),
    ui.fact("Size", 600_000_000, kind="money", currency="USD"),
    ui.fact("Called", 0.62, kind="percent"),
    ui.fact("Investors", 14, kind="number"),
    ui.message("The next capital call is due in March.", tone="warning"),
)
```

Nothing in this code chooses a colour, a font or a spacing. The badge's tone, the money and
percentage formats and the notice's colour all come from lex.ui.

Every part follows the same few rules:

- **The frame.** A white header with a line under it, and a light navigation band beside the page:
  its items are muted, the page you are on is a white pill in dark, semibold text.
- **Panels and cards.** White, a 1px line, no shadow: 12px corners for dialogs, 10px for cards and
  key figures, 8px for tables and notices.
- **The navigation's entries.** An entry shows an icon only when its page gives one
  (`@ui.page(..., icon=)`); otherwise its words alone, with no letter in the icon's place.
- **Buttons and inputs.** 7px corners, 5px by 11px inner space, 0.84rem medium text. The primary
  button is the accent with white text; every other button is white with a line; a greyed one is
  the same button, faint. A danger button is red, its words readable in both modes. One loud action
  per page or step: a danger action beside a page's primary ("Start over") is outlined in red, not filled, and a
  step's first button is its primary unless the step's form or the steps' next bar leads.
- **A page's header.** The title, then what the page says about itself: its status and its facts, side
  by side. Facts stand level across their row, a fact with a "?" (`help=`) as well as one without. A
  page with nothing under its title - no status, no facts, a list page - has no empty band between the
  title and its table, and a first section named as the page ("Investors" under "Investors") is not
  headed again.
- **Footers.** A dialog's buttons sit on the right: Cancel first, the primary action last. A
  form's own buttons (Back, Save as template) stand on the left and its primary action at the
  right end.
- **A table's ticked rows.** The toolbar says "3 selected · Clear", and the first action on the
  ticked rows is the primary (blue) button.
- **Refusals.** A value refused inside a form or a dialog - a field's check, a rule about what
  was entered - shows red where it was entered, and the form or dialog stays open to put it
  right. A refused press - a button whose action may not run now, a page that cannot open - is
  an amber toast or notice. A part refused in place - a section's load, a table's read, a card grid - is amber
  too; a failure there, with its reference, is red.
- **Tables.** A line around them; the header soft grey, its labels small, muted and semibold;
  group rows soft and semibold; a ticked row in the accent's light tint; figures in tabular
  numbers, so columns of amounts line up. A number, amount, share or date column is as wide as its values; the
  text columns share the rest. A whole number shows no decimals; a money figure (`ui.stat`) reads compact at
  every size ("€0" beside "€66.8M"). A progress cell is its bar, named by its column. A link in a table
  keeps its underline - the cue that does not depend on colour - as a thin, quiet underline a little
  below the words, so a column of links reads calmly; on hover and keyboard focus it is the link's full
  colour and thicker. Quiet, not faint: at rest the underline is the link's colour at 72%, the least
  that still stands out at 3:1 against the table - its rows, its soft group and total rows and a ticked
  row - in both modes, since the link's colour beside the other cells' text does not.
- **Statuses, notices and toasts.** The tone's words on the tone's tint: green for done, amber for
  waiting, red for failed, blue for information. Badges and chips are round; a chosen chip is the
  accent.
- **On a phone.** A status in the header gives way to the product's name and the person's menu; key figures
  wrap evenly (four in two rows of two), never one alone on a line.
- **Cards and sections.** A card's status stays at its top right however long its title, and the cards of a row
  are as tall as the tallest. A section's "?" (`help=`) stands right after its title. A search box offers its
  clear "x" only while it holds text.
- **Steps, switches and progress.** Steps are small boxes: done in green with a tick, the current
  one in the accent, locked ones faint with a lock. A switch is the accent when on and grey when
  off. Progress is a thin grey track filled by the accent.

## Where the look comes from

The look is written in one place, `lex/lex_app/reflex/look.py`: its colours for the light and the
dark mode, its type and its shapes. When the dashboards are compiled, lex-app turns those tokens
into the stylesheet every page carries, which sets each of RFDS's own style variables to the
look's value and draws the few shapes a variable cannot say. No other part of lex.ui writes a
colour.

| Token | Light | Dark | Used for |
| --- | --- | --- | --- |
| `bg` | #f6f7f9 | #11151b | the page's canvas |
| `panel` | #ffffff | #181e26 | cards, tables, dialogs, the header |
| `ink` | #18202b | #e7ebf0 | text |
| `muted` | #5b6675 | #9aa5b4 | labels, hints, the navigation's items, table headers |
| `line` | #dde2e9 | #2a323d | borders and row separators |
| `soft` | #eef1f5 | #1f262f | the navigation band, table headers, group rows, tracks |
| `accent` | #2f5bd3 | #7d9cf0 | the primary button, ticks, the current step, links, focus |
| `accent-ink` | #ffffff | #0d1320 | text on the accent |
| `ok` | #1f7a4d | #5fcf98 | done, sent, approved |
| `ok-bg` | #e3f4eb | #16352a | its tint |
| `warn` | #9a5b00 | #f0b35a | waiting, needs a look |
| `warn-bg` | #fdf1dc | #3a2c14 | its tint |
| `bad` | #b42318 | #f2887d | failed, overdue, danger |
| `bad-bg` | #fde8e6 | #3d1c19 | its tint |
| `info-bg` | #e8eefc | #1c2640 | information, a ticked row, the accent's tint |
| `stripe` | #e5e7eb | #1c222b | every second row of zebra rows (`ui.field_rows(zebra=True)`); ink and muted words at 4.5:1 or more on it |

- **Type.** Inter (400, 500, 600 and 700) at 15px with a 1.55 line height; IBM Plex Mono for code.
  Both are loaded from Google Fonts (fonts.googleapis.com), the way lex-app loads Inter, so each
  visitor's browser asks Google for them. Self-hosting is not a setting yet: a deployment that must
  not contact Google serves the two fonts from its own domain under the same family names
  (`@font-face`) and blocks fonts.googleapis.com in its Content-Security-Policy.
- **Shapes.** 12px panels and dialogs, 10px cards, 8px tables and notices, 7px buttons and inputs,
  999px (round) badges and chips.
- **Both modes.** Every colour exists for light and for dark. Inside lex-app, a dashboard follows
  lex-app's mode, and changes with it when the user switches. On its own (`ui.frame`, opened
  outside lex-app) a page opens in light mode, as lex-app itself does: the browser's or the
  system's dark preference is not consulted, so the frame stays light until lex-app's own switch
  says dark.
- **Charts** keep RFDS's own colour palette, which is chosen to stay readable for colour-blind
  readers.

## Your own accent

The accent is the one thing a project changes. Set it as an environment variable of the app, a
`#rrggbb` colour:

```bash
LEX_UI_ACCENT=#7a3ed6         # the light mode's accent
LEX_UI_ACCENT_DARK=#b79cf5    # optional: the dark mode's
```

The primary buttons, ticks, the current step, links, focus rings, chosen chips, progress and the
tint of a ticked row and of an information notice all follow it, and RFDS's brand is set to it.
Every other colour stays the look's.

- **Without `LEX_UI_ACCENT_DARK`**, lex.ui works the dark accent out itself: it lightens
  `LEX_UI_ACCENT` in steps of 5% towards white until it reads at 4.5:1 on the dark panel and canvas,
  so links and the accent's words stay readable in dark mode (`#7a3ed6` becomes `#a278e2`).
- **The words on the accent** - a primary button's - are white or the look's ink, whichever reads
  better on it, in each mode.
- **A colour you name that cannot read at 4.5:1 as text** - `LEX_UI_ACCENT` on the light panel, or
  `LEX_UI_ACCENT_DARK` on the dark one, or under a primary button's words - is used as you gave it,
  and the app writes one warning to its log when it starts, naming the setting and its ratio
  ("LEX_UI_ACCENT=#c9dcff reads at 1.38:1 on the light panel; text needs 4.5:1."). The app still
  starts.
- Anything that is not a `#rrggbb` colour stops the app when it is compiled, with the way to write it.

## How values are written

Numbers, money and dates are formatted for the instance, from four settings:

| Setting | Default | Decides |
| --- | --- | --- |
| `LEX_FORMAT_LOCALE` | `en-US` | how numbers, money and dates are written |
| `LEX_UI_LANGUAGE` | `en` | the language of the built-in labels and messages |
| `LEX_BASE_CURRENCY` | `EUR` | the currency of a money value that names none |
| `LEX_TIME_ZONE` | `Europe/Berlin` | the time zone dates and times are shown in |

`ui.fact(..., kind="money")` and a money column use them, so a page written once reads correctly
in every instance.

## The frame around a page

Opened on its own, every page sits in lex-app's frame: a header with the dashboard's name, the
signed-in user and the way to sign out, a side navigation listing the pages in their areas, and
breadcrumbs above the page. You do not draw it; `ui.frame(...)` sets how it behaves in your project.
See [Navigation, header and menu](/make-it-your-app/navigation).

## What you should not style

- **`ui.*` components take no styling arguments**: no colours, sizes or margins. Where a part
  sits is decided by the page kind - [`ui.record`](/show-your-data/one-record), [`ui.list`](/show-your-data/list) - and
  how it looks by lex.ui. To say something about meaning, use the words lex.ui has: a `tone=` on
  a status or a message, a `kind=` on a fact or a column.
- **No stylesheets or colours of your own.** They would drift from the look with its next
  release, and would be wrong in one of the two modes. The accent is the one exception, and it is
  a setting, not a stylesheet.
- **A component lex.ui does not have** goes in a `ui.custom_block`, with a sentence saying why;
  build it from RFDS's components, which take the look like everything else. See
  [Mix in your own Reflex](/make-it-your-app/your-own-reflex).

RFDS checks a dashboard's pages when they are compiled - that they use its components and its
style values. On a developer's machine a finding is a warning; in CI it fails the build.
`LEX_RFDS_CONFORMANCE` (`off`, `warn` or `error`) sets this yourself.
