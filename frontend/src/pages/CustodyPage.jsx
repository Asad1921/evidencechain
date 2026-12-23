import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  Title,
  Query,
  Table,
  matches,
  useData,
  Pager,
  human,
  date,
  FileIcon,
  person,
} from "../components/ui";

export default function CustodyPage() {
  const { data, waiting } = useData("/dashboard/custody");
  const [q, setQ] = useState(""),
    [params, setParams] = useSearchParams();
  if (waiting) return waiting;
  const [events] = data,
    kind = params.get("event") || "";
  const list = events.filter(
    (e) =>
      (!kind || e.event_type === kind) &&
      matches(q, e.filename, e.actor_name, e.reason, e.evidence_code),
  );
  return (
    <div className="stack">
      <Title
        title="Chain of custody"
        desc="Latest events across cases. Open a file for its full chronological timeline."
      />
      <section className="panel">
        <div className="filter-bar">
          <Query
            value={q}
            set={setQ}
            placeholder="Search files, people or reasons"
          />
          <select
            aria-label="Event type"
            value={kind}
            onChange={(e) =>
              setParams(e.target.value ? { event: e.target.value } : {})
            }
          >
            <option value="">All events</option>
            {[
              "ACQUIRED",
              "TRANSFERRED",
              "ACCESSED",
              "EXAMINED",
              "STORED",
              "RELEASED",
              "VERIFIED",
            ].map((k) => (
              <option value={k} key={k}>
                {k === "VERIFIED" ? "Integrity check" : human(k)}
              </option>
            ))}
          </select>
        </div>
        <Pager items={list} key={q + kind}>
          {(rows) => (
            <Table
              headers={[
                "Evidence file",
                "Event",
                "Recorded by",
                "Reason",
                "Date and time",
              ]}
            >
              {rows.map((e) => (
                <tr key={e.id}>
                  <td>
                    <Link
                      className="file-link"
                      to={"/evidence/" + e.evidence_id}
                    >
                      <FileIcon name={e.filename} />
                      <div>
                        <strong>{e.filename}</strong>
                        <small>
                          {e.evidence_code} · #{e.sequence_number}
                        </small>
                      </div>
                    </Link>
                  </td>
                  <td>
                    <span className="badge blue">
                      {e.event_type === "VERIFIED"
                        ? "Integrity check"
                        : human(e.event_type)}
                    </span>
                  </td>
                  <td>
                    {person(e.actor_name)}
                    <small>{human(e.actor_role)}</small>
                  </td>
                  <td className="whitespace-normal min-w-40 break-any">
                    {e.reason}
                  </td>
                  <td>{date(e.occurred_at, true)}</td>
                </tr>
              ))}
            </Table>
          )}
        </Pager>
      </section>
    </div>
  );
}
