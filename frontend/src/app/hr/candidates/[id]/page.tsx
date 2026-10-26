"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { ErrorBox, HrAudio, ScoreChip, StatusBadge, useHr } from "@/components/hr";
import { ApiError, fmtDate, hrApi, type Answer, type CandidateDetail, type Question } from "@/lib/api";

export default function CandidatePage() {
  const { id } = useParams<{ id: string }>();
  const { data, error, loading, reload } = useHr<CandidateDetail>(`/api/hr/candidates/${id}`, 4000);

  if (loading) return <p className="text-sm text-slate-500">Loading…</p>;
  if (!data) return <ErrorBox message={error || "Not found"} />;

  const byQuestion = new Map<string, Answer[]>();
  for (const a of data.answers) byQuestion.set(a.question_id, [...(byQuestion.get(a.question_id) ?? []), a]);

  return (
    <div>
      <Link href="/hr" className="text-sm text-slate-500 hover:underline">← Roles</Link>
      <div className="mt-1 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">{data.name}</h1>
          <p className="text-sm text-slate-600">
            {data.role_name} · {data.email}
          </p>
        </div>
        <div className="text-right">
          <div className="text-xs uppercase tracking-wide text-slate-500">Average of counted scores</div>
          <div className="text-2xl font-semibold">{data.avg_effective_score ?? "—"}</div>
          <div className="text-xs text-slate-500">pass mark is 3</div>
        </div>
      </div>
      <ErrorBox message={error} />

      <div className="mt-6 space-y-6">
        {data.questions.map((q) => (
          <QuestionBlock key={q.id} question={q} answers={byQuestion.get(q.id) ?? []} onChange={reload} />
        ))}
      </div>
    </div>
  );
}

function QuestionBlock({ question, answers, onChange }: { question: Question; answers: Answer[]; onChange: () => void }) {
  const [showGuide, setShowGuide] = useState(false);
  const current = answers.find((a) => a.is_current);
  const older = answers.filter((a) => !a.is_current);
  return (
    <section className="card">
      <div className="flex items-start justify-between gap-3">
        <h2 className="font-medium">
          <span className="text-slate-500">{question.id}.</span> {question.text}
        </h2>
        <button className="btn-secondary shrink-0 px-2 py-1 text-xs" onClick={() => setShowGuide((s) => !s)}>
          {showGuide ? "Hide guide" : "Grading guide"}
        </button>
      </div>
      {showGuide ? (
        <ol className="mt-3 space-y-1 rounded-md bg-slate-50 p-3 text-sm">
          {["1", "2", "3", "4"].map((k) => (
            <li key={k}>
              <strong>{k}:</strong> {question.guide[k]}
            </li>
          ))}
        </ol>
      ) : null}

      {!current ? <p className="mt-3 text-sm text-slate-500">No answer yet.</p> : <AnswerCard answer={current} onChange={onChange} />}

      {older.length ? (
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-slate-600">
            {older.length} earlier submission{older.length > 1 ? "s" : ""} (superseded, does not count)
          </summary>
          <div className="mt-2 space-y-3">
            {older.map((a) => (
              <AnswerCard key={a.id} answer={a} onChange={onChange} />
            ))}
          </div>
        </details>
      ) : null}
    </section>
  );
}

