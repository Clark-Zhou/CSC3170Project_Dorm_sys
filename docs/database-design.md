# Database Design

- The seven tables below are defined in [schema.sql](../schema.sql).
- The application enables SQLite foreign key enforcement on each connection.
- All foreign keys use `ON DELETE RESTRICT` to protect records that are still referenced.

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
