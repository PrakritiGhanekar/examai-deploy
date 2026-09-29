"use client";

/**
 * The marking surface for one answer.
 *
 * Laid out around one decision — what is this answer worth — and everything
 * on screen is evidence for it: what was asked, what the key says, what the
 * candidate wrote, and what the model thought. The AI's number is shown as a
 * suggestion with its reasoning and its own confidence attached, never as a
 * pre-filled verdict, and the examiner has to press something before a mark
 * exists. Accepting is one click, which is the point; it is just not the
 * default that happens if they do nothing.
 *
 * The concept checklist is the part that makes the suggestion arguable. A
 * bare "6.5/8" invites the examiner to either rubber-stamp it or ignore it;
 * "matched these three, missed this one" can be checked against the answer in
 * a few seconds, which is the difference between review and theatre.
 */

import { useState } from "react";
import {
  Check,
  CircleSlash,
  FileImage,
  Languages,
  MessageSquare,
  Sparkles,
  X,
} from "lucide-react";

import { uploadAssetUrl } from "../../lib/api";
import { COLORS, REVIEW_REASON, STATUS, suspicionBand } from "../../lib/theme";
import { Avatar, Badge, Button } from "../ui/primitives";

/** The model's own confidence, as a word rather than a bare decimal. */
function confidenceTone(confidence) {
  if (confidence === null || confidence === undefined) return { ...STATUS.neutral, key: "neutral", label: "No suggestion" };
  if (confidence >= 0.8) return { ...STATUS.good, key: "good", label: "High confidence" };
  if (confidence >= 0.55) return { ...STATUS.info, key: "info", label: "Moderate confidence" };
  return { ...STATUS.warning, key: "warning", label: "Low confidence" };
}

function Section({ icon: Icon, title, right, children }) {
  return (
    <div>
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <h3
          className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide"
          style={{ color: COLORS.inkMuted }}
        >
          {Icon && <Icon className="h-3.5 w-3.5" aria-hidden="true" />}
          {title}
        </h3>
        {right}
      </div>
      {children}
    </div>
  );
}

