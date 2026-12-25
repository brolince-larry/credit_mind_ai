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
  role: "officer" | "auditor";
  two_step: boolean;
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
