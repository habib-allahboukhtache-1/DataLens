import {
  AlertTriangle,
  CheckCircle2,
  CircleDot,
  Clock3,
  Cpu,
  Loader2,
  XCircle,
  Zap,
} from "lucide-react";

import type { TaskType } from "@/lib/api/ml";
import { TASK_META, statusMeta, type StatusTone } from "@/lib/ml";
import { cn } from "@/lib/utils";

const TONE_CLASSES: Record<StatusTone, string> = {
  neutral: "border-border bg-muted text-muted-foreground",
  info: "border-primary/20 bg-accent-soft text-primary",
  success: "border-success/20 bg-success/10 text-success",
  warning: "border-warning/20 bg-warning/10 text-warning",
  error: "border-error/20 bg-error/10 text-error",
};

function StatusIcon({ status, tone }: { status: string; tone: StatusTone }) {
  if (status === "running") {
    return <Loader2 className="size-3 animate-spin" aria-hidden />;
  }
  if (status === "queued") return <Clock3 className="size-3" aria-hidden />;
  if (status === "completed" || status === "succeeded") {
    return <CheckCircle2 className="size-3" aria-hidden />;
  }
  if (status === "completed_with_errors") {
    return <AlertTriangle className="size-3" aria-hidden />;
  }
  if (status === "failed") return <XCircle className="size-3" aria-hidden />;
  if (tone === "info") return <Loader2 className="size-3 animate-spin" aria-hidden />;
  return <CircleDot className="size-3" aria-hidden />;
}

/** Compact status pill for experiments and model slots. */
export function StatusBadge({
  status,
  label,
  className,
}: {
  status: string;
  label?: string;
  className?: string;
}) {
  const meta = statusMeta(status);
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium leading-tight",
        TONE_CLASSES[meta.tone],
        className,
      )}
    >
      <StatusIcon status={status} tone={meta.tone} />
      {label ?? meta.label}
    </span>
  );
}

/** Backend that actually executed a model ("CPU" or "GPU"), once known. */
export function ComputeBadge({
  backend,
  className,
}: {
  backend: string | null | undefined;
  className?: string;
}) {
  if (!backend) return null;
  const gpu = backend === "gpu";
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center gap-1 rounded-sm border px-1.5 py-0.5 text-[10px] font-medium leading-tight",
        gpu
          ? "border-primary/20 bg-accent-soft text-primary"
          : "border-border bg-muted text-muted-foreground",
        className,
      )}
      title={gpu ? "Trained on the GPU (CUDA)" : "Trained on the CPU"}
    >
      {gpu ? <Zap className="size-3" aria-hidden /> : <Cpu className="size-3" aria-hidden />}
      {gpu ? "GPU" : "CPU"}
    </span>
  );
}

export function TaskBadge({
  taskType,
  className,
}: {
  taskType: TaskType;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center rounded-sm px-1.5 py-0.5 text-[11px] font-medium leading-tight",
        taskType === "classification"
          ? "bg-accent-soft text-primary"
          : "bg-success/10 text-success",
        className,
      )}
    >
      {TASK_META[taskType].label}
    </span>
  );
}
