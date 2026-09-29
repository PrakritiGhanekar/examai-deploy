"use client";

/**
 * The exam itself: locked, timed, watched.
 *
 * Proctoring anomalies are shown in a central warning dialog and are also
 * persisted by the server for the examiner. The server remains authoritative
 * about escalation and automatic submission.
 *
 * The webcam panel is pinned and always visible — on large screens in the left
 * navigator, and on small screens in a compact strip below the header.
 * A monitor the candidate cannot see is worse than no monitor at all.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Clock,
  Eye,
  Flag,
  ImageIcon,
  Loader2,
  Lock,
  Maximize,
  ScanFace,
  Send,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Upload,
  Users,
  WifiOff,
  X,
} from "lucide-react";

import { errorDetail, uploadAssetUrl } from "../../lib/api";
import { PROCTOR_STATUS } from "../../lib/mockData";
import { COLORS, STATUS, formatClock } from "../../lib/theme";
import { useProctorSession } from "../../lib/proctoring/useProctorSession";
import { Badge, Button } from "../ui/primitives";
import { useI18n } from "../../lib/i18n";

/** Two-stage countdown: amber gives notice, red means immediate action. */
const WARNING_SECONDS = 600;
const URGENT_SECONDS = 300;
const MAX_IMAGE_BYTES = 8 * 1024 * 1024;
const ACCEPTED_IMAGE_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);

function translateProctorMessage(message, t) {
  if (!message) return message;
  let match = message.match(/^You left the exam window for ([\d.]+) seconds?\. This has been recorded for examiner review\.$/);
  if (match) return t("You left the exam window for {seconds} seconds. This has been recorded for examiner review.", { seconds: match[1] });
  match = message.match(/^No face detected for ([\d.]+)s\.$/);
  if (match) return t("No face detected for {seconds}s.", { seconds: match[1] });
  match = message.match(/^Gaze off-screen for ([\d.]+)s\.$/);
  if (match) return t("Gaze off-screen for {seconds}s.", { seconds: match[1] });
  match = message.match(/^Exited fullscreen during the exam\.$/);
  if (match) return t("Exited fullscreen during the exam.");
  match = message.match(/^Left the exam window (\d+) time\(s\); hidden for ([\d.]+)s\.(.*)$/);
  if (match) {
    const detail = t("Left the exam window {count} times; hidden for {seconds}s.", { count: match[1], seconds: match[2] });
    const warning = match[3].match(/Warning (\d+) of (\d+)\./);
    if (warning) return `${detail} ${t("Warning {number} of {total}.", { number: warning[1], total: warning[2] })}`;
    if (match[3].includes("final warning")) return `${detail} ${t("This is your final warning — the next violation will submit your exam automatically.")}`;
    return detail;
  }
  return message;
}

// ---------------------------------------------------------------------------
// Compact camera strip — always visible on small screens (mobile / tablet).
// On lg+ it is replaced by the full WebcamMonitor in the sidebar.
// ---------------------------------------------------------------------------

function CameraStrip({ status, demo, t }) {
  const faceOk = status.facePresent && status.faceCount === 1;
  const allOk = faceOk && status.gazeOnScreen && status.connected;

  const localVideoRef = useRef(null);
  useEffect(() => {
    if (!demo && localVideoRef.current && status.stream) {
      localVideoRef.current.srcObject = status.stream;
      localVideoRef.current.play().catch(() => {});
    }
  }, [demo, status.stream]);

  return (
    <div
      className="flex items-center gap-2 border-b px-4 py-1.5 lg:hidden"
      style={{
        borderColor: allOk ? COLORS.border : STATUS.warning.border,
        backgroundColor: allOk ? "#FFFFFF" : STATUS.warning.bg,
      }}
    >
      {/* Tiny camera feed */}
      <div className="relative shrink-0 h-10 w-[54px] overflow-hidden rounded bg-[#1A1A1A]">
        {demo ? (
          <div className="flex h-full w-full items-center justify-center">
            <Camera className="h-4 w-4 text-white/40" aria-hidden="true" />
          </div>
        ) : status.error ? (
          <div className="flex h-full w-full items-center justify-center">
            <AlertTriangle className="h-4 w-4 text-[#FF5252]" aria-hidden="true" />
          </div>
        ) : (
          <video
            ref={localVideoRef}
            muted
            playsInline
            className="h-full w-full scale-x-[-1] object-cover"
            aria-label="Webcam feed (monitoring)"
          />
        )}
        {!(status.error && !demo) && (
          <span className="absolute left-0.5 top-0.5 inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-[#FF5252]" />
        )}
      </div>

      {/* Status pills */}
      <div className="flex flex-wrap gap-1 text-[10px] font-medium">
        <span
          className="flex items-center gap-0.5 rounded px-1.5 py-0.5"
          style={{ backgroundColor: faceOk ? STATUS.good.bg : STATUS.warning.bg, color: faceOk ? STATUS.good.text : STATUS.warning.text }}
        >
          {status.faceCount > 1 ? <Users className="h-2.5 w-2.5" /> : <ScanFace className="h-2.5 w-2.5" />}
          {faceOk ? t("Face OK") : status.faceCount > 1 ? t("{count} faces", { count: status.faceCount }) : t("No face")}
        </span>
        <span
          className="flex items-center gap-0.5 rounded px-1.5 py-0.5"
          style={{ backgroundColor: status.gazeOnScreen ? STATUS.good.bg : STATUS.warning.bg, color: status.gazeOnScreen ? STATUS.good.text : STATUS.warning.text }}
        >
          <Eye className="h-2.5 w-2.5" />
          {status.gazeOnScreen ? t("Gaze OK") : t("Look at screen")}
        </span>
        <span
          className="flex items-center gap-0.5 rounded px-1.5 py-0.5"
          style={{ backgroundColor: status.connected ? STATUS.good.bg : STATUS.warning.bg, color: status.connected ? STATUS.good.text : STATUS.warning.text }}
        >
          <ShieldCheck className="h-2.5 w-2.5" />
          {status.connected ? t("Monitored") : t("Reconnecting…")}
        </span>
      </div>

      <span className="ml-auto shrink-0 text-[9px] font-medium" style={{ color: STATUS.critical.text }}>
        ● {t("Recording")}
      </span>
    </div>
  );
}


