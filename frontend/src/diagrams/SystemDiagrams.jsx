import {
  ArrowRight,
  Check,
  Database,
  FileOutput,
  FileText,
  Fingerprint,
  Hash,
  History,
  KeyRound,
  Laptop,
  ScanLine,
  Server,
  ShieldCheck,
  X,
} from "lucide-react";

function Flow({ steps }) {
  return (
    <div className="flow">
      {steps.map(([Icon, label, description], i) => (
        <div className="flow-part" key={label}>
          {i > 0 && <ArrowRight className="connector" />}
          <div>
            <Icon />
            <strong>{label}</strong>
            <p>{description}</p>
          </div>
        </div>
      ))}
    </div>
  );
}
export function SystemDiagram() {
  return (
    <div className="stack">
      <Flow
        steps={[
          [Laptop, "React + Vite", "Collect the file and case details."],
          [Server, "FastAPI", "Check the session, role and input."],
          [Fingerprint, "Processing", "Hash, encrypt and log the event."],
          [
            Database,
            "Storage",
            "Save metadata in PostgreSQL and ciphertext in the vault.",
          ],
        ]}
      />
      <div className="return-path">
        <ArrowRight />
        <span>
          The API returns the record ID, hashes and custody timeline to the
          browser.
        </span>
      </div>
    </div>
  );
}
export function Workflow() {
  return (
    <Flow
      steps={[
        [FileText, "Acquire", "Identify the source and collector."],
        [Hash, "Hash", "Calculate both digests before encryption."],
        [History, "Log custody", "Record handovers, access and findings."],
        [ShieldCheck, "Verify", "Check the tag and compare hashes."],
        [FileOutput, "Report", "Export results and history as PDF or JSON."],
      ]}
    />
  );
}
export function Compare() {
  const examples = [
    [
      "Original",
      "WS-07",
      "60a65c1d5874f9e3681af03eddb31d6a70f63af3e0d6176776b9bf40907144ec",
      "Matches the record",
      "mint",
      Check,
    ],
    [
      "Changed copy",
      "WS-08",
      "131f8cb6eaa92f977158c329a0cb6abccec51fd7a39e934c84ec5a1a8c8806f2",
      "Hash mismatch",
      "red",
      X,
    ],
  ];
  return (
    <div className="comparison">
      {examples.map(([name, device, hash, outcome, tone, Icon]) => (
        <div key={device}>
          <small>{name} · 42 bytes</small>
          <strong>Device {device}</strong>
          <div className="hash-sample">
            <small>SHA-256</small>
            <code>{hash}</code>
          </div>
          <span className={"badge " + tone}>
            <Icon />
            {outcome}
          </span>
        </div>
      ))}
    </div>
  );
}
export function FactRows({ rows }) {
  return (
    <dl className="fact-rows">
      {rows.map(([heading, text]) => (
        <div key={heading}>
          <dt>{heading}</dt>
          <dd>{text}</dd>
        </div>
      ))}
    </dl>
  );
}

export const lessons = [
  [
    "EvidenceChain",
    "Who handled the file, and did its contents change?",
    <FactRows
      rows={[
        [
          "The case",
          "An evidence custodian transfers a workstation log to an analyst.",
        ],
        [
          "The question",
          "Does the analyst’s copy still contain the exact bytes that the custodian collected?",
        ],
        [
          "The record",
          "The timeline identifies each handover. A new hash comparison checks the copy.",
        ],
      ]}
    />,
  ],
  ["System architecture", "How a file reaches the vault", <SystemDiagram />],
  ["Evidence workflow", "From acquisition to a forensic report", <Workflow />],
  [
    "Input and processing",
    "What happens to a 42-byte log?",
    <FactRows
      rows={[
        [
          "Input",
          "The custodian registers original.txt, a read-only export from workstation WS-07, under case CASE-2026-002.",
        ],
        [
          "Fingerprints",
          "Python hashlib calculates SHA-256 and SHA-512 from the original bytes. Both digests become reference values.",
        ],
        [
          "Encrypted storage",
          "PyCA encrypts the file with AES-256-GCM, a fresh 12-byte nonce and the evidence ID as associated data.",
        ],
        [
          "Output",
          "The vault stores ciphertext and its tag. The evidence record shows the collector, digests and first event. Verification is pending.",
        ],
      ]}
    />,
  ],
  [
    "Role-based access",
    "Who can perform each action?",
    <FactRows
      rows={[
        [
          "Administrator",
          "Manages users and can perform every evidence operation.",
        ],
        [
          "Investigator",
          "Opens cases, registers evidence, transfers custody and records examinations.",
        ],
        [
          "Custodian",
          "Registers, stores, transfers and releases evidence. Cannot log examination findings.",
        ],
        [
          "Analyst",
          "Downloads working copies and records access and findings. Cannot transfer custody.",
        ],
        [
          "Auditor",
          "Inspects metadata, verifies integrity and exports reports. Cannot download evidence or change custody.",
        ],
      ]}
    />,
  ],
  [
    "Audit trail",
    "How a changed entry is detected",
    <div className="stack">
      <Flow
        steps={[
          [History, "Previous hash", "Link to the preceding entry."],
          [Hash, "Entry hash", "Hash the event fields and link with SHA-256."],
          [
            KeyRound,
            "HMAC",
            "Authenticate the hash with a separate server key.",
          ],
          [
            ScanLine,
            "Chain check",
            "Recompute each link and flag the first failure.",
          ],
        ]}
      />
      <p>
        The team can inspect the first broken link. An external checkpoint would
        also help detect removal of the newest entries.
      </p>
    </div>,
  ],
  [
    "Comparison test",
    "One changed byte, two different digests",
    <div className="stack">
      <Compare />
      <p>
        The candidate check compares both hashes. The stored file and its status
        stay unchanged.
      </p>
    </div>,
  ],
  [
    "Verification results",
    "What the examiner can verify",
    <FactRows
      rows={[
        [
          "Stored file",
          "The system authenticates the stored file and checks both digests before marking it Verified.",
        ],
        [
          "Damaged data",
          "When a test changed one byte of the encrypted file, authentication failed. The API blocked the download with HTTP 409.",
        ],
        [
          "Audit history",
          "When a test altered entry 2, verification identified it as the first broken link and flagged subsequent entries.",
        ],
        [
          "Report",
          "The PDF and JSON exports include a fresh check, the timeline and audit status. The report digest covers the structured content.",
        ],
      ]}
    />,
  ],
  [
    "Case review",
    "From a sign-in alert to an audit report",
    <FactRows
      rows={[
        [
          "Acquisition",
          "The custodian registers an authentication log, a terminal capture and an incident memo under CASE-2026-001.",
        ],
        [
          "Handover",
          "The custody record identifies who transferred the log, who received it and why the analyst needed access.",
        ],
        [
          "Finding",
          "The analyst finds two failed sign-ins seven seconds apart. Both came from the same address. The log alone cannot establish who initiated them.",
        ],
        [
          "Review",
          "A reviewer can compare the file hashes, trace the handover and check the audit chain in the exported report.",
        ],
      ]}
    />,
  ],
];
