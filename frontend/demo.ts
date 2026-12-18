// In-browser stand-in for the TrustLend API, used only when VITE_API_URL is not set.
// Everything here is simulated: no network calls, no real money, no real credit decisions.

type Role = "borrower" | "lender" | "admin" | "auditor";
type Status =
  | "SUBMITTED"
  | "UNDER_REVIEW"
  | "APPROVED"
  | "REJECTED"
  | "ACCEPTED"
  | "FUNDED"
  | "ACTIVE"
  | "CLOSED";

interface History {
  on_time_payments: number;
  late_payments: number;
  existing_debt: number;
  credit_history_months: number;
}
interface LoanEvent {
  event_id: string;
  event_type: string;
  actor_id: string;
  timestamp: string;
  chain_tx_hash: string;
}
interface LoanDocument {
  document_id: string;
  filename: string;
  cid: string;
  content_hash: string;
}
interface Loan {
  loan_id: string;
  purpose: string;
  requested_amount: number;
  monthly_income: number;
  tenure_months: number;
  repayment_history: History;
  status: Status;
  stage: Status;
  balance: number;
  reason?: string;
  risk?: Record<string, unknown>;
  documents: LoanDocument[];
  events: LoanEvent[];
  created_at: string;
}
interface Application {
  purpose: string;
  requested_amount: number;
  monthly_income: number;
  tenure_months: number;
  repayment_history: History;
}

const ROLES: Role[] = ["borrower", "lender", "admin", "auditor"];
const TOKEN = "simulated-token-";
const DAY = 86_400_000;

interface State {
  loans: Loan[];
  files: Map<string, Uint8Array>;
  seq: number;
  clock: number;
  /** True while the starting loans are replayed, so their events stay in the past. */
  seeding: boolean;
}
let state: Promise<State> | undefined;

const fail = (message: string) => new Error(message);

function hex(length: number) {
  let out = "";
  while (out.length < length)
    out += Math.floor(Math.random() * 16).toString(16);
  return out;
}

