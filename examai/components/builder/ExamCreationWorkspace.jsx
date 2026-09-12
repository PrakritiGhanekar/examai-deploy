"use client";

/**
 * Creating an exam, two ways.
 *
 * Most examiners already have a question paper in a Word document, so making
 * them retype twenty questions into a form is the fastest way to guarantee the
 * tool goes unused. The Document Upload tab parses what they have; the Manual
 * Builder is for the questions that need authoring from scratch, and for
 * fixing whatever the parser got wrong.
 *
 * Parsing is never presented as finished. Every extracted question arrives
 * with a confidence and has to be accepted, because a parser that silently
 * mislabels a 6-mark question as 2 marks produces a paper nobody notices is
 * wrong until it has been sat.
 *
 * Both tabs write into the same exam settings panel on the right — duration,
 * pass mark, negative marking — so the rules of the paper are stated in one
 * place regardless of how the questions got there.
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
  Plus,
  Settings2,
  Trash2,
  Upload,
  X,
} from "lucide-react";

import { PARSED_DOCUMENT } from "../../lib/mockData";
import { COLORS, STATUS } from "../../lib/theme";
import { Badge, Button, Panel } from "../ui/primitives";

const QUESTION_TYPES = [
  { key: "mcq", label: "Multiple choice", icon: CircleDot, hint: "One correct option" },
  { key: "multi_select", label: "Multi-select", icon: CheckSquare, hint: "Several correct options" },
  { key: "short_answer", label: "Short answer", icon: AlignLeft, hint: "A few sentences" },
  { key: "long_answer", label: "Long answer", icon: FileText, hint: "Essay-style" },
  { key: "image_upload", label: "Handwritten upload", icon: ImageIcon, hint: "Photo of working" },
];

const SEED_QUESTIONS = [
  {
    id: 1,
    type: "mcq",
    prompt: "What is the average-case time complexity of a lookup in a balanced binary search tree?",
    marks: 2,
    negative: 0.5,
    options: [
      { text: "O(1)", correct: false },
      { text: "O(log n)", correct: true },
      { text: "O(n)", correct: false },
      { text: "O(n log n)", correct: false },
    ],
  },
  {
    id: 2,
    type: "multi_select",
    prompt: "Which of the following are true of a binary min-heap? Select all that apply.",
    marks: 3,
    negative: 0.5,
    options: [
      { text: "The smallest element is always at the root", correct: true },
      { text: "It is a complete binary tree", correct: true },
      { text: "An in-order traversal yields sorted output", correct: false },
      { text: "Insertion is O(log n)", correct: true },
    ],
  },
  {
    id: 3,
    type: "long_answer",
    prompt:
      "Explain why an AVL tree performs a rotation after insertion, and describe the difference between a single and a double rotation.",
    marks: 8,
    negative: 0,
    wordLimit: 300,
    modelAnswer:
      "An insertion can make a subtree's balance factor exceed \u00b11. A rotation restores the height invariant so lookup stays O(log n). A single rotation fixes the left-left and right-right cases, where the inserted node is on the outside of the unbalanced subtree. A double rotation is needed for left-right and right-left, where an inner child must first be rotated outward before the outer rotation can apply.",
    options: [],
  },
];

function typeMeta(key) {
  return QUESTION_TYPES.find((t) => t.key === key) || QUESTION_TYPES[0];
}

// ---------------------------------------------------------------------------

function ManualBuilder() {
  const [questions, setQuestions] = useState(SEED_QUESTIONS);
  const [activeId, setActiveId] = useState(3);
  const active = questions.find((q) => q.id === activeId) || questions[0];

  const totalMarks = questions.reduce((sum, q) => sum + q.marks, 0);

  const addQuestion = (type) => {
    const id = Math.max(0, ...questions.map((q) => q.id)) + 1;
    const blank = {
      id,
      type,
      prompt: "",
      marks: type === "long_answer" ? 8 : type === "image_upload" ? 6 : 2,
      negative: type === "mcq" || type === "multi_select" ? 0.5 : 0,
      wordLimit: type === "short_answer" ? 60 : type === "long_answer" ? 300 : undefined,
      options:
        type === "mcq" || type === "multi_select"
          ? [
              { text: "", correct: true },
              { text: "", correct: false },
            ]
          : [],
    };
    setQuestions([...questions, blank]);
    setActiveId(id);
  };

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,320px)_minmax(0,1fr)]">
      {/* ---- paper outline ---- */}
      <Panel
        title="Paper"
        subtitle={`${questions.length} questions · ${totalMarks} marks`}
        bodyClass="p-0"
      >
        <ul>
          {questions.map((question, index) => {
            const meta = typeMeta(question.type);
            const Icon = meta.icon;
            return (
              <li key={question.id}>
                <button
                  onClick={() => setActiveId(question.id)}
                  className="flex w-full items-start gap-2 border-b px-3 py-2.5 text-left last:border-b-0 hover:bg-[#FAFAFA]"
                  style={{
                    borderColor: COLORS.border,
                    backgroundColor: question.id === activeId ? COLORS.accentSoft : undefined,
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

      {/* ---- the question being edited ---- */}
      <Panel
        title={typeMeta(active.type).label}
        subtitle={typeMeta(active.type).hint}
        action={
          <Button variant="danger">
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
              key={active.id}
              rows={3}
              defaultValue={active.prompt}
              placeholder="What is being asked…"
              className="w-full resize-y rounded border px-3 py-2 text-sm outline-none focus:border-[#6264A7]"
              style={{ borderColor: COLORS.borderStrong }}
            />
          </div>

          {(active.type === "mcq" || active.type === "multi_select") && (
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
                      name="correct-option"
                      defaultChecked={option.correct}
                      className="h-3.5 w-3.5 shrink-0 accent-[#0E7A3C]"
                      aria-label={`Option ${index + 1} is correct`}
                    />
                    <input
                      defaultValue={option.text}
                      placeholder={`Option ${index + 1}`}
                      className="flex-1 rounded border px-2 py-1.5 text-xs outline-none focus:border-[#6264A7]"
                      style={{
                        borderColor: option.correct ? STATUS.good.border : COLORS.borderStrong,
                        backgroundColor: option.correct ? STATUS.good.bg : "#FFFFFF",
                      }}
                    />
                    <button className="rounded p-1 hover:bg-[#F0F0F0]" aria-label={`Remove option ${index + 1}`}>
                      <X className="h-3.5 w-3.5" style={{ color: COLORS.inkFaint }} />
                    </button>
                  </li>
                ))}
              </ul>
              <Button variant="secondary" className="mt-2">
                <Plus className="h-3 w-3" /> Add option
              </Button>
            </div>
          )}

          {(active.type === "short_answer" || active.type === "long_answer") && (
            <div>
              <label className="mb-1 block text-[11px] font-medium" htmlFor="q-model">
                Model answer
                <span className="ml-1 font-normal" style={{ color: COLORS.inkFaint }}>
                  — what the AI grades against
                </span>
              </label>
              <textarea
                id="q-model"
                key={active.id}
                rows={3}
                defaultValue={active.modelAnswer || ""}
                placeholder="The answer a full-marks response would contain…"
                className="w-full resize-y rounded border px-3 py-2 text-xs outline-none focus:border-[#6264A7]"
                style={{ borderColor: COLORS.accentBorder, backgroundColor: COLORS.accentSoft }}
              />
              <p className="mt-1 text-[10px]" style={{ color: COLORS.inkFaint }}>
                Listing key concepts separately produces a per-concept breakdown in the review drawer.
              </p>
            </div>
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
                defaultValue={active.marks}
                className="w-full rounded border px-2 py-1.5 text-xs tabular-nums outline-none focus:border-[#6264A7]"
                style={{ borderColor: COLORS.borderStrong }}
              />
            </div>
            {(active.type === "mcq" || active.type === "multi_select") && (
              <div>
                <label className="mb-1 block text-[11px] font-medium" htmlFor="q-negative">
                  Negative marks
                </label>
                <input
                  id="q-negative"
                  type="number"
                  min={0}
                  step={0.25}
                  defaultValue={active.negative}
                  className="w-full rounded border px-2 py-1.5 text-xs tabular-nums outline-none focus:border-[#6264A7]"
                  style={{ borderColor: COLORS.borderStrong }}
                />
              </div>
            )}
            {active.wordLimit !== undefined && (
              <div>
                <label className="mb-1 block text-[11px] font-medium" htmlFor="q-words">
                  Word limit
                </label>
                <input
                  id="q-words"
                  type="number"
                  min={0}
                  defaultValue={active.wordLimit}
                  className="w-full rounded border px-2 py-1.5 text-xs tabular-nums outline-none focus:border-[#6264A7]"
                  style={{ borderColor: COLORS.borderStrong }}
                />
              </div>
            )}
          </div>
        </div>
      </Panel>
    </div>
  );
}

// ---------------------------------------------------------------------------

function DocumentUpload() {
  const [dragging, setDragging] = useState(false);
  const [parsed, setParsed] = useState(PARSED_DOCUMENT);

  const lowConfidence = parsed.questions.filter((q) => q.confidence < 0.6).length;

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,340px)_minmax(0,1fr)]">
      <div className="space-y-4">
        <Panel title="Upload a question paper">
          <div
            onDragOver={(event) => {
              event.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(event) => {
              event.preventDefault();
              setDragging(false);
            }}
            className="flex flex-col items-center justify-center rounded-lg border-2 border-dashed px-4 py-8 text-center transition-colors"
            style={{
              borderColor: dragging ? COLORS.accent : COLORS.borderStrong,
              backgroundColor: dragging ? COLORS.accentSoft : "#FAFAFA",
            }}
          >
            <Upload className="h-7 w-7" style={{ color: dragging ? COLORS.accent : COLORS.inkFaint }} aria-hidden="true" />
            <p className="mt-2 text-xs font-medium">Drop a PDF or DOCX here</p>
            <p className="mt-0.5 text-[11px]" style={{ color: COLORS.inkMuted }}>
              or
            </p>
            <Button variant="secondary" className="mt-1.5">
              <FileUp className="h-3.5 w-3.5" /> Choose a file
            </Button>
            <p className="mt-2 text-[10px]" style={{ color: COLORS.inkFaint }}>
              Up to 10 MB · .pdf, .docx
            </p>
          </div>

          {parsed && (
            <div
              className="mt-3 flex items-center gap-2 rounded border px-3 py-2"
              style={{ borderColor: COLORS.border, backgroundColor: "#FAFAFA" }}
            >
              <FileText className="h-4 w-4 shrink-0" style={{ color: COLORS.accent }} aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-medium">{parsed.filename}</p>
                <p className="text-[10px]" style={{ color: COLORS.inkMuted }}>
                  {parsed.size_kb} KB · {parsed.questions.length} questions found
                </p>
              </div>
              <button onClick={() => setParsed(null)} className="rounded p-1 hover:bg-[#F0F0F0]" aria-label="Remove file">
                <X className="h-3.5 w-3.5" style={{ color: COLORS.inkFaint }} />
              </button>
            </div>
          )}
        </Panel>

        {parsed && (
          <Panel title="Detected">
            <ul className="space-y-1.5">
              {Object.entries(parsed.detected).map(([type, count]) => {
                const meta = typeMeta(type);
                const Icon = meta.icon;
                return (
                  <li key={type} className="flex items-center gap-2 text-xs">
                    <Icon className="h-3.5 w-3.5 shrink-0" style={{ color: COLORS.inkMuted }} aria-hidden="true" />
                    <span className="flex-1">{meta.label}</span>
                    <span className="tabular-nums" style={{ color: COLORS.inkMuted }}>
                      {count}
                    </span>
                  </li>
                );
              })}
            </ul>
          </Panel>
        )}
      </div>

      <Panel
        title="Parsing preview"
        subtitle={
          lowConfidence
            ? `${lowConfidence} question needs checking before import`
            : "Review each question before importing"
        }
        action={<Button variant="primary">Import {parsed?.questions.length ?? 0} questions</Button>}
        bodyClass="p-0"
      >
        {parsed ? (
          <ul>
            {parsed.questions.map((question, index) => {
              const meta = typeMeta(question.type);
              const Icon = meta.icon;
              const unsure = question.confidence < 0.6;

              return (
                <li
                  key={index}
                  className="flex items-start gap-3 border-b px-4 py-3 last:border-b-0"
                  style={{
                    borderColor: COLORS.border,
                    backgroundColor: unsure ? STATUS.warning.bg : undefined,
                  }}
                >
                  <span className="mt-0.5 w-4 shrink-0 text-[11px] tabular-nums" style={{ color: COLORS.inkFaint }}>
                    {index + 1}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-xs">{question.prompt}</p>
                    <div className="mt-1.5 flex flex-wrap items-center gap-2">
                      <span className="flex items-center gap-1 text-[10px]" style={{ color: COLORS.inkMuted }}>
                        <Icon className="h-3 w-3" aria-hidden="true" />
                        {meta.label}
                      </span>
                      <span className="text-[10px] tabular-nums" style={{ color: COLORS.inkMuted }}>
                        {question.marks} marks
                      </span>
                      {question.options > 0 && (
                        <span className="text-[10px] tabular-nums" style={{ color: COLORS.inkMuted }}>
                          {question.options} options
                        </span>
                      )}
                      {unsure ? (
                        <Badge tone={{ ...STATUS.warning, key: "warning" }}>
                          Low confidence · {Math.round(question.confidence * 100)}%
                        </Badge>
                      ) : (
                        <span className="text-[10px] tabular-nums" style={{ color: COLORS.inkFaint }}>
                          {Math.round(question.confidence * 100)}% confident
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="flex shrink-0 gap-1.5">
                    <Button variant="secondary">Edit</Button>
                    <button className="rounded p-1.5 hover:bg-white" aria-label="Discard question">
                      <Trash2 className="h-3.5 w-3.5" style={{ color: COLORS.inkFaint }} />
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        ) : (
          <div className="px-4 py-12 text-center">
            <FileText className="mx-auto h-8 w-8" style={{ color: COLORS.inkFaint }} aria-hidden="true" />
            <p className="mt-2 text-xs" style={{ color: COLORS.inkMuted }}>
              Upload a document to see the questions it contains.
            </p>
          </div>
        )}
      </Panel>
    </div>
  );
}

// ---------------------------------------------------------------------------

function ExamSettings() {
  const [negativeMarking, setNegativeMarking] = useState(true);
  const [randomize, setRandomize] = useState(true);

  return (
    <Panel title="Exam settings" subtitle="Applies to the whole paper">
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        <div>
          <label className="mb-1 block text-[11px] font-medium" htmlFor="e-title">
            Title
          </label>
          <input
            id="e-title"
            defaultValue="Data Structures — Mid-term"
            className="w-full rounded border px-2 py-1.5 text-xs outline-none focus:border-[#6264A7]"
            style={{ borderColor: COLORS.borderStrong }}
          />
        </div>
        <div>
          <label className="mb-1 block text-[11px] font-medium" htmlFor="e-subject">
            Subject
          </label>
          <input
            id="e-subject"
            defaultValue="Computer Science"
            className="w-full rounded border px-2 py-1.5 text-xs outline-none focus:border-[#6264A7]"
            style={{ borderColor: COLORS.borderStrong }}
          />
        </div>
        <div>
          <label className="mb-1 block text-[11px] font-medium" htmlFor="e-duration">
            Duration (minutes)
          </label>
          <input
            id="e-duration"
            type="number"
            defaultValue={90}
            className="w-full rounded border px-2 py-1.5 text-xs tabular-nums outline-none focus:border-[#6264A7]"
            style={{ borderColor: COLORS.borderStrong }}
          />
        </div>
        <div>
          <label className="mb-1 block text-[11px] font-medium" htmlFor="e-pass">
            Pass mark (%)
          </label>
          <input
            id="e-pass"
            type="number"
            defaultValue={40}
            className="w-full rounded border px-2 py-1.5 text-xs tabular-nums outline-none focus:border-[#6264A7]"
            style={{ borderColor: COLORS.borderStrong }}
          />
        </div>
      </div>

      <div className="mt-4 grid gap-3 md:grid-cols-2">
        <label
          className="flex cursor-pointer items-start gap-2.5 rounded border px-3 py-2.5"
          style={{ borderColor: negativeMarking ? COLORS.accentBorder : COLORS.border, backgroundColor: negativeMarking ? COLORS.accentSoft : "#FFFFFF" }}
        >
          <input
            type="checkbox"
            checked={negativeMarking}
            onChange={(event) => setNegativeMarking(event.target.checked)}
            className="mt-0.5 h-3.5 w-3.5 accent-[#6264A7]"
          />
          <span>
            <span className="block text-xs font-medium">Negative marking</span>
            <span className="block text-[10px]" style={{ color: COLORS.inkMuted }}>
              Deducts the per-question penalty for a wrong option. Unattempted questions are never penalised.
            </span>
          </span>
        </label>

        <label
          className="flex cursor-pointer items-start gap-2.5 rounded border px-3 py-2.5"
          style={{ borderColor: randomize ? COLORS.accentBorder : COLORS.border, backgroundColor: randomize ? COLORS.accentSoft : "#FFFFFF" }}
        >
          <input
            type="checkbox"
            checked={randomize}
            onChange={(event) => setRandomize(event.target.checked)}
            className="mt-0.5 h-3.5 w-3.5 accent-[#6264A7]"
          />
          <span>
            <span className="block text-xs font-medium">Randomise question order</span>
            <span className="block text-[10px]" style={{ color: COLORS.inkMuted }}>
              Each student gets a paper seeded on their own id, so two adjacent screens do not match.
            </span>
          </span>
        </label>
      </div>

      {negativeMarking && (
        <div className="mt-3">
          <label className="mb-1 block text-[11px] font-medium" htmlFor="e-multi">
            Multi-select scoring
          </label>
          <select
            id="e-multi"
            className="rounded border px-2 py-1.5 text-xs outline-none focus:border-[#6264A7]"
            style={{ borderColor: COLORS.borderStrong }}
            defaultValue="all_or_nothing"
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

export default function ExamCreationWorkspace({ onCancel }) {
  const [tab, setTab] = useState("manual");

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
            <Button variant="secondary" onClick={onCancel}>
              Cancel
            </Button>
            <Button variant="secondary">Save draft</Button>
            <Button variant="primary">
              <CheckCircle2 className="h-3.5 w-3.5" /> Publish exam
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
              </button>
            ))}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-[1280px] space-y-4 px-4 py-5 sm:px-6">
        <ExamSettings />
        {tab === "manual" ? <ManualBuilder /> : <DocumentUpload />}
      </main>
    </div>
  );
}
