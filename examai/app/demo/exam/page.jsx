"use client";

import { useRouter } from "next/navigation";

import ProctoredExam from "../../../components/proctored/ProctoredExam";

export default function ProctoredExamDemoPage() {
  const router = useRouter();
  // demo keeps the camera and the websocket closed, so the screen renders on a
  // machine with no webcam and no backend running.
  return <ProctoredExam demo onExit={() => router.push("/demo/student")} />;
}
