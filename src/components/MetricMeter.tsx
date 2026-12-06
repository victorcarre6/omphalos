interface MetricMeterProps {
  label: string;
  value: number;
  detail: string;
}

function meterTone(value: number): string {
  if (value >= 90) {
    return "bg-error";
  }
  if (value >= 75) {
    return "bg-warning";
  }
  return "bg-brand";
}

export function MetricMeter({ label, value, detail }: MetricMeterProps) {
  const normalizedValue = Math.max(0, Math.min(100, value));

  return (
    <div>
      <div className="mb-2 flex justify-between gap-3 text-sm">
        <span>{label}</span>
        <span className="text-right text-muted-foreground">{detail}</span>
      </div>
      <div
        className="h-2 overflow-hidden rounded-full bg-accent"
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(normalizedValue)}
      >
        <div
          className={`h-full rounded-full ${meterTone(normalizedValue)}`}
          style={{ width: `${normalizedValue}%` }}
        />
      </div>
    </div>
  );
}
