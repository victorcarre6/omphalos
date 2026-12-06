import type { Config } from "tailwindcss";

// les noms de couleurs Tailwind du projet restent ; leurs valeurs viennent des jetons « verre et mire »
const num = (opacityValue?: string) => {
  const value = Number(opacityValue);
  return Number.isNaN(value) ? 1 : value;
};

// jeton opaque ; un modificateur /15 devient un color-mix transparent
const token =
  (name: string) =>
  ({ opacityValue }: { opacityValue?: string }) =>
    num(opacityValue) === 1
      ? `var(${name})`
      : `color-mix(in srgb, var(${name}) ${num(opacityValue) * 100}%, transparent)`;

// voile d'encre (clair) ou de blanc (sombre), à une opacité de base
const veil =
  (base: number) =>
  ({ opacityValue }: { opacityValue?: string }) =>
    `rgb(var(--tint) / ${base * num(opacityValue)})`;

const colors = {
  background: token("--glass-bg"),
  foreground: token("--ink"),
  muted: veil(0.05),
  "muted-foreground": token("--muted"),
  secondary: veil(0.08),
  "secondary-foreground": token("--muted"),
  accent: veil(0.12),
  border: token("--border"),
  brand: token("--accent"),
  "brand-foreground": token("--surface"),
  success: token("--status-ok"),
  error: token("--status-critical"),
  warning: token("--status-warning"),
};

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: ["selector", '[data-theme="dark"]'],
  theme: {
    extend: {
      colors,
      fontFamily: { sans: ['"IBM Plex Sans"', "system-ui", "sans-serif"] },
    },
  },
  plugins: [],
} satisfies Config;
