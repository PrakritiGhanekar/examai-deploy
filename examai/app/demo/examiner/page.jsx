"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";

import ExaminerWorkspace from "../../../components/examiner/ExaminerWorkspace";
import ExamCreationWorkspace from "../../../components/builder/ExamCreationWorkspace";
import { DEMO_EXAMINER } from "../../../lib/mockData";

/**
 * ?tab=queue opens the grading queue, ?answer=9041 opens that answer's review
 * drawer — so every state of this screen has a URL and can be captured without
 * a click.
 *
 * useSearchParams opts a route out of static prerendering unless it sits under
 * a Suspense boundary, so the reader is split out below and the page shell
 * still prerenders.
 */
function ExaminerDemo() {
  const params = useSearchParams();
  const [creating, setCreating] = useState(false);

  return creating ? (
    <ExamCreationWorkspace onCancel={() => setCreating(false)} />
  ) : (
    <ExaminerWorkspace
      user={DEMO_EXAMINER}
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
