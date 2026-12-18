// Thin client for the TrustLend FastAPI backend. Every call goes to the real API (no simulation).

export type Role = "borrower" | "lender" | "auditor" | "admin";

export interface Persona {
  key: string;
  name: string;
  title: string;
  role: Role;
  /** "signed": Ed25519 credential issued by /demo/session; "token": institution demo token */
  auth: "signed" | "token";
  token?: string;
  blurb: string;
}

export const PERSONAS: Persona[] = [
  { key: "borrower", name: "Ananya Rao", title: "Borrower · small business owner", role: "borrower", auth: "signed",
    blurb: "Applies for a loan, uploads documents to IPFS, gets an explainable AI risk score and repays on-chain." },
  { key: "borrower2", name: "Vikram Shah", title: "Second borrower", role: "borrower", auth: "token", token: "demo-borrower-2-token",
    blurb: "A different borrower. Used to prove one borrower cannot read another's loan (ABAC)." },
  { key: "maker", name: "Priya Menon", title: "Lender · credit officer (maker)", role: "lender", auth: "token", token: "demo-lender-token",
    blurb: "Reviews risk and GenAI evidence, decides, makes the offer, proposes disbursement, funds escrow." },
  { key: "checker", name: "Rahul Iyer", title: "Lender · authoriser (checker)", role: "lender", auth: "token", token: "demo-checker-token",
    blurb: "Second pair of eyes. Approves or returns the maker's proposal. Cannot approve their own." },
  { key: "partner", name: "Meera Das", title: "Partner bank · co-lender", role: "lender", auth: "token", token: "demo-part-lender-token",
    blurb: "Participating institution. Sees only loans where their bank holds a credit share." },
  { key: "auditor", name: "Karan Bose", title: "Auditor / verifier", role: "auditor", auth: "signed",
    blurb: "Verifies the hash-linked history, reconciles chain transactions, runs tamper tests and files advisories." },
  { key: "admin", name: "Platform admin", title: "Administrator", role: "admin", auth: "signed",
    blurb: "Manages loan products, demo users, model registry, event queues and dead-letter replay." },
];

const BASE = (import.meta as any).env?.VITE_API_URL || "/api";

export class ApiError extends Error {
  status: number;
  body: any;
  constructor(status: number, message: string, body: any) {
    super(message);
    this.status = status;
    this.body = body;
  }
}

let token = "";
let onUnauthorized: (() => void) | null = null;
let onStepUp: (() => Promise<boolean>) | null = null;
let stepUpPending: Promise<boolean> | null = null;

/** Called when the API answers 428 step_up_required; resolve true once the user entered the code. */
export function setStepUpHandler(fn: (() => Promise<boolean>) | null) {
  onStepUp = fn;
}

export interface TransferRequest { code: string; loan_id: string; amount: string; amount_display: string; message: string;
  to: { borrower_id: string; name: string; business: string; label: string } }
let onTransfer: ((t: TransferRequest) => Promise<boolean>) | null = null;
/** Called on 428 transfer_approval_required (money leaving escrow); resolve true once approved. */
export function setTransferHandler(fn: ((t: TransferRequest) => Promise<boolean>) | null) {
  onTransfer = fn;
}

export function setToken(t: string) {
  token = t;
}
export function getToken() {
  return token;
}
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

function detailText(detail: any): string {
  if (!detail) return "";
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail))
    return detail
      .map((d) => `${(d.loc || []).filter((x: any) => x !== "body").join(".")}: ${d.msg}`)
      .join("; ");
  return JSON.stringify(detail);
}

export async function api<T = any>(
  path: string,
  opts: { method?: string; body?: any; form?: FormData; raw?: boolean; asToken?: string } = {},
): Promise<T> {
  const method = opts.method || (opts.body !== undefined || opts.form ? "POST" : "GET");
  const headers: Record<string, string> = {};
  const t = opts.asToken ?? token;
  if (t) headers.Authorization = "Bearer " + t;
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(BASE + path, {
      method,
      headers,
      body: opts.form ?? (opts.body !== undefined ? JSON.stringify(opts.body) : undefined),
    });
  } catch {
    throw new ApiError(0, "Cannot reach the TrustLend API. Is the backend running?", null);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    if (res.status === 428 && body?.detail?.code === "step_up_required" && onStepUp && !(opts as any)._retried) {
      // Several money calls at once share one prompt.
      stepUpPending = stepUpPending || onStepUp().finally(() => { stepUpPending = null; });
      if (await stepUpPending) return api<T>(path, { ...opts, _retried: true } as any);
      throw new ApiError(428, "Cancelled: this money action needs email verification.", body);
    }
    if (res.status === 428 && body?.detail?.code === "transfer_approval_required" && onTransfer && !(opts as any)._approved) {
      if (await onTransfer(body.detail)) return api<T>(path, { ...opts, _approved: true } as any);
      throw new ApiError(428, "Cancelled: releasing escrow funds needs your approval code.", body);
    }
    if (res.status === 401 && opts.asToken === undefined && onUnauthorized) onUnauthorized();
    throw new ApiError(res.status, detailText(body.detail) || `${res.status} ${res.statusText}`, body);
  }
  if (opts.raw) return (await res.blob()) as any;
  const ct = res.headers.get("content-type") || "";
  return (ct.includes("json") ? res.json() : res.text()) as any;
}

