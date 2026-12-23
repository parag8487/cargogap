import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { ErrorBoundary } from "../components/ErrorBoundary";
import "../styles/index.css";
import { FrontPage } from "./FrontPage";

const root = document.getElementById("root");
if (!root) throw new Error("index.html has no #root element");
createRoot(root).render(
  <StrictMode>
    <ErrorBoundary>
      <FrontPage />
    </ErrorBoundary>
  </StrictMode>,
);
