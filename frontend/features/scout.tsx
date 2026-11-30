"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, useSyncExternalStore, type FormEvent } from "react";
import {
  Activity, ArrowDown, ArrowRight, Bell, Check, ChevronDown, ChevronRight, CircleHelp, Command, FileText,
  FolderKanban, LayoutGrid, LogOut, Menu, Moon, Phone, Search, Settings, Sun, Trophy, Users, X,
} from "lucide-react";
import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/button";
import { Avatar, Badge, Empty, ErrorText, Modal, NoticeContext, PageHeading, PanelHead } from "@/components/common";
import { api, ApiError, setWorkspace, write } from "@/lib/api";
import { label } from "@/lib/format";
import type { Activity as ActivityEntry, Call, Campaign, Candidate, Me, Provider, Ranking, Report, Stats, Usage } from "@/types/scout";
import { ActivityFeed, Overview } from "./overview";
import { AuthShell, Brand, useScoutTheme } from "./auth-shell";
import { createClient } from "@/utils/supabase/client";
import { hasSupabaseSession } from "@/utils/supabase/config";
import { CampaignForm, CandidateForm, LoginForm, UploadForm } from "./forms";
import { BulkImport } from "./bulk-import";
import { CampaignDetail, CampaignList, CandidateDetail, CandidateList } from "./recruitment";
import { CallCenter, Rankings, ReportDetail, ReportList } from "./interviews";

const navigation = [
  { name: "Overview", key: "overview", icon: LayoutGrid },
  { name: "Campaigns", key: "campaigns", icon: FolderKanban },
  { name: "Candidates", key: "candidates", icon: Users },
  { name: "AI Call Center", key: "calls", icon: Phone },
  { name: "Interview Reports", key: "reports", icon: FileText },
  { name: "Candidate Rankings", key: "rankings", icon: Trophy },
  { name: "Activity", key: "activity", icon: Activity },
  { name: "Settings", key: "settings", icon: Settings },
];

function getRoute() { return window.location.hash.slice(1) || "overview"; }
function initialRoute() { return "overview"; }
function subscribe(callback: () => void) {
  window.addEventListener("hashchange", callback);
  return () => window.removeEventListener("hashchange", callback);
}
function go(page: string, id?: string, tab?: string) {
  const key = navigation.find((item) => item.name === page || item.key === page)?.key ?? "overview";
  window.location.hash = [key, id, tab ? encodeURIComponent(tab) : undefined].filter(Boolean).join("/");
  window.scrollTo({ top: 0 });
}
function fixedTab(value?: string) {
  return value === "Transcript" ? "Transcript" : value === "Recruiter%20Notes" ? "Recruiter Notes" : "Assessment";
}

function SettingsPage({ user, provider, onTheme, onLogout, onCreateWorkspace, mutate }: {
  user: { id: string; name: string; role: string }; provider?: Provider; onTheme: () => void; onLogout: () => void; onCreateWorkspace: () => void;
  mutate: (path: string, payload?: unknown, method?: string) => Promise<boolean>;
}) {
  const [confirm, setConfirm] = useState(false);
  async function invite(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    if (await mutate("/workspaces/members", { user_id: fields.get("user"), role: fields.get("role") })) form.reset();
  }
  return <>
    <PageHeading title="Settings" detail="Manage your workplace account and Scout preferences." />
    <div className="dashboard-grid section-grid">
      <section className="panel detail-panel"><PanelHead title="Workspace" /><dl className="definition-list"><dt>Name</dt><dd>{user.name}</dd><dt>Your role</dt><dd>{label(user.role)}</dd><dt>Provider</dt><dd>{label(provider?.default)}</dd></dl>
        <div className="button-row"><Button onClick={onCreateWorkspace}>Create workspace</Button><Button onClick={onTheme}><Moon size={16} /> Toggle theme</Button><Button onClick={onLogout}><LogOut size={16} /> Sign out</Button></div>
      </section>
      {user.role === "admin" && <section className="panel detail-panel"><PanelHead title="Data retention" /><p>Apply the configured retention period to eligible candidate profiles and linked private records.</p>
        {confirm ? <div className="button-row"><Button onClick={() => setConfirm(false)}>Cancel</Button><Button variant="danger" onClick={async () => { if (await mutate("/retention/run")) setConfirm(false); }}>Confirm deletion</Button></div> :
          <Button onClick={() => setConfirm(true)}>Run retention cleanup</Button>}
      </section>}
    </div>
    {user.role === "admin" && <section className="panel"><PanelHead title="Workspace members" detail="Add an existing Scout profile or update its role." />
      <form className="form-stack panel-pad" onSubmit={invite}><div className="form-grid"><label>User ID<input name="user" required /></label>
        <label>Role<select name="role"><option value="recruiter">Recruiter</option><option value="admin">Administrator</option></select></label></div>
      <Button type="submit">Save member</Button></form></section>}
  </>;
}

