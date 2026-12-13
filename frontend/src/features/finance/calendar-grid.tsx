import { useRef, type KeyboardEvent } from "react"
import { Link } from "react-router"

export type FinanceEvent = {
  id: string
  on: string
  type: string
  event: string
  title: string
  status: string
  currency: string
  amount: string
  link?: string
}
export function CalendarGrid({
  start,
  selected,
  choose,
  events,
}: {
  start: string
  selected: string
  choose: (date: string) => void
  events: FinanceEvent[]
}) {
  const focus = useRef<HTMLButtonElement[]>([])
  const month = new Date(start + "T12:00:00")
  const first = new Date(month.getFullYear(), month.getMonth(), 1)
  const length = new Date(
    month.getFullYear(),
    month.getMonth() + 1,
    0,
  ).getDate()
  const prefix = [
    first.getFullYear(),
    String(first.getMonth() + 1).padStart(2, "0"),
  ].join("-")
  const dates = Array.from(
    { length },
    (_, i) => prefix + "-" + String(i + 1).padStart(2, "0"),
  )
  const matches = new Map<string, FinanceEvent[]>()
  for (const event of events)
    matches.set(event.on, [...(matches.get(event.on) ?? []), event])
  const active = dates.includes(selected) ? selected : prefix + "-01"
  function move(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const delta = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[
      event.key
    ]
    if (delta === undefined && event.key !== "Home" && event.key !== "End")
      return
    event.preventDefault()
    const target = Math.max(
      0,
      Math.min(
        length - 1,
        delta === undefined
          ? event.key === "Home"
            ? 0
            : length - 1
          : index + delta,
      ),
    )
    const next = dates[target]
    if (next) choose(next)
    focus.current[target]?.focus()
  }
  return (
    <>
      <h2>
        {new Intl.DateTimeFormat(undefined, {
          month: "long",
          year: "numeric",
        }).format(month)}
      </h2>
      <div
        className="finance-calendar"
        role="group"
        aria-label="Select a date. Use arrow keys to move."
      >
        {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((day) => (
          <span key={day}>{day}</span>
        ))}
        {Array.from({ length: first.getDay() }, (_, i) => (
          <span key={i} aria-hidden="true" />
        ))}
        {dates.map((day, i) => (
          <button
            key={day}
            type="button"
            ref={(node) => {
              if (node) focus.current[i] = node
            }}
            aria-pressed={day === active}
            tabIndex={day === active ? 0 : -1}
            aria-label={
              day + ", " + (matches.get(day)?.length ?? 0) + " events"
            }
            onKeyDown={(e) => move(e, i)}
            onClick={() => choose(day)}
          >
            {i + 1}
            <small>{matches.get(day)?.length || ""}</small>
          </button>
        ))}
      </div>
      <h2>Events on {active}</h2>
      {matches.get(active)?.length ? (
        <ul>
          {matches.get(active)?.map((event) => (
            <li key={event.id + event.event}>
              <Link to={event.link ?? "/app/" + event.type + "/" + event.id}>
                {event.title}
              </Link>
              <span>
                {event.event.replaceAll("_", " ")} ? {event.status} ?{" "}
                {event.currency} {event.amount}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p>No events for this date.</p>
      )}
    </>
  )
}
