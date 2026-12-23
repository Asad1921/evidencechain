import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  CloudUpload,
  FileCheck2,
  FolderPlus,
  Hash,
  LockKeyhole,
  History,
  Trash2,
} from "lucide-react";
import {
  Title,
  Submit,
  Notice,
  useData,
  FileIcon,
  size,
  Empty,
} from "../components/ui";
import { apiRequest } from "../api/client";

export default function EvidenceRegisterPage() {
  const { data, waiting } = useData("/cases", "/health");
  const [params] = useSearchParams(),
    navigate = useNavigate();
  const [file, setFile] = useState(null),
    [drag, setDrag] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  if (waiting) return waiting;
  const [allCases, settings] = data;
  const cases = allCases.filter((c) =>
    ["OPEN", "IN_PROGRESS"].includes(c.status),
  );
  function choose(f) {
    if (!f) return;
    setError("");
    setFile(null);
    if (!f.size || f.size > settings.max_upload_size)
      return setError(
        "Select a non-empty file up to " + size(settings.max_upload_size) + ".",
      );
    if (
      !settings.extensions.includes("." + f.name.split(".").pop().toLowerCase())
    )
      return setError("Choose one of the listed file types.");
    setFile(f);
  }
  async function submit(e) {
    e.preventDefault();
    if (!file) return setError("Select a file to register.");
    const body = new FormData(e.currentTarget);
    if (body.get("acquired_at")) {
      const dt = new Date(body.get("acquired_at"));
      if (dt > Date.now())
        return setError("The acquisition time cannot be in the future.");
      body.set("acquired_at", dt.toISOString());
    } else body.delete("acquired_at");
    body.set("file", file);
    setError("");
    setBusy(true);
    try {
      const record = await apiRequest("/evidence", {
        method: "POST",
        body,
        isFormData: true,
      });
      navigate("/evidence/" + record.id, {
        replace: true,
        state: { created: true },
      });
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }
  return (
    <div className="stack">
      <Title
        title="Register evidence"
        desc="Record the source, acquisition method and custody details for an authorized file."
        back={["/evidence", "Evidence vault"]}
      />
      {!cases.length ? (
        <div className="panel">
          <Empty>
            Create a case or reopen an existing one to register evidence.
            <Link className="btn primary" to="/cases?new=1">
              <FolderPlus />
              New case
            </Link>
          </Empty>
        </div>
      ) : (
        <form className="columns" onSubmit={submit}>
          <div className="panel pad stack">
            <h2>Acquisition details</h2>
            <label>
              Case
              <select
                name="case_id"
                required
                defaultValue={params.get("case") || ""}
              >
                <option value="">Select a case</option>
                {cases.map((c) => (
                  <option value={c.id} key={c.id}>
                    {c.case_number} · {c.title}
                  </option>
                ))}
              </select>
            </label>
            {file ? (
              <div className="row-between drop selected">
                <div className="file-link">
                  <FileIcon name={file.name} />
                  <div className="min-w-0">
                    <strong>{file.name}</strong>
                    <small>
                      {file.type || "Binary file"} · {size(file.size)}
                    </small>
                  </div>
                </div>
                <button
                  type="button"
                  aria-label="Remove file"
                  className="ico"
                  onClick={() => setFile(null)}
                >
                  <Trash2 />
                </button>
              </div>
            ) : (
              <label
                className={"drop" + (drag ? " drag" : "")}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDrag(true);
                }}
                onDragLeave={() => setDrag(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDrag(false);
                  choose(e.dataTransfer.files[0]);
                }}
              >
                <input
                  type="file"
                  aria-label="Evidence file"
                  accept={settings.extensions.join(",")}
                  onChange={(e) => {
                    choose(e.target.files[0]);
                    e.target.value = "";
                  }}
                />
                <CloudUpload size={30} />
                <span>
                  Drop a file here or <b>browse files</b>
                </span>
                <small>
                  {settings.extensions.join(", ")} · Up to{" "}
                  {size(settings.max_upload_size)}
                </small>
              </label>
            )}
            <div className="form-grid">
              <label>
                Source device
                <input
                  required
                  name="source_device"
                  minLength={2}
                  maxLength={200}
                  placeholder="Workstation WS-04"
                />
              </label>
              <label>
                Acquisition method
                <input
                  list="methods"
                  name="acquisition_method"
                  required
                  minLength={2}
                  maxLength={120}
                  placeholder="Read-only export"
                />
                <datalist id="methods">
                  <option>Read-only export</option>
                  <option>Logical acquisition</option>
                  <option>Write-blocked image</option>
                  <option>Snapshot</option>
                </datalist>
              </label>
              <label>
                Location
                <input
                  required
                  name="acquisition_location"
                  minLength={2}
                  maxLength={200}
                  placeholder="Evidence intake room"
                />
              </label>
              <label>
                Acquired at (local time)
                <input name="acquired_at" type="datetime-local" />
                <small className="mt-1">
                  Leave blank to use the current time.
                </small>
              </label>
              <label className="full">
                Description
                <textarea
                  required
                  name="description"
                  minLength={5}
                  maxLength={2000}
                  placeholder="What does this file contain?"
                />
              </label>
              <label className="full">
                Custody notes (optional)
                <input
                  name="notes"
                  maxLength={2000}
                  placeholder="Condition or collection notes"
                />
              </label>
            </div>
          </div>
          <section className="panel pad stack">
            <h2>Registration process</h2>
            <ol className="steps">
              {[
                [
                  FileCheck2,
                  "Validate input",
                  "Check the case, file size and extension.",
                ],
                [
                  Hash,
                  "Calculate hashes",
                  "Read the original bytes for SHA-256 and SHA-512.",
                ],
                [
                  LockKeyhole,
                  "Encrypt the file",
                  "Store a sealed AES-256-GCM copy.",
                ],
                [
                  History,
                  "Open the timeline",
                  "Record you as the first custodian.",
                ],
              ].map(([Icon, title, desc]) => (
                <li key={title}>
                  <span className="tile mint">
                    <Icon />
                  </span>
                  <div>
                    <strong>{title}</strong>
                    <p>{desc}</p>
                  </div>
                </li>
              ))}
            </ol>
            <Notice error>{error}</Notice>
            <Submit busy={busy}>
              {busy ? "Registering file…" : "Register evidence"}
            </Submit>
            <Link to="/evidence" className="link">
              Cancel
            </Link>
          </section>
        </form>
      )}
    </div>
  );
}
