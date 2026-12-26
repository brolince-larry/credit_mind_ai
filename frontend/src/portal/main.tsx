import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../styles.css";
import "./portal.css";
import Portal from "./Portal";
import { createPortalApi } from "./api";

const api = createPortalApi();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Portal api={api} />
  </StrictMode>,
);
