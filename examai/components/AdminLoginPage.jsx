"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ShieldCheck, Loader2, Eye, EyeOff, AlertCircle } from "lucide-react";

// A separate door, not a separate lock. This posts to the same /auth/login as
// every other role — forking the auth system would mean two token issuers to
// keep in step, and the backend already returns the role. What this page adds
// is that a non-Admin who signs in here is signed straight back out and told
// to use the normal entrance, so an admin console never opens for them.
export default function AdminLoginPage() {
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

      if (data.user.role !== "Admin") {
        await fetch("/api/auth/logout", { method: "POST" });
        setError("That account is not an administrator. Use the standard sign-in page.");
        return;
      }

      router.push("/admin");
      router.refresh();
    } catch {
      setError("Could not reach the server. Is the backend running?");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen w-full bg-[#242424] flex items-center justify-center px-4">
      <div className="w-full max-w-sm">
        <div className="flex flex-col items-center mb-6">
          <div className="h-12 w-12 rounded-xl bg-[#1B1B1B] border border-[#3D3D3D] flex items-center justify-center mb-3">
            <ShieldCheck className="h-6 w-6 text-[#8B8CC7]" strokeWidth={1.75} />
          </div>
          <h1 className="text-xl font-semibold text-white tracking-tight">
            Exam<span className="text-[#8B8CC7]">AI</span> Admin
          </h1>
          <p className="text-xs text-[#A6A6A6] mt-1">Administrator access only</p>
        </div>

        <div className="bg-[#1B1B1B] border border-[#3D3D3D] rounded-lg p-7">
          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <div>
              <label htmlFor="admin-email" className="block text-xs font-medium text-[#A6A6A6] mb-1.5">
                Email
              </label>
              <input
                id="admin-email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="admin@institution.edu"
                className="w-full rounded-md bg-[#242424] border border-[#3D3D3D] text-white placeholder-[#6B6B6B] text-sm px-3 py-2.5 outline-none focus:ring-2 focus:ring-[#8B8CC7]/30 focus:border-[#8B8CC7] transition"
              />
            </div>

            <div>
              <label htmlFor="admin-password" className="block text-xs font-medium text-[#A6A6A6] mb-1.5">
                Password
              </label>
              <div className="relative">
                <input
                  id="admin-password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-md bg-[#242424] border border-[#3D3D3D] text-white placeholder-[#6B6B6B] text-sm px-3 py-2.5 pr-10 outline-none focus:ring-2 focus:ring-[#8B8CC7]/30 focus:border-[#8B8CC7] transition"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((s) => !s)}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#A6A6A6] hover:text-white transition"
                  tabIndex={-1}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            {error && (
              <div className="flex items-start gap-2 rounded-md bg-[#3B1D1D] border border-[#7A2E2E] text-[#F5B5B5] text-xs px-3 py-2">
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
                  Signing in…
                </>
              ) : (
                "Sign in to admin console"
              )}
            </button>
          </form>

          <div className="mt-5 pt-4 border-t border-[#3D3D3D] text-center">
            <Link href="/login" className="text-xs text-[#8B8CC7] hover:underline">
              Not an administrator? Use the standard sign-in
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
