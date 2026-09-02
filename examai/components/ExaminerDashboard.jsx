"use client";

import {
  ClipboardCheck,
  AlignLeft,
  Image as ImageIcon,
  ShieldAlert,
  CheckCircle2,
  XCircle,
  Clock,
  FileText,
} from "lucide-react";

import ExamBuilder from "./ExamBuilder";

// ---------- Placeholder data ----------

const METRICS = [
  { label: "Assigned to me", value: 34, sub: "Across 3 exams" },
  { label: "Reviewed today", value: 21, sub: "↑ 6 vs yesterday" },
  { label: "Flagged sessions", value: 5, sub: "Awaiting your call", urgent: true },
  { label: "Avg. review time", value: "2.4m", sub: "Per answer" },
];

const AVATAR_PALETTE = [
  { bg: "#E8D5F2", text: "#5C2D91" },
  { bg: "#FDE0DD", text: "#A4262C" },
  { bg: "#D6ECF3", text: "#0B6A8F" },
  { bg: "#DBF3E0", text: "#0E7A3C" },
  { bg: "#FBE7C6", text: "#8A5A00" },
  { bg: "#E1E3FA", text: "#3B3EA8" },
  { bg: "#FCE1EC", text: "#A3195B" },
  { bg: "#D9F1EE", text: "#0F6B60" },
];
function avatarColor(name) {
  let hash = 0;
  for (let i = 0; i < name.length; i++) hash = name.charCodeAt(i) + ((hash << 5) - hash);
  return AVATAR_PALETTE[Math.abs(hash) % AVATAR_PALETTE.length];
}

const GRADING_QUEUE = [
  { id: 1, student: "Neha Joshi", exam: "History — HI105", type: "long", question: "Explain the causes of the 1929 crash.", aiScore: "7/10" },
  { id: 2, student: "Omar Farouk", exam: "Physics — PH210", type: "short", question: "State Newton's second law.", aiScore: "4/5" },
  { id: 3, student: "Lucia Fernandez", exam: "Chemistry — CH301", type: "image", question: "Handwritten titration workings", aiScore: "OCR pending" },
  { id: 4, student: "Kevin Ortiz", exam: "History — HI105", type: "long", question: "Assess the impact of the Marshall Plan.", aiScore: "6/10" },
  { id: 5, student: "Sara Kim", exam: "Physics — PH210", type: "short", question: "Define kinetic energy.", aiScore: "5/5" },
];

const FLAGGED_SESSIONS = [
  { id: 1, student: "Rahul Kapoor", exam: "Organic Chemistry — CH301", reason: "Multiple faces detected", severity: "high" },
  { id: 2, student: "Priya Verma", exam: "Cell Biology — BIO220", reason: "Tab switch × 4", severity: "medium" },
  { id: 3, student: "Wei Zhang", exam: "Linear Algebra — MA205", reason: "Prolonged gaze away", severity: "medium" },
];

function queueTypeIcon(type) {
  if (type === "image") return ImageIcon;
  return AlignLeft;
}

function severityBadge(sev) {
  if (sev === "high") return "bg-[#FDE7E9] text-[#A80000] border-[#F1BBC0]";
  return "bg-[#FFF4CE] text-[#835900] border-[#FCE49B]";
}

