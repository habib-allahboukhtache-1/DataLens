"use client";

import * as React from "react";

import { ErrorState } from "@/components/feedback/states";
import { Skeleton } from "@/components/ui/skeleton";
import { useProfile } from "@/lib/hooks/use-profiling";
import { cn } from "@/lib/utils";

import { ColumnsPanel } from "./columns-panel";
import { CorrelationsPanel } from "./correlations-panel";
import { DistributionsPanel } from "./distributions-panel";
import { OverviewPanel } from "./overview-panel";
import { QualityPanel } from "./quality-panel";

const TABS = [
  { id: "overview", label: "Overview" },
  { id: "columns", label: "Columns" },
  { id: "quality", label: "Quality" },
  { id: "distributions", label: "Distributions" },
  { id: "correlations", label: "Correlations" },
] as const;

type TabId = (typeof TABS)[number]["id"];

export function AnalysisWorkspace({ datasetId }: { datasetId: string }) {
  const [active, setActive] = React.useState<TabId>("overview");
  const tabRefs = React.useRef<(HTMLButtonElement | null)[]>([]);
  const profileQuery = useProfile(datasetId);

  const onTabKeyDown = (event: React.KeyboardEvent, index: number) => {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    event.preventDefault();
    const delta = event.key === "ArrowRight" ? 1 : -1;
    const next = (index + delta + TABS.length) % TABS.length;
    setActive(TABS[next].id);
    tabRefs.current[next]?.focus();
  };

  const renderPanel = () => {
    if (active === "quality") return <QualityPanel datasetId={datasetId} />;
    if (active === "correlations") return <CorrelationsPanel datasetId={datasetId} />;

    // The remaining tabs share the profile payload.
    if (profileQuery.isPending) {
      return (
        <div className="space-y-4" aria-label="Loading profile">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Skeleton className="h-[76px] w-full" />
            <Skeleton className="h-[76px] w-full" />
            <Skeleton className="h-[76px] w-full" />
            <Skeleton className="h-[76px] w-full" />
          </div>
          <Skeleton className="h-64 w-full" />
        </div>
      );
    }
    if (profileQuery.isError) {
      return (
        <ErrorState
          title="Could not profile this dataset"
          message={
            profileQuery.error instanceof Error ? profileQuery.error.message : undefined
          }
          onRetry={() => void profileQuery.refetch()}
        />
      );
    }
    const profile = profileQuery.data;
    if (active === "columns") return <ColumnsPanel profile={profile} />;
    if (active === "distributions")
      return <DistributionsPanel datasetId={datasetId} columns={profile.columns} />;
    return <OverviewPanel profile={profile} />;
  };

  return (
    <div>
      <div
        role="tablist"
        aria-label="Analysis sections"
        className="mb-5 flex gap-1 overflow-x-auto border-b border-border"
      >
        {TABS.map((tab, index) => {
          const selected = active === tab.id;
          return (
            <button
              key={tab.id}
              ref={(element) => {
                tabRefs.current[index] = element;
              }}
              role="tab"
              type="button"
              id={`tab-${tab.id}`}
              aria-selected={selected}
              aria-controls={`panel-${tab.id}`}
              tabIndex={selected ? 0 : -1}
              onClick={() => setActive(tab.id)}
              onKeyDown={(event) => onTabKeyDown(event, index)}
              className={cn(
                "-mb-px whitespace-nowrap border-b-2 px-3.5 py-2 text-sm transition-colors",
                selected
                  ? "border-primary font-medium text-foreground"
                  : "border-transparent text-muted-foreground hover:border-border hover:text-foreground",
              )}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      <div
        role="tabpanel"
        id={`panel-${active}`}
        aria-labelledby={`tab-${active}`}
        tabIndex={0}
        className="focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2"
      >
        {renderPanel()}
      </div>
    </div>
  );
}
