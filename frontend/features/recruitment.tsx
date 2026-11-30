"use client";

import { useState, type FormEvent } from "react";
import { ArrowLeft, ArrowRight, BriefcaseBusiness, Check, ClipboardList, Download, FileText, FolderKanban, MapPin, Pencil,
  Plus, Search, Sparkles, Upload, UserRound, Users } from "lucide-react";
import { Button } from "@/components/button";
import { Avatar, Badge, Empty, ErrorText, PageHeading, PanelHead } from "@/components/common";
import { apiResponse, downloadFile } from "@/lib/api";
import { date, label } from "@/lib/format";
import type { Campaign, Candidate } from "@/types/scout";
import { labelForCall } from "./overview";

type Mutate = (path: string, payload?: unknown, method?: string) => Promise<boolean>;

export function CampaignList({ campaigns, onOpen, onCreate }: { campaigns: Campaign[]; onOpen: (id: string) => void; onCreate: () => void }) {
  const [status, setStatus] = useState("all");
  const shown = campaigns.filter((campaign) => status === "all" || campaign.status === status);
  return <>
    <PageHeading title="Campaigns" detail="Create roles, approve interview plans, and manage screening progress.">
      <Button variant="primary" onClick={onCreate}><Plus size={17} /> New campaign</Button>
    </PageHeading>
    <div className="filter-row"><label className="compact-select">Status <select aria-label="Campaign status" value={status} onChange={(e) => setStatus(e.target.value)}>
      <option value="all">All statuses</option>{["draft", "approved", "active", "paused", "completed"].map((item) => <option key={item} value={item}>{label(item)}</option>)}</select></label></div>
    {shown.length ? <div className="campaign-grid">{shown.map((item) => <button className="campaign-card panel" key={item.id} onClick={() => onOpen(item.id)}>
      <span className="card-top"><span className="metric-icon metric-violet"><BriefcaseBusiness size={20} /></span><Badge value={item.status} /></span>
      <strong>{item.title}</strong><small>{item.company}</small><p>{item.description}</p>
      <span className="skill-list">{item.settings.required_skills?.slice(0, 5).map((skill) => <span key={skill}>{skill}</span>)}</span>
      <span className="card-foot"><span><Users size={16} /> {item.candidate_count ?? 0} candidates</span><ArrowRight size={18} /></span>
    </button>)}</div> : <div className="panel"><Empty title="No campaigns match" detail="Create a campaign to start screening candidates." icon={FolderKanban} /></div>}
  </>;
}

