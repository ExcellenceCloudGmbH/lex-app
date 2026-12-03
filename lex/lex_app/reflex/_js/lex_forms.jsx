// lex.ui's form helpers (lex/lex_app/reflex/ui/pages/forms.py): a form's draft kept on the server across a reload
// (ui.form(draft=True), LexFormDraft) and a leave question that may "Save and continue" (ui.form(guard="save"),
// LexFormGuard). Plain JS, no JSX. Nothing here is stored in the browser: a draft lives on the server, and the browser
// holds it in memory only while it draws the form from it.
import * as React from "react";
import { useBlocker } from "react-router";
import { AlertDialog, Button } from "@radix-ui/themes";

const h = React.createElement;
const forms = new Map();            // form id -> the mounted draft keeper's redraw

/* What a form holds, as its draft keeps it: name -> text, or a list for a name sent several times. Files never. */
export function lexDraftEntries(form) {
  const out = {};
  for (const [name, value] of new FormData(form).entries()) {
    if (typeof value !== "string") continue;
    if (Object.prototype.hasOwnProperty.call(out, name)) out[name] = [].concat(out[name], value);
    else out[name] = value;
  }
  return out;
}

/* The server hands a draft over (State.ui_draft_ask): the form is drawn again, each field starting from it. */
export function lexDraftFill(formId, values) {
  if (typeof window === "undefined" || !values || typeof values !== "object") return;
  (window.__lexDraft = window.__lexDraft || {})[formId] = values;
  const keeper = forms.get(formId);
  if (keeper) keeper();
}

if (typeof window !== "undefined") window.lexDraftFill = lexDraftFill;

/* Keeps a form's draft: asks the server for it once mounted (onAsk), sends what the form holds 800 ms after the
 * person's last change (onKeep), draws the form again when a draft arrives, and forgets it once the form was sent
 * (sent changes). */
export function LexFormDraft(props) {
  const { formId, onKeep, onAsk, sent, children } = props;
  const [drawn, setDrawn] = React.useState(0);
  const first = React.useRef(true);

  React.useEffect(() => {
    forms.set(formId, () => setDrawn((n) => n + 1));
    if (onAsk) onAsk();
    return () => { forms.delete(formId); };
  }, [formId]);

  React.useEffect(() => {
    if (first.current) { first.current = false; return; }
    if (typeof window !== "undefined" && window.__lexDraft) delete window.__lexDraft[formId];
  }, [sent, formId]);

  React.useEffect(() => {
    const form = document.getElementById(formId);
    if (!form || !onKeep) return undefined;
    let timer = null;
    const later = () => {
      if (timer) clearTimeout(timer);
      timer = setTimeout(() => { timer = null; onKeep(lexDraftEntries(form)); }, 800);
    };
    form.addEventListener("input", later);
    form.addEventListener("change", later);
    return () => {
      if (timer) clearTimeout(timer);
      form.removeEventListener("input", later);
      form.removeEventListener("change", later);
    };
  }, [formId, drawn, onKeep]);

  return h(React.Fragment, { key: drawn }, children);
}

/* [verdict] What the server's answer to Save and continue means: "leave" once the form was sent with success (sent
 * moved), "stay" once its problems or its refusal changed (or 30 s passed without an answer), else "wait". */
export function lexSaveVerdict(saving, sent, answer, now) {
  if (!saving) return "wait";
  if (sent !== saving.sent) return "leave";
  if (answer !== saving.answer || now - saving.at > 30000) return "stay";
  return "wait";
}
/* [/verdict] */

function snapshot(formId) {
  const form = formId ? document.getElementById(formId) : null;
  return form ? JSON.stringify(lexDraftEntries(form)) : null;
}

/* A form's leave question (ui.form(guard=...)): Back to editing, Discard (onDiscard), and with offerSave "Save and
 * continue" -- the form is sent as its button sends it, and the page is left only once the server says it was sent
 * (sent moves); a problem or a refusal (answer moves) keeps the person on the form. A reload or a closed tab gets the
 * browser's own question. */
export function LexFormGuard(props) {
  const { formId, snapshotKey, sent, answer, offerSave, title, description, stayLabel, leaveLabel, saveLabel,
          onDiscard } = props;
  const snap = React.useRef(null);
  const leaving = React.useRef(false);
  const [saving, setSaving] = React.useState(null);    // {sent, answer, at}: Save and continue waits for the server

  React.useEffect(() => {
    if (!formId) return undefined;
    snap.current = snapshot(formId);
    let second;
    const firstFrame = requestAnimationFrame(() => {
      second = requestAnimationFrame(() => { snap.current = snapshot(formId); });
    });
    return () => { cancelAnimationFrame(firstFrame); if (second) cancelAnimationFrame(second); };
  }, [formId, snapshotKey]);

  const isDirty = React.useCallback(() => !leaving.current && !!formId && snap.current !== null &&
    (snapshot(formId) !== snap.current || !!(typeof window !== "undefined" && window.__lexDraft &&
      window.__lexDraft[formId])), [formId]);

  const blocker = useBlocker(({ currentLocation, nextLocation }) => isDirty() &&
    (currentLocation.pathname !== nextLocation.pathname || currentLocation.search !== nextLocation.search));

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

  React.useEffect(() => {                           // the server answered Save and continue
    if (!saving || blocker.state !== "blocked") return;
    const verdict = lexSaveVerdict(saving, sent, answer, Date.now());
    if (verdict === "leave") {
      leaving.current = true;
      setSaving(null);
      blocker.proceed();
    } else if (verdict === "stay") {
      setSaving(null);
      blocker.reset();
    }
  }, [sent, answer, saving, blocker]);

  const stay = () => { setSaving(null); if (blocker.state === "blocked") blocker.reset(); };
  const leave = () => {
    if (onDiscard) onDiscard();
    if (typeof window !== "undefined" && window.__lexDraft) delete window.__lexDraft[formId];
    leaving.current = true;
    if (blocker.proceed) blocker.proceed();
  };
  const save = (e) => {
    e.preventDefault();
    const form = document.getElementById(formId);
    if (!form) return;
    setSaving({ sent, answer, at: Date.now() });
    form.requestSubmit();
  };
  const open = blocker.state === "blocked";
  const footer = [h(AlertDialog.Cancel, { key: "stay" },
    h(Button, { variant: "soft", color: "gray", highContrast: true, className: "rfds-button",
                "data-rfds-guard": "stay" }, stayLabel)),
    h(AlertDialog.Action, { key: "leave" },
      h(Button, { variant: offerSave ? "soft" : "solid", color: "red", className: "rfds-button",
                  "data-rfds-guard": "leave", onClick: leave }, leaveLabel))];
  if (offerSave) {
    footer.push(h(Button, { key: "save", className: "rfds-button", "data-rfds-guard": "save", onClick: save,
                            loading: !!saving, disabled: !!saving }, saveLabel));
  }
  return h(AlertDialog.Root, { open: open && !saving, onOpenChange: (o) => { if (!o && !saving) stay(); } },
    h(AlertDialog.Content, { size: "2", className: "rfds-dialog rfds-unsaved-guard", "data-rfds-size": "sm",
                             "data-slot": "rfds-unsaved-guard" },
      h("div", { className: "rfds-dialog-header" }, h(AlertDialog.Title, { className: "rfds-dialog-title" }, title)),
      h(AlertDialog.Description, { size: "2", className: "rfds-dialog-description" }, description),
      h("div", { className: "rfds-dialog-footer", "data-rfds-overlay-footer": "true" }, ...footer)));
}
