"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { MlWizard } from "@/components/ml/wizard/ml-wizard";
import { Skeleton } from "@/components/ui/skeleton";

function WizardWithSearchParams() {
  const searchParams = useSearchParams();
  const datasetId = searchParams.get("dataset") ?? "";
  return <MlWizard initialDatasetId={datasetId} />;
}

export default function NewMlExperimentPage() {
  return (
    <Suspense
      fallback={
        <div className="space-y-5" aria-label="Loading ML wizard">
          <Skeleton className="h-8 w-64" />
          <Skeleton className="h-14 w-full" />
          <Skeleton className="h-72 w-full" />
        </div>
      }
    >
      <WizardWithSearchParams />
    </Suspense>
  );
}
