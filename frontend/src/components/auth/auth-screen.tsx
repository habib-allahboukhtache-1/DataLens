"use client";

import { AlertCircle, Database, Loader2, LockKeyhole, UserRound } from "lucide-react";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useLogin, useRegister, useSetupOwner } from "@/lib/hooks/use-auth";

/**
 * Full-page sign-in / first-run setup / member registration. Credentials are
 * posted to the backend, which sets an HttpOnly session cookie - the token
 * never touches JavaScript state here.
 */
export function AuthScreen({
  ownerExists,
  registrationAllowed = true,
}: {
  ownerExists: boolean;
  registrationAllowed?: boolean;
}) {
  const setupMode = !ownerExists;
  const [registerMode, setRegisterMode] = React.useState(false);
  const register = registerMode && !setupMode;
  const loginMutation = useLogin();
  const setupMutation = useSetupOwner();
  const registerMutation = useRegister();
  const mutation = setupMode ? setupMutation : register ? registerMutation : loginMutation;

  const [username, setUsername] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [confirm, setConfirm] = React.useState("");
  const [localError, setLocalError] = React.useState<string | null>(null);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setLocalError(null);
    if (!username.trim() || !password) {
      setLocalError("Enter your username and password.");
      return;
    }
    if (setupMode || register) {
      if (password.length < 10) {
        setLocalError("The password must be at least 10 characters long.");
        return;
      }
      if (password !== confirm) {
        setLocalError("The password confirmation does not match.");
        return;
      }
    }
    mutation.mutate({ username: username.trim(), password });
  };

  const error = localError ?? (mutation.isError ? mutation.error.message : null);

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-accent-soft via-background to-background px-4 py-10">
      <div className="w-full max-w-md">
        <div className="mb-6 flex items-center justify-center gap-2.5">
          <span className="flex size-10 items-center justify-center rounded-lg bg-primary shadow-card">
            <Database className="size-5 text-primary-foreground" aria-hidden />
          </span>
          <span className="leading-tight">
            <span className="block text-lg font-semibold tracking-tight text-foreground">
              DataLens
            </span>
            <span className="block text-xs text-muted-foreground">Data science workspace</span>
          </span>
        </div>

        <div className="rounded-xl border border-border bg-surface p-6 shadow-card sm:p-8">
          <h1 className="text-lg font-semibold tracking-tight text-foreground">
            {setupMode ? "Create the admin account" : register ? "Create your account" : "Sign in"}
          </h1>
          <p className="mt-1 text-sm leading-relaxed text-muted-foreground">
            {setupMode
              ? "This installation has no accounts yet. The first account is the administrator; you can register more members afterwards."
              : register
                ? "Register a member account. Each account only sees its own datasets, experiments and conversations."
                : "Enter your credentials to access this workspace."}
          </p>

          <form onSubmit={submit} className="mt-5 space-y-4" noValidate>
            <div className="space-y-1.5">
              <label htmlFor="auth-username" className="block text-sm font-medium text-foreground">
                Username
              </label>
              <div className="relative">
                <UserRound
                  className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
                  aria-hidden
                />
                <Input
                  id="auth-username"
                  value={username}
                  autoComplete="username"
                  autoFocus
                  onChange={(event) => setUsername(event.target.value)}
                  className="pl-8"
                  placeholder="owner"
                  disabled={mutation.isPending}
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="auth-password" className="block text-sm font-medium text-foreground">
                Password
              </label>
              <div className="relative">
                <LockKeyhole
                  className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
                  aria-hidden
                />
                <Input
                  id="auth-password"
                  type="password"
                  value={password}
                  autoComplete={setupMode || register ? "new-password" : "current-password"}
                  onChange={(event) => setPassword(event.target.value)}
                  className="pl-8"
                  placeholder={setupMode || register ? "At least 10 characters" : "Your password"}
                  disabled={mutation.isPending}
                />
              </div>
            </div>

            {setupMode || register ? (
              <div className="space-y-1.5">
                <label
                  htmlFor="auth-confirm"
                  className="block text-sm font-medium text-foreground"
                >
                  Confirm password
                </label>
                <Input
                  id="auth-confirm"
                  type="password"
                  value={confirm}
                  autoComplete="new-password"
                  onChange={(event) => setConfirm(event.target.value)}
                  placeholder="Repeat the password"
                  disabled={mutation.isPending}
                />
              </div>
            ) : null}

            {error ? (
              <p
                role="alert"
                className="flex items-start gap-1.5 rounded-md border border-error/30 bg-error/5 px-3 py-2 text-xs text-error"
              >
                <AlertCircle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                <span>{error}</span>
              </p>
            ) : null}

            <Button type="submit" className="w-full" disabled={mutation.isPending}>
              {mutation.isPending ? (
                <Loader2 className="animate-spin" aria-hidden />
              ) : (
                <LockKeyhole aria-hidden />
              )}
              {mutation.isPending
                ? setupMode
                  ? "Creating account…"
                  : register
                    ? "Creating account…"
                    : "Signing in…"
                : setupMode
                  ? "Create admin account"
                  : register
                    ? "Create account"
                    : "Sign in"}
            </Button>

            {!setupMode && registrationAllowed ? (
              <p className="text-center text-xs text-muted-foreground">
                {register ? "Already have an account?" : "Need an account?"}{" "}
                <button
                  type="button"
                  onClick={() => {
                    setRegisterMode((previous) => !previous);
                    setLocalError(null);
                  }}
                  className="font-medium text-primary hover:underline"
                >
                  {register ? "Sign in" : "Create one"}
                </button>
              </p>
            ) : null}
          </form>
        </div>

        <p className="mt-4 text-center text-[11px] leading-relaxed text-muted-foreground">
          Passwords are hashed with Argon2id · sessions use HttpOnly cookies · each
          account sees only its own data.
        </p>
      </div>
    </div>
  );
}
