# CSC3170 Campus Housing

A campus housing portal for students and dormitory administrators. Students can register, see their room and roommates, request a room change, view utility bills, and report maintenance issues. Administrators can review room changes, check occupancy and payment status, update student contact details, and process maintenance requests.

## Run locally

Use Python 3.13 and a modern browser. The project was verified with Python 3.13.4 and its bundled SQLite 3.49.1. The server uses the Python standard library, and the browser client uses HTML, CSS, and JavaScript. There are no packages to install or frontend assets to build.

Start with the shortcut from the project root. It creates `demo-data/demo.sqlite3` on the first run and reopens it on later runs.

```powershell
python -m scripts.demo
```

With the server running, open a second terminal at the project root to check the homepage, student login, and initial assignment.

```powershell
python -m scripts.demo --check
```

On fresh Test Set data, the check prints `PASS: homepage, student login, and initial assignment`. If either shortcut fails, use the [step-by-step commands](#troubleshoot-with-the-original-commands) below to identify which step failed.

Open the [local portal](http://127.0.0.1:8000). Use a regular browser window for one role and a private window for the other so that their sessions stay separate. Tabs in the same browser profile share a session. If another tab changes the account, refresh the old tab to continue with the current account.

| Role | Username | Demo password |
| --- | --- | --- |
| Student, Xuesheng Zhen | `zhen001` | `Zhen12345` |
| Administrator, Laoshi Jia | `jia001` | `Jia12345` |

Press **Ctrl+C** in the server terminal to stop it. If port 8000 is busy, start with `python -m scripts.demo --port 8001`, then run `python -m scripts.demo --check --port 8001` and open the [portal on port 8001](http://127.0.0.1:8001).

### Open an existing database

Use the shorter backend command when the database is already initialized.

```powershell
python -m backend demo-data/example.sqlite3
```

Pass the path to the database you want to open. To choose another port, append `--port 8001`. The original equivalent is `python -m backend.server demo-data/example.sqlite3`.

### Troubleshoot with the original commands

Use the commands below when the shortcut reports an error. If the database already exists, start with the server command. To diagnose against fresh data, choose a new filename for both commands.

```powershell
New-Item -ItemType Directory -Force demo-data
python -m scripts.seed demo demo-data/demo.sqlite3
python -m backend.server demo-data/demo.sqlite3
```

With the server running, run the original HTTP check from a second PowerShell terminal. If you chose a different port, change it in `$base`.

```powershell
$base = 'http://127.0.0.1:8000'
if ((Invoke-WebRequest -UseBasicParsing "$base/").StatusCode -ne 200) {
    throw 'Portal homepage failed'
}
$credentials = @{ username = 'zhen001'; password = 'Zhen12345' } | ConvertTo-Json
Invoke-RestMethod "$base/api/login" -Method Post -ContentType 'application/json' `
    -Body $credentials -SessionVariable student | Out-Null
$room = (Invoke-RestMethod "$base/api/assignment" -WebSession $student).assignment
if ($room.number -ne '201' -or $room.occupancy -ne 4) {
    throw 'Expected room 201 with 4 occupants'
}
'PASS: homepage, student login, and initial assignment'
```

## Reproduce the course cases

### Test Set for the recording

The student starts in room 201, which is full. Room 202 has one free bed, room 203 is full, and maintenance request R501 is pending for room 201.

1. **D-U1–D-U5.** Sign in as the student and check the current assignment. In **Room changes**, request 201, then 203, then 202. The portal should explain that the student already occupies 201 and that 203 is full. Note the request ID returned for 202 and confirm the assignment stays in 201 while the request is pending.
2. **D-U6–D-U7.** In **Maintenance**, submit `Ceiling light does not work` again. The portal should return R501. Open that record and verify that it is pending for room 201.
3. **D-A1–D-A3.** Sign in as the administrator. Select **Approve** in **Room changes**, then select **Approve** again for the same request in **Decision history**. The second approval should report that the request was already approved.
4. **D-A4–D-A6.** In **Maintenance**, select **Start work** and then **Complete** for R501. In **Room status**, verify that 201, 202, and 203 have occupancies of **3/4, 4/4, and 4/4**. The student's only current assignment is 202. R501 is completed and still belongs to 201. [Test Set, page 3](<3170_TestSet(2).pdf>)

Success messages dismiss automatically after about eight seconds. Error messages stay visible until dismissed or cleared by another action or page change. Use the dismiss button to close either type immediately.

### Example Set for functional testing

Stop any server using port 8000, then prepare a separate database for rooms 101–103 and the administrator account.

```powershell
New-Item -ItemType Directory -Force demo-data
python -m scripts.seed example demo-data/example.sqlite3
python -m backend demo-data/example.sqlite3
```

On the sign-in page, select **Create a student account** and complete D01 with the student credentials above. Before signing in, run this command from a second terminal at the project root. It adds the Room 101 assignment and bill B01 for the newly registered account, as specified in the Example Set.

```powershell
python -m scripts.seed example-after-registration demo-data/example.sqlite3
```

Continue with D02–D20. Before approval, the student should see room 101 at **4/4**. In **Utility bills**, choose `2026-10` and select **Find bills** to see B01, totaling **CNY 60** and marked unpaid. **Show all bills** lists the signed-in student's bills across periods. After approval, the student should see room 102 as their only current assignment. B01 and the original maintenance request should still refer to room 101. [Example Set, pages 1–3](3170_ExampleSet.pdf)

- **D11, Student information.** Search for `zhen001`, open **Edit phone** on the matching row, and save the number. Search also accepts part of a name or a complete phone number. Compare usernames when students share a name. **Show all students** opens the full list.
- **D14, Payment status.** Enter `zhen001` under **Student username** and `B01` under **Bill number**, then select **Find bills**. The result should show **room 101, CNY 60, Unpaid**. Any combination of student name, username, billing month, and bill number can be used. **Show all bills** clears the filters and lists all student bills.

For the four boundary cases, start from independent copies of the completed Example Set database. Stop the server before making the copies and run one case per copy.

| Case | Input and expected result |
| --- | --- |
| D-E1 | As a student assigned to 102, request 102. The attempt should leave the assignment unchanged and create no actionable request. |
| D-E2 | Request full room 103. The attempt should leave the assignment unchanged and room 103 at 4/4. |
| D-E3 | In room 102, create a report for `Tap is leaking`, then submit the same issue again. The second submission should return the original open report. |
| D-E4 | Repeat approval of the already approved move to 102. The student should still have one current assignment, with rooms 101 and 102 at 3/4 and 4/4. |

Check the browser feedback and the stored rows in `current_assignments`, `room_change_requests`, `maintenance_requests`, and `bills` as applicable. Failed and repeated operations should preserve the expected row counts and state.

### Reset and repeat

For a fresh recording, choose a new filename and run `python -m scripts.demo --database demo-data/demo-recording.sqlite3`. With the original commands, use the same new path for both the seed and server commands. The `demo` and `example` seed commands protect existing files from overwrite. The post-registration command can be rerun safely after B01 has been added. To create an empty database, run `python -m backend.database demo-data/empty.sqlite3` after creating the parent directory.

## Architecture and database

The browser frontend and the Python backend run as separate processes and communicate over local HTTP. The backend serves the frontend files and the API at the same address. Browser actions use the API, and the backend handles session checks, permissions, and SQLite access.

| Directory | Responsibility |
| --- | --- |
| [frontend/](frontend/) | HTML, CSS, and JavaScript for students and administrators |
| [backend/](backend/) | [HTTP server](backend/server.py), [business logic and SQL](backend/dormitory.py), password handling, database access, and [schema](backend/schema.sql) |
| [scripts/](scripts/) | [Test data initialization](scripts/seed.py) and [query-plan comparison](scripts/query_analysis.py) |
| [docs/](docs/) | [Database design](docs/database-design.md), [requirements and verification](docs/requirements.md), [query-plan analysis](docs/query-analysis.md), and [recording guide](docs/recording-guide.pdf) |

The schema uses separate tables for accounts, buildings, rooms, current assignments, room-change requests, bills, and maintenance requests. A student can have at most one current assignment. Occupancy is calculated from assignments, so moving a student updates both room counts without storing a separate counter. Approval checks availability and updates the request and assignment in one transaction. Bills and maintenance requests keep their original room references. Partial unique indexes enforce one pending room change per student and one open report per student, room, and issue.

See the [database design](docs/database-design.md) for table definitions, relationship cardinalities, the division between SQLite constraints and server rules, and the approval transaction.

### Representative SQL queries

| Query | Purpose and expected result |
| --- | --- |
| Current assignment | Join room and building data, aggregate occupancy, and load roommate names from current assignments. Before the Test Set approval, the student sees room 201 at 4/4 and three roommates. |
| Room status | Use a left join and aggregation to report occupied and free beds for every room, including empty rooms. After the Test Set approval, rooms 201–203 show 1, 0, and 0 free beds. |
| Pending room changes | Join each pending request to its student, source room, and target room. A correlated count gives the target's current free beds. Before approval, the request for room 202 appears with one free bed. |

### Query-plan comparison

```powershell
python -B -m scripts.query_analysis
```

The script compares the actual pending-queue query with and without a candidate partial index in a temporary database. On SQLite 3.49.1, adding the index removed the temporary sort. Both runs returned the same 32 pending rows in the same order. The script cleans up the database automatically. [Query-plan analysis notes](docs/query-analysis.md)

## Recording and submission

Use the final code for the recording. Keep the video within **six minutes** and narrate in English. For D-U3, show how the server reads the current assignment. For D-U5, show the SQL that records and tracks the pending application. For D-A2, explain the approval SQL, the affected tables, and the transaction boundary. Show the separate browser and Python processes, then trace one request through HTTP, Python, and SQLite and back to the browser. The [shot-by-shot recording guide](docs/recording-guide.pdf) includes timing, on-screen actions, and narration. [Test Set, pages 1–3](<3170_TestSet(2).pdf>)

Submit one package to Blackboard by the updated deadline of **December 9, 2026**. Include the final demo video, `README.md`, `backend/`, `frontend/`, `scripts/`, and the supporting English documentation in `docs/`. The three course PDFs are retained locally as linked references. Exclude `.git/`, `demo-data/`, generated SQLite databases and sidecar files, and Python bytecode caches from the submission archive. [Project specification, pages 1 and 7](<Project_CSC3170_2026_preview(1).pdf>)
