import { useAuth } from "../auth/useAuth";

/**
 * The cooperative workspaces of the signed-in member and the active one.
 *
 * ## Coolers arrive either directly (staff) or through memberships (member);
 * ## pages only ever need the flattened list and the cooler object matching
 * ## ``active_cooler_id`` (receipts, workspace switcher, brand lockup).
 */
export function useActiveCooler() {
  const { user } = useAuth();
  const workspaces =
    user.coolers || user.memberships?.map((membership) => membership.cooler) || [];
  const cooler = workspaces.find(
    (workspace) => String(workspace.id) === String(user.active_cooler_id),
  );
  return { workspaces, cooler };
}
