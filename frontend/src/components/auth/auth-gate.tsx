"use client";

import { useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import * as React from "react";

import { ErrorState } from "@/components/feedback/states";
import { useAuthStatus } from "@/lib/hooks/use-auth";

import { AuthScreen } from "./auth-screen";

/**
 * Blocks the workspace until the owner is authenticated when the backend
 * requires it. In explicitly-configured local development (`AUTH_REQUIRED=false`)
 * it renders the app directly.
 */
export function AuthGate({ children }: { children: React.ReactNode }) {
  const statusQuery = useAuthStatus();
  const queryClient = useQueryClient();

  // Any API 401 re-checks the session so the login screen appears immediately.
  React.useEffect(() => {
    const handler = () => {
      void queryClient.invalidateQueries({ queryKey: ["auth", "status"] });
    };
    window.addEventListener("dw:unauthorized", handler);
    return () => window.removeEventListener("dw:unauthorized", handler);
  }, [queryClient]);

  if (statusQuery.isPending) {
    return (
      <div
        className="flex min-h-screen items-center justify-center gap-2 text-sm text-muted-foreground"
        role="status"
      >
        <Loader2 className="size-4 animate-spin" aria-hidden />
        Checking session…
      </div>
    );
  }

  if (statusQuery.isError || !statusQuery.data) {
    return (
      <div className="flex min-h-screen items-center justify-center px-4">
        <ErrorState
          title="Cannot reach the DataLens API"
          message={
            statusQuery.error instanceof Error ? statusQuery.error.message : undefined
          }
          onRetry={() => void statusQuery.refetch()}
        />
      </div>
    );
  }

  const status = statusQuery.data;
  if (!status.auth_required || status.authenticated) {
    return <>{children}</>;
  }
  return (
    <AuthScreen
      ownerExists={status.owner_exists}
      registrationAllowed={status.registration_allowed}
    />
  );
}
