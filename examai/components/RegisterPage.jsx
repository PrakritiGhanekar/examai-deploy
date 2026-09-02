"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { GraduationCap, Loader2, Eye, EyeOff, AlertCircle, KeyRound } from "lucide-react";

const ROLE_HOME = {
  Admin: "/admin",
  Examiner: "/examiner",
  Student: "/student",
};

export default function RegisterPage() {
  const router = useRouter();
  const [form, setForm] = useState({ name: "", email: "", password: "", code: "" });
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState("");

  function update(field, value) {
    setForm((f) => ({ ...f, [field]: value }));
    setError("");
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");

    if (!form.name || !form.email || !form.password || !form.code) {
      setError("Every field is required, including your approval code.");
      return;
    }
    if (form.password.length < 8) {
      setError("Choose a password of at least 8 characters.");
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...form, code: form.code.trim().toUpperCase() }),
      });
      const data = await res.json();

      if (!res.ok) {
        setError(data.error || "Registration failed.");
        return;
      }

      router.push(ROLE_HOME[data.user.role] || "/");
      router.refresh();
    } catch {
      setError("Could not reach the server. Is the backend running?");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen w-full bg-[#F5F5F5] flex items-center justify-center px-4 py-10">
      <div className="w-full max-w-sm">
        <div className="flex flex-col items-center mb-6">
          <div className="h-12 w-12 rounded-xl bg-white border border-[#E1E1E1] flex items-center justify-center mb-3 shadow-sm">
            <GraduationCap className="h-6 w-6 text-[#6264A7]" strokeWidth={1.75} />
          </div>
          <h1 className="text-xl font-semibold text-[#242424] tracking-tight">
            Exam<span className="text-[#6264A7]">AI</span>
          </h1>
          <p className="text-xs text-[#616161] mt-1">Create your student account</p>
        </div>

        <div className="bg-white border border-[#E1E1E1] rounded-lg shadow-sm p-7">
          <h2 className="text-sm font-medium text-[#242424] mb-1">Register</h2>
          <p className="text-xs text-[#616161] mb-5">
            You need an approval code from your administrator. Each code works once.
          </p>

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <div>
              <label htmlFor="name" className="block text-xs font-medium text-[#616161] mb-1.5">
                Full name
              </label>
              <input
                id="name"
                type="text"
                autoComplete="name"
                value={form.name}
                onChange={(e) => update("name", e.target.value)}
                placeholder="Ananya Nair"
                className="w-full rounded-md bg-white border border-[#E1E1E1] text-[#242424] placeholder-[#A6A6A6] text-sm px-3 py-2.5 outline-none focus:ring-2 focus:ring-[#6264A7]/30 focus:border-[#6264A7] transition"
              />
            </div>

            <div>
              <label htmlFor="email" className="block text-xs font-medium text-[#616161] mb-1.5">
                Email
              </label>
              <input
                id="email"
                type="email"
                autoComplete="email"
                value={form.email}
                onChange={(e) => update("email", e.target.value)}
                placeholder="you@institution.edu"
                className="w-full rounded-md bg-white border border-[#E1E1E1] text-[#242424] placeholder-[#A6A6A6] text-sm px-3 py-2.5 outline-none focus:ring-2 focus:ring-[#6264A7]/30 focus:border-[#6264A7] transition"
              />
            </div>

            <div>
              <label htmlFor="password" className="block text-xs font-medium text-[#616161] mb-1.5">
                Password
              </label>
              <div className="relative">
                <input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="new-password"
                  value={form.password}
                  onChange={(e) => update("password", e.target.value)}
                  placeholder="At least 8 characters"
                  className="w-full rounded-md bg-white border border-[#E1E1E1] text-[#242424] placeholder-[#A6A6A6] text-sm px-3 py-2.5 pr-10 outline-none focus:ring-2 focus:ring-[#6264A7]/30 focus:border-[#6264A7] transition"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((s) => !s)}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#616161] hover:text-[#242424] transition"
                  tabIndex={-1}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <div>
              <label htmlFor="code" className="block text-xs font-medium text-[#616161] mb-1.5">
                Approval code
              </label>
              <div className="relative">
                <KeyRound className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-[#A6A6A6]" />
                <input
                  id="code"
                  type="text"
                  value={form.code}
                  onChange={(e) => update("code", e.target.value.toUpperCase())}
                  placeholder="ABCD2345EFGH"
                  maxLength={16}
                  className="w-full rounded-md bg-white border border-[#E1E1E1] text-[#242424] placeholder-[#A6A6A6] text-sm tracking-[0.15em] font-mono px-3 py-2.5 pl-8 outline-none focus:ring-2 focus:ring-[#6264A7]/30 focus:border-[#6264A7] transition"
                />
              </div>
            </div>

            {error && (
              <div className="flex items-start gap-2 rounded-md bg-red-50 border border-red-200 text-red-700 text-xs px-3 py-2">
                <AlertCircle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full flex items-center justify-center gap-2 rounded-md bg-[#6264A7] hover:bg-[#4F52A0] disabled:opacity-60 disabled:cursor-not-allowed text-white text-sm font-medium py-2.5 transition"
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Creating account…
                </>
              ) : (
                "Create account"
              )}
            </button>
          </form>

          <div className="mt-5 pt-4 border-t border-[#E1E1E1] text-center">
            <p className="text-xs text-[#616161]">
              Already registered?{" "}
              <Link href="/login" className="text-[#6264A7] hover:underline">
                Sign in
              </Link>
            </p>
          </div>
        </div>

        <p className="text-center text-[11px] text-[#616161] mt-5">
          © {new Date().getFullYear()} ExamAI. Session activity may be monitored for exam integrity.
        </p>
      </div>
    </div>
  );
}