export function CampaignDetail({ campaign, candidates, onBack, onEdit, onCandidate, mutate }: {
  campaign: Campaign; candidates: Candidate[]; onBack: () => void; onEdit: () => void; onCandidate: (id: string) => void; mutate: Mutate;
}) {
  const [selected, setSelected] = useState<string[]>([]);
  const [editing, setEditing] = useState(false);
  const [assignId, setAssignId] = useState("");
  const plan = campaign.plans?.[0];
  const assigned = campaign.candidates ?? [];
  const unassigned = candidates.filter((item) => !assigned.some((member) => member.id === item.id));
  function select(id: string) { setSelected((old) => old.includes(id) ? old.filter((item) => item !== id) : [...old, id]); }
  async function editQuestions(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const rubric = plan?.rubric.map((item) => ({
      id: item.id, weight: Number(form.get(`weight-${item.id}`)), anchors: form.getAll(`anchor-${item.id}`),
    }));
    if (await mutate(`/campaigns/${campaign.id}/questions`, { prompts: form.getAll("prompt"), rubric }, "PUT")) setEditing(false);
  }
  return <>
    <Button variant="ghost" className="back-button" onClick={onBack}><ArrowLeft size={16} /> Campaigns</Button>
    <PageHeading title={campaign.title} detail={campaign.company}>
      {campaign.status === "draft" && !plan && <Button onClick={onEdit}><Pencil size={16} /> Edit campaign</Button>}
      {campaign.status === "draft" && <Button variant="primary" disabled={!plan} onClick={() => mutate(`/campaigns/${campaign.id}/approve`)}><Check size={17} /> Approve campaign</Button>}
      {["approved", "active", "paused"].includes(campaign.status) && <>
        <Button onClick={() => mutate(`/campaigns/${campaign.id}`, { status: campaign.status === "paused" ? "active" : "paused" }, "PATCH")}>{campaign.status === "paused" ? "Resume campaign" : "Pause campaign"}</Button>
        <Button onClick={() => mutate(`/campaigns/${campaign.id}`, {status: "completed"}, "PATCH")}>Complete campaign</Button>
      </>}
    </PageHeading>
    <section className="panel detail-panel"><PanelHead title="Role requirements" action={<Badge value={campaign.status} />} />
      <p>{campaign.description}</p><div className="skill-list">{campaign.settings.required_skills?.map((skill) => <span key={skill}>{skill}</span>)}</div>
      <div className="detail-facts"><span><MapPin size={16} /> {campaign.settings.location || "Location unspecified"} · {campaign.settings.arrangement ?? "Hybrid"}</span>
        <span><Users size={16} /> {campaign.settings.vacancies ?? 1} vacancies</span><span><ClipboardList size={16} /> {campaign.settings.duration ?? 5} min · {campaign.settings.language ?? "English"}</span></div>
      <div className="detail-facts"><span>Experience {campaign.settings.experience || "unspecified"}</span><span>Salary {campaign.settings.salary || "unspecified"}</span>
        <span>Notice period {campaign.settings.notice_period || "unspecified"}</span><span>Preferred skills {campaign.settings.preferred_skills?.join(", ") || "unspecified"}</span></div>
    </section>
    <div className="dashboard-grid section-grid">
      <section className="panel"><PanelHead title="Campaign candidates" detail="Assign and select candidates before generating a plan." />
        {unassigned.length > 0 && <div className="inline-form panel-pad"><select aria-label="Candidate to assign" value={assignId} onChange={(e) => setAssignId(e.target.value)}>
          <option value="">Select a candidate</option>{unassigned.map((candidate) => <option key={candidate.id} value={candidate.id}>{candidate.name}</option>)}</select>
          <Button disabled={!assignId} onClick={async () => { if (await mutate(`/candidates/${assignId}/assign`, { campaign_id: campaign.id })) setAssignId(""); }}>Assign</Button>
        </div>}
        {assigned.length ? <ul className="selection-list"><li><label className="check"><input type="checkbox"
          checked={selected.length === assigned.length} onChange={(e) => setSelected(e.target.checked ? assigned.map((c) => c.id) : [])} /> Select all</label></li>
          {assigned.map((item) => <li key={item.id}><input type="checkbox" aria-label={`Select ${item.name}`} checked={selected.includes(item.id)} onChange={() => select(item.id)} />
          <button className="text-button table-person" onClick={() => onCandidate(item.id)}><Avatar name={item.name} /> {item.name}</button></li>)}</ul> :
          <Empty title="No candidates assigned" icon={Users} />}
        <div className="panel-pad"><Button variant="primary" disabled={!selected.length || campaign.status === "completed"}
          onClick={() => mutate("/interviews/generate", { campaign_id: campaign.id, candidate_ids: selected })}><Sparkles size={16} /> Generate interviews {selected.length > 0 ? `(${selected.length})` : ""}</Button></div>
      </section>
      <section className="panel"><PanelHead title="Interview plan" detail={plan ? `Core questions · version ${plan.version}` : "Questions are generated for selected candidates."}
        action={plan && campaign.status !== "completed" ? <Button className="icon-button" aria-label="Edit core questions" onClick={() => setEditing(!editing)}><Pencil size={16} /></Button> : undefined} />
        {plan ? editing ? <form className="form-stack panel-pad" onSubmit={editQuestions}>{plan.configuration.core.map((q, i) =>
          <label key={q.id}>Question {i + 1}<textarea name="prompt" defaultValue={q.prompt} rows={2} required /></label>)}
          <details><summary>Scoring rubric</summary><div className="form-stack rubric-fields">{plan.rubric.map((item) =>
            <fieldset className="inner-panel form-stack" key={item.id}><legend>{item.label}</legend>
              <label>Weight (%)<input type="number" name={`weight-${item.id}`} min={1} max={97} defaultValue={item.weight} required /></label>
              {item.anchors.map((anchor, i) => <label key={i}>Anchor {i + 1}<input name={`anchor-${item.id}`} defaultValue={anchor} required /></label>)}
            </fieldset>)}</div></details>
          <Button variant="primary" type="submit">Save new version</Button></form> : <ol className="question-list">{plan.configuration.core.map((q) => <li key={q.id}>{q.prompt}</li>)}</ol> :
          <Empty title="No plan yet" icon={ClipboardList} />}
      </section>
    </div>
  </>;
}

