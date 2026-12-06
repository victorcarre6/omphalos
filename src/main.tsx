import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import "./theme.css";
import "./index.css";
import "./app.css";
import { App } from "./App";
import ThemeSwitch from "./ThemeSwitch";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
    <ThemeSwitch />
  </StrictMode>,
);
