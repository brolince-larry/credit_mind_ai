import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import AccountPage from "./components/AccountPage";
import { createApi, type AssessmentRecord } from "./api";
import ApplicantRights from "./components/ApplicantRights";
import ApplicationForm from "./components/ApplicationForm";
import AssessmentView from "./components/AssessmentView";
import LoanOffer from "./components/LoanOffer";
import CustomerPage from "./components/CustomerPage";
import Customers from "./components/Customers";
import Governance from "./components/Governance";
import Identity from "./components/Identity";
import Payments from "./components/Payments";
import Dashboard from "./components/Dashboard";
import Collections from "./components/Collections";
import LoanPage from "./components/LoanPage";
import { Receipt, Statement } from "./components/Documents";
import Reports from "./components/Reports";
import MpesaPanel, { Reconcile } from "./components/Mpesa";
import Monitoring from "./components/Monitoring";
import Staff from "./components/Staff";
import Fraud from "./components/Fraud";
import { forgetLoaded } from "./useLoad";

const record: AssessmentRecord = {
  id: "abc", created_at: "2026-01-02T10:00:00Z", created_by: "alice", application_id: 7,
  model_version: "m@1", policy_version: "p-1", decisions: [],
  reviews: [], review_open: false, consent_reference: "CF-1", consent_withdrawn: false, outcomes: [], offers: [],
  result: {
    status: "needs_review",
    model: { probability_of_default: 0.406, calibrated: true },
    warnings: ["Model score is unreliable: too few external credit scores."],
    checks: [{ check: "model_risk", status: "review", message: "Model probability of default: 40.6%", limit: 0.2 }],
    explanation: {
      increases_risk: [{ feature: "EXT_SOURCE_3", label: "External credit score 3", value: null, contribution: 0.8 }],
      reduces_risk: [{ feature: "AGE_YEARS", label: "Age in years", value: 25.9, contribution: -0.3 }],
    },
  },
};

const reply = (status: number, body: unknown) =>
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: status < 300, status, json: async () => body }));