export function CandidateList({ candidates, onOpen, onCreate, onImport }: {
  candidates: Candidate[]; onOpen: (id: string) => void; onCreate: () => void; onImport: () => void;
}) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const shown = candidates.filter((candidate) => `${candidate.name} ${candidate.role} ${candidate.email ?? ""}`.toLowerCase().includes(query.toLowerCase())
    && (filter === "all" || (filter === "permitted" ? candidate.contact_allowed : !candidate.contact_allowed)));
  return <>
    <PageHeading title="Candidates" detail="Manage profiles, resumes, and contact permissions.">
      <Button onClick={onImport}><Upload size={16} /> Bulk import</Button><Button variant="primary" onClick={onCreate}><Plus size={17} /> Add candidate</Button>
    </PageHeading>
    <section className="panel"><div className="table-tools"><label className="search-box"><Search size={17} /><input placeholder="Search candidates…" aria-label="Search candidates" value={query} onChange={(e) => setQuery(e.target.value)} /></label>
      <select value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Contact permission filter"><option value="all">All permissions</option>
      <option value="permitted">Permission granted</option><option value="missing">Permission missing</option></select></div>
      {shown.length ? <div className="table-scroll"><table><thead><tr><th>Name</th><th>Role</th><th>Experience</th><th>Language</th><th>Contact permission</th><th>Resume</th></tr></thead>
        <tbody>{shown.map((item) => <tr key={item.id}><td><button className="text-button table-person" onClick={() => onOpen(item.id)}><Avatar name={item.name} />
          <span><strong>{item.name}</strong><small>{item.synthetic ? "Fictional profile" : item.email}</small></span></button></td><td>{item.role || "—"}</td>
          <td>{item.experience || "—"}</td><td>{item.language}</td><td><Badge tone={item.contact_allowed ? "green" : "neutral"}>{item.contact_allowed ? "Granted" : "Missing"}</Badge></td>
          <td>{item.resumes_ready ? `${item.resumes_ready} processed` : "—"}</td></tr>)}</tbody></table></div> :
        <Empty title="No candidates match" detail="Change your filters or add a candidate." icon={UserRound} />}
    </section>
  </>;
}

