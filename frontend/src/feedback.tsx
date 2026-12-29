// Telling people what happened, and asking before anything that is hard to undo.
import { useEffect, useRef, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

export type ToastKind = "success" | "error" | "info";
interface Toast { id: number; kind: ToastKind; text: string }

let toasts: Toast[] = [];
let nextId = 1;
let listener: (list: Toast[]) => void = () => {};

const publish = (list: Toast[]) => { toasts = list; listener(list); };
const dismiss = (id: number) => publish(toasts.filter((t) => t.id !== id));
export const clearToasts = () => publish([]);

export function notify(kind: ToastKind, text: string) {
  const id = nextId++;
  // the same message twice in a row is one message; keep the screen readable
  publish([...toasts.filter((t) => t.text !== text), { id, kind, text }].slice(-4));
  // errors stay until closed, so nobody misses that something did not happen
  if (kind !== "error") setTimeout(() => dismiss(id), 5000);
}

/** Mounted once per page. Screen readers announce what appears in it. */
export function Toaster() {
  const [list, setList] = useState(toasts);
  useEffect(() => {
    listener = setList;
    setList(toasts);
    return () => { listener = () => {}; };
  }, []);
  return (
    <div className="toasts no-print" aria-live="polite">
      {list.map((toast) => (
        <div key={toast.id} className={`toast ${toast.kind}`}>
          <span>{toast.text}</span>
          <button type="button" aria-label="Close message" onClick={() => dismiss(toast.id)}>×</button>
        </div>
      ))}
    </div>
  );
}

type Message<F> = F extends (...args: infer A) => Promise<infer R>
  ? string | null | ((result: R, ...args: A) => string)
  : never;

/**
 * Wraps the calls that change something, so each one reports success or failure.
 * A message of null reports failures only. Calls not listed are left alone.
 */
export function withFeedback<T extends object>(api: T, messages: { [K in keyof T]?: Message<T[K]> }): T {
  const wrapped = { ...api } as Record<string, unknown>;
  for (const [name, message] of Object.entries(messages)) {
    const call = wrapped[name] as (...args: unknown[]) => Promise<unknown>;
    wrapped[name] = async (...args: unknown[]) => {
      try {
        const result = await call(...args);
        const text = typeof message === "function" ? message(result, ...args) : message;
        if (text) notify("success", text as string);
        return result;
      } catch (problem) {
        notify("error", (problem as Error).message);
        throw problem;
      }
    };
  }
  return wrapped as T;
}

export interface Question {
  title: string;
  message: string;
  action: string; // the words on the button that goes ahead
  danger?: boolean;
  reason?: string; // when set, asks for this text before going ahead
}

function Dialog({ question, done }: { question: Question; done: (answer: string | null) => void }) {
  const box = useRef<HTMLDialogElement>(null);
  const first = useRef<HTMLButtonElement>(null);
  const [reason, setReason] = useState("");

  useEffect(() => {
    const dialog = box.current!;
    if (!dialog.open) {
      if (dialog.showModal) dialog.showModal(); // keeps focus inside and dims the page
      else dialog.setAttribute("open", "");
    }
    // start on the field to fill in, otherwise on Cancel, so Enter does no harm
    (dialog.querySelector("textarea") ?? first.current)?.focus();
  }, []);

  function submit(event: FormEvent) {
    event.preventDefault();
    event.stopPropagation(); // the page may have asked from inside a form of its own
    if (!question.reason || reason.trim()) done(reason.trim());
  }

  return createPortal(
    <dialog ref={box} className="confirm" aria-labelledby="confirm-title"
      onCancel={(e) => { e.preventDefault(); done(null); }}>
      <form onSubmit={submit}>
        <h2 id="confirm-title">{question.title}</h2>
        <p>{question.message}</p>
        {question.reason && (
          <label>{question.reason}
            <textarea rows={3} required maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
          </label>
        )}
        <div className="confirm-buttons">
          <button ref={first} type="button" onClick={() => done(null)}>Cancel</button>
          <button type="submit" className={question.danger ? "danger" : "go"}>{question.action}</button>
        </div>
      </form>
    </dialog>,
    document.body,
  );
}

/**
 * const [ask, dialog] = useConfirm();  render {dialog}, then
 * if ((await ask(question)) === null) return;  // they cancelled
 */
export function useConfirm() {
  const [open, setOpen] = useState<{ question: Question; answer: (value: string | null) => void }>();
  const ask = (question: Question) => new Promise<string | null>((answer) => setOpen({ question, answer }));
  const dialog = open && (
    <Dialog question={open.question} done={(value) => { setOpen(undefined); open.answer(value); }} />
  );
  return [ask, dialog] as const;
}
