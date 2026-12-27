import { useState, type FormEvent } from "react";

export type AssistantMode = "off" | "preview" | "gemini";

interface Props {
  mode: AssistantMode;
  title: string;
  examples: string[];
  ask: (question: string) => Promise<{ answer: string }>;
}

export default function Assistant({ mode, title, examples, ask }: Props) {
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<{ question: string; answer: string }[]>([]);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  if (mode !== "preview" && mode !== "gemini") return null;

  async function send(text: string) {
    setProblem("");
    setBusy(true);
    try {
      const { answer } = await ask(text);
      setTurns((earlier) => [...earlier, { question: text, answer }]);
      setQuestion("");
    } catch (failure) {
      setProblem((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void send(question.trim());
  }

  return (
    <section className="card assistant">
      <h2>{title}</h2>
      <p className="hint">
        {mode === "gemini" ? "Answers are written by Google's AI and can be wrong. " : "Preview: no AI is connected. "}
        Do not type names, phone numbers, ID numbers or PINs.
      </p>
      <div aria-live="polite">
        {turns.map((turn, i) => (
          <div key={i} className="turn">
            <p><strong>{turn.question}</strong></p>
            <p className="answer">{turn.answer}</p>
          </div>
        ))}
      </div>
      <div className="examples">
        {examples.map((text) => <button key={text} type="button" disabled={busy} onClick={() => send(text)}>{text}</button>)}
      </div>
      <form onSubmit={submit}>
        <label>Your question<input required minLength={3} maxLength={500} value={question} onChange={(e) => setQuestion(e.target.value)} /></label>
        <button type="submit" className="primary" disabled={busy}>{busy ? "Thinking…" : "Ask"}</button>
      </form>
      {problem && <p role="alert" className="error">{problem}</p>}
    </section>
  );
}
