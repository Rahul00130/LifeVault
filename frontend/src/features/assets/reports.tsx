import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { Link } from "react-router"
import {
  Bar,
  BarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts"
import { type Entity, display, label, load, money } from "./client"
import { ClaimSummary, nameOf } from "./detail"
import { assetKey, Header, Status, useCategories } from "./shared"
function CountsChart({
  title,
  data,
}: {
  title: string
  data: { name: string; value: number }[]
}) {
  return (
    <section className="vault-pane">
      <h2>{title}</h2>
      {data.length > 0 ? (
        <>
          <div style={{ width: "100%", height: 240 }}>
            <ResponsiveContainer>
              <BarChart data={data}>
                <XAxis dataKey="name" />
                <YAxis />
                <Tooltip />
                <Bar dataKey="value" fill="#be185d" isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <ul>
            {data.map((point) => (
              <li key={point.name}>
                {point.name} / {point.value}
              </li>
            ))}
          </ul>
        </>
      ) : (
        <p>No matching records.</p>
      )}
    </section>
  )
}

function Dashboard({ kind, title }: { kind: string; title: string }) {
  const query = useQuery({
    queryKey: [...assetKey, "report", kind],
    queryFn: ({ signal }) =>
      load<{
        items: Entity[]
        counts?: Record<string, number>
        categories?: Record<string, number>
        providers?: Record<string, number>
        without_warranty?: number
        truncated: boolean
      }>("/reports/" + kind, signal),
    gcTime: 0,
  })
  const [filter, setFilter] = useState("")
  const [month, setMonth] = useState("")
  const catalog = useCategories()
  const expiryBuckets = new Map<string, number>()
  for (const item of query.data?.items ?? []) {
    if (!["upcoming", "active", "expiring_soon"].includes(display(item.status)))
      continue
    const month = display(item.expires_on).slice(0, 7)
    if (month) expiryBuckets.set(month, (expiryBuckets.get(month) ?? 0) + 1)
  }
  const statuses = Array.from(
    new Set(
      query.data?.items.map((item) => display(item.status)).filter(Boolean),
    ),
  )
  const visible = (query.data?.items ?? []).filter(
    (item) =>
      (!filter || item.status === filter) &&
      (!month || display(item.expires_on).startsWith(month)),
  )
  return (
    <main className="vault-page lv-assets-page">
      <Header title={title} />
      <Status
        pending={query.isPending}
        error={query.error}
        retry={() => void query.refetch()}
      />
      {query.data?.truncated && (
        <p role="status">This view has a bounded result set.</p>
      )}
      {query.data?.counts && (
        <section className="vault-pane">
          <h2>Warranty coverage</h2>
          <p>{query.data.items.length} recorded warranties</p>
          <div className="vault-actions">
            {Object.entries(query.data.counts).map(([status, count]) => (
              <button
                key={status}
                className="lv-secondary"
                aria-pressed={filter === status}
                onClick={() => setFilter(filter === status ? "" : status)}
              >
                {label(status)} ({count})
              </button>
            ))}
          </div>
          <p>
            {query.data.without_warranty} assets without warranty information
          </p>
          <label>
            Expiry calendar month{" "}
            <input
              type="month"
              value={month}
              onChange={(event) => setMonth(event.target.value)}
            />
          </label>
          {query.data.providers && (
            <ul>
              {Object.entries(query.data.providers).map(([provider, count]) => (
                <li key={provider}>
                  {provider} / {count}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
      {kind === "warranties" && query.data && (
        <>
          <CountsChart
            title="Coverage by category"
            data={Object.entries(query.data.categories ?? {}).map(
              ([id, value]) => ({
                name:
                  catalog.data?.find((row) => row.id === id)?.label ??
                  "Uncategorized",
                value,
              }),
            )}
          />
          <CountsChart
            title="Upcoming expirations"
            data={Array.from(expiryBuckets).map(([name, value]) => ({
              name,
              value,
            }))}
          />
        </>
      )}
      {!!statuses.length && (
        <label>
          Status{" "}
          <select
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
          >
            <option value="">All</option>
            {statuses.map((status) => (
              <option key={status} value={status}>
                {label(status)}
              </option>
            ))}
          </select>
        </label>
      )}
      {query.data && visible.length === 0 && (
        <section className="vault-pane">
          <h2>No matching records</h2>
          <p>Open an asset to add its lifecycle records.</p>
        </section>
      )}
      <div className="lv-asset-grid">
        {visible.map((record) => (
          <article className="vault-pane" key={record.id}>
            <h2>
              <Link to={"/app/assets/" + display(record.asset_id)}>
                {display(record.asset_name)}
              </Link>
            </h2>
            <p>{nameOf(record)}</p>
            <p>
              {label(display(record.status))}{" "}
              {display(record.expires_on) ||
                display(record.serviced_on) ||
                display(record.due_on)}
            </p>
            {kind === "claims" && (
              <ClaimSummary
                record={record}
                assetName={display(record.asset_name)}
              />
            )}
          </article>
        ))}
      </div>
    </main>
  )
}
export function WarrantiesPage() {
  return <Dashboard kind="warranties" title="Warranties" />
}
export function ClaimsPage() {
  return <Dashboard kind="claims" title="Warranty claims" />
}
export function ServicesPage() {
  return <Dashboard kind="services" title="Service history" />
}
export function MaintenancePage() {
  return <Dashboard kind="maintenance" title="Maintenance" />
}
export function InsightsPage() {
  const query = useQuery({
    queryKey: [...assetKey, "reports", "finances"],
    queryFn: ({ signal }) =>
      load<{
        currencies: Record<string, Record<string, string>>
        lifecycle: Record<string, number>
        category_counts: Record<string, number>
        maintenance_by_month: Record<string, string>
        purchase_by_category: Record<string, string>
        service_by_month: Record<string, string>
        repair_by_asset: Record<string, string>
        truncated: boolean
      }>("/reports/finances", signal),
  })
  const catalog = useCategories()
  const figures = Object.entries(query.data?.lifecycle ?? {}).map(
    ([name, value]) => ({ name: label(name), value }),
  )
  const [selected, setSelected] = useState("")
  function grouped(
    entries: Record<string, string> | undefined,
    categories = false,
  ) {
    return Object.entries(entries ?? {}).flatMap(([key, amount]) => {
      const [id = "", code = ""] = key.split(":")
      return selected && code !== selected
        ? []
        : [
            {
              name: categories
                ? (catalog.data?.find((item) => item.id === id)?.label ??
                  label(id))
                : id,
              code,
              amount,
            },
          ]
    })
  }
  return (
    <main className="vault-page lv-assets-page">
      <Header title="Asset insights" />
      <Status
        pending={query.isPending}
        error={query.error}
        retry={() => void query.refetch()}
      />
      {query.data?.truncated && (
        <p role="status">Totals cover a bounded set of records.</p>
      )}
      {query.data && (
        <>
          <section className="vault-pane">
            <h2>Lifecycle distribution</h2>
            {figures.length ? (
              <>
                <div style={{ width: "100%", height: 260 }}>
                  <ResponsiveContainer>
                    <BarChart data={figures}>
                      <XAxis dataKey="name" />
                      <YAxis allowDecimals={false} />
                      <Tooltip />
                      <Bar
                        dataKey="value"
                        fill="#be185d"
                        isAnimationActive={false}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <ul>
                  {figures.map((item) => (
                    <li key={item.name}>
                      {item.name} / {item.value}
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              <p>No assets to chart.</p>
            )}
          </section>
          <CountsChart
            title="Assets by category"
            data={Object.entries(query.data.category_counts ?? {}).map(
              ([id, value]) => ({
                name:
                  catalog.data?.find((row) => row.id === id)?.label ??
                  "Uncategorized",
                value,
              }),
            )}
          />
          <section className="vault-pane">
            <h2>Recorded costs by currency</h2>
            <label>
              Currency{" "}
              <select
                value={selected}
                onChange={(event) => setSelected(event.target.value)}
              >
                <option value="">All currencies</option>
                {Object.keys(query.data.currencies).map((code) => (
                  <option key={code}>{code}</option>
                ))}
              </select>
            </label>
            {Object.entries(query.data.currencies)
              .filter(([code]) => !selected || code === selected)
              .map(([code, values]) => (
                <section key={code}>
                  <h3>{code}</h3>
                  <dl className="lv-asset-data">
                    {Object.entries(values).map(([name, value]) => (
                      <div key={name}>
                        <dt>{label(name)}</dt>
                        <dd>{value}</dd>
                      </div>
                    ))}
                  </dl>
                </section>
              ))}
            {!Object.keys(query.data.currencies).length && (
              <p>No costs recorded.</p>
            )}
            <h3>Purchase by category</h3>
            <ul>
              {grouped(query.data.purchase_by_category, true).map((row) => (
                <li key={row.name + row.code}>
                  {row.name} / {money(row.amount, row.code)}
                </li>
              ))}
            </ul>
            <h3>Service expenditure by month</h3>
            <ul>
              {grouped(query.data.service_by_month).map((row) => (
                <li key={row.name + row.code}>
                  {row.name} / {money(row.amount, row.code)}
                </li>
              ))}
            </ul>
            {selected && (
              <CountsChart
                title={"Monthly maintenance expenditure in " + selected}
                data={grouped(query.data.maintenance_by_month).map((row) => ({
                  name: row.name,
                  value: Number(row.amount),
                }))}
              />
            )}
            {selected && (
              <CountsChart
                title={"Purchase value by category in " + selected}
                data={grouped(query.data.purchase_by_category, true).map(
                  (row) => ({ name: row.name, value: Number(row.amount) }),
                )}
              />
            )}
            <h3>Repair expenditure by asset</h3>
            <ul>
              {grouped(query.data.repair_by_asset).map((row) => (
                <li key={row.name + row.code}>
                  <Link to={"/app/assets/" + row.name}>Open asset</Link> /{" "}
                  {money(row.amount, row.code)}
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </main>
  )
}
