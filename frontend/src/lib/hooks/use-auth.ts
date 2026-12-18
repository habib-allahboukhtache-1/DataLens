"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  fetchAuthStatus,
  login,
  logout,
  register,
  setupOwner,
  type Credentials,
} from "@/lib/api/auth";

export const AUTH_STATUS_KEY = ["auth", "status"] as const;

export function useAuthStatus() {
  return useQuery({
    queryKey: AUTH_STATUS_KEY,
    queryFn: ({ signal }) => fetchAuthStatus(signal),
    staleTime: 15_000,
    retry: 1,
  });
}

function useAuthMutation<TArgs>(mutationFn: (args: TArgs) => Promise<unknown>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["auth"] });
    },
  });
}

export function useLogin() {
  return useAuthMutation((credentials: Credentials) => login(credentials));
}

export function useSetupOwner() {
  return useAuthMutation((credentials: Credentials) => setupOwner(credentials));
}

export function useRegister() {
  return useAuthMutation((credentials: Credentials) => register(credentials));
}

export function useLogout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => logout(),
    onSuccess: (status) => {
      // Update the gate immediately, then drop every other cached query.
      queryClient.setQueryData(AUTH_STATUS_KEY, status);
      queryClient.removeQueries({
        predicate: (query) => query.queryKey[0] !== "auth",
      });
      void queryClient.invalidateQueries({ queryKey: AUTH_STATUS_KEY });
    },
  });
}
