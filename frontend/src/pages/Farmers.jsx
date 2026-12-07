import { ArrowUpRight, Search, UserPlus, Users } from "lucide-react";
import { useEffect, useState } from "react";
import { keepPreviousData, useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { EmptyState, ErrorState, InlineAlert, PageHeader, Panel, StatSkeleton, StatusPill, TableSkeleton } from "../components/ui";
import { createFarmer, getFarmers } from "../services/api";
import { useWorkspaceId } from "../services/queryKeys";

const initialForm = { member_number: "", full_name: "", phone_number: "", national_id: "" };
const SEARCH_DEBOUNCE_MS = 250;

export default function Farmers() {
  const workspaceId = useWorkspaceId();
  const queryClient = useQueryClient();
  const [form, setForm] = useState(initialForm);
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);

  // Typing must not fire a request per keystroke, but the search also has to
  // reach the server: only one page of the register is downloaded at a time,
  // so filtering locally would search a fraction of the members.
  useEffect(() => {
    const timer = window.setTimeout(() => setSearch(query.trim()), SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [query]);

  const registerQuery = useInfiniteQuery({
    queryKey: ["farmers", "register", workspaceId, search],
    queryFn: ({ pageParam }) => getFarmers({ page: pageParam, search }),
    initialPageParam: 1,
    getNextPageParam: (lastPage) => (lastPage.next ? lastPage.page + 1 : undefined),
    // Keeps the current rows on screen while the next search resolves, so
    // filtering does not flash a skeleton on every keystroke.
    placeholderData: keepPreviousData,
  });

  const addFarmer = useMutation({
    mutationFn: createFarmer,
    onSuccess: (farmer) => {
      queryClient.setQueryData(
        ["farmers", "register", workspaceId, search],
        (current) => {
          if (!current?.pages?.length) return current;
          const pages = [...current.pages];
          const first = pages[0];
          pages[0] = {
            ...first,
            results: [...first.results, farmer].sort((a, b) =>
              a.full_name.localeCompare(b.full_name),
            ),
            total: first.total + 1,
            active_total: first.active_total + (farmer.is_active ? 1 : 0),
            count: first.count + 1,
          };
          return { ...current, pages };
        },
      );
      // Settles ordering and drops the row again if it does not match the
      // search that was active while it was created.
      queryClient.invalidateQueries({ queryKey: ["farmers", "register", workspaceId] });
      setForm(initialForm);
      setNotice(`${farmer.full_name} has been added to the farmer register.`);
    },
    onError: (requestError) => setError(requestError.message),
    onSettled: () => setSaving(false),
  });

  const pages = registerQuery.data?.pages || [];
  const firstPage = pages[0];
  const farmers = pages.flatMap((page) => page.results);
  const total = firstPage?.total ?? 0;
  const activeTotal = firstPage?.active_total ?? 0;
  const matched = firstPage?.count ?? 0;
  const queryError = registerQuery.error?.message;

  function update(event) {
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }));
  }

  function submit(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    addFarmer.mutate(form);
  }

  return (
    <div className="page-stack">
      <PageHeader eyebrow="People and membership" title="Members" description="Keep member details accurate across intake, credit, and payout records." />
      {error && <ErrorState error={error} onRetry={() => setError("")} />}
      {!error && queryError && <ErrorState error={queryError} onRetry={() => registerQuery.refetch()} />}
      {notice && <InlineAlert tone="success">{notice}</InlineAlert>}
      {registerQuery.isPending ? (
        <StatSkeleton count={2} className="stats-grid-compact" />
      ) : (
        <div className="stats-grid stats-grid-compact">
          <div className="stat-card stat-card-inline"><div className="stat-icon tone-green"><Users size={18} /></div><div className="stat-copy"><span>Registered farmers</span><strong>{total}</strong></div></div>
          <div className="stat-card stat-card-inline"><div className="stat-icon tone-blue"><UserPlus size={18} /></div><div className="stat-copy"><span>Active members</span><strong>{activeTotal}</strong></div></div>
        </div>
      )}
      <div className="split-content">
        <Panel title="Add a farmer" description="Member numbers must be unique within your cooperative." className="form-panel">
          <form className="form-stack" onSubmit={submit}>
            <label className="field-label" htmlFor="member_number">Member number</label>
            <input id="member_number" name="member_number" value={form.member_number} onChange={update} placeholder="e.g. MZ-0042" required maxLength={30} />
            <label className="field-label" htmlFor="full_name">Full name</label>
            <input id="full_name" name="full_name" value={form.full_name} onChange={update} placeholder="Farmer’s full name" required maxLength={150} />
            <label className="field-label" htmlFor="phone_number">M-Pesa phone number</label>
            <input id="phone_number" name="phone_number" type="tel" inputMode="tel" value={form.phone_number} onChange={update} placeholder="0712 345 678" required maxLength={20} />
            <label className="field-label" htmlFor="national_id">National ID <span className="optional">(optional)</span></label>
            <input id="national_id" name="national_id" value={form.national_id} onChange={update} placeholder="ID number" maxLength={20} />
            <button className="button button-primary button-wide" type="submit" disabled={saving}><UserPlus size={16} />{saving ? "Adding farmer…" : "Add farmer"}</button>
          </form>
        </Panel>

        <Panel
          title="All farmers"
          description={`${matched} member${matched === 1 ? "" : "s"} in this view`}
          action={<label className="search-control"><Search size={15} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search farmers" aria-label="Search farmers" /></label>}
          className="register-panel"
        >
          {registerQuery.isPending ? (
            <TableSkeleton rows={8} columns={4} label="Loading farmer register…" />
          ) : farmers.length ? (
            <>
              <div className="table-scroll">
                <table className="data-table members-table">
                  <thead><tr><th>Farmer</th><th>Phone</th><th>Member since</th><th>Status</th></tr></thead>
                  <tbody>{farmers.map((farmer) => (
                    <tr key={farmer.id}>
                      <td><div className="person-cell"><span><b>{farmer.full_name}</b><small>{farmer.member_number}</small></span></div></td>
                      <td>{farmer.phone_number}</td>
                      <td>{farmer.created_at ? new Date(farmer.created_at).toLocaleDateString("en-KE", { month: "short", year: "numeric" }) : "—"}</td>
                      <td><StatusPill value={farmer.is_active ? "Active" : "Inactive"} /></td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
              {registerQuery.hasNextPage && (
                <div className="panel-load-more">
                  <button
                    className="button button-outline"
                    onClick={() => registerQuery.fetchNextPage()}
                    disabled={registerQuery.isFetchingNextPage}
                  >
                    <ArrowUpRight size={15} />
                    {registerQuery.isFetchingNextPage ? "Loading more…" : `Load more members (${matched - farmers.length} left)`}
                  </button>
                </div>
              )}
            </>
          ) : (
            <EmptyState
              title={search ? "No farmers match that search" : "No farmers yet"}
              description={search ? "Try a member number, name, or phone number." : "Add your first farmer to start recording milk deliveries."}
            />
          )}
          {!registerQuery.isPending && total > 8 && (
            <div className="panel-footnote"><ArrowUpRight size={14} /> Search the register to quickly find a member</div>
          )}
        </Panel>
      </div>
    </div>
  );
}
