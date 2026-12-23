// Standalone classroom file only. No requests, persistence or real credentials.
// The deployed build uses FastAPI for all authentication, validation and storage.
import { reportPdf } from "./demoPdf";

const now = () => new Date().toISOString();
const id = () => crypto.randomUUID();
const bytes = (s) => new TextEncoder().encode(s);
const hex = (b) =>
  Array.from(new Uint8Array(b), (n) => n.toString(16).padStart(2, "0")).join(
    "",
  );
const digest = async (b, bits = 256) =>
  hex(await crypto.subtle.digest("SHA-" + bits, b));
const managers = ["ADMIN", "INVESTIGATOR", "EVIDENCE_CUSTODIAN"];
const ensure = (
  ok,
  message = "You do not have permission for this action.",
) => {
  if (!ok) throw new Error(message);
};
const name = (u) => (u ? u.full_name + " (@" + u.username + ")" : null);
const byId = (rows, key) => {
  const row = rows.find((r) => r.id === key);
  ensure(row, "Record not found.");
  return row;
};

async function derive(
  password,
  salt = crypto.getRandomValues(new Uint8Array(16)),
) {
  const raw = await crypto.subtle.importKey(
    "raw",
    bytes(password),
    "PBKDF2",
    false,
    ["deriveBits"],
  );
  const value = await crypto.subtle.deriveBits(
    { name: "PBKDF2", hash: "SHA-256", salt, iterations: 600000 },
    raw,
    256,
  );
  return { salt, value: hex(value) };
}

// Rebuild a training chain with a fresh, non-exportable, page-local HMAC key.
// The lab's signing key never enters this file.
async function newChain(entries) {
  const auth = await crypto.subtle.generateKey(
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign", "verify"],
  );
  const rows = [];
  const fingerprint = ({ entry_hash, signature, ...fields }) =>
    digest(bytes(JSON.stringify(fields)));
  async function append(fields) {
    const row = {
      ...fields,
      sequence_index: rows.length + 1,
      previous_hash: rows.at(-1)?.entry_hash || "0".repeat(64),
      signature_algorithm: "HMAC-SHA256",
    };
    row.entry_hash = await fingerprint(row);
    row.signature = hex(
      await crypto.subtle.sign("HMAC", auth, bytes(row.entry_hash)),
    );
    rows.push(row);
  }
  for (const { entry_hash, signature, ...row } of entries.sort(
    (a, b) => a.sequence_index - b.sequence_index,
  ))
    await append(row);
  async function verify() {
    let previous = "0".repeat(64),
      first = null;
    const blocks = [];
    for (const [i, row] of rows.entries()) {
      const signature = Uint8Array.from(row.signature.match(/../g) || [], (v) =>
        parseInt(v, 16),
      );
      const intact =
        row.sequence_index === i + 1 &&
        row.previous_hash === previous &&
        row.entry_hash === (await fingerprint(row)) &&
        (await crypto.subtle.verify(
          "HMAC",
          auth,
          signature,
          bytes(row.entry_hash),
        ));
      if (!intact && !first) first = i + 1;
      blocks.push({
        ...row,
        valid: !first,
        reason: intact ? null : "Hash or signature mismatch",
      });
      previous = row.entry_hash;
    }
    return {
      blocks,
      valid: !first,
      status: first ? "BROKEN" : "VALID",
      total_entries: rows.length,
      verified_count: first ? first - 1 : rows.length,
      first_broken_index: first,
      failure_reason: first ? "Hash or signature mismatch" : null,
    };
  }
  return { rows, append, verify };
}

