"use client";

import Link from "next/link";
import { ErrorBox, StatusBadge, useHr } from "@/components/hr";
import type { RoleSummary } from "@/lib/api";

export default function RolesPage() {
  const { data, error, loading } = useHr<RoleSummary[]>("/api/hr/roles", 4000);
  return (
    <div>
      <h1 className="text-2xl font-semibold">Open roles</h1>
      <p className="mt-1 text-sm text-slate-600">Pick a role to see its candidates, their answers and suggested scores.</p>
      <ErrorBox message={error} />
      {loading ? <p className="mt-4 text-sm text-slate-500">Loading…</p> : null}
      <div className="mt-4 grid gap-4 md:grid-cols-2">
        {data?.map((r) => (
          <Link key={r.id} href={`/hr/roles/${r.id}`} className="card hover:border-slate-400">
            <div className="flex items-baseline justify-between">
              <h2 className="text-lg font-medium">{r.name}</h2>
              <span className="text-sm text-slate-500">
                {r.candidate_count} candidate{r.candidate_count === 1 ? "" : "s"} · {r.answers_count} answers
              </span>
            </div>
            <div className="mt-3 flex flex-wrap gap-2 text-xs">
              <span className="inline-flex items-center gap-1"><StatusBadge status="queued" /> {r.queued}</span>
              <span className="inline-flex items-center gap-1"><StatusBadge status="scored" /> {r.scored}</span>
              <span className="inline-flex items-center gap-1"><StatusBadge status="failed" /> {r.failed}</span>
              <span className="inline-flex items-center gap-1"><StatusBadge status="needs_person" /> {r.needs_person}</span>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
