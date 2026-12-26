"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { getToken, setStoredUser } from "@/lib/auth";
import type { UserProfile } from "@/lib/types";

interface AuthGuardProps {
  children: (user: UserProfile) => React.ReactNode;
}

export default function AuthGuard({ children }: AuthGuardProps) {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      router.replace("/login");
      return;
    }

    let active = true;
    apiFetch<UserProfile>("/api/v1/auth/me")
      .then((me) => {
        if (!active) return;
        setStoredUser(me);
        setUser(me);
        setLoading(false);
      })
      .catch(() => {
        if (!active) return;
        router.replace("/login");
      });

    return () => {
      active = false;
    };
  }, [router]);

  if (loading || !user) {
    return (
      <div className="flex min-h-[50vh] items-center justify-center text-sm text-slate-500">
        Verifying session...
      </div>
    );
  }

  return <>{children(user)}</>;
}
