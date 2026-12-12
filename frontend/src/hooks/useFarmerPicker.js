import { useQuery } from "@tanstack/react-query";
import { getFarmers } from "../services/api";
import { useWorkspaceId } from "../services/queryKeys";

/**
 * The active-member list behind the farmer dropdowns.
 *
 * ## One shared query key keeps intake, agrovet and M-Pesa on a single
 * ## cache entry instead of three parallel downloads of the same rows.
 */
export function useFarmerPicker() {
  const workspaceId = useWorkspaceId();
  const query = useQuery({
    queryKey: ["farmers", "picker", workspaceId],
    queryFn: getFarmers,
  });

  const farmers = (query.data || []).filter((farmer) => farmer.is_active);
  return { ...query, farmers };
}
