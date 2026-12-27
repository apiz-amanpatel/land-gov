"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  ExternalLink,
  FileSpreadsheet,
  FileText,
  History,
  Printer,
  Upload,
  XCircle,
} from "lucide-react";
import AuthGuard from "@/components/AuthGuard";
import { useLanguage } from "@/components/LanguageProvider";
import { API_BASE_URL, ApiError, apiFetch } from "@/lib/api";
import { getToken } from "@/lib/auth";
import type { UserProfile } from "@/lib/types";

interface LandRecord {
  record_id: string;
  ulpin: string;
  village: string;
  khasra_number: string;
  khata_number: string;
  owner_count: number;
  land_use: string;
  area_hectares: number;
  mutation_status: string;
  mutation_note: string | null;
  diversion_status: string;
  encumbrance_notes: string;
  revenue_court_status: string;
  land_revenue_dues_inr: number;
  source: string;
  badge: "REAL" | "DEMO";
  workflow_status: string;
  maker_id: string | null;
  checker_id: string | null;
  reviewer_note: string | null;
  version: number;
  approved_at: string | null;
  official_links: { mp_bhulekh: string; igrmp_registration: string; ecourts: string };
  certification_notice: string;
}

interface RecordHistoryItem {
  history_id: number;
  version: number;
  approved_by: string | null;
  approved_at: string | null;
  snapshot: Record<string, unknown>;
}

