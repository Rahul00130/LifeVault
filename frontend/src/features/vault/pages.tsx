import { SourceReminderLink } from "@/features/reminders/source-link"
import { activationLabel } from "./client"
import { useEffect, useState, type FormEvent } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate, useParams, useSearchParams } from "react-router"
import {
  Archive,
  ArrowLeft,
  ArrowRight,
  Download,
  FileText,
  FolderPlus,
  HardDrive,
  LayoutGrid,
  List,
  Search,
  ShieldCheck,
  Star,
  Upload,
} from "lucide-react"
import { Notice } from "@/features/auth/components"
import { read, write } from "@/services/auth"
import {
  type Catalog,
  type Detail,
  type Item,
  type Stats,
  type VaultAction,
  type Version,
  dateLabel,
  fileUrl,
  message,
  sizeLabel,
} from "./client"
import { Confirm, Fields, formDetails, UploadDialog } from "./forms"
import { MetadataReview } from "./metadata-review"
import { PdfRedaction, Redaction } from "./redaction"

const path = "/vault"
const root = ["private", "vault"]
const base = "/app/vault"
const imageMimes = ["image/jpeg", "image/png", "image/webp", "application/pdf"]

function useCatalog() {
  return useQuery({
    queryKey: [...root, "catalog"],
    queryFn: ({ signal }) => read<Catalog>(path + "/catalog", signal),
    retry: false,
  })
}
function useStats() {
  return useQuery({
    queryKey: [...root, "statistics"],
    queryFn: ({ signal }) => read<Stats>(path + "/statistics", signal),
    retry: false,
  })
}
function useVaultAction() {
  const client = useQueryClient()
  const [error, setError] = useState<string>()
  const [success, setSuccess] = useState<string>()
  const [busy, setBusy] = useState(false)
  const changed = () => {
    void client.invalidateQueries({ queryKey: root })
  }
  async function run(action: () => Promise<string>) {
    setBusy(true)
    setError(undefined)
    setSuccess(undefined)
    try {
      setSuccess(await action())
      changed()
    } catch (problem) {
      setError(message(problem))
      changed()
    } finally {
      setBusy(false)
    }
  }
  function notices() {
    return (
      <>
        <Notice text={error} />
        <Notice kind="success" text={success} />
      </>
    )
  }
  return { run, notices, busy, changed }
}
async function bulk(ids: string[], action: VaultAction, folder?: string) {
  const result = await write<{
    results: { ok: boolean; error?: string; cleanup_pending?: number }[]
  }>(
    path + "/bulk",
    {
      ids,
      action,
      folder_id: folder || null,
      confirmed: action === "purge",
    },
    { authenticated: true },
  )
  const failed = result.results.filter((row) => !row.ok)
  const cleanup = result.results.reduce(
    (count, result) => count + (result.cleanup_pending ?? 0),
    0,
  )
  if (failed.length)
    throw new Error(
      result.results.length -
        failed.length +
        " completed, " +
        failed.length +
        " failed. " +
        message(new Error(failed[0]?.error)),
    )
  return cleanup
    ? "Document records deleted. Storage cleanup requires attention."
    : result.results.length + " document(s) updated."
}

function Storage({ data }: { data: Stats }) {
  return (
    <div className="vault-storage">
      <div className="vault-row">
        <strong>
          <HardDrive size={17} /> Storage
        </strong>
        <span>
          {sizeLabel(data.used)} of {sizeLabel(data.quota)}
        </span>
      </div>
      <progress
        aria-label="Vault storage used"
        value={Math.min(data.used, data.quota)}
        max={data.quota}
      />
      <small>
        {sizeLabel(data.remaining)} remaining / {sizeLabel(data.trash_bytes)} in
        recycle bin / {data.versions}{" "}
        {data.versions === 1 ? "version" : "versions"}
      </small>
    </div>
  )
}

