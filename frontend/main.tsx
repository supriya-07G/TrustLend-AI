import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  House,
  PanelLeft,
  Landmark,
  ArrowUpRight,
  ShieldCheck,
  ArrowRight,
  FileCheck2,
  Activity,
  Wallet,
  ChevronDown,
  RefreshCw,
  LogOut,
  Download,
  Plus,
  CircleCheck,
} from "lucide-react";
import FinanceScene from "./FinanceScene";
import "./style.css";
import "./finance.css";
import "./night.css";

const money = (v: number) => "₹" + Number(v).toLocaleString("en-IN");
const roles = ["borrower", "lender", "admin", "auditor"];
const labels = {
  apply: "Application submitted",
  upload: "Document stored",
  assess: "Risk reviewed",
  approve: "Loan approved",
  reject: "Loan declined",
  accept: "Terms accepted",
  fund: "Escrow funded",
  disburse: "Funds released",
  repay: "Payment received",
};
const simulated = !import.meta.env.VITE_API_URL;
const base = import.meta.env.VITE_API_URL || "/api";
let token = "";
async function api(path: string, data?: any) {
  if (simulated) return (await import("./demo")).demoApi(path, data, token);
  const res = await fetch(base + "/" + path, {
    method: data === undefined ? "GET" : "POST",
    headers: {
      Authorization: "Bearer " + token,
      ...(data instanceof FormData
        ? {}
        : { "Content-Type": "application/json" }),
    },
    body: data instanceof FormData ? data : JSON.stringify(data),
  });
  if (!res.ok)
    throw Error(
      (await res.json().catch(() => ({}))).detail ||
        "Service unavailable. Check the demo server and refresh.",
    );
  return res.headers.get("Content-Type")?.includes("pdf")
    ? res.blob()
    : res.json();
}
function App() {
  const [role, R] = useState(""),
    [loans, L] = useState<any[]>([]),
    [id, I] = useState(""),
    [page, P] = useState("Home"),
    [busy, B] = useState(false),
    [error, E] = useState(""),
    [notice, N] = useState(""),
    [analysis, A] = useState<any>(null),
    [reason, D] = useState("");
  const loan = loans.find((x) => x.loan_id === id) || loans[0];
  const stage = loan?.stage || loan?.status;
  const path = "loans/" + loan?.loan_id;
  const borrower = role === "borrower",
    lender = role === "lender";
  const go = (p) => {
    P(p);
    N("");
    E("");
    window.scrollTo(0, 0);
  };
  async function run(fn) {
    B(true);
    E("");
    N("");
    try {
      await fn();
    } catch (e) {
      E(e.message);
    } finally {
      B(false);
    }
  }
  async function refresh() {
    L(
      (await api("loans")).sort(
        (a, b) => Date.parse(b.created_at) - Date.parse(a.created_at),
      ),
    );
  }
  function login(r) {
    run(async () => {
      token = (await api("demo/session/" + r, {})).token;
      const proof = await api("identity");
      if (proof.role !== r) throw Error("Credential mismatch");
      await refresh();
      R(r);
      I("");
      A(null);
      D("");
      go("Home");
      location.hash = r;
    });
  }
  useEffect(() => {
    const r = location.hash.slice(1);
    if (roles.includes(r)) login(r);
  }, []);
  function action(endpoint, data = {}) {
    run(async () => {
      const result = await api(
        endpoint ? path + "/" + endpoint : "loans",
        data,
      );
      if (!endpoint) I(result.loan_id);
      if (endpoint === "documents/upload" || !endpoint) A(null);
      D("");
      await refresh();
      go("Loan");
      N(simulated ? "Demo record updated." : "Confirmed on the local chain.");
    });
  }
  function check(tamper = false) {
    run(async () => {
      const result = await api(path + "/verify" + (tamper ? "?tamper=1" : ""));
      if (!result.valid)
        E(
          tamper
            ? "Tampering detected in the test copy. Original preserved."
            : "History mismatch. Request review.",
        );
      else
        N(
          simulated
            ? "Simulated history check passed."
            : "History verified against contract events.",
        );
    });
  }
  const open = (x) => {
    I(x.loan_id);
    A(null);
    D("");
    go("Loan");
  };
  const [expanded, expand] = useState(false);
  const tabs = role ? ["Home", "Applications", "Activity"] : roles;
  const icons = role
    ? [House, FileCheck2, Activity]
    : [Wallet, Landmark, Activity, ShieldCheck];
  const closeOnMobile = () => {
    if (matchMedia("(max-width: 860px)").matches) expand(false);
  };
  useEffect(() => {
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        expand(false);
        document.getElementById("menu-toggle")?.focus();
      }
    };
    if (expanded) document.addEventListener("keydown", escape);
    return () => document.removeEventListener("keydown", escape);
  }, [expanded]);
  const list = (
    <section>
      <h2>
        Applications <small>{loans.length}</small>
      </h2>
      {loans.length === 0 ? (
        <p>
          No applications yet.{" "}
          {borrower ? "Start one above." : "Waiting for the borrower to apply."}
        </p>
      ) : (
        loans.map((x) => (
          <button className="row" key={x.loan_id} onClick={() => open(x)}>
            <FileCheck2 />
            <div>
              {x.purpose || "Loan"}
              <small>{x.loan_id}</small>
            </div>
            <b>{money(x.requested_amount)}</b>
            <small>{x.stage || x.status}</small>
            <ArrowRight />
          </button>
        ))
      )}
    </section>
  );
  const history = (x) => (
    <section key={x.loan_id}>
      <h2>Activity · {x.loan_id}</h2>
      {[...x.events].reverse().map((e) => (
        <article key={e.event_id}>
          <CircleCheck />
          <div>
            {labels[e.event_type] || e.event_type}
            <small>
              {e.actor_id} · {new Date(e.timestamp).toLocaleString()}
            </small>
            <code>{e.chain_tx_hash}</code>
          </div>
        </article>
      ))}
      <button onClick={() => check()}>Verify history</button>{" "}
      <button className="soft" onClick={() => check(true)}>
        Test altered copy
      </button>
    </section>
  );
  return (
    <div className={expanded ? "shell expanded" : "shell"}>
      <header>
        <button
          id="menu-toggle"
          aria-controls="sidebar"
          aria-expanded={expanded}
          aria-label={expanded ? "Collapse sidebar" : "Expand sidebar"}
          onClick={() => expand(!expanded)}
        >
          <PanelLeft />
        </button>
        <strong>
          <img width="36" height="36" src="/trustlend.svg" alt="" />
          TrustLend <em>AI</em>
        </strong>
        {simulated && (
          <div
            className="simulation"
            role="note"
            title="Sample loans reset on reload. No real transactions or blockchain checks."
          >
            Demo mode
          </div>
        )}
        <div className="right">
          {role && (
            <button
              title="Refresh"
              disabled={busy}
              onClick={() => run(refresh)}
            >
              <RefreshCw />
            </button>
          )}
          <label className="switch">
            <span>{role ? role[0].toUpperCase() : "T"}</span>
            {role || "Demo"}
            <ChevronDown />
            <select
              aria-label="Switch demo role"
              disabled={busy}
              value={role}
              onChange={(e) => login(e.target.value)}
            >
              <option disabled value="">
                Choose role
              </option>
              {roles.map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
          </label>
          {role && (
            <button
              title="Sign out"
              disabled={busy}
              onClick={() => {
                R("");
                L([]);
                token = "";
                location.hash = "";
                go("Home");
              }}
            >
              <LogOut />
            </button>
          )}
        </div>
      </header>
      {expanded && (
        <button
          className="shade"
          aria-label="Dismiss navigation"
          onClick={() => expand(false)}
          tabIndex={-1}
        />
      )}
      <nav id="sidebar" aria-label={role ? "Workspace" : "Demo roles"}>
        {tabs.map((t, i) => {
          const Icon = icons[i];
          const active =
            role &&
            (page === t ||
              (t === "Applications" && ["Loan", "Apply"].includes(page)));
          return (
            <button
              key={t}
              title={t}
              aria-label={t}
              aria-current={active ? "page" : undefined}
              disabled={busy}
              onClick={() => {
                closeOnMobile();
                if (role) go(t);
                else login(t);
              }}
            >
              <Icon />
              <span>{t}</span>
            </button>
          );
        })}
      </nav>
      <main onFocus={closeOnMobile}>
        {(busy || error || notice) && (
          <aside role="status" className={error ? "error" : ""}>
            {busy ? "Working…" : error || notice}
          </aside>
        )}
        <fieldset disabled={busy} key={page + role}>
          {(!role || page === "Home") && (
            <>
              <div className="hero">
                <FinanceScene role={role} loans={loans} />
                <div className="intro">
                  <small>
                    <ShieldCheck />{" "}
                    {role
                      ? (simulated
                          ? "Demo workspace · "
                          : "Signed demo identity · ") + role
                      : "Smart lending · Demo workspace"}
                  </small>
                  <h1>
                    {!role ? (
                      <>Lending with clarity.</>
                    ) : borrower ? (
                      <>
                        Your loans.{" "}
                        {loan ? "Your payments." : "Your next step."}
                      </>
                    ) : role === "lender" ? (
                      "Lending desk"
                    ) : role === "admin" ? (
                      "Loan operations"
                    ) : (
                      "Ledger review"
                    )}
                  </h1>
                  <p>
                    {!role
                      ? "Follow a loan from the first request to the final payment."
                      : borrower
                        ? "Review your terms, documents and payments in one place."
                        : role === "lender"
                          ? "Review applications, fund escrow and release approved loans."
                          : role === "admin"
                            ? "Monitor applications, documents and repayment activity."
                            : "Inspect event history and check each record against the blockchain."}
                  </p>
                  <button
                    onClick={() =>
                      !role
                        ? login("borrower")
                        : borrower
                          ? go("Apply")
                          : go("Applications")
                    }
                  >
                    {!role
                      ? "Enter as borrower"
                      : borrower
                        ? "New application"
                        : "View applications"}{" "}
                    <ArrowUpRight />
                  </button>
                </div>
              </div>
              {!role ? (
                <>
                  <h2>Choose a demo workspace</h2>
                  <div className="tiles">
                    {roles.map((r, i) => {
                      const Icon = [Wallet, Landmark, Activity, ShieldCheck][i];
                      return (
                        <button key={r} onClick={() => login(r)}>
                          <Icon />
                          <ArrowRight />
                          <b>{r}</b>
                          <small>
                            {
                              [
                                "Apply and repay",
                                "Review and fund",
                                "Monitor activity",
                                "Verify records",
                              ][i]
                            }
                          </small>
                        </button>
                      );
                    })}
                  </div>
                </>
              ) : (
                <>
                  <div className="tiles">
                    {["Applications", "Under review", "Active", "Closed"].map(
                      (title, i) => (
                        <section key={title}>
                          <small>{title}</small>
                          <h2>
                            {
                              loans.filter(
                                (x) =>
                                  !i ||
                                  x.status ===
                                    title.toUpperCase().replace(" ", "_"),
                              ).length
                            }
                          </h2>
                        </section>
                      ),
                    )}
                  </div>
                  {list}
                </>
              )}
            </>
          )}
          {role && page === "Applications" && (
            <>
              {borrower && (
                <button onClick={() => go("Apply")}>
                  <Plus />
                  New application
                </button>
              )}
              {list}
            </>
          )}
          {role &&
            page === "Activity" &&
            (loans.length
              ? loans.map((x) => (
                  <section key={x.loan_id}>
                    <button onClick={() => open(x)}>
                      {x.loan_id} · View details
                    </button>
                    {x.events.map((e) => (
                      <p key={e.event_id}>
                        {labels[e.event_type]} · {e.actor_id} ·{" "}
                        {new Date(e.timestamp).toLocaleString()}
                      </p>
                    ))}
                  </section>
                ))
              : list)}
          {borrower && page === "Apply" && (
            <section>
              <h2>New application</h2>
              <p>Use fictional details only. All amounts are simulated.</p>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const d = Object.fromEntries(new FormData(e.currentTarget));
                  action("", {
                    purpose: d.purpose,
                    repayment_history: {
                      on_time_payments: +d.on_time_payments,
                      late_payments: +d.late_payments,
                      existing_debt: +d.existing_debt,
                      credit_history_months: +d.credit_history_months,
                    },
                    requested_amount: +d.requested_amount,
                    monthly_income: +d.monthly_income,
                    tenure_months: +d.tenure_months,
                  });
                }}
              >
                <div className="grid">
                  {[
                    ["purpose", "Purpose", "Equipment"],
                    ["requested_amount", "Amount (₹)", "50000"],
                    ["monthly_income", "Monthly income (₹)", "45000"],
                    ["tenure_months", "Term (months)", "12"],
                    ["on_time_payments", "On-time payments", "12"],
                    ["late_payments", "Late payments", "0"],
                    ["existing_debt", "Existing debt (₹)", "4000"],
                    ["credit_history_months", "Credit history (months)", "24"],
                  ].map(([k, t, v], i) => (
                    <label key={k}>
                      {t}
                      <input
                        name={k}
                        required
                        type={i > 0 ? "number" : "text"}
                        min={i > 3 ? 0 : 1}
                        max={i === 3 ? 120 : 100000000}
                        defaultValue={v}
                      />
                    </label>
                  ))}
                </div>
                <button>
                  Submit application <ArrowRight />
                </button>
              </form>
            </section>
          )}
          {role && page === "Loan" && loan && (
            <>
              <h2>
                {loan.purpose} · {loan.loan_id}
              </h2>
              <div className="grid">
                <div>
                  <section>
                    <small>
                      {stage} · {loan.tenure_months} months
                    </small>
                    <h1>{money(loan.requested_amount)}</h1>
                    <p>
                      Monthly income {money(loan.monthly_income)} ·{" "}
                      {loan.repayment_history.on_time_payments} on time,{" "}
                      {loan.repayment_history.late_payments} late
                    </p>
                    {loan.reason && <p>Decision reason — {loan.reason}</p>}
                    {[
                      "APPROVED",
                      "ACCEPTED",
                      "FUNDED",
                      "ACTIVE",
                      "CLOSED",
                    ].includes(stage) && (
                      <p>
                        Approved {money(loan.requested_amount)} · 0% demo
                        interest ·{" "}
                        {money(
                          Math.ceil(loan.requested_amount / loan.tenure_months),
                        )}{" "}
                        monthly, final payment adjusted.
                      </p>
                    )}
                    {["ACTIVE", "CLOSED"].includes(stage) && (
                      <>
                        <progress
                          value={loan.requested_amount - loan.balance}
                          max={loan.requested_amount}
                        />
                        <p>{money(loan.balance)} outstanding</p>
                      </>
                    )}
                    {borrower && stage === "APPROVED" && (
                      <button onClick={() => action("accept")}>
                        Accept simulated terms
                      </button>
                    )}
                    {borrower && stage === "ACTIVE" && (
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          action("repayments", {
                            amount: +new FormData(e.currentTarget).get(
                              "amount",
                            ),
                          });
                        }}
                      >
                        <label>
                          Payment (₹)
                          <input
                            type="number"
                            name="amount"
                            min="1"
                            max={loan.balance}
                            required
                          />
                        </label>
                        <button>Make payment</button>
                      </form>
                    )}
                    {lender && stage === "UNDER_REVIEW" && (
                      <>
                        <label>
                          Decision reason
                          <input
                            value={reason}
                            onChange={(e) => D(e.target.value)}
                          />
                        </label>
                        {["APPROVED", "REJECTED"].map((decision, i) => (
                          <button
                            key={decision}
                            disabled={!reason.trim()}
                            className={i ? "soft" : ""}
                            onClick={() =>
                              action("decision", { decision, reason })
                            }
                          >
                            {i ? "Reject" : "Approve"}
                          </button>
                        ))}
                      </>
                    )}
                    {lender && stage === "ACCEPTED" && (
                      <button onClick={() => action("fund")}>
                        Fund escrow
                      </button>
                    )}
                    {lender && stage === "FUNDED" && (
                      <button onClick={() => action("disburse")}>
                        Release funds
                      </button>
                    )}
                    <p>
                      {
                        {
                          SUBMITTED:
                            "Borrower attaches a PDF and requests assessment.",
                          UNDER_REVIEW: "Awaiting lender review.",
                          APPROVED: "Borrower must accept the terms.",
                          ACCEPTED: "Ready for lender funding.",
                          FUNDED: "Lender can now release funds.",
                          DISPUTED: "Escrow on hold for human review.",
                        }[stage]
                      }
                    </p>
                  </section>
                  <section>
                    <h2>Risk assessment</h2>
                    {loan.risk ? (
                      <>
                        <b>
                          {loan.risk.risk_category} · {loan.risk.risk_score}/100
                        </b>
                        <p>
                          {loan.risk.model_name} · {loan.risk.model_version}
                        </p>
                        {loan.risk.top_factors.map((f) => (
                          <p key={f.feature}>
                            {f.feature} · {f.direction}{" "}
                            {f.importance_or_contribution}
                          </p>
                        ))}
                        <p>{loan.risk.explanation}</p>
                        <small>{loan.risk.disclaimer}</small>
                      </>
                    ) : (
                      <p>Assessment pending</p>
                    )}
                    {borrower && stage === "SUBMITTED" && (
                      <button
                        disabled={!loan.documents.length}
                        onClick={() => action("risk-assessment")}
                      >
                        Request assessment
                      </button>
                    )}
                  </section>
                </div>
                <section>
                  <h2>Supporting documents</h2>
                  {!loan.documents.length && <p>No files attached.</p>}
                  {loan.documents.map((d) => (
                    <div key={d.document_id}>
                      <b>{d.filename}</b>
                      <code>CID {d.cid}</code>
                      <code>SHA-256 {d.content_hash}</code>
                      <button
                        className="soft"
                        onClick={() =>
                          run(async () => {
                            const pdf = await api("documents/" + d.document_id);
                            const a = document.createElement("a");
                            a.href = URL.createObjectURL(pdf);
                            a.download = "verified.pdf";
                            a.click();
                            setTimeout(() => URL.revokeObjectURL(a.href), 5000);
                            N("PDF retrieved and hash checked.");
                          })
                        }
                      >
                        <Download />
                        Download PDF
                      </button>
                    </div>
                  ))}
                  {borrower && stage === "SUBMITTED" && (
                    <label>
                      Sample PDF only · up to 5 MB
                      <input
                        type="file"
                        accept="application/pdf"
                        onChange={(e) => {
                          if (e.target.files.length) {
                            const form = new FormData();
                            form.append("file", e.target.files[0]);
                            action("documents/upload", form);
                            e.target.value = "";
                          }
                        }}
                      />
                    </label>
                  )}
                  {borrower && loan.documents.length > 0 && (
                    <button
                      onClick={() =>
                        run(async () =>
                          A(await api(path + "/documents/analyze", {})),
                        )
                      }
                    >
                      Review document
                    </button>
                  )}
                  {analysis && (
                    <>
                      <p>{analysis.summary}</p>
                      <b>{analysis.validation_status}</b>
                      <pre>
                        {JSON.stringify(
                          { ...analysis, summary: undefined },
                          null,
                          2,
                        )}
                      </pre>
                    </>
                  )}
                </section>
              </div>
              {history(loan)}
            </>
          )}
        </fieldset>
        <footer>
          {simulated
            ? "Sample loans reset on reload. No real transfers or blockchain checks."
            : "Local test network · No real credit decisions or transfers"}
        </footer>
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")).render(<App />);
