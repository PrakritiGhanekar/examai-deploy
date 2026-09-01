"use client";

import {
  BookOpen,
  Clock,
  CheckCircle2,
  AlertTriangle,
  Camera,
  Mic,
  MonitorCheck,
  PlayCircle,
  FileText,
  TrendingUp,
} from "lucide-react";

// ---------- Placeholder data ----------

const UPCOMING_EXAMS = [
  { id: 1, subject: "Data Structures — CS201", date: "Aug 29, 2026", time: "10:00 AM", duration: "90 min", status: "ready" },
  { id: 2, subject: "Linear Algebra — MA205", date: "Sep 2, 2026", time: "2:00 PM", duration: "60 min", status: "ready" },
  { id: 3, subject: "Organic Chemistry — CH301", date: "Sep 5, 2026", time: "9:00 AM", duration: "120 min", status: "locked" },
];

const PAST_RESULTS = [
  { id: 1, subject: "Macroeconomics — EC110", date: "Aug 12, 2026", score: 78, total: 100, status: "graded" },
  { id: 2, subject: "Cell Biology — BIO220", date: "Aug 5, 2026", score: 64, total: 80, status: "graded" },
  { id: 3, subject: "History — HI105", date: "Jul 28, 2026", score: null, total: 100, status: "pending" },
];

const SYSTEM_CHECKS = [
  { label: "Camera access", ok: true, icon: Camera },
  { label: "Microphone access", ok: true, icon: Mic },
  { label: "Screen-share permission", ok: true, icon: MonitorCheck },
];

function scoreColor(pct) {
  if (pct >= 75) return "text-green-700";
  if (pct >= 50) return "text-amber-600";
  return "text-red-600";
}

