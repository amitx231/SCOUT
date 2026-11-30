"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useSyncExternalStore, type ReactNode } from "react";
import { AudioLines, Moon, Sun } from "lucide-react";
import { Button } from "@/components/button";

export function Brand() {
  return <div className="brand"><span className="brand-mark"><AudioLines size={23} strokeWidth={2.4} /></span><span>scout<span className="brand-stop">.</span></span></div>;
}

export function useScoutTheme() {
  const theme = useSyncExternalStore(
    (callback) => { window.addEventListener("scout-theme", callback); return () => window.removeEventListener("scout-theme", callback); },
    () => localStorage.getItem("scout-theme") ?? "light", () => "light",
  );
  useEffect(() => { document.documentElement.dataset.theme = theme; }, [theme]);
  function toggleTheme() {
    localStorage.setItem("scout-theme", theme === "dark" ? "light" : "dark");
    window.dispatchEvent(new Event("scout-theme"));
  }
  return { theme, toggleTheme };
}

export function AuthShell({ children }: { children: ReactNode }) {
  const { theme, toggleTheme } = useScoutTheme();
  return <main className="login-layout">
    <div className="login-main"><div className="login-top"><Brand />
      <Button variant="ghost" className="icon-button" aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"} onClick={toggleTheme}>
        {theme === "dark" ? <Sun size={19} /> : <Moon size={18} />}
      </Button>
    </div><div className="login-panel">
      {children}
    </div><p className="login-foot">Scout Recruitment Intelligence · <Link href="/credits">Design credits</Link></p></div>
    <div className="login-art"><div className="login-orbits" /><div className="login-art-inner">
      <div className="login-illustration"><Image src="/icons/video-call.png" alt="" width={144} height={144} /></div>
      <h2>From resumes to ranked candidates, one phone call at a time.</h2>
      <p>Review interview evidence and decide what comes next.</p>
    </div></div>
  </main>;
}

