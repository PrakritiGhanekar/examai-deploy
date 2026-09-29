"use client";

/**
 * The student's view of their own exams.
 *
 * The state word on each card comes from the server, not from the browser
 * recombining flags. That is what stops a card reading "Submitted" with a
 * Start button beside it — the label and the action are derived from the same
 * single value, so they cannot disagree.
 *
 * Scores only appear once a result is published. A provisional total exists
 * the moment a paper is submitted and the examiner can see it, but showing a
 * candidate a mark that will move when their essay is read is worse than
 * showing them nothing, so the card says "under review" and stops there.
 */

import {
  ArrowRight,
  BookOpen,
  CalendarClock,
  ClipboardList,
  Clock,
  Loader2,
  LogOut,
  RefreshCw,
} from "lucide-react";

import { useState } from "react";

import { useApiData } from "../../lib/api";
import { COLORS, EXAM_STATE, SCORE_BANDS, STATUS, formatClock, scoreBandIndex } from "../../lib/theme";
import { Avatar, Badge, Button, HeroFigure, Panel } from "../ui/primitives";
import FeedbackDrawer from "./FeedbackDrawer";
import SystemCheck from "./SystemCheck";
import { LanguageSelect, LANGUAGES, useI18n } from "../../lib/i18n";
import PwaRegister from "../PwaRegister";

