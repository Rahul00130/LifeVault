import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { read } from "@/services/auth"

type Insights = {
  items: {
    id: string
    title: string
    eligible: boolean
    usage?: string
    currency: string
    monthly_projection: string
    trial_end?: string
    price_history: {
      at: string
      amount: string
      plan: string
      status: string
    }[]
  }[]
  categories: Record<string, Record<string, string>>
  currencies: Record<string, Record<string, string>>
  truncated: boolean
}

export function SubscriptionInsights() {
  const [selected, setSelected] = useState<string[]>([])
  const query = useQuery({
    queryKey: ["private", "finance", "subscription-insights", selected],
    queryFn: ({ signal }) =>
      read<Insights>(
        "/finance/subscription-insights?" +
          new URLSearchParams(selected.map((id) => ["selected", id])),
        signal,
      ),
  })
  const base = useQuery({
    queryKey: ["private", "finance", "subscription-insights", []],
    queryFn: ({ signal }) =>
      read<Insights>("/finance/subscription-insights", signal),
  })
  const labels: Record<string, string> = {
    monthly: "Monthly recurring commitment",
    annual: "Annualized commitment",
    actual_monthly: "Confirmed payments this month",
    actual_annual: "Confirmed payments this year",
    upcoming_renewals: "Upcoming renewals in 30 days",
    hypothetical_monthly_savings: "Projected monthly savings",
    hypothetical_annual_savings: "Projected annual savings",
  }
  return (
    <section className="finance-card">
      <h2>Subscription costs and savings</h2>
      <p>Select active subscriptions to estimate hypothetical savings.</p>
      {base.isPending && <p role="status">Loading subscription data?</p>}
      {query.error && (
        <p role="alert">
          Could not calculate subscription costs.{" "}
          <button
            onClick={() => {
              setSelected([])
              void base.refetch()
            }}
          >
            Reset selection and retry
          </button>
        </p>
      )}
      {base.data?.items.length === 0 && <p>No recorded subscriptions.</p>}
      {base.data?.items.map((row) => (
        <details key={row.id}>
          <summary>{row.title}</summary>
          {row.eligible && (
            <label>
              <input
                type="checkbox"
                checked={selected.includes(row.id)}
                onChange={(e) => {
                  setSelected((current) =>
                    e.target.checked
                      ? [...current, row.id]
                      : current.filter((id) => id !== row.id),
                  )
                }}
              />{" "}
              Include in savings estimate
            </label>
          )}
          <p>
            {row.currency} {row.monthly_projection} monthly estimate
            {row.usage && row.usage !== "unspecified"
              ? " ? Usage marked " + row.usage
              : ""}
            {row.trial_end ? " ? Trial ends " + row.trial_end : ""}
          </p>
          {row.price_history.length > 0 && (
            <ul>
              {row.price_history.map((item, index) => (
                <li key={item.at + index}>
                  {item.at.slice(0, 10)} ? {row.currency} {item.amount} ?{" "}
                  {item.plan || item.status}
                </li>
              ))}
            </ul>
          )}
        </details>
      ))}
      {query.isFetching && selected.length > 0 && (
        <p role="status">Calculating savings?</p>
      )}
      {Object.entries(query.data?.currencies ?? {}).map(([code, values]) => (
        <div key={code}>
          <h3>{code}</h3>
          <ul>
            {Object.entries(values).map(([key, value]) => (
              <li key={key}>
                {labels[key] ?? key}
                <strong>{value}</strong>
              </li>
            ))}
          </ul>
        </div>
      ))}
      {Object.keys(base.data?.categories ?? {}).length > 0 && (
        <>
          <h3>Monthly costs by category</h3>
          <ul>
            {Object.entries(base.data?.categories ?? {}).map(
              ([category, values]) => (
                <li key={category}>
                  {category.replaceAll("_", " ")}
                  <span>
                    {Object.entries(values)
                      .map(([code, value]) => code + " " + value)
                      .join(" ? ")}
                  </span>
                </li>
              ),
            )}
          </ul>
        </>
      )}
      {base.data?.truncated && (
        <p>Results cover the latest 250 subscriptions.</p>
      )}
    </section>
  )
}
