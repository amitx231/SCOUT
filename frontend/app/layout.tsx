import type { Metadata } from "next";
import Script from "next/script";
import { GeistSans } from "geist/font/sans";
import "./globals.css";

export const metadata: Metadata = {
  title: "Scout — Recruitment Intelligence",
  description: "From resumes to ranked candidates, one phone call at a time.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en" className={GeistSans.variable} suppressHydrationWarning><body>
    <Script id="scout-theme" strategy="beforeInteractive">
      {`try { document.documentElement.dataset.theme = localStorage.getItem("scout-theme") === "dark" ? "dark" : "light"; } catch {}`}
    </Script>
    {children}
  </body></html>;
}
