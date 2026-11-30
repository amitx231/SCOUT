"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/button";
import { ErrorText } from "@/components/common";
import { write } from "@/lib/api";
import { createClient } from "@/utils/supabase/client";
import { hasSupabaseSession } from "@/utils/supabase/config";
import { AuthShell } from "./auth-shell";

export function AuthPage({ mode, confirmationFailed = false }: { mode: "login" | "register"; confirmationFailed?: boolean }) {
  const router = useRouter();
  const registering = mode === "register";
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(confirmationFailed ? "The confirmation link could not be verified. Sign in or request a new account link." : "");
  const [notice, setNotice] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const fields = new FormData(event.currentTarget);
      const email = String(fields.get("email") ?? "").trim();
      const password = String(fields.get("password") ?? "");
      const client = createClient();
      const result = registering
        ? await client.auth.signUp({ email, password, options: { emailRedirectTo: `${window.location.origin}/auth/confirm` } })
        : await client.auth.signInWithPassword({ email, password });
      if (result.error) throw result.error;
      if (result.data.session) { router.replace("/"); router.refresh(); }
      else setNotice("Check your inbox to confirm your email address.");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function demo() {
    setBusy(true);
    setError("");
    try {
      if (hasSupabaseSession(document.cookie.split(";").map((value) => ({ name: value.trim().split("=")[0] })))) {
        const { error } = await createClient().auth.signOut({ scope: "local" });
        if (error) throw error;
      }
      await write("/auth/demo");
      router.replace("/");
      router.refresh();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return <AuthShell>
    <h1>{registering ? "Create your Scout account" : "Sign in to Scout"}</h1>
    <p>{registering ? "Use your work email to create a recruitment workspace." : "Access your recruitment workspace."}</p>
    <form className="form-stack" onSubmit={submit}>
      <label>Email address<input name="email" type="email" placeholder="you@company.com" autoComplete="email" required /></label>
      <label>Password<input name="password" type="password" minLength={8} maxLength={128} autoComplete={registering ? "new-password" : "current-password"} required /></label>
      <Button type="submit" variant="primary" disabled={busy}>{registering ? "Create account" : "Sign in"}</Button>
      {!registering && <Button type="button" onClick={demo} disabled={busy}>Open demo workspace</Button>}
      <Button asChild variant="ghost"><Link href={registering ? "/login" : "/register"}>{registering ? "Back to sign in" : "Create a Scout account"}</Link></Button>
    </form>
    <ErrorText error={error} />
    {notice && <p role="status">{notice}</p>}
  </AuthShell>;
}
