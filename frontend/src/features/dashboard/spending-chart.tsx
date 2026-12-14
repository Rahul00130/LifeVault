import { useState } from "react"
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts"

type Cash = { gross: string; credits: string; premiums: string; assets: string }
type Series = { label: string; amount: number }[]

export default function SpendingChart({
  daily,
  cash,
  currency,
  comparisons,
}: {
  daily: { on: string; amount: string }[]
  cash?: Cash
  currency: string
  comparisons: Record<string, Series>
}) {
  const [period, setPeriod] = useState("daily")
  const grouped = new Map<string, number>()
  for (const row of daily) {
    const key =
      period === "annual"
        ? row.on.slice(0, 4)
        : period === "monthly"
          ? row.on.slice(0, 7)
          : row.on
    grouped.set(key, (grouped.get(key) ?? 0) + Number(row.amount))
  }
  const data =
    comparisons[period] ??
    (period === "breakdown" && cash
      ? [
          { label: "Gross", amount: Number(cash.gross) },
          { label: "Credits", amount: Number(cash.credits) },
          { label: "Insurance premiums", amount: Number(cash.premiums) },
          { label: "Asset expenses", amount: Number(cash.assets) },
        ]
      : [...grouped]
          .sort(([a], [b]) => a.localeCompare(b))
          .map(([label, amount]) => ({ label, amount })))
  const format = new Intl.NumberFormat(undefined, {
    style: "currency",
    currency,
  })
  const series = comparisons[period]
    ? period
    : period === "breakdown"
      ? "Recorded amounts"
      : "Net expenditure"
  return (
    <>
      <label>
        Chart view
        <select
          value={period}
          onChange={(event) => setPeriod(event.target.value)}
        >
          <option value="daily">Daily net spending</option>
          <option value="monthly">Monthly net spending</option>
          <option value="annual">Annual net spending</option>
          {cash && (
            <option value="breakdown">Recorded spending and credits</option>
          )}
          {Object.keys(comparisons).map((label) => (
            <option key={label}>{label}</option>
          ))}
        </select>
      </label>
      {!data.length && <p>No recorded figures for this chart.</p>}
      {data.length > 0 && (
        <div className="finance-chart" aria-hidden="true">
          <ResponsiveContainer width="100%" height={210}>
            <BarChart data={data}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="label" />
              <YAxis />
              <Tooltip formatter={(value) => format.format(Number(value))} />
              <Legend />
              <Bar
                name={series}
                dataKey="amount"
                fill="#be185d"
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
      <details>
        <summary>
          {series} in {currency}
        </summary>
        <ul>
          {data.map(({ label, amount }) => (
            <li key={label}>
              {label} <strong>{format.format(amount)}</strong>
            </li>
          ))}
        </ul>
      </details>
    </>
  )
}
