"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";

import ExaminerWorkspace from "../../../components/examiner/ExaminerWorkspace";
import {
  DEMO_EXAMINER,
  EXAMINER_OVERVIEW,
  EXAM_SUMMARIES,
  FLAGGED_SESSIONS,
  GRADING_QUEUE,
  RESULTS,
  SCORE_DISTRIBUTION,
} from "../../../lib/mockData";

/**
 * Same component the live /examiner route renders — the only difference is
 * that `data` is supplied here, which short-circuits every fetch. That is why
 * this page works with the backend stopped.
 *
 * ?tab=queue, ?tab=create, ?tab=publish and ?answer=9041 address a tab and the
 * review drawer, so each state has a URL and can be captured without a click.
 *
 * The Create exam tab is the exception: it reads the live question bank, so on
 * this route it shows its empty state rather than mock rows. Creating an exam
 * is a write, and a demo page that pretends to write is worse than one that
 * plainly cannot.
 */
const DEMO_DATA = {
  overview: EXAMINER_OVERVIEW,
  exams: EXAM_SUMMARIES,
  queue: GRADING_QUEUE,
  results: RESULTS,
  flagged: FLAGGED_SESSIONS,
  distribution: SCORE_DISTRIBUTION,
};

function ExaminerDemo() {
  const params = useSearchParams();

  return (
    <ExaminerWorkspace
      user={DEMO_EXAMINER}
      data={DEMO_DATA}
      initialTab={params.get("tab") || "overview"}
      initialAnswerId={params.get("answer")}
    />
  );
}

export default function ExaminerDemoPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-[#F5F5F5]" />}>
      <ExaminerDemo />
    </Suspense>
  );
}
