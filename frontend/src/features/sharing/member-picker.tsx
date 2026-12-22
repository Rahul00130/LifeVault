import { useState } from "react"
import { useQuery } from "@tanstack/react-query"

import { familyApi } from "./family-api"

interface MemberPickerProps {
  value: string
  onChange: (value: string) => void
  disabled?: boolean
  label?: string
}

export function FamilyMemberPicker({
  value,
  onChange,
  disabled = false,
  label = "Select recipient",
}: MemberPickerProps) {
  const [groupId, setGroupId] = useState("")
  const [groupOffset, setGroupOffset] = useState(0)
  const [memberOffset, setMemberOffset] = useState(0)

  const limit = 50

  const groups = useQuery({
    queryKey: [
      "private",
      "sharing",
      "picker",
      "groups",
      groupOffset,
    ],
    queryFn: () =>
      familyApi.groups(groupOffset, limit),
    retry: false,
  })

  const activeGroups =
    groups.data?.items.filter(
      (group) => !group.archived_at,
    ) ?? []

  const activeGroup = activeGroups.find(
    (group) => group.id === groupId,
  )

  const members = useQuery({
    queryKey: [
      "private",
      "sharing",
      "picker",
      "members",
      groupId,
      memberOffset,
    ],
    queryFn: () =>
      familyApi.members(
        groupId,
        memberOffset,
        limit,
      ),
    enabled: Boolean(activeGroup) && !groups.error,
    retry: false,
  })

  const availableMembers =
    members.data?.items.filter(
      (member) => !member.is_current_user,
    ) ?? []

  function changeGroup(id: string) {
    setGroupId(id)
    setMemberOffset(0)
    onChange("")
  }

  return (
    <div className="lv-sharing-picker">
      <label>
        Family group

        <select
          value={groupId}
          disabled={disabled || groups.isPending}
          onChange={(event) =>
            changeGroup(event.target.value)
          }
        >
          <option value="">
            Select a family group
          </option>

          {!groups.error &&
            activeGroups.map((group) => (
              <option
                key={group.id}
                value={group.id}
              >
                {group.name}
              </option>
            ))}
        </select>
      </label>

      {groups.error && (
        <p role="alert">
          Family groups could not be loaded.
        </p>
      )}

      {groups.isSuccess &&
        activeGroups.length === 0 && (
          <p>No active family groups on this page.</p>
        )}

      <div className="lv-sharing-picker-actions">
        <button
          type="button"
          disabled={
            disabled ||
            groups.isFetching ||
            groupOffset === 0
          }
          onClick={() => {
            changeGroup("")
            setGroupOffset(
              Math.max(0, groupOffset - limit),
            )
          }}
        >
          Previous groups
        </button>

        <button
          type="button"
          disabled={
            disabled ||
            groups.isFetching ||
            (groups.data?.items.length ?? 0) < limit
          }
          onClick={() => {
            changeGroup("")
            setGroupOffset(groupOffset + limit)
          }}
        >
          Next groups
        </button>
      </div>

      <label>
        {label}

        <select
          required
          value={
            availableMembers.some(
              (member) => member.user_id === value,
            ) &&
            activeGroup &&
            !members.error &&
            !groups.error &&
            !members.isFetching &&
            !groups.isFetching
              ? value
              : ""
          }
          disabled={
            disabled
          }
          onChange={(event) =>
            onChange(event.target.value)
          }
        >
          <option value="">
            Select a family member
          </option>

          {activeGroup &&
            !groups.error &&
            !groups.isFetching &&
            !members.error &&
            !members.isFetching &&
            availableMembers.map((member) => (
              <option
                key={member.id}
                value={member.user_id}
              >
                {member.role} - {member.user_id}
              </option>
            ))}
        </select>
      </label>

      {activeGroup && members.error && (
        <p role="alert">
          Family members could not be loaded.
        </p>
      )}

      {activeGroup &&
        members.isSuccess &&
        availableMembers.length === 0 && (
          <p>No other members on this page.</p>
        )}

      {activeGroup && (
        <div className="lv-sharing-picker-actions">
          <button
            type="button"
            disabled={
              disabled ||
              members.isFetching ||
              memberOffset === 0
            }
            onClick={() => {
              onChange("")
              setMemberOffset(
                Math.max(0, memberOffset - limit),
              )
            }}
          >
            Previous members
          </button>

          <button
            type="button"
            disabled={
              disabled ||
              members.isFetching ||
              (members.data?.items.length ?? 0) < limit
            }
            onClick={() => {
              onChange("")
              setMemberOffset(memberOffset + limit)
            }}
          >
            Next members
          </button>
        </div>
      )}
    </div>
  )
}