afterEach(() => {
  forgetLoaded();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("assessment view", () => {
  it("shows the score, warnings, checks and factors", () => {
    render(<AssessmentView record={record} onDecide={vi.fn()} />);
    expect(screen.getByText("40.6%")).toBeTruthy();
    expect(screen.getByText("Needs review")).toBeTruthy();
    expect(screen.getByText(/unreliable/)).toBeTruthy();
    expect(screen.getByText("! Review")).toBeTruthy();
    expect(screen.getByText("not provided")).toBeTruthy();
  });

  it("will not record a decision without a reason", async () => {
    const onDecide = vi.fn().mockResolvedValue(undefined);
    render(<AssessmentView record={record} onDecide={onDecide} />);
    await userEvent.click(screen.getByLabelText("Refer"));
    await userEvent.click(screen.getByRole("button", { name: "Record decision" }));
    expect(onDecide).not.toHaveBeenCalled();

    await userEvent.type(screen.getByLabelText("Reason"), "  Check payslips ");
    await userEvent.click(screen.getByRole("button", { name: "Record decision" }));
    expect(onDecide).not.toHaveBeenCalled(); // it asks first
    await userEvent.click(screen.getByRole("button", { name: "Yes, record it" }));
    expect(onDecide).toHaveBeenCalledWith("refer", "Check payslips");
  });
});

describe("server errors", () => {
  it("names the rejected field", async () => {
    reply(422, { detail: [{ field: "AMT_CREDIT", problem: "too small" }] });
    await expect(createApi().assess({})).rejects.toThrow("AMT_CREDIT: too small");
  });

  it("keeps a user with a wrong password on the sign-in screen", async () => {
    reply(401, { detail: "Wrong name or password." });
    render(<App />);
    await userEvent.type(await screen.findByLabelText("Name"), "alice");
    await userEvent.type(screen.getByLabelText("Password"), "wrong");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Wrong name or password.")).toBeTruthy();
    expect(screen.queryByText("Sign out")).toBeNull();
  });
});

const kpi = { value: 3, change: 0.5, series: [0, 1, 2] };
const dashboardData = {
  days: 30, kpis: { applications: kpi, approved: kpi, disbursed: { ...kpi, value: 500_000 }, at_risk: kpi },
  trend: [{ month: "2026-03", yield: 0.18, par30: 0.04 }], risk: { low: 3, medium: 0, high: 1 },
  factors: [{ label: "Credit to income", contribution: 0.34, share: 0.5 }], recent: [],
  system: { model_version: "m@1", mpesa: "off" as const }, fairness_gaps: null,
};

const overview = {
  days: 30, awaiting: 4, awaiting_review: 3, open_reviews: 0, assessed: 8, needs_review: 2, approve: 1, decline: 1,
  refer: 0, under_5: 3, from_5: 1, from_10: 1, from_20: 3, no_score: 0,
};
const row = {
  id: "abc", created_at: "2026-01-02T10:00:00Z", created_by: "alice", application_id: 7,
  status: "needs_review", probability: 0.406, decision: null,
};

describe("signed in", () => {
  const asked: string[] = [];
  // answers by "METHOD path"; anything not listed is a test mistake
  const serve = (role: string, routes: Record<string, [number, unknown]> = {}) => {
    asked.length = 0;
    const all: Record<string, [number, unknown]> = {
      "GET /v1/session": [200, { username: "audrey", role, two_step: false, permissions: role === "officer" ? ["assess", "view"] : ["view"] }],
      "GET /v1/overview": [200, overview],
      "GET /v1/dashboard?days=30": [200, dashboardData],
      "GET /v1/badges": [200, { awaiting: 4, reviews: 0, overdue: 0 }],
      ...routes,
    };
    vi.stubGlobal("fetch", vi.fn(async (path: string, init: RequestInit) => {
      const key = `${init.method} ${path}`;
      asked.push(key);
      const [status, body] = all[key];
      return { ok: status < 300, status, json: async () => body };
    }));
  };
  const awaiting = "GET /v1/assessments?limit=25&awaiting=true";

  it("opens on a dashboard of the work", async () => {
    serve("officer");
    render(<App />);
    expect(await screen.findByRole("link", { name: "4 awaiting a decision" })).toBeTruthy();
    expect((await screen.findAllByRole("link", { name: "New application" })).length).toBe(2); // menu and quick action
    expect(screen.getByLabelText("4 waiting")).toBeTruthy(); // beside the menu
  });

  it("offers an auditor no way to assess, even by address", async () => {
    serve("auditor");
    window.location.hash = "#/new";
    render(<App />);
    expect(await screen.findByText("Auditor")).toBeTruthy();
    expect(screen.queryByText("New application")).toBeNull();
  });

  it("lists what is waiting and can search", async () => {
    serve("officer", { [awaiting]: [200, [row]], [`${awaiting}&application_id=99`]: [200, []] });
    window.location.hash = "#/queue";
    render(<App />);
    expect((await screen.findByRole("link", { name: "7" })).getAttribute("href")).toBe("#/assessment/abc");
    await userEvent.type(screen.getByLabelText("Application ID"), "9x9");
    await userEvent.click(screen.getByRole("button", { name: "Find" }));
    expect(await screen.findByText("No matching assessment for application 99.")).toBeTruthy();
  });

  it("links waiting reviews to their own queue", async () => {
    serve("officer", {
      "GET /v1/overview": [200, { ...overview, open_reviews: 1 }],
      "GET /v1/assessments?limit=25&awaiting=false&review=true": [200, [row]],
    });
    render(<App />);
    await userEvent.click(await screen.findByRole("link", { name: "1 review request(s)" }));
    expect(await screen.findByRole("link", { name: "7" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Review requested" }).getAttribute("aria-pressed")).toBe("true");
  });

  it("asks the assistant about an assessment", async () => {
    serve("officer", {
      "GET /v1/assessments/abc": [200, record],
      "GET /v1/assistant": [200, { mode: "preview" }],
      "POST /v1/assessments/abc/ask": [200, { answer: "The loan is large for the income." }],
      "GET /v1/products": [200, { example: true, products: [] }],
      "GET /v1/mpesa": [200, { enabled: false, simulated: false }],
    });
    window.location.hash = "#/assessment/abc";
    render(<App />);
    await userEvent.type(await screen.findByLabelText("Your question"), "Why?");
    await userEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByText("The loan is large for the income.")).toBeTruthy();
  });

  it("returns to sign-in when the session has ended", async () => {
    serve("officer", { [awaiting]: [401, { detail: "Sign in." }] });
    window.location.hash = "#/queue";
    render(<App />);
    expect(await screen.findByRole("button", { name: "Sign in" })).toBeTruthy();
    expect(window.location.hash).toBe("");
  });
});

describe("read-only view", () => {
  it("offers no decision form without permission", () => {
    render(<AssessmentView record={record} />);
    expect(screen.queryByRole("button", { name: "Record decision" })).toBeNull();
  });
});

describe("account security", () => {
  // each call takes the next answer
  const answers = (...replies: [number, unknown][]) => {
    const fetch = vi.fn(async (_path: string, _init: RequestInit) => {
      const [status, body] = replies.shift() ?? [500, {}]; // the dashboard's own calls
      return { ok: status < 300, status, json: async () => body };
    });
    vi.stubGlobal("fetch", fetch);
    return fetch;
  };
  const user = { username: "alice", role: "officer", two_step: false, permissions: ["assess", "view"] as ("assess" | "view")[] } as const;

  it("asks for the code only when the server does", async () => {
    const fetch = answers(
      [401, { detail: "Sign in." }],
      [401, { detail: "Enter the code.", code_required: true }],
      [200, user]);
    render(<App />);
    await userEvent.type(await screen.findByLabelText("Name"), "alice");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse battery");
    expect(screen.queryByLabelText(/authenticator/)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await userEvent.type(await screen.findByLabelText(/authenticator/), "123456");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeTruthy();
    expect(JSON.parse(fetch.mock.calls[2][1].body as string).code).toBe("123456");
  });

  it("will not send two new passwords that differ", async () => {
    const fetch = answers();
    render(<AccountPage api={createApi()} user={user} onChange={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("Current password"), "correct horse battery");
    await userEvent.type(screen.getByLabelText("New password"), "a different passphrase");
    await userEvent.type(screen.getByLabelText("New password again"), "a different passphrasf");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(screen.getByText("The two new passwords differ.")).toBeTruthy();
    expect(fetch).not.toHaveBeenCalled();
  });

  it("walks through turning two-step sign-in on", async () => {
    answers([200, { secret: "ABCD", qr: "data:image/svg+xml;base64,x" }], [200, { recovery_codes: ["aaaaa-bbbbb"] }]);
    const onChange = vi.fn();
    render(<AccountPage api={createApi()} user={user} onChange={onChange} />);
    await userEvent.type(screen.getByLabelText("Your password"), "correct horse battery");
    await userEvent.click(screen.getByRole("button", { name: "Set up" }));
    expect(await screen.findByText("ABCD")).toBeTruthy();
    await userEvent.type(screen.getByLabelText("Six-digit code"), "123456");
    await userEvent.click(screen.getByRole("button", { name: "Turn on" }));
    expect(await screen.findByText("aaaaa-bbbbb")).toBeTruthy();
    expect(onChange).not.toHaveBeenCalled(); // not until the recovery codes are saved
    await userEvent.click(screen.getByRole("button", { name: "I have saved them" }));
    expect(onChange).toHaveBeenCalledWith({ ...user, two_step: true });
  });
});

describe("monitoring", () => {
  const data = {
    days: 30,
    drift: { status: "investigate", records: 400, needed: 300, behaviour: { needs_review_share: 0.3, approved_despite_review: 2 },
             drift: [{ name: "EXT_SOURCE_3", psi: 6.7, level: "investigate" }] },
    outcomes: { loans: 2, auc: null, needed_for_auc: { loans: 300, bad: 30 },
                bands: [{ band: "Under 5%", loans: 2, bad: 1, predicted: 0.03 }] },
  };

  it("names what drifted and compares predictions with what happened", async () => {
    reply(200, data);
    render(<Monitoring api={createApi()} />);
    expect(await screen.findByText("EXT_SOURCE_3")).toBeTruthy();
    expect(screen.getAllByText("Investigate")).toHaveLength(2); // overall, and for the field
    expect(screen.getByText("50.0%")).toBeTruthy();
    expect(screen.getByText(/Not enough yet/)).toBeTruthy();
  });

  it("says so when there is nothing to compare with", async () => {
    reply(200, { ...data, drift: null });
    render(<Monitoring api={createApi()} />);
    expect(await screen.findByText(/No reference/)).toBeTruthy();
  });
});

describe("applicant rights", () => {
  const decided = {
    ...record,
    decisions: [{ created_at: "2026-01-03T10:00:00Z", decided_by: "alice", decision: "decline" as const, reason: "x" }],
  };

  it("sends nothing without a consent reference", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<ApplicationForm onSubmit={onSubmit} />);
    for (const [label, value] of [["Application ID", "1"], ["Age (years)", "30"], ["Income", "100"], ["Loan amount", "50"]]) {
      await userEvent.type(screen.getByLabelText(`${label} *`), value);
    }
    await userEvent.click(screen.getByRole("button", { name: "Assess application" }));
    expect(screen.getByText(/signed consent form\./)).toBeTruthy();
    expect(onSubmit).not.toHaveBeenCalled();
    await userEvent.type(screen.getByLabelText("Signed consent form reference *"), " CF-9 ");
    await userEvent.click(screen.getByRole("button", { name: "Assess application" }));
    expect(onSubmit.mock.calls[0][0].consent_reference).toBe("CF-9");
  });

  it("shows the notice the server issued", async () => {
    const issueNotice = vi.fn().mockResolvedValue({
      lender: "Example Lender", contact: "c@example.com", review_days: 30, example: true, application_id: 7,
      consent_reference: "CF-1", outcome: "Your application was not approved.",
      explanation: "The instalment is too large for your income.", flagged: ["A flagged point."],
    });
    render(<ApplicantRights api={{ ...createApi(), issueNotice }} record={decided} canAct onChange={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("Explanation for the applicant"), "The instalment is too large for your income.");
    await userEvent.click(screen.getByRole("button", { name: "Create notice" }));
    expect(await screen.findByText("Your application was not approved.")).toBeTruthy();
    expect(screen.getByText("A flagged point.")).toBeTruthy();
    expect(screen.getByText(/example wording/i)).toBeTruthy();
  });

  it("offers review and notice only after a decision", () => {
    render(<ApplicantRights api={createApi()} record={record} canAct onChange={vi.fn()} />);
    expect(screen.queryByRole("button", { name: "Create notice" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Record review request" })).toBeNull();
    expect(screen.getByRole("button", { name: "Withdraw consent" })).toBeTruthy();
  });
});

const terms = {
  product_id: "phone", product_name: "Smartphone financing", amount: 2_000_000, months: 6, frequency: "monthly" as const,
  deposit: 300_000, principal: 1_700_000, interest: 255_000, fee: 34_000, total_repayable: 1_989_000,
  instalment: 331_500, annual_rate: 0.3, interest_method: "flat" as const,
};
const approvedRecord = { ...record, decisions: [{ created_at: "2026-01-02T10:00:00Z", decided_by: "alice", decision: "approve" as const, reason: "ok" }] };
const catalogue = {
  example: true,
  products: [{ id: "phone", name: "Smartphone financing", deposit_share: 0.15, frequencies: ["weekly", "monthly"], min_months: 3, max_months: 12 }],
};

describe("lending", () => {
  it("shows the full cost, sending shillings as cents", async () => {
    const api = createApi();
    api.products = vi.fn().mockResolvedValue(catalogue);
    api.quote = vi.fn().mockResolvedValue({ ...terms, schedule: [] });
    render(<LoanOffer api={api} record={approvedRecord} canOffer canDisburse={false} onChange={async () => {}} />);

    await userEvent.type(await screen.findByLabelText("Price of the goods (KSh)"), "20000");
    await userEvent.type(screen.getByLabelText(/Term in months/), "6");
    for (const label of ["Monthly income (KSh)", "Monthly essential expenses (KSh)", "Monthly loan payments already (KSh)"]) {
      await userEvent.type(screen.getByLabelText(label), "100");
    }
    await userEvent.click(screen.getByRole("button", { name: "Show the cost" }));

    expect(api.quote).toHaveBeenCalledWith({ product_id: "phone", amount: 2_000_000, months: 6, frequency: "monthly" });
    expect(await screen.findByText("KSh 19,890.00")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Save offer" })).toBeTruthy();
  });

  it("offers nothing until the application is approved", () => {
    const api = createApi();
    api.products = vi.fn().mockResolvedValue(catalogue);
    render(<LoanOffer api={api} record={record} canOffer canDisburse={false} onChange={async () => {}} />);
    expect(screen.queryByText("Loan offer")).toBeNull();
  });

  const loan = {
    id: "l1", application_id: 7, assessment_id: "abc", terms, status: "in_arrears" as const, paid: 0, balance: 1_989_000,
    arrears: 331_500, days_overdue: 4, next_due: null, disbursed_on: "2026-01-02", disbursed_by: "alice",
    agreement_reference: "AG-1", schedule: [], payments: [], notes: [], mpesa: [],
  };

  it("records a payment in cents", async () => {
    const api = createApi();
    api.loan = vi.fn().mockResolvedValue(loan);
    api.mpesa = vi.fn().mockResolvedValue({ enabled: false, simulated: false });
    api.pay = vi.fn().mockResolvedValue(undefined);
    render(<LoanPage api={api} id="l1" canPay canNote={false} />);
    await userEvent.type(await screen.findByLabelText("Amount received (KSh)"), "3315.50");
    await userEvent.type(screen.getByLabelText("Payment reference"), "TX123");
    await userEvent.click(screen.getByRole("button", { name: "Record payment" }));
    await userEvent.click(screen.getByRole("button", { name: "Yes, record it" }));
    expect(api.pay).toHaveBeenCalledWith("l1", 331_550, "TX123");
  });

  it("lets an auditor look but not post", async () => {
    const api = createApi();
    api.loan = vi.fn().mockResolvedValue(loan);
    api.mpesa = vi.fn().mockResolvedValue({ enabled: false, simulated: false });
    render(<LoanPage api={api} id="l1" canPay={false} canNote={false} />);
    expect(await screen.findByText("In arrears")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Record payment" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Add note" })).toBeNull();
  });
});

describe("staff roles", () => {
  it("lets finance disburse a saved offer but not make one", async () => {
    const api = createApi();
    api.products = vi.fn().mockResolvedValue(catalogue);
    const offer = {
      id: "o1", expires_on: "2030-01-01", loan_id: null, terms,
      affordability: { monthly_instalment: 1, disposable: 2, left_after: 1 },
    };
    render(<LoanOffer api={api} record={{ ...approvedRecord, offers: [offer] }} canOffer={false} canDisburse onChange={async () => {}} />);
    expect(await screen.findByRole("button", { name: /Record acceptance/ })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Show the cost" })).toBeNull();
  });

  const figures = (username: string, role: "finance" | "admin") => ({
    username, role, active: true, totp_enabled: false, locked: null, removed: false, last_sign_in: null, total_actions: 4,
    counts: { registered_customer: 2, assessed: 3, made_offer: 1, checked_id: 1, opened_loan: 0, recorded_payment: 0, reversed_payment: 0, added_note: 0 },
    decisions: { approve: 3, decline: 1, refer: 0 }, loans: { total: 4, on_track: 2, repaid: 1, overdue: 1 },
  });

  it("gives an administrator the staff list and no lending pages", async () => {
    vi.stubGlobal("fetch", vi.fn().mockImplementation(async (path: string) => ({
      ok: true, status: 200,
      json: async () => path === "/v1/session"
        ? { username: "root", role: "admin", two_step: true, permissions: ["staff"] }
        : { days: 90, people: [figures("fay", "finance")] },
    })));
    render(<App />);
    expect((await screen.findByLabelText("Role of fay") as HTMLSelectElement).value).toBe("finance");
    expect(screen.getByText("3 of 4 (75%)")).toBeTruthy();
    expect(screen.getByRole("img", { name: "fay: 3 approved, 0 referred, 1 declined" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Disable" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Loan accounts" })).toBeNull();
  });

  it("does not offer to disable yourself", async () => {
    const api = createApi();
    api.performance = vi.fn().mockResolvedValue({ days: 90, people: [figures("root", "admin")] });
    render(<Staff api={api} me="root" />);
    expect((await screen.findAllByRole("link", { name: "root" })).length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: "Disable" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Delete" })).toBeNull();
    expect(screen.queryByLabelText("Role of root")).toBeNull();
  });

  it("creates an account, and asks before deleting one", async () => {
    const api = createApi();
    api.performance = vi.fn().mockResolvedValue({ days: 90, people: [figures("fay", "finance")] });
    api.createStaff = vi.fn().mockResolvedValue(undefined);
    api.removeStaff = vi.fn().mockResolvedValue(undefined);
    render(<Staff api={api} me="root" />);
    await userEvent.type(screen.getByLabelText("Account name"), "Grace.W");
    await userEvent.type(screen.getByLabelText("Temporary password"), "temporary passphrase");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(api.createStaff).toHaveBeenCalledWith("grace.w", "officer", "temporary passphrase");

    await userEvent.click(await screen.findByRole("button", { name: "Delete" }));
    expect(api.removeStaff).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Yes, delete" }));
    expect(api.removeStaff).toHaveBeenCalledWith("fay");
  });

  it("opens nothing else until a temporary password is replaced", async () => {
    reply(200, { username: "new", role: "officer", two_step: false, must_change_password: true, permissions: ["assess", "view"] });
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Choose your own password" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Loan applications" })).toBeNull();
  });
});

describe("M-PESA", () => {
  it("asks the customer's phone for an amount in cents", async () => {
    const api = createApi();
    api.askToPay = vi.fn().mockResolvedValue(undefined);
    render(<MpesaPanel api={api} loanId="l1" requests={[]} simulated canSend onChange={async () => {}} />);
    await userEvent.type(screen.getByLabelText("Customer's phone"), "0712345678");
    await userEvent.type(screen.getByLabelText(/Amount to request/), "3314");
    await userEvent.click(screen.getByRole("button", { name: "Send payment request" }));
    await userEvent.click(screen.getByRole("button", { name: "Yes, send it" }));
    expect(api.askToPay).toHaveBeenCalledWith("l1", "0712345678", 331_400);
    expect(screen.getByText(/no money moves/)).toBeTruthy();
  });

  it("offers simulation buttons only in the simulator", () => {
    const requests = [{ checkout_request_id: "c1", created_at: "2026-01-02T10:00:00Z", phone: "2547*****678", amount: 100, status: "waiting" as const }];
    const api = createApi();
    const { rerender } = render(<MpesaPanel api={api} loanId="l1" requests={requests} simulated={false} canSend onChange={async () => {}} />);
    expect(screen.queryByRole("button", { name: "Customer pays" })).toBeNull();
    rerender(<MpesaPanel api={api} loanId="l1" requests={requests} simulated canSend onChange={async () => {}} />);
    expect(screen.getByRole("button", { name: "Customer pays" })).toBeTruthy();
  });

  it("lists what a statement check found", async () => {
    const api = createApi();
    api.reconcile = vi.fn().mockResolvedValue({
      matched: 2, not_in_books: [{ reference: "ABC", amount: 1000 }], amount_differs: [], reversed: [], not_in_statement: [],
    });
    render(<Reconcile api={api} />);
    const file = new File(["x"], "s.csv", { type: "text/csv" });
    file.text = async () => "Receipt No.,Paid In";
    await userEvent.upload(screen.getByLabelText("Statement file (CSV)"), file);
    expect(await screen.findByText("2 matched.")).toBeTruthy();
    expect(screen.getByText("ABC: KSh 10.00")).toBeTruthy();
  });
});

describe("customers", () => {
  const found = [{ application_id: 7, full_name: "Amina Otieno", phone: "254712345678", assessments: 1, loans: 0, last_assessed: "2026-01-02T10:00:00Z" }];

  it("sends the search in the request body and masks phones in the list", async () => {
    reply(200, found);
    render(<Customers api={createApi()} />);
    expect(await screen.findByText("2547*****678")).toBeTruthy();
    await userEvent.type(screen.getByLabelText("Name, phone or customer number"), "Amina");
    await userEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(fetch).toHaveBeenLastCalledWith("/v1/customers/search",
      expect.objectContaining({ method: "POST", body: JSON.stringify({ text: "Amina" }) }));
  });

  const customer = { application_id: 7, details: null, assessments: [], loans: [], identity: { status: "not_checked" as const, check: null, phone_confirmed: null } };

  it("lets an officer record a name and phone", async () => {
    const api = createApi();
    api.customer = vi.fn().mockResolvedValue(customer);
    api.saveCustomer = vi.fn().mockResolvedValue(undefined);
    render(<CustomerPage api={api} id="7" canEdit />);
    await userEvent.type(await screen.findByLabelText("Full name"), "Amina Otieno");
    await userEvent.type(screen.getByLabelText("Phone"), "0712345678");
    await userEvent.click(screen.getByRole("button", { name: "Save details" }));
    expect(api.saveCustomer).toHaveBeenCalledWith("7", "Amina Otieno", "0712345678");
  });

  const change = { id: 3, created_at: "2026-01-02T10:00:00Z", application_id: 7, requested_by: "alice",
    full_name: "Amina Otieno", old_phone: "254712345678", phone: "254722000111" };

  it("lets a second person approve a phone change", async () => {
    const api = createApi();
    api.customer = vi.fn().mockResolvedValue({ ...customer, phone_change: change });
    api.answerPhoneChange = vi.fn().mockResolvedValue(undefined);
    render(<CustomerPage api={api} id="7" canEdit={false} canApprove me="fay" />);
    await userEvent.click(await screen.findByRole("button", { name: "Approve" }));
    await userEvent.click(screen.getByRole("button", { name: "Yes, approve" }));
    expect(api.answerPhoneChange).toHaveBeenCalledWith(3, true);
  });

  it("does not offer approval to whoever asked", async () => {
    const api = createApi();
    api.customer = vi.fn().mockResolvedValue({ ...customer, phone_change: change });
    render(<CustomerPage api={api} id="7" canEdit canApprove me="alice" />);
    expect(await screen.findByRole("button", { name: "Cancel request" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
  });

  it("shows others the page without a way to change it", async () => {
    const api = createApi();
    api.customer = vi.fn().mockResolvedValue(customer);
    render(<CustomerPage api={api} id="7" canEdit={false} />);
    expect(await screen.findByText("No name or phone recorded.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Save details" })).toBeNull();
  });
});

describe("documents and reports", () => {
  const heading = { lender: "Example Lender Ltd", contact: "help@example.com", example: true, issued_on: "2026-03-01", customer_name: "Amina Otieno", application_id: 7 };

  it("shows a receipt and says when the payment was reversed", async () => {
    const api = createApi();
    api.receipt = vi.fn().mockResolvedValue({
      ...heading, number: "ABC123", loan_id: "l1", product_name: "Phone", received_at: "2026-03-01T10:00:00Z",
      amount: 50_000, reference: "QK1", method: "M-PESA", received_by: "fay", balance_after: 150_000, reversed: true,
    });
    render(<Receipt api={api} id="p1" />);
    expect(await screen.findByText("Payment receipt ABC123")).toBeTruthy();
    expect(screen.getByText("KSh 500.00")).toBeTruthy();
    expect(screen.getByText(/REVERSED/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Print or save as PDF" })).toBeTruthy();
  });

  it("shows a statement with a running balance", async () => {
    const api = createApi();
    api.statement = vi.fn().mockResolvedValue({
      ...heading, product_name: "Phone", agreement_reference: "AG-1", disbursed_on: "2026-01-01", principal: 100_000,
      interest: 10_000, fee: 0, total_repayable: 110_000, paid: 0, balance: 110_000, arrears: 0, days_overdue: 0, status: "active",
      payments: [{ date: "2026-02-01", amount: -500, balance: 110_000, reference: "R", reversal: true, reversed: false, reason: "wrong loan" }],
      instalments: [{ number: 1, due: "2026-02-01", amount: 110_000, paid: 0 }],
    });
    render(<Statement api={api} id="l1" />);
    expect(await screen.findByText("Reversal: wrong loan")).toBeTruthy();
    expect(screen.getByText(/Amina Otieno/)).toBeTruthy();
  });

  it("asks for the chosen period", async () => {
    const api = createApi();
    api.portfolio = vi.fn().mockResolvedValue({
      from: "2026-01-01", to: "2026-03-01", as_at: "2026-03-01",
      period: { loans_disbursed: 1, disbursed: 100_000, collected: 20_000, interest_income: 2_000, fee_income: 0 },
      position: { open: 1, in_arrears: 0, principal_outstanding: 82_000, arrears: 0, par1: 0, par30: 0.125, par90: 0 },
      ageing: [{ label: "Not late", loans: 1, principal_outstanding: 82_000 }],
      products: [], monthly: [{ month: "2026-03", disbursed: 100_000, collected: 20_000 }],
    });
    render(<Reports api={api} />);
    expect(await screen.findByText("12.5%")).toBeTruthy();
    await userEvent.type(screen.getByLabelText("From"), "2026-02-01");
    await userEvent.click(screen.getByRole("button", { name: "Show period" }));
    expect(api.portfolio).toHaveBeenLastCalledWith("2026-02-01", "");
  });
});

describe("collections", () => {
  const item = { loan_id: "l1", application_id: 7, full_name: "Amina Otieno", phone: "254712345678", product_name: "Phone", days_overdue: 12, arrears: 331_400, balance: 900_000, state: "broken_promise" as const, disputed: false, promise: { promised_on: "2026-03-01", amount: 100_000, status: "broken" as const }, last_note: null };
  const queue = { items: [item, { ...item, loan_id: "l2", full_name: "Brian Kip", phone: "2547*****999", state: "not_contacted" as const, promise: null }], arrears: 662_800, counts: { broken_promise: 1, not_contacted: 1, follow_up: 0, promised: 0 } };

  it("shows who to call and filters by state", async () => {
    const api = createApi();
    api.collections = vi.fn().mockResolvedValue(queue);
    render(<Collections api={api} />);
    expect((await screen.findByRole("link", { name: "+254712345678" })).getAttribute("href")).toBe("tel:+254712345678");
    expect(screen.queryByRole("link", { name: /\*/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Not contacted (1)" }));
    expect(screen.queryByText("Amina Otieno")).toBeNull();
    expect(screen.getByText("Brian Kip")).toBeTruthy();
  });
});

describe("dashboard", () => {
  it("shows real figures and says whether a change is good", async () => {
    const api = createApi();
    api.dashboard = vi.fn().mockResolvedValue(dashboardData);
    api.overview = vi.fn().mockResolvedValue(overview);
    render(<Dashboard api={api} name="Ann" officer={false} />);
    expect(await screen.findByText("KSh 5,000.00")).toBeTruthy();
    expect(screen.getByRole("img", { name: "25.0% high risk" })).toBeTruthy();
    expect(screen.getAllByText(/50.0% better/)).toHaveLength(3);
    expect(screen.getByText(/50.0% worse/)).toBeTruthy(); // more loans in arrears
    expect(screen.queryByRole("link", { name: "New application" })).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText("Period"), "90");
    expect(api.dashboard).toHaveBeenLastCalledWith(90);
  });
});

describe("payments and governance", () => {
  const found = { totals: { count: 1, received: 100_000, reversed: 0 }, requests: [], payments: [{ id: "p1", loan_id: "l1", application_id: 7, full_name: "Amina Otieno", created_at: "2026-01-02T10:00:00Z", amount: 100_000, reference: "QK1", recorded_by: "fay", reverses: null, reason: null, reversed: false, method: "mpesa" as const }] };

  it("filters payments and offers reconciliation only to finance", async () => {
    const api = createApi();
    api.payments = vi.fn().mockResolvedValue(found);
    render(<Payments api={api} canReconcile={false} />);
    expect((await screen.findByRole("link", { name: "Receipt" })).getAttribute("href")).toBe("#/receipt/p1");
    await userEvent.click(screen.getByRole("button", { name: "M-PESA" }));
    expect(api.payments).toHaveBeenLastCalledWith({ days: 30, method: "mpesa", text: "" });
    expect(screen.queryByLabelText("Statement file (CSV)")).toBeNull();
  });

  const governance = { model_version: "m@1", days: 90, audit: null, gaps: [], by_age: [], overrides: { flagged_and_decided: 0, approved_anyway: 0 } };

  it("claims nothing when the audit is missing, and lists gaps when there are some", async () => {
    const api = createApi();
    api.governance = vi.fn().mockResolvedValue(governance);
    const { unmount } = render(<Governance api={api} />);
    expect(await screen.findByText(/has not been built/)).toBeTruthy();
    expect(screen.queryByText(/No large gaps/)).toBeNull();
    unmount();

    api.governance = vi.fn().mockResolvedValue({ ...governance, audit: { applicants: 100, flagged_share: 0.1, groups: { gender: [], age: [] } },
      gaps: [{ attribute: "gender", measure: "wrongly flagged", highest: { group: "Men", rate: 0.106 }, lowest: { group: "Women", rate: 0.067 }, material: true }] });
    render(<Governance api={api} />);
    expect(await screen.findByText("Gaps need attention.")).toBeTruthy();
    expect(screen.getByText(/10.6% for Men against 6.7% for Women/)).toBeTruthy();
  });
});

describe("identity", () => {
  it("records a check only for staff who may, and asks that the document was seen", async () => {
    const api = createApi();
    api.checkIdentity = vi.fn().mockResolvedValue(undefined);
    const identity = { status: "not_checked" as const, check: null, phone_confirmed: null };
    const { rerender } = render(<Identity api={api} id="7" identity={identity} canCheck={false} hasDetails onSaved={async () => {}} />);
    expect(screen.queryByText("Record an ID check")).toBeNull();
    rerender(<Identity api={api} id="7" identity={identity} canCheck hasDetails onSaved={async () => {}} />);
    await userEvent.click(screen.getByText("Record an ID check"));
    await userEvent.type(screen.getByLabelText("Document number"), "12345678");
    await userEvent.click(screen.getByRole("button", { name: "Save check" }));
    expect(api.checkIdentity).not.toHaveBeenCalled(); // the box is not ticked
    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.click(screen.getByRole("button", { name: "Save check" }));
    expect(api.checkIdentity).toHaveBeenCalledWith("7", expect.objectContaining({ number: "12345678", seen_in_person: true }));
  });
});

describe("fraud flags", () => {
  const flag = { key: "shared_id-1", severity: "high" as const, title: "An ID number already used", explanation: "Refused 1 time(s).",
    customers: [{ application_id: 8, full_name: "Brian Kip" }], staff: ["olive"], at: "2026-01-02T10:00:00Z", own: false, review: null };

  it("records a review only after asking, and not on your own work", async () => {
    const api = createApi();
    api.reviewFlag = vi.fn().mockResolvedValue(undefined);
    api.fraudFlags = vi.fn().mockResolvedValue([flag, { ...flag, key: "never_paid-2", title: "Never paid", own: true }]);
    render(<Fraud api={api} />);
    expect(await screen.findByText("This involves your own work, so someone else must review it.")).toBeTruthy();
    await userEvent.click(screen.getByText("Review this flag"));
    await userEvent.type(screen.getByLabelText("What you checked and found"), "Typing mistake");
    await userEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(api.reviewFlag).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Yes, dismiss it" }));
    expect(api.reviewFlag).toHaveBeenCalledWith("shared_id-1", "dismissed", "Typing mistake");
  });
});

describe("required two-step sign-in", () => {
  it("opens nothing else until it is set up", async () => {
    reply(200, { username: "olive", role: "officer", two_step: false, two_step_required: true, permissions: ["assess", "view"] });
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Set up two-step sign-in" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Customers" })).toBeNull();
    expect(screen.getByRole("button", { name: "Sign out" })).toBeTruthy();
  });
});
