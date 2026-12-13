import { useQuery } from "@tanstack/react-query"
import { Link } from "react-router"
import { read } from "@/services/auth"

type Stats = {
  today: string
  unread: number
  failed_attempts: number
  truncated: boolean
  due_today: number
  overdue: number
  snoozed: number
  completed: number
  next_seven: number
  next_thirty: number
  high: number
  sources: Record<string, number>
}
export function Statistics() {
  const query = useQuery({
    queryKey: ["private", "reminders", "statistics"],
    queryFn: ({ signal }) => read<Stats>("/reminders/statistics", signal),
    refetchInterval: 30000,
  })
  const value = query.data
  return (
    <div className="finance-card">
      <h2>Reminder activity</h2>
      {query.isPending && <p role="status">Loading reminder activity</p>}
      {query.error && (
        <p role="alert">
          Could not load reminder activity.{" "}
          <button onClick={() => void query.refetch()}>Retry</button>
        </p>
      )}
      {value && (
        <>
          <dl className="finance-controls">
            {[
              ["Due today", value.due_today],
              ["Overdue", value.overdue],
              ["Snoozed", value.snoozed],
              ["Completed", value.completed],
              ["Next seven days", value.next_seven],
              ["Next thirty days", value.next_thirty],
              ["High or urgent", value.high],
            ].map(([label, count]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>
                  <strong>{count}</strong>
                </dd>
              </div>
            ))}
            <div>
              <dt>
                <Link to="/app/notifications">Unread notifications</Link>
              </dt>
              <dd>
                <strong>{value.unread}</strong>
              </dd>
            </div>
            <div>
              <dt>
                <Link to="/app/notifications/history">
                  Failed delivery attempts
                </Link>
              </dt>
              <dd>
                <strong>{value.failed_attempts}</strong>
              </dd>
            </div>
          </dl>
          <h3>Active reminders by source</h3>
          <ul>
            {Object.entries(value.sources).map(([source, count]) => (
              <li key={source}>
                {source}
                <strong>{count}</strong>
              </li>
            ))}
          </ul>
          {value.truncated && (
            <p>Schedule metrics cover up to 250 nearby occurrences.</p>
          )}
        </>
      )}
    </div>
  )
}
