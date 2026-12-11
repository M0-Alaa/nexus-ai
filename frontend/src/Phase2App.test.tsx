import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";

import Phase2App from "./Phase2App";

const session = {
  access_token: "test-token",
  token_type: "bearer",
  expires_in: 900,
  user: { id: "user-1", full_name: "Olivia Chen", email: "olivia@example.com" },
  current_organization: {
    id: "org-1", name: "Northstar Outfitters", slug: "northstar-outfitters", role: "business_admin",
  },
  organizations: [
    { id: "org-1", name: "Northstar Outfitters", slug: "northstar-outfitters", role: "business_admin" },
  ],
};

function response(body: unknown, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => body };
}

function mockAuthenticatedApi() {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    void init;
    const url = String(input);
    if (url.endsWith("/auth/login") || url.endsWith("/auth/register")) return response(session, 201);
    if (url.endsWith("/dashboard/overview")) {
      return response({ customers: 24, orders: 36, conversations: 10, active_conversations: 2, resolved_conversations: 3, escalated_conversations: 1, open_tickets: 2 });
    }
    if (url.endsWith("/knowledge-base/documents")) return response([]);
    if (url.includes("/orders")) return response([]);
    return response({ detail: "Not found" }, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  window.history.replaceState({}, "", "/");
  vi.unstubAllGlobals();
});

describe("Nexus AI protected application", () => {
  it("redirects a protected route to sign in without a session", async () => {
    window.history.replaceState({}, "", "/customers");
    render(<Phase2App />);

    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
    expect(screen.getByLabelText("Email address")).toBeInTheDocument();
  });

  it("authenticates through the API and loads tenant dashboard data", async () => {
    const fetchMock = mockAuthenticatedApi();
    render(<Phase2App />);
    fireEvent.change(screen.getByLabelText("Email address"), { target: { value: "olivia@example.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "safe-password-value" } });
    fireEvent.click(screen.getByRole("button", { name: /sign in/i }));

    expect(await screen.findByRole("heading", { name: /good to see you, olivia/i })).toBeInTheDocument();
    expect(await screen.findByText("24", { selector: ".metric-value" })).toBeInTheDocument();
    const loginCall = fetchMock.mock.calls.find(([input]) => String(input).endsWith("/auth/login"));
    expect(loginCall?.[1]?.method).toBe("POST");
    expect(JSON.parse(String(loginCall?.[1]?.body))).toEqual({ email: "olivia@example.com", password: "safe-password-value" });
  });

  it("shows the backend credential error without faking a login", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => response({ detail: "Invalid or expired authentication credentials" }, 401)));
    render(<Phase2App />);
    fireEvent.change(screen.getByLabelText("Email address"), { target: { value: "olivia@example.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "wrong-password-value" } });
    fireEvent.click(screen.getByRole("button", { name: /sign in/i }));

    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Invalid or expired authentication credentials"));
    expect(screen.getByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
  });

  it("opens the protected Knowledge Base and displays retrieved source citations", async () => {
    const fetchMock = mockAuthenticatedApi();
    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/auth/login")) return response(session, 200);
      if (url.endsWith("/knowledge-base/documents")) return response([]);
      if (url.endsWith("/knowledge-base/search")) return response({
        query: "What is the return window?",
        sources: [{
          chunk_id: "chunk-1", document_id: "doc-1", label: "S1", filename: "returns.md",
          page_number: 2, chunk_index: 0, relevance_score: 0.92,
          excerpt: "Eligible items can be returned within 30 days of delivery.",
        }],
      });
      if (url.endsWith("/dashboard/overview")) {
        return response({ customers: 24, orders: 36, conversations: 10, active_conversations: 2, resolved_conversations: 3, escalated_conversations: 1, open_tickets: 2 });
      }
      if (url.includes("/orders")) return response([]);
      void init;
      return response({ detail: "Not found" }, 404);
    });
    render(<Phase2App />);
    fireEvent.change(screen.getByLabelText("Email address"), { target: { value: "olivia@example.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "safe-password-value" } });
    fireEvent.click(screen.getByRole("button", { name: /sign in/i }));
    fireEvent.click(await screen.findByRole("link", { name: /knowledge base/i }));

    expect(await screen.findByRole("heading", { name: "Knowledge Base" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Ask a question about your documents"), {
      target: { value: "What is the return window?" },
    });
    fireEvent.click(screen.getByRole("button", { name: /find sources/i }));

    expect(await screen.findByText("returns.md - page 2")).toBeInTheDocument();
    expect(screen.getByText("92% match")).toBeInTheDocument();
    const searchCall = fetchMock.mock.calls.find(([input]) => String(input).endsWith("/knowledge-base/search"));
    expect(searchCall?.[1]?.method).toBe("POST");
    expect(JSON.parse(String(searchCall?.[1]?.body))).toEqual({ query: "What is the return window?" });
  });

  it("uploads documents as multipart data and shows the backend processing status", async () => {
    const document = {
      id: "doc-1", filename: "returns.txt", file_extension: ".txt", content_type: "text/plain",
      file_size_bytes: 128, status: "completed", processing_error: null, chunk_count: 2,
      embedding_model: "text-embedding-3-small", created_at: "2026-12-11T00:00:00Z",
      updated_at: "2026-12-11T00:00:00Z",
    };
    let saved = false;
    let documentListReadsAfterUpload = 0;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/auth/login")) return response(session, 200);
      if (url.endsWith("/knowledge-base/documents")) {
        if (init?.method === "POST") {
          saved = true;
          return response(document, 202);
        }
        if (!saved) return response([]);
        documentListReadsAfterUpload += 1;
        return response([
          documentListReadsAfterUpload === 1 ? { ...document, status: "queued", chunk_count: 0 } : document,
        ]);
      }
      if (url.endsWith("/dashboard/overview")) {
        return response({ customers: 24, orders: 36, conversations: 10, active_conversations: 2, resolved_conversations: 3, escalated_conversations: 1, open_tickets: 2 });
      }
      if (url.includes("/orders")) return response([]);
      void init;
      return response({ detail: "Not found" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<Phase2App />);
    fireEvent.change(screen.getByLabelText("Email address"), { target: { value: "olivia@example.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "safe-password-value" } });
    fireEvent.click(screen.getByRole("button", { name: /sign in/i }));
    fireEvent.click(await screen.findByRole("link", { name: /knowledge base/i }));
    await screen.findByRole("heading", { name: "Knowledge Base" });
    const file = new File(["Returns are accepted within 30 days."], "returns.txt", { type: "text/plain" });
    fireEvent.change(screen.getByLabelText("Choose a PDF, TXT, or Markdown document"), {
      target: { files: [file] },
    });

    expect(await screen.findByText("returns.txt")).toBeInTheDocument();
    expect(await screen.findByText("completed", { selector: ".kb-status" })).toBeInTheDocument();
    const uploadCall = fetchMock.mock.calls.find(([input, init]) =>
      String(input).endsWith("/knowledge-base/documents") && init?.method === "POST",
    );
    expect(uploadCall?.[1]?.body).toBeInstanceOf(FormData);
    expect(new Headers(uploadCall?.[1]?.headers).has("Content-Type")).toBe(false);
  });
});
