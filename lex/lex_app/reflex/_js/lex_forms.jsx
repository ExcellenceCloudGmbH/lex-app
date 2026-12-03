// lex.ui's form helpers (lex/lex_app/reflex/ui/pages/forms.py): a form's draft kept on the server across a reload
// (ui.form(draft=True), LexFormDraft) and a leave question that may "Save and continue" (ui.form(guard="save"),
// LexFormGuard). Plain JS, no JSX. Nothing here is stored in the browser: a draft lives on the server, and the browser
// holds it in memory only while it draws the form from it -- under the form and the page's address, so another
// record's page of the same form never reads it.
import * as React from "react";
import { useBlocker, useLocation, useNavigate } from "react-router";
import { AlertDialog, Button } from "@radix-ui/themes";

const h = React.createElement;
const forms = new Map();            // "<form id>|<path>" -> the mounted draft keeper's redraw

/* [pure] The decisions of this file, without React (tested by node: 1ix). */

/* The browser's slot of a form's draft: the form and the page's address (its path). */
export function lexDraftSlot(formId, path) {
  return String(formId) + "|" + String(path || "");
}

/* What the server's answer to an ask does: a draft for this address fills the slot -- unless the person already
 * typed (their input wins) -- and no draft empties it. Returns {fill, clear}. */
export function lexDraftAnswer(values, typed) {
  const has = !!values && typeof values === "object";
  return { fill: has && !typed, clear: !has };
}

/* The names a draft never holds: a field's own name, its rows (key.n...), its __new; files never. */
export function lexDraftKeeps(name, skipped) {
  const head = /^[A-Za-z_][A-Za-z0-9_]*/.exec(String(name));
  if (!head || String(name).endsWith("__files")) return false;
  return !(skipped || []).includes(head[0]);
}

/* How long "Save and continue" waits for the server before it gives up quietly, in ms. */
export const LEX_SAVE_WAIT = 15000;

/* "Save and continue", step by step. pending: null, or {sent, answer, at, to} while its own send is out, or
 * {queued: true, at, to} while an earlier send of the form is still running (Save's send waits for its answer, so
 * the earlier one's success is never taken for Save's). Events: {type: "save", sent, answer, running, now, to} (the
 * blocker is reset at once: nothing waits on it); {type: "update", sent, answer, running, now} (the server
 * answered, or the clock ticked); {type: "input"} or {type: "blocked"} (the person moved on). Returns
 * {pending, go, submit}: go is the move to make, or null; submit says to send the form now. */
export function lexSaveStep(pending, event) {
  const none = { pending: null, go: null, submit: false };
  if (event.type === "save") {
    if (event.running) return { pending: { queued: true, at: event.now, to: event.to }, go: null, submit: false };
    return { pending: { sent: event.sent, answer: event.answer, at: event.now, to: event.to }, go: null, submit: true };
  }
  if (!pending) return none;
  if (event.type === "update") {
    if (event.now - pending.at >= LEX_SAVE_WAIT) return none;
    if (pending.queued) {
      if (event.running) return { pending, go: null, submit: false };
      return { pending: { sent: event.sent, answer: event.answer, at: event.now, to: pending.to }, go: null,
               submit: true };
    }
    if (event.sent !== pending.sent) return { pending: null, go: pending.to, submit: false };
    if (event.answer !== pending.answer) return none;
    return { pending, go: null, submit: false };
  }
  return none;
}

/* How far a blocked Back or Forward (POP) meant to go: the history entry it went to (React Router's idx) less the one
 * the page was on; null when either is unknown. */
export function lexPopDelta(fromIdx, toIdx) {
  const ok = (n) => typeof n === "number" && Number.isFinite(n);
  if (!ok(fromIdx) || !ok(toIdx) || toIdx === fromIdx) return null;
  return toIdx - fromIdx;
}

/* How to make a remembered move: a blocked Back or Forward (POP) goes the same way through the history (its delta:
 * -1 Back, +1 Forward); when the way is unknown the page stays (never the wrong way); a REPLACE replaces; anything
 * else is pushed. move: {path, action, delta}. Returns ["go", delta], ["stay"] or ["path", path, {replace}]. */
export function lexGoArgs(move) {
  if (move && move.action === "POP") return typeof move.delta === "number" && move.delta ? ["go", move.delta] : ["stay"];
  return ["path", move ? move.path : "", { replace: !!(move && move.action === "REPLACE") }];
}
/* [/pure] */

function entriesOf(form, read) {
  if (read) {
    try { return read(form) || {}; } catch (e) { /* fall back to the form's own data */ }
  }
  const out = {};
  for (const [name, value] of new FormData(form).entries()) {
    if (typeof value !== "string") continue;
    if (Object.prototype.hasOwnProperty.call(out, name)) out[name] = [].concat(out[name], value);
    else out[name] = value;
  }
  return out;
}

/* What a form holds, as its draft keeps it: as the submit reads it, without the names it never keeps. */
export function lexDraftEntries(form, skipped, read) {
  const out = {};
  const all = entriesOf(form, read);
  for (const name of Object.keys(all)) {
    if (lexDraftKeeps(name, skipped)) out[name] = all[name];
  }
  return out;
}

