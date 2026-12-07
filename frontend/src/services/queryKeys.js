import { useAuth } from "../auth/useAuth";

/**
 * The active cooperative, as a string, for building query keys.
 *
 * Every workspace query is tenant-scoped by the X-Cooler-ID header, which
 * changes when the user switches cooperative. The id has to be part of the
 * key or React Query would hand back the previous workspace's cached rows
 * under the new one.
 */
export function useWorkspaceId() {
  const { user } = useAuth();
  return String(user?.active_cooler_id ?? "none");
}
