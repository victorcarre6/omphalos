import type { ReactNode } from "react";

interface SystemInfoRowProps {
  label: string;
  value: ReactNode;
}

export function SystemInfoRow({ label, value }: SystemInfoRowProps) {
  return (
    <div className="flex gap-3">
      <span className="w-16 shrink-0 text-muted-foreground">{label}</span>
      <span className="min-w-0 break-words text-right sm:text-left">
        {value || "—"}
      </span>
    </div>
  );
}

export function SystemInfo({ children }: { children: ReactNode }) {
  return (
    <div className="space-y-2 rounded-xl border border-border bg-muted p-3 text-xs">
      {children}
    </div>
  );
}
