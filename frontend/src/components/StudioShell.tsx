"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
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
            className={`flex items-center justify-between rounded-xl px-3.5 py-2.5 text-sm transition-all duration-200 ${
              active
                ? "bg-[#fe6e58]/14 text-foreground font-semibold border border-[#fe6e58]/40 shadow-[0_6px_18px_-6px_rgba(254,110,88,0.4)]"
                : "text-muted-foreground hover:text-foreground hover:bg-[#fe6e58]/8 border border-transparent"
            }`}
          >
            <span className="flex items-center gap-3">
              <Icon
                className={`h-4 w-4 shrink-0 ${active ? "text-[#fe6e58]" : ""}`}
              />
              {item.label}
            </span>
            {item.badge ? (
              <span className="rounded-full bg-muted px-2 py-0.5 text-[10px] font-medium text-muted-foreground border border-border">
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
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    if (typeof window !== "undefined") {
      const saved = window.localStorage.getItem("studio-theme");
      if (saved === "dark" || saved === "light") return saved;
    }
    return "light";
  });

  useEffect(() => {
    if (typeof document === "undefined") return;
    const isDark = theme === "dark";
    document.documentElement.classList.toggle("dark", isDark);
    document.documentElement.style.colorScheme = isDark ? "dark" : "light";
    try {
      window.localStorage.setItem("studio-theme", theme);
    } catch {
      // ignore storage restrictions
    }
  }, [theme]);

  const toggleTheme = () => {
    setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  };

  return (
    <div className="relative min-h-screen bg-background text-foreground flex overflow-x-hidden bg-grid-small-black/[0.02] dark:bg-grid-small-white/[0.02]">
      {/* Warm Orange & Apple Glass atmospheric depth backdrop */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 overflow-hidden"
      >
        <div
          className="absolute -top-36 -left-24 h-[26rem] w-[26rem] rounded-full blur-3xl"
          style={{ background: "rgba(254, 110, 88, 0.16)" }}
        />
        <div
          className="absolute top-1/4 right-[-8rem] h-[28rem] w-[28rem] rounded-full blur-3xl"
          style={{ background: "rgba(254, 146, 98, 0.11)" }}
        />
        <div
          className="absolute -bottom-36 left-1/3 h-80 w-80 rounded-full blur-3xl"
          style={{ background: "rgba(254, 110, 88, 0.08)" }}
        />
      </div>

      {/* Floating Apple Glass Sidebar */}
      <aside className="relative z-10 w-64 shrink-0 p-3 hidden md:flex">
        <div className="glass-surface w-full flex flex-col overflow-hidden">
          <div className="px-5 py-4 border-b border-border flex items-center justify-between gap-2">
            <div>
              <div className="font-bricolage text-base font-bold tracking-tight text-foreground">
                AI Creator Studio
              </div>
              <div className="text-[11px] text-muted-foreground">
                Production Workspace
              </div>
            </div>
            <span className="h-2.5 w-2.5 rounded-full bg-[#fe6e58] shadow-[0_0_10px_rgba(254,110,88,0.8)]" />
          </div>

          <div className="p-4">
            <Link
              href="/projects/new"
              className="w-full inline-flex items-center justify-center gap-2 rounded-full bg-[#fe6e58] hover:bg-[#f45b43] px-4 py-2.5 text-sm font-semibold text-white transition shadow-[0_10px_26px_-6px_rgba(254,110,88,0.65)]"
            >
              <Plus className="h-4 w-4" />
              New Project
            </Link>
          </div>

          <Suspense fallback={<div className="flex-1 px-3" />}>
            <SidebarNavLinks />
          </Suspense>

          <div className="p-4 border-t border-border text-xs text-muted-foreground">
            <div className="font-medium text-foreground">Gemini Primary</div>
            <div className="text-[11px] mt-0.5">MongoDB · Worker SSE</div>
          </div>
        </div>
      </aside>

      {/* Main Content with Persistent Top Utility Bar */}
      <div className="relative z-10 flex-1 min-w-0 flex flex-col">
        <div className="px-5 sm:px-8 pt-4 flex items-center justify-between gap-4">
          <div className="md:hidden font-bricolage text-sm font-bold text-foreground">
            AI Creator Studio
          </div>
          <div className="ml-auto flex items-center gap-2">
            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle color theme"
              className="inline-flex items-center gap-2 rounded-full border border-border bg-card/85 hover:border-[#fe6e58]/60 px-3.5 py-1.5 text-xs font-medium text-foreground transition backdrop-blur-xl shadow-sm"
            >
              {theme === "dark" ? (
                <>
                  <Sun className="h-3.5 w-3.5 text-[#fe6e58]" />
                  <span>Light Mode</span>
                </>
              ) : (
                <>
                  <Moon className="h-3.5 w-3.5 text-[#fe6e58]" />
                  <span>Dark Mode</span>
                </>
              )}
            </button>
          </div>
        </div>

        <main className="flex-1 overflow-y-auto">
          <div className="max-w-7xl mx-auto px-5 sm:px-8 py-5">{children}</div>
        </main>
      </div>
    </div>
  );
}
