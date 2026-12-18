import { apiGet, apiPost } from "./client";

/** Owner authentication API (single-user account). */

export interface AuthStatus {
  auth_required: boolean;
  owner_exists: boolean;
  authenticated: boolean;
  username: string | null;
  role: string | null;
  registration_allowed: boolean;
}

export interface AuthSession extends AuthStatus {
  expires_in_seconds: number;
}

export interface Credentials {
  username: string;
  password: string;
}

export function fetchAuthStatus(signal?: AbortSignal): Promise<AuthStatus> {
  return apiGet<AuthStatus>("/api/v1/auth/status", signal);
}

export function setupOwner(credentials: Credentials, signal?: AbortSignal): Promise<AuthSession> {
  return apiPost<AuthSession>("/api/v1/auth/setup", credentials, signal);
}

export function login(credentials: Credentials, signal?: AbortSignal): Promise<AuthSession> {
  return apiPost<AuthSession>("/api/v1/auth/login", credentials, signal);
}

export function register(credentials: Credentials, signal?: AbortSignal): Promise<AuthSession> {
  return apiPost<AuthSession>("/api/v1/auth/register", credentials, signal);
}

export function logout(signal?: AbortSignal): Promise<AuthStatus> {
  return apiPost<AuthStatus>("/api/v1/auth/logout", {}, signal);
}

export function changePassword(
  payload: { current_password: string; new_password: string },
  signal?: AbortSignal,
): Promise<AuthSession> {
  return apiPost<AuthSession>("/api/v1/auth/password", payload, signal);
}
