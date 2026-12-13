import { Link } from "react-router"

export function SourceReminderLink({ type, id }: { type: string; id: string }) {
  const query = new URLSearchParams(
    type === "asset"
      ? { asset: id }
      : type === "document"
        ? { document: id }
        : { kind: type, record: id },
  )
  return (
    <Link className="lv-secondary" to={"/app/reminders/new?" + query}>
      Create linked reminder
    </Link>
  )
}
