"use client";

import { createContext, useContext, useEffect, useRef, type ReactNode } from "react";
import { AlertCircle, CircleHelp, X, type LucideIcon } from "lucide-react";
import { Button } from "./button";
import { initials, label, statusTone } from "@/lib/format";

export function Badge({ value, tone, children }: { value?: string | null; tone?: string; children?: ReactNode }) {
  return <span className={`badge tone-${tone ?? statusTone(value)}`}><i />{children ?? label(value)}</span>;
}
export function Avatar({ name, size = "" }: { name: string; size?: string }) {
  const color = (name.charCodeAt(0) || 0) % 5;
  return <span className={`avatar avatar-${color} ${size}`} aria-hidden="true">{initials(name)}</span>;
}
export function Empty({ title, detail, icon: Icon = CircleHelp, action }: { title: string; detail?: string; icon?: LucideIcon; action?: ReactNode }) {
  return <div className="empty"><div className="empty-icon"><Icon size={21} /></div><strong>{title}</strong>{detail && <p>{detail}</p>}{action}</div>;
}
export function ErrorText({ error }: { error: unknown }) {
  if (!error) return null;
  return <p className="error-text" role="alert"><AlertCircle size={16} />{error instanceof Error ? error.message : String(error)}</p>;
}
export const NoticeContext = createContext<string | undefined>(undefined);

export function Modal({ title, detail, onClose, children }: { title: string; detail?: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const notice = useContext(NoticeContext);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return <dialog ref={ref} className="modal" aria-label={title} onCancel={(event) => { event.preventDefault(); onClose(); }}>
    <div className="modal-head"><div><h2>{title}</h2>{detail && <p>{detail}</p>}</div>
      <Button variant="ghost" className="icon-button" onClick={onClose} aria-label="Close"><X size={19} /></Button></div>
    {children}<ErrorText error={notice} />
  </dialog>;
}
export function PageHeading({ title, detail, children }: { title: string; detail: string; children?: ReactNode }) {
  return <div className="page-heading"><div><h1>{title}</h1><p>{detail}</p></div><div className="heading-actions">{children}</div></div>;
}
export function PanelHead({ title, detail, action }: { title: string; detail?: string; action?: ReactNode }) {
  return <div className="panel-head"><div><h2>{title}</h2>{detail && <p>{detail}</p>}</div>{action}</div>;
}
