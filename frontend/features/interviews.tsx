"use client";

import Image from "next/image";
import { useState, type FormEvent } from "react";
import { ArrowLeft, ArrowRight, AudioLines, Ban, Check, ClipboardCheck, Download, FileText, Phone, Printer, Radio, Trophy } from "lucide-react";
import { Button } from "@/components/button";
import { Avatar, Badge, Empty, ErrorText, Modal, PageHeading, PanelHead } from "@/components/common";
import { apiResponse, downloadFile } from "@/lib/api";
import { date, dollars, duration, label } from "@/lib/format";
import type { Call, Campaign, Provider, Ranking, Report, Usage } from "@/types/scout";
import { labelForCall } from "./overview";

type Mutate = (path: string, payload?: unknown, method?: string) => Promise<boolean>;

export function CallCenter({ calls, usage, provider, onCandidate, mutate }: {
  calls: Call[]; usage?: Usage; provider?: Provider; onCandidate: (id: string) => void; mutate: Mutate;
}) {
  const [selected, setSelected] = useState<string[]>([]);
  const [filter, setFilter] = useState("all");
  const [real, setReal] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const ready = calls.filter((call) => call.state === "NOT_STARTED" && call.approved_at);
  const batch = selected.filter((id) => ready.some((call) => call.id === id));
  const shown = calls.filter((call) => filter === "all" || (filter === "completed" ? call.state === "REPORT_READY" :
    filter === "queued" ? call.state === "QUEUED" : filter === "ready" ? call.state === "NOT_STARTED" :
      ["FAILED", "BUSY", "NO_ANSWER", "CALLBACK_REQUESTED", "SUBMISSION_UNKNOWN", "INCOMPLETE", "QUOTA_EXHAUSTED"].includes(call.state)));
  const live = real && Boolean(provider?.real_calls_enabled);
  async function start() {
    setBusy(true);
    try {
      if (await mutate("/interviews/batch", { interview_ids: batch, mode: live ? "bolna" : "simulated", confirm_real_call: live })) {
        setSelected([]); setConfirm(false);
      }
    } finally { setBusy(false); }
  }
  return <>
    <PageHeading title="AI Call Center" detail="Queue approved phone interviews and track each execution.">
      <Button variant="primary" disabled={!batch.length || busy} onClick={() => live ? setConfirm(true) : start()}>
        <Phone size={16} /> {live ? "Queue trial calls" : "Run simulation"}{batch.length ? ` (${batch.length})` : ""}</Button>
    </PageHeading>
    <div className="dashboard-grid section-grid">
      <section className="panel call-mode"><div className="asset-icon"><Image src="/icons/customer-service.png" width={42} height={42} alt="" /></div>
        <div><h2>{live ? "Bolna telephone trial" : "Simulation mode"}</h2><p>{live ? "Calls go to consenting, allowlisted trial testers." : "Scripted interviews run through the worker without dialing a phone."}</p></div>
        <Badge tone={live ? "amber" : "violet"}>{live ? "Telephone" : "Simulation"}</Badge>
      </section>
      <section className="panel call-mode"><div className="asset-icon"><Image src="/icons/phone.png" width={37} height={37} alt="" /></div>
        <div><h2>Provider status</h2><p>Bolna {provider?.bolna ?? "unavailable"} · {usage?.active ?? 0}/{usage?.max_concurrent ?? 1} calls in progress</p></div>
        <Badge tone={provider?.real_calls_enabled ? "green" : "neutral"}>{label(provider?.bolna)}</Badge>
      </section>
    </div>
    <div className="call-stats panel"><span>Trial wallet <strong>{dollars(provider?.wallet)}</strong></span>
      <span>Reserved <strong>{dollars(usage?.reserved)}</strong></span><span>Settled charges <strong>{dollars(usage?.actual)}</strong></span>
      <span>Estimated max per call <strong>{dollars(usage?.estimated_per_call)}</strong></span></div>
    <section className="panel"><div className="table-tools">
      <label className="compact-select">Status <select value={filter} aria-label="Call status" onChange={(e) => setFilter(e.target.value)}>
        <option value="all">All interviews</option><option value="ready">Planned</option><option value="queued">Queued</option>
        <option value="completed">Completed</option><option value="attention">Needs attention</option></select></label>
      {provider?.real_calls_enabled && <label className="check"><input type="checkbox" checked={real} onChange={(e) => { setReal(e.target.checked); setConfirm(false); }} /> Use Bolna trial</label>}
      <span className="muted">Up to 3 selected per batch</span></div>
      {shown.length ? <div className="table-scroll"><table><thead><tr><th aria-label="Selection" /><th>Candidate</th><th>Campaign</th><th>Status</th><th>Provider</th><th>Duration</th><th>Action</th></tr></thead>
        <tbody>{shown.map((call) => <tr key={call.id}><td><input type="checkbox" aria-label={`Select ${call.name} interview`}
          checked={batch.includes(call.id)} disabled={(!batch.includes(call.id) && batch.length >= 3) || !ready.some((item) => item.id === call.id)}
          onChange={() => setSelected((old) => old.includes(call.id) ? old.filter((item) => item !== call.id) : [...old, call.id])} /></td>
          <td><button className="text-button table-person" onClick={() => onCandidate(call.candidate_id)}><Avatar name={call.name} />{call.name}</button></td><td>{call.title}</td>
          <td><Badge value={call.state}>{labelForCall(call.state)}</Badge>{call.provider_status && <small className="table-sub">{label(call.provider_status)}</small>}</td>
          <td>{call.provider === "bolna" ? "Bolna telephone" : call.provider === "simulated" ? "Simulation" : "—"}</td><td>{duration(call.duration_seconds)}</td>
          <td>{call.state === "NOT_STARTED" && !call.approved_at ? <Button onClick={() => mutate(`/interviews/${call.id}/approve`)}><Check size={15} /> Approve</Button> :
            (call.state === "QUEUED" || (call.provider === "bolna" && ["queued", "scheduled"].includes(call.provider_status ?? ""))) ? <Button onClick={() => mutate(`/interviews/${call.id}/cancel`)}><Ban size={15} /> Cancel</Button> : "—"}</td></tr>)}</tbody></table></div> :
        <Empty title="No interviews match" detail="Generate an interview from a campaign to start screening." icon={Phone} />}
    </section>
    {confirm && <Modal title="Confirm telephone calls" detail={`Scout will dial ${batch.length} verified mobile number(s) when the worker checks approval, consent and the trial budget.`} onClose={() => setConfirm(false)}>
      <div className="form-actions"><Button onClick={() => setConfirm(false)}>Cancel</Button>
        <Button variant="primary" disabled={busy} onClick={start}>Confirm and queue calls</Button></div>
    </Modal>}
  </>;
}

