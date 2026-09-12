/**
 * Screenshot routes.
 *
 * Each view renders from lib/mockData with no login and no backend, so the
 * Milestone 2 screens can be captured on a clean machine. They are deliberately
 * separate from the real /examiner and /student routes rather than a flag on
 * them — a demo mode threaded through the production pages is a demo mode that
 * eventually ships to a student.
 */

export const metadata = {
  title: "ExamAI — screens",
  robots: { index: false, follow: false },
};

export default function DemoLayout({ children }) {
  return children;
}
