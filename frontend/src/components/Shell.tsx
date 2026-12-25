import type { ReactNode } from "react";
import type { User } from "../api";
import { href, type Route } from "../router";

interface Props {
  user: User;
  route: Route;
  onSignOut: () => void;
  children: ReactNode;
}

export default function Shell({ user, route, onSignOut, children }: Props) {
  const link = (target: Route, text: string) => (
    <a href={href(target)} aria-current={route.page === target.page ? "page" : undefined}>{text}</a>
  );
  return (
    <div className="shell">
      <aside>
        <p className="brand">CreditMind<span> AI</span></p>
        <nav aria-label="Main">
          {link({ page: "overview" }, "Overview")}
          {link({ page: "queue" }, "Work queue")}
          {user.role === "officer" && link({ page: "new" }, "New assessment")}
          {link({ page: "loans" }, "Loans")}
          {link({ page: "monitoring" }, "Monitoring")}
          {link({ page: "account" }, "Account security")}
        </nav>
        <div className="account">
          <p><strong>{user.username}</strong><br /><span className="hint">{user.role === "officer" ? "Loan officer" : "Auditor, read only"}</span></p>
          <button onClick={onSignOut}>Sign out</button>
        </div>
      </aside>
      <main>
        {children}
        <p className="hint footnote">Decision support for trained staff. The system does not approve or reject loans.</p>
      </main>
    </div>
  );
}
