import type { AssistantMode } from "./components/Assistant";
export type Status = "needs_review" | "no_policy_issues";
export type Choice = "approve" | "decline" | "refer";

export interface Factor {
  feature: string;
  label: string;
  value: number | string | null;
  contribution: number;
}

export interface Check {
  check: string;
  status: "pass" | "review" | "cannot_assess";
  message: string;
  limit: number;
}

export interface Result {
  model: { probability_of_default: number; calibrated: boolean } | null;
  explanation?: { increases_risk: Factor[]; reduces_risk: Factor[] } | null;
  checks: Check[];
  warnings: string[];
  status: Status;
}

export interface Decision {
  created_at: string;
  decided_by: string;
  decision: Choice;
  reason: string;
}

export interface AssessmentRecord {
  id: string;
  created_at: string;
  created_by: string;
  application_id: number;
  model_version: string;
  policy_version: string;
  result: Result;
  decisions: Decision[];
  reviews: ReviewRequest[];
  review_open: boolean;
  consent_reference: string | null;
  consent_withdrawn: boolean;
  outcomes: { created_at: string; outcome: Repayment; recorded_by: string }[];
  offers: Offer[];
}

// all money is whole cents
export type Frequency = "daily" | "weekly" | "monthly";

export interface QuoteRequest {
  product_id: string;
  amount: number;
  months: number;
  frequency: Frequency;
}

export interface OfferRequest extends QuoteRequest {
  monthly_income: number;
  monthly_expenses: number;
  monthly_obligations: number;
}

export interface Instalment {
  number: number;
  due: string;
  amount: number;
  interest: number;
  fee: number;
}

export interface Quote extends QuoteRequest {
  product_name: string;
  deposit: number;
  principal: number;
  interest: number;
  fee: number;
  total_repayable: number;
  instalment: number;
  annual_rate: number;
  interest_method: "flat" | "reducing";
  schedule: Instalment[];
}

export interface Offer {
  id: string;
  expires_on: string;
  loan_id: string | null;
  terms: Omit<Quote, "schedule">;
  affordability: { monthly_instalment: number; disposable: number; left_after: number };
}

export interface Catalogue {
  example: boolean;
  products: {
    id: string;
    name: string;
    deposit_share: number;
    frequencies: Frequency[];
    min_months: number;
    max_months: number;
  }[];
}

export interface Loan {
  id: string;
  application_id: number;
  assessment_id: string;
  terms: Omit<Quote, "schedule">;
  status: "active" | "in_arrears" | "closed";
  paid: number;
  balance: number;
  arrears: number;
  days_overdue: number;
  next_due: { due: string; amount: number } | null;
}

export interface LoanNote {
  id: number;
  created_at: string;
  recorded_by: string;
  kind: "contact" | "promise" | "dispute";
  note: string;
  promised_on: string | null;
  promised_amount: number | null;
}

export interface LoanRecord extends Loan {
  disbursed_on: string;
  disbursed_by: string;
  agreement_reference: string;
  schedule: Instalment[];
  payments: {
    id: string;
    created_at: string;
    recorded_by: string;
    amount: number;
    reference: string;
    reverses: string | null;
    reason: string | null;
    reversed: boolean;
  }[];
  notes: LoanNote[];
  mpesa: MpesaRequest[];
}

export interface MpesaRequest {
  checkout_request_id: string;
  created_at: string;
  phone: string;  // masked by the server
  amount: number;
  status: "waiting" | "paid" | "failed" | "unconfirmed" | "needs_attention";
}

export interface Reconciliation {
  matched: number;
  not_in_books: { reference: string; amount: number }[];
  amount_differs: { reference: string; amount: number }[];
  reversed: { reference: string; amount: number }[];
  not_in_statement: { reference: string; amount: number }[];
}

export interface Heading {
  lender: string;
  contact: string;
  example: boolean;
  issued_on: string;
  customer_name: string | null;
  application_id: number;
}

export interface ReceiptData extends Heading {
  number: string;
  loan_id: string;
  product_name: string;
  received_at: string;
  amount: number;
  reference: string;
  method: string;
  received_by: string;
  balance_after: number;
  reversed: boolean;
}

