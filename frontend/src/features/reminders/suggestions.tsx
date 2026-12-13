import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { read, write } from "@/services/auth"

type Rule = {
  offsets: number[] | null
  priority: string | null
  enabled: boolean
  dismissed: boolean
}
type Candidate = {
  id: string
  kind: string
  due_on: string
  source_module: string
  reason: string
  rule: Rule
}
const key = ["private", "reminders", "suggestions"]

function RuleEditor({ candidate }: { candidate: Candidate }) {
  const client = useQueryClient()
  const update = useMutation({
    mutationFn: (data: Rule) =>
      write("/reminders/rules/" + candidate.id, data, {
        authenticated: true,
        method: "PUT",
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: key }),
  })
  return (
    <details>
      <summary>
        {candidate.kind.replaceAll("_", " ")} / {candidate.due_on}
      </summary>
      <form
        className="finance-controls"
        onSubmit={(event) => {
          event.preventDefault()
          const fields = new FormData(event.currentTarget)
          const offsets = String(fields.get("offsets")).trim()
          update.mutate({
            offsets: offsets ? offsets.split(",").map(Number) : null,
            priority: String(fields.get("priority")) || null,
            enabled: fields.has("enabled"),
            dismissed: false,
          })
        }}
      >
        <p>{candidate.reason}</p>
        <label>
          Override offsets
          <input
            name="offsets"
            defaultValue={candidate.rule.offsets?.join(", ")}
          />
        </label>
        <label>
          Priority override
          <select name="priority" defaultValue={candidate.rule.priority ?? ""}>
            <option value="">Use source priority</option>
            {["low", "normal", "high", "urgent"].map((choice) => (
              <option key={choice}>{choice}</option>
            ))}
          </select>
        </label>
        <label>
          <input
            type="checkbox"
            name="enabled"
            defaultChecked={candidate.rule.enabled}
          />
          Schedule this source
        </label>
        <button disabled={update.isPending}>Save rule</button>
        <button
          type="button"
          disabled={update.isPending}
          onClick={() => update.mutate({ ...candidate.rule, dismissed: true })}
        >
          Dismiss suggestion
        </button>
        {update.isError && (
          <p role="alert">Could not update this source rule.</p>
        )}
        {update.isSuccess && <p role="status">Source rule saved.</p>}
      </form>
    </details>
  )
}
export function Suggestions() {
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) =>
      read<{ items: Candidate[]; truncated: boolean }>(
        "/reminders/suggestions",
        signal,
      ),
  })
  return (
    <div className="finance-card">
      <h2>Reminder suggestions and source rules</h2>
      {query.isPending && <p role="status">Loading source suggestions</p>}
      {query.error && (
        <p role="alert">
          Could not load suggestions.{" "}
          <button onClick={() => void query.refetch()}>Retry</button>
        </p>
      )}
      {query.data?.items.length === 0 && <p>No eligible source suggestions.</p>}
      {query.data?.items.map((candidate) => (
        <RuleEditor key={candidate.id} candidate={candidate} />
      ))}
      {query.data?.truncated && (
        <p>Only the first 40 eligible suggestions are shown.</p>
      )}
    </div>
  )
}
