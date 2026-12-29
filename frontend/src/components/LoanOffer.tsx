import { useState, type FormEvent } from "react";
import type { Api, AssessmentRecord, Offer, Quote, QuoteRequest } from "../api";
import { useConfirm } from "../feedback";
import { money, toCents } from "../format";
import { go, href } from "../router";
import { useLoad } from "../useLoad";

export function Cost({ quote }: { quote: Omit<Quote, "schedule"> }) {
  const rows: [string, string][] = [
    ...(quote.deposit ? [["Price", money(quote.amount)], ["Deposit", money(quote.deposit)]] as [string, string][] : []),
    ["Amount lent", money(quote.principal)],
    [`Interest (${(quote.annual_rate * 100).toFixed(0)}% a year, ${quote.interest_method})`, money(quote.interest)],
    ["Fees", money(quote.fee)],
    ["Total to repay", money(quote.total_repayable)],
    [`${quote.frequency[0].toUpperCase()}${quote.frequency.slice(1)} instalment, over ${quote.months} months`, money(quote.instalment)],
  ];
  return (
    <dl className="counts cost">
      {rows.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}
    </dl>
  );
}

function Acceptance({ api, offer }: { api: Api; offer: Offer }) {
  const [agreement, setAgreement] = useState("");
  const [disbursement, setDisbursement] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [ask, dialog] = useConfirm();

  async function submit(event: FormEvent) {
    event.preventDefault();
    const sure = await ask({ title: "Open this loan?", action: "Yes, open the loan",
      message: `${money(offer.terms.principal)} is recorded as paid out under reference ${disbursement.trim()}.` });
    if (sure === null) return;
    setError("");
    setBusy(true);
    try {
      const { loan_id } = await api.acceptOffer(offer.id, agreement.trim(), disbursement.trim());
      go({ page: "loan", id: loan_id });
    } catch (problem) {
      setError((problem as Error).message);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit}>
      {dialog}
      <p className="hint">Only after the applicant has seen these figures and signed.</p>
      <label>Signed agreement reference<input value={agreement} onChange={(e) => setAgreement(e.target.value)} required maxLength={100} /></label>
      <label>Disbursement reference<input value={disbursement} onChange={(e) => setDisbursement(e.target.value)} required maxLength={100} /></label>
      {error && <p role="alert" className="error">{error}</p>}
      <button type="submit" className="primary" disabled={busy}>Record acceptance and open the loan</button>
    </form>
  );
}

interface Props {
  api: Api;
  record: AssessmentRecord;
  canOffer: boolean;
  canDisburse: boolean;
  onChange: () => Promise<void>;
}

export default function LoanOffer({ api, record, canOffer, canDisburse, onChange }: Props) {
  const { data: catalogue, error: loadError } = useLoad(api.products, "products");
  const [form, setForm] = useState({ product_id: "", amount: "", months: "", frequency: "monthly", income: "", expenses: "", obligations: "" });
  const [quote, setQuote] = useState<Quote>();
  const [error, setError] = useState("");

  const loan = record.offers.find((offer) => offer.loan_id);
  const offer = record.offers.at(-1);
  const lendable = record.decisions.at(-1)?.decision === "approve" && !record.review_open && !record.consent_withdrawn;
  if (loan) {
    return <section className="card"><h2>Loan</h2><p><a href={href({ page: "loan", id: loan.loan_id! })}>Open the loan account</a></p></section>;
  }
  if (!lendable || !(canOffer || (canDisburse && offer))) return null;

  const product = catalogue?.products.find((p) => p.id === form.product_id) ?? catalogue?.products[0];
  const frequency = product?.frequencies.includes(form.frequency as never) ? form.frequency : product?.frequencies.at(-1);
  const request = () => ({
    product_id: product!.id, amount: toCents(form.amount), months: Number(form.months), frequency,
  }) as QuoteRequest;

  const field = (name: keyof typeof form, label: string, extra: object = {}) => (
    <label>
      {label}
      <input type="number" min="0" step="0.01" required value={form[name]} {...extra}
        onChange={(e) => { setForm({ ...form, [name]: e.target.value }); setQuote(undefined); }} />
    </label>
  );

  async function attempt(action: () => Promise<void>) {
    setError("");
    try {
      await action();
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  function preview(event: FormEvent) {
    event.preventDefault();
    void attempt(async () => setQuote(await api.quote(request())));
  }

  const save = () => attempt(async () => {
    await api.makeOffer(record.id, {
      ...request(), monthly_income: toCents(form.income), monthly_expenses: toCents(form.expenses),
      monthly_obligations: toCents(form.obligations),
    });
    await onChange();
  });

  return (
    <section className="card">
      <h2>Loan offer</h2>
      {loadError && <p role="alert" className="error">{loadError}</p>}
      {catalogue?.example && <p className="hint">Example products and prices, not approved for customers.</p>}
      {canOffer && product && (
        <form onSubmit={preview}>
          <div className="grid">
            <label>
              Product
              <select value={product.id} onChange={(e) => { setForm({ ...form, product_id: e.target.value }); setQuote(undefined); }}>
                {catalogue!.products.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </label>
            {field("amount", product.deposit_share ? "Price of the goods (KSh)" : "Loan amount (KSh)")}
            {field("months", `Term in months (${product.min_months} to ${product.max_months})`, { step: 1 })}
            <label>
              Repaid
              <select value={frequency} onChange={(e) => { setForm({ ...form, frequency: e.target.value }); setQuote(undefined); }}>
                {product.frequencies.map((f) => <option key={f}>{f}</option>)}
              </select>
            </label>
            {field("income", "Monthly income (KSh)")}
            {field("expenses", "Monthly essential expenses (KSh)")}
            {field("obligations", "Monthly loan payments already (KSh)")}
          </div>
          <button type="submit">Show the cost</button>
          {quote && <button type="button" className="primary" onClick={save}>Save offer</button>}
        </form>
      )}
      {error && <p role="alert" className="error">{error}</p>}
      {quote && <Cost quote={quote} />}
      {offer && (
        <>
          <h4>Saved offer, valid until {offer.expires_on}</h4>
          <Cost quote={offer.terms} />
          <p>
            Affordability: {money(offer.affordability.monthly_instalment)} a month of {money(offer.affordability.disposable)} left
            after expenses, leaving {money(offer.affordability.left_after)}.
          </p>
          <p className="hint">Income and expenses are as the applicant stated them; nothing here verifies them.</p>
          {canDisburse ? <Acceptance key={offer.id} api={api} offer={offer} />
            : <p>A finance officer records the acceptance and opens the loan.</p>}
        </>
      )}
    </section>
  );
}
