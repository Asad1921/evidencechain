import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  Archive,
  Check,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clipboard,
  Clock3,
  Download,
  FileCode2,
  FileSpreadsheet,
  FileText,
  HardDrive,
  Image,
  LoaderCircle,
  Plus,
  Search,
  X,
  XCircle,
} from "lucide-react";
import { apiRequest, downloadBlob } from "../api/client";
import { useAuth } from "../context/AuthContext";

export const roles = [
  "ADMIN",
  "INVESTIGATOR",
  "EVIDENCE_CUSTODIAN",
  "ANALYST",
  "AUDITOR",
];
export const canWrite = roles.slice(0, 3);
export const human = (value) =>
  ({
    ADMIN: "Administrator",
    EVIDENCE_CUSTODIAN: "Evidence custodian",
    GCM_AUTH_FAILED: "Authentication failed",
    NO_EVIDENCE: "No evidence",
  })[value] ||
  String(value || "Unknown")
    .toLowerCase()
    .replaceAll("_", " ")
    .replace(/^./, (c) => c.toUpperCase());
export const person = (name) => name?.split(" (")[0] || "Unassigned";
export const asDate = (s) =>
  new Date(/(Z|[+-]\d\d:\d\d)$/.test(s) ? s : s + "Z");
export const date = (s, time = false) =>
  s
    ? asDate(s).toLocaleString("en-GB", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        ...(time
          ? { hour: "2-digit", minute: "2-digit", second: "2-digit" }
          : {}),
      })
    : "—";
export const size = (n) =>
  n >= 1048576
    ? (n / 1048576).toFixed(2) + " MB"
    : n >= 1024
      ? (n / 1024).toFixed(1) + " KB"
      : n + " B";
export const matches = (q, ...fields) =>
  fields.some((v) =>
    String(v || "")
      .toLowerCase()
      .includes(q.trim().toLowerCase()),
  );
export const stateOf = (row) =>
  !row.last_verification_status
    ? "pending"
    : row.last_verification_status === "MATCH"
      ? "verified"
      : "failed";
export const formObject = (form) =>
  Object.fromEntries(
    [...new FormData(form)].map(([k, v]) => [
      k,
      k === "password" ? v : v.trim() || null,
    ]),
  );

