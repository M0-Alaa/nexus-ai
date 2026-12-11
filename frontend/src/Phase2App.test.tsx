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
});
