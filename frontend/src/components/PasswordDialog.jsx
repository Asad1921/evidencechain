import { useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { Modal, Notice, Submit } from "./ui";

export default function PasswordDialog({ close }) {
  const { user, logout } = useAuth();
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function save(e) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    if (f.get("new_password") !== f.get("confirm"))
      return setError("The new passwords do not match.");
    setBusy(true);
    try {
      await apiRequest("/auth/change-password", {
        method: "POST",
        body: {
          current_password: f.get("current_password"),
          new_password: f.get("new_password"),
        },
      });
      logout("Password changed. Sign in with your new password.");
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }
  return (
    <Modal title="Change password" onClose={() => !busy && close()}>
      <form className="stack" onSubmit={save}>
        <p>
          Updating the password for @{user.username} signs you out on every
          device.
        </p>
        <label>
          Current password
          <input
            type="password"
            required
            name="current_password"
            autoComplete="current-password"
            maxLength={128}
          />
        </label>
        <label>
          New password
          <input
            type="password"
            required
            name="new_password"
            autoComplete="new-password"
            minLength={8}
            maxLength={128}
            placeholder="8–128 characters"
          />
        </label>
        <label>
          Confirm new password
          <input
            type="password"
            required
            name="confirm"
            autoComplete="new-password"
            minLength={8}
            maxLength={128}
          />
        </label>
        <Notice error>{error}</Notice>
        <Submit busy={busy}>Update password</Submit>
      </form>
    </Modal>
  );
}
