import { useRef, useState } from "react";
import { UploadCloud, FileText, Sparkles, ScanSearch, Download, ShieldCheck, AlertTriangle, Quote, FileWarning, Database } from "lucide-react";
import { api, humanize, when } from "../../api";
import { Btn, Card, Empty, Field, Hash, Status, useToast } from "../../ui";
import { Typewriter } from "../../fx";
import { useLoan, canAct, RoleNote } from "../LoanDetail";
import { makePdf, sha256Hex, syntheticDoc } from "./pdf";

const TYPES = [
  { v: "income_proof", label: "Income proof", checks: "monthly income vs application" },
  { v: "bank_statement", label: "Bank statement", checks: "closing balance" },
  { v: "loan_agreement", label: "Loan agreement", checks: "loan amount & tenure vs application" },
];

export default function Documents() {
  const { loan, role, act } = useLoan();
  const [type, setType] = useState("income_proof");
  const [file, setFile] = useState<File | null>(null);
  const [drag, setDrag] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const mayUpload = canAct(role, "borrower", "lender");
  const toast = useToast();

  function pick(f?: File | null) {
    if (!f) return;
    if (!/\.pdf$/i.test(f.name) && f.type !== "application/pdf") return toast({ kind: "err", title: "PDF only", body: "IPFS storage accepts sample PDFs only." });
    if (f.size > 5 * 1024 * 1024) return toast({ kind: "err", title: "Too large", body: "Documents must be 5 MB or smaller." });
    setFile(f);
  }
  async function upload(f: File | Blob, name: string) {
    const form = new FormData();
    form.append("file", f, name);
    await act("Document upload", () => api(`/loans/${loan.loan_id}/documents/upload?document_type=${type}`, { form }), {
      success: "Document pinned to IPFS & analysed",
    });
    setFile(null);
  }
  async function generate(mismatch: boolean) {
    const d = syntheticDoc(type, loan, mismatch);
    await upload(makePdf(d.lines), d.name);
  }

  return (
    <div className="grid-1-2">
      <Card title="Add a supporting document" icon={<UploadCloud size={18} />} sub="Stored on IPFS (Helia UnixFS) · analysed by the GenAI pipeline">
        {!mayUpload ? <RoleNote roles={["borrower", "lender"]} /> : (
          <>
            <Field label="Document type" hint={"Checks " + TYPES.find((t) => t.v === type)!.checks}>
              <select value={type} onChange={(e) => setType(e.target.value)}>
                {TYPES.map((t) => <option key={t.v} value={t.v}>{t.label}</option>)}
              </select>
            </Field>
            <div className={"dropzone " + (drag ? "drag" : "")}
              onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files[0]); }}
              onClick={() => inputRef.current?.click()}>
              <UploadCloud size={28} />
              <b>{file ? file.name : "Drop a PDF here or click to browse"}</b>
              <small>{file ? `${(file.size / 1024).toFixed(1)} KB · ready` : "Synthetic sample PDFs only · up to 5 MB"}</small>
              <input ref={inputRef} type="file" accept="application/pdf,.pdf" hidden onChange={(e) => pick(e.target.files?.[0])} />
            </div>
            <Btn disabled={!file} onClick={() => upload(file!, file!.name)}><UploadCloud size={16} /> Upload & analyse</Btn>
            <div className="divider"><span>or generate a synthetic PDF in your browser</span></div>
            <div className="row-actions wrap">
              <Btn variant="ok" onClick={() => generate(false)}><Sparkles size={15} /> Matching document</Btn>
              <Btn variant="danger" onClick={() => generate(true)}><FileWarning size={15} /> Mismatched document</Btn>
            </div>
            <p className="muted small">“Mismatched” deliberately states different figures so you can watch the deterministic validator flag the discrepancy.</p>
            {loan.status === "SUBMITTED" && !loan.documents.length && (
              <p className="hint-box"><Database size={14} /> The smart contract only allows assessment after a document reference is recorded, so upload before running the AI risk score.</p>
            )}
          </>
        )}
      </Card>
      <div className="stack">
        {loan.documents.length === 0 ? (
          <Card title="Documents" icon={<FileText size={18} />}><Empty icon={<FileText />}>No documents yet.</Empty></Card>
        ) : (
          loan.documents.map((d: any) => <DocCard key={d.document_id} doc={d} />)
        )}
      </div>
    </div>
  );
}

