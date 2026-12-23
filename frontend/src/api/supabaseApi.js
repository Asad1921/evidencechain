/**
 * supabaseApi.js — Full replacement for the FastAPI backend.
 *
 * Every function maps 1-to-1 with the original REST endpoints but talks
 * directly to Supabase (Auth + Database) instead.
 *
 * Table structure is created by running supabase/schema.sql in the
 * Supabase SQL editor.
 */

import { supabase } from "../lib/supabase";

// ─── helpers ──────────────────────────────────────────────────────────────────

function raise(msg) { throw new Error(msg); }

async function sb(promise) {
  const { data, error } = await promise;
  if (error) raise(error.message);
  return data;
}

// Return the currently signed-in Supabase user's profile row from `profiles`
async function myProfile() {
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) raise("Not authenticated");
  const row = await sb(supabase.from("profiles").select("*").eq("id", user.id).single());
  return row;
}

// ─── AUTH ─────────────────────────────────────────────────────────────────────

export async function authLogin(email, password) {
  const { data, error } = await supabase.auth.signInWithPassword({ email, password });
  if (error) raise(error.message);
  const profile = await sb(
    supabase.from("profiles").select("*").eq("id", data.user.id).single()
  );
  return { access_token: data.session.access_token, user: profile };
}

export async function authRegister(email, password, fullName) {
  const username = email.split("@")[0].replace(/[^a-zA-Z0-9_]/g, "_");
  const { data, error } = await supabase.auth.signUp({
    email,
    password,
    options: { data: { full_name: fullName, username } },
  });
  if (error) raise(error.message);
  // Profile is auto-created by DB trigger (see schema.sql)
  return data;
}

export async function authMe() {
  return myProfile();
}

export async function authLogout() {
  await supabase.auth.signOut();
}

export async function authChangePassword(currentPassword, newPassword) {
  // Supabase doesn't verify current password on update — re-auth first
  const { data: { user } } = await supabase.auth.getUser();
  const { error: re } = await supabase.auth.signInWithPassword({
    email: user.email,
    password: currentPassword,
  });
  if (re) raise("Current password is incorrect");
  const { error } = await supabase.auth.updateUser({ password: newPassword });
  if (error) raise(error.message);
  return { message: "Password changed." };
}

// ─── HEALTH ───────────────────────────────────────────────────────────────────

export async function getHealth() {
  // Lightweight ping — just count audit rows so we know DB is reachable
  const { count, error } = await supabase
    .from("audit_log")
    .select("*", { count: "exact", head: true });
  return {
    status: error ? "degraded" : "ok",
    service: "EvidenceChain",
    module: "EvidenceChain",
    database: error ? "unavailable" : "ok",
    database_dialect: "postgresql",
    max_upload_size: 26214400,
    extensions: [".bin", ".csv", ".jpeg", ".jpg", ".json", ".log", ".pdf", ".png", ".txt", ".xml"],
  };
}

// ─── DASHBOARD ────────────────────────────────────────────────────────────────

