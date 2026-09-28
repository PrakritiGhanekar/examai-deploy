"use client";

/**
 * A candidate reading their own marked paper.
 *
 * Deliberately shows the mark and the examiner's comment, and never the AI's
 * suggestion — the endpoint does not return it, so there is nothing here to
 * leak. A candidate who disagrees with a mark should be arguing with the
 * person who made it, not with a model's confidence score.
 *
 * The answer key appears here and nowhere else in the student-facing app. By
 * the time a result is published the paper is over, so showing which option
 * was right is the whole point of feedback rather than a leak.
 */

import { Check, Loader2, Users, X } from "lucide-react";
import Image from "next/image";

import { uploadAssetUrl, useApiData } from "../../lib/api";
import { COLORS, SCORE_BANDS, STATUS, scoreBandIndex } from "../../lib/theme";
import { Badge } from "../ui/primitives";
import { useI18n } from "../../lib/i18n";

function OptionRow({ option, chosen, correct, t }) {
  // Four states worth distinguishing: got it right, got it wrong, missed the
  // right answer, and everything else.
  const tone = correct
    ? STATUS.good
    : chosen
      ? STATUS.critical
      : null;

  return (
    <li
      className="flex items-start gap-2 rounded border px-2.5 py-1.5 text-xs"
      style={{
        borderColor: tone?.border || COLORS.border,
        backgroundColor: tone?.bg || "#FFFFFF",
        color: tone?.text || COLORS.inkMuted,
      }}
    >
      {correct ? (
        <Check className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      ) : chosen ? (
        <X className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      ) : (
        <span className="mt-0.5 h-3.5 w-3.5 shrink-0" />
      )}
      <span className="flex-1">{option.text}</span>
      {chosen && <span className="text-[10px] font-medium">{t("your answer")}</span>}
    </li>
  );
}

