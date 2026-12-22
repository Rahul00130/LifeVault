import type { Detail } from "./client"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { read, write } from "@/services/auth"

export function MetadataReview({ detail }: { detail: Detail }) {
  const { insights } = detail
  const cache = useQueryClient()
  const category = useMutation({
    mutationFn: (code: string) => write("/vault/documents/" + detail.id + "/category-suggestion/" + code,
      {}, { authenticated: true }),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["private", "vault"] }),
  })
  const check = useQuery({
    queryKey: ["private", "vault", "sensitive", detail.id, detail.version_id],
    enabled: false,
    retry: false,
    queryFn: ({ signal }) => read<{ partial: boolean; findings: { kind: string; count: number }[] }>(
      "/vault/documents/" + detail.id + "/versions/" + detail.version_id + "/sensitive-text", signal),
  })
  if (!insights) return null
  return (
    <section className="vault-pane">
      <h2>Document health</h2>
      {insights.category_hint && <button className="lv-secondary" disabled={category.isPending}
        onClick={() => category.mutate(insights.category_hint!)}>
        Apply suggested category · {insights.category_hint}
      </button>}
      {category.isError && <p role="alert">Category could not be applied. Refresh the document.</p>}
      {category.isSuccess && <p role="status">Category saved.</p>}
      {detail.mime === "text/plain" && <>
        <button className="lv-secondary" disabled={check.isFetching} onClick={() => void check.refetch()}>
          {check.isFetching ? "Checking text…" : "Check document text"}
        </button>
        {check.isError && <p role="alert">Text check unavailable.</p>}
        {check.data && <p role="status">
          {check.data.partial ? "First MiB only. " : ""}
          {check.data.findings.map(item => item.kind + " (" + item.count + ")").join(", ") ||
            "No supported patterns matched. Review the document manually."}
        </p>}
      </>}
      <label>
        Metadata completeness · {insights.completeness}%
        <progress className="w-full" value={insights.completeness} max={100} />
      </label>
      <p>Each of four checks counts equally. Category, issue date, issuer and a folder or tag.</p>
      {insights.recommendations.length > 0 && (
        <ul className="list-disc space-y-2 pl-5">
          {insights.recommendations.map(text => <li key={text}>{text}</li>)}
        </ul>
      )}
      {insights.sensitive_fields.length > 0 && (
        <details>
          <summary>Review possible sensitive details ({insights.sensitive_fields.length})</summary>
          <p>Use Edit details to apply any suggested wording. Review it before saving.</p>
          {insights.sensitive_fields.map(({ field, kinds, suggestion }) => (
            <div className="mt-3" key={field}>
              <strong className="capitalize">{field}</strong> · {kinds.join(", ")}
              <p className="whitespace-pre-wrap break-all">{suggestion}</p>
            </div>
          ))}
        </details>
      )}
      <small>Metadata checks cover title, issuer and description. Review image and PDF findings in Document understanding after local extraction. Pattern matches can miss sensitive details.</small>
    </section>
  )
}
