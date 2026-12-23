import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  Title,
  Register,
  EvidenceTable,
  Query,
  matches,
  useData,
  Pager,
  stateOf,
} from "../components/ui";
export default function EvidenceListPage() {
  const { data, waiting } = useData("/evidence", "/cases");
  const [q, setQ] = useState(""),
    [params, setParams] = useSearchParams();
  if (waiting) return waiting;
  const [items, cases] = data;
  const status = params.get("status") || "",
    id = params.get("case") || "";
  function change(e) {
    const { name, value } = e.target;
    if (value) params.set(name, value);
    else params.delete(name);
    setParams(params, { replace: true });
  }
  const files = items.filter(
    (f) =>
      (!id || f.case_id === id) &&
      (!status || stateOf(f) === status) &&
      matches(
        q,
        f.original_filename,
        f.evidence_code,
        f.case_number,
        f.current_custodian_name,
        f.sha256_hash,
        f.sha512_hash,
        f.description,
      ),
  );
  return (
    <div className="stack">
      <Title
        title="Evidence vault"
        desc="Find files, review custody and verify stored copies."
      >
        <Register />
      </Title>
      <section className="panel">
        <div className="filter-bar">
          <Query
            value={q}
            set={setQ}
            placeholder="Search by file, ID, custodian or hash"
          />
          <select
            aria-label="Case filter"
            name="case"
            value={id}
            onChange={change}
          >
            <option value="">All cases</option>
            {cases.map((c) => (
              <option key={c.id} value={c.id}>
                {c.case_number}
              </option>
            ))}
          </select>
          <select
            aria-label="Integrity filter"
            name="status"
            value={status}
            onChange={change}
          >
            <option value="">All results</option>
            <option value="verified">Verified</option>
            <option value="pending">Pending</option>
            <option value="failed">Failed</option>
          </select>
        </div>
        <Pager items={files} key={q + id + status}>
          {(rows) => <EvidenceTable items={rows} />}
        </Pager>
      </section>
    </div>
  );
}