export function VaultOverview() {
  const catalog = useCatalog()
  const statistics = useStats()
  const action = useVaultAction()
  const [upload, setUpload] = useState(false)
  const data = statistics.data
  if (statistics.error) return <Notice text={message(statistics.error)} />
  if (!data) return <Skeleton />
  return (
    <section className="vault-overview" aria-label="Document vault overview">
      <div className="vault-row">
        <h2>Your vault</h2>
        <div className="vault-actions">
          <Link to={base + "/folders"} className="lv-secondary">
            <FolderPlus size={17} /> Create folder
          </Link>
          {catalog.data?.uploads_enabled && (
            <button className="lv-primary" onClick={() => setUpload(true)}>
              <Upload size={17} /> Upload
            </button>
          )}
        </div>
      </div>
      <div className="vault-metrics">
        {[
          ["Documents", data.documents],
          ["Folders", data.folders],
          ["Favourites", data.favourites],
        ].map(([label, count]) => (
          <div key={label}>
            <span>{label}</span>
            <strong>{count}</strong>
          </div>
        ))}
      </div>
      <Storage data={data} />
      {!data.documents && (
        <p className="lv-muted">
          Create a folder to organise your first files.
        </p>
      )}
      {data.categories.length > 0 && (
        <div className="vault-chips" aria-label="Category distribution">
          {data.categories.map((c) => (
            <span key={c.name}>
              {c.name} · {c.count}
            </span>
          ))}
        </div>
      )}
      <Link to={base + "/recent"}>
        Browse recent documents <ArrowRight size={15} />
      </Link>
      {upload && catalog.data && (
        <UploadDialog
          catalog={catalog.data}
          closed={() => setUpload(false)}
          changed={action.changed}
        />
      )}
    </section>
  )
}

function Skeleton() {
  return (
    <div className="vault-skeleton" role="status" aria-label="Loading vault">
      <i />
      <i />
      <i />
    </div>
  )
}

function Card({
  entry,
  selected,
  toggle,
  action,
  category,
  trashed,
}: {
  entry: Item
  selected: boolean
  toggle: () => void
  action: (kind: VaultAction) => void
  category: string
  trashed: boolean
}) {
  return (
    <article className="vault-card" data-selected={selected}>
      <div className="vault-card-top">
        <span className="vault-file-icon">
          <FileText size={25} />
        </span>
        <input
          type="checkbox"
          aria-label={`Select ${entry.title}`}
          checked={selected}
          onChange={toggle}
        />
      </div>
      <div className="vault-card-text">
        {trashed ? (
          <h3>{entry.title}</h3>
        ) : (
          <h3>
            <Link to={base + "/documents/" + entry.id}>{entry.title}</Link>
          </h3>
        )}
        <p>
          {category} · {sizeLabel(entry.size)} · v{entry.version}
        </p>
        <p>
          {dateLabel(entry.created_at)} · {entry.mime.split("/").at(-1)}
        </p>
        <span className="vault-encrypted">
          <ShieldCheck size={14} /> Encrypted
        </span>
        {entry.expires_on && <p>Expires {entry.expires_on}</p>}
      </div>
      <div className="vault-card-controls">
        {trashed ? (
          <button className="lv-secondary" onClick={() => action("restore")}>
            Restore
          </button>
        ) : (
          <button
            className="lv-icon"
            aria-label={entry.favourite ? "Remove favourite" : "Add favourite"}
            aria-pressed={entry.favourite}
            onClick={() =>
              action(entry.favourite ? "unfavourite" : "favourite")
            }
          >
            <Star size={18} fill={entry.favourite ? "currentColor" : "none"} />
          </button>
        )}
        {!trashed && (
          <Link className="lv-secondary" to={base + "/documents/" + entry.id}>
            Open
          </Link>
        )}
      </div>
    </article>
  )
}

