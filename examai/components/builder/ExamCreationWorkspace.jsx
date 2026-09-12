"use client";

/**
 * Creating an exam.
 *
 * Every field is controlled. The previous version used defaultValue, which
 * looked identical and captured nothing — an examiner could type a whole paper
 * and save an empty one.
 *
 * Publishing is four calls in order, because that is the shape the API has:
 * each question is created in the bank, the exam is created, the questions are
 * attached to it, and only then is it published. Ordering matters — publish
 * refuses an exam with no questions, and an exam that has been sat freezes its
 * question list, so attaching has to happen before anyone is admitted.
 *
 * Partial failure is reported rather than swallowed. If question three is
 * rejected, the two already created stay in the bank and the examiner is told
 * which one failed and why, instead of losing the lot to a generic error.
 */

import { useState } from "react";
import {
  AlignLeft,
  CheckCircle2,
  CheckSquare,
  CircleDot,
  FileText,
  FileUp,
  GripVertical,
  ImageIcon,
  Info,
  Loader2,
  Plus,
  Settings2,
  Trash2,
  X,
} from "lucide-react";

import { api } from "../../lib/api";
import { COLORS, STATUS } from "../../lib/theme";
import { Badge, Button, Panel } from "../ui/primitives";

const QUESTION_TYPES = [
  { key: "mcq", label: "Multiple choice", icon: CircleDot, hint: "One correct option" },
  { key: "multi_select", label: "Multi-select", icon: CheckSquare, hint: "Several correct options" },
  { key: "short_answer", label: "Short answer", icon: AlignLeft, hint: "A few sentences" },
  { key: "long_answer", label: "Long answer", icon: FileText, hint: "Essay-style" },
  { key: "image_upload", label: "Handwritten upload", icon: ImageIcon, hint: "Photo of working" },
];

const OPTION_TYPES = ["mcq", "multi_select"];
const TEXT_TYPES = ["short_answer", "long_answer"];

let nextId = 1;
const newId = () => nextId++;

function blankQuestion(type) {
  return {
    localId: newId(),
    type,
    prompt: "",
    marks: type === "long_answer" ? 8 : type === "image_upload" ? 6 : 2,
    negative: OPTION_TYPES.includes(type) ? 0.5 : 0,
    wordLimit: type === "short_answer" ? 60 : type === "long_answer" ? 300 : null,
    modelAnswer: "",
    keyConcepts: "",
    options: OPTION_TYPES.includes(type)
      ? [
          { text: "", correct: true },
          { text: "", correct: false },
        ]
      : [],
  };
}

function typeMeta(key) {
  return QUESTION_TYPES.find((t) => t.key === key) || QUESTION_TYPES[0];
}

/**
 * Catch locally what the API would reject, so an examiner sees "question 3
 * has no correct option" beside question 3 rather than a 422 after a
 * round-trip that also created questions 1 and 2.
 */
function validate(settings, questions) {
  const problems = [];
  if (!settings.title.trim()) problems.push("The exam needs a title.");
  if (!settings.subject.trim()) problems.push("The exam needs a subject.");
  if (!Number(settings.duration) || Number(settings.duration) <= 0)
    problems.push("Duration must be more than zero minutes.");
  if (questions.length === 0) problems.push("Add at least one question.");

  questions.forEach((q, i) => {
    const at = `Question ${i + 1}`;
    if (!q.prompt.trim()) problems.push(`${at} has no text.`);
    if (!Number(q.marks) || Number(q.marks) <= 0) problems.push(`${at} must be worth more than zero marks.`);

    if (OPTION_TYPES.includes(q.type)) {
      const filled = q.options.filter((o) => o.text.trim());
      if (filled.length < 2) problems.push(`${at} needs at least two options.`);
      const correct = filled.filter((o) => o.correct).length;
      if (q.type === "mcq" && correct !== 1) problems.push(`${at} must have exactly one correct option.`);
      if (q.type === "multi_select" && correct < 1) problems.push(`${at} needs at least one correct option.`);
    }
  });

  return problems;
}

