import {
  dateLabel,
  sizeLabel,
  type Version,
} from "../vault/client"

import "./sharing.css"

interface VersionPickerProps {
  versions: Version[]
  value: string
  onChange: (value: string) => void
  disabled?: boolean
  loading?: boolean
}

export function VersionPicker({
  versions,
  value,
  onChange,
  disabled = false,
  loading = false,
}: VersionPickerProps) {
  const sorted = [...versions].sort(
    (a, b) => b.number - a.number,
  )

  const selected = sorted.find(
    (version) => version.id === value,
  )

  return (
    <div className="lv-sharing-picker">
      <label>
        Document version

        <select
          required
          value={selected?.id ?? ""}
          disabled={disabled}
          onChange={(event) =>
            onChange(event.target.value)
          }
        >
          <option value="">
            {loading
              ? "Loading versions..."
              : "Select a document version"}
          </option>

          {!loading &&
            sorted.map((version) => (
              <option
                key={version.id}
                value={version.id}
              >
                Version {version.number} - {version.filename}
              </option>
            ))}
        </select>
      </label>

      {selected && !loading && (
        <div className="lv-sharing-version-info">
          <strong>{selected.filename}</strong>

          <span>
            Version {selected.number}
          </span>

          <span>
            File size: {sizeLabel(selected.size)}
          </span>

          <span>
            Created: {dateLabel(selected.created_at)}
          </span>

          <span>
            Format: {selected.mime}
          </span>
        </div>
      )}

      {!loading && sorted.length === 0 && (
        <p>No document versions available.</p>
      )}

      <small>
        Only the selected version will be shared.
        Future versions will remain private.
        Access remains subject to server-side
        security verification.
      </small>
    </div>
  )
}
