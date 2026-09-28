export default function manifest() {
  return {
    id: "/",
    name: "ExamAI — Online Examination",
    short_name: "ExamAI",
    description: "A secure online examination and student portal.",
    start_url: "/login?source=pwa",
    scope: "/",
    display: "standalone",
    display_override: ["standalone", "minimal-ui"],
    orientation: "portrait-primary",
    background_color: "#F5F5F7",
    theme_color: "#6264A7",
    categories: ["education"],
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any maskable" },
    ],
  };
}
