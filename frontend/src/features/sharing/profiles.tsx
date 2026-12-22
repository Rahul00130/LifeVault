import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { explain } from "@/services/auth"
import { familyApi } from "./family-api"
import {
  Workspace,
  Feedback,
  Status,
  Pagination,
  formatDate,
  useSharingAction,
} from "./common"
import type { ProfileScope } from "./types"

export function FamilyProfilesPage() {
  const action = useSharingAction()

  const [groupId, setGroupId] = useState("")
  const [profileId, setProfileId] = useState("")
  const [name, setName] = useState("")
  const [rename, setRename] = useState("")
  const [linkedUser, setLinkedUser] = useState("")
  const [grantee, setGrantee] = useState("")
  const [scope, setScope] =
    useState<ProfileScope>("view_profile")
  const [expiry, setExpiry] = useState("168")
  const [offset, setOffset] = useState(0)

  const limit = 20

  const groups = useQuery({
    queryKey: ["private", "sharing", "groups"],
    queryFn: () => familyApi.groups(),
    retry: false,
  })

  const profiles = useQuery({
    queryKey: [
      "private", "sharing", "profiles", groupId, offset,
    ],
    queryFn: () =>
      familyApi.profiles(groupId, offset, limit),
    enabled: Boolean(groupId),
    retry: false,
  })

  const members = useQuery({
    queryKey: ["private", "sharing", "members", groupId],
    queryFn: () => familyApi.members(groupId),
    enabled: Boolean(groupId),
    retry: false,
  })

  const permissions = useQuery({
    queryKey: [
      "private", "sharing", "permissions",
      groupId, profileId,
    ],
    queryFn: () =>
      familyApi.permissions(groupId, profileId),
    enabled: Boolean(groupId && profileId),
    retry: false,
  })

  const activeGroup = groups.data?.items.find(
    (group) => group.id === groupId,
  )

  const activeProfile = profiles.data?.items.find(
    (profile) => profile.id === profileId,
  )

  return (
    <Workspace
      title="Family Profiles"
      description="Manage family profiles, consent and explicit access permissions."
    >
      <Feedback
        error={action.error}
        notice={action.notice}
      />

      <div className="lv-sharing-record lv-sharing-form">
        <label>
          Select family
          <select
            value={groupId}
            disabled={action.busy}
            onChange={(event) => {
              setGroupId(event.target.value)
              setProfileId("")
              setLinkedUser("")
              setGrantee("")
              setOffset(0)
            }}
          >
            <option value="">Choose a family</option>

            {groups.data?.items.map((group) => (
              <option key={group.id} value={group.id}>
                {group.name}
              </option>
            ))}
          </select>
        </label>

        {groups.isPending && <p>Loading families...</p>}

        {groups.error && (
          <p role="alert">{explain(groups.error)}</p>
        )}
      </div>

      {activeGroup && activeGroup.role !== "member" && (
        <form
          className="lv-sharing-record lv-sharing-form"
          onSubmit={(event) => {
            event.preventDefault()

            void action.run(async () => {
              await familyApi.createProfile(
                groupId, name.trim(),
              )
              setName("")
            }, "Family profile created.")
          }}
        >
          <h2>Create profile</h2>

          <label>
            Display name
            <input
              required
              maxLength={100}
              value={name}
              onChange={(event) =>
                setName(event.target.value)
              }
            />
          </label>

          <button
            className="lv-primary"
            disabled={action.busy || !name.trim()}
          >
            Create profile
          </button>
        </form>
      )}

      {groupId && (
        <>
          <h2>Family profiles</h2>

          {profiles.isPending && <p>Loading profiles...</p>}

          {profiles.error && (
            <p role="alert">{explain(profiles.error)}</p>
          )}

          {profiles.data?.items.length === 0 && (
            <p>No family profiles found.</p>
          )}

          <div className="lv-sharing-grid">
            {profiles.data?.items.map((profile) => (
              <article
                className="lv-sharing-record"
                key={profile.id}
              >
                <h3>{profile.display_name}</h3>

                <Status value={profile.profile_type} />

                <p>
                  Consent: {
                    profile.consent_recorded_at
                      ? "Recorded"
                      : "Not recorded"
                  }
                </p>

                <p>
                  Created: {formatDate(profile.created_at)}
                </p>

                <button
                  className="lv-secondary"
                  disabled={action.busy}
                  onClick={() => {
                    setProfileId(profile.id)
                    setRename(profile.display_name)
                    setLinkedUser("")
                    setGrantee("")
                  }}
                >
                  Manage profile
                </button>
              </article>
            ))}
          </div>

          <Pagination
            offset={offset}
            limit={limit}
            count={profiles.data?.items.length ?? 0}
            disabled={profiles.isFetching || action.busy}
            onChange={(value) => {
              setProfileId("")
              setOffset(value)
            }}
          />
        </>
      )}

      {activeProfile && (
        <div className="lv-sharing-record">
          <h2>{activeProfile.display_name}</h2>

          <p>
            Profile type: {activeProfile.profile_type}
          </p>

          {activeProfile.is_controller && (
            <form
              className="lv-sharing-form"
              onSubmit={(event) => {
                event.preventDefault()

                void action.run(
                  () => familyApi.renameProfile(
                    groupId,
                    profileId,
                    rename.trim(),
                  ),
                  "Profile updated.",
                )
              }}
            >
              <label>
                Display name
                <input
                  required
                  maxLength={100}
                  value={rename}
                  onChange={(event) =>
                    setRename(event.target.value)
                  }
                />
              </label>

              <button
                className="lv-secondary"
                disabled={action.busy || !rename.trim()}
              >
                Save name
              </button>
            </form>
          )}

          {activeProfile.is_controller &&
            !activeProfile.linked_user_id && (
              <form
                className="lv-sharing-form"
                onSubmit={(event) => {
                  event.preventDefault()

                  void action.run(
                    () => familyApi.linkProfile(
                      groupId,
                      profileId,
                      linkedUser,
                    ),
                    "Account linked.",
                  )
                }}
              >
                <label>
                  Link family member
                  <select
                    required
                    value={linkedUser}
                    onChange={(event) =>
                      setLinkedUser(event.target.value)
                    }
                  >
                    <option value="">
                      Select member
                    </option>

                    {members.data?.items.map((member) => (
                      <option
                        key={member.id}
                        value={member.user_id}
                      >
                        {member.is_current_user
                          ? "You"
                          : member.user_id}
                      </option>
                    ))}
                  </select>
                </label>

                <button
                  className="lv-secondary"
                  disabled={action.busy || !linkedUser}
                >
                  Link account
                </button>
              </form>
            )}

          {activeProfile.linked_user_id &&
            members.data?.items.some(
              (member) =>
                member.is_current_user &&
                member.user_id === activeProfile.linked_user_id,
            ) && (
              <div className="lv-sharing-record">
                <h3>Your consent</h3>

                <p>
                  You can grant or withdraw consent for
                  your linked profile.
                </p>

                <div className="lv-sharing-actions">
                  <button
                    className="lv-primary"
                    disabled={
                      action.busy ||
                      Boolean(activeProfile.consent_recorded_at)
                    }
                    onClick={() =>
                      void action.run(
                        () => familyApi.consent(
                          groupId, profileId, true,
                        ),
                        "Consent recorded.",
                      )
                    }
                  >
                    Grant consent
                  </button>

                  <button
                    className="lv-secondary"
                    disabled={
                      action.busy ||
                      !activeProfile.consent_recorded_at
                    }
                    onClick={() => {
                      if (!window.confirm(
                        "Withdraw consent and revoke associated permissions?",
                      )) return

                      void action.run(
                        () => familyApi.consent(
                          groupId, profileId, false,
                        ),
                        "Consent withdrawn.",
                      )
                    }}
                  >
                    Withdraw consent
                  </button>
                </div>
              </div>
            )}

          {activeProfile.is_controller && (
            <form
              className="lv-sharing-form"
              onSubmit={(event) => {
                event.preventDefault()

                void action.run(
                  () => familyApi.grantPermission(
                    groupId,
                    profileId,
                    {
                      grantee_user_id: grantee,
                      scope,
                      expires_hours: Number(expiry),
                    },
                  ),
                  "Permission granted.",
                )
              }}
            >
              <h3>Grant profile permission</h3>

              <label>
                Family member
                <select
                  required
                  value={grantee}
                  onChange={(event) =>
                    setGrantee(event.target.value)
                  }
                >
                  <option value="">Select member</option>

                  {members.data?.items
                    .filter((member) => !member.is_current_user)
                    .map((member) => (
                      <option
                        key={member.id}
                        value={member.user_id}
                      >
                        {member.user_id}
                      </option>
                    ))}
                </select>
              </label>

              <label>
                Permission
                <select
                  value={scope}
                  onChange={(event) =>
                    setScope(event.target.value as ProfileScope)
                  }
                >
                  <option value="view_profile">
                    View profile
                  </option>

                  <option value="manage_profile">
                    Manage profile
                  </option>
                </select>
              </label>

              <label>
                Validity in hours
                <input
                  type="number"
                  min={1}
                  max={8760}
                  step={1}
                  required
                  value={expiry}
                  onChange={(event) =>
                    setExpiry(event.target.value)
                  }
                />
              </label>

              <button
                className="lv-primary"
                disabled={action.busy || !grantee}
              >
                Grant permission
              </button>
            </form>
          )}

          <h3>Existing permissions</h3>

          {permissions.isPending && (
            <p>Loading permissions...</p>
          )}

          {permissions.error && (
            <p role="alert">
              {explain(permissions.error)}
            </p>
          )}

          {permissions.data?.items.length === 0 && (
            <p>No permissions found.</p>
          )}

          {permissions.data?.items.map((permission) => (
            <article
              className="lv-sharing-record"
              key={permission.id}
            >
              <strong>{permission.grantee_user_id}</strong>

              <Status value={permission.status} />

              <p>Scope: {permission.scope}</p>

              <p>
                Expires: {formatDate(permission.expires_at)}
              </p>

              {activeProfile.is_controller &&
                permission.status === "active" && (
                  <button
                    className="lv-secondary"
                    disabled={action.busy}
                    onClick={() => {
                      if (!window.confirm(
                        "Revoke this permission?",
                      )) return

                      void action.run(
                        () => familyApi.revokePermission(
                          groupId,
                          profileId,
                          permission.id,
                        ),
                        "Permission revoked.",
                      )
                    }}
                  >
                    Revoke permission
                  </button>
                )}
            </article>
          ))}

          {activeProfile.is_controller && (
            <button
              className="lv-secondary"
              disabled={action.busy}
              onClick={() => {
                if (!window.confirm(
                  "Archive this family profile?",
                )) return

                void action.run(async () => {
                  await familyApi.archiveProfile(
                    groupId, profileId,
                  )
                  setProfileId("")
                }, "Profile archived.")
              }}
            >
              Archive profile
            </button>
          )}
        </div>
      )}
    </Workspace>
  )
}
