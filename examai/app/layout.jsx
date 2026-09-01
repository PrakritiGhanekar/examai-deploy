import "./globals.css";

export const metadata = {
  title: "ExamAI",
  description: "AI-based intelligent examination platform",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en" className="h-full">
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}