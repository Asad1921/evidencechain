import { useParams } from "react-router-dom";
import { useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import {
  Modal,
  formObject,
  canWrite,
  Title,
  Submit,
  Register,
  Export,
  EvidenceTable,
  Pager,
  human,
  useData,
  Badge,
  Notice,
  date,
  person,
} from "../components/ui";
import { statuses } from "./CasesPage";

export default function CaseDetailPage() {
  const { caseId } = useParams(),
    { hasRole } = useAuth();
  const { data, waiting, refresh } = useData(
    "/cases/" + caseId,
    "/evidence?case_id=" + caseId,
    "/users/directory",
  );
  const [editing, setEditing] = useState(false),
    [notice, setNotice] = useState("");
  const [status, setStatus] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  if (waiting) return waiting;
  const [c, items, users] = data;
  const closed = ["CLOSED", "ARCHIVED"].includes(c.status);
  const managers = users.filter(
    (u) => u.is_active && canWrite.includes(u.role),
  );
  async function save(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await apiRequest("/cases/" + caseId + (editing ? "" : "/status"), {
        method: "PATCH",
        body: editing ? formObject(e.currentTarget) : { status },
      });
      setNotice(editing ? "Case details updated." : "Case status updated.");
      setEditing(false);
      refresh();
      setStatus("");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="stack">
      <Title title={c.title} desc={c.case_number} back={["/cases", "Cases"]}>
        <Export type="case" id={caseId} />
        {!closed && <Register caseId={caseId} />}
      </Title>
      <section className="panel pad stack">
        <div className="row-between flex-wrap">
          <div className="inline-row">
            <h2>Case details</h2>
            <Badge value={c.status} />
          </div>
          {hasRole(...canWrite) && (
            <form className="inline-row flex-wrap" onSubmit={save}>
              <button
                type="button"
                className="btn"
                onClick={() => {
                  setEditing(true);
                  setError("");
                }}
              >
                Edit case
              </button>
              <select
                aria-label="Update case status"
                value={status || c.status}
                onChange={(e) => setStatus(e.target.value)}
              >
                {statuses.map((s) => (
                  <option value={s} key={s}>
                    {human(s)}
                  </option>
                ))}
              </select>
              {status && status !== c.status && (
                <Submit busy={busy}>Save status</Submit>
              )}
            </form>
          )}
        </div>
        <Notice error>{!editing && error}</Notice>
        <Notice>{notice}</Notice>
        {(closed || ["CLOSED", "ARCHIVED"].includes(status)) && (
          <small>
            Closed and archived cases retain all evidence and history. Set the
            status to Open or In progress to register new evidence.
          </small>
        )}
        <div className="fields">
          <div>
            <small>Lead investigator</small>
            {person(
              users.find((u) => u.id === c.lead_investigator_id)?.full_name,
            )}
          </div>
          <div>
            <small>Created</small>
            {date(c.created_at, true)}
          </div>
          {c.description && (
            <div className="full">
              <small>Description</small>
              {c.description}
            </div>
          )}
        </div>
      </section>
      {editing && (
        <Modal
          title="Edit case"
          onClose={() => {
            if (!busy) {
              setEditing(false);
              setError("");
            }
          }}
        >
          <form className="stack" onSubmit={save}>
            <p>
              Case number {c.case_number} is permanent. Changes are recorded in
              the audit trail.
            </p>
            <label>
              Case title
              <input
                required
                name="title"
                minLength={3}
                maxLength={200}
                defaultValue={c.title}
              />
            </label>
            <label>
              Lead investigator
              <select
                required
                name="lead_investigator_id"
                defaultValue={
                  managers.some((u) => u.id === c.lead_investigator_id)
                    ? c.lead_investigator_id
                    : ""
                }
              >
                <option value="">Select a lead</option>
                {managers.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name} · {human(u.role)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Description (optional)
              <textarea
                name="description"
                maxLength={4000}
                defaultValue={c.description || ""}
              />
            </label>
            <Notice error>{error}</Notice>
            <Submit busy={busy}>Save changes</Submit>
          </form>
        </Modal>
      )}
      <section className="panel">
        <div className="panel-heading">
          <h2>Registered evidence ({items.length})</h2>
        </div>
        <Pager items={items}>{(rows) => <EvidenceTable items={rows} />}</Pager>
      </section>
    </div>
  );
}