export default function FeedbackDrawer({ examId, onClose }) {
  const { t } = useI18n();
  const { data, loading, error } = useApiData(`/dashboard/student/results/${examId}`);

  const percent =
    data?.max_possible_score ? (data.total_score / data.max_possible_score) * 100 : 0;

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <div className="absolute inset-0 bg-black/25" onClick={onClose} aria-hidden="true" />

      <aside
        className="relative flex h-full w-full max-w-[680px] flex-col bg-white shadow-2xl"
        role="dialog"
        aria-modal="true"
        aria-label={t("Your feedback")}
      >
        <header
          className="flex items-start justify-between gap-3 border-b px-5 py-3.5"
          style={{ borderColor: COLORS.border }}
        >
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold">{data?.exam_title || t("Your result")}</p>
            {data && (
              <p className="text-[11px]" style={{ color: COLORS.inkMuted }}>
                {data.subject} · {t("marked by your examiner")}
              </p>
            )}
          </div>
          <button onClick={onClose} className="flex h-10 w-10 items-center justify-center rounded hover:bg-[#F0F0F0]" aria-label={t("Close")}>
            <X className="h-4 w-4" style={{ color: COLORS.inkMuted }} />
          </button>
        </header>

        <div className="flex-1 overflow-y-auto px-5 py-4">
          {loading && (
            <div className="flex items-center justify-center gap-2 py-16 text-xs" style={{ color: COLORS.inkMuted }}>
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> {t("Loading your feedback…")}
            </div>
          )}

          {error && (
            <div
              className="rounded border px-3 py-2.5 text-xs"
              style={{ borderColor: STATUS.warning.border, backgroundColor: STATUS.warning.bg, color: STATUS.warning.text }}
            >
              {error}
            </div>
          )}

          {data && (
            <>
              <div className="mb-5 flex items-baseline gap-3">
                <span
                  className="text-4xl font-semibold"
                  style={{ color: SCORE_BANDS[scoreBandIndex(percent)] }}
                >
                  {data.total_score}
                </span>
                <span className="text-sm" style={{ color: COLORS.inkFaint }}>
                  / {data.max_possible_score}
                </span>
                <span className="ml-auto text-[11px]" style={{ color: COLORS.inkMuted }}>
                  {data.objective_score} {t("from multiple choice")} · {data.subjective_score} {t("from written")}
                  {data.negative_marks_deducted > 0 && ` · −${data.negative_marks_deducted} ${t("penalties")}`}
                </span>
              </div>

              <section
                className="mb-6 rounded-lg border px-4 py-3"
                style={{ borderColor: COLORS.border, backgroundColor: "#FAFAFA" }}
                aria-label={t("Your cohort comparison")}
              >
                <div className="mb-3 flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <Users className="h-4 w-4" style={{ color: COLORS.accent }} aria-hidden="true" />
                    <div>
                      <p className="text-xs font-semibold">{t("Your cohort comparison")}</p>
                      <p className="text-[11px]" style={{ color: COLORS.inkMuted }}>
                        {t("Percentile rank: {rank} · {count} published results", { rank: data.percentile_rank, count: data.cohort_size })}
                      </p>
                    </div>
                  </div>
                  <span className="text-sm font-semibold" style={{ color: COLORS.accentDark }}>
                    {data.score_percent}%
                  </span>
                </div>

                <div className="relative h-2 rounded-full bg-[#E5E5E5]" aria-hidden="true">
                  <div
                    className="absolute inset-y-0 left-0 rounded-full"
                    style={{ width: `${Math.min(100, Math.max(0, data.score_percent))}%`, backgroundColor: COLORS.accent }}
                  />
                  <span
                    className="absolute top-1/2 h-4 w-0.5 -translate-y-1/2 bg-[#605E5C]"
                    style={{ left: `${Math.min(100, Math.max(0, data.cohort_average_percent))}%` }}
                  />
                </div>
                <div className="mt-2 flex justify-between text-[10px]" style={{ color: COLORS.inkMuted }}>
                  <span>{t("Your score: {score}%", { score: data.score_percent })}</span>
                  <span>{t("Cohort average: {average}%", { average: data.cohort_average_percent })}</span>
                </div>
              </section>

              <ol className="space-y-5">
                {data.answers.map((answer, index) => {
                  const chosen = answer.selected_option_ids || [];
                  const full = answer.final_score === answer.max_marks;
                  const zero = !answer.final_score;

                  return (
                    <li key={answer.question_id}>
                      <div className="mb-1.5 flex items-start justify-between gap-2">
                        <p className="text-xs font-medium">
                          <span style={{ color: COLORS.inkFaint }}>{index + 1}. </span>
                          {answer.prompt}
                        </p>
                        <Badge
                          tone={{
                            ...(full ? STATUS.good : zero ? STATUS.critical : STATUS.warning),
                            key: full ? "good" : zero ? "critical" : "warning",
                          }}
                        >
                          {answer.final_score ?? 0} / {answer.max_marks}
                        </Badge>
                      </div>

                      {answer.options.length > 0 ? (
                        <ul className="space-y-1">
                          {answer.options.map((option) => (
                            <OptionRow
                              key={option.id}
                              option={option}
                              chosen={chosen.includes(option.id)}
                              correct={answer.correct_option_ids.includes(option.id)}
                              t={t}
                            />
                          ))}
                        </ul>
                      ) : answer.image_answer_url ? (
                        <a
                          href={uploadAssetUrl(answer.image_answer_url)}
                          target="_blank"
                          rel="noreferrer"
                          className="block overflow-hidden rounded border"
                          style={{ borderColor: COLORS.border, backgroundColor: "#FAFAFA" }}
                        >
                          <span className="relative block">
                            <Image
                              src={uploadAssetUrl(answer.image_answer_url)}
                            alt={t("Your uploaded answer for question {n}", { n: index + 1 })}
                              width={1280}
                              height={960}
                              unoptimized
                              className="max-h-72 w-full object-contain"
                            />
                            {(answer.image_annotation_notes || []).map((note, noteIndex) => (
                              <span
                                key={`${note.x}-${note.y}-${noteIndex}`}
                                className="absolute max-w-40 rounded border bg-white/95 px-2 py-1 text-[10px] leading-tight shadow"
                                style={{
                                  left: `${note.x * 100}%`,
                                  top: `${note.y * 100}%`,
                                  borderColor: note.color,
                                  color: COLORS.ink,
                                  transform: `translate(${note.x > 0.72 ? "-100%" : "0"}, -50%)`,
                                }}
                              >
                                <strong style={{ color: note.color }}>{noteIndex + 1}.</strong> {note.text}
                              </span>
                            ))}
                          </span>
                          <span className="block border-t px-3 py-2 text-[11px]" style={{ borderColor: COLORS.border, color: COLORS.inkMuted }}>
                            {t("Open your handwritten answer")}
                          </span>
                        </a>
                      ) : (
                        <div
                          className="rounded border px-3 py-2 text-xs leading-relaxed"
                          style={{ borderColor: COLORS.border, backgroundColor: "#FAFAFA" }}
                        >
                          {answer.text_answer || (
                            <span style={{ color: COLORS.inkFaint }}>{t("Not attempted.")}</span>
                          )}
                        </div>
                      )}

                      {answer.examiner_comment && (
                        <p
                          className="mt-1.5 rounded border px-3 py-2 text-[11px]"
                          style={{ borderColor: COLORS.accentBorder, backgroundColor: COLORS.accentSoft, color: COLORS.accentDark }}
                        >
                          <strong>{t("Examiner")}:</strong> {answer.examiner_comment}
                        </p>
                      )}

                      {answer.model_answer && (
                        <details className="mt-1.5">
                          <summary className="cursor-pointer text-[11px]" style={{ color: COLORS.inkMuted }}>
                            {t("Show the model answer")}
                          </summary>
                          <p className="mt-1 text-[11px] leading-relaxed" style={{ color: COLORS.inkMuted }}>
                            {answer.model_answer}
                          </p>
                        </details>
                      )}
                    </li>
                  );
                })}
              </ol>
            </>
          )}
        </div>
      </aside>
    </div>
  );
}
