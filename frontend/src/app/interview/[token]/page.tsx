"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams } from "next/navigation";
import { api, ApiError, type CandidateInterview, type SubmitResponse } from "@/lib/api";

type Phase = "loading" | "error" | "ready";

export default function InterviewPage() {
  const { token } = useParams<{ token: string }>();
  const [phase, setPhase] = useState<Phase>("loading");
  const [loadError, setLoadError] = useState<string>("");
  const [interview, setInterview] = useState<CandidateInterview | null>(null);
  // Which question is on screen. Starts at the first unanswered one (server decides), so a reload resumes.
  const [currentId, setCurrentId] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const load = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    let cancelled = false;
    api<CandidateInterview>(`/api/candidate/${token}`)
      .then((data) => {
        if (cancelled) return;
        setInterview(data);
        setCurrentId((prev) => prev ?? data.next_question_id ?? data.questions[data.questions.length - 1]?.id ?? null);
        setPhase("ready");
      })
      .catch((e) => {
        if (cancelled) return;
        setLoadError(
          e instanceof ApiError && e.status === 404
            ? "This interview link is not valid. Check the link in your invitation."
            : "Could not reach the server. Please try again.",
        );
        setPhase("error");
      });
    return () => {
      cancelled = true;
    };
  }, [token, version]);

  if (phase === "loading") return <Shell>Loading your interview…</Shell>;
  if (phase === "error" || !interview)
    return (
      <Shell>
        <p className="text-red-700">{loadError}</p>
        <button className="btn-secondary mt-4" onClick={() => { setPhase("loading"); load(); }}>Try again</button>
      </Shell>
    );

  const questions = interview.questions;
  const current = questions.find((q) => q.id === currentId) ?? questions[0];
  const index = questions.findIndex((q) => q.id === current.id);
  const answered = interview.answers[current.id];

  return (
    <Shell>
      <header className="mb-6">
        <p className="text-sm text-slate-500">
          {interview.role} · Hi {interview.first_name}
        </p>
        <h1 className="text-xl font-semibold">Interview questions</h1>
        <ol className="mt-3 flex flex-wrap gap-1">
          {questions.map((q, i) => {
            const done = Boolean(interview.answers[q.id]);
            const active = q.id === current.id;
            return (
              <li key={q.id}>
                <button
                  onClick={() => setCurrentId(q.id)}
                  className={`h-8 w-8 rounded-full text-sm ${active ? "bg-slate-900 text-white" : done ? "bg-emerald-100 text-emerald-800" : "bg-slate-200 text-slate-600"}`}
                  title={done ? "Answered" : "Not answered yet"}
                >
                  {i + 1}
                </button>
              </li>
            );
          })}
        </ol>
      </header>

      <section className="card">
        <p className="text-xs uppercase tracking-wide text-slate-500">
          Question {index + 1} of {questions.length}
        </p>
        <h2 className="mt-1 text-lg font-medium">{current.text}</h2>

        {answered ? (
          <div className="mt-4 rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">
            <p className="font-medium">✓ Your answer arrived</p>
            <p className="mt-1 text-emerald-800">
              {answered.kind === "audio" ? `Audio file: ${answered.audio_original_name}` : null}
              {answered.kind === "text" ? <span className="whitespace-pre-wrap">{answered.text}</span> : null}
            </p>
            <p className="mt-2 text-xs text-emerald-700">
              Received {new Date(answered.submitted_at).toLocaleString()}. You can send a new answer below; it replaces this one.
            </p>
            {interview.next_question_id ? (
              <button className="btn-primary mt-3" onClick={() => setCurrentId(interview.next_question_id)}>
                Continue to question {questions.findIndex((q) => q.id === interview.next_question_id) + 1} →
              </button>
            ) : null}
          </div>
        ) : null}

        <AnswerForm
          key={current.id}
          token={token}
          questionId={current.id}
          onSubmitted={() => load()}
        />

        <div className="mt-4 flex justify-between text-sm">
          <button className="btn-secondary" disabled={index === 0} onClick={() => setCurrentId(questions[index - 1].id)}>
            ← Previous
          </button>
          <button
            className="btn-secondary"
            disabled={index === questions.length - 1}
            onClick={() => setCurrentId(questions[index + 1].id)}
          >
            Next →
          </button>
        </div>
      </section>

      {interview.completed ? (
        <p className="mt-6 rounded-md bg-emerald-50 p-3 text-center text-sm text-emerald-900">
          All six answers have arrived. Thank you. HR will be in touch. You can close this page.
        </p>
      ) : null}
    </Shell>
  );
}

function AnswerForm({ token, questionId, onSubmitted }: { token: string; questionId: string; onSubmitted: (r: SubmitResponse) => void }) {
  const draftKey = `draft:${token}:${questionId}`;
  // This form only renders after the interview loaded on the client, so reading the draft here is safe.
  const [text, setText] = useState(() => {
    try {
      return typeof window === "undefined" ? "" : window.localStorage.getItem(draftKey) ?? "";
    } catch {
      return "";
    }
  });
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState<SubmitResponse | null>(null);
  // One id per attempt. Re-sending after a network error reuses it, so the server stores one answer.
  const submissionId = useRef<string>(crypto.randomUUID());
  const fileInput = useRef<HTMLInputElement>(null);

  const canSend = useMemo(() => !busy && (text.trim().length > 0 || file !== null), [busy, text, file]);

  async function send() {
    setBusy(true);
    setError("");
    try {
      const body = new FormData();
      body.append("question_id", questionId);
      body.append("submission_id", submissionId.current);
      if (file) body.append("audio", file);
      else body.append("text", text);
      const r = await api<SubmitResponse>(`/api/candidate/${token}/answers`, { method: "POST", body });
      setSent(r);
      try { window.localStorage.removeItem(draftKey); } catch {}
      setText("");
      setFile(null);
      if (fileInput.current) fileInput.current.value = "";
      submissionId.current = crypto.randomUUID();
      onSubmitted(r);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Your answer could not be sent. Check your connection and try again; nothing was lost.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-4">
      <label className="block text-sm font-medium" htmlFor="answer">
        Type your answer
      </label>
      <textarea
        id="answer"
        className="input mt-1 min-h-40"
        value={text}
        disabled={busy || file !== null}
        placeholder="Write your answer here…"
        onChange={(e) => {
          setText(e.target.value);
          try { window.localStorage.setItem(draftKey, e.target.value); } catch {}
        }}
      />
      <div className="mt-3 text-sm">
        <span className="font-medium">or upload an audio answer</span>
        <input
          ref={fileInput}
          type="file"
          accept="audio/*,.m4a,.mp3,.wav,.webm,.ogg"
          className="mt-1 block text-sm"
          disabled={busy}
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
        {file ? <p className="mt-1 text-xs text-slate-500">{file.name} · {(file.size / 1024 / 1024).toFixed(1)} MB. Typed text is ignored when a file is attached.</p> : null}
      </div>

      {error ? <p className="mt-3 rounded-md bg-red-50 p-2 text-sm text-red-800">{error}</p> : null}
      {sent ? (
        <p className="mt-3 text-sm text-emerald-800" role="status">
          ✓ Answer received{sent.duplicate ? " (this was already on file, nothing was duplicated)" : ""}.
        </p>
      ) : null}

      <button className="btn-primary mt-3" disabled={!canSend} onClick={send}>
        {busy ? "Sending…" : "Send answer"}
      </button>
    </div>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  return <main className="mx-auto w-full max-w-2xl flex-1 px-4 py-10">{children}</main>;
}
