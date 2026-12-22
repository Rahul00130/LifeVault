
import { useState } from "react"
import { useMutation } from "@tanstack/react-query"
import {
  BarChart,
  Bar,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts"
import { write, explain } from "@/services/auth"

type Granularity =
  | "daily"
  | "weekly"
  | "monthly"
  | "quarterly"
  | "yearly"

type TrendRow = {
  period: string
  currency: string
  gross: string
  credits: string
  refunds: string
  reimbursements: string
  other_credits: string
  net: string
  transactions: number
}

type Trend = {
  granularity: Granularity
  start: string
  end: string
  items: TrendRow[]
}

type Props = {
  report: {
    section: string
    start: string
    end: string
    currency?: string
    category_id?: string
    granularity?: Granularity
  }
  privateView: boolean
  initialData: unknown
}

const intervals: Granularity[] = [
  "daily",
  "weekly",
  "monthly",
  "quarterly",
  "yearly",
]

const metrics = [
  ["gross", "Gross expenses"],
  ["refunds", "Refunds"],
  ["reimbursements", "Reimbursements"],
  ["other_credits", "Other credits"],
  ["net", "Net expenses"],
] as const

export function FinancialTrends({
  report,
  privateView,
  initialData,
}: Props) {
  const [granularity, setGranularity] = useState<Granularity>(
    report.granularity ?? "monthly",
  )
  const [selectedCurrency, setSelectedCurrency] = useState(
    report.currency ?? "",
  )

  const query = useMutation({
    mutationFn: (interval: Granularity) =>
      write<{ timeseries: Trend }>(
        "/discovery/analytics",
        { ...report, granularity: interval },
        { authenticated: true },
      ),
  })

  const trend = query.data?.timeseries ?? (initialData as Trend | undefined)
  const items = trend?.items ?? []
  const currencies = [...new Set(items.map((row) => row.currency))]

  const currency = currencies.includes(selectedCurrency)
    ? selectedCurrency
    : currencies[0] ?? ""

  const rows = items.filter((row) => row.currency === currency)

  const chart = rows.map((row) => ({
    period: row.period,
    gross: Number(row.gross),
    refunds: Number(row.refunds),
    reimbursements: Number(row.reimbursements),
    other_credits: Number(row.other_credits),
    net: Number(row.net),
  }))

  function changeInterval(value: Granularity) {
    setGranularity(value)
    query.mutate(value)
  }

  return (
    <section className="finance-card" aria-label="Financial trends">
      <h2>Financial Trends Explorer</h2>
      <p>
        Actual cash ledger records, separated by currency.
        Periods without transactions are omitted.
      </p>

      <div className="finance-nav">
        <label>
          Aggregation
          <select
            value={granularity}
            disabled={query.isPending}
            onChange={(event) =>
              changeInterval(event.target.value as Granularity)
            }
          >
            {intervals.map((interval) => (
              <option key={interval} value={interval}>
                {interval.charAt(0).toUpperCase() + interval.slice(1)}
              </option>
            ))}
          </select>
        </label>

        {!privateView && (
          <label>
            Chart currency
            <select
              value={currency}
              onChange={(event) =>
                setSelectedCurrency(event.target.value)
              }
            >
              {currencies.map((code) => (
                <option key={code}>{code}</option>
              ))}
            </select>
          </label>
        )}
      </div>

      {privateView ? (
        <p role="status">Financial chart and values concealed.</p>
      ) : query.isPending ? (
        <p role="status">Calculating financial trends...</p>
      ) : query.isError ? (
        <p role="alert">{explain(query.error)}</p>
      ) : rows.length === 0 ? (
        <p>No recorded transactions in this period.</p>
      ) : (
        <>
          <p>
            {trend?.start} to {trend?.end} | {currency}
            {" | "}{trend?.granularity}
          </p>

          <div style={{ width: "100%", height: 320, minWidth: 0 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chart}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="period" minTickGap={24} />
                <YAxis />
                <Tooltip />
                <Legend />
                <Bar
                  dataKey="gross"
                  name="Gross expenses"
                  fill="#DB2777"
                  isAnimationActive={false}
                />
                <Bar
                  dataKey="net"
                  name="Net expenses"
                  fill="#9333EA"
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="discovery-table-wrap">
            <table className="discovery-table">
              <caption>
                Financial breakdown in {currency}
              </caption>
              <thead>
                <tr>
                  <th scope="col">Period</th>
                  {metrics.map(([key, label]) => (
                    <th key={key} scope="col">{label}</th>
                  ))}
                  <th scope="col">Transactions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.period}>
                    <th scope="row">{row.period}</th>
                    {metrics.map(([key]) => (
                      <td key={key}>{row[key]}</td>
                    ))}
                    <td>{row.transactions}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  )
}
