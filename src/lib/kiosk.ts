export const kioskViews = [
  "live",
  "resources",
  "logs",
  "health",
] as const;

export type KioskView = (typeof kioskViews)[number];

function isKioskView(value: unknown): value is KioskView {
  return kioskViews.includes(value as KioskView);
}

async function readView(response: Response): Promise<KioskView> {
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }

  const payload: unknown = await response.json();
  const view =
    typeof payload === "object" && payload !== null && "view" in payload
      ? payload.view
      : null;
  if (!isKioskView(view)) {
    throw new Error("Réponse kiosk invalide");
  }

  return view;
}

export async function fetchKioskView(): Promise<KioskView> {
  const response = await fetch("/api/kiosk");

  return readView(response);
}

export async function switchKioskView(view: KioskView): Promise<{
  active: KioskView | null;
  error: string | null;
}> {
  const response = await fetch("/api/kiosk", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ view }),
  });

  if (response.ok) {
    return { active: await readView(response), error: null };
  }

  const payload: unknown = await response.json().catch(() => null);
  const observed =
    typeof payload === "object" && payload !== null && "view" in payload
      ? payload.view
      : null;
  const active = await fetchKioskView().catch(() =>
    isKioskView(observed) ? observed : null,
  );
  if (response.status === 504 && active === view) {
    return { active, error: null };
  }

  const error = response.status === 504
    ? "Bascule en attente de confirmation"
    : "Échec de la bascule";
  return { active, error };
}
