import { useEffect, useMemo, useState, type FormEvent } from "react";
import Assistant from "../components/Assistant";
import { Brand } from "../components/Icon";
import { clearToasts, notify, Toaster, useConfirm, withFeedback } from "../feedback";
import { money, toCents } from "../format";
import { forgetLoaded, useLoad } from "../useLoad";
import type { Me, PortalApi } from "./api";

const STATE = { active: "Up to date", in_arrears: "Payment overdue", closed: "Repaid" };

function SignIn({ api, onSignedIn }: { api: PortalApi; onSignedIn: () => void }) {
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setProblem("");
    setBusy(true);
    try {
      if (!sent) {
        await api.sendCode(phone.trim());
        setSent(true);
      } else {
        await api.signIn(phone.trim(), code);
        onSignedIn();
      }
    } catch (failure) {
      setProblem((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="phone welcome">
      <Brand />
      <h1>Apply. Borrow. Repay. Grow.</h1>
      <p className="hint">See your loan offers and pay by M-PESA.</p>
      <form onSubmit={submit} className="card">
        <label>Your phone number
          <input type="tel" inputMode="tel" autoComplete="tel" required minLength={9} maxLength={20} placeholder="07…" value={phone} disabled={sent} onChange={(e) => setPhone(e.target.value)} />
        </label>
        {sent && (
          <>
            <p className="hint">If this number is registered with us, a 6-digit code is on its way.</p>
            <label>Code
              <input inputMode="numeric" autoComplete="one-time-code" required pattern="\d{6}" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} />
            </label>
          </>
        )}
        {problem && <p role="alert" className="error">{problem}</p>}
        <button type="submit" className="primary wide" disabled={busy}>{sent ? "Sign in" : "Send me a code"}</button>
        {sent && <button type="button" className="wide" onClick={() => { setSent(false); setCode(""); setProblem(""); }}>Use a different number</button>}
      </form>
      <p className="hint">Not registered yet? Visit a loan officer.</p>
    </main>
  );
}

function Loan({ api, id, mpesa, onBack }: { api: PortalApi; id: string; mpesa: Me["mpesa"]; onBack: () => void }) {
  const { data: loan, error, reload } = useLoad(() => api.loan(id), `my-loan:${id}`);
  const [amount, setAmount] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  async function attempt(action: () => Promise<unknown>) {
    setProblem("");
    setBusy(true);
    try {
      await action();
      await reload();
    } catch (failure) {
      setProblem((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const due = loan?.arrears || loan?.next_due?.amount || loan?.balance || 0;
  const paying = Math.ceil((amount ? toCents(amount) : due) / 100) * 100; // whole shillings
  const request = loan?.request;

  return (
    <>
      <button type="button" className="back" onClick={onBack}>← My loans</button>
      {error && <p role="alert" className="error">{error}</p>}
      {!loan ? !error && <p role="status" className="hint">Loading…</p> : (
        <>
          <section className="card">
            <h2>{loan.product_name}</h2>
            <p className="figure">{money(loan.balance)}</p>
            <p className="hint">left to pay of {money(loan.total_repayable)}</p>
            <progress value={loan.paid} max={loan.total_repayable} aria-label="Repaid" />
            {loan.arrears > 0 && <p className="error">{money(loan.arrears)} is overdue.</p>}
            {loan.next_due && <p>Next: <strong>{money(loan.next_due.amount)}</strong> on {loan.next_due.due}</p>}
          </section>
          {problem && <p role="alert" className="error">{problem}</p>}
          {request && request.status === "waiting" ? (
            <section className="card" role="status">
              <h2>Check your phone</h2>
              <p>Enter your M-PESA PIN on the prompt to pay {money(request.amount)}. Never type your PIN here.</p>
              <button type="button" className="primary wide" disabled={busy} onClick={() => attempt(() => api.check(request.checkout_request_id))}>I have paid, check now</button>
              {mpesa.simulated && (
                <>
                  <p className="hint">Simulator: no money moves.</p>
                  <button type="button" className="wide" onClick={() => attempt(() => api.simulate(request.checkout_request_id, true))}>Simulate: I paid</button>
                  <button type="button" className="wide" onClick={() => attempt(() => api.simulate(request.checkout_request_id, false))}>Simulate: I cancelled</button>
                </>
              )}
            </section>
          ) : loan.status !== "closed" && mpesa.enabled && (
            <form className="card" onSubmit={(e) => { e.preventDefault(); void attempt(async () => { await api.pay(id, paying); setAmount(""); }); }}>
              <h2>Pay with M-PESA</h2>
              {request && <p className="warning">Your last request did not complete.</p>}
              <label>Amount (KSh)
                <input type="number" inputMode="numeric" min="1" step="1" max={loan.balance / 100} placeholder={String(Math.ceil(due / 100))} value={amount} onChange={(e) => setAmount(e.target.value)} />
              </label>
              <button type="submit" className="primary wide" disabled={busy}>Pay {money(paying)}</button>
            </form>
          )}
          <section className="card">
            <h2>Payment history</h2>
            {loan.payments.length === 0 ? <p className="hint">Nothing paid yet.</p> : (
              <ul className="rows">
                {loan.payments.map((p, i) => (
                  <li key={i}><span>{p.date}<span className="hint">{p.reference}{p.reversed ? " (reversed)" : ""}</span></span><strong>{money(p.amount)}</strong></li>
                ))}
              </ul>
            )}
          </section>
          <section className="card">
            <h2>Schedule</h2>
            <ul className="rows">
              {loan.instalments.map((row) => (
                <li key={row.number}>
                  <span>{row.due}<span className="hint">{row.paid >= row.amount ? "Paid" : row.paid ? `${money(row.paid)} paid` : "Not paid"}</span></span>
                  <strong>{money(row.amount)}</strong>
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </>
  );
}

type Tab = "loans" | "offers" | "products" | "help";

function Home({ api, onSignOut }: { api: PortalApi; onSignOut: () => void }) {
  const { data: me, error, reload } = useLoad(api.me, "me");
  const [tab, setTab] = useState<Tab>("loans");
  const [open, setOpen] = useState("");
  const [problem, setProblem] = useState("");
  const [ask, dialog] = useConfirm();

  async function accept(offer: string) {
    const sure = await ask({ title: "Accept this offer?", action: "Yes, accept",
      message: "You are agreeing to these figures. A loan officer then completes the loan with you." });
    if (sure === null) return;
    setProblem("");
    try {
      await api.accept(offer);
      await reload();
    } catch (failure) {
      setProblem((failure as Error).message);
    }
  }

  return (
    <main className="phone">
      {dialog}
      <header><Brand /><button type="button" onClick={onSignOut}>Sign out</button></header>
      {error && <p role="alert" className="error">{error}</p>}
      {!me ? !error && <p role="status" className="hint">Loading…</p> : open ? (
        <Loan api={api} id={open} mpesa={me.mpesa} onBack={() => { setOpen(""); void reload(); }} />
      ) : (
        <>
          <h1>Hello, {me.name.split(" ")[0]}</h1>
          {!me.verified && <p className="warning">Your ID has not been checked yet. Take it to a loan officer before a loan can be paid out.</p>}
          {tab === "loans" && (me.loans.length === 0 ? <p className="card">You have no loans yet.</p> : me.loans.map((loan) => (
            <section key={loan.id} className="card">
              <div className="line"><h2>{loan.product_name}</h2><span className={`status ${loan.status}`}>{STATE[loan.status]}</span></div>
              <p className="figure">{money(loan.balance)}</p>
              <p className="hint">{loan.next_due ? `Next: ${money(loan.next_due.amount)} on ${loan.next_due.due}` : "Nothing more due"}</p>
              <progress value={loan.paid} max={loan.total} aria-label="Repaid" />
              <button type="button" className="primary wide" onClick={() => setOpen(loan.id)}>{loan.status === "closed" ? "View" : "View and pay"}</button>
            </section>
          )))}
          {tab === "offers" && (
            <>
              {problem && <p role="alert" className="error">{problem}</p>}
              {me.offers.length === 0 ? <p className="card">No offers are waiting for you.</p> : me.offers.map((offer) => (
                <section key={offer.id} className="card">
                  <h2>{offer.product_name}</h2>
                  <p className="figure">{money(offer.principal)}</p>
                  <dl className="counts">
                    <dt>{offer.frequency} instalment</dt><dd>{money(offer.instalment)}</dd>
                    <dt>Duration</dt><dd>{offer.months} months</dd>
                    <dt>Interest and fees</dt><dd>{money(offer.interest + offer.fee)}</dd>
                    <dt>Total to repay</dt><dd>{money(offer.total_repayable)}</dd>
                    {offer.deposit > 0 && <><dt>Deposit you pay</dt><dd>{money(offer.deposit)}</dd></>}
                    <dt>Offer ends</dt><dd>{offer.expires_on}</dd>
                  </dl>
                  {offer.accepted
                    ? <p className="success">You accepted this offer. A loan officer will contact you to sign the agreement.</p>
                    : <button type="button" className="primary wide" onClick={() => accept(offer.id)}>Accept offer</button>}
                </section>
              ))}
            </>
          )}
          {tab === "products" && (
            <>
              {me.products.example && <p className="warning">Example products, not on sale.</p>}
              {me.products.products.map((p) => (
                <section key={p.id} className="card">
                  <h2>{p.name}</h2>
                  <p className="hint">{p.min_months} to {p.max_months} months{p.deposit_share > 0 && ` · ${Math.round(p.deposit_share * 100)}% deposit`}</p>
                </section>
              ))}
              <p className="hint">To apply, visit a loan officer.</p>
            </>
          )}
          <div hidden={tab !== "help"}>
            <Assistant mode={me.assistant} title="Ask a question" ask={api.ask}
              examples={["What did my decision letter say?", "When is my next payment?"]} />
          </div>
          <nav className="tabbar" aria-label="Sections">
            {([["loans", "My loans"], ["offers", me.offers.length ? `Offers (${me.offers.length})` : "Offers"], ["products", "Products"], ...(me.assistant === "preview" || me.assistant === "gemini" ? [["help", "Help"] as const] : [])] as const).map(([value, text]) => (
              <button key={value} type="button" aria-pressed={tab === value} onClick={() => setTab(value)}>{text}</button>
            ))}
          </nav>
        </>
      )}
    </main>
  );
}

export default function Portal({ api: plain }: { api: PortalApi }) {
  const api = useMemo(() => withFeedback(plain, {
    sendCode: null,
    pay: "Payment request sent. Check your phone.",
    check: "Payment status checked.",
    simulate: "Simulated reply recorded.",
    accept: "Offer accepted.",
    ask: null,
  }), [plain]);
  // unknown until the first request says whether there is a session
  const [signedIn, setSignedIn] = useState<boolean>();

  useEffect(() => {
    api.onSignedOut(() => { forgetLoaded(); setSignedIn(false); });
    api.me().then(() => setSignedIn(true), () => setSignedIn(false));
  }, [api]);

  if (signedIn === undefined) return <p className="loading" role="status">Loading…</p>;
  const signOut = () => {
    void api.signOut().then(() => notify("success", "Signed out."), (problem) => notify("error", (problem as Error).message))
      .finally(() => { forgetLoaded(); setSignedIn(false); });
    clearToasts();
  };
  return (
    <>
      {signedIn ? <Home api={api} onSignOut={signOut} /> : <SignIn api={api} onSignedIn={() => setSignedIn(true)} />}
      <Toaster />
    </>
  );
}
