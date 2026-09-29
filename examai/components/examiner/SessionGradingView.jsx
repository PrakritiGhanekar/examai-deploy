"use client";

import { useRef, useState } from "react";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  ChevronLeft,
  Circle,
  Loader2,
  MessageSquare,
  PenLine,
  RotateCw,
  Save,
  ShieldAlert,
  Sparkles,
  Undo2,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { api, uploadAssetUrl, useApiData } from "../../lib/api";
import { COLORS, STATUS, suspicionBand } from "../../lib/theme";
import { Badge, Button, Panel } from "../ui/primitives";

function RubricChecklist({ answer }) {
  const concepts = answer.key_concepts || [];
  if (!concepts.length) return null;
  const matched = new Set(answer.ai_concept_breakdown?.matched || []);
  const missed = new Set(answer.ai_concept_breakdown?.missed || []);

  return (
    <div className="mb-4 rounded border p-3" style={{ borderColor: COLORS.border, backgroundColor: "#FAFAFA" }}>
      <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wide" style={{ color: COLORS.inkMuted }}>
        Rubric criteria
      </h4>
      <ul className="space-y-1.5">
        {concepts.map((concept) => {
          const isMatched = matched.has(concept);
          const isMissed = missed.has(concept);
          const Icon = isMatched ? Check : isMissed ? X : Circle;
          const color = isMatched ? STATUS.good.text : isMissed ? STATUS.critical.text : COLORS.inkFaint;
          return (
            <li key={concept} className="flex items-start gap-2 text-xs">
              <Icon className="mt-0.5 h-3.5 w-3.5 shrink-0" style={{ color }} aria-hidden="true" />
              <span>{concept}</span>
              <span className="ml-auto shrink-0 text-[10px]" style={{ color }}>
                {isMatched ? "AI matched" : isMissed ? "AI missed" : "Check manually"}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function ImageAnnotator({ answer }) {
  const [zoom, setZoom] = useState(100);
  const [rotation, setRotation] = useState(0);
  const [drawing, setDrawing] = useState(false);
  const [strokeStyle, setStrokeStyle] = useState({ color: "#C50F1F", width: 3 });
  const [placingNote, setPlacingNote] = useState(false);
  const [noteText, setNoteText] = useState("");
  const [strokes, setStrokes] = useState(answer.image_annotations || []);
  const [notes, setNotes] = useState(answer.image_annotation_notes || []);
  const [currentStroke, setCurrentStroke] = useState([]);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState(null);
  const overlayRef = useRef(null);

  const pointFromEvent = (event) => {
    const rect = overlayRef.current?.getBoundingClientRect();
    if (!rect?.width || !rect?.height) return null;
    return {
      x: Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width)),
      y: Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height)),
    };
  };

  const startStroke = (event) => {
    if (rotation !== 0) return;
    const point = pointFromEvent(event);
    if (!point) return;
    if (placingNote && noteText.trim()) {
      if (notes.length < 50) {
        setNotes((items) => [...items, { ...point, text: noteText.trim(), color: "#C50F1F" }]);
      }
      setNoteText("");
      setPlacingNote(false);
      return;
    }
    if (!drawing) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    setCurrentStroke([point]);
  };
  const extendStroke = (event) => {
    if (!drawing || !currentStroke.length || rotation !== 0) return;
    const point = pointFromEvent(event);
    if (point) setCurrentStroke((points) => points.length >= 2000 ? points : [...points, point]);
  };
  const finishStroke = () => {
    if (currentStroke.length >= 2) {
      setStrokes((items) => items.length >= 100
        ? items
        : [...items, { points: currentStroke, ...strokeStyle }]);
    }
    setCurrentStroke([]);
  };

  const saveAnnotations = async () => {
    setSaving(true);
    setNotice(null);
    try {
      await api.put(`/grading/answers/${answer.answer_id}/annotations`, { strokes, notes });
      setNotice({ good: true, text: "Annotations saved." });
    } catch (saveError) {
      setNotice({ good: false, text: saveError.message || "Annotations could not be saved." });
    } finally {
      setSaving(false);
    }
  };

  const visibleStrokes = currentStroke.length
    ? [...strokes, { points: currentStroke, ...strokeStyle }]
    : strokes;

  return (
    <div className="rounded border" style={{ borderColor: COLORS.border }}>
      <div className="flex flex-wrap items-center gap-2 border-b p-2" style={{ borderColor: COLORS.border }}>
        <Button variant="secondary" onClick={() => setZoom((value) => Math.max(50, value - 25))} disabled={zoom <= 50}>
          <ZoomOut className="h-3.5 w-3.5" />
        </Button>
        <span className="min-w-12 text-center text-[11px] tabular-nums">{zoom}%</span>
        <Button variant="secondary" onClick={() => setZoom((value) => Math.min(200, value + 25))} disabled={zoom >= 200}>
          <ZoomIn className="h-3.5 w-3.5" />
        </Button>
        <Button variant="secondary" onClick={() => { setRotation((value) => (value + 90) % 360); setDrawing(false); }}>
          <RotateCw className="h-3.5 w-3.5" /> Rotate
        </Button>
        <Button
          variant={drawing && strokeStyle.width === 3 ? "primary" : "secondary"}
          onClick={() => { setStrokeStyle({ color: "#C50F1F", width: 3 }); setDrawing(true); setPlacingNote(false); }}
          disabled={rotation !== 0}
        >
          <PenLine className="h-3.5 w-3.5" /> Red pen
        </Button>
        <Button
          variant={drawing && strokeStyle.width === 12 ? "primary" : "secondary"}
          onClick={() => { setStrokeStyle({ color: "#FFB900", width: 12 }); setDrawing(true); setPlacingNote(false); }}
          disabled={rotation !== 0}
        >
          <PenLine className="h-3.5 w-3.5" /> Highlighter
        </Button>
        <input
          value={noteText}
          onChange={(event) => setNoteText(event.target.value)}
          maxLength={300}
          placeholder="Comment on the image"
          className="min-w-44 flex-1 rounded border px-2.5 py-1.5 text-xs outline-none focus:border-blue-500"
          style={{ borderColor: COLORS.borderStrong }}
          disabled={rotation !== 0}
        />
        <Button
          variant={placingNote ? "primary" : "secondary"}
          onClick={() => { setPlacingNote((value) => !value); setDrawing(false); }}
          disabled={rotation !== 0 || !noteText.trim() || notes.length >= 50}
        >
          <MessageSquare className="h-3.5 w-3.5" /> {placingNote ? "Click image" : "Place comment"}
        </Button>
        <Button variant="secondary" onClick={() => setStrokes((items) => items.slice(0, -1))} disabled={!strokes.length}>
          <Undo2 className="h-3.5 w-3.5" /> Undo line
        </Button>
        <Button variant="secondary" onClick={() => setNotes((items) => items.slice(0, -1))} disabled={!notes.length}>
          Undo comment
        </Button>
        <Button variant="secondary" onClick={() => { setStrokes([]); setNotes([]); }} disabled={!strokes.length && !notes.length}>Clear</Button>
        <Button variant="primary" className="ml-auto" onClick={saveAnnotations} disabled={saving}>
          {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
          Save annotations
        </Button>
      </div>
      {rotation !== 0 && (
        <p className="border-b px-3 py-2 text-[11px]" style={{ borderColor: STATUS.warning.border, backgroundColor: STATUS.warning.bg, color: STATUS.warning.text }}>
          Rotation is for inspection. Return to 0° before drawing or placing comments.
        </p>
      )}
      <div className="max-h-[520px] overflow-auto bg-[#ECECEC] p-4">
        <div
          className="relative origin-center"
          style={{ width: `${zoom}%`, transform: `rotate(${rotation}deg)`, transition: "transform 150ms ease" }}
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={uploadAssetUrl(answer.image_answer_url)} alt="Handwritten answer" className="block h-auto w-full bg-white" />
          <svg
            ref={overlayRef}
            viewBox="0 0 1000 1000"
            preserveAspectRatio="none"
            className={`absolute inset-0 h-full w-full ${(drawing || placingNote) && rotation === 0 ? "cursor-crosshair" : "pointer-events-none"}`}
            onPointerDown={startStroke}
            onPointerMove={extendStroke}
            onPointerUp={finishStroke}
            onPointerCancel={finishStroke}
            style={{ touchAction: "none" }}
          >
            {visibleStrokes.map((stroke, index) => (
              <polyline
                key={index}
                points={stroke.points.map((point) => `${point.x * 1000},${point.y * 1000}`).join(" ")}
                fill="none"
                stroke={stroke.color}
                strokeWidth={stroke.width * 3}
                strokeOpacity={stroke.color === "#FFB900" ? 0.45 : 1}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            ))}
          </svg>
          <div className="pointer-events-none absolute inset-0" aria-label="Image comments">
            {notes.map((note, index) => (
              <div
                key={`${note.x}-${note.y}-${index}`}
                className="absolute max-w-48 rounded border bg-white/95 px-2 py-1 text-[10px] leading-tight shadow"
                style={{
                  left: `${note.x * 100}%`,
                  top: `${note.y * 100}%`,
                  borderColor: note.color,
                  color: COLORS.ink,
                  transform: `translate(${note.x > 0.72 ? "-100%" : "0"}, -50%)`,
                }}
              >
                <strong style={{ color: note.color }}>{index + 1}.</strong> {note.text}
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="flex items-center justify-between gap-3 border-t px-3 py-2" style={{ borderColor: COLORS.border }}>
        <a href={uploadAssetUrl(answer.image_answer_url)} target="_blank" rel="noopener noreferrer" className="text-xs text-blue-600 hover:underline">
          Open original image
        </a>
        {notice && <span className={`text-[11px] ${notice.good ? "text-green-700" : "text-red-600"}`}>{notice.text}</span>}
      </div>
    </div>
  );
}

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
        <div className="flex flex-wrap items-center justify-end gap-2">
          {answer.requires_manual_review && (
            <Badge tone={{ ...STATUS.warning, key: "warning" }}>Manual review required</Badge>
          )}
          <span className="text-xs tabular-nums bg-gray-100 rounded px-2 py-1 text-gray-600 font-medium">
            {answer.max_marks} marks
          </span>
        </div>
      </div>

      <div className="mb-4">
        <h4 className="text-[11px] uppercase tracking-wide font-semibold mb-1.5" style={{ color: COLORS.inkMuted }}>Candidate&apos;s Answer</h4>
        {answer.text_answer ? (
           <>
           <div className="rounded border px-3 py-2.5 text-sm" style={{ borderColor: COLORS.border, backgroundColor: "#FAFAFA" }}>
             {answer.text_answer}
           </div>
           {answer.answer_language && answer.answer_language !== "en" && (
             <p className="mt-1 text-[11px] text-slate-500">Student answered in {({ hi: "Hindi", mr: "Marathi", kn: "Kannada", gu: "Gujarati" })[answer.answer_language] || answer.answer_language}.</p>
           )}
           </>
        ) : answer.image_answer_url ? (
           <ImageAnnotator answer={answer} />
        ) : (
           <p className="text-sm italic" style={{ color: COLORS.inkFaint }}>Not attempted.</p>
        )}
      </div>

      <RubricChecklist answer={answer} />

      <div className="mb-4">
        <h4 className="text-[11px] uppercase tracking-wide font-semibold mb-1.5" style={{ color: COLORS.inkMuted }}>Model Answer</h4>
        <div className="rounded border px-3 py-2.5 text-sm" style={{ borderColor: COLORS.accentBorder, backgroundColor: COLORS.accentSoft }}>
          {answer.model_answer}
        </div>
      </div>

      {answer.ai_score !== null && answer.ai_score !== undefined && (
        <div className="mb-4 border rounded p-3" style={{ borderColor: COLORS.border, backgroundColor: "#FAFAFA" }}>
          <div className="flex items-center justify-between gap-3">
            <div>
            <span className="text-[11px] font-semibold uppercase flex items-center gap-1 mb-1" style={{ color: COLORS.inkMuted }}>
              <Sparkles className="w-3.5 h-3.5" /> AI Suggestion
            </span>
              <span className="text-lg font-semibold">{answer.ai_score}</span> <span className="text-xs text-gray-500">/ {answer.max_marks}</span>
              {answer.ai_confidence !== null && answer.ai_confidence !== undefined && (
                <span className="ml-2 text-[11px] text-gray-500">{Math.round(answer.ai_confidence * 100)}% confidence</span>
              )}
            </div>
            <Button variant="secondary" onClick={() => setScore(String(answer.ai_score))}>Use AI Score</Button>
          </div>
          {answer.ai_feedback && <p className="mt-2 text-xs leading-relaxed text-gray-600">{answer.ai_feedback}</p>}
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
  const [bulkSaving, setBulkSaving] = useState(false);
  const [bulkNotice, setBulkNotice] = useState(null);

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
  const pendingAnswers = answers.filter((answer) => ["pending", "ai_suggested"].includes(answer.grading_status));
  const settledAnswers = answers.length - pendingAnswers.length;
  const earnedMarks = answers.reduce((total, answer) => total + Number(answer.final_score || 0), 0);
  const maximumMarks = answers.reduce((total, answer) => total + Number(answer.max_marks || 0), 0);
  const bulkEligible = answers.filter((answer) => (
    answer.grading_status === "ai_suggested"
    && answer.ai_score !== null
    && answer.ai_score !== undefined
    && Number(answer.ai_confidence || 0) >= 0.55
    && Number(answer.ai_score) % 0.5 === 0
    && !answer.requires_manual_review
  ));

  const acceptHighConfidence = async () => {
    if (!bulkEligible.length) return;
    setBulkSaving(true);
    setBulkNotice(null);
    try {
      const result = await api.post("/grading/bulk-accept", {
        answer_ids: bulkEligible.map((answer) => answer.answer_id),
        min_confidence: 0.55,
      });
      const skipped = (result.skipped_low_confidence?.length || 0) + (result.skipped_manual_review?.length || 0);
      setBulkNotice({
        good: true,
        text: `${result.accepted} AI suggestion${result.accepted === 1 ? "" : "s"} accepted${skipped ? `; ${skipped} left for manual review` : ""}.`,
      });
      reload();
    } catch (bulkError) {
      setBulkNotice({ good: false, text: bulkError.message || "Bulk acceptance failed." });
    } finally {
      setBulkSaving(false);
    }
  };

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

      <div className="sticky top-0 z-10 mb-6 grid gap-3 rounded-lg border bg-white p-4 shadow-sm sm:grid-cols-4" style={{ borderColor: COLORS.border }}>
        <div>
          <p className="text-[10px] uppercase tracking-wide text-gray-500">Review progress</p>
          <p className="mt-1 text-lg font-semibold tabular-nums">{settledAnswers} / {answers.length}</p>
        </div>
        <div>
          <p className="text-[10px] uppercase tracking-wide text-gray-500">Still ungraded</p>
          <p className={`mt-1 text-lg font-semibold tabular-nums ${pendingAnswers.length ? "text-amber-700" : "text-green-700"}`}>{pendingAnswers.length}</p>
        </div>
        <div>
          <p className="text-[10px] uppercase tracking-wide text-gray-500">Current total</p>
          <p className="mt-1 text-lg font-semibold tabular-nums">{earnedMarks} / {maximumMarks}</p>
        </div>
        <div className="flex flex-col items-end justify-center gap-1">
          <Button variant="primary" onClick={acceptHighConfidence} disabled={!bulkEligible.length || bulkSaving}>
            {bulkSaving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
            Accept {bulkEligible.length} safe AI suggestion{bulkEligible.length === 1 ? "" : "s"}
          </Button>
          <p className="text-right text-[10px] text-gray-500">Handwritten, uncertain, and flagged work is excluded.</p>
        </div>
        {bulkNotice && (
          <div className={`sm:col-span-4 flex items-center gap-2 rounded px-3 py-2 text-xs ${bulkNotice.good ? "bg-green-50 text-green-700" : "bg-red-50 text-red-700"}`}>
            {bulkNotice.good ? <CheckCircle2 className="h-3.5 w-3.5" /> : <AlertCircle className="h-3.5 w-3.5" />}
            {bulkNotice.text}
          </div>
        )}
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
