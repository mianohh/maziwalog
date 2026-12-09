import { useCallback, useEffect, useMemo, useState } from "react";
import AuthContext from "./context";
import { queryClient } from "../services/queryClient";
import {
  clearToken,
  completeWorkspaceSetup as requestWorkspaceSetup,
  getCoolerId,
  getCurrentUser,
  registerAccount,
  getSessionToken,
  getToken,
  login as requestLogin,
  logoutRequest,
  setCoolerId,
  setToken,
} from "../services/api";

function preferredWorkspace(identity) {
  const memberships = identity?.memberships || [];
  const remembered = getCoolerId() || identity?.active_cooler_id;

  if (identity?.is_staff) {
    const coolers = identity.coolers || [];
    const match = coolers.find(
      (item) => String(item.id) === String(remembered),
    );
    if (match) return { cooler: match };
    // ## Mirrors the API's fallback to the first cooler.
    if (coolers.length) return { cooler: coolers[0] };
    return null;
  }

  return (
    memberships.find(
      (membership) => String(membership.cooler.id) === String(remembered),
    ) ||
    memberships.find((membership) => membership.role === "FARMER") ||
    memberships[0] ||
    null
  );
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [authError, setAuthError] = useState("");

  const applyIdentity = useCallback((identity) => {
    const workspace = preferredWorkspace(identity);
    if (workspace) setCoolerId(workspace.cooler.id);
    else if (!identity?.is_staff) setCoolerId(null);
    setUser(identity);
    return identity;
  }, []);

  const refreshUser = useCallback(async () => {
    const identity = await getCurrentUser();
    const workspace = preferredWorkspace(identity);
    if (
      workspace &&
      String(identity.active_cooler_id) !== String(workspace.cooler.id)
    ) {
      setCoolerId(workspace.cooler.id);
      return applyIdentity(await getCurrentUser());
    }
    return applyIdentity(identity);
  }, [applyIdentity]);

  useEffect(() => {
    let active = true;

    // ## Google sign-in leaves a server session cookie, not an API token: this
    // ## swaps one for the other, and retries once when a stored token was
    // ## revoked (a password reset revokes them all) while the session lives.
    async function exchangeSession() {
      const identity = await getSessionToken();
      if (!active) return;
      setToken(identity.token);
      applyIdentity(identity);
    }

    const hadStoredToken = Boolean(getToken());

    async function restoreSession() {
      try {
        if (hadStoredToken) {
          try {
            await refreshUser();
          } catch (error) {
            if (error.status !== 403 || !getCoolerId()) throw error;
            setCoolerId(null);
            await refreshUser();
          }
        } else {
          await exchangeSession();
        }
      } catch (error) {
        if (error.status !== 401 && error.status !== 403) {
          setAuthError(error.message || "Unable to connect to MaziwaLog.");
        } else if (hadStoredToken) {
          clearToken();
          try {
            await exchangeSession();
          } catch {
            clearToken();
          }
        } else {
          clearToken();
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    restoreSession();
    return () => {
      active = false;
    };
  }, [applyIdentity, refreshUser]);

  const signIn = useCallback(
    async (email, password) => {
      setAuthError("");
      queryClient.clear();
      const identity = await requestLogin(email, password);
      setToken(identity.token);
      const workspace = preferredWorkspace(identity);
      if (workspace) setCoolerId(workspace.cooler.id);
      return applyIdentity(identity);
    },
    [applyIdentity],
  );

  const signUp = useCallback(
    async (data) => {
      setAuthError("");
      queryClient.clear();
      const identity = await registerAccount(data);
      setToken(identity.token);
      const workspace = preferredWorkspace(identity);
      if (workspace) setCoolerId(workspace.cooler.id);
      return applyIdentity(identity);
    },
    [applyIdentity],
  );

  const completeWorkspaceSetup = useCallback(
    async (data) => {
      const identity = await requestWorkspaceSetup(data);
      setCoolerId(identity.active_cooler_id);
      return applyIdentity(identity);
    },
    [applyIdentity],
  );

  const signOut = useCallback(async () => {
    try {
      if (getToken()) await logoutRequest();
    } finally {
      clearToken();
      setCoolerId(null);
      setUser(null);
      queryClient.clear();
    }
  }, []);

  const selectWorkspace = useCallback(
    async (coolerId) => {
      const previousCoolerId = getCoolerId();
      setCoolerId(coolerId);
      try {
        return await refreshUser();
      } catch (error) {
        setCoolerId(previousCoolerId);
        throw error;
      }
    },
    [refreshUser],
  );

  const value = useMemo(
    () => ({
      user,
      loading,
      authError,
      signIn,
      signUp,
      signOut,
      completeWorkspaceSetup,
      selectWorkspace,
      refreshUser,
    }),
    [
      user,
      loading,
      authError,
      signIn,
      signUp,
      signOut,
      completeWorkspaceSetup,
      selectWorkspace,
      refreshUser,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

