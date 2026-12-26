"use client";

import { useEffect, useState } from "react";
import AuthGuard from "@/components/AuthGuard";
import { ApiError, apiFetch } from "@/lib/api";
import type { UserProfile } from "@/lib/types";

interface Workspace {
  workspace_id: string;
  name: string;
  description: string | null;
  owner_id: string;
  created_at: string;
}

const CREATE_ROLES = new Set([
  "RESEARCHER",
  "POLICYMAKER",
  "GOVT_OFFICIAL",
  "INSTITUTE",
]);

function WorkspacesView({ user }: { user: UserProfile }) {
  const [items, setItems] = useState<Workspace[]>([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadWorkspaces() {
    setLoading(true);
    try {
      const data = await apiFetch<Workspace[]>("/api/v1/workspaces");
      setItems(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load workspaces");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadWorkspaces();
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      await apiFetch<Workspace>("/api/v1/workspaces", {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          description: description.trim() || null,
        }),
      });
      setName("");
      setDescription("");
      await loadWorkspaces();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to create workspace");
    } finally {
      setSubmitting(false);
    }
  }

  const canCreate = CREATE_ROLES.has(user.role);

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900">
          Collaborative Workspaces
        </h1>
        <p className="text-xs text-slate-500">
          Shared research sandboxes for linking documents, datasets, and policy
          simulations.
        </p>
      </div>

      {canCreate ? (
        <form
          onSubmit={handleCreate}
          className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
        >
          <h2 className="text-sm font-semibold text-slate-800">
            Create New Workspace
          </h2>
          <input
            type="text"
            required
            placeholder="Workspace name (e.g., Indore Bypass Study)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
          />
          <textarea
            placeholder="Optional description..."
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            rows={2}
            className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={submitting}
            className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {submitting ? "Creating..." : "Create Workspace"}
          </button>
        </form>
      ) : (
        <div className="rounded border border-slate-200 bg-white p-3 text-xs text-slate-600">
          Your role ({user.role}) cannot create new workspaces, but you can view
          any workspace you are invited to.
        </div>
      )}

      {error && (
        <div className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="text-sm text-slate-500">Loading workspaces...</div>
      ) : items.length === 0 ? (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
          No workspaces yet.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {items.map((ws) => (
            <div
              key={ws.workspace_id}
              className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
            >
              <h3 className="text-sm font-semibold text-slate-900">{ws.name}</h3>
              {ws.description && (
                <p className="mt-1 text-xs text-slate-600">{ws.description}</p>
              )}
              <div className="mt-3 text-[11px] text-slate-400">
                ID: {ws.workspace_id}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function WorkspacesPage() {
  return <AuthGuard>{(user) => <WorkspacesView user={user} />}</AuthGuard>;
}