export default function GradingDrawer({ answer, onClose, onSubmit }) {
  // The caller keys this component on answer_id, so opening a different
  // answer remounts it and every field starts empty. That is React's own
  // answer to "reset state when a prop changes", and it is the safe one here:
  // an effect that clears the fields runs *after* a render in which the new
  // candidate's name is already on screen above the previous candidate's
  // typed mark.
  const [score, setScore] = useState("");
  const [comment, setComment] = useState("");
  const [touched, setTouched] = useState(false);

  if (!answer) return null;

  const reason = REVIEW_REASON[answer.review_reason] || REVIEW_REASON.subjective;
  const confidence = confidenceTone(answer.ai_confidence);
  const suspicion = suspicionBand(answer.suspicion_score);
  const breakdown = answer.ai_concept_breakdown;

  const numericScore = score === "" ? null : Number(score);
  const overMax = numericScore !== null && numericScore > answer.max_marks;
  const negative = numericScore !== null && numericScore < 0;

  // Enforce whole numbers or 0.5
  const isAllowedFraction = numericScore !== null && (numericScore % 0.5 === 0);
  const invalid = overMax || negative || !isAllowedFraction || (touched && numericScore === null);

  const acceptSuggestion = () => {
    if (answer.ai_score === null || answer.ai_score === undefined) return;
    setScore(String(answer.ai_score));
    setTouched(true);
  };

  const submit = () => {
    setTouched(true);
    if (numericScore === null || overMax || negative || !isAllowedFraction) return;
    onSubmit?.({ answer_id: answer.answer_id, final_score: numericScore, examiner_comment: comment || null });
  };

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <div
        className="absolute inset-0 bg-black/25"
        onClick={onClose}
        aria-hidden="true"
      />

      <aside
        className="relative flex h-full w-full max-w-[680px] flex-col bg-white shadow-2xl"
        role="dialog"
        aria-modal="true"
        aria-label={`Grade answer by ${answer.student_name}`}
      >
        {/* ---------- header ---------- */}
        <header
          className="flex items-start justify-between gap-3 border-b px-5 py-3.5"
          style={{ borderColor: COLORS.border }}
        >
          <div className="flex min-w-0 items-start gap-3">
            <Avatar name={answer.student_name} size={36} />
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold">{answer.student_name}</p>
              <p className="truncate text-[11px]" style={{ color: COLORS.inkMuted }}>
                {answer.exam_title} · Question {answer.question_id}
              </p>
              <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                <Badge tone={reason}>{reason.label}</Badge>
                {answer.suspicion_score > 0 && (
                  <Badge tone={suspicion}>
                    {suspicion.label} · {answer.suspicion_score}
                  </Badge>
                )}
              </div>
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded p-1 hover:bg-[#F0F0F0]"
            aria-label="Close grading panel"
          >
            <X className="h-4 w-4" style={{ color: COLORS.inkMuted }} />
          </button>
        </header>

        {/* ---------- evidence ---------- */}
        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-4">
          <Section title="Question" right={<span className="text-[11px] tabular-nums" style={{ color: COLORS.inkMuted }}>{answer.max_marks} marks</span>}>
            <p className="text-sm leading-relaxed">{answer.prompt}</p>
          </Section>

          <Section title="Candidate's answer" right={
            answer.word_count ? (
              <span className="text-[11px] tabular-nums" style={{ color: COLORS.inkMuted }}>
                {answer.word_count} words
              </span>
            ) : null
          }>
            {answer.text_answer ? (
              <>
              <div
                className="rounded border px-3 py-2.5 text-sm leading-relaxed"
                style={{ borderColor: COLORS.border, backgroundColor: "#FAFAFA" }}
              >
                {answer.text_answer}
              </div>
              {answer.answer_language && answer.answer_language !== "en" && (
                <p className="mt-1 text-[11px]" style={{ color: COLORS.inkMuted }}>
                  Student answered in {({ hi: "Hindi", mr: "Marathi", kn: "Kannada", gu: "Gujarati" })[answer.answer_language] || answer.answer_language}.
                </p>
              )}
              </>
            ) : answer.image_answer_url ? (
              <div className="space-y-2">
                {/* The original is the answer; OCR below is only a reading
                    aid. Shown first and largest for that reason. */}
                <div
                  className="flex h-52 w-full items-center justify-center rounded border"
                  style={{ borderColor: COLORS.border, backgroundColor: "#FAFAFA" }}
                >
                  <div className="text-center">
                    <FileImage className="mx-auto h-8 w-8" style={{ color: COLORS.inkFaint }} />
                    <p className="mt-1.5 text-[11px]" style={{ color: COLORS.inkMuted }}>
                      Handwritten answer
                    </p>
                    <p className="text-[10px]" style={{ color: COLORS.inkFaint }}>
                      {answer.image_answer_url.split("/").pop()}
                    </p>
                  </div>
                </div>
                <Button
                  variant="secondary"
                  className="w-full"
                  onClick={() => window.open(uploadAssetUrl(answer.image_answer_url), "_blank", "noopener")}
                >
                  Open full resolution
                </Button>
              </div>
            ) : (
              <p className="text-sm italic" style={{ color: COLORS.inkFaint }}>
                Not attempted.
              </p>
            )}
          </Section>

          {/* OCR only appears for handwritten work, and always says how much
              to trust it. */}
          {answer.image_answer_url && (
            <Section
              icon={Languages}
              title="OCR transcript"
              right={
                answer.ocr_confidence !== null && answer.ocr_confidence !== undefined ? (
                  <span className="text-[11px] tabular-nums" style={{ color: COLORS.inkMuted }}>
                    {Math.round(answer.ocr_confidence * 100)}% · {answer.ocr_engine}
                  </span>
                ) : null
              }
            >
              {answer.ocr_text ? (
                <div
                  className="rounded border px-3 py-2.5 text-xs leading-relaxed"
                  style={{ borderColor: COLORS.border, backgroundColor: "#FAFAFA", color: COLORS.inkMuted }}
                >
                  {answer.ocr_text}
                  <p className="mt-2 text-[10px] italic" style={{ color: COLORS.inkFaint }}>
                    Machine transcript — mark from the image above, not from this text.
                  </p>
                </div>
              ) : (
                <div
                  className="flex items-start gap-2 rounded border px-3 py-2.5 text-xs"
                  style={{ borderColor: STATUS.critical.border, backgroundColor: STATUS.critical.bg, color: STATUS.critical.text }}
                >
                  <CircleSlash className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>
                    Nothing legible could be extracted from this scan. Mark it from the image directly.
                  </span>
                </div>
              )}
            </Section>
          )}

          <Section title="Model answer">
            <div
              className="rounded border px-3 py-2.5 text-sm leading-relaxed"
              style={{ borderColor: COLORS.accentBorder, backgroundColor: COLORS.accentSoft }}
            >
              {answer.model_answer}
            </div>
          </Section>

          {/* ---------- the suggestion ---------- */}
          <Section icon={Sparkles} title="AI suggestion" right={<Badge tone={confidence}>{confidence.label}</Badge>}>
            {answer.ai_score === null || answer.ai_score === undefined ? (
              <div
                className="rounded border px-3 py-3 text-xs"
                style={{ borderColor: COLORS.border, backgroundColor: "#FAFAFA", color: COLORS.inkMuted }}
              >
                No suggestion was produced for this answer — mark it from scratch.
              </div>
            ) : (
              <div className="rounded border" style={{ borderColor: COLORS.border }}>
                <div className="flex items-center justify-between gap-3 px-3 py-2.5">
                  <div className="flex items-baseline gap-1.5">
                    <span className="text-2xl font-semibold tabular-nums" style={{ color: COLORS.accent }}>
                      {answer.ai_score}
                    </span>
                    <span className="text-xs tabular-nums" style={{ color: COLORS.inkFaint }}>
                      / {answer.max_marks}
                    </span>
                    {answer.ai_model && (
                      <span className="ml-1.5 text-[10px]" style={{ color: COLORS.inkFaint }}>
                        {answer.ai_model}
                      </span>
                    )}
                  </div>
                  <Button variant="secondary" onClick={acceptSuggestion}>
                    <Check className="h-3.5 w-3.5" /> Use this score
                  </Button>
                </div>

                <p
                  className="border-t px-3 py-2.5 text-xs leading-relaxed"
                  style={{ borderColor: COLORS.border, color: COLORS.inkMuted }}
                >
                  {answer.ai_feedback}
                </p>

                {breakdown && (
                  <div className="border-t px-3 py-2.5" style={{ borderColor: COLORS.border }}>
                    <p className="mb-1.5 text-[11px] font-medium" style={{ color: COLORS.inkMuted }}>
                      Key concepts
                    </p>
                    <ul className="space-y-1">
                      {breakdown.matched?.map((concept) => (
                        <li key={concept} className="flex items-start gap-1.5 text-xs">
                          <Check className="mt-0.5 h-3.5 w-3.5 shrink-0" style={{ color: STATUS.good.text }} aria-hidden="true" />
                          <span>{concept}</span>
                        </li>
                      ))}
                      {breakdown.missed?.map((concept) => (
                        <li key={concept} className="flex items-start gap-1.5 text-xs">
                          <X className="mt-0.5 h-3.5 w-3.5 shrink-0" style={{ color: STATUS.critical.text }} aria-hidden="true" />
                          <span style={{ color: COLORS.inkMuted }}>{concept}</span>
                        </li>
                      ))}
                    </ul>
                    <p className="mt-2 text-[10px]" style={{ color: COLORS.inkFaint }}>
                      {breakdown.matched?.length ?? 0} of{" "}
                      {(breakdown.matched?.length ?? 0) + (breakdown.missed?.length ?? 0)} concepts matched
                    </p>
                  </div>
                )}
              </div>
            )}
          </Section>
        </div>

        {/* ---------- the decision ---------- */}
        <footer
          className="border-t px-5 py-3.5"
          style={{ borderColor: COLORS.border, backgroundColor: "#FAFAFA" }}
        >
          <div className="flex items-end gap-3">
            <div className="w-28">
              <label className="mb-1 block text-[11px] font-medium" htmlFor="final-score">
                Final mark
              </label>
              <div className="flex items-center gap-1.5">
                <input
                  id="final-score"
                  type="number"
                  min={0}
                  max={answer.max_marks}
                  step={0.5}
                  value={score}
                  onChange={(event) => {
                    setScore(event.target.value);
                    setTouched(true);
                  }}
                  placeholder="—"
                  className="w-16 rounded border px-2 py-1.5 text-sm tabular-nums outline-none focus:border-[#6264A7]"
                  style={{ borderColor: invalid ? STATUS.critical.border : COLORS.borderStrong }}
                />
                <span className="text-xs tabular-nums" style={{ color: COLORS.inkFaint }}>
                  / {answer.max_marks}
                </span>
              </div>
            </div>

            <div className="flex-1">
              <label className="mb-1 flex items-center gap-1 text-[11px] font-medium" htmlFor="examiner-comment">
                <MessageSquare className="h-3 w-3" aria-hidden="true" />
                Comment to the student
                <span style={{ color: COLORS.inkFaint }}>(optional)</span>
              </label>
              <input
                id="examiner-comment"
                value={comment}
                onChange={(event) => setComment(event.target.value)}
                placeholder="Why this mark…"
                className="w-full rounded border px-2 py-1.5 text-xs outline-none focus:border-[#6264A7]"
                style={{ borderColor: COLORS.borderStrong }}
              />
            </div>
          </div>

          {overMax && (
            <p className="mt-2 text-[11px]" style={{ color: STATUS.critical.text }}>
              This question carries {answer.max_marks} marks.
            </p>
          )}
          {negative && (
            <p className="mt-2 text-[11px]" style={{ color: STATUS.critical.text }}>
              A mark cannot be negative.
            </p>
          )}
          {numericScore !== null && !overMax && !negative && !isAllowedFraction && (
            <p className="mt-2 text-[11px]" style={{ color: STATUS.critical.text }}>
              Marks must be whole numbers or multiples of 0.5.
            </p>
          )}

          <div className="mt-3 flex items-center justify-between gap-3">
            <p className="text-[11px]" style={{ color: COLORS.inkFaint }}>
              Nothing is published until every answer on this paper has a mark.
            </p>
            <div className="flex gap-2">
              <Button variant="secondary" onClick={onClose}>
                Cancel
              </Button>
              <Button variant="primary" onClick={submit} disabled={numericScore === null || invalid}>
                Save mark
              </Button>
            </div>
          </div>
        </footer>
      </aside>
    </div>
  );
}
