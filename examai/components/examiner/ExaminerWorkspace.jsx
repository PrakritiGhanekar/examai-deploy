"use client";

/**
 * The examiner's home: what needs attention, which exams are running, and the
 * queue of papers waiting on a person.
 *
 * Three tabs rather than one long scroll, because the three jobs happen at
 * different times — you check the overview during a sitting, the exam list
 * when scheduling, and the queue afterwards. Putting them on one page means
 * the marking queue, which is the longest list, pushes everything else off
 * screen exactly when a sitting is live.
 *
 * The metric row is stat tiles, not a chart. Eight unrelated headline numbers
 * have no shared scale, so a bar chart of them would invite comparisons
 * between "flagged sessions" and "students enrolled" that mean nothing.
 */

import { useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  ClipboardList,
  FileCheck2,
  GraduationCap,
  LayoutDashboard,
  Languages,
  LogOut,
  Loader2,
  PenSquare,
  Plus,
  Radio,
  Rocket,
  Send,
  Users,
  X,
} from "lucide-react";

import { api, useApiData } from "../../lib/api";
import { LanguageSelect, useI18n } from "../../lib/i18n";
import { COLORS, STATUS, scoreBandIndex, suspicionBand } from "../../lib/theme";
import {
  Avatar,
  Badge,
  Button,
  HeroFigure,
  Meter,
  Panel,
  ScoreDistribution,
  ScorePill,
  StatTile,
} from "../ui/primitives";
import ExamCreationWorkspace from "../builder/ExamCreationWorkspace";
import QuestionTranslationManager from "../builder/QuestionTranslationManager";
import SessionGradingView from "./SessionGradingView";

/**
 * Every tab takes its rows as props. The page above decides where they come
 * from — the API on /examiner, lib/mockData on /demo/examiner — so neither
 * this component nor the ones below know or care which it is.
 */

function Loading({ label }) {
  return (
    <div className="flex items-center justify-center gap-2 rounded-lg border bg-white py-12 text-xs"
         style={{ borderColor: COLORS.border, color: COLORS.inkMuted }}>
      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
      {label}
    </div>
  );
}

function Failed({ message, onRetry }) {
  return (
    <div className="rounded-lg border bg-white px-4 py-10 text-center"
         style={{ borderColor: STATUS.critical.border }}>
      <AlertTriangle className="mx-auto h-6 w-6" style={{ color: STATUS.critical.text }} aria-hidden="true" />
      <p className="mt-2 text-xs font-medium">{message}</p>
      {onRetry && (
        <Button variant="secondary" className="mt-3" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}

/**
 * Score distribution is derived here rather than fetched.
 *
 * The API returns results, not buckets, and a dedicated histogram endpoint
 * would be a second place for the band boundaries to live — they are already
 * in lib/theme as scoreBandIndex, and two copies would drift the first time
 * anyone moves a grade boundary.
 */
function bucketResults(results) {
  const labels = ["0-34", "35-49", "50-64", "65-79", "80+"];
  const counts = [0, 0, 0, 0, 0];
  for (const r of results) {
    if (!r.max_possible_score || r.total_score === null) continue;
    counts[scoreBandIndex((r.total_score / r.max_possible_score) * 100)] += 1;
  }
  return labels.map((label, i) => ({ label, count: counts[i] }));
}

const TABS = [
  { key: "overview", label: "Overview", icon: LayoutDashboard },
  { key: "exams", label: "Exams", icon: BookOpen },
  { key: "create", label: "Create exam", icon: PenSquare },
  { key: "publish", label: "Publish", icon: Rocket },
  { key: "queue", label: "Grading queue", icon: ClipboardList },
  { key: "translations", label: "Translations", icon: Languages },
];

const EMPTY_OVERVIEW_METRICS = {
  pending_reviews: 0,
  awaiting_publication: 0,
  live_sessions: 0,
  active_exams: 0,
  students_enrolled: 0,
  flagged_sessions: 0,
  papers_marked_today: 0,
  mean_score_percent: 0,
};

function formatWindow(startIso, endIso) {
  if (!startIso) return "Not scheduled";
  const start = new Date(startIso);
  const end = endIso ? new Date(endIso) : null;
  const date = start.toLocaleDateString("en-IN", { day: "numeric", month: "short" });
  const from = start.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: false });
  const to = end ? end.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: false }) : null;
  return to ? `${date}, ${from}–${to}` : `${date}, ${from}`;
}