export interface StatementData extends Heading {
  product_name: string;
  agreement_reference: string;
  disbursed_on: string;
  principal: number;
  interest: number;
  fee: number;
  total_repayable: number;
  paid: number;
  balance: number;
  arrears: number;
  days_overdue: number;
  status: Loan["status"];
  payments: { date: string; amount: number; balance: number; reference: string; reversal: boolean; reversed: boolean; reason: string | null }[];
  instalments: { number: number; due: string; amount: number; paid: number }[];
}

export interface PortfolioReport {
  from: string;
  to: string;
  as_at: string;
  period: { loans_disbursed: number; disbursed: number; collected: number; interest_income: number; fee_income: number };
  position: LoanBook["portfolio"] & { par1: number; par90: number };
  ageing: { label: string; loans: number; principal_outstanding: number }[];
  products: { product_name: string; loans: number; principal_outstanding: number; arrears: number }[];
  monthly: { month: string; disbursed: number; collected: number }[];
}

export type QueueState = "broken_promise" | "not_contacted" | "follow_up" | "promised";

export interface CollectionItem {
  loan_id: string;
  application_id: number;
  full_name: string | null;
  phone: string | null;  // masked unless you may record contacts
  product_name: string;
  days_overdue: number;
  arrears: number;
  balance: number;
  state: QueueState;
  disputed: boolean;
  promise: { promised_on: string; amount: number | null; status: "kept" | "pending" | "broken" } | null;
  last_note: { kind: LoanNote["kind"]; note: string; recorded_by: string; created_at: string } | null;
}

export interface CollectionQueue {
  items: CollectionItem[];
  arrears: number;
  counts: Record<QueueState, number>;
}

export interface Kpi { value: number; change: number | null; series: number[] }

export interface DashboardData {
  days: number;
  kpis: { applications: Kpi; approved: Kpi; disbursed: Kpi; at_risk: Kpi };
  trend: { month: string; yield: number | null; par30: number | null }[];
  risk: { low: number; medium: number; high: number };
  factors: { label: string; contribution: number; share: number }[];
  recent: { id: string; application_id: number; created_at: string; full_name: string | null; amount: number | null; probability: number | null; status: Status; decision: Choice | null }[];
  system: { model_version: string; mpesa: "on" | "simulator" | "off" };
  fairness_gaps: number | null;  // null until the audit is built
}

export interface Badges { awaiting: number; reviews: number; overdue: number; phones?: number; fraud?: number }

export interface FraudFlag {
  key: string;
  severity: "high" | "medium" | "low";
  title: string;
  explanation: string;
  customers: { application_id: number; full_name: string | null }[];
  staff: string[];
  at: string;
  own: boolean;  // it involves the reader's own work
  review: { verdict: "confirmed" | "dismissed"; note: string; reviewed_by: string; created_at: string } | null;
}

export interface PhoneChange {
  id: number;
  created_at: string;
  application_id: number;
  requested_by: string;
  full_name: string;
  old_phone: string | null;
  phone: string;
}

export interface PaymentQuery { days: number; method: "all" | "mpesa" | "staff"; text: string }

export interface PaymentList {
  totals: { count: number; received: number; reversed: number };
  payments: { id: string; loan_id: string; application_id: number; full_name: string | null; created_at: string; amount: number; reference: string; recorded_by: string; reverses: string | null; reason: string | null; reversed: boolean; method: "mpesa" | "staff" }[];
  requests: (MpesaRequest & { loan_id: string; requested_by: string })[];
}

export interface GovernanceData {
  model_version: string;
  days: number;
  audit: { applicants: number; flagged_share: number; groups: Record<string, { group: string; applicants: number; default_rate: number; false_positive_rate: number; false_negative_rate: number }[]> } | null;
  gaps: { attribute: string; measure: string; highest: { group: string; rate: number }; lowest: { group: string; rate: number }; material: boolean }[];
  by_age: { band: string; applications: number; high_risk_share: number | null; approved_share: number | null; too_few: boolean }[];
  overrides: { flagged_and_decided: number; approved_anyway: number };
}

