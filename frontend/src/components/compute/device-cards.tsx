"use client";

import { Cpu, Gauge, HardDrive, MonitorCheck, Zap } from "lucide-react";

import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import type { ComputeCapabilities, ComputeSettings } from "@/lib/api/compute";
import { formatBytes } from "@/lib/compute";
import { formatInt } from "@/lib/utils";

function DeviceCard({
  icon: Icon,
  label,
  value,
  sub,
  tone = "default",
}: {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  value: string;
  sub?: string;
  tone?: "default" | "success" | "muted";
}) {
  return (
    <Card>
      <CardContent className="flex items-start gap-3 p-4">
        <span
          className={
            tone === "success"
              ? "flex size-8 shrink-0 items-center justify-center rounded-md bg-success/10"
              : tone === "muted"
                ? "flex size-8 shrink-0 items-center justify-center rounded-md bg-muted"
                : "flex size-8 shrink-0 items-center justify-center rounded-md bg-accent-soft"
          }
        >
          <Icon
            className={
              tone === "success"
                ? "size-4 text-success"
                : tone === "muted"
                  ? "size-4 text-muted-foreground"
                  : "size-4 text-primary"
            }
            aria-hidden
          />
        </span>
        <span className="min-w-0">
          <span className="block text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
            {label}
          </span>
          <span className="mt-0.5 block truncate text-sm font-semibold text-foreground" title={value}>
            {value}
          </span>
          {sub ? <span className="block text-xs text-muted-foreground">{sub}</span> : null}
        </span>
      </CardContent>
    </Card>
  );
}

export function DeviceCards({
  capabilities,
  settings,
  loading,
  error,
}: {
  capabilities: ComputeCapabilities | undefined;
  settings: ComputeSettings | undefined;
  loading: boolean;
  error: string | null;
}) {
  if (loading) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-label="Loading devices">
        <Skeleton className="h-[86px] w-full" />
        <Skeleton className="h-[86px] w-full" />
        <Skeleton className="h-[86px] w-full" />
        <Skeleton className="h-[86px] w-full" />
      </div>
    );
  }
  if (error) {
    return (
      <div role="alert" className="rounded-md border border-error/30 bg-error/5 px-4 py-3 text-sm text-error">
        {error}
      </div>
    );
  }
  const cpu = capabilities?.cpu;
  const gpu = capabilities?.gpu;
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <DeviceCard
        icon={Cpu}
        label="CPU"
        value={cpu?.name ?? "Unknown"}
        sub={
          cpu
            ? `${cpu.physical_cores ?? "?"} cores · ${formatInt(cpu.logical_cores ?? 0)} threads · ${cpu.architecture}`
            : undefined
        }
      />
      <DeviceCard
        icon={HardDrive}
        label="System memory"
        value={formatBytes(cpu?.total_memory_bytes)}
        sub="Shared by all CPU workloads"
        tone="muted"
      />
      <DeviceCard
        icon={Zap}
        label="GPU"
        value={gpu?.available && gpu.name ? gpu.name : "No NVIDIA GPU detected"}
        sub={
          gpu?.available
            ? `${formatBytes(gpu.memory_total_bytes)} VRAM · ${formatBytes(gpu.memory_free_bytes)} free · driver ${gpu.driver_version ?? "?"}`
            : (gpu?.detail ?? "The application runs fully on CPU.")
        }
        tone={gpu?.available ? "success" : "muted"}
      />
      <DeviceCard
        icon={settings?.effective_backend === "gpu" ? MonitorCheck : Gauge}
        label="Active backend"
        value={
          settings
            ? settings.effective_backend === "gpu"
              ? "GPU (CUDA)"
              : "CPU"
            : "CPU"
        }
        sub={
          settings
            ? `Requested: ${settings.compute_backend} · from ${settings.source}`
            : "CPU is always available"
        }
        tone={settings?.effective_backend === "gpu" ? "success" : "default"}
      />
    </div>
  );
}
