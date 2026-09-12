"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";

import ExaminerWorkspace from "../../../components/examiner/ExaminerWorkspace";
import ExamCreationWorkspace from "../../../components/builder/ExamCreationWorkspace";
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
 * ?tab=queue and ?answer=9041 address the tab and the review drawer, so each
 * state has a URL and can be captured without a click.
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
  const [creating, setCreating] = useState(false);

  return creating ? (
    <ExamCreationWorkspace onCancel={() => setCreating(false)} />
  ) : (
    <ExaminerWorkspace
      user={DEMO_EXAMINER}
      data={DEMO_DATA}
      onCreateExam={() => setCreating(true)}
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
