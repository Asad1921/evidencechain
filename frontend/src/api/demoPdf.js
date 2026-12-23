// Compact browser-only PDF for the classroom file. Production reports use ReportLab.
// Generate plain text streams with escaped literals, explicit page breaks and byte offsets.
export function reportPdf(r) {
  const lines = [];
  function line(text = "") {
    const ascii = String(text)
      .normalize("NFKD")
      .replace(/[^ -~]/g, " ");
    for (let i = 0; i < Math.max(1, ascii.length); i += 88)
      lines.push(ascii.slice(i, i + 88));
  }
  line(r.report_code + "   " + r.generated_at + "   " + r.author);
  line("Case " + r.case.case_number + "   " + r.case.title);
  line(
    "Case status   " +
      r.case.status +
      "    Audit chain   " +
      r.audit_chain_status +
      "    Integrity   " +
      r.integrity_status,
  );
  line(r.case.description || "");
  for (const item of r.evidence) {
    line();
    line(
      item.evidence_code +
        "   " +
        item.original_filename +
        "   " +
        item.file_size_bytes +
        " bytes",
    );
    line("Acquired   " + item.acquired_at + "   " + item.acquired_by_name);
    line(
      [
        item.source_device,
        item.acquisition_method,
        item.acquisition_location,
      ].join("   /   "),
    );
    line(item.description);
    line("Current custodian   " + (item.current_custodian_name || "Released"));
    line("Stored verification   " + item.check.status);
    line("SHA-256   " + item.sha256_hash);
    line("SHA-512   " + item.sha512_hash.slice(0, 64));
    line("          " + item.sha512_hash.slice(64));
    line("Custody timeline");
    for (const e of item.custody_events) {
      line(
        "  " +
          e.sequence_number +
          ". " +
          e.occurred_at +
          "   " +
          e.event_type +
          "   " +
          e.actor_name,
      );
      if (e.to_user_name) line("     Recipient   " + e.to_user_name);
      line("     " + e.reason);
      if (e.notes) line("     " + e.notes);
    }
    for (const n of item.examination_notes) {
      line("Examination   " + n.tool_name + "   " + (n.tool_version || ""));
      line(n.findings);
    }
  }
  const esc = (s) => s.replace(/[()\\]/g, "\\$&");
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
  ];
  const pages = [];
  while (lines.length) {
    const rows = lines.splice(0, 46);
    const content = [
      "0.04 0.20 0.22 rg 0 710 612 82 re f",
      "BT 1 1 1 rg /F2 19 Tf 46 748 Td (EvidenceChain    /    Evidence report) Tj ET",
      "BT 0.55 0.94 0.81 rg /F2 9 Tf 46 727 Td (INTEGRITY AND CHAIN OF CUSTODY) Tj ET",
      "BT 0.10 0.18 0.21 rg /F1 9.5 Tf 13 TL 46 683 Td",
      ...rows.map((s) => "(" + esc(s) + ") Tj T*"),
      "ET",
      "BT /F1 9 Tf 46 40 Td (EvidenceChain    /    Local session                                      Page " +
        (pages.length + 1) +
        ") Tj ET",
      "",
    ].join("\n");
    const page = objects.length + 1;
    pages.push(page + " 0 R");
    objects.push(
      "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents " +
        (page + 1) +
        " 0 R >>",
      "<< /Length " + content.length + " >>\nstream\n" + content + "endstream",
    );
  }
  objects[1] =
    "<< /Type /Pages /Count " +
    pages.length +
    " /Kids [" +
    pages.join(" ") +
    "] >>";
  let pdf = "%PDF-1.4\n",
    xref = "xref\n0 " + (objects.length + 1) + "\n0000000000 65535 f \n";
  objects.forEach((s, index) => {
    xref += String(pdf.length).padStart(10, "0") + " 00000 n \n";
    pdf += String(index + 1) + " 0 obj\n" + s + "\nendobj\n";
  });
  return new Blob(
    [
      pdf,
      xref,
      "trailer\n<< /Root 1 0 R /Size " +
        (objects.length + 1) +
        " >>\nstartxref\n" +
        pdf.length +
        "\n%%EOF\n",
    ],
    { type: "application/pdf" },
  );
}
