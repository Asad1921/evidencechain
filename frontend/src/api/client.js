/**
 * client.js — API layer, now backed by Supabase instead of FastAPI.
 *
 * All components import from here exactly as before. We just forward every
 * call to supabaseApi.js which talks directly to Supabase Auth + Database.
 *
 * The `tour` / showcase mode (offline classroom demo) still works unchanged.
 */

import { createDemo } from "./demo";
import * as api from "./supabaseApi";

// ── Showcase / offline demo mode ──────────────────────────────────────────────
export const tour = import.meta.env.MODE === "showcase";
const demo = tour ? createDemo(window.labRecords) : null;
export const needsSetup = () => Boolean(demo && demo.firstUse());

// ── Token helpers (kept for AuthContext compatibility) ────────────────────────
// Supabase manages its own session; these are only used by the demo mode
// and the legacy ProtectedRoute loading state.
export function getStoredToken() {
  if (tour) return demo.signedIn();
  // Return a truthy value if Supabase has an active session (checked async in AuthContext)
  return sessionStorage.getItem("sb_session_active") || null;
}

export function setStoredToken(token) {
  if (tour) { if (!token) demo.logout(); return; }
  if (token) {
    sessionStorage.setItem("sb_session_active", "1");
  } else {
    sessionStorage.removeItem("sb_session_active");
  }
}

// ── Main request router ───────────────────────────────────────────────────────
export async function apiRequest(path, { method = "GET", body, isFormData = false } = {}) {
  if (tour) return demo.request(path, method, body);

  // Strip query string for routing
  const [route, queryStr] = path.split("?");
  const params = new URLSearchParams(queryStr || "");
  const parts = route.split("/").filter(Boolean); // e.g. ["auth","me"]
  const [area, uid, action] = parts;

  // ── Auth ──────────────────────────────────────────────────────────────────
  if (area === "auth") {
    if (uid === "login")           return api.authLogin(body.username, body.password);
    if (uid === "register")        return api.authRegister(body.email, body.password, body.full_name);
    if (uid === "me")              return api.authMe();
    if (uid === "change-password") return api.authChangePassword(body.current_password, body.new_password);
    if (uid === "login-supabase")  return api.authMe(); // already signed in via Supabase
  }

  // ── Health ────────────────────────────────────────────────────────────────
  if (area === "health") return api.getHealth();

  // ── Dashboard ─────────────────────────────────────────────────────────────
  if (area === "dashboard") {
    if (uid === "stats")   return api.getDashboardStats();
    if (uid === "custody") return api.getDashboardCustody();
  }

  // ── Cases ─────────────────────────────────────────────────────────────────
  if (area === "cases") {
    if (method === "GET")    return uid ? api.getCase(uid) : api.getCases();
    if (method === "POST")   return uid
      ? api.updateCaseStatus(uid, body.status)      // PATCH /cases/:id/status
      : api.createCase(body);
    if (method === "PUT" || method === "PATCH") {
      if (action === "status") return api.updateCaseStatus(uid, body.status);
      return api.updateCase(uid, body);
    }
  }

  // ── Evidence ──────────────────────────────────────────────────────────────
  if (area === "evidence") {
    if (method === "GET" && !action) {
      if (uid) return api.getEvidenceItem(uid);
      const filters = {};
      if (params.get("case_id")) filters.case_id = params.get("case_id");
      if (params.get("status"))  filters.status  = params.get("status");
      return api.getEvidence(filters);
    }
    if (!uid && method === "POST")           return api.registerEvidence(body);
    if (action === "verify")                 return api.verifyEvidence(uid);
    if (action === "verify-copy")            return api.verifyEvidence(uid);
    if (action === "download")               return api.downloadEvidence(uid);
    if (action === "transfer" || action === "custody") return api.transferCustody(uid, body);
  }

  // ── Custody ───────────────────────────────────────────────────────────────
  if (area === "custody") return api.getCustodyEvents(params.get("evidence_id") ? { evidence_id: params.get("evidence_id") } : {});

  // ── Audit ─────────────────────────────────────────────────────────────────
  if (area === "audit") {
    if (uid === "verify") return api.verifyAuditChain();
    const page = parseInt(params.get("page") || "0");
    const limit = parseInt(params.get("limit") || "50");
    return api.getAuditEntries(page, limit);
  }

  // ── Users ─────────────────────────────────────────────────────────────────
  if (area === "users") {
    if (uid === "directory") return api.getUserDirectory();
    if (method === "GET")    return api.getUsers();
    if (method === "POST")   return api.createUser(body);
    if (method === "PUT" || method === "PATCH") return api.updateUser(uid, body);
  }

  // ── Reports ───────────────────────────────────────────────────────────────
  if (area === "reports") {
    if (method === "GET" && !uid) return api.getReports();
    // GET /reports/:type/:id?format=PDF
    const format = params.get("format") || "PDF";
    return api.generateReport(area === "reports" && uid ? uid : "case", action || uid, format);
  }

  throw new Error(`[EvidenceChain] Unhandled route: ${method} ${path}`);
}

// ── Blob download helper ──────────────────────────────────────────────────────
export async function downloadBlob(path, fallbackFilename) {
  if (tour) {
    const { blob, filename } = await demo.request(path, "GET");
    _saveBlob(blob, filename || fallbackFilename);
    return { filename };
  }

  const [route, queryStr] = path.split("?");
  const params = new URLSearchParams(queryStr || "");
  const parts = route.split("/").filter(Boolean);
  const [area, uid, action] = parts;

  let blob, filename;

  if (area === "evidence" && action === "download") {
    const result = await api.downloadEvidence(uid);
    blob = result.blob;
    filename = result.filename;
  } else if (area === "reports") {
    const format = params.get("format") || "PDF";
    const result = await api.generateReport(uid, action, format);
    blob = result.blob;
    filename = result.filename;
  } else {
    throw new Error(`downloadBlob: unknown path ${path}`);
  }

  _saveBlob(blob, filename || fallbackFilename);
  return { filename };
}

function _saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}
