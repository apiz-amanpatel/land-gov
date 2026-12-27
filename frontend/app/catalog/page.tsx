"use client";

import { useEffect, useState } from "react";
import { Database, FileText, Hash } from "lucide-react";
import AuthGuard from "@/components/AuthGuard";
import { apiFetch } from "@/lib/api";
import type { UserProfile } from "@/lib/types";

interface DatasetItem {
  dataset_id: string;
  name: string;
  source: string;
  format: string;
  sha256: string;
  created_at: string;
}

interface DocumentItem {
  doc_id: string;
  title: string;
  doc_type: string;
  is_public: boolean;
  created_at: string;
}

function CatalogWorkspace({ user }: { user: UserProfile }) {
  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      apiFetch<DatasetItem[]>("/api/v1/datasets").catch(() => []),
      apiFetch<DocumentItem[]>("/api/v1/documents").catch(() => []),
    ]).then(([ds, docs]) => {
      setDatasets(ds);
      setDocuments(docs);
      setLoading(false);
    });
  }, []);

  if (loading) {
    return <div className="text-sm text-slate-500">Loading repository catalogues...</div>;
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-xl font-bold">Document Library &amp; Dataset Catalogue</h1>
        <p className="text-xs text-slate-500">
          Centralized repository with SHA-256 provenance verification • Role: {user.role}
        </p>
      </div>

      <section className="space-y-3">
        <h2 className="flex items-center gap-2 text-sm font-semibold">
          <Database className="h-4 w-4 text-blue-600" /> Spatial &amp; Tabular Datasets ({datasets.length})
        </h2>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
          {datasets.map((d) => (
            <div
              key={d.dataset_id}
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-semibold">{d.name}</span>
                <span className="rounded bg-blue-50 px-2 py-0.5 text-[10px] font-semibold text-blue-700 dark:bg-blue-950 dark:text-blue-300">
                  {d.format}
                </span>
              </div>
              <div className="mt-1 text-xs text-slate-500">Source: {d.source}</div>
              <div className="mt-3 flex items-center gap-1 rounded bg-slate-50 px-2 py-1 font-mono text-[10px] text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                <Hash className="h-3 w-3 shrink-0" />
                <span className="truncate">SHA-256: {d.sha256}</span>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="flex items-center gap-2 text-sm font-semibold">
          <FileText className="h-4 w-4 text-emerald-600" /> Indexed Legal &amp; Policy Documents ({documents.length})
        </h2>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {documents.map((doc) => (
            <div
              key={doc.doc_id}
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-semibold">{doc.title}</span>
                <span className="rounded bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300">
                  {doc.doc_type}
                </span>
              </div>
              <div className="mt-1.5 text-xs text-slate-500">
                Access: {doc.is_public ? "Public" : "Restricted (Authorized Roles)"}
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

export default function CatalogPage() {
  return <AuthGuard>{(user) => <CatalogWorkspace user={user} />}</AuthGuard>;
}
