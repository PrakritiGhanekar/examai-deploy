"use client";

import { useMemo, useState } from "react";
import {
  Activity, AlertCircle, ClipboardCheck, FileText, KeyRound,
  Languages, LayoutDashboard, Loader2, RefreshCw, Search, ShieldCheck, UserCog, Users,
} from "lucide-react";

import { useApiData } from "../lib/api";
import { LanguageSelect, useI18n } from "../lib/i18n";
import RegistrationCodesPanel from "./RegistrationCodesPanel";
import QuestionTranslationManager from "./builder/QuestionTranslationManager";

const TAB_IDS = [
  { id: "overview", key: "Overview", icon: LayoutDashboard },
  { id: "users", key: "Users", icon: Users },
  { id: "access", key: "Invites & access", icon: KeyRound },
  { id: "exams", key: "Exams", icon: FileText },
  { id: "sessions", key: "Sessions", icon: Activity },
  { id: "translations", key: "Translations", icon: Languages },
];

function formatDate(value, includeTime = false) {
  if (!value) return "—";
  return new Date(value).toLocaleString(undefined, includeTime
    ? { dateStyle: "medium", timeStyle: "short" }
    : { dateStyle: "medium" });
}

function titleCase(value) {
  return String(value || "").replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function Badge({ children, tone = "neutral" }) {
  const tones = {
    neutral: "bg-gray-100 text-gray-700 border-gray-200",
    good: "bg-emerald-50 text-emerald-700 border-emerald-200",
    warn: "bg-amber-50 text-amber-800 border-amber-200",
    danger: "bg-red-50 text-red-700 border-red-200",
    purple: "bg-[#6264A7]/10 text-[#4F52A0] border-[#6264A7]/20",
  };
  return <span className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-medium ${tones[tone]}`}>{children}</span>;
}

function Empty({ children }) {
  return <div className="py-12 text-center text-sm text-[#616161]">{children}</div>;
}

function Loading() {
  return <div className="flex items-center justify-center gap-2 py-12 text-sm text-[#616161]"><Loader2 className="h-4 w-4 animate-spin" /> Loading live data…</div>;
}

function ErrorBox({ message }) {
  return <div className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"><AlertCircle className="h-4 w-4" />{message}</div>;
}

function Overview({ overview, sessions, exams, loading, error, onRefresh }) {
  if (loading && !overview) return <Loading />;
  if (error && !overview) return <ErrorBox message={error} />;

  const metrics = [
    { label: "Registered users", value: overview?.total_users ?? 0, detail: `${overview?.students ?? 0} students · ${overview?.examiners ?? 0} examiners`, icon: Users },
    { label: "Live sessions", value: overview?.live_sessions ?? 0, detail: `${overview?.submitted_sessions ?? 0} submitted`, icon: Activity },
    { label: "Flagged sessions", value: overview?.flagged_sessions ?? 0, detail: "Suspicion score 40 or higher", icon: ShieldCheck, urgent: (overview?.flagged_sessions ?? 0) > 0 },
    { label: "Grading queue", value: overview?.pending_reviews ?? 0, detail: "Answers awaiting review", icon: ClipboardCheck },
  ];

  return <div className="space-y-5">
    <div className="flex items-center justify-between gap-3">
      <div><h2 className="text-lg font-semibold">Platform overview</h2><p className="mt-1 text-xs text-[#616161]">Live operational data from every account and exam.</p></div>
      <button onClick={onRefresh} className="inline-flex items-center gap-2 rounded-md border border-[#E1E1E1] bg-white px-3 py-2 text-xs hover:bg-gray-50"><RefreshCw className="h-3.5 w-3.5" />Refresh</button>
    </div>

    <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {metrics.map((metric) => {
        const Icon = metric.icon;
        return <div key={metric.label} className={`rounded-xl border bg-white p-4 ${metric.urgent ? "border-red-200" : "border-[#E1E1E1]"}`}>
          <div className="flex items-center justify-between text-xs text-[#616161]"><span>{metric.label}</span><Icon className={`h-4 w-4 ${metric.urgent ? "text-red-600" : "text-[#6264A7]"}`} /></div>
          <p className="mt-3 text-3xl font-semibold tracking-tight">{metric.value}</p><p className="mt-1 text-[11px] text-[#616161]">{metric.detail}</p>
        </div>;
      })}
    </section>

    <section className="grid gap-4 xl:grid-cols-3">
      <div className="rounded-xl border border-[#E1E1E1] bg-white xl:col-span-2">
        <div className="flex items-center justify-between border-b border-[#E1E1E1] px-4 py-3"><h3 className="text-sm font-medium">Recent sessions</h3><Badge tone="purple">{sessions.length} shown</Badge></div>
        {sessions.length === 0 ? <Empty>No student attempts yet.</Empty> : <div className="divide-y divide-[#E1E1E1]">
          {sessions.slice(0, 6).map((session) => <div key={session.session_id} className="grid grid-cols-[1fr_auto] gap-3 px-4 py-3 sm:grid-cols-[1fr_1fr_auto_auto] sm:items-center">
            <div><p className="text-sm font-medium">{session.student_name}</p><p className="text-[11px] text-[#616161]">Student #{session.student_id}</p></div>
            <div className="hidden sm:block"><p className="text-xs">{session.exam_title}</p><p className="text-[11px] text-[#616161]">{formatDate(session.started_at, true)}</p></div>
            <Badge tone={session.status === "in_progress" ? "good" : "neutral"}>{titleCase(session.status)}</Badge>
            <Badge tone={session.suspicion_score >= 40 ? "danger" : session.suspicion_score > 0 ? "warn" : "neutral"}>Risk {session.suspicion_score}</Badge>
          </div>)}
        </div>}
      </div>

      <div className="rounded-xl border border-[#E1E1E1] bg-white p-4">
        <h3 className="text-sm font-medium">System status</h3>
        <div className="mt-4 space-y-3 text-xs">
          <div className="flex justify-between"><span className="text-[#616161]">Exams</span><span className="font-medium">{overview?.total_exams ?? 0}</span></div>
          <div className="flex justify-between"><span className="text-[#616161]">Published</span><span className="font-medium text-emerald-700">{overview?.published_exams ?? 0}</span></div>
          <div className="flex justify-between"><span className="text-[#616161]">Drafts</span><span className="font-medium">{overview?.draft_exams ?? 0}</span></div>
          <div className="flex justify-between"><span className="text-[#616161]">Unused invites</span><span className="font-medium">{overview?.unused_invites ?? 0}</span></div>
          <div className="flex justify-between"><span className="text-[#616161]">Administrators</span><span className="font-medium">{overview?.admins ?? 0}</span></div>
        </div>
        <div className="mt-5 border-t border-[#E1E1E1] pt-4"><p className="text-[11px] text-[#616161]">Latest exams</p><div className="mt-2 space-y-2">{exams.slice(0, 3).map((exam) => <div key={exam.exam_id} className="flex items-center justify-between gap-2 text-xs"><span className="truncate">{exam.title}</span><Badge tone={exam.is_published ? "good" : "neutral"}>{exam.is_published ? "Published" : "Draft"}</Badge></div>)}</div></div>
      </div>
    </section>
  </div>;
}

function UserDirectory() {
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("");
  const [actionError, setActionError] = useState("");
  const [actingId, setActingId] = useState(null);
  const query = useMemo(() => {
    const params = new URLSearchParams({ limit: "100" });
    if (search.trim()) params.set("search", search.trim());
    if (role) params.set("role", role);
    return `/admin/users?${params}`;
  }, [search, role]);
  const { data, loading, error, reload } = useApiData(query);

  async function setAccountActive(account) {
    setActionError("");
    setActingId(account.id);
    try {
      const response = await fetch(`/api/backend/admin/users/${account.id}/status`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: !account.is_active }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || "Could not update this account.");
      await reload();
    } catch (updateError) {
      setActionError(updateError.message);
    } finally {
      setActingId(null);
    }
  }

  return <div className="space-y-4">
    <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
      <div><h2 className="text-lg font-semibold">User directory</h2><p className="mt-1 text-xs text-[#616161]">All registered students, examiners, and administrators.</p></div>
      <div className="flex flex-wrap gap-2">
        <div className="relative"><Search className="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#616161]" /><input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search name or email" className="w-56 rounded-md border border-[#E1E1E1] py-2 pl-8 pr-3 text-xs outline-none focus:border-[#6264A7]" /></div>
        <select value={role} onChange={(e) => setRole(e.target.value)} className="rounded-md border border-[#E1E1E1] bg-white px-3 py-2 text-xs outline-none"><option value="">All roles</option><option>Student</option><option>Examiner</option><option>Admin</option></select>
        <button onClick={reload} className="rounded-md border border-[#E1E1E1] p-2 hover:bg-gray-50"><RefreshCw className="h-3.5 w-3.5" /></button>
      </div>
    </div>
    {(error || actionError) && <ErrorBox message={error || actionError} />}
    <div className="overflow-hidden rounded-xl border border-[#E1E1E1] bg-white">
      {loading && !data ? <Loading /> : !data?.items?.length ? <Empty>No accounts match these filters.</Empty> : <div className="overflow-x-auto"><table className="w-full text-left text-xs"><thead className="border-b border-[#E1E1E1] bg-gray-50 text-[#616161]"><tr><th className="px-4 py-3 font-medium">Person</th><th className="px-4 py-3 font-medium">Role</th><th className="px-4 py-3 font-medium">Status</th><th className="px-4 py-3 font-medium">Joined</th><th className="px-4 py-3 font-medium">Activity</th><th className="px-4 py-3 font-medium">Access</th></tr></thead><tbody className="divide-y divide-[#E1E1E1]">{data.items.map((account) => <tr key={account.id} className={account.is_active ? "" : "bg-gray-50 opacity-75"}><td className="px-4 py-3"><p className="font-medium text-[#242424]">{account.name}</p><p className="mt-0.5 text-[11px] text-[#616161]">{account.email}</p></td><td className="px-4 py-3"><Badge tone={account.role === "Admin" ? "purple" : account.role === "Examiner" ? "good" : "neutral"}>{account.role}</Badge></td><td className="px-4 py-3"><Badge tone={account.is_active ? "good" : "danger"}>{account.is_active ? "Active" : "Suspended"}</Badge></td><td className="px-4 py-3 text-[#616161]">{formatDate(account.created_at)}</td><td className="px-4 py-3 text-[#616161]">{account.role === "Student" ? `${account.sessions_count} attempts` : account.role === "Examiner" ? `${account.exams_created} exams · ${account.answers_graded} graded` : "Platform access"}</td><td className="px-4 py-3"><button disabled={actingId === account.id} onClick={() => setAccountActive(account)} className="rounded-md border border-[#E1E1E1] bg-white px-2.5 py-1.5 text-[11px] hover:bg-gray-50 disabled:opacity-50">{actingId === account.id ? "Saving…" : account.is_active ? "Suspend" : "Restore"}</button></td></tr>)}</tbody></table></div>}
      <div className="border-t border-[#E1E1E1] px-4 py-2 text-[11px] text-[#616161]">{data?.total ?? 0} account{data?.total === 1 ? "" : "s"}</div>
    </div>
  </div>;
}

function ExamDirectory({ exams, loading, error, onRefresh }) {
  return <div className="space-y-4">
    <div className="flex items-end justify-between"><div><h2 className="text-lg font-semibold">Exam operations</h2><p className="mt-1 text-xs text-[#616161]">Publishing readiness, attempts, flags, and review backlog.</p></div><button onClick={onRefresh} className="inline-flex items-center gap-2 rounded-md border border-[#E1E1E1] bg-white px-3 py-2 text-xs hover:bg-gray-50"><RefreshCw className="h-3.5 w-3.5" />Refresh</button></div>
    {error && <ErrorBox message={error} />}
    <div className="overflow-hidden rounded-xl border border-[#E1E1E1] bg-white">{loading && !exams.length ? <Loading /> : !exams.length ? <Empty>No exams have been created.</Empty> : <div className="overflow-x-auto"><table className="w-full text-left text-xs"><thead className="border-b border-[#E1E1E1] bg-gray-50 text-[#616161]"><tr><th className="px-4 py-3 font-medium">Exam</th><th className="px-4 py-3 font-medium">Status</th><th className="px-4 py-3 font-medium">Questions</th><th className="px-4 py-3 font-medium">Sessions</th><th className="px-4 py-3 font-medium">Flags</th><th className="px-4 py-3 font-medium">Reviews</th></tr></thead><tbody className="divide-y divide-[#E1E1E1]">{exams.map((exam) => <tr key={exam.exam_id}><td className="px-4 py-3"><p className="font-medium">{exam.title}</p><p className="mt-0.5 text-[11px] text-[#616161]">{exam.subject} · {exam.duration_minutes} min</p></td><td className="px-4 py-3"><Badge tone={exam.is_published ? "good" : exam.is_ready_to_publish ? "purple" : "warn"}>{exam.is_published ? "Published" : exam.is_ready_to_publish ? "Ready" : "Draft"}</Badge></td><td className="px-4 py-3">{exam.question_count}</td><td className="px-4 py-3">{exam.sessions_total}<span className="block text-[11px] text-[#616161]">{exam.sessions_in_progress} live</span></td><td className="px-4 py-3"><span className={exam.flagged_sessions ? "font-medium text-red-700" : "text-[#616161]"}>{exam.flagged_sessions}</span></td><td className="px-4 py-3">{exam.pending_reviews}</td></tr>)}</tbody></table></div>}</div>
  </div>;
}

function SessionDirectory({ sessions, loading, error, onRefresh }) {
  return <div className="space-y-4">
    <div className="flex items-end justify-between"><div><h2 className="text-lg font-semibold">Session monitor</h2><p className="mt-1 text-xs text-[#616161]">Recent student attempts and their integrity score.</p></div><button onClick={onRefresh} className="inline-flex items-center gap-2 rounded-md border border-[#E1E1E1] bg-white px-3 py-2 text-xs hover:bg-gray-50"><RefreshCw className="h-3.5 w-3.5" />Refresh</button></div>
    {error && <ErrorBox message={error} />}
    <div className="overflow-hidden rounded-xl border border-[#E1E1E1] bg-white">{loading && !sessions.length ? <Loading /> : !sessions.length ? <Empty>No exam sessions yet.</Empty> : <div className="overflow-x-auto"><table className="w-full text-left text-xs"><thead className="border-b border-[#E1E1E1] bg-gray-50 text-[#616161]"><tr><th className="px-4 py-3 font-medium">Student</th><th className="px-4 py-3 font-medium">Exam</th><th className="px-4 py-3 font-medium">Status</th><th className="px-4 py-3 font-medium">Started</th><th className="px-4 py-3 font-medium">Submitted</th><th className="px-4 py-3 font-medium">Risk</th></tr></thead><tbody className="divide-y divide-[#E1E1E1]">{sessions.map((session) => <tr key={session.session_id}><td className="px-4 py-3 font-medium">{session.student_name}</td><td className="px-4 py-3">{session.exam_title}</td><td className="px-4 py-3"><Badge tone={session.status === "in_progress" ? "good" : "neutral"}>{titleCase(session.status)}{session.auto_submitted ? " · Auto" : ""}</Badge></td><td className="px-4 py-3 text-[#616161]">{formatDate(session.started_at, true)}</td><td className="px-4 py-3 text-[#616161]">{formatDate(session.submitted_at, true)}</td><td className="px-4 py-3"><Badge tone={session.suspicion_score >= 40 ? "danger" : session.suspicion_score > 0 ? "warn" : "neutral"}>{session.suspicion_score}</Badge></td></tr>)}</tbody></table></div>}</div>
  </div>;
}

export default function AdminDashboard({ user, onLogout }) {
  const [tab, setTab] = useState("overview");
  const { t } = useI18n();
  const overviewState = useApiData("/admin/overview", { pollMs: 30000 });
  const sessionState = useApiData("/admin/recent-sessions?limit=50", { pollMs: 30000 });
  const examState = useApiData("/dashboard/examiner/exams?limit=100");

  const TABS = TAB_IDS.map((item) => ({ ...item, label: t(item.key) }));

  function refreshCore() {
    overviewState.reload(); sessionState.reload(); examState.reload();
  }

  return <div className="min-h-screen bg-[#F5F5F5] text-[#242424]">
    <header className="sticky top-0 z-10 border-b border-[#E1E1E1] bg-white"><div className="mx-auto flex max-w-[1500px] items-center justify-between px-4 py-3 sm:px-6">
      <div className="flex items-center gap-3"><div className="flex h-9 w-9 items-center justify-center rounded-lg border border-[#6264A7]/20 bg-[#6264A7]/10"><ShieldCheck className="h-4 w-4 text-[#6264A7]" /></div><div><p className="text-sm font-semibold">{t("ExamAI Administration")}</p><p className="text-[11px] text-[#616161]">People, access, exams, and platform activity</p></div></div>
      <div className="flex items-center gap-2 sm:gap-3"><LanguageSelect showLabel /><button onClick={() => setTab("translations")} className="inline-flex min-h-9 items-center gap-1.5 rounded-md bg-[#6264A7] px-2.5 text-[11px] font-medium text-white hover:bg-[#50528F] sm:px-3 sm:text-xs" title="Open saved question translations"><Languages className="h-3.5 w-3.5" /><span className="hidden sm:inline">{t("Translate all saved questions")}</span></button><div className="hidden text-right sm:block"><p className="text-xs font-medium">{user?.name}</p><p className="text-[10px] text-[#616161]">{t("Administrator")}</p></div><button onClick={onLogout} className="rounded-md border border-[#E1E1E1] px-3 py-1.5 text-xs hover:bg-gray-50">{t("Sign out")}</button></div>
    </div></header>
    <div className="mx-auto grid max-w-[1500px] gap-5 px-4 py-5 sm:px-6 lg:grid-cols-[220px_minmax(0,1fr)]">
      <aside className="h-fit rounded-xl border border-[#E1E1E1] bg-white p-2 lg:sticky lg:top-20"><nav className="grid grid-cols-2 gap-1 sm:grid-cols-3 lg:grid-cols-1">{TABS.map((item) => { const Icon = item.icon; return <button key={item.id} onClick={() => setTab(item.id)} className={`flex items-center gap-2 rounded-lg px-3 py-2.5 text-left text-xs font-medium transition ${tab === item.id ? "bg-[#6264A7] text-white" : "text-[#424242] hover:bg-gray-50"}`}><Icon className="h-4 w-4" />{item.label}</button>; })}</nav><div className="m-2 mt-4 hidden rounded-lg bg-[#F5F5F5] p-3 lg:block"><UserCog className="h-4 w-4 text-[#6264A7]" /><p className="mt-2 text-[11px] font-medium">Multi-user access</p><p className="mt-1 text-[10px] leading-4 text-[#616161]">Issue one invite per student or examiner. Every person signs in with their own email and password.</p></div></aside>
      <main className="min-w-0">
        {tab === "overview" && <Overview overview={overviewState.data} sessions={sessionState.data || []} exams={examState.data || []} loading={overviewState.loading || sessionState.loading} error={overviewState.error || sessionState.error} onRefresh={refreshCore} />}
        {tab === "users" && <UserDirectory />}
        {tab === "access" && <div className="space-y-4"><div><h2 className="text-lg font-semibold">{t("Invites & access")}</h2><p className="mt-1 text-xs text-[#616161]">Create a unique, single-use registration code for each new student or examiner.</p></div><RegistrationCodesPanel /></div>}
        {tab === "exams" && <ExamDirectory exams={examState.data || []} loading={examState.loading} error={examState.error} onRefresh={examState.reload} />}
        {tab === "sessions" && <SessionDirectory sessions={sessionState.data || []} loading={sessionState.loading} error={sessionState.error} onRefresh={sessionState.reload} />}
        {tab === "translations" && <QuestionTranslationManager />}
      </main>
    </div>
  </div>;
}
