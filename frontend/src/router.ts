import { useEffect, useState } from "react";

// Addresses after "#" keep reload and the back button working without a routing library.
export type Route =
  | { page: "overview" }
  | { page: "queue"; view?: "review" }
  | { page: "new" }
  | { page: "account" }
  | { page: "monitoring" }
  | { page: "loans" }
  | { page: "staff" }
  | { page: "fraud" }
  | { page: "member"; id: string }
  | { page: "reports" }
  | { page: "collections" }
  | { page: "payments" }
  | { page: "governance" }
  | { page: "receipt"; id: string }
  | { page: "statement"; id: string }
  | { page: "customers" }
  | { page: "customer"; id: string }
  | { page: "loan"; id: string }
  | { page: "assessment"; id: string };

export function parse(hash: string): Route {
  const [page, id] = hash.replace(/^#\/?/, "").split("/");
  if (page === "queue" && id === "review") return { page, view: "review" };
  if ((page === "assessment" || page === "loan" || page === "customer" || page === "receipt" || page === "statement" || page === "member") && id) return { page, id: decodeURIComponent(id) };
  return page === "queue" || page === "new" || page === "account" || page === "monitoring" || page === "loans" || page === "staff" || page === "fraud" || page === "customers" || page === "reports" || page === "collections" || page === "payments" || page === "governance" ? { page } : { page: "overview" };
}

export const href = (route: Route) =>
  "id" in route ? `#/${route.page}/${encodeURIComponent(route.id)}` : route.page === "queue" && route.view ? `#/queue/${route.view}` : `#/${route.page}`;

export const go = (route: Route) => { window.location.hash = href(route); };

export function useRoute(): Route {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const update = () => setHash(window.location.hash);
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  return parse(hash);
}