export function Library({
  view = "all",
}: {
  view?: "all" | "favourites" | "recent" | "trash"
}) {
  const catalog = useCatalog()
  const stats = useStats()
  const actions = useVaultAction()
  const [params] = useSearchParams()
  const initialFolder = params.get("folder") ?? ""
  const [query, setQuery] = useState("")
  const [term, setTerm] = useState("")
  const [folder, setFolder] = useState(initialFolder)
  const [category, setCategory] = useState("")
  const [tag, setTag] = useState("")
  const [mime, setMime] = useState("")
  const [dateFilters, setDateFilters] = useState<Record<string, string>>({})
  const [sort, setSort] = useState("newest")
  const [page, setPage] = useState(1)
  const [layout, setLayout] = useState<"grid" | "list">("grid")
  const [selected, setSelected] = useState<string[]>([])
  const [move, setMove] = useState("")
  const [confirm, setConfirm] = useState(false)
  const [upload, setUpload] = useState(false)
  const trash = view === "trash"
  const request = new URLSearchParams({
    view,
    sort,
    page: String(page),
    search: term,
  })
  Object.entries({ folder, category, tag, mime, ...dateFilters }).forEach(
    ([key, value]) => {
      if (value) request.set(key, value)
    },
  )
  const results = useQuery({
    queryKey: [...root, "documents", request.toString()],
    queryFn: ({ signal }) =>
      read<{ items: Item[]; more: boolean }>(
        path + "/documents?" + request,
        signal,
      ),
    retry: false,
  })
  const entries = results.data?.items ?? []
  const chosen = selected.filter((id) => entries.some((d) => d.id === id))
  const heading = {
    all: "All documents",
    favourites: "Favourites",
    recent: "Recent documents",
    trash: "Recycle bin",
  }[view]
  function reset(fn: (value: string) => void, value: string) {
    fn(value)
    setPage(1)
    setSelected([])
  }
  function apply(ids: string[], kind: VaultAction) {
    void actions.run(async () => {
      const result = await bulk(ids, kind, move)
      setSelected([])
      return result
    })
  }
  return (
    <section className="vault-page">
      <header className="vault-hero">
        <div>
          <p className="lv-kicker">Document vault</p>
          <h1>{heading}</h1>
          <p>
            {trash
              ? "Restore documents or confirm permanent deletion."
              : view === "recent"
                ? "Ordered by the latest recorded document update."
                : "Find, organise and retrieve your encrypted files."}
          </p>
        </div>
        {!trash && (
          <div className="vault-actions">
            <Link className="lv-secondary" to={base + "/folders"}>
              <FolderPlus size={18} /> Folders
            </Link>
            {catalog.data?.uploads_enabled && (
              <button className="lv-primary" onClick={() => setUpload(true)}>
                <Upload size={18} /> Upload
              </button>
            )}
          </div>
        )}
      </header>
      {catalog.error && <Notice text={message(catalog.error)} />}
      {!trash && catalog.data && (
        <p className="lv-muted" aria-live="polite">
          {activationLabel[catalog.data.upload_status]}
        </p>
      )}
      {stats.data && <Storage data={stats.data} />}
      <form
        className="vault-filters"
        onSubmit={(event) => {
          event.preventDefault()
          reset(setTerm, query.trim())
        }}
      >
        <label className="vault-search">
          <Search size={18} />
          <input
            aria-label="Search titles"
            placeholder="Search document titles"
            value={query}
            maxLength={180}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <button className="lv-secondary" type="submit">
          Search
        </button>
        <select
          aria-label="Category filter"
          value={category}
          onChange={(event) => reset(setCategory, event.target.value)}
        >
          <option value="">All categories</option>
          {catalog.data?.categories.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name}
            </option>
          ))}
        </select>
        <select
          aria-label="Folder filter"
          value={folder}
          onChange={(event) => reset(setFolder, event.target.value)}
        >
          <option value="">All folders</option>
          {catalog.data?.folders.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name}
            </option>
          ))}
        </select>
        <select
          aria-label="Tag filter"
          value={tag}
          onChange={(event) => reset(setTag, event.target.value)}
        >
          <option value="">All tags</option>
          {catalog.data?.tags.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name}
            </option>
          ))}
        </select>
        <select
          aria-label="File type filter"
          value={mime}
          onChange={(event) => reset(setMime, event.target.value)}
        >
          <option value="">All file types</option>
          {[
            "application/pdf",
            "image/png",
            "image/jpeg",
            "image/webp",
            "text/plain",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
          ].map((type, index) => (
            <option key={type} value={type}>
              {
                [
                  "PDF",
                  "PNG",
                  "JPEG",
                  "WEBP",
                  "Text",
                  "Word",
                  "Excel",
                  "PowerPoint",
                ][index]
              }
            </option>
          ))}
        </select>
        {view !== "recent" && (
          <select
            aria-label="Sort documents"
            value={sort}
            onChange={(event) => reset(setSort, event.target.value)}
          >
            <option value="newest">Newest</option>
            <option value="oldest">Oldest</option>
            <option value="name">Name</option>
            <option value="size">Largest</option>
            <option value="modified">Recently modified</option>
          </select>
        )}
        <div className="vault-actions">
          <button
            type="button"
            className="lv-icon"
            aria-label="Grid view"
            aria-pressed={layout === "grid"}
            onClick={() => setLayout("grid")}
          >
            <LayoutGrid size={17} />
          </button>
          <button
            type="button"
            className="lv-icon"
            aria-label="List view"
            aria-pressed={layout === "list"}
            onClick={() => setLayout("list")}
          >
            <List size={18} />
          </button>
        </div>
        <details className="vault-more-filters">
          <summary>Date filters</summary>
          <div className="vault-fields">
            {["uploaded", "document", "expiry"].flatMap((field) =>
              ["from", "to"].map((limit) => (
                <label className="lv-field" key={field + limit}>
                  {field} {limit}
                  <input
                    type="date"
                    value={dateFilters[field + "_" + limit] ?? ""}
                    onChange={(event) => {
                      setDateFilters((old) => ({
                        ...old,
                        [field + "_" + limit]: event.target.value,
                      }))
                      setPage(1)
                      setSelected([])
                    }}
                  />
                </label>
              )),
            )}
          </div>
        </details>
      </form>
      {entries.length > 0 && (
        <div className="vault-selection">
          <label>
            <input
              type="checkbox"
              checked={chosen.length === entries.length}
              onChange={(event) =>
                setSelected(
                  event.target.checked ? entries.map((entry) => entry.id) : [],
                )
              }
            />{" "}
            Select visible documents
          </label>
          {chosen.length > 0 && (
            <div className="vault-actions">
              <strong>{chosen.length} selected</strong>
              {trash ? (
                <>
                  <button
                    className="lv-secondary"
                    disabled={actions.busy}
                    onClick={() => apply(chosen, "restore")}
                  >
                    Restore selected
                  </button>
                  <button
                    className="lv-secondary lv-danger"
                    disabled={actions.busy}
                    onClick={() => setConfirm(true)}
                  >
                    Delete permanently
                  </button>
                </>
              ) : (
                <>
                  <button
                    className="lv-secondary"
                    disabled={actions.busy}
                    onClick={() => apply(chosen, "favourite")}
                  >
                    Favourite
                  </button>
                  <button
                    className="lv-secondary"
                    disabled={actions.busy}
                    onClick={() => apply(chosen, "unfavourite")}
                  >
                    Remove favourite
                  </button>
                  <select
                    aria-label="Move destination"
                    value={move}
                    onChange={(event) => setMove(event.target.value)}
                  >
                    <option value="">Vault root</option>
                    {catalog.data?.folders.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.name}
                      </option>
                    ))}
                  </select>
                  <button
                    className="lv-secondary"
                    disabled={actions.busy}
                    onClick={() => apply(chosen, "move")}
                  >
                    Move
                  </button>
                  <button
                    className="lv-secondary"
                    disabled={actions.busy}
                    onClick={() => apply(chosen, "trash")}
                  >
                    Move to recycle bin
                  </button>
                </>
              )}
            </div>
          )}
        </div>
      )}
      {actions.notices()}
      {results.isPending && <Skeleton />}
      {results.error && (
        <div className="vault-empty">
          <Notice text={message(results.error)} />
          <button
            className="lv-secondary"
            onClick={() => void results.refetch()}
          >
            Retry
          </button>
        </div>
      )}
      {!results.isPending && !results.error && entries.length === 0 && (
        <div className="vault-empty">
          <Archive size={34} />
          <h2>{trash ? "Recycle bin is empty" : "No documents found"}</h2>
          <p>
            {term || folder || category || tag
              ? "Adjust your search or filters."
              : trash
                ? "Deleted documents will appear here."
                : "Documents matching this view will appear here."}
          </p>
        </div>
      )}
      <div className="vault-grid" data-layout={layout}>
        {entries.map((entry) => (
          <Card
            entry={entry}
            key={entry.id}
            selected={chosen.includes(entry.id)}
            category={
              catalog.data?.categories.find(
                (item) => item.id === entry.category_id,
              )?.name ?? "Uncategorised"
            }
            toggle={() =>
              setSelected((current) =>
                current.includes(entry.id)
                  ? current.filter((id) => id !== entry.id)
                  : [...current, entry.id],
              )
            }
            action={(kind) => apply([entry.id], kind)}
            trashed={trash}
          />
        ))}
      </div>
      {(page > 1 || results.data?.more) && (
        <nav className="vault-pages" aria-label="Document pages">
          <button
            className="lv-secondary"
            disabled={page === 1}
            onClick={() => {
              setPage(page - 1)
              setSelected([])
            }}
          >
            Previous
          </button>
          <span>Page {page}</span>
          <button
            className="lv-secondary"
            disabled={!results.data?.more}
            onClick={() => {
              setPage(page + 1)
              setSelected([])
            }}
          >
            Next
          </button>
        </nav>
      )}
      {upload && catalog.data && (
        <UploadDialog
          catalog={catalog.data}
          folder={folder}
          closed={() => setUpload(false)}
          changed={actions.changed}
        />
      )}
      {confirm && (
        <Confirm
          title="Delete selected documents permanently?"
          description="All stored versions of the selected documents will be deleted from this vault."
          close={() => setConfirm(false)}
          yes={() => {
            setConfirm(false)
            apply(chosen, "purge")
          }}
        />
      )}
    </section>
  )
}

