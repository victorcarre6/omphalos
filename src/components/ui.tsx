import cn from "classnames";
import type { ButtonHTMLAttributes, ReactNode } from "react";

type BadgeStatus = "healthy" | "degraded" | "down" | "stopped" | "unknown";

const badgeContent: Record<BadgeStatus, { label: string; classes: string }> = {
  healthy: {
    label: "En ligne",
    classes: "bg-success/15 text-success",
  },
  degraded: {
    label: "Dégradé",
    classes: "bg-warning/15 text-warning",
  },
  down: {
    label: "Hors ligne",
    classes: "bg-error/15 text-error",
  },
  stopped: {
    label: "Non démarré",
    classes: "bg-muted text-muted-foreground",
  },
  unknown: {
    label: "Inconnu",
    classes: "bg-secondary text-muted-foreground",
  },
};

interface CardProps {
  children: ReactNode;
  className?: string;
}

export function Card({ children, className }: CardProps) {
  return (
    <div
      className={cn(
        "card p-0",
        className,
      )}
    >
      {children}
    </div>
  );
}

export function Badge({ status }: { status: BadgeStatus }) {
  const content = badgeContent[status];

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold",
        content.classes,
      )}
    >
      <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />
      {content.label}
    </span>
  );
}

export function Button({
  className,
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      className={cn(
        "glass-button inline-flex h-9 items-center gap-2 px-3 text-sm font-medium",
        className,
      )}
      {...props}
    >
      {children}
    </button>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="panel border-dashed p-8 text-center text-sm text-muted-foreground">
      {children}
    </div>
  );
}
