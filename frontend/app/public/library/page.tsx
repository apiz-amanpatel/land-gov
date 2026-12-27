"use client";

import { useEffect, useState } from "react";
import { BookOpen, ExternalLink, FileText, X } from "lucide-react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface LibraryDoc {
  doc_id: string;
  title: string;
  doc_type: string;
  source_url: string | null;
  publication_date: string | null;
  data_source: string;
  badge: "REAL" | "DEMO";
}

interface OpenAlexPaper {
  paper_id: string;
  title: string;
  publication_year: number | null;
  authors: string | null;
  doi: string | null;
  landing_url: string | null;
  badge: "REAL" | "DEMO";
}

interface DocDetailResponse {
  notice: string;
  document: LibraryDoc & { summary_en?: string | null; summary_hi?: string | null };
  sections: { chunk_index: number; section_ref: string; content: string }[];
}

export default function PublicLibraryPage() {
  const [docs, setDocs] = useState<LibraryDoc[]>([]);
  const [papers, setPapers] = useState<OpenAlexPaper[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [activeDoc, setActiveDoc] = useState<DocDetailResponse | null>(null);
  const [docLoading, setDocLoading] = useState(false);
  const [docError, setDocError] = useState<string | null>(null);

  useEffect(() => {
    fetch(`${API_BASE}/api/v1/public/library`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((data) => {
        setDocs(data.documents || []);
        setPapers(data.openalex_papers || []);
      })
      .catch((err) => setError(err.message || "Failed to load library"))
      .finally(() => setLoading(false));
  }, []);

  const openDocument = async (docId: string) => {
    setDocLoading(true);
    setDocError(null);
    setActiveDoc(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/public/library/${encodeURIComponent(docId)}`);
      if (!res.ok) throw new Error(`Failed to open document (HTTP ${res.status})`);
      const data: DocDetailResponse = await res.json();
      setActiveDoc(data);
    } catch (err) {
      setDocError(err instanceof Error ? err.message : "Could not open document");
    } finally {
      setDocLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
          <BookOpen className="h-6 w-6 text-blue-600 dark:text-blue-400" />
          Public Research &amp; Policy Library
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Click any policy summary to read its indexed text, or open peer-reviewed OpenAlex papers directly via DOI.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 p-4 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
          {error}
        </div>
      )}

      {/* Platform Policy Summaries */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-3 text-base font-bold text-slate-900 dark:text-white">
          Platform Policy Summaries ({docs.length})
        </h2>

        {loading ? (
          <div className="space-y-2">
            {[1, 2, 3].map((i) => (
              <div key={i} className="h-10 animate-pulse rounded-lg bg-slate-100 dark:bg-slate-800" />
            ))}
          </div>
        ) : docs.length === 0 ? (
          <p className="text-sm text-slate-500">No public policy summaries available.</p>
        ) : (
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {docs.map((d) => (
              <li key={d.doc_id} className="py-2.5">
                <button
                  type="button"
                  onClick={() => openDocument(d.doc_id)}
                  className="flex w-full items-center justify-between gap-3 rounded-lg px-2 py-1.5 text-left transition hover:bg-slate-50 dark:hover:bg-slate-800/70"
                >
                  <div className="min-w-0 flex-1">
                    <span className="font-semibold text-slate-900 hover:text-blue-600 dark:text-slate-100 dark:hover:text-blue-400">
                      {d.title}
                    </span>{" "}
                    <span className="text-xs text-slate-500 dark:text-slate-400">
                      ({d.doc_type})
                    </span>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <span className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 dark:text-blue-400">
                      <FileText className="h-3.5 w-3.5" /> Read
                    </span>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                        d.badge === "REAL"
                          ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                          : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                      }`}
                    >
                      {d.badge}
                    </span>
                  </div>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* OpenAlex Peer-Reviewed Papers */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-3 text-base font-bold text-slate-900 dark:text-white">
          OpenAlex Peer-Reviewed Papers (REAL) ({papers.length})
        </h2>

        {loading ? (
          <div className="space-y-2">
            {[1, 2, 3].map((i) => (
              <div key={i} className="h-12 animate-pulse rounded-lg bg-slate-100 dark:bg-slate-800" />
            ))}
          </div>
        ) : papers.length === 0 ? (
          <p className="text-sm text-slate-500">No OpenAlex papers synced yet. Sync OpenAlex in Data Hub.</p>
        ) : (
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {papers.map((p) => {
              const href = p.doi || p.landing_url || "#";
              return (
                <li key={p.paper_id} className="py-3">
                  <a
                    href={href}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-start justify-between gap-3 rounded-lg px-2 py-1 transition hover:bg-slate-50 dark:hover:bg-slate-800/70"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="font-semibold text-slate-900 hover:text-blue-600 dark:text-slate-100 dark:hover:text-blue-400">
                        {p.title}
                      </div>
                      <div className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                        {p.authors || "Authors unavailable"} {p.publication_year ? `• ${p.publication_year}` : ""}
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <span className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 dark:text-blue-400">
                        Open <ExternalLink className="h-3.5 w-3.5" />
                      </span>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                          p.badge === "REAL"
                            ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                            : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                        }`}
                      >
                        {p.badge}
                      </span>
                    </div>
                  </a>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {/* Document Reader Modal */}
      {(docLoading || docError || activeDoc) && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="flex max-h-[85vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl dark:border-slate-700 dark:bg-slate-900">
            <div className="flex items-start justify-between gap-3 border-b border-slate-200 px-5 py-4 dark:border-slate-800">
              <div>
                <h3 className="text-base font-bold text-slate-900 dark:text-white">
                  {activeDoc?.document.title || (docLoading ? "Loading document..." : "Document")}
                </h3>
                {activeDoc && (
                  <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                    {activeDoc.document.doc_type} • Source: {activeDoc.document.data_source} ({activeDoc.document.badge})
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => {
                  setActiveDoc(null);
                  setDocError(null);
                }}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
                aria-label="Close document reader"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto p-5 text-sm leading-relaxed text-slate-700 dark:text-slate-200">
              {docLoading && <p className="text-slate-500">Loading document sections...</p>}
              {docError && (
                <div className="rounded-lg border border-red-300 bg-red-50 p-3 text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
                  {docError}
                </div>
              )}
              {activeDoc && (
                <>
                  {activeDoc.document.summary_en && (
                    <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-xs text-blue-900 dark:border-blue-800 dark:bg-blue-950/40 dark:text-blue-200">
                      <strong>Summary:</strong> {activeDoc.document.summary_en}
                    </div>
                  )}
                  {activeDoc.sections.length === 0 ? (
                    <p className="text-slate-500">
                      No indexed text chunks stored for this document yet.
                    </p>
                  ) : (
                    activeDoc.sections.map((sec) => (
                      <div key={sec.chunk_index} className="space-y-1">
                        <h4 className="text-xs font-bold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                          {sec.section_ref}
                        </h4>
                        <p className="whitespace-pre-wrap">{sec.content}</p>
                      </div>
                    ))
                  )}
                </>
              )}
            </div>

            {activeDoc?.document.source_url && (
              <div className="flex items-center justify-end border-t border-slate-200 px-5 py-3 dark:border-slate-800">
                <a
                  href={activeDoc.document.source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700"
                >
                  Open Official Source <ExternalLink className="h-3.5 w-3.5" />
                </a>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
