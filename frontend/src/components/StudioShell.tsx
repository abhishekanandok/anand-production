"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import {
  Clapperboard,
  Film,
  LayoutDashboard,
  Mic2,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  Settings,
  Sun,
} from "lucide-react";
import { BrandLogo, BrandMark } from "@/components/BrandLogo";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/projects", label: "Videos", icon: Film },
  { href: "/templates", label: "Templates", icon: Clapperboard },
  { href: "/voices", label: "Voices", icon: Mic2 },
  { href: "/settings", label: "Settings", icon: Settings },
];

/** The project editor (/projects/<id>) wants the whole screen. */
function isEditorRoute(pathname: string): boolean {
  return /^\/projects\/(?!new(?:\/|$))[^/]+/.test(pathname);
}

function isActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  if (href === "/projects") {
    return pathname === "/projects" || (pathname.startsWith("/projects/") && pathname !== "/projects/new");
  }
  return pathname === href || pathname.startsWith(`${href}/`);
}

function Sidebar() {
  const pathname = usePathname() ?? "/";
  const editor = isEditorRoute(pathname);

  const [theme, setTheme] = useState<"light" | "dark">(() => {
    if (typeof window !== "undefined") {
      const saved = window.localStorage.getItem("studio-theme");
      if (saved === "dark" || saved === "light") return saved;
    }
    return "dark";
  });
  // A manual collapse/expand applies to the page it was made on; navigating restores the default
  // (collapsed in the editor, open everywhere else).
  const [override, setOverride] = useState<{ path: string; collapsed: boolean } | null>(null);
  const collapsed = override?.path === pathname ? override.collapsed : editor;

  useEffect(() => {
    const isDark = theme === "dark";
    document.documentElement.classList.toggle("dark", isDark);
    document.documentElement.style.colorScheme = isDark ? "dark" : "light";
    try {
      window.localStorage.setItem("studio-theme", theme);
    } catch {
      // storage can be unavailable (private mode); the theme still applies
    }
  }, [theme]);

  const toggleCollapsed = () => setOverride({ path: pathname, collapsed: !collapsed });

  return (
    <>
      {/* Sidebar */}
      <aside
        aria-label="Main navigation"
        className={`relative z-20 hidden md:flex shrink-0 flex-col border-r border-border bg-card/60 backdrop-blur-xl transition-[width] duration-300 ease-out sticky top-0 h-screen ${
          collapsed ? "w-[68px]" : "w-60"
        }`}
      >
        <div className={`flex items-center h-16 border-b border-border ${collapsed ? "justify-center px-2" : "px-4"}`}>
          <Link href="/" aria-label="Anand Film Production home" className="min-w-0">
            {collapsed ? <BrandMark className="h-9 w-9" /> : <BrandLogo />}
          </Link>
        </div>

        <div className={collapsed ? "px-2 pt-4" : "px-3 pt-4"}>
          <Link
            href="/projects/new"
            title="New video"
            className={`group flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#ff8a5b] to-[#fe6e58] text-white text-sm font-semibold shadow-[0_10px_24px_-10px_rgba(254,110,88,0.8)] transition hover:brightness-110 active:scale-[0.98] ${
              collapsed ? "h-11 w-11 mx-auto" : "h-10 w-full"
            }`}
          >
            <Plus className="h-4 w-4 transition-transform group-hover:rotate-90" />
            {collapsed ? <span className="sr-only">New video</span> : "New video"}
          </Link>
        </div>

        <nav className={`flex-1 space-y-1 pt-4 ${collapsed ? "px-2" : "px-3"}`}>
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = isActive(pathname, item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                title={collapsed ? item.label : undefined}
                aria-current={active ? "page" : undefined}
                className={`relative flex items-center gap-3 rounded-lg text-sm transition-colors ${
                  collapsed ? "justify-center h-10 w-11 mx-auto" : "px-3 h-9"
                } ${
                  active
                    ? "bg-[#fe6e58]/12 text-foreground font-semibold"
                    : "text-muted-foreground hover:text-foreground hover:bg-foreground/[0.05]"
                }`}
              >
                {active ? (
                  <span className="absolute left-0 top-2 bottom-2 w-[3px] rounded-full bg-[#fe6e58]" />
                ) : null}
                <Icon className={`h-4 w-4 shrink-0 ${active ? "text-[#fe6e58]" : ""}`} />
                {collapsed ? <span className="sr-only">{item.label}</span> : item.label}
              </Link>
            );
          })}
        </nav>

        <div className={`border-t border-border py-3 space-y-2 ${collapsed ? "px-2" : "px-3"}`}>
          <button
            type="button"
            onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
            aria-label="Toggle color theme"
            title="Toggle color theme"
            className={`flex items-center gap-3 rounded-lg text-xs text-muted-foreground hover:text-foreground hover:bg-foreground/[0.05] transition ${
              collapsed ? "justify-center h-9 w-11 mx-auto" : "px-3 h-9 w-full"
            }`}
          >
            {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            {collapsed ? null : <span suppressHydrationWarning>{theme === "dark" ? "Light mode" : "Dark mode"}</span>}
          </button>
          <button
            type="button"
            onClick={toggleCollapsed}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className={`flex items-center gap-3 rounded-lg text-xs text-muted-foreground hover:text-foreground hover:bg-foreground/[0.05] transition ${
              collapsed ? "justify-center h-9 w-11 mx-auto" : "px-3 h-9 w-full"
            }`}
          >
            {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
            {collapsed ? null : "Collapse"}
          </button>
          {collapsed ? null : (
            <p className="px-3 pt-1 text-[10px] leading-relaxed text-muted-foreground/80">
              Gemini · Omni video · Lyria music
              <br />© Anand Film Production
            </p>
          )}
        </div>
      </aside>
        {/* Mobile top bar */}
        <header className="md:hidden fixed inset-x-0 top-0 z-30 flex items-center justify-between gap-3 border-b border-border bg-card/80 backdrop-blur-xl px-4 h-14">
          <Link href="/" aria-label="Anand Film Production home">
            <BrandLogo />
          </Link>
          <nav className="flex items-center gap-1">
            {NAV_ITEMS.slice(0, 3).map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-label={item.label}
                  className={`h-9 w-9 rounded-lg flex items-center justify-center ${
                    isActive(pathname, item.href) ? "text-[#fe6e58] bg-[#fe6e58]/12" : "text-muted-foreground"
                  }`}
                >
                  <Icon className="h-4 w-4" />
                </Link>
              );
            })}
            <Link
              href="/projects/new"
              aria-label="New video"
              className="h-9 w-9 rounded-lg flex items-center justify-center bg-[#fe6e58] text-white"
            >
              <Plus className="h-4 w-4" />
            </Link>
          </nav>
        </header>
    </>
  );
}