function DocCard({ doc }: { doc: any }) {
  const { loan, role } = useLoan();
  const [analysis, setAnalysis] = useState<any>(null);
  const [scanning, setScanning] = useState(false);
  const [verify, setVerify] = useState<{ ok: boolean; hash: string } | null>(null);
  const [meta, setMeta] = useState<any>(null);
  const [fileUrl, setFileUrl] = useState<string | null>(null);
  const toast = useToast();
  const mayAnalyze = role !== "admin";

  async function analyze() {
    setScanning(true);
    const started = Date.now();
    try {
      const [res, m] = await Promise.all([
        api(`/loans/${loan.loan_id}/documents/analyze?document_id=${doc.document_id}`, { method: "POST" }),
        api(`/documents/${doc.document_id}/metadata`),
      ]);
      await new Promise((r) => setTimeout(r, Math.max(0, 1100 - (Date.now() - started))));
      setAnalysis(res);
      setMeta(m);
    } finally {
      setScanning(false);
    }
  }
  async function retrieve() {
    const blob: Blob = await api(`/documents/${doc.document_id}`, { raw: true });
    const h = await sha256Hex(blob);
    setVerify({ ok: h === doc.content_hash, hash: h });
    toast(h === doc.content_hash
      ? { kind: "ok", title: "Retrieved from IPFS by CID", body: "SHA-256 of the downloaded bytes matches the stored content hash." }
      : { kind: "err", title: "Hash mismatch", body: "Downloaded bytes do not match the recorded content hash." });
    if (fileUrl) URL.revokeObjectURL(fileUrl);
    setFileUrl(URL.createObjectURL(blob));
  }

  return (
    <Card className={"doc-card " + (scanning ? "scanning" : "")} title={doc.filename} icon={<FileText size={18} />}
      sub={<>validation <Status value={doc.analysis_status || "PENDING"} /></>}
      actions={<>
        <Btn small variant="ghost" onClick={retrieve}><Download size={14} /> Retrieve & verify</Btn>
        {mayAnalyze && <Btn small variant="violet" onClick={analyze}><ScanSearch size={14} /> {analysis ? "Re-open" : "View"} GenAI analysis</Btn>}
      </>}>
      <div className="scanline" />
      <div className="doc-meta">
        <Hash value={doc.cid} label="CID" n={12} />
        <Hash value={doc.content_hash} label="SHA-256" n={10} />
        <Hash value={doc.document_id} label="doc" n={8} />
      </div>
      {verify && (
        <div className={"verify-line " + (verify.ok ? "ok" : "bad")}>
          {verify.ok ? <ShieldCheck size={15} /> : <AlertTriangle size={15} />}
          {verify.ok ? "Integrity verified in your browser: recomputed SHA-256 equals the stored hash." : `Mismatch: recomputed ${verify.hash.slice(0, 16)}…`}
          {fileUrl && <a className="link" href={fileUrl} download={doc.filename}><Download size={13} /> Save PDF</a>}
        </div>
      )}
      {scanning && <div className="scan-status"><Sparkles size={14} /> Extracting text · grounding fields in quotes · comparing with the application…</div>}
      {analysis && !scanning && (
        <div className="analysis">
          <div className="analysis-head">
            <Status value={analysis.validation_status} />
            <span className="muted">{humanize(analysis.document_type)}</span>
            <div className="confidence"><span>confidence</span><div className="meter"><i className={analysis.confidence >= 0.75 ? "ok" : analysis.confidence >= 0.5 ? "warn" : "bad"} style={{ width: analysis.confidence * 100 + "%" }} /></div><b>{Math.round(analysis.confidence * 100)}%</b></div>
          </div>
          <div className="extracted">
            {Object.keys(analysis.extracted_fields).length === 0 && <span className="muted">No fields could be grounded in the document text.</span>}
            {Object.entries(analysis.extracted_fields).map(([k, v]: any) => (
              <div key={k} className="xfield"><small>{humanize(k)}</small><b>{typeof v === "number" ? v.toLocaleString("en-IN") : String(v)}</b></div>
            ))}
            {analysis.missing_fields.map((m: string) => <div key={m} className="xfield missing"><small>{humanize(m)}</small><b>missing</b></div>)}
          </div>
          {analysis.evidence.length > 0 && (
            <div className="evidence">
              {analysis.evidence.map((e: any, i: number) => (
                <blockquote key={i}><Quote size={13} /> <span>“{e.quote}”</span> <small>{humanize(e.field)} · page {e.page}</small></blockquote>
              ))}
            </div>
          )}
          {analysis.discrepancies.length > 0 && (
            <ul className="discrepancies">
              {analysis.discrepancies.map((d: string, i: number) => <li key={i}><AlertTriangle size={13} /> {d}</li>)}
            </ul>
          )}
          <div className="summary"><Sparkles size={14} /> <Typewriter text={analysis.summary} /></div>
          <p className="muted small">GenAI output is advisory. Approvals, escrow release and repayments are enforced by deterministic code and the contract, never by the language model.{meta ? ` Uploaded by ${meta.uploaded_by} at ${when(meta.uploaded_at)}.` : ""}</p>
        </div>
      )}
    </Card>
  );
}