export async function signIn(p: Persona): Promise<{ token: string; identity: any }> {
  let t = p.token || "";
  if (p.auth === "signed") {
    const res = await api<{ token: string }>(`/demo/session/${p.role}`, { method: "POST", asToken: "" });
    t = res.token;
  }
  const identity = await api("/identity", { asToken: t });
  return { token: t, identity };
}

// ---------- role-based portal login ----------
export type PortalKey = "borrower" | "lender" | "auditor" | "admin";

export interface PortalInfo {
  key: PortalKey;
  label: string;
  role: Role;
  accounts: { email: string; name: string; title: string }[];
}
export interface PortalsResponse {
  session_ttl_seconds: number;
  max_failed_attempts: number;
  lockout_seconds: number;
  demo_password_hint: string | null;
  registration_open?: boolean;
  second_factor?: { method: string; delivery: "smtp" | "resend" | "brevo" | "sendgrid" | "demo-inbox"; code_ttl_seconds: number; max_attempts: number };
  portals: PortalInfo[];
}
export interface LoginResult {
  token: string;
  expires_at: number;
  issued_at: number;
  session_id: string;
  user: {
    user_id: string; email: string; name: string; title: string; role: Role;
    persona_key: string; institution_id: string | null; permissions: string[];
  };
}

export const getPortals = () => api<PortalsResponse>("/auth/portals", { asToken: "" });

export interface OtpChallenge {
  mfa_required: true;
  purpose?: "login" | "step_up" | "register" | "transfer";
  method: "email_otp";
  challenge_id: string;
  sent_to: string;
  delivery: "smtp" | "resend" | "brevo" | "sendgrid" | "demo-inbox";
  expires_in: number;
  resend_after: number;
  sends_left: number;
  user: { name: string; role: Role };
}

/** Step 1: password. Returns an email-code challenge, never a session. */
export function login(email: string, password: string, portal: PortalKey) {
  return api<OtpChallenge>("/auth/login", { body: { email, password, portal }, asToken: "" });
}
/** Step 2: the 6-digit code from the email. Returns the signed session. */
export function verifyOtp(challenge_id: string, code: string) {
  return api<LoginResult>("/auth/verify-otp", { body: { challenge_id, code }, asToken: "" });
}
export interface RegisterBody { name: string; business_name: string; city?: string; email: string; password: string }
/** Borrower sign-up step 1: details + password. Emails a code; no account exists until it is verified. */
export function register(body: RegisterBody) {
  return api<OtpChallenge>("/auth/register", { body, asToken: "" });
}
export function registerVerify(challenge_id: string, code: string) {
  return api<LoginResult>("/auth/register/verify", { body: { challenge_id, code }, asToken: "" });
}
export function resendOtp(challenge_id: string) {
  return api<OtpChallenge>("/auth/resend-otp", { body: { challenge_id }, asToken: "" });
}
export const stepUpStart = () => api<OtpChallenge>("/auth/step-up/start", { method: "POST" });
export const stepUpVerify = (challenge_id: string, code: string) =>
  api<{ verified: boolean; expires_in: number; window_seconds: number }>("/auth/step-up/verify", { body: { challenge_id, code } });
export const stepUpStatus = () => api<{ required: boolean; active: boolean; expires_in: number; window_seconds: number }>("/auth/step-up");

export function demoInbox(challenge_id: string) {
  return api<{ to: string; subject: string; text: string; html: string; sent_at: number }>(`/auth/demo-inbox/${challenge_id}`, { asToken: "" });
}

/** Best effort: the server revokes the credential's id so it cannot be replayed. */
export async function logoutSession(t: string) {
  if (!t) return;
  try { await api("/auth/logout", { method: "POST", asToken: t }); } catch {}
}

/** Decode the Ed25519 demo credential: base64url(json_claims || 64-byte signature). */
export function decodeCredential(t: string): { claims: any; signatureHex: string } | null {
  try {
    const b64 = t.replace(/-/g, "+").replace(/_/g, "/");
    const bin = atob(b64 + "===".slice((b64.length + 3) % 4));
    const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
    if (bytes.length < 65) return null;
    const sig = bytes.slice(bytes.length - 64);
    const claims = JSON.parse(new TextDecoder().decode(bytes.slice(0, bytes.length - 64)));
    const signatureHex = Array.from(sig, (b) => b.toString(16).padStart(2, "0")).join("");
    return { claims, signatureHex };
  } catch {
    return null;
  }
}

// ---------- formatting helpers ----------
export const inr = (v: any) => {
  const n = Number(v);
  if (!isFinite(n)) return "—";
  return "₹" + n.toLocaleString("en-IN", { maximumFractionDigits: 2 });
};
export const pct = (bps: number) => (bps / 100).toFixed(2) + "%";
export const short = (h?: string | null, n = 8) =>
  !h ? "—" : h.length <= n * 2 + 3 ? h : `${h.slice(0, n + 2)}…${h.slice(-n)}`;
export const when = (iso?: string) => {
  if (!iso) return "—";
  const d = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + "Z");
  return d.toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit" });
};
export const humanize = (s?: string) =>
  (s || "").replace(/_/g, " ").toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase());

export const payoutApprovalStart = (loanId: string) =>
  api<OtpChallenge & { transfer: { amount_display: string; to: TransferRequest["to"]; loan_id: string } }>(`/loans/${loanId}/disburse/approval`, { method: "POST" });
export const payoutApprovalVerify = (loanId: string, challenge_id: string, code: string) =>
  api<{ approved: boolean }>(`/loans/${loanId}/disburse/approval/verify`, { body: { challenge_id, code } });
