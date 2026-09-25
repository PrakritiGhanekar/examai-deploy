// Vercel and normal production deployments keep cookies HTTPS-only. The
// local Docker stack deliberately runs on http://localhost and opts out with
// COOKIE_SECURE=false; without this override the browser would discard login
// and exam-session cookies even though authentication succeeded.
export const useSecureCookies =
  process.env.COOKIE_SECURE === "true" ||
  (process.env.COOKIE_SECURE !== "false" && process.env.NODE_ENV === "production");
