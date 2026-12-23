# EvidenceChain speaker guide

Sign in and open **How it works → Present** in the app or portable HTML. Use the arrow keys and Escape. Allow about 12 minutes, including the case review. Introduce each group member and the actual work they contributed.

| Slide | Time | What to explain |
| --- | --- | --- |
| 1 · Investigation question | 45 seconds | A log passed to an analyst could have changed. Which record identifies the people involved, and which operation checks the bytes? |
| 2 · System diagram | 1 minute | Trace the browser request through FastAPI and the processing services. Explain why file bytes and database metadata go to separate destinations. Follow the response back to the user. |
| 3 · Workflow | 1 minute | Walk from acquisition to the report. State which inputs and outputs are needed at every arrow. |
| 4 · Acquisition | 1 minute | Show the 42-byte sample. Explain hashes before encryption, the fresh nonce, associated evidence ID and the authentication tag. No secret values are needed. |
| 5 · Roles | 1 minute | Show the Add user role selector. An analyst records findings. An auditor reviews results and exports reports. The server checks roles even when the interface hides a button. |
| 6 · Audit | 1 minute | Each entry includes the previous hash. Changing a signed payload invalidates its recomputed hash. HMAC requires a separate server key. State the external checkpoint limitation. |
| 7 · Comparison | 1 minute | Both samples are the same size. Point to the one changed device digit, compare the digest prefixes, and explain why filename and length alone are insufficient. |
| 8 · Results | 1 minute | Open the sample report and test logs. Distinguish a candidate mismatch, failed storage authentication and a broken audit chain. |
| 9 · Case review | 4 minutes | Open CASE-2026-001 and explain that it is a fictional case. Show the two failed sign-ins and the seven-second interval. Trace the handover to the analyst, verify the incident brief, export the report and inspect the audit chain. |

For two presenters, split after slide 4. For three, split after slides 3 and 6. Keep the application signed in before sharing the screen and keep credentials, private configuration and sensitive data off-screen. Use the portable HTML file and synthetic sample report as a backup.

