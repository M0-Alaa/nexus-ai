import { useState } from "react";
import {
  Activity, BookOpenText, Boxes, ChevronDown, CircleHelp, Command, LayoutDashboard, LogOut, Menu,
  Settings2, ShoppingBag, UsersRound, X,
} from "lucide-react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";

import { useAuth } from "./auth-context";

const navigation = [
  { label: "Overview", path: "/dashboard", icon: LayoutDashboard },
  { label: "Customers", path: "/customers", icon: UsersRound },
  { label: "Orders", path: "/orders", icon: ShoppingBag },
  { label: "Knowledge Base", path: "/knowledge-base", icon: BookOpenText },
  { label: "Workspace", path: "/workspace", icon: Settings2 },
];

export function AppLayout() {
  const { session, selectOrganization, logout } = useAuth();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [workspaceError, setWorkspaceError] = useState("");
  if (!session) return null;
  const currentSession = session;

  async function switchWorkspace(organizationId: string) {
    if (organizationId === currentSession.current_organization.id) return;
    setWorkspaceError("");
    try {
      await selectOrganization(organizationId);
      navigate("/dashboard");
    } catch {
      setWorkspaceError("Workspace could not be changed. Refresh and try again.");
    }
  }

  async function signOut() {
    await logout().catch(() => undefined);
    navigate("/login", { replace: true });
  }

  return (
    <div className="app-frame">
      {menuOpen && <button className="mobile-scrim" aria-label="Close navigation" onClick={() => setMenuOpen(false)} />}
      <aside className={`sidebar ${menuOpen ? "sidebar-open" : ""}`}>
        <div className="sidebar-brand">
          <span className="brand-mark"><Boxes size={19} strokeWidth={2.2} /></span>
          <span className="brand-name">Nexus<span>AI</span></span>
          <button className="icon-button sidebar-close" onClick={() => setMenuOpen(false)} aria-label="Close navigation"><X size={18} /></button>
        </div>
        <div className="workspace-control">
          <span className="workspace-logo">{currentSession.current_organization.name.slice(0, 1).toUpperCase()}</span>
          <label className="workspace-select-wrap">
            <span className="workspace-label">WORKSPACE</span>
            <select aria-label="Workspace selector" value={currentSession.current_organization.id} onChange={(event) => void switchWorkspace(event.target.value)}>
              {currentSession.organizations.map((organization) => <option value={organization.id} key={organization.id}>{organization.name}</option>)}
            </select>
          </label>
          <ChevronDown className="workspace-chevron" size={15} />
        </div>
        {workspaceError && <p className="inline-error">{workspaceError}</p>}
        <div className="nav-caption">WORKSPACE</div>
        <nav className="side-nav" aria-label="Main navigation">
          {navigation.map(({ label, path, icon: Icon }) => (
            <NavLink key={path} to={path} onClick={() => setMenuOpen(false)} className={({ isActive }) => `nav-link ${isActive ? "nav-link-active" : ""}`}>
              <Icon size={18} strokeWidth={1.8} /><span>{label}</span>
              {path === "/dashboard" && <span className="nav-live-dot" aria-label="Current view" />}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-spacer" />
        <NavLink className="sidebar-help" to="/workspace"><span className="help-icon"><CircleHelp size={17} /></span><div><strong>Workspace details</strong><span>Manage members and access</span></div></NavLink>
        <div className="sidebar-footer"><Command size={14} /> Nexus AI <span>v0.2</span></div>
      </aside>

      <div className="main-column">
        <header className="topbar">
          <div className="topbar-left">
            <button className="icon-button mobile-menu" onClick={() => setMenuOpen(true)} aria-label="Open navigation"><Menu size={20} /></button>
            <div className="breadcrumb"><span>Workspace</span><span className="breadcrumb-divider">/</span><strong>{currentSession.current_organization.name}</strong></div>
          </div>
          <div className="topbar-right">
            <div className="profile-wrap">
              <button className="profile-button" onClick={() => setProfileOpen(!profileOpen)} aria-expanded={profileOpen}>
                <span className="avatar">{currentSession.user.full_name.split(/\s+/).map((part) => part[0]).slice(0, 2).join("").toUpperCase()}</span>
                <span className="profile-details"><strong>{currentSession.user.full_name}</strong><small>{currentSession.current_organization.role === "business_admin" ? "Business Admin" : "Support Agent"}</small></span>
                <ChevronDown size={15} />
              </button>
              {profileOpen && <div className="profile-menu">
                <div className="profile-menu-head"><strong>{currentSession.user.full_name}</strong><span>{currentSession.user.email}</span></div>
                <NavLink to="/workspace" onClick={() => setProfileOpen(false)}><Settings2 size={16} /> Workspace settings</NavLink>
                <button onClick={() => void signOut()}><LogOut size={16} /> Sign out</button>
              </div>}
            </div>
          </div>
        </header>
        <main className="page-content"><Outlet /></main>
      </div>
      <div className="accessibility-status" aria-hidden="true"><Activity size={12} /> Secure workspace</div>
    </div>
  );
}
