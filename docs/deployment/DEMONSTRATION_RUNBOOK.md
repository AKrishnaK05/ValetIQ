# ValetIQ controlled demonstration

Use a clean, reviewed integration checkout and the private disposable deployment in the [release candidate runbook](RELEASE_CANDIDATE_RUNBOOK.md). Phase 7 has not accepted a combined build. Historical results can be presented with their individual provenance.

Phase 7.1 restored visibility into Docker and identified existing ValetIQ and lakehouse workloads. Allocate a separate project and unused loopback ports for the rehearsal. The engineering and frontend approval gates remain open. [Recovery diagnostics](../reports/PHASE_07_1_RELEASE_RECOVERY_REPORT.md)

1. Start the core stack and seed a synthetic venue and staff account. Check readiness and verify the Guest QR resolves to that venue in a browser. Use a new synthetic vehicle registration.
2. In Command, select the venue and verify the matching ticket appears. Assign eligible Crew using the authorized workflow. Record the actual clients and distinct account roles.
3. In Crew, accept collection, inspect the vehicle and upload a synthetic image. Verify the photo is private, confirm receipt and parking, and verify Command and Guest agree with the authoritative state.
4. In Guest, request retrieval. In Crew, process the assigned retrieval through ready status. Display the pickup code privately and have assigned Crew complete handover. Verify terminal state and submit Guest feedback. Keep the code and credentials out of screenshots.
5. Reconcile the custody timeline in PostgreSQL and trace the same session's eligible events through the outbox, Kafka, Bronze, Silver and Gold. Record event IDs and sanitized receipt coordinates, publication time and counts. Inspect the authorized Data Platform surface and show the separately scoped warehouse analytics.
6. Present operational travel estimates and fractional expected arrivals only where the API supplies them. Present the corrected retrieval study and recorded simulation separately. Include the increase from about 362 to 987 seconds in surge collection wait. Show advisory results without automatic custody actions.
7. Show the reconciled CSV source and refresh procedure. Show a rendered Power BI report only after verifying it in Desktop. [Power BI guide](../../analytics/power_bi/POWER_BI_DASHBOARD_GUIDE.md)

For a reset, confirm the project name and root directory against the start log, then stop that project with the same Compose options. Keep its volumes and start a new uniquely named project for an empty stack. Preserve only scrubbed evidence and synthetic records for the demonstration.
