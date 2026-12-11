export type Role = "business_admin" | "support_agent";

export type User = { id: string; full_name: string; email: string };
export type Organization = { id: string; name: string; slug: string; role: Role };
export type AuthSession = {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: User;
  current_organization: Organization;
  organizations: Organization[];
};
export type Profile = Omit<AuthSession, "access_token" | "token_type" | "expires_in">;
export type DashboardOverview = {
  customers: number;
  orders: number;
  conversations: number;
  active_conversations: number;
  resolved_conversations: number;
  escalated_conversations: number;
  open_tickets: number;
};
export type Customer = { id: string; full_name: string; email: string; created_at: string };
export type Order = {
  id: string;
  order_number: string;
  customer_name: string;
  status: string;
  total_amount: string;
  currency: string;
  created_at: string;
};
export type Member = {
  user_id: string;
  full_name: string;
  email: string;
  role: Role;
  created_at: string;
};

const baseUrl = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

async function request<T>(path: string, token?: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body !== undefined) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let response: Response;
  try {
    response = await fetch(`${baseUrl}/api/v1${path}`, { ...options, headers });
  } catch {
    throw new ApiError("The Nexus AI service could not be reached. Check your connection and retry.", 0);
  }
  if (response.status === 204) return undefined as T;
  const data = (await response.json().catch(() => null)) as { detail?: unknown } | null;
  if (!response.ok) {
    const detail = data?.detail;
    const message = typeof detail === "string" ? detail : "The request could not be completed.";
    throw new ApiError(message, response.status);
  }
  return data as T;
}

export const api = {
  login: (email: string, password: string) => request<AuthSession>("/auth/login", undefined, {
    method: "POST", body: JSON.stringify({ email, password }),
  }),
  register: (fullName: string, email: string, password: string, organizationName: string) =>
    request<AuthSession>("/auth/register", undefined, {
      method: "POST",
      body: JSON.stringify({ full_name: fullName, email, password, organization_name: organizationName }),
    }),
  me: (token: string) => request<Profile>("/auth/me", token),
  logout: (token: string) => request<{ logged_out: boolean }>("/auth/logout", token, { method: "POST" }),
  selectOrganization: (token: string, id: string) =>
    request<AuthSession>(`/organizations/${id}/select`, token, { method: "POST" }),
  createOrganization: (token: string, name: string) => request<AuthSession>("/organizations", token, {
    method: "POST", body: JSON.stringify({ name }),
  }),
  overview: (token: string) => request<DashboardOverview>("/dashboard/overview", token),
  customers: (token: string, search: string) => {
    const query = search.trim() ? `?search=${encodeURIComponent(search.trim())}` : "";
    return request<Customer[]>(`/customers${query}`, token);
  },
  orders: (token: string, limit = 50) => request<Order[]>(`/orders?limit=${limit}`, token),
  members: (token: string) => request<Member[]>("/organizations/current/members", token),
  addMember: (token: string, email: string, role: Role) => request<Member>(
    "/organizations/current/members", token, { method: "POST", body: JSON.stringify({ email, role }) },
  ),
};
