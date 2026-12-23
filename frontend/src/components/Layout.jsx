import PasswordDialog from "./PasswordDialog";
import { tour } from "../api/client";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import {
  Bell,
  BookOpen,
  Boxes,
  ChevronRight,
  CircleCheck,
  FileChartColumn,
  FolderClosed,
  History,
  LayoutDashboard,
  KeyRound,
  LogOut,
  Menu,
  Moon,
  PanelLeft,
  Search,
  ShieldCheck,
  Sun,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  Avatar,
  Brand,
  human,
  Modal,
  useData,
  matches,
  Query,
  Empty,
  FileIcon,
  person,
} from "./ui";

const routes = [
  ["/", "Dashboard", LayoutDashboard],
  ["/cases", "Cases", FolderClosed],
  ["/evidence", "Evidence vault", Boxes],
  ["/custody", "Chain of custody", History],
  ["/audit", "Audit trail", ShieldCheck],
  ["/reports", "Reports", FileChartColumn],
  ["/admin", "Users", Users],
  ["/how-it-works", "How it works", BookOpen],
];

function SearchBox({ close }) {
  const { data, waiting } = useData("/cases", "/evidence");
  const [q, setQ] = useState("");
  if (waiting) return waiting;
  const [cases, files] = data;
  const found = files
    .filter((f) =>
      matches(
        q,
        f.original_filename,
        f.case_number,
        f.evidence_code,
        f.sha256_hash,
        f.sha512_hash,
        f.source_device,
        f.description,
      ),
    )
    .slice(0, 3);
  const folders = cases
    .filter((c) => matches(q, c.title, c.case_number))
    .slice(0, 4);
  return (
    <>
      <Query
        value={q}
        set={setQ}
        placeholder="Search by filename, case, ID or hash"
      />
      <div className="search-list">
        {!folders.length && !found.length && (
          <Empty>No matching files or cases.</Empty>
        )}
        {found.map((f) => (
          <Link onClick={close} to={"/evidence/" + f.id} key={f.id}>
            <FileIcon name={f.original_filename} />
            <div>
              <strong>{f.original_filename}</strong>
              <small>
                {f.evidence_code} · {f.case_number}
              </small>
            </div>
          </Link>
        ))}
        {folders.map((c) => (
          <Link onClick={close} key={c.id} to={"/cases/" + c.id}>
            <span className="tile amber">
              <FolderClosed />
            </span>
            <div>
              <strong>{c.title}</strong>
              <small>{c.case_number}</small>
            </div>
          </Link>
        ))}
      </div>
    </>
  );
}

