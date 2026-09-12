/**
 * Design tokens.
 *
 * The palette is the Fluent-derived one the existing screens already use —
 * #6264A7 accent on #F5F5F5, Fluent's semantic pairs for state. It is
 * collected here rather than repeated as literals so the grading drawer and
 * the dashboard cannot drift into two slightly different greens.
 *
 * Two rules the data-display pieces follow, both of which are about being
 * readable rather than being pretty:
 *
 *   1. A status colour never carries meaning on its own. Every badge and
 *      meter built from STATUS ships an icon and a word as well, because
 *      #835900 and #A80000 are the same colour to a red-green colourblind
 *      reader, and because a screenshot printed in greyscale for a report
 *      still has to be gradeable.
 *
 *   2. SCORE_BANDS is an ordinal ramp — one hue, monotonically darker — not
 *      a set of unrelated colours. Score bands have a natural order, so the
 *      order belongs in the lightness. The steps were checked rather than
 *      eyeballed: single hue (2° spread), every adjacent lightness gap above
 *      the visible-step floor, and the lightest step at 2.10:1 against white
 *      so the low band is still visible on a white card.
 */

export const COLORS = {
  accent: "#6264A7",
  accentDark: "#464880",
  accentSoft: "#EDEDF6",
  accentBorder: "#C7C8E3",

  surface: "#FFFFFF",
  canvas: "#F5F5F5",
  border: "#E1E1E1",
  borderStrong: "#D1D1D1",

  ink: "#242424",
  inkMuted: "#616161",
  inkFaint: "#8A8A8A",
};

/**
 * Reserved for state. Never reused as a chart series colour — a series that
 * borrowed #A80000 would read as "this one is failing".
 *
 * Every pair below clears WCAG AA for text (4.5:1): good 4.63, warning 5.62,
 * critical 6.67, accent 7.22.
 */
export const STATUS = {
  good: { text: "#0E7A3C", bg: "#DBF3E0", border: "#B4E2C1" },
  warning: { text: "#835900", bg: "#FFF4CE", border: "#FCE49B" },
  serious: { text: "#8A4A15", bg: "#FDECD9", border: "#F5CDA6" },
  critical: { text: "#A80000", bg: "#FDE7E9", border: "#F1BBC0" },
  neutral: { text: "#444444", bg: "#F0F0F0", border: "#DDDDDD" },
  info: { text: "#464880", bg: "#EDEDF6", border: "#C7C8E3" },
};

/**
 * Ordinal ramp for score bands, light -> dark. Validated: monotone lightness,
 * adjacent gaps >= 0.06, single hue, light end 2.10:1 on white.
 */
export const SCORE_BANDS = ["#AEB0DA", "#9092C9", "#7375B5", "#5B5D9F", "#3F4170"];

/** The track behind a meter: a lighter step of the meter's own ramp, so the
 *  bar reads as one object rather than a coloured bar on a grey slot. */
export const METER_TRACK = "#E8E8F2";

/**
 * Suspicion score -> how worried to look.
 *
 * The thresholds mirror the server's: 40 is `FLAGGED_THRESHOLD` in
 * dashboard_router and the default `review_suspicion_threshold` on an exam.
 * If those move, this moves, or the badge will disagree with the queue.
 */
export function suspicionBand(score) {
  if (score >= 70) return { key: "critical", label: "High risk", ...STATUS.critical };
  if (score >= 40) return { key: "serious", label: "Flagged", ...STATUS.serious };
  if (score >= 15) return { key: "warning", label: "Minor flags", ...STATUS.warning };
  return { key: "good", label: "Clean", ...STATUS.good };
}

/** Score percentage -> band index into SCORE_BANDS. */
export function scoreBandIndex(percent) {
  if (percent >= 80) return 4;
  if (percent >= 65) return 3;
  if (percent >= 50) return 2;
  if (percent >= 35) return 1;
  return 0;
}

/**
 * The state word on a student's exam card. Mirrors `_card_state` in
 * dashboard_router: the server decides the state and the client only decides
 * how it looks, so a card can never say "Submitted" beside a Start button.
 */
export const EXAM_STATE = {
  scheduled: { label: "Scheduled", ...STATUS.neutral },
  available: { label: "Available now", ...STATUS.info },
  in_progress: { label: "In progress", ...STATUS.warning },
  submitted: { label: "Submitted", ...STATUS.neutral },
  under_review: { label: "Under review", ...STATUS.warning },
  published: { label: "Result published", ...STATUS.good },
  closed: { label: "Closed", ...STATUS.neutral },
};

/** Why an answer is sitting in the examiner's queue. Mirrors ReviewReason. */
export const REVIEW_REASON = {
  subjective: { label: "Needs judgement", ...STATUS.info },
  handwritten: { label: "Handwritten", ...STATUS.info },
  low_confidence: { label: "AI unsure", ...STATUS.warning },
  ocr_failed: { label: "Unreadable scan", ...STATUS.critical },
  flagged_session: { label: "Proctoring flag", ...STATUS.serious },
};

/** Compact large numbers: 1,284 / 12.9K / 1.4M. */
export function compact(value) {
  if (value === null || value === undefined) return "—";
  if (typeof value !== "number") return String(value);
  if (Math.abs(value) >= 1_000_000) return `${(value / 1_000_000).toFixed(1)}M`;
  if (Math.abs(value) >= 10_000) return `${(value / 1000).toFixed(1)}K`;
  return value.toLocaleString();
}

/** Seconds -> H:MM:SS or M:SS, for the exam countdown. */
export function formatClock(totalSeconds) {
  const safe = Math.max(0, Math.floor(totalSeconds ?? 0));
  const hours = Math.floor(safe / 3600);
  const minutes = Math.floor((safe % 3600) / 60);
  const seconds = safe % 60;
  const pad = (n) => String(n).padStart(2, "0");
  return hours > 0 ? `${hours}:${pad(minutes)}:${pad(seconds)}` : `${minutes}:${pad(seconds)}`;
}
