import { Link } from "react-router"
import { useQuery } from "@tanstack/react-query"
import { categories, documents, errorText } from "./client"

export const assetKey = ["private", "assets"] as const
export function useCategories() {
  return useQuery({
    queryKey: [...assetKey, "categories"],
    queryFn: ({ signal }) => categories(signal),
  })
}
export function useDocuments() {
  return useQuery({
    queryKey: [...assetKey, "documents"],
    queryFn: ({ signal }) => documents(signal),
    gcTime: 0,
  })
}
export function Header({
  title,
  children,
}: {
  title: string
  children?: React.ReactNode
}) {
  return (
    <header className="vault-hero">
      <div>
        <Link to="/app/assets">Assets</Link>
        <h1>{title}</h1>
      </div>
      {children}
    </header>
  )
}
export function Status({
  pending,
  error,
  retry,
}: {
  pending: boolean
  error: unknown
  retry: () => void
}) {
  if (pending)
    return (
      <div className="vault-pane lv-asset-loading" role="status">
        Loading workspace...
      </div>
    )
  if (error)
    return (
      <p role="alert">
        {errorText(error)}{" "}
        <button className="lv-secondary" onClick={retry}>
          Retry
        </button>
      </p>
    )
  return null
}