async function sha256(bytes: Uint8Array) {
  const subtle = globalThis.crypto?.subtle;
  if (!subtle) return hex(64);
  const digest = await subtle.digest("SHA-256", bytes.slice().buffer);
  return [...new Uint8Array(digest)]
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

/** A tiny one-page PDF so "Download PDF" has something real to open. */
function samplePdf(title: string) {
  const text = title.replace(/[()\\]/g, "");
  const stream = `BT /F1 18 Tf 60 760 Td (TrustLend AI - simulated document) Tj 0 -30 Td /F1 12 Tf (${text}) Tj 0 -20 Td (Synthetic sample. Not a real financial record.) Tj ET`;
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    `<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ];
  let pdf = "%PDF-1.4\n";
  const offsets: number[] = [];
  objects.forEach((body, i) => {
    offsets.push(pdf.length);
    pdf += `${i + 1} 0 obj\n${body}\nendobj\n`;
  });
  const xref = pdf.length;
  pdf += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (const offset of offsets)
    pdf += `${String(offset).padStart(10, "0")} 00000 n \n`;
  pdf += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return new TextEncoder().encode(pdf);
}

function assess(loan: Loan) {
  const h = loan.repayment_history;
  const payments = h.on_time_payments + h.late_payments;
  const lateShare = payments ? h.late_payments / payments : 0.5;
  const burden =
    (loan.requested_amount / loan.tenure_months + h.existing_debt / 12) /
    Math.max(1, loan.monthly_income);
  const thin = Math.max(0, 1 - h.credit_history_months / 36);
  const score = Math.round(
    Math.min(
      100,
      Math.max(0, lateShare * 45 + Math.min(1, burden) * 40 + thin * 15),
    ),
  );
  const category = score < 34 ? "LOW" : score < 67 ? "MEDIUM" : "HIGH";
  const factor = (feature: string, value: number, weight: number) => ({
    feature,
    direction: value > 0.33 ? "raises risk" : "lowers risk",
    importance_or_contribution: +(value * weight).toFixed(2),
  });
  return {
    risk_score: score,
    risk_category: category,
    model_name: "Simulated demo scorer",
    model_version: "demo-0 (not a trained model)",
    top_factors: [
      factor("late_payment_share", lateShare, 0.45),
      factor("repayment_burden", Math.min(1, burden), 0.4),
      factor("short_credit_history", thin, 0.15),
    ],
    explanation: `Simulated ${category.toLowerCase()} risk from the repayment record, instalment burden and credit history length entered on the application.`,
    disclaimer:
      "Simulated score from synthetic data. Not a real credit decision.",
  };
}

function record(s: State, loan: Loan, type: string, role: Role) {
  s.clock = s.seeding ? s.clock + 1000 : Math.max(s.clock + 1000, Date.now());
  loan.events.push({
    event_id: "evt-" + ++s.seq,
    event_type: type,
    actor_id: "demo-" + role,
    timestamp: new Date(s.clock).toISOString(),
    chain_tx_hash: "0x" + hex(64) + " (simulated)",
  });
}

function setStatus(loan: Loan, status: Status) {
  loan.status = status;
  loan.stage = status;
}

function create(s: State, input: Application) {
  const loan: Loan = {
    loan_id: "DEMO-" + (1001 + s.loans.length),
    purpose: String(input.purpose || "Loan"),
    requested_amount: Number(input.requested_amount),
    monthly_income: Number(input.monthly_income),
    tenure_months: Number(input.tenure_months),
    repayment_history: {
      on_time_payments: Number(input.repayment_history?.on_time_payments) || 0,
      late_payments: Number(input.repayment_history?.late_payments) || 0,
      existing_debt: Number(input.repayment_history?.existing_debt) || 0,
      credit_history_months:
        Number(input.repayment_history?.credit_history_months) || 0,
    },
    status: "SUBMITTED",
    stage: "SUBMITTED",
    balance: 0,
    documents: [],
    events: [],
    created_at: new Date(Math.max(s.clock + 1000, 0)).toISOString(),
  };
  if (
    !(loan.requested_amount > 0) ||
    !(loan.monthly_income > 0) ||
    !(loan.tenure_months > 0)
  )
    throw fail("Amount, income and term must be above zero.");
  s.loans.push(loan);
  record(s, loan, "apply", "borrower");
  loan.created_at = loan.events[0]?.timestamp ?? loan.created_at;
  return loan;
}

async function attach(
  s: State,
  loan: Loan,
  filename: string,
  bytes: Uint8Array,
) {
  const hash = await sha256(bytes);
  const doc: LoanDocument = {
    document_id: "doc-" + ++s.seq,
    filename,
    cid: "bafy-simulated-" + hash.slice(0, 32),
    content_hash: hash,
  };
  s.files.set(doc.document_id, bytes);
  loan.documents.push(doc);
  record(s, loan, "upload", "borrower");
}

/** Moves a loan one step. Every rule about who may do what, and when, lives here. */
async function act(
  s: State,
  role: Role,
  loan: Loan,
  step: string,
  data: unknown,
) {
  const need = (who: Role, ...stages: Status[]) => {
    if (role !== who) throw fail(`Only the ${who} can do this.`);
    if (!stages.includes(loan.status))
      throw fail(`Not available while the loan is ${loan.status}.`);
  };
  const body = (data ?? {}) as Record<string, unknown>;
  switch (step) {
    case "documents/upload": {
      need("borrower", "SUBMITTED");
      const file = data instanceof FormData ? data.get("file") : null;
      if (!(file instanceof Blob)) throw fail("Attach a PDF file.");
      if (file.size > 5 * 1024 * 1024) throw fail("File is larger than 5 MB.");
      const bytes = new Uint8Array(await file.arrayBuffer());
      if (new TextDecoder().decode(bytes.slice(0, 5)) !== "%PDF-")
        throw fail("Only PDF files are accepted.");
      await attach(
        s,
        loan,
        file instanceof File ? file.name : "document.pdf",
        bytes,
      );
      return loan;
    }
    case "risk-assessment":
      need("borrower", "SUBMITTED");
      if (!loan.documents.length) throw fail("Attach a document first.");
      loan.risk = assess(loan);
      setStatus(loan, "UNDER_REVIEW");
      record(s, loan, "assess", "borrower");
      return loan;
    case "decision": {
      need("lender", "UNDER_REVIEW");
      const reason = String(body["reason"] ?? "").trim();
      if (!reason) throw fail("A decision reason is required.");
      const approved = body["decision"] === "APPROVED";
      if (!approved && body["decision"] !== "REJECTED")
        throw fail("Unknown decision.");
      loan.reason = reason;
      setStatus(loan, approved ? "APPROVED" : "REJECTED");
      record(s, loan, approved ? "approve" : "reject", "lender");
      return loan;
    }
    case "accept":
      need("borrower", "APPROVED");
      setStatus(loan, "ACCEPTED");
      record(s, loan, "accept", "borrower");
      return loan;
    case "fund":
      need("lender", "ACCEPTED");
      setStatus(loan, "FUNDED");
      record(s, loan, "fund", "lender");
      return loan;
    case "disburse":
      need("lender", "FUNDED");
      loan.balance = loan.requested_amount;
      setStatus(loan, "ACTIVE");
      record(s, loan, "disburse", "lender");
      return loan;
    case "repayments": {
      need("borrower", "ACTIVE");
      const amount = Number(body["amount"]);
      if (!(amount > 0)) throw fail("Enter a payment above zero.");
      if (amount > loan.balance)
        throw fail("Payment is more than the outstanding balance.");
      loan.balance -= amount;
      if (loan.balance === 0) setStatus(loan, "CLOSED");
      record(s, loan, "repay", "borrower");
      return loan;
    }
    case "documents/analyze": {
      if (role !== "borrower") throw fail("Only the borrower can do this.");
      const doc = loan.documents[loan.documents.length - 1];
      if (!doc) throw fail("Attach a document first.");
      return {
        summary: `Simulated review of ${doc.filename}: the file is a readable PDF and its hash matches the stored record.`,
        validation_status: "VALID (simulated)",
        document_type: "supporting_document",
        filename: doc.filename,
        content_hash: doc.content_hash,
        simulated: true,
      };
    }
    default:
      throw fail("Unknown demo action.");
  }
}

async function seed(): Promise<State> {
  const s: State = {
    loans: [],
    files: new Map(),
    seq: 0,
    clock: Date.now() - 45 * DAY,
    seeding: true,
  };
  const steps: [string, Role, unknown?][] = [
    ["risk-assessment", "borrower"],
    [
      "decision",
      "lender",
      { decision: "APPROVED", reason: "Stable income and clean record" },
    ],
    ["accept", "borrower"],
    ["fund", "lender"],
    ["disburse", "lender"],
  ];
  const plan: [string, number, number, number, number, number?][] = [
    // purpose, amount, income, months, lifecycle steps to replay, amount already repaid
    ["Course fee", 30000, 38000, 6, 5, 30000],
    ["Tailoring machines", 90000, 52000, 18, 5, 30000],
    ["Laptop", 70000, 48000, 12, 4],
    ["Shop inventory", 60000, 41000, 10, 3],
    ["Delivery scooter", 85000, 45000, 15, 2],
    ["Shop renovation", 120000, 64000, 24, 1],
    ["Equipment", 50000, 45000, 12, 0],
  ];
  for (const [purpose, amount, income, months, count, repaid] of plan) {
    s.clock += 4 * DAY;
    const loan = create(s, {
      purpose,
      requested_amount: amount,
      monthly_income: income,
      tenure_months: months,
      repayment_history: {
        on_time_payments: 12,
        late_payments: count % 2,
        existing_debt: 4000,
        credit_history_months: 24,
      },
    });
    if (count === 0) continue; // left without a document so the upload step can be tried
    await attach(
      s,
      loan,
      "sample-income-proof.pdf",
      samplePdf(`${purpose} - income proof`),
    );
    for (const [step, role, data] of steps.slice(0, count)) {
      s.clock += DAY / 2;
      await act(s, role, loan, step, data);
    }
    if (repaid)
      await act(s, "borrower", loan, "repayments", { amount: repaid });
  }
  // One declined application so the rejected state can be seen too.
  s.clock += 2 * DAY;
  const declined = create(s, {
    purpose: "Wedding expenses",
    requested_amount: 400000,
    monthly_income: 30000,
    tenure_months: 12,
    repayment_history: {
      on_time_payments: 4,
      late_payments: 6,
      existing_debt: 150000,
      credit_history_months: 8,
    },
  });
  await attach(
    s,
    declined,
    "sample-income-proof.pdf",
    samplePdf("Wedding expenses - income proof"),
  );
  await act(s, "borrower", declined, "risk-assessment", {});
  await act(s, "lender", declined, "decision", {
    decision: "REJECTED",
    reason: "Instalment exceeds monthly income",
  });
  s.seeding = false;
  return s;
}

/** Test helper: start again from the seeded loans. */
export function resetDemo() {
  state = undefined;
}

export async function demoApi(
  path: string,
  data?: unknown,
  token = "",
): Promise<any> {
  const s = await (state ??= seed());
  const [route = "", query = ""] = path.split("?");
  const parts = route.split("/");

  if (parts[0] === "demo" && parts[1] === "session") {
    const role = parts[2] as Role;
    if (!ROLES.includes(role)) throw fail("Unknown demo role.");
    return { token: TOKEN + role, role, simulated: true };
  }

  const role = token.startsWith(TOKEN)
    ? (token.slice(TOKEN.length) as Role)
    : undefined;
  if (!role || !ROLES.includes(role)) throw fail("Choose a demo role first.");
  const copy = <T>(value: T): T => JSON.parse(JSON.stringify(value)) as T;

  if (route === "identity")
    return { role, subject: "demo-" + role, simulated: true };
  if (route === "loans" && data === undefined) return copy(s.loans);
  if (route === "loans") {
    if (role !== "borrower") throw fail("Only the borrower can apply.");
    return copy(create(s, data as Application));
  }
  if (parts[0] === "documents" && parts[1]) {
    const bytes = s.files.get(parts[1]);
    if (!bytes) throw fail("Document not found.");
    return new Blob([bytes.slice().buffer], { type: "application/pdf" });
  }
  if (parts[0] === "loans" && parts[1]) {
    const loan = s.loans.find((l) => l.loan_id === parts[1]);
    if (!loan) throw fail("Loan not found.");
    const step = parts.slice(2).join("/");
    if (step === "verify")
      return {
        valid: !query.includes("tamper=1"),
        events: loan.events.length,
        simulated: true,
      };
    return copy(await act(s, role, loan, step, data));
  }
  throw fail("This demo does not simulate that request.");
}
