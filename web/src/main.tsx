import "@fontsource-variable/bricolage-grotesque";
import "@fontsource-variable/instrument-sans";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "@fontsource/ibm-plex-mono/latin-600.css";
import { MotionConfig } from "motion/react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { Cursor } from "./Cursor";
import { Gate } from "./Gate";
import { restoreTheme } from "./theme";
import "./styles.css";

restoreTheme();
createRoot(document.getElementById("root")!).render(
  <MotionConfig reducedMotion="user">
    <Gate><App /></Gate>
    <Cursor />
  </MotionConfig>,
);
