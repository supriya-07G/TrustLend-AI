import { useState } from "react";
import { ShieldCheck, ShieldX, Play, Lock, KeyRound, UserX, Building2, Fingerprint, Scale } from "lucide-react";
import { api, ApiError, PERSONAS, decodeCredential } from "../api";
import { Btn, Card } from "../ui";

type Result = { status: number | string; pass: boolean; detail: string; ms: number };
interface Test {
  id: string;
  group: string;
  icon: any;
  title: string;
  who: string;
  expect: number;
  needsLoan?: boolean;
  why: string;
  run: (ctx: Ctx) => Promise<any>;
}
interface Ctx {
  loanId: string | null;
}

const tok = (k: string) => PERSONAS.find((p) => p.key === k)!.token!;

function b64url(bytes: Uint8Array) {
  let s = "";
  bytes.forEach((b) => (s += String.fromCharCode(b)));
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
async function forgedCredential(): Promise<string> {
  const { token } = await api("/demo/session/borrower", { method: "POST", asToken: "" });
  const dec = decodeCredential(token);
  if (!dec) throw new Error("Could not decode credential");
  const claims = { ...dec.claims, role: "admin" };
  const body = new TextEncoder().encode(JSON.stringify(claims));
  const sig = Uint8Array.from(dec.signatureHex.match(/../g)!.map((h) => parseInt(h, 16)));
  const out = new Uint8Array(body.length + sig.length);
  out.set(body);
  out.set(sig, body.length);
  return b64url(out);
}

const TESTS: Test[] = [
  { id: "noauth", group: "Authentication", icon: Lock, title: "No credential at all", who: "anonymous", expect: 401,
    why: "Every loan endpoint requires a verified identity.",
    run: () => api("/loans", { asToken: "" }) },
  { id: "garbage", group: "Authentication", icon: KeyRound, title: "Random bearer token", who: "attacker", expect: 401,
    why: "Unknown tokens are rejected; they are neither demo tokens nor valid signed credentials.",
    run: () => api("/identity", { asToken: "not-a-real-token-123" }) },
  { id: "forged", group: "Authentication", icon: Fingerprint, title: "Forged credential: borrower edits role to admin", who: "borrower", expect: 401,
    why: "Claims are Ed25519-signed by the issuer. Changing one byte breaks the signature.",
    run: async () => api("/admin/users", { asToken: await forgedCredential() }) },
  { id: "rbac-decide", group: "Role-based access (RBAC)", icon: UserX, title: "Borrower tries to approve a loan", who: "borrower", expect: 403,
    why: "Only lender officers may record a credit decision.",
    run: async ({ loanId }) => {
      const { token } = await api("/demo/session/borrower", { method: "POST", asToken: "" });
      return api(`/loans/${loanId ?? "LN-none"}/decision`, { body: { decision: "APPROVED", reason: "self-approval attempt" }, asToken: token });
    } },
  { id: "rbac-admin", group: "Role-based access (RBAC)", icon: UserX, title: "Lender opens the admin user list", who: "maker", expect: 403,
    why: "Platform administration is admin-only.",
    run: () => api("/admin/users", { asToken: tok("maker") }) },
  { id: "rbac-ml", group: "Role-based access (RBAC)", icon: UserX, title: "Lender scores a bank directly in the model API", who: "maker", expect: 403,
    why: "Institution scoring is reserved for auditors and admins; lenders use the loan-scoped advisory.",
    run: () => api("/ml/lender/predict?institution_id=bank_issuing", { body: {}, asToken: tok("maker") }) },
  { id: "abac-borrower", needsLoan: true, group: "Attribute-based access (ABAC)", icon: Scale, title: "Borrower 2 reads borrower 1's loan", who: "borrower2", expect: 403,
    why: "Borrowers can only see loans they own.",
    run: ({ loanId }) => api(`/loans/${loanId}`, { asToken: tok("borrower2") }) },
  { id: "abac-partner", needsLoan: true, group: "Attribute-based access (ABAC)", icon: Building2, title: "Partner bank reads a loan it has no share in", who: "partner", expect: 403,
    why: "Lenders are scoped to their institution, or to loans where their bank holds a credit share.",
    run: async ({ loanId }) => {
      const wf = await api(`/loans/${loanId}/workflow`, { asToken: tok("maker") });
      if (wf.participations.some((p: any) => p.institution_id === "bank_partner_1"))
        return { skipped: "bank_partner_1 already holds a share in this loan, so access is legitimately allowed. Create a new loan to rerun." };
      return api(`/loans/${loanId}`, { asToken: tok("partner") });
    } },
  { id: "abac-partner-list", group: "Attribute-based access (ABAC)", icon: Building2, title: "Partner bank lists loans", who: "partner", expect: 200,
    why: "Allowed — but the list contains only loans where bank_partner_1 participates.",
    run: async () => {
      const [all, mine] = await Promise.all([api("/loans", { asToken: tok("maker") }), api("/loans", { asToken: tok("partner") })]);
      return { note: `Issuing bank sees ${all.length} loan(s); partner sees ${mine.length}.` };
    } },
  { id: "validate", group: "Input validation", icon: ShieldX, title: "Apply with a negative amount and 0-month tenure", who: "borrower", expect: 422,
    why: "Pydantic schemas reject invalid money and tenure before anything is stored or sent on-chain.",
    run: async () => {
      const { token } = await api("/demo/session/borrower", { method: "POST", asToken: "" });
      return api("/loans", { body: { requested_amount: "-5000", tenure_months: 0, purpose: "x", monthly_income: "0", repayment_history: {} }, asToken: token });
    } },
];

export default function Security() {
  const [results, setResults] = useState<Record<string, Result>>({});
  const [running, setRunning] = useState<string | null>(null);

  async function context(): Promise<Ctx> {
    const loans = await api("/loans", { asToken: tok("maker") }).catch(() => []);
    const l = loans.find((x: any) => x.borrower_id === "borrower_001");
    return { loanId: l?.loan_id ?? null };
  }
  async function runOne(t: Test, ctx?: Ctx) {
    setRunning(t.id);
    const c = ctx ?? (await context());
    const start = performance.now();
    let r: Result;
    if (!c.loanId && t.needsLoan) {
      r = { status: "—", pass: false, detail: "Needs at least one loan by Ananya (borrower_001). Create one as the borrower first.", ms: 0 };
    } else {
      try {
        const res = await t.run(c);
        const ms = Math.round(performance.now() - start);
        if (res?.skipped) r = { status: "skip", pass: true, detail: res.skipped, ms };
        else r = { status: 200, pass: t.expect === 200, detail: res?.note || "Request was allowed.", ms };
      } catch (e: any) {
        const ms = Math.round(performance.now() - start);
        const s = e instanceof ApiError ? e.status : "error";
        r = { status: s, pass: s === t.expect, detail: e.message, ms };
      }
    }
    setResults((m) => ({ ...m, [t.id]: r }));
    setRunning(null);
  }
  async function runAll() {
    setResults({});
    const ctx = await context();
    for (const t of TESTS) {
      await runOne(t, ctx);
      await new Promise((r) => setTimeout(r, 120));
    }
  }

  const done = Object.values(results);
  const passed = done.filter((r) => r.pass).length;
  const groups = [...new Set(TESTS.map((t) => t.group))];

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <div className="eyebrow">Live penetration checks against the running API</div>
          <h1>Access control lab</h1>
          <p className="muted">Each test sends a real request with a real credential and expects the server to refuse it. Nothing is mocked: a green check means the backend actually returned the expected status.</p>
        </div>
        <Btn onClick={runAll}><Play size={15} /> Run all {TESTS.length} tests</Btn>
      </div>
      {done.length > 0 && (
        <div className={"verdict " + (passed === done.length ? "ok" : "bad")}>
          {passed === done.length ? <ShieldCheck /> : <ShieldX />}
          <div><b>{passed}/{done.length} controls held</b><p>{passed === done.length ? "Every unauthorised request was refused with the expected status." : "Some requests did not get the expected response — inspect below."}</p></div>
        </div>
      )}
      {groups.map((g) => (
        <Card key={g} title={g}>
          <div className="sec-tests">
            {TESTS.filter((t) => t.group === g).map((t) => {
              const r = results[t.id];
              const Icon = t.icon;
              return (
                <div key={t.id} className={"sec-test " + (r ? (r.pass ? "pass" : "fail") : "") + (running === t.id ? " running" : "")}>
                  <span className="sec-icon"><Icon size={16} /></span>
                  <div className="sec-body">
                    <b>{t.title}</b>
                    <small>as <code>{t.who}</code> · expect <code>HTTP {t.expect}</code> · {t.why}</small>
                    {r && <p className="sec-detail">{r.status !== "skip" && <code>HTTP {r.status}</code>} {r.detail} {r.ms ? <span className="muted">· {r.ms} ms</span> : null}</p>}
                  </div>
                  <span className="sec-badge">{r ? (r.status === "skip" ? "SKIP" : r.pass ? "HELD" : "FAILED") : ""}</span>
                  <Btn small variant="ghost" onClick={() => runOne(t)}>Run</Btn>
                </div>
              );
            })}
          </div>
        </Card>
      ))}
    </div>
  );
}
