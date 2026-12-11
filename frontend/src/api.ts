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
export type KnowledgeDocument = {
  id: string;
  filename: string;
  file_extension: string;
  content_type: string;
  file_size_bytes: number;
  status: "queued" | "processing" | "completed" | "failed";
  processing_error: string | null;
  chunk_count: number;
  embedding_provider: string | null;
  embedding_model: string | null;
  embedding_dimensions: number | null;
  created_at: string;
  updated_at: string;
};
export type KnowledgeCitation = {
  chunk_id: string;
  document_id: string;
  label: string;
  filename: string;
  page_number: number | null;
  chunk_index: number;
  relevance_score: number;
  excerpt: string;
};
export type KnowledgeSearchResult = { query: string; sources: KnowledgeCitation[] };
export type KnowledgeAnswer = {
  query: string;
  answer: string | null;
  citations: KnowledgeCitation[];
};

const baseUrl = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

async function request<T>(path: string, token?: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body !== undefined && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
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
  knowledgeDocuments: (token: string) => request<KnowledgeDocument[]>("/knowledge-base/documents", token),
  uploadKnowledgeDocument: (token: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<KnowledgeDocument>("/knowledge-base/documents", token, { method: "POST", body: form });
  },
  retryKnowledgeDocument: (token: string, documentId: string) =>
    request<KnowledgeDocument>(`/knowledge-base/documents/${documentId}/retry`, token, { method: "POST" }),
  deleteKnowledgeDocument: (token: string, documentId: string) =>
    request<void>(`/knowledge-base/documents/${documentId}`, token, { method: "DELETE" }),
  searchKnowledgeBase: (token: string, query: string) => request<KnowledgeSearchResult>(
    "/knowledge-base/search", token, { method: "POST", body: JSON.stringify({ query }) },
  ),
  answerFromKnowledgeBase: (token: string, query: string) => request<KnowledgeAnswer>(
    "/knowledge-base/answer", token, { method: "POST", body: JSON.stringify({ query }) },
  ),
};