export async function getDashboardStats() {
  const [
    { count: caseCount },
    { count: evidenceCount },
    { count: custodyCount },
    { count: userCount },
    { count: auditCount },
    { data: recentAudit },
    { data: evidenceItems },
  ] = await Promise.all([
    supabase.from("cases").select("*", { count: "exact", head: true }),
    supabase.from("evidence_items").select("*", { count: "exact", head: true }),
    supabase.from("custody_events").select("*", { count: "exact", head: true }),
    supabase.from("profiles").select("*", { count: "exact", head: true }),
    supabase.from("audit_log").select("*", { count: "exact", head: true }),
    supabase.from("audit_log").select("*").order("sequence_index", { ascending: false }).limit(10),
    supabase.from("evidence_items").select("last_verification_status"),
  ]);

  const integrity_summary = { MATCH: 0, MISMATCH: 0, GCM_AUTH_FAILED: 0, UNVERIFIED: 0 };
  for (const i of evidenceItems || []) {
    integrity_summary[i.last_verification_status || "UNVERIFIED"]++;
  }

  // Build 30-day activity from audit log
  const { data: auditRows } = await supabase
    .from("audit_log")
    .select("timestamp, action")
    .gte("timestamp", new Date(Date.now() - 30 * 86400000).toISOString());

  const { data: evidenceRows } = await supabase
    .from("evidence_items")
    .select("created_at")
    .gte("created_at", new Date(Date.now() - 30 * 86400000).toISOString());

  const { data: casesRows } = await supabase
    .from("cases")
    .select("created_at")
    .gte("created_at", new Date(Date.now() - 30 * 86400000).toISOString());

  const activity = Array.from({ length: 30 }, (_, i) => {
    const date = new Date(Date.now() - (29 - i) * 86400000).toISOString().slice(0, 10);
    return {
      date,
      events: (auditRows || []).filter(r => r.timestamp?.startsWith(date)).length,
      evidence: (evidenceRows || []).filter(r => r.created_at?.startsWith(date)).length,
      checks: (auditRows || []).filter(r => r.timestamp?.startsWith(date) && r.action?.includes("VERIF")).length,
      cases: (casesRows || []).filter(r => r.created_at?.startsWith(date)).length,
    };
  });

  // Audit chain validity check
  const { data: chainRows } = await supabase
    .from("audit_log")
    .select("sequence_index, entry_hash, previous_hash")
    .order("sequence_index", { ascending: true });

  let chainValid = true, firstBroken = null;
  if (chainRows) {
    for (let i = 0; i < chainRows.length; i++) {
      if (i > 0 && chainRows[i].previous_hash !== chainRows[i - 1].entry_hash) {
        chainValid = false;
        firstBroken = chainRows[i].sequence_index;
        break;
      }
    }
  }

  return {
    activity,
    counts: {
      cases: caseCount || 0,
      evidence_items: evidenceCount || 0,
      custody_events: custodyCount || 0,
      users: userCount || 0,
      audit_entries: auditCount || 0,
      checks: (auditRows || []).filter(r => r.action?.includes("VERIF")).length,
    },
    integrity_summary,
    audit_chain: {
      valid: chainValid,
      status: chainValid ? "VALID" : "BROKEN",
      total_entries: auditCount || 0,
      first_broken_index: firstBroken,
    },
    recent_activity: recentAudit || [],
  };
}

export async function getDashboardCustody() {
  const { data, error } = await supabase
    .from("custody_events")
    .select(`
      *,
      evidence:evidence_items(original_filename, evidence_code),
      actor:profiles!custody_events_actor_id_fkey(full_name)
    `)
    .order("occurred_at", { ascending: false })
    .limit(100);
  if (error) raise(error.message);
  return (data || []).map(e => ({
    ...e,
    filename: e.evidence?.original_filename,
    evidence_code: e.evidence?.evidence_code,
    actor_name: e.actor?.full_name,
  }));
}

// ─── CASES ────────────────────────────────────────────────────────────────────

export async function getCases() {
  const { data, error } = await supabase
    .from("cases")
    .select(`
      *,
      lead_investigator:profiles!cases_lead_investigator_id_fkey(full_name),
      evidence_items(count)
    `)
    .order("created_at", { ascending: false });
  if (error) raise(error.message);
  return (data || []).map(c => ({
    ...c,
    evidence_count: c.evidence_items?.[0]?.count ?? 0,
    lead_investigator_name: c.lead_investigator?.full_name,
  }));
}

export async function getCase(id) {
  const { data, error } = await supabase
    .from("cases")
    .select(`
      *,
      lead_investigator:profiles!cases_lead_investigator_id_fkey(full_name),
      created_by:profiles!cases_created_by_id_fkey(full_name)
    `)
    .eq("id", id)
    .single();
  if (error) raise(error.message);
  return {
    ...data,
    lead_investigator_name: data.lead_investigator?.full_name,
    created_by_name: data.created_by?.full_name,
  };
}

export async function createCase(body) {
  const me = await myProfile();
  const { data, error } = await supabase
    .from("cases")
    .insert({
      case_number: body.case_number,
      title: body.title,
      description: body.description,
      lead_investigator_id: body.lead_investigator_id || me.id,
      created_by_id: me.id,
      status: "OPEN",
    })
    .select()
    .single();
  if (error) raise(error.message);
  await appendAudit("CASE_CREATED", "case", data.id, { case_number: data.case_number });
  return data;
}

