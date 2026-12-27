"use client";

import { useState } from "react";
import AuthGuard from "@/components/AuthGuard";
import SearchResults from "@/components/SearchResults";
import { ApiError, apiFetch } from "@/lib/api";
import type { SearchResponse } from "@/lib/types";

function SearchWorkspace() {
  const [query, setQuery] = useState("social impact assessment");
  const [data, setData] = useState<SearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<SearchResponse>(
        `/api/v1/search?q=${encodeURIComponent(query.trim())}&top_k=5`
      );
      setData(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Search failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900 dark:text-white">
          Legal &amp; Policy Hybrid Search
        </h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Combines pgvector cosine similarity and BM25Okapi via Reciprocal Rank
          Fusion.
        </p>
      </div>

      <form onSubmit={handleSearch} className="flex gap-2">
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search statutes, e.g. social impact assessment..."
          className="flex-1 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
        />
        <button
          type="submit"
          disabled={loading}
          className="rounded-lg bg-blue-600 px-5 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {loading ? "Searching..." : "Search"}
        </button>
      </form>

      {error && (
        <div className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <SearchResults data={data} />
    </div>
  );
}

export default function SearchPage() {
  return <AuthGuard>{() => <SearchWorkspace />}</AuthGuard>;
}
