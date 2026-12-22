import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { read, explain } from "@/services/auth"
import {
  sizeLabel,
  type Item,
  type Detail,
} from "../vault/client"
import { VersionPicker } from "./version-picker"

import "./sharing.css"

interface DocumentPickerProps {
  documentId: string
  versionId: string
  onDocumentChange: (value: string) => void
  onVersionChange: (value: string) => void
  disabled?: boolean
}

export function DocumentPicker({
  documentId,
  versionId,
  onDocumentChange,
  onVersionChange,
  disabled = false,
}: DocumentPickerProps) {
  const [search, setSearch] = useState("")
  const [term, setTerm] = useState("")
  const [page, setPage] = useState(1)

  const params = new URLSearchParams({
    page: String(page),
    search: term,
  })

  const documents = useQuery({
    queryKey: [
      "private",
      "sharing",
      "picker",
      "documents",
      params.toString(),
    ],
    queryFn: ({ signal }) =>
      read<{ items: Item[]; more: boolean }>(
        "/vault/documents?" + params.toString(),
        signal,
      ),
    retry: false,
    staleTime: 0,
  })

  const items = documents.error || documents.isFetching
    ? []
    : (documents.data?.items ?? []).filter(
        (item) => !item.deleted_at,
      )

  const selected = items.find(
    (item) => item.id === documentId,
  )

  const detail = useQuery({
    queryKey: [
      "private",
      "sharing",
      "picker",
      "document",
      documentId,
    ],
    queryFn: ({ signal }) =>
      read<Detail>(
        "/vault/documents/" +
          encodeURIComponent(documentId),
        signal,
      ),
    enabled: Boolean(selected),
    retry: false,
    staleTime: 0,
  })

  const versions =
    selected &&
    !detail.error &&
    !detail.isFetching &&
    detail.data?.id === documentId &&
    !detail.data.deleted_at
      ? detail.data.versions
      : []

  function selectDocument(id: string) {
    onVersionChange("")
    onDocumentChange(id)
  }

  function applySearch() {
    selectDocument("")
    setPage(1)
    setTerm(search.trim())
  }

  function changePage(next: number) {
    selectDocument("")
    setPage(Math.max(1, next))
  }

  return (
    <div className="lv-sharing-picker">
      <label>
        Search your vault

        <input
          value={search}
          maxLength={100}
          disabled={disabled}
          placeholder="Search document title..."
          onChange={(event) =>
            setSearch(event.target.value)
          }
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault()
              applySearch()
            }
          }}
        />
      </label>

      <div className="lv-sharing-picker-actions">
        <button
          type="button"
          disabled={disabled || documents.isFetching}
          onClick={applySearch}
        >
          Search documents
        </button>

        <button
          type="button"
          disabled={disabled || documents.isFetching}
          onClick={() => {
            setSearch("")
            setTerm("")
            setPage(1)
            selectDocument("")
          }}
        >
          Clear search
        </button>
      </div>

      {documents.isFetching && (
        <p role="status">Loading documents...</p>
      )}

      {documents.error && (
        <p role="alert">
          {explain(documents.error)}
        </p>
      )}

      <label>
        Select document

        <select
          required
          value={selected?.id ?? ""}
          disabled={disabled}
          onChange={(event) =>
            selectDocument(event.target.value)
          }
        >
          <option value="">
            Choose from your vault
          </option>

          {items.map((item) => (
            <option key={item.id} value={item.id}>
              {item.title} - {sizeLabel(item.size)}
            </option>
          ))}
        </select>
      </label>

      {documents.isSuccess && items.length === 0 && (
        <p>No documents found on this page.</p>
      )}

      <div className="lv-sharing-picker-actions">
        <button
          type="button"
          disabled={
            disabled ||
            documents.isFetching ||
            page <= 1
          }
          onClick={() => changePage(page - 1)}
        >
          Previous page
        </button>

        <span>Page {page}</span>

        <button
          type="button"
          disabled={
            disabled ||
            documents.isFetching ||
            Boolean(documents.error) ||
            page >= 500 || !documents.data?.more
          }
          onClick={() => changePage(page + 1)}
        >
          Next page
        </button>
      </div>

      {selected && detail.error && (
        <p role="alert">
          Document versions could not be loaded.
        </p>
      )}

      <VersionPicker
        versions={versions}
        value={versionId}
        onChange={onVersionChange}
        disabled={disabled}
        loading={
          Boolean(selected) && detail.isFetching
        }
      />
    </div>
  )
}
