import { useCallback, useEffect, useMemo, useState } from "react";
import AuthContext from "./context";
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
  if (identity?.is_staff && remembered) {
    const cooler = identity.coolers?.find(
      (item) => String(item.id) === String(remembered),
    );
    if (cooler) return { cooler };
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

    async function restoreSession() {
      try {
        if (getToken()) {
          try {
            await refreshUser();
          } catch (error) {
            if (error.status !== 403 || !getCoolerId()) throw error;
            setCoolerId(null);
            await refreshUser();
          }
        } else {
          const identity = await getSessionToken();
          if (!active) return;
          setToken(identity.token);
          applyIdentity(identity);
        }
      } catch (error) {
        if (error.status !== 401 && error.status !== 403) {
          setAuthError(error.message || "Unable to connect to MaziwaLog.");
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

