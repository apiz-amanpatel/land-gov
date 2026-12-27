"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  ExternalLink,
  KeyRound,
  RefreshCw,
  ScrollText,
  Shield,
  Users,
  XCircle,
} from "lucide-react";
import AuthGuard from "@/components/AuthGuard";
import { API_BASE_URL, ApiError, apiFetch } from "@/lib/api";
import type { UserProfile, UserRole } from "@/lib/types";

interface AdminUserItem extends UserProfile {
  approval_status?: "PENDING" | "APPROVED" | "REJECTED";
  requested_role?: UserRole | null;
}

interface AuditLogItem {
  log_id: number;
  user_id?: string | null;
  user_email?: string | null;
  action: string;
  entity?: string | null;
  entity_id?: string | null;
  details?: Record<string, unknown>;
  created_at: string;
}

const ROLES: UserRole[] = [
  "PUBLIC",
  "RESEARCHER",
  "POLICYMAKER",
  "GOVT_OFFICIAL",
  "INSTITUTE",
  "INDUSTRY_EXPERT",
];

function AdminConsole({ user }: { user: UserProfile }) {
  const [users, setUsers] = useState<AdminUserItem[]>([]);
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [actionFilter, setActionFilter] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async (filter = "") => {
    setLoading(true);
    setError(null);
    try {
      const qs = filter.trim() ? `?limit=100&action=${encodeURIComponent(filter.trim())}` : "?limit=100";
      const [u, l] = await Promise.all([
        apiFetch<AdminUserItem[]>("/api/v1/admin/users"),
        apiFetch<AuditLogItem[]>(`/api/v1/admin/audit-logs${qs}`),
      ]);
      setUsers(u);
      setLogs(l);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load admin console data");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!user.is_admin) return;
    loadData();
  }, [user.is_admin, loadData]);

  const handleApprove = async (target: AdminUserItem, role?: UserRole) => {
    setBusyId(target.user_id);
    setError(null);
    setNotice(null);
    try {
      await apiFetch(`/api/v1/admin/users/${target.user_id}/approve`, {
        method: "POST",
        body: JSON.stringify({ role: role ?? target.requested_role ?? target.role }),
      });
      setNotice(`Approved ${target.email}.`);
      await loadData(actionFilter);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to approve user");
    } finally {
      setBusyId(null);
    }
  };

  const handleReject = async (target: AdminUserItem) => {
    setBusyId(target.user_id);
    setError(null);
    setNotice(null);
    try {
      await apiFetch(`/api/v1/admin/users/${target.user_id}/reject`, {
        method: "POST",
      });
      setNotice(`Rejected ${target.email}.`);
      await loadData(actionFilter);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to reject user");
    } finally {
      setBusyId(null);
    }
  };

  const handleRoleChange = async (target: AdminUserItem, nextRole: UserRole) => {
    setBusyId(target.user_id);
    setError(null);
    setNotice(null);
    try {
      await apiFetch(`/api/v1/admin/users/${target.user_id}`, {
        method: "PATCH",
        body: JSON.stringify({ role: nextRole }),
      });
      setNotice(`Updated role for ${target.email} to ${nextRole}.`);
      await loadData(actionFilter);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to update role");
    } finally {
      setBusyId(null);
    }
  };

  const handleToggleActive = async (target: AdminUserItem) => {
    setBusyId(target.user_id);
    setError(null);
    setNotice(null);
    try {
      await apiFetch(`/api/v1/admin/users/${target.user_id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: !target.is_active }),
      });
      setNotice(`${target.is_active ? "Deactivated" : "Activated"} ${target.email}.`);
      await loadData(actionFilter);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to update account status");
    } finally {
      setBusyId(null);
    }
  };

  if (!user.is_admin) {
    return (
      <div className="rounded-xl border border-amber-300 bg-amber-50 p-6 text-sm text-amber-800 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
        Administrator privileges are required to access this console.
      </div>
    );
  }

  const pendingUsers = users.filter((u) => u.approval_status === "PENDING");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
            <Shield className="h-6 w-6 text-blue-600 dark:text-blue-400" />
            Admin Console — Approvals, Roles &amp; Audit Logs
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Review self-registration requests, manage RBAC assignments, and inspect immutable audit entries.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/admin/api-keys"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <KeyRound className="h-3.5 w-3.5 text-blue-600 dark:text-blue-400" />
            API Keys &amp; OGC
          </Link>
          <a
            href={`${API_BASE_URL}/docs`}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <ExternalLink className="h-3.5 w-3.5" />
            OpenAPI Docs
          </a>
          <button
            type="button"
            onClick={() => loadData(actionFilter)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-2 text-xs font-semibold text-white hover:bg-blue-700"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2 text-sm text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-300">
          {notice}
        </div>
      )}

      {/* Pending Approval Queue */}
      <section className="rounded-xl border border-amber-200 bg-white p-5 shadow-xs dark:border-amber-900/60 dark:bg-slate-900">
        <h2 className="mb-3 text-sm font-semibold text-slate-900 dark:text-white">
          Pending Registration Approvals ({pendingUsers.length})
        </h2>
        {pendingUsers.length === 0 ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">
            No pending registration requests in the queue.
          </p>
        ) : (
          <div className="space-y-2">
            {pendingUsers.map((u) => (
              <div
                key={u.user_id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50/50 p-3 text-xs dark:border-amber-900/50 dark:bg-amber-950/20"
              >
                <div>
                  <div className="font-semibold text-slate-900 dark:text-slate-100">
                    {u.full_name} <span className="font-normal text-slate-500">({u.email})</span>
                  </div>
                  <div className="mt-0.5 text-slate-600 dark:text-slate-400">
                    Requested role: <b>{u.requested_role || "PUBLIC"}</b>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={busyId === u.user_id}
                    onClick={() => handleApprove(u, u.requested_role ?? "PUBLIC")}
                    className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                  </button>
                  <button
                    type="button"
                    disabled={busyId === u.user_id}
                    onClick={() => handleReject(u)}
                    className="inline-flex items-center gap-1 rounded-lg bg-red-600 px-3 py-1.5 font-semibold text-white hover:bg-red-700 disabled:opacity-50"
                  >
                    <XCircle className="h-3.5 w-3.5" /> Reject
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Registered Users */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-3 flex items-center gap-1.5 text-sm font-semibold text-slate-900 dark:text-white">
          <Users className="h-4 w-4 text-blue-600 dark:text-blue-400" />
          Registered Users ({users.length})
        </h2>
        {loading ? (
          <div className="space-y-2">
            {[1, 2, 3].map((i) => (
              <div key={i} className="h-9 animate-pulse rounded bg-slate-100 dark:bg-slate-800" />
            ))}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                  <th className="py-2 pr-3">Name</th>
                  <th className="py-2 pr-3">Email</th>
                  <th className="py-2 pr-3">Role</th>
                  <th className="py-2 pr-3">Approval</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {users.map((u) => (
                  <tr key={u.user_id}>
                    <td className="py-2.5 pr-3 font-medium text-slate-900 dark:text-slate-100">
                      {u.full_name}
                      {u.is_admin && (
                        <span className="ml-1.5 rounded bg-blue-100 px-1.5 py-0.5 text-[10px] font-semibold text-blue-700 dark:bg-blue-900/40 dark:text-blue-300">
                          ADMIN
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 pr-3 text-slate-600 dark:text-slate-300">{u.email}</td>
                    <td className="py-2.5 pr-3">
                      <select
                        value={u.role}
                        disabled={busyId === u.user_id}
                        onChange={(e) => handleRoleChange(u, e.target.value as UserRole)}
                        className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                      >
                        {ROLES.map((r) => (
                          <option key={r} value={r}>
                            {r}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="py-2.5 pr-3">
                      <span
                        className={`rounded px-2 py-0.5 text-[10px] font-semibold ${
                          u.approval_status === "PENDING"
                            ? "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300"
                            : u.approval_status === "REJECTED"
                            ? "bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300"
                            : "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300"
                        }`}
                      >
                        {u.approval_status || "APPROVED"}
                      </span>
                    </td>
                    <td className="py-2.5 pr-3">{u.is_active ? "Active" : "Inactive"}</td>
                    <td className="py-2.5">
                      {u.user_id !== user.user_id && (
                        <button
                          type="button"
                          disabled={busyId === u.user_id}
                          onClick={() => handleToggleActive(u)}
                          className="text-blue-600 hover:underline disabled:opacity-50 dark:text-blue-400"
                        >
                          {u.is_active ? "Deactivate" : "Activate"}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Immutable Audit Logs */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900 dark:text-white">
            <ScrollText className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
            Immutable Audit Logs ({logs.length})
          </h2>
          <div className="flex items-center gap-2">
            <input
              type="text"
              value={actionFilter}
              onChange={(e) => setActionFilter(e.target.value)}
              placeholder="Filter action (e.g. API_KEY)"
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
            <button
              type="button"
              onClick={() => loadData(actionFilter)}
              className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              Filter
            </button>
          </div>
        </div>
        {logs.length === 0 ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">
            No audit log entries match your filter.
          </p>
        ) : (
          <div className="max-h-96 overflow-y-auto">
            <ul className="space-y-2 text-xs">
              {logs.map((log) => (
                <li
                  key={log.log_id}
                  className="flex flex-wrap items-start justify-between gap-2 rounded-lg border border-slate-100 px-3 py-2 dark:border-slate-800"
                >
                  <div className="space-y-0.5">
                    <div>
                      <b className="text-slate-900 dark:text-slate-100">{log.action}</b>
                      {log.entity && (
                        <span className="text-slate-500 dark:text-slate-400">
                          {" "}
                          • {log.entity}
                          {log.entity_id ? ` (${log.entity_id.slice(0, 12)})` : ""}
                        </span>
                      )}
                    </div>
                    {log.user_email && (
                      <div className="text-[11px] text-slate-500 dark:text-slate-400">
                        Actor: {log.user_email}
                      </div>
                    )}
                  </div>
                  <span className="shrink-0 text-[11px] text-slate-400">
                    {new Date(log.created_at).toLocaleString()}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>
    </div>
  );
}

export default function AdminPage() {
  return <AuthGuard>{(user) => <AdminConsole user={user} />}</AuthGuard>;
}
