import "./globals.css";
import { LanguageProvider } from "../lib/i18n";

export const metadata = {
  title: "ExamAI",
  description: "AI-based intelligent examination platform",
  applicationName: "ExamAI",
  appleWebApp: { capable: true, statusBarStyle: "default", title: "ExamAI" },
};

export const viewport = {
  width: "device-width",
  initialScale: 1,
  maximumScale: 1,
  viewportFit: "cover",
  themeColor: "#6264A7",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en" className="h-full">
      <body className="min-h-full flex flex-col">
        <LanguageProvider>{children}</LanguageProvider>
      </body>
    </html>
  );
}