function LandRecordsContent({ user }: { user: UserProfile }) {
  const { t } = useLanguage();
  const [records, setRecords] = useState<LandRecord[]>([]);
  const [canEdit, setCanEdit] = useState(false);
  const [villageFilter, setVillageFilter] = useState("");
  const [selected, setSelected] = useState<LandRecord | null>(null);
  const [history, setHistory] = useState<RecordHistoryItem[]>([]);
  const [viewMode, setViewMode] = useState<"khasra" | "b1">("khasra");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Maker entry form state
  const [village, setVillage] = useState("Rau");
  const [khasra, setKhasra] = useState("");
  const [khata, setKhata] = useState("");
  const [areaHa, setAreaHa] = useState("1.25");
  const [landUse, setLandUse] = useState("AGRICULTURAL");
  const [mutationStatus, setMutationStatus] = useState("NONE");
  const [diversionStatus, setDiversionStatus] = useState("AGRICULTURAL");
  const [revenueStatus, setRevenueStatus] = useState("CLEAR");
  const [duesInr, setDuesInr] = useState("0");
  const [source, setSource] = useState("");

  const loadRecords = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const qs = villageFilter.trim()
        ? `?village=${encodeURIComponent(villageFilter.trim())}`
        : "";
      const res = await apiFetch<{ can_edit: boolean; records: LandRecord[] }>(
        `/api/v1/land-records${qs}`
      );
      setRecords(res.records || []);
      setCanEdit(res.can_edit);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load land records");
    } finally {
      setLoading(false);
    }
  }, [villageFilter]);

  useEffect(() => {
    loadRecords();
  }, [loadRecords]);

  const openDetail = async (rec: LandRecord) => {
    setSelected(rec);
    try {
      const detail = await apiFetch<{ record: LandRecord; history: RecordHistoryItem[] }>(
        `/api/v1/land-records/${rec.record_id}`
      );
      setSelected(detail.record);
      setHistory(detail.history || []);
    } catch {
      setHistory([]);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiFetch("/api/v1/land-records", {
        method: "POST",
        body: JSON.stringify({
          village: village.trim(),
          khasra_number: khasra.trim(),
          khata_number: khata.trim() || undefined,
          area_hectares: Number(areaHa),
          land_use: landUse,
          mutation_status: mutationStatus,
          diversion_status: diversionStatus,
          revenue_court_status: revenueStatus,
          land_revenue_dues_inr: Number(duesInr),
          source: source.trim(),
          is_demo: false,
        }),
      });
      setNotice("Entry submitted to maker-checker queue (PENDING_APPROVAL). A different checker must approve it.");
      setKhasra("");
      setSource("");
      await loadRecords();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to submit record");
    }
  };

  const handleCsvImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setNotice(null);
    const form = new FormData();
    form.append("file", file);
    try {
      const token = getToken();
      const res = await fetch(`${API_BASE_URL}/api/v1/land-records/import-csv`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: form,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "CSV import failed");
      setNotice(`Imported ${data.inserted} record(s) as PENDING_APPROVAL (${data.errors?.length || 0} row errors).`);
      await loadRecords();
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV import failed");
    } finally {
      e.target.value = "";
    }
  };

  const handleReview = async (recordId: string, decision: "APPROVE" | "REJECT") => {
    setError(null);
    setNotice(null);
    try {
      await apiFetch(`/api/v1/land-records/${recordId}/review`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          reviewer_note: `${decision} by ${user.full_name}`,
        }),
      });
      setNotice(`Record ${decision === "APPROVE" ? "approved & versioned" : "rejected"}.`);
      await loadRecords();
      if (selected?.record_id === recordId) {
        const detail = await apiFetch<{ record: LandRecord; history: RecordHistoryItem[] }>(
          `/api/v1/land-records/${recordId}`
        );
        setSelected(detail.record);
        setHistory(detail.history || []);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Review failed");
    }
  };

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2.5 text-xs font-semibold text-red-900 dark:border-red-800/70 dark:bg-[#241818] dark:text-red-200">
        {t(
          "NOT A CERTIFIED COPY — Academic prototype display only. Obtain official certified Khasra / B-1 copies from MP Bhulekh, IGRMP, or eCourts India.",
          "प्रमाणित प्रति नहीं (NOT A CERTIFIED COPY) — केवल शैक्षणिक प्रोटोटाइप। आधिकारिक प्रमाणित खसरा / B-1 प्रति MP Bhulekh, IGRMP, या eCourts India से प्राप्त करें।"
        )}
      </div>

      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
            <FileText className="h-6 w-6 text-neutral-800 dark:text-neutral-200" />
            {t("Land Records — Khasra & B-1 Style View", "भू-अभिलेख — खसरा एवं B-1 दृश्य")}
          </h1>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            {t(
              "Entries require official maker submission and independent checker approval before public visibility.",
              "सार्वजनिक दृश्य से पहले आधिकारिक प्रविष्टि एवं स्वतंत्र चेकर स्वीकृति आवश्यक है।"
            )}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <input
            type="text"
            value={villageFilter}
            onChange={(e) => setVillageFilter(e.target.value)}
            placeholder={t("Filter village...", "गाँव खोजें...")}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
          />
          <Link
            href="/public/map"
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
          >
            {t("Village Map", "ग्राम मानचित्र")}
          </Link>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-2 text-xs text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2 text-xs text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-200">
          {notice}
        </div>
      )}

      {/* Official Entry & CSV Import */}
      {canEdit && (
        <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-bold">Official Entry (Maker → Pending Checker Approval)</h2>
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800">
              <FileSpreadsheet className="h-3.5 w-3.5 text-emerald-600" />
              <Upload className="h-3.5 w-3.5" /> Import CSV
              <input type="file" accept=".csv" onChange={handleCsvImport} className="hidden" />
            </label>
          </div>
          <form onSubmit={handleCreate} className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-5">
            <input required value={village} onChange={(e) => setVillage(e.target.value)} placeholder="Village" className="rounded-lg border border-slate-300 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
            <input required value={khasra} onChange={(e) => setKhasra(e.target.value)} placeholder="Khasra No." className="rounded-lg border border-slate-300 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
            <input value={khata} onChange={(e) => setKhata(e.target.value)} placeholder="Khata (B-1)" className="rounded-lg border border-slate-300 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
            <input required type="number" step="0.0001" min="0.0001" value={areaHa} onChange={(e) => setAreaHa(e.target.value)} placeholder="Area (ha)" className="rounded-lg border border-slate-300 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
            <select value={landUse} onChange={(e) => setLandUse(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800">
              <option value="AGRICULTURAL">AGRICULTURAL</option>
              <option value="RESIDENTIAL">RESIDENTIAL</option>
              <option value="COMMERCIAL">COMMERCIAL</option>
              <option value="PERI_URBAN">PERI_URBAN</option>
            </select>
            <select value={mutationStatus} onChange={(e) => setMutationStatus(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800">
              <option value="NONE">Mutation: NONE</option>
              <option value="PENDING">Mutation: PENDING</option>
              <option value="APPROVED">Mutation: APPROVED</option>
              <option value="REJECTED">Mutation: REJECTED</option>
            </select>
            <select value={diversionStatus} onChange={(e) => setDiversionStatus(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800">
              <option value="AGRICULTURAL">Diversion: AGRICULTURAL</option>
              <option value="APPLIED">Diversion: APPLIED</option>
              <option value="DIVERTED">Diversion: DIVERTED</option>
              <option value="NA">Diversion: NA</option>
            </select>
            <select value={revenueStatus} onChange={(e) => setRevenueStatus(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800">
              <option value="CLEAR">Court: CLEAR</option>
              <option value="PENDING">Court: PENDING</option>
              <option value="DISPOSED">Court: DISPOSED</option>
              <option value="STAY_ORDER">Court: STAY_ORDER</option>
            </select>
            <input type="number" step="0.01" min="0" value={duesInr} onChange={(e) => setDuesInr(e.target.value)} placeholder="Dues (INR)" className="rounded-lg border border-slate-300 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
            <input required value={source} onChange={(e) => setSource(e.target.value)} placeholder="Official Source Ref" className="rounded-lg border border-slate-300 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
            <button type="submit" className="col-span-2 rounded-lg bg-blue-600 px-4 py-2 font-semibold text-white hover:bg-blue-700 sm:col-span-5">
              Submit for Checker Approval
            </button>
          </form>
        </section>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {/* Record Table */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900 lg:col-span-2">
          {loading ? (
            <div className="h-32 animate-pulse rounded bg-slate-100 dark:bg-slate-800" />
          ) : records.length === 0 ? (
            <p className="py-8 text-center text-xs text-slate-500">
              No land records available yet. Authorized officials can submit entries or import CSV above.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                    <th className="py-2 pr-3">Village / Khasra</th>
                    <th className="py-2 pr-3">Mutation</th>
                    <th className="py-2 pr-3">Diversion</th>
                    <th className="py-2 pr-3">Workflow</th>
                    <th className="py-2">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {records.map((r) => (
                    <tr key={r.record_id}>
                      <td className="py-2.5 pr-3">
                        <button type="button" onClick={() => openDetail(r)} className="text-left font-semibold text-blue-600 hover:underline dark:text-blue-400">
                          {r.village} — {r.khasra_number}
                        </button>
                        <div className="text-[11px] text-slate-500">{r.area_hectares} ha • v{r.version} • {r.badge}</div>
                      </td>
                      <td className="py-2.5 pr-3">{r.mutation_status}</td>
                      <td className="py-2.5 pr-3">{r.diversion_status}</td>
                      <td className="py-2.5 pr-3">
                        <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${r.workflow_status === "APPROVED" ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300" : r.workflow_status === "REJECTED" ? "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300" : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"}`}>
                          {r.workflow_status}
                        </span>
                      </td>
                      <td className="py-2.5">
                        {canEdit && r.workflow_status === "PENDING_APPROVAL" && (
                          <div className="flex gap-1.5">
                            <button type="button" onClick={() => handleReview(r.record_id, "APPROVE")} className="text-emerald-600 hover:underline" title="Approve">
                              <CheckCircle2 className="h-4 w-4" />
                            </button>
                            <button type="button" onClick={() => handleReview(r.record_id, "REJECT")} className="text-red-600 hover:underline" title="Reject">
                              <XCircle className="h-4 w-4" />
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Khasra / B-1 Detail + History */}
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          {!selected ? (
            <p className="py-10 text-center text-xs text-slate-500">Select a record to inspect Khasra / B-1 details and history.</p>
          ) : (
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between">
                <div className="grid grid-cols-2 rounded bg-slate-100 p-0.5 text-[11px] font-semibold dark:bg-slate-800">
                  <button type="button" onClick={() => setViewMode("khasra")} className={`rounded px-2.5 py-1 ${viewMode === "khasra" ? "bg-white shadow-xs dark:bg-slate-900" : ""}`}>Khasra</button>
                  <button type="button" onClick={() => setViewMode("b1")} className={`rounded px-2.5 py-1 ${viewMode === "b1" ? "bg-white shadow-xs dark:bg-slate-900" : ""}`}>B-1</button>
                </div>
                <button type="button" onClick={() => window.print()} className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 text-[11px] dark:border-slate-700">
                  <Printer className="h-3 w-3" /> Print (Not Certified)
                </button>
              </div>

              <div className="rounded border border-red-200 bg-red-50/70 p-2 text-[10px] font-semibold text-red-800 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
                {selected.certification_notice}
              </div>

              {viewMode === "khasra" ? (
                <dl className="space-y-1.5 text-[11px]">
                  <div className="flex justify-between"><dt className="text-slate-500">Village / Khasra</dt><dd className="font-semibold">{selected.village} / {selected.khasra_number}</dd></div>
                  <div className="flex justify-between"><dt className="text-slate-500">Area / Land Use</dt><dd>{selected.area_hectares} ha • {selected.land_use}</dd></div>
                  <div className="flex justify-between"><dt className="text-slate-500">Mutation</dt><dd>{selected.mutation_status}</dd></div>
                  <div className="flex justify-between"><dt className="text-slate-500">Diversion</dt><dd>{selected.diversion_status}</dd></div>
                  <div className="flex justify-between"><dt className="text-slate-500">Revenue Court</dt><dd>{selected.revenue_court_status}</dd></div>
                  <div className="flex justify-between"><dt className="text-slate-500">Encumbrance</dt><dd>{selected.encumbrance_notes || "None"}</dd></div>
                  <div className="flex justify-between"><dt className="text-slate-500">Source</dt><dd>{selected.source} ({selected.badge})</dd></div>
                </dl>
              ) : (
                <dl className="space-y-1.5 text-[11px]">
                  <div className="flex justify-between"><dt className="text-slate-500">Khata (B-1)</dt><dd className="font-semibold">{selected.khata_number || "Not specified"}</dd></div>
                  <div className="flex justify-between"><dt className="text-slate-500">Co-owner Count</dt><dd>{selected.owner_count} (names hidden)</dd></div>
                  <div className="flex justify-between"><dt className="text-slate-500">Land Revenue Dues</dt><dd className="font-semibold">₹{selected.land_revenue_dues_inr.toLocaleString("en-IN")}</dd></div>
                </dl>
              )}

              <div className="border-t border-slate-100 pt-2 dark:border-slate-800">
                <h3 className="mb-1 flex items-center gap-1 font-semibold"><History className="h-3.5 w-3.5" /> Record History ({history.length})</h3>
                {history.length === 0 ? (
                  <p className="text-[11px] text-slate-500">No approved snapshots yet.</p>
                ) : (
                  <ul className="space-y-1 text-[11px] text-slate-600 dark:text-slate-300">
                    {history.map((h) => (
                      <li key={h.history_id} className="rounded bg-slate-50 px-2 py-1 dark:bg-slate-800">
                        v{h.version} • {h.approved_at ? new Date(h.approved_at).toLocaleString() : "—"}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="flex flex-wrap gap-3 border-t border-slate-100 pt-2 text-[11px] dark:border-slate-800">
                <a href={selected.official_links.mp_bhulekh} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-blue-600 hover:underline dark:text-blue-400">MP Bhulekh <ExternalLink className="h-3 w-3" /></a>
                <a href={selected.official_links.igrmp_registration} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-blue-600 hover:underline dark:text-blue-400">IGRMP <ExternalLink className="h-3 w-3" /></a>
                <a href={selected.official_links.ecourts} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-blue-600 hover:underline dark:text-blue-400">eCourts <ExternalLink className="h-3 w-3" /></a>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default function LandRecordsPage() {
  return <AuthGuard>{(user) => <LandRecordsContent user={user} />}</AuthGuard>;
}
