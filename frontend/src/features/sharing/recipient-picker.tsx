import { useState } from "react"
import { FamilyMemberPicker } from "./member-picker"
import "./sharing.css"

interface RecipientPickerProps {
  value: string
  onChange: (value: string) => void
  disabled?: boolean
  label?: string
}

type Mode = "family" | "account"

const uuidPattern =
  "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"

export function RecipientPicker({
  value,
  onChange,
  disabled = false,
  label = "Recipient",
}: RecipientPickerProps) {
  const [mode, setMode] = useState<Mode>("family")

  function changeMode(next: Mode) {
    setMode(next)
    onChange("")
  }

  return (
    <div className="lv-sharing-picker">
      <label>
        {label} type

        <select
          value={mode}
          disabled={disabled}
          onChange={(event) =>
            changeMode(event.target.value as Mode)
          }
        >
          <option value="family">
            Family member
          </option>

          <option value="account">
            Registered account
          </option>
        </select>
      </label>

      {mode === "family" ? (
        <FamilyMemberPicker
          value={value}
          onChange={onChange}
          disabled={disabled}
          label={label}
        />
      ) : (
        <label>
          Registered account ID

          <input
            required
            pattern={uuidPattern}
            value={value}
            disabled={disabled}
            autoComplete="off"
            spellCheck={false}
            placeholder="Enter account ID"
            onChange={(event) =>
              onChange(event.target.value.trim())
            }
          />
        </label>
      )}

      <small>
        Access is granted only after server-side
        authorization and account verification.
      </small>
    </div>
  )
}