export interface CustomerSummary {
  application_id: number;
  full_name: string | null;
  phone: string | null;
  assessments: number;
  loans: number;
  last_assessed: string;
}

export interface Customer {
  application_id: number;
  details: { full_name: string; phone: string; recorded_by: string; created_at: string } | null;
  assessments: Summary[];
  loans: LoanRecord[];
  identity: Identity;
  phone_change?: PhoneChange | null;
}

export interface IdentityCheck {
  outcome: "verified" | "rejected";
  document: "national_id" | "passport";
  number: string;
  seen_in_person: boolean;
  note: string;
}

export interface Identity {
  status: "verified" | "rejected" | "name_changed" | "not_checked";
  check: { created_at: string; checked_by: string; outcome: string; document: IdentityCheck["document"]; number_last4: string; note: string } | null;
  phone_confirmed: { confirmed_at: string; simulated: boolean } | null;
}

export interface LoanBook {
  portfolio: { open: number; in_arrears: number; principal_outstanding: number; arrears: number; par30: number };
  loans: Loan[];
}

export type Repayment = "repaid" | "late" | "defaulted";

export interface MonitoringData {
  days: number;
  drift: {
    status: "stable" | "watch" | "investigate" | "not_enough_data";
    records: number;
    needed: number;
    drift: { name: string; psi: number; level: "stable" | "watch" | "investigate" }[];
    behaviour: { needs_review_share?: number; approved_despite_review?: number };
  } | null;
  outcomes: {
    loans: number;
    auc: number | null;
    needed_for_auc: { loans: number; bad: number };
    bands: { band: string; loans: number; bad: number; predicted: number | null }[];
  };
}

export interface ReviewRequest {
  created_at: string;
  recorded_by: string;
  statement: string;
}

export interface Notice {
  lender: string;
  contact: string;
  review_days: number;
  example: boolean;
  application_id: number;
  consent_reference: string | null;
  outcome: string;
  explanation: string;
  flagged: string[];
}

export interface Summary {
  id: string;
  created_at: string;
  created_by: string;
  application_id: number;
  status: Status;
  probability: number | null;
  decision: Choice | null;
}

export interface User {
  username: string;
  role: Role;
  two_step: boolean;
  two_step_required?: boolean;  // every account must have it on
  permissions: Permission[];  // decided by the server, which also enforces them
  must_change_password?: boolean;  // someone else chose it
}

export type Role = "officer" | "finance" | "collections" | "auditor" | "admin";
export type Permission = "view" | "assess" | "disburse" | "payments" | "collect" | "approve_phone" | "staff" | "fraud";

export interface Staff {
  username: string;
  role: Role;
  active: boolean;
  totp_enabled: boolean;
  locked: boolean | null;
  removed?: boolean;
}

export interface StaffFigures extends Staff {
  last_sign_in: string | null;
  counts: Record<"registered_customer" | "assessed" | "made_offer" | "checked_id" | "opened_loan" | "recorded_payment" | "reversed_payment" | "added_note", number>;
  decisions: Record<Choice, number>;
  loans: { total: number; on_track: number; repaid: number; overdue: number };
  total_actions: number;
}

export interface StaffRecord extends StaffFigures {
  monthly: { month: string; actions: number }[];
  history: { at: string; action: string; application_id: number; detail: string | null }[];
  history_total: number;
}

export interface PendingOffer {
  id: string;
  assessment_id: string;
  application_id: number;
  created_by: string;
  expires_on: string;
  terms: Offer["terms"];
  accepted_at: string | null;  // by the customer, in their app
}

export class ApiError extends Error {
  constructor(message: string, readonly codeRequired = false) {
    super(message);
  }
}

export interface OverviewData {
  days: number;
  awaiting: number;
  awaiting_review: number;
  open_reviews: number;
  assessed: number;
  needs_review: number;
  approve: number;
  decline: number;
  refer: number;
  under_5: number;
  from_5: number;
  from_10: number;
  from_20: number;
  no_score: number;
}

export interface ListQuery {
  awaiting: boolean;
  review?: boolean;
  applicationId: string;
  limit: number;
}

export type Application = Record<string, number | string | null>;