function AnswerCard({ answer, onChange }: { answer: Answer; onChange: () => void }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [overriding, setOverriding] = useState(false);
  const [score, setScore] = useState<number>(answer.effective_score ?? 3);
  const [reason, setReason] = useState("");
  const job = answer.job;
  const s = answer.suggestion;
  const lastOverride = answer.overrides[answer.overrides.length - 1];

  async function retry() {
    setBusy(true);
    setErr("");
    try {
      await hrApi(`/api/hr/answers/${answer.id}/retry`, { method: "POST" });
      onChange();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Retry failed");
    } finally {
      setBusy(false);
    }
  }

  async function saveOverride() {
    setBusy(true);
    setErr("");
    try {
      await hrApi(`/api/hr/answers/${answer.id}/override`, { method: "POST", body: JSON.stringify({ score, reason }) });
      setOverriding(false);
      setReason("");
      onChange();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Could not save");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={`mt-3 rounded-md border p-3 ${answer.is_current ? "border-slate-200" : "border-dashed border-slate-300 bg-slate-50"}`}>
      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
        <span>{answer.kind === "audio" ? "Audio answer" : "Typed answer"}</span>
        <span>· received {fmtDate(answer.submitted_at)}</span>
        {answer.is_current ? <span className="badge bg-emerald-50 text-emerald-800">counts</span> : <span className="badge bg-slate-200 text-slate-700">superseded</span>}
        <span className="ml-auto inline-flex items-center gap-2">
          Scoring job: <StatusBadge status={job?.status} />
          {job && job.attempts > 1 ? <span>attempt {job.attempts}</span> : null}
        </span>
      </div>

      {answer.kind === "audio" ? (
        <div className="mt-2">
          <p className="text-sm">
            {answer.audio_original_name} · {answer.audio_bytes ? `${(answer.audio_bytes / 1024 / 1024).toFixed(1)} MB` : ""}
          </p>
          {answer.audio_url ? <HrAudio path={answer.audio_url} /> : null}
        </div>
      ) : (
        <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed">{answer.text?.trim() ? answer.text : <em className="text-slate-400">(empty answer)</em>}</p>
      )}

      {/* Decision row */}
      <div className="mt-3 grid gap-3 md:grid-cols-[1fr_auto]">
        <div className="space-y-2 text-sm">
          {job?.status === "failed" ? (
            <div className="rounded-md bg-red-50 p-2 text-red-900">
              <strong>Scoring failed.</strong> No score is shown for a failed job.
              {job.last_error ? <div className="mt-1 break-words font-mono text-xs">{job.last_error}</div> : null}
            </div>
          ) : null}
          {job?.status === "needs_person" ? (
            <div className="rounded-md bg-amber-50 p-2 text-amber-950">
              <strong>Needs a person.</strong> {job.needs_person_reason}
            </div>
          ) : null}
          {job?.status === "queued" ? <p className="text-slate-500">Waiting for the scorer…</p> : null}

          {s ? (
            <div className="rounded-md bg-slate-50 p-2">
              <div className="flex items-center gap-2">
                <ScoreChip score={s.score} muted={!s.counts} title={s.counts ? "Suggested score" : "Provisional: the model's read, not counted"} />
                <span className="font-medium">{s.counts ? "Suggested score" : "Model's provisional read (not counted)"}</span>
                <span className="ml-auto text-xs text-slate-500">{s.model}</span>
              </div>
              <p className="mt-1">{s.reason}</p>
              {s.evidence.length ? (
                <ul className="mt-1 list-inside list-disc text-xs text-slate-600">
                  {s.evidence.map((e, i) => (
                    <li key={i}>“{e}”</li>
                  ))}
                </ul>
              ) : null}
              {Boolean(s.flags.instruction_attempt) ? (
                <p className="mt-1 text-xs text-amber-900">⚠ Text addressed to the scorer was detected; it did not set the score.</p>
              ) : null}
            </div>
          ) : null}

          {lastOverride ? (
            <div className="rounded-md border border-sky-200 bg-sky-50 p-2">
              <div className="flex items-center gap-2">
                <ScoreChip score={lastOverride.score} title="HR score" />
                <span className="font-medium">HR score</span>
                <span className="ml-auto text-xs text-slate-500">
                  {lastOverride.hr_user.name} · {fmtDate(lastOverride.created_at)}
                </span>
              </div>
              <p className="mt-1">{lastOverride.reason}</p>
              {answer.overrides.length > 1 ? <p className="mt-1 text-xs text-slate-500">{answer.overrides.length - 1} earlier HR change(s) kept in history.</p> : null}
            </div>
          ) : null}
        </div>

        <div className="flex flex-col items-end gap-2">
          <div className="text-right">
            <div className="text-xs uppercase tracking-wide text-slate-500">Counts as</div>
            <ScoreChip score={answer.effective_score} title={answer.effective_source ?? "no score"} />
            <div className="text-xs text-slate-500">{answer.effective_source === "override" ? "HR" : answer.effective_source === "suggested" ? "suggested" : "no score"}</div>
          </div>
          {job && (job.status === "failed" || job.status === "needs_person") ? (
            <button className="btn-secondary" disabled={busy} onClick={retry}>
              Retry scoring
            </button>
          ) : null}
          <button className="btn-primary" disabled={busy} onClick={() => setOverriding((o) => !o)}>
            {lastOverride ? "Change HR score" : "Set HR score"}
          </button>
        </div>
      </div>

      {overriding ? (
        <div className="mt-3 rounded-md border border-slate-200 bg-white p-3">
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <label className="font-medium">Score</label>
            {[1, 2, 3, 4].map((n) => (
              <label key={n} className="inline-flex items-center gap-1">
                <input type="radio" name={`score-${answer.id}`} checked={score === n} onChange={() => setScore(n)} /> {n}
              </label>
            ))}
          </div>
          <label className="mt-2 block text-sm font-medium" htmlFor={`reason-${answer.id}`}>
            Reason (required)
          </label>
          <textarea
            id={`reason-${answer.id}`}
            className="input mt-1"
            rows={2}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Why this score? HR colleagues will see this."
          />
          <div className="mt-2 flex gap-2">
            <button className="btn-primary" disabled={busy || reason.trim().length < 5} onClick={saveOverride}>
              Save HR score
            </button>
            <button className="btn-secondary" onClick={() => setOverriding(false)}>
              Cancel
            </button>
          </div>
        </div>
      ) : null}
      <ErrorBox message={err} />
    </div>
  );
}
