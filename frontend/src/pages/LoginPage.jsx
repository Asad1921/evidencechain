import { needsSetup } from "../api/client";
import { useEffect, useRef, useState } from "react";
import { Navigate } from "react-router-dom";
import {
  ArrowRight,
  Eye,
  EyeOff,
  KeyRound,
  LockKeyhole,
  Mail,
  RefreshCw,
  Shield,
  User,
  UserPlus,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { Notice } from "../components/ui";

// ── Animated particle canvas background ──────────────────────────────────────
function ParticleCanvas() {
  const ref = useRef(null);
  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas.getContext("2d");
    let raf;
    const resize = () => {
      canvas.width = canvas.offsetWidth;
      canvas.height = canvas.offsetHeight;
    };
    resize();
    window.addEventListener("resize", resize);

    const count = 56;
    const particles = Array.from({ length: count }, () => ({
      x: Math.random() * canvas.width,
      y: Math.random() * canvas.height,
      r: 1 + Math.random() * 2.2,
      vx: (Math.random() - 0.5) * 0.38,
      vy: (Math.random() - 0.5) * 0.38,
      a: 0.15 + Math.random() * 0.5,
    }));

    const draw = () => {
      ctx.clearRect(0, 0, canvas.width, canvas.height);

      // Connect nearby particles
      for (let i = 0; i < particles.length; i++) {
        for (let j = i + 1; j < particles.length; j++) {
          const dx = particles[i].x - particles[j].x;
          const dy = particles[i].y - particles[j].y;
          const dist = Math.sqrt(dx * dx + dy * dy);
          if (dist < 110) {
            ctx.beginPath();
            ctx.moveTo(particles[i].x, particles[i].y);
            ctx.lineTo(particles[j].x, particles[j].y);
            ctx.strokeStyle = `rgba(78,219,169,${0.12 * (1 - dist / 110)})`;
            ctx.lineWidth = 1;
            ctx.stroke();
          }
        }
      }

      particles.forEach((p) => {
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(78,219,169,${p.a})`;
        ctx.fill();

        p.x += p.vx;
        p.y += p.vy;
        if (p.x < 0 || p.x > canvas.width) p.vx *= -1;
        if (p.y < 0 || p.y > canvas.height) p.vy *= -1;
      });

      raf = requestAnimationFrame(draw);
    };
    draw();
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
    };
  }, []);
  return <canvas ref={ref} className="auth-particles" aria-hidden="true" />;
}

// ── Fingerprint SVG art (unchanged from original) ────────────────────────────
function Print() {
  return (
    <svg className="auth-print" viewBox="0 0 480 460" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id="ridge2" x1="0" x2=".65" y1=".1" y2="1">
          <stop stopColor="#397e78" />
          <stop offset=".48" stopColor="#61f5c1" />
          <stop offset="1" stopColor="#248f83" />
        </linearGradient>
      </defs>
      <g transform="rotate(24 240 230)" stroke="url(#ridge2)" strokeWidth="2.7" strokeLinecap="round">
        {Array.from({ length: 32 }, (_, i) => {
          const r = 7 + i * 5.1, points = [];
          for (let j = 0; j <= 170; j++) {
            const a = (j / 170) * Math.PI * 2,
              u = r * (1 + 0.08 * Math.cos(a * 3 + 0.4) + 0.04 * Math.sin(5 * a - r / 40));
            const x = 234 + u * Math.cos(a) + r * 0.11 * Math.sin(2 * a + 0.6) + r * 0.05,
              y = 230 + u * 1.16 * Math.sin(a) + r * 0.07 * Math.cos(3 * a);
            points.push([x.toFixed(2), y.toFixed(2)]);
          }
          return (
            <path key={i} opacity={1 - Math.pow(i / 34, 5)}
              d={"M" + points.join("L") + "Z"}
              strokeDasharray={i < 4 ? "27 6 55 9" : `${100 + (i % 5) * 28} 8 ${82 + i * 6} 6 ${i * 11 + 28} 9`}
              strokeDashoffset={i * 13}
            />
          );
        })}
      </g>
      <path stroke="#72e9c0" strokeWidth="2" d="M55 94V56H93 M387 56H425V94 M55 366V404H93 M387 404H425V366" />
      <path stroke="#83f7d1" opacity=".6" d="M19 245H461" />
      <circle cx="407" cy="245" r="4" fill="#95ffda" />
    </svg>
  );
}

// ── Tab pill ──────────────────────────────────────────────────────────────────
function TabBar({ tab, setTab }) {
  return (
    <div className="auth-tabs">
      <button
        type="button"
        className={"auth-tab" + (tab === "login" ? " active" : "")}
        onClick={() => setTab("login")}
      >
        <KeyRound size={15} />
        Sign in
      </button>
      <button
        type="button"
        className={"auth-tab" + (tab === "signup" ? " active" : "")}
        onClick={() => setTab("signup")}
      >
        <UserPlus size={15} />
        Sign up
      </button>
    </div>
  );
}

// ── Floating label input ──────────────────────────────────────────────────────
function FloatInput({ icon: Icon, label, name, type = "text", autoComplete, required, minLength, maxLength, defaultValue, readOnly, placeholder, trailingButton }) {
  const [focused, setFocused] = useState(false);
  const [hasValue, setHasValue] = useState(Boolean(defaultValue));
  return (
    <div className={"auth-field" + (focused ? " focused" : "") + (hasValue ? " has-value" : "")}>
      <div className="auth-field-icon"><Icon size={17} /></div>
      <input
        name={name}
        type={type}
        required={required}
        autoComplete={autoComplete}
        minLength={minLength}
        maxLength={maxLength}
        defaultValue={defaultValue}
        readOnly={readOnly}
        placeholder=" "
        onFocus={() => setFocused(true)}
        onBlur={(e) => { setFocused(false); setHasValue(Boolean(e.target.value)); }}
        onChange={(e) => setHasValue(Boolean(e.target.value))}
      />
      <label>{label}</label>
      {trailingButton && <div className="auth-field-trail">{trailingButton}</div>}
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────
export default function LoginPage() {
  const { user, login, loginWithEmail, signUpWithEmail, sendPasswordReset, notice } = useAuth();
  const first = needsSetup();

  const [tab, setTab] = useState("login");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [show, setShow] = useState(false);
  const [showSignup, setShowSignup] = useState(false);
  const [resetMode, setResetMode] = useState(false);
  const [animating, setAnimating] = useState(false);

  useEffect(() => { document.title = "Sign in · EvidenceChain"; }, []);

  if (user) return <Navigate to="/" replace />;

  const switchTab = (next) => {
    if (next === tab) return;
    setAnimating(true);
    setError("");
    setSuccess("");
    setResetMode(false);
    setTimeout(() => { setTab(next); setAnimating(false); }, 180);
  };

  async function handleLogin(e) {
    e.preventDefault();
    setBusy(true); setError("");
    const f = new FormData(e.currentTarget);
    const username = f.get("username")?.trim();
    const password = f.get("password");
    try {
      // Try direct backend login first; if username looks like email and fails,
      // fall back to Supabase email auth.
      if (username.includes("@")) {
        try { await loginWithEmail(username, password); return; } catch { /* fall through */ }
      }
      await login(username, password);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleSignup(e) {
    e.preventDefault();
    setBusy(true); setError(""); setSuccess("");
    const f = new FormData(e.currentTarget);
    const email = f.get("email")?.trim();
    const name = f.get("full_name")?.trim();
    const password = f.get("password");
    try {
      await signUpWithEmail(email, password, name);
      setSuccess("Account created! Check your email to confirm, then sign in.");
      switchTab("login");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleReset(e) {
    e.preventDefault();
    setBusy(true); setError(""); setSuccess("");
    const f = new FormData(e.currentTarget);
    try {
      await sendPasswordReset(f.get("email")?.trim());
      setSuccess("Password reset link sent — check your inbox.");
      setResetMode(false);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-shell">
      {/* ── Left panel ── */}
      <div className="auth-left">
        <ParticleCanvas />
        <div className="auth-left-inner">
          <div className="auth-brand">
            <div className="auth-brand-mark">
              <Shield size={22} />
            </div>
            <span>EvidenceChain</span>
          </div>
          <Print />
          <div className="auth-left-copy">
            <div className="auth-eyebrow">Digital forensics platform</div>
            <h1 className="auth-headline">
              Evidence integrity &amp;<br />chain of custody
            </h1>
            <p className="auth-subline">
              Cryptographically sealed evidence records with tamper-evident audit trails.
            </p>
            <div className="auth-left-badges">
              <span className="auth-pill">AES-256-GCM encrypted</span>
              <span className="auth-pill">HMAC-SHA256 audit chain</span>
              <span className="auth-pill">Role-based access control</span>
            </div>
          </div>
        </div>
      </div>

      {/* ── Right panel ── */}
      <div className="auth-right">
        <div className="auth-card">
          {/* Glowing orbs */}
          <div className="auth-glow auth-glow-1" aria-hidden="true" />
          <div className="auth-glow auth-glow-2" aria-hidden="true" />

          <div className="auth-card-inner">
            <div className="auth-card-header">
              <div className={"auth-icon-wrap" + (tab === "signup" ? " signup" : "")}>
                {tab === "signup" ? <UserPlus size={22} /> : <KeyRound size={22} />}
              </div>
              <div>
                <h2 className="auth-title">
                  {resetMode ? "Reset password" : tab === "signup" ? "Create account" : "Welcome back"}
                </h2>
                <p className="auth-subtitle">
                  {resetMode
                    ? "We'll send a reset link to your inbox."
                    : tab === "signup"
                    ? "Join your evidence workspace."
                    : "Sign in to your evidence workspace."}
                </p>
              </div>
            </div>

            {!resetMode && <TabBar tab={tab} setTab={switchTab} />}

            <div className={"auth-form-wrap" + (animating ? " slide-out" : " slide-in")}>
              {/* Notice from AuthContext (session expired, etc.) */}
              <Notice>{notice}</Notice>
              {success && <Notice>{success}</Notice>}
              <Notice error>{error}</Notice>

              {/* ── Password reset form ── */}
              {resetMode && (
                <form onSubmit={handleReset} className="auth-form">
                  <FloatInput icon={Mail} label="Email address" name="email" type="email" autoComplete="email" required />
                  <button type="submit" disabled={busy} className="auth-submit">
                    {busy ? <><RefreshCw size={16} className="spin" /> Sending…</> : <>Send reset link <ArrowRight size={16} /></>}
                  </button>
                  <button type="button" className="auth-link-btn" onClick={() => setResetMode(false)}>
                    ← Back to sign in
                  </button>
                </form>
              )}

              {/* ── Login form ── */}
              {!resetMode && tab === "login" && (
                <form onSubmit={handleLogin} className="auth-form">
                  <FloatInput
                    icon={User}
                    label={first ? "Username (admin)" : "Username or email"}
                    name="username"
                    autoComplete="username"
                    required
                    maxLength={128}
                    defaultValue={first ? "admin" : ""}
                    readOnly={first}
                  />
                  <FloatInput
                    icon={LockKeyhole}
                    label={first ? "Create password" : "Password"}
                    name="password"
                    type={show ? "text" : "password"}
                    autoComplete={first ? "new-password" : "current-password"}
                    required
                    minLength={first ? 8 : 1}
                    maxLength={128}
                    trailingButton={
                      <button
                        type="button"
                        className="auth-eye"
                        onClick={() => setShow(!show)}
                        aria-label={show ? "Hide password" : "Show password"}
                      >
                        {show ? <EyeOff size={16} /> : <Eye size={16} />}
                      </button>
                    }
                  />
                  {!first && (
                    <div className="auth-row-end">
                      <button type="button" className="auth-link-btn small" onClick={() => setResetMode(true)}>
                        Forgot password?
                      </button>
                    </div>
                  )}
                  <button type="submit" disabled={busy} className="auth-submit">
                    {busy ? <><RefreshCw size={16} className="spin" /> Signing in…</> : <>{first ? "Set up account" : "Sign in"} <ArrowRight size={16} /></>}
                  </button>
                </form>
              )}

              {/* ── Signup form ── */}
              {!resetMode && tab === "signup" && (
                <form onSubmit={handleSignup} className="auth-form">
                  <FloatInput icon={User} label="Full name" name="full_name" autoComplete="name" required maxLength={100} />
                  <FloatInput icon={Mail} label="Email address" name="email" type="email" autoComplete="email" required maxLength={150} />
                  <FloatInput
                    icon={LockKeyhole}
                    label="Password (8–128 characters)"
                    name="password"
                    type={showSignup ? "text" : "password"}
                    autoComplete="new-password"
                    required
                    minLength={8}
                    maxLength={128}
                    trailingButton={
                      <button
                        type="button"
                        className="auth-eye"
                        onClick={() => setShowSignup(!showSignup)}
                        aria-label={showSignup ? "Hide password" : "Show password"}
                      >
                        {showSignup ? <EyeOff size={16} /> : <Eye size={16} />}
                      </button>
                    }
                  />
                  <p className="auth-fine-print">
                    New accounts receive the <strong>Auditor</strong> role. An administrator promotes you to Investigator or Custodian.
                  </p>
                  <button type="submit" disabled={busy} className="auth-submit">
                    {busy ? <><RefreshCw size={16} className="spin" /> Creating account…</> : <>Create account <ArrowRight size={16} /></>}
                  </button>
                </form>
              )}
            </div>
          </div>
        </div>

        <p className="auth-footer">
          EvidenceChain · Namal InfoSec Suite · Module 21
        </p>
      </div>
    </div>
  );
}