export async function updateCase(id, body) {
  const { data, error } = await supabase
    .from("cases")
    .update({
      title: body.title,
      description: body.description,
      lead_investigator_id: body.lead_investigator_id,
      updated_at: new Date().toISOString(),
    })
    .eq("id", id)
    .select()
    .single();
  if (error) raise(error.message);
  await appendAudit("CASE_UPDATED", "case", id, {});
  return data;
}

export async function updateCaseStatus(id, status) {
  const { data, error } = await supabase
    .from("cases")
    .update({ status, updated_at: new Date().toISOString() })
    .eq("id", id)
    .select()
    .single();
  if (error) raise(error.message);
  await appendAudit("CASE_STATUS_UPDATED", "case", id, { new_status: status });
  return data;
}

// ─── EVIDENCE ─────────────────────────────────────────────────────────────────

export async function getEvidence(filters = {}) {
  let q = supabase
    .from("evidence_items")
    .select(`
      *,
      custodian:profiles!evidence_items_current_custodian_id_fkey(full_name),
      case:cases(case_number)
    `)
    .order("created_at", { ascending: false });
  if (filters.case_id) q = q.eq("case_id", filters.case_id);
  if (filters.status) q = q.eq("last_verification_status", filters.status);
  const { data, error } = await q;
  if (error) raise(error.message);
  return (data || []).map(e => ({
    ...e,
    current_custodian_name: e.custodian?.full_name,
    case_number: e.case?.case_number,
  }));
}

export async function getEvidenceItem(id) {
  const { data, error } = await supabase
    .from("evidence_items")
    .select(`
      *,
      custodian:profiles!evidence_items_current_custodian_id_fkey(full_name),
      case:cases(case_number, title),
      custody_events(
        *,
        actor:profiles!custody_events_actor_id_fkey(full_name)
      )
    `)
    .eq("id", id)
    .single();
  if (error) raise(error.message);
  return {
    ...data,
    current_custodian_name: data.custodian?.full_name,
    case_number: data.case?.case_number,
    case_title: data.case?.title,
    custody_events: (data.custody_events || []).map(e => ({
      ...e,
      actor_name: e.actor?.full_name,
    })).sort((a, b) => a.sequence_number - b.sequence_number),
  };
}

export async function registerEvidence(formData) {
  const me = await myProfile();

  // 1. Upload file to Supabase Storage
  const file = formData.get("file");
  if (!file || file.size === 0) raise("No file selected");

  const fileExt = file.name.split(".").pop();
  const storagePath = `evidence/${crypto.randomUUID()}.${fileExt}`;
  const { error: uploadError } = await supabase.storage
    .from("evidence-files")
    .upload(storagePath, file, { contentType: file.type, upsert: false });
  if (uploadError) raise(uploadError.message);

  // 2. Compute SHA-256 hash in browser
  const buffer = await file.arrayBuffer();
  const hashBuffer256 = await crypto.subtle.digest("SHA-256", buffer);
  const sha256 = Array.from(new Uint8Array(hashBuffer256)).map(b => b.toString(16).padStart(2, "0")).join("");
  const hashBuffer512 = await crypto.subtle.digest("SHA-512", buffer);
  const sha512 = Array.from(new Uint8Array(hashBuffer512)).map(b => b.toString(16).padStart(2, "0")).join("");

  // 3. Build evidence code
  const year = new Date().getFullYear();
  const { count } = await supabase.from("evidence_items").select("*", { count: "exact", head: true });
  const evidenceCode = `EVD-${year}-${String((count || 0) + 1).padStart(4, "0")}`;

  // 4. Insert evidence record
  const { data, error } = await supabase
    .from("evidence_items")
    .insert({
      evidence_code: evidenceCode,
      case_id: formData.get("case_id"),
      description: formData.get("description"),
      source_device: formData.get("source_device"),
      acquisition_method: formData.get("acquisition_method"),
      acquisition_location: formData.get("acquisition_location"),
      acquired_at: formData.get("acquired_at") || new Date().toISOString(),
      acquired_by_id: me.id,
      original_filename: file.name,
      mime_type: file.type || "application/octet-stream",
      file_size_bytes: file.size,
      sha256_hash: sha256,
      sha512_hash: sha512,
      storage_path: storagePath,
      encryption_algorithm: "none",          // Supabase Storage handles encryption at rest
      encryption_nonce: "supabase-managed",
      encrypted_file_path: storagePath,
      current_custodian_id: me.id,
      current_status: "ACQUIRED",
    })
    .select()
    .single();
  if (error) raise(error.message);

  // 5. Record initial custody event
  await supabase.from("custody_events").insert({
    evidence_id: data.id,
    sequence_number: 1,
    event_type: "ACQUIRED",
    actor_id: me.id,
    actor_role: me.role,
    to_user_id: me.id,
    reason: "Initial acquisition and registration",
    notes: formData.get("notes") || null,
    evidence_hash_sha256: sha256,
    occurred_at: data.acquired_at,
  });

  await appendAudit("EVIDENCE_REGISTERED", "evidence_item", data.id, {
    evidence_code: evidenceCode, sha256, sha512,
  });
  return data;
}

