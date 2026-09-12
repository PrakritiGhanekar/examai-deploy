"use client";

import { useRouter } from "next/navigation";

import ProctoredExam from "../../../../components/proctored/ProctoredExam";

/**
 * The live sitting. No `paper` fixture and `demo={false}`, so the component
 * fetches the real paper, opens the camera, and persists every answer.
 */
export default function ProctoredExamClient({ examId }) {
  const router = useRouter();
  return (
    <ProctoredExam
      examId={examId}
      demo={false}
      onExit={() => router.push("/student")}
    />
  );
}
