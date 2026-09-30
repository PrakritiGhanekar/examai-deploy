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

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlignLeft,
  CheckCircle2,
  CheckSquare,
  CircleDot,
  FileText,
  FileUp,
  Image as ImageIcon,
  Library,
  Languages,
  ListChecks,
  Loader2,
  Plus,
  Search,
  Shuffle,
  Trash2,
  X,
} from "lucide-react";

import { api } from "../../lib/api";
import { COLORS, STATUS } from "../../lib/theme";
import { Badge, Button, Panel } from "../ui/primitives";

// Mirrors STANDARD_PAPER_PRESETS in the backend. The backend remains the
// authority; this copy lets the examiner see the required shape while the
// paper is being assembled.
const STANDARD_MARKS = { mcq: 1, multi_select: 2, short_answer: 2, long_answer: 4, image_upload: 4 };
const STANDARD_PRESETS = {
  20: { mix: { mcq: 4, multi_select: 2, short_answer: 2, long_answer: 1, image_upload: 1 }, marks: STANDARD_MARKS },
  40: { mix: { mcq: 8, multi_select: 4, short_answer: 4, long_answer: 2, image_upload: 2 }, marks: STANDARD_MARKS },
  60: { mix: { mcq: 12, multi_select: 6, short_answer: 6, long_answer: 3, image_upload: 3 }, marks: STANDARD_MARKS },
  100: { mix: { mcq: 20, multi_select: 10, short_answer: 10, long_answer: 5, image_upload: 5 }, marks: STANDARD_MARKS },
};

// Mirrors MINIMUM_PUBLISHED_PAPER_SIZE. Same reasoning: the server refuses,
// this only shows how far off you are while you work.
const MINIMUM_SIZE = 20;
const PAPER_TOTALS = [20, 40, 60, 100];

// Relative weights used only for free-form papers. Standard papers use the
// explicit 1 / 2 / 4 mark allocation in STANDARD_PRESETS.
const MARK_WEIGHTS = {
  mcq: 1,
  multi_select: 2,
  short_answer: 2,
  long_answer: 6,
  image_upload: 4,
};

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

function standardPreset(totalMarks) {
  return STANDARD_PRESETS[Number(totalMarks)] || STANDARD_PRESETS[40];
}

function standardGroups(totalMarks) {
  const preset = standardPreset(totalMarks);
  return [
    { key: "mcq", label: "Multiple choice", types: ["mcq"], count: preset.mix.mcq, marks: 1 },
    {
      key: "two-mark",
      label: "Multi-select or short answer",
      types: ["multi_select", "short_answer"],
      count: preset.mix.multi_select + preset.mix.short_answer,
      marks: 2,
    },
    {
      key: "four-mark",
      label: "Long answer or handwritten",
      types: ["long_answer", "image_upload"],
      count: preset.mix.long_answer + preset.mix.image_upload,
      marks: 4,
    },
  ];
}

function groupCount(tally, group) {
  return group.types.reduce((sum, type) => sum + (tally[type] || 0), 0);
}

function allocatePaperMarks(paper, totalMarks, standardPaper = false) {
  if (!paper.length) return [];

  if (standardPaper) {
    const preset = standardPreset(totalMarks);
    return paper.map((q) => ({ ...q, examMarks: preset.marks[q.type] || 0 }));
  }

  const targetUnits = Number(totalMarks) * 2;
  if (!PAPER_TOTALS.includes(Number(totalMarks)) || targetUnits < paper.length) {
    return paper.map((q) => ({ ...q, examMarks: 0 }));
  }

  const weightTotal = paper.reduce((sum, q) => sum + (MARK_WEIGHTS[q.type] || 1), 0);
  const allocations = paper.map((q, index) => {
    const exact = (targetUnits * (MARK_WEIGHTS[q.type] || 1)) / weightTotal;
    return { index, units: Math.max(1, Math.floor(exact)), fraction: exact - Math.floor(exact) };
  });

  let assigned = allocations.reduce((sum, item) => sum + item.units, 0);
  const descending = [...allocations].sort((a, b) => b.fraction - a.fraction || a.index - b.index);
  const ascending = [...allocations].sort((a, b) => a.fraction - b.fraction || b.index - a.index);

  for (let cursor = 0; assigned < targetUnits; cursor += 1, assigned += 1) {
    descending[cursor % descending.length].units += 1;
  }
  for (let cursor = 0; assigned > targetUnits; cursor += 1) {
    const candidate = ascending[cursor % ascending.length];
    if (candidate.units > 1) {
      candidate.units -= 1;
      assigned -= 1;
    }
  }

  return paper.map((q, index) => ({
    ...q,
    examMarks: allocations.find((item) => item.index === index).units / 2,
  }));
}