export async function verifyEvidence(id) {
  const item = await getEvidenceItem(id);
  const me = await myProfile();

  // Re-download from storage and verify hash
  const { data: fileData, error: dlErr } = await supabase.storage
    .from("evidence-files")
    .download(item.storage_path);
  if (dlErr) {
    await _recordVerification(item, me, "GCM_AUTH_FAILED");
    return { match: false, status: "GCM_AUTH_FAILED", message: "File could not be retrieved from storage." };
  }

  const buffer = await fileData.arrayBuffer();
  const hashBuffer = await crypto.subtle.digest("SHA-256", buffer);
  const computed = Array.from(new Uint8Array(hashBuffer)).map(b => b.toString(16).padStart(2, "0")).join("");
  const match = computed === item.sha256_hash;
  const status = match ? "MATCH" : "MISMATCH";

  await _recordVerification(item, me, status);
  return {
    match, status,
    expected_sha256: item.sha256_hash,
    computed_sha256: computed,
    message: match ? "Digest matches the acquisition record." : "Digest differs from the acquisition record.",
  };
}

async function _recordVerification(item, me, status) {
  await supabase.from("evidence_items").update({
    last_verified_at: new Date().toISOString(),
    last_verification_status: status,
  }).eq("id", item.id);

  const nextSeq = (item.custody_events?.length || 0) + 1;
  await supabase.from("custody_events").insert({
    evidence_id: item.id,
    sequence_number: nextSeq,
    event_type: "VERIFIED",
    actor_id: me.id,
    actor_role: me.role,
    reason: "Integrity verification",
    notes: status,
    evidence_hash_sha256: item.sha256_hash,
  });
  await appendAudit("EVIDENCE_VERIFIED", "evidence_item", item.id, { status });
}

export async function transferCustody(id, body) {
  const item = await getEvidenceItem(id);
  const me = await myProfile();
  const nextSeq = (item.custody_events?.length || 0) + 1;

  await supabase.from("custody_events").insert({
    evidence_id: id,
    sequence_number: nextSeq,
    event_type: body.event_type || "TRANSFERRED",
    actor_id: me.id,
    actor_role: me.role,
    from_user_id: item.current_custodian_id,
    to_user_id: body.to_user_id || null,
    reason: body.reason,
    notes: body.notes || null,
    evidence_hash_sha256: item.sha256_hash,
  });

  if (body.to_user_id) {
    await supabase.from("evidence_items").update({
      current_custodian_id: body.to_user_id,
      current_status: body.event_type || "TRANSFERRED",
    }).eq("id", id);
  }

  await appendAudit("EVIDENCE_TRANSFERRED", "evidence_item", id, { to_user_id: body.to_user_id });
  return { success: true };
}

