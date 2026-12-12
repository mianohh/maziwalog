/**
 * The one place the SPA decides what a role may open.
 *
 * ## Keep these aligned with ``backend/myapp/api/permissions.py``:
 * ##   MANAGER_LEVEL    -> MANAGER_ROLES   (statements, rates, settings)
 * ##   MANAGER_CLERK    -> STAFF_ROLES     (intake, members, agrovet, M-Pesa)
 * ##   ALL_MEMBER_ROLES -> every seat      (STK push self-service)
 * ## The API still enforces every rule server-side; this only keeps screens
 * ## out of the way of people who could never use them.
 */
export const ROLES = {
  FARMER: "FARMER",
  CLERK: "CLERK",
  MANAGER: "MANAGER",
  COOLER_ADMIN: "COOLER_ADMIN",
};

/** Manager-level authority: reconciliation, rates, settings, clerk approval. */
export const MANAGER_ROLES = [ROLES.MANAGER, ROLES.COOLER_ADMIN];

/** Staff-side operations: intake, members, agrovet and M-Pesa screens. */
export const STAFF_ROLES = [ROLES.MANAGER, ROLES.CLERK, ROLES.COOLER_ADMIN];

export function isFarmer(user) {
  return user?.role === ROLES.FARMER;
}

export function isClerk(user) {
  return user?.role === ROLES.CLERK;
}

/** Manager or cooler admin — the seats that reconcile and configure. */
export function canManage(user) {
  return !isFarmer(user) && !isClerk(user);
}

/** Only a genuine superuser may mint or revoke cooler-admin grants. */
export function isSuperUser(user) {
  return Boolean(user?.is_superuser);
}
