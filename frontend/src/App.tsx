import { useEffect, useMemo, useState } from "react";
import { createApi, type Badges, type Permission, type User } from "./api";
import AccountPage from "./components/AccountPage";
import ApplicationForm from "./components/ApplicationForm";
import AssessmentPage from "./components/AssessmentPage";
import Collections from "./components/Collections";
import CustomerPage from "./components/CustomerPage";
import Customers from "./components/Customers";
import Dashboard from "./components/Dashboard";
import { Receipt, Statement } from "./components/Documents";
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
import { go, useRoute } from "./router";

export default function App() {
  // undefined while we ask the server whether we are still signed in
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [error, setError] = useState("");
  const route = useRoute();
  const [badges, setBadges] = useState<Badges>();
  // typed in the top bar; kept here so names never appear in an address
  const [search, setSearch] = useState({ text: "", count: 0 });

  // leave no address behind, so the next person at this computer starts at the overview
  const clear = () => {
    setUser(null);
    setError("");
    setSearch({ text: "", count: 0 });
    setBadges(undefined);
    window.location.hash = "";
  };
  const api = useMemo(() => createApi(clear), []);

  useEffect(() => {
    api.session().then(setUser, () => setUser(null));
  }, [api]);

  const viewer = !!user?.permissions.includes("view");
  useEffect(() => { // counts beside the menu, refreshed on each page change
    if (viewer) api.badges().then(setBadges, () => setBadges(undefined));
  }, [api, viewer, route.page]);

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
    <Shell user={user} route={route} onSignOut={signOut} badges={badges}
      onSearch={(text) => { setSearch({ text, count: search.count + 1 }); go({ page: "customers" }); }}>
      {error && <p role="alert" className="error">{error}</p>}
      {route.page === "account" ? (
        <AccountPage api={api} user={user} onChange={setUser} />
      ) : !can("view") ? (
        can("staff") ? <Staff api={api} me={user.username} /> : <p>Your account has no pages.</p>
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
    </Shell>
  );
}
