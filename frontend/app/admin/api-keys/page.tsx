"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Copy, ExternalLink, Globe, KeyRound, Plus, Trash2 } from "lucide-react";
import AuthGuard from "@/components/AuthGuard";
import { API_BASE_URL, ApiError, apiFetch } from "@/lib/api";

interface ApiKeyItem {
  key_id: string;
  name: string;
  key_prefix: string;
  scopes: string[];
  rate_limit_per_min: number;
  is_active: boolean;
  last_used_at?: string | null;
  created_at: string;
}

const ALL_SCOPES = [
  { id: "read:parcels", label: "read:parcels" },
  { id: "export:geojson", label: "export:geojson" },
  { id: "read:ogc", label: "read:ogc" },
];

function ApiKeysContent() {
  const [keys, setKeys] = useState<ApiKeyItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [name, setName] = useState("");
  const [scopes, setScopes] = useState<string[]>([
    "read:parcels",
    "export:geojson",
    "read:ogc",
  ]);
  const [rateLimit, setRateLimit] = useState(60);
  const [newlyCreatedSecret, setNewlyCreatedSecret] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadKeys = async () => {
    setLoading(true);
    try {
      const res = await apiFetch<{ keys: ApiKeyItem[] }>("/api/v1/api-keys");
      setKeys(res.keys || []);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load API keys");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadKeys();
  }, []);

  const toggleScope = (scopeId: string) => {
    setScopes((prev) =>
      prev.includes(scopeId) ? prev.filter((s) => s !== scopeId) : [...prev, scopeId]
    );
  };

  const handleCopy = (label: string, value: string) => {
    navigator.clipboard?.writeText(value);
    setCopied(label);
    setTimeout(() => setCopied(null), 1500);
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    if (scopes.length === 0) {
      setError("Select at least one API scope.");
      return;
    }
    setError(null);
    try {
      const res = await apiFetch<{ secret_key: string }>("/api/v1/api-keys", {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          scopes,
          rate_limit_per_min: rateLimit,
        }),
      });
      setNewlyCreatedSecret(res.secret_key);
      setName("");
      await loadKeys();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to create key");
    }
  };

  const handleRevoke = async (keyId: string) => {
    try {
      await apiFetch(`/api/v1/api-keys/${keyId}`, { method: "DELETE" });
      await loadKeys();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to revoke key");
    }
  };

  const ogcUrl = `${API_BASE_URL}/api/v1/ogc/collections/indore_parcels/items?limit=25`;
  const exportUrl = `${API_BASE_URL}/api/v1/exports/parcels.geojson?limit=100`;
  const curlSnippet = `curl -H "X-API-Key: YOUR_API_KEY" "${ogcUrl}"`;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
            <KeyRound className="h-6 w-6 text-blue-600 dark:text-blue-400" />
            API Keys, Rate Limits &amp; OGC Exports
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Create scoped REST API keys (Redis-rate-limited), inspect OGC API – Features collections, and export role-masked Indore GeoJSON.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            href="/admin"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            Back to Admin
          </Link>
          <a
            href={`${API_BASE_URL}/docs`}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white hover:bg-slate-800 dark:bg-slate-100 dark:text-slate-900"
          >
            <ExternalLink className="h-3.5 w-3.5" /> Swagger /docs
          </a>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
          {error}
        </div>
      )}

      {newlyCreatedSecret && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-400 bg-emerald-50 p-4 text-xs text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-200">
          <div className="break-all">
            <span className="font-bold">Copy your new key now (shown only once):</span>{" "}
            <code className="rounded bg-white/70 px-1.5 py-0.5 dark:bg-slate-900">
              {newlyCreatedSecret}
            </code>
          </div>
          <button
            type="button"
            onClick={() => handleCopy("secret", newlyCreatedSecret)}
            className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-emerald-700 px-2.5 py-1.5 text-white hover:bg-emerald-800"
          >
            <Copy className="h-3.5 w-3.5" /> {copied === "secret" ? "Copied!" : "Copy"}
          </button>
        </div>
      )}

      <form
        onSubmit={handleCreate}
        className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="flex flex-wrap items-end gap-3">
          <label className="min-w-[220px] flex-1 text-xs font-medium text-slate-700 dark:text-slate-300">
            Key Name
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., QGIS OGC Reader"
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </label>
          <label className="w-44 text-xs font-medium text-slate-700 dark:text-slate-300">
            Rate Limit (req/min)
            <input
              type="number"
              min={5}
              max={1000}
              value={rateLimit}
              onChange={(e) => setRateLimit(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </label>
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
          >
            <Plus className="h-4 w-4" /> Create Key
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-xs">
          <span className="font-medium text-slate-600 dark:text-slate-400">Scopes:</span>
          {ALL_SCOPES.map((s) => (
            <label
              key={s.id}
              className="inline-flex cursor-pointer items-center gap-1.5 text-slate-700 dark:text-slate-300"
            >
              <input
                type="checkbox"
                checked={scopes.includes(s.id)}
                onChange={() => toggleScope(s.id)}
                className="rounded border-slate-300"
              />
              <code>{s.label}</code>
            </label>
          ))}
        </div>
      </form>

      <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        {loading ? (
          <div className="space-y-2">
            {[1, 2].map((i) => (
              <div key={i} className="h-9 animate-pulse rounded bg-slate-100 dark:bg-slate-800" />
            ))}
          </div>
        ) : keys.length === 0 ? (
          <p className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">
            No API keys yet. Create one above to query OGC endpoints or download GeoJSON programmatically.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                  <th className="py-2 pr-4">Name</th>
                  <th className="py-2 pr-4">Prefix</th>
                  <th className="py-2 pr-4">Scopes</th>
                  <th className="py-2 pr-4">Rate Limit</th>
                  <th className="py-2 pr-4">Last Used</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {keys.map((k) => (
                  <tr key={k.key_id}>
                    <td className="py-2.5 pr-4 font-semibold text-slate-900 dark:text-slate-100">
                      {k.name}
                    </td>
                    <td className="py-2.5 pr-4 font-mono">{k.key_prefix}...</td>
                    <td className="py-2.5 pr-4">{k.scopes.join(", ")}</td>
                    <td className="py-2.5 pr-4">{k.rate_limit_per_min}/min</td>
                    <td className="py-2.5 pr-4 text-slate-500 dark:text-slate-400">
                      {k.last_used_at ? new Date(k.last_used_at).toLocaleString() : "Never"}
                    </td>
                    <td className="py-2.5 pr-4">
                      <span
                        className={`rounded px-2 py-0.5 text-[10px] font-semibold ${
                          k.is_active
                            ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300"
                            : "bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                        }`}
                      >
                        {k.is_active ? "ACTIVE" : "REVOKED"}
                      </span>
                    </td>
                    <td className="py-2.5">
                      {k.is_active && (
                        <button
                          type="button"
                          onClick={() => handleRevoke(k.key_id)}
                          className="inline-flex items-center gap-1 text-red-600 hover:underline dark:text-red-400"
                        >
                          <Trash2 className="h-3.5 w-3.5" /> Revoke
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* OGC API - Features & GeoJSON Export Reference */}
      <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900 dark:text-white">
          <Globe className="h-4 w-4 text-blue-600 dark:text-blue-400" />
          OGC API – Features &amp; Role-Masked GeoJSON Endpoints
        </h2>
        <div className="grid gap-3 text-xs md:grid-cols-2">
          <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
            <div className="font-semibold text-slate-800 dark:text-slate-200">
              OGC Items (<code>read:ogc</code>)
            </div>
            <div className="mt-1 break-all font-mono text-[11px] text-slate-600 dark:text-slate-400">
              {ogcUrl}
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
            <div className="font-semibold text-slate-800 dark:text-slate-200">
              GeoJSON Export (<code>export:geojson</code>)
            </div>
            <div className="mt-1 break-all font-mono text-[11px] text-slate-600 dark:text-slate-400">
              {exportUrl}
            </div>
          </div>
        </div>
        <div className="flex items-center justify-between gap-2 rounded-lg bg-slate-950 p-3 font-mono text-[11px] text-slate-100">
          <code className="break-all">{curlSnippet}</code>
          <button
            type="button"
            onClick={() => handleCopy("curl", curlSnippet)}
            className="inline-flex shrink-0 items-center gap-1 rounded bg-slate-800 px-2 py-1 text-[11px] hover:bg-slate-700"
          >
            <Copy className="h-3 w-3" /> {copied === "curl" ? "Copied" : "Copy"}
          </button>
        </div>
        <p className="text-[11px] text-slate-500 dark:text-slate-400">
          All exports preserve the API key owner&apos;s RBAC masking rules (disputes return{" "}
          <code>&quot;hidden for your role&quot;</code> for <code>PUBLIC</code> and{" "}
          <code>INDUSTRY_EXPERT</code> accounts).
        </p>
      </section>
    </div>
  );
}

export default function ApiKeysPage() {
  return <AuthGuard>{() => <ApiKeysContent />}</AuthGuard>;
}
