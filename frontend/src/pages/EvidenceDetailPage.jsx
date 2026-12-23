import { useState } from "react";
import {
  Link,
  useLocation,
  useOutletContext,
  useParams,
} from "react-router-dom";
import {
  ArrowRight,
  ArrowRightLeft,
  ClipboardList,
  Download,
  FileSearch,
  Fingerprint,
  History,
  LockKeyhole,
  ScanLine,
  ShieldCheck,
  HardDrive,
  Plus,
} from "lucide-react";
import { apiRequest, downloadBlob } from "../api/client";
import { useAuth } from "../context/AuthContext";
import {
  canWrite,
  Title,
  Submit,
  Notice,
  useData,
  size,
  human,
  date,
  person,
  Copy,
  Modal,
  formObject,
  Export,
  Badge,
  FileIcon,
} from "../components/ui";

function RecordEvent({ item, users, close, done }) {
  const { hasRole } = useAuth();
  const manage = hasRole(...canWrite),
    examine = hasRole("ADMIN", "INVESTIGATOR", "ANALYST");
  const options = [
    ...(manage ? ["TRANSFERRED"] : []),
    "ACCESSED",
    ...(examine ? ["EXAMINED"] : []),
    ...(manage ? ["STORED", "RELEASED"] : []),
  ];
  const [kind, setKind] = useState(options[0]),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const labels = {
    TRANSFERRED: "Transfer custody",
    ACCESSED: "Record access",
    EXAMINED: "Log examination",
    STORED: "Record storage",
    RELEASED: "Release evidence",
  };
  async function save(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const body = formObject(e.currentTarget);
    const action =
      kind === "EXAMINED"
        ? "examine"
        : kind === "TRANSFERRED"
          ? "transfer"
          : "access";
    if (action === "access") body.event_type = kind;
    try {
      await apiRequest(`/evidence/${item.id}/${action}`, {
        method: "POST",
        body,
      });
      done("Custody event recorded.");
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }
  return (
    <Modal title="Record custody event" onClose={() => !busy && close()}>
      <form onSubmit={save} className="stack">
        <label>
          Event type
          <select
            value={kind}
            onChange={(e) => {
              setKind(e.target.value);
              setError("");
            }}
          >
            {options.map((k) => (
              <option key={k} value={k}>
                {labels[k]}
              </option>
            ))}
          </select>
        </label>
        {(kind === "TRANSFERRED" || kind === "RELEASED") && (
          <label>
            {kind === "TRANSFERRED" ? "New custodian" : "Release to"}
            <select name="to_user_id" required={kind === "TRANSFERRED"}>
              <option value="">
                {kind === "TRANSFERRED"
                  ? "Select a recipient"
                  : "No internal custodian"}
              </option>
              {users
                .filter(
                  (u) => u.is_active && u.id !== item.current_custodian_id,
                )
                .map((u) => (
                  <option key={u.id} value={u.id}>
                    {person(u.full_name)} · {human(u.role)}
                  </option>
                ))}
            </select>
          </label>
        )}
        {kind === "EXAMINED" ? (
          <>
            <div className="form-grid">
              <label>
                Tool name
                <input
                  name="tool_name"
                  minLength={2}
                  required
                  maxLength={150}
                />
              </label>
              <label>
                Version (optional)
                <input name="tool_version" maxLength={48} />
              </label>
            </div>
            <label>
              Findings
              <textarea
                name="findings"
                minLength={5}
                required
                maxLength={5000}
                placeholder="Summarize observations from the working copy"
              />
            </label>
            <label>
              Working copy SHA-256 (optional)
              <input
                name="working_copy_hash_sha256"
                pattern="[a-fA-F0-9]{64}"
                placeholder="64 hexadecimal characters"
              />
            </label>
          </>
        ) : (
          <>
            <label>
              Reason
              <input
                name="reason"
                required
                minLength={3}
                maxLength={300}
                placeholder="Why is this action necessary?"
              />
            </label>
            <label>
              Notes (optional)
              <textarea name="notes" maxLength={2000} />
            </label>
          </>
        )}
        <small>Events are appended to the timeline and cannot be edited.</small>
        <Notice error>{error}</Notice>
        <Submit busy={busy}>Save event</Submit>
      </form>
    </Modal>
  );
}

function Verify({ item, close, done }) {
  const [copy, setCopy] = useState(false),
    [file, setFile] = useState(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [result, setResult] = useState(null);
  async function run(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const body = new FormData();
    if (copy) body.set("file", file);
    try {
      const r = await apiRequest(
        `/evidence/${item.id}/verify${copy ? "-copy" : ""}`,
        { method: "POST", ...(copy ? { body, isFormData: true } : {}) },
      );
      setResult(r);
      done();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal wide title="Verify integrity" onClose={() => !busy && close()}>
      <form className="stack" onSubmit={run}>
        <div className="inline-row break-any">
          <FileIcon name={item.original_filename} />
          <div>
            <strong>{item.original_filename}</strong>
            <small>
              {item.evidence_code} · {size(item.file_size_bytes)}
            </small>
          </div>
        </div>
        <div className="tabs">
          {["Stored evidence", "Compare a copy"].map((t, i) => (
            <button
              key={t}
              type="button"
              className={copy === !!i ? "selected" : ""}
              disabled={busy}
              onClick={() => {
                setCopy(!!i);
                setResult(null);
                setError("");
                setFile(null);
              }}
            >
              {t}
            </button>
          ))}
        </div>
        {copy ? (
          <>
            <p>
              Compare a file against both acquisition hashes. This check leaves
              the stored file and its verification status unchanged.
            </p>
            <label>
              Candidate file
              <input
                type="file"
                required
                onChange={(e) => {
                  setFile(e.target.files[0]);
                  setResult(null);
                  setError("");
                }}
              />
            </label>
          </>
        ) : (
          <p>
            Authenticate the AES-GCM tag, then recompute SHA-256 and SHA-512 in
            memory. This check adds an event to the timeline.
          </p>
        )}
        <Notice error>{error}</Notice>
        {result && (
          <>
            <Notice error={!result.match}>
              <strong>
                {result.match
                  ? "Hashes match"
                  : result.status === "MISMATCH"
                    ? "Hash mismatch"
                    : "Authentication failed"}
              </strong>
              <div>
                {copy
                  ? result.match
                    ? "This copy matches the registered bytes."
                    : "The candidate differs from the original. Keep it separate for review."
                  : result.message}
              </div>
            </Notice>
            {[256, 512].map((bits) => (
              <details key={bits} open={bits === 256}>
                <summary>SHA-{bits} comparison</summary>
                <small className="mt-3">Registered</small>
                <Copy value={result["expected_sha" + bits]} />
                <small className="mt-3">Computed</small>
                <Copy value={result["computed_sha" + bits]} />
              </details>
            ))}
            <small>Checked {date(result.verified_at, true)}</small>
          </>
        )}
        {result ? (
          <button className="btn" type="button" onClick={close}>
            Done
          </button>
        ) : (
          <Submit busy={busy}>
            {busy ? "Checking…" : copy ? "Compare hashes" : "Run verification"}
          </Submit>
        )}
      </form>
    </Modal>
  );
}

function Timeline({ events }) {
  return (
    <ol className="steps timeline">
      {events.map((e) => {
        const Icon =
          {
            TRANSFERRED: ArrowRightLeft,
            VERIFIED: ScanLine,
            EXAMINED: FileSearch,
            ACCESSED: ClipboardList,
            STORED: HardDrive,
          }[e.event_type] || History;
        const failed =
          /MISMATCH|GCM_AUTH_FAILED/.test(e.notes || "") &&
          e.event_type === "VERIFIED";
        return (
          <li key={e.id}>
            <span
              className={
                "tile " +
                (failed ? "red" : e.event_type === "ACQUIRED" ? "blue" : "mint")
              }
            >
              <Icon />
            </span>
            <div className="w-full min-w-0 break-any">
              <div className="row-between flex-wrap">
                <strong>
                  #{e.sequence_number} ·{" "}
                  {e.event_type === "VERIFIED"
                    ? "Integrity check"
                    : human(e.event_type)}
                </strong>
                <small>{date(e.occurred_at, true)}</small>
              </div>
              <p>
                {person(e.actor_name)} · {human(e.actor_role)}
              </p>
              {e.from_user_name && (
                <div className="inline-row mt-2">
                  {person(e.from_user_name)}
                  <ArrowRight size={14} />
                  {person(e.to_user_name)}
                </div>
              )}
              {e.event_type === "RELEASED" && (
                <div>Released to {person(e.to_user_name)}</div>
              )}
              <div className="mt-2">{e.reason}</div>
              {e.notes && <p className="mt-1 whitespace-pre-wrap">{e.notes}</p>}
              {e.evidence_hash_sha256?.length === 64 && (
                <details className="mt-2">
                  <summary>SHA-256 snapshot</summary>
                  <Copy value={e.evidence_hash_sha256} />
                </details>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

export default function EvidenceDetailPage() {
  const { evidenceId } = useParams(),
    { hasRole } = useAuth(),
    { state } = useLocation(),
    layout = useOutletContext();
  const { data, waiting, refresh } = useData(
    "/evidence/" + evidenceId,
    "/users/directory",
  );
  const [modal, setModal] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(
    state?.created
      ? "Evidence registered. Verify the stored copy to establish its integrity."
      : "",
  );
  if (waiting) return waiting;
  const [item, users] = data;
  const restricted = hasRole("AUDITOR");
  function reload() {
    refresh();
    layout.refresh();
    setError("");
    setMessage("");
  }
  function done(msg) {
    reload();
    setModal("");
    setMessage(msg);
  }
  async function workingCopy() {
    setBusy(true);
    setError("");
    try {
      await downloadBlob(
        "/evidence/" + evidenceId + "/download",
        "copy_" + item.original_filename,
      );
      done("Working copy downloaded. Access recorded.");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="stack">
      <Title
        title={item.original_filename}
        desc={
          item.evidence_code +
          " · " +
          size(item.file_size_bytes) +
          " · " +
          item.mime_type
        }
        back={["/evidence", "Evidence vault"]}
      >
        <Export type="evidence" id={item.id} />
        <button className="btn primary" onClick={() => setModal("verify")}>
          <ShieldCheck />
          Verify integrity
        </button>
      </Title>
      <Notice error={!!error}>{error || message}</Notice>
      <div className="columns detail">
        <div className="stack">
          <section className="panel pad stack">
            <div className="row-between">
              <h2>Acquisition record</h2>
              <Badge value={item.last_verification_status} />
            </div>
            <p className="break-any">{item.description}</p>
            <div className="fields">
              <div>
                <small>Case</small>
                <Link className="link" to={"/cases/" + item.case_id}>
                  {item.case_number}
                </Link>
              </div>
              <div>
                <small>Current custodian</small>
                {person(item.current_custodian_name)}
              </div>
              {Object.entries({
                "Source device": item.source_device,
                Location: item.acquisition_location,
                Method: item.acquisition_method,
                "Acquired by": person(item.acquired_by_name),
                "Acquired at": date(item.acquired_at, true),
                "Last stored check": date(item.last_verified_at, true),
              }).map(([k, v]) => (
                <div key={k}>
                  <small>{k}</small>
                  {v}
                </div>
              ))}
            </div>
            {!restricted && (
              <button
                className="btn justify-self-start"
                disabled={busy}
                onClick={workingCopy}
              >
                <Download />
                Download working copy
              </button>
            )}
          </section>
          <section className="panel pad stack">
            <h2 className="inline-row">
              <Fingerprint size={20} />
              Acquisition hashes
            </h2>
            <div>
              <h3>SHA-256</h3>
              <Copy value={item.sha256_hash} />
            </div>
            <div>
              <h3>SHA-512</h3>
              <Copy value={item.sha512_hash} />
            </div>
            <small className="inline-row">
              <LockKeyhole size={14} />
              {item.encryption_algorithm} encrypted storage
            </small>
          </section>
          {!!item.examination_notes.length && (
            <section className="panel pad stack">
              <h2>Examination notes</h2>
              {item.examination_notes.map((note) => (
                <div className="break-any" key={note.id}>
                  <strong>
                    {note.tool_name} {note.tool_version}
                  </strong>
                  <small>
                    {person(note.analyst_name)} · {date(note.examined_at, true)}
                  </small>
                  <p className="mt-2 whitespace-pre-wrap">{note.findings}</p>
                  {note.working_copy_hash_sha256 && (
                    <details className="mt-2">
                      <summary>Working copy SHA-256</summary>
                      <Copy value={note.working_copy_hash_sha256} />
                    </details>
                  )}
                </div>
              ))}
            </section>
          )}
        </div>
        <section className="panel pad stack">
          <div className="row-between flex-wrap">
            <h2>Custody timeline</h2>
            {!restricted && (
              <button className="btn" onClick={() => setModal("event")}>
                <Plus />
                Record event
              </button>
            )}
          </div>
          <Timeline events={item.custody_events} />
        </section>
      </div>
      {modal === "event" && (
        <RecordEvent
          item={item}
          users={users}
          done={done}
          close={() => setModal("")}
        />
      )}
      {modal === "verify" && (
        <Verify item={item} done={reload} close={() => setModal("")} />
      )}
    </div>
  );
}