// ---------------------------------------------------------------------------
// Overview
// ---------------------------------------------------------------------------

function OverviewTab({ metrics, flagged, results, queue, distribution, onOpenSession, onPublish }) {
  const [showAllFlagged, setShowAllFlagged] = useState(false);
  const FLAGGED_PREVIEW = 3;
  const visibleFlagged = showAllFlagged ? flagged : flagged.slice(0, FLAGGED_PREVIEW);
  // Derived from the loaded results on the live route. The demo passes its own
  // so the screenshot shows a full cohort rather than the handful of rows the
  // mock results list carries.
  const buckets = distribution ?? bucketResults(results);
  const marked = distribution
    ? buckets.reduce((sum, b) => sum + b.count, 0)
    : results.filter((r) => r.max_possible_score && r.total_score !== null).length;

  return (
    <div className="space-y-4">
      {/* One hero figure per view. The queue length is what an examiner
          actually acts on, so it gets the lead and everything else is a tile. */}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,260px)_minmax(0,1fr)]">
        <Panel className="flex flex-col justify-between" bodyClass="p-4">
          <HeroFigure
            label="Papers awaiting your review"
            value={queue.length}
            caption={`${metrics.pending_reviews} answers need marking · ${metrics.awaiting_publication} papers ready to publish`}
          />
          <div className="mt-4">
            <Button
              variant="primary"
              className="w-full"
              disabled={queue.length === 0}
              onClick={() => onOpenSession(queue[0])}
            >
              <ClipboardList className="h-3.5 w-3.5" />
              {queue.length === 0 ? "Nothing to mark" : "Start marking"}
            </Button>
          </div>
        </Panel>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <StatTile label="Live sittings" value={metrics.live_sessions} icon={Radio} deltaLabel="in progress now" />
          <StatTile label="Active exams" value={metrics.active_exams} icon={BookOpen} deltaLabel="published & open" />
          <StatTile label="Students enrolled" value={metrics.students_enrolled} icon={Users} deltaLabel="across all exams" />
          <StatTile
            label="Flagged sittings"
            value={metrics.flagged_sessions}
            icon={AlertTriangle}
            tone={STATUS.serious}
            urgent
            deltaLabel="suspicion ≥ 40"
          />
          <StatTile label="Papers marked" value={metrics.papers_marked_today} icon={FileCheck2} delta={18} deltaLabel="vs yesterday" />
          <StatTile label="Mean score" value={`${metrics.mean_score_percent}%`} icon={GraduationCap} deltaLabel="published results only" />
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel
          title="Score distribution"
          subtitle={`${marked} marked paper${marked === 1 ? "" : "s"}`}
        >
          <ScoreDistribution buckets={buckets} />
          <p className="mt-2 text-[11px]" style={{ color: COLORS.inkFaint }}>
            Bands are ordered, so darker means higher. Hover a bar for the exact count.
          </p>
        </Panel>

        <Panel
          title="Flagged sittings"
          subtitle="Held back from publication until reviewed"
          action={
            flagged.length > FLAGGED_PREVIEW ? (
              <Button variant="ghost" onClick={() => setShowAllFlagged((v) => !v)}>
                {showAllFlagged ? "Show fewer" : `View all ${flagged.length}`}
              </Button>
            ) : null
          }
        >
          {flagged.length === 0 && (
            <p className="py-6 text-center text-xs" style={{ color: COLORS.inkFaint }}>
              No sitting has been flagged.
            </p>
          )}
          <ul className="space-y-3">
            {visibleFlagged.map((session) => {
              const band = suspicionBand(session.suspicion_score);
              return (
                <li key={session.session_id} className="flex items-start gap-3">
                  <Avatar name={session.student_name} size={30} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-baseline justify-between gap-2">
                      <p className="truncate text-xs font-medium">{session.student_name}</p>
                      <Badge tone={band}>{band.label}</Badge>
                    </div>
                    <p className="truncate text-[11px]" style={{ color: COLORS.inkMuted }}>
                      {session.exam_title}
                      {session.auto_submitted && " · auto-submitted"}
                    </p>
                    <div className="mt-1.5">
                      <Meter value={session.suspicion_score} max={100} tone={band} showValue={false} height={4} />
                    </div>
                    <p className="mt-1 text-[10px]" style={{ color: COLORS.inkFaint }}>
                      {Object.entries(session.breakdown)
                        .map(([key, value]) => `${key.replace(/_/g, " ")} ${value}`)
                        .join(" · ")}
                    </p>
                  </div>
                </li>
              );
            })}
          </ul>
        </Panel>
      </div>

      <Panel title="Ready to publish" subtitle="Every answer marked; awaiting release to students">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr style={{ color: COLORS.inkMuted }}>
                <th className="py-1.5 pr-3 font-medium">Student</th>
                <th className="py-1.5 pr-3 font-medium">Exam</th>
                <th className="py-1.5 pr-3 font-medium">Score</th>
                <th className="py-1.5 pr-3 font-medium">Outstanding</th>
                <th className="py-1.5 pr-3 font-medium">Proctoring</th>
                <th className="py-1.5 font-medium"></th>
              </tr>
            </thead>
            <tbody>
              {results.map((result) => {
                const band = suspicionBand(result.suspicion_score);
                const blocked = result.pending_review_count > 0;
                return (
                  <tr key={result.session_id} className="border-t" style={{ borderColor: COLORS.border }}>
                    <td className="py-2 pr-3">
                      <span className="flex items-center gap-2">
                        <Avatar name={result.student_name} size={24} />
                        <span className="font-medium">{result.student_name}</span>
                      </span>
                    </td>
                    <td className="py-2 pr-3" style={{ color: COLORS.inkMuted }}>
                      {result.exam_title}
                    </td>
                    <td className="py-2 pr-3">
                      <ScorePill score={result.total_score} max={result.max_possible_score} />
                    </td>
                    <td className="py-2 pr-3">
                      {blocked ? (
                        <Badge tone={{ ...STATUS.warning, key: "warning" }}>
                          {result.pending_review_count} to mark
                        </Badge>
                      ) : (
                        <Badge tone={{ ...STATUS.good, key: "good" }}>Complete</Badge>
                      )}
                    </td>
                    <td className="py-2 pr-3">
                      <Badge tone={band}>{result.suspicion_score}</Badge>
                    </td>
                    <td className="py-2 text-right">
                      {result.is_published ? (
                        <span className="text-[11px]" style={{ color: STATUS.good.text }}>
                          Published
                        </span>
                      ) : (
                        <Button
                          variant={blocked ? "secondary" : "primary"}
                          disabled={blocked}
                          onClick={() => onPublish(result.session_id)}
                        >
                          <Send className="h-3 w-3" /> Publish
                        </Button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Exams
// ---------------------------------------------------------------------------

function ExamsTab({ exams, onCreate }) {
  return (
    <Panel
      title="Exams"
      subtitle={`${exams.length} exam${exams.length === 1 ? "" : "s"}`}
      action={
        <Button variant="primary" onClick={onCreate}>
          <Plus className="h-3.5 w-3.5" /> New exam
        </Button>
      }
      bodyClass="p-0"
    >
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead>
            <tr style={{ color: COLORS.inkMuted }}>
              <th className="px-4 py-2 font-medium">Exam</th>
              <th className="px-3 py-2 font-medium">Window</th>
              <th className="px-3 py-2 font-medium">Questions</th>
              <th className="px-3 py-2 font-medium">Sittings</th>
              <th className="px-3 py-2 font-medium">To mark</th>
              <th className="px-3 py-2 font-medium">Flagged</th>
              <th className="px-3 py-2 font-medium">Mean</th>
              <th className="px-4 py-2 font-medium">Status</th>
            </tr>
          </thead>
          <tbody>
            {exams.map((exam) => (
              <tr key={exam.exam_id} className="border-t hover:bg-[#FAFAFA]" style={{ borderColor: COLORS.border }}>
                <td className="px-4 py-2.5">
                  <p className="font-medium">{exam.title}</p>
                  <p className="text-[11px]" style={{ color: COLORS.inkMuted }}>
                    {exam.subject} · {exam.duration_minutes} min
                  </p>
                </td>
                <td className="px-3 py-2.5" style={{ color: COLORS.inkMuted }}>
                  {formatWindow(exam.scheduled_start, exam.scheduled_end)}
                </td>
                <td className="px-3 py-2.5 tabular-nums">{exam.question_count}</td>
                <td className="px-3 py-2.5 tabular-nums">
                  {exam.sessions_in_progress > 0 ? (
                    <span className="flex items-center gap-1.5">
                      <span
                        className="inline-block h-1.5 w-1.5 animate-pulse rounded-full"
                        style={{ backgroundColor: STATUS.warning.text }}
                        aria-hidden="true"
                      />
                      {exam.sessions_in_progress} live
                      <span style={{ color: COLORS.inkFaint }}>/ {exam.sessions_total}</span>
                    </span>
                  ) : (
                    <span>
                      {exam.sessions_submitted}
                      <span style={{ color: COLORS.inkFaint }}> submitted</span>
                    </span>
                  )}
                </td>
                <td className="px-3 py-2.5 tabular-nums">
                  {exam.pending_reviews > 0 ? (
                    <span style={{ color: STATUS.warning.text }}>{exam.pending_reviews}</span>
                  ) : (
                    <span style={{ color: COLORS.inkFaint }}>—</span>
                  )}
                </td>
                <td className="px-3 py-2.5 tabular-nums">
                  {exam.flagged_sessions > 0 ? (
                    <span style={{ color: STATUS.serious.text }}>{exam.flagged_sessions}</span>
                  ) : (
                    <span style={{ color: COLORS.inkFaint }}>—</span>
                  )}
                </td>
                <td className="px-3 py-2.5 tabular-nums">
                  {exam.mean_score_percent !== null ? `${exam.mean_score_percent}%` : <span style={{ color: COLORS.inkFaint }}>—</span>}
                </td>
                <td className="px-4 py-2.5">
                  <Badge tone={exam.is_published ? { ...STATUS.good, key: "good" } : { ...STATUS.neutral, key: "neutral" }}>
                    {exam.is_published ? "Published" : "Draft"}
                  </Badge>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

// ---------------------------------------------------------------------------
// Publish
// ---------------------------------------------------------------------------

/**
 * Drafts, and whether each is ready to go out.
 *
 * Readiness comes from the server — `is_ready_to_publish` and
 * `blocking_reason` are decided by the same checks the publish endpoint runs.
 * Re-deriving "has it got twenty questions yet" here would mean a second copy
 * of the minimum, a second opinion on how a randomised paper is measured, and
 * a button that eventually promises what the endpoint refuses.
 *
 * A blocked exam shows how far off it is rather than only that it is blocked:
 * "17 of 20" and "attach 3 more" is something an examiner can act on.
 */
function PublishTab({ exams, onPublish, onUnpublish, busyExamId }) {
  const drafts = exams.filter((e) => !e.is_published);
  const live = exams.filter((e) => e.is_published);

  const readyCount = drafts.filter((e) => e.is_ready_to_publish).length;

  return (
    <div className="space-y-4">
      <Panel
        title="Drafts"
        subtitle={
          drafts.length === 0
            ? "Nothing waiting to be published"
            : `${readyCount} of ${drafts.length} ready to publish`
        }
        bodyClass="p-0"
      >
        {drafts.length === 0 ? (
          <p className="py-12 text-center text-xs" style={{ color: COLORS.inkFaint }}>
            Every exam you have written is already published.
          </p>
        ) : (
          <ul>
            {drafts.map((exam) => {
              const count = exam.publishable_question_count ?? 0;
              const minimum = exam.minimum_questions ?? 20;
              const ready = exam.is_ready_to_publish;
              const shortfall = Math.max(0, minimum - count);

              return (
                <li
                  key={exam.exam_id}
                  className="border-b px-4 py-3.5 last:border-b-0"
                  style={{ borderColor: COLORS.border }}
                >
                  <div className="flex items-start justify-between gap-4">
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium">{exam.title}</p>
                      <p className="text-[11px]" style={{ color: COLORS.inkMuted }}>
                        {exam.subject} · {exam.duration_minutes} min ·{" "}
                        {formatWindow(exam.scheduled_start, exam.scheduled_end)}
                      </p>

                      <div className="mt-2 max-w-sm">
                        <Meter
                          value={Math.min(count, minimum)}
                          max={minimum}
                          tone={ready ? STATUS.good : STATUS.warning}
                          label={`${count} of ${minimum} questions`}
                          showValue={false}
                          height={5}
                        />
                      </div>

                      {!ready && exam.blocking_reason && (
                        <p
                          className="mt-2 flex items-start gap-1.5 text-[11px]"
                          style={{ color: STATUS.warning.text }}
                        >
                          <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" aria-hidden="true" />
                          <span>{exam.blocking_reason}</span>
                        </p>
                      )}
                    </div>

                    <div className="flex shrink-0 flex-col items-end gap-2">
                      {ready ? (
                        <Badge tone={{ ...STATUS.good, key: "good" }}>Ready</Badge>
                      ) : (
                        <Badge tone={{ ...STATUS.warning, key: "warning" }}>
                          {shortfall > 0 ? `${shortfall} short` : "Not ready"}
                        </Badge>
                      )}
                      <Button
                        variant={ready ? "primary" : "secondary"}
                        disabled={!ready || busyExamId === exam.exam_id}
                        onClick={() => onPublish(exam.exam_id)}
                        title={ready ? undefined : exam.blocking_reason || undefined}
                      >
                        {busyExamId === exam.exam_id ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Rocket className="h-3.5 w-3.5" />
                        )}
                        Publish
                      </Button>
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Panel>

      <Panel
        title="Published"
        subtitle={`${live.length} exam${live.length === 1 ? "" : "s"} visible to students`}
        bodyClass="p-0"
      >
        {live.length === 0 ? (
          <p className="py-10 text-center text-xs" style={{ color: COLORS.inkFaint }}>
            Nothing is published yet.
          </p>
        ) : (
          <ul>
            {live.map((exam) => (
              <li
                key={exam.exam_id}
                className="flex items-center justify-between gap-4 border-b px-4 py-3 last:border-b-0"
                style={{ borderColor: COLORS.border }}
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">{exam.title}</p>
                  <p className="text-[11px]" style={{ color: COLORS.inkMuted }}>
                    {exam.publishable_question_count} questions ·{" "}
                    {exam.sessions_total > 0
                      ? `${exam.sessions_total} sitting${exam.sessions_total === 1 ? "" : "s"}`
                      : "not yet sat"}
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <Badge tone={{ ...STATUS.good, key: "good" }}>Live</Badge>
                  {/* Withdrawing is refused once anyone has started sitting —
                      the server enforces that, so the button simply reports
                      what it says rather than guessing here. */}
                  <Button
                    variant="secondary"
                    disabled={busyExamId === exam.exam_id}
                    onClick={() => onUnpublish(exam.exam_id)}
                  >
                    Withdraw
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Queue
// ---------------------------------------------------------------------------

function QueueTab({ queue, onOpenSession }) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 mb-4">
        <h2 className="text-lg font-semibold" style={{ color: COLORS.ink }}>Papers Awaiting Review</h2>
      </div>

      <Panel bodyClass="p-0">
        {queue.length === 0 && (
          <p className="py-12 text-center text-xs" style={{ color: COLORS.inkFaint }}>
            Nothing waiting here.
          </p>
        )}
        <ul>
          {queue.map((session) => {
            const band = suspicionBand(session.suspicion_score);

            return (
              <li
                key={session.session_id}
                className="flex items-center gap-3 border-b px-4 py-3 last:border-b-0 hover:bg-[#FAFAFA]"
                style={{ borderColor: COLORS.border }}
              >
                <Avatar name={session.student_name} size={32} />

                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline justify-between gap-2">
                    <p className="truncate text-sm font-medium">{session.student_name}</p>
                    <span className="shrink-0 text-[11px] tabular-nums" style={{ color: COLORS.inkMuted }}>
                      {session.pending_answers} answer(s) pending
                    </span>
                  </div>
                  <p className="mt-0.5 line-clamp-1 text-[12px]" style={{ color: COLORS.inkMuted }}>
                    {session.exam_title}
                  </p>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                    {session.suspicion_score > 0 && <Badge tone={band}>Flagged: {band.label} ({session.suspicion_score})</Badge>}
                  </div>
                </div>

                <div className="flex shrink-0 items-center gap-3">
                  <Button variant="secondary" onClick={() => onOpenSession(session)}>
                    Grade Paper
                  </Button>
                </div>
              </li>
            );
          })}
        </ul>
      </Panel>
    </div>
  );
}

// ---------------------------------------------------------------------------

/**
 * `data` present  -> render it, make no requests (the /demo routes).
 * `data` absent   -> load from the API and refresh after every mutation.
 *
 * Mutations reload rather than patching local state. A mark changes the
 * session total, the pending-review count, whether the paper can be published
 * and the queue length, so reconciling by hand would mean re-deriving on the
 * client exactly what recompute_totals already did on the server — and being
 * wrong about it eventually.
 */
export default function ExaminerWorkspace({
  user,
  onLogout,
  initialTab = "overview",
  initialAnswerId = null,
  data = null,
}) {
  const [tab, setTab] = useState(initialTab);
  const [openSession, setOpenSession] = useState(null);
  const [notice, setNotice] = useState(null);
  const [deepLinkUsed, setDeepLinkUsed] = useState(!initialAnswerId);
  const { t: tPortal } = useI18n();
  const localizedTabs = TABS.map((tb) => ({ ...tb, label: tPortal(tb.label) }));

  const overview = useApiData("/dashboard/examiner", { fallback: data?.overview ?? null });
  const exams = useApiData("/dashboard/examiner/exams", { fallback: data?.exams ?? null });
  const queue = useApiData("/grading/queue?page_size=50", { fallback: data?.queue ?? null });
  const results = useApiData("/grading/results?page_size=50", { fallback: data?.results ?? null });

  const rawQueueItems = queue.data?.items ?? queue.data ?? [];
  const queueItems = rawQueueItems.every((item) => item.pending_answers !== undefined)
    ? rawQueueItems
    : Array.from(
        rawQueueItems.reduce((papers, answer) => {
          const existing = papers.get(answer.session_id);
          if (existing) {
            existing.pending_answers += 1;
            existing.total_answers += 1;
          } else {
            papers.set(answer.session_id, {
              session_id: answer.session_id,
              student_id: answer.student_id,
              student_name: answer.student_name,
              exam_id: answer.exam_id,
              exam_title: answer.exam_title,
              suspicion_score: answer.suspicion_score ?? 0,
              pending_answers: 1,
              total_answers: 1,
              submitted_at: null,
            });
          }
          return papers;
        }, new Map()).values()
      );
  const resultItems = results.data?.items ?? results.data ?? [];
  const examItems = exams.data ?? [];

  const flagged = resultItems
    .filter((r) => (r.suspicion_score ?? 0) >= 40)
    .sort((a, b) => b.suspicion_score - a.suspicion_score)
    .map((r) => ({
      session_id: r.session_id,
      student_name: r.student_name,
      exam_title: r.exam_title,
      suspicion_score: r.suspicion_score,
      auto_submitted: r.auto_submitted,
      breakdown: r.breakdown ?? {},
    }));

  const flaggedRows = data?.flagged ?? flagged;

  const refreshAfterMarking = () => {
    queue.reload();
    results.reload();
    overview.reload();
  };

  const [busyExamId, setBusyExamId] = useState(null);

  const publishExam = async (examId) => {
    setBusyExamId(examId);
    try {
      const exam = await api.post(`/exams/${examId}/publish`);
      setNotice({ tone: STATUS.good, text: `"${exam.title}" is published and visible to students.` });
      exams.reload();
      overview.reload();
    } catch (error) {
      setNotice({ tone: STATUS.critical, text: error.message });
    } finally {
      setBusyExamId(null);
    }
  };

  const unpublishExam = async (examId) => {
    setBusyExamId(examId);
    try {
      const exam = await api.post(`/exams/${examId}/unpublish`);
      setNotice({ tone: STATUS.warning, text: `"${exam.title}" has been withdrawn from students.` });
      exams.reload();
      overview.reload();
    } catch (error) {
      setNotice({ tone: STATUS.critical, text: error.message });
    } finally {
      setBusyExamId(null);
    }
  };

  const publish = async (sessionId) => {
    try {
      await api.post(`/grading/results/${sessionId}/publish`);
      setNotice({ tone: STATUS.good, text: "Result published to the student." });
      refreshAfterMarking();
    } catch (error) {
      setNotice({ tone: STATUS.critical, text: error.message });
    }
  };

  if (!deepLinkUsed && queueItems.length > 0) {
    const linkedAnswer = rawQueueItems.find((answer) => answer.answer_id === Number(initialAnswerId));
    const target = queueItems.find(
      (paper) => paper.session_id === (linkedAnswer?.session_id ?? Number(initialAnswerId))
    );
    if (target) setOpenSession(target);
    setDeepLinkUsed(true);
  }

  const pendingCount = queueItems.length;
  // Drafts that would publish right now, so the badge counts what is
  // actionable rather than how many drafts exist.
  const readyToPublishCount = examItems.filter(
    (e) => !e.is_published && e.is_ready_to_publish
  ).length;
  const loading = overview.loading || queue.loading || results.loading || exams.loading;
  const failure = overview.error || queue.error || results.error || exams.error;

  // True only until the first successful load. A refresh after marking must
  // not replace the page with a spinner: that unmounts the tab the examiner is
  // working in and silently discards its filter and selection.
  const firstLoad =
    loading &&
    [overview.data, queue.data, results.data, exams.data].some((value) => value === null);

    // -------------------------------------------------------------------------
    // RENDER MAIN OR SESSION VIEW
    // -------------------------------------------------------------------------

    if (openSession) {
      const fallback = data
        ? {
            ...openSession,
            proctor_events: [],
            answers: rawQueueItems.filter(
              (answer) => answer.session_id === openSession.session_id && answer.answer_id
            ),
          }
        : null;
      return (
        <div className="min-h-screen" style={{ backgroundColor: COLORS.canvas, color: COLORS.ink }}>
          <SessionGradingView
            sessionId={openSession.session_id}
            fallback={fallback}
            onBack={() => {
              setOpenSession(null);
              refreshAfterMarking(); // Refresh queue when coming back
            }}
          />
        </div>
      );
    }

  return (
    <div className="min-h-screen" style={{ backgroundColor: COLORS.canvas, color: COLORS.ink }}>
      <header className="sticky top-0 z-10 border-b bg-white" style={{ borderColor: COLORS.border }}>
        <div className="mx-auto flex max-w-[1280px] items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div
              className="flex h-8 w-8 items-center justify-center rounded-lg border"
              style={{ backgroundColor: COLORS.accentSoft, borderColor: COLORS.accentBorder }}
            >
              <BookOpen className="h-4 w-4" style={{ color: COLORS.accent }} />
            </div>
            <div>
              <p className="text-sm font-semibold leading-tight">ExamAI</p>
              <p className="text-[11px] leading-tight" style={{ color: COLORS.inkMuted }}>
                tPortal("Examiner portal")
              </p>
            </div>
          </div>

          <nav className="hidden items-center gap-1 md:flex">
            {localizedTabs.map(({ key, label, icon: Icon }) => (
              <button
                key={key}
                onClick={() => setTab(key)}
                className="flex items-center gap-1.5 rounded px-3 py-1.5 text-xs font-medium transition-colors"
                style={{
                  backgroundColor: tab === key ? COLORS.accentSoft : "transparent",
                  color: tab === key ? COLORS.accentDark : COLORS.inkMuted,
                }}
              >
                <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                {label}
                {key === "publish" && readyToPublishCount > 0 && (
                  <span
                    className="ml-0.5 rounded-full px-1.5 text-[10px] tabular-nums"
                    style={{ backgroundColor: STATUS.good.bg, color: STATUS.good.text }}
                  >
                    {readyToPublishCount}
                  </span>
                )}
                {key === "queue" && pendingCount > 0 && (
                  <span
                    className="ml-0.5 rounded-full px-1.5 text-[10px] tabular-nums"
                    style={{ backgroundColor: STATUS.warning.bg, color: STATUS.warning.text }}
                  >
                    {pendingCount}
                  </span>
                )}
              </button>
            ))}
          </nav>

          <div className="flex items-center gap-3">
            <LanguageSelect showLabel />
            <button onClick={() => setTab("translations")} className="inline-flex min-h-9 items-center gap-1.5 rounded-md bg-[#6264A7] px-2.5 text-[11px] font-medium text-white hover:bg-[#50528F] sm:px-3 sm:text-xs" title="Open saved question translations"><Languages className="h-3.5 w-3.5" /><span className="hidden sm:inline">{tPortal("Translate all saved questions")}</span></button>
            <span className="hidden text-xs sm:inline" style={{ color: COLORS.inkMuted }}>
              {user?.name}
            </span>
            <Avatar name={user?.name || "Examiner"} size={32} />
            {onLogout && (
              <button onClick={onLogout} className="rounded p-1 hover:bg-[#F0F0F0]" aria-label="Sign out">
                <LogOut className="h-4 w-4" style={{ color: COLORS.inkMuted }} />
              </button>
            )}
          </div>
        </div>

        {notice && (
          <div
            className="flex items-center gap-2 border-t px-4 py-2 text-xs"
            style={{ borderColor: notice.tone.border, backgroundColor: notice.tone.bg, color: notice.tone.text }}
            role="status"
          >
            <span className="flex-1">{notice.text}</span>
            <button onClick={() => setNotice(null)} className="rounded p-0.5" aria-label="Dismiss">
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
      </header>

      <main className="mx-auto max-w-[1280px] px-4 py-5 sm:px-6">
        <div hidden={tab !== "create"}>
          <ExamCreationWorkspace
            onCreated={() => {
              exams.reload();
              overview.reload();
            }}
          />
        </div>

        {failure && tab !== "create" && tab !== "translations" ? (
          <div hidden={tab === "create"}>
            <Failed message={failure} onRetry={refreshAfterMarking} />
          </div>
        ) : firstLoad && tab !== "create" && tab !== "translations" ? (
          <div hidden={tab === "create"}>
            <Loading label="Loading your dashboard…" />
          </div>
        ) : (
          <>
            {tab === "overview" && (
              <OverviewTab
                metrics={overview.data ?? EMPTY_OVERVIEW_METRICS}
                distribution={data?.distribution ?? null}
                flagged={flaggedRows}
                results={resultItems}
                queue={queueItems}
                onOpenSession={setOpenSession}
                onPublish={publish}
              />
            )}
            {tab === "exams" && <ExamsTab exams={examItems} onCreate={() => setTab("create")} />}
            {tab === "publish" && (
              <PublishTab
                exams={examItems}
                onPublish={publishExam}
                onUnpublish={unpublishExam}
                busyExamId={busyExamId}
              />
            )}
            {tab === "queue" && (
              <QueueTab queue={queueItems} onOpenSession={setOpenSession} />
            )}
            {tab === "translations" && <QuestionTranslationManager />}
          </>
        )}
      </main>
    </div>
  );
}
