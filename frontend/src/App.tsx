import { useEffect, useMemo, useState } from "react";
import { createApi, type Permission, type User } from "./api";
import AccountPage from "./components/AccountPage";
import ApplicationForm from "./components/ApplicationForm";
import AssessmentPage from "./components/AssessmentPage";
import CustomerPage from "./components/CustomerPage";
import Customers from "./components/Customers";
import { Receipt, Statement } from "./components/Documents";
import LoanPage from "./components/LoanPage";
import Loans from "./components/Loans";
import Monitoring from "./components/Monitoring";
import Overview from "./components/Overview";
import Queue from "./components/Queue";
import Reports from "./components/Reports";
import Shell from "./components/Shell";
import SignIn from "./components/SignIn";
import Staff from "./components/Staff";
import { go, useRoute } from "./router";

export default function App() {
  // undefined while we ask the server whether we are still signed in
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [error, setError] = useState("");
  const route = useRoute();

  // leave no address behind, so the next person at this computer starts at the overview
  const clear = () => {
    setUser(null);
    setError("");
    window.location.hash = "";
  };
  const api = useMemo(() => createApi(clear), []);

  useEffect(() => {
    api.session().then(setUser, () => setUser(null));
  }, [api]);

  async function signOut() {
    try {
      await api.signOut();
      clear();
    } catch (problem) {
      setError(`Still signed in: ${(problem as Error).message}`);
    }
  }

  if (user === undefined) return <p className="loading" role="status">Loading…</p>;
  if (user === null) return <SignIn api={api} onSignedIn={setUser} />;

  const can = (permission: Permission) => user.permissions.includes(permission);
  return (
    <Shell user={user} route={route} onSignOut={signOut}>
      {error && <p role="alert" className="error">{error}</p>}
      {route.page === "account" ? (
        <AccountPage api={api} user={user} onChange={setUser} />
      ) : !can("view") ? (
        can("staff") ? <Staff api={api} me={user.username} /> : <p>Your account has no pages.</p>
      ) : route.page === "customers" ? (
        <Customers api={api} />
      ) : route.page === "customer" ? (
        <CustomerPage key={route.id} api={api} id={route.id} canEdit={can("assess")} />
      ) : route.page === "loans" ? (
        <Loans api={api} canReconcile={can("payments")} />
      ) : route.page === "loan" ? (
        <LoanPage key={route.id} api={api} id={route.id} canPay={can("payments")} canNote={can("collect")} />
      ) : route.page === "receipt" ? (
        <Receipt key={route.id} api={api} id={route.id} />
      ) : route.page === "statement" ? (
        <Statement key={route.id} api={api} id={route.id} />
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
        <Overview api={api} officer={can("assess")} />
      )}
    </Shell>
  );
}
