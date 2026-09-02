"use client";

import {
  Users,
  CalendarClock,
  ShieldAlert,
  ClipboardList,
  Eye,
  EyeOff,
  ScanFace,
  MonitorX,
  PlusCircle,
  FlagTriangleRight,
  UploadCloud,
  FileDown,
  Image as ImageIcon,
  AlignLeft,
  Clock,
} from "lucide-react";

import RegistrationCodesPanel from "./RegistrationCodesPanel";

// ---------- Placeholder data ----------

const METRICS = [
  { label: "Active Sessions", value: 428, trend: "↑ 3 in last 10 min", trendPositive: true, icon: Users },
  { label: "Exams Today", value: 12, trend: "4 currently live", trendPositive: true, icon: CalendarClock },
  { label: "Flagged Sessions", value: 17, trend: "↑ 5 since last hour", trendPositive: false, urgent: true, icon: ShieldAlert },
  { label: "Grading Queue", value: 96, trend: "62 AI pre-scored", trendPositive: true, icon: ClipboardList },
];

const LIVE_SESSIONS = [
  { id: 1, initials: "AN", name: "Ananya Nair", exam: "Data Structures — CS201", elapsed: "42:18", type: "score", value: "78/100" },
  { id: 2, initials: "RK", name: "Rahul Kapoor", exam: "Organic Chemistry — CH301", elapsed: "18:02", type: "suspicion", value: "High" },
  { id: 3, initials: "MS", name: "Meera Sharma", exam: "Macroeconomics — EC110", elapsed: "55:41", type: "score", value: "64/80" },
  { id: 4, initials: "JT", name: "Jason Tan", exam: "Data Structures — CS201", elapsed: "05:30", type: "score", value: "—" },
  { id: 5, initials: "PV", name: "Priya Verma", exam: "Cell Biology — BIO220", elapsed: "31:47", type: "suspicion", value: "Medium" },
  { id: 6, initials: "DC", name: "Daniel Cho", exam: "Linear Algebra — MA205", elapsed: "12:09", type: "score", value: "—" },
];

const PROCTOR_ALERTS = [
  { id: 1, student: "Rahul Kapoor", message: "Multiple faces detected", time: "2 min ago", severity: "high", icon: ScanFace },
  { id: 2, student: "Priya Verma", message: "Tab switch × 4", time: "6 min ago", severity: "medium", icon: MonitorX },
  { id: 3, student: "Wei Zhang", message: "Prolonged gaze away", time: "9 min ago", severity: "medium", icon: Eye },
  { id: 4, student: "Sofia Torres", message: "Face absent", time: "14 min ago", severity: "high", icon: EyeOff },
  { id: 5, student: "Arun Iyer", message: "Tab switch × 2", time: "21 min ago", severity: "low", icon: MonitorX },
];

const GRADING_QUEUE = [
  { id: 1, student: "Neha Joshi", exam: "History — HI105", type: "long", question: "Explain the causes of the 1929 crash.", aiScore: "7/10" },
  { id: 2, student: "Omar Farouk", exam: "Physics — PH210", type: "short", question: "State Newton's second law.", aiScore: "4/5" },
  { id: 3, student: "Lucia Fernandez", exam: "Chemistry — CH301", type: "image", question: "Handwritten titration workings", aiScore: "OCR pending" },
  { id: 4, student: "Kevin Ortiz", exam: "History — HI105", type: "long", question: "Assess the impact of the Marshall Plan.", aiScore: "6/10" },
];

const QUICK_ACTIONS = [
  { label: "Create new exam", icon: PlusCircle },
  { label: "Review flagged sessions", icon: FlagTriangleRight },
  { label: "Publish results", icon: UploadCloud },
  { label: "Export grading report", icon: FileDown },
];

// Pastel palette in the style of Teams' auto-assigned avatar colors.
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

// ---------- Small helpers ----------

function suspicionBadgeClasses(value) {
  if (value === "High") return "bg-[#FDE7E9] text-[#A80000] border-[#F1BBC0]";
  if (value === "Medium") return "bg-[#FFF4CE] text-[#835900] border-[#FCE49B]";
  return "bg-[#F0F0F0] text-[#424242] border-[#E1E1E1]";
}