export default function StudentDashboard({ user, onLogout }) {
  return (
    <div className="min-h-screen bg-[#F5F5F5] text-[#242424]">
      <header className="border-b border-[#E1E1E1] bg-white sticky top-0 z-10">
        <div className="mx-auto max-w-[1200px] px-4 sm:px-6 py-3 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-[#6264A7]/10 border border-[#6264A7]/20 flex items-center justify-center">
              <BookOpen className="h-4 w-4 text-[#6264A7]" />
            </div>
            <div>
              <p className="text-sm font-semibold leading-tight">ExamAI</p>
              <p className="text-[11px] text-[#616161] leading-tight">Student portal</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden sm:inline text-xs text-[#616161]">{user?.name || "Student"}</span>
            <div className="h-8 w-8 rounded-full flex items-center justify-center text-xs font-medium bg-[#DBF3E0] text-[#0E7A3C]">
              {(user?.name || "S").split(" ").map((n) => n[0]).join("").slice(0, 2)}
            </div>
            {onLogout && (
              <button
                onClick={onLogout}
                className="text-xs px-3 py-1.5 rounded-md border border-[#E1E1E1] bg-white hover:bg-gray-50 transition"
              >
                Sign out
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1200px] px-4 sm:px-6 py-6 space-y-6">
        {/* Welcome + system check */}
        <section className="rounded-lg border border-[#E1E1E1] bg-white p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold">Welcome back, {(user?.name || "Student").split(" ")[0]}</h2>
            <p className="text-xs text-[#616161] mt-1">You have {UPCOMING_EXAMS.length} exams scheduled this month.</p>
          </div>
          <div className="flex items-center gap-4">
            {SYSTEM_CHECKS.map((c) => {
              const Icon = c.icon;
              return (
                <div key={c.label} className="flex items-center gap-1.5 text-xs text-[#616161]">
                  <Icon className={`h-4 w-4 ${c.ok ? "text-green-600" : "text-red-600"}`} />
                  <span className="hidden md:inline">{c.label}</span>
                </div>
              );
            })}
          </div>
        </section>

        <section className="grid grid-cols-1 xl:grid-cols-3 gap-4">
          {/* Upcoming exams */}
          <div className="xl:col-span-2 rounded-lg border border-[#E1E1E1] bg-white flex flex-col">
            <div className="flex items-center justify-between px-4 py-3 border-b border-[#E1E1E1]">
              <h3 className="text-sm font-medium">Upcoming Exams</h3>
              <span className="text-[11px] text-[#616161]">{UPCOMING_EXAMS.length} scheduled</span>
            </div>
            <div className="divide-y divide-[#E1E1E1]">
              {UPCOMING_EXAMS.map((e) => (
                <div key={e.id} className="flex items-center gap-3 px-4 py-3">
                  <div className="h-9 w-9 shrink-0 rounded-md bg-[#F0F0F0] border border-[#E1E1E1] flex items-center justify-center">
                    <BookOpen className="h-4 w-4 text-[#616161]" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm truncate">{e.subject}</p>
                    <p className="text-[11px] text-[#616161] flex items-center gap-1">
                      <Clock className="h-3 w-3" /> {e.date} · {e.time} · {e.duration}
                    </p>
                  </div>
                  <button
                    disabled={e.status === "locked"}
                    className={`shrink-0 flex items-center gap-1.5 text-xs font-medium rounded-md px-3 py-1.5 transition ${
                      e.status === "locked"
                        ? "bg-[#F0F0F0] text-[#A6A6A6] cursor-not-allowed"
                        : "bg-[#6264A7] text-white hover:bg-[#4F52A0]"
                    }`}
                  >
                    <PlayCircle className="h-3.5 w-3.5" />
                    {e.status === "locked" ? "Not yet open" : "Start exam"}
                  </button>
                </div>
              ))}
            </div>
          </div>

          {/* Proctoring notice */}
          <div className="rounded-lg border border-[#E1E1E1] bg-white p-4">
            <h3 className="text-sm font-medium mb-3">Before you start</h3>
            <ul className="space-y-2.5 text-xs text-[#616161]">
              <li className="flex gap-2">
                <CheckCircle2 className="h-4 w-4 text-green-600 shrink-0 mt-0.5" />
                Find a quiet, well-lit room with no other people present.
              </li>
              <li className="flex gap-2">
                <CheckCircle2 className="h-4 w-4 text-green-600 shrink-0 mt-0.5" />
                Keep your face centered in frame for the entire exam.
              </li>
              <li className="flex gap-2">
                <AlertTriangle className="h-4 w-4 text-amber-500 shrink-0 mt-0.5" />
                Switching tabs or opening other windows will be flagged.
              </li>
              <li className="flex gap-2">
                <AlertTriangle className="h-4 w-4 text-amber-500 shrink-0 mt-0.5" />
                Repeated violations may end your session automatically.
              </li>
            </ul>
          </div>
        </section>

        {/* Past results */}
        <section className="rounded-lg border border-[#E1E1E1] bg-white flex flex-col">
          <div className="flex items-center justify-between px-4 py-3 border-b border-[#E1E1E1]">
            <h3 className="text-sm font-medium">Results & Grading Status</h3>
            <span className="text-[11px] text-[#616161] flex items-center gap-1">
              <TrendingUp className="h-3.5 w-3.5" /> Avg. 71%
            </span>
          </div>
          <div className="divide-y divide-[#E1E1E1]">
            {PAST_RESULTS.map((r) => {
              const pct = r.score !== null ? Math.round((r.score / r.total) * 100) : null;
              return (
                <div key={r.id} className="flex items-center gap-3 px-4 py-3">
                  <div className="h-9 w-9 shrink-0 rounded-md bg-[#F0F0F0] border border-[#E1E1E1] flex items-center justify-center">
                    <FileText className="h-4 w-4 text-[#616161]" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm truncate">{r.subject}</p>
                    <p className="text-[11px] text-[#616161]">{r.date}</p>
                  </div>
                  {r.status === "graded" ? (
                    <span className={`text-sm font-semibold ${scoreColor(pct)}`}>
                      {r.score}/{r.total}
                    </span>
                  ) : (
                    <span className="text-[11px] font-medium rounded-md bg-[#FFF4CE] text-[#835900] border border-[#FCE49B] px-2 py-1">
                      Grading in progress
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      </main>
    </div>
  );
}