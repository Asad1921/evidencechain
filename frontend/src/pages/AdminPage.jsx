import { useSearchParams } from "react-router-dom";
import { useState } from "react";
import { Pencil, UserPlus } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../api/client";
import {
  Avatar,
  Badge,
  Modal,
  Notice,
  Pager,
  Query,
  Submit,
  Table,
  Title,
  matches,
  useData,
  human,
  formObject,
  roles,
  asDate,
  person,
} from "../components/ui";

const duties = {
  ADMIN: "Manage accounts and perform every case and evidence action.",
  INVESTIGATOR:
    "Manage cases, register and transfer evidence, and record examinations.",
  EVIDENCE_CUSTODIAN:
    "Manage cases, register evidence, and record transfers, storage and release.",
  ANALYST: "Download working copies and record access and examinations.",
  AUDITOR:
    "Review records, verify integrity and export reports. No file downloads or edits.",
};
function Edit({ account, close, done }) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const [role, setRole] = useState(account.role || "AUDITOR");
  const edit = !!account.id;
  async function save(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const body = formObject(e.currentTarget);
    if (edit) {
      body.is_active = body.is_active === "true";
      body.unlock_account = !!body.unlock_account;
    }
    try {
      await apiRequest(edit ? "/users/" + account.id : "/users", {
        method: edit ? "PATCH" : "POST",
        body,
      });
      done(edit ? "Account updated." : "User created. They can now sign in.");
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }
  return (
    <Modal
      title={edit ? "Manage " + person(account.full_name) : "Add user"}
      onClose={() => !busy && close()}
    >
      <form className="stack" onSubmit={save}>
        {!edit && (
          <>
            <label>
              Full name
              <input required name="full_name" minLength={2} maxLength={120} />
            </label>
            <label>
              Username
              <input
                required
                name="username"
                minLength={3}
                maxLength={50}
                autoComplete="off"
              />
            </label>
            <label>
              Email
              <input type="email" required name="email" maxLength={255} />
            </label>
            <label>
              Initial password
              <input
                type="password"
                required
                name="password"
                placeholder="8–128 characters"
                minLength={8}
                maxLength={128}
                autoComplete="new-password"
              />
            </label>
          </>
        )}
        <label>
          Access role
          <select
            name="role"
            value={role}
            onChange={(e) => setRole(e.target.value)}
          >
            {roles.map((r) => (
              <option value={r} key={r}>
                {human(r)}
              </option>
            ))}
          </select>
        </label>
        <small>{duties[role]}</small>
        {edit && (
          <>
            <label>
              Account status
              <select name="is_active" defaultValue={String(account.is_active)}>
                <option value="true">Active</option>
                <option value="false">Disabled</option>
              </select>
            </label>
            <label>
              Set or reset password (optional)
              <input
                type="password"
                name="new_password"
                autoComplete="new-password"
                minLength={8}
                maxLength={128}
                placeholder="Leave blank to keep current password"
              />
            </label>
            <small>
              Changing access or resetting the password ends existing sessions.
              Disabled users remain in the audit history.
            </small>
            {account.failed_login_attempts > 0 && (
              <label className="inline-row">
                <input
                  type="checkbox"
                  className="w-auto"
                  name="unlock_account"
                />
                Clear login attempts and unlock account
              </label>
            )}
          </>
        )}
        <Notice error>{error}</Notice>
        <Submit busy={busy}>{edit ? "Save changes" : "Create account"}</Submit>
      </form>
    </Modal>
  );
}

export default function AdminPage() {
  const { data, waiting, refresh } = useData("/users");
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const [account, setAccount] = useState(() => (params.get("new") ? {} : null)),
    [q, setQ] = useState(""),
    [msg, setMsg] = useState("");
  function closeEditor() {
    setAccount(null);
    if (params.has("new")) setParams({}, { replace: true });
  }
  if (waiting) return waiting;
  const rows = [...data[0]]
    .reverse()
    .filter((u) => matches(q, u.full_name, u.username, human(u.role), u.email));
  return (
    <div className="stack">
      <Title
        title="Users"
        desc="Manage user accounts, roles and access permissions."
      >
        <button className="btn primary" onClick={() => setAccount({})}>
          <UserPlus />
          Add user
        </button>
      </Title>
      <Notice>{msg}</Notice>
      <section className="panel">
        <div className="filter-bar">
          <Query value={q} set={setQ} placeholder="Search members or roles" />
        </div>
        <Pager items={rows} key={q + data[0].length}>
          {(list) => (
            <Table headers={["Team member", "Email", "Role", "Status", ""]}>
              {list.map((u) => (
                <tr key={u.id}>
                  <td>
                    <div className="inline-row">
                      <Avatar name={u.full_name} />
                      <div>
                        <strong>{person(u.full_name)}</strong>
                        <small>@{u.username}</small>
                      </div>
                    </div>
                  </td>
                  <td>{u.email}</td>
                  <td>{human(u.role)}</td>
                  <td>
                    <Badge
                      value={
                        !u.is_active
                          ? "DISABLED"
                          : u.locked_until &&
                              asDate(u.locked_until) > new Date()
                            ? "LOCKED"
                            : "ACTIVE"
                      }
                    />
                  </td>
                  <td>
                    {user.id === u.id ? (
                      <small>Your account</small>
                    ) : (
                      <button
                        className="btn"
                        aria-label={"Edit " + u.username}
                        onClick={() => setAccount(u)}
                      >
                        <Pencil />
                        Edit
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </Pager>
      </section>
      {account && (
        <Edit
          account={account}
          close={closeEditor}
          done={(text) => {
            setMsg(text);
            if (!account.id) setQ("");
            closeEditor();
            refresh();
          }}
        />
      )}
    </div>
  );
}
