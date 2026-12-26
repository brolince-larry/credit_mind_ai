import type { ReactNode } from "react";
import type { Permission, User } from "../api";
import { ROLE_TEXT } from "../format";
import { href, type Route } from "../router";
import Icon, { Brand } from "./Icon";

interface Props {
  user: User;
  route: Route;
  onSignOut: () => void;
  children: ReactNode;
}

export default function Shell({ user, route, onSignOut, children }: Props) {
  const link = (target: Route, text: string, icon: Parameters<typeof Icon>[0]["name"]) => (
    <a href={href(target)} aria-current={route.page === target.page ? "page" : undefined}><Icon name={icon} />{text}</a>
  );
  const can = (permission: Permission) => user.permissions.includes(permission);
  return (
    <div className="shell">
      <aside>
        <Brand />
        <nav aria-label="Main">
          {can("view") && (
            <>
              {link({ page: "overview" }, "Overview", "overview")}
              {link({ page: "queue" }, "Work queue", "queue")}
              {can("assess") && link({ page: "new" }, "New assessment", "new")}
              {link({ page: "customers" }, "Customers", "customers")}
              {link({ page: "loans" }, "Loans", "loans")}
              {link({ page: "reports" }, "Reports", "reports")}
              {link({ page: "monitoring" }, "Monitoring", "monitoring")}
            </>
          )}
          {can("staff") && link({ page: "staff" }, "Staff", "staff")}
          {link({ page: "account" }, "Account security", "account")}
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
        {children}
        <p className="hint footnote">Decision support for trained staff. The system does not approve or reject loans.</p>
      </main>
    </div>
  );
}
