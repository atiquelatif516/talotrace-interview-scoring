// Thin client for the Python API. All permission checks live on the server;
// this file only carries the HR bearer token along.

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const TOKEN_KEY = "hr_token";

export function getHrToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}
export function setHrToken(token: string | null) {
  if (token) window.localStorage.setItem(TOKEN_KEY, token);
  else window.localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function parseError(res: Response): Promise<never> {
  let message = `${res.status} ${res.statusText}`;
  try {
    const body = await res.json();
    if (typeof body.detail === "string") message = body.detail;
    else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg: string }) => d.msg).join("; ");
  } catch {
    /* keep default */
  }
  throw new ApiError(res.status, message);
}

export async function api<T>(path: string, init: RequestInit = {}, hr = false): Promise<T> {
  const headers = new Headers(init.headers);
  if (hr) {
    const token = getHrToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
  }
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const res = await fetch(`${API_URL}${path}`, { ...init, headers, cache: "no-store" });
  if (!res.ok) await parseError(res);
  return (await res.json()) as T;
}

export const hrApi = <T,>(path: string, init: RequestInit = {}) => api<T>(path, init, true);

// ---- types mirrored from backend/app/schemas.py --------------------------------

export type CandidateInterview = {
  first_name: string;
  role: string;
  questions: { id: string; ordinal: number; text: string }[];
  answers: Record<string, { question_id: string; kind: string; submitted_at: string; text: string | null; audio_original_name: string | null }>;
  next_question_id: string | null;
  completed: boolean;
};

export type SubmitResponse = {
  status: string;
  question_id: string;
  answer_id: string;
  submitted_at: string;
  duplicate: boolean;
  next_question_id: string | null;
  completed: boolean;
};

export type HRUser = { id: string; email: string; name: string };

export type RoleSummary = {
  id: string;
  name: string;
  candidate_count: number;
  answers_count: number;
  queued: number;
  scored: number;
  failed: number;
  needs_person: number;
};

export type CandidateRow = {
  id: string;
  name: string;
  email: string;
  role_id: string;
  invite_path: string;
  answered_questions: number;
  total_questions: number;
  avg_effective_score: number | null;
  counted_scores: number;
  queued: number;
  failed: number;
  needs_person: number;
  has_audio: boolean;
  last_submitted_at: string | null;
};

export type JobStatus = "queued" | "scored" | "failed" | "needs_person";

export type Job = {
  id: string;
  status: JobStatus;
  attempts: number;
  last_error: string | null;
  needs_person_reason: string | null;
  updated_at: string;
};

export type Suggestion = {
  score: number;
  reason: string;
  evidence: string[];
  flags: Record<string, unknown>;
  model: string;
  created_at: string;
  counts: boolean;
};

export type Override = { id: string; score: number; reason: string; hr_user: HRUser; created_at: string };

export type Answer = {
  id: string;
  question_id: string;
  kind: "text" | "audio";
  text: string | null;
  audio_original_name: string | null;
  audio_mime: string | null;
  audio_bytes: number | null;
  audio_url: string | null;
  submitted_at: string;
  is_current: boolean;
  superseded_by_id: string | null;
  job: Job | null;
  suggestion: Suggestion | null;
  overrides: Override[];
  effective_score: number | null;
  effective_source: "override" | "suggested" | null;
};

export type Question = { id: string; ordinal: number; text: string; guide: Record<string, string> };

export type CandidateDetail = {
  id: string;
  name: string;
  email: string;
  role_name: string;
  invite_path: string;
  questions: Question[];
  answers: Answer[];
  avg_effective_score: number | null;
};

export type JobBoard = {
  counts: Record<JobStatus, number>;
  jobs: {
    job: Job;
    answer_id: string;
    question_id: string;
    candidate_id: string;
    candidate_name: string;
    role_name: string;
    is_current: boolean;
    kind: string;
  }[];
};

export type NeedsPersonRow = {
  answer_id: string;
  candidate_id: string;
  candidate_name: string;
  role_name: string;
  question_id: string;
  kind: string;
  reason: string;
  provisional_score: number | null;
  is_current: boolean;
};

export type AgreementReport = {
  compared: number;
  exact: number;
  within_one: number;
  exact_rate: number | null;
  within_one_rate: number | null;
  mean_abs_diff: number | null;
  rows: { answer_id: string; question_id: string; hr_score: number; suggested_score: number | null; job_status: string | null }[];
};

export const STATUS_LABEL: Record<JobStatus, string> = {
  queued: "Queued",
  scored: "Scored",
  failed: "Failed",
  needs_person: "Needs a person",
};

export function fmtDate(iso: string | null | undefined) {
  if (!iso) return "";
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}