function marksByType(paper) {
  return paper.reduce((totals, q) => {
    totals[q.type] = (totals[q.type] || 0) + Number(q.examMarks || 0);
    return totals;
  }, {});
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
  if (!PAPER_TOTALS.includes(Number(settings.totalMarks)))
    problems.push("Total marks must be 20, 40, 60, or 100.");
  if (paper.length > Number(settings.totalMarks) * 2)
    problems.push("This paper has too many questions to give each one at least 0.5 marks.");
  const threshold = Number(settings.reviewThreshold);
  if (!Number.isFinite(threshold) || threshold < 0 || threshold > 100)
    problems.push("The review threshold must be between 0 and 100.");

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

// ---------------------------------------------------------------------------
// Question bank
// ---------------------------------------------------------------------------

function QuestionBank({ settings, paper, onAdd, onBulkAdd, onNotice }) {
  const [questionType, setQuestionType] = useState("");
  const [difficulty, setDifficulty] = useState("");
  const [search, setSearch] = useState("");
  // Rows are stored with the subject they were fetched for. Reading them back
  // through that key means a subject change shows nothing stale rather than
  // offering a question from the previous subject — which would then be
  // attached to an exam that does not cover it.
  const [bank, setBank] = useState({ subject: null, items: [], total: 0 });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [hasLoaded, setHasLoaded] = useState(false);
  // Counts for the whole subject, not the current filter. An examiner
  // deciding whether a paper is buildable needs to know what exists, and the
  // filtered count cannot tell them: filtering to long answers and seeing
  // three says nothing about whether there are thirty.
  const [available, setAvailable] = useState(null);
  const [working, setWorking] = useState(null);
  const [translationError, setTranslationError] = useState("");
  const [translationProgress, setTranslationProgress] = useState(null);

  const generateTranslations = async (question) => {
    setWorking(`translate-${question.id}`);
    setTranslationError("");
    try {
      const translated = await api.post(`/questions/${question.id}/translations/generate`);
      setBank((currentBank) => ({ ...currentBank, items: currentBank.items.map((item) => item.id === question.id ? translated : item) }));
    } catch (err) {
      setTranslationError(err.message || "Could not generate translations.");
    } finally {
      setWorking(null);
    }
  };

  const translateAllSaved = async () => {
    setTranslationError("");
    try {
      const all = [];
      for (let offset = 0; ; offset += 100) {
        const page = await api.get(`/questions?limit=100&offset=${offset}`);
        all.push(...(page.items || []));
        if (all.length >= page.total || !(page.items || []).length) break;
      }
      const missing = all.filter((question) => {
        const translations = question.translations || {};
        const optionIds = (question.options || []).map((option) => String(option.id));
        return ["hi", "mr", "kn", "gu"].some((code) =>
          !translations[code]?.prompt || optionIds.some((id) => !translations[code]?.options?.[id])
        );
      });
      if (!missing.length) {
        setTranslationProgress({ done: all.length, total: all.length, message: "All saved questions already have translations." });
        return;
      }
      setTranslationProgress({ done: 0, total: missing.length, message: "Translating saved questions…" });
      let next = 0;
      let done = 0;
      let failures = 0;
      const worker = async () => {
        while (next < missing.length) {
          const question = missing[next++];
          try {
            const translated = await api.post(`/questions/${question.id}/translations/generate`);
            setBank((currentBank) => ({ ...currentBank, items: currentBank.items.map((item) => item.id === translated.id ? translated : item) }));
          } catch {
            failures += 1;
          }
          done += 1;
          setTranslationProgress({ done, total: missing.length, message: failures ? `${failures} failed so far` : "Translating saved questions…" });
        }
      };
      await Promise.all(Array.from({ length: Math.min(3, missing.length) }, worker));
      setTranslationProgress({ done, total: missing.length, message: failures ? `${failures} question(s) failed; retry individually after checking backend translation settings.` : "All saved questions translated." });
    } catch (err) {
      setTranslationError(err.message || "Could not load the saved question bank.");
    }
  };

  const chosen = useMemo(
    () => new Set(paper.filter((q) => q.kind === "bank").map((q) => q.id)),
    [paper]
  );

  const query = useCallback(
    (extra = {}) => {
      const params = new URLSearchParams({ subject: settings.subject.trim(), limit: "100" });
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
    const forSubject = settings.subject.trim();

    api
      .get(`/questions?subject=${encodeURIComponent(forSubject)}&limit=100`)
      .then((data) => {
        if (cancelled) return;
        const tally = {};
        for (const q of data.items || []) {
          tally[q.question_type] = (tally[q.question_type] || 0) + 1;
        }
        setAvailable({ subject: forSubject, tally, total: data.total });
      })
      .catch(() => {
        if (!cancelled) setAvailable(null);
      });

    return () => {
      cancelled = true;
    };
  }, [hasSubject, settings.subject]);

  useEffect(() => {
    if (!hasSubject) return undefined;
    let cancelled = false;
    // 250ms debounce so typing in the search box is one request, not one per
    // keystroke. setLoading moves inside the timer with it: setting it in the
    // effect body would cascade a render on every keystroke to show a spinner
    // for a request that has not been made yet.
    const forSubject = settings.subject.trim();
    const timer = setTimeout(() => {
      if (cancelled) return;
      setLoading(true);
      api
        .get(`/questions?${query()}`)
        .then((data) => {
          if (cancelled) return;
          setBank({ subject: forSubject, items: data.items, total: data.total });
          setError("");
        })
        .catch((err) => {
          if (cancelled) return;
          setError(err.message);
          setBank({ subject: forSubject, items: [], total: 0 });
        })
        .finally(() => {
          if (cancelled) return;
          setLoading(false);
          setHasLoaded(true);
        });
    }, 250);

    return () => {
      cancelled = true;
      clearTimeout(timer);
      // Without this, clearing the subject while a request was in flight left
      // the spinner running with no request behind it and no way back.
      setLoading(false);
    };
  }, [query, hasSubject, settings.subject]);

  /**
   * Draw without replacement from the filtered pool.
   *
   * Deliberately refuses to pick fewer than asked rather than quietly
   * returning a short paper — an examiner who asked for ten and silently got
   * four finds out at publish, or worse, does not.
   */
  const pickRandom = async (n) => {
    setWorking(`pick-${n}`);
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
      setWorking(null);
    }
  };

  /** Top the paper up to the selected total's standard mix. */
  const fillStandard = async () => {
    setWorking("fill");
    try {
      const preset = standardPreset(settings.totalMarks);
      const standardMix = preset.mix;
      const groups = standardGroups(settings.totalMarks);
      const standardSize = Object.values(standardMix).reduce((sum, count) => sum + count, 0);
      const tally = Object.fromEntries(Object.keys(standardMix).map((type) => [type, 0]));
      for (const q of paper) if (q.type in tally) tally[q.type] += 1;

      // Questions outside the selected preset still occupy paper slots, so
      // they must be removed before the automatic fill can produce the exact
      // standard shape.
      const offMix = paper.length - Object.values(tally).reduce((sum, count) => sum + count, 0);
      const overQuota = groups
        .map((group) => Math.max(0, groupCount(tally, group) - group.count))
        .reduce((a, b) => a + b, 0);

      if (offMix + overQuota > 0) {
        const parts = [];
        if (offMix > 0)
          parts.push(`${offMix} question(s) outside the standard mix`);
        if (overQuota > 0) parts.push(`${overQuota} question(s) over a section's shared quota`);
        onNotice({
          tone: STATUS.warning,
          text: `The paper already holds ${parts.join(" and ")}, so topping it up would overshoot ${standardSize}. Remove those first, or clear the paper. Nothing was added.`,
        });
        return;
      }

      const additions = [];
      const shortfalls = [];

      for (const group of groups) {
        const needed = group.count - groupCount(tally, group);
        if (needed <= 0) continue;
        const candidates = [];
        for (const type of group.types) {
          const params = new URLSearchParams({
            subject: settings.subject.trim(),
            question_type: type,
            limit: "100",
          });
          const data = await api.get(`/questions?${params}`);
          candidates.push(...data.items);
        }
        const pool = candidates.filter(
          (q) => !chosen.has(q.id) && !additions.some((a) => a.id === q.id)
        );
        if (pool.length < needed) {
          shortfalls.push(`${group.label}: need ${needed} more, bank has ${pool.length}`);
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
      const resulting = paper.length + additions.length;
      onNotice(
        resulting === standardSize
          ? { tone: STATUS.good, text: `Filled to the standard ${standardSize}-question mix.` }
          : {
              tone: STATUS.warning,
              text: `Added ${additions.length} question(s); the paper is now ${resulting}, not ${standardSize}.`,
            }
      );
    } catch (err) {
      onNotice({ tone: STATUS.critical, text: err.message });
    } finally {
      setWorking(null);
    }
  };

  // Only show rows that belong to the subject currently on the form.
  const current = hasSubject && bank.subject === settings.subject.trim();
  const rows = current ? bank.items : [];
  const matching = current ? bank.total : 0;
  // The API caps this page at 100; saying "127 match" above a list of 100 and
  // pickers that can only see 100 would be a lie about what is reachable.
  const capped = matching > rows.length;

  return (
    <Panel
      title="Question bank"
      subtitle={
        !hasSubject
          ? "Choose a subject in the settings above"
          : capped
            ? `Showing the first ${rows.length} of ${matching} matches in ${settings.subject} — narrow the filters to reach the rest`
            : `${matching} question${matching === 1 ? "" : "s"} match in ${settings.subject}`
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
          className="rounded border px-2 py-1.5 text-xs outline-none focus:border-[#6264A7]"
          style={{ borderColor: COLORS.borderStrong }}
        >
          <option value="">All difficulties</option>
          {DIFFICULTIES.map((d) => (
            <option key={d} value={d} className="capitalize">
              {d}
            </option>
          ))}
        </select>

        <div className="ml-auto flex items-center gap-1.5">
          <Button variant="secondary" disabled={!!working || !rows.length} onClick={() => pickRandom(5)}>
            {working === "pick-5" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Shuffle className="h-3.5 w-3.5" />
            )}
            Pick 5
          </Button>
          <Button variant="secondary" disabled={!!working || !rows.length} onClick={() => pickRandom(10)}>
            {working === "pick-10" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Shuffle className="h-3.5 w-3.5" />
            )}
            Pick 10
          </Button>
          <Button variant="primary" disabled={!!working || !hasSubject} onClick={fillStandard}>
            {working === "fill" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <ListChecks className="h-3.5 w-3.5" />
            )}
            Fill standard {Object.values(standardPreset(settings.totalMarks).mix).reduce((sum, count) => sum + count, 0)}
          </Button>
        </div>
      </div>

      {hasSubject && available?.subject === settings.subject.trim() && (
        <div
          className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b px-3 py-2"
          style={{ borderColor: COLORS.border, backgroundColor: "#FAFAFA" }}
        >
          <span className="text-[10px] font-medium" style={{ color: COLORS.inkMuted }}>
            In this subject:
          </span>
          {QUESTION_TYPES.map(({ key, label, icon: Icon }) => {
            const n = available.tally[key] || 0;
            return (
              <span
                key={key}
                className="flex items-center gap-1 text-[10px] tabular-nums"
                style={{ color: n === 0 ? COLORS.inkFaint : COLORS.inkMuted }}
              >
                <Icon className="h-3 w-3" aria-hidden="true" />
                {label} <strong style={{ color: n === 0 ? COLORS.inkFaint : COLORS.ink }}>{n}</strong>
              </span>
            );
          })}
        </div>
      )}

      {error && (
        <p className="px-4 py-3 text-xs" style={{ color: STATUS.critical.text }}>
          {error}
        </p>
      )}

      {translationError && <p className="border-b px-4 py-2 text-xs text-red-700" role="alert">{translationError}</p>}
      {rows.length > 0 && (
        <p className="border-b px-4 py-2 text-[10px]" style={{ color: COLORS.inkMuted, borderColor: COLORS.border }}>
          Translate all saved questions to prepare Hindi, Marathi, Kannada, and Gujarati versions. OpenAI receives question text and answer options; saved translations remain in the question bank.
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2 border-b px-3 py-2" style={{ borderColor: COLORS.border }}>
        <Button variant="secondary" disabled={!!working || !!translationProgress && translationProgress.done < translationProgress.total} onClick={translateAllSaved}>
          {translationProgress && translationProgress.done < translationProgress.total ? <Loader2 className="h-3 w-3 animate-spin" /> : <Languages className="h-3 w-3" />}
          Translate all saved questions
        </Button>
        {translationProgress && <span className="text-[10px]" role="status">{translationProgress.done}/{translationProgress.total}: {translationProgress.message}</span>}
      </div>
      {loading ? (
        <div className="flex items-center justify-center gap-2 py-12 text-xs" style={{ color: COLORS.inkMuted }}>
          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> Loading the bank…
        </div>
      ) : rows.length === 0 ? (
        <p className="py-12 text-center text-xs" style={{ color: COLORS.inkFaint }}>
          {!hasSubject
            ? "Set the exam's subject to browse its questions."
            : error
              ? "The bank could not be loaded."
              : hasLoaded
                ? "No questions match these filters."
                : "Loading the bank…"}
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
                      {question.max_marks} {question.max_marks === 1 ? "mark" : "marks"}
                    </span>
                  </div>
                  {question.translations && Object.keys(question.translations).length > 0 && (
                    <details className="mt-2 text-[10px]" style={{ color: COLORS.inkMuted }}>
                      <summary className="cursor-pointer">View saved translations ({Object.keys(question.translations).length}/4)</summary>
                      <div className="mt-1 space-y-1.5 rounded bg-[#F8F8FA] p-2">
                        {Object.entries({ hi: "Hindi", mr: "Marathi", kn: "Kannada", gu: "Gujarati" }).map(([code, name]) => (
                          <div key={code}><p><strong>{name}:</strong> {question.translations?.[code]?.prompt || "Not generated"}</p>
                            {(question.options || []).length > 0 && <ul className="ml-4 list-disc">{question.options.map((option) => <li key={option.id}>{question.translations?.[code]?.options?.[String(option.id)] || option.text}</li>)}</ul>}
                          </div>
                        ))}
                      </div>
                    </details>
                  )}
                </div>
                <div className="flex shrink-0 flex-col gap-1.5">
                  <Button variant="secondary" disabled={!!working} onClick={() => generateTranslations(question)} title="Send this question to OpenAI for translation; the saved versions stay in your question bank.">
                    {working === `translate-${question.id}` ? <Loader2 className="h-3 w-3 animate-spin" /> : <Languages className="h-3 w-3" />}
                    {question.translations && Object.keys(question.translations).length === 4 ? "Refresh translations" : "Translate"}
                  </Button>
                  <Button variant={added ? "secondary" : "primary"} onClick={() => onAdd(question, added)}>
                    {added ? <><X className="h-3 w-3" /> Remove</> : <><Plus className="h-3 w-3" /> Add</>}
                  </Button>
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
// The sticky Exam Builder
// ---------------------------------------------------------------------------

/**
 * Quota rows.
 *
 * Standard papers use shared quotas for interchangeable question types.
 */
function QuotaRows({ tally, standardPaper, totalMarks }) {
  const rows = standardPaper
    ? standardGroups(totalMarks).map((group) => ({
        type: group.key,
        label: group.label,
        have: groupCount(tally, group),
        target: group.count,
      }))
    : QUESTION_TYPES.map(({ key, label }) => ({
        type: key,
        label,
        have: tally[key] || 0,
        target: null,
      })).filter((row) => row.have > 0);

  return (
    <ul className="space-y-1.5">
      {rows.map(({ type, label, have, target }) => {
        const met = target !== null && have === target;
        const over = target !== null && have > target;
        const tone = target === null ? null : met ? STATUS.good : over ? STATUS.critical : STATUS.warning;

        return (
          <li key={type}>
            <div className="flex items-baseline justify-between gap-2">
              <span className="text-[11px]" style={{ color: COLORS.inkMuted }}>
                {label}
              </span>
              <span
                className="text-[11px] font-medium tabular-nums"
                style={{ color: tone ? tone.text : COLORS.ink }}
              >
                {have}
                {target !== null && <span style={{ color: COLORS.inkFaint }}> / {target}</span>}
              </span>
            </div>
            {target !== null && (
              <div
                className="mt-1 h-1 w-full overflow-hidden rounded-full"
                style={{ backgroundColor: tone ? tone.bg : "#EEE" }}
              >
                <div
                  className="h-full rounded-full transition-[width] duration-300"
                  style={{
                    width: `${Math.min(100, (have / target) * 100)}%`,
                    backgroundColor: tone ? tone.text : COLORS.accent,
                  }}
                />
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

function MarkSplitRows({ paper, totalMarks, standardPaper }) {
  const split = marksByType(paper);
  const presentTypes = QUESTION_TYPES.filter((type) => split[type.key]);
  const standardRows = standardGroups(totalMarks);

  return (
    <div className="rounded border px-2.5 py-2" style={{ borderColor: COLORS.border, backgroundColor: "#FAFAFA" }}>
      <div className="mb-1.5 flex items-baseline justify-between gap-2">
        <span className="text-[11px] font-medium">
          {standardPaper ? "Standard paper blueprint" : "Automatic grading split"}
        </span>
        <span className="text-[11px] font-semibold tabular-nums" style={{ color: COLORS.accentDark }}>
          {totalMarks} marks
        </span>
      </div>
      {standardPaper ? (
        <ul className="space-y-1.5">
          {standardRows.map(({ key, label, count, marks }) => (
            <li key={key} className="flex items-center justify-between gap-2 text-[10px]">
              <span style={{ color: COLORS.inkMuted }}>{label}</span>
              <span className="font-medium tabular-nums">
                {count} questions × {marks} = {count * marks} marks
              </span>
            </li>
          ))}
        </ul>
      ) : presentTypes.length ? (
        <ul className="space-y-1">
          {presentTypes.map(({ key, label }) => (
            <li key={key} className="flex items-center justify-between gap-2 text-[10px]">
              <span style={{ color: COLORS.inkMuted }}>{label}</span>
              <span className="font-medium tabular-nums">{split[key]} marks</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-[10px]" style={{ color: COLORS.inkFaint }}>Add questions to see the split.</p>
      )}
      <p className="mt-1.5 text-[9px] leading-4" style={{ color: COLORS.inkFaint }}>
        {standardPaper
          ? "The required question count grows with the selected paper total."
          : "Higher-effort question types receive a larger share. Every question is rounded to the nearest 0.5 mark."}
      </p>
    </div>
  );
}

/** The summary an examiner confirms before the paper goes out to students. */
function PublishConfirmation({ settings, paper, tally, onBack, onConfirm, busy }) {
  const totalMarks = paper.reduce((sum, q) => sum + (Number(q.examMarks) || 0), 0);
  const fromBankCount = paper.filter((q) => q.kind === "bank").length;
  const newCount = paper.length - fromBankCount;

  const lines = [
    ["Title", settings.title.trim() || "—"],
    ["Subject", settings.subject.trim() || "—"],
    ["Duration", `${settings.duration} minutes`],
    ["Questions", `${paper.length} · ${totalMarks} marks`],
    ["Sourced", `${fromBankCount} from the bank, ${newCount} newly written`],
    ["Shape", settings.standardPaper ? `Standard ${paper.length} questions` : "Free-form"],
    ["Negative marking", settings.negativeMarking ? `On · ${settings.multiSelectScoring.replace(/_/g, " ")}` : "Off"],
    ["Flag for review above", `${settings.reviewThreshold} suspicion`],
  ];

  return (
    <div className="space-y-3">
      <div
        className="rounded border px-3 py-2.5"
        style={{ borderColor: COLORS.accentBorder, backgroundColor: COLORS.accentSoft }}
      >
        <p className="text-xs font-semibold" style={{ color: COLORS.accentDark }}>
          Publish this exam?
        </p>
        <p className="mt-0.5 text-[11px]" style={{ color: COLORS.accentDark }}>
          It becomes visible to every student straight away. You can withdraw it from the Publish tab
          until someone starts sitting it.
        </p>
      </div>

      <dl className="space-y-1.5">
        {lines.map(([label, value]) => (
          <div key={label} className="flex items-baseline justify-between gap-3">
            <dt className="text-[11px] shrink-0" style={{ color: COLORS.inkMuted }}>
              {label}
            </dt>
            <dd className="text-[11px] text-right font-medium">{value}</dd>
          </div>
        ))}
      </dl>

      <div className="border-t pt-2.5" style={{ borderColor: COLORS.border }}>
        <QuotaRows tally={tally} standardPaper={settings.standardPaper} totalMarks={settings.totalMarks} />
      </div>

      <MarkSplitRows
        paper={paper}
        totalMarks={settings.totalMarks}
        standardPaper={settings.standardPaper}
      />

      <div className="flex gap-2">
        <Button variant="secondary" className="flex-1" onClick={onBack} disabled={busy}>
          Back
        </Button>
        <Button variant="primary" className="flex-1" onClick={onConfirm} disabled={busy}>
          {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
          Publish
        </Button>
      </div>
    </div>
  );
}

/**
 * The right-hand column: quota, the paper itself, the configuration form and
 * the publish action, in that order.
 *
 * Sticky because assembling a paper means scrolling a long bank on the left
 * while watching the count on the right. A tracker that scrolls away is a
 * tracker you stop consulting, and the whole point of the quota is that it is
 * visible while you pick.
 */
function ExamBuilderPanel({
  settings,
  setSettings,
  paper,
  subjects,
  onRemove,
  onClear,
  onSelectDraft,
  busy,
  confirming,
  setConfirming,
  onSave,
}) {
  const set = (changes) => setSettings((s) => ({ ...s, ...changes }));

  const tally = useMemo(() => {
    const counts = { mcq: 0, multi_select: 0, short_answer: 0, long_answer: 0, image_upload: 0 };
    for (const q of paper) if (q.type in counts) counts[q.type] += 1;
    return counts;
  }, [paper]);

  const gradedPaper = useMemo(
    () => allocatePaperMarks(paper, settings.totalMarks, settings.standardPaper),
    [paper, settings.totalMarks, settings.standardPaper]
  );
  const totalMarks = gradedPaper.reduce((sum, q) => sum + (Number(q.examMarks) || 0), 0);

  // Keep the button aligned with the server's shared group quotas.
  const standardMix = standardPreset(settings.totalMarks).mix;
  const groups = standardGroups(settings.totalMarks);
  const standardSize = Object.values(standardMix).reduce((sum, count) => sum + count, 0);
  const incorrectGroups = groups.filter((group) => groupCount(tally, group) !== group.count);
  const marksAllocatable = paper.length <= Number(settings.totalMarks) * 2;
  const complete = marksAllocatable && (settings.standardPaper
    ? paper.length === standardSize && incorrectGroups.length === 0
    : paper.length >= MINIMUM_SIZE);

  const sizeTone = complete
    ? STATUS.good
    : paper.length > standardSize && settings.standardPaper
      ? STATUS.critical
      : STATUS.warning;

  return (
    <div className="lg:sticky lg:top-[76px]">
      <Panel
        title="Exam builder"
        subtitle={`${paper.length} selected · ${totalMarks} marks`}
        action={
          paper.length > 0 && !confirming ? (
            <Button variant="ghost" onClick={onClear}>
              Clear
            </Button>
          ) : null
        }
        bodyClass="p-0"
      >
        {/* ---- quota ---- */}
        <div className="border-b p-3.5" style={{ borderColor: COLORS.border }}>
          <div className="mb-1.5 flex items-baseline justify-between">
            <span className="text-[11px]" style={{ color: COLORS.inkMuted }}>
              {settings.standardPaper ? "Standard paper" : "Paper length"}
            </span>
            <span className="text-lg font-semibold tabular-nums" style={{ color: sizeTone.text }}>
              {paper.length}
              <span className="text-xs font-normal" style={{ color: COLORS.inkFaint }}>
                {" "}
                / {settings.standardPaper ? standardSize : MINIMUM_SIZE}
              </span>
            </span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full" style={{ backgroundColor: sizeTone.bg }}>
            <div
              className="h-full rounded-full transition-[width] duration-300"
              style={{
                width: `${Math.min(100, (paper.length / (settings.standardPaper ? standardSize : MINIMUM_SIZE)) * 100)}%`,
                backgroundColor: sizeTone.text,
              }}
            />
          </div>

          <div className="mt-3">
            <QuotaRows tally={tally} standardPaper={settings.standardPaper} totalMarks={settings.totalMarks} />
          </div>

          {!complete && (
            <p className="mt-2.5 text-[10px]" style={{ color: COLORS.inkMuted }}>
              {!marksAllocatable
                ? `A ${settings.totalMarks}-mark paper can contain at most ${Number(settings.totalMarks) * 2} questions because each question carries at least 0.5 marks.`
                : !settings.standardPaper
                ? `At least ${MINIMUM_SIZE} questions are needed to publish.`
                : paper.length !== standardSize
                  ? `A ${settings.totalMarks}-mark standard paper is exactly ${standardSize} questions — you have ${paper.length}.`
                  : "Meet the three shared quotas shown in the blueprint."}
            </p>
          )}

          {settings.standardPaper && (
            <p className="mt-1 text-[10px]" style={{ color: COLORS.inkFaint }}>
              The per-type numbers above are required for a standard paper.
            </p>
          )}
        </div>

        {confirming && !complete ? (
          <div className="p-3.5">
            <div
              className="rounded border px-3 py-2.5 text-[11px]"
              style={{ borderColor: STATUS.warning.border, backgroundColor: STATUS.warning.bg, color: STATUS.warning.text }}
            >
              The paper changed and no longer meets the rules for publishing, so this summary is out
              of date.
            </div>
            <Button variant="secondary" className="mt-2.5 w-full" onClick={() => setConfirming(false)}>
              Back to the builder
            </Button>
          </div>
        ) : confirming ? (
          <div className="p-3.5">
            <PublishConfirmation
              settings={settings}
              paper={gradedPaper}
              tally={tally}
              busy={!!busy}
              onBack={() => setConfirming(false)}
              onConfirm={() => onSave({ publish: true })}
            />
          </div>
        ) : (
          <>
            {/* ---- the selected questions ---- */}
            <div className="border-b" style={{ borderColor: COLORS.border }}>
              {paper.length === 0 ? (
                <p className="px-4 py-8 text-center text-xs" style={{ color: COLORS.inkFaint }}>
                  Add questions from the bank on the left, or write new ones.
                </p>
              ) : (
                <ul className="max-h-[280px] overflow-y-auto">
                  {gradedPaper.map((q, index) => {
                    const key = q.kind === "bank" ? `b${q.id}` : `d${q.localId}`;
                    const Icon = typeMeta(q.type).icon;
                    return (
                      <li
                        key={key}
                        className="flex items-start gap-2 border-b px-3 py-2 last:border-b-0"
                        style={{ borderColor: COLORS.border }}
                      >
                        <span
                          className="mt-0.5 w-4 shrink-0 text-[10px] tabular-nums"
                          style={{ color: COLORS.inkFaint }}
                        >
                          {index + 1}
                        </span>
                        <button
                          onClick={() => q.kind === "draft" && onSelectDraft(q)}
                          className="min-w-0 flex-1 text-left"
                          disabled={q.kind === "bank"}
                        >
                          <span className="flex items-center gap-1.5">
                            <Icon className="h-3 w-3 shrink-0" style={{ color: COLORS.inkMuted }} aria-hidden="true" />
                            <span className="text-[9px]" style={{ color: q.kind === "draft" ? COLORS.accent : COLORS.inkFaint }}>
                              {q.kind === "draft" ? "new" : "bank"}
                            </span>
                            <span className="ml-auto text-[10px] tabular-nums" style={{ color: COLORS.inkFaint }}>
                              {q.examMarks}m
                            </span>
                          </span>
                          <span className="mt-0.5 line-clamp-2 block text-[11px]">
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
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>

            {/* ---- configuration ---- */}
            <div className="space-y-3 p-3.5">
              <div>
                <label className="mb-1 block text-[11px] font-medium" htmlFor="e-title">
                  Title
                </label>
                <input
                  id="e-title"
                  value={settings.title}
                  onChange={(e) => set({ title: e.target.value })}
                  placeholder="Data Structures — Mid-term"
                  className="w-full rounded border px-2 py-1.5 text-xs outline-none focus:border-[#6264A7]"
                  style={{ borderColor: COLORS.borderStrong }}
                />
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="mb-1 block text-[11px] font-medium" htmlFor="e-subject">
                    Subject
                  </label>
                  {/* A closed dropdown of the subjects the bank actually
                      holds. An exam covers one subject and its questions come
                      from that subject's bank, so a free-text subject could
                      only ever produce an exam with nothing to put in it. */}
                  <select
                    id="e-subject"
                    value={settings.subject}
                    onChange={(e) => set({ subject: e.target.value })}
                    className="w-full rounded border px-2 py-1.5 text-xs outline-none focus:border-[#6264A7]"
                    style={{ borderColor: COLORS.borderStrong }}
                  >
                    <option value="">
                      {subjects.length ? "Choose a subject…" : "No subjects in the bank"}
                    </option>
                    {subjects.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-medium" htmlFor="e-duration">
                    Duration (min)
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
              </div>

              <div>
                <label className="mb-1 block text-[11px] font-medium" htmlFor="e-total-marks">
                  Total marks
                </label>
                <select
                  id="e-total-marks"
                  value={settings.totalMarks}
                  onChange={(e) => set({ totalMarks: Number(e.target.value) })}
                  className="w-full rounded border px-2 py-1.5 text-xs outline-none focus:border-[#6264A7]"
                  style={{ borderColor: COLORS.borderStrong }}
                >
                  {PAPER_TOTALS.map((total) => (
                    <option key={total} value={total}>{total} marks</option>
                  ))}
                </select>
              </div>

              <MarkSplitRows
                paper={gradedPaper}
                totalMarks={settings.totalMarks}
                standardPaper={settings.standardPaper}
              />

              <label
                className="flex cursor-pointer items-start gap-2 rounded border px-2.5 py-2"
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
                  <span className="block text-[11px] font-medium">Standard paper</span>
                  <span className="block text-[10px]" style={{ color: COLORS.inkMuted }}>
                    {standardSize} questions across all five types for the selected total.
                  </span>
                </span>
              </label>

              <label
                className="flex cursor-pointer items-start gap-2 rounded border px-2.5 py-2"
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
                  <span className="block text-[11px] font-medium">Negative marking</span>
                  <span className="block text-[10px]" style={{ color: COLORS.inkMuted }}>
                    Wrong options lose their penalty. Unattempted questions never do.
                  </span>
                </span>
              </label>

              {settings.negativeMarking && (
                <div>
                  <label className="mb-1 block text-[11px] font-medium" htmlFor="e-multi">
                    Multi-select scoring
                  </label>
                  <select
                    id="e-multi"
                    value={settings.multiSelectScoring}
                    onChange={(e) => set({ multiSelectScoring: e.target.value })}
                    className="w-full rounded border px-2 py-1.5 text-xs outline-none focus:border-[#6264A7]"
                    style={{ borderColor: COLORS.borderStrong }}
                  >
                    <option value="all_or_nothing">All or nothing</option>
                    <option value="partial_credit">Partial credit</option>
                  </select>
                </div>
              )}

              <div>
                <label className="mb-1 block text-[11px] font-medium" htmlFor="e-threshold">
                  Flag for review above
                  <span className="ml-1 font-normal" style={{ color: COLORS.inkFaint }}>
                    standard is 40
                  </span>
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

              <div className="flex gap-2 pt-1">
                <Button
                  variant="secondary"
                  className="flex-1"
                  onClick={() => onSave({ publish: false })}
                  disabled={!!busy || paper.length === 0}
                >
                  {busy === "saving" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null} Save draft
                </Button>
                <Button
                  variant="primary"
                  className="flex-1"
                  onClick={() => setConfirming(true)}
                  disabled={!!busy || !complete}
                  title={
                    complete
                      ? undefined
                      : settings.standardPaper && paper.length === standardSize
                        ? "A standard paper needs the three shared quotas shown above."
                        : `The paper is ${paper.length} of ${settings.standardPaper ? standardSize : MINIMUM_SIZE} questions.`
                  }
                >
                  <CheckCircle2 className="h-3.5 w-3.5" /> Publish
                </Button>
              </div>
            </div>
          </>
        )}
      </Panel>
    </div>
  );
}

// ---------------------------------------------------------------------------

/**
 * Rendered inside the examiner dashboard as its "Create exam" tab, so writing
 * a paper is part of the portal rather than a screen the portal hands you off
 * to. `embedded` is the default for that reason.
 */
export default function ExamCreationWorkspace({ onCreated, onCancel }) {
  const [mode, setMode] = useState("bank");
  const [settings, setSettings] = useState({
    title: "",
    subject: "",
    duration: 60,
    totalMarks: 40,
    reviewThreshold: 40,
    standardPaper: true,
    negativeMarking: false,
    multiSelectScoring: "all_or_nothing",
  });
  const [paper, setPaper] = useState([]);
  const [activeDraftId, setActiveDraftId] = useState(null);
  const [subjects, setSubjects] = useState([]);
  const [busy, setBusy] = useState(null);
  const [confirming, setConfirming] = useState(false);
  const [notice, setNotice] = useState(null);
  const [importingDocument, setImportingDocument] = useState(false);
  const [documentError, setDocumentError] = useState("");

  /**
   * What a previous save attempt already wrote to the server.
   *
   * Creating a paper is four calls and any of them can fail. Without this, a
   * failure on question seventeen meant the next attempt re-POSTed the first
   * sixteen, littering the bank with duplicates every time — and a 409 from
   * publish left the exam behind as a draft while the retry created a second
   * one. Both are remembered so a retry resumes instead of starting over.
   *
   * A ref, not state: nothing renders it, and it must survive the re-render
   * that setNotice triggers between attempts.
   */
  const written = useRef({ questionIds: new Map(), examId: null });

  useEffect(() => {
    let cancelled = false;
    // /questions/subjects rather than collecting them from a page of
    // questions: the page caps at 100 and the bank is larger, so the old
    // approach silently reported two of the four subjects and an examiner
    // could not select the other two at all.
    api
      .get("/questions/subjects")
      .then((data) => {
        if (!cancelled) setSubjects(data || []);
      })
      .catch(() => {
        // Leaves the dropdown empty rather than wrong; the panel says so.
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
    setMode("write");
  };

  const importDocument = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setDocumentError("");
    const data = new FormData();
    data.append("file", file);
    setImportingDocument(true);
    try {
      const result = await api.post("/questions/import-document", data);
      const drafts = (result.questions || []).map((question) => {
        const type = question.question_type || "short_answer";
        const draft = blankDraft(type, settings.subject);
        return {
          ...draft,
          prompt: question.prompt,
          marks: question.max_marks,
          options: (question.options || []).map((option) => ({ text: option.text, correct: false })),
        };
      });
      setPaper((current) => [...current, ...drafts]);
      if (drafts.length) {
        setActiveDraftId(drafts[0].localId);
        setMode("write");
        setNotice({ tone: STATUS.warning, text: `Imported ${drafts.length} question draft(s). Review marks, type, options, and correct answers before saving.` });
      }
    } catch (err) {
      setDocumentError(err.message || "Could not import this document.");
    } finally {
      setImportingDocument(false);
    }
  };

  const removeItem = (item) =>
    setPaper((current) =>
      current.filter((q) =>
        item.kind === "bank"
          ? !(q.kind === "bank" && q.id === item.id)
          : !(q.kind === "draft" && q.localId === item.localId)
      )
    );

  const patchDraft = (changes) =>
    setPaper((current) =>
      current.map((q) => (q.kind === "draft" && q.localId === activeDraftId ? { ...q, ...changes } : q))
    );

  const save = async ({ publish }) => {
    const problems = validate(settings, paper);
    if (paper.length === 0) problems.push("Add at least one question.");
    if (problems.length) {
      setConfirming(false);
      setNotice({ tone: STATUS.critical, text: problems[0], all: problems });
      return;
    }

    setBusy(publish ? "publishing" : "saving");
    setNotice(null);

    try {
      const gradedPaper = allocatePaperMarks(paper, settings.totalMarks, settings.standardPaper);
      // Only drafts are created. Bank questions attach by the id they already
      // have — re-posting them would duplicate the bank row. Drafts a previous
      // attempt already created are reused for the same reason.
      const ids = [];
      for (const [index, item] of paper.entries()) {
        if (item.kind === "bank") {
          ids.push(item.id);
          continue;
        }
        const alreadyWritten = written.current.questionIds.get(item.localId);
        if (alreadyWritten !== undefined) {
          ids.push(alreadyWritten);
          continue;
        }
        try {
          const created = await api.post("/questions", toQuestionPayload(item, settings.subject.trim()));
          written.current.questionIds.set(item.localId, created.id);
          ids.push(created.id);
        } catch (error) {
          throw new Error(`Question ${index + 1} was rejected: ${error.message}`);
        }
      }

      const examPayload = {
        title: settings.title.trim(),
        subject: settings.subject.trim(),
        duration_minutes: Number(settings.duration),
        total_marks: Number(settings.totalMarks),
        standard_paper: settings.standardPaper,
        negative_marking_enabled: settings.negativeMarking,
        multi_select_scoring: settings.multiSelectScoring,
        review_suspicion_threshold: Number(settings.reviewThreshold),
      };

      let exam;
      if (written.current.examId !== null) {
        // A previous attempt got this far. Update it rather than creating a
        // second exam with the same questions.
        exam = await api.put(`/exams/${written.current.examId}`, examPayload);
      } else {
        exam = await api.post("/exams", examPayload);
        written.current.examId = exam.id;
      }

      await api.put(`/exams/${exam.id}/questions`, {
        questions: ids.map((question_id, order_index) => ({
          question_id,
          order_index,
          marks_override: gradedPaper[order_index].examMarks,
        })),
      });

      if (publish) await api.post(`/exams/${exam.id}/publish`);

      setConfirming(false);
      setNotice({
        tone: STATUS.good,
        text: publish
          ? `"${exam.title}" is published and visible to students.`
          : `"${exam.title}" saved as a draft with ${ids.length} question${ids.length === 1 ? "" : "s"}. Keep editing — saving again updates the same draft.`,
      });

      if (publish) {
        // Finished work. Reset the bench and forget what was written, so the
        // next paper starts clean rather than resuming into this exam.
        written.current = { questionIds: new Map(), examId: null };
        setPaper([]);
        setActiveDraftId(null);
        setSettings((current) => ({ ...current, title: "" }));
      }
      // A draft is a checkpoint, not a finish. The paper stays on screen and
      // written.current keeps the exam id, so the next save updates the same
      // draft rather than creating a second one — there is no screen for
      // reopening a draft, so clearing here would strand the work.
      onCreated?.(exam);
    } catch (error) {
      setConfirming(false);
      // written.current is deliberately kept: the next attempt resumes from
      // whatever this one managed to create.
      setNotice({
        tone: STATUS.critical,
        text:
          written.current.examId !== null
            ? `${error.message} The exam exists as a draft — trying again will update it rather than create a second one.`
            : error.message,
      });
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-3">
      {notice && (
        <div
          className="flex items-start gap-2 rounded-lg border px-3 py-2 text-xs"
          style={{ borderColor: notice.tone.border, backgroundColor: notice.tone.bg, color: notice.tone.text }}
          role="status"
        >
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
      )}

      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,380px)]">
        {/* ---- left: where questions come from ---- */}
        <div className="space-y-3">
          <div className="flex items-center gap-1">
            {[
              { key: "bank", label: "Question bank", icon: Library },
              { key: "write", label: "Write a question", icon: Plus },
              { key: "upload", label: "Document upload", icon: FileUp },
            ].map(({ key, label, icon: Icon }) => (
              <button
                key={key}
                onClick={() => setMode(key)}
                className="flex items-center gap-1.5 rounded border px-2.5 py-1.5 text-[11px] font-medium transition-colors"
                style={{
                  borderColor: mode === key ? COLORS.accent : COLORS.borderStrong,
                  backgroundColor: mode === key ? COLORS.accentSoft : "#FFFFFF",
                  color: mode === key ? COLORS.accentDark : COLORS.inkMuted,
                }}
              >
                <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                {label}
              </button>
            ))}
            {onCancel && (
              <Button variant="ghost" className="ml-auto" onClick={onCancel}>
                Discard
              </Button>
            )}
          </div>

          {mode === "bank" && (
            // aria-hidden + pointer-events while confirming: the summary on the
            // right describes the paper as it stands, and letting the bank keep
            // changing it behind the confirmation is how a summary goes stale.
            <div
              className={confirming ? "pointer-events-none opacity-50" : undefined}
              aria-hidden={confirming || undefined}
            >
              <QuestionBank
                settings={settings}
                paper={paper}
                onAdd={addBank}
                onBulkAdd={bulkAdd}
                onNotice={setNotice}
              />
            </div>
          )}

          {mode === "write" && (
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

          {mode === "upload" && (
            <Panel title="Document upload">
              <div className="rounded-lg border-2 border-dashed px-4 py-8 text-center" style={{ borderColor: COLORS.borderStrong, backgroundColor: "#FAFAFA" }}>
                <FileUp className="mx-auto h-7 w-7" style={{ color: COLORS.inkFaint }} aria-hidden="true" />
                <p className="mt-2 text-xs font-medium">Import questions from a document</p>
                <p className="mx-auto mt-1 max-w-md text-[11px]" style={{ color: COLORS.inkMuted }}>
                  Supports text-based PDF, DOCX, or TXT files up to 12 MB. Number questions as “1.” or “Q1.” and put answer choices on separate lines (A), B), etc.). Scanned PDFs need OCR first. Imported questions are drafts; review them and select correct answers before saving.
                </p>
                <label className="mt-4 inline-flex cursor-pointer items-center gap-2 rounded-md bg-[#6264A7] px-3 py-2 text-xs font-medium text-white">
                  {importingDocument ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FileUp className="h-3.5 w-3.5" />}
                  {importingDocument ? "Reading document…" : "Choose question document"}
                  <input className="sr-only" type="file" accept=".pdf,.docx,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain" disabled={importingDocument} onChange={importDocument} />
                </label>
                {documentError && <p className="mt-3 text-xs text-red-700" role="alert">{documentError}</p>}
              </div>
            </Panel>
          )}
        </div>

        {/* ---- right: the sticky builder ---- */}
        <ExamBuilderPanel
          settings={settings}
          setSettings={setSettings}
          paper={paper}
          subjects={subjects}
          onRemove={removeItem}
          onClear={() => {
            setPaper([]);
            setActiveDraftId(null);
          }}
          onSelectDraft={(q) => {
            setActiveDraftId(q.localId);
            setMode("write");
          }}
          busy={busy}
          confirming={confirming}
          setConfirming={setConfirming}
          onSave={save}
        />
      </div>
    </div>
  );
}
