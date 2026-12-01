---
title: "Keep a tool's working data"
description: "A holding area on the server for one tab and one person: the data a tool works on, its claims and its staged files."
api:
  - "ui.workspace"
  - "ui.StagedFile"
  - "ui.area_of"
  - "ui.area_for_request"
---

Some tools work on a person's behalf: they read a plan from somewhere, let the person look at it, change it, and
send it back. That working data needs a home while the person works. It is too big, too personal or too
short-lived for the page's state, and it should not outlive the visit. A **workspace** is that home: a holding
area on the server, for one browser tab and one signed-in person.

## Declare it

Declare the workspace once, at module level, and give it a name that is unique in the app:

```python
from lex import ui

SYNC = ui.workspace("sync", idle_minutes=30, max_hours=8, max_mb=200)
```

Declaring two workspaces with the same name stops the app at start-up and tells you which two modules did it.

## Read and write values

Any lex.ui handler (a load, an action, a job or a rows handler) reaches the area with `self.workspace(SYNC)`.
The area works like a dictionary:

```python
class SyncState(ui.State):
    @ui.action
    def choose(self, plan_id: int):
        area = self.workspace(SYNC)
        area["plan"] = load_plan(plan_id)

    @ui.rows
    def plan_lines(self):
        return self.workspace(SYNC).get("plan", [])
```

You can use `area[key] = value`, `area[key]`, `area.get(key, default)`, `del area[key]`, `key in area` and
`area.clear()`. The values are plain Python objects. They stay in the server's memory: they are never written to
the page's state, to Redis or to disk, and they are not copied. Each call is atomic. When one update takes
several calls, wrap it in a claim (see below).

All the pages of a tool share its area, so opening another page in the same tab does not lose it. A different
person signing in on the same tab gets a fresh area; the earlier person's areas are dropped as soon as the new
person first reaches a workspace.

## From raw Reflex

A page moving to lex.ui a part at a time still has raw parts: a raw state's handler, an RFDS grid whose rows
come from a route of your own on Reflex's backend server (RFDS calls it a block route: a function answering the
grid's requests for rows). They reach the same area, for the same tab and person:

```python
import reflex as rx

from lex import ui


class FolderPicker(rx.State):                       # a raw Reflex state of the tool's page
    @rx.event
    def pick(self, folder: str):
        ui.area_of(SYNC, self)["folder"] = folder   # the tab's and signed-in person's area


async def folder_rows(request, token):               # a backend route serving an RFDS grid's rows
    area = await ui.area_for_request(SYNC, request)
    return list(area.get("rows", [])) if area is not None else []
```

- **`ui.area_of(SYNC, state)`** is what `self.workspace(SYNC)` is in a lex.ui handler, for any state of the page:
  the tab is the state's, the person the one lex-app signed in on it - both the server's. With nobody signed in
  it refuses ("Nobody is signed in on this tab. Sign in again to continue.").
- **`await ui.area_for_request(SYNC, request)`** serves a route: the person comes from lex-app's session cookie,
  the tab from the `X-Reflex-Client-Token` header RFDS's grids send (or a `?lex_tab=` the page adds). The tab
  only chooses among that person's own areas, and a request never makes an area: with nobody signed in, no tab
  or no area it returns `None`, the same each time, so a request learns nothing.
- **`ui.private.read(state, "_report")`** reads a `ui.private` value of a lex.ui state from raw code
  (`await self.get_state(ReportState)` in a raw handler); a value that is gone refuses as reading the field does.
  Write such a value in a lex.ui handler.

## When an area goes away

