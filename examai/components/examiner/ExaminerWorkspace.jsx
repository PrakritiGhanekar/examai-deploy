"use client";

/**
 * The examiner's home: what needs attention, which exams are running, and the
 * queue of answers waiting on a person.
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

import { useMemo, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  ClipboardList,
  FileCheck2,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  Plus,
  Radio,
  Search,
  Send,
  Sparkles,
  Users,
} from "lucide-react";

import {
  EXAMINER_OVERVIEW,
  EXAM_SUMMARIES,
  FLAGGED_SESSIONS,
  GRADING_QUEUE,
  RESULTS,
  SCORE_DISTRIBUTION,
} from "../../lib/mockData";
import { COLORS, REVIEW_REASON, STATUS, suspicionBand } from "../../lib/theme";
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
import GradingDrawer from "./GradingDrawer";

const TABS = [
  { key: "overview", label: "Overview", icon: LayoutDashboard },
  { key: "exams", label: "Exams", icon: BookOpen },
  { key: "queue", label: "Grading queue", icon: ClipboardList },
];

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

function OverviewTab({ onOpenAnswer }) {
  const metrics = EXAMINER_OVERVIEW;

  return (
    <div className="space-y-4">
      {/* One hero figure per view. The queue length is what an examiner
          actually acts on, so it gets the lead and everything else is a tile. */}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,260px)_minmax(0,1fr)]">
        <Panel className="flex flex-col justify-between" bodyClass="p-4">
          <HeroFigure
            label="Answers awaiting your review"
            value={metrics.pending_reviews}
            caption={`${metrics.awaiting_publication} papers fully marked and ready to publish`}
          />
          <div className="mt-4">
            <Button variant="primary" className="w-full" onClick={() => onOpenAnswer(GRADING_QUEUE[0])}>
              <ClipboardList className="h-3.5 w-3.5" /> Start marking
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
          subtitle="Data Structures — Mid-term · 67 marked papers"
        >
          <ScoreDistribution buckets={SCORE_DISTRIBUTION} />
          <p className="mt-2 text-[11px]" style={{ color: COLORS.inkFaint }}>
            Bands are ordered, so darker means higher. Hover a bar for the exact count.
          </p>
        </Panel>

        <Panel
          title="Flagged sittings"
          subtitle="Held back from publication until reviewed"
          action={<Button variant="ghost">View all</Button>}
        >
          <ul className="space-y-3">
            {FLAGGED_SESSIONS.map((session) => {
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
              {RESULTS.map((result) => {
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
                        <Button variant={blocked ? "secondary" : "primary"} disabled={blocked}>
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

function ExamsTab({ onCreate }) {
  return (
    <Panel
      title="Exams"
      subtitle={`${EXAM_SUMMARIES.length} exams`}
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
            {EXAM_SUMMARIES.map((exam) => (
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
// Queue
// ---------------------------------------------------------------------------

function QueueTab({ onOpenAnswer }) {
  const [filter, setFilter] = useState("all");
  const [selected, setSelected] = useState([]);

  const items = useMemo(
    () => (filter === "all" ? GRADING_QUEUE : GRADING_QUEUE.filter((a) => a.review_reason === filter)),
    [filter]
  );

  // Mirrors the server's floor: bulk-accept refuses anything the model was
  // unsure about, so the button must not promise to clear those.
  const acceptable = selected.filter((id) => {
    const answer = GRADING_QUEUE.find((a) => a.answer_id === id);
    return answer?.ai_confidence !== null && (answer?.ai_confidence ?? 0) >= 0.55;
  });

  const toggle = (id) =>
    setSelected((current) => (current.includes(id) ? current.filter((x) => x !== id) : [...current, id]));

  const filters = [
    { key: "all", label: "All" },
    { key: "subjective", label: "Needs judgement" },
    { key: "handwritten", label: "Handwritten" },
    { key: "low_confidence", label: "AI unsure" },
    { key: "ocr_failed", label: "Unreadable" },
  ];

  return (
    <div className="space-y-3">
      {/* Filters in one row above the list. */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative">
          <Search
            className="pointer-events-none absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2"
            style={{ color: COLORS.inkFaint }}
            aria-hidden="true"
          />
          <input
            placeholder="Search student or question…"
            className="w-56 rounded border py-1.5 pl-7 pr-2 text-xs outline-none focus:border-[#6264A7]"
            style={{ borderColor: COLORS.borderStrong }}
          />
        </div>
        {filters.map((option) => (
          <button
            key={option.key}
            onClick={() => setFilter(option.key)}
            className="rounded border px-2.5 py-1.5 text-[11px] font-medium transition-colors"
            style={{
              borderColor: filter === option.key ? COLORS.accent : COLORS.borderStrong,
              backgroundColor: filter === option.key ? COLORS.accentSoft : "#FFFFFF",
              color: filter === option.key ? COLORS.accentDark : COLORS.inkMuted,
            }}
          >
            {option.label}
          </button>
        ))}

        <div className="ml-auto flex items-center gap-2">
          {selected.length > 0 && (
            <span className="text-[11px]" style={{ color: COLORS.inkMuted }}>
              {selected.length} selected
              {acceptable.length < selected.length && (
                <span style={{ color: STATUS.warning.text }}>
                  {" "}
                  · {selected.length - acceptable.length} need opening
                </span>
              )}
            </span>
          )}
          <Button variant="secondary" disabled={acceptable.length === 0}>
            <Sparkles className="h-3.5 w-3.5" /> Accept {acceptable.length || ""} AI score
            {acceptable.length === 1 ? "" : "s"}
          </Button>
        </div>
      </div>

      <Panel bodyClass="p-0">
        <ul>
          {items.map((answer) => {
            const reason = REVIEW_REASON[answer.review_reason] || REVIEW_REASON.subjective;
            const band = suspicionBand(answer.suspicion_score);
            const checked = selected.includes(answer.answer_id);

            return (
              <li
                key={answer.answer_id}
                className="flex items-start gap-3 border-b px-4 py-3 last:border-b-0 hover:bg-[#FAFAFA]"
                style={{ borderColor: COLORS.border }}
              >
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={() => toggle(answer.answer_id)}
                  className="mt-1 h-3.5 w-3.5 accent-[#6264A7]"
                  aria-label={`Select answer by ${answer.student_name}`}
                />
                <Avatar name={answer.student_name} size={32} />

                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline justify-between gap-2">
                    <p className="truncate text-xs font-medium">{answer.student_name}</p>
                    <span className="shrink-0 text-[11px] tabular-nums" style={{ color: COLORS.inkFaint }}>
                      {answer.max_marks} marks
                    </span>
                  </div>
                  <p className="mt-0.5 line-clamp-1 text-[11px]" style={{ color: COLORS.inkMuted }}>
                    {answer.prompt}
                  </p>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                    <Badge tone={reason}>{reason.label}</Badge>
                    {answer.suspicion_score >= 15 && <Badge tone={band}>{band.label}</Badge>}
                    {answer.ai_confidence !== null && answer.ai_confidence !== undefined && (
                      <span className="text-[10px] tabular-nums" style={{ color: COLORS.inkFaint }}>
                        confidence {Math.round(answer.ai_confidence * 100)}%
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex shrink-0 items-center gap-3">
                  <div className="text-right">
                    <p className="text-[10px]" style={{ color: COLORS.inkFaint }}>
                      AI suggests
                    </p>
                    <p className="text-sm font-semibold tabular-nums" style={{ color: answer.ai_score === null ? COLORS.inkFaint : COLORS.accent }}>
                      {answer.ai_score === null ? "—" : `${answer.ai_score}/${answer.max_marks}`}
                    </p>
                  </div>
                  <Button variant="secondary" onClick={() => onOpenAnswer(answer)}>
                    Review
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

export default function ExaminerWorkspace({
  user,
  onLogout,
  onCreateExam,
  initialTab = "overview",
  initialAnswerId = null,
}) {
  const [tab, setTab] = useState(initialTab);
  const [openAnswer, setOpenAnswer] = useState(
    () => GRADING_QUEUE.find((a) => a.answer_id === Number(initialAnswerId)) || null
  );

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
                Examiner portal
              </p>
            </div>
          </div>

          <nav className="hidden items-center gap-1 md:flex">
            {TABS.map(({ key, label, icon: Icon }) => (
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
                {key === "queue" && (
                  <span
                    className="ml-0.5 rounded-full px-1.5 text-[10px] tabular-nums"
                    style={{ backgroundColor: STATUS.warning.bg, color: STATUS.warning.text }}
                  >
                    {EXAMINER_OVERVIEW.pending_reviews}
                  </span>
                )}
              </button>
            ))}
          </nav>

          <div className="flex items-center gap-3">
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
      </header>

      <main className="mx-auto max-w-[1280px] px-4 py-5 sm:px-6">
        {tab === "overview" && <OverviewTab onOpenAnswer={setOpenAnswer} />}
        {tab === "exams" && <ExamsTab onCreate={onCreateExam} />}
        {tab === "queue" && <QueueTab onOpenAnswer={setOpenAnswer} />}
      </main>

      <GradingDrawer
        key={openAnswer?.answer_id ?? "closed"}
        answer={openAnswer}
        onClose={() => setOpenAnswer(null)}
        onSubmit={() => setOpenAnswer(null)}
      />
    </div>
  );
}
