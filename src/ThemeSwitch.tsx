/**
Bascule de thème — slider role="switch", choix mémorisé, thème posé avant le premier rendu.

type: react-component
tags: [react, theme, a11y, localStorage]
dépend: interfaces/react/theme.css (.theme-switch, .theme-knob, .theme-switching)
contrats:
- data-theme posé à l'import, avant le premier rendu : pas de flash de l'autre thème
- bascule sans transition (classe theme-switching) ; stockage navigateur indisponible toléré
points d'adaptation: KEY (clé propre au projet)
vérifier: esbuild ThemeSwitch.jsx --loader:.jsx=jsx
generated: claude-code/claude-opus-5-5, 2026-11-28
*/
import { useState } from "react";

// clé propre au projet : deux apps servies sur la même origine ne partagent pas leur choix
const KEY = "omphalos-theme";

// choix mémorisé, sinon sombre (quelle que soit la préférence du système)
function initialTheme(): "light" | "dark" {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // stockage navigateur indisponible : préférence du système
  }

  return "dark";
}

// appliqué à l'import, avant le premier rendu : pas de flash de l'autre thème
document.documentElement.dataset.theme = initialTheme();

export default function ThemeSwitch() {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme);
  const dark = theme === "dark";

  function toggle() {
    const next = dark ? "light" : "dark";
    const root = document.documentElement;

    // thème appliqué d'un coup : sans transitions, texte et fonds ne se croisent pas en cours de fondu
    root.classList.add("theme-switching");
    root.dataset.theme = next;
    void document.body.offsetHeight; // force le recalcul des styles avant de rendre les transitions
    root.classList.remove("theme-switching");
    setTheme(next);
    try {
      localStorage.setItem(KEY, next);
    } catch {
      // stockage navigateur indisponible : choix valable pour cette page seulement
    }
  }

  return (
    <button
      className="theme-switch"
      role="switch"
      aria-checked={dark}
      aria-label="Mode sombre"
      title={dark ? "Passer en mode clair" : "Passer en mode sombre"}
      onClick={toggle}
    >
      <span className="theme-knob" aria-hidden="true" />
      <span aria-hidden="true">☀︎</span>
      <span aria-hidden="true">☾︎</span>
    </button>
  );
}
