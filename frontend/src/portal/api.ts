import type { AssistantMode } from "../components/Assistant";

export interface Me {
  name: string;
  phone: string;
  verified: boolean;
  assistant: AssistantMode;
  loans: { id: string; product_name: string; total: number; paid: number; balance: number; arrears: number; next_due: { due: string; amount: number } | null; status: "active" | "in_arrears" | "closed" }[];
  offers: { id: string; expires_on: string; accepted: boolean; product_name: string; principal: number; deposit: number; instalment: number; frequency: string; months: number; total_repayable: number; interest: number; fee: number }[];
  products: { example: boolean; products: { id: string; name: string; deposit_share: number; min_months: number; max_months: number }[] };
  mpesa: { enabled: boolean; simulated: boolean };
}

export interface MyLoan {
  product_name: string;
  total_repayable: number;
  paid: number;
  balance: number;
  arrears: number;
  status: "active" | "in_arrears" | "closed";
  next_due: { due: string; amount: number } | null;
  payments: { date: string; amount: number; balance: number; reference: string; reversal: boolean; reversed: boolean }[];
  instalments: { number: number; due: string; amount: number; paid: number }[];
  request: { checkout_request_id: string; amount: number; status: "waiting" | "failed" | "unconfirmed" | "needs_attention" } | null;
}

export function createPortalApi(onSignedOut: () => void = () => {}) {
  async function request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
    let response: Response;
    try {
      response = await fetch(`/v1/portal${path}`, {
        method,
        headers: { "X-CreditMind": "1", "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch {
      throw new Error("Cannot reach the server. Check your connection.");
    }
    if (response.ok) return (response.status === 204 ? undefined : await response.json()) as T;
    if (response.status === 401 && path !== "/session") onSignedOut();
    const detail = (await response.json().then((x) => x, () => null))?.detail;
    throw new Error(typeof detail === "string" ? detail : "Something went wrong. Try again.");
  }

  const id = encodeURIComponent;
  return {
    onSignedOut: (handler: () => void) => { onSignedOut = handler; },
    sendCode: (phone: string) => request<void>("/code", "POST", { phone }),
    signIn: (phone: string, code: string) => request<void>("/session", "POST", { phone, code }),
    signOut: () => request<void>("/session", "DELETE"),
    me: () => request<Me>("/me"),
    loan: (loan: string) => request<MyLoan>(`/loans/${id(loan)}`),
    pay: (loan: string, amount: number) => request<void>(`/loans/${id(loan)}/pay`, "POST", { amount }),
    check: (checkout: string) => request<void>(`/mpesa/${id(checkout)}/check`, "POST"),
    simulate: (checkout: string, pays: boolean) => request<void>(`/mpesa/${id(checkout)}/simulate`, "POST", { pays }),
    ask: (question: string) => request<{ answer: string }>("/ask", "POST", { question }),
    accept: (offer: string) => request<void>(`/offers/${id(offer)}/accept`, "POST"),
  };
}

export type PortalApi = ReturnType<typeof createPortalApi>;
