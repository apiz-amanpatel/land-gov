"use client";

import { useEffect, useState } from "react";
import { Lightbulb, MapPin, Send, Award } from "lucide-react";
import AuthGuard from "@/components/AuthGuard";
import { apiFetch, ApiError } from "@/lib/api";

interface ProgramItem {
  program_id: string;
  title: string;
  program_type: string;
  description: string;
  funding_inr: number;
  status: string;
  village: string;
  deadline: string | null;
  application_count: number;
  badge: "REAL" | "DEMO";
}

function InnovationContent() {
  const [programs, setPrograms] = useState<ProgramItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [teamName, setTeamName] = useState("");
  const [proposal, setProposal] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadPrograms = async () => {
    setLoading(true);
    try {
      const res = await apiFetch<{ programs: ProgramItem[] }>("/api/v1/innovation/programs");
      setPrograms(res.programs || []);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load innovation programs");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPrograms();
  }, []);

  const handleApply = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedId || !teamName.trim() || !proposal.trim()) return;
    setError(null);
    setMessage(null);
    try {
      await apiFetch(`/api/v1/innovation/programs/${selectedId}/apply`, {
        method: "POST",
        body: JSON.stringify({
          team_name: teamName.trim(),
          proposal_summary: proposal.trim(),
        }),
      });
      setMessage("Application submitted successfully.");
      setTeamName("");
      setProposal("");
      setSelectedId(null);
      await loadPrograms();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Application submission failed");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
          <Lightbulb className="h-6 w-6 text-amber-500" />
          Indore Land Governance Innovation Portal
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Hackathons, research grants, pilot projects, and competitions across Indore District. Submit proposals, track review scores, and inspect pilot site locations.
        </p>
      </div>

      {message && (
        <div className="rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-300">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2.5 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <div
              key={i}
              className="h-48 animate-pulse rounded-xl border border-slate-200 bg-slate-100 dark:border-slate-800 dark:bg-slate-900"
            />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {programs.map((p) => (
            <div
              key={p.program_id}
              className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900"
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="rounded-full bg-blue-100 px-2.5 py-0.5 text-[10px] font-bold text-blue-800 dark:bg-blue-950 dark:text-blue-300">
                    {p.program_type}
                  </span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                      p.badge === "REAL"
                        ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                        : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                    }`}
                  >
                    {p.badge}
                  </span>
                </div>
                <h2 className="mt-2.5 font-bold text-slate-900 dark:text-white">{p.title}</h2>
                <p className="mt-1.5 text-xs text-slate-600 dark:text-slate-300">{p.description}</p>

                <div className="mt-3 space-y-1 text-xs text-slate-500 dark:text-slate-400">
                  <div className="flex items-center gap-1">
                    <MapPin className="h-3.5 w-3.5 text-emerald-600" /> Pilot Site: {p.village}, Indore
                  </div>
                  <div className="flex items-center gap-1">
                    <Award className="h-3.5 w-3.5 text-amber-500" /> Funding: ₹
                    {(p.funding_inr / 100000).toFixed(1)} Lakh
                  </div>
                  <div>
                    Applications: {p.application_count} • Status: {p.status}
                  </div>
                </div>
              </div>

              <button
                type="button"
                onClick={() => setSelectedId(p.program_id)}
                className="mt-4 inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-blue-600 px-3 py-2 text-xs font-semibold text-white hover:bg-blue-700"
              >
                <Send className="h-3.5 w-3.5" /> Apply Now
              </button>
            </div>
          ))}
        </div>
      )}

      {selectedId && (
        <form
          onSubmit={handleApply}
          className="rounded-xl border border-blue-300 bg-white p-5 shadow-sm dark:border-blue-800 dark:bg-slate-900"
        >
          <h3 className="mb-3 text-base font-bold text-slate-900 dark:text-white">
            Submit Proposal Application
          </h3>
          <div className="space-y-3">
            <input
              type="text"
              required
              placeholder="Team / Organization Name"
              value={teamName}
              onChange={(e) => setTeamName(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
            <textarea
              required
              rows={3}
              placeholder="Describe your methodology, Indore pilot scope, and expected governance impact..."
              value={proposal}
              onChange={(e) => setProposal(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
            <div className="flex gap-2">
              <button
                type="submit"
                className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700"
              >
                Submit Application
              </button>
              <button
                type="button"
                onClick={() => setSelectedId(null)}
                className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-medium text-slate-600 dark:border-slate-700 dark:text-slate-300"
              >
                Cancel
              </button>
            </div>
          </div>
        </form>
      )}
    </div>
  );
}

export default function InnovationPage() {
  return <AuthGuard>{() => <InnovationContent />}</AuthGuard>;
}
