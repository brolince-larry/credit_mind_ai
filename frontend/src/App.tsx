import { useEffect, useMemo, useRef, useState } from "react";
import { createApi, type Badges, type Permission, type User } from "./api";
import AccountPage, { PasswordCard, TwoStepCard } from "./components/AccountPage";
import ApplicationForm from "./components/ApplicationForm";
import AssessmentPage from "./components/AssessmentPage";
import Collections from "./components/Collections";
import CustomerPage from "./components/CustomerPage";
import Customers from "./components/Customers";
import Dashboard from "./components/Dashboard";
import { Receipt, Statement } from "./components/Documents";
import Fraud from "./components/Fraud";
import Governance from "./components/Governance";
import LoanPage from "./components/LoanPage";
import Loans from "./components/Loans";
import Monitoring from "./components/Monitoring";
import Payments from "./components/Payments";
import Queue from "./components/Queue";
import Reports from "./components/Reports";
import Shell from "./components/Shell";
import SignIn from "./components/SignIn";
import Staff from "./components/Staff";
import StaffMember from "./components/StaffMember";
import { clearToasts, notify, Toaster, withFeedback } from "./feedback";
import { go, useRoute } from "./router";
import { forgetLoaded } from "./useLoad";

export default function App() {
  return <><Screens /><Toaster /></>;
}