export function CandidateDetail({ candidate, isAdmin, onBack, onEdit, onUpload, onReport, mutate }: {
  candidate: Candidate; isAdmin: boolean; onBack: () => void; onEdit: () => void; onUpload: () => void; onReport: (id: string, tab?: string) => void; mutate: Mutate;
}) {
  const [tab, setTab] = useState("Overview");
  const [confirm, setConfirm] = useState(false);
  const tabs = ["Overview", "Resume", "Interview Plan", "Assessment", "Transcript", "Recording", "Recruiter Notes"];
  const id = candidate.id;
  const [downloadError, setDownloadError] = useState<unknown>();
  async function downloadResume(resume: { id: string; filename: string }) {
    setDownloadError(undefined);
    try {
      const response = await apiResponse(`/candidates/${id}/resume/${resume.id}`);
      const remote = response.headers.get("content-type")?.includes("application/json");
      downloadFile(remote ? (await response.json()).url : await response.blob(), resume.filename);
    } catch (error) {
      setDownloadError(error);
    }
  }
  async function saveConsent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    await mutate(`/candidates/${id}/contact-permission`, {
      contact_allowed: data.has("contact"), adult_tester: data.has("adult"), transcription_allowed: data.has("transcription"), source: data.get("source"),
    });
  }
  return <>
    <Button variant="ghost" className="back-button" onClick={onBack}><ArrowLeft size={16} /> Candidates</Button>
    <PageHeading title={candidate.name} detail={candidate.role || "Candidate profile"}><Button onClick={onEdit}><Pencil size={16} /> Edit profile</Button>
      <Button variant="primary" onClick={onUpload}><Upload size={16} /> Upload resume</Button></PageHeading>
    <div className="tabs" aria-label="Candidate sections">{tabs.map((item) =>
      <button key={item} aria-current={item === tab ? "page" : undefined} onClick={() => setTab(item)}>{item}</button>)}</div>
    {tab === "Overview" && <div className="dashboard-grid section-grid">
      <section className="panel detail-panel"><PanelHead title="Contact details" action={candidate.synthetic ? <Badge tone="violet">Fictional profile</Badge> : undefined} />
        <dl className="definition-list"><dt>Email</dt><dd>{candidate.email || "—"}</dd><dt>Phone</dt><dd>{candidate.phone || "—"}</dd>
          <dt>Experience claim</dt><dd>{candidate.experience || "—"}</dd><dt>Preferred language</dt><dd>{candidate.language}</dd></dl>
        {isAdmin && <div className="form-actions">{confirm ? <><Button onClick={() => setConfirm(false)}>Keep profile</Button>
          <Button variant="danger" onClick={async () => { if (await mutate(`/candidates/${id}`, undefined, "DELETE")) onBack(); }}>Confirm deletion</Button></> :
          <Button variant="danger" onClick={() => setConfirm(true)}>Delete profile</Button>}</div>}
      </section>
      <section className="panel"><PanelHead title="Contact permission" action={<Badge tone={candidate.consent?.contact_allowed ? "green" : "neutral"}>{candidate.consent?.contact_allowed ? "Recorded" : "Missing"}</Badge>} />
        <form className="form-stack panel-pad" onSubmit={saveConsent} key={JSON.stringify(candidate.consent)}>
          <label className="check"><input type="checkbox" name="contact" defaultChecked={candidate.consent?.contact_allowed} /> Permission to contact</label>
          {candidate.synthetic && candidate.phone && <>
            <label className="check"><input type="checkbox" name="adult" defaultChecked={candidate.consent?.adult_tester} /> Verified consenting adult tester</label>
            <label className="check"><input type="checkbox" name="transcription" defaultChecked={candidate.consent?.transcription_allowed} /> Prior permission for transcription and processing</label>
          </>}
          <label>Source of permission<input name="source" minLength={3} maxLength={240} placeholder="How and when permission was obtained" required /></label>
          <Button type="submit">Save permission record</Button>
        </form>
      </section>
    </div>}
    {tab === "Resume" && <section className="panel"><PanelHead title="Resumes" detail="Extraction summarizes self-reported claims." /><ErrorText error={downloadError} />
      {candidate.resumes?.length ? <div className="report-stack">{candidate.resumes.map((item) => <article className="inner-panel" key={item.id}>
        <div className="row-between"><strong>{item.filename}</strong><div className="button-row"><Badge value={item.status} /><Button className="icon-button" aria-label="Download resume" onClick={() => downloadResume(item)}><Download size={16} /></Button></div></div>
        <div className="skill-list">{item.claims?.skills?.map((skill) => <span key={skill}>{skill}</span>)}</div>
        {item.claims?.text && <details><summary>Extracted text</summary><p className="long-text">{item.claims.text}</p></details>}
      </article>)}</div> : <Empty title="No resume uploaded" icon={FileText} action={<Button onClick={onUpload}>Upload resume</Button>} />}
    </section>}
    {tab === "Interview Plan" && <section className="panel"><PanelHead title="Interview plans" detail="Core and resume-specific questions by campaign." />
      {candidate.interviews?.length ? <div className="report-stack">{candidate.interviews.map((item) => <article className="inner-panel" key={item.id}>
        <div className="row-between"><strong>{item.title} · v{item.version}</strong><Badge value={item.state}>{labelForCall(item.state)}</Badge></div>
        <div className="skill-list">{item.plan.comparison.matching_skills.map((skill) => <span key={skill}>{skill}</span>)}</div>
        <ol className="question-list">{[...item.plan.core, ...item.plan.personal].map((q) => <li key={q.id}>{q.prompt}</li>)}</ol>
        {!item.approved_at && item.state === "NOT_STARTED" && <Button onClick={() => mutate(`/interviews/${item.id}/approve`)}><Check size={16} /> Approve interview</Button>}
      </article>)}</div> : <Empty title="No generated interviews" icon={ClipboardList} />}
    </section>}
    {["Assessment", "Transcript", "Recruiter Notes"].includes(tab) && <section className="panel"><PanelHead title={tab} />
      {candidate.interviews?.some((item) => item.report_id) ? <div className="report-stack">{candidate.interviews.filter((item) => item.report_id).map((item) =>
        <div key={item.id} className="inner-panel row-between"><div><strong>{item.title}</strong><p className="muted">{date(item.approved_at)}</p></div>
          <Button onClick={() => item.report_id && onReport(item.report_id, tab)}>Open {tab.toLowerCase()} <ArrowRight size={16} /></Button></div>)}</div> :
        <Empty title="No completed report" detail="Interview evidence appears after processing." icon={FileText} />}
    </section>}
    {tab === "Recording" && <section className="panel"><PanelHead title="Recording" /><Empty title="Audio retention is disabled" detail="Review the retained interview answers in the transcript when transcription consent is present." icon={FileText} /></section>}
  </>;
}
