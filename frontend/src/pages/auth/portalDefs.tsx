import { ReactNode } from "react";
import { UserRound, Landmark, ScanSearch, Settings2 } from "lucide-react";
import { PortalKey, Role } from "../../api";

export interface PortalDef {
  key: PortalKey;
  role: Role;
  name: string;
  tagline: string;
  icon: (size: number) => ReactNode;
  can: string[];
  cannot: string[];
}

export const PORTAL_DEFS: PortalDef[] = [
  {
    key: "borrower", role: "borrower", name: "Borrower portal",
    tagline: "Apply for a loan, share documents and repay on-chain.",
    icon: (s) => <UserRound size={s} />,
    can: ["Submit loan applications", "Upload documents to IPFS", "See your explainable AI risk score", "Accept or counter offers and repay"],
    cannot: ["See other borrowers' loans", "Approve or fund loans"],
  },
  {
    key: "lender", role: "lender", name: "Lender portal",
    tagline: "Credit officers, authorisers and partner banks.",
    icon: (s) => <Landmark size={s} />,
    can: ["Review AI risk and GenAI evidence", "Maker proposes, checker approves", "Fund escrow and release disbursement", "Partner banks see only loans they co-fund"],
    cannot: ["Approve your own proposal", "Read another institution's loans"],
  },
  {
    key: "auditor", role: "auditor", name: "Auditor portal",
    tagline: "Independent verification of every decision.",
    icon: (s) => <ScanSearch size={s} />,
    can: ["Verify the hash-linked audit trail", "Reconcile on-chain transactions", "Run tamper tests and file advisories", "Read model metrics"],
    cannot: ["Change loans, decisions or money"],
  },
  {
    key: "admin", role: "admin", name: "Admin console",
    tagline: "Platform operations and model governance.",
    icon: (s) => <Settings2 size={s} />,
    can: ["Manage loan products and demo users", "Model registry and validation", "Event queues and dead-letter replay"],
    cannot: ["Act as a borrower or lender on a loan"],
  },
];

export const portalFor = (key?: string) => PORTAL_DEFS.find((p) => p.key === key);
export const portalForRole = (role: Role) => PORTAL_DEFS.find((p) => p.role === role)!;
