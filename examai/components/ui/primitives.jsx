"use client";

/**
 * The small pieces every screen is assembled from.
 *
 * They exist so the four views share one vocabulary: a badge means the same
 * thing on the student dashboard as in the grading drawer, and a number is
 * formatted the same way everywhere. Each takes its colours from lib/theme
 * rather than carrying its own literals.
 */

import { AlertTriangle, CheckCircle2, Info, ShieldAlert, XCircle } from "lucide-react";

import { COLORS, METER_TRACK, SCORE_BANDS, compact, scoreBandIndex } from "../../lib/theme";

/** Icon per status key. A colour never carries the meaning by itself. */
const STATUS_ICON = {
  good: CheckCircle2,
  warning: AlertTriangle,
  serious: ShieldAlert,
  critical: XCircle,
  info: Info,
  neutral: Info,
};

export function Badge({ tone, children, icon = true, className = "" }) {
  const Icon = STATUS_ICON[tone?.key] || null;
  return (
    <span
      className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium border whitespace-nowrap ${className}`}
      style={{ color: tone.text, backgroundColor: tone.bg, borderColor: tone.border }}
    >
      {icon && Icon ? <Icon className="h-3 w-3 shrink-0" aria-hidden="true" /> : null}
      {children}
    </span>
  );
}

export function Panel({ title, subtitle, action, children, className = "", bodyClass = "p-4" }) {
  return (
    <section
      className={`rounded-lg border bg-white ${className}`}
      style={{ borderColor: COLORS.border }}
    >
      {(title || action) && (
        <header
          className="flex items-center justify-between gap-3 border-b px-4 py-2.5"
          style={{ borderColor: COLORS.border }}
        >
          <div className="min-w-0">
            {title && <h2 className="text-sm font-semibold truncate">{title}</h2>}
            {subtitle && (
              <p className="text-[11px] leading-tight" style={{ color: COLORS.inkMuted }}>
                {subtitle}
              </p>
            )}
          </div>
          {action}
        </header>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  );
}

/**
 * One number with its label, and optionally a change against a named period.
 *
 * The value uses the font's proportional figures on purpose — tabular-nums
 * gives every digit the width of a zero, which makes a number like 121 look
 * gappy at this size. Tabular figures are for columns that must line up, and
 * a tile is not a column.
 */
export function StatTile({ label, value, delta, deltaLabel, tone, urgent = false, icon: Icon }) {
  const positive = typeof delta === "number" && delta > 0;
  const negative = typeof delta === "number" && delta < 0;

  return (
    <div
      className="rounded-lg border bg-white px-3.5 py-3"
      style={{
        borderColor: urgent ? tone?.border || COLORS.border : COLORS.border,
        backgroundColor: urgent ? tone?.bg || "#FFFFFF" : "#FFFFFF",
      }}
    >
      <div className="flex items-start justify-between gap-2">
        <p className="text-[11px] leading-tight" style={{ color: COLORS.inkMuted }}>
          {label}
        </p>
        {Icon && (
          <Icon
            className="h-3.5 w-3.5 shrink-0"
            style={{ color: urgent ? tone?.text : COLORS.inkFaint }}
            aria-hidden="true"
          />
        )}
      </div>
      <p
        className="mt-1.5 text-[26px] font-semibold leading-none"
        style={{ color: urgent ? tone?.text : COLORS.ink }}
      >
        {compact(value)}
      </p>
      {(delta !== undefined || deltaLabel) && (
        <p className="mt-1.5 text-[11px] leading-tight" style={{ color: COLORS.inkMuted }}>
          {typeof delta === "number" && (
            <span style={{ color: positive ? "#0E7A3C" : negative ? "#A80000" : COLORS.inkMuted }}>
              {positive ? "+" : ""}
              {delta}
            </span>
          )}{" "}
          {deltaLabel}
        </p>
      )}
    </div>
  );
}

/**
 * The one number a view leads with. Exactly one per screen — a second hero
 * makes both of them ordinary.
 */
export function HeroFigure({ value, unit, label, caption, tone }) {
  return (
    <div>
      <p className="text-[11px] leading-tight" style={{ color: COLORS.inkMuted }}>
        {label}
      </p>
      <p
        className="mt-1 text-5xl font-semibold leading-none"
        style={{ color: tone?.text || COLORS.ink }}
      >
        {compact(value)}
        {unit && <span className="text-2xl font-medium"> {unit}</span>}
      </p>
      {caption && (
        <p className="mt-1.5 text-xs" style={{ color: COLORS.inkMuted }}>
          {caption}
        </p>
      )}
    </div>
  );
}

/**
 * A single ratio against its limit.
 *
 * The unfilled track is a lighter step of the fill's own ramp rather than a
 * neutral grey, so the whole bar reads as one measurement. The numeric value
 * sits beside it because a bar alone cannot be read precisely.
 */
export function Meter({ value, max = 100, tone, label, showValue = true, height = 6 }) {
  const pct = Math.max(0, Math.min(100, (value / max) * 100));
  // The unfilled track is a lighter step of the fill's own ramp, not a neutral
  // grey, so a red meter and a green meter each read as one object rather than
  // as a coloured bar sitting in someone else's slot.
  const track = tone?.bg || METER_TRACK;
  return (
    <div>
      {(label || showValue) && (
        <div className="flex items-baseline justify-between gap-2 mb-1">
          {label && (
            <span className="text-[11px]" style={{ color: COLORS.inkMuted }}>
              {label}
            </span>
          )}
          {showValue && (
            <span className="text-[11px] font-medium tabular-nums" style={{ color: tone?.text || COLORS.ink }}>
              {value}
              <span style={{ color: COLORS.inkFaint }}>/{max}</span>
            </span>
          )}
        </div>
      )}
      <div
        className="w-full overflow-hidden rounded-full"
        style={{ height, backgroundColor: track }}
        role="meter"
        aria-valuenow={value}
        aria-valuemin={0}
        aria-valuemax={max}
        aria-label={label}
      >
        <div
          className="h-full rounded-full transition-[width] duration-500"
          style={{ width: `${pct}%`, backgroundColor: tone?.text || COLORS.accent }}
        />
      </div>
    </div>
  );
}

/**
 * Score distribution across ordered bands.
 *
 * Ordinal, not categorical: the bands have a natural order, so the order is
 * carried by lightness in a single hue. Colouring them as unrelated hues
 * would spend the identity channel re-encoding what bar height already shows.
 */
export function ScoreDistribution({ buckets, height = 132 }) {
  const peak = Math.max(...buckets.map((b) => b.count), 1);

  return (
    <div>
      <div className="flex items-end gap-[2px]" style={{ height }}>
        {buckets.map((bucket, index) => {
          const barHeight = Math.max(3, (bucket.count / peak) * height);
          return (
            <div key={bucket.label} className="flex-1 flex flex-col justify-end group relative">
              {/* Per-bar hover, so an exact count is available without
                  labelling every bar and crowding the axis. */}
              <div
                className="pointer-events-none absolute bottom-full left-1/2 -translate-x-1/2 mb-1 hidden group-hover:block z-10 whitespace-nowrap rounded px-1.5 py-1 text-[10px] text-white shadow"
                style={{ backgroundColor: COLORS.ink }}
              >
                {bucket.label}: {bucket.count} student{bucket.count === 1 ? "" : "s"}
              </div>
              <div
                className="rounded-t-[4px] w-full"
                style={{ height: barHeight, backgroundColor: SCORE_BANDS[index] || SCORE_BANDS[0] }}
              />
            </div>
          );
        })}
      </div>
      <div className="mt-1.5 flex gap-[2px]">
        {buckets.map((bucket) => (
          <span
            key={bucket.label}
            className="flex-1 text-center text-[9px] tabular-nums"
            style={{ color: COLORS.inkFaint }}
          >
            {bucket.label}
          </span>
        ))}
      </div>
    </div>
  );
}

/** A student's mark, coloured by which band it falls in. */
export function ScorePill({ score, max }) {
  if (score === null || score === undefined) {
    return (
      <span className="text-xs tabular-nums" style={{ color: COLORS.inkFaint }}>
        —
      </span>
    );
  }
  const percent = max ? (score / max) * 100 : 0;
  return (
    <span className="inline-flex items-baseline gap-1">
      <span
        className="text-sm font-semibold tabular-nums"
        style={{ color: SCORE_BANDS[scoreBandIndex(percent)] }}
      >
        {score}
      </span>
      <span className="text-[11px] tabular-nums" style={{ color: COLORS.inkFaint }}>
        / {max}
      </span>
    </span>
  );
}

export function Avatar({ name, size = 32 }) {
  const initials = (name || "?")
    .split(" ")
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  // Deterministic tint per name, so the same student keeps the same chip
  // colour across the queue and the results table.
  let hash = 0;
  for (let i = 0; i < (name || "").length; i++) {
    hash = (name || "").charCodeAt(i) + ((hash << 5) - hash);
  }
  const palette = [
    { bg: "#E8D5F2", text: "#5C2D91" },
    { bg: "#FDE0DD", text: "#A4262C" },
    { bg: "#D6ECF3", text: "#0B6A8F" },
    { bg: "#DBF3E0", text: "#0E7A3C" },
    { bg: "#FBE7C6", text: "#8A5A00" },
    { bg: "#E1E3FA", text: "#3B3EA8" },
    { bg: "#FCE1EC", text: "#A3195B" },
    { bg: "#D9F1EE", text: "#0F6B60" },
  ];
  const tint = palette[Math.abs(hash) % palette.length];

  return (
    <span
      className="inline-flex shrink-0 items-center justify-center rounded-full font-medium"
      style={{
        width: size,
        height: size,
        backgroundColor: tint.bg,
        color: tint.text,
        fontSize: size * 0.36,
      }}
      aria-hidden="true"
    >
      {initials}
    </span>
  );
}

export function Button({ variant = "secondary", children, className = "", ...rest }) {
  const styles = {
    primary: { backgroundColor: COLORS.accent, color: "#FFFFFF", borderColor: COLORS.accent },
    secondary: { backgroundColor: "#FFFFFF", color: COLORS.ink, borderColor: COLORS.borderStrong },
    danger: { backgroundColor: "#FFFFFF", color: "#A80000", borderColor: "#F1BBC0" },
    ghost: { backgroundColor: "transparent", color: COLORS.inkMuted, borderColor: "transparent" },
  }[variant];

  return (
    <button
      className={`inline-flex items-center justify-center gap-1.5 rounded border px-3 py-1.5 text-xs font-medium transition-opacity hover:opacity-85 disabled:opacity-45 disabled:cursor-not-allowed ${className}`}
      style={styles}
      {...rest}
    >
      {children}
    </button>
  );
}