async function startDownload(id: string, version: Version) {
  await read("/auth/me")
  const anchor = document.createElement("a")
  anchor.href = fileUrl(id, version.id, "download")
  anchor.download = version.filename
  anchor.click()
}

function Preview({ detail, version }: { detail: Detail; version: Version }) {
  const [source, setSource] = useState<string>()
  const [error, setError] = useState<string>()
  useEffect(() => {
    if (!imageMimes.includes(version.mime)) return
    const controller = new AbortController()
    let current: string | undefined
    void (async () => {
      try {
        await read("/auth/me", controller.signal)
        const response = await fetch(
          fileUrl(detail.id, version.id, "preview"),
          { signal: controller.signal, cache: "no-store" },
        )
        if (!response.ok) throw new Error("Preview could not be loaded")
        const blob = await response.blob()
        if (!controller.signal.aborted) {
          current = URL.createObjectURL(blob)
          setSource(current)
        }
      } catch (failure) {
        if (!controller.signal.aborted) setError(message(failure))
      }
    })()
    return () => {
      controller.abort()
      if (current) URL.revokeObjectURL(current)
    }
  }, [detail.id, version.id, version.mime])
  return (
    <>
    <div className="vault-preview">
      {imageMimes.includes(version.mime) ? (
        source ? (
          <img src={source} alt={"Preview of " + detail.title} />
        ) : error ? (
          <Notice text={error} />
        ) : (
          <Skeleton />
        )
      ) : (
        <>
          <FileText size={40} />
          <p>Preview is unavailable for this format. Use secure download.</p>
        </>
      )}
    </div>
    {version.mime === "application/pdf"
      ? <PdfRedaction documentId={detail.id} versionId={version.id} />
      : source && <Redaction source={source} documentId={detail.id} versionId={version.id} />}
    </>
  )
}

