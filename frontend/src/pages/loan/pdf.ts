// Minimal text-only PDF writer so testers can create synthetic documents in the browser.
// Produces a valid PDF 1.4 with Helvetica text that PyMuPDF can extract.

export function makePdf(lines: string[]): Blob {
  const esc = (s: string) => s.replace(/\\/g, "\\\\").replace(/\(/g, "\\(").replace(/\)/g, "\\)").replace(/[^\x20-\x7e]/g, "");
  const content =
    "BT /F1 12 Tf 16 TL 72 760 Td " + lines.map((l, i) => (i ? "T* " : "") + `(${esc(l)}) Tj`).join(" ") + " ET";
  const objs = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    `<< /Length ${content.length} >>\nstream\n${content}\nendstream`,
  ];
  let out = "%PDF-1.4\n";
  const offsets: number[] = [];
  objs.forEach((o, i) => {
    offsets.push(out.length);
    out += `${i + 1} 0 obj\n${o}\nendobj\n`;
  });
  const xref = out.length;
  out += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n`;
  out += offsets.map((n) => String(n).padStart(10, "0") + " 00000 n \n").join("");
  out += `trailer\n<< /Size ${objs.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return new Blob([out], { type: "application/pdf" });
}

const fmt = (n: number) => Math.round(n).toLocaleString("en-IN");

export function syntheticDoc(type: string, loan: any, mismatch: boolean): { name: string; lines: string[] } {
  const k = mismatch ? 0.7 : 1;
  if (type === "bank_statement")
    return {
      name: "synthetic_bank_statement.pdf",
      lines: [
        "Synthetic Demo Bank Statement",
        "This document contains fictional values for software testing only.",
        `Account holder: ${loan.borrower_id}`,
        "Statement Period: 2026-11",
        `Closing Balance: INR ${fmt(Number(loan.monthly_income) * 1.4 * k)}`,
      ],
    };
  if (type === "loan_agreement")
    return {
      name: "synthetic_loan_agreement.pdf",
      lines: [
        "Synthetic Demo Loan Agreement",
        "This document contains fictional values for software testing only.",
        `Reference: ${loan.loan_id}`,
        `Loan Amount: INR ${fmt(Number(loan.requested_amount) * k)}`,
        `Tenure: ${mismatch ? loan.tenure_months + 6 : loan.tenure_months} months`,
      ],
    };
  return {
    name: "synthetic_income_proof.pdf",
    lines: [
      "Synthetic Demo Payroll Record",
      "This document contains fictional values for software testing only.",
      `Employee: ${loan.borrower_id}`,
      `Monthly Income: INR ${fmt(Number(loan.monthly_income) * k)}`,
      "Pay Period: Monthly",
    ],
  };
}

export async function sha256Hex(blob: Blob): Promise<string> {
  const buf = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
  return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
}
