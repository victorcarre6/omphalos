import { ExternalLink, Server } from "lucide-react";
import { useEffect, useState } from "react";

import { faviconFor, type Check, type Service } from "../lib/api";
import { Badge, Card } from "./ui";

export function ServiceIcon({ service }: { service: Service }) {
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [service.favicon_url, service.url]);

  return (
    <div className="flex size-12 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-border bg-muted">
      {failed ? (
        <Server className="size-6 text-muted-foreground" />
      ) : (
        <img
          src={faviconFor(service)}
          alt=""
          className="size-7 object-contain"
          onError={() => setFailed(true)}
        />
      )}
    </div>
  );
}

interface ServiceCardProps {
  service: Service;
  check?: Check;
}

export function ServiceCard({ service, check }: ServiceCardProps) {
  return (
    <a
      href={service.url}
      className="group block rounded-[14px] focus:outline-none"
    >
      <Card className="h-full p-5 transition group-hover:border-brand">
        <div className="flex items-start justify-between gap-3">
          <ServiceIcon service={service} />
          <Badge status={check?.status ?? "unknown"} />
        </div>

        <div className="mt-5 flex items-center gap-2">
          <h3 className="text-base font-semibold">{service.name}</h3>
          <ExternalLink className="size-3.5 text-muted-foreground opacity-0 transition group-hover:opacity-100" />
        </div>

        <p className="mt-1 min-h-10 text-sm leading-5 text-muted-foreground">
          {service.role}
        </p>

        <div className="mt-4 flex items-center justify-between text-xs text-muted-foreground">
          <span>{service.category}</span>
          <span>{check ? `${check.latency_ms} ms` : "En attente"}</span>
        </div>
      </Card>
    </a>
  );
}
