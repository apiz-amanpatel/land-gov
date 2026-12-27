"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ApiError, apiFetch } from "@/lib/api";
import { setStoredUser, setToken } from "@/lib/auth";
import type { TokenResponse, UserProfile, UserRole } from "@/lib/types";

const REQUESTABLE_ROLES: UserRole[] = [
  "PUBLIC",
  "RESEARCHER",
  "POLICYMAKER",
  "GOVT_OFFICIAL",
  "INSTITUTE",
  "INDUSTRY_EXPERT",
];

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("policy@demo.in");
  const [password, setPassword] = useState("Demo@12345");
  const [requestedRole, setRequestedRole] = useState<UserRole>("RESEARCHER");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setSuccess(null);
    try {
      if (mode === "register") {
        await apiFetch("/api/v1/auth/register", {
          method: "POST",
          body: JSON.stringify({
            full_name: fullName.trim(),
            email: email.trim(),
            password,
            requested_role: requestedRole,
          }),
        });
        setSuccess(
          "Registration submitted. An administrator must approve your account before you can sign in."
        );
        setMode("login");
        setFullName("");
        setPassword("");
      } else {
        const tokenRes = await apiFetch<TokenResponse>("/api/v1/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        setToken(tokenRes.access_token);
        const me = await apiFetch<UserProfile>("/api/v1/auth/me");
        setStoredUser(me);
        router.push("/map");
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.detail
          : mode === "register"
          ? "Registration failed"
          : "Login failed"
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-md py-10">
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-4 grid grid-cols-2 rounded-lg bg-slate-100 p-1 text-xs font-semibold dark:bg-slate-800">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setError(null);
            }}
            className={`rounded-md py-1.5 transition-colors ${
              mode === "login"
                ? "bg-white text-slate-900 shadow-xs dark:bg-slate-900 dark:text-white"
                : "text-slate-600 dark:text-slate-400"
            }`}
          >
            Sign in
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("register");
              setError(null);
              setSuccess(null);
              if (email === "policy@demo.in") {
                setEmail("");
                setPassword("");
              }
            }}
            className={`rounded-md py-1.5 transition-colors ${
              mode === "register"
                ? "bg-white text-slate-900 shadow-xs dark:bg-slate-900 dark:text-white"
                : "text-slate-600 dark:text-slate-400"
            }`}
          >
            Register
          </button>
        </div>

        <h1 className="text-xl font-bold text-slate-900 dark:text-white">
          {mode === "login" ? "Sign in" : "Request an account"}
        </h1>
        {mode === "login" ? (
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Demo accounts (password: <code>Demo@12345</code>): policy@demo.in,
            researcher@demo.in, official@demo.in, public@demo.in, admin@demo.in
          </p>
        ) : (
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            New accounts are reviewed by an administrator in the Admin Console before activation.
          </p>
        )}

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          {mode === "register" && (
            <div>
              <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">
                Full Name
              </label>
              <input
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
            </div>
          )}

          <div>
            <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">
              Email
            </label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">
              Password
            </label>
            <input
              type="password"
              required
              minLength={mode === "register" ? 8 : 1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>

          {mode === "register" && (
            <div>
              <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">
                Requested Role
              </label>
              <select
                value={requestedRole}
                onChange={(e) => setRequestedRole(e.target.value as UserRole)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              >
                {REQUESTABLE_ROLES.map((role) => (
                  <option key={role} value={role}>
                    {role}
                  </option>
                ))}
              </select>
            </div>
          )}

          {success && (
            <div className="rounded border border-emerald-300 bg-emerald-50 p-2.5 text-xs text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-300">
              {success}
            </div>
          )}

          {error && (
            <div className="rounded border border-red-200 bg-red-50 p-2.5 text-xs text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {loading
              ? mode === "register"
                ? "Submitting..."
                : "Signing in..."
              : mode === "register"
              ? "Submit Registration"
              : "Sign in"}
          </button>
        </form>
      </div>
    </div>
  );
}
