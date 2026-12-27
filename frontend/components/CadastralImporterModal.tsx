"use client";

import { useState } from "react";
import { Upload, CheckCircle2, AlertTriangle, X } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";

interface PreviewResponse {
  total_uploaded: number;
  valid_count: number;
  rejected_count: number;
  rejected: { index: number; reason: string }[];
  preview_geojson: { type: "FeatureCollection"; features: Record<string, unknown>[] };
}

export default function CadastralImporterModal({
  onClose,
  onImported,
}: {
  onClose: () => void;
  onImported: () => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [village, setVillage] = useState("Rau");
  const [srid, setSrid] = useState("4326");
  const [source, setSource] = useState("Digitized Official Village Map (Indore)");
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const handlePreview = async () => {
    if (!file) return;
    setLoading(true);
    setError(null);
    setMessage(null);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("source_srid", srid);
      form.append("default_village", village);
      const token = localStorage.getItem("landgov_token") || "";
      const base = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
      const res = await fetch(`${base}/api/v1/parcels/import/preview`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: form,
      });
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}));
        throw new Error(errBody.detail || `Preview failed (${res.status})`);
      }
      const data: PreviewResponse = await res.json();
      setPreview(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preview failed");
    } finally {
      setLoading(false);
    }
  };

  const handleCommit = async () => {
    if (!preview || preview.valid_count === 0) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<{ saved: number; skipped: number }>(
        "/api/v1/parcels/import/commit",
        {
          method: "POST",
          body: JSON.stringify({
            features: preview.preview_geojson.features,
            source_srid: 4326,
            data_source: source,
          }),
        }
      );
      setMessage(`Saved ${res.saved} registered parcels (${res.skipped} skipped).`);
      onImported();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Commit failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-xs">
      <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-5 shadow-xl dark:border-slate-700 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-200 pb-3 dark:border-slate-800">
          <h2 className="flex items-center gap-2 text-base font-bold text-slate-900 dark:text-white">
            <Upload className="h-4 w-4 text-blue-600" />
            Import Indore Cadastral Map (GeoJSON / Shapefile ZIP)
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-4 space-y-3 text-sm">
          <div className="grid grid-cols-2 gap-3">
            <label className="block">
              <span className="text-xs font-medium text-slate-600 dark:text-slate-300">
                Default Village
              </span>
              <input
                type="text"
                value={village}
                onChange={(e) => setVillage(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
              />
            </label>
            <label className="block">
              <span className="text-xs font-medium text-slate-600 dark:text-slate-300">
                Source SRID (reprojects to 4326)
              </span>
              <input
                type="number"
                value={srid}
                onChange={(e) => setSrid(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
              />
            </label>
          </div>

          <label className="block">
            <span className="text-xs font-medium text-slate-600 dark:text-slate-300">
              Data Source / Provenance
            </span>
            <input
              type="text"
              value={source}
              onChange={(e) => setSource(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
          </label>

          <input
            type="file"
            accept=".geojson,.json,.zip"
            onChange={(e) => {
              setFile(e.target.files?.[0] || null);
              setPreview(null);
            }}
            className="block w-full rounded-lg border border-dashed border-slate-300 p-3 text-xs dark:border-slate-700"
          />

          {error && (
            <div className="rounded-lg border border-red-300 bg-red-50 p-2.5 text-xs text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
              {error}
            </div>
          )}

          {message && (
            <div className="rounded-lg border border-emerald-300 bg-emerald-50 p-2.5 text-xs text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-300">
              {message}
            </div>
          )}

          {preview && (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs dark:border-slate-800 dark:bg-slate-950">
              <div className="flex items-center gap-4 font-medium">
                <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400">
                  <CheckCircle2 className="h-3.5 w-3.5" /> Valid: {preview.valid_count}
                </span>
                <span className="inline-flex items-center gap-1 text-amber-600 dark:text-amber-400">
                  <AlertTriangle className="h-3.5 w-3.5" /> Rejected: {preview.rejected_count}
                </span>
              </div>
              {preview.rejected.length > 0 && (
                <ul className="mt-2 max-h-24 list-disc space-y-0.5 overflow-y-auto pl-4 text-slate-600 dark:text-slate-400">
                  {preview.rejected.slice(0, 5).map((r) => (
                    <li key={r.index}>
                      Feature #{r.index + 1}: {r.reason}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={handlePreview}
              disabled={!file || loading}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              {loading ? "Validating..." : "Validate & Preview"}
            </button>
            <button
              type="button"
              onClick={handleCommit}
              disabled={!preview || preview.valid_count === 0 || loading}
              className="rounded-lg bg-blue-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              Save Valid Parcels
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
