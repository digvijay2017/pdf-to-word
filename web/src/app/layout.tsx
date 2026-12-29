import type { Metadata } from "next";
import { Schibsted_Grotesk } from "next/font/google";
import type { ReactNode } from "react";
import "./globals.css";

const text = Schibsted_Grotesk({ subsets: ["latin"], variable: "--font-text" });

export const metadata: Metadata = {
  title: "Editable: turn a PDF into something you can change",
  description:
    "Turn a PDF or a scan into Word, Excel, Markdown or a web page, with real tables and headings. Open source, no account.",
};

const SOURCE = process.env.NEXT_PUBLIC_SOURCE_URL;

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={text.variable}>
      <body>
        <header className="mx-auto flex max-w-6xl items-center justify-between px-5 py-4">
          <a href="/" className="text-xl font-black tracking-tight">
            Editable
          </a>
          {SOURCE && (
            <a href={SOURCE} className="py-2 font-semibold underline underline-offset-4">
              Source on GitHub
            </a>
          )}
        </header>
        <main className="mx-auto max-w-6xl px-5 pb-16">{children}</main>
      </body>
    </html>
  );
}