export function createDemo({ users, cases, items, health, files, entries }) {
  let user = null,
    chain,
    key;
  const accounts = new Map(),
    vault = new Map(),
    reports = [];
  const requireManager = () => ensure(managers.includes(user.role));
  const directory = () =>
    users.map(({ id, role, username, full_name, is_active }) => ({
      id,
      role,
      username,
      full_name,
      is_active,
    }));
  const forCase = (key) => items.filter((i) => i.case_id === key);
  const events = () =>
    items
      .flatMap((i) =>
        i.custody_events.map((e) => ({
          ...e,
          actor_name: e.actor_name.split(" (")[0],
          filename: i.original_filename,
          evidence_code: i.evidence_code,
        })),
      )
      .sort((a, b) => Date.parse(b.occurred_at) - Date.parse(a.occurred_at));
  const log = (
    action,
    resource_type,
    resource_id,
    payload = {},
    actor = user,
  ) =>
    chain.append({
      id: id(),
      timestamp: now(),
      action,
      actor_id: actor?.id,
      actor_username: actor?.username || "unknown",
      actor_role: actor?.role || "UNKNOWN",
      resource_type,
      resource_id,
      payload_json: JSON.stringify(payload),
    });
  async function store(item, data) {
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const params = { name: "AES-GCM", iv, additionalData: bytes(item.id) };
    const cipher = await crypto.subtle.encrypt(params, key, data);
    vault.set(item.id, { cipher, params });
    item.encryption_nonce = hex(iv);
  }
  async function initialize(password) {
    ensure(
      crypto.subtle,
      "Download this file and open it directly in Chrome or Firefox to enable Web Crypto.",
    );
    ensure(password.length >= 8, "Choose at least eight characters.");
    key = await crypto.subtle.generateKey(
      { name: "AES-GCM", length: 256 },
      false,
      ["encrypt", "decrypt"],
    );
    chain = await newChain(entries);
    for (const item of items)
      await store(
        item,
        Uint8Array.from(atob(files[item.id]), (ch) => ch.charCodeAt(0)),
      );
    const lab = await derive(password);
    accounts.set(users.find((u) => u.username === "admin").id, lab);
  }
  async function matches(u, password) {
    const ref = accounts.get(u.id);
    return !!ref && ref.value === (await derive(password, ref.salt)).value;
  }
  async function login({ username, password }) {
    if (!accounts.size) await initialize(password);
    const u = users.find((x) => x.username === username);
    if (u) {
      ensure(u.is_active, "User account is disabled.");
      ensure(
        !u.locked_until || Date.parse(u.locked_until) <= Date.now(),
        "Account temporarily locked. Ask an administrator to unlock it.",
      );
    }
    if (!u || !(await matches(u, password))) {
      if (u && ++u.failed_login_attempts >= 5)
        u.locked_until = new Date(Date.now() + 900000).toISOString();
      await log("LOGIN_FAILED", "user", u?.id || "unknown", {}, u);
      throw new Error("Invalid username or password.");
    }
    u.failed_login_attempts = 0;
    u.locked_until = null;
    user = u;
    await log("USER_LOGIN", "user", u.id, { role: u.role });
    return { user, access_token: "offline" };
  }
  async function manage(method, uid, b) {
    ensure(user.role === "ADMIN");
    if (method === "GET") return users;
    if (method === "POST") {
      ensure(
        /^[a-zA-Z0-9_.-]{3,50}$/.test(b.username || "") &&
          b.full_name?.length >= 2 &&
          b.email?.includes("."),
        "Check the name, username and email.",
      );
      const email = b.email.toLowerCase();
      ensure(
        !users.some((u) => u.username === b.username || u.email === email),
        "Username or email already exists.",
      );
      const u = {
        id: id(),
        username: b.username,
        full_name: b.full_name,
        email,
        role: b.role,
        is_active: true,
        failed_login_attempts: 0,
        locked_until: null,
        created_at: now(),
      };
      accounts.set(u.id, await derive(b.password));
      users.push(u);
      await log("USER_CREATED_BY_ADMIN", "user", u.id, {
        username: u.username,
        role: u.role,
      });
      return u;
    }
    const u = byId(users, uid);
    ensure(user.id !== uid);
    if (b.new_password) accounts.set(uid, await derive(b.new_password));
    if (b.unlock_account || b.new_password) {
      u.failed_login_attempts = 0;
      u.locked_until = null;
    }
    u.is_active = b.is_active;
    u.role = b.role;
    await log("USER_UPDATED_BY_ADMIN", "user", uid, {
      role: u.role,
      is_active: u.is_active,
      password_reset: !!b.new_password,
    });
    return u;
  }
  async function updateCase(method, cid, action, b) {
    requireManager();
    if (action === "status") {
      const c = byId(cases, cid),
        old_status = c.status;
      c.status = b.status;
      c.updated_at = now();
      await log("CASE_STATUS_UPDATED", "case", cid, {
        old_status,
        new_status: c.status,
      });
      return c;
    }
    ensure(b.title?.length >= 3, "Enter a case title.");
    const lead = byId(users, b.lead_investigator_id || user.id);
    ensure(
      lead.is_active && managers.includes(lead.role),
      "Select an active lead.",
    );
    const fields = {
      title: b.title,
      description: b.description,
      lead_investigator_id: lead.id,
      updated_at: now(),
    };
    if (method === "POST") {
      ensure(
        !cases.some((r) => r.case_number === b.case_number),
        "This case number already exists.",
      );
      const c = {
        id: id(),
        ...fields,
        case_number: b.case_number,
        created_at: now(),
        created_by_id: user.id,
        evidence_count: 0,
        status: "OPEN",
      };
      cases.unshift(c);
      await log("CASE_CREATED", "case", c.id, { case_number: c.case_number });
      return c;
    }
    const c = Object.assign(byId(cases, cid), fields);
    await log("CASE_UPDATED", "case", c.id, {
      case_number: c.case_number,
      lead_id: lead.id,
    });
    return c;
  }
  function event(item, kind, reason, notes = null, to = null, tool = null) {
    const moved = ["TRANSFERRED", "RELEASED", "ACQUIRED"].includes(kind);
    const row = {
      id: id(),
      event_type: kind,
      evidence_id: item.id,
      sequence_number: item.custody_events.length + 1,
      occurred_at: kind === "ACQUIRED" ? item.acquired_at : now(),
      reason,
      notes,
      tool_used: tool,
      actor_name: name(user),
      actor_role: user.role,
      actor_id: user.id,
      from_user_name: moved ? item.current_custodian_name : null,
      from_user_id: moved ? item.current_custodian_id : null,
      to_user_name: name(to),
      to_user_id: to?.id || null,
      evidence_hash_sha256: item.sha256_hash,
    };
    item.custody_events.push(row);
    if (moved) {
      item.current_custodian_id = row.to_user_id;
      item.current_custodian_name = row.to_user_name;
    }
    item.current_status = kind;
    return row;
  }
  async function readFile(file) {
    ensure(
      file && file.size > 0 && file.size <= health.max_upload_size,
      "Choose a nonempty file within the size limit.",
    );
    return file.arrayBuffer();
  }
  async function register(body) {
    requireManager();
    const { file, notes, ...meta } = Object.fromEntries(body);
    const c = byId(cases, meta.case_id);
    ensure(
      ["OPEN", "IN_PROGRESS"].includes(c.status),
      "Reopen this case to register evidence.",
    );
    ensure(
      meta.description.trim().length >= 5 &&
        [
          meta.source_device,
          meta.acquisition_location,
          meta.acquisition_method,
        ].every((v) => v.trim().length >= 2),
      "Complete all acquisition fields.",
    );
    const data = await readFile(file);
    const item = {
      ...meta,
      id: id(),
      evidence_code:
        "EVD-" +
        now().slice(0, 4) +
        "-" +
        String(items.length + 1).padStart(4, "0"),
      case_number: c.case_number,
      original_filename: file.name,
      mime_type: file.type || "application/octet-stream",
      file_size_bytes: file.size,
      acquired_at: meta.acquired_at || now(),
      created_at: now(),
      acquired_by_id: user.id,
      acquired_by_name: name(user),
      sha256_hash: await digest(data),
      sha512_hash: await digest(data, 512),
      encryption_algorithm: "AES-256-GCM",
      custody_events: [],
      examination_notes: [],
      last_verification_status: null,
    };
    await store(item, data);
    event(
      item,
      "ACQUIRED",
      "Initial acquisition and registration",
      notes,
      user,
    );
    items.unshift(item);
    c.evidence_count++;
    await log("EVIDENCE_REGISTERED", "evidence_item", item.id, {
      evidence_code: item.evidence_code,
      sha256: item.sha256_hash,
      sha512: item.sha512_hash,
    });
    return item;
  }
  async function compare(item, file) {
    const { params, cipher } = vault.get(item.id);
    const data = file
      ? await readFile(file)
      : await crypto.subtle.decrypt(params, key, cipher).catch(() => null);
    const a = data ? await digest(data) : null,
      b = data ? await digest(data, 512) : null;
    const match = !!data && a === item.sha256_hash && b === item.sha512_hash;
    const status = !data ? "GCM_AUTH_FAILED" : match ? "MATCH" : "MISMATCH";
    return {
      data,
      result: {
        match,
        status,
        expected_sha256: item.sha256_hash,
        expected_sha512: item.sha512_hash,
        computed_sha256: a,
        computed_sha512: b,
        message: !data
          ? "The encrypted copy failed authentication."
          : match
            ? "Both digests match the acquisition record."
            : "The digests differ from the acquisition record.",
      },
    };
  }
  async function operate(item, action, b) {
    if (action === "verify" || action === "verify-copy") {
      const file = action === "verify-copy" ? b.get("file") : null;
      const { result } = await compare(item, file);
      if (!file) {
        item.last_verified_at = now();
        item.last_verification_status = result.status;
      }
      event(
        item,
        "VERIFIED",
        file ? "Candidate copy comparison" : "Stored copy integrity check",
        result.status + " · " + result.message,
      );
      await log(
        file ? "CANDIDATE_VERIFIED" : "EVIDENCE_VERIFIED",
        "evidence_item",
        item.id,
        { status: result.status },
      );
      return result;
    }
    ensure(user.role !== "AUDITOR");
    if (action === "download") {
      const { data, result } = await compare(item);
      ensure(result.match, "The stored copy failed verification.");
      event(item, "ACCESSED", "Working copy downloaded");
      await log("EVIDENCE_DOWNLOADED", "evidence_item", item.id);
      return {
        blob: new Blob([data], { type: "application/octet-stream" }),
        filename: "copy_" + item.original_filename,
      };
    }
    if (action === "examine") {
      ensure(user.role !== "EVIDENCE_CUSTODIAN");
      ensure(b.findings && b.tool_name, "Enter the findings and tool.");
      item.examination_notes.push({
        ...b,
        id: id(),
        analyst_name: name(user),
        examined_at: now(),
      });
      event(
        item,
        "EXAMINED",
        "Examination recorded",
        b.findings,
        null,
        b.tool_name,
      );
      await log("EVIDENCE_EXAMINED", "evidence_item", item.id, {
        tool: b.tool_name,
      });
      return item;
    }
    const kind = action === "transfer" ? "TRANSFERRED" : b.event_type;
    if (kind !== "ACCESSED") requireManager();
    const recipient = b.to_user_id ? byId(users, b.to_user_id) : null;
    ensure(
      kind !== "TRANSFERRED" || recipient?.is_active,
      "Select an active recipient.",
    );
    ensure(b.reason, "Enter a reason.");
    const row = event(item, kind, b.reason, b.notes, recipient);
    await log("EVIDENCE_" + kind, "evidence_item", item.id, {
      to_user_id: recipient?.id,
      event_id: row.id,
    });
    return row;
  }
  async function stats() {
    const timeline = events(),
      checks = timeline.filter((e) => e.event_type === "VERIFIED");
    const activity = Array.from({ length: 30 }, (_, i) => {
      const date = new Date(Date.now() - (29 - i) * 86400000)
        .toISOString()
        .slice(0, 10);
      const count = (rows, k) =>
        rows.filter((x) => x[k].startsWith(date)).length;
      return {
        date,
        events: count(timeline, "occurred_at"),
        evidence: count(items, "created_at"),
        checks: count(checks, "occurred_at"),
        cases: count(cases, "created_at"),
      };
    });
    const integrity_summary = {
      MATCH: 0,
      MISMATCH: 0,
      GCM_AUTH_FAILED: 0,
      UNVERIFIED: 0,
    };
    for (const i of items)
      integrity_summary[i.last_verification_status || "UNVERIFIED"]++;
    return {
      activity,
      counts: {
        checks: checks.length,
        cases: cases.length,
        evidence_items: items.length,
        custody_events: timeline.length,
        users: users.length,
        audit_entries: chain.rows.length,
      },
      integrity_summary,
      audit_chain: await chain.verify(),
      recent_activity: chain.rows.slice(-10).reverse(),
    };
  }
  async function report(type, uid, format) {
    const group = type === "case" ? forCase(uid) : [byId(items, uid)];
    const c = byId(cases, type === "case" ? uid : group[0].case_id);
    const record = {
      id: id(),
      report_code: "RPT-" + id().slice(0, 8).toUpperCase(),
      case_id: c.id,
      evidence_id: type === "case" ? null : uid,
      generated_by_id: user.id,
      report_format: format,
      generated_at: now(),
      audit_chain_status: (await chain.verify()).status,
      integrity_status: group.length ? "MATCH" : "NO_EVIDENCE",
    };
    const evidence = [];
    for (const item of group) {
      const { result } = await compare(item);
      if (!result.match) record.integrity_status = result.status;
      evidence.push({ ...item, check: result });
    }
    const data = {
      source: "EvidenceChain · Local session",
      ...record,
      author: user.full_name,
      case: c,
      evidence,
    };
    record.report_sha256 = await digest(bytes(JSON.stringify(data)));
    const blob =
      format === "JSON"
        ? new Blob([JSON.stringify(data, null, 2)], {
            type: "application/json",
          })
        : reportPdf(data);
    reports.unshift(record);
    await log("REPORT_GENERATED", type, uid, {
      code: record.report_code,
      digest: record.report_sha256,
    });
    return { blob, filename: record.report_code + "." + format.toLowerCase() };
  }
  async function handle(path, method, body) {
    if (path === "/auth/login") return login(body);
    ensure(user, "Sign in first.");
    const [route, query] = path.split("?"),
      [, area, uid, action] = route.split("/");
    const params = new URLSearchParams(query);
    switch (route) {
      case "/auth/me":
        return user;
      case "/auth/change-password":
        ensure(
          await matches(user, body.current_password),
          "Current password is incorrect.",
        );
        ensure(
          body.new_password !== body.current_password,
          "Choose a different password.",
        );
        accounts.set(user.id, await derive(body.new_password));
        await log("PASSWORD_CHANGED", "user", user.id);
        return {};
      case "/health":
        return health;
      case "/users/directory":
        return directory();
      case "/dashboard/stats":
        return stats();
      case "/dashboard/custody":
        return events();
      case "/reports":
        return reports.slice(0, 100);
      case "/audit/verify":
        return chain.verify();
    }
    if (area === "audit" && uid === "entries") return byId(chain.rows, action);
    if (area === "users") return manage(method, uid, body);
    if (area === "cases") {
      if (method === "GET") return uid ? byId(cases, uid) : cases;
      return updateCase(method, uid, action, body);
    }
    if (area === "evidence") {
      if (method === "GET" && !action)
        return uid
          ? byId(items, uid)
          : params.has("case_id")
            ? forCase(params.get("case_id"))
            : items;
      if (!uid && method === "POST") return register(body);
      return operate(byId(items, uid), action, body);
    }
    if (area === "reports") return report(uid, action, params.get("format"));
    throw new Error("This action is unavailable.");
  }
  // Serialize requests to keep successive audit indexes in order.
  let pending = Promise.resolve();
  function request(...args) {
    const result = pending
      .then(() => handle(...args))
      .then((value) => structuredClone(value));
    pending = result.catch(() => {});
    return result;
  }
  return {
    request,
    firstUse: () => !accounts.size,
    signedIn: () => (user ? "offline" : null),
    logout: () => {
      user = null;
    },
  };
}