export async function downloadEvidence(id) {
  const item = await getEvidenceItem(id);
  const me = await myProfile();

  const { data: fileData, error } = await supabase.storage
    .from("evidence-files")
    .download(item.storage_path);
  if (error) raise(error.message);

  const nextSeq = (item.custody_events?.length || 0) + 1;
  await supabase.from("custody_events").insert({
    evidence_id: id,
    sequence_number: nextSeq,
    event_type: "ACCESSED",
    actor_id: me.id,
    actor_role: me.role,
    reason: "Working copy downloaded",
    evidence_hash_sha256: item.sha256_hash,
  });
  await appendAudit("EVIDENCE_DOWNLOADED", "evidence_item", id, {});

  return { blob: fileData, filename: "copy_" + item.original_filename };
}

// ─── CUSTODY ──────────────────────────────────────────────────────────────────

export async function getCustodyEvents(filters = {}) {
  let q = supabase
    .from("custody_events")
    .select(`
      *,
      evidence:evidence_items(original_filename, evidence_code),
      actor:profiles!custody_events_actor_id_fkey(full_name),
      from_user:profiles!custody_events_from_user_id_fkey(full_name),
      to_user:profiles!custody_events_to_user_id_fkey(full_name)
    `)
    .order("occurred_at", { ascending: false });
  if (filters.evidence_id) q = q.eq("evidence_id", filters.evidence_id);
  const { data, error } = await q.limit(500);
  if (error) raise(error.message);
  return (data || []).map(e => ({
    ...e,
    filename: e.evidence?.original_filename,
    evidence_code: e.evidence?.evidence_code,
    actor_name: e.actor?.full_name,
    from_user_name: e.from_user?.full_name,
    to_user_name: e.to_user?.full_name,
  }));
}

// ─── AUDIT ────────────────────────────────────────────────────────────────────

export async function getAuditEntries(page = 0, limit = 50) {
  const from = page * limit;
  const { data, error, count } = await supabase
    .from("audit_log")
    .select("*", { count: "exact" })
    .order("sequence_index", { ascending: false })
    .range(from, from + limit - 1);
  if (error) raise(error.message);
  return { entries: data || [], total: count || 0 };
}

export async function verifyAuditChain() {
  const { data, error } = await supabase
    .from("audit_log")
    .select("sequence_index, entry_hash, previous_hash, timestamp")
    .order("sequence_index", { ascending: true });
  if (error) raise(error.message);

  let valid = true, firstBroken = null;
  const blocks = [];
  for (let i = 0; i < (data || []).length; i++) {
    const row = data[i];
    const expectedPrev = i === 0 ? "0".repeat(64) : data[i - 1].entry_hash;
    const intact = row.previous_hash === expectedPrev;
    if (!intact && !firstBroken) { valid = false; firstBroken = row.sequence_index; }
    blocks.push({ ...row, valid: !firstBroken });
  }
  return {
    blocks,
    valid,
    status: valid ? "VALID" : "BROKEN",
    total_entries: data?.length || 0,
    first_broken_index: firstBroken,
  };
}

// Internal — append an audit entry with minimal chaining info
async function appendAudit(action, resourceType, resourceId, payload) {
  try {
    const me = await myProfile().catch(() => null);
    const { data: last } = await supabase
      .from("audit_log")
      .select("sequence_index, entry_hash")
      .order("sequence_index", { ascending: false })
      .limit(1)
      .single();

    const prevHash = last?.entry_hash || "0".repeat(64);
    const seqIndex = (last?.sequence_index || 0) + 1;
    const payloadJson = JSON.stringify(payload);
    const entryString = `${seqIndex}|${action}|${resourceType}|${resourceId}|${payloadJson}|${prevHash}`;
    const entryBytes = new TextEncoder().encode(entryString);
    const hashBuf = await crypto.subtle.digest("SHA-256", entryBytes);
    const entryHash = Array.from(new Uint8Array(hashBuf)).map(b => b.toString(16).padStart(2, "0")).join("");

    await supabase.from("audit_log").insert({
      sequence_index: seqIndex,
      action,
      resource_type: resourceType,
      resource_id: String(resourceId),
      payload_json: payloadJson,
      actor_id: me?.id || null,
      actor_username: me?.username || me?.email || "system",
      actor_role: me?.role || "SYSTEM",
      previous_hash: prevHash,
      entry_hash: entryHash,
      signature: "client-computed",
      signature_algorithm: "SHA-256-chain",
    });
  } catch { /* audit failure should not block the main operation */ }
}

