"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Clock,
  Loader2,
  AlertCircle,
  CheckCircle2,
  Send,
  ArrowLeft,
  Save,
} from "lucide-react";

const TYPE_LABELS = {
  mcq: "Choose one",
  multi_select: "Choose all that apply",
  short_answer: "Short answer",
  long_answer: "Long answer",
  image_upload: "Image upload",
};

function clock(totalSeconds) {
  const safe = Math.max(0, totalSeconds);
  const minutes = String(Math.floor(safe / 60)).padStart(2, "0");
  const seconds = String(safe % 60).padStart(2, "0");
  return `${minutes}:${seconds}`;
}

function errorFrom(data, fallback) {
  if (!data) return fallback;
  if (Array.isArray(data.detail)) return data.detail.map((d) => d.msg || "").join(" ") || fallback;
  return data.detail || fallback;
}

export default function ExamAttempt({ examId }) {
  const router = useRouter();

  const [phase, setPhase] = useState("starting"); // starting | ready | submitted | error
  const [paper, setPaper] = useState(null);
  const [answers, setAnswers] = useState({});
  const [secondsLeft, setSecondsLeft] = useState(null);
  const [saveState, setSaveState] = useState("idle"); // idle | saving | saved | failed
  const [error, setError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const answersRef = useRef(answers);
  const dirtyRef = useRef(false);
  const submittedRef = useRef(false);

  answersRef.current = answers;

  // ---------------------------------------------------------------------
  // Loading the paper
  // ---------------------------------------------------------------------

  useEffect(() => {
    let cancelled = false;

    async function begin() {
      try {
        // Admission first, then the paper. Fetching the paper is what starts
        // the clock server-side, so nothing is running until this point.
        const started = await fetch(`/api/exams/${examId}/start`, { method: "POST" });
        if (!started.ok) {
          const data = await started.json().catch(() => ({}));
          if (!cancelled) {
            setError(errorFrom(data, "Could not open this exam."));
            setPhase("error");
          }
          return;
        }

        const res = await fetch(`/api/exams/${examId}/paper`);
        const data = await res.json();
        if (cancelled) return;

        if (!res.ok) {
          setError(errorFrom(data, "Could not load your paper."));
          setPhase("error");
          return;
        }

        if (data.status === "submitted") {
          setPhase("submitted");
          return;
        }

        const restored = {};
        for (const saved of data.answers || []) {
          restored[saved.question_id] = {
            selected_option_ids: saved.selected_option_ids || [],
            text_answer: saved.text_answer || "",
          };
        }

        setPaper(data);
        setAnswers(restored);
        setSecondsLeft(data.seconds_remaining);
        setPhase("ready");
      } catch {
        if (!cancelled) {
          setError("Could not reach the server. Is the backend running?");
          setPhase("error");
        }
      }
    }

    begin();
    return () => {
      cancelled = true;
    };
  }, [examId]);

  // ---------------------------------------------------------------------
  // Saving
  // ---------------------------------------------------------------------

  const save = useCallback(async () => {
    const payload = Object.entries(answersRef.current)
      .map(([questionId, answer]) => ({
        question_id: Number(questionId),
        selected_option_ids: answer.selected_option_ids?.length ? answer.selected_option_ids : null,
        text_answer: answer.text_answer?.trim() ? answer.text_answer : null,
      }))
      .filter((a) => a.selected_option_ids || a.text_answer);

    if (payload.length === 0) return true;

    setSaveState("saving");
    try {
      const res = await fetch(`/api/exams/${examId}/answers`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ answers: payload }),
      });
      const data = await res.json();

      if (!res.ok) {
        setSaveState("failed");
        setError(errorFrom(data, "Your answers could not be saved."));
        return false;
      }

      // The server sends the authoritative time left with every save, so the
      // local countdown is corrected roughly every time anything is typed.
      setSecondsLeft(data.seconds_remaining);
      setSaveState("saved");
      dirtyRef.current = false;
      setError("");
      return true;
    } catch {
      setSaveState("failed");
      return false;
    }
  }, [examId]);

  // Debounced autosave: the paper is re-sent whole, so a dropped request costs
  // nothing and no change tracking is needed.
  useEffect(() => {
    if (phase !== "ready" || !dirtyRef.current) return;
    const timer = setTimeout(save, 1500);
    return () => clearTimeout(timer);
  }, [answers, phase, save]);

  // ---------------------------------------------------------------------
  // The countdown
  // ---------------------------------------------------------------------

  useEffect(() => {
    if (phase !== "ready") return;
    const timer = setInterval(
      () => setSecondsLeft((s) => (s === null ? s : Math.max(0, s - 1))),
      1000
    );
    return () => clearInterval(timer);
  }, [phase]);

  const submit = useCallback(
    async (automatic = false) => {
      if (submittedRef.current) return;
      submittedRef.current = true;
      setIsSubmitting(true);

      await save();
      try {
        const res = await fetch(`/api/exams/${examId}/submit`, { method: "POST" });
        const data = await res.json().catch(() => ({}));
        if (!res.ok && res.status !== 409) {
          setError(errorFrom(data, "Could not submit your paper."));
          submittedRef.current = false;
          setIsSubmitting(false);
          return;
        }
        setPhase("submitted");
      } catch {
        setError("Could not reach the server to submit.");
        submittedRef.current = false;
      } finally {
        setIsSubmitting(false);
      }
    },
    [examId, save]
  );

  // TEMPORARY: auto-submit runs in the browser. The server already refuses to
  // save an answer once the clock has run out, so nothing can be written after
  // time, but a closed laptop leaves the session open until an examiner ends
  // it. Server-side auto-submit is Weeks 3-4 work.
  useEffect(() => {
    if (phase === "ready" && secondsLeft === 0) submit(true);
  }, [secondsLeft, phase, submit]);

  function setAnswer(questionId, patch) {
    dirtyRef.current = true;
    setSaveState("idle");
    setAnswers((current) => ({
      ...current,
      [questionId]: { selected_option_ids: [], text_answer: "", ...current[questionId], ...patch },
    }));
  }

  // ---------------------------------------------------------------------
  // Render
  // ---------------------------------------------------------------------

  if (phase === "starting") {
    return (
      <div className="min-h-screen bg-[#F5F5F5] flex items-center justify-center">
        <div className="flex items-center gap-2 text-sm text-[#616161]">
          <Loader2 className="h-4 w-4 animate-spin" /> Opening your paper…
        </div>
      </div>
    );
  }

  if (phase === "error") {
    return (
      <div className="min-h-screen bg-[#F5F5F5] flex items-center justify-center px-4">
        <div className="w-full max-w-md rounded-lg border border-[#E1E1E1] bg-white p-6">
          <div className="flex items-start gap-2 text-red-700 mb-4">
            <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
            <div>
              <p className="text-sm font-medium">This exam could not be opened</p>
              <p className="text-xs mt-1 text-[#616161]">{error}</p>
            </div>
          </div>
          <button
            onClick={() => router.push("/student")}
            className="flex items-center gap-1.5 text-xs rounded-md border border-[#E1E1E1] bg-white hover:bg-gray-50 px-3 py-2 transition"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to your dashboard
          </button>
        </div>
      </div>
    );
  }

  if (phase === "submitted") {
    return (
      <div className="min-h-screen bg-[#F5F5F5] flex items-center justify-center px-4">
        <div className="w-full max-w-md rounded-lg border border-[#E1E1E1] bg-white p-6 text-center">
          <CheckCircle2 className="h-10 w-10 text-green-600 mx-auto mb-3" />
          <h2 className="text-base font-semibold">Paper submitted</h2>
          <p className="text-xs text-[#616161] mt-2">
            Your answers have been recorded. Marking is not automatic yet, so no score is
            available here — your examiner will publish results when grading is complete.
          </p>
          <button
            onClick={() => router.push("/student")}
            className="mt-5 w-full flex items-center justify-center gap-1.5 text-sm rounded-md bg-[#6264A7] hover:bg-[#4F52A0] text-white px-3 py-2.5 transition"
          >
            Back to your dashboard
          </button>
        </div>
      </div>
    );
  }

  const lowOnTime = secondsLeft !== null && secondsLeft <= 300;
  const answeredCount = Object.values(answers).filter(
    (a) => a.selected_option_ids?.length || a.text_answer?.trim()
  ).length;

  return (
    <div className="min-h-screen bg-[#F5F5F5] text-[#242424]">
      <header className="border-b border-[#E1E1E1] bg-white sticky top-0 z-10">
        <div className="mx-auto max-w-[900px] px-4 sm:px-6 py-3 flex items-center justify-between gap-4">
          <div className="min-w-0">
            <p className="text-sm font-semibold leading-tight truncate">{paper.title}</p>
            <p className="text-[11px] text-[#616161] leading-tight">
              {paper.subject} · {paper.questions.length} questions · {answeredCount} answered
            </p>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            <span className="text-[11px] text-[#616161] hidden sm:flex items-center gap-1">
              {saveState === "saving" && (
                <>
                  <Loader2 className="h-3 w-3 animate-spin" /> Saving…
                </>
              )}
              {saveState === "saved" && (
                <>
                  <Save className="h-3 w-3 text-green-600" /> Saved
                </>
              )}
              {saveState === "failed" && (
                <>
                  <AlertCircle className="h-3 w-3 text-red-600" /> Not saved
                </>
              )}
            </span>

            <div
              className={`flex items-center gap-1.5 text-sm font-mono font-medium px-2.5 py-1.5 rounded-md border ${
                lowOnTime
                  ? "bg-[#FDE7E9] text-[#A80000] border-[#F1BBC0]"
                  : "bg-[#F0F0F0] text-[#242424] border-[#E1E1E1]"
              }`}
            >
              <Clock className="h-3.5 w-3.5" />
              {clock(secondsLeft ?? 0)}
            </div>

            <button
              onClick={() => submit(false)}
              disabled={isSubmitting}
              className="flex items-center gap-1.5 text-xs font-medium rounded-md bg-[#6264A7] hover:bg-[#4F52A0] disabled:opacity-60 text-white px-3 py-2 transition"
            >
              {isSubmitting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
              Submit
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[900px] px-4 sm:px-6 py-6 space-y-4">
        {error && (
          <div className="flex items-start gap-2 rounded-md bg-red-50 border border-red-200 text-red-700 text-xs px-3 py-2">
            <AlertCircle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <p className="text-[11px] text-[#616161]">
          Answers save automatically as you work. The clock is kept by the server — the
          countdown above is only a display.
        </p>

        {paper.questions.map((question, index) => {
          const answer = answers[question.id] || { selected_option_ids: [], text_answer: "" };
          return (
            <section key={question.id} className="rounded-lg border border-[#E1E1E1] bg-white p-5">
              <div className="flex items-start justify-between gap-4 mb-3">
                <div className="flex gap-3 min-w-0">
                  <span className="text-sm font-medium text-[#616161] shrink-0">{index + 1}.</span>
                  <p className="text-sm leading-relaxed whitespace-pre-wrap">{question.prompt}</p>
                </div>
                <div className="shrink-0 text-right">
                  <p className="text-[11px] text-[#616161]">{question.max_marks} marks</p>
                  <p className="text-[10px] text-[#A6A6A6]">{TYPE_LABELS[question.question_type]}</p>
                </div>
              </div>

              {question.image_url && (
                <img
                  src={question.image_url}
                  alt=""
                  className="max-h-64 rounded-md border border-[#E1E1E1] mb-3"
                />
              )}

              {(question.question_type === "mcq" || question.question_type === "multi_select") && (
                <div className="space-y-2 pl-7">
                  {question.options.map((option) => {
                    const isChosen = answer.selected_option_ids?.includes(option.id);
                    return (
                      <label
                        key={option.id}
                        className={`flex items-start gap-2.5 text-sm rounded-md border px-3 py-2.5 cursor-pointer transition ${
                          isChosen
                            ? "border-[#6264A7] bg-[#6264A7]/5"
                            : "border-[#E1E1E1] bg-white hover:bg-gray-50"
                        }`}
                      >
                        <input
                          type={question.question_type === "mcq" ? "radio" : "checkbox"}
                          name={`question-${question.id}`}
                          checked={!!isChosen}
                          onChange={() => {
                            if (question.question_type === "mcq") {
                              setAnswer(question.id, { selected_option_ids: [option.id] });
                            } else {
                              const current = answer.selected_option_ids || [];
                              setAnswer(question.id, {
                                selected_option_ids: current.includes(option.id)
                                  ? current.filter((id) => id !== option.id)
                                  : [...current, option.id],
                              });
                            }
                          }}
                          className="mt-0.5 text-[#6264A7] focus:ring-[#6264A7]/30"
                        />
                        <span>{option.text}</span>
                      </label>
                    );
                  })}
                </div>
              )}

              {(question.question_type === "short_answer" || question.question_type === "long_answer") && (
                <div className="pl-7">
                  <textarea
                    rows={question.question_type === "short_answer" ? 3 : 10}
                    value={answer.text_answer || ""}
                    onChange={(e) => setAnswer(question.id, { text_answer: e.target.value })}
                    placeholder={
                      question.question_type === "short_answer"
                        ? "A few sentences…"
                        : "Write your full answer here…"
                    }
                    className="w-full text-sm rounded-md border border-[#E1E1E1] bg-white px-3 py-2.5 outline-none focus:border-[#6264A7] focus:ring-2 focus:ring-[#6264A7]/20 transition resize-y"
                  />
                </div>
              )}

              {question.question_type === "image_upload" && (
                <p className="pl-7 text-xs text-[#835900] bg-[#FFF4CE] border border-[#FCE49B] rounded-md px-3 py-2">
                  Uploading an image answer is not available yet. Tell your examiner if this
                  question appears on your paper.
                </p>
              )}
            </section>
          );
        })}

        <div className="flex justify-end pb-10">
          <button
            onClick={() => submit(false)}
            disabled={isSubmitting}
            className="flex items-center gap-2 rounded-md bg-[#6264A7] hover:bg-[#4F52A0] disabled:opacity-60 text-white text-sm font-medium px-5 py-2.5 transition"
          >
            {isSubmitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            Submit paper
          </button>
        </div>
      </main>
    </div>
  );
}