An area is not a page's state: leaving a page, which [drops what the page
showed](/show-your-data/on-open#when-the-user-leaves), leaves the area as it is. An area is dropped:

1. after its idle time, when nothing has read or written it;
2. when it reaches its maximum age;
3. when its person signs out;
4. when the server holds too much for that person (area values count toward `LEX_UI_PRIVATE_MB_PER_USER`,
   together with their `ui.private` values; the least recently used go first);
5. when your code calls `area.drop()`, for a tool that is finished with it;
6. when another person signs in on the tab.

An area is never dropped while an operation holds a claim on it; the drop waits until the claim is released.
Reading an area after it was dropped shows the person a plain message: "This is no longer available: it is kept
only for a while. Start again."

## One operation at a time

When two operations must not overlap, for example a pass that reads the plan and the write that sends it, give
them the same claim:

```python
@ui.action
def tidy(self):
    area = self.workspace(SYNC)
    with area.claim("write", wait=5):
        area["plan"] = sorted(area["plan"])
```

Claims with the same name exclude each other; claims with different names do not. If the claim is still held
after `wait` seconds (the default is 0), the person sees "Another operation is running. Try again when it
has finished." (held in another of the person's tabs: "... is running in another of your tabs. ..."). Nothing is
queued. With `scope="user"` the claim also excludes the same name in the
person's other tabs. An operation that holds a claim may take it again, for example in a helper it calls.

A job can take its claim for you: see [job options](/long-running-work/job-options).

## Staged files

An area can keep files for download, such as a zip the tool built:

```python
@ui.action
def build_zip(self):
    area = self.workspace(SYNC)
    staged = area.stage_file("plan.zip", make_zip(area["plan"]))
    return ui.download(file=staged)
```

`stage_file(name, data)` takes bytes, a binary file object (read in chunks) or an iterator of bytes. It returns a
handle that knows the file's `name`, `size` and when it was `staged`. `area.files` lists the area's files,
`area.file(handle)` opens one for reading and `area.remove_file(handle)` deletes it. A name never carries path
parts: `"../x"` is refused. If a file would take the area past `max_mb`, the person sees "This file would take
the working area over its limit of 200 MB." The bytes of files still arriving count too: when several files are
staged into one area at the same time (a person dropping files into two fields at once, a script sending many),
they never hold more of the disk than `max_mb` together, and the one that would is refused as it arrives.

`max_mb` of a workspace counts mebibytes (1,048,576 bytes: `max_mb=200` is 209,715,200 bytes), while `max_mb` of a
form's [file field](/let-people-act/forms#a-file) counts megabytes (1,000,000 bytes), as a file's size is shown to
the person. The two are close but not equal: a field's `max_mb=10` takes a file of 10,000,000 bytes, and a
workspace's `max_mb=10` holds 10,485,760.

`ui.download(file=handle)` offers the file to the person. The browser gets a link that is valid until the area is
dropped, or for 15 minutes, whichever comes first. Only the person who owns the area can use it; anyone else, an
expired link and an unknown link all get a plain "not found", and so does a link whose file was removed while it
was being answered. The file is streamed in pieces, so a large archive never sits whole in memory.

A form's [file field](/let-people-act/forms#a-file) stages what the person drops in an area too: in the area of
the form's `workspace=` (`ui.form(..., workspace=SYNC)`), else in lex-app's own area for forms. Such a file is
kept under a name of lex-app's own, so it never replaces a file you staged under the same name; `area.files`
lists it with the name the person gave it. The handle's `open()` and `read()` read it wherever it is - in a lex.ui
handler, only for the person whose area holds it: for anyone else the file is gone - and
[`ui.preview(State.file)`](/let-people-act/forms#a-file) shows a staged PDF or image in the page, to its owner
only.

Files live under the folder named by `LEX_UI_WORKSPACE_DIR` (by default a folder in the system's temp directory),
readable only by the server's user. They are deleted with their area - the area's folder leaves at once and is
deleted in the background, so a large archive never holds up other people's work - and lex-app removes the files of
server processes that no longer run, at start-up and every five minutes while it runs (a process that ended just
before this one started is swept by the first sweep after its folder is half a minute old: at start-up when it is
old enough, else at the next five-minute sweep). Never point the setting at a folder your
web server serves.

## One server process

An area lives in the process that the tab's connection reached. When your deployment runs several backend
processes, a reload that reaches another process finds the area gone, Stop cannot reach a job running in the
first, and a staged file's download that reaches another process gets "not found". When a workspace is declared
and more than one backend process runs, each process logs one warning at start-up. Route a tab to one process,
or run one, where that matters.

The same holds for the other things lex.ui keeps in one process's memory, and the same warning names them: a
[queue's rows](/long-running-work/jobs) (another process shows them Waiting and offers no Start while the run
goes, so no row runs twice), and the one-time keys of
[reviews, dialogs and confirmations](/long-running-work/job-options) (one that reaches another process is no
longer current; the person opens it again). What a tab shows running is stored with the state, so every process
sees it.
