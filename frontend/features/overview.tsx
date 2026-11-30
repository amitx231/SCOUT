"use client";

import { Activity as ActivityIcon, ArrowDownRight, ArrowRight, CalendarDays, Check, ChevronDown, ClipboardCheck, Clock3,
  FileText, FolderKanban, Phone, Plus, Radio, Users } from "lucide-react";
import { useId, useState } from "react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Button } from "@/components/button";
import { Avatar, Badge, Empty, PageHeading, PanelHead } from "@/components/common";
import { date, dollars, label } from "@/lib/format";
import type { Activity, Call, Stats, Usage } from "@/types/scout";

export const labelForCall = (state: string) => state === "REPORT_READY" ? "Completed" : label(state);
const waves = [10, 18, 23, 11, 18, 32, 43, 22, 16, 33, 56, 28, 19, 37, 69, 45, 23, 61, 86, 48, 24, 55, 76, 33, 18, 41, 59, 25, 14, 33, 22, 16, 9];

function SignalArt() {
  return <div className="signal-art" aria-hidden="true">
    <div className="signal-line">{waves.map((height, index) => <i key={index} style={{ height: `${height}%`, animationDelay: `${index * -0.067}s` }} />)}</div>
  </div>;
}

export function ActivityFeed({ entries, compact = false }: { entries: Activity[]; compact?: boolean }) {
  if (!entries.length) return <Empty title="No activity yet" detail="Campaign, candidate and interview updates appear here." icon={ActivityIcon} />;
  return <ul className="activity-list">{entries.slice(0, compact ? 4 : undefined).map((entry) => {
    const Icon = entry.action.includes("report") ? FileText : entry.action.includes("queued") ? Phone :
      entry.action.includes("approv") ? Check : entry.action.includes("Candidate") ? Users : FolderKanban;
    return <li key={entry.id}><span className="activity-icon"><Icon size={16} /></span><div><strong>{entry.action}</strong>
      <small>{entry.actor ?? "Scout worker"}</small></div><time dateTime={entry.created_at}>{date(entry.created_at)}</time></li>;
  })}</ul>;
}

