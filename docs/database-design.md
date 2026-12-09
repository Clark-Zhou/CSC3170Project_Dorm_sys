# Database Design

- The seven tables below are defined in [schema.sql](../backend/schema.sql).
- The application enables SQLite foreign key enforcement on each connection.
- All foreign keys use `ON DELETE RESTRICT` to protect referenced rows. Referenced keys are stable and use SQLite's default `ON UPDATE NO ACTION`.

## Scope and Business Assumptions

- A student can register before receiving a room. Initial room assignments and utility bills are imported during setup. The portal displays recorded payment status.
- Occupancy is derived from current assignments. A pending move leaves the student's assignment intact, and approval is the operation that moves the student.
- A maintenance report starts in the student's current room. Bills and maintenance reports retain their original room after a move.

The schema separates accounts, buildings, and rooms from assignments and transaction records. Each building code and account profile is stored once. Occupancy, vacancy, and bill totals are calculated from their source records, so updates do not require synchronizing stored totals.

## Table 1. Accounts

`accounts` stores login credentials and profile information for students and administrators.

| Attribute | Type | Constraint | Purpose |
| --- | --- | --- | --- |
| `id` | `INTEGER` | Primary key | Stable account identifier used by other tables. |
| `username` | `TEXT` | Required, nonempty, trimmed, unique with `COLLATE NOCASE` | Sign-in name. |
| `password_hash` | `TEXT` | Required, nonblank | Stores the salted password hash. |
| `full_name` | `TEXT` | Required, nonblank | Name shown in the portal. |
| `phone` | `TEXT` | Optional | Contact number. Text preserves leading zeros and a leading plus sign. |
| `role` | `TEXT` | Required, either `student` or `administrator` | Role checked by the server when authorizing actions. |

**Design rationale.** Both roles need the same credentials and profile fields, so they share one table. Other tables use the account ID as a reference. Updating a name or phone number requires changing only the account record.

## Table 2. Buildings

`buildings` stores the identifiers shown for dormitory buildings.

| Attribute | Type | Constraint | Purpose |
| --- | --- | --- | --- |
| `id` | `INTEGER` | Primary key | Identifies the building in room records. |
| `code` | `TEXT` | Required, nonblank, unique | Building code shown to users, such as `B1`. |

**Design rationale.** A building can contain many rooms. Storing the building code once keeps those rooms grouped under a single building record.

## Table 3. Rooms

`rooms` stores each room's location and bed capacity.

| Attribute | Type | Constraint | Purpose |
| --- | --- | --- | --- |
| `id` | `INTEGER` | Primary key | Stable room identifier referenced by assignments, requests, and bills. |
| `building_id` | `INTEGER` | Required, foreign key to `buildings.id` | Identifies the room's building. |
| `number` | `TEXT` | Required, nonblank, unique within `building_id` | Room label shown to users. |
| `capacity` | `INTEGER` | Required, positive | Maximum number of occupants. |

**Design rationale.** Every room belongs to one building. A composite unique constraint allows the same room number in different buildings. The room stores its capacity, and the application derives occupancy and free beds from current assignments. A trigger prevents reducing capacity below current occupancy.

## Table 4. Current Assignments

`current_assignments` stores the current room of each assigned student.

| Attribute | Type | Constraint | Purpose |
| --- | --- | --- | --- |
| `student_id` | `INTEGER` | Primary key and foreign key to `accounts.id` | Identifies the student holding the assignment. |
| `room_id` | `INTEGER` | Required, foreign key to `rooms.id` | Identifies the student's current room. |

**Design rationale.** A student can register before receiving a room. Using the student ID as the primary key gives each student zero or one current assignment, while a room can have several assignments. An index on `room_id` supports occupancy and roommate lookups. Triggers prevent new assignments and moves from exceeding capacity.

## Table 5. Room Change Requests

`room_change_requests` records a student's requested move and its decision.

| Attribute | Type | Constraint | Purpose |
| --- | --- | --- | --- |
| `id` | `INTEGER` | Primary key | Identifies the request for tracking and approval. |
| `student_id` | `INTEGER` | Required, foreign key to `accounts.id` | Identifies the applicant. |
| `source_room_id` | `INTEGER` | Required, foreign key to `rooms.id` | Records the student's room when the request was submitted. |
| `target_room_id` | `INTEGER` | Required, foreign key to `rooms.id`, must differ from `source_room_id` | Records the requested room. |
| `status` | `TEXT` | Required, defaults to `pending`, also allows `approved` and `rejected` | Tracks the decision state. |
| `created_at` | `TEXT` | Required, defaults to `CURRENT_TIMESTAMP` | Records when the request was created. |
| `decided_by` | `INTEGER` | Foreign key to `accounts.id`, required once decided | Identifies the administrator who made the decision. |
| `decided_at` | `TEXT` | Required once decided | Records when the decision was made. |

**Design rationale.** Keeping requests separate from assignments lets a student retain their current room while a request is pending and preserves the original route after a move. Each student can have multiple past requests, with a partial unique index allowing at most one pending request. The two decision fields are empty while the request is pending. The server checks the approver's role and updates the decision and assignment in one transaction on approval.

