"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { GraduationCap, Loader2, Eye, EyeOff, AlertCircle } from "lucide-react";

const DEMO_ACCOUNTS = [
  { email: "admin@examai.io", password: "admin123", role: "Admin" },
  { email: "examiner@examai.io", password: "examiner123", role: "Examiner" },
  { email: "student@examai.io", password: "student123", role: "Student" },
];

const ROLE_HOME = {
  Admin: "/admin",
  Examiner: "/examiner",
  Student: "/student",
};

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");

    if (!email || !password) {
      setError("Enter both your email and password to continue.");
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      const data = await res.json();

      if (!res.ok) {
        setError(data.error || "Invalid email or password.");
        return;
      }

      const destination = ROLE_HOME[data.user.role] || "/";
      router.push(destination);
      router.refresh();
    } catch (err) {
      setError("Could not reach the server. Is the backend running?");
    } finally {
      setIsSubmitting(false);
    }
  }

  function fillDemo(u) {
    setEmail(u.email);
    setPassword(u.password);
    setError("");
  }

  return (
    <div className="min-h-screen w-full bg-[#F5F5F5] flex items-center justify-center px-4">
      <div className="w-full max-w-sm">
        {/* Branding */}
        <div className="flex flex-col items-center mb-6">
          <div className="h-12 w-12 rounded-xl bg-white border border-[#E1E1E1] flex items-center justify-center mb-3 shadow-sm">
            <GraduationCap className="h-6 w-6 text-[#6264A7]" strokeWidth={1.75} />
          </div>
          <h1 className="text-xl font-semibold text-[#242424] tracking-tight">
            Exam<span className="text-[#6264A7]">AI</span>
          </h1>
          <p className="text-xs text-[#616161] mt-1">Proctored examination platform</p>
        </div>

        {/* Card */}
        <div className="bg-white border border-[#E1E1E1] rounded-lg shadow-sm p-7">
          <h2 className="text-sm font-medium text-[#242424] mb-1">Sign in to your account</h2>
          <p className="text-xs text-[#616161] mb-5">Use your institution-issued credentials.</p>

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <div>
              <label htmlFor="email" className="block text-xs font-medium text-[#616161] mb-1.5">
                Email
              </label>
              <input
                id="email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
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
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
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

            <div className="flex items-center justify-between text-xs pt-1">
              <label className="flex items-center gap-2 text-[#616161] cursor-pointer select-none">
                <input type="checkbox" className="rounded border-[#E1E1E1] text-[#6264A7] focus:ring-[#6264A7]/30" />
                Remember me
              </label>
              <a href="#" className="text-[#6264A7] hover:underline transition">
                Forgot password?
              </a>
            </div>

            {error && (
              <div className="flex items-center gap-2 rounded-md bg-red-50 border border-red-200 text-red-700 text-xs px-3 py-2">
                <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                {error}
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
                  Signing in…
                </>
              ) : (
                "Sign in"
              )}
            </button>
          </form>

          <div className="mt-5 pt-4 border-t border-[#E1E1E1] text-center">
            <p className="text-xs text-[#616161]">
              Have an approval code?{" "}
              <Link href="/register" className="text-[#6264A7] hover:underline">
                Create an account
              </Link>
            </p>
          </div>

          <div className="mt-4 pt-4 border-t border-[#E1E1E1]">
            <p className="text-[11px] text-[#616161] mb-2">Quick demo login:</p>
            <div className="flex gap-2 flex-wrap">
              {DEMO_ACCOUNTS.map((u) => (
                <button
                  key={u.role}
                  type="button"
                  onClick={() => fillDemo(u)}
                  className="text-[11px] px-2.5 py-1 rounded-md border border-[#E1E1E1] bg-white hover:bg-gray-50 transition"
                >
                  {u.role}
                </button>
              ))}
            </div>
          </div>
        </div>

        <p className="text-center text-[11px] text-[#616161] mt-5">
          © {new Date().getFullYear()} ExamAI. Session activity may be monitored for exam integrity.
        </p>
      </div>
    </div>
  );
}