export function Overview({ name, stats, calls, activity, usage, onGo, onCreate }: {
  name: string; stats?: Stats; calls: Call[]; activity: Activity[]; usage?: Usage; onGo: (page: string) => void; onCreate: () => void;
}) {
  const [period, setPeriod] = useState(7);
  const chartId = useId();
  const metrics = [
    { label: "Total candidates", value: stats?.candidates, icon: Users, tone: "violet", detail: "In this workspace", page: "Candidates" },
    { label: "Active campaigns", value: stats?.active_campaigns, icon: FolderKanban, tone: "blue", detail: "Currently screening", page: "Campaigns" },
    { label: "Pending interviews", value: stats?.pending_interviews, icon: Clock3, tone: "orange", detail: "Planned or in progress", page: "AI Call Center" },
    { label: "Completed interviews", value: stats?.completed_interviews, icon: ClipboardCheck, tone: "green", detail: "Reports generated", page: "Interview Reports" },
  ];
  const chart = stats?.trend.slice(-period) ?? [];
  return <>
    <PageHeading title={`Welcome back, ${name.split(" ")[0] || "recruiter"}`} detail="Here’s what’s happening across your recruitment pipeline.">
      <Button variant="primary" onClick={onCreate}><Plus size={17} /> New campaign</Button>
    </PageHeading>
    <section className="hero">
      <div className="hero-copy"><h2>AI screening calls</h2><p>From resumes to ranked candidates, one phone call at a time.</p>
        <Button className="hero-button" onClick={() => onGo("AI Call Center")}>Open call center <ArrowRight size={16} /></Button>
      </div><SignalArt />
    </section>
    <section className="metrics" aria-label="Recruitment metrics">{metrics.map(({ label: title, value, icon: Icon, tone, detail, page }) =>
      <button className="metric panel" key={title} onClick={() => onGo(page)}>
        <span className={`metric-icon metric-${tone}`}><Icon size={19} /></span><ArrowDownRight className="metric-arrow" size={15} />
        <span className="metric-name">{title}</span><strong>{value ?? "—"}</strong><small>{detail}</small>
      </button>
    )}</section>
    <div className="dashboard-grid">
      <section className="panel chart-panel"><PanelHead title="Interview activity" detail="Completed interviews over time"
        action={<label className="compact-select"><CalendarDays size={15} /><select aria-label="Interview activity period" value={period}
          onChange={(event) => setPeriod(Number(event.target.value))}><option value={7}>Last 7 days</option><option value={3}>Last 3 days</option></select><ChevronDown size={13} /></label>} />
        <div className="chart-plot" role="img" aria-label={`Completed interviews over the last ${period} days`}>
          {chart.length ? <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chart} margin={{ left: -18, right: 12, top: 11, bottom: 0 }}>
              <defs><linearGradient id={chartId} x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="var(--chart)" stopOpacity={0.21} /><stop offset="100%" stopColor="var(--chart)" stopOpacity={0.015} /></linearGradient></defs>
              <CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="4 5" />
              <XAxis dataKey="day" tickFormatter={(value: string) => date(value + "T00:00:00")} tickLine={false} axisLine={false} tick={{ fill: "var(--muted)", fontSize: 11 }} tickMargin={10} />
              <YAxis allowDecimals={false} width={42} domain={[0, (maximum: number) => Math.max(4, maximum)]} tickLine={false} axisLine={false} tick={{ fill: "var(--muted)", fontSize: 11 }} />
              <Tooltip labelFormatter={(value) => date(String(value) + "T00:00:00")} contentStyle={{ borderRadius: 10, borderColor: "var(--line)", background: "var(--surface)" }} />
              <Area type="monotone" dataKey="completed" name="Completed interviews" stroke="var(--chart)" strokeWidth={2.6} fill={`url(#${chartId})`} dot={{ r: 3, strokeWidth: 1.5, fill: "var(--surface)" }} activeDot={{ r: 5 }} />
            </AreaChart>
          </ResponsiveContainer> : <Empty title="No interview data yet" icon={ActivityIcon} />}
        </div>
        <div className="chart-legend"><i /> Completed interviews</div>
      </section>
      <section className="panel activity-panel"><PanelHead title="Recent activity" detail="Latest workspace updates"
        action={<Button variant="ghost" className="icon-button" aria-label="View activity" onClick={() => onGo("Activity")}><ArrowRight size={18} /></Button>} />
        <ActivityFeed entries={activity} compact />
      </section>
    </div>
    <div className="dashboard-grid lower-grid">
      <section className="panel"><PanelHead title="Recent interviews" detail="Screening activity across your campaigns"
        action={<Button onClick={() => onGo("AI Call Center")}>View calls <ArrowRight size={15} /></Button>} />
        {calls.length ? <div className="table-scroll"><table><thead><tr><th>Candidate</th><th>Campaign</th><th>Status</th></tr></thead>
        <tbody>{calls.slice(0, 4).map((call) => <tr key={call.id}><td><div className="table-person"><Avatar name={call.name} />{call.name}</div></td><td>{call.title}</td>
          <td><Badge value={call.state}>{labelForCall(call.state)}</Badge></td></tr>)}</tbody></table></div> :
          <Empty title="No interviews scheduled" icon={Phone} />}
      </section>
      <section className="panel operational"><PanelHead title="Call operations" detail="Usage and recruiter follow-up" />
        <div><span><Radio size={16} /> Calls requiring attention</span><strong>{stats?.attention ?? "—"}</strong></div>
        <div><span><ClipboardCheck size={16} /> Reports awaiting review</span><strong>{stats?.awaiting_review ?? "—"}</strong></div>
        <div><span><Phone size={16} /> Trial credits reserved</span><strong>{dollars(usage?.reserved)}</strong></div>
      </section>
    </div>
  </>;
}
