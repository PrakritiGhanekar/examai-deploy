"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Search,
  Shuffle,
  Plus,
  X,
  Loader2,
  AlertCircle,
  CheckCircle2,
  ListChecks,
  Send,
  FileText,
} from "lucide-react";

// Mirrors STANDARD_TYPE_MIX in the backend's schemas.py. The backend is the
// authority — it refuses to publish a standard paper that does not match — so
// this copy exists only to show progress while the paper is being assembled.
const STANDARD_MIX = { mcq: 12, short_answer: 5, long_answer: 3 };
const STANDARD_SIZE = 20;

const SUBJECTS = ["Python", "Java", "Computer Networks", "DBMS"];
const TYPE_LABELS = {
  mcq: "MCQ",
  multi_select: "Multi-select",
  short_answer: "Short answer",
  long_answer: "Long answer",
  image_upload: "Image upload",
};
const DIFFICULTIES = ["easy", "medium", "hard"];

function typeBadge(type) {
  if (type === "mcq") return "bg-[#E1E3FA] text-[#3B3EA8] border-[#C7C8E4]";
  if (type === "short_answer") return "bg-[#D9F1EE] text-[#0F6B60] border-[#B4E0DA]";
  if (type === "long_answer") return "bg-[#FBE7C6] text-[#8A5A00] border-[#F1D19B]";
  return "bg-[#F0F0F0] text-[#424242] border-[#E1E1E1]";
}

function difficultyBadge(difficulty) {
  if (difficulty === "easy") return "bg-[#DBF3E0] text-[#0E7A3C] border-[#B6E3C1]";
  if (difficulty === "hard") return "bg-[#FDE7E9] text-[#A80000] border-[#F1BBC0]";
  return "bg-[#FFF4CE] text-[#835900] border-[#FCE49B]";
}

async function api(path, options) {
  const res = await fetch(`/api/backend${path}`, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((d) => d.msg || JSON.stringify(d)).join(" ")
      : data.detail;
    throw new Error(detail || `Request failed (${res.status}).`);
  }
  return data;
}

export default function ExamBuilder() {
  const [subject, setSubject] = useState(SUBJECTS[0]);
  const [questionType, setQuestionType] = useState("");
  const [difficulty, setDifficulty] = useState("");
  const [search, setSearch] = useState("");

  const [bank, setBank] = useState([]);
  const [bankTotal, setBankTotal] = useState(0);
  const [isLoadingBank, setIsLoadingBank] = useState(false);
  const [bankError, setBankError] = useState("");

  const [selected, setSelected] = useState([]);
  const [title, setTitle] = useState("");
  const [duration, setDuration] = useState(60);
  const [standardPaper, setStandardPaper] = useState(true);

  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [saveNotice, setSaveNotice] = useState("");

  const [exams, setExams] = useState([]);

  const loadBank = useCallback(async () => {
    setIsLoadingBank(true);
    setBankError("");
    try {
      const params = new URLSearchParams({ subject, limit: "100" });
      if (questionType) params.set("question_type", questionType);
      if (difficulty) params.set("difficulty", difficulty);
      if (search.trim()) params.set("search", search.trim());
      const data = await api(`/questions?${params}`);
      setBank(data.items);
      setBankTotal(data.total);
    } catch (err) {
      setBankError(err.message);
      setBank([]);
    } finally {
      setIsLoadingBank(false);
    }
  }, [subject, questionType, difficulty, search]);

  const loadExams = useCallback(async () => {
    try {
      const data = await api("/exams?limit=10");
      setExams(data.items);
    } catch {
      // The exam list is context, not the task; a failure here is not worth
      // blocking the builder over.
    }
  }, []);

  useEffect(() => {
    const timer = setTimeout(loadBank, 250); // debounce the search box
    return () => clearTimeout(timer);
  }, [loadBank]);

  useEffect(() => {
    loadExams();
  }, [loadExams]);

  // Changing subject invalidates the paper: an exam covers one subject.
  useEffect(() => {
    setSelected((current) => current.filter((q) => q.subject === subject));
  }, [subject]);

  const counts = useMemo(() => {
    const tally = { mcq: 0, short_answer: 0, long_answer: 0, other: 0 };
    for (const question of selected) {
      if (question.question_type in tally) tally[question.question_type] += 1;
      else tally.other += 1;
    }
    return tally;
  }, [selected]);

  const selectedIds = useMemo(() => new Set(selected.map((q) => q.id)), [selected]);

  function toggle(question) {
    setSaveError("");
    setSaveNotice("");
    setSelected((current) =>
      current.some((q) => q.id === question.id)
        ? current.filter((q) => q.id !== question.id)
        : [...current, question]
    );
  }

  function shuffle(items) {
    const copy = [...items];
    for (let i = copy.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [copy[i], copy[j]] = [copy[j], copy[i]];
    }
    return copy;
  }

  /** Pick N at random from this subject, honouring the filters on screen. */
  async function pickRandom(n) {
    setSaveError("");
    setSaveNotice("");
    try {
      const params = new URLSearchParams({ subject, limit: "100" });
      if (questionType) params.set("question_type", questionType);
      if (difficulty) params.set("difficulty", difficulty);
      const data = await api(`/questions?${params}`);
      const pool = data.items.filter((q) => !selectedIds.has(q.id));
      if (pool.length < n) {
        setSaveError(
          `Only ${pool.length} unselected question(s) match these filters, ${n} were asked for. ` +
            `Widen the filters or add questions to the bank — nothing is picked rather than picking fewer.`
        );
        return;
      }
      setSelected((current) => [...current, ...shuffle(pool).slice(0, n)]);
    } catch (err) {
      setSaveError(err.message);
    }
  }

  /** Fill the paper to the standard 12 / 5 / 3 mix, from this subject. */
  async function fillStandard() {
    setSaveError("");
    setSaveNotice("");
    try {
      const additions = [];
      const shortfalls = [];

      for (const [type, target] of Object.entries(STANDARD_MIX)) {
        const needed = target - counts[type];
        if (needed <= 0) continue;

        const params = new URLSearchParams({ subject, question_type: type, limit: "100" });
        const data = await api(`/questions?${params}`);
        const pool = data.items.filter(
          (q) => !selectedIds.has(q.id) && !additions.some((a) => a.id === q.id)
        );
        if (pool.length < needed) {
          shortfalls.push(`${TYPE_LABELS[type]}: need ${needed} more, bank has ${pool.length}`);
          continue;
        }
        additions.push(...shuffle(pool).slice(0, needed));
      }

      if (shortfalls.length) {
        setSaveError(
          `${subject} cannot fill a standard paper — ${shortfalls.join("; ")}. ` +
            `The paper is left as it was rather than being part-filled.`
        );
        return;
      }
      setSelected((current) => [...current, ...additions]);
    } catch (err) {
      setSaveError(err.message);
    }
  }

  async function createAndPublish() {
    setSaveError("");
    setSaveNotice("");

    if (!title.trim()) {
      setSaveError("Give the exam a title.");
      return;
    }
    if (selected.length === 0) {
      setSaveError("Add at least one question.");
      return;
    }

    setIsSaving(true);
    try {
      const exam = await api("/exams", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: title.trim(),
          subject,
          duration_minutes: Number(duration),
          standard_paper: standardPaper,
        }),
      });

      await api(`/exams/${exam.id}/questions`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          questions: selected.map((q, index) => ({ question_id: q.id, order_index: index })),
        }),
      });

      // Publishing is what makes the exam visible to students; the backend
      // re-checks the 20-question shape here and refuses rather than trimming.
      await api(`/exams/${exam.id}/publish`, { method: "POST" });

      setSaveNotice(`"${exam.title}" is published and visible to students.`);
      setSelected([]);
      setTitle("");
      await loadExams();
    } catch (err) {
      setSaveError(err.message);
    } finally {
      setIsSaving(false);
    }
  }

  const meetsStandard =
    selected.length === STANDARD_SIZE &&
    counts.mcq > 0 &&
    counts.short_answer > 0 &&
    counts.long_answer > 0;

  return (
    <div className="grid grid-cols-1 xl:grid-cols-5 gap-4">
      {/* ---------------- Question bank ---------------- */}
      <section className="xl:col-span-3 rounded-lg border border-[#E1E1E1] bg-white flex flex-col">
        <div className="px-4 py-3 border-b border-[#E1E1E1]">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-medium flex items-center gap-2">
              <ListChecks className="h-4 w-4 text-[#6264A7]" />
              Question bank
            </h3>
            <span className="text-[11px] text-[#616161]">{bankTotal} matching</span>
          </div>

          <div className="flex flex-wrap gap-2">
            <select
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              className="text-xs rounded-md border border-[#E1E1E1] bg-white px-2 py-1.5 outline-none focus:border-[#6264A7]"
            >
              {SUBJECTS.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>

            <select
              value={questionType}
              onChange={(e) => setQuestionType(e.target.value)}
              className="text-xs rounded-md border border-[#E1E1E1] bg-white px-2 py-1.5 outline-none focus:border-[#6264A7]"
            >
              <option value="">All types</option>
              {Object.entries(TYPE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>

            <select
              value={difficulty}
              onChange={(e) => setDifficulty(e.target.value)}
              className="text-xs rounded-md border border-[#E1E1E1] bg-white px-2 py-1.5 outline-none focus:border-[#6264A7]"
            >
              <option value="">All difficulties</option>
              {DIFFICULTIES.map((d) => (
                <option key={d} value={d}>{d}</option>
              ))}
            </select>

            <div className="relative flex-1 min-w-[140px]">
              <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[#A6A6A6]" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search prompts…"
                className="w-full text-xs rounded-md border border-[#E1E1E1] bg-white pl-8 pr-2 py-1.5 outline-none focus:border-[#6264A7]"
              />
            </div>
          </div>

          <div className="flex flex-wrap gap-2 mt-3">
            <button
              onClick={() => pickRandom(5)}
              className="flex items-center gap-1.5 text-[11px] rounded-md border border-[#E1E1E1] bg-white hover:bg-gray-50 px-2.5 py-1.5 transition"
            >
              <Shuffle className="h-3.5 w-3.5" /> Pick 5 at random
            </button>
            <button
              onClick={() => pickRandom(10)}
              className="flex items-center gap-1.5 text-[11px] rounded-md border border-[#E1E1E1] bg-white hover:bg-gray-50 px-2.5 py-1.5 transition"
            >
              <Shuffle className="h-3.5 w-3.5" /> Pick 10 at random
            </button>
            <button
              onClick={fillStandard}
              className="flex items-center gap-1.5 text-[11px] rounded-md border border-[#6264A7] bg-[#6264A7]/10 text-[#4F52A0] hover:bg-[#6264A7]/15 px-2.5 py-1.5 transition"
            >
              <Shuffle className="h-3.5 w-3.5" /> Fill a standard 20 (12 / 5 / 3)
            </button>
          </div>
        </div>

        <div className="max-h-[520px] overflow-y-auto divide-y divide-[#E1E1E1]">
          {isLoadingBank ? (
            <div className="flex items-center justify-center gap-2 text-xs text-[#616161] py-10">
              <Loader2 className="h-4 w-4 animate-spin" /> Loading questions…
            </div>
          ) : bankError ? (
            <div className="flex items-center gap-2 text-xs text-red-700 px-4 py-6">
              <AlertCircle className="h-4 w-4" /> {bankError}
            </div>
          ) : bank.length === 0 ? (
            <p className="text-xs text-[#616161] px-4 py-10 text-center">
              No questions match. Seed the bank with{" "}
              <code className="font-mono">python -m app.seed_questions</code>.
            </p>
          ) : (
            bank.map((question) => {
              const isSelected = selectedIds.has(question.id);
              return (
                <div key={question.id} className="flex items-start gap-3 px-4 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="text-sm leading-snug">{question.prompt}</p>
                    <div className="flex flex-wrap items-center gap-1.5 mt-1.5">
                      <span className={`text-[10px] px-1.5 py-0.5 rounded border ${typeBadge(question.question_type)}`}>
                        {TYPE_LABELS[question.question_type] || question.question_type}
                      </span>
                      <span className={`text-[10px] px-1.5 py-0.5 rounded border ${difficultyBadge(question.difficulty)}`}>
                        {question.difficulty}
                      </span>
                      <span className="text-[10px] text-[#616161]">{question.max_marks} marks</span>
                      {question.topic && (
                        <span className="text-[10px] text-[#616161]">· {question.topic}</span>
                      )}
                    </div>
                  </div>
                  <button
                    onClick={() => toggle(question)}
                    className={`shrink-0 flex items-center gap-1 text-[11px] font-medium rounded-md px-2.5 py-1.5 border transition ${
                      isSelected
                        ? "border-[#6264A7] bg-[#6264A7] text-white"
                        : "border-[#E1E1E1] bg-white hover:bg-gray-50"
                    }`}
                  >
                    {isSelected ? <X className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />}
                    {isSelected ? "Remove" : "Add"}
                  </button>
                </div>
              );
            })
          )}
        </div>
      </section>

      {/* ---------------- The paper being built ---------------- */}
      <section className="xl:col-span-2 space-y-4">
        <div className="rounded-lg border border-[#E1E1E1] bg-white">
          <div className="px-4 py-3 border-b border-[#E1E1E1]">
            <h3 className="text-sm font-medium flex items-center gap-2">
              <FileText className="h-4 w-4 text-[#6264A7]" />
              New exam
            </h3>
          </div>

          <div className="p-4 space-y-3">
            <div>
              <label className="block text-xs font-medium text-[#616161] mb-1.5">Title</label>
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder={`${subject} — Mid Term`}
                className="w-full text-sm rounded-md border border-[#E1E1E1] bg-white px-3 py-2 outline-none focus:border-[#6264A7]"
              />
            </div>

            <div className="flex gap-3">
              <div className="flex-1">
                <label className="block text-xs font-medium text-[#616161] mb-1.5">Subject</label>
                <input
                  value={subject}
                  readOnly
                  className="w-full text-sm rounded-md border border-[#E1E1E1] bg-[#F5F5F5] text-[#616161] px-3 py-2"
                />
              </div>
              <div className="w-28">
                <label className="block text-xs font-medium text-[#616161] mb-1.5">Minutes</label>
                <input
                  type="number"
                  min={1}
                  value={duration}
                  onChange={(e) => setDuration(e.target.value)}
                  className="w-full text-sm rounded-md border border-[#E1E1E1] bg-white px-3 py-2 outline-none focus:border-[#6264A7]"
                />
              </div>
            </div>

            <label className="flex items-start gap-2 text-xs text-[#616161] cursor-pointer select-none">
              <input
                type="checkbox"
                checked={standardPaper}
                onChange={(e) => setStandardPaper(e.target.checked)}
                className="mt-0.5 rounded border-[#E1E1E1] text-[#6264A7] focus:ring-[#6264A7]/30"
              />
              <span>
                Standard paper — exactly {STANDARD_SIZE} questions mixing all three types. The
                server refuses to publish a paper that does not match, rather than trimming it.
              </span>
            </label>
          </div>
        </div>

        <div className="rounded-lg border border-[#E1E1E1] bg-white">
          <div className="flex items-center justify-between px-4 py-3 border-b border-[#E1E1E1]">
            <h3 className="text-sm font-medium">Selected questions</h3>
            <span
              className={`text-[11px] font-medium px-2 py-0.5 rounded border ${
                !standardPaper
                  ? "bg-[#F0F0F0] text-[#424242] border-[#E1E1E1]"
                  : meetsStandard
                  ? "bg-[#DBF3E0] text-[#0E7A3C] border-[#B6E3C1]"
                  : "bg-[#FFF4CE] text-[#835900] border-[#FCE49B]"
              }`}
            >
              {selected.length}
              {standardPaper ? ` / ${STANDARD_SIZE}` : ""}
            </span>
          </div>

          <div className="px-4 py-2.5 border-b border-[#E1E1E1] flex flex-wrap gap-3 text-[11px] text-[#616161]">
            {Object.entries(STANDARD_MIX).map(([type, target]) => (
              <span key={type}>
                {TYPE_LABELS[type]}:{" "}
                <span className={counts[type] === target ? "text-[#0E7A3C] font-medium" : "text-[#242424]"}>
                  {counts[type]}
                </span>
                {standardPaper ? ` / ${target}` : ""}
              </span>
            ))}
            {counts.other > 0 && <span>Other: {counts.other}</span>}
          </div>

          <div className="max-h-[260px] overflow-y-auto divide-y divide-[#E1E1E1]">
            {selected.length === 0 ? (
              <p className="text-xs text-[#616161] px-4 py-8 text-center">
                Nothing selected yet. Add questions from the bank, or use a random pick.
              </p>
            ) : (
              selected.map((question, index) => (
                <div key={question.id} className="flex items-start gap-2 px-4 py-2.5">
                  <span className="text-[11px] text-[#A6A6A6] w-5 shrink-0 pt-0.5">{index + 1}.</span>
                  <div className="min-w-0 flex-1">
                    <p className="text-xs leading-snug truncate">{question.prompt}</p>
                    <span className={`inline-block mt-1 text-[10px] px-1.5 py-0.5 rounded border ${typeBadge(question.question_type)}`}>
                      {TYPE_LABELS[question.question_type] || question.question_type}
                    </span>
                  </div>
                  <button
                    onClick={() => toggle(question)}
                    className="shrink-0 text-[#616161] hover:text-red-600 transition"
                    title="Remove"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>

          <div className="p-4 border-t border-[#E1E1E1] space-y-3">
            {saveError && (
              <div className="flex items-start gap-2 rounded-md bg-red-50 border border-red-200 text-red-700 text-xs px-3 py-2">
                <AlertCircle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                <span>{saveError}</span>
              </div>
            )}
            {saveNotice && (
              <div className="flex items-start gap-2 rounded-md bg-green-50 border border-green-200 text-green-800 text-xs px-3 py-2">
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                <span>{saveNotice}</span>
              </div>
            )}

            <button
              onClick={createAndPublish}
              disabled={isSaving}
              className="w-full flex items-center justify-center gap-2 rounded-md bg-[#6264A7] hover:bg-[#4F52A0] disabled:opacity-60 disabled:cursor-not-allowed text-white text-sm font-medium py-2.5 transition"
            >
              {isSaving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
              {isSaving ? "Publishing…" : "Create and publish"}
            </button>
          </div>
        </div>

        <div className="rounded-lg border border-[#E1E1E1] bg-white">
          <div className="px-4 py-3 border-b border-[#E1E1E1]">
            <h3 className="text-sm font-medium">Recent exams</h3>
          </div>
          <div className="divide-y divide-[#E1E1E1]">
            {exams.length === 0 ? (
              <p className="text-xs text-[#616161] px-4 py-6 text-center">No exams yet.</p>
            ) : (
              exams.map((exam) => (
                <div key={exam.id} className="flex items-center gap-3 px-4 py-2.5">
                  <div className="min-w-0 flex-1">
                    <p className="text-xs truncate">{exam.title}</p>
                    <p className="text-[10px] text-[#616161]">
                      {exam.subject} · {exam.duration_minutes} min
                      {exam.standard_paper ? " · standard" : ""}
                    </p>
                  </div>
                  <span
                    className={`text-[10px] px-1.5 py-0.5 rounded border ${
                      exam.is_published
                        ? "bg-[#DBF3E0] text-[#0E7A3C] border-[#B6E3C1]"
                        : "bg-[#F0F0F0] text-[#616161] border-[#E1E1E1]"
                    }`}
                  >
                    {exam.is_published ? "Published" : "Draft"}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
