"use client";

import { useState } from "react";
import { Download, Upload, AlertCircle, CheckCircle2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { getToken } from "@/lib/auth";

interface ValidationResult {
  total: number;
  valid_count: number;
  error_count: number;
  errors: { index: number; error: string }[];
  preview: GeoJSON.FeatureCollection;
}

interface GeoJsonImportExportPanelProps {
  selectedUlpins: string[];
  onPreviewGeoJson?: (fc: GeoJSON.FeatureCollection) => void;
}

export default function GeoJsonImportExportPanel({
  selectedUlpins,
  onPreviewGeoJson,
}: GeoJsonImportExportPanelProps) {
  const [validation, setValidation] = useState<ValidationResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handleFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const text = await file.text();
      const parsed = JSON.parse(text);
      const res = await apiFetch<ValidationResult>("/api/v1/spatial/validate-geojson", {
        method: "POST",
        body: JSON.stringify({ geojson: parsed }),
      });
      setValidation(res);
      if (res.valid_count > 0) {
        onPreviewGeoJson?.(res.preview);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to validate GeoJSON");
    } finally {
      setBusy(false);
    }
  };

  const handleExport = async (format: "geojson" | "csv") => {
    if (selectedUlpins.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      const token = getToken() || "";
      const base = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
      const resp = await fetch(`${base}/api/v1/spatial/export`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ ulpins: selectedUlpins, format }),
      });
      if (!resp.ok) throw new Error(`Export failed (${resp.status})`);
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = format === "csv" ? "parcels_export.csv" : "parcels_export.geojson";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900">
      <div className="text-sm font-semibold">GeoJSON Import &amp; Selection Export</div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800">
          <Upload className="h-3.5 w-3.5" />
          Upload GeoJSON
          <input
            type="file"
            accept=".geojson,.json,application/geo+json,application/json"
            onChange={handleFile}
            className="hidden"
          />
        </label>

        <button
          type="button"
          disabled={busy || selectedUlpins.length === 0}
          onClick={() => handleExport("geojson")}
          className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-40"
        >
          <Download className="h-3.5 w-3.5" /> GeoJSON ({selectedUlpins.length})
        </button>

        <button
          type="button"
          disabled={busy || selectedUlpins.length === 0}
          onClick={() => handleExport("csv")}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-50 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
        >
          <Download className="h-3.5 w-3.5" /> CSV
        </button>
      </div>

      {error && (
        <div className="mt-2 flex items-center gap-1.5 text-xs text-red-600">
          <AlertCircle className="h-3.5 w-3.5" /> {error}
        </div>
      )}

      {validation && (
        <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs dark:border-slate-800 dark:bg-slate-800/50">
          <div className="flex items-center gap-1.5 font-medium">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
            Validated {validation.valid_count} / {validation.total} features ({validation.error_count} errors)
          </div>
          {validation.errors.length > 0 && (
            <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-[11px] text-red-600 dark:text-red-400">
              {validation.errors.slice(0, 5).map((e) => (
                <li key={e.index}>
                  Feature #{e.index}: {e.error}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
