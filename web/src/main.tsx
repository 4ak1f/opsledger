import "@fontsource/ibm-plex-sans/latin-400.css";
import "@fontsource/ibm-plex-sans/latin-600.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "@fontsource/ibm-plex-mono/latin-600.css";
import "@fontsource/newsreader/latin-600.css";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { Gate } from "./Gate";
import { restoreTheme } from "./theme";
import "./styles.css";

restoreTheme();
createRoot(document.getElementById("root")!).render(<Gate><App /></Gate>);
