import type { ReactNode } from "react";
import type { Permission, User } from "../api";
import { ROLE_TEXT } from "../format";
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
  const can = (permission: Permission) => user.permissions.includes(permission);
  return (
    <div className="shell">
      <aside>
        <p className="brand">CreditMind<span> AI</span></p>
        <nav aria-label="Main">
          {can("view") && (
            <>
              {link({ page: "overview" }, "Overview")}
              {link({ page: "queue" }, "Work queue")}
              {can("assess") && link({ page: "new" }, "New assessment")}
              {link({ page: "loans" }, "Loans")}
              {link({ page: "monitoring" }, "Monitoring")}
            </>
          )}
          {can("staff") && link({ page: "staff" }, "Staff")}
          {link({ page: "account" }, "Account security")}
        </nav>
        <div className="account">
          <p><strong>{user.username}</strong><br /><span className="hint">{ROLE_TEXT[user.role]}</span></p>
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
