"use client";

import { Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";

import ProctoredExam from "../../../components/proctored/ProctoredExam";

/**
 * Default is demo mode: no camera is opened and no socket is dialled, so the
 * screen renders for a screenshot on a machine with no webcam.
 *
 * `?live=1` runs the real path — getUserMedia, MediaPipe FaceLandmarker, and
 * the gaze/face counters that feed the heartbeat. The browser will prompt for
 * camera permission.
 */
function ProctoredExamDemo() {
  const router = useRouter();
  const live = useSearchParams().get("live") === "1";

  return <ProctoredExam demo={!live} onExit={() => router.push("/demo/student")} />;
}

export default function ProctoredExamDemoPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-[#F5F5F5]" />}>
      <ProctoredExamDemo />
    </Suspense>
  );
}
