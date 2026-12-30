import { useState, type FormEvent, type ReactNode } from "react";
import type { Badges, Permission, User } from "../api";
import { ROLE_TEXT } from "../format";
import { href, type Route } from "../router";
import Icon, { Brand } from "./Icon";

interface Props {
  user: User;
  route: Route;
  onSignOut: () => void;
  onSearch: (text: string) => void;
  badges?: Badges;
  children: ReactNode;
}

export default function Shell({ user, route, onSignOut, onSearch, badges, children }: Props) {
  const [typed, setTyped] = useState("");
  function find(event: FormEvent) {
    event.preventDefault();
    onSearch(typed.trim());
    setTyped("");
  }
  const link = (target: Route, text: string, icon: Parameters<typeof Icon>[0]["name"], count?: number) => (
    <a href={href(target)} aria-current={route.page === target.page ? "page" : undefined}>
      <Icon name={icon} />{text}{!!count && <span className="badge" aria-label={`${count} waiting`}>{count}</span>}
    </a>
  );
  const can = (permission: Permission) => user.permissions.includes(permission);
  return (
    <div className="shell">
      <aside>
        <Brand />
        <nav aria-label="Main">
          {can("view") && (
            <>
              {link({ page: "overview" }, "Dashboard", "overview")}
              {link({ page: "queue" }, "Loan applications", "queue", badges?.awaiting)}
              {can("assess") && link({ page: "new" }, "New application", "new")}
              {link({ page: "customers" }, "Customers", "customers", can("approve_phone") ? badges?.phones : undefined)}
              {link({ page: "loans" }, "Loan accounts", "loans")}
              {link({ page: "payments" }, "Payments", "payments")}
              {link({ page: "collections" }, "Collections", "collections", badges?.overdue)}
              {can("fraud") && link({ page: "fraud" }, "Fraud flags", "governance", badges?.fraud)}
              {link({ page: "reports" }, "Reports", "reports")}
              {link({ page: "monitoring" }, "Credit intelligence", "monitoring")}
              {link({ page: "governance" }, "Fairness & governance", "governance")}
            </>
          )}
          {can("staff") && link({ page: "staff" }, "User management", "staff")}
          {link({ page: "account" }, "Settings", "account")}
        </nav>
        <div className="account">
          <p className="who">
            <span className="avatar" aria-hidden="true">{user.username[0]}</span>
            <span><strong>{user.username}</strong><span className="hint">{ROLE_TEXT[user.role]}</span></span>
          </p>
          <button onClick={onSignOut}>Sign out</button>
        </div>
      </aside>
      <main>
        {can("view") && (
          <header className="topbar no-print">
            <form onSubmit={find} role="search">
              <input type="search" aria-label="Search customers" placeholder="Search customers by name, phone or number"
                maxLength={100} value={typed} onChange={(e) => setTyped(e.target.value)} />
            </form>
            <a className="bell" href={href({ page: "queue", view: "review" })} aria-label={`${badges?.reviews ?? 0} review requests`}>
              <Icon name="bell" />{!!badges?.reviews && <span className="badge">{badges.reviews}</span>}
            </a>
            <span className="avatar" aria-hidden="true">{user.username[0]}</span>
          </header>
        )}
        {children}
        <p className="hint footnote">Decision support for trained staff. The system does not approve or reject loans.</p>
      </main>
    </div>
  );
}
