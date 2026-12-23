import { useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, Maximize2, Minimize2 } from "lucide-react";
import { Title } from "../components/ui";
import { lessons } from "../diagrams/SystemDiagrams";

export default function HowItWorksPage() {
  const [page, setPage] = useState(0),
    [full, setFull] = useState(false);
  const [section, title, content] = lessons[page];
  const change = (i) => setPage(Math.min(lessons.length - 1, Math.max(0, i)));
  useEffect(() => {
    const key = (e) => {
      if (
        document.querySelector("dialog[open]") ||
        e.target.tagName === "SELECT"
      )
        return;
      if (e.key === "ArrowRight") change(page + 1);
      if (e.key === "ArrowLeft") change(page - 1);
      if (e.key === "Escape") setFull(false);
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [page]);
  return (
    <div className={"stack guide" + (full ? " present" : "")}>
      <Title
        title="How it works"
        desc="System architecture, evidence handling and verification."
      >
        <button className="btn primary" onClick={() => setFull(!full)}>
          {full ? <Minimize2 /> : <Maximize2 />}
          {full ? "Exit presentation" : "Present"}
        </button>
      </Title>
      <section className="panel lesson">
        <div className="lesson-head">
          <div>
            <span className="eyebrow">
              {page === 0
                ? "EvidenceChain  /  Digital forensics"
                : "EvidenceChain  /  " + section}
            </span>
            <h2>{title}</h2>
          </div>
          <span>{String(page + 1).padStart(2, "0")}</span>
        </div>
        <div className="lesson-body" aria-live="polite">
          {content}
        </div>
        <div className="lesson-nav">
          <button
            className="btn"
            disabled={!page}
            onClick={() => change(page - 1)}
          >
            <ArrowLeft />
            Back
          </button>
          <select
            value={page}
            aria-label="Presentation slide"
            onChange={(e) => change(+e.target.value)}
          >
            {lessons.map(([s], i) => (
              <option value={i} key={s}>
                {i + 1} / {lessons.length} · {s}
              </option>
            ))}
          </select>
          <button
            className="btn"
            onClick={() => change(page === lessons.length - 1 ? 0 : page + 1)}
          >
            {page === lessons.length - 1 ? "Restart" : "Next"}
            <ArrowRight />
          </button>
        </div>
      </section>
    </div>
  );
}