function formatWhen(iso, locale = "en-IN") {
  if (!iso) return "Not scheduled";
  return new Date(iso).toLocaleString(locale, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

function ExamCard({ card, onEnter, onViewFeedback, t, locale }) {
  const state = EXAM_STATE[card.state] || EXAM_STATE.scheduled;
  const stateLabels = { scheduled: "Scheduled", available: "Available", in_progress: "In progress", submitted: "Submitted", under_review: "Under review", published: "Published" };
  const live = card.state === "in_progress";
  const published = card.state === "published";

  return (
    <article
      className="flex flex-col rounded-lg border bg-white p-4"
      style={{
        borderColor: live ? STATUS.warning.border : COLORS.border,
        boxShadow: live ? `0 0 0 1px ${STATUS.warning.border}` : undefined,
      }}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          {/* Two lines rather than an ellipsis: "Database Systems — End Se…"
              tells a student less than the wrap costs. */}
          <h3 className="line-clamp-2 text-sm font-semibold">{card.title}</h3>
          <p className="text-[11px]" style={{ color: COLORS.inkMuted }}>
            {card.subject} · {t("{count} questions · {minutes} min", { count: card.question_count, minutes: card.duration_minutes })}
          </p>
        </div>
        <Badge tone={{ ...state, key: card.state === "published" ? "good" : card.state === "in_progress" ? "warning" : "neutral" }}>
          {t(stateLabels[card.state] || state.label)}
        </Badge>
      </div>

      <div className="mt-3 flex items-center gap-1.5 text-[11px]" style={{ color: COLORS.inkMuted }}>
        <CalendarClock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        {card.submitted_at ? t("Submitted on {date}", { date: formatWhen(card.submitted_at, locale) }) : formatWhen(card.scheduled_start, locale)}
      </div>

      {live && (
        <div
          className="mt-3 rounded border px-3 py-2"
          style={{ borderColor: STATUS.warning.border, backgroundColor: STATUS.warning.bg }}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 text-[11px] font-medium" style={{ color: STATUS.warning.text }}>
              <Clock className="h-3.5 w-3.5" aria-hidden="true" />
              {t("Time remaining")}
            </span>
            <span className="text-sm font-semibold tabular-nums" style={{ color: STATUS.warning.text }}>
              {formatClock(card.seconds_remaining)}
            </span>
          </div>
        </div>
      )}

      {published && (
        <div className="mt-3">
          <div className="mb-1 flex items-baseline justify-between">
            <span className="text-[11px]" style={{ color: COLORS.inkMuted }}>
              {t("Your score")}
            </span>
            <span className="text-sm font-semibold tabular-nums" style={{ color: SCORE_BANDS[scoreBandIndex(card.score_percent)] }}>
              {card.total_score}
              <span className="text-[11px] font-normal" style={{ color: COLORS.inkFaint }}>
                {" "}
                / {card.max_possible_score}
              </span>
            </span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full" style={{ backgroundColor: "#E8E8F2" }}>
            <div
              className="h-full rounded-full"
              style={{
                width: `${card.score_percent}%`,
                backgroundColor: SCORE_BANDS[scoreBandIndex(card.score_percent)],
              }}
            />
          </div>
        </div>
      )}

      {card.state === "under_review" && (
        <p className="mt-3 text-[11px]" style={{ color: COLORS.inkMuted }}>
          {t("Your written answers are being marked. The result appears here once an examiner has finished — machine scores are never published on their own.")}
        </p>
      )}

      {/* mt-auto pins the action to the bottom so a row of cards with
          different-length titles still has its buttons on one line. */}
      <div className="mt-auto pt-4">
        {live ? (
          <Button variant="primary" className="w-full" onClick={onEnter}>
            {t("Resume exam")} <ArrowRight className="h-3.5 w-3.5" />
          </Button>
        ) : card.state === "available" ? (
          <Button variant="primary" className="w-full" onClick={onEnter}>
            {t("Start exam")} <ArrowRight className="h-3.5 w-3.5" />
          </Button>
        ) : published ? (
          <Button variant="secondary" className="w-full" onClick={() => onViewFeedback(card.exam_id)}>
            {t("View feedback")}
          </Button>
        ) : (
          <Button variant="secondary" className="w-full" disabled>
            {card.state === "scheduled" ? t("Opens {date}", { date: formatWhen(card.scheduled_start, locale) }) : t("Awaiting result")}
          </Button>
        )}
      </div>
    </article>
  );
}

/**
 * `cards` present -> render them and make no request (the /demo route).
 * `cards` absent  -> load /dashboard/student.
 */
export default function StudentHome({ user, onLogout, onEnterExam, cards = null }) {
  const { t, language } = useI18n();
  const locale = LANGUAGES.find((item) => item.code === language)?.locale || "en-IN";
  const [feedbackExamId, setFeedbackExamId] = useState(null);
  // `reload` matters here: the card grid is hidden on error, and an exam's
  // "time remaining" is a snapshot taken when the page loaded. Without a
  // refresh a student whose fetch blipped, or who is waiting for an examiner
  // to open an exam, has to reload the whole browser page.
  // Polled, so an exam an examiner publishes appears here within seconds
  // rather than when the student happens to reload. This is the screen a
  // candidate sits watching for a paper to open, so it has to be the one
  // screen that does not need a refresh to be right.
  const { data, loading, error, reload } = useApiData("/dashboard/student", {
    fallback: cards,
    pollMs: 15000,
  });
  const rows = data ?? [];

  const live = rows.filter((c) => c.state === "in_progress" || c.state === "available");
  const upcoming = rows.filter((c) => c.state === "scheduled");
  const done = rows.filter((c) => ["submitted", "under_review", "published"].includes(c.state));

  const published = done.filter((c) => c.state === "published");
  const average =
    published.length > 0
      ? Math.round((published.reduce((sum, c) => sum + c.score_percent, 0) / published.length) * 10) / 10
      : null;

  return (
    <div className="min-h-screen" style={{ backgroundColor: COLORS.canvas, color: COLORS.ink }}>
      <header className="sticky top-0 z-10 border-b bg-white" style={{ borderColor: COLORS.border }}>
        <div className="mx-auto flex max-w-[1100px] items-center justify-between gap-4 px-4 py-3 sm:px-6">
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
                {t("Student portal")}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2 sm:gap-3">
            <LanguageSelect />
            <span className="hidden text-xs lg:inline" style={{ color: COLORS.inkMuted }}>
              {user?.name}
            </span>
            <Avatar name={user?.name || "Student"} size={32} />
            <div className="hidden sm:block"><PwaRegister /></div>
            {onLogout && (
              <button onClick={onLogout} className="flex h-10 w-10 items-center justify-center rounded hover:bg-[#F0F0F0]" aria-label={t("Sign out")} title={t("Sign out")}>
                <LogOut className="h-4 w-4" style={{ color: COLORS.inkMuted }} />
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1100px] space-y-5 px-4 py-5 sm:px-6">
        <div className="flex justify-end sm:hidden"><PwaRegister /></div>
        {loading && (
          <div
            className="flex items-center justify-center gap-2 rounded-lg border bg-white py-12 text-xs"
            style={{ borderColor: COLORS.border, color: COLORS.inkMuted }}
          >
            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            {t("Loading your exams…")}
          </div>
        )}

        {error && (
          <div
            className="flex items-center gap-3 rounded-lg border px-4 py-3 text-xs"
            style={{ borderColor: STATUS.critical.border, backgroundColor: STATUS.critical.bg, color: STATUS.critical.text }}
          >
            <span className="flex-1">{error}</span>
            <Button variant="secondary" onClick={reload}>
              <RefreshCw className="h-3.5 w-3.5" /> {t("Try again")}
            </Button>
          </div>
        )}

        {!loading && !error && rows.length === 0 && (
          <div
            className="rounded-lg border bg-white px-4 py-12 text-center"
            style={{ borderColor: COLORS.border }}
          >
            <BookOpen className="mx-auto h-7 w-7" style={{ color: COLORS.inkFaint }} aria-hidden="true" />
            <p className="mt-2 text-xs font-medium">{t("No exams yet")}</p>
            <p className="mt-0.5 text-[11px]" style={{ color: COLORS.inkMuted }}>
              {t("Published exams appear here when your examiner schedules one.")}
            </p>
          </div>
        )}

        {/* Hero: the single number this view leads with. */}
        <div
          className="grid gap-4 lg:grid-cols-[minmax(0,240px)_minmax(0,1fr)]"
          hidden={loading || !!error}
        >
          {published.length > 0 ? (
            <Panel bodyClass="p-4">
              <HeroFigure
                label={t("Average across published results")}
                value={average ?? "—"}
                unit="%"
                caption={t("{count} results published · {pending} still being marked", { count: published.length, pending: done.length - published.length })}
              />
            </Panel>
          ) : (
            <Panel bodyClass="p-4">
              <p className="text-[11px]" style={{ color: COLORS.inkMuted }}>
                {t("Your average")}
              </p>
              <p className="mt-1 text-2xl font-semibold" style={{ color: COLORS.inkFaint }}>
                —
              </p>
              <p className="mt-1.5 text-xs" style={{ color: COLORS.inkMuted }}>
                {t("Appears once a result is published.")}
              </p>
            </Panel>
          )}

          <SystemCheck demo={cards !== null} />
        </div>

        {live.length > 0 && (
          <section>
            <h2 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide" style={{ color: COLORS.inkMuted }}>
              <Clock className="h-3.5 w-3.5" aria-hidden="true" />
              {t("Happening now")}
            </h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {live.map((card) => (
                <ExamCard key={card.exam_id} card={card} t={t} locale={locale} onEnter={() => onEnterExam?.(card.exam_id)} onViewFeedback={setFeedbackExamId} />
              ))}
            </div>
          </section>
        )}

        {upcoming.length > 0 && (
          <section>
            <h2 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide" style={{ color: COLORS.inkMuted }}>
              <CalendarClock className="h-3.5 w-3.5" aria-hidden="true" />
              {t("Upcoming")}
            </h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {upcoming.map((card) => (
                <ExamCard key={card.exam_id} card={card} t={t} locale={locale} onEnter={() => onEnterExam?.(card.exam_id)} onViewFeedback={setFeedbackExamId} />
              ))}
            </div>
          </section>
        )}

        {done.length > 0 && (
          <section>
            <h2 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide" style={{ color: COLORS.inkMuted }}>
              <ClipboardList className="h-3.5 w-3.5" aria-hidden="true" />
              {t("Completed")}
            </h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {done.map((card) => (
                <ExamCard key={card.exam_id} card={card} t={t} locale={locale} onEnter={() => onEnterExam?.(card.exam_id)} onViewFeedback={setFeedbackExamId} />
              ))}
            </div>
          </section>
        )}
      </main>

      {feedbackExamId && (
        <FeedbackDrawer examId={feedbackExamId} onClose={() => setFeedbackExamId(null)} />
      )}
    </div>
  );
}
