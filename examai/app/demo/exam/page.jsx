"use client";

import { Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";

import ProctoredExam from "../../../components/proctored/ProctoredExam";
import { LIVE_PAPER } from "../../../lib/mockData";

/**
 * Passing `paper` is what stops the component fetching, so this renders with
 * no backend and no sitting in progress.
 *
 * `?live=1` drops the fixture and runs the real path — camera, MediaPipe and
 * the heartbeat. The browser will prompt for camera permission.
 */
function ProctoredExamDemo() {
  const router = useRouter();
  const live = useSearchParams().get("live") === "1";

  return (
    <ProctoredExam
      examId={41}
      demo={!live}
      paper={live ? null : LIVE_PAPER}
      onExit={() => router.push("/demo/student")}
    />
  );
}

export default function ProctoredExamDemoPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-[#F5F5F5]" />}>
      <ProctoredExamDemo />
    </Suspense>
  );
}