function SidebarFallback() {
  return <div aria-hidden="true" className="hidden md:block w-60 shrink-0 border-r border-border bg-card/60 h-screen sticky top-0" />;
}

export function StudioShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="relative min-h-screen bg-background text-foreground flex">
      {/* Ambient light */}
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 overflow-hidden">
        <div className="absolute -top-48 -left-40 h-[30rem] w-[30rem] rounded-full blur-3xl bg-[#fe6e58]/[0.07]" />
        <div className="absolute top-1/3 -right-48 h-[32rem] w-[32rem] rounded-full blur-3xl bg-[#e0426a]/[0.05]" />
      </div>

      <Suspense fallback={<SidebarFallback />}>
        <Sidebar />
      </Suspense>

      <div className="relative z-10 flex-1 min-w-0 flex flex-col pt-14 md:pt-0">
        <main className="flex-1 min-w-0">
          {/* Pages that mark themselves data-fullbleed (the editor) use the whole width. */}
          <div className="max-w-7xl mx-auto px-5 sm:px-8 py-6 sm:py-8 has-[[data-fullbleed]]:max-w-none has-[[data-fullbleed]]:px-3 has-[[data-fullbleed]]:sm:px-4 has-[[data-fullbleed]]:py-3 has-[[data-fullbleed]]:sm:py-3">
            {children}
          </div>
        </main>
      </div>
    </div>
  );
}
