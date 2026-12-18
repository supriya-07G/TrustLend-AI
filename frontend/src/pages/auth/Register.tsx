import { FormEvent, useState } from "react";
import { ArrowLeft, UserPlus } from "lucide-react";
import { api, OtpChallenge } from "../../api";
import OtpStep from "./OtpStep";
import { PortalDef } from "./portalDefs";

export default function Register({ portal }: { portal: PortalDef }) {
  const [challenge, setChallenge] = useState<OtpChallenge | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState<"active" | "pending" | null>(null);
  const signIn = "#/login/" + portal.key;
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const password = form.get("password");
    if (password !== form.get("confirm"))
      return setError("The passwords do not match.");
    setBusy(true);
    setError("");
    try {
      setChallenge(
        await api<OtpChallenge>("/auth/register", {
          asToken: "",
          body: {
            portal: portal.key,
            name: String(form.get("name")).trim(),
            email: String(form.get("email")).trim(),
            password,
          },
        }),
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Registration failed. Please try again.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className={"auth-page r-" + portal.role}>
      <a className="link back" href="#/">
        <ArrowLeft size={15} /> All portals
      </a>
      <div className="auth-layout">
        <section className="auth-side">
          <span className="portal-icon big">{portal.icon(30)}</span>
          <div className="eyebrow">TrustLend AI</div>
          <h1>{portal.name}</h1>
          <p>
            {portal.role === "borrower"
              ? "Verify your email to activate your borrower account."
              : "After email verification, a platform operator must approve your " +
                portal.role +
                " access before you can sign in."}
          </p>
          <p className="muted">
            This is a prototype. Use sample details and a unique test password.
          </p>
        </section>
        <section className="auth-card">
          {status ? (
            <div role="status">
              <h2>
                {status === "active" ? "Account created" : "Approval pending"}
              </h2>
              <p>
                {status === "active"
                  ? "You can now sign in to your borrower account."
                  : "Your request has been saved. Ask the platform operator to verify your role and approve your account."}
              </p>
              <a className="btn full" href={signIn}>
                Back to sign in
              </a>
            </div>
          ) : challenge ? (
            <OtpStep
              challenge={challenge}
              title="Verify your email"
              actionLabel="Verify registration"
              backLabel="Edit registration"
              doneLabel="Verified"
              intro={<>Enter the code to complete registration.</>}
              verify={async (challenge_id, code) => {
                const result = await api<{ status: "active" | "pending" }>(
                  "/auth/register/verify",
                  { asToken: "", body: { challenge_id, code } },
                );
                setStatus(result.status);
              }}
              onRestart={(msg) => {
                setChallenge(null);
                setError(msg || "");
              }}
            />
          ) : (
            <>
              <h2>
                <UserPlus size={18} /> Register as {portal.role}
              </h2>
              <form onSubmit={submit}>
                <label className="field">
                  Full name
                  <input
                    name="name"
                    autoComplete="name"
                    required
                    minLength={2}
                    maxLength={80}
                  />
                </label>
                <label className="field">
                  Email
                  <input
                    name="email"
                    type="email"
                    autoComplete="email"
                    required
                    maxLength={254}
                  />
                </label>
                <label className="field">
                  Password
                  <input
                    name="password"
                    type="password"
                    autoComplete="new-password"
                    required
                    minLength={12}
                    maxLength={128}
                    placeholder="At least 12 characters"
                  />
                </label>
                <label className="field">
                  Confirm password
                  <input
                    name="confirm"
                    type="password"
                    autoComplete="new-password"
                    required
                    maxLength={128}
                  />
                </label>
                {error && (
                  <div className="auth-error" role="alert">
                    {error}
                  </div>
                )}
                <button className="btn full" disabled={busy}>
                  {busy ? "Sending…" : "Send verification code"}
                </button>
              </form>
              <p>
                Already registered? <a href={signIn}>Sign in</a>
              </p>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
