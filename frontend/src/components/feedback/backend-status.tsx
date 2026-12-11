import { useQuery } from "@tanstack/react-query"
import {
  Activity,
  CheckCircle2,
  CircleAlert,
  LoaderCircle,
  RefreshCw,
} from "lucide-react"
import { Button } from "@/components/ui/button"
import { getHealth } from "@/services/api"

export function BackendStatus() {
  const health = useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) => getHealth(signal),
    retry: false,
    networkMode: "always",
    refetchInterval: 30_000,
  })
  const checking = health.isFetching
  const status = checking
    ? "Checking connection?"
    : health.isError
      ? "API disconnected"
      : "API connected"
  const Icon = checking
    ? LoaderCircle
    : health.isError
      ? CircleAlert
      : CheckCircle2

  return (
    <section className="status-card" aria-labelledby="backend-heading">
      <span className="service-icon">
        <Activity size={19} aria-hidden />
      </span>
      <div className="status-copy">
        <h2 id="backend-heading">Backend connection</h2>
        <div
          className="status-label"
          data-error={!checking && health.isError}
          role="status"
        >
          <Icon
            size={15}
            className={checking ? "motion-safe:animate-spin" : ""}
            aria-hidden
          />
          {status}
        </div>
      </div>
      <Button
        variant="outline"
        size="icon"
        type="button"
        onClick={() => void health.refetch()}
        disabled={checking}
        aria-label={
          health.isError ? "Retry connection" : "Check connection again"
        }
      >
        <RefreshCw size={16} aria-hidden />
      </Button>
    </section>
  )
}
