import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Multi-Agent Novel Writer",
  description: "LangGraph orchestration, MCP tool servers, RAG, and a quality-gated revision loop.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col bg-neutral-950 font-sans">{children}</body>
    </html>
  );
}