/** Map the editor's shape onto the API's. */
function toQuestionPayload(q, subject) {
  const payload = {
    subject,
    question_type: q.type,
    difficulty: "medium",
    prompt: q.prompt.trim(),
    max_marks: Number(q.marks),
    negative_marks: OPTION_TYPES.includes(q.type) ? Number(q.negative) || 0 : 0,
  };

  if (OPTION_TYPES.includes(q.type)) {
    payload.options = q.options
      .filter((o) => o.text.trim())
      .map((o) => ({ text: o.text.trim(), is_correct: !!o.correct }));
  }

  if (TEXT_TYPES.includes(q.type)) {
    if (q.modelAnswer.trim()) payload.model_answer = q.modelAnswer.trim();
    if (q.wordLimit) payload.word_limit = Number(q.wordLimit);
    const concepts = q.keyConcepts
      .split("\n")
      .map((c) => c.trim())
      .filter(Boolean);
    if (concepts.length) payload.key_concepts = concepts;
  }

  if (q.type === "image_upload" && q.modelAnswer.trim()) {
    payload.model_answer = q.modelAnswer.trim();
  }

  return payload;
}

// ---------------------------------------------------------------------------
// Manual builder
// ---------------------------------------------------------------------------

function ManualBuilder({ questions, setQuestions, activeId, setActiveId }) {
  const active = questions.find((q) => q.localId === activeId) || questions[0] || null;
  const totalMarks = questions.reduce((sum, q) => sum + (Number(q.marks) || 0), 0);

  const patch = (changes) =>
    setQuestions((qs) => qs.map((q) => (q.localId === active.localId ? { ...q, ...changes } : q)));

  const patchOption = (index, changes) =>
    setQuestions((qs) =>
      qs.map((q) =>
        q.localId === active.localId
          ? {
              ...q,
              options: q.options.map((o, i) => {
                if (i !== index) {
                  // Selecting a correct option on a single-choice question has
                  // to clear the others, or the API rejects the whole paper on
                  // save for having two right answers.
                  return q.type === "mcq" && changes.correct ? { ...o, correct: false } : o;
                }
                return { ...o, ...changes };
              }),
            }
          : q
      )
    );

  const addQuestion = (type) => {
    const q = blankQuestion(type);
    setQuestions((qs) => [...qs, q]);
    setActiveId(q.localId);
  };

  const removeQuestion = () => {
    setQuestions((qs) => {
      const remaining = qs.filter((q) => q.localId !== active.localId);
      setActiveId(remaining[0]?.localId ?? null);
      return remaining;
    });
  };

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,320px)_minmax(0,1fr)]">
      <Panel title="Paper" subtitle={`${questions.length} questions · ${totalMarks} marks`} bodyClass="p-0">
        <ul>
          {questions.map((question, index) => {
            const meta = typeMeta(question.type);
            const Icon = meta.icon;
            return (
              <li key={question.localId}>
                <button
                  onClick={() => setActiveId(question.localId)}
                  className="flex w-full items-start gap-2 border-b px-3 py-2.5 text-left last:border-b-0 hover:bg-[#FAFAFA]"
                  style={{
                    borderColor: COLORS.border,
                    backgroundColor: question.localId === activeId ? COLORS.accentSoft : undefined,
                  }}
                >
                  <GripVertical className="mt-0.5 h-3.5 w-3.5 shrink-0" style={{ color: COLORS.inkFaint }} aria-hidden="true" />
                  <span className="mt-0.5 w-4 shrink-0 text-[11px] tabular-nums" style={{ color: COLORS.inkFaint }}>
                    {index + 1}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center gap-1.5">
                      <Icon className="h-3 w-3 shrink-0" style={{ color: COLORS.inkMuted }} aria-hidden="true" />
                      <span className="text-[10px]" style={{ color: COLORS.inkMuted }}>
                        {meta.label}
                      </span>
                      <span className="ml-auto text-[10px] tabular-nums" style={{ color: COLORS.inkFaint }}>
                        {question.marks}m
                      </span>
                    </span>
                    <span className="mt-0.5 line-clamp-2 block text-xs">
                      {question.prompt || <span style={{ color: COLORS.inkFaint }}>Untitled question</span>}
                    </span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>

        <div className="border-t p-3" style={{ borderColor: COLORS.border }}>
          <p className="mb-2 text-[11px] font-medium" style={{ color: COLORS.inkMuted }}>
            Add a question
          </p>
          <div className="grid grid-cols-2 gap-1.5">
            {QUESTION_TYPES.map(({ key, label, icon: Icon }) => (
              <button
                key={key}
                onClick={() => addQuestion(key)}
                className="flex items-center gap-1.5 rounded border px-2 py-1.5 text-[11px] hover:bg-[#FAFAFA]"
                style={{ borderColor: COLORS.borderStrong, color: COLORS.inkMuted }}
              >
                <Icon className="h-3 w-3 shrink-0" aria-hidden="true" />
                <span className="truncate">{label}</span>
              </button>
            ))}
          </div>
        </div>
      </Panel>

      {active ? (
        <Panel
          title={typeMeta(active.type).label}
          subtitle={typeMeta(active.type).hint}
          action={
            <Button variant="danger" onClick={removeQuestion}>
              <Trash2 className="h-3.5 w-3.5" /> Remove
            </Button>
          }
        >
          <div className="space-y-4">
            <div>
              <label className="mb-1 block text-[11px] font-medium" htmlFor="q-prompt">
                Question
              </label>
              <textarea
                id="q-prompt"
                rows={3}
                value={active.prompt}
                onChange={(e) => patch({ prompt: e.target.value })}
                placeholder="What is being asked…"
                className="w-full resize-y rounded border px-3 py-2 text-sm outline-none focus:border-[#6264A7]"
                style={{ borderColor: COLORS.borderStrong }}
              />
            </div>

            {OPTION_TYPES.includes(active.type) && (
              <div>
                <div className="mb-1.5 flex items-center justify-between">
                  <label className="text-[11px] font-medium">Options</label>
                  <span className="text-[10px]" style={{ color: COLORS.inkFaint }}>
                    {active.type === "mcq" ? "Exactly one correct" : "Mark every correct option"}
                  </span>
                </div>
                <ul className="space-y-1.5">
                  {active.options.map((option, index) => (
                    <li key={index} className="flex items-center gap-2">
                      <input
                        type={active.type === "mcq" ? "radio" : "checkbox"}
                        name={`correct-${active.localId}`}
                        checked={!!option.correct}
                        onChange={(e) => patchOption(index, { correct: e.target.checked })}
                        className="h-3.5 w-3.5 shrink-0 accent-[#0E7A3C]"
                        aria-label={`Option ${index + 1} is correct`}
                      />
                      <input
                        value={option.text}
                        onChange={(e) => patchOption(index, { text: e.target.value })}
                        placeholder={`Option ${index + 1}`}
                        className="flex-1 rounded border px-2 py-1.5 text-xs outline-none focus:border-[#6264A7]"
                        style={{
                          borderColor: option.correct ? STATUS.good.border : COLORS.borderStrong,
                          backgroundColor: option.correct ? STATUS.good.bg : "#FFFFFF",
                        }}
                      />
                      <button
                        onClick={() =>
                          patch({ options: active.options.filter((_, i) => i !== index) })
                        }
                        disabled={active.options.length <= 2}
                        className="rounded p-1 hover:bg-[#F0F0F0] disabled:opacity-30"
                        aria-label={`Remove option ${index + 1}`}
                      >
                        <X className="h-3.5 w-3.5" style={{ color: COLORS.inkFaint }} />
                      </button>
                    </li>
                  ))}
                </ul>
                <Button
                  variant="secondary"
                  className="mt-2"
                  onClick={() => patch({ options: [...active.options, { text: "", correct: false }] })}
                >
                  <Plus className="h-3 w-3" /> Add option
                </Button>
              </div>
            )}

            {(TEXT_TYPES.includes(active.type) || active.type === "image_upload") && (
              <>
                <div>
                  <label className="mb-1 block text-[11px] font-medium" htmlFor="q-model">
                    Model answer
                    <span className="ml-1 font-normal" style={{ color: COLORS.inkFaint }}>
                      — what the AI grades against
                    </span>
                  </label>
                  <textarea
                    id="q-model"
                    rows={3}
                    value={active.modelAnswer}
                    onChange={(e) => patch({ modelAnswer: e.target.value })}
                    placeholder="The answer a full-marks response would contain…"
                    className="w-full resize-y rounded border px-3 py-2 text-xs outline-none focus:border-[#6264A7]"
                    style={{ borderColor: COLORS.accentBorder, backgroundColor: COLORS.accentSoft }}
                  />
                </div>

                <div>
                  <label className="mb-1 block text-[11px] font-medium" htmlFor="q-concepts">
                    Key concepts
                    <span className="ml-1 font-normal" style={{ color: COLORS.inkFaint }}>
                      — one per line, optional
                    </span>
                  </label>
                  <textarea
                    id="q-concepts"
                    rows={3}
                    value={active.keyConcepts}
                    onChange={(e) => patch({ keyConcepts: e.target.value })}
                    placeholder={"balance factor exceeds ±1\nrestores O(log n) height"}
                    className="w-full resize-y rounded border px-3 py-2 text-xs outline-none focus:border-[#6264A7]"
                    style={{ borderColor: COLORS.borderStrong }}
                  />
                  <p className="mt-1 text-[10px]" style={{ color: COLORS.inkFaint }}>
                    The grader reports which of these an answer covered, which is what turns a suggested
                    score into a breakdown you can check.
                  </p>
                </div>
              </>
            )}

            {active.type === "image_upload" && (
              <div
                className="flex items-start gap-2 rounded border px-3 py-2.5 text-xs"
                style={{ borderColor: COLORS.accentBorder, backgroundColor: COLORS.accentSoft, color: COLORS.accentDark }}
              >
                <ImageIcon className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>
                  Students photograph their working. Uploads are transcribed by OCR as a reading aid, but
                  every handwritten answer is routed to an examiner regardless of how confident the
                  transcript is.
                </span>
              </div>
            )}

            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="mb-1 block text-[11px] font-medium" htmlFor="q-marks">
                  Marks
                </label>
                <input
                  id="q-marks"
                  type="number"
                  min={0}
                  step={0.5}
                  value={active.marks}
                  onChange={(e) => patch({ marks: e.target.value })}
                  className="w-full rounded border px-2 py-1.5 text-xs tabular-nums outline-none focus:border-[#6264A7]"
                  style={{ borderColor: COLORS.borderStrong }}
                />
              </div>
              {OPTION_TYPES.includes(active.type) && (
                <div>
                  <label className="mb-1 block text-[11px] font-medium" htmlFor="q-negative">
                    Negative marks
                  </label>
                  <input
                    id="q-negative"
                    type="number"
                    min={0}
                    step={0.25}
                    value={active.negative}
                    onChange={(e) => patch({ negative: e.target.value })}
                    className="w-full rounded border px-2 py-1.5 text-xs tabular-nums outline-none focus:border-[#6264A7]"
                    style={{ borderColor: COLORS.borderStrong }}
                  />
                </div>
              )}
              {TEXT_TYPES.includes(active.type) && (
                <div>
                  <label className="mb-1 block text-[11px] font-medium" htmlFor="q-words">
                    Word limit
                  </label>
                  <input
                    id="q-words"
                    type="number"
                    min={0}
                    value={active.wordLimit ?? ""}
                    onChange={(e) => patch({ wordLimit: e.target.value ? Number(e.target.value) : null })}
                    placeholder="none"
                    className="w-full rounded border px-2 py-1.5 text-xs tabular-nums outline-none focus:border-[#6264A7]"
                    style={{ borderColor: COLORS.borderStrong }}
                  />
                </div>
              )}
            </div>
          </div>
        </Panel>
      ) : (
        <Panel>
          <div className="px-4 py-16 text-center">
            <FileText className="mx-auto h-8 w-8" style={{ color: COLORS.inkFaint }} aria-hidden="true" />
            <p className="mt-2 text-xs" style={{ color: COLORS.inkMuted }}>
              Add a question to start building the paper.
            </p>
          </div>
        </Panel>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Document upload
// ---------------------------------------------------------------------------

/**
 * Not built.
 *
 * Parsing a PDF or DOCX into questions needs a backend endpoint that does not
 * exist — there is no document parser in the API. Showing a drag-and-drop that
 * appears to work and quietly produces nothing would be worse than saying so,
 * so this tab states the position and points at the builder that does work.
 */
function DocumentUpload({ onUseBuilder }) {
  return (
    <Panel title="Document upload">
      <div
        className="flex flex-col items-center justify-center rounded-lg border-2 border-dashed px-4 py-10 text-center"
        style={{ borderColor: COLORS.borderStrong, backgroundColor: "#FAFAFA" }}
      >
        <FileUp className="h-7 w-7" style={{ color: COLORS.inkFaint }} aria-hidden="true" />
        <p className="mt-2 text-xs font-medium">Importing from PDF or DOCX is not available yet</p>
        <p className="mt-1 max-w-md text-[11px]" style={{ color: COLORS.inkMuted }}>
          The parser that turns a question paper into structured questions has not been built. Until it
          is, questions are authored in the manual builder — which also lets you set the model answer
          and key concepts the AI grader marks against.
        </p>
        <Button variant="secondary" className="mt-3" onClick={onUseBuilder}>
          <Plus className="h-3.5 w-3.5" /> Use the manual builder
        </Button>
      </div>
    </Panel>
  );
}

// ---------------------------------------------------------------------------
// Settings
// ---------------------------------------------------------------------------

function ExamSettings({ settings, setSettings }) {
  const set = (changes) => setSettings((s) => ({ ...s, ...changes }));

  const field = (id, label, type, key, extra = {}) => (
    <div>
      <label className="mb-1 block text-[11px] font-medium" htmlFor={id}>
        {label}
      </label>
      <input
        id={id}
        type={type}
        value={settings[key]}
        onChange={(e) => set({ [key]: e.target.value })}
        className={`w-full rounded border px-2 py-1.5 text-xs outline-none focus:border-[#6264A7] ${type === "number" ? "tabular-nums" : ""}`}
        style={{ borderColor: COLORS.borderStrong }}
        {...extra}
      />
    </div>
  );

  return (
    <Panel title="Exam settings" subtitle="Applies to the whole paper">
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {field("e-title", "Title", "text", "title")}
        {field("e-subject", "Subject", "text", "subject")}
        {field("e-duration", "Duration (minutes)", "number", "duration", { min: 1 })}
        {field("e-threshold", "Flag for review above", "number", "reviewThreshold", { min: 0, max: 100 })}
      </div>

      <div className="mt-4 grid gap-3 md:grid-cols-2">
        <label
          className="flex cursor-pointer items-start gap-2.5 rounded border px-3 py-2.5"
          style={{
            borderColor: settings.negativeMarking ? COLORS.accentBorder : COLORS.border,
            backgroundColor: settings.negativeMarking ? COLORS.accentSoft : "#FFFFFF",
          }}
        >
          <input
            type="checkbox"
            checked={settings.negativeMarking}
            onChange={(e) => set({ negativeMarking: e.target.checked })}
            className="mt-0.5 h-3.5 w-3.5 accent-[#6264A7]"
          />
          <span>
            <span className="block text-xs font-medium">Negative marking</span>
            <span className="block text-[10px]" style={{ color: COLORS.inkMuted }}>
              Deducts the per-question penalty for a wrong option. Unattempted questions are never
              penalised.
            </span>
          </span>
        </label>

        <div
          className="flex items-start gap-2.5 rounded border px-3 py-2.5"
          style={{ borderColor: COLORS.border }}
        >
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" style={{ color: COLORS.inkFaint }} aria-hidden="true" />
          <span>
            <span className="block text-xs font-medium">Randomised papers</span>
            <span className="block text-[10px]" style={{ color: COLORS.inkMuted }}>
              Per-student question selection needs selection rules rather than a fixed list, so it is
              configured on the exam after creation.
            </span>
          </span>
        </div>
      </div>

      {settings.negativeMarking && (
        <div className="mt-3">
          <label className="mb-1 block text-[11px] font-medium" htmlFor="e-multi">
            Multi-select scoring
          </label>
          <select
            id="e-multi"
            value={settings.multiSelectScoring}
            onChange={(e) => set({ multiSelectScoring: e.target.value })}
            className="rounded border px-2 py-1.5 text-xs outline-none focus:border-[#6264A7]"
            style={{ borderColor: COLORS.borderStrong }}
          >
            <option value="all_or_nothing">All or nothing — every correct option, no extras</option>
            <option value="partial_credit">Partial credit — (correct − incorrect) ÷ total</option>
          </select>
        </div>
      )}
    </Panel>
  );
}

// ---------------------------------------------------------------------------

export default function ExamCreationWorkspace({ onCancel, onCreated }) {
  const [tab, setTab] = useState("manual");
  const [settings, setSettings] = useState({
    title: "",
    subject: "",
    duration: 60,
    reviewThreshold: 40,
    negativeMarking: false,
    multiSelectScoring: "all_or_nothing",
  });
  const [questions, setQuestions] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [busy, setBusy] = useState(null);
  const [notice, setNotice] = useState(null);

  /**
   * Create the questions, the exam, attach, and optionally publish.
   *
   * Questions first: the exam needs their ids to attach them, and an exam
   * created with nothing on it is refused at publish anyway.
   */
  const save = async ({ publish }) => {
    const problems = validate(settings, questions);
    if (problems.length) {
      setNotice({ tone: STATUS.critical, text: problems[0], all: problems });
      return;
    }

    setBusy(publish ? "publishing" : "saving");
    setNotice(null);

    try {
      const ids = [];
      for (const [index, q] of questions.entries()) {
        try {
          const created = await api.post("/questions", toQuestionPayload(q, settings.subject.trim()));
          ids.push(created.id);
        } catch (error) {
          // Name the question rather than reporting a bare 422 — the examiner
          // has to know which of twenty to go and fix.
          throw new Error(`Question ${index + 1} was rejected: ${error.message}`);
        }
      }

      const exam = await api.post("/exams", {
        title: settings.title.trim(),
        subject: settings.subject.trim(),
        duration_minutes: Number(settings.duration),
        negative_marking_enabled: settings.negativeMarking,
        multi_select_scoring: settings.multiSelectScoring,
        review_suspicion_threshold: Number(settings.reviewThreshold),
      });

      await api.put(`/exams/${exam.id}/questions`, {
        questions: ids.map((question_id, order_index) => ({ question_id, order_index })),
      });

      if (publish) await api.post(`/exams/${exam.id}/publish`);

      setNotice({
        tone: STATUS.good,
        text: publish
          ? `"${exam.title}" is published and visible to students.`
          : `"${exam.title}" saved as a draft with ${ids.length} question${ids.length === 1 ? "" : "s"}.`,
      });
      onCreated?.(exam);
    } catch (error) {
      setNotice({ tone: STATUS.critical, text: error.message });
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="min-h-screen" style={{ backgroundColor: COLORS.canvas, color: COLORS.ink }}>
      <header className="sticky top-0 z-10 border-b bg-white" style={{ borderColor: COLORS.border }}>
        <div className="mx-auto flex max-w-[1280px] items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div
              className="flex h-8 w-8 items-center justify-center rounded-lg border"
              style={{ backgroundColor: COLORS.accentSoft, borderColor: COLORS.accentBorder }}
            >
              <Settings2 className="h-4 w-4" style={{ color: COLORS.accent }} />
            </div>
            <div>
              <p className="text-sm font-semibold leading-tight">New exam</p>
              <p className="text-[11px] leading-tight" style={{ color: COLORS.inkMuted }}>
                Draft · not visible to students
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="secondary" onClick={onCancel} disabled={!!busy}>
              Cancel
            </Button>
            <Button variant="secondary" onClick={() => save({ publish: false })} disabled={!!busy}>
              {busy === "saving" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null} Save draft
            </Button>
            <Button variant="primary" onClick={() => save({ publish: true })} disabled={!!busy}>
              {busy === "publishing" ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <CheckCircle2 className="h-3.5 w-3.5" />
              )}
              Publish exam
            </Button>
          </div>
        </div>

        <div className="mx-auto max-w-[1280px] px-4 sm:px-6">
          <nav className="flex gap-1" role="tablist">
            {[
              { key: "manual", label: "Manual question builder", icon: Plus },
              { key: "upload", label: "Document upload", icon: FileUp },
            ].map(({ key, label, icon: Icon }) => (
              <button
                key={key}
                role="tab"
                aria-selected={tab === key}
                onClick={() => setTab(key)}
                className="flex items-center gap-1.5 border-b-2 px-3 py-2 text-xs font-medium transition-colors"
                style={{
                  borderColor: tab === key ? COLORS.accent : "transparent",
                  color: tab === key ? COLORS.accentDark : COLORS.inkMuted,
                }}
              >
                <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                {label}
                {key === "upload" && (
                  <Badge tone={{ ...STATUS.neutral, key: "neutral" }} icon={false} className="ml-1">
                    soon
                  </Badge>
                )}
              </button>
            ))}
          </nav>
        </div>

        {notice && (
          <div
            className="border-t px-4 py-2 text-xs"
            style={{ borderColor: notice.tone.border, backgroundColor: notice.tone.bg, color: notice.tone.text }}
            role="status"
          >
            <div className="mx-auto flex max-w-[1280px] items-start gap-2">
              <span className="flex-1">
                {notice.text}
                {notice.all && notice.all.length > 1 && (
                  <ul className="mt-1 list-disc pl-4">
                    {notice.all.slice(1).map((p) => (
                      <li key={p}>{p}</li>
                    ))}
                  </ul>
                )}
              </span>
              <button onClick={() => setNotice(null)} className="rounded p-0.5" aria-label="Dismiss">
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}
      </header>

      <main className="mx-auto max-w-[1280px] space-y-4 px-4 py-5 sm:px-6">
        <ExamSettings settings={settings} setSettings={setSettings} />
        {tab === "manual" ? (
          <ManualBuilder
            questions={questions}
            setQuestions={setQuestions}
            activeId={activeId}
            setActiveId={setActiveId}
          />
        ) : (
          <DocumentUpload onUseBuilder={() => setTab("manual")} />
        )}
      </main>
    </div>
  );
}
