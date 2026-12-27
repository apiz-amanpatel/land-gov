"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { clearAuth, getStoredUser } from "@/lib/auth";
import type { UserProfile } from "@/lib/types";

export default function NavBar() {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);

  useEffect(() => {
    setUser(getStoredUser());
  }, [pathname]);

  function handleLogout() {
    clearAuth();
    setUser(null);
    router.push("/login");
  }

  const links = [
    { href: "/map", label: "GIS Map & Simulations" },
    { href: "/search", label: "Legal Search" },
    { href: "/workspaces", label: "Workspaces" },
    { href: "/dashboard", label: "Dashboard" },
  ];

  return (
    <header className="border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3">
        <div className="flex items-center gap-6">
          <Link href="/" className="text-lg font-semibold text-slate-900">
            LandGov Platform
          </Link>
          {user && (
            <nav className="flex items-center gap-4 text-sm">
              {links.map((l) => (
                <Link
                  key={l.href}
                  href={l.href}
                  className={
                    pathname === l.href
                      ? "font-semibold text-blue-700"
                      : "text-slate-600 hover:text-slate-900"
                  }
                >
                  {l.label}
                </Link>
              ))}
            </nav>
          )}
        </div>
        <div className="flex items-center gap-3 text-sm">
          {user ? (
            <>
              <span className="rounded bg-slate-100 px-2 py-1 text-xs font-medium text-slate-700">
                {user.role}
                {user.is_admin ? " (ADMIN)" : ""}
              </span>
              <button
                type="button"
                onClick={handleLogout}
                className="rounded border border-slate-300 px-3 py-1 text-slate-700 hover:bg-slate-50"
              >
                Log out
              </button>
            </>
          ) : (
            <Link
              href="/login"
              className="rounded bg-blue-600 px-3 py-1.5 font-medium text-white hover:bg-blue-700"
            >
              Log in
            </Link>
          )}
        </div>
      </div>
    </header>
  );
}
