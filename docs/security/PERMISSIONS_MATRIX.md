# Operational permissions

Platform administrators have explicit cross-venue authority. Other staff require a current active account, active venue membership, and the role shown below. Actions without a listed grant are denied. There is no separate shared-facility role.

| Resource and action | Role or credential | Relationship and constraints |
| --- | --- | --- |
| Business list and QR read | Platform admin, venue staff | Own venue for scoped accounts. Entrance lookup is public only for an enabled QR venue. |
| Business creation | Platform admin | Global provisioning. |
| Config, QR rotation/disable, override PIN configuration | Platform or business admin | Own venue unless platform role. PIN changes require a valid existing PIN when one is already configured and a reason. |
| Facility list and occupancy | Platform admin, owner, staff of an actively linked venue | Linked tenants receive aggregate counts. No customer, vehicle, or session IDs in facility responses. |
| Facility creation and bulk spaces | Platform admin, owning business admin, owning facility manager | Non-platform creation assigns the caller's business as owner. Existing unowned facilities are platform-administered. |
| Full space roster | Platform admin, business admin of the owning or an actively linked venue, owning facility manager | The roster includes bay location, vehicle size and occupancy status. Shared bay mutations still require management access. The December 6 hosted integration test retains the earlier denial expectation for linked business admins. |
| Business-facility link creation | Platform admin or owning business admin | Business admin can link their own business to their own facility. Platform grants cross-venue usage. Direct facility update, ownership-transfer and unlink endpoints are absent. |
| Session create | Public active venue QR, platform or business admin at desk | Desk operates in tenant scope. A visible ticket number is display only. |
| Staff session list and detail | Platform/business admin or associated valet | Venue-scoped admin. Valet history limited to sessions assigned to that valet. Unscoped historical contact names and phones are withheld. |
| Customer session, code, notifications, retrieval and feedback | Active bearer for that session | No other customer or session can be accessed. Completed session gives a limited feedback period. No customer completion authority. |
| Collection, parking and progress | Assigned valet | Own venue; collection may claim a pending task when eligible and under cap. Business/platform admin can report retrieval progression for an assigned task. |
| Overrides, retry, cancel, payment marking and credential recovery | Platform/business admin | Own venue as appropriate. Cancellation ends before collection. Slot override requires target active link and compatible free space. Emergency release and credential changes require venue PIN and reason. Payment records are local operational declarations. |
| Staff creation and roster | Platform/business admin | Business admin cannot grant platform role. Venue membership required for scoped accounts. No UI role-edit endpoint in this phase. |
| Assignment response, availability and GPS | Assigned valet or telemetry subject | Only eligible valets receive new assignments. A valet can pause new work while completing already assigned custody, and entering break or off duty turns off telemetry. Live locations stay inside venue operations. |
| Inspection photos | Assigned active collection valet uploads; platform/business admin or currently assigned valet reads | Only collection/parking uploads, bound to session files. Current authenticated authorization is required even for old URLs. |
| Reviews and tips | Customer ticket bearer | Completed own ticket. Tip recipient must have completed work on the ticket. |
| Analytics | Platform or business admin | Venue-specific metrics; shared occupancy comes only from active links and contains aggregate counts. |
| Intelligence | Platform/business admin; valet for generic retrieval ETA | Demand business identifier is scoped. Other inputs are scenario data. No new operational ML behavior. |
| WebSocket | Scoped admin, current valet, or customer bearer | Each uses an explicit scope and a single-use protocol ticket. Established scope is rechecked at most every 3 seconds under healthy dependencies. |
