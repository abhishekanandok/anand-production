"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense } from "react";
import {
  Clapperboard,
  Film,
  FolderKanban,
  LayoutDashboard,
  Layers,
  Mic,
  Plus,
  Settings,
  Users,
} from "lucide-react";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  badge?: string;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/projects", label: "Projects", icon: FolderKanban },
  { href: "/characters", label: "Characters", icon: Users, badge: "P3" },
  { href: "/voices", label: "Voice Library", icon: Mic, badge: "P3" },
  { href: "/assets", label: "Asset Library", icon: Film, badge: "P5" },
  { href: "/templates", label: "3D Templates", icon: Layers, badge: "P6" },
  { href: "/settings", label: "Settings", icon: Settings },
];

function SidebarNavLinks() {
  const pathname = usePathname();

  return (
    <nav className="flex-1 px-3 space-y-1">
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        const active =
          item.href === "/"
            ? pathname === "/"
            : pathname === item.href || pathname.startsWith(`${item.href}/`);
        return (
          <Link
            key={item.href}
            href={item.href}
            className={`flex items-center justify-between rounded-lg px-3 py-2.5 text-sm transition ${
              active
                ? "bg-slate-800/90 text-white font-medium border border-slate-700/70"
                : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/40"
            }`}
          >
            <span className="flex items-center gap-3">
              <Icon className="h-4 w-4 shrink-0" />
              {item.label}
            </span>
            {item.badge ? (
              <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-medium text-slate-400 border border-slate-700/70">
                {item.badge}
              </span>
            ) : null}
          </Link>
        );
      })}
    </nav>
  );
}

export function StudioShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-[#07090f] text-slate-100 flex">
      {/* Sidebar */}
      <aside className="w-64 shrink-0 border-r border-slate-800/80 bg-[#0b0f19] flex flex-col">
        <div className="h-16 px-5 border-b border-slate-800/80 flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-gradient-to-br from-indigo-500 to-cyan-500 flex items-center justify-center shadow-lg shadow-indigo-500/20">
            <Clapperboard className="h-5 w-5 text-white" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-white">
              AI Creator Studio
            </div>
            <div className="text-[11px] text-slate-400">Personal Production Suite</div>
          </div>
        </div>

        <div className="p-4">
          <Link
            href="/projects/new"
            className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3.5 py-2.5 text-sm font-medium text-white transition shadow-md shadow-indigo-600/25"
          >
            <Plus className="h-4 w-4" />
            New Project
          </Link>
        </div>

        <Suspense fallback={<div className="flex-1 px-3" />}>
          <SidebarNavLinks />
        </Suspense>

        <div className="p-4 border-t border-slate-800/80 text-xs text-slate-500">
          <div className="font-medium text-slate-400">Phase 1 Foundation</div>
          <div className="mt-0.5">Cloud MongoDB · Multi-Provider</div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 min-w-0 overflow-y-auto">
        <div className="max-w-7xl mx-auto px-6 py-8">{children}</div>
      </main>
    </div>
  );
}
