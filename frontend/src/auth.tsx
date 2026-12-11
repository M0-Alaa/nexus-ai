import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

import { api } from "./api";
import { AuthContext } from "./auth-context";
import type { AuthContextValue } from "./auth-context";
import type { AuthSession, Profile } from "./api";
const storageKey = "nexus-ai.session";

function readStoredSession(): AuthSession | null {
  try {
    const stored = sessionStorage.getItem(storageKey);
    return stored ? (JSON.parse(stored) as AuthSession) : null;
  } catch {
    sessionStorage.removeItem(storageKey);
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<AuthSession | null>(readStoredSession);
  const [initializing, setInitializing] = useState(Boolean(session));

  function saveSession(nextSession: AuthSession | null) {
    setSession(nextSession);
    if (nextSession) sessionStorage.setItem(storageKey, JSON.stringify(nextSession));
    else sessionStorage.removeItem(storageKey);
  }

  useEffect(() => {
    if (!session) return;
    let active = true;
    api.me(session.access_token)
      .then((profile: Profile) => {
        if (active) saveSession({ ...session, ...profile });
      })
      .catch(() => { if (active) saveSession(null); })
      .finally(() => { if (active) setInitializing(false); });
    return () => { active = false; };
    // Validate the session once on app startup.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const value = useMemo<AuthContextValue>(() => ({
    session,
    initializing,
    async login(email, password) { saveSession(await api.login(email, password)); },
    async register(fullName, email, password, organizationName) {
      saveSession(await api.register(fullName, email, password, organizationName));
    },
    async logout() {
      if (!session) return;
      try { await api.logout(session.access_token); }
      finally { saveSession(null); }
    },
    async selectOrganization(organizationId) {
      if (session) saveSession(await api.selectOrganization(session.access_token, organizationId));
    },
    async createOrganization(name) {
      if (session) saveSession(await api.createOrganization(session.access_token, name));
    },
  }), [initializing, session]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
