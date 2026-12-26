import Link from "next/link";

export default function HomePage() {
  return (
    <div className="mx-auto max-w-3xl space-y-6 py-10">
      <div className="rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
        <span className="inline-block rounded bg-amber-100 px-2.5 py-1 text-xs font-medium text-amber-800">
          Academic Prototype — Mock Data
        </span>
        <h1 className="mt-4 text-3xl font-bold tracking-tight text-slate-900">
          National Digital Platform for Evidence-Based Land Governance
        </h1>
        <p className="mt-3 text-slate-600">
          Explore 14-digit ULPIN cadastral parcels, run Agricultural Diversion
          and Dispute Hazard Index (DHI) policy simulations, and search legal
          statutes with hybrid semantic + BM25 retrieval.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link
            href="/login"
            className="rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-blue-700"
          >
            Sign in to Prototype
          </Link>
          <Link
            href="/map"
            className="rounded-lg border border-slate-300 px-5 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Open GIS Map
          </Link>
        </div>
      </div>
    </div>
  );
}