## Table 6. Bills

`bills` stores utility charges and payment status for a student, room, and billing period.

| Attribute | Type | Constraint | Purpose |
| --- | --- | --- | --- |
| `id` | `INTEGER` | Primary key | Identifies an individual bill. |
| `student_id` | `INTEGER` | Required, foreign key to `accounts.id` | Identifies the billed student. |
| `room_id` | `INTEGER` | Required, foreign key to `rooms.id` | Identifies the room where the charges were incurred. |
| `billing_period` | `TEXT` | Required, `YYYY-MM` with month 01–12 | Identifies the billing month. |
| `water_fee_cents` | `INTEGER` | Required, nonnegative | Water charge in cents. |
| `electricity_fee_cents` | `INTEGER` | Required, nonnegative | Electricity charge in cents. |
| `status` | `TEXT` | Required, defaults to `unpaid`, also allows `paid` | Records payment status. |

**Design rationale.** A student can have multiple bills over time. A composite unique constraint allows one bill per student, room, and period. The direct room reference preserves the original billing location after a move. Integer cents keep the stored amounts exact, and the query adds the two charges to display the total.

## Table 7. Maintenance Requests

`maintenance_requests` records reported issues and their progress.

| Attribute | Type | Constraint | Purpose |
| --- | --- | --- | --- |
| `id` | `INTEGER` | Primary key | Identifies the report throughout processing. |
| `student_id` | `INTEGER` | Required, foreign key to `accounts.id` | Identifies the student who submitted the report. |
| `room_id` | `INTEGER` | Required, foreign key to `rooms.id` | Identifies the room where the issue was reported. |
| `issue` | `TEXT` | Required, nonempty, trimmed | Describes the reported issue. |
| `status` | `TEXT` | Required, defaults to `pending`, also allows `in_progress` and `completed` | Tracks processing progress. |
| `created_at` | `TEXT` | Required, defaults to `CURRENT_TIMESTAMP` | Records when the issue was reported. |

**Design rationale.** A student can submit multiple reports, and each report keeps its original room after the student moves. A partial unique index on student, room, and issue prevents duplicate open reports. Once a report is completed, the same issue can be reported again. The server enforces the order of status changes.

## Relationship Cardinalities

| Relationship | Right-hand records per left-hand record | Left-hand records per right-hand record |
| --- | --- | --- |
| Building → room | Zero or more rooms | Exactly one building |
| Student account → current assignment | Zero or one current assignment | Exactly one student |
| Room → current assignment | Zero up to the room's bed capacity | Exactly one room |
| Student account → room-change request | Zero or more requests | Exactly one applicant |
| Administrator account → room-change request | Zero or more decided requests | Zero while pending, exactly one after a decision |
| Source room → room-change request | Zero or more requests | Exactly one source room |
| Target room → room-change request | Zero or more requests | Exactly one target room |
| Student account → bill | Zero or more bills | Exactly one student |
| Room → bill | Zero or more bills | Exactly one billed room |
| Student account → maintenance request | Zero or more reports | Exactly one reporting student |
| Room → maintenance request | Zero or more reports | Exactly one reported room |

Foreign keys verify that referenced accounts exist. The server checks that applicants are students and that decision-makers are administrators. The source and target room are two separate references to the same table, so each room can appear in either role across different requests.

## Where the Rules Are Enforced

| Rule | Enforcement |
| --- | --- |
| One current assignment per student and room capacity limits | The assignment primary key and SQLite triggers enforce uniqueness and capacity on assignment inserts, moves, and room capacity changes. |
| One pending move per student and coherent decision fields | A partial unique index and a table `CHECK` protect pending requests. The server checks the applicant's current assignment and target availability when submitting and approving. |
| One open maintenance report per student, room, and issue | A partial unique index covers pending and in-progress reports. The server returns the existing report on repeat submission and enforces the order of status changes. |
| Role and record ownership | The server checks account roles and scopes student data to the signed-in account. Foreign keys enforce the existence of referenced accounts. |

See the [query-plan comparison](query-analysis.md) for the pending queue's partial index experiment and the [verification summary](requirements.md#verification-summary) for tested boundaries.

## Room-Change Approval Transaction

For a request to move from room 201 to room 202, the API checks the administrator's role before calling `decide_room_change`. The service then performs these steps in SQLite.

1. Start a write transaction with `BEGIN IMMEDIATE` and read the request. If it is already approved, return the existing decision without issuing an update.
2. Verify that the request is pending, that the student's current room still matches room 201, and that room 202 has a free bed.
3. Update `current_assignments.room_id` to room 202. Update the request to `approved` and record the administrator ID and decision time. Commit both updates together. An error rolls back the transaction.

SQLite allows one writer at a time. If two administrators try to approve moves to the same last bed, the second transaction can check availability only after it acquires the write lock. If the first approval has filled room 202, the second approval leaves its request pending and its student in the original room. The database capacity trigger also checks the move when the assignment is updated.
