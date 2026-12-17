"use client";

import { X } from "lucide-react";
import { usePathname } from "next/navigation";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { Sidebar } from "./sidebar";
import { Topbar } from "./topbar";

/**
 * Persistent application shell: fixed sidebar on desktop, slide-over
 * navigation on mobile, compact topbar with breadcrumbs.
 */
export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [mobileNavOpen, setMobileNavOpen] = React.useState(false);

  // Close the mobile drawer whenever the route changes (e.g. after tapping a link).
  React.useEffect(() => {
    setMobileNavOpen(false);
  }, [pathname]);

  React.useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMobileNavOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  return (
    <div className="flex min-h-screen">
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-[248px] lg:block">
        <Sidebar />
      </aside>

      {/* Mobile slide-over */}
      <div
        inert={!mobileNavOpen}
        className={cn(
          "fixed inset-0 z-50 bg-foreground/40 transition-opacity lg:hidden",
          mobileNavOpen ? "opacity-100" : "pointer-events-none opacity-0",
        )}
        onClick={() => setMobileNavOpen(false)}
      >
        <div
          role="dialog"
          aria-label="Navigation menu"
          className={cn(
            "relative h-full w-[248px] transition-transform",
            mobileNavOpen ? "translate-x-0" : "-translate-x-full",
          )}
          onClick={(event) => event.stopPropagation()}
        >
          <Sidebar />
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="absolute right-2 top-3 text-slate-300 hover:bg-white/10 hover:text-white"
            onClick={() => setMobileNavOpen(false)}
            aria-label="Close navigation menu"
          >
            <X />
          </Button>
        </div>
      </div>

      <div className="flex min-w-0 flex-1 flex-col lg:pl-[248px]">
        <Topbar onMenuClick={() => setMobileNavOpen(true)} />
        <main className="mx-auto w-full max-w-[1200px] flex-1 px-4 py-6 sm:px-6 sm:py-8">
          {children}
        </main>
      </div>
    </div>
  );
}
