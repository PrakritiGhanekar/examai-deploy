"use client";

import { useCallback, useEffect, useState } from "react";
import {
  KeyRound,
  Loader2,
  Plus,
  RefreshCw,
  Check,
  Copy,
  AlertCircle,
  CircleDashed,
  CircleCheck,
  CircleX,
} from "lucide-react";

import { errorDetail } from "../lib/api";

const FILTERS = [
  { label: "All", value: "" },
  { label: "Unused", value: "false" },
  { label: "Used", value: "true" },
];

function formatDate(value) {
  if (!value) return "—";
  return new Date(value).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function statusOf(code) {
  if (code.is_used) {
    return { label: `Used by ${code.used_by_name || "a student"}`, icon: CircleCheck, tone: "text-[#0E7A3C]" };
  }
  if (code.is_expired) {
    return { label: "Expired", icon: CircleX, tone: "text-[#A80000]" };
  }
  return { label: "Unused", icon: CircleDashed, tone: "text-[#616161]" };
}

export default function RegistrationCodesPanel() {
  const [codes, setCodes] = useState([]);
  const [filter, setFilter] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [isGenerating, setIsGenerating] = useState(false);
  const [error, setError] = useState("");
  const [justGenerated, setJustGenerated] = useState(null);
  const [copied, setCopied] = useState(null);
  const [role, setRole] = useState("Student");

  const load = useCallback(async () => {
    setIsLoading(true);
    setError("");
    try {
      const query = filter ? `?used=${filter}` : "";
      const res = await fetch(`/api/backend/admin/registration-codes${query}`);
      const data = await res.json();
      if (!res.ok) {
        setError(errorDetail(data, "Could not load registration codes."));
        return;
      }
      setCodes(data.items);
    } catch {
      setError("Could not reach the server.");
    } finally {
      setIsLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    // Scheduled rather than called straight from the effect body: load() sets
    // state on its first line, and doing that synchronously inside an effect
    // cascades an extra render on every mount and filter change. The event
    // handlers call load() directly, where that is not a problem.
    const timer = setTimeout(load, 0);
    return () => clearTimeout(timer);
  }, [load]);

  async function generate() {
    setIsGenerating(true);
    setError("");
    try {
      const res = await fetch("/api/backend/admin/registration-codes", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ role_granted: role, expires_in_days: 7 }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail || "Could not generate a code.");
        return;
      }
      setJustGenerated(data);
      await load();
    } catch {
      setError("Could not reach the server.");
    } finally {
      setIsGenerating(false);
    }
  }

  async function copy(code) {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(code);
      setTimeout(() => setCopied(null), 1500);
    } catch {
      // Clipboard access can be refused; the code is on screen to read out anyway.
    }
  }

  return (
    <section className="rounded-lg border border-[#E1E1E1] bg-white">
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-[#E1E1E1]">
        <div className="flex items-center gap-2">
          <KeyRound className="h-4 w-4 text-[#6264A7]" />
          <h3 className="text-sm font-medium">Registration codes</h3>
          <span className="text-[11px] text-[#616161]">
            Each code creates one account, then stops working.
          </span>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={role}
            onChange={(e) => setRole(e.target.value)}
            className="text-xs rounded-md border border-[#E1E1E1] bg-white px-2 py-1.5 outline-none focus:border-[#6264A7]"
          >
            <option value="Student">Student</option>
            <option value="Examiner">Examiner</option>
          </select>
          <button
            onClick={generate}
            disabled={isGenerating}
            className="flex items-center gap-1.5 text-xs font-medium rounded-md bg-[#6264A7] hover:bg-[#4F52A0] disabled:opacity-60 text-white px-3 py-1.5 transition"
          >
            {isGenerating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
            Generate code
          </button>
          <button
            onClick={load}
            className="flex items-center gap-1.5 text-xs rounded-md border border-[#E1E1E1] bg-white hover:bg-gray-50 px-2.5 py-1.5 transition"
            title="Refresh"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {justGenerated && (
        <div className="mx-4 mt-4 rounded-md border border-[#C7C8E4] bg-[#F3F3FB] px-4 py-3">
          <p className="text-[11px] text-[#616161] mb-1.5">
            New {justGenerated.role_granted.toLowerCase()} code — read this out to the person registering:
          </p>
          <div className="flex items-center gap-3">
            <code className="text-lg font-mono tracking-[0.25em] text-[#242424]">{justGenerated.code}</code>
            <button
              onClick={() => copy(justGenerated.code)}
              className="flex items-center gap-1 text-[11px] rounded-md border border-[#E1E1E1] bg-white hover:bg-gray-50 px-2 py-1 transition"
            >
              {copied === justGenerated.code ? <Check className="h-3 w-3 text-green-600" /> : <Copy className="h-3 w-3" />}
              {copied === justGenerated.code ? "Copied" : "Copy"}
            </button>
            <span className="text-[11px] text-[#616161]">
              Expires {formatDate(justGenerated.expires_at)}
            </span>
          </div>
        </div>
      )}

      {error && (
        <div className="mx-4 mt-4 flex items-center gap-2 rounded-md bg-red-50 border border-red-200 text-red-700 text-xs px-3 py-2">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" />
          {error}
        </div>
      )}

      <div className="flex items-center gap-1 px-4 pt-3">
        {FILTERS.map((f) => (
          <button
            key={f.label}
            onClick={() => setFilter(f.value)}
            className={`text-[11px] px-2.5 py-1 rounded-md border transition ${
              filter === f.value
                ? "border-[#6264A7] bg-[#6264A7]/10 text-[#4F52A0]"
                : "border-[#E1E1E1] bg-white text-[#616161] hover:bg-gray-50"
            }`}
          >
            {f.label}
          </button>
        ))}
      </div>

      <div className="p-4">
        {isLoading ? (
          <div className="flex items-center gap-2 text-xs text-[#616161] py-6 justify-center">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading codes…
          </div>
        ) : codes.length === 0 ? (
          <p className="text-xs text-[#616161] py-6 text-center">
            No codes here yet. Generate one to invite someone.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-[#616161] border-b border-[#E1E1E1]">
                  <th className="pb-2 font-medium">Code</th>
                  <th className="pb-2 font-medium">Role</th>
                  <th className="pb-2 font-medium">Status</th>
                  <th className="pb-2 font-medium">Created</th>
                  <th className="pb-2 font-medium">Expires</th>
                  <th className="pb-2" />
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E1E1E1]">
                {codes.map((code) => {
                  const status = statusOf(code);
                  const StatusIcon = status.icon;
                  return (
                    <tr key={code.id}>
                      <td className="py-2.5 font-mono tracking-wider">{code.code}</td>
                      <td className="py-2.5 text-[#616161]">{code.role_granted}</td>
                      <td className={`py-2.5 ${status.tone}`}>
                        <span className="inline-flex items-center gap-1.5">
                          <StatusIcon className="h-3.5 w-3.5" />
                          {status.label}
                        </span>
                      </td>
                      <td className="py-2.5 text-[#616161]">{formatDate(code.created_at)}</td>
                      <td className="py-2.5 text-[#616161]">{formatDate(code.expires_at)}</td>
                      <td className="py-2.5 text-right">
                        {!code.is_used && !code.is_expired && (
                          <button
                            onClick={() => copy(code.code)}
                            className="inline-flex items-center gap-1 text-[11px] rounded-md border border-[#E1E1E1] bg-white hover:bg-gray-50 px-2 py-1 transition"
                          >
                            {copied === code.code ? <Check className="h-3 w-3 text-green-600" /> : <Copy className="h-3 w-3" />}
                            {copied === code.code ? "Copied" : "Copy"}
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
