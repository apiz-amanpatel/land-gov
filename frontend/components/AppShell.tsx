"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  BarChart3,
  Bell,
  BookOpen,
  Brain,
  Briefcase,
  Calculator,
  ChevronDown,
  ChevronRight,
  Database,
  FileText,
  FolderKanban,
  HelpCircle,
  Home,
  Info,
  KeyRound,
  Landmark,
  Languages,
  LineChart,
  LogOut,
  Map,
  MapPin,
  Menu,
  Moon,
  Search,
  Shield,
  ShieldAlert,
  Sliders,
  Sun,
  X,
} from "lucide-react";
import { useLanguage } from "@/components/LanguageProvider";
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

interface NavItem {
  href: string;
  en: string;
  hi: string;
  icon: typeof Home;
}

const PUBLIC_ITEMS: NavItem[] = [
  { href: "/", en: "Home", hi: "मुख्य पृष्ठ", icon: Home },
  { href: "/public/map", en: "Know Your Land", hi: "अपनी भूमि जानें", icon: MapPin },
  { href: "/public/fields", en: "Real Field Map", hi: "खसरा नक्शा", icon: MapPin },
  { href: "/projects", en: "Project Tracker", hi: "परियोजना ट्रैकर", icon: Briefcase },
  { href: "/public/calculator", en: "Duty Calculator", hi: "स्टाम्प कैलकुलेटर", icon: Calculator },
  { href: "/public/grievance", en: "Grievance & Alerts", hi: "शिकायत एवं अलर्ट", icon: ShieldAlert },
];

const PUBLIC_MORE: NavItem[] = [
  { href: "/public/library", en: "Research Library", hi: "शोध पुस्तकालय", icon: BookOpen },
  { href: "/public/datasets", en: "Open Datasets", hi: "ओपन डेटासेट", icon: Database },
  { href: "/public/help", en: "Help", hi: "सहायता", icon: HelpCircle },
  { href: "/public/about", en: "About", hi: "परिचय", icon: Info },
];

const CORE_WORKSPACE_ITEMS: NavItem[] = [
  { href: "/map", en: "GIS Map", hi: "GIS मानचित्र", icon: Map },
  { href: "/land-records", en: "Land Records", hi: "भू-अभिलेख", icon: FileText },
  { href: "/dashboard", en: "Dashboard", hi: "डैशबोर्ड", icon: BarChart3 },
  { href: "/search", en: "Legal Search", hi: "कानूनी खोज", icon: Search },
];

const ANALYST_ITEMS: NavItem[] = [
  { href: "/analytics", en: "Analytics", hi: "विश्लेषण", icon: LineChart },
  { href: "/simulations", en: "Simulations", hi: "सिमुलेशन", icon: Sliders },
  { href: "/models", en: "ML Models", hi: "ML मॉडल", icon: Brain },
  { href: "/models/audited", en: "Proposal Check", hi: "प्रस्ताव जाँच", icon: Brain },
  { href: "/tools/analyze", en: "Analysis Tools", hi: "डेटा विश्लेषण", icon: BarChart3 },
  { href: "/data-hub", en: "Data Hub", hi: "डेटा हब", icon: Database },
  { href: "/workspaces", en: "Workspaces", hi: "कार्यसमूह", icon: FolderKanban },
];

const ADMIN_ITEMS: NavItem[] = [
  { href: "/admin", en: "Admin Console", hi: "प्रशासन पैनल", icon: Shield },
  { href: "/admin/api-keys", en: "API Keys & OGC", hi: "API कुंजियाँ एवं OGC", icon: KeyRound },
];

const ROLE_LABELS_HI: Record<string, string> = {
  PUBLIC: "नागरिक",
  RESEARCHER: "शोधकर्ता",
  POLICYMAKER: "नीति निर्माता",
  GOVT_OFFICIAL: "शासकीय अधिकारी",
  INSTITUTE: "संस्थान",
  INDUSTRY_EXPERT: "उद्योग विशेषज्ञ",
};

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { theme, toggleTheme } = useTheme();
  const { lang, toggleLang, t } = useLanguage();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [tourOpen, setTourOpen] = useState(false);
  const [tourFirstTime, setTourFirstTime] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);

  // Clean collapsible sidebar sections
  const [citizenOpen, setCitizenOpen] = useState(true);
  const [morePublicOpen, setMorePublicOpen] = useState(false);
  const [toolsOpen, setToolsOpen] = useState(true);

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
        try {
          const seenKey = `indore_portal_tour_seen_${u.user_id}`;
          if (!localStorage.getItem(seenKey)) {
            setTourFirstTime(true);
            setTourOpen(true);
          }
        } catch {
          // ignore storage errors
        }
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

  const closeTour = () => {
    setTourOpen(false);
    setTourFirstTime(false);
    if (user) {
      try {
        localStorage.setItem(`indore_portal_tour_seen_${user.user_id}`, "1");
      } catch {
        // ignore storage errors
      }
    }
  };

  const handleLogout = () => {
    clearToken();
    setUser(null);
    router.push("/login");
  };

  const isFullBleed = pathname === "/map";
  const canSeeTools = Boolean(user && (user.role !== "PUBLIC" || user.is_admin));

  const renderLink = (item: NavItem) => {
    const Icon = item.icon;
    const active =
      item.href === "/"
        ? pathname === "/"
        : pathname === item.href || (item.href !== "/admin" && pathname.startsWith(`${item.href}/`));
    return (
      <Link
        key={item.href}
        href={item.href}
        onClick={() => setMobileOpen(false)}
        className={`flex items-center gap-2.5 rounded-lg px-3 py-1.5 text-[13px] font-medium transition-colors ${
          active
            ? "bg-neutral-900 text-white dark:bg-neutral-100 dark:text-neutral-950"
            : "text-neutral-700 hover:bg-neutral-100 dark:text-neutral-300 dark:hover:bg-neutral-800"
        }`}
      >
        <Icon className="h-4 w-4 shrink-0 opacity-80" />
        <span className="truncate">{lang === "hi" ? item.hi : item.en}</span>
      </Link>
    );
  };

  const navList = (
    <nav className="flex-1 space-y-4 overflow-y-auto px-3 py-4">
      {/* Section 1: Public Portal */}
      <div className="space-y-0.5">
        <button
          type="button"
          onClick={() => setCitizenOpen((v) => !v)}
          className="flex w-full items-center justify-between px-3 pb-1 text-[10px] font-semibold uppercase tracking-wider text-neutral-500 hover:text-neutral-800 dark:text-neutral-400 dark:hover:text-neutral-200"
        >
          <span>{t("Citizen Portal", "नागरिक पोर्टल")}</span>
          {citizenOpen ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
        </button>
        {citizenOpen && (
          <div className="space-y-0.5">
            {PUBLIC_ITEMS.map(renderLink)}
            <button
              type="button"
              onClick={() => setMorePublicOpen((v) => !v)}
              className="flex w-full items-center gap-2 rounded-lg px-3 py-1.5 text-xs font-medium text-neutral-500 hover:bg-neutral-100 dark:text-neutral-400 dark:hover:bg-neutral-800"
            >
              {morePublicOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
              {t("Library & Info", "पुस्तकालय एवं जानकारी")}
            </button>
            {morePublicOpen && <div className="space-y-0.5 pl-2">{PUBLIC_MORE.map(renderLink)}</div>}
          </div>
        )}
      </div>

      {/* Section 2: Signed-in Workspace */}
      {user && (
        <div className="space-y-0.5 border-t border-neutral-200 pt-3 dark:border-neutral-800">
          <div className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-wider text-neutral-500 dark:text-neutral-400">
            {t("GIS & Records", "GIS एवं भू-अभिलेख")}
          </div>
          {CORE_WORKSPACE_ITEMS.map(renderLink)}
        </div>
      )}

      {/* Section 3: Analyst / Official Tools (hidden from PUBLIC) */}
      {canSeeTools && (
        <div className="space-y-0.5 border-t border-neutral-200 pt-3 dark:border-neutral-800">
          <button
            type="button"
            onClick={() => setToolsOpen((v) => !v)}
            className="flex w-full items-center justify-between px-3 pb-1 text-[10px] font-semibold uppercase tracking-wider text-neutral-500 dark:text-neutral-400"
          >
            <span>{t("Analytics & Tools", "विश्लेषण एवं उपकरण")}</span>
            {toolsOpen ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
          </button>
          {toolsOpen && <div className="space-y-0.5">{ANALYST_ITEMS.map(renderLink)}</div>}
        </div>
      )}

      {/* Section 4: Admin Only (completely hidden from non-admins) */}
      {user?.is_admin && (
        <div className="space-y-0.5 border-t border-neutral-200 pt-3 dark:border-neutral-800">
          <div className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-wider text-neutral-500 dark:text-neutral-400">
            {t("Administration", "प्रशासन")}
          </div>
          {ADMIN_ITEMS.map(renderLink)}
        </div>
      )}
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-[var(--bg-surface)] text-[var(--text-primary)]">
      {/* Desktop Sidebar */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-neutral-200 bg-white dark:border-neutral-800 dark:bg-[#1a1b1e] lg:flex">
        <div className="h-1 w-full bg-gradient-to-r from-[#FF9933] via-white to-[#138808]" />
        <div className="flex h-14 items-center gap-2.5 border-b border-neutral-200 px-4 dark:border-neutral-800">
          <Landmark className="h-5 w-5 text-neutral-900 dark:text-neutral-100" />
          <Link href="/" className="leading-tight">
            <div className="text-[13px] font-bold tracking-tight text-neutral-900 dark:text-white">
              {t("Indore Land Portal", "इंदौर भूमि पोर्टल")}
            </div>
            <div className="text-[10px] text-neutral-500 dark:text-neutral-400">
              {t("District DSS Prototype", "जिला निर्णय प्रणाली")}
            </div>
          </Link>
        </div>
        {navList}
        <div className="border-t border-neutral-200 p-3 dark:border-neutral-800">
          <button
            type="button"
            onClick={() => {
              setTourFirstTime(false);
              setTourOpen(true);
            }}
            className="flex w-full items-center gap-2 rounded-lg px-3 py-1.5 text-xs font-medium text-neutral-600 hover:bg-neutral-100 dark:text-neutral-300 dark:hover:bg-neutral-800"
          >
            <HelpCircle className="h-4 w-4" />
            {t("Guided Tour", "मार्गदर्शिका")}
          </button>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div className="fixed inset-0 bg-black/60" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-50 flex w-64 flex-col bg-white dark:bg-[#1a1b1e]">
            <div className="h-1 w-full bg-gradient-to-r from-[#FF9933] via-white to-[#138808]" />
            <div className="flex h-14 items-center justify-between border-b border-neutral-200 px-4 dark:border-neutral-800">
              <span className="flex items-center gap-2 text-sm font-bold">
                <Landmark className="h-5 w-5" />
                {t("Indore Land Portal", "इंदौर भूमि पोर्टल")}
              </span>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="rounded p-1 text-neutral-500 hover:bg-neutral-100 dark:hover:bg-neutral-800"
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
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-neutral-200 bg-white/95 px-4 backdrop-blur-xs dark:border-neutral-800 dark:bg-[#1a1b1e]/95">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open menu"
              className="rounded-lg p-1.5 text-neutral-600 hover:bg-neutral-100 dark:text-neutral-300 dark:hover:bg-neutral-800 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-900 dark:border-amber-800/70 dark:bg-[#211d16] dark:text-amber-200">
              {t("Indore District • Academic Prototype", "इंदौर जिला • शैक्षणिक प्रोटोटाइप")}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={toggleLang}
              aria-label="Switch language"
              className="inline-flex items-center gap-1 rounded-lg border border-neutral-300 px-2.5 py-1.5 text-[11px] font-semibold text-neutral-700 hover:bg-neutral-100 dark:border-neutral-700 dark:text-neutral-200 dark:hover:bg-neutral-800"
            >
              <Languages className="h-3.5 w-3.5" />
              {lang === "en" ? "हिंदी" : "EN"}
            </button>
            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle theme"
              className="rounded-lg p-2 text-neutral-600 hover:bg-neutral-100 dark:text-neutral-300 dark:hover:bg-neutral-800"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            {user && (
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setNotifOpen((o) => !o)}
                  aria-label="Notifications"
                  className="relative rounded-lg p-2 text-neutral-600 hover:bg-neutral-100 dark:text-neutral-300 dark:hover:bg-neutral-800"
                >
                  <Bell className="h-4 w-4" />
                  {unreadCount > 0 && (
                    <span className="absolute right-1 top-1 flex h-4 w-4 items-center justify-center rounded-full bg-red-600 text-[10px] font-bold text-white">
                      {unreadCount}
                    </span>
                  )}
                </button>
                {notifOpen && (
                  <div className="absolute right-0 mt-2 w-80 rounded-xl border border-neutral-200 bg-white p-3 shadow-xl dark:border-neutral-800 dark:bg-[#1a1b1e]">
                    <div className="mb-2 flex items-center justify-between text-xs font-semibold">
                      <span>{t("Notifications", "सूचनाएँ")}</span>
                      <span className="text-neutral-400">
                        {unreadCount} {t("unread", "अपठित")}
                      </span>
                    </div>
                    {notifications.length === 0 ? (
                      <p className="py-4 text-center text-xs text-neutral-500">
                        {t("No notifications yet.", "अभी कोई सूचना नहीं है।")}
                      </p>
                    ) : (
                      <ul className="max-h-64 space-y-2 overflow-y-auto">
                        {notifications.map((n) => (
                          <li
                            key={n.notification_id}
                            className={`rounded-lg border p-2 text-xs ${
                              n.is_read
                                ? "border-neutral-200 bg-neutral-50 dark:border-neutral-800 dark:bg-[#25272a]/60"
                                : "border-neutral-400 bg-neutral-100 dark:border-neutral-600 dark:bg-[#25272a]"
                            }`}
                          >
                            <div className="font-semibold">{n.title}</div>
                            <p className="mt-0.5 text-neutral-600 dark:text-neutral-300">
                              {n.message}
                            </p>
                            {!n.is_read && (
                              <button
                                type="button"
                                onClick={() => markRead(n.notification_id)}
                                className="mt-1 text-[11px] font-medium underline"
                              >
                                {t("Mark read", "पठित करें")}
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
                <span className="hidden rounded-md border border-neutral-200 bg-neutral-100 px-2.5 py-1 text-[11px] font-medium text-neutral-700 dark:border-neutral-700 dark:bg-[#25272a] dark:text-neutral-200 sm:inline">
                  {user.is_admin
                    ? t("ADMIN", "प्रशासक")
                    : lang === "hi"
                    ? ROLE_LABELS_HI[user.role] || user.role
                    : user.role}
                </span>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="inline-flex items-center gap-1 rounded-lg border border-neutral-300 px-2.5 py-1.5 text-xs font-medium text-neutral-700 hover:bg-neutral-100 dark:border-neutral-700 dark:text-neutral-200 dark:hover:bg-neutral-800"
                >
                  <LogOut className="h-3.5 w-3.5" /> {t("Log out", "लॉग आउट")}
                </button>
              </div>
            ) : (
              <Link
                href="/login"
                className="rounded-lg bg-neutral-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-neutral-800 dark:bg-neutral-100 dark:text-neutral-950 dark:hover:bg-neutral-200"
              >
                {t("Sign in", "साइन इन")}
              </Link>
            )}
          </div>
        </header>

        <main className={isFullBleed ? "flex-1" : "mx-auto w-full max-w-7xl flex-1 px-4 py-6"}>
          {children}
        </main>
      </div>

      <TourModal
        open={tourOpen}
        isFirstTime={tourFirstTime}
        user={user}
        onClose={closeTour}
      />
    </div>
  );
}
