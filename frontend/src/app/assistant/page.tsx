"use client";

import { Suspense } from "react";

import { AssistantWorkspace } from "@/components/assistant/assistant-workspace";
import { Skeleton } from "@/components/ui/skeleton";

export default function AssistantPage() {
  return (
    <Suspense
      fallback={
        <div className="space-y-5" aria-label="Loading assistant">
          <Skeleton className="h-8 w-56" />
          <Skeleton className="h-12 w-full" />
          <div className="grid gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
            <Skeleton className="h-96 w-full" />
            <Skeleton className="h-96 w-full" />
          </div>
        </div>
      }
    >
      <AssistantWorkspace />
    </Suspense>
  );
}