export default function ExaminerDashboard({ user, onLogout }) {
  const headerColor = avatarColor(user?.name || "Examiner");

  return (
    <div className="min-h-screen bg-[#F5F5F5] text-[#242424]">
      <header className="border-b border-[#E1E1E1] bg-white sticky top-0 z-10">
        <div className="mx-auto max-w-[1300px] px-4 sm:px-6 py-3 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-[#6264A7]/10 border border-[#6264A7]/20 flex items-center justify-center">
              <ClipboardCheck className="h-4 w-4 text-[#6264A7]" />
            </div>
            <div>
              <p className="text-sm font-semibold leading-tight">ExamAI Examiner</p>
              <p className="text-[11px] text-[#616161] leading-tight">Exam building &amp; review</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden sm:inline text-xs text-[#616161]">{user?.name || "Examiner"}</span>
            <div
              className="h-8 w-8 rounded-full flex items-center justify-center text-xs font-medium"
              style={{ backgroundColor: headerColor.bg, color: headerColor.text }}
            >
              {(user?.name || "E").split(" ").map((n) => n[0]).join("").slice(0, 2)}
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

      <main className="mx-auto max-w-[1300px] px-4 sm:px-6 py-6 space-y-6">
        <ExamBuilder />

        {/* The panels below are the original placeholder data. Grading and
            proctoring are the Weeks 3-6 engines; they are labelled rather
            than wired so the fixed examples are not read as real figures. */}
        <div className="flex items-center gap-2 pt-2">
          <span className="text-[10px] uppercase tracking-wide font-medium px-2 py-0.5 rounded border border-[#FCE49B] bg-[#FFF4CE] text-[#835900]">
            Sample data
          </span>
          <span className="text-[11px] text-[#616161]">
            Grading and proctoring are not built yet — the panels below show fixed examples.
          </span>
        </div>

        {/* Metric cards */}
        <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          {METRICS.map((m) => (
            <div
              key={m.label}
              className={`rounded-lg border p-4 bg-white ${
                m.urgent ? "border-red-200 ring-1 ring-red-100" : "border-[#E1E1E1]"
              }`}
            >
              <p className="text-xs text-[#616161]">{m.label}</p>
              <p className="text-2xl font-semibold mt-2">{m.value}</p>
              <p className={`text-[11px] mt-1.5 ${m.urgent ? "text-red-600" : "text-[#616161]"}`}>{m.sub}</p>
            </div>
          ))}
        </section>

        <section className="grid grid-cols-1 xl:grid-cols-3 gap-4">
          {/* Grading queue */}
          <div className="xl:col-span-2 rounded-lg border border-[#E1E1E1] bg-white flex flex-col">
            <div className="flex items-center justify-between px-4 py-3 border-b border-[#E1E1E1]">
              <h3 className="text-sm font-medium">My Grading Queue</h3>
              <span className="text-[11px] text-[#616161]">{GRADING_QUEUE.length} pending</span>
            </div>
            <div className="divide-y divide-[#E1E1E1]">
              {GRADING_QUEUE.map((g) => {
                const Icon = queueTypeIcon(g.type);
                const c = avatarColor(g.student);
                return (
                  <div key={g.id} className="flex items-center gap-3 px-4 py-3 hover:bg-gray-50 transition">
                    <div
                      className="h-8 w-8 shrink-0 rounded-full flex items-center justify-center text-[11px] font-medium"
                      style={{ backgroundColor: c.bg, color: c.text }}
                    >
                      {g.student.split(" ").map((n) => n[0]).join("").slice(0, 2)}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="text-xs text-[#242424] truncate flex items-center gap-1.5">
                        <Icon className="h-3.5 w-3.5 text-[#616161] shrink-0" />
                        {g.question}
                      </p>
                      <p className="text-[11px] text-[#616161] truncate">
                        {g.student} · {g.exam}
                      </p>
                    </div>
                    <span className="shrink-0 text-[11px] font-medium rounded-md bg-[#6264A7]/10 text-[#6264A7] border border-[#6264A7]/20 px-2 py-1">
                      AI: {g.aiScore}
                    </span>
                    <button className="shrink-0 text-xs px-2.5 py-1.5 rounded-md bg-[#6264A7] text-white hover:bg-[#4F52A0] transition">
                      Review
                    </button>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Flagged sessions */}
          <div className="rounded-lg border border-[#E1E1E1] bg-white flex flex-col">
            <div className="flex items-center justify-between px-4 py-3 border-b border-[#E1E1E1]">
              <h3 className="text-sm font-medium">Flagged Sessions</h3>
              <ShieldAlert className="h-4 w-4 text-red-600" />
            </div>
            <div className="divide-y divide-[#E1E1E1]">
              {FLAGGED_SESSIONS.map((f) => (
                <div key={f.id} className="px-4 py-3 space-y-2">
                  <div className="flex items-center justify-between">
                    <p className="text-xs text-[#242424]">{f.student}</p>
                    <span className={`text-[10px] font-medium rounded-md border px-1.5 py-0.5 ${severityBadge(f.severity)}`}>
                      {f.severity === "high" ? "High" : "Medium"}
                    </span>
                  </div>
                  <p className="text-[11px] text-[#616161]">{f.exam}</p>
                  <p className="text-[11px] text-[#616161] flex items-center gap-1">
                    <Clock className="h-3 w-3" /> {f.reason}
                  </p>
                  <div className="flex gap-2 pt-1">
                    <button className="flex-1 flex items-center justify-center gap-1 text-[11px] rounded-md border border-green-200 bg-green-50 text-green-700 hover:bg-green-100 px-2 py-1 transition">
                      <CheckCircle2 className="h-3 w-3" /> Clear
                    </button>
                    <button className="flex-1 flex items-center justify-center gap-1 text-[11px] rounded-md border border-red-200 bg-red-50 text-red-700 hover:bg-red-100 px-2 py-1 transition">
                      <XCircle className="h-3 w-3" /> Escalate
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Exams overseeing */}
        <section className="rounded-lg border border-[#E1E1E1] bg-white p-4">
          <h3 className="text-sm font-medium mb-3">Exams You're Overseeing</h3>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {["History — HI105", "Physics — PH210", "Chemistry — CH301"].map((exam) => (
              <div key={exam} className="rounded-md border border-[#E1E1E1] p-3 flex items-center gap-2.5">
                <FileText className="h-4 w-4 text-[#6264A7] shrink-0" />
                <span className="text-xs text-[#242424]">{exam}</span>
              </div>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}