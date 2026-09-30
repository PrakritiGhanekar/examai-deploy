"use client";

import { useCallback, useEffect, useState } from "react";
import { Languages, Loader2, RefreshCw } from "lucide-react";
import { api } from "../../lib/api";
import { LANGUAGES, useI18n } from "../../lib/i18n";

const EXTRA_LANGUAGES = LANGUAGES.filter((item) => item.code !== "en");

function missingTranslations(question) {
  const saved = question.translations || {};
  const optionIds = (question.options || []).map((option) => String(option.id));
  return EXTRA_LANGUAGES.some(({ code }) =>
    !saved[code]?.prompt || optionIds.some((id) => !saved[code]?.options?.[id])
  );
}

export default function QuestionTranslationManager() {
  const { language } = useI18n();
  const [questions, setQuestions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [progress, setProgress] = useState(null);
  const [refreshing, setRefreshing] = useState(false);

  const loadQuestions = useCallback(async () => {
    setRefreshing(true);
    setError("");
    try {
      const all = [];
      for (let offset = 0; ; offset += 100) {
        const page = await api.get(`/questions?limit=100&offset=${offset}`);
        all.push(...(page.items || []));
        if (all.length >= page.total || !(page.items || []).length) break;
      }
      setQuestions(all);
    } catch (err) {
      setError(err.message || "Could not load saved questions.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { loadQuestions(); }, [loadQuestions]);

  const readyInLanguage = questions.filter((question) =>
    language === "en" || Boolean(question.translations?.[language]?.prompt)
  ).length;

  const translateAll = useCallback(async () => {
    const pending = questions.filter(missingTranslations);
    if (!pending.length) {
      setProgress({ done: 0, total: 0, failures: 0, complete: true });
      return;
    }
    setProgress({ done: 0, total: pending.length, failures: 0, complete: false });
    let next = 0;
    let done = 0;
    let failures = 0;
    const worker = async () => {
      while (next < pending.length) {
        const question = pending[next++];
        try {
          const translated = await api.post(`/questions/${question.id}/translations/generate`);
          setQuestions((current) => current.map((item) => item.id === translated.id ? translated : item));
        } catch {
          failures += 1;
        }
        done += 1;
        setProgress({ done, total: pending.length, failures, complete: false });
      }
    };
    await Promise.all(Array.from({ length: Math.min(3, pending.length) }, worker));
    setProgress({ done, total: pending.length, failures, complete: true });
  }, [questions]);

  const selected = LANGUAGES.find((item) => item.code === language) || LANGUAGES[0];

  return (
    <section className="space-y-4">
      <div className="flex flex-col justify-between gap-3 rounded-xl border border-[#E1E1E1] bg-white p-4 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-lg font-semibold">Question translations</h2>
          <p className="mt-1 text-xs text-[#616161]">Create and review saved Hindi, Marathi, Kannada, and Gujarati question versions for students.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button onClick={loadQuestions} disabled={refreshing} className="inline-flex min-h-10 items-center gap-2 rounded-md border border-[#E1E1E1] bg-white px-3 text-xs hover:bg-gray-50 disabled:opacity-50">
            {refreshing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />} Refresh bank
          </button>
          <button onClick={translateAll} disabled={loading || refreshing || Boolean(progress && !progress.complete) || questions.length === 0} className="inline-flex min-h-10 items-center gap-2 rounded-md bg-[#6264A7] px-3 text-xs font-medium text-white hover:bg-[#50528F] disabled:opacity-50">
            {progress && !progress.complete ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Languages className="h-3.5 w-3.5" />}
            {progress && !progress.complete ? `Translating ${progress.done}/${progress.total}…` : "Translate all saved questions"}
          </button>
        </div>
      </div>

      {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800">{error}</p>}
      {progress?.complete && <p role="status" className={`rounded-lg border p-3 text-xs ${progress.failures ? "border-amber-200 bg-amber-50 text-amber-900" : "border-emerald-200 bg-emerald-50 text-emerald-800"}`}>
        {progress.total === 0 ? "All saved questions already have all four translations." : progress.failures ? `Finished ${progress.done} questions; ${progress.failures} failed. Check the API key/quota, then retry.` : `Finished: all ${progress.done} saved questions now have translations.`}
      </p>}

      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#E1E1E1] bg-white px-4 py-3 text-xs">
        <p>Preview language: <strong>{selected.native}</strong> · {readyInLanguage} of {questions.length} questions translated</p>
        <p className="text-[#616161]">The language selector in the dashboard header changes this preview.</p>
      </div>

      <div className="overflow-hidden rounded-xl border border-[#E1E1E1] bg-white">
        {loading ? <div className="flex items-center justify-center gap-2 py-12 text-xs text-[#616161]"><Loader2 className="h-4 w-4 animate-spin" />Loading saved question bank…</div>
          : !questions.length ? <p className="py-12 text-center text-xs text-[#616161]">No saved questions were found.</p>
            : <ul className="max-h-[65vh] divide-y divide-[#E1E1E1] overflow-y-auto">
              {questions.map((question) => {
                const translation = question.translations?.[language];
                const isReady = language === "en" || Boolean(translation?.prompt);
                return <li key={question.id} className="px-4 py-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-[#616161]">
                    <span>#{question.id} · {question.subject} · {question.question_type.replaceAll("_", " ")}</span>
                    <span className={isReady ? "text-emerald-700" : "text-amber-700"}>{isReady ? (language === "en" ? "Original English" : `${selected.name} translation saved`) : `${selected.name} translation missing`}</span>
                  </div>
                  <p className="mt-2 whitespace-pre-wrap text-sm" lang={selected.locale}>{language === "en" ? question.prompt : translation?.prompt || question.prompt}</p>
                  {(question.options || []).length > 0 && <ol className="mt-2 space-y-1 pl-5 text-xs" type="A" lang={selected.locale}>
                    {question.options.map((option) => <li key={option.id}>{language === "en" ? option.text : translation?.options?.[String(option.id)] || option.text}</li>)}
                  </ol>}
                </li>;
              })}
            </ul>}
      </div>
      <p className="text-[11px] text-[#616161]">Untranslated entries are shown in English until their saved translation is generated. Translation sends question wording and answer choices to the configured translation service.</p>
    </section>
  );
}
