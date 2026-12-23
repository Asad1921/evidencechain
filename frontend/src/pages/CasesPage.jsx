import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ChevronRight, Folder, FolderPlus } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../api/client";
import {
  canWrite,
  Title,
  Modal,
  Submit,
  formObject,
  Badge,
  Notice,
  Table,
  Query,
  human,
  matches,
  useData,
  Pager,
  person,
  date,
} from "../components/ui";
export const statuses = ["OPEN", "IN_PROGRESS", "CLOSED", "ARCHIVED"];

export default function CasesPage() {
  const { hasRole } = useAuth(),
    navigate = useNavigate(),
    [params, setParams] = useSearchParams();
  const { data, waiting } = useData("/cases", "/users/directory");
  const [q, setQ] = useState(""),
    [status, setStatus] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  if (waiting) return waiting;
  const [cases, users] = data,
    allowed = hasRole(...canWrite);
  const filtered = cases.filter(
    (c) =>
      (!status || status === c.status) &&
      matches(q, c.case_number, c.title, c.description),
  );
  async function create(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const c = await apiRequest("/cases", {
        method: "POST",
        body: formObject(e.currentTarget),
      });
      navigate("/cases/" + c.id, { replace: true });
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="stack">
      <Title
        title="Cases"
        desc="Organize investigations and their associated evidence."
      >
        {allowed && (
          <button className="btn primary" onClick={() => setParams({ new: 1 })}>
            <FolderPlus />
            New case
          </button>
        )}
      </Title>
      <section className="panel">
        <div className="filter-bar">
          <Query
            value={q}
            set={setQ}
            placeholder="Search case number or title"
          />
          <select
            aria-label="Case status"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            <option value="">All statuses</option>
            {statuses.map((s) => (
              <option key={s} value={s}>
                {human(s)}
              </option>
            ))}
          </select>
        </div>
        <Pager key={q + status} items={filtered}>
          {(list) => (
            <Table
              headers={["Case", "Lead", "Evidence", "Created", "Status", ""]}
            >
              {list.map((c) => (
                <tr key={c.id}>
                  <td>
                    <Link className="file-link" to={"/cases/" + c.id}>
                      <span className="tile amber">
                        <Folder />
                      </span>
                      <div>
                        <strong>{c.title}</strong>
                        <small>{c.case_number}</small>
                      </div>
                    </Link>
                  </td>
                  <td>
                    {person(
                      users.find((u) => u.id === c.lead_investigator_id)
                        ?.full_name,
                    )}
                  </td>
                  <td>{c.evidence_count}</td>
                  <td>{date(c.created_at)}</td>
                  <td>
                    <Badge value={c.status} />
                  </td>
                  <td>
                    <Link
                      className="ico"
                      aria-label={"Open " + c.case_number}
                      to={"/cases/" + c.id}
                    >
                      <ChevronRight />
                    </Link>
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </Pager>
      </section>
      {params.get("new") && allowed && (
        <Modal
          title="New case"
          onClose={() => !busy && setParams({}, { replace: true })}
        >
          <form className="stack" onSubmit={create}>
            <label>
              Case number
              <input
                name="case_number"
                placeholder="CASE-2026-010"
                required
                minLength={3}
                maxLength={64}
                pattern="[a-zA-Z0-9_\-]+"
                title="Use letters, numbers, hyphens or underscores."
              />
            </label>
            <label>
              Case title
              <input
                name="title"
                placeholder="Brief investigation title"
                required
                minLength={3}
                maxLength={200}
              />
            </label>
            <label>
              Lead investigator
              <select name="lead_investigator_id">
                <option value="">Assign to me</option>
                {users
                  .filter((u) => u.is_active && canWrite.includes(u.role))
                  .map((u) => (
                    <option key={u.id} value={u.id}>
                      {person(u.full_name)} · {human(u.role)}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              Description (optional)
              <textarea
                name="description"
                maxLength={4000}
                placeholder="Describe the scope of this case"
              />
            </label>
            <Notice error>{error}</Notice>
            <Submit busy={busy}>Create case</Submit>
          </form>
        </Modal>
      )}
    </div>
  );
}
