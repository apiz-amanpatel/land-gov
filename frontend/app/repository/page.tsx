"use client";

import { useEffect, useState } from "react";
import { BookMarked, FileText, Database, Tag } from "lucide-react";
import AuthGuard from "@/components/AuthGuard";
import { apiFetch, ApiError } from "@/lib/api";

interface DocItem {
  doc_id: string;
  title: string;
  doc_type: string;
  is_public: boolean;
  created_at: string;
}

interface DatasetItem {
  dataset_id: string;
  name: string;
  source: string;
  format: string;
  sha256: string;
  created_at: string;
}

function RepositoryContent() {
  const [docs, setDocs] = useState<DocItem[]>([]);
  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [filterType, setFilterType] = useState<string>("ALL");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiFetch<DocItem[]>("/api/v1/documents").catch(() => []),
      apiFetch<DatasetItem[]>("/api/v1/datasets").catch(() => []),
    ])
      .then(([d, ds]) => {
        setDocs(Array.isArray(d) ? d : []);
        setDatasets(Array.isArray(ds) ? ds : []);
      })
      .catch((err) => setError(err instanceof ApiError ? err.detail : "Failed to load repository"))
      .finally(() => setLoading(false));
  }, []);

  const filteredDocs = filterType === "ALL" ? docs : docs.filter((d) => d.doc_type === filterType);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
          <BookMarked className="h-6 w-6 text-blue-600 dark:text-blue-400" />
          Centralized Land Governance Repository
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Research papers, statutory acts, policy briefs, case studies, and SHA-256 verified spatial datasets for Indore District.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
          {error}
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {["ALL", "LEGAL_ACT", "POLICY_BRIEF", "RESEARCH_PAPER", "CASE_STUDY", "GAZETTE"].map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => setFilterType(t)}
            className={`inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-medium ${
              filterType === t
                ? "bg-blue-600 text-white"
                : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
            }`}
          >
            <Tag className="h-3 w-3" /> {t}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 flex items-center gap-2 text-base font-bold text-slate-900 dark:text-white">
            <FileText className="h-4 w-4 text-blue-600" /> Documents & Legal Corpus ({filteredDocs.length})
          </h2>
          {loading ? (
            <div className="h-32 animate-pulse rounded-lg bg-slate-100 dark:bg-slate-800" />
          ) : filteredDocs.length === 0 ? (
            <p className="text-sm text-slate-500 dark:text-slate-400">No documents match this filter.</p>
          ) : (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {filteredDocs.map((d) => (
                <li key={d.doc_id} className="py-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-slate-900 dark:text-slate-100">{d.title}</span>
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                      {d.doc_type}
                    </span>
                  </div>
                  <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    {d.is_public ? "Public" : "Restricted"} • {new Date(d.created_at).toLocaleDateString()}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 flex items-center gap-2 text-base font-bold text-slate-900 dark:text-white">
            <Database className="h-4 w-4 text-emerald-600" /> Spatial & Tabular Datasets ({datasets.length})
          </h2>
          {loading ? (
            <div className="h-32 animate-pulse rounded-lg bg-slate-100 dark:bg-slate-800" />
          ) : datasets.length === 0 ? (
            <p className="text-sm text-slate-500 dark:text-slate-400">No datasets uploaded yet.</p>
          ) : (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {datasets.map((ds) => (
                <li key={ds.dataset_id} className="py-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-slate-900 dark:text-slate-100">{ds.name}</span>
                    <span className="rounded bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
                      {ds.format}
                    </span>
                  </div>
                  <div className="mt-1 truncate text-xs text-slate-500 dark:text-slate-400">
                    Source: {ds.source} • SHA-256: {ds.sha256.slice(0, 16)}...
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}

export default function RepositoryPage() {
  return <AuthGuard>{() => <RepositoryContent />}</AuthGuard>;
}
