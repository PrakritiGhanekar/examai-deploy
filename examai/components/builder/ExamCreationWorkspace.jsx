"use client";

/**
 * Creating an exam.
 *
 * A paper is assembled from two sources and this screen supports both,
 * because an examiner does both: most questions already exist in the bank and
 * should be reused, and the few that do not get written here. An earlier
 * version of this screen only authored new questions, which meant every exam
 * silently duplicated bank rows and a question written last term had to be
 * retyped. The bank tab is the default for that reason.
 *
 * Publishing is four calls in order, forced by the shape of the API: create
 * the questions that are new, create the exam, attach the whole paper, then
 * publish. Bank questions are attached by the id they already have — they are
 * never re-created.
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlignLeft,
  CheckCircle2,
  CheckSquare,
  CircleDot,
  FileText,
  FileUp,
  Image as ImageIcon,
  Info,
  Library,
  ListChecks,
  Loader2,
  Plus,
  Search,
  Settings2,
  Shuffle,
  Trash2,
  X,
} from "lucide-react";

import { api } from "../../lib/api";
import { COLORS, STATUS } from "../../lib/theme";
import { Badge, Button, Meter, Panel } from "../ui/primitives";

// Mirrors STANDARD_TYPE_MIX and STANDARD_PAPER_SIZE in the backend's
// schemas.py. The backend is the authority — it refuses to publish a standard
// paper that does not match — so this copy exists only to show progress while
// the paper is being assembled.
const STANDARD_MIX = { mcq: 12, short_answer: 5, long_answer: 3 };
const STANDARD_SIZE = 20;

// Mirrors MINIMUM_PUBLISHED_PAPER_SIZE. Same reasoning: the server refuses,
// this only shows how far off you are while you work.
const MINIMUM_SIZE = 20;

const QUESTION_TYPES = [
  { key: "mcq", label: "Multiple choice", icon: CircleDot, hint: "One correct option" },
  { key: "multi_select", label: "Multi-select", icon: CheckSquare, hint: "Several correct options" },
  { key: "short_answer", label: "Short answer", icon: AlignLeft, hint: "A few sentences" },
  { key: "long_answer", label: "Long answer", icon: FileText, hint: "Essay-style" },
  { key: "image_upload", label: "Handwritten upload", icon: ImageIcon, hint: "Photo of working" },
];

const DIFFICULTIES = ["easy", "medium", "hard"];
const OPTION_TYPES = ["mcq", "multi_select"];
const TEXT_TYPES = ["short_answer", "long_answer"];

const DIFFICULTY_TONE = {
  easy: STATUS.good,
  medium: STATUS.warning,
  hard: STATUS.critical,
};

let nextLocalId = 1;

function typeMeta(key) {
  return QUESTION_TYPES.find((t) => t.key === key) || QUESTION_TYPES[0];
}

function blankDraft(type, subject) {
  return {
    kind: "draft",
    localId: nextLocalId++,
    subject,
    type,
    topic: "",
    difficulty: "medium",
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

/** A bank row, adapted into a paper item. */
function fromBank(question) {
  return {
    kind: "bank",
    id: question.id,
    subject: question.subject,
    topic: question.topic,
    type: question.question_type,
    difficulty: question.difficulty,
    prompt: question.prompt,
    marks: question.max_marks,
  };
}

