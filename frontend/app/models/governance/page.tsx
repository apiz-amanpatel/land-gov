"use client";

import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import AuthGuard from "@/components/AuthGuard";
import ModelGovernancePanel from "@/components/ModelGovernancePanel";

export default function ModelGovernancePage() {
  return (
    <AuthGuard>
      {() => (
        <div className="mx-auto max-w-7xl space-y-4 p-6">
          <div>
            <Link
              href="/models"
              className="inline-flex items-center gap-1.5 text-xs font-medium text-blue-600 hover:underline dark:text-blue-400"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to ML Models Workbench
            </Link>
          </div>
          <ModelGovernancePanel />
        </div>
      )}
    </AuthGuard>
  );
}