function severityDot(severity) {
  if (severity === "high") return "bg-red-600";
  if (severity === "medium") return "bg-amber-500";
  return "bg-gray-400";
}

function queueTypeIcon(type) {
  if (type === "image") return ImageIcon;
  return AlignLeft;
}

export default function AdminDashboard({ user, onLogout }) {
  const headerColor = avatarColor(user?.name || "Admin User");

  return (
    <div className="min-h-screen bg-[#F5F5F5] text-[#242424]">
      {/* Top nav */}
      <header className="border-b border-[#E1E1E1] bg-white sticky top-0 z-10">
        <div className="mx-auto max-w-[1400px] px-4 sm:px-6 py-3 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-[#6264A7]/10 border border-[#6264A7]/20 flex items-center justify-center">
              <ShieldAlert className="h-4 w-4 text-[#6264A7]" />
            </div>
            <div>
              <p className="text-sm font-semibold leading-tight">ExamAI Admin</p>
              <p className="text-[11px] text-[#616161] leading-tight">Platform monitoring</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden sm:inline text-xs text-[#616161]">{user?.name || "Admin User"}</span>
            <div
              className="h-8 w-8 rounded-full flex items-center justify-center text-xs font-medium"
              style={{ backgroundColor: headerColor.bg, color: headerColor.text }}
            >
              {(user?.name || "A U").split(" ").map((n) => n[0]).join("").slice(0, 2)}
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

      <main className="mx-auto max-w-[1400px] px-4 sm:px-6 py-6 space-y-6">
        <RegistrationCodesPanel />

        {/* Everything below is still the original placeholder data. Live
            proctoring, the grading queue and results are the Weeks 3-6
            engines; these panels are labelled rather than wired so nobody
            mistakes them for real figures. */}
        <div className="flex items-center gap-2 pt-2">
          <span className="text-[10px] uppercase tracking-wide font-medium px-2 py-0.5 rounded border border-[#FCE49B] bg-[#FFF4CE] text-[#835900]">
            Sample data
          </span>
          <span className="text-[11px] text-[#616161]">
            Proctoring and grading are not built yet — the panels below show fixed examples.
          </span>
        </div>

        {/* Metric cards */}
        <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          {METRICS.map((m) => {
            const Icon = m.icon;
            return (
              <div
                key={m.label}
                className={`rounded-lg border p-4 bg-white ${
                  m.urgent ? "border-red-200 ring-1 ring-red-100" : "border-[#E1E1E1]"
                }`}
              >
                <div className="flex items-start justify-between">
                  <p className="text-xs text-[#616161]">{m.label}</p>
                  <Icon className={`h-4 w-4 ${m.urgent ? "text-red-600" : "text-[#616161]"}`} />
                </div>
                <p className="text-2xl font-semibold mt-2 tracking-tight">{m.value}</p>
                <p
                  className={`text-[11px] mt-1.5 ${
                    m.urgent ? "text-red-600" : m.trendPositive ? "text-green-700" : "text-red-600"
                  }`}
                >
                  {m.trend}
                </p>
              </div>
            );
          })}
        </section>

        {/* Main grid */}
        <section className="grid grid-cols-1 xl:grid-cols-3 gap-4">
          {/* Live Sessions Panel */}
          <div className="xl:col-span-2 rounded-lg border border-[#E1E1E1] bg-white flex flex-col">
            <div className="flex items-center justify-between px-4 py-3 border-b border-[#E1E1E1]">
              <h3 className="text-sm font-medium">Live Sessions</h3>
              <span className="text-[11px] text-[#616161]">{LIVE_SESSIONS.length} shown of 428</span>
            </div>
            <div className="divide-y divide-[#E1E1E1] max-h-[420px] overflow-y-auto">
              {LIVE_SESSIONS.map((s) => {
                const c = avatarColor(s.name);
                return (
                  <div
                    key={s.id}
                    className="flex items-center gap-3 px-4 py-3 hover:bg-gray-50 cursor-pointer transition"
                  >
                    <div
                      className="h-8 w-8 shrink-0 rounded-full flex items-center justify-center text-[11px] font-medium"
                      style={{ backgroundColor: c.bg, color: c.text }}
                    >
                      {s.initials}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm text-[#242424] truncate">{s.name}</p>
                      <p className="text-[11px] text-[#616161] truncate">{s.exam}</p>
                    </div>
                    <div className="hidden sm:flex items-center gap-1.5 text-[11px] text-[#616161] shrink-0">
                      <Clock className="h-3 w-3" />
                      {s.elapsed}
                    </div>
                    <span
                      className={`shrink-0 text-[11px] font-medium rounded-md border px-2 py-1 ${
                        s.type === "suspicion"
                          ? suspicionBadgeClasses(s.value)
                          : "bg-[#F0F0F0] text-[#424242] border-[#E1E1E1]"
                      }`}
                    >
                      {s.type === "suspicion" ? `⚠ ${s.value}` : s.value}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Proctoring Alerts Panel */}
          <div className="rounded-lg border border-[#E1E1E1] bg-white flex flex-col">
            <div className="flex items-center justify-between px-4 py-3 border-b border-[#E1E1E1]">
              <h3 className="text-sm font-medium">Proctoring Alerts</h3>
              <span className="h-2 w-2 rounded-full bg-red-600 animate-pulse" />
            </div>
            <div className="divide-y divide-[#E1E1E1] max-h-[420px] overflow-y-auto">
              {PROCTOR_ALERTS.map((a) => {
                const Icon = a.icon;
                return (
                  <div key={a.id} className="flex items-start gap-3 px-4 py-3">
                    <span className={`mt-1.5 h-1.5 w-1.5 rounded-full shrink-0 ${severityDot(a.severity)}`} />
                    <Icon className="h-4 w-4 text-[#616161] shrink-0 mt-0.5" />
                    <div className="min-w-0 flex-1">
                      <p className="text-xs text-[#242424]">{a.message}</p>
                      <p className="text-[11px] text-[#616161] truncate">{a.student}</p>
                    </div>
                    <span className="text-[10px] text-[#616161] shrink-0">{a.time}</span>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        <section className="grid grid-cols-1 xl:grid-cols-3 gap-4">
          {/* AI Grading Queue */}
          <div className="xl:col-span-2 rounded-lg border border-[#E1E1E1] bg-white flex flex-col">
            <div className="flex items-center justify-between px-4 py-3 border-b border-[#E1E1E1]">
              <h3 className="text-sm font-medium">AI Grading Queue</h3>
              <span className="text-[11px] text-[#616161]">96 pending</span>
            </div>
            <div className="divide-y divide-[#E1E1E1]">
              {GRADING_QUEUE.map((g) => {
                const Icon = queueTypeIcon(g.type);
                return (
                  <div
                    key={g.id}
                    className="flex items-center gap-3 px-4 py-3 hover:bg-gray-50 cursor-pointer transition"
                  >
                    <div className="h-8 w-8 shrink-0 rounded-md bg-[#F0F0F0] border border-[#E1E1E1] flex items-center justify-center">
                      <Icon className="h-3.5 w-3.5 text-[#616161]" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="text-xs text-[#242424] truncate">{g.question}</p>
                      <p className="text-[11px] text-[#616161] truncate">
                        {g.student} · {g.exam}
                      </p>
                    </div>
                    <span className="shrink-0 text-[11px] font-medium rounded-md bg-[#6264A7]/10 text-[#6264A7] border border-[#6264A7]/20 px-2 py-1">
                      AI: {g.aiScore}
                    </span>
                  </div>
                );
              })}
            </div>
            <div className="px-4 py-3 border-t border-[#E1E1E1]">
              <button className="text-xs text-[#6264A7] hover:underline transition">
                View all 96 items →
              </button>
            </div>
          </div>

          {/* Quick Actions Panel */}
          <div className="rounded-lg border border-[#E1E1E1] bg-white p-4">
            <h3 className="text-sm font-medium mb-3">Quick Actions</h3>
            <div className="grid grid-cols-1 gap-2">
              {QUICK_ACTIONS.map((a) => {
                const Icon = a.icon;
                return (
                  <button
                    key={a.label}
                    className="flex items-center gap-2.5 rounded-md border border-[#E1E1E1] bg-white hover:bg-gray-50 hover:border-gray-300 px-3 py-2.5 text-left transition"
                  >
                    <Icon className="h-4 w-4 text-[#6264A7] shrink-0" />
                    <span className="text-xs text-[#242424]">{a.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}