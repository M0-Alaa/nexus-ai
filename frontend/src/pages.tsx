import { useEffect, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import {
  ArrowDownRight, ArrowRight, Check, ChevronRight, Headset,
  PackageCheck, Plus, Search, ShoppingBag, Ticket, UsersRound,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";

import { ApiError, api } from "./api";
import type { Customer, DashboardOverview, Member, Order, Role } from "./api";
import { useAuth } from "./auth-context";

function PageHeading({ eyebrow, title, description, action }: { eyebrow: string; title: string; description: string; action?: ReactNode }) {
  return <div className="page-heading"><div><div className="page-eyebrow">{eyebrow}</div><h1>{title}</h1><p>{description}</p></div>{action && <div className="heading-action">{action}</div>}</div>;
}

function ErrorBanner({ message }: { message: string }) {
  return <div className="error-banner" role="alert">{message}</div>;
}

function MetricCard({ label, value, detail, icon: Icon, tone }: { label: string; value: number; detail: string; icon: LucideIcon; tone: string }) {
  return (
    <article className="metric-card">
      <div className={`metric-icon ${tone}`}><Icon size={18} strokeWidth={1.8} /></div>
      <div className="metric-label">{label}</div>
      <div className="metric-value">{value.toLocaleString()}</div>
      <div className="metric-detail"><span className="metric-detail-dot" />{detail}</div>
    </article>
  );
}

function StatusBadge({ value }: { value: string }) {
  return <span className={`status-badge status-${value.toLowerCase().replaceAll("_", "-")}`}><span />{value.replaceAll("_", " ")}</span>;
}

function dateLabel(value: string) {
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" }).format(new Date(value));
}

export function DashboardPage() {
  const { session } = useAuth();
  const [overview, setOverview] = useState<DashboardOverview | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [error, setError] = useState("");
  const [loadedToken, setLoadedToken] = useState("");
  const loading = Boolean(session) && loadedToken !== session?.access_token;

  useEffect(() => {
    if (!session) return;
    let active = true;
    Promise.all([api.overview(session.access_token), api.orders(session.access_token, 6)])
      .then(([data, recentOrders]) => {
        if (!active) return;
        setOverview(data);
        setOrders(recentOrders);
        setError("");
        setLoadedToken(session.access_token);
      })
      .catch((reason: unknown) => {
        if (!active) return;
        setError(reason instanceof ApiError ? reason.message : "Dashboard data could not be loaded.");
        setLoadedToken(session.access_token);
      })
    return () => { active = false; };
  }, [session]);

  return <>
    <PageHeading eyebrow="YOUR SUPPORT PULSE" title={`Good to see you, ${session?.user.full_name.split(" ")[0] ?? "there"}.`} description="Here’s what’s happening across your customer experience today." action={<span className="date-chip"><span className="date-chip-dot" />Workspace overview</span>} />
    {error && <ErrorBanner message={error} />}
    {loading ? <div className="loading-card">Loading workspace metrics…</div> : overview && <>
      <section className="metrics-grid" aria-label="Workspace overview metrics">
        <MetricCard label="Customers" value={overview.customers} detail="In your workspace" icon={UsersRound} tone="tone-blue" />
        <MetricCard label="Orders" value={overview.orders} detail="Customer orders" icon={ShoppingBag} tone="tone-violet" />
        <MetricCard label="Conversations" value={overview.conversations} detail={`${overview.active_conversations} currently active`} icon={Headset} tone="tone-teal" />
        <MetricCard label="Open tickets" value={overview.open_tickets} detail={`${overview.escalated_conversations} conversations escalated`} icon={Ticket} tone="tone-orange" />
      </section>
      <section className="dashboard-lower">
        <article className="panel recent-orders-panel">
          <div className="panel-heading"><div><h2>Recent orders</h2><p>Latest customer activity in this workspace</p></div><Link className="text-link" to="/orders">View all <ArrowRight size={15} /></Link></div>
          {orders.length ? <div className="table-wrap"><table><thead><tr><th>Order</th><th>Customer</th><th>Date</th><th>Status</th><th className="align-right">Total</th></tr></thead><tbody>
            {orders.map((order) => <tr key={order.id}><td className="order-id">{order.order_number}</td><td>{order.customer_name}</td><td className="muted-cell">{dateLabel(order.created_at)}</td><td><StatusBadge value={order.status} /></td><td className="align-right amount-cell">{new Intl.NumberFormat(undefined, { style: "currency", currency: order.currency }).format(Number(order.total_amount))}</td></tr>)}
          </tbody></table></div> : <div className="empty-state"><PackageCheck size={22} /><strong>No orders yet</strong><span>Orders will appear here when they are added to this workspace.</span></div>}
        </article>
        <aside className="panel queue-panel">
          <div className="panel-heading"><div><h2>Support activity</h2><p>Conversation status at a glance</p></div><span className="panel-icon"><Headset size={17} /></span></div>
          <div className="queue-stat"><span className="queue-indicator queue-active" /><span>Active conversations</span><strong>{overview.active_conversations}</strong></div>
          <div className="queue-stat"><span className="queue-indicator queue-resolved" /><span>Resolved conversations</span><strong>{overview.resolved_conversations}</strong></div>
          <div className="queue-stat"><span className="queue-indicator queue-escalated" /><span>Escalated conversations</span><strong>{overview.escalated_conversations}</strong></div>
          <div className="queue-note"><Check size={15} /><span>Numbers reflect current workspace data.</span></div>
        </aside>
      </section>
      <section className="dashboard-shortcuts" aria-label="Workspace shortcuts">
        <Link to="/customers"><span className="shortcut-icon shortcut-customer"><UsersRound size={17} /></span><span><strong>Browse customers</strong><small>View customer records</small></span><ChevronRight size={17} /></Link>
        <Link to="/orders"><span className="shortcut-icon shortcut-orders"><ShoppingBag size={17} /></span><span><strong>Review orders</strong><small>Track recent purchases</small></span><ChevronRight size={17} /></Link>
      </section>
    </>}
  </>;
}

export function CustomersPage() {
  const { session } = useAuth();
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const requestKey = `${session?.access_token ?? ""}:${query}`;
  const [loadedKey, setLoadedKey] = useState("");
  const loading = Boolean(session) && loadedKey !== requestKey;

  useEffect(() => {
    if (!session) return;
    let active = true;
    api.customers(session.access_token, query)
      .then((items) => { if (active) { setCustomers(items); setError(""); setLoadedKey(requestKey); } })
      .catch((reason: unknown) => { if (active) { setError(reason instanceof ApiError ? reason.message : "Customers could not be loaded."); setLoadedKey(requestKey); } });
    return () => { active = false; };
  }, [query, requestKey, session]);

  return <>
    <PageHeading eyebrow="CUSTOMER DIRECTORY" title="Customers" description="Browse customer records belonging to this workspace." action={<span className="count-chip"><UsersRound size={15} />{customers.length} shown</span>} />
    {error && <ErrorBanner message={error} />}
    <section className="panel data-panel">
      <div className="table-toolbar"><div><h2>All customers</h2><p>Search by name or email address</p></div><label className="search-field"><Search size={16} /><input aria-label="Search customers" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search customers" /></label></div>
      {loading ? <div className="loading-card">Loading customers…</div> : customers.length ? <div className="table-wrap"><table><thead><tr><th>Customer</th><th>Email address</th><th>Added</th></tr></thead><tbody>{customers.map((customer) => <tr key={customer.id}><td><div className="customer-cell"><span className="avatar avatar-soft">{customer.full_name.split(/\s+/).map((part) => part[0]).slice(0, 2).join("").toUpperCase()}</span><strong>{customer.full_name}</strong></div></td><td>{customer.email}</td><td className="muted-cell">{dateLabel(customer.created_at)}</td></tr>)}</tbody></table></div> : <div className="empty-state"><UsersRound size={22} /><strong>{query ? "No matching customers" : "No customers yet"}</strong><span>{query ? "Try another name or email address." : "Customer records will appear here when available."}</span></div>}
    </section>
  </>;
}

export function OrdersPage() {
  const { session } = useAuth();
  const [orders, setOrders] = useState<Order[]>([]);
  const [error, setError] = useState("");
  const [loadedToken, setLoadedToken] = useState("");
  const loading = Boolean(session) && loadedToken !== session?.access_token;

  useEffect(() => {
    if (!session) return;
    let active = true;
    api.orders(session.access_token)
      .then((items) => { if (active) { setOrders(items); setError(""); setLoadedToken(session.access_token); } })
      .catch((reason: unknown) => { if (active) { setError(reason instanceof ApiError ? reason.message : "Orders could not be loaded."); setLoadedToken(session.access_token); } });
    return () => { active = false; };
  }, [session]);

  return <>
    <PageHeading eyebrow="ORDER MANAGEMENT" title="Orders" description="Review purchases associated with your current workspace." action={<span className="count-chip"><ShoppingBag size={15} />{orders.length} orders</span>} />
    {error && <ErrorBanner message={error} />}
    <section className="panel data-panel">
      <div className="table-toolbar"><div><h2>All orders</h2><p>Most recent orders appear first</p></div><span className="data-live-label"><span className="pulse-dot" />Workspace data</span></div>
      {loading ? <div className="loading-card">Loading orders…</div> : orders.length ? <div className="table-wrap"><table><thead><tr><th>Order</th><th>Customer</th><th>Order date</th><th>Status</th><th className="align-right">Total</th></tr></thead><tbody>{orders.map((order) => <tr key={order.id}><td className="order-id">{order.order_number}</td><td>{order.customer_name}</td><td className="muted-cell">{dateLabel(order.created_at)}</td><td><StatusBadge value={order.status} /></td><td className="align-right amount-cell">{new Intl.NumberFormat(undefined, { style: "currency", currency: order.currency }).format(Number(order.total_amount))}</td></tr>)}</tbody></table></div> : <div className="empty-state"><PackageCheck size={22} /><strong>No orders yet</strong><span>Orders added to this workspace will show up here.</span></div>}
    </section>
  </>;
}

export function WorkspacePage() {
  const { session, createOrganization } = useAuth();
  const navigate = useNavigate();
  const [workspaceName, setWorkspaceName] = useState("");
  const [memberEmail, setMemberEmail] = useState("");
  const [memberRole, setMemberRole] = useState<Role>("support_agent");
  const [members, setMembers] = useState<Member[]>([]);
  const isAdmin = session?.current_organization.role === "business_admin";
  const [loadedMembersToken, setLoadedMembersToken] = useState("");
  const loadingMembers = Boolean(session && isAdmin) && loadedMembersToken !== session?.access_token;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    if (!session || !isAdmin) return;
    let active = true;
    api.members(session.access_token)
      .then((items) => { if (active) { setMembers(items); setLoadedMembersToken(session.access_token); } })
      .catch((reason: unknown) => { if (active) { setError(reason instanceof ApiError ? reason.message : "Workspace members could not be loaded."); setLoadedMembersToken(session.access_token); } });
    return () => { active = false; };
  }, [isAdmin, session]);

  async function submitWorkspace(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!workspaceName.trim()) return;
    setBusy(true); setError(""); setSuccess("");
    try {
      await createOrganization(workspaceName.trim());
      navigate("/dashboard");
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "Workspace could not be created.");
    } finally { setBusy(false); }
  }

  async function submitMember(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session) return;
    setBusy(true); setError(""); setSuccess("");
    try {
      const member = await api.addMember(session.access_token, memberEmail.trim(), memberRole);
      setMembers((current) => [...current, member]);
      setMemberEmail("");
      setSuccess(`${member.full_name} was added to this workspace.`);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "The member could not be added.");
    } finally { setBusy(false); }
  }

  return <>
    <PageHeading eyebrow="WORKSPACE SETTINGS" title="Workspace" description="Manage the teams and people connected to your support workspace." />
    {error && <ErrorBanner message={error} />}
    {success && <div className="success-banner" role="status"><Check size={16} />{success}</div>}
    <div className="workspace-grid">
      <section className="panel workspace-card">
        <div className="panel-heading"><div><h2>Current workspace</h2><p>Details for the selected team</p></div><span className="workspace-card-icon"><UsersRound size={18} /></span></div>
        <div className="workspace-detail"><span className="workspace-large-icon">{session?.current_organization.name.slice(0, 1).toUpperCase()}</span><div><strong>{session?.current_organization.name}</strong><small>{session?.current_organization.slug}</small></div></div>
        <div className="detail-row"><span>Your role</span><strong>{isAdmin ? "Business Admin" : "Support Agent"}</strong></div>
        <div className="detail-row"><span>Workspace access</span><strong className="access-active"><span />Active</strong></div>
      </section>
      <section className="panel workspace-card create-workspace-card">
        <div className="panel-heading"><div><h2>Create a workspace</h2><p>Start a separate space for another team</p></div><span className="workspace-card-icon"><Plus size={18} /></span></div>
        <form className="inline-form" onSubmit={(event) => void submitWorkspace(event)}>
          <label>Workspace name<input required minLength={2} maxLength={160} value={workspaceName} onChange={(event) => setWorkspaceName(event.target.value)} placeholder="e.g. Northstar Returns" /></label>
          <button className="primary-button" type="submit" disabled={busy || !isAdmin}>{busy ? "Creating…" : "Create workspace"}<ArrowRight size={16} /></button>
          {!isAdmin && <small className="field-hint">Only Business Admins can create workspaces.</small>}
        </form>
      </section>
      {isAdmin && <section className="panel team-panel">
        <div className="panel-heading"><div><h2>Team members</h2><p>People who can access this workspace</p></div><span className="count-chip">{members.length} members</span></div>
        <form className="member-form" onSubmit={(event) => void submitMember(event)}>
          <label className="member-email-field">Add a registered user<input required type="email" value={memberEmail} onChange={(event) => setMemberEmail(event.target.value)} placeholder="teammate@company.com" /></label>
          <label className="member-role-field">Workspace role<select value={memberRole} onChange={(event) => setMemberRole(event.target.value as Role)}><option value="support_agent">Support Agent</option><option value="business_admin">Business Admin</option></select></label>
          <button className="primary-button" type="submit" disabled={busy}><Plus size={16} />Add member</button>
        </form>
        {loadingMembers ? <div className="loading-card">Loading team…</div> : <div className="member-list">{members.map((member) => <div className="member-row" key={member.user_id}><span className="avatar avatar-soft">{member.full_name.split(/\s+/).map((part) => part[0]).slice(0, 2).join("").toUpperCase()}</span><div className="member-info"><strong>{member.full_name}</strong><small>{member.email}</small></div><span className={`role-pill ${member.role}`}>{member.role === "business_admin" ? "Business Admin" : "Support Agent"}</span></div>)}</div>}
      </section>}
      <section className="workspace-footnote"><ArrowDownRight size={15} /> Workspace membership and customer data follow your current organization.</section>
    </div>
  </>;
}
