export function formatBytes(bytes: number): string {
  if (bytes <= 0) {
    return "—";
  }

  const units = ["o", "Kio", "Mio", "Gio", "Tio"];
  const unitIndex = Math.min(
    Math.floor(Math.log(bytes) / Math.log(1024)),
    units.length - 1,
  );
  const value = bytes / 1024 ** unitIndex;

  return `${new Intl.NumberFormat("fr-FR", {
    maximumFractionDigits: 1,
  }).format(value)} ${units[unitIndex]}`;
}

export function formatUptime(seconds: number): string {
  const days = Math.floor(seconds / 86_400);
  const hours = Math.floor((seconds % 86_400) / 3_600);

  return days > 0 ? `${days} j ${hours} h` : `${hours} h`;
}

export function usagePercent(used: number, total: number): number {
  if (total <= 0) {
    return 0;
  }

  return Math.min(100, Math.round((used / total) * 100));
}