/** Catch locally what the API would reject, named per question. */
function validate(settings, paper) {
  const problems = [];
  if (!settings.title.trim()) problems.push("The exam needs a title.");
  if (!settings.subject.trim()) problems.push("The exam needs a subject.");
  if (!Number(settings.duration) || Number(settings.duration) <= 0)
    problems.push("Duration must be more than zero minutes.");

  paper.forEach((q, i) => {
    if (q.kind !== "draft") return;
    const at = `Question ${i + 1}`;
    if (!q.prompt.trim()) problems.push(`${at} has no text.`);
    if (!Number(q.marks) || Number(q.marks) <= 0)
      problems.push(`${at} must be worth more than zero marks.`);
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

function toQuestionPayload(q, subject) {
  const payload = {
    subject,
    question_type: q.type,
    difficulty: q.difficulty || "medium",
    prompt: q.prompt.trim(),
    max_marks: Number(q.marks),
    negative_marks: OPTION_TYPES.includes(q.type) ? Number(q.negative) || 0 : 0,
  };
  if (q.topic?.trim()) payload.topic = q.topic.trim();

  if (OPTION_TYPES.includes(q.type)) {
    payload.options = q.options
      .filter((o) => o.text.trim())
      .map((o) => ({ text: o.text.trim(), is_correct: !!o.correct }));
  }
  if (TEXT_TYPES.includes(q.type) || q.type === "image_upload") {
    if (q.modelAnswer.trim()) payload.model_answer = q.modelAnswer.trim();
  }
  if (TEXT_TYPES.includes(q.type)) {
    if (q.wordLimit) payload.word_limit = Number(q.wordLimit);
    const concepts = q.keyConcepts.split("\n").map((c) => c.trim()).filter(Boolean);
    if (concepts.length) payload.key_concepts = concepts;
  }
  return payload;
}

// ---------------------------------------------------------------------------
// The paper being assembled
// ---------------------------------------------------------------------------

function PaperPanel({ paper, settings, activeKey, onSelect, onRemove, onClear }) {
  const totalMarks = paper.reduce((sum, q) => sum + (Number(q.marks) || 0), 0);

  const tally = useMemo(() => {
    const counts = { mcq: 0, multi_select: 0, short_answer: 0, long_answer: 0, image_upload: 0 };
    for (const q of paper) if (q.type in counts) counts[q.type] += 1;
    return counts;
  }, [paper]);

  const target = settings.standardPaper ? STANDARD_SIZE : MINIMUM_SIZE;
  const meetsSize = paper.length >= target && (!settings.standardPaper || paper.length === STANDARD_SIZE);

  return (
    <Panel
      title="Paper"
      subtitle={`${paper.length} questions · ${totalMarks} marks`}
      action={
        paper.length > 0 ? (
          <Button variant="ghost" onClick={onClear}>
            Clear
          </Button>
        ) : null
      }
      bodyClass="p-0"
    >
      <div className="border-b p-3" style={{ borderColor: COLORS.border }}>
        <Meter
          value={Math.min(paper.length, target)}
          max={target}
          tone={meetsSize ? STATUS.good : STATUS.warning}
          label={
            settings.standardPaper
              ? `${paper.length} of exactly ${STANDARD_SIZE} (standard paper)`
              : `${paper.length} of ${MINIMUM_SIZE} minimum`
          }
          showValue={false}
          height={5}
        />

        {settings.standardPaper && (
          <ul className="mt-2 space-y-1">
            {Object.entries(STANDARD_MIX).map(([type, want]) => {
              const have = tally[type] || 0;
              const done = have === want;
              return (
                <li key={type} className="flex items-center justify-between text-[10px]">
                  <span style={{ color: COLORS.inkMuted }}>{typeMeta(type).label}</span>
                  <span
                    className="tabular-nums font-medium"
                    style={{ color: done ? STATUS.good.text : STATUS.warning.text }}
                  >
                    {have} / {want}
                  </span>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {paper.length === 0 ? (
        <p className="px-4 py-10 text-center text-xs" style={{ color: COLORS.inkFaint }}>
          Add questions from the bank, or write new ones.
        </p>
      ) : (
        <ul>
          {paper.map((q, index) => {
            const key = q.kind === "bank" ? `b${q.id}` : `d${q.localId}`;
            const meta = typeMeta(q.type);
            const Icon = meta.icon;
            return (
              <li key={key}>
                <div
                  className="flex w-full items-start gap-2 border-b px-3 py-2.5 last:border-b-0 hover:bg-[#FAFAFA]"
                  style={{
                    borderColor: COLORS.border,
                    backgroundColor: key === activeKey ? COLORS.accentSoft : undefined,
                  }}
                >
                  <span className="mt-0.5 w-4 shrink-0 text-[11px] tabular-nums" style={{ color: COLORS.inkFaint }}>
                    {index + 1}
                  </span>
                  <button
                    onClick={() => onSelect(q)}
                    className="min-w-0 flex-1 text-left"
                    disabled={q.kind === "bank"}
                  >
                    <span className="flex items-center gap-1.5">
                      <Icon className="h-3 w-3 shrink-0" style={{ color: COLORS.inkMuted }} aria-hidden="true" />
                      <span className="text-[10px]" style={{ color: COLORS.inkMuted }}>
                        {meta.label}
                      </span>
                      {q.kind === "bank" ? (
                        <span className="text-[9px]" style={{ color: COLORS.inkFaint }}>
                          from bank
                        </span>
                      ) : (
                        <span className="text-[9px]" style={{ color: COLORS.accent }}>
                          new
                        </span>
                      )}
                      <span className="ml-auto text-[10px] tabular-nums" style={{ color: COLORS.inkFaint }}>
                        {q.marks}m
                      </span>
                    </span>
                    <span className="mt-0.5 line-clamp-2 block text-xs">
                      {q.prompt || <span style={{ color: COLORS.inkFaint }}>Untitled question</span>}
                    </span>
                  </button>
                  <button
                    onClick={() => onRemove(q)}
                    className="mt-0.5 rounded p-0.5 hover:bg-[#F0F0F0]"
                    aria-label={`Remove question ${index + 1}`}
                  >
                    <X className="h-3.5 w-3.5" style={{ color: COLORS.inkFaint }} />
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}

// ---------------------------------------------------------------------------
// Question bank
// ---------------------------------------------------------------------------

function QuestionBank({ settings, paper, onAdd, onBulkAdd, onNotice }) {
  const [questionType, setQuestionType] = useState("");
  const [difficulty, setDifficulty] = useState("");
  const [search, setSearch] = useState("");
  const [bank, setBank] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);

  const chosen = useMemo(
    () => new Set(paper.filter((q) => q.kind === "bank").map((q) => q.id)),
    [paper]
  );

  const query = useCallback(
    (extra = {}) => {
      const params = new URLSearchParams({ subject: settings.subject, limit: "100" });
      if (questionType) params.set("question_type", questionType);
      if (difficulty) params.set("difficulty", difficulty);
      if (search.trim()) params.set("search", search.trim());
      for (const [k, v] of Object.entries(extra)) params.set(k, v);
      return params;
    },
    [settings.subject, questionType, difficulty, search]
  );

  const hasSubject = settings.subject.trim().length > 0;

  useEffect(() => {
    if (!hasSubject) return undefined;
    let cancelled = false;
    // 250ms debounce so typing in the search box is one request, not one per
    // keystroke. setLoading moves inside the timer with it: setting it in the
    // effect body would cascade a render on every keystroke to show a spinner
    // for a request that has not been made yet.
    const timer = setTimeout(() => {
      if (cancelled) return;
      setLoading(true);
      api
        .get(`/questions?${query()}`)
        .then((data) => {
          if (cancelled) return;
          setBank(data.items);
          setTotal(data.total);
          setError("");
        })
        .catch((err) => {
          if (cancelled) return;
          setError(err.message);
          setBank([]);
        })
        .finally(() => {
          if (!cancelled) setLoading(false);
        });
    }, 250);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query, hasSubject]);

  /**
   * Draw without replacement from the filtered pool.
   *
   * Deliberately refuses to pick fewer than asked rather than quietly
   * returning a short paper — an examiner who asked for ten and silently got
   * four finds out at publish, or worse, does not.
   */
  const pickRandom = async (n) => {
    setWorking(true);
    try {
      const data = await api.get(`/questions?${query()}`);
      const pool = data.items.filter((q) => !chosen.has(q.id));
      if (pool.length < n) {
        onNotice({
          tone: STATUS.warning,
          text: `Only ${pool.length} unselected question(s) match these filters, but ${n} were asked for. Widen the filters or add to the bank — nothing was picked rather than picking fewer.`,
        });
        return;
      }
      // Index-seeded shuffle: Math.random is fine here, this is a UI convenience.
      const shuffled = [...pool].sort(() => Math.random() - 0.5);
      onBulkAdd(shuffled.slice(0, n).map(fromBank));
    } catch (err) {
      onNotice({ tone: STATUS.critical, text: err.message });
    } finally {
      setWorking(false);
    }
  };

  /** Top the paper up to the standard 12 / 5 / 3 mix from this subject. */
  const fillStandard = async () => {
    setWorking(true);
    try {
      const tally = { mcq: 0, short_answer: 0, long_answer: 0 };
      for (const q of paper) if (q.type in tally) tally[q.type] += 1;

      const additions = [];
      const shortfalls = [];

      for (const [type, want] of Object.entries(STANDARD_MIX)) {
        const needed = want - tally[type];
        if (needed <= 0) continue;
        const params = new URLSearchParams({
          subject: settings.subject,
          question_type: type,
          limit: "100",
        });
        const data = await api.get(`/questions?${params}`);
        const pool = data.items.filter(
          (q) => !chosen.has(q.id) && !additions.some((a) => a.id === q.id)
        );
        if (pool.length < needed) {
          shortfalls.push(`${typeMeta(type).label}: need ${needed} more, bank has ${pool.length}`);
          continue;
        }
        additions.push(...[...pool].sort(() => Math.random() - 0.5).slice(0, needed));
      }

      if (shortfalls.length) {
        onNotice({
          tone: STATUS.warning,
          text: `The bank cannot fill a standard paper for ${settings.subject}. ${shortfalls.join("; ")}. Nothing was added.`,
        });
        return;
      }
      onBulkAdd(additions.map(fromBank));
      onNotice({ tone: STATUS.good, text: `Filled to the standard ${STANDARD_SIZE}-question mix.` });
    } catch (err) {
      onNotice({ tone: STATUS.critical, text: err.message });
    } finally {
      setWorking(false);
    }
  };

  const rows = hasSubject ? bank : [];
  const matching = hasSubject ? total : 0;

  return (
    <Panel
      title="Question bank"
      subtitle={
        hasSubject
          ? `${matching} question${matching === 1 ? "" : "s"} match in ${settings.subject}`
          : "Choose a subject in the settings above"
      }
      bodyClass="p-0"
    >
      {/* Filters in one row above the list. */}
      <div className="flex flex-wrap items-center gap-2 border-b px-3 py-2.5" style={{ borderColor: COLORS.border }}>
        <div className="relative">
          <Search
            className="pointer-events-none absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2"
            style={{ color: COLORS.inkFaint }}
            aria-hidden="true"
          />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search prompts…"
            className="w-52 rounded border py-1.5 pl-7 pr-2 text-xs outline-none focus:border-[#6264A7]"
            style={{ borderColor: COLORS.borderStrong }}
          />
        </div>

        <select
          value={questionType}
          onChange={(e) => setQuestionType(e.target.value)}
          className="rounded border px-2 py-1.5 text-xs outline-none focus:border-[#6264A7]"
          style={{ borderColor: COLORS.borderStrong }}
        >
          <option value="">All types</option>
          {QUESTION_TYPES.map((t) => (
            <option key={t.key} value={t.key}>
              {t.label}
            </option>
          ))}
        </select>

        <select
          value={difficulty}
          onChange={(e) => setDifficulty(e.target.value)}
          className="rounded border px-2 py-1.5 text-xs capitalize outline-none focus:border-[#6264A7]"
          style={{ borderColor: COLORS.borderStrong }}
        >
          <option value="">All difficulties</option>
          {DIFFICULTIES.map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </select>

        <div className="ml-auto flex items-center gap-1.5">
          <Button variant="secondary" disabled={working || !rows.length} onClick={() => pickRandom(5)}>
            <Shuffle className="h-3.5 w-3.5" /> Pick 5
          </Button>
          <Button variant="secondary" disabled={working || !rows.length} onClick={() => pickRandom(10)}>
            <Shuffle className="h-3.5 w-3.5" /> Pick 10
          </Button>
          <Button variant="primary" disabled={working || !hasSubject} onClick={fillStandard}>
            {working ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <ListChecks className="h-3.5 w-3.5" />}
            Fill a standard 20
          </Button>
        </div>
      </div>

      {error && (
        <p className="px-4 py-3 text-xs" style={{ color: STATUS.critical.text }}>
          {error}
        </p>
      )}

      {loading ? (
        <div className="flex items-center justify-center gap-2 py-12 text-xs" style={{ color: COLORS.inkMuted }}>
          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> Loading the bank…
        </div>
      ) : rows.length === 0 ? (
        <p className="py-12 text-center text-xs" style={{ color: COLORS.inkFaint }}>
          {hasSubject
            ? "No questions match these filters."
            : "Set the exam's subject to browse its questions."}
        </p>
      ) : (
        <ul className="max-h-[520px] overflow-y-auto">
          {rows.map((question) => {
            const added = chosen.has(question.id);
            const meta = typeMeta(question.question_type);
            const Icon = meta.icon;
            const diffTone = DIFFICULTY_TONE[question.difficulty] || STATUS.neutral;

            return (
              <li
                key={question.id}
                className="flex items-start gap-3 border-b px-4 py-2.5 last:border-b-0 hover:bg-[#FAFAFA]"
                style={{ borderColor: COLORS.border }}
              >
                <div className="min-w-0 flex-1">
                  <p className="line-clamp-2 text-xs">{question.prompt}</p>
                  <div className="mt-1 flex flex-wrap items-center gap-1.5">
                    <span className="flex items-center gap-1 text-[10px]" style={{ color: COLORS.inkMuted }}>
                      <Icon className="h-3 w-3" aria-hidden="true" />
                      {meta.label}
                    </span>
                    <Badge tone={{ ...diffTone, key: "neutral" }} icon={false}>
                      {question.difficulty}
                    </Badge>
                    {question.topic && (
                      <span className="text-[10px]" style={{ color: COLORS.inkFaint }}>
                        {question.topic}
                      </span>
                    )}
                    <span className="text-[10px] tabular-nums" style={{ color: COLORS.inkFaint }}>
                      {question.max_marks} marks
                    </span>
                  </div>
                </div>
                <Button
                  variant={added ? "secondary" : "primary"}
                  onClick={() => onAdd(question, added)}
                >
                  {added ? (
                    <>
                      <X className="h-3 w-3" /> Remove
                    </>
                  ) : (
                    <>
                      <Plus className="h-3 w-3" /> Add
                    </>
                  )}
                </Button>
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}

// ---------------------------------------------------------------------------
// Writing a new question
// ---------------------------------------------------------------------------

function QuestionEditor({ draft, onPatch, onRemove, onAddNew }) {
  if (!draft) {
    return (
      <Panel title="Write a question" subtitle="Adds a new question to the bank and to this paper">
        <div className="px-4 py-10 text-center">
          <FileText className="mx-auto h-8 w-8" style={{ color: COLORS.inkFaint }} aria-hidden="true" />
          <p className="mt-2 text-xs" style={{ color: COLORS.inkMuted }}>
            Pick a question type to start writing.
          </p>
          <div className="mx-auto mt-3 grid max-w-md grid-cols-2 gap-1.5">
            {QUESTION_TYPES.map(({ key, label, icon: Icon }) => (
              <button
                key={key}
                onClick={() => onAddNew(key)}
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
    );
  }

  const patchOption = (index, changes) =>
    onPatch({
      options: draft.options.map((o, i) => {
        if (i !== index) return draft.type === "mcq" && changes.correct ? { ...o, correct: false } : o;
        return { ...o, ...changes };
      }),
    });

  return (
    <Panel
      title={typeMeta(draft.type).label}
      subtitle={typeMeta(draft.type).hint}
      action={
        <div className="flex gap-1.5">
          <Button variant="secondary" onClick={() => onAddNew(draft.type)}>
            <Plus className="h-3.5 w-3.5" /> Another
          </Button>
          <Button variant="danger" onClick={onRemove}>
            <Trash2 className="h-3.5 w-3.5" /> Remove
          </Button>
        </div>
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
            value={draft.prompt}
            onChange={(e) => onPatch({ prompt: e.target.value })}
            placeholder="What is being asked…"
            className="w-full resize-y rounded border px-3 py-2 text-sm outline-none focus:border-[#6264A7]"
            style={{ borderColor: COLORS.borderStrong }}
          />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="mb-1 block text-[11px] font-medium" htmlFor="q-topic">
              Topic <span className="font-normal" style={{ color: COLORS.inkFaint }}>optional</span>
            </label>
            <input
              id="q-topic"
              value={draft.topic}
              onChange={(e) => onPatch({ topic: e.target.value })}
              placeholder="e.g. Trees"
              className="w-full rounded border px-2 py-1.5 text-xs outline-none focus:border-[#6264A7]"
              style={{ borderColor: COLORS.borderStrong }}
            />
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-medium" htmlFor="q-difficulty">
              Difficulty
            </label>
            <select
              id="q-difficulty"
              value={draft.difficulty}
              onChange={(e) => onPatch({ difficulty: e.target.value })}
              className="w-full rounded border px-2 py-1.5 text-xs capitalize outline-none focus:border-[#6264A7]"
              style={{ borderColor: COLORS.borderStrong }}
            >
              {DIFFICULTIES.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </div>
        </div>

        {OPTION_TYPES.includes(draft.type) && (
          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <label className="text-[11px] font-medium">Options</label>
              <span className="text-[10px]" style={{ color: COLORS.inkFaint }}>
                {draft.type === "mcq" ? "Exactly one correct" : "Mark every correct option"}
              </span>
            </div>
            <ul className="space-y-1.5">
              {draft.options.map((option, index) => (
                <li key={index} className="flex items-center gap-2">
                  <input
                    type={draft.type === "mcq" ? "radio" : "checkbox"}
                    name={`correct-${draft.localId}`}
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
                    onClick={() => onPatch({ options: draft.options.filter((_, i) => i !== index) })}
                    disabled={draft.options.length <= 2}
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
              onClick={() => onPatch({ options: [...draft.options, { text: "", correct: false }] })}
            >
              <Plus className="h-3 w-3" /> Add option
            </Button>
          </div>
        )}

        {(TEXT_TYPES.includes(draft.type) || draft.type === "image_upload") && (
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
                value={draft.modelAnswer}
                onChange={(e) => onPatch({ modelAnswer: e.target.value })}
                placeholder="The answer a full-marks response would contain…"
                className="w-full resize-y rounded border px-3 py-2 text-xs outline-none focus:border-[#6264A7]"
                style={{ borderColor: COLORS.accentBorder, backgroundColor: COLORS.accentSoft }}
              />
            </div>

            {TEXT_TYPES.includes(draft.type) && (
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
                  value={draft.keyConcepts}
                  onChange={(e) => onPatch({ keyConcepts: e.target.value })}
                  placeholder={"balance factor exceeds ±1\nrestores O(log n) height"}
                  className="w-full resize-y rounded border px-3 py-2 text-xs outline-none focus:border-[#6264A7]"
                  style={{ borderColor: COLORS.borderStrong }}
                />
                <p className="mt-1 text-[10px]" style={{ color: COLORS.inkFaint }}>
                  The grader reports which of these an answer covered, which is what turns a suggested
                  score into a breakdown you can check.
                </p>
              </div>
            )}
          </>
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
              value={draft.marks}
              onChange={(e) => onPatch({ marks: e.target.value })}
              className="w-full rounded border px-2 py-1.5 text-xs tabular-nums outline-none focus:border-[#6264A7]"
              style={{ borderColor: COLORS.borderStrong }}
            />
          </div>
          {OPTION_TYPES.includes(draft.type) && (
            <div>
              <label className="mb-1 block text-[11px] font-medium" htmlFor="q-negative">
                Negative marks
              </label>
              <input
                id="q-negative"
                type="number"
                min={0}
                step={0.25}
                value={draft.negative}
                onChange={(e) => onPatch({ negative: e.target.value })}
                className="w-full rounded border px-2 py-1.5 text-xs tabular-nums outline-none focus:border-[#6264A7]"
                style={{ borderColor: COLORS.borderStrong }}
              />
            </div>
          )}
          {TEXT_TYPES.includes(draft.type) && (
            <div>
              <label className="mb-1 block text-[11px] font-medium" htmlFor="q-words">
                Word limit
              </label>
              <input
                id="q-words"
                type="number"
                min={0}
                value={draft.wordLimit ?? ""}
                onChange={(e) => onPatch({ wordLimit: e.target.value ? Number(e.target.value) : null })}
                placeholder="none"
                className="w-full rounded border px-2 py-1.5 text-xs tabular-nums outline-none focus:border-[#6264A7]"
                style={{ borderColor: COLORS.borderStrong }}
              />
            </div>
          )}
        </div>
      </div>
    </Panel>
  );
}

// ---------------------------------------------------------------------------
// Settings
// ---------------------------------------------------------------------------

function ExamSettings({ settings, setSettings, subjects }) {
  const set = (changes) => setSettings((s) => ({ ...s, ...changes }));

  return (
    <Panel title="Exam settings" subtitle="Applies to the whole paper">
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        <div>
          <label className="mb-1 block text-[11px] font-medium" htmlFor="e-title">
            Title
          </label>
          <input
            id="e-title"
            value={settings.title}
            onChange={(e) => set({ title: e.target.value })}
            className="w-full rounded border px-2 py-1.5 text-xs outline-none focus:border-[#6264A7]"
            style={{ borderColor: COLORS.borderStrong }}
          />
        </div>
        <div>
          <label className="mb-1 block text-[11px] font-medium" htmlFor="e-subject">
            Subject
          </label>
          {/* A datalist rather than a plain select: the bank's existing
              subjects are the useful suggestions, but a brand-new subject
              must still be typeable or the first exam in it is impossible. */}
          <input
            id="e-subject"
            list="known-subjects"
            value={settings.subject}
            onChange={(e) => set({ subject: e.target.value })}
            placeholder="e.g. Computer Science"
            className="w-full rounded border px-2 py-1.5 text-xs outline-none focus:border-[#6264A7]"
            style={{ borderColor: COLORS.borderStrong }}
          />
          <datalist id="known-subjects">
            {subjects.map((s) => (
              <option key={s} value={s} />
            ))}
          </datalist>
        </div>
        <div>
          <label className="mb-1 block text-[11px] font-medium" htmlFor="e-duration">
            Duration (minutes)
          </label>
          <input
            id="e-duration"
            type="number"
            min={1}
            value={settings.duration}
            onChange={(e) => set({ duration: e.target.value })}
            className="w-full rounded border px-2 py-1.5 text-xs tabular-nums outline-none focus:border-[#6264A7]"
            style={{ borderColor: COLORS.borderStrong }}
          />
        </div>
        <div>
          <label className="mb-1 block text-[11px] font-medium" htmlFor="e-threshold">
            Flag for review above
          </label>
          <input
            id="e-threshold"
            type="number"
            min={0}
            max={100}
            value={settings.reviewThreshold}
            onChange={(e) => set({ reviewThreshold: e.target.value })}
            className="w-full rounded border px-2 py-1.5 text-xs tabular-nums outline-none focus:border-[#6264A7]"
            style={{ borderColor: COLORS.borderStrong }}
          />
        </div>
      </div>

      <div className="mt-4 grid gap-3 md:grid-cols-3">
        <label
          className="flex cursor-pointer items-start gap-2.5 rounded border px-3 py-2.5"
          style={{
            borderColor: settings.standardPaper ? COLORS.accentBorder : COLORS.border,
            backgroundColor: settings.standardPaper ? COLORS.accentSoft : "#FFFFFF",
          }}
        >
          <input
            type="checkbox"
            checked={settings.standardPaper}
            onChange={(e) => set({ standardPaper: e.target.checked })}
            className="mt-0.5 h-3.5 w-3.5 accent-[#6264A7]"
          />
          <span>
            <span className="block text-xs font-medium">Standard paper</span>
            <span className="block text-[10px]" style={{ color: COLORS.inkMuted }}>
              Exactly {STANDARD_SIZE} questions in a {STANDARD_MIX.mcq}/{STANDARD_MIX.short_answer}/
              {STANDARD_MIX.long_answer} mix. Refused at publish if the paper does not match.
            </span>
          </span>
        </label>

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

        <div className="flex items-start gap-2.5 rounded border px-3 py-2.5" style={{ borderColor: COLORS.border }}>
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" style={{ color: COLORS.inkFaint }} aria-hidden="true" />
          <span>
            <span className="block text-xs font-medium">Randomised papers</span>
            <span className="block text-[10px]" style={{ color: COLORS.inkMuted }}>
              Per-student selection needs rules rather than a fixed list, so it is configured on the
              exam after creation.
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
  const [tab, setTab] = useState("bank");
  const [settings, setSettings] = useState({
    title: "",
    subject: "",
    duration: 60,
    reviewThreshold: 40,
    standardPaper: false,
    negativeMarking: false,
    multiSelectScoring: "all_or_nothing",
  });
  const [paper, setPaper] = useState([]);
  const [activeDraftId, setActiveDraftId] = useState(null);
  const [subjects, setSubjects] = useState([]);
  const [busy, setBusy] = useState(null);
  const [notice, setNotice] = useState(null);

  // Subjects already in the bank, offered as suggestions.
  useEffect(() => {
    let cancelled = false;
    api
      .get("/questions?limit=100")
      .then((data) => {
        if (cancelled) return;
        setSubjects([...new Set((data.items || []).map((q) => q.subject))].sort());
      })
      .catch(() => {
        // Suggestions are a convenience; typing a subject still works.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const activeDraft = paper.find((q) => q.kind === "draft" && q.localId === activeDraftId) || null;

  const addBank = (question, alreadyIn) =>
    setPaper((current) =>
      alreadyIn
        ? current.filter((q) => !(q.kind === "bank" && q.id === question.id))
        : [...current, fromBank(question)]
    );

  const bulkAdd = (items) =>
    setPaper((current) => {
      const have = new Set(current.filter((q) => q.kind === "bank").map((q) => q.id));
      return [...current, ...items.filter((i) => !have.has(i.id))];
    });

  const addDraft = (type) => {
    const draft = blankDraft(type, settings.subject);
    setPaper((current) => [...current, draft]);
    setActiveDraftId(draft.localId);
    setTab("write");
  };

  const removeItem = (item) =>
    setPaper((current) =>
      current.filter((q) =>
        item.kind === "bank" ? !(q.kind === "bank" && q.id === item.id) : !(q.kind === "draft" && q.localId === item.localId)
      )
    );

  const patchDraft = (changes) =>
    setPaper((current) =>
      current.map((q) => (q.kind === "draft" && q.localId === activeDraftId ? { ...q, ...changes } : q))
    );

  const save = async ({ publish }) => {
    const problems = validate(settings, paper);
    if (problems.length) {
      setNotice({ tone: STATUS.critical, text: problems[0], all: problems });
      return;
    }
    if (paper.length === 0) {
      setNotice({ tone: STATUS.critical, text: "Add at least one question." });
      return;
    }

    setBusy(publish ? "publishing" : "saving");
    setNotice(null);

    try {
      // Only drafts are created. Bank questions are attached by the id they
      // already have — re-posting them would duplicate the bank row, which is
      // exactly the bug that made this screen worth rewriting.
      const ids = [];
      for (const [index, item] of paper.entries()) {
        if (item.kind === "bank") {
          ids.push(item.id);
          continue;
        }
        try {
          const created = await api.post("/questions", toQuestionPayload(item, settings.subject.trim()));
          ids.push(created.id);
        } catch (error) {
          throw new Error(`Question ${index + 1} was rejected: ${error.message}`);
        }
      }

      const exam = await api.post("/exams", {
        title: settings.title.trim(),
        subject: settings.subject.trim(),
        duration_minutes: Number(settings.duration),
        standard_paper: settings.standardPaper,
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

  const TABS = [
    { key: "bank", label: "Question bank", icon: Library },
    { key: "write", label: "Write a question", icon: Plus },
    { key: "upload", label: "Document upload", icon: FileUp },
  ];

  return (
    <div className="min-h-screen" style={{ backgroundColor: COLORS.canvas, color: COLORS.ink }}>
      <header className="sticky top-0 z-10 border-b bg-white" style={{ borderColor: COLORS.border }}>
        <div className="mx-auto flex max-w-[1400px] items-center justify-between gap-4 px-4 py-3 sm:px-6">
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

        <div className="mx-auto max-w-[1400px] px-4 sm:px-6">
          <nav className="flex gap-1" role="tablist">
            {TABS.map(({ key, label, icon: Icon }) => (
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
            <div className="mx-auto flex max-w-[1400px] items-start gap-2">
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

      <main className="mx-auto max-w-[1400px] space-y-4 px-4 py-5 sm:px-6">
        <ExamSettings settings={settings} setSettings={setSettings} subjects={subjects} />

        <div className="grid gap-4 lg:grid-cols-[minmax(0,340px)_minmax(0,1fr)]">
          <PaperPanel
            paper={paper}
            settings={settings}
            activeKey={activeDraft ? `d${activeDraft.localId}` : null}
            onSelect={(q) => {
              if (q.kind === "draft") {
                setActiveDraftId(q.localId);
                setTab("write");
              }
            }}
            onRemove={removeItem}
            onClear={() => {
              setPaper([]);
              setActiveDraftId(null);
            }}
          />

          {tab === "bank" && (
            <QuestionBank
              settings={settings}
              paper={paper}
              onAdd={addBank}
              onBulkAdd={bulkAdd}
              onNotice={setNotice}
            />
          )}

          {tab === "write" && (
            <QuestionEditor
              draft={activeDraft}
              onPatch={patchDraft}
              onRemove={() => {
                if (activeDraft) removeItem(activeDraft);
                setActiveDraftId(null);
              }}
              onAddNew={addDraft}
            />
          )}

          {tab === "upload" && (
            <Panel title="Document upload">
              <div
                className="flex flex-col items-center justify-center rounded-lg border-2 border-dashed px-4 py-10 text-center"
                style={{ borderColor: COLORS.borderStrong, backgroundColor: "#FAFAFA" }}
              >
                <FileUp className="h-7 w-7" style={{ color: COLORS.inkFaint }} aria-hidden="true" />
                <p className="mt-2 text-xs font-medium">Importing from PDF or DOCX is not available yet</p>
                <p className="mt-1 max-w-md text-[11px]" style={{ color: COLORS.inkMuted }}>
                  The parser that turns a question paper into structured questions has not been built.
                  Until it is, reuse questions from the bank or write them here.
                </p>
                <Button variant="secondary" className="mt-3" onClick={() => setTab("bank")}>
                  <Library className="h-3.5 w-3.5" /> Browse the bank
                </Button>
              </div>
            </Panel>
          )}
        </div>
      </main>
    </div>
  );
}
