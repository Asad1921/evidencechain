import { useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  Boxes,
  CalendarDays,
  ChevronRight,
  FolderClosed,
  FolderPlus,
  UserPlus,
  History,
  ShieldAlert,
  ShieldCheck,
  ScanLine,
} from "lucide-react";
import {
  canWrite,
  EvidenceTable,
  Register,
  Title,
  useData,
} from "../components/ui";
import { useAuth } from "../context/AuthContext";

const cards = [
  ["evidence", "Total evidence", "evidence_items", Boxes, "mint", "/evidence"],
  ["cases", "Total cases", "cases", FolderClosed, "blue", "/cases"],
  ["events", "Custody events", "custody_events", History, "purple", "/custody"],
  [
    "checks",
    "Integrity checks",
    "checks",
    ScanLine,
    "amber",
    "/custody?event=VERIFIED",
  ],
];

function curve(points) {
  return points
    .map(([x, y], i) => {
      if (!i) return `M${x},${y}`;
      const [px, py] = points[i - 1],
        m = (px + x) / 2;
      return `C${m},${py} ${m},${y} ${x},${y}`;
    })
    .join(" ");
}
function Spark({ values, id }) {
  const max = Math.max(...values, 1);
  const path = curve(
    values.map((n, i) => [
      (i * 100) / (values.length - 1),
      31 - (27 * n) / max,
    ]),
  );
  return (
    <svg
      className="spark"
      viewBox="0 0 100 36"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={id} x1="0" x2="0" y1="0" y2="1">
          <stop stopColor="currentColor" stopOpacity=".24" />
          <stop offset="1" stopColor="currentColor" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={path + " L100,36H0Z"} fill={`url(#${id})`} />
      <path
        d={path}
        stroke="currentColor"
        fill="none"
        strokeWidth="2.1"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}
function Activity({ activity }) {
  const [range, setRange] = useState(7),
    [hover, setHover] = useState(null);
  const rows = activity.slice(-range);
  const max =
    4 * Math.max(1, Math.ceil(Math.max(...rows.map((r) => r.events)) / 4));
  const x = (i) => (i * 100) / (rows.length - 1),
    y = (n) => 100 - (100 * n) / max;
  const when = (row) =>
    new Date(row.date + "T12:00:00Z").toLocaleDateString("en-US", {
      timeZone: "UTC",
      month: "short",
      day: "numeric",
    });
  const focus = hover !== null ? rows[hover] : null;
  return (
    <section className="panel activity pad">
      <div className="row-between">
        <h2>Custody activity</h2>
        <label className="range">
          <CalendarDays size={15} />
          <select
            aria-label="Activity date range"
            value={range}
            onChange={(e) => {
              setHover(null);
              setRange(Number(e.target.value));
            }}
          >
            {[7, 14, 30].map((n) => (
              <option key={n} value={n}>
                Last {n} days
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="legend">
        <span>
          <i />
          Custody events
        </span>
        <span>
          <i />
          Integrity checks
        </span>
      </div>
      <div
        className={"chart range-" + range}
        onMouseLeave={() => setHover(null)}
        onBlur={() => setHover(null)}
      >
        {[0, 1, 2, 3, 4].map((i) => (
          <div className="gridline" key={i} style={{ top: i * 25 + "%" }}>
            <span>{max - (i * max) / 4}</span>
          </div>
        ))}
        <svg
          preserveAspectRatio="none"
          viewBox="0 0 600 160"
          aria-hidden="true"
        >
          <defs>
            <linearGradient id="wash" x1="0" x2="0" y1="0" y2="1">
              <stop stopColor="var(--green)" stopOpacity=".2" />
              <stop offset="1" stopColor="var(--green)" stopOpacity=".01" />
            </linearGradient>
          </defs>
          {["events", "checks"].map((key) => {
            const d = curve(rows.map((r, i) => [x(i) * 6, y(r[key]) * 1.6]));
            return (
              <g key={key}>
                {key === "events" && (
                  <path d={d + " L600,160H0Z"} fill="url(#wash)" />
                )}
                <path
                  d={d}
                  stroke={key === "events" ? "var(--green)" : "var(--indigo)"}
                  strokeWidth="2.6"
                  fill="none"
                  vectorEffect="non-scaling-stroke"
                />
              </g>
            );
          })}
        </svg>
        {rows.map((r, i) => (
          <div className="chart-day" key={r.date} style={{ left: x(i) + "%" }}>
            {(range === 7 ||
              (i % Math.ceil(range / 5) === 0 && i < range - 2) ||
              i === range - 1) && <small>{when(r)}</small>}
            <button
              aria-label={`${when(r)} UTC, ${r.events} custody events, ${r.checks} integrity checks`}
              style={{ width: 100 / (range - 1) + "%" }}
              onMouseEnter={() => setHover(i)}
              onClick={() => setHover(i)}
              onFocus={() => setHover(i)}
            />
            {(range === 7 || hover === i) &&
              ["events", "checks"].map((k) => (
                <i
                  key={k}
                  style={{
                    top: y(r[k]) + "%",
                    borderColor:
                      k === "events" ? "var(--green)" : "var(--indigo)",
                  }}
                />
              ))}
          </div>
        ))}
        {focus && (
          <div
            className="chart-tip"
            style={{ left: `clamp(0px, ${x(hover)}% - 76px, 100% - 148px)` }}
          >
            <strong>{when(focus)} · UTC</strong>
            <br />
            {focus.events} custody events
            <br />
            {focus.checks} integrity checks
          </div>
        )}
      </div>
    </section>
  );
}

function Integrity({ stats }) {
  const { MATCH, UNVERIFIED, MISMATCH, GCM_AUTH_FAILED } =
    stats.integrity_summary;
  const n = stats.counts.evidence_items,
    chain = stats.audit_chain;
  const groups = [
    ["Verified", MATCH, "var(--green)"],
    ["Pending", UNVERIFIED, "#f4ac38"],
    ["Failed", MISMATCH + GCM_AUTH_FAILED, "#ee6868"],
  ];
  const Icon = chain.valid ? ShieldCheck : ShieldAlert;
  let offset = 0;
  return (
    <section className="panel integrity pad">
      <h2>Evidence integrity</h2>
      <div className="ring-body">
        <div className="donut">
          <svg viewBox="0 0 120 120" aria-hidden="true">
            {!n && <circle cx="60" cy="60" r="52" stroke="var(--line)" />}
            {groups.map(([title, count, color]) => {
              const amount = n ? (100 * count) / n : 0,
                pos = offset;
              offset += amount;
              return (
                count > 0 && (
                  <circle
                    key={title}
                    cx="60"
                    cy="60"
                    r="52"
                    stroke={color}
                    pathLength="100"
                    strokeDasharray={`${amount === 100 ? 100 : amount * 0.984} 100`}
                    strokeDashoffset={-pos}
                  />
                )
              );
            })}
          </svg>
          <div>
            <strong>{n ? Math.round((100 * MATCH) / n) + "%" : "—"}</strong>
            <small>Verified</small>
          </div>
        </div>
        <div className="ring-list">
          {groups.map(([title, count, color]) => (
            <Link to={"/evidence?status=" + title.toLowerCase()} key={title}>
              <i style={{ background: color }} />
              {title}
              <b>{count}</b>
            </Link>
          ))}
        </div>
      </div>
      <Link
        className={"chain-link " + (chain.valid ? "mint" : "red")}
        to="/audit"
      >
        <Icon size={19} />
        <strong>
          {chain.valid ? "Audit chain valid" : "Audit chain broken"}
        </strong>
        <ChevronRight size={16} />
      </Link>
    </section>
  );
}

export default function DashboardPage() {
  const { hasRole } = useAuth();
  const { data, waiting } = useData("/dashboard/stats", "/evidence");
  if (waiting) return waiting;
  const [stats, files] = data;
  return (
    <div className="stack dashboard">
      <Title
        title="Dashboard"
        desc="Evidence integrity and custody activity across all cases."
      >
        {hasRole("ADMIN") && (
          <Link to="/admin?new=1" className="btn">
            <UserPlus /> Add user
          </Link>
        )}
        {hasRole(...canWrite) && (
          <Link className="btn" to="/cases?new=1">
            <FolderPlus />
            New case
          </Link>
        )}
        <Register />
      </Title>
      <div className="metrics">
        {cards.map(([key, label, total, Icon, color, url]) => {
          const values = stats.activity.slice(-7).map((row) => row[key]),
            count = values.reduce((a, b) => a + b, 0);
          return (
            <Link key={key} className="panel metric" to={url}>
              <div className="inline-row">
                <span className={"tile " + color}>
                  <Icon />
                </span>
                {label}
              </div>
              <strong>{stats.counts[total].toLocaleString()}</strong>
              <small>
                <b>+{count}</b> last 7 days
              </small>
              <div className={color}>
                <Spark values={values} id={"mini-" + key} />
              </div>
            </Link>
          );
        })}
      </div>
      <div className="analytics">
        <Activity activity={stats.activity} />
        <Integrity stats={stats} />
      </div>
      <section className="panel">
        <div className="panel-heading">
          <h2>Recent evidence</h2>
          <Link className="link" to="/evidence">
            View all <ArrowRight size={16} />
          </Link>
        </div>
        <EvidenceTable items={files.slice(0, 3)} />
      </section>
    </div>
  );
}