export function ReportList({ reports, onOpen }: { reports: Report[]; onOpen: (id: string) => void }) {
  return <>
    <PageHeading title="Interview Reports" detail="Review completed interviews, evidence, and assessments." />
    <section className="panel">{reports.length ? <div className="table-scroll"><table><thead><tr><th>Candidate</th><th>Campaign</th><th>Assessment</th><th>Coverage</th><th>Source</th><th>Review</th><th>Date</th></tr></thead>
      <tbody>{reports.map((report) => <tr key={report.id}><td><button className="text-button table-person" onClick={() => onOpen(report.id)}><Avatar name={report.name} />{report.name}</button></td>
        <td>{report.title}</td><td>{report.override ?? report.score ?? "Insufficient evidence"}</td><td>{report.coverage}%</td>
        <td>{report.provider === "simulated" ? "Simulation" : "Bolna telephone"}</td><td><Badge value={report.reviewed_at ? "reviewed" : "awaiting review"} /></td><td>{date(report.created_at)}</td></tr>)}</tbody></table></div> :
      <Empty title="No completed interviews" detail="Completed calls with consent generate reports automatically." icon={FileText} />}</section>
  </>;
}

export function ReportDetail({ report, onBack, mutate, initialTab }: { report: Report; onBack: () => void; mutate: Mutate; initialTab: string }) {
  const [tab, setTab] = useState(initialTab);
  const [focusPosition, setFocusPosition] = useState<number>();
  const [exportError, setExportError] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  const data = report.data;
  const transcript = report.transcript;
  const segments = transcript?.segments ?? [];
  const tabs = ["Assessment", "Transcript", "Recruiter Notes"];
  function focus(position: number) {
    setTab("Transcript"); setFocusPosition(position);
    requestAnimationFrame(() => {
      const element = document.getElementById(`segment-${position}`);
      element?.scrollIntoView({ behavior: "smooth", block: "center" });
      element?.focus({ preventScroll: true });
    });
  }
  async function exportCsv() {
    setExportError(undefined);
    try {
      const response = await apiResponse(`/reports/${report.id}/csv`);
      downloadFile(await response.blob(), `scout-${report.id}.csv`);
    } catch (error) {
      setExportError(error);
    }
  }
  function exportJson() {
    downloadFile(new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }), `scout-${report.id}.json`);
  }
  async function review(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const score = fields.get("score");
    setBusy(true);
    try {
      if (await mutate(`/reports/${report.id}/review`, { note: fields.get("note"), score: score ? Number(score) : null })) form.reset();
    } finally { setBusy(false); }
  }
  return <>
    <Button variant="ghost" className="back-button" onClick={onBack}><ArrowLeft size={16} /> Interview reports</Button>
    <PageHeading title={report.name} detail={`${report.title} · Rubric v${report.version} · ${report.provider === "simulated" ? "Simulation" : "Bolna telephone"}`}>
      <Button onClick={exportJson}><Download size={16} /> JSON</Button>
      <Button onClick={exportCsv}><Download size={16} /> CSV</Button>
      <Button onClick={() => window.print()}><Printer size={16} /> Print report</Button>
    </PageHeading>
    <ErrorText error={exportError} />
    <div className="call-stats panel"><span>Proposed assessment <strong>{report.score ?? "Insufficient evidence"}</strong></span>
      <span>Evidence coverage <strong>{report.coverage}%</strong></span><span>Call duration <strong>{duration(data?.duration_seconds)}</strong></span>
      <span><Badge value={report.reviewed_at ? "reviewed" : "awaiting review"} /></span></div>
    <div className="tabs" aria-label="Report sections">{tabs.map((option) => <button key={option} aria-current={option === tab ? "page" : undefined} onClick={() => setTab(option)}>{option}</button>)}</div>
    <div className={`report-section ${tab === "Assessment" ? "" : "screen-hidden"}`}>
      <div className="dashboard-grid section-grid">
        <section className="panel detail-panel"><PanelHead title="Candidate overview" /><p>{data?.candidate.role || report.title} · {data?.candidate.experience_claim || "Experience unconfirmed"}</p>
          <div className="skill-list">{data?.resume.skills?.map((skill) => <span key={skill}>{skill}</span>)}</div>
          <p>Resume matches: {data?.plan.comparison.matching_skills.join(", ") || "None confirmed"}</p>
          <p>Skills to verify: {data?.plan.comparison.unconfirmed_skills.join(", ") || "—"}</p>
          {data?.resume.experience?.map((claim) => <p key={claim} className="muted">{claim}</p>)}
        </section>
        <section className="panel detail-panel"><PanelHead title="Eligibility and follow-up" /><p>{data?.eligibility.join(" ") || "Eligibility details were not confirmed."}</p>
          <p>Follow-up topics: {data?.follow_up.join(", ") || "Review evidence and clarify remaining questions."}</p>
          <p>Unanswered questions: {data?.unanswered.join(", ") || "None"}</p>
        </section>
      </div>
      <section className="panel"><PanelHead title="Scoring breakdown" detail="Draft criterion assessments with supporting evidence." />
        <div className="report-stack">{report.assessment?.map((item) => <article className="inner-panel assessment" key={item.id}>
          <div className="row-between"><h3>{item.label} <small>{item.weight}% weight</small></h3><strong>{item.score ?? "Insufficient evidence"}</strong></div>
          <p>{item.rationale}</p>{item.missing.length > 0 && <p className="muted">Missing: {item.missing.join(", ")}</p>}
          {item.evidence.map((evidence) => <button className="evidence" key={evidence.position} onClick={() => focus(evidence.position)}>
            <span>“{evidence.quote}”</span><small>Segment {evidence.position} <ArrowRight size={14} /></small></button>)}
        </article>)}</div>
      </section>
      <section className="panel"><PanelHead title="Question-by-question answers" /><div className="report-stack">
        {data && [...data.plan.core, ...data.plan.personal].map((question) => {
          const matches = segments.filter((segment) => transcript?.answers[question.id]?.includes(segment.position));
          return <article className="inner-panel" key={question.id}><strong>{question.prompt}</strong>
            {matches.length ? matches.map((segment) => <p key={segment.position}>{segment.body}{segment.uncertain && " [uncertain]"}</p>) : <p className="muted">No matching answer captured.</p>}
          </article>;
        })}
      </div></section>
    </div>
    <section className={`panel report-section ${tab === "Transcript" ? "" : "screen-hidden"}`}><PanelHead title="Interview transcript" detail="Retained answers and available speaker information." />
      {segments.length ? <div className="report-stack">{segments.map((segment) => <article className={`transcript-line ${segment.speaker === "scout" ? "scout-line" : ""} ${focusPosition === segment.position ? "highlight" : ""}`} key={segment.position}
        id={`segment-${segment.position}`} tabIndex={-1}><span className="activity-icon">{segment.speaker === "scout" ? <AudioLines size={16} /> : <Radio size={16} />}</span>
        <div><strong>{segment.speaker === "scout" ? "Scout" : segment.speaker === "candidate" ? report.name : "Unknown speaker"}</strong>
          <small>Segment {segment.position} {segment.seconds == null ? "" : `· ${duration(segment.seconds)}`} {segment.uncertain && "· Uncertain"}</small><p>{segment.body}</p></div></article>)}</div> :
        <Empty title="No transcript available" icon={AudioLines} />}
    </section>
    <section className={`panel report-section ${tab === "Recruiter Notes" ? "" : "screen-hidden"}`}><PanelHead title="Recruiter review" detail="Record a human assessment and any score correction." />
      <form className="form-stack panel-pad review-form" onSubmit={review}>
        <label>Review note<textarea rows={3} name="note" minLength={3} maxLength={4000} placeholder="Document your evidence review and reasoning…" required /></label>
        <label>Override score (optional)<input name="score" type="number" min={0} max={100} step="0.01" disabled={report.score === null} /></label>
        <Button variant="primary" type="submit" disabled={busy}><ClipboardCheck size={17} /> Save recruiter review</Button>
      </form>
      <div className="report-stack">{report.reviews?.map((item) => <article className="inner-panel" key={item.id}><div className="row-between">
        <strong>{item.name}</strong><small>{date(item.created_at)}</small></div><p>{item.note}</p>
        {item.score !== null && <Badge tone="violet">Override {item.score}</Badge>}</article>)}</div>
    </section>
  </>;
}

