"use client";

import { ChevronRight, LogOut, Menu, Upload, UserRound } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { Button } from "@/components/ui/button";
import { useAuthStatus, useLogout } from "@/lib/hooks/use-auth";
import { useHealth } from "@/lib/hooks/use-datasets";
import { cn } from "@/lib/utils";

function useBreadcrumbs(pathname: string): { label: string; href?: string }[] {
  if (pathname === "/") return [{ label: "Overview" }];
  if (pathname === "/datasets") return [{ label: "Datasets", href: "/datasets" }];
  if (pathname === "/datasets/new")
    return [
      { label: "Datasets", href: "/datasets" },
      { label: "Upload" },
    ];
  if (pathname === "/analysis") return [{ label: "Analysis" }];
  if (pathname === "/cleaning") return [{ label: "Cleaning" }];
  if (pathname === "/ml") return [{ label: "ML Lab" }];
  if (pathname === "/ml/new")
    return [{ label: "ML Lab", href: "/ml" }, { label: "New experiment" }];
  if (pathname.startsWith("/ml/experiments/"))
    return [{ label: "ML Lab", href: "/ml" }, { label: "Experiment" }];
  if (pathname === "/assistant") return [{ label: "AI Assistant" }];
  if (pathname === "/benchmarks") return [{ label: "Benchmarks" }];
  if (pathname === "/settings") return [{ label: "Settings" }];
  if (pathname.startsWith("/datasets/") && pathname.endsWith("/cleaning"))
    return [
      { label: "Datasets", href: "/datasets" },
      { label: "Cleaning" },
    ];
  if (pathname.startsWith("/datasets/") && pathname.endsWith("/analysis"))
    return [
      { label: "Datasets", href: "/datasets" },
      { label: "Analysis" },
    ];
  if (pathname.startsWith("/datasets/"))
    return [
      { label: "Datasets", href: "/datasets" },
      { label: "Dataset detail" },
    ];
  return [{ label: "DataWorkbench" }];
}

function ApiStatus() {
  const { status } = useHealth();
  const online = status === "success";
  const checking = status === "pending";

  return (
    <span
      className="hidden items-center gap-1.5 text-xs text-muted-foreground sm:inline-flex"
      title={online ? "Backend API is reachable" : "Backend API unreachable"}
    >
      <span
        aria-hidden
        className={cn(
          "size-2 rounded-full",
          online && "bg-success",
          checking && "bg-warning",
          status === "error" && "bg-error",
        )}
      />
      {online ? "API online" : checking ? "Checking API…" : "API offline"}
    </span>
  );
}

function AccountMenu() {
  const statusQuery = useAuthStatus();
  const logout = useLogout();
  const status = statusQuery.data;
  if (!status?.auth_required || !status.authenticated) return null;
  return (
    <div className="flex items-center gap-1.5">
      <span className="hidden items-center gap-1.5 text-xs text-muted-foreground sm:inline-flex">
        <UserRound className="size-3.5" aria-hidden />
        {status.username}
      </span>
      <Button
        type="button"
        variant="ghost"
        size="sm"
        onClick={() => logout.mutate()}
        disabled={logout.isPending}
        aria-label="Sign out"
      >
        <LogOut aria-hidden />
        <span className="hidden sm:inline">Sign out</span>
      </Button>
    </div>
  );
}

export function Topbar({ onMenuClick }: { onMenuClick: () => void }) {
  const pathname = usePathname();
  const crumbs = useBreadcrumbs(pathname);

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-border bg-surface px-4 sm:px-6">
      <Button
        type="button"
        variant="ghost"
        size="icon"
        className="lg:hidden"
        onClick={onMenuClick}
        aria-label="Open navigation menu"
      >
        <Menu />
      </Button>

      <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1 text-sm">
        {crumbs.map((crumb, index) => {
          const isLast = index === crumbs.length - 1;
          return (
            <span key={`${crumb.label}-${index}`} className="flex items-center gap-1">
              {index > 0 && (
                <ChevronRight className="size-3.5 shrink-0 text-muted-foreground" aria-hidden />
              )}
              {crumb.href && !isLast ? (
                <Link href={crumb.href} className="text-muted-foreground hover:text-foreground">
                  {crumb.label}
                </Link>
              ) : (
                <span className={cn(isLast ? "font-medium text-foreground" : "text-muted-foreground")}>
                  {crumb.label}
                </span>
              )}
            </span>
          );
        })}
      </nav>

      <div className="ml-auto flex items-center gap-3">
        <ApiStatus />
        <AccountMenu />
        {pathname !== "/datasets/new" ? (
          <Button asChild size="sm">
            <Link href="/datasets/new">
              <Upload aria-hidden />
              Upload CSV
            </Link>
          </Button>
        ) : null}
      </div>
    </header>
  );
}
