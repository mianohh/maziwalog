import { useEffect, useRef } from "react";
import { getPaymentStatus } from "../services/api";

// ## ~3 minutes of patience: an STK prompt that the handset never answers
// ## stays PENDING on Safaricom's side, so we stop asking after this long.
const MAX_ATTEMPTS = 45;
const FIRST_DELAY_MS = 2500;
const RETRY_DELAY_MS = 4000;

/**
 * Polls Daraja until a PENDING STK push resolves (SUCCESS/FAILED) or the
 * attempt budget runs out.
 *
 * ## The poll reads payment state, not page state: it starts when a fresh
 * ## checkout request lands and stops the moment the status is no longer
 * ## PENDING. Handlers are kept in a ref so pages can pass fresh closures
 * ## (notices, query invalidation) without restarting the poll.
 */
export function useStkPoll(payment, { onStatus, onError }) {
  const handlersRef = useRef({ onStatus, onError });
  // ## Refresh the handlers after every commit so the poll always calls the
  // ## newest closures, without making them effect dependencies (a fresh
  // ## closure each render would restart the poll on every keystroke).
  useEffect(() => {
    handlersRef.current = { onStatus, onError };
  });

  const checkoutRequestId = payment?.checkout_request_id;
  const status = payment?.status;

  useEffect(() => {
    if (!checkoutRequestId || status !== "PENDING") return undefined;

    let active = true;
    let timer;
    let attempts = 0;

    async function poll() {
      let next;
      try {
        next = await getPaymentStatus(checkoutRequestId);
      } catch (requestError) {
        // ## A transport failure stops the poll; the page shows the error.
        if (active) handlersRef.current.onError?.(requestError);
        return;
      }
      if (!active) return;
      handlersRef.current.onStatus?.(next);
      if (next.status === "PENDING" && attempts < MAX_ATTEMPTS) {
        attempts += 1;
        timer = window.setTimeout(poll, RETRY_DELAY_MS);
      }
    }

    timer = window.setTimeout(poll, FIRST_DELAY_MS);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [checkoutRequestId, status]);
}