export function Rankings({ campaigns, campaign, onCampaign, mode, onMode, version, onVersion, ranking, onOpen }: {
  campaigns: Campaign[]; campaign: string; onCampaign: (id: string) => void; mode: string; onMode: (mode: string) => void;
  version: string; onVersion: (version: string) => void; ranking?: Ranking; onOpen: (id: string) => void;
}) {
  const [sort, setSort] = useState<"rank" | "name" | "coverage">("rank");
  const [selected, setSelected] = useState<string[]>([]);
  const [compare, setCompare] = useState(false);
  const rows = [...(ranking?.candidates ?? [])].sort((a, b) => sort === "name" ? a.name.localeCompare(b.name) :
    sort === "coverage" ? (b.coverage ?? -1) - (a.coverage ?? -1) : (a.rank ?? Infinity) - (b.rank ?? Infinity));
  const compared = rows.filter((row) => selected.includes(row.candidate_id));
  return <>
    <PageHeading title="Candidate Rankings" detail="Compare interview evidence within the same campaign and rubric version.">
      <Button disabled={compared.length < 2} onClick={() => setCompare(true)}>Compare candidates</Button>
    </PageHeading>
    <section className="panel"><div className="table-tools">
      <select aria-label="Ranking campaign" value={campaign} onChange={(e) => { setSelected([]); onCampaign(e.target.value); }}>
        <option value="">Select campaign</option>{campaigns.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}</select>
      <select aria-label="Ranking source" value={mode} onChange={(e) => { setSelected([]); onMode(e.target.value); }}><option value="simulated">Simulation</option><option value="bolna">Bolna telephone</option></select>
      <select aria-label="Rubric version" value={version} onChange={(e) => { setSelected([]); onVersion(e.target.value); }}>
        <option value="">Latest rubric</option>{ranking?.versions.map((item) => <option key={item} value={item}>Version {item}</option>)}</select>
    </div>
    {rows.length ? <div className="table-scroll"><table><thead><tr><th aria-label="Select comparison" /><th><button className="text-button" onClick={() => setSort("rank")}>Rank ↕</button></th>
      <th><button className="text-button" onClick={() => setSort("name")}>Candidate ↕</button></th><th>Score</th><th><button className="text-button" onClick={() => setSort("coverage")}>Evidence ↕</button></th>
      <th>Technical</th><th>Practical</th><th>Problem-solving</th><th>Review</th></tr></thead>
      <tbody>{rows.map((row) => <tr key={row.candidate_id}><td><input type="checkbox" aria-label={`Compare ${row.name}`} disabled={!selected.includes(row.candidate_id) && selected.length >= 3}
        checked={selected.includes(row.candidate_id)} onChange={() => setSelected((old) => old.includes(row.candidate_id) ? old.filter((id) => id !== row.candidate_id) : [...old, row.candidate_id])} /></td>
        <td>{row.rank ?? "—"}</td><td>{row.report_id ? <button className="text-button table-person" onClick={() => onOpen(row.report_id!)}><Avatar name={row.name} />{row.name}</button> : row.name}
          <small className="table-sub">{row.state ? labelForCall(row.state) : "Not started"} · {date(row.created_at)}</small></td>
        <td>{row.override ?? row.score ?? "—"}</td><td>{row.coverage == null ? "—" : `${row.coverage}%`}</td>
        {["technical", "practical", "problem"].map((criterion) => <td key={criterion}>{row.assessment?.find((item) => item.id === criterion)?.score ?? "—"}</td>)}
        <td><Badge tone={row.reviewed_at ? "green" : "neutral"}>{row.reviewed_at ? "HR reviewed" : row.score !== null ? "Draft" : "Pending"}</Badge></td></tr>)}</tbody></table></div> :
      <Empty title="No candidates to compare" detail="Select a campaign to view candidates and interview status." icon={Trophy} />}
    </section>
    {compare && <Modal title="Candidate comparison" detail={`Rubric version ${ranking?.version ?? "—"}`} onClose={() => setCompare(false)}>
      <div className="comparison-grid">{compared.map((row) => <article className="inner-panel" key={row.candidate_id}>
        <Avatar name={row.name} /><h3>{row.name}</h3><p>{row.override ?? row.score ?? "Insufficient evidence"}</p>
        {row.assessment?.map((item) => <p key={item.id}>{item.label}: {item.score ?? "—"}</p>)}</article>)}</div>
    </Modal>}
  </>;
}