function here() {
  return typeof window === "undefined" ? "" : window.location.pathname;
}

/* The server answers an ask (State.ui_draft_ask): a draft fills the slot of its address and the form is drawn
 * again from it; none (null) empties the slot -- a form drawn from another address's draft starts over. */
export function lexDraftFill(formId, values, path) {
  if (typeof window === "undefined") return;
  const slot = lexDraftSlot(formId, path || here());
  const keeper = forms.get(slot);
  const answer = lexDraftAnswer(values, keeper ? keeper.typed() : false);
  const store = (window.__lexDraft = window.__lexDraft || {});
  if (answer.fill) store[slot] = values;
  else if (answer.clear && Object.prototype.hasOwnProperty.call(store, slot)) delete store[slot];
  else return;
  if (keeper) keeper.redraw();
}

if (typeof window !== "undefined") window.lexDraftFill = lexDraftFill;

/* Keeps a form's draft: asks the server for the address's draft once drawn and on every move to another address,
 * sends what the form holds 800 ms after the person's last change (onKeep, with the form's sends and the address:
 * the server ignores a keep older than the last send, or of another address), never after a submit, and forgets
 * the slot once the form was sent or left. */
export function LexFormDraft(props) {
  const { formId, onKeep, onAsk, sent, skip, read, children } = props;
  useLocation();                                    // drawn again on every move; the address itself is one source:
  const path = here();                              // the browser's own path, as the fields and the keeps read it
  const [drawn, setDrawn] = React.useState(0);
  const typed = React.useRef(false);
  const timer = React.useRef(null);
  const sentRef = React.useRef(sent);
  sentRef.current = sent;

  const stop = () => { if (timer.current) { clearTimeout(timer.current); timer.current = null; } };

  React.useEffect(() => {
    const slot = lexDraftSlot(formId, path);
    typed.current = false;
    forms.set(slot, { redraw: () => setDrawn((n) => n + 1), typed: () => typed.current });
    if (onAsk) onAsk(path);
    return () => {
      stop();
      forms.delete(slot);
      if (typeof window !== "undefined" && window.__lexDraft) delete window.__lexDraft[slot];
    };
  }, [formId, path]);

  React.useEffect(() => {                           // sent: the slot goes, and a keep still waiting with it
    stop();
    if (typeof window !== "undefined" && window.__lexDraft) delete window.__lexDraft[lexDraftSlot(formId, here())];
  }, [sent, formId]);

  React.useEffect(() => {
    const form = document.getElementById(formId);
    if (!form || !onKeep) return undefined;
    const later = () => {
      typed.current = true;
      stop();
      const at = here();
      timer.current = setTimeout(() => {
        timer.current = null;
        if (here() !== at) return;                 // moved meanwhile: this input was another address's
        onKeep(lexDraftEntries(form, skip, read), sentRef.current, at);
      }, 800);
    };
    form.addEventListener("input", later);
    form.addEventListener("change", later);
    form.addEventListener("submit", stop, true);
    return () => {
      stop();
      form.removeEventListener("input", later);
      form.removeEventListener("change", later);
      form.removeEventListener("submit", stop, true);
    };
  }, [formId, drawn, onKeep, path]);

  return h(React.Fragment, { key: drawn }, children);
}

function snapshot(formId, read) {
  const form = formId ? document.getElementById(formId) : null;
  return form ? JSON.stringify(entriesOf(form, read)) : null;
}

/* A form's leave question (ui.form(guard=...)): Back to editing, Discard (onDiscard), and with offerSave "Save and
 * continue" -- the blocked move is let go at once and remembered, the form is sent as its button sends it, and the
 * page is left for that address only once the server says it was sent (sent moves); a problem, a refusal, any other
 * answer, the person typing or 15 s without one forget it. A reload or a closed tab gets the browser's own question. */
