import { useState, type FormEvent, type ReactNode } from "react";
import { useConfirm } from "../feedback";
import type { Api, User } from "../api";

/** A small form: shows the server's refusal, or runs on success and clears itself. */
function Action({ title, button, send, children }: {
  title?: string;
  button: string;
  send: () => Promise<void>;
  children: ReactNode;
}) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await send();
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit}>
      {title && <h2>{title}</h2>}
      {children}
      {error && <p role="alert" className="error">{error}</p>}
      <button type="submit" className="primary" disabled={busy}>{button}</button>
    </form>
  );
}

function Field({ label, value, onChange, secret, complete }: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  secret?: boolean;
  complete: string;
}) {
  return (
    <label>
      {label}
      <input type={secret ? "password" : "text"} autoComplete={complete} value={value}
        onChange={(e) => onChange(e.target.value)} required />
    </label>
  );
}

export function PasswordCard({ api, onChanged }: { api: Api; onChanged?: () => void }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [done, setDone] = useState(false);

  async function change() {
    setDone(false);
    if (next !== again) throw new Error("The two new passwords differ.");
    await api.changePassword(current, next);
    onChanged?.();
    setCurrent(""); setNext(""); setAgain("");
    setDone(true);
  }

  return (
    <section className="card">
      <Action title="Password" button="Change password" send={change}>
        <p className="hint">At least 12 characters. A few unrelated words are strong and easy to remember.</p>
        <Field label="Current password" value={current} onChange={setCurrent} secret complete="current-password" />
        <Field label="New password" value={next} onChange={setNext} secret complete="new-password" />
        <Field label="New password again" value={again} onChange={setAgain} secret complete="new-password" />
        {done && <p role="status" className="success">Password changed. Other devices have been signed out.</p>}
      </Action>
    </section>
  );
}

export function TwoStepCard({ api, user, onChange }: { api: Api; user: User; onChange: (user: User) => void }) {
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [setup, setSetup] = useState<{ secret: string; qr: string }>();
  const [recovery, setRecovery] = useState<string[]>();
  const [ask, dialog] = useConfirm();

  let body: ReactNode;
  if (recovery) {
    body = (
      <>
        <p className="success">Two-step sign-in is on.</p>
        <p><strong>Save these recovery codes now.</strong> Each works once if you lose your phone, and they are not shown again.</p>
        <ul className="codes">{recovery.map((c) => <li key={c}>{c}</li>)}</ul>
        {/* the account counts as set up only now, so the codes cannot vanish under the reader */}
        <button type="button" onClick={() => { setRecovery(undefined); onChange({ ...user, two_step: true }); }}>
          I have saved them
        </button>
      </>
    );
  } else if (user.two_step && user.two_step_required) {
    body = <p className="success">On. It is required for every staff account.</p>;
  } else if (user.two_step) {
    body = (
      <Action button="Turn off" send={async () => {
        const sure = await ask({ title: "Turn off two-step sign-in?", action: "Yes, turn it off", danger: true,
          message: "A stolen password would then be enough to get into your account." });
        if (sure === null) return;
        await api.disableTwoStep(password);
        setPassword("");
        onChange({ ...user, two_step: false });
      }}>
        <p className="success">On. Signing in asks for a code from your phone.</p>
        <Field label="Your password" value={password} onChange={setPassword} secret complete="current-password" />
      </Action>
    );
  } else if (setup) {
    body = (
      <Action button="Turn on" send={async () => {
        const { recovery_codes } = await api.enableTwoStep(code.trim());
        setSetup(undefined);
        setCode("");
        setRecovery(recovery_codes);
      }}>
        <p>1. Scan this with an authenticator app, such as Google Authenticator or Microsoft Authenticator.</p>
        <img className="qr" src={setup.qr} alt="QR code for your authenticator app" />
        <p className="hint">Cannot scan? Enter this key by hand: <span className="secret">{setup.secret}</span></p>
        <p>2. Enter the code the app shows.</p>
        <Field label="Six-digit code" value={code} onChange={setCode} complete="one-time-code" />
      </Action>
    );
  } else {
    body = (
      <Action button="Set up" send={async () => {
        setSetup(await api.setUpTwoStep(password));
        setPassword("");
      }}>
        <p className="hint">A stolen password is then not enough to get into your account.</p>
        <Field label="Your password" value={password} onChange={setPassword} secret complete="current-password" />
      </Action>
    );
  }

  return (
    <section className="card">
      {dialog}
      <h2>Two-step sign-in</h2>
      {body}
    </section>
  );
}

export default function AccountPage({ api, user, onChange }: { api: Api; user: User; onChange: (user: User) => void }) {
  return (
    <div className="account-forms">
      <div className="page-head"><div><h1>Account security</h1><p className="hint">Protect your sign-in</p></div></div>
      <TwoStepCard api={api} user={user} onChange={onChange} />
      <PasswordCard api={api} />
    </div>
  );
}
