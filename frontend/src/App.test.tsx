import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";

import App from "./App";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Nexus AI foundation screen", () => {
  it("shows the API connection state returned by the health endpoint", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true }));

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("API connected")).toBeInTheDocument();
    });
    expect(screen.getByRole("heading", { name: /support that moves/i })).toBeInTheDocument();
  });
});
