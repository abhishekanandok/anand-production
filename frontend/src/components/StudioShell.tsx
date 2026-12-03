"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useState } from "react";
import {
  Clapperboard,
  Film,
  FolderKanban,
  LayoutDashboard,
  Layers,
  Mic,
  Moon,
  Plus,
  Settings,
  Sparkles,
  Sun,
  Users,
  Wand2,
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
  { href: "/references", label: "Reference Studio", icon: Clapperboard },
  { href: "/director", label: "AI Director", icon: Wand2 },
  { href: "/characters", label: "Characters", icon: Users },
  { href: "/voices", label: "Voice Library", icon: Mic },
  { href: "/assets", label: "Asset Library", icon: Film },
  { href: "/templates", label: "3D Templates", icon: Layers },
  { href: "/settings", label: "Settings", icon: Settings },
];

function SidebarNavLinks() {
  const pathname = usePathname();

  return (
    <nav className="flex-1 px-3 space-y-1.5">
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
            className={`flex items-center justify-between rounded-xl px-3.5 py-2.5 text-sm transition-all duration-200 ${
              active
                ? "bg-primary/15 text-foreground dark:text-white font-semibold border border-primary/35 shadow-[0_6px_20px_-6px_hsl(var(--primary)/0.45)]"
                : "text-muted-foreground hover:text-foreground hover:bg-white/50 dark:hover:bg-white/5 border border-transparent"
            }`}
          >
            <span className="flex items-center gap-3">
              <Icon
                className={`h-4 w-4 shrink-0 ${active ? "text-primary" : ""}`}
              />
              {item.label}
            </span>
            {item.badge ? (
              <span className="rounded-full bg-white/70 dark:bg-white/10 px-2 py-0.5 text-[10px] font-medium text-muted-foreground border border-white/50 dark:border-white/10">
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
  const [isDark, setIsDark] = useState(true);

  const toggleTheme = () => {
    if (typeof document === "undefined") return;
    const next = !isDark;
    document.documentElement.classList.toggle("dark", next);
    setIsDark(next);
  };

  return (
    <div className="relative min-h-screen bg-background text-foreground flex overflow-x-hidden bg-grid-small-black/[0.02] dark:bg-grid-small-white/[0.02]">
      {/* Ambient Apple Glass depth backdrop */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 overflow-hidden"
      >
        <div className="absolute -top-32 -left-24 h-96 w-96 rounded-full bg-primary/15 blur-3xl" />
        <div className="absolute top-1/4 right-[-8rem] h-[28rem] w-[28rem] rounded-full bg-indigo-500/15 blur-3xl" />
        <div className="absolute -bottom-32 left-1/3 h-80 w-80 rounded-full bg-cyan-500/10 blur-3xl" />
      </div>

      {/* Floating Apple Glass Sidebar */}
      <aside className="relative z-10 w-68 shrink-0 p-3 hidden md:flex">
        <div className="glass-surface w-full flex flex-col overflow-hidden">
          <div className="px-5 py-4 border-b border-black/5 dark:border-white/10 flex items-center gap-3">
            <div className="h-10 w-10 rounded-2xl bg-gradient-to-br from-primary to-amber-500 flex items-center justify-center shadow-lg shadow-primary/30">
              <Clapperboard className="h-5 w-5 text-white" />
            </div>
            <div>
              <div className="font-bricolage text-sm font-bold tracking-tight text-foreground">
                AI Creator Studio
              </div>
              <div className="text-[11px] text-muted-foreground flex items-center gap-1">
                <Sparkles className="h-3 w-3 text-primary" />
                Gemini Production Suite
              </div>
            </div>
          </div>

          <div className="p-4">
            <Link
              href="/projects/new"
              className="w-full inline-flex items-center justify-center gap-2 rounded-full bg-primary hover:opacity-95 px-4 py-2.5 text-sm font-semibold text-primary-foreground transition shadow-[0_10px_28px_-6px_hsl(var(--primary)/0.65)]"
            >
              <Plus className="h-4 w-4" />
              New Project
            </Link>
          </div>

          <Suspense fallback={<div className="flex-1 px-3" />}>
            <SidebarNavLinks />
          </Suspense>

          <div className="p-4 border-t border-black/5 dark:border-white/10 flex items-center justify-between gap-2 text-xs text-muted-foreground">
            <div>
              <div className="font-medium text-foreground/90">Gemini Primary</div>
              <div className="text-[11px]">MongoDB · Worker SSE</div>
            </div>
            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle color theme"
              className="h-9 w-9 rounded-full border border-white/60 dark:border-white/10 bg-white/60 dark:bg-white/5 hover:bg-white/90 dark:hover:bg-white/10 flex items-center justify-center text-foreground transition"
              title={isDark ? "Switch to Light Glass" : "Switch to Dark Glass"}
            >
              {isDark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="relative z-10 flex-1 min-w-0 overflow-y-auto">
        <div className="max-w-7xl mx-auto px-5 sm:px-8 py-7">{children}</div>
      </main>
    </div>
  );
}
