import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link } from "react-router"
import {
  Camera,
  CarFront,
  Laptop,
  Package,
  Plus,
  Refrigerator,
  Smartphone,
  Star,
  Tv,
  Watch,
} from "lucide-react"
import {
  type Asset,
  type Values,
  conditions,
  coverage,
  errorText,
  label,
  load,
  money,
  save,
  states,
} from "./client"
import { type Field, Fields, amount, choose, field } from "./forms"
import { assetKey, Header, Status, useCategories } from "./shared"
const icons = {
  mobile_phone: Smartphone,
  computer: Laptop,
  smartwatch: Watch,
  camera: Camera,
  television: Tv,
  refrigerator: Refrigerator,
  vehicle: CarFront,
}
export function AssetsPage() {
  const [filters, setFilters] = useState<Values>({})
  const [draft, setDraft] = useState<Values>({})
  const [offset, setOffset] = useState(0)
  const [grid, setGrid] = useState(true)
  const [selected, setSelected] = useState<string[]>([])
  const [feedback, setFeedback] = useState("")
  const [categoryName, setCategoryName] = useState("")
  const cache = useQueryClient()
  const catalog = useCategories()
  const items = useQuery({
    queryKey: [...assetKey, "list", filters, offset],
    queryFn: ({ signal }) =>
      load<{
        items: Asset[]
        total: number
        truncated: boolean
        limit: number
      }>(
        "?" + new URLSearchParams({ ...filters, offset: String(offset) }),
        signal,
      ),
  })
  const update = useMutation({
    mutationFn: ({
      path,
      data,
      method,
    }: {
      path: string
      data: unknown
      method?: string
    }) => save(path, data, method),
    onSuccess: () => cache.invalidateQueries({ queryKey: assetKey }),
  })
  const filterFields: Field[] = [
    field("search", "Search assets"),
    {
      name: "category",
      label: "Category",
      kind: "select",
      options: (catalog.data ?? []).map((row) => ({
        label: row.label,
        value: row.id,
      })),
    },
    choose("state", "Lifecycle", states),
    choose("condition", "Condition", conditions),
    field("brand", "Brand"),
    field("location", "Location"),
    choose("coverage", "Warranty status", coverage),
    choose("sort", "Sort", ["newest", "oldest", "price", "recent"]),
    field("after", "Purchased after", "date"),
    field("before", "Purchased before", "date"),
    amount("minimum", "Minimum purchase price"),
    amount("maximum", "Maximum purchase price"),
    field("favourite", "Favourites only", "checkbox"),
  ]
  async function archive() {
    if (!window.confirm("Archive selected assets and retain their records?"))
      return
    const chosen = (items.data?.items ?? []).filter(
      (row) => selected.includes(row.id) && row.status !== "archived",
    )
    const result = await Promise.allSettled(
      chosen.map((row) =>
        save("/" + row.id + "/lifecycle", {
          status: "archived",
          revision: row.revision,
        }),
      ),
    )
    setFeedback(
      `${result.filter((row) => row.status === "fulfilled").length} archived. ${result.filter((row) => row.status === "rejected").length} could not be archived.`,
    )
    setSelected([])
    await cache.invalidateQueries({ queryKey: assetKey })
  }
  return (
    <main className="vault-page lv-assets-page">
      <Header title="Asset library">
        <div className="vault-actions">
          <Link className="lv-secondary" to="/app/assets/insights">
            Insights
          </Link>
          <Link className="lv-primary" to="/app/assets/new">
            <Plus size={18} />
            Register asset
          </Link>
        </div>
      </Header>
      <section className="vault-pane">
        <form
          className="lv-form"
          onSubmit={(event) => {
            event.preventDefault()
            setFilters(
              Object.fromEntries(
                Object.entries(draft).filter(
                  ([, value]) => value && value !== "false",
                ),
              ),
            )
            setOffset(0)
            setSelected([])
          }}
        >
          <Fields
            fields={filterFields}
            values={draft}
            onChange={(key, value) =>
              setDraft((current) => ({ ...current, [key]: value }))
            }
          />
          <div className="vault-actions">
            <button className="lv-primary">Apply filters</button>
            <button
              type="button"
              className="lv-secondary"
              onClick={() => {
                setDraft({})
                setFilters({})
                setOffset(0)
                setSelected([])
              }}
            >
              Clear filters
            </button>
          </div>
        </form>
      </section>
      <section className="vault-pane">
        <form
          className="vault-actions"
          onSubmit={(event) => {
            event.preventDefault()
            update.mutate(
              { path: "/categories", data: { label: categoryName } },
              {
                onSuccess: () => {
                  setCategoryName("")
                  setFeedback("Custom category created.")
                },
              },
            )
          }}
        >
          <label>
            Custom category name{" "}
            <input
              required
              maxLength={160}
              value={categoryName}
              onChange={(event) => setCategoryName(event.target.value)}
            />
          </label>
          <button className="lv-secondary" disabled={update.isPending}>
            Create category
          </button>
        </form>
        {feedback && <p role="status">{feedback}</p>}
        {update.error && <p role="alert">{errorText(update.error)}</p>}
      </section>
      <div className="vault-row">
        <span>{items.data?.total ?? 0} matching assets</span>
        <div className="vault-actions">
          <button
            className="lv-secondary"
            aria-pressed={grid}
            onClick={() => setGrid(true)}
          >
            Grid view
          </button>
          <button
            className="lv-secondary"
            aria-pressed={!grid}
            onClick={() => setGrid(false)}
          >
            List view
          </button>
          {selected.length > 0 && (
            <button className="lv-secondary" onClick={() => void archive()}>
              Archive selected
            </button>
          )}
        </div>
      </div>
      <Status
        pending={items.isPending}
        error={items.error}
        retry={() => void items.refetch()}
      />
      {items.data?.truncated && (
        <p role="status">
          Search covers the first {items.data.limit} eligible records.
        </p>
      )}
      {items.data?.items.length === 0 && (
        <section className="vault-pane">
          <h2>No matching assets</h2>
          <p>Register an asset or change the filters.</p>
        </section>
      )}
      <div className={grid ? "lv-asset-grid" : "lv-asset-list"}>
        {items.data?.items.map((row) => {
          const category = catalog.data?.find(
            (item) => item.id === (row.category_id || row.custom_category_id),
          )
          const Icon =
            category?.code && category.code in icons
              ? icons[category.code as keyof typeof icons]
              : Package
          return (
            <article className="vault-pane lv-asset-card" key={row.id}>
              <div className="vault-row">
                <Icon size={22} aria-hidden="true" />
                <button
                  type="button"
                  className="lv-secondary"
                  aria-label={
                    row.favourite ? "Remove favourite" : "Add favourite"
                  }
                  aria-pressed={row.favourite}
                  onClick={() =>
                    update.mutate({
                      path: "/" + row.id + "/favourite",
                      method: "PUT",
                      data: { favourite: !row.favourite },
                    })
                  }
                >
                  <Star size={16} />
                </button>
              </div>
              <h2>
                <Link to={"/app/assets/" + row.id}>{row.name}</Link>
              </h2>
              <p>
                {[row.brand, row.model, category?.label]
                  .filter(Boolean)
                  .join(" / ")}
              </p>
              <p>
                {label(row.status)}
                {row.condition ? " / " + label(row.condition) : ""}
              </p>
              {row.purchase_price && (
                <p>{money(row.purchase_price, row.currency)}</p>
              )}
              <label className="lv-asset-checkbox">
                <input
                  type="checkbox"
                  checked={selected.includes(row.id)}
                  onChange={(event) =>
                    setSelected((current) =>
                      event.target.checked
                        ? [...current, row.id]
                        : current.filter((id) => id !== row.id),
                    )
                  }
                />{" "}
                Select {row.name}
              </label>
            </article>
          )
        })}
      </div>
      {(offset > 0 || (items.data?.total ?? 0) > offset + 24) && (
        <div className="vault-actions">
          <button
            className="lv-secondary"
            disabled={!offset}
            onClick={() => {
              setOffset(offset - 24)
              setSelected([])
            }}
          >
            Previous page
          </button>
          <button
            className="lv-secondary"
            disabled={(items.data?.total ?? 0) <= offset + 24}
            onClick={() => {
              setOffset(offset + 24)
              setSelected([])
            }}
          >
            Next page
          </button>
        </div>
      )}
    </main>
  )
}
