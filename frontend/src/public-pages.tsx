import { useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { ArrowRight, Boxes, ShieldCheck } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";

import { ApiError } from "./api";
import { useAuth } from "./auth-context";

function AuthShell({ children, title, subtitle }: { children: ReactNode; title: string; subtitle: string }) {
  return (
    <main className="auth-page">
      <div className="auth-ambient auth-ambient-one" />
      <div className="auth-ambient auth-ambient-two" />
      <header className="auth-header">
        <Link className="brand" to="/login" aria-label="Nexus AI sign in">
          <span className="brand-mark"><Boxes size={19} strokeWidth={2.2} /></span>
          <span className="brand-name">Nexus<span>AI</span></span>
        </Link>
        <div className="auth-trust"><ShieldCheck size={15} /> Secure workspace access</div>
      </header>
      <section className="auth-card">
        <span className="auth-kicker">CUSTOMER SUPPORT WORKSPACE</span>
        <h1>{title}</h1>
        <p className="auth-subtitle">{subtitle}</p>
        {children}
      </section>
      <footer className="auth-footer">NEXUS AI <span>·</span> INTELLIGENT CUSTOMER SUPPORT</footer>
    </main>
  );
}

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await login(email, password);
      navigate("/dashboard", { replace: true });
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "Unable to sign in right now.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Welcome back" subtitle="Sign in to pick up where your team left off.">
      <form className="auth-form" onSubmit={(event) => void submit(event)}>
        <label>Email address<input autoComplete="email" type="email" required value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@company.com" /></label>
        <label>Password<input autoComplete="current-password" type="password" required value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Enter your password" /></label>
        {error && <p className="form-error" role="alert">{error}</p>}
        <button className="primary-button auth-submit" disabled={busy} type="submit">{busy ? "Signing in…" : "Sign in"}<ArrowRight size={17} /></button>
      </form>
      <p className="auth-switch">New to Nexus AI? <Link to="/register">Create an account</Link></p>
    </AuthShell>
  );
}

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState("");
  const [organizationName, setOrganizationName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await register(fullName, email, password, organizationName);
      navigate("/dashboard", { replace: true });
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "Unable to create your workspace right now.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Create your workspace" subtitle="Set up your team’s customer support hub.">
      <form className="auth-form" onSubmit={(event) => void submit(event)}>
        <label>Your name<input autoComplete="name" required minLength={2} value={fullName} onChange={(event) => setFullName(event.target.value)} placeholder="Olivia Chen" /></label>
        <label>Business name<input autoComplete="organization" required minLength={2} value={organizationName} onChange={(event) => setOrganizationName(event.target.value)} placeholder="Northstar Outfitters" /></label>
        <label>Email address<input autoComplete="email" type="email" required value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@company.com" /></label>
        <label>Password<input autoComplete="new-password" type="password" required minLength={12} value={password} onChange={(event) => setPassword(event.target.value)} placeholder="At least 12 characters" /><small className="field-hint">Use at least 12 characters.</small></label>
        {error && <p className="form-error" role="alert">{error}</p>}
        <button className="primary-button auth-submit" disabled={busy} type="submit">{busy ? "Creating workspace…" : "Create workspace"}<ArrowRight size={17} /></button>
      </form>
      <p className="auth-switch">Already have a workspace? <Link to="/login">Sign in</Link></p>
    </AuthShell>
  );
}
