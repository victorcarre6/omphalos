import { RefreshCw } from "lucide-react";

import { KioskControls } from "./KioskControls";
import { Button } from "./ui";

interface DashboardHeaderProps {
  loading: boolean;
  onRefresh: () => void;
}

export function DashboardHeader({ loading, onRefresh }: DashboardHeaderProps) {
  return (
    <header className="app-header sticky top-0 z-20 border-b border-border">
      <div className="mx-auto flex w-full max-w-7xl items-center justify-between px-6 py-4">
        <div className="flex items-center gap-2">
          <img className="size-8" src="/favicon.svg" alt="" />
          <div>
            <p className="font-semibold leading-none">Omphalos</p>
            <p className="mt-1 text-[11px] text-muted-foreground">
              Network Homepage
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <KioskControls />
          <Button onClick={onRefresh} disabled={loading}>
            <RefreshCw className={`size-4 ${loading ? "animate-spin" : ""}`} />
            <span className="hidden sm:inline">Actualiser</span>
          </Button>
        </div>
      </div>
    </header>
  );
}
