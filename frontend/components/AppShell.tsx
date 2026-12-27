"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  BarChart3,
  Bell,
  BookOpen,
  Compass,
  Database,
  FolderKanban,
  HelpCircle,
  Home,
  KeyRound,
  Lightbulb,
  LineChart,
  LogOut,
  Map,
  Menu,
  Moon,
  Search,
  Shield,
  Sliders,
  Sparkles,
  Sun,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { clearToken, getToken } from "@/lib/auth";
import type { UserProfile } from "@/lib/types";
import { useTheme } from "@/components/ThemeProvider";
import TourModal from "@/components/TourModal";

interface NotificationItem {
  notification_id: string;
  title: string;
  message: string;
  link: string | null;
  is_read: boolean;
  created_at: string;
}

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: Home },
  { href: "/map", label: "GIS Map", icon: Map },
  { href: "/dashboard", label: "Dashboard", icon: BarChart3 },
  { href: "/analytics", label: "Analytics", icon: LineChart },
  { href: "/simulations", label: "Simulations", icon: Sliders },
  { href: "/data-hub", label: "Data Hub", icon: Database },
  { href: "/repository", label: "Repository", icon: BookOpen },
  { href: "/search", label: "Legal Search", icon: Search },
  { href: "/assistant", label: "AI Assistant", icon: Sparkles },
  { href: "/workspaces", label: "Workspaces", icon: FolderKanban },
  { href: "/innovation", label: "Innovation", icon: Lightbulb },
];

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { theme, toggleTheme } = useTheme();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [tourOpen, setTourOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setUser(null);
      setNotifications([]);
      return;
    }
    apiFetch<UserProfile>("/api/v1/auth/me")
      .then((u) => {
        setUser(u);
        return apiFetch<NotificationItem[]>("/api/v1/notifications").catch(() => []);
      })
      .then((items) => {
        if (items) setNotifications(items);
      })
      .catch(() => {
        setUser(null);
      });
  }, [pathname]);

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const markRead = async (id: string) => {
    try {
      await apiFetch(`/api/v1/notifications/${id}/read`, { method: "POST" });
      setNotifications((prev) =>
        prev.map((n) => (n.notification_id === id ? { ...n, is_read: true } : n))
      );
    } catch {
      // ignore
    }
  };

  const handleLogout = () => {
    clearToken();
    setUser(null);
    router.push("/login");
  };

  const isFullBleed = pathname === "/map";

  const navList = (
    <nav className="flex-1 space-y-1 px-3 py-4">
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
            onClick={() => setMobileOpen(false)}
            className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
              active
                ? "bg-blue-600 text-white shadow-xs"
                : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
            }`}
          >
            <Icon className="h-4 w-4 shrink-0" />
            <span>{item.label}</span>
          </Link>
        );
      })}
      {user && (
        <Link
          href="/admin/api-keys"
          onClick={() => setMobileOpen(false)}
          className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
            pathname.startsWith("/admin/api-keys")
              ? "bg-blue-600 text-white shadow-xs"
              : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
          }`}
        >
          <KeyRound className="h-4 w-4 shrink-0" />
          <span>API Keys &amp; OGC</span>
        </Link>
      )}
      {user?.is_admin && (
        <Link
          href="/admin"
          onClick={() => setMobileOpen(false)}
          className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
            pathname === "/admin"
              ? "bg-blue-600 text-white shadow-xs"
              : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
          }`}
        >
          <Shield className="h-4 w-4 shrink-0" />
          <span>Admin Console</span>
        </Link>
      )}
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      {/* Desktop Sidebar */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900 lg:flex">
        <div className="flex h-14 items-center gap-2 border-b border-slate-200 px-4 dark:border-slate-800">
          <Compass className="h-5 w-5 text-blue-600 dark:text-blue-400" />
          <Link href="/" className="text-sm font-bold tracking-tight">
            LandGov Platform
          </Link>
        </div>
        {navList}
        <div className="border-t border-slate-200 p-3 dark:border-slate-800">
          <button
            type="button"
            onClick={() => setTourOpen(true)}
            className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <HelpCircle className="h-4 w-4" /> Guided Demo Tour
          </button>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/50"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-50 flex w-64 flex-col bg-white dark:bg-slate-900">
            <div className="flex h-14 items-center justify-between border-b border-slate-200 px-4 dark:border-slate-800">
              <span className="flex items-center gap-2 text-sm font-bold">
                <Compass className="h-5 w-5 text-blue-600" /> LandGov Platform
              </span>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="rounded p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {navList}
          </aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-slate-200 bg-white/95 px-4 backdrop-blur-xs dark:border-slate-800 dark:bg-slate-900/95">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open menu"
              className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-800 dark:bg-amber-900/40 dark:text-amber-300">
              Indore District • Academic Prototype
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle theme"
              className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            {user && (
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setNotifOpen((o) => !o)}
                  aria-label="Notifications"
                  className="relative rounded-lg p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                >
                  <Bell className="h-4 w-4" />
                  {unreadCount > 0 && (
                    <span className="absolute right-1 top-1 flex h-4 w-4 items-center justify-center rounded-full bg-red-600 text-[10px] font-bold text-white">
                      {unreadCount}
                    </span>
                  )}
                </button>
                {notifOpen && (
                  <div className="absolute right-0 mt-2 w-80 rounded-xl border border-slate-200 bg-white p-3 shadow-lg dark:border-slate-800 dark:bg-slate-900">
                    <div className="mb-2 flex items-center justify-between text-xs font-semibold">
                      <span>Notifications</span>
                      <span className="text-slate-400">{unreadCount} unread</span>
                    </div>
                    {notifications.length === 0 ? (
                      <p className="py-4 text-center text-xs text-slate-500">
                        No notifications yet.
                      </p>
                    ) : (
                      <ul className="max-h-64 space-y-2 overflow-y-auto">
                        {notifications.map((n) => (
                          <li
                            key={n.notification_id}
                            className={`rounded-lg border p-2 text-xs ${
                              n.is_read
                                ? "border-slate-100 bg-slate-50/50 dark:border-slate-800 dark:bg-slate-800/30"
                                : "border-blue-200 bg-blue-50/50 dark:border-blue-900 dark:bg-blue-950/40"
                            }`}
                          >
                            <div className="font-semibold">{n.title}</div>
                            <p className="mt-0.5 text-slate-600 dark:text-slate-300">
                              {n.message}
                            </p>
                            {!n.is_read && (
                              <button
                                type="button"
                                onClick={() => markRead(n.notification_id)}
                                className="mt-1 text-[11px] font-medium text-blue-600 hover:underline dark:text-blue-400"
                              >
                                Mark read
                              </button>
                            )}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            )}

            {user ? (
              <div className="flex items-center gap-2">
                <span className="hidden rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-200 sm:inline">
                  {user.role}
                </span>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
                >
                  <LogOut className="h-3.5 w-3.5" /> Log out
                </button>
              </div>
            ) : (
              <Link
                href="/login"
                className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
              >
                Sign in
              </Link>
            )}
          </div>
        </header>

        <main className={isFullBleed ? "flex-1" : "mx-auto w-full max-w-7xl flex-1 px-4 py-6"}>
          {children}
        </main>
      </div>

      <TourModal open={tourOpen} onClose={() => setTourOpen(false)} />
    </div>
  );
}
