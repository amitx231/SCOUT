"use client";

import { useState, type FormEvent } from "react";
import { ArrowLeft, ArrowRight, CheckCircle2, Download, FileSpreadsheet, Upload } from "lucide-react";
import { Button } from "@/components/button";
import { ErrorText, PageHeading, PanelHead } from "@/components/common";
import { apiResponse, downloadFile, write } from "@/lib/api";

type ImportResult = { created: string[]; duplicates: number };

export function BulkImport({ onBack, onImported }: { onBack: () => void; onImported: () => Promise<void> }) {
  const [file, setFile] = useState<File>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [result, setResult] = useState<ImportResult>();

  async function template() {
    setError(undefined);
    try {
      const response = await apiResponse("/candidates/import/template");
      downloadFile(await response.blob(), "scout-candidates-template.xlsx");
    } catch (err) {
      setError(err);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || busy) return;
    setError(undefined);
    setResult(undefined);
    const form = event.currentTarget;
    const fields = new FormData(form);
    const data = new FormData();
    data.set("file", file);
    setBusy(true);
    try {
      const imported = await write<ImportResult>(`/candidates/import?fictional=${fields.has("fictional")}`, data);
      setResult(imported);
      form.reset();
      setFile(undefined);
      await onImported();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return <>
    <Button variant="ghost" className="back-button" onClick={onBack}><ArrowLeft size={16} /> Candidates</Button>
    <PageHeading title="Bulk import candidates" detail="Upload an Excel or CSV file to create candidate profiles from its rows.">
      <Button onClick={template}><Download size={16} /> Download Excel template</Button>
    </PageHeading>
    <div className="dashboard-grid import-grid">
      <section className="panel"><PanelHead title="Upload candidate spreadsheet" detail="Excel (.xlsx) or CSV · Up to 200 candidates and 500 KB" />
        <form className="form-stack panel-pad" onSubmit={submit}>
          <label className="upload-box">
            <FileSpreadsheet size={26} />
            <strong>Choose a spreadsheet</strong>
            <input type="file" name="file" accept=".xlsx,.csv" required disabled={busy} onChange={(event) => {
              setFile(event.target.files?.[0]);
              setError(undefined);
              setResult(undefined);
            }} />
          </label>
          <label className="check"><input type="checkbox" name="fictional" disabled={busy} /> All profiles in this file are fictional</label>
          <Button variant="primary" type="submit" disabled={!file || busy}><Upload size={16} /> {busy ? "Importing…" : "Import candidates"}</Button>
          <ErrorText error={error} />
          {result && <div className="inner-panel import-result" role="status">
            <CheckCircle2 size={19} /><div>
              <strong>{result.created.length} {result.created.length === 1 ? "candidate" : "candidates"} imported</strong>
              <p>{result.duplicates} {result.duplicates === 1 ? "duplicate" : "duplicates"} skipped</p>
            </div>
            <Button type="button" onClick={onBack}>View candidates <ArrowRight size={15} /></Button>
          </div>}
        </form>
      </section>
      <section className="panel detail-panel"><PanelHead title="Prepare your sheet" />
        <ol className="import-steps">
          <li>Put column headings above the candidate rows in the first worksheet.</li>
          <li>Use <strong>Full Name</strong> or <strong>Candidate Name</strong>. Separate First Name and Last Name columns also work in Excel.</li>
          <li>Add email, mobile number, role, experience and preferred language where available.</li>
          <li>Enter <strong>Yes</strong> or <strong>No</strong> for contact permission. A blank Excel cell is treated as no permission. An import never queues a call.</li>
        </ol>
      </section>
    </div>
  </>;
}