export function DocumentPage() {
  const { id } = useParams()
  const catalog = useCatalog()
  const action = useVaultAction()
  const navigate = useNavigate()
  const [upload, setUpload] = useState(false)
  const [edit, setEdit] = useState(false)
  const [trash, setTrash] = useState(false)
  const query = useQuery({
    queryKey: [...root, "document", id],
    queryFn: ({ signal }) => read<Detail>(path + "/documents/" + id, signal),
    retry: false,
    enabled: Boolean(id),
  })
  if (query.isPending) return <Skeleton />
  if (!query.data)
    return (
      <>
        <Link to={base}>Back to documents</Link>
        <Notice text={message(query.error)} />
      </>
    )
  const detail = query.data
  const version = detail.versions[0]
  if (!version) return <Notice text="No verified version is available." />
  const collection = catalog.data
  return (
    <section className="vault-page">
      <Link className="vault-back" to={base}>
        <ArrowLeft size={17} /> All documents
      </Link>
      <header className="vault-hero">
        <div>
          <p className="lv-kicker">Encrypted document</p>
          <h1>{detail.title}</h1>
          <SourceReminderLink type="document" id={detail.id} />
          <p>
            {sizeLabel(detail.size)} · Version {detail.version} · Updated{" "}
            {dateLabel(detail.updated_at)}
          </p>
        </div>
        <div className="vault-actions">
          <button
            className="lv-primary"
            disabled={action.busy}
            onClick={() =>
              void action.run(async () => {
                await startDownload(detail.id, version)
                return "Download requested."
              })
            }
          >
            <Download size={17} /> Download
          </button>
          <button
            className="lv-secondary"
            disabled={action.busy}
            onClick={() =>
              void action.run(() =>
                bulk(
                  [detail.id],
                  detail.favourite ? "unfavourite" : "favourite",
                ),
              )
            }
          >
            <Star size={17} />{" "}
            {detail.favourite ? "Remove favourite" : "Favourite"}
          </button>
        </div>
      </header>
      {action.notices()}
      <div className="vault-detail-layout">
        <section>
          <h2>Preview</h2>
          <Preview key={version.id} detail={detail} version={version} />
          {[
            "application/pdf",
            "image/jpeg",
            "image/png",
            "image/webp",
          ].includes(version.mime) && (
            <Link
              className="lv-secondary"
              to={`/app/ocr?version=${version.id}`}
            >
              Document understanding
            </Link>
          )}
        </section>
          <MetadataReview detail={detail} />
          <section className="vault-pane">
            <div className="vault-row">
              <h2>File details</h2>
            {collection && (
              <button className="lv-secondary" onClick={() => setEdit(!edit)}>
                {edit ? "Close editor" : "Edit details"}
              </button>
            )}
          </div>
          {edit && collection ? (
            <form
              className="lv-form"
              onSubmit={(event) => {
                event.preventDefault()
                const data = formDetails(event.currentTarget)
                void action.run(async () => {
                  await write(path + "/documents/" + id, data, {
                    method: "PATCH",
                    authenticated: true,
                  })
                  setEdit(false)
                  return "Details saved."
                })
              }}
            >
              <label className="lv-field">
                Document title
                <input
                  name="title"
                  required
                  maxLength={180}
                  defaultValue={detail.title}
                />
              </label>
              <Fields catalog={collection} detail={detail} />
              <button className="lv-primary" disabled={action.busy}>
                Save details
              </button>
            </form>
          ) : (
            <dl className="vault-details">
              <dt>Filename</dt>
              <dd>{version.filename}</dd>
              <dt>File type</dt>
              <dd>{detail.mime}</dd>
              <dt>Category</dt>
              <dd>
                {collection?.categories.find((c) => c.id === detail.category_id)
                  ?.name ?? "Uncategorised"}
              </dd>
              <dt>Folder</dt>
              <dd>
                {collection?.folders.find((f) => f.id === detail.folder_id)
                  ?.name ?? "Vault root"}
              </dd>
              <dt>Tags</dt>
              <dd>
                {collection?.tags
                  .filter((t) => detail.tags.includes(t.id))
                  .map((t) => t.name)
                  .join(", ") || "None"}
              </dd>
              <dt>Document date</dt>
              <dd>{detail.document_date || "Unspecified"}</dd>
              <dt>Expiry</dt>
              <dd>{detail.expires_on || "Unspecified"}</dd>
              <dt>Uploaded</dt>
              <dd>{dateLabel(detail.created_at)}</dd>
              <dt>Issuer</dt>
              <dd>{detail.issuer || "Unspecified"}</dd>
              <dt>Description</dt>
              <dd>{detail.description || "None"}</dd>
            </dl>
          )}
        </section>
      </div>
      <section className="vault-pane">
        <div className="vault-row">
          <h2>Version history</h2>
          {collection?.uploads_enabled && (
            <button className="lv-secondary" onClick={() => setUpload(true)}>
              <Upload size={17} /> Upload new version
            </button>
          )}
        </div>
        {detail.versions.map((entry) => (
          <div className="vault-version" key={entry.id}>
            <div>
              <strong>Version {entry.number}</strong>
              <p>
                {dateLabel(entry.created_at)} · {sizeLabel(entry.size)}
              </p>
              {entry.note && <p>{entry.note}</p>}
            </div>
            <div className="vault-actions">
              <button
                className="lv-secondary"
                disabled={action.busy}
                onClick={() =>
                  void action.run(async () => {
                    await startDownload(detail.id, entry)
                    return "Download requested."
                  })
                }
              >
                Download v{entry.number}
              </button>
              {entry.id !== version.id && (
                <button
                  className="lv-secondary"
                  disabled={action.busy}
                  onClick={() =>
                    void action.run(async () => {
                      await write(
                        `${path}/documents/${id}/versions/${entry.id}/restore?upload_id=${crypto.randomUUID()}`,
                        undefined,
                        { authenticated: true },
                      )
                      return "Historical version copied as a new version."
                    })
                  }
                >
                  Restore v{entry.number}
                </button>
              )}
            </div>
          </div>
        ))}
      </section>
      <section className="vault-pane">
        <h2>Document activity</h2>
        {detail.activity.length ? (
          <ul>
            {detail.activity.map((event, index) => (
              <li key={event.at + index}>
                {event.event.replaceAll("_", " ")} · {dateLabel(event.at)}
              </li>
            ))}
          </ul>
        ) : (
          <p>No activity recorded yet.</p>
        )}
      </section>
      <button
        className="lv-secondary lv-danger"
        disabled={action.busy}
        onClick={() => setTrash(true)}
      >
        Move to recycle bin
      </button>
      {trash && (
        <Confirm
          title="Move document to recycle bin?"
          description="You can restore it from the recycle bin."
          close={() => setTrash(false)}
          yes={() => {
            setTrash(false)
            void action.run(async () => {
              const result = await bulk([detail.id], "trash")
              navigate(base + "/trash")
              return result
            })
          }}
        />
      )}
      {upload && collection && (
        <UploadDialog
          catalog={collection}
          target={detail}
          closed={() => setUpload(false)}
          changed={action.changed}
        />
      )}
    </section>
  )
}