function Dashboard({ hosted }: { hosted: boolean }) {
  const queryClient = useQueryClient();
  const router = useRouter();
  const route = useSyncExternalStore(subscribe, getRoute, initialRoute);
  const [key, detailId, initialReportTab] = route.split("/");
  const current = navigation.find((item) => item.key === key) ?? navigation[0];
  const [workspaceId, setActiveWorkspace] = useState("");
  const [modal, setModal] = useState("");
  const [notice, setNotice] = useState<{ message: string; error?: boolean }>();
  const [sidebar, setSidebar] = useState(false);
  const [search, setSearch] = useState("");
  const [rankCampaign, setRankCampaign] = useState("");
  const [rankVersion, setRankVersion] = useState("");
  const [rankMode, setRankMode] = useState("simulated");
  const { theme, toggleTheme } = useScoutTheme();
  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault(); setSearch(""); setModal("search");
      }
    }
    function expired() {
      queryClient.clear(); setWorkspace(""); setActiveWorkspace("");
      if (hosted) { router.replace("/login"); router.refresh(); }
    }
    window.addEventListener("keydown", shortcut);
    window.addEventListener("scout-session-expired", expired);
    return () => { window.removeEventListener("keydown", shortcut); window.removeEventListener("scout-session-expired", expired); };
  }, [queryClient, hosted, router]);
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(undefined), notice.error ? 9000 : 4200);
    return () => clearTimeout(timer);
  }, [notice]);
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<Me>("/me"), retry: false, staleTime: 60000 });
  const auth = useQuery({ queryKey: ["auth-config"], queryFn: () => api<{ local_demo: boolean; hosted_worker?: boolean }>("/auth/config"), retry: false, staleTime: 60000 });
  const space = me.data?.workspaces.find((item) => item.id === workspaceId) ?? me.data?.workspaces[0];
  const enabled = Boolean(space);
  const org = space?.id ?? "";
  const query = <T,>(path: string, active = true, interval?: number) => ({
    queryKey: [org, path], queryFn: () => api<T>(path), enabled: enabled && active, refetchInterval: interval,
  });
  const importing = current.key === "candidates" && detailId === "import";
  const relevantCandidates = (current.key === "candidates" && !importing) || current.key === "campaigns" || modal === "search";
  useQuery({
    queryKey: [org, "advance-jobs"],
    enabled: enabled && auth.data?.hosted_worker === true,
    queryFn: async () => {
      const result = await write<{ pending: boolean; processed: boolean }>("/jobs/advance");
      if (result.processed) {
        void queryClient.invalidateQueries({ predicate: (query) => query.queryKey[0] === org && query.queryKey[1] !== "advance-jobs" });
      }
      return result;
    },
    refetchInterval: (query) => query.state.data?.pending ? 2500 : false,
  });
  const campaigns = useQuery(query<Campaign[]>("/campaigns", ["campaigns", "rankings"].includes(current.key) || modal === "search"));
  const candidates = useQuery(query<Candidate[]>("/candidates", relevantCandidates, current.key === "candidates" ? 6000 : undefined));
  const stats = useQuery(query<Stats>("/dashboard/stats", current.key === "overview" || modal === "alerts", 7000));
  const calls = useQuery(query<Call[]>("/calls", ["overview", "calls"].includes(current.key), 4000));
  const updates = useQuery(query<ActivityEntry[]>("/activity", ["overview", "activity"].includes(current.key), 7000));
  const usage = useQuery(query<Usage>("/usage", ["overview", "calls"].includes(current.key), 7000));
  const provider = useQuery(query<Provider>("/providers/status", ["calls", "settings"].includes(current.key)));
  const campaign = useQuery(query<Campaign>(`/campaigns/${detailId}`, current.key === "campaigns" && Boolean(detailId), 5000));
  const candidate = useQuery(query<Candidate>(`/candidates/${detailId}`, current.key === "candidates" && Boolean(detailId) && !importing, 4500));
  const reports = useQuery(query<Report[]>("/reports", current.key === "reports" && !detailId, 6500));
  const report = useQuery(query<Report>(`/reports/${detailId}`, current.key === "reports" && Boolean(detailId)));
  const selectedCampaign = rankCampaign || campaigns.data?.find((item) => item.status === "active")?.id || campaigns.data?.[0]?.id || "";
  const ranking = useQuery(query<Ranking>(`/campaigns/${selectedCampaign}/rankings?mode=${rankMode}${rankVersion ? `&version=${rankVersion}` : ""}`,
    current.key === "rankings" && Boolean(selectedCampaign), 6500));
  const reload = useCallback(async () => { await queryClient.invalidateQueries({ queryKey: ["me"] }); }, [queryClient]);
  async function mutate(path: string, payload?: unknown, method?: string) {
    setNotice(undefined);
    try {
      const result = await write<{ removed?: number; job_id?: string }>(path, payload, method);
      await queryClient.invalidateQueries({ queryKey: [org] });
      setNotice({ message: result?.removed !== undefined ? `Removed ${result.removed} candidate profiles` : result?.job_id ? "Interview generation queued" : "Workspace updated" });
      return true;
    } catch (error) {
      setNotice({ message: (error as Error).message, error: true });
      return false;
    }
  }
  function onGo(page: string, id?: string, tab?: string) { setSidebar(false); setModal(""); go(page, id, tab); }
  async function signOut() {
    try {
      if (hosted && hasSupabaseSession(document.cookie.split(";").map((value) => ({ name: value.trim().split("=")[0] })))) {
        const { error } = await createClient().auth.signOut({ scope: "local" });
        if (error) throw error;
      }
      await write("/auth/logout");
      if (hosted) { queryClient.clear(); router.replace("/login"); router.refresh(); return; }
      queryClient.clear(); setWorkspace(""); setActiveWorkspace(""); setModal(""); go("overview");
    } catch (error) { setNotice({ message: (error as Error).message, error: true }); }
  }
  async function createWorkspace(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    try {
      const newSpace = await write<{ id: string }>("/workspaces", { name: fields.get("workspace"), display_name: fields.get("name") });
      setWorkspace(newSpace.id); setActiveWorkspace(newSpace.id); await reload(); setModal("");
    } catch (err) { setNotice({ message: (err as Error).message, error: true }); }
  }
  const workspaceForm = <form className="form-stack" onSubmit={createWorkspace}>
    <label>Your name<input name="name" minLength={2} defaultValue={me.data?.name} required /></label>
    <label>Workspace name<input name="workspace" minLength={2} required /></label>
    <Button variant="primary" type="submit">Create workspace</Button>
  </form>;

  if (me.isPending) return <div className="loading-screen"><Brand /><span>Loading Scout…</span></div>;
  if (!me.data) {
    const error = me.error instanceof ApiError && me.error.status === 401 ? auth.error : me.error;
    return <AuthShell><h1>Sign in to Scout</h1><p>Access your recruitment workspace.</p>
      {hosted ? <Button asChild variant="primary"><Link href="/login">Go to sign in</Link></Button> :
        <LoginForm local={auth.data?.local_demo === true} onLogin={reload} />}
      <ErrorText error={error} />
    </AuthShell>;
  }
  if (!space) return <main className="loading-screen"><Brand /><div className="panel setup-panel"><h1>Create your workspace</h1>{workspaceForm}
    <ErrorText error={notice?.error && notice.message} /><Button variant="ghost" onClick={signOut}>Sign out</Button></div></main>;

  const errors = [campaigns, candidates, stats, calls, updates, usage, provider, campaign, candidate, reports, report, ranking]
    .filter((entry) => entry.fetchStatus !== "idle" || entry.error).find((result) => result.error)?.error;
  const close = () => { setModal(""); setNotice(undefined); };
  const searchTerms = search.trim().toLowerCase();
  const matches = [
    ...navigation.filter((item) => item.name.toLowerCase().includes(searchTerms)).map((item) => ({ title: item.name, kind: "Page", open: () => onGo(item.key) })),
    ...(candidates.data ?? []).filter((item) => item.name.toLowerCase().includes(searchTerms)).map((item) => ({ title: item.name, kind: "Candidate", open: () => onGo("candidates", item.id) })),
    ...(campaigns.data ?? []).filter((item) => item.title.toLowerCase().includes(searchTerms)).map((item) => ({ title: item.title, kind: "Campaign", open: () => onGo("campaigns", item.id) })),
  ].slice(0, 12);

  return <NoticeContext.Provider value={notice?.error ? notice.message : undefined}><div className="workspace-shell">
    {sidebar && <button className="scrim" aria-label="Close navigation" onClick={() => setSidebar(false)} />}
    <aside className={`side ${sidebar ? "side-open" : ""}`}>
      <button className="brand-link" onClick={() => onGo("overview")} aria-label="Scout home"><Brand /></button>
      <div className="workspace-switch"><span className="workspace-square">{space.name.slice(0, 1).toUpperCase()}</span><span><strong>{space.name}</strong><small>Recruitment workspace</small></span>
        <ChevronDown size={15} /><select aria-label="Workspace" value={space.id} onChange={(event) => {
          setWorkspace(event.target.value); setActiveWorkspace(event.target.value); setRankCampaign(""); setRankVersion(""); onGo("overview");
        }}>{me.data.workspaces.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></div>
      <nav aria-label="Main navigation"><span className="nav-heading">WORKSPACE</span>{navigation.slice(0, 6).map(({ key, name, icon: Icon }) =>
        <a href={`#${key}`} aria-current={current.key === key ? "page" : undefined} onClick={() => setSidebar(false)} key={key}><Icon size={18} /><span>{name}</span></a>)}
        <span className="nav-heading nav-secondary">MANAGE</span>{navigation.slice(6).map(({ key, name, icon: Icon }) =>
          <a href={`#${key}`} aria-current={current.key === key ? "page" : undefined} onClick={() => setSidebar(false)} key={key}><Icon size={18} /><span>{name}</span></a>)}
      </nav>
      <div className="side-bottom"><div className="side-help"><CircleHelp size={17} /><button className="text-button" onClick={() => setModal("help")}>Help & documentation</button></div>
        <div className="side-account"><Avatar name={space.display_name} /><span><strong>{space.display_name}</strong><small>{space.role === "admin" ? "Workspace admin" : "Recruiter"}</small></span>
          <Button variant="ghost" className="icon-button" aria-label="Sign out" onClick={signOut}><LogOut size={16} /></Button></div></div>
    </aside>
    <div className="workspace-main">
      <header className="topbar"><div className="crumb"><Button variant="ghost" className="icon-button menu-toggle" aria-label="Open navigation" onClick={() => setSidebar(true)}><Menu size={20} /></Button>
        <span>Workspace</span><ChevronRight size={14} /><strong>{current.name}</strong></div>
        <div className="top-actions">{me.data.local_demo && <span className="desktop-mode"><Badge tone="violet">Simulation mode</Badge></span>}<button className="top-search" onClick={() => { setSearch(""); setModal("search"); }}><Search size={16} />
          <span>Search anything…</span><kbd><Command size={12} /> K</kbd></button>
          <Button variant="ghost" className="icon-button" aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            onClick={toggleTheme}>{theme === "dark" ? <Sun size={19} /> : <Moon size={18} />}</Button>
          <Button variant="ghost" className="icon-button notification" aria-label="Notifications" onClick={() => setModal("alerts")}><Bell size={19} />
            {(stats.data?.attention || stats.data?.awaiting_review) ? <i /> : null}</Button>
          <button className="account-button" onClick={() => onGo("settings")} aria-label="Account settings"><Avatar name={space.display_name} /></button></div>
      </header>
      <main className="main-content" id="main">
        {errors && <ErrorText error={errors} />}
        <div className="page-transition" key={route}>
          {current.key === "overview" && <Overview name={space.display_name} stats={stats.data} calls={calls.data ?? []} activity={updates.data ?? []}
            usage={usage.data} onGo={onGo} onCreate={() => setModal("campaign-create")} />}
          {current.key === "campaigns" && (detailId ? campaign.data && <CampaignDetail campaign={campaign.data} candidates={candidates.data ?? []}
            onBack={() => onGo("campaigns")} onEdit={() => setModal("campaign-edit")} onCandidate={(id) => onGo("candidates", id)} mutate={mutate} /> :
            <CampaignList campaigns={campaigns.data ?? []} onOpen={(id) => onGo("campaigns", id)} onCreate={() => setModal("campaign-create")} />)}
          {importing && <BulkImport onBack={() => onGo("candidates")} onImported={async () => {
            await queryClient.invalidateQueries({ queryKey: [org] });
          }} />}
          {current.key === "candidates" && !importing && (detailId ? candidate.data && <CandidateDetail candidate={candidate.data} isAdmin={space.role === "admin"}
            onBack={() => onGo("candidates")} onEdit={() => setModal("candidate-edit")} onUpload={() => setModal("resume")}
            onReport={(id, tab) => onGo("reports", id, tab)} mutate={mutate} /> :
            <CandidateList candidates={candidates.data ?? []} onOpen={(id) => onGo("candidates", id)} onCreate={() => setModal("candidate-create")} onImport={() => onGo("candidates", "import")} />)}
          {current.key === "calls" && <CallCenter calls={calls.data ?? []} usage={usage.data} provider={provider.data} onCandidate={(id) => onGo("candidates", id)} mutate={mutate} />}
          {current.key === "reports" && (detailId ? report.data && <ReportDetail report={report.data} onBack={() => onGo("reports")}
            mutate={mutate} initialTab={fixedTab(initialReportTab)} /> : <ReportList reports={reports.data ?? []} onOpen={(id) => onGo("reports", id)} />)}
          {current.key === "rankings" && <Rankings campaigns={campaigns.data ?? []} campaign={selectedCampaign} mode={rankMode}
            onMode={(mode) => { setRankMode(mode); setRankVersion(""); }} version={rankVersion} onVersion={setRankVersion}
            onCampaign={(id) => { setRankCampaign(id); setRankVersion(""); }} ranking={ranking.data} onOpen={(id) => onGo("reports", id)} />}
          {current.key === "activity" && <><PageHeading title="Activity" detail="Review the latest actions in this workspace." />
            <section className="panel"><PanelHead title="Activity log" /><ActivityFeed entries={updates.data ?? []} /></section></>}
          {current.key === "settings" && <SettingsPage user={space} provider={provider.data} onTheme={toggleTheme} onLogout={signOut} onCreateWorkspace={() => setModal("workspace")} mutate={mutate} />}
          {detailId && (candidate.isFetching || campaign.isFetching || report.isFetching) && !candidate.data && !campaign.data && !report.data &&
            <p className="muted" role="status">Loading details…</p>}
        </div>
        <footer className="workspace-footer"><span>Scout</span><Link href="/credits">Design credits</Link></footer>
      </main>
    </div>
    {(modal === "campaign-create" || modal === "campaign-edit") && <CampaignForm onClose={close} mutate={mutate} campaign={modal === "campaign-edit" ? campaign.data : undefined} />}
    {(modal === "candidate-create" || modal === "candidate-edit") && <CandidateForm onClose={close} mutate={mutate} candidate={modal === "candidate-edit" ? candidate.data : undefined} />}
    {modal === "resume" && <UploadForm onClose={close} mutate={mutate} candidateId={detailId} />}
    {modal === "workspace" && <Modal title="Create workspace" onClose={close}>{workspaceForm}</Modal>}
    {modal === "search" && <Modal title="Search Scout" onClose={close}><label className="search-box command-search"><Search size={18} />
      <input autoFocus placeholder="Find a page, candidate, or campaign…" value={search} onChange={(event) => setSearch(event.target.value)} /></label>
      {matches.length ? <ul className="command-results">{matches.map((item) => <li key={`${item.kind}:${item.title}`}>
        <button onClick={item.open}><span>{item.title}<small>{item.kind}</small></span><ArrowRight size={15} /></button></li>)}</ul> : <Empty title="No matches" icon={Search} />}</Modal>}
    {modal === "alerts" && <Modal title="Notifications" onClose={close}><div className="report-stack compact">
      <button className="inner-panel row-between" onClick={() => onGo("calls")}>Calls requiring attention <Badge tone="amber">{stats.data?.attention ?? "—"}</Badge></button>
      <button className="inner-panel row-between" onClick={() => onGo("reports")}>Reports awaiting review <Badge tone="violet">{stats.data?.awaiting_review ?? "—"}</Badge></button>
    </div></Modal>}
    {modal === "help" && <Modal title="Scout workflow" onClose={close}><ol className="question-list">
      <li>Create a campaign and add fictional candidates.</li><li>Upload resumes, generate plans, and approve the campaign and interviews.</li>
      <li>Record contact permission, then queue simulations or configured trial calls.</li><li>Open reports to inspect evidence and record recruiter review.</li>
    </ol><Button onClick={() => onGo("campaigns")}>Go to campaigns <ArrowDown size={16} /></Button></Modal>}
    {notice && <div className={`toast ${notice.error ? "toast-error" : ""}`} role={notice.error ? "alert" : "status"}>{notice.error ? <CircleHelp size={17} /> : <Check size={17} />}
      {notice.message}<Button variant="ghost" className="icon-button" onClick={() => setNotice(undefined)} aria-label="Dismiss"><X size={15} /></Button></div>}
  </div></NoticeContext.Provider>;
}

export function Scout({ hosted }: { hosted: boolean }) {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 1500, refetchOnWindowFocus: false } } }));
  return <QueryClientProvider client={client}><Dashboard hosted={hosted} /></QueryClientProvider>;
}