export function useData(...paths) {
  const key = JSON.stringify(paths);
  const [state, setState] = useState({ key: null });
  const [rev, setRev] = useState(0);
  useEffect(() => {
    let active = true;
    Promise.all(JSON.parse(key).map((path) => apiRequest(path)))
      .then((data) => {
        if (active) setState({ data, key });
      })
      .catch((e) => {
        if (active) setState({ error: e.message, key });
      });
    return () => {
      active = false;
    };
  }, [key, rev]);
  const refresh = () => setRev((v) => v + 1);
  const { data, error } = state.key === key ? state : {};
  const waiting =
    !data &&
    (error ? (
      <div className="panel pad">
        <Notice error>{error}</Notice>
        <button className="btn mt-4" onClick={refresh}>
          Try again
        </button>
      </div>
    ) : (
      <div role="status" className="empty">
        <LoaderCircle className="animate-spin" />
        Loading records…
      </div>
    ));
  return { data, waiting, refresh };
}
export function Avatar({ name }) {
  const parts = person(name)
    .replace(/^Dr\. /, "")
    .split(" ");
  return (
    <span
      className={
        "avatar " +
        ["mint", "blue", "purple", "amber"][person(name).charCodeAt(0) % 4]
      }
    >
      {parts
        .slice(0, 2)
        .map((p) => p[0])
        .join("")
        .toUpperCase()}
    </span>
  );
}
export function Brand() {
  return (
    <span className="brand">
      <img src="/mark.svg" alt="" />
      EvidenceChain
    </span>
  );
}
export function Title({ title, desc, children, back }) {
  return (
    <div className="page-title">
      <div className="min-w-0">
        {back && (
          <Link className="link mb-2" to={back[0]}>
            <ChevronLeft size={15} />
            {back[1]}
          </Link>
        )}
        <h1>{title}</h1>
        {desc && <p>{desc}</p>}
      </div>
      <div className="actions">{children}</div>
    </div>
  );
}
export function Register({ caseId = "" }) {
  const { hasRole } = useAuth();
  return (
    hasRole(...canWrite) && (
      <Link
        className="btn primary"
        to={"/evidence/register" + (caseId ? "?case=" + caseId : "")}
      >
        <Plus />
        Register evidence
      </Link>
    )
  );
}
export function Notice({ error = false, children }) {
  const Icon = error ? AlertCircle : CheckCircle2;
  return children ? (
    <div
      className={"notice " + (error ? "red" : "mint")}
      role={error ? "alert" : "status"}
    >
      <Icon size={18} />
      <div>{children}</div>
    </div>
  ) : null;
}
export function Badge({ value }) {
  const good = ["MATCH", "VALID", "ACTIVE", "OPEN"].includes(value);
  const bad = [
    "GCM_AUTH_FAILED",
    "MISMATCH",
    "BROKEN",
    "DISABLED",
    "LOCKED",
  ].includes(value);
  const pending = !value || value === "UNVERIFIED";
  const label = pending
    ? "Pending"
    : value === "MATCH"
      ? "Verified"
      : human(value);
  const Icon = good ? CheckCircle2 : bad ? XCircle : pending ? Clock3 : null;
  const color = good
    ? "mint"
    : bad
      ? "red"
      : pending
        ? "amber"
        : value === "IN_PROGRESS"
          ? "blue"
          : "neutral";
  return (
    <span className={"badge " + color}>
      {Icon && <Icon size={13} />}
      {label}
    </span>
  );
}
export function FileIcon({ name }) {
  const ext = name.split(".").pop().toLowerCase();
  const [Icon, color] = {
    png: [Image, "purple"],
    jpg: [Image, "purple"],
    jpeg: [Image, "purple"],
    bin: [HardDrive, "blue"],
    pdf: [FileText, "red"],
    json: [FileCode2, "amber"],
    csv: [FileSpreadsheet, "mint"],
    log: [FileCode2, "blue"],
    xml: [FileCode2, "amber"],
  }[ext] || [FileText, "neutral"];
  return (
    <span className={"tile " + color}>
      <Icon />
    </span>
  );
}
export function Query({ value, set, placeholder = "Search…" }) {
  return (
    <label className="query">
      <Search size={17} />
      <input
        type="search"
        aria-label={placeholder}
        value={value}
        placeholder={placeholder}
        onChange={(e) => set(e.target.value)}
      />
    </label>
  );
}
export function Modal({ title, onClose, children, wide = false }) {
  const ref = useRef();
  useEffect(() => {
    const d = ref.current;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      ref={ref}
      className={wide ? "wide" : ""}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      aria-label={title}
    >
      <div className="modal-body">
        <div className="row-between mb-5">
          <h2>{title}</h2>
          <button
            type="button"
            className="ico"
            aria-label="Close"
            onClick={onClose}
          >
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
export function Copy({ value }) {
  const [status, setStatus] = useState("");
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setStatus("Copied");
    } catch {
      setStatus("Select text to copy");
    }
    setTimeout(() => setStatus(""), 2000);
  }
  return (
    <div className="digest">
      <code>{value || "Unavailable"}</code>
      {value && (
        <button
          type="button"
          title="Copy value"
          aria-label="Copy value"
          onClick={copy}
        >
          {status === "Copied" ? <Check /> : status || <Clipboard />}
        </button>
      )}
    </div>
  );
}
export function Empty({ children }) {
  return (
    <div className="empty">
      <Archive />
      {children}
    </div>
  );
}
export function Pager({ items, children, limit = 4 }) {
  const [page, setPage] = useState(0);
  const last = Math.max(0, Math.ceil(items.length / limit) - 1);
  const start = Math.min(last, page) * limit;
  if (!items.length) return <Empty>No records to display.</Empty>;
  return (
    <>
      {children(items.slice(start, start + limit))}
      <div className="pagination">
        <span>
          {start + 1}–{Math.min(start + limit, items.length)} of {items.length}{" "}
          records
        </span>
        <div className="actions">
          <button
            aria-label="Previous page"
            disabled={!start}
            onClick={() => setPage(start / limit - 1)}
            className="ico"
          >
            <ChevronLeft />
          </button>
          <span>
            {start / limit + 1} / {last + 1}
          </span>
          <button
            aria-label="Next page"
            disabled={page >= last}
            onClick={() => setPage(page + 1)}
            className="ico"
          >
            <ChevronRight />
          </button>
        </div>
      </div>
    </>
  );
}
export function Table({ headers, children }) {
  return (
    <div
      className={
        "table-scroll" +
        (headers[0] === "Evidence file" && headers[1] === "Case ID"
          ? " evidence-table"
          : "")
      }
    >
      <table>
        <thead>
          <tr>
            {headers.map((h, i) => (
              <th key={i}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
export function EvidenceTable({ items }) {
  if (!items.length) return <Empty>No evidence registered here yet.</Empty>;
  return (
    <Table
      headers={[
        "Evidence file",
        "Case ID",
        "Custodian",
        "Registered",
        "Integrity",
        "",
      ]}
    >
      {items.map((e) => (
        <tr key={e.id}>
          <td>
            <Link className="file-link" to={"/evidence/" + e.id}>
              <FileIcon name={e.original_filename} />
              <div>
                <strong title={e.original_filename}>
                  {e.original_filename}
                </strong>
                <small>{e.evidence_code}</small>
              </div>
            </Link>
          </td>
          <td>
            <Link to={"/cases/" + e.case_id} className="case-link">
              {e.case_number}
            </Link>
          </td>
          <td>
            <div className="inline-row">
              <Avatar name={e.current_custodian_name} />
              {person(e.current_custodian_name)}
            </div>
          </td>
          <td>{date(e.created_at)}</td>
          <td>
            <Badge value={e.last_verification_status} />
          </td>
          <td>
            <Link
              className="ico"
              to={"/evidence/" + e.id}
              aria-label={"Open " + e.evidence_code}
            >
              <ChevronRight />
            </Link>
          </td>
        </tr>
      ))}
    </Table>
  );
}
export function Submit({ busy, children }) {
  return (
    <button type="submit" disabled={busy} className="btn primary">
      {busy && <LoaderCircle className="animate-spin" />}
      {children}
    </button>
  );
}
export function Export({ type, id, onDone }) {
  const [open, setOpen] = useState(false),
    [format, setFormat] = useState("PDF"),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function generate(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await downloadBlob(
        `/reports/${type}/${id}?format=${format}`,
        "report." + format.toLowerCase(),
      );
      setOpen(false);
      onDone?.();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button className="btn" disabled={!id} onClick={() => setOpen(true)}>
        <Download />
        Export report
      </button>
      {open && (
        <Modal title="Export report" onClose={() => !busy && setOpen(false)}>
          <form onSubmit={generate} className="stack">
            <p>
              Run a fresh integrity check and include the audit chain result in
              this {type} report. The export is logged.
            </p>
            <label>
              File format
              <select
                value={format}
                onChange={(e) => setFormat(e.target.value)}
              >
                <option value="PDF">PDF document</option>
                <option value="JSON">JSON data</option>
              </select>
            </label>
            <Notice error>{error}</Notice>
            <Submit busy={busy}>Download {format}</Submit>
          </form>
        </Modal>
      )}
    </>
  );
}