export function CollectionsPage() {
  const catalog = useCatalog()
  const action = useVaultAction()
  const [folder, setFolder] = useState<string>()
  const [tag, setTag] = useState<string>()
  const [confirmation, setConfirmation] = useState<{
    kind: "folders" | "tags"
    id: string
    title: string
  }>()
  if (!catalog.data)
    return catalog.error ? (
      <Notice text={message(catalog.error)} />
    ) : (
      <Skeleton />
    )
  const { folders, tags } = catalog.data
  const selected = folders.find((item) => item.id === folder)
  const selectedTag = tags.find((item) => item.id === tag)
  function save(event: FormEvent<HTMLFormElement>, kind: "folders" | "tags") {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const name = String(form.get("name") ?? "")
    const id = kind === "folders" ? folder : tag
    const data =
      kind === "folders"
        ? { name, parent_id: form.get("parent") || null }
        : { name }
    void action.run(async () => {
      await write(path + "/" + kind + (id ? "/" + id : ""), data, {
        method: id ? "PATCH" : "POST",
        authenticated: true,
      })
      if (kind === "folders") setFolder(undefined)
      else setTag(undefined)
      return kind === "folders" ? "Folder saved." : "Tag saved."
    })
    if (!id) event.currentTarget.reset()
  }
  return (
    <section className="vault-page">
      <header className="vault-hero">
        <div>
          <p className="lv-kicker">Organisation</p>
          <h1>Folders and tags</h1>
          <p>Give your documents structure that fits the way you work.</p>
        </div>
      </header>
      {action.notices()}
      <div className="vault-detail-layout">
        <section className="vault-pane">
          <h2>{selected ? "Edit folder" : "Create folder"}</h2>
          <form
            key={folder ?? "new"}
            className="lv-form"
            onSubmit={(event) => save(event, "folders")}
          >
            <label className="lv-field">
              Folder name
              <input
                name="name"
                maxLength={120}
                required
                defaultValue={selected?.name}
              />
            </label>
            <label className="lv-field">
              Parent folder
              <select name="parent" defaultValue={selected?.parent_id ?? ""}>
                <option value="">Vault root</option>
                {folders
                  .filter((item) => item.id !== folder)
                  .map((item) => (
                    <option value={item.id} key={item.id}>
                      {item.name}
                    </option>
                  ))}
              </select>
            </label>
            <div className="vault-actions">
              <button className="lv-primary" disabled={action.busy}>
                {folder ? "Save folder" : "Create folder"}
              </button>
              {folder && (
                <button
                  type="button"
                  className="lv-secondary"
                  onClick={() => setFolder(undefined)}
                >
                  Cancel edit
                </button>
              )}
            </div>
          </form>
          <div className="vault-collection-list">
            {folders.map((item) => {
              const chain = [item.name]
              let parent = item.parent_id
              for (let depth = 0; parent && depth < 8; depth++) {
                const ancestor = folders.find((value) => value.id === parent)
                if (!ancestor) break
                chain.unshift(ancestor.name)
                parent = ancestor.parent_id
              }
              return (
                <article key={item.id}>
                  <Link to={base + "?folder=" + item.id}>
                    {chain.join(" / ")}
                  </Link>
                  <p>{item.count} documents</p>
                  <div className="vault-actions">
                    <button
                      className="lv-secondary"
                      onClick={() => setFolder(item.id)}
                    >
                      Edit
                    </button>
                    <button
                      className="lv-secondary"
                      onClick={() =>
                        setConfirmation({
                          kind: "folders",
                          id: item.id,
                          title: "Delete empty folder?",
                        })
                      }
                    >
                      Delete
                    </button>
                  </div>
                </article>
              )
            })}
          </div>
        </section>
        <section className="vault-pane">
          <h2>{selectedTag ? "Edit tag" : "Create tag"}</h2>
          <form
            key={tag ?? "new"}
            className="lv-form"
            onSubmit={(event) => save(event, "tags")}
          >
            <label className="lv-field">
              Tag name
              <input
                name="name"
                required
                maxLength={80}
                defaultValue={selectedTag?.name}
              />
            </label>
            <div className="vault-actions">
              <button className="lv-primary" disabled={action.busy}>
                {tag ? "Save tag" : "Create tag"}
              </button>
              {tag && (
                <button
                  type="button"
                  className="lv-secondary"
                  onClick={() => setTag(undefined)}
                >
                  Cancel edit
                </button>
              )}
            </div>
          </form>
          <div className="vault-collection-list">
            {tags.map((item) => (
              <article key={item.id}>
                <strong>{item.name}</strong>
                <div className="vault-actions">
                  <button
                    className="lv-secondary"
                    onClick={() => setTag(item.id)}
                  >
                    Edit
                  </button>
                  <button
                    className="lv-secondary"
                    onClick={() =>
                      setConfirmation({
                        kind: "tags",
                        id: item.id,
                        title: "Delete unused tag?",
                      })
                    }
                  >
                    Delete
                  </button>
                </div>
              </article>
            ))}
          </div>
        </section>
      </div>
      {confirmation && (
        <Confirm
          title={confirmation.title}
          description="This removes the organisational item from your vault."
          close={() => setConfirmation(undefined)}
          yes={() => {
            const operation = confirmation
            setConfirmation(undefined)
            void action.run(async () => {
              await write(
                path + "/" + operation.kind + "/" + operation.id,
                undefined,
                { method: "DELETE", authenticated: true },
              )
              if (operation.kind === "folders") setFolder(undefined)
              else setTag(undefined)
              return "Item deleted."
            })
          }}
        />
      )}
    </section>
  )
}

export const FavouritesPage = () => <Library view="favourites" />
export const RecentPage = () => <Library view="recent" />
export const TrashPage = () => <Library view="trash" />
