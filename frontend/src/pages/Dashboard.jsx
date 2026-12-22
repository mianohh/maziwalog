import { Droplets, Milk } from "lucide-react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { EmptyState, ErrorState, PageHeader, Panel, StatCard, StatSkeleton, TableSkeleton } from "../components/ui";
import { getDashboard } from "../services/api";
import { useWorkspaceId } from "../services/queryKeys";
import { formatDate, formatKES, formatLitres } from "../services/formatters";

export default function Dashboard() {
  const workspaceId = useWorkspaceId();
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["dashboard", workspaceId],
    queryFn: getDashboard,
  });

  return (
    <div className="page-stack">
      <PageHeader
        title="Today"
        description={data ? `Milk recorded for ${formatDate(data.today)}.` : "Accepted litres, rejected litres, and the day’s sheet."}
        actions={<Link className="button button-primary" to="/app/intake"><Milk size={16} />Record intake</Link>}
      />
      {error && <ErrorState error={error.message} onRetry={() => refetch()} />}
      {isPending ? (
        <>
          <StatSkeleton />
          <div className="dashboard-ledger-layout">
            <Panel title="Today’s milk sheet" description="One row per member and collection session.">
              <TableSkeleton rows={5} columns={5} label="Loading today’s milk sheet…" />
            </Panel>
          </div>
        </>
      ) : data && (
        <>
          <div className="stats-grid">
            <StatCard icon={Droplets} label="Accepted today" value={formatLitres(data.stats.litres_today)} />
            <StatCard icon={Droplets} label="Rejected today" value={formatLitres(data.stats.rejected_today)} tone="blue" />
            <StatCard icon={Milk} label="Gross this month" value={formatKES(data.stats.gross_month)} note={`${formatLitres(data.stats.litres_month)} accepted`} />
            <StatCard icon={Milk} label="Shop balances" value={formatKES(data.stats.shop_balance)} note="Outstanding across members" />
          </div>
          <div className="dashboard-ledger-layout">
            <Panel title="Today’s milk sheet" description="One row per member and collection session.">
              {data.recent_intakes.length ? (
                <div className="table-scroll">
                  <table className="data-table intake-table">
                    <thead><tr><th>Member</th><th>Session</th><th className="number">Accepted</th><th className="number">Rejected</th><th>Recorded by</th></tr></thead>
                    <tbody>
                      {data.recent_intakes.map((row) => (
                        <tr key={row.id}>
                          <td><b>{row.farmer_name}</b><small>{row.member_number}</small></td>
                          <td><span className="session-tag">{row.session.toLowerCase()}</span></td>
                          <td className="number">{formatLitres(row.accepted_litres)}</td>
                          <td className="number">{formatLitres(row.rejected_litres)}</td>
                          <td>{row.recorded_by || "-"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <EmptyState title="No deliveries logged today" description="No milk has been recorded for this collection day." />}
            </Panel>
            <p className="field-note">
              Review rejected litres alongside their recorded reason before closing the collection day.{" "}
              <Link to="/app/intake">Review intake records</Link>
            </p>
          </div>
        </>
      )}
    </div>
  );
}
