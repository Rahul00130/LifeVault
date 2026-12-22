import {
  UsersRound,
  ContactRound,
  FolderOpen,
  Share2,
  Link2,
  ShieldCheck,
  LockKeyhole,
  ArrowRight,
} from "lucide-react"
import { Link } from "react-router"

import "./sharing.css"

const modules = [
  {
    title: "Family Vault",
    description: "Create family groups and manage members.",
    path: "family",
    icon: UsersRound,
  },
  {
    title: "Family Profiles",
    description: "Manage profiles, consent and permissions.",
    path: "profiles",
    icon: ContactRound,
  },
  {
    title: "Shared with Me",
    description: "Access documents shared with your account.",
    path: "incoming",
    icon: FolderOpen,
  },
  {
    title: "Manage Sharing",
    description: "Control who can access your documents.",
    path: "outgoing",
    icon: Share2,
  },
  {
    title: "Secure Links",
    description: "Manage expiring and password-protected links.",
    path: "links",
    icon: Link2,
  },
  {
    title: "Emergency Access",
    description: "Manage trusted contacts and access requests.",
    path: "emergency",
    icon: ShieldCheck,
  },
]

export function SharingDashboard() {
  return (
    <section className="lv-sharing">
      <header className="lv-sharing-hero">
        <span className="lv-sharing-eyebrow">
          PRIVATE WORKSPACE
        </span>

        <h1>Family &amp; Sharing</h1>

        <p>
          Your documents. Your family. Your control.
        </p>

        <div className="lv-sharing-security">
          <LockKeyhole size={17} />
          Explicit permissions and version-bound access
        </div>
      </header>

      <div className="lv-sharing-grid">
        {modules.map(({ title, description, path, icon: Icon }) => (
          <Link
            key={path}
            to={`/app/sharing/${path}`}
            className="lv-sharing-card"
          >
            <div className="lv-sharing-icon">
              <Icon size={25} />
            </div>

            <h2>{title}</h2>
            <p>{description}</p>

            <span className="lv-sharing-card-action">
              Open workspace
              <ArrowRight size={16} />
            </span>
          </Link>
        ))}
      </div>

      <aside className="lv-sharing-panel">
        <ShieldCheck size={24} />

        <div>
          <h2>Privacy by design</h2>
          <p>
            Family membership does not automatically grant
            access to private documents. You decide which
            document versions can be viewed or downloaded.
          </p>
        </div>
      </aside>
    </section>
  )
}