export function LexFormGuard(props) {
  const { formId, snapshotKey, sent, answer, running, offerSave, title, description, stayLabel, leaveLabel, saveLabel,
          onDiscard, read } = props;
  const snap = React.useRef(null);
  const leaving = React.useRef(false);
  const pending = React.useRef(null);
  const [, setTick] = React.useState(0);
  const navigate = useNavigate();

  React.useEffect(() => {
    if (!formId) return undefined;
    snap.current = snapshot(formId, read);
    let second;
    const firstFrame = requestAnimationFrame(() => {
      second = requestAnimationFrame(() => { snap.current = snapshot(formId, read); });
    });
    return () => { cancelAnimationFrame(firstFrame); if (second) cancelAnimationFrame(second); };
  }, [formId, snapshotKey]);

  const isDirty = React.useCallback(() => !leaving.current && !!formId && snap.current !== null &&
    (snapshot(formId, read) !== snap.current || !!(typeof window !== "undefined" && window.__lexDraft &&
      window.__lexDraft[lexDraftSlot(formId, here())])), [formId]);

  const action = React.useRef("PUSH");             // how the blocked move was made: Back/Forward (POP), REPLACE, PUSH
  const delta = React.useRef(null);                // a POP's way through the history: -1 Back, +1 Forward
  const shownIdx = React.useRef(null);             // the history entry the page is on (React Router's idx)
  const historyIdx = () => (typeof window !== "undefined" && window.history.state
    ? window.history.state.idx : undefined);
  useLocation();
  React.useEffect(() => { shownIdx.current = historyIdx(); });
  const blocker = useBlocker(({ currentLocation, nextLocation, historyAction }) => {
    const blocks = isDirty() &&
      (currentLocation.pathname !== nextLocation.pathname || currentLocation.search !== nextLocation.search);
    if (blocks) {
      action.current = historyAction || "PUSH";
      delta.current = action.current === "POP" ? lexPopDelta(shownIdx.current, historyIdx()) : null;
    }
    return blocks;
  });

  React.useEffect(() => {
    const onBeforeUnload = (e) => {
      if (!isDirty()) return;
      e.preventDefault();
      e.returnValue = "";
      e.stopImmediatePropagation();
    };
    window.addEventListener("beforeunload", onBeforeUnload, { capture: true });
    return () => window.removeEventListener("beforeunload", onBeforeUnload, { capture: true });
  }, [isDirty]);

  const step = (event) => {
    const next = lexSaveStep(pending.current, event);
    pending.current = next.pending;
    if (next.submit) {
      const form = document.getElementById(formId);
      if (form) form.requestSubmit();
    }
    if (next.go) {
      const how = lexGoArgs(next.go);              // "stay": the way is unknown, so never the wrong one
      if (how[0] !== "stay") leaving.current = true;
      if (how[0] === "go") navigate(how[1]);       // Back or Forward, the way it was blocked
      else if (how[0] === "path") navigate(how[1], how[2]);
    }
    setTick((n) => n + 1);
  };

  React.useEffect(() => { step({ type: "update", sent, answer, running: !!running, now: Date.now() }); },
                  [sent, answer, running]);
  React.useEffect(() => {                           // the clock: a save without an answer is forgotten
    if (!pending.current) return undefined;
    const t = setTimeout(() => step({ type: "update", sent, answer, running: !!running, now: Date.now() }),
                         LEX_SAVE_WAIT + 50);
    return () => clearTimeout(t);
  });
  React.useEffect(() => {                           // typing again: the save waits no more
    const form = formId ? document.getElementById(formId) : null;
    if (!form) return undefined;
    const typing = () => { if (pending.current) step({ type: "input" }); };
    form.addEventListener("input", typing);
    return () => form.removeEventListener("input", typing);
  }, [formId]);
  React.useEffect(() => {
    if (blocker.state === "blocked" && pending.current) step({ type: "blocked" });
    if (blocker.state === "blocked" && !isDirty()) blocker.reset();
  }, [blocker, isDirty]);

  const stay = () => { if (blocker.state === "blocked") blocker.reset(); };
  const leave = () => {
    if (onDiscard) onDiscard();
    if (typeof window !== "undefined" && window.__lexDraft) delete window.__lexDraft[lexDraftSlot(formId, here())];
    leaving.current = true;
    if (blocker.proceed) blocker.proceed();
  };
  const save = (e) => {
    e.preventDefault();
    const form = document.getElementById(formId);
    if (!form || blocker.state !== "blocked") return;
    const to = blocker.location;
    blocker.reset();                                // nothing waits on the blocker: the page stays usable
    step({ type: "save", sent, answer, running: !!running, now: Date.now(),   // sent now, or after an earlier send
           to: { path: to ? (to.pathname || "") + (to.search || "") + (to.hash || "") : "", action: action.current,
                 delta: delta.current } });
  };
  const open = blocker.state === "blocked";
  const footer = [h(AlertDialog.Cancel, { key: "stay" },
    h(Button, { variant: "soft", color: "gray", highContrast: true, className: "rfds-button",
                "data-rfds-guard": "stay" }, stayLabel)),
    h(AlertDialog.Action, { key: "leave" },
      h(Button, { variant: offerSave ? "soft" : "solid", color: "red", className: "rfds-button",
                  "data-rfds-guard": "leave", onClick: leave }, leaveLabel))];
  if (offerSave) {
    footer.push(h(Button, { key: "save", className: "rfds-button", "data-rfds-guard": "save", onClick: save },
                  saveLabel));
  }
  return h(AlertDialog.Root, { open, onOpenChange: (o) => { if (!o) stay(); } },
    h(AlertDialog.Content, { size: "2", className: "rfds-dialog rfds-unsaved-guard", "data-rfds-size": "sm",
                             "data-slot": "rfds-unsaved-guard" },
      h("div", { className: "rfds-dialog-header" }, h(AlertDialog.Title, { className: "rfds-dialog-title" }, title)),
      h(AlertDialog.Description, { size: "2", className: "rfds-dialog-description" }, description),
      h("div", { className: "rfds-dialog-footer", "data-rfds-overlay-footer": "true" }, ...footer)));
}