function Screens() {
  // undefined while we ask the server whether we are still signed in
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [error, setError] = useState("");
  const route = useRoute();
  const [badges, setBadges] = useState<Badges>();
  // typed in the top bar; kept here so names never appear in an address
  const [search, setSearch] = useState({ text: "", count: 0 });

  const signedIn = useRef(false);
  signedIn.current = !!user;

  // leave no address behind, so the next person at this computer starts at the overview
  const clear = () => {
    setUser(null);
    setError("");
    setSearch({ text: "", count: 0 });
    setBadges(undefined);
    clearToasts(); // the next person must not read them
    forgetLoaded(); // nor see what was loaded
    window.location.hash = "";
  };
  const api = useMemo(() => withFeedback(createApi(() => {
    const ended = signedIn.current;
    clear();
    if (ended) notify("info", "Your session has ended. Please sign in again.");
  }), {
    changePassword: "Password changed. Other devices have been signed out.",
    setUpTwoStep: null,
    enableTwoStep: "Two-step sign-in is on.",
    disableTwoStep: "Two-step sign-in is off.",
    assess: "Application assessed.",
    decide: "Decision recorded.",
    quote: null,
    makeOffer: "Offer saved.",
    acceptOffer: "Loan opened.",
    // the server posts a repeated reference only once, and says so
    pay: (result) => (result as unknown as { duplicate?: boolean } | undefined)?.duplicate
      ? "That payment was already recorded. Nothing was added twice."
      : "Payment recorded.",
    reversePayment: "Payment reversed.",
    addLoanNote: "Note added.",
    askToPay: "Payment request sent to the phone.",
    checkMpesa: "M-PESA status checked.",
    simulateMpesa: "Simulated reply recorded.",
    reconcile: "Statement checked.",
    // the server answers { recorded: false } when a second person has to approve the new phone
    saveCustomer: (result) => (result as unknown as { recorded?: boolean } | undefined)?.recorded === false
      ? "Sent for approval. A second person must approve the new phone number."
      : "Customer details saved.",
    answerPhoneChange: (_result, _id, approve) => (approve ? "Phone change approved." : "Phone change removed."),
    checkIdentity: "ID check saved.",
    ask: null,
    recordOutcome: "Repayment recorded.",
    requestReview: "Review request recorded.",
    issueNotice: "Notice created.",
    withdrawConsent: "Consent withdrawal recorded.",
    disableStaff: (_result, username) => `${username} has been disabled.`,
    reviewFlag: "Review recorded.",
    createStaff: (_result, username) => `Account ${username} created.`,
    setRole: (_result, username) => `${username} has a new role.`,
    removeStaff: (_result, username) => `${username} has been deleted.`,
  }), []);

  useEffect(() => {
    api.session().then(setUser, () => setUser(null));
  }, [api]);

  const needsTwoStep = !!user?.two_step_required && !user.two_step;
  const viewer = !!user?.permissions.includes("view") && !user.must_change_password && !needsTwoStep;
  useEffect(() => { // counts beside the menu, refreshed on each page change
    if (viewer) api.badges().then(setBadges, () => setBadges(undefined));
  }, [api, viewer, route.page]);

  async function signOut() {
    try {
      await api.signOut();
      clear();
      notify("success", "Signed out.");
    } catch (problem) {
      setError(`Still signed in: ${(problem as Error).message}`);
    }
  }

  if (user === undefined) return <p className="loading" role="status">Loading…</p>;
  if (user === null) return <SignIn api={api} onSignedIn={setUser} />;

  // someone else chose this password, so nothing else opens until it is replaced
  if (user.must_change_password) {
    return (
      <main className="gate account-forms">
        <h1>Choose your own password</h1>
        <p className="hint">Your account was made with a temporary password.</p>
        <PasswordCard api={api} onChanged={() => setUser({ ...user, must_change_password: false })} />
        <button type="button" onClick={signOut}>Sign out</button>
      </main>
    );
  }
  if (needsTwoStep) {
    return (
      <main className="gate account-forms">
        <h1>Set up two-step sign-in</h1>
        <p className="hint">It is required for every staff account. You need a phone with an authenticator app.</p>
        <TwoStepCard api={api} user={user} onChange={setUser} />
        <button type="button" onClick={signOut}>Sign out</button>
      </main>
    );
  }
  const can = (permission: Permission) => user.permissions.includes(permission);
  return (
    <Shell user={user} route={route} onSignOut={signOut} badges={badges}
      onSearch={(text) => { setSearch({ text, count: search.count + 1 }); go({ page: "customers" }); }}>
      {error && <p role="alert" className="error">{error}</p>}
      {/* a new key per page, so each one fades in while the menu stays put */}
      <div className="page" key={"id" in route ? `${route.page}:${route.id}` : route.page}>
      {route.page === "account" ? (
        <AccountPage api={api} user={user} onChange={setUser} />
      ) : !can("view") ? (
        !can("staff") ? <p>Your account has no pages.</p>
          : route.page === "member" ? <StaffMember key={route.id} api={api} id={route.id} />
            : <Staff api={api} me={user.username} />
      ) : route.page === "customers" ? (
        <Customers key={search.count} api={api} initial={search.text} canApprove={can("approve_phone")} />
      ) : route.page === "customer" ? (
        <CustomerPage key={route.id} api={api} id={route.id} canEdit={can("assess")}
          canApprove={can("approve_phone")} me={user.username} />
      ) : route.page === "loans" ? (
        <Loans api={api} />
      ) : route.page === "loan" ? (
        <LoanPage key={route.id} api={api} id={route.id} canPay={can("payments")} canNote={can("collect")} />
      ) : route.page === "receipt" ? (
        <Receipt key={route.id} api={api} id={route.id} />
      ) : route.page === "statement" ? (
        <Statement key={route.id} api={api} id={route.id} />
      ) : route.page === "payments" ? (
        <Payments api={api} canReconcile={can("payments")} />
      ) : route.page === "governance" ? (
        <Governance api={api} />
      ) : route.page === "fraud" && can("fraud") ? (
        <Fraud api={api} />
      ) : route.page === "collections" ? (
        <Collections api={api} />
      ) : route.page === "reports" ? (
        <Reports api={api} />
      ) : route.page === "monitoring" ? (
        <Monitoring api={api} />
      ) : route.page === "queue" ? (
        <Queue key={route.view ?? "awaiting"} api={api} initial={route.view ?? "awaiting"} />
      ) : route.page === "assessment" ? (
        <AssessmentPage key={route.id} api={api} id={route.id} canDecide={can("assess")} canDisburse={can("disburse")} />
      ) : route.page === "new" && can("assess") ? (
        <ApplicationForm onSubmit={async (application) => {
          const { assessment_id } = await api.assess(application);
          go({ page: "assessment", id: assessment_id });
        }} />
      ) : (
        <Dashboard api={api} name={user.username} officer={can("assess")} />
      )}
      </div>
    </Shell>
  );
}
