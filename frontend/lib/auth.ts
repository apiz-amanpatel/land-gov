import type { UserProfile } from "./types";

const TOKEN_KEY = "landgov_access_token";
const USER_KEY = "landgov_user_profile";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.sessionStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.setItem(TOKEN_KEY, token);
}

export function clearAuth(): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.removeItem(TOKEN_KEY);
  window.sessionStorage.removeItem(USER_KEY);
}

export const clearToken = clearAuth;

export function getStoredUser(): UserProfile | null {
  if (typeof window === "undefined") return null;
  const raw = window.sessionStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as UserProfile;
  } catch {
    return null;
  }
}

export function setStoredUser(user: UserProfile): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.setItem(USER_KEY, JSON.stringify(user));
}

const SIMULATION_ROLES = new Set([
  "RESEARCHER",
  "POLICYMAKER",
  "GOVT_OFFICIAL",
  "INSTITUTE",
]);

export function canRunSimulations(user: UserProfile | null): boolean {
  if (!user || user.is_admin) return false;
  return SIMULATION_ROLES.has(user.role);
}
