import { ShieldCheck, ShieldOff, UserPlus } from "lucide-react";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  EmptyState,
  ErrorState,
  InlineAlert,
  PageHeader,
  Panel,
  TableSkeleton,
} from "../components/ui";
import { useAuth } from "../auth/useAuth";
import { createCoolerAdmin, getCoolerAdmins, revokeCoolerAdmin } from "../services/api";
import { formatDate } from "../services/formatters";

const EMPTY_FORM = {
  email: "",
  full_name: "",
  phone_number: "",
  cooler_id: "",
  password: "",
};

export default function CoolerAdmins() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const coolers = user.coolers || [];
  const [form, setForm] = useState(EMPTY_FORM);
  const [notice, setNotice] = useState("");

  const adminsQuery = useQuery({
    queryKey: ["cooler-admins"],
    queryFn: getCoolerAdmins,
  });

  const createAdmin = useMutation({
    mutationFn: createCoolerAdmin,
    onSuccess: (result) => {
      setNotice(
        result.created
          ? `${result.email} now administers ${result.cooler.name}.`
          : `${result.email} was granted ${result.cooler.name}.`,
      );
      setForm(EMPTY_FORM);
      queryClient.invalidateQueries({ queryKey: ["cooler-admins"] });
    },
  });

  const revokeAdmin = useMutation({
    mutationFn: revokeCoolerAdmin,
    onSuccess: (result) => {
      setNotice(result.detail);
      queryClient.invalidateQueries({ queryKey: ["cooler-admins"] });
    },
  });

  const admins = adminsQuery.data;
  const queryError = adminsQuery.error?.message;
  const mutationError = [createAdmin.error, revokeAdmin.error]
    .map((error) => error?.message)
    .find(Boolean);

  function update(field) {
    return (event) => setForm((current) => ({ ...current, [field]: event.target.value }));
  }

  function submit(event) {
    event.preventDefault();
    setNotice("");
    createAdmin.mutate({
      email: form.email.trim(),
      full_name: form.full_name.trim(),
      phone_number: form.phone_number.trim(),
      cooler_id: Number(form.cooler_id),
      ...(form.password ? { password: form.password } : {}),
    });
  }

  function revoke(membershipId) {
    setNotice("");
    revokeAdmin.mutate(membershipId);
  }

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="Superuser"
        title="Cooler admins"
        description="A cooler super admin manages one cooperative only. Grants are issued here by a superuser — nothing in the signup flow can create one."
      />
      {mutationError && (
        <ErrorState
          error={mutationError}
          actionLabel="Dismiss"
          onRetry={() => {
            createAdmin.reset();
            revokeAdmin.reset();
          }}
        />
      )}
      {!mutationError && queryError && (
        <ErrorState error={queryError} onRetry={() => adminsQuery.refetch()} />
      )}
      {notice && <InlineAlert tone="success">{notice}</InlineAlert>}

      <div className="split-content">
        <Panel
          title="Grant a cooler super admin"
          description="The account is pinned to the selected cooler; it can never operate a second one."
          className="form-panel"
        >
          <form className="form-stack" onSubmit={submit}>
            <label className="field-label" htmlFor="admin-email">Account email</label>
            <input
              id="admin-email"
              type="email"
              autoComplete="email"
              value={form.email}
              onChange={update("email")}
              placeholder="admin@co-op.ke"
              required
            />

            <label className="field-label" htmlFor="admin-name">Full name</label>
            <input
              id="admin-name"
              type="text"
              autoComplete="name"
              value={form.full_name}
              onChange={update("full_name")}
              placeholder="e.g. Jane Wanjiku"
            />

            <label className="field-label" htmlFor="admin-phone">Phone number</label>
            <input
              id="admin-phone"
              type="tel"
              autoComplete="tel"
              value={form.phone_number}
              onChange={update("phone_number")}
              placeholder="0712 345 678"
            />

            <label className="field-label" htmlFor="admin-cooler">Cooler to manage</label>
            <select
              id="admin-cooler"
              value={form.cooler_id}
              onChange={update("cooler_id")}
              required
            >
              <option value="" disabled>Select a cooperative</option>
              {coolers.map((cooler) => (
                <option key={cooler.id} value={cooler.id}>
                  {cooler.name}{cooler.county ? ` · ${cooler.county}` : ""}
                </option>
              ))}
            </select>

            <label className="field-label" htmlFor="admin-password">
              Temporary password <span className="optional">(optional)</span>
            </label>
            <input
              id="admin-password"
              type="password"
              autoComplete="new-password"
              value={form.password}
              onChange={update("password")}
              placeholder="Leave blank to invite via password reset"
              minLength={8}
            />

            <div className="setting-note">
              <ShieldCheck size={16} />
              <span>Only a superuser can issue this grant.</span>
            </div>

            <button
              className="button button-primary button-wide"
              type="submit"
              disabled={createAdmin.isPending}
            >
              <UserPlus size={16} />
              {createAdmin.isPending ? "Granting access…" : "Grant cooler admin"}
            </button>
          </form>
        </Panel>

        <Panel
          title="Cooler super admins"
          description="Every active grant, across all cooperatives."
        >
          {adminsQuery.isPending ? (
            <TableSkeleton rows={4} columns={3} label="Loading cooler admins…" />
          ) : admins && admins.length ? (
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Account</th>
                    <th>Cooler</th>
                    <th>Granted</th>
                    <th className="number">Access</th>
                  </tr>
                </thead>
                <tbody>
                  {admins.map((admin) => (
                    <tr key={admin.id}>
                      <td>
                        <b>{admin.full_name || admin.email}</b>
                        <small>{admin.email}</small>
                      </td>
                      <td>
                        <b>{admin.cooler.name}</b>
                        <small>{admin.cooler.county}</small>
                      </td>
                      <td>
                        <b>{formatDate(admin.created_at.slice(0, 10))}</b>
                        <small>{admin.is_active_user ? "Account active" : "Account disabled"}</small>
                      </td>
                      <td className="number">
                        <button
                          className="button button-ghost button-small"
                          type="button"
                          onClick={() => revoke(admin.id)}
                          disabled={revokeAdmin.isPending}
                        >
                          <ShieldOff size={14} /> Revoke
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState
              title="No cooler admins yet"
              description="Use the form to pin a super admin to a cooperative."
            />
          )}
        </Panel>
      </div>
    </div>
  );
}
