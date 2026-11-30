"use client";

import { useState, type FormEvent } from "react";
import { useForm } from "react-hook-form";
import { Upload } from "lucide-react";
import { z } from "zod";
import { Button } from "@/components/button";
import { ErrorText, Modal } from "@/components/common";
import { write } from "@/lib/api";
import type { Campaign, Candidate } from "@/types/scout";

export function LoginForm({ local, onLogin }: { local: boolean; onLogin: () => Promise<void> }) {
  const [registering, setRegistering] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const { register, handleSubmit } = useForm<{ email: string; password: string }>();
  async function submit(data: { email: string; password: string }, create = false) {
    setBusy(true); setError(""); setMessage("");
    try {
      const result = await write<{ signed_in: boolean }>(`/auth/${create ? "register" : "login"}`, data);
      if (result.signed_in) await onLogin();
      else { setMessage("Check your email to verify your account, then sign in."); setRegistering(false); }
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }
  return <>
    <form className="form-stack" onSubmit={handleSubmit((data) => submit(data, registering))}>
      <label>Email address<input type="email" placeholder="you@company.com" autoComplete="email" required {...register("email")} /></label>
      <label>Password<input type="password" placeholder="Enter your password" minLength={8} autoComplete={registering ? "new-password" : "current-password"} required {...register("password")} /></label>
      <Button type="submit" variant="primary" disabled={busy}>{busy ? "Please wait…" : registering ? "Create an account" : "Sign in"}</Button>
      {local ? <Button type="button" disabled={busy} onClick={() => submit({ email: "alex@scout.test", password: "scout-local-demo" })}>Open local demo</Button> :
        <Button type="button" variant="ghost" onClick={() => { setRegistering(!registering); setError(""); }}>{registering ? "Back to sign in" : "Create a Scout account"}</Button>}
      <ErrorText error={error} />{message && <p role="status" className="muted">{message}</p>}
    </form>
  </>;
}

type Mutate = (path: string, payload?: unknown, method?: string) => Promise<boolean>;

export function CampaignForm({ onClose, mutate, campaign }: { onClose: () => void; mutate: Mutate; campaign?: Campaign }) {
  const { register, handleSubmit } = useForm({
    defaultValues: {
      title: campaign?.title ?? "", company: campaign?.company ?? "", description: campaign?.description ?? "",
      required: campaign?.settings.required_skills?.join(", ") ?? "", preferred: campaign?.settings.preferred_skills?.join(", ") ?? "",
      experience: campaign?.settings.experience ?? "", vacancies: campaign?.settings.vacancies ?? 1, salary: campaign?.settings.salary ?? "",
      location: campaign?.settings.location ?? "", arrangement: campaign?.settings.arrangement ?? "Hybrid",
      notice_period: campaign?.settings.notice_period ?? "", language: campaign?.settings.language ?? "English",
      duration: campaign?.settings.duration ?? 5,
    },
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const skills = (input: string) => input.split(",").map((skill) => skill.trim()).filter(Boolean);
  return <Modal title={campaign ? "Edit campaign" : "New campaign"} detail="Set the role requirements for a consistent screening interview." onClose={onClose}>
    <form className="form-stack" onSubmit={handleSubmit(async ({ title, company, description, required, preferred, ...settings }) => {
      const info = z.object({ title: z.string().trim().min(2), company: z.string().trim().min(2), description: z.string().trim().min(10) }).safeParse({ title, company, description });
      if (!info.success) { setError("Add a job title, company and at least ten characters of job description."); return; }
      setBusy(true); setError("");
      try {
        if (await mutate(campaign ? `/campaigns/${campaign.id}` : "/campaigns", {
          ...info.data, settings: { ...settings, required_skills: skills(required), preferred_skills: skills(preferred) },
        }, campaign ? "PATCH" : "POST")) onClose();
      } finally { setBusy(false); }
    })}>
      <div className="form-grid"><label>Job title<input placeholder="Backend Developer" {...register("title")} required /></label>
        <label>Company<input placeholder="Talent Studio" {...register("company")} required /></label></div>
      <label>Job description<textarea placeholder="Describe the responsibilities and requirements…" rows={3} {...register("description")} required /></label>
      <div className="form-grid"><label>Required skills<input placeholder="Python, FastAPI" {...register("required")} /></label>
        <label>Preferred skills<input placeholder="Docker" {...register("preferred")} /></label>
        <label>Experience<input placeholder="3–5 years" {...register("experience")} /></label><label>Vacancies<input type="number" min={1} max={1000} {...register("vacancies", { valueAsNumber: true })} /></label>
        <label>Salary range<input {...register("salary")} /></label><label>Notice period<input {...register("notice_period")} /></label>
        <label>Location<input {...register("location")} /></label><label>Arrangement<select {...register("arrangement")}><option>Hybrid</option><option>On-site</option><option>Remote</option></select></label>
        <label>Interview language<select {...register("language")}><option>English</option><option>Hindi</option><option>Hinglish</option></select></label>
        <label>Minutes<input type="number" min={1} max={5} {...register("duration", { valueAsNumber: true })} /></label>
      </div>
      <ErrorText error={error} /><div className="form-actions"><Button type="button" onClick={onClose}>Cancel</Button><Button type="submit" variant="primary" disabled={busy}>{campaign ? "Save changes" : "Create campaign"}</Button></div>
    </form>
  </Modal>;
}

export function CandidateForm({ onClose, mutate, candidate }: { onClose: () => void; mutate: Mutate; candidate?: Candidate }) {
  const { register, handleSubmit } = useForm({ defaultValues: { name: candidate?.name ?? "", email: candidate?.email ?? "",
    phone: candidate?.phone ?? "", role: candidate?.role ?? "", experience: candidate?.experience ?? "",
    language: candidate?.language ?? "English", synthetic: candidate?.synthetic ?? false } });
  const [busy, setBusy] = useState(false);
  return <Modal title={candidate ? "Edit candidate" : "Add candidate"} detail="Use fictional profiles and consenting verified adults in the trial." onClose={onClose}>
    <form className="form-stack" onSubmit={handleSubmit(async (payload) => {
      setBusy(true);
      try {
        if (await mutate(candidate ? `/candidates/${candidate.id}` : "/candidates",
          { ...payload, email: payload.email || null, phone: payload.phone || null }, candidate ? "PATCH" : "POST")) onClose();
      } finally { setBusy(false); }
    })}>
      <label>Full name<input {...register("name")} minLength={2} required /></label>
      <div className="form-grid"><label>Email<input type="email" {...register("email")} /></label><label>Mobile phone<input type="tel" placeholder="+91…" {...register("phone")} /></label>
        <label>Role<input {...register("role")} /></label><label>Experience<input {...register("experience")} /></label></div>
      <label>Preferred language<select {...register("language")}><option>English</option><option>Hindi</option><option>Hinglish</option></select></label>
      <label className="check"><input type="checkbox" {...register("synthetic")} /> This is a fictional candidate profile</label>
      <div className="form-actions"><Button type="button" onClick={onClose}>Cancel</Button><Button type="submit" variant="primary" disabled={busy}>{candidate ? "Save candidate" : "Add candidate"}</Button></div>
    </form>
  </Modal>;
}

export function UploadForm({ onClose, mutate, candidateId }: { onClose: () => void; mutate: Mutate; candidateId: string }) {
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const payload = new FormData(event.currentTarget);
    setBusy(true);
    try {
      if (await mutate(`/candidates/${candidateId}/resume`, payload)) onClose();
    } finally { setBusy(false); }
  }
  return <Modal title="Upload resume" onClose={onClose} detail="Scout extracts self-reported experience and skills locally.">
    <form className="form-stack" onSubmit={submit}><label className="upload-box"><Upload size={22} /><strong>Choose PDF or DOCX</strong>
      <input type="file" name="file" accept=".pdf,.docx" required /></label>
      <div className="form-actions"><Button type="button" onClick={onClose}>Cancel</Button><Button type="submit" variant="primary" disabled={busy}>Upload resume</Button></div>
    </form>
  </Modal>;
}
