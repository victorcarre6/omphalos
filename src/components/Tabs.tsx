import * as RadixTabs from "@radix-ui/react-tabs";
import type { ReactNode } from "react";

interface TabItem<T extends string> {
  value: T;
  label: string;
  icon: ReactNode;
}

interface TabsProps<T extends string> {
  items: TabItem<T>[];
  value: T;
  onChange: (value: T) => void;
}

export function Tabs<T extends string>({
  items,
  value,
  onChange,
}: TabsProps<T>) {
  return (
    <RadixTabs.Root
      value={value}
      onValueChange={(nextValue) => onChange(nextValue as T)}
    >
      <RadixTabs.List
        aria-label="Navigation principale"
        className="glass-group flex gap-1 overflow-x-auto p-1"
      >
        {items.map((item) => (
          <RadixTabs.Trigger
            key={item.value}
            value={item.value}
            className="segment flex h-8 shrink-0 items-center gap-2 px-3 text-sm font-medium transition"
          >
            {item.icon}
            {item.label}
          </RadixTabs.Trigger>
        ))}
      </RadixTabs.List>
    </RadixTabs.Root>
  );
}
