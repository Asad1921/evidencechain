import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { ArrowRight, ChevronRight, Download, ShieldCheck } from "lucide-react";
import { apiRequest } from "../api/client";
import {
  Title,
  Query,
  Table,
  Badge,
  Notice,
  Modal,
  Copy,
  human,
  date,
  useData,
  matches,
  Pager,
} from "../components/ui";

export default function AuditTrailPage() {
  const { data, waiting, refresh } = useData("/audit/verify");
  const layout = useOutletContext();
  const [q, setQ] = useState(""),
    [record, setRecord] = useState(null),
    [message, setMessage] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  if (waiting) return waiting;
  const [chain] = data;
  const rows = [...chain.blocks]
    .reverse()
    .filter((b) =>
      matches(
        q,
        b.sequence_index,
        human(b.action),
        b.action,
        b.actor_username,
        b.entry_hash,
      ),
    );
  async function open(b) {
    setError("");
    try {
      const entry = await apiRequest("/audit/entries/" + b.id);
      setRecord({ ...entry, ...b });
    } catch (e) {
      setError(e.message);
    }
  }
  async function verify() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const c = await apiRequest("/audit/verify");
      refresh();
      layout.refresh();
      setMessage(
        "Checked " +
          c.total_entries +
          " entries at " +
          new Date().toLocaleTimeString() +
          ".",
      );
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  async function download() {
    setError("");
    try {
      const snapshot = await apiRequest("/audit/verify");
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(snapshot, null, 2)], {
          type: "application/json",
        }),
      );
      const a = document.createElement("a");
      a.href = url;
      a.download =
        "audit-chain-" + new Date().toISOString().slice(0, 10) + ".json";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) {
      setError(e.message);
    }
  }
  return (
    <div className="stack">
      <Title
        title="Audit trail"
        desc="Check the order, hash links and HMACs of recorded actions."
      >
        <button className="btn" onClick={download}>
          <Download />
          Audit report
        </button>
        <button className="btn primary" onClick={verify} disabled={busy}>
          <ShieldCheck />
          {busy ? "Verifying…" : "Verify chain"}
        </button>
      </Title>
      <Notice error>{error}</Notice>
      <section className="panel pad stack">
        <div className="row-between flex-wrap">
          <h2>
            {chain.verified_count} of {chain.total_entries} entries verified
          </h2>
          <Badge value={chain.status} />
        </div>
        {!chain.valid && (
          <Notice error>
            First broken link at #{chain.first_broken_index}.{" "}
            {chain.failure_reason}. Later entries remain untrusted.
          </Notice>
        )}
        {message && <small role="status">{message}</small>}
        <div className="audit-chain">
          {chain.blocks.slice(-4).map((b, i) => (
            <div className="inline-row" key={b.id}>
              {!!i && <ArrowRight size={16} />}
              <button
                onClick={() => open(b)}
                className={"chain-link " + (b.valid ? "mint" : "red")}
              >
                <strong>#{b.sequence_index}</strong>
                <code>{b.entry_hash.slice(0, 7)}…</code>
              </button>
            </div>
          ))}
        </div>
        <small>
          Most recent links, oldest to newest. Select a link to inspect its
          contents.
        </small>
      </section>
      <section className="panel">
        <div className="filter-bar">
          <Query
            value={q}
            set={setQ}
            placeholder="Search entry, action, user or hash"
          />
          <small>Newest first</small>
        </div>
        <Pager items={rows} key={q}>
          {(list) => (
            <Table
              headers={[
                "Entry",
                "Action",
                "User",
                "Date and time",
                "Entry hash",
                "Trust",
                "",
              ]}
            >
              {list.map((b) => (
                <tr key={b.id}>
                  <td>#{b.sequence_index}</td>
                  <td>
                    <button className="link" onClick={() => open(b)}>
                      {human(b.action)}
                    </button>
                  </td>
                  <td>{b.actor_username || "System"}</td>
                  <td>{date(b.timestamp, true)}</td>
                  <td>
                    <code>{b.entry_hash.slice(0, 12)}…</code>
                  </td>
                  <td>
                    <Badge
                      value={
                        b.valid ? "VALID" : b.reason ? "BROKEN" : "UNTRUSTED"
                      }
                    />
                  </td>
                  <td>
                    <button
                      className="ico"
                      aria-label={"Inspect entry " + b.sequence_index}
                      onClick={() => open(b)}
                    >
                      <ChevronRight />
                    </button>
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </Pager>
      </section>
      {record && (
        <Modal
          title={"Audit entry #" + record.sequence_index}
          onClose={() => setRecord(null)}
          wide
        >
          <div className="stack">
            <div>
              <strong>{human(record.action)}</strong>
              <small>
                {record.actor_username || "System"} ·{" "}
                {date(record.timestamp, true)}
              </small>
            </div>
            {!record.valid && (
              <Notice error>
                {record.reason || "An earlier link is broken."}
              </Notice>
            )}
            <div>
              Previous SHA-256
              <Copy value={record.previous_hash} />
            </div>
            <div>
              Entry SHA-256
              <Copy value={record.entry_hash} />
            </div>
            <div>
              HMAC-SHA256
              <Copy value={record.signature} />
            </div>
            <div>
              Recorded fields
              <pre className="digest whitespace-pre-wrap break-any">
                {record.payload_json}
              </pre>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}
