"use client";

import { useState } from "react";
import { Sparkles, TrendingUp, Languages, BookOpen } from "lucide-react";
import AuthGuard from "@/components/AuthGuard";
import { apiFetch, ApiError } from "@/lib/api";

interface Citation {
  doc_id: string;
  title: string;
  doc_type: string;
  section_ref?: string | null;
  relevance: number;
  excerpt: string;
}

interface SynthResponse {
  mode: string;
  sufficient_evidence: boolean;
  answer: string;
  citations: Citation[];
  disclaimer?: string;
}

function AssistantContent() {
  const [question, setQuestion] = useState("What does RFCTLARR 2013 require for Social Impact Assessment?");
  const [synth, setSynth] = useState<SynthResponse | null>(null);
  const [village, setVillage] = useState("Rau");
  const [forecast, setForecast] = useState<Record<string, unknown> | null>(null);
  const [ulpin, setUlpin] = useState("23000000000001");
  const [lang, setLang] = useState<"en" | "hi">("en");
  const [summaryText, setSummaryText] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runSynthesis = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<SynthResponse>("/api/v1/assistant/synthesize", {
        method: "POST",
        body: JSON.stringify({ question, top_k: 5 }),
      });
      setSynth(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Synthesis failed");
    } finally {
      setLoading(false);
    }
  };

  const runForecast = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<Record<string, unknown>>("/api/v1/assistant/forecast", {
        method: "POST",
        body: JSON.stringify({ village, horizon_years: 3 }),
      });
      setForecast(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Forecast failed");
    } finally {
      setLoading(false);
    }
  };

  const runSummary = async (selectedLang: "en" | "hi") => {
    setLang(selectedLang);
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<{ summary: string }>(
        `/api/v1/summaries/parcel/${encodeURIComponent(ulpin)}?lang=${selectedLang}`
      );
      setSummaryText(res.summary);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Summary failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
          <Sparkles className="h-6 w-6 text-blue-600 dark:text-blue-400" />
          AI Research Assistant (Indore District)
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Literature synthesis with document citations, transparent NDVI trend forecasting, and Hindi/English plain-language parcel summaries. Uses your .env LLM key when set, with an offline no-key extractive fallback.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2.5 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
          {error}
        </div>
      )}

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-3 flex items-center gap-2 text-base font-bold text-slate-900 dark:text-white">
          <BookOpen className="h-4 w-4 text-blue-600" /> Literature Synthesis (Grounded Citations)
        </h2>
        <form onSubmit={runSynthesis} className="flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            placeholder="Ask a legal or policy question grounded in stored documents..."
          />
          <button
            type="submit"
            disabled={loading}
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            Synthesize
          </button>
        </form>

        {synth && (
          <div className="mt-4 space-y-3">
            <div className="flex items-center gap-2 text-xs">
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 font-semibold text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                Mode: {synth.mode}
              </span>
              <span
                className={`rounded-full px-2.5 py-0.5 font-semibold ${
                  synth.sufficient_evidence
                    ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                    : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                }`}
              >
                {synth.sufficient_evidence ? "Grounded" : "Not enough evidence"}
              </span>
            </div>
            <pre className="whitespace-pre-wrap rounded-xl bg-slate-50 p-4 font-sans text-sm text-slate-800 dark:bg-slate-950 dark:text-slate-200">
              {synth.answer}
            </pre>
            {synth.citations.length > 0 && (
              <div className="space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Cited Repository Sources
                </h3>
                {synth.citations.map((c, idx) => (
                  <div
                    key={`${c.doc_id}-${idx}`}
                    className="rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-800"
                  >
                    <div className="font-semibold text-slate-900 dark:text-slate-100">
                      [{idx + 1}] {c.title} • {c.doc_type}
                    </div>
                    <p className="mt-1 text-slate-600 dark:text-slate-400">{c.excerpt}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 flex items-center gap-2 text-base font-bold text-slate-900 dark:text-white">
            <TrendingUp className="h-4 w-4 text-emerald-600" /> Simple NDVI Trend Forecast
          </h2>
          <div className="flex gap-2">
            <input
              type="text"
              value={village}
              onChange={(e) => setVillage(e.target.value)}
              className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
              placeholder="Village (e.g. Rau)"
            />
            <button
              type="button"
              onClick={runForecast}
              disabled={loading}
              className="rounded-lg bg-emerald-600 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-emerald-700"
            >
              Forecast 3 yrs
            </button>
          </div>
          {forecast && (
            <pre className="mt-3 max-h-56 overflow-auto rounded-lg bg-slate-50 p-3 text-xs text-slate-800 dark:bg-slate-950 dark:text-slate-200">
              {JSON.stringify(forecast, null, 2)}
            </pre>
          )}
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 flex items-center gap-2 text-base font-bold text-slate-900 dark:text-white">
            <Languages className="h-4 w-4 text-indigo-600" /> Plain-Language Parcel Summary (EN / हिंदी)
          </h2>
          <div className="flex gap-2">
            <input
              type="text"
              value={ulpin}
              onChange={(e) => setUlpin(e.target.value)}
              className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
              placeholder="ULPIN (e.g. 23000000000001)"
            />
            <button
              type="button"
              onClick={() => runSummary("en")}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
                lang === "en" ? "bg-blue-600 text-white" : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-200"
              }`}
            >
              English
            </button>
            <button
              type="button"
              onClick={() => runSummary("hi")}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
                lang === "hi" ? "bg-blue-600 text-white" : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-200"
              }`}
            >
              हिंदी
            </button>
          </div>
          {summaryText && (
            <p className="mt-3 rounded-lg bg-slate-50 p-3 text-sm leading-relaxed text-slate-800 dark:bg-slate-950 dark:text-slate-200">
              {summaryText}
            </p>
          )}
        </section>
      </div>
    </div>
  );
}

export default function AssistantPage() {
  return <AuthGuard>{() => <AssistantContent />}</AuthGuard>;
}
