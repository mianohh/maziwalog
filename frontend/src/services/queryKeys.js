import { useAuth } from "../auth/useAuth";

/**
 * The active cooperative as a string.
 *
 * ## The id must be part of every query key: the X-Cooler-ID header changes
 * on workspace switch, and without it React Query would serve the previous
 * cooperative's cached rows.
 */
export function useWorkspaceId() {
  const { user } = useAuth();
  return String(user?.active_cooler_id ?? "none");
}
