"use client";

import {
  BarChart3,
  Bot,
  Database,
  FlaskConical,
  Gauge,
  LayoutDashboard,
  Settings,
  Table2,
  Wand2,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

interface NavItem {
  label: string;
  href?: string;
  icon: React.ComponentType<{ className?: string }>;
  /** Future modules are shown disabled with a "Soon" badge — no fake pages. */
  planned?: boolean;
}

const WORKSPACE: NavItem[] = [
  { label: "Overview", href: "/", icon: LayoutDashboard },
  { label: "Datasets", href: "/datasets", icon: Table2 },
  { label: "Analysis", href: "/analysis", icon: BarChart3 },
  { label: "Cleaning", href: "/cleaning", icon: Wand2 },
  { label: "ML Lab", href: "/ml", icon: FlaskConical },
  { label: "AI Assistant", href: "/assistant", icon: Bot },
  { label: "Benchmarks", href: "/benchmarks", icon: Gauge },
];

const PREFERENCES: NavItem[] = [{ label: "Settings", href: "/settings", icon: Settings }];

function isActive(pathname: string, href?: string): boolean {
  if (!href) return false;
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

function NavRow({ item, pathname }: { item: NavItem; pathname: string }) {
  const Icon = item.icon;
  const active = isActive(pathname, item.href);

  if (item.planned || !item.href) {
    return (
      <span
        aria-disabled="true"
        title="Planned — not yet available"
        className="flex cursor-not-allowed items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm text-slate-400"
      >
        <Icon className="size-4 shrink-0" />
        <span className="flex-1">{item.label}</span>
        <Badge variant="outline" className="border-slate-700 bg-transparent text-slate-400">
          Soon
        </Badge>
      </span>
    );
  }

  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm transition-colors",
        active
          ? "bg-white/10 font-medium text-sidebar-active"
          : "text-sidebar-foreground hover:bg-white/5 hover:text-sidebar-active",
      )}
    >
      <Icon className="size-4 shrink-0" />
      <span className="flex-1">{item.label}</span>
    </Link>
  );
}

export function Sidebar() {
  const pathname = usePathname();

  return (
    <div className="flex h-full w-[248px] flex-col bg-sidebar">
      <div className="flex items-center gap-2.5 px-5 pb-6 pt-5">
        <span className="flex size-8 items-center justify-center rounded-md bg-primary">
          <Database className="size-4 text-primary-foreground" aria-hidden />
        </span>
        <span className="leading-tight">
          <span className="block text-sm font-semibold tracking-tight text-white">
            DataWorkbench
          </span>
          <span className="block text-[11px] text-slate-400">Data science workspace</span>
        </span>
      </div>

      <nav aria-label="Primary" className="flex-1 space-y-6 overflow-y-auto px-3">
        <div>
          <p className="px-2.5 pb-2 text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Workspace
          </p>
          <ul className="space-y-0.5">
            {WORKSPACE.map((item) => (
              <li key={item.label}>
                <NavRow item={item} pathname={pathname} />
              </li>
            ))}
          </ul>
        </div>

        <div>
          <p className="px-2.5 pb-2 text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Preferences
          </p>
          <ul className="space-y-0.5">
            {PREFERENCES.map((item) => (
              <li key={item.label}>
                <NavRow item={item} pathname={pathname} />
              </li>
            ))}
          </ul>
        </div>
      </nav>

      <div className="px-5 py-4 text-[11px] leading-relaxed text-slate-400">
        CSV ingestion, profiling, cleaning, ML Lab, GPU acceleration, benchmarks &amp; the AI Assistant are live.
      </div>
    </div>
  );
}