// The session lives in a cookie that page scripts cannot read; the browser sends it for us.
export function createApi(onSignedOut: () => void = () => {}) {
  async function request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
    let response: Response;
    try {
      response = await fetch(path, {
        method,
        headers: { "X-CreditMind": "1", "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch {
      throw new Error("Cannot reach the server.");
    }
    if (response.ok) return (response.status === 204 ? undefined : await response.json()) as T;

    // a 401 while signing in is a wrong password; anywhere else the session has ended
    if (response.status === 401 && !(path === "/v1/session" && method === "POST")) onSignedOut();
    const data = await response.json().then((body) => body, () => null);
    const detail = data?.detail;
    if (Array.isArray(detail)) {
      throw new ApiError(detail.map((p) => `${p.field}: ${p.problem}`).join("; "));
    }
    throw new ApiError(typeof detail === "string" ? detail : `The server returned an error (${response.status}).`,
      data?.code_required === true);
  }

  const record = (id: string) => `/v1/assessments/${encodeURIComponent(id)}`;

  return {
    session: () => request<User>("/v1/session"),
    signIn: (username: string, password: string, code?: string) =>
      request<User>("/v1/session", "POST", { username, password, code }),
    changePassword: (current_password: string, new_password: string) =>
      request<void>("/v1/account/password", "POST", { current_password, new_password }),
    setUpTwoStep: (password: string) =>
      request<{ secret: string; qr: string }>("/v1/account/two-step/setup", "POST", { password }),
    enableTwoStep: (code: string) =>
      request<{ recovery_codes: string[] }>("/v1/account/two-step/enable", "POST", { code }),
    disableTwoStep: (password: string) => request<void>("/v1/account/two-step/disable", "POST", { password }),
    signOut: () => request<void>("/v1/session", "DELETE"),
    assess: (application: Application) => request<{ assessment_id: string }>("/v1/assessments", "POST", application),
    read: (id: string) => request<AssessmentRecord>(record(id)),
    overview: () => request<OverviewData>("/v1/overview"),
    list: ({ awaiting, review, applicationId, limit }: ListQuery) => {
      const query = new URLSearchParams({ limit: String(limit), awaiting: String(awaiting) });
      if (review) query.set("review", "true");
      if (applicationId) query.set("application_id", applicationId);
      return request<Summary[]>(`/v1/assessments?${query}`);
    },
    products: () => request<Catalogue>("/v1/products"),
    quote: (body: QuoteRequest) => request<Quote>("/v1/quotes", "POST", body),
    makeOffer: (id: string, body: OfferRequest) => request<Offer>(`${record(id)}/offers`, "POST", body),
    acceptOffer: (id: string, agreement_reference: string, disbursement_reference: string) =>
      request<{ loan_id: string }>(`/v1/offers/${encodeURIComponent(id)}/accept`, "POST",
        { agreement_reference, disbursement_reference }),
    loans: (arrears: boolean) => request<LoanBook>(`/v1/loans?arrears=${arrears}`),
    loan: (id: string) => request<LoanRecord>(`/v1/loans/${encodeURIComponent(id)}`),
    pay: (id: string, amount: number, reference: string) =>
      request<void>(`/v1/loans/${encodeURIComponent(id)}/payments`, "POST", { amount, reference }),
    reversePayment: (id: string, reason: string) =>
      request<void>(`/v1/payments/${encodeURIComponent(id)}/reversals`, "POST", { reason }),
    addLoanNote: (id: string, kind: LoanNote["kind"], note: string, promised_on: string | null, promised_amount: number | null) =>
      request<void>(`/v1/loans/${encodeURIComponent(id)}/notes`, "POST", { kind, note, promised_on, promised_amount }),
    dashboard: (days: number) => request<DashboardData>(`/v1/dashboard?days=${days}`),
    badges: () => request<Badges>("/v1/badges"),
    payments: (query: PaymentQuery) => request<PaymentList>("/v1/payments/search", "POST", query),
    governance: (days: number) => request<GovernanceData>(`/v1/governance?days=${days}`),
    collections: () => request<CollectionQueue>("/v1/collections"),
    receipt: (paymentId: string) => request<ReceiptData>(`/v1/payments/${encodeURIComponent(paymentId)}/receipt`),
    statement: (loanId: string) => request<StatementData>(`/v1/loans/${encodeURIComponent(loanId)}/statement`),
    portfolio: (from: string, to: string) => {
      const query = new URLSearchParams();
      if (from) query.set("from", from);
      if (to) query.set("to", to);
      return request<PortfolioReport>(`/v1/reports/portfolio?${query}`);
    },
    findCustomers: (text: string) => request<CustomerSummary[]>("/v1/customers/search", "POST", { text }),
    customer: (id: string) => request<Customer>(`/v1/customers/${encodeURIComponent(id)}`),
    checkIdentity: (id: string, body: IdentityCheck) =>
      request<void>(`/v1/customers/${encodeURIComponent(id)}/identity`, "POST", body),
    assistant: () => request<{ mode: AssistantMode }>("/v1/assistant"),
    ask: (id: string, question: string) => request<{ answer: string }>(`${record(id)}/ask`, "POST", { question }),
    saveCustomer: (id: string, full_name: string, phone: string) =>
      request<void>(`/v1/customers/${encodeURIComponent(id)}/details`, "POST", { full_name, phone }),
    fraudFlags: () => request<FraudFlag[]>("/v1/fraud"),
    reviewFlag: (key: string, verdict: "confirmed" | "dismissed", note: string) =>
      request<void>(`/v1/fraud/${encodeURIComponent(key)}/review`, "POST", { verdict, note }),
    phoneChanges: () => request<PhoneChange[]>("/v1/phone-changes"),
    answerPhoneChange: (id: number, approve: boolean) =>
      request<void>(`/v1/phone-changes/${id}/answer`, "POST", { approve }),
    mpesa: () => request<{ enabled: boolean; simulated: boolean }>("/v1/mpesa"),
    askToPay: (loanId: string, phone: string, amount: number) =>
      request<void>(`/v1/loans/${encodeURIComponent(loanId)}/mpesa`, "POST", { phone, amount }),
    checkMpesa: (id: string) => request<void>(`/v1/mpesa/${encodeURIComponent(id)}/check`, "POST"),
    simulateMpesa: (id: string, pays: boolean) =>
      request<void>(`/v1/mpesa/${encodeURIComponent(id)}/simulate`, "POST", { pays }),
    reconcile: (statement: string) => request<Reconciliation>("/v1/reconciliation", "POST", { statement }),
    pendingOffers: () => request<PendingOffer[]>("/v1/offers"),
    performance: (days: number) => request<{ days: number; people: StaffFigures[] }>(`/v1/staff-performance?days=${days}`),
    staffRecord: (username: string, days: number) =>
      request<StaffRecord>(`/v1/staff/${encodeURIComponent(username)}/record?days=${days}`),
    createStaff: (username: string, role: Role, password: string) =>
      request<void>("/v1/staff", "POST", { username, role, password }),
    setRole: (username: string, role: Role) =>
      request<void>(`/v1/staff/${encodeURIComponent(username)}/role`, "POST", { role }),
    removeStaff: (username: string) => request<void>(`/v1/staff/${encodeURIComponent(username)}`, "DELETE"),
    disableStaff: (username: string) => request<void>(`/v1/staff/${encodeURIComponent(username)}/disable`, "POST"),
    monitoring: () => request<MonitoringData>("/v1/monitoring"),
    recordOutcome: (id: string, outcome: Repayment) => request<void>(`${record(id)}/outcome`, "POST", { outcome }),
    requestReview: (id: string, statement: string) => request<void>(`${record(id)}/reviews`, "POST", { statement }),
    issueNotice: (id: string, explanation: string) => request<Notice>(`${record(id)}/notice`, "POST", { explanation }),
    withdrawConsent: (application_id: number, reference: string) =>
      request<void>("/v1/consents/withdraw", "POST", { application_id, reference }),
    decide: (id: string, decision: Choice, reason: string) =>
      request<Decision>(`${record(id)}/decisions`, "POST", { decision, reason }),
  };
}

export type Api = ReturnType<typeof createApi>;
