"use client";

import { useState } from "react";
import { ChevronLeft, Loader2, Sparkles, MessageSquare, ShieldAlert } from "lucide-react";
import { api, useApiData } from "../../lib/api";
import { COLORS, STATUS, suspicionBand } from "../../lib/theme";
import { Badge, Button, Panel } from "../ui/primitives";

function AnswerGrader({ answer, number, onSaved }) {
  const [score, setScore] = useState(
    answer.final_score === null || answer.final_score === undefined ? "" : String(answer.final_score)
  );
  const [comment, setComment] = useState(answer.examiner_comment ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const numericScore = score === "" ? null : Number(score);
  const overMax = numericScore !== null && numericScore > answer.max_marks;
  const negative = numericScore !== null && numericScore < 0;
  const isAllowedFraction = numericScore !== null && (numericScore % 0.5 === 0);
  const invalid = overMax || negative || !isAllowedFraction;
  
  const savedScore = answer.final_score === null || answer.final_score === undefined
    ? ""
    : String(answer.final_score);
  const isDirty = String(score) !== savedScore || comment !== (answer.examiner_comment ?? "");

  const handleSave = async () => {
    if (invalid || numericScore === null) return;
    setSaving(true);
    setError(null);
    try {
      await api.put(`/grading/answers/${answer.answer_id}`, {
        final_score: numericScore,
        examiner_comment: comment || null,
      });
      onSaved();
    } catch (saveError) {
      setError(saveError.message || "Failed to save the mark.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="border-b p-5 last:border-b-0" style={{ borderColor: COLORS.border }}>
      <div className="flex justify-between items-start mb-4">
        <div>
          <h4 className="text-sm font-semibold" style={{ color: COLORS.ink }}>Question {number}</h4>
          <p className="text-sm mt-1">{answer.prompt}</p>
        </div>
        <span className="text-xs tabular-nums bg-gray-100 rounded px-2 py-1 text-gray-600 font-medium">
          {answer.max_marks} marks
        </span>
      </div>

      <div className="mb-4">
        <h4 className="text-[11px] uppercase tracking-wide font-semibold mb-1.5" style={{ color: COLORS.inkMuted }}>Candidate&apos;s Answer</h4>
        {answer.text_answer ? (
           <div className="rounded border px-3 py-2.5 text-sm" style={{ borderColor: COLORS.border, backgroundColor: "#FAFAFA" }}>
             {answer.text_answer}
           </div>
        ) : answer.image_answer_url ? (
           <div>
             <img src={answer.image_answer_url} alt="Handwritten answer" className="max-h-64 rounded border object-contain mb-2" />
             <a href={answer.image_answer_url} target="_blank" rel="noopener noreferrer" className="text-xs text-blue-600 hover:underline">Open full resolution</a>
           </div>
        ) : (
           <p className="text-sm italic" style={{ color: COLORS.inkFaint }}>Not attempted.</p>
        )}
      </div>

      <div className="mb-4">
        <h4 className="text-[11px] uppercase tracking-wide font-semibold mb-1.5" style={{ color: COLORS.inkMuted }}>Model Answer</h4>
        <div className="rounded border px-3 py-2.5 text-sm" style={{ borderColor: COLORS.accentBorder, backgroundColor: COLORS.accentSoft }}>
          {answer.model_answer}
        </div>
      </div>

      {answer.ai_score !== null && answer.ai_score !== undefined && (
        <div className="mb-4 flex items-center justify-between border rounded p-3" style={{ borderColor: COLORS.border, backgroundColor: "#FAFAFA" }}>
          <div>
            <span className="text-[11px] font-semibold uppercase flex items-center gap-1 mb-1" style={{ color: COLORS.inkMuted }}>
              <Sparkles className="w-3.5 h-3.5" /> AI Suggestion
            </span>
            <span className="text-lg font-semibold">{answer.ai_score}</span> <span className="text-xs text-gray-500">/ {answer.max_marks}</span>
          </div>
          <Button variant="secondary" onClick={() => setScore(String(answer.ai_score))}>Use AI Score</Button>
        </div>
      )}

      <div className="border-t pt-4 mt-2 flex flex-wrap gap-4 items-end" style={{ borderColor: COLORS.border }}>
        <div>
          <label className="block text-xs font-semibold mb-1">Final Score</label>
          <div className="flex items-center gap-2">
            <input 
              type="number" step="0.5" min="0" max={answer.max_marks}
              value={score} onChange={(e) => setScore(e.target.value)}
              className="w-20 border rounded px-2 py-1.5 tabular-nums text-sm focus:outline-none focus:border-blue-500"
              style={{ borderColor: invalid ? STATUS.critical.border : COLORS.borderStrong }}
            />
            <span className="text-xs text-gray-500">/ {answer.max_marks}</span>
          </div>
        </div>
        <div className="flex-1 min-w-[200px]">
          <label className="block text-xs font-semibold mb-1 flex items-center gap-1">
            <MessageSquare className="w-3 h-3" /> Examiner Comment <span className="text-gray-400 font-normal">(optional)</span>
          </label>
          <input 
            value={comment} onChange={(e) => setComment(e.target.value)}
            placeholder="Feedback for the student..."
            className="w-full border rounded px-3 py-1.5 text-sm focus:outline-none focus:border-blue-500"
            style={{ borderColor: COLORS.borderStrong }}
          />
        </div>
        <div>
           <Button variant="primary" disabled={invalid || numericScore === null || saving || !isDirty} onClick={handleSave}>
             {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : "Save Mark"}
           </Button>
        </div>
      </div>
      
      {invalid && (
         <div className="mt-2 text-xs text-red-600">
           Marks must be between 0 and {answer.max_marks}, and must be multiples of 0.5.
         </div>
      )}
      {error && <div className="mt-2 text-xs text-red-600">{error}</div>}
      
      {answer.grading_status === "human_reviewed" && !isDirty && (
        <div className="mt-2 text-xs text-green-700 bg-green-50 p-2 rounded border border-green-200">
          Mark saved successfully.
        </div>
      )}
    </section>
  );
}

export default function SessionGradingView({ sessionId, onBack, fallback = null }) {
  const { data, loading, error, reload } = useApiData(
    `/grading/sessions/${sessionId}/answers`,
    { fallback }
  );

  if (loading && !data) {
    return (
      <div className="flex h-64 items-center justify-center">
        <Loader2 className="w-6 h-6 animate-spin text-gray-400" />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="p-8 text-center text-red-600">
        Failed to load exam attempt.
        <br/><Button className="mt-4" onClick={onBack}>Go Back</Button>
      </div>
    );
  }

  const { student_name, exam_title, suspicion_score, proctor_events, answers } = data;
  const band = suspicionBand(suspicion_score);

  return (
    <div className="max-w-4xl mx-auto py-6 px-4">
      <button onClick={onBack} className="flex items-center gap-1 text-sm text-gray-500 hover:text-gray-900 mb-6 transition-colors">
        <ChevronLeft className="w-4 h-4" /> Back to Queue
      </button>

      <div className="flex items-start justify-between mb-8">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-900">{student_name}</h1>
          <p className="text-gray-500 mt-1">{exam_title}</p>
        </div>
        <Badge tone={band} className="text-sm px-3 py-1">
          {band.label} (Score: {suspicion_score})
        </Badge>
      </div>

      {proctor_events && proctor_events.length > 0 && (
        <div className="mb-8 border rounded-lg p-4 bg-red-50 border-red-200 text-red-900">
          <div className="flex items-center gap-2 mb-3 font-semibold">
            <ShieldAlert className="w-5 h-5 text-red-600" />
            Proctoring Violations Detected
          </div>
          <ul className="space-y-2">
            {proctor_events.map(ev => (
              <li key={ev.id} className="text-sm bg-white bg-opacity-60 px-3 py-2 rounded">
                <span className="font-medium">{ev.event_type.replace(/_/g, " ").toUpperCase()}</span>
                {ev.detail && <span className="ml-2 text-gray-700">— {ev.detail}</span>}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div>
        <div className="mb-3 flex items-baseline justify-between gap-3">
          <h3 className="font-semibold text-lg">Complete answer paper</h3>
          <span className="text-xs" style={{ color: COLORS.inkMuted }}>
            {answers.length} questions · marks accept whole numbers or 0.5 only
          </span>
        </div>
        <Panel bodyClass="p-0">
          {answers.map((answer, index) => (
            <AnswerGrader
              key={answer.answer_id}
              answer={answer}
              number={index + 1}
              onSaved={reload}
            />
          ))}
        </Panel>
      </div>
    </div>
  );
}
