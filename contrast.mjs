/**
Contrôle de contraste — WCAG du thème commun sur couleurs composées (verre posé sur la mire), deux thèmes.

type: react-check
tags: [wcag, contrast, design-tokens, node]
dépend: interfaces/react/theme.css (deux premiers blocs de jetons, clair puis sombre)
contrats:
- pire cas par thème, échecs sous 4,5:1 listés, code de sortie 1 si échec
- une surface nouvelle ajoute sa combinaison ici
points d'adaptation: aucun
vérifier: node contrast.mjs theme.css
generated: claude-code/claude-opus-5-5, 2026-11-28

Usage : node contrast.mjs src/theme.css (sans argument, lit src/theme.css).
*/
import fs from "node:fs";

const MINIMUM = 4.5;
const css = fs.readFileSync(process.argv[2] ?? "src/theme.css", "utf8");

// jetons d'un bloc « sélecteur { --nom: valeur; } » (premier bloc portant ce sélecteur)
function tokens(selector) {
  const start = css.indexOf(`${selector} {`);
  const body = css.slice(start, css.indexOf("}", start));
  const pairs = [...body.matchAll(/--([\w-]+):\s*([^;]+);/g)];

  return Object.fromEntries(pairs.map(([, name, value]) => [name, value.trim()]));
}

// « #rgb », « #rrggbb » ou « rgba(r, g, b, a) » → [r, g, b, a]
function color(value) {
  if (value.startsWith("#")) {
    const digits = value.length === 4 ? [...value.slice(1)].map((c) => c + c).join("") : value.slice(1);
    return [0, 2, 4].map((i) => parseInt(digits.slice(i, i + 2), 16)).concat(1);
  }
  const [r, g, b, a = 1] = value.match(/[\d.]+/g).map(Number);

  return [r, g, b, a];
}

// couleur (avec alpha) posée sur un fond opaque ; alpha forcé pour color-mix(… p%, transparent)
const over = (top, under, alpha = top[3]) => under.map((c, i) => c + alpha * (top[i] - c));
const percent = (value) => parseFloat(value) / 100;

function luminance(rgb) {
  const [r, g, b] = rgb.map((c) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });

  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function ratio(a, b) {
  const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x);

  return (light + 0.05) / (dark + 0.05);
}

// toutes les combinaisons texte × surface d'un thème
function combinations(t) {
  const text = (name) => color(t[name]);
  const series = Object.keys(t).filter((name) => name.startsWith("series-"));
  const statuses = Object.keys(t).filter((name) => name.startsWith("status-"));
  const everyText = ["ink", "muted", ...statuses, ...series];

  // surfaces composées
  const mire = over(color(t["grid-line"]), over(color(t.sky), color(t.ground)));
  const panel = over(color(t["glass-bg"]), mire);
  const sheen = over(color(t["glass-sheen"].match(/rgba\([^)]+\)/)[0]), panel);
  const surfaces = {
    mire,
    barre: over(color(t["glass-deep"]), mire),
    panneau: panel,
    "panneau (reflet)": sheen,
    "bouton survolé": over(color(t["glass-control-hover"]), sheen),
  };
  const checks = [];
  for (const [surface, rgb] of Object.entries(surfaces))
    for (const name of everyText) checks.push([`${name} sur ${surface}`, text(name), rgb]);

  // jauges : haut du liquide, pire cas
  for (const fill of [...series, "status-critical"]) {
    const liquid = over(text(fill), sheen, percent(t["liquid-top"]));
    for (const name of ["ink", "muted", fill]) checks.push([`${name} sur jauge ${fill}`, text(name), liquid]);
  }

  // pastilles sélectionnées, bandeaux, libellés sur bandes remplies à 85 %
  for (const name of series) checks.push([`${name} sur pastille`, text(name), over(text(name), color(t.surface), 0.12)]);
  checks.push(["status-warning sur bandeau", text("status-warning"), over(text("status-warning"), mire, 0.1)]);
  checks.push(["status-critical sur bandeau", text("status-critical"), over(text("status-critical"), mire, 0.08)]);
  for (const fill of [...statuses.filter((name) => name !== "status-unknown"), ...series])
    checks.push([`band-label sur bande ${fill}`, text("band-label"), over(text(fill), panel, 0.85)]);

  // surfaces propres à Omphalos : pastilles d'état (15 %), blocs d'erreur (10 %), voiles muted / secondary (5 / 8 %), onglet actif, tuile de marque
  const veil = color(`rgba(${t.tint}, 1)`);
  for (const name of ["status-ok", "status-warning", "status-critical"])
    checks.push([`${name} sur pastille d'état`, text(name), over(text(name), panel, 0.15)]);
  checks.push(["status-critical sur bloc d'erreur", text("status-critical"), over(text("status-critical"), panel, 0.1)]);
  checks.push(["accent sur tuile de synthèse", text("accent"), over(text("accent"), panel, 0.1)]);
  checks.push(["muted sur pastille neutre (voile 8 %)", text("muted"), over(veil, panel, 0.08)]);
  checks.push(["muted sur pastille « non démarré » (voile 5 %)", text("muted"), over(veil, panel, 0.05)]);
  for (const name of ["ink", "status-ok"]) checks.push([`${name} sur onglet ou vue active`, text(name), color(t.surface)]);
  checks.push(["surface sur tuile de marque (accent)", color(t.surface), text("accent")]);

  return checks.map(([what, fg, bg]) => [ratio(fg, bg), what]);
}

const light = tokens(":root");
const themes = { clair: light, sombre: { ...light, ...tokens(':root[data-theme="dark"]') } };
let failed = false;
for (const [name, t] of Object.entries(themes)) {
  const results = combinations(t).sort((a, b) => a[0] - b[0]);
  const failures = results.filter(([value]) => value < MINIMUM);
  failed ||= failures.length > 0;

  // logging
  const worst = results[0];
  const log_content = `${name} : ${results.length} combinaisons, pire cas ${worst[0].toFixed(2)}:1 (${worst[1]})`;
  console.log(log_content);
  for (const [value, what] of failures) console.log(`  ÉCHEC ${value.toFixed(2)}:1 ${what}`);
}

process.exit(failed ? 1 : 0);
