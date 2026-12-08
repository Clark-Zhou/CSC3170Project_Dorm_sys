BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL COLLATE NOCASE UNIQUE
        CHECK (username = trim(username) AND username <> ''),
    password_hash TEXT NOT NULL CHECK (trim(password_hash) <> ''),
    full_name TEXT NOT NULL CHECK (trim(full_name) <> ''),
    phone TEXT,
    role TEXT NOT NULL CHECK (role IN ('student', 'administrator'))
) STRICT;

CREATE TABLE IF NOT EXISTS buildings (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE CHECK (trim(code) <> '')
) STRICT;

CREATE TABLE IF NOT EXISTS rooms (
    id INTEGER PRIMARY KEY,
    building_id INTEGER NOT NULL REFERENCES buildings(id) ON DELETE RESTRICT,
    number TEXT NOT NULL CHECK (trim(number) <> ''),
    capacity INTEGER NOT NULL CHECK (capacity > 0),
    UNIQUE (building_id, number)
) STRICT;

CREATE TABLE IF NOT EXISTS current_assignments (
    student_id INTEGER PRIMARY KEY REFERENCES accounts(id) ON DELETE RESTRICT,
    room_id INTEGER NOT NULL REFERENCES rooms(id) ON DELETE RESTRICT
) STRICT, WITHOUT ROWID;

CREATE INDEX IF NOT EXISTS current_assignments_by_room
    ON current_assignments (room_id);

CREATE TABLE IF NOT EXISTS room_change_requests (
    id INTEGER PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE RESTRICT,
    source_room_id INTEGER NOT NULL REFERENCES rooms(id) ON DELETE RESTRICT,
    target_room_id INTEGER NOT NULL REFERENCES rooms(id) ON DELETE RESTRICT,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'approved', 'rejected')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    decided_by INTEGER REFERENCES accounts(id) ON DELETE RESTRICT,
    decided_at TEXT,
    CHECK (source_room_id <> target_room_id),
    CHECK (
        (status = 'pending' AND decided_by IS NULL AND decided_at IS NULL)
        OR
        (status IN ('approved', 'rejected') AND decided_by IS NOT NULL AND decided_at IS NOT NULL)
    )
) STRICT;

CREATE UNIQUE INDEX IF NOT EXISTS one_pending_room_change_per_student
    ON room_change_requests (student_id) WHERE status = 'pending';

CREATE TABLE IF NOT EXISTS bills (
    id INTEGER PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE RESTRICT,
    room_id INTEGER NOT NULL REFERENCES rooms(id) ON DELETE RESTRICT,
    billing_period TEXT NOT NULL CHECK (
        billing_period GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
        AND substr(billing_period, 6, 2) BETWEEN '01' AND '12'
    ),
    water_fee_cents INTEGER NOT NULL CHECK (water_fee_cents >= 0),
    electricity_fee_cents INTEGER NOT NULL CHECK (electricity_fee_cents >= 0),
    status TEXT NOT NULL DEFAULT 'unpaid' CHECK (status IN ('unpaid', 'paid')),
    UNIQUE (student_id, billing_period, room_id)
) STRICT;

CREATE TABLE IF NOT EXISTS maintenance_requests (
    id INTEGER PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE RESTRICT,
    room_id INTEGER NOT NULL REFERENCES rooms(id) ON DELETE RESTRICT,
    issue TEXT NOT NULL CHECK (issue = trim(issue) AND issue <> ''),
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'in_progress', 'completed')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;

CREATE UNIQUE INDEX IF NOT EXISTS one_open_maintenance_request_per_issue
    ON maintenance_requests (student_id, room_id, issue)
    WHERE status IN ('pending', 'in_progress');

-- Keep initial assignments from exceeding room capacity.
CREATE TRIGGER IF NOT EXISTS check_capacity_on_assignment
BEFORE INSERT ON current_assignments
WHEN (SELECT count(*) FROM current_assignments WHERE room_id = NEW.room_id)
    >= (SELECT capacity FROM rooms WHERE id = NEW.room_id)
BEGIN
    SELECT RAISE(ABORT, 'Room is full');
END;

-- Check available beds when an existing assignment moves to a different room.
CREATE TRIGGER IF NOT EXISTS check_capacity_on_move
BEFORE UPDATE OF room_id ON current_assignments
WHEN NEW.room_id <> OLD.room_id
    AND (SELECT count(*) FROM current_assignments WHERE room_id = NEW.room_id)
        >= (SELECT capacity FROM rooms WHERE id = NEW.room_id)
BEGIN
    SELECT RAISE(ABORT, 'Room is full');
END;

-- Keep room capacity at or above its current occupancy.
CREATE TRIGGER IF NOT EXISTS check_capacity_on_room_update
BEFORE UPDATE OF capacity ON rooms
WHEN NEW.capacity < (SELECT count(*) FROM current_assignments WHERE room_id = OLD.id)
BEGIN
    SELECT RAISE(ABORT, 'Capacity is below current occupancy');
END;

COMMIT;