// ─── USERS ────────────────────────────────────────────────────────────────────

export async function getUsers() {
  const { data, error } = await supabase
    .from("profiles")
    .select("*")
    .order("created_at", { ascending: false });
  if (error) raise(error.message);
  return data || [];
}

export async function getUserDirectory() {
  const { data, error } = await supabase
    .from("profiles")
    .select("id, full_name, username, email, role, is_active");
  if (error) raise(error.message);
  return data || [];
}

export async function createUser(body) {
  // Admin creates user via Supabase Auth (uses service role in production)
  // For client-side: use signUp and profile insert
  const { data, error } = await supabase.auth.signUp({
    email: body.email,
    password: body.password,
    options: { data: { full_name: body.full_name, username: body.username } },
  });
  if (error) raise(error.message);

  // Upsert profile with assigned role
  if (data.user) {
    await supabase.from("profiles").upsert({
      id: data.user.id,
      username: body.username,
      email: body.email,
      full_name: body.full_name,
      role: body.role || "AUDITOR",
      is_active: true,
    });
  }
  await appendAudit("USER_CREATED_BY_ADMIN", "user", data.user?.id, { username: body.username, role: body.role });
  return data.user;
}

export async function updateUser(id, body) {
  const { data, error } = await supabase
    .from("profiles")
    .update({
      role: body.role,
      is_active: body.is_active,
      full_name: body.full_name,
    })
    .eq("id", id)
    .select()
    .single();
  if (error) raise(error.message);
  await appendAudit("USER_UPDATED_BY_ADMIN", "user", id, { role: body.role, is_active: body.is_active });
  return data;
}

// ─── REPORTS ──────────────────────────────────────────────────────────────────

export async function getReports() {
  const { data, error } = await supabase
    .from("reports")
    .select(`*, generated_by:profiles(full_name)`)
    .order("generated_at", { ascending: false })
    .limit(100);
  if (error) raise(error.message);
  return (data || []).map(r => ({ ...r, generated_by_name: r.generated_by?.full_name }));
}

export async function generateReport(type, id, format) {
  const me = await myProfile();
  const year = new Date().getFullYear();
  const { count } = await supabase.from("reports").select("*", { count: "exact", head: true });
  const reportCode = `RPT-${year}-${String((count || 0) + 1).padStart(4, "0")}`;

  const chainResult = await verifyAuditChain();
  const evidenceItems = type === "case"
    ? await getEvidence({ case_id: id })
    : [await getEvidenceItem(id)];

  const record = {
    report_code: reportCode,
    case_id: type === "case" ? id : evidenceItems[0]?.case_id,
    evidence_id: type === "evidence" ? id : null,
    generated_by_id: me.id,
    report_format: format,
    generated_at: new Date().toISOString(),
    audit_chain_status: chainResult.status,
    integrity_status: evidenceItems.length ? (evidenceItems[0]?.last_verification_status || "UNVERIFIED") : "NO_EVIDENCE",
  };

  const { data, error } = await supabase.from("reports").insert(record).select().single();
  if (error) raise(error.message);

  await appendAudit("REPORT_GENERATED", type, id, { code: reportCode, format });

  const reportData = { source: "EvidenceChain · Supabase", ...record, author: me.full_name, evidence: evidenceItems, audit_chain: chainResult };
  const blob = format === "JSON"
    ? new Blob([JSON.stringify(reportData, null, 2)], { type: "application/json" })
    : _buildTextReport(reportData);

  return { blob, filename: `${reportCode}.${format.toLowerCase()}` };
}

function _buildTextReport(data) {
  const lines = [
    `EvidenceChain Report — ${data.report_code}`,
    `Generated: ${data.generated_at}`,
    `Author: ${data.author}`,
    `Audit Chain: ${data.audit_chain_status}`,
    "",
    "Evidence Items:",
    ...(data.evidence || []).map(e =>
      `  ${e.evidence_code} | ${e.original_filename} | ${e.last_verification_status || "UNVERIFIED"} | SHA256: ${e.sha256_hash}`
    ),
  ];
  return new Blob([lines.join("\n")], { type: "text/plain" });
}