export default function Layout() {
  const { user, logout, hasRole } = useAuth();
  const [dark, setDark] = useState(
    () => !tour && localStorage.getItem("ec_theme") === "dark",
  );
  const [compact, setCompact] = useState(false),
    [mobile, setMobile] = useState(false),
    [modal, setModal] = useState("");
  const { pathname } = useLocation();
  const { data, refresh } = useData("/health", "/dashboard/stats");
  const [health, stats] = data || [];
  const issues = stats?.integrity_summary || {};
  const pending = issues.UNVERIFIED || 0,
    failed = (issues.GCM_AUTH_FAILED || 0) + (issues.MISMATCH || 0),
    broken = stats?.audit_chain.valid === false;
  const section = routes.find(
    ([url]) => url === "/" + pathname.split("/")[1],
  )?.[1];
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    if (!tour) localStorage.setItem("ec_theme", dark ? "dark" : "light");
  }, [dark]);
  useEffect(() => {
    setMobile(false);
    setModal("");
    window.scrollTo(0, 0);
    document.title = section + " · EvidenceChain";
    refresh();
  }, [pathname]);
  useEffect(() => {
    const key = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (!document.querySelector("dialog[open]")) setModal("search");
      }
      if (e.key === "Escape") setMobile(false);
    };
    window.addEventListener("keydown", key);
    const id = !tour && setInterval(refresh, 60000);
    return () => {
      window.removeEventListener("keydown", key);
      clearInterval(id);
    };
  }, []);
  const nav = (list) =>
    list
      .filter(([url]) => url !== "/admin" || hasRole("ADMIN"))
      .map(([url, title, Icon]) => (
        <NavLink
          key={url}
          to={url}
          title={title}
          end={url === "/"}
          onClick={() => setMobile(false)}
        >
          <Icon />
          <span>{title}</span>
        </NavLink>
      ));
  return (
    <div
      className={
        "shell" + (compact ? " compact" : "") + (mobile ? " mobile-open" : "")
      }
    >
      {mobile && (
        <button
          className="scrim"
          aria-label="Close navigation"
          onClick={() => setMobile(false)}
        />
      )}
      <aside>
        <div className="brand-row">
          <Link to="/">
            <Brand />
          </Link>
          <button
            aria-label="Close menu"
            className="mobile-only ico"
            onClick={() => setMobile(false)}
          >
            <X />
          </button>
        </div>
        <nav>
          <div className="caption">Workspace</div>
          {nav(routes.slice(0, 6))}
          <div className="caption">System</div>
          {nav(routes.slice(6))}
        </nav>
        <div className="side-end">
          <div className="side-status" title={health?.database_dialect}>
            <i className={health?.status === "ok" ? "online" : ""} />
            <span>
              {tour
                ? "Session active"
                : health?.status === "ok"
                  ? "System online"
                  : "Check connection"}
            </span>
          </div>
          <div className="profile">
            <Avatar name={user.full_name} />
            <div>
              <strong>{person(user.full_name)}</strong>
              <small>{human(user.role)}</small>
            </div>
            <button
              className="ico"
              onClick={() => logout()}
              title="Sign out"
              aria-label="Sign out"
            >
              <LogOut />
            </button>
          </div>
        </div>
      </aside>
      <div className="workspace">
        <header>
          <div className="inline-row">
            <button
              className="ico desktop-only"
              onClick={() => setCompact(!compact)}
              title="Toggle sidebar"
              aria-label="Toggle sidebar"
            >
              <PanelLeft />
            </button>
            <button
              className="ico mobile-only"
              onClick={() => setMobile(true)}
              aria-label="Menu"
            >
              <Menu />
            </button>
            <span className="crumb">
              <span>Workspace</span>
              <ChevronRight size={14} />
              <b>{section}</b>
            </span>
          </div>
          <div className="tools">
            <button
              className="ico"
              title="Change password"
              aria-label="Change password"
              onClick={() => setModal("password")}
            >
              <KeyRound />
            </button>
            <button
              className="search-toggle"
              aria-label="Search workspace"
              onClick={() => setModal("search")}
            >
              <Search size={17} />
              <span>Search cases and evidence</span>
              <kbd>Ctrl K</kbd>
            </button>
            <button
              className="ico"
              onClick={() => setDark(!dark)}
              aria-label="Switch theme"
              title="Switch theme"
            >
              {dark ? <Sun /> : <Moon />}
            </button>
            <button
              className="ico bell"
              onClick={() => {
                refresh();
                setModal("alerts");
              }}
              aria-label="Notifications"
              title="Notifications"
            >
              <Bell />
              {(pending > 0 || failed > 0 || broken) && <i />}
            </button>
          </div>
        </header>
        <main>
          <Outlet context={{ refresh }} />
        </main>
      </div>
      {modal === "password" && <PasswordDialog close={() => setModal("")} />}
      {modal === "search" && (
        <Modal title="Search workspace" onClose={() => setModal("")}>
          <SearchBox close={() => setModal("")} />
        </Modal>
      )}
      {modal === "alerts" && (
        <Modal title="Notifications" onClose={() => setModal("")}>
          <div className="stack">
            {broken && (
              <Link
                to="/audit"
                onClick={() => setModal("")}
                className="notice red"
              >
                Audit chain broken at entry #
                {stats.audit_chain.first_broken_index} →
              </Link>
            )}
            {failed > 0 && (
              <Link
                to="/evidence?status=failed"
                onClick={() => setModal("")}
                className="notice red"
              >
                {failed} stored files failed verification →
              </Link>
            )}
            {pending > 0 && (
              <Link
                to="/evidence?status=pending"
                onClick={() => setModal("")}
                className="notice amber"
              >
                Pending integrity checks ({pending}) →
              </Link>
            )}
            {!data ? (
              <p>Checking status…</p>
            ) : (
              !broken &&
              !failed &&
              !pending && (
                <p className="inline-row">
                  <CircleCheck />
                  No outstanding integrity checks.
                </p>
              )
            )}
          </div>
        </Modal>
      )}
    </div>
  );
}