function WebcamMonitor({ videoRef, status, demo, t }) {
  const tags = [
    {
      key: "face",
      ok: status.facePresent && status.faceCount === 1,
      icon: status.faceCount > 1 ? Users : ScanFace,
      okLabel: t("Face verified"),
      badLabel: status.faceCount > 1 ? t("{count} faces in frame", { count: status.faceCount }) : t("Face not detected"),
    },
    {
      key: "gaze",
      ok: status.gazeOnScreen,
      icon: Eye,
      okLabel: t("Gaze tracking active"),
      badLabel: t("Looking away from screen"),
    },
    {
      key: "link",
      ok: status.connected,
      icon: status.connected ? ShieldCheck : WifiOff,
      okLabel: t("Monitoring linked"),
      badLabel: t("Reconnecting…"),
    },
  ];

  return (
    <div className="rounded-lg border bg-white" style={{ borderColor: COLORS.border }}>
      <div className="relative aspect-[4/3] overflow-hidden rounded-t-lg bg-[#1A1A1A]">
        {demo ? (
          // Screenshot mode: no camera is opened, so stand in for the feed
          // rather than showing a dead black rectangle.
          <div className="flex h-full w-full items-center justify-center">
            <div className="text-center">
              <Camera className="mx-auto h-7 w-7 text-white/40" aria-hidden="true" />
              <p className="mt-1.5 text-[10px] text-white/50">{t("Camera feed")}</p>
            </div>
          </div>
        ) : (
          <video
            ref={videoRef}
            muted
            playsInline
            className="h-full w-full scale-x-[-1] object-cover"
            aria-label={t("Your webcam feed")}
          />
        )}

        <span className="absolute left-2 top-2 flex items-center gap-1 rounded bg-black/55 px-1.5 py-0.5 text-[10px] font-medium text-white">
          <span className="inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-[#FF5252]" aria-hidden="true" />
          {t("Recording flags")}
        </span>

        {!status.visionReady && !demo && (
          <span className="absolute right-2 top-2 flex items-center gap-1 rounded bg-black/55 px-1.5 py-0.5 text-[10px] text-white">
            {status.error ? (
              <>
                <AlertTriangle className="h-2.5 w-2.5 text-[#FF5252]" aria-hidden="true" />
                <span className="text-[#FF5252]">{t("Camera Error")}</span>
              </>
            ) : (
              <>
                <Loader2 className="h-2.5 w-2.5 animate-spin" aria-hidden="true" />
                {t("Starting…")}
              </>
            )}
          </span>
        )}
      </div>

      <ul className="space-y-1 p-2">
        {tags.map(({ key, ok, icon: Icon, okLabel, badLabel }) => (
          <li
            key={key}
            className="flex items-center gap-1.5 rounded px-1.5 py-1 text-[10px] font-medium"
            style={{
              backgroundColor: ok ? STATUS.good.bg : STATUS.warning.bg,
              color: ok ? STATUS.good.text : STATUS.warning.text,
            }}
          >
            <Icon className="h-3 w-3 shrink-0" aria-hidden="true" />
            <span className="truncate">{ok ? okLabel : badLabel}</span>
          </li>
        ))}
      </ul>

      <p className="border-t px-2 py-1.5 text-[9px] leading-snug" style={{ borderColor: COLORS.border, color: COLORS.inkFaint }}>
        {t("Analysis runs on this device. No video is uploaded — only the resulting flags.")}
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Question rendering
// ---------------------------------------------------------------------------

function QuestionBody({
  t,
  language,
  question,
  answer,
  onAnswer,
  onSelectImage,
  onUpload,
  onCancelImage,
  onRemoveImage,
  pendingImage,
  uploading,
  uploadProgress,
  removingImage,
  fileInputRef,
  cameraInputRef,
}) {
  const [dragging, setDragging] = useState(false);
  const words = (answer?.text_answer || "").trim().split(/\s+/).filter(Boolean).length;
  const overLimit = question.word_limit && words > question.word_limit;

  if (question.question_type === "mcq" || question.question_type === "multi_select") {
    const selected = answer?.selected_option_ids || [];
    const multi = question.question_type === "multi_select";

    return (
      <ul className="space-y-2">
        {question.options.map((option) => {
          const checked = selected.includes(option.id);
          return (
            <li key={option.id}>
              <label
                className="flex cursor-pointer items-start gap-2.5 rounded border px-3 py-2.5 transition-colors hover:bg-[#FAFAFA]"
                style={{
                  borderColor: checked ? COLORS.accent : COLORS.borderStrong,
                  backgroundColor: checked ? COLORS.accentSoft : "#FFFFFF",
                }}
              >
                <input
                  type={multi ? "checkbox" : "radio"}
                  name={`q-${question.id}`}
                  checked={checked}
                  onChange={() => {
                    const next = multi
                      ? checked
                        ? selected.filter((id) => id !== option.id)
                        : [...selected, option.id]
                      : [option.id];
                    onAnswer({ selected_option_ids: next });
                  }}
                  className="mt-0.5 h-3.5 w-3.5 shrink-0 accent-[#6264A7]"
                />
                <span className="text-sm" lang={language}>{language === "en" ? option.text : question.translations?.[language]?.options?.[String(option.id)] || option.text}</span>
              </label>
            </li>
          );
        })}
      </ul>
    );
  }

  if (question.question_type === "image_upload") {
    const uploaded = uploadAssetUrl(answer?.image_thumbnail_url || answer?.image_answer_url);
    const preview = pendingImage?.previewUrl || uploaded;
    return (
      <div
        className="flex flex-col items-center justify-center rounded-lg border-2 border-dashed px-4 py-5 text-center transition-colors"
        style={{
          borderColor: dragging ? COLORS.accent : preview ? STATUS.good.border : COLORS.borderStrong,
          backgroundColor: dragging ? COLORS.accentSoft : preview ? STATUS.good.bg : "#FAFAFA",
        }}
        onDragEnter={(event) => { event.preventDefault(); setDragging(true); }}
        onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false);
        }}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          const file = event.dataTransfer.files?.[0];
          if (file) onSelectImage?.(file);
        }}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          className="hidden"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) onSelectImage?.(file);
            event.target.value = "";
          }}
        />
        <input
          ref={cameraInputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          capture="environment"
          className="hidden"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) onSelectImage?.(file);
            event.target.value = "";
          }}
        />
        {preview ? (
          <>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={preview}
              alt={pendingImage ? "Selected handwritten answer preview" : "Uploaded handwritten answer"}
              className="max-h-72 max-w-full rounded border bg-white object-contain shadow-sm"
              style={{ borderColor: COLORS.border }}
            />
            <p className="mt-2 text-xs font-medium">
              {pendingImage ? t("Check the image before uploading") : t("Your working has been uploaded")}
            </p>
            <p className="mt-0.5 text-[11px]" style={{ color: COLORS.inkMuted }}>
              {pendingImage
                ? `${pendingImage.file.name} · ${(pendingImage.file.size / 1024 / 1024).toFixed(1)} MB`
                : answer.image_answer_url?.split("/").pop()}
            </p>
          </>
        ) : (
          <>
            <ImageIcon className="h-7 w-7" style={{ color: COLORS.inkFaint }} aria-hidden="true" />
            <p className="mt-2 text-xs font-medium">
              {dragging ? t("Drop the image here") : t("Photograph your working or drag an image here")}
            </p>
            <p className="mt-0.5 text-[11px]" style={{ color: COLORS.inkMuted }}>
              JPEG, PNG or WEBP · up to 8 MB
            </p>
          </>
        )}
        {uploading && (
          <div className="mt-3 w-full max-w-sm" aria-label={`Upload ${uploadProgress}% complete`}>
            <div className="h-1.5 overflow-hidden rounded-full bg-white">
              <div className="h-full rounded-full bg-[#6264A7] transition-[width]" style={{ width: `${uploadProgress}%` }} />
            </div>
            <p className="mt-1 text-[10px]" style={{ color: COLORS.inkMuted }}>{t("Uploading…")} {uploadProgress}%</p>
          </div>
        )}
        <div className="mt-3 flex flex-wrap justify-center gap-2">
          {pendingImage ? (
            <>
              <Button variant="primary" disabled={uploading} onClick={() => onUpload?.(pendingImage.file)}>
                {uploading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Upload className="h-3.5 w-3.5" />}
                {uploading ? t("Uploading…") : uploaded ? t("Upload replacement") : t("Upload answer")}
              </Button>
              <Button variant="secondary" disabled={uploading} onClick={onCancelImage}>
                <X className="h-3.5 w-3.5" /> {t("Cancel selection")}
              </Button>
            </>
          ) : (
            <>
              <Button variant="secondary" disabled={uploading || removingImage} onClick={() => fileInputRef?.current?.click()}>
                <Upload className="h-3.5 w-3.5" /> {uploaded ? t("Choose replacement") : t("Choose image")}
              </Button>
              <Button variant="secondary" disabled={uploading || removingImage} onClick={() => cameraInputRef?.current?.click()}>
                <Camera className="h-3.5 w-3.5" /> {t("Use camera")}
              </Button>
              {uploaded && (
                <Button variant="secondary" disabled={removingImage} onClick={onRemoveImage}>
                  {removingImage ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Trash2 className="h-3.5 w-3.5" />}
                  {removingImage ? t("Removing…") : t("Remove")}
                </Button>
              )}
            </>
          )}
        </div>
      </div>
    );
  }

  return (
    <div>
      <textarea
        rows={question.question_type === "long_answer" ? 12 : 4}
        value={answer?.text_answer || ""}
        onChange={(event) => onAnswer({ text_answer: event.target.value })}
        placeholder={t("Type your answer…")}
        lang={language}
        dir="auto"
        className="w-full resize-y rounded border px-3 py-2.5 text-sm leading-relaxed outline-none focus:border-[#6264A7]"
        style={{ borderColor: overLimit ? STATUS.critical.border : COLORS.borderStrong }}
      />
      {question.word_limit && (
        <p
          className="mt-1 text-right text-[11px] tabular-nums"
          style={{ color: overLimit ? STATUS.critical.text : COLORS.inkFaint }}
        >
          {words} / {question.word_limit} {t("words")}
          {overLimit && ` — ${t("over the limit, this will not save")}`}
        </p>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------

/**
 * `paper` supplied -> render it and save nothing (the /demo route).
 * `paper` absent   -> fetch the real paper and persist every change.
 *
 * Fetching the paper is what starts the server clock, so it happens once, on
 * mount, and never on a re-render.
 */
export default function ProctoredExam({ examId = 41, demo = true, paper: fixture = null, onExit }) {
  const { t, language } = useI18n();
  const [paper, setPaper] = useState(fixture);
  const [socketToken, setSocketToken] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [index, setIndex] = useState(fixture ? 3 : 0);
  const [answers, setAnswers] = useState(() =>
    Object.fromEntries((fixture?.answers ?? []).map((a) => [a.question_id, a]))
  );
  const [saveState, setSaveState] = useState("saved");
  const [confirming, setConfirming] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadingQuestionId, setUploadingQuestionId] = useState(null);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [removingImage, setRemovingImage] = useState(false);
  const [removingQuestionId, setRemovingQuestionId] = useState(null);
  const [pendingImages, setPendingImages] = useState({});
  const [saveError, setSaveError] = useState(null);
  const [violationModal, setViolationModal] = useState(null); // { title, body }
  const [dismissedServerWarning, setDismissedServerWarning] = useState(null);
  const [navigatorFilter, setNavigatorFilter] = useState("all");
  const fileInputRef = useRef(null);
  const cameraInputRef = useRef(null);
  const previewUrlsRef = useRef(new Set());
  const lastRestrictionRef = useRef({ action: null, at: 0 });

  // Debounce handle per question, so typing an essay is one save a second
  // rather than one per keystroke.
  const saveTimers = useRef({});

  // The clock is anchored to the server's number and ticked locally between
  // responses. Every save returns a fresh seconds_remaining which replaces the
  // anchor, so a tampered client clock changes what the candidate sees and
  // nothing the server will accept. Declared here, above the loader that
  // seeds it.
  const [seconds, setSeconds] = useState(fixture?.seconds_remaining ?? 0);

  // Fetching the paper is what starts the server clock, so this runs once on
  // mount and is deliberately not keyed on anything that changes.
  useEffect(() => {
    if (fixture) return undefined;
    let cancelled = false;

    (async () => {
      try {
        // Admission first. /start issues the exam token and stashes it in an
        // httpOnly cookie, and its failure — window closed, not enrolled — is
        // the one the candidate should see *before* the exam chrome appears.
        // The other routes would auto-issue a token on demand, but then the
        // first thing a shut-out candidate meets is a save error.
        const admission = await fetch(`/api/exams/${examId}/start`, { method: "POST" });
        const admissionBody = await admission.json().catch(() => null);
        if (!admission.ok) {
          if (!cancelled) setLoadError(errorDetail(admissionBody, "Admission denied."));
          return;
        }

        const consent = await fetch(`/api/exams/${examId}/proctoring-consent`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ accepted: true }),
        });
        if (!consent.ok) {
          const consentBody = await consent.json().catch(() => null);
          if (!cancelled) {
            setLoadError(errorDetail(consentBody, "Proctoring consent could not be recorded."));
          }
          return;
        }

        if (!cancelled) setSocketToken(admissionBody?.socket_token || null);
      } catch {
        if (!cancelled) setLoadError("Could not reach the server.");
        return;
      }

      try {
        // We do not wait for the socket to connect. The student should see
        // their paper immediately. The socket will connect in the background.
        // (FastAPI doesn't have a built-in way to broadcast "a student just
        // joined" unless they do something, so they must hit a route.)

        // We explicitly hit /paper as a GET rather than folding it into /start
        // so that the browser can cache it if the candidate reloads.
        const res = await fetch(`/api/exams/${examId}/paper`, { cache: "no-store" });
        const data = await res.json();
        if (cancelled) return;
        if (!res.ok) {
          setLoadError(errorDetail(data, "This exam could not be opened."));
          return;
        }
        setPaper(data);
        setSeconds(data.seconds_remaining ?? 0);
        setAnswers(Object.fromEntries((data.answers ?? []).map((a) => [a.question_id, a])));
      } catch {
        if (!cancelled) setLoadError("Could not reach the server.");
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [examId, fixture]);

  const { videoRef, status, requestFullscreen } = useProctorSession({
    examId,
    demo,
    enabled: demo || Boolean(socketToken),
    socketToken,
    onWarning: setViolationModal,
  });
  const liveStatus = demo
    ? {
        ...status,
        // Server-side values the demo hook never receives, because no socket
        // is opened. Everything else — face presence, gaze, connection — comes
        // from the hook, so the indicators still animate.
        suspicionScore: PROCTOR_STATUS.suspicion_score,
        violations: PROCTOR_STATUS.violations,
        maxViolations: PROCTOR_STATUS.max_violations,
        warningsIssued: PROCTOR_STATUS.warnings_issued,
        maxWarnings: PROCTOR_STATUS.max_warnings,
        message: PROCTOR_STATUS.message,
      }
    : status;

  useEffect(() => {
    const timer = setInterval(() => setSeconds((s) => Math.max(0, s - 1)), 1000);
    return () => clearInterval(timer);
  }, []);

  const question = paper?.questions?.[index];
  const answered = useMemo(
    () =>
      new Set(
        Object.entries(answers)
          .filter(([, a]) => a?.selected_option_ids?.length || a?.text_answer?.trim() || a?.image_answer_url)
          .map(([id]) => Number(id))
      ),
    [answers]
  );

  const flagged = useMemo(
    () => new Set(
      Object.entries(answers)
        .filter(([, answer]) => answer?.is_flagged)
        .map(([id]) => Number(id))
    ),
    [answers]
  );

  const navigatorQuestions = useMemo(
    () => paper?.questions
      ?.map((item, position) => ({ item, position }))
      .filter(({ item }) => {
        if (navigatorFilter === "answered") return answered.has(item.id);
        if (navigatorFilter === "unanswered") return !answered.has(item.id);
        if (navigatorFilter === "flagged") return flagged.has(item.id);
        return true;
      }) ?? [],
    [paper, navigatorFilter, answered, flagged]
  );

  const urgent = seconds <= URGENT_SECONDS;
  const clockWarning = !urgent && seconds <= WARNING_SECONDS;
  const clockTone = urgent ? STATUS.critical : clockWarning ? STATUS.warning : null;
  const displayedWarning = violationModal || (
    liveStatus.message && liveStatus.message !== dismissedServerWarning
      ? { type: "server", title: t("Proctoring warning"), body: translateProctorMessage(liveStatus.message, t) }
      : null
  );

  const persist = async (questionId, payload) => {
      setSaveState("saving");
      try {
        const res = await fetch(`/api/exams/${examId}/answers/${questionId}`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const ack = await res.json();
        if (!res.ok) {
          // The word-limit refusal and the time-up 409 both arrive here, and
          // both are written to be shown to the candidate as-is.
          setSaveState("error");
          setSaveError(errorDetail(ack, "That answer could not be saved."));
          return;
        }
        setSaveError(null);
        setSaveState("saved");
        // Re-anchor the countdown on every acknowledgement.
        if (typeof ack.seconds_remaining === "number") setSeconds(ack.seconds_remaining);
    } catch {
      setSaveState("error");
      setSaveError("Could not reach the server. Your answer is not saved.");
    }
  };

  const recordAnswer = (patch) => {
    const questionId = question.id;
    setAnswers((current) => ({
      ...current,
      [questionId]: { ...(current[questionId] || { question_id: questionId }), ...patch, answer_language: language },
    }));

    if (demo) {
      setSaveState("saving");
      setTimeout(() => setSaveState("saved"), 600);
      return;
    }

    // An option click should be durable immediately; prose is debounced so a
    // 300-word essay is a save a second rather than one per keystroke.
    const immediate = patch.selected_option_ids !== undefined;
    clearTimeout(saveTimers.current[questionId]);

    if (immediate) {
      persist(questionId, { selected_option_ids: patch.selected_option_ids, answer_language: language });
    } else {
      setSaveState("saving");
      saveTimers.current[questionId] = setTimeout(
        () => persist(questionId, { text_answer: patch.text_answer, answer_language: language }),
        900
      );
    }
  };

  const toggleQuestionFlag = () => {
    const questionId = question.id;
    const isFlagged = !Boolean(answers[questionId]?.is_flagged);
    setAnswers((current) => ({
      ...current,
      [questionId]: {
        ...(current[questionId] || { question_id: questionId }),
        is_flagged: isFlagged,
      },
    }));

    if (demo) return;
    persist(questionId, { is_flagged: isFlagged });
  };

  useEffect(() => () => {
    previewUrlsRef.current.forEach((url) => URL.revokeObjectURL(url));
    previewUrlsRef.current.clear();
  }, []);

  const selectImage = (file) => {
    if (!file) return;
    if (!ACCEPTED_IMAGE_TYPES.has(file.type)) {
      setSaveError("Choose a JPEG, PNG, or WEBP image.");
      return;
    }
    if (file.size > MAX_IMAGE_BYTES) {
      setSaveError(`That image is ${(file.size / 1024 / 1024).toFixed(1)} MB. The limit is 8 MB.`);
      return;
    }

    const questionId = question.id;
    const previewUrl = URL.createObjectURL(file);
    const validator = new Image();
    validator.onload = () => {
      const previous = pendingImages[questionId]?.previewUrl;
      if (previous) {
        URL.revokeObjectURL(previous);
        previewUrlsRef.current.delete(previous);
      }
      previewUrlsRef.current.add(previewUrl);
      setPendingImages((current) => ({ ...current, [questionId]: { file, previewUrl } }));
      setSaveError(null);
    };
    validator.onerror = () => {
      URL.revokeObjectURL(previewUrl);
      setSaveError("That file could not be opened as an image. Choose another file.");
    };
    validator.src = previewUrl;
  };

  const cancelPendingImage = (questionId) => {
    setPendingImages((current) => {
      const selected = current[questionId];
      if (selected?.previewUrl) {
        URL.revokeObjectURL(selected.previewUrl);
        previewUrlsRef.current.delete(selected.previewUrl);
      }
      const next = { ...current };
      delete next[questionId];
      return next;
    });
  };

  // The browser cannot make a web exam cheat-proof, but it can block the
  // common clipboard/context-menu paths and leave an auditable event. Text
  // selection remains available inside answer controls for accessibility and
  // editing, while the question content itself is not selectable.
  useEffect(() => {
    if (!paper) return undefined;

    const report = (action) => {
      const now = Date.now();
      const previous = lastRestrictionRef.current;
      if (previous.action === action && now - previous.at < 1200) return;
      lastRestrictionRef.current = { action, at: now };

      setViolationModal({
        type: "restricted_action",
        title: t("Action blocked during the exam"),
        body: t("{action} is disabled while the examination is in progress. This attempt has been recorded for the examiner.", { action }),
      });

      if (!demo) {
        fetch(`/api/exams/${examId}/proctor-event`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            event_type: "other",
            severity: "low",
            detail: `Blocked exam action: ${action}.`,
            signal_data: { action, source: "exam_restrictions" },
          }),
        }).catch(() => {});
      }
    };

    const block = (action) => (event) => {
      event.preventDefault();
      report(action);
    };
    const blockSelection = (event) => {
      const tag = event.target?.tagName?.toLowerCase();
      if (["input", "textarea", "select"].includes(tag)) return;
      event.preventDefault();
      report("Text selection");
    };

    const handlers = {
      contextmenu: block("Right-click"),
      copy: block("Copy"),
      cut: block("Cut"),
      paste: block("Paste"),
      selectstart: blockSelection,
    };
    Object.entries(handlers).forEach(([name, handler]) => document.addEventListener(name, handler));
    return () => Object.entries(handlers).forEach(([name, handler]) => document.removeEventListener(name, handler));
  }, [paper, demo, examId, t]);

  const uploadImage = (questionId, file) => {
    if (!file) return;
    if (demo) {
      const selected = pendingImages[questionId];
      setAnswers((current) => ({
        ...current,
        [questionId]: {
          ...(current[questionId] || { question_id: questionId }),
          image_answer_url: selected?.previewUrl || null,
          image_thumbnail_url: null,
        },
      }));
      setPendingImages((current) => {
        const next = { ...current };
        delete next[questionId];
        return next;
      });
      return;
    }

    setUploading(true);
    setUploadingQuestionId(questionId);
    setUploadProgress(0);
    const form = new FormData();
    form.append("file", file);
    const request = new XMLHttpRequest();
    request.open("POST", `/api/exams/${examId}/answers/${questionId}/image`);
    request.responseType = "json";
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) setUploadProgress(Math.round((event.loaded / event.total) * 100));
    };
    request.onload = () => {
      const out = request.response || {};
      if (request.status < 200 || request.status >= 300) {
        setSaveError(errorDetail(out, "That image could not be uploaded. Your previous upload is unchanged."));
      } else {
        setAnswers((current) => ({
          ...current,
          [questionId]: {
            ...(current[questionId] || { question_id: questionId }),
            image_answer_url: out.image_answer_url,
            image_thumbnail_url: out.image_thumbnail_url,
          },
        }));
        if (typeof out.seconds_remaining === "number") setSeconds(out.seconds_remaining);
        cancelPendingImage(questionId);
        setSaveError(null);
      }
      setUploading(false);
      setUploadingQuestionId(null);
      setUploadProgress(0);
    };
    request.onerror = () => {
      setSaveError("Could not reach the server. The image is not saved.");
      setUploading(false);
      setUploadingQuestionId(null);
      setUploadProgress(0);
    };
    request.send(form);
  };

  const removeImage = async (questionId) => {
    if (demo) {
      setAnswers((current) => ({
        ...current,
        [questionId]: {
          ...(current[questionId] || { question_id: questionId }),
          image_answer_url: null,
          image_thumbnail_url: null,
        },
      }));
      return;
    }

    setRemovingImage(true);
    setRemovingQuestionId(questionId);
    try {
      const response = await fetch(`/api/exams/${examId}/answers/${questionId}/image`, { method: "DELETE" });
      const out = await response.json().catch(() => ({}));
      if (!response.ok) {
        setSaveError(errorDetail(out, "That image could not be removed."));
        return;
      }
      setAnswers((current) => ({
        ...current,
        [questionId]: {
          ...(current[questionId] || { question_id: questionId }),
          image_answer_url: null,
          image_thumbnail_url: null,
        },
      }));
      if (typeof out.seconds_remaining === "number") setSeconds(out.seconds_remaining);
      setSaveError(null);
    } catch {
      setSaveError("Could not reach the server. The uploaded image was not removed.");
    } finally {
      setRemovingImage(false);
      setRemovingQuestionId(null);
    }
  };

  const submitPaper = async () => {
    if (demo) {
      onExit?.();
      return;
    }

    setSubmitting(true);
    try {
      // Flush anything still sitting in a debounce before handing in.
      Object.values(saveTimers.current).forEach(clearTimeout);
      const res = await fetch(`/api/exams/${examId}/submit`, { method: "POST" });
      const out = await res.json();
      if (!res.ok && res.status !== 409) {
        setSaveError(errorDetail(out, "The paper could not be submitted."));
        setSubmitting(false);
        return;
      }
      onExit?.();
    } catch {
      setSaveError("Could not reach the server. Try again.");
      setSubmitting(false);
    }
  };

  if (loadError) {
    return (
      <div className="flex min-h-screen items-center justify-center px-4" style={{ backgroundColor: COLORS.canvas }}>
        <div className="max-w-sm rounded-lg border bg-white p-6 text-center" style={{ borderColor: STATUS.critical.border }}>
          <AlertTriangle className="mx-auto h-7 w-7" style={{ color: STATUS.critical.text }} aria-hidden="true" />
          <h1 className="mt-2 text-sm font-semibold">{t("This exam could not be opened")}</h1>
          <p className="mt-1.5 text-xs" style={{ color: COLORS.inkMuted }}>{loadError}</p>
          <Button variant="secondary" className="mt-3" onClick={onExit}>
            {t("Back to my exams")}
          </Button>
        </div>
      </div>
    );
  }

  if (!paper || !question) {
    return (
      <div className="flex min-h-screen items-center justify-center" style={{ backgroundColor: COLORS.canvas }}>
        <div className="flex items-center gap-2 text-xs" style={{ color: COLORS.inkMuted }}>
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          {t("Loading exam…")}
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col" style={{ backgroundColor: COLORS.canvas, color: COLORS.ink }}>
      {/* ---------- locked header ---------- */}
      <header className="sticky top-0 z-20 border-b bg-white" style={{ borderColor: COLORS.border }}>
        <div className="flex items-center justify-between gap-2 px-3 py-2.5 sm:gap-4 sm:px-4">
          <div className="flex min-w-0 items-center gap-2.5">
            <Lock className="h-4 w-4 shrink-0" style={{ color: COLORS.accent }} aria-hidden="true" />
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold leading-tight">{paper.title}</p>
              <p className="text-[11px] leading-tight" style={{ color: COLORS.inkMuted }}>
                {paper.subject} · {t("{count} questions · {minutes} min", { count: paper.questions.length, minutes: Math.max(1, Math.ceil((paper.seconds_remaining || 60) / 60)) })}
              </p>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-1.5 sm:gap-3">
            <span className="hidden items-center gap-1.5 text-[11px] sm:flex" style={{ color: COLORS.inkMuted }}>
              {saveState === "saving" ? (
                <>
                  <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" /> {t("Saving…")}
                </>
              ) : saveState === "error" ? (
                <>
                  <AlertTriangle className="h-3 w-3" style={{ color: STATUS.critical.text }} aria-hidden="true" />
                  <span style={{ color: STATUS.critical.text }}>{t("Not saved")}</span>
                </>
              ) : (
                <>
                  <CheckCircle2 className="h-3 w-3" style={{ color: STATUS.good.text }} aria-hidden="true" /> {t("All answers saved")}
                </>
              )}
            </span>

            <div
              className="flex items-center gap-1.5 rounded border px-2.5 py-1"
              style={{
                borderColor: clockTone?.border || COLORS.borderStrong,
                backgroundColor: clockTone?.bg || "#FFFFFF",
              }}
            >
              <Clock className="h-3.5 w-3.5" style={{ color: clockTone?.text || COLORS.inkMuted }} aria-hidden="true" />
              <span
                className="text-sm font-semibold tabular-nums"
                style={{ color: clockTone?.text || COLORS.ink }}
              >
                {formatClock(seconds)}
              </span>
            </div>

            <Button variant="secondary" onClick={requestFullscreen} className="hidden sm:inline-flex">
              <Maximize className="h-3.5 w-3.5" /> {t("Fullscreen")}
            </Button>
            <Button variant="primary" onClick={() => setConfirming(true)} className="min-h-10 px-3 sm:px-4">
              <Send className="h-3.5 w-3.5" /> <span className="hidden sm:inline">{t("Submit")}</span>
            </Button>
          </div>
        </div>

        {saveError && (
          <div
            className="flex items-center gap-2 border-t px-4 py-2 text-xs"
            style={{ borderColor: STATUS.critical.border, backgroundColor: STATUS.critical.bg, color: STATUS.critical.text }}
            role="alert"
          >
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span className="flex-1">{saveError}</span>
            <button onClick={() => setSaveError(null)} className="rounded p-0.5" aria-label="Dismiss">
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}

      </header>

      {/* The always-visible camera strip for smaller screens (hidden on lg where the sidebar takes over) */}
      <CameraStrip status={liveStatus} demo={demo} t={t} />

      {/* Compact question navigation for phones and tablets. */}
      <div className="border-b bg-white px-3 py-2 lg:hidden" style={{ borderColor: COLORS.border }}>
        <div className="mb-2 flex items-center justify-between gap-2">
          <label className="text-[10px] font-medium" style={{ color: COLORS.inkMuted }} htmlFor="mobile-question-filter">
              {t("Question view")}
          </label>
          <select
            id="mobile-question-filter"
            value={navigatorFilter}
            onChange={(event) => setNavigatorFilter(event.target.value)}
            className="rounded border bg-white px-2 py-1 text-[10px]"
            style={{ borderColor: COLORS.borderStrong }}
          >
            <option value="all">{t("All")} ({paper.questions.length})</option>
            <option value="answered">{t("Answered")} ({answered.size})</option>
            <option value="unanswered">{t("Unanswered")} ({paper.questions.length - answered.size})</option>
            <option value="flagged">{t("Flagged")} ({flagged.size})</option>
          </select>
        </div>
        <div className="flex gap-1.5 overflow-x-auto pb-1">
          {navigatorQuestions.map(({ item: itemQuestion, position }) => {
            const done = answered.has(itemQuestion.id);
            const marked = flagged.has(itemQuestion.id);
            const current = position === index;
            return (
              <button
                key={itemQuestion.id}
                type="button"
                onClick={() => setIndex(position)}
                className="flex h-8 min-w-8 items-center justify-center gap-0.5 rounded border text-[11px] font-medium"
                style={{
                  borderColor: current ? COLORS.accent : marked ? STATUS.warning.border : done ? STATUS.good.border : COLORS.borderStrong,
                  backgroundColor: current ? COLORS.accent : marked ? STATUS.warning.bg : done ? STATUS.good.bg : "#FFFFFF",
                  color: current ? "#FFFFFF" : marked ? STATUS.warning.text : done ? STATUS.good.text : COLORS.inkMuted,
                }}
                aria-label={`Question ${position + 1}${done ? ", answered" : ", not answered"}${marked ? ", flagged for review" : ""}`}
                aria-current={current ? "step" : undefined}
              >
                <span>{position + 1}</span>
                {marked && <Flag className="h-2.5 w-2.5" aria-hidden="true" />}
              </button>
            );
          })}
          {navigatorQuestions.length === 0 && (
            <span className="text-[10px]" style={{ color: COLORS.inkFaint }}>{t("No questions in this view.")}</span>
          )}
        </div>
      </div>

      {/* Every live anomaly is deliberately centered so it cannot be missed. */}
      {displayedWarning && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 px-4">
          <div className="w-full max-w-md rounded-lg bg-white p-6 shadow-xl" role="alertdialog" aria-modal="true">
            <div className="flex items-center gap-3">
              <ShieldAlert className="h-8 w-8" style={{ color: STATUS.warning.text }} aria-hidden="true" />
              <h2 className="text-base font-semibold">{displayedWarning.title}</h2>
            </div>
            <p className="mt-3 text-sm leading-relaxed" style={{ color: COLORS.inkMuted }}>
              {displayedWarning.body}
            </p>
            <div className="mt-5 flex justify-end">
              <Button
                variant="primary"
                onClick={() => {
                  if (violationModal) setViolationModal(null);
                  else setDismissedServerWarning(liveStatus.message);
                }}
              >
                {t("I understand")}
              </Button>
            </div>
          </div>
        </div>
      )}

      <div className="mx-auto flex w-full max-w-[1280px] flex-1 gap-4 px-2 py-2 sm:px-4 sm:py-4">
        {/* ---------- navigator ---------- */}
        <nav className="hidden w-[176px] shrink-0 lg:block">
          <div className="sticky top-[76px] space-y-3">
            <div className="rounded-lg border bg-white p-3" style={{ borderColor: COLORS.border }}>
              <p className="mb-2 text-[11px] font-medium" style={{ color: COLORS.inkMuted }}>
                {t("Questions")}
              </p>
              <div className="mb-2 grid grid-cols-2 gap-1">
                {[
                  ["all", t("All"), paper.questions.length],
                  ["answered", t("Answered"), answered.size],
                  ["unanswered", t("Unanswered"), paper.questions.length - answered.size],
                  ["flagged", t("Flagged"), flagged.size],
                ].map(([key, label, count]) => {
                  const active = navigatorFilter === key;
                  return (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setNavigatorFilter(key)}
                      className="rounded border px-1.5 py-1 text-[9px] font-medium"
                      style={{
                        borderColor: active ? COLORS.accent : COLORS.border,
                        backgroundColor: active ? COLORS.accentSoft : "#FFFFFF",
                        color: active ? COLORS.accentDark : COLORS.inkMuted,
                      }}
                    >
                      {label} {count}
                    </button>
                  );
                })}
              </div>
              <div className="grid grid-cols-5 gap-1.5">
                {navigatorQuestions.map(({ item: q, position: i }) => {
                  const done = answered.has(q.id);
                  const marked = flagged.has(q.id);
                  const current = i === index;
                  return (
                    <button
                      key={q.id}
                      onClick={() => setIndex(i)}
                      className="flex h-7 items-center justify-center gap-0.5 rounded border text-[11px] font-medium tabular-nums transition-colors"
                      style={{
                        borderColor: current ? COLORS.accent : marked ? STATUS.warning.border : done ? STATUS.good.border : COLORS.borderStrong,
                        backgroundColor: current ? COLORS.accent : marked ? STATUS.warning.bg : done ? STATUS.good.bg : "#FFFFFF",
                        color: current ? "#FFFFFF" : marked ? STATUS.warning.text : done ? STATUS.good.text : COLORS.inkMuted,
                      }}
                      aria-label={`Question ${i + 1}${done ? ", answered" : ", not answered"}${marked ? ", flagged for review" : ""}`}
                      aria-current={current ? "step" : undefined}
                    >
                      <span>{i + 1}</span>
                      {marked && <Flag className="h-2.5 w-2.5" aria-hidden="true" />}
                    </button>
                  );
                })}
              </div>
              {navigatorQuestions.length === 0 && (
                <p className="rounded bg-[#FAFAFA] px-2 py-2 text-center text-[10px]" style={{ color: COLORS.inkFaint }}>
                  {t("No questions in this view.")}
                </p>
              )}
              <p className="mt-2.5 text-[11px] tabular-nums" style={{ color: COLORS.inkMuted }}>
                {answered.size} answered · {flagged.size} flagged
              </p>
            </div>

            <WebcamMonitor videoRef={videoRef} status={liveStatus} demo={demo} t={t} />
          </div>
        </nav>

        {/* ---------- the question ---------- */}
        <main className="min-w-0 flex-1">
          <div className="rounded-lg border bg-white" style={{ borderColor: COLORS.border }}>
            <header
              className="flex items-start justify-between gap-2 border-b px-3 py-3 sm:gap-3 sm:px-5"
              style={{ borderColor: COLORS.border }}
            >
              <div>
                <p className="text-[11px]" style={{ color: COLORS.inkMuted }}>
                  {t("Question {n}", { n: index + 1 })} {t("of {total}", { total: paper.questions.length })}
                </p>
                <div className="mt-1 flex flex-wrap items-center gap-1.5">
                  <Badge tone={{ ...STATUS.neutral, key: "neutral" }} icon={false}>
                    {t(({ mcq: "Multiple choice", multi_select: "Multi-select", short_answer: "Short answer", long_answer: "Long answer", image_upload: "Handwritten upload" })[question.question_type] || question.question_type.replace(/_/g, " "))}
                  </Badge>
                  <span className="text-[11px] tabular-nums" style={{ color: COLORS.inkMuted }}>
                    {question.max_marks} {t("marks")}
                  </span>
                  {question.negative_marks > 0 && (
                    <Badge tone={{ ...STATUS.warning, key: "warning" }}>
                      −{question.negative_marks} {t("if wrong")}
                    </Badge>
                  )}
                </div>
              </div>
              <div className="flex flex-wrap items-center justify-end gap-2">
                {answered.has(question.id) && (
                  <Badge tone={{ ...STATUS.good, key: "good" }}>{t("Answered")}</Badge>
                )}
                <Button
                  variant="secondary"
                  onClick={toggleQuestionFlag}
                  className="px-2 py-1 text-[11px]"
                  aria-pressed={flagged.has(question.id)}
                >
                  <Flag className="h-3.5 w-3.5" />
                  {flagged.has(question.id) ? t("Remove flag") : t("Mark for review")}
                </Button>
              </div>
            </header>

            <div className="px-3 py-4 sm:px-5">
              <p className="mb-4 text-sm leading-relaxed" lang={language}>
                {language === "en" ? question.prompt : question.translations?.[language]?.prompt || question.prompt}
              </p>

              {/* Some questions ask about a diagram, circuit or code extract
                  carried on the question itself. Without this the candidate
                  sees the words "in the figure below" and no figure. */}
              {/* Plain <img> on purpose: the figure is served from /uploads at
                  an unknown size, so next/image would need a configured loader
                  and fixed dimensions for no gain on a page showing one image. */}
              {question.image_url && (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={uploadAssetUrl(question.image_url)}
                  alt="Figure accompanying this question"
                  className="mb-4 max-h-72 rounded border"
                  style={{ borderColor: COLORS.border }}
                />
              )}
              <QuestionBody
                t={t}
                language={language}
                question={question}
                answer={answers[question.id]}
                onAnswer={recordAnswer}
                onSelectImage={selectImage}
                onUpload={(file) => uploadImage(question.id, file)}
                onCancelImage={() => cancelPendingImage(question.id)}
                onRemoveImage={() => removeImage(question.id)}
                pendingImage={pendingImages[question.id]}
                uploading={uploading && uploadingQuestionId === question.id}
                uploadProgress={uploadProgress}
                removingImage={removingImage && removingQuestionId === question.id}
                fileInputRef={fileInputRef}
                cameraInputRef={cameraInputRef}
              />
            </div>

            <footer
              className="flex items-center justify-between gap-2 border-t px-3 py-3 sm:gap-3 sm:px-5"
              style={{ borderColor: COLORS.border }}
            >
              <Button variant="secondary" disabled={index === 0} onClick={() => setIndex((i) => i - 1)}>
                {t("Previous")}
              </Button>
              <span className="text-[11px]" style={{ color: COLORS.inkFaint }}>
                <span className="hidden text-[11px] sm:inline">{t("Answers save as you type")}</span>
              </span>
              <Button
                variant="secondary"
                disabled={index === paper.questions.length - 1}
                onClick={() => setIndex((i) => i + 1)}
              >
                {t("Next")}
              </Button>
            </footer>
          </div>
        </main>
      </div>

      {/* ---------- submit confirmation ---------- */}
      {confirming && (
        <div className="fixed inset-0 z-30 flex items-center justify-center bg-black/35 px-4">
          <div className="w-full max-w-md rounded-lg bg-white p-5 shadow-xl" role="dialog" aria-modal="true">
            <h2 className="text-sm font-semibold">{t("Submit your paper?")}</h2>
            <p className="mt-1.5 text-xs leading-relaxed" style={{ color: COLORS.inkMuted }}>
              {t("You have answered {answered} of {total} questions with {time} remaining. Once submitted you cannot return to this paper.", { answered: answered.size, total: paper.questions.length, time: formatClock(seconds) })}
            </p>

            {answered.size < paper.questions.length && (
              <div
                className="mt-3 flex items-start gap-2 rounded border px-3 py-2 text-[11px]"
                style={{ borderColor: STATUS.warning.border, backgroundColor: STATUS.warning.bg, color: STATUS.warning.text }}
              >
                <Flag className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>
                  {t("{count} questions are still unanswered.", { count: paper.questions.length - answered.size })} {t("Unanswered questions score zero and are never penalised.")}
                </span>
              </div>
            )}

            <div className="mt-4 flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setConfirming(false)}>
                {t("Keep working")}
              </Button>
              <Button variant="primary" onClick={submitPaper} disabled={submitting}>
                {submitting ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" /> {t("Submitting…")}
                  </>
                ) : (
                  <>
                    <Send className="h-3.5 w-3.5" /> {t("Submit paper")}
                  </>
                )}
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Ended by proctoring. Blocking and final: the server has already
          finalised and marked the paper. */}
      {liveStatus.terminated && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 px-4">
          <div className="max-w-md rounded-lg bg-white p-6 text-center">
            <ShieldAlert className="mx-auto h-9 w-9" style={{ color: STATUS.critical.text }} aria-hidden="true" />
            <h2 className="mt-3 text-sm font-semibold">{t("Your exam has been submitted")}</h2>
            <p className="mt-1.5 text-xs leading-relaxed" style={{ color: COLORS.inkMuted }}>
              {liveStatus.terminationMessage ||
                t("This sitting was ended automatically. Your answers have been saved and will be marked.")}
            </p>
            <p className="mt-2 text-[11px]" style={{ color: COLORS.inkFaint }}>
              {t("An examiner will review the proctoring log alongside your paper.")}
            </p>
            <Button variant="primary" className="mt-4" onClick={onExit}>
              {t("Back to my exams")}
            </Button>
          </div>
        </div>
      )}

      {/* A second browser taking the sitting over is the one state that does
          block the screen — two live copies of one paper cannot both be real. */}
      {liveStatus.displaced && (
        <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/70 px-4">
          <div className="max-w-sm rounded-lg bg-white p-6 text-center">
            <AlertTriangle className="mx-auto h-8 w-8" style={{ color: STATUS.critical.text }} aria-hidden="true" />
            <h2 className="mt-2 text-sm font-semibold">{t("This exam was opened elsewhere")}</h2>
            <p className="mt-1.5 text-xs" style={{ color: COLORS.inkMuted }}>
              {t("Another active session is using this exam. This session is locked to protect your attempt.")}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
