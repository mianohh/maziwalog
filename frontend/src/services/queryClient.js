import { QueryClient } from "@tanstack/react-query";

// A 4xx is the server already answering "no" — retrying it only delays the
// message the user needs. Anything else (network blip, 5xx) gets one retry.
function shouldRetry(failureCount, error) {
  const status = error?.status;
  if (status >= 400 && status < 500) return false;
  return failureCount < 2;
}

// staleTime is what makes navigation feel instant: rows fetched in the last
// 30s are served straight from the cache while the request is still made in
// the background once they age out.
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      gcTime: 5 * 60_000,
      retry: shouldRetry,
      refetchOnWindowFocus: true,
    },
  },
});
