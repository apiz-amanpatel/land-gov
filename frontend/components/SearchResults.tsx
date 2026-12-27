"use client";

import type { SearchResponse } from "@/lib/types";

interface SearchResultsProps {
  data: SearchResponse | null;
}

export default function SearchResults({ data }: SearchResultsProps) {
  if (!data) return null;

  return (
    <div className="space-y-4">
      {data.answer && (
        <div className="rounded-lg border border-blue-200 bg-blue-50 p-4 dark:border-blue-900 dark:bg-blue-950/40">
          <div className="text-xs font-semibold uppercase tracking-wide text-blue-700 dark:text-blue-400">
            Grounded Synthesis
          </div>
          <p className="mt-1 whitespace-pre-wrap text-sm text-slate-800 dark:text-slate-100">
            {data.answer}
          </p>
        </div>
      )}

      {data.results.length === 0 ? (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-center text-sm text-slate-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400">
          No matching passages found for &ldquo;{data.query}&rdquo;.
        </div>
      ) : (
        <div className="space-y-3">
          {data.results.map((item) => (
            <article
              key={item.chunk_id}
              className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  {item.title}
                </h3>
                <div className="flex items-center gap-2 text-xs">
                  {item.section_ref && (
                    <span className="rounded bg-blue-50 px-2 py-0.5 font-medium text-blue-700 dark:bg-blue-900/40 dark:text-blue-300">
                      {item.section_ref}
                    </span>
                  )}
                  <span className="text-slate-500 dark:text-slate-400">RRF: {item.score}</span>
                </div>
              </div>
              <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-700 dark:text-slate-300">
                {item.content}
              </p>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
