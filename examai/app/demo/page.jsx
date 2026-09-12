import Link from "next/link";

const SCREENS = [
  {
    href: "/demo/examiner",
    title: "Examiner dashboard",
    body: "Overview metrics, exam list, grading queue, and the AI review drawer with score overrides.",
  },
  {
    href: "/demo/exam-builder",
    title: "Exam creation",
    body: "Manual question builder and document upload with a parsing preview.",
  },
  {
    href: "/demo/student",
    title: "Student dashboard",
    body: "Upcoming, active and completed exams with state badges and published results.",
  },
  {
    href: "/demo/exam",
    title: "Proctored exam",
    body: "Locked attempt view: pinned webcam monitor, server countdown, question navigator.",
  },
];

export default function DemoIndex() {
  return (
    <div className="min-h-screen bg-[#F5F5F5] px-6 py-10 text-[#242424]">
      <div className="mx-auto max-w-2xl">
        <h1 className="text-lg font-semibold">ExamAI — Milestone 2 screens</h1>
        <p className="mt-1 text-sm text-[#616161]">
          Rendered from mock data. No sign-in and no backend required.
        </p>

        <ul className="mt-6 space-y-2">
          {SCREENS.map((screen) => (
            <li key={screen.href}>
              <Link
                href={screen.href}
                className="block rounded-lg border border-[#E1E1E1] bg-white px-4 py-3 hover:border-[#6264A7]"
              >
                <p className="text-sm font-medium">{screen.title}</p>
                <p className="mt-0.5 text-xs text-[#616161]">{screen.body}</p>
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
