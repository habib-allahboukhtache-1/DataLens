import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { Providers } from "@/components/providers";

import { AuthScreen } from "./auth-screen";

function sessionResponse() {
  return new Response(
    JSON.stringify({
      auth_required: true,
      owner_exists: true,
      authenticated: true,
      username: "owner",
      expires_in_seconds: 3600,
    }),
    { status: 201, headers: { "Content-Type": "application/json" } },
  );
}

describe("AuthScreen", () => {
  it("submits the first-run owner setup to the API", async () => {
    const fetchMock = vi.fn().mockResolvedValue(sessionResponse());
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(
      <Providers>
        <AuthScreen ownerExists={false} />
      </Providers>,
    );

    expect(screen.getByRole("heading", { name: "Create the owner account" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("Username"), "owner");
    await user.type(screen.getByLabelText("Password"), "correct-horse-battery");
    await user.type(screen.getByLabelText("Confirm password"), "correct-horse-battery");
    await user.click(screen.getByRole("button", { name: /create owner account/i }));

    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toContain("/api/v1/auth/setup");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
    expect(JSON.parse(init.body)).toEqual({
      username: "owner",
      password: "correct-horse-battery",
    });
  });

  it("blocks mismatched password confirmation before calling the API", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(
      <Providers>
        <AuthScreen ownerExists={false} />
      </Providers>,
    );
    await user.type(screen.getByLabelText("Username"), "owner");
    await user.type(screen.getByLabelText("Password"), "correct-horse-battery");
    await user.type(screen.getByLabelText("Confirm password"), "something-else-entirely");
    await user.click(screen.getByRole("button", { name: /create owner account/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/does not match/i);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("shows the login form when an owner already exists", () => {
    render(
      <Providers>
        <AuthScreen ownerExists />
      </Providers>,
    );
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Confirm password")).not.toBeInTheDocument();
  });
});
