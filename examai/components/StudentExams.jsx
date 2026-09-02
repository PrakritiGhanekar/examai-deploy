"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { BookOpen, Clock, PlayCircle, Loader2, AlertCircle, RefreshCw } from "lucide-react";

function windowLabel(exam) {
  const parts = [`${exam.duration_minutes} min`];
  if (exam.scheduled_start) {
    parts.push(
      new Date(exam.scheduled_start).toLocaleString(undefined, {
        day: "numeric",
        month: "short",
        hour: "numeric",
        minute: "2-digit",
      })
    );
  }
  if (exam.standard_paper) parts.push("20 questions");
  return parts.join(" · ");
}

export default function StudentExams() {
  const router = useRouter();
  const [exams, setExams] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState("");

  async function load() {
    setIsLoading(true);
    setError("");
    try {
      // GET /exams already hides unpublished exams from students, so no
      // filtering is needed here — a draft simply never appears.
      const res = await fetch("/api/backend/exams?limit=50");
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail || "Could not load your exams.");
        return;
      }
      setExams(data.items);
    } catch {
      setError("Could not reach the server.");
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="rounded-lg border border-[#E1E1E1] bg-white flex flex-col">
      <div className="flex items-center justify-between px-4 py-3 border-b border-[#E1E1E1]">
        <h3 className="text-sm font-medium">Available Exams</h3>
        <div className="flex items-center gap-2">
          <span className="text-[11px] text-[#616161]">{exams.length} published</span>
          <button
            onClick={load}
            className="text-[#616161] hover:text-[#242424] transition"
            title="Refresh"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {error && (
        <div className="mx-4 mt-4 flex items-center gap-2 rounded-md bg-red-50 border border-red-200 text-red-700 text-xs px-3 py-2">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" />
          {error}
        </div>
      )}

      <div className="divide-y divide-[#E1E1E1]">
        {isLoading ? (
          <div className="flex items-center justify-center gap-2 text-xs text-[#616161] py-10">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading exams…
          </div>
        ) : exams.length === 0 ? (
          <p className="text-xs text-[#616161] px-4 py-10 text-center">
            No exams have been published for you yet.
          </p>
        ) : (
          exams.map((exam) => (
            <div key={exam.id} className="flex items-center gap-3 px-4 py-3">
              <div className="h-9 w-9 shrink-0 rounded-md bg-[#F0F0F0] border border-[#E1E1E1] flex items-center justify-center">
                <BookOpen className="h-4 w-4 text-[#616161]" />
              </div>
              <div className="min-w-0 flex-1">
                <p className="text-sm truncate">{exam.title}</p>
                <p className="text-[11px] text-[#616161] flex items-center gap-1">
                  <Clock className="h-3 w-3" /> {exam.subject} · {windowLabel(exam)}
                </p>
              </div>
              <button
                onClick={() => router.push(`/student/exam/${exam.id}`)}
                className="shrink-0 flex items-center gap-1.5 text-xs font-medium rounded-md px-3 py-1.5 bg-[#6264A7] text-white hover:bg-[#4F52A0] transition"
              >
                <PlayCircle className="h-3.5 w-3.5" />
                Start exam
              </button>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
