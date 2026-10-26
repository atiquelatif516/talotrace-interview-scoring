"use client";

import { ErrorBox, StatusBadge, useHr } from "@/components/hr";
import type { AgreementReport, JobStatus } from "@/lib/api";

export default function ReportPage() {
  const { data, error, loading } = useHr<AgreementReport>("/api/hr/reports/agreement", 5000);
  const pct = (v: number | null) => (v == null ? "—" : `${Math.round(v * 100)}%`);
  return (
    <div>
      <h1 className="text-2xl font-semibold">Agreement with HR reference scores</h1>
      <p className="mt-1 text-sm text-slate-600">
        Compares counted suggestions against the ten hand scores in <code>hr_reference_scores.csv</code>. Only answers whose job is
        “scored” are compared; failed and needs-a-person answers are left out rather than counted as low.
      </p>
      <ErrorBox message={error} />
      {loading ? <p className="mt-4 text-sm text-slate-500">Loading…</p> : null}
      {data ? (
        <>
          <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Compared" value={`${data.compared} / ${data.rows.length}`} />
            <Stat label="Exact match" value={pct(data.exact_rate)} />
            <Stat label="Within one point" value={pct(data.within_one_rate)} />
            <Stat label="Mean abs. difference" value={data.mean_abs_diff == null ? "—" : String(data.mean_abs_diff)} />
          </div>
          <div className="card mt-4 overflow-x-auto p-0">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-3 py-2">Answer</th>
                  <th className="px-3 py-2">Question</th>
                  <th className="px-3 py-2">HR score</th>
                  <th className="px-3 py-2">Suggested</th>
                  <th className="px-3 py-2">Difference</th>
                  <th className="px-3 py-2">Job</th>
                </tr>
              </thead>
              <tbody>
                {data.rows.map((r) => (
                  <tr key={r.answer_id} className="border-t border-slate-100">
                    <td className="px-3 py-2 font-mono text-xs">{r.answer_id}</td>
                    <td className="px-3 py-2">{r.question_id}</td>
                    <td className="px-3 py-2">{r.hr_score}</td>
                    <td className="px-3 py-2">{r.suggested_score ?? "—"}</td>
                    <td className="px-3 py-2">{r.suggested_score == null ? "—" : r.suggested_score - r.hr_score}</td>
                    <td className="px-3 py-2"><StatusBadge status={r.job_status as JobStatus | null} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : null}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="card">
      <div className="text-xs uppercase tracking-wide text-slate-500">{label}</div>
      <div className="text-2xl font-semibold">{value}</div>
    </div>
  );
}
