# Requirements and Verification

This project implements the Campus Housing scenario for CSC3170. The school materials define the assessment scope. The updated submission deadline is December 9, 2026.

## Project Requirements

| Area | Implementation and evidence |
| --- | --- |
| Scope | One dormitory management system with student and administrator roles, linked workflows, and documented business assumptions. |
| Architecture | A browser client and a Python HTTP server run as separate processes. The server checks identity and permissions and performs SQLite operations. |
| Database design | Seven tables, documented keys and cardinalities, enforced references and capacity rules, and an atomic room-change approval. See the [database design](database-design.md). |
| Test data | The seed script builds independent Test Set and Example Set databases, using the course fixtures and synthetic background residents. The analysis script generates a larger data set for index comparison. |
| SQL | Current assignment and roommates, room occupancy and vacancies, and the pending room-change queue use joins, aggregation, and subqueries. See the [README query summary](../README.md#representative-sql-queries) and [query-plan analysis](query-analysis.md). |
| Submission | Submit the final source, setup and initialization files, and an English-narrated demo in one Blackboard package. The video uses the submitted version and runs for at most six minutes. |

[Course specification, pages 1–5, 7–8, and 13–14](<../Project_CSC3170_2026_preview(1).pdf>)

Students register, sign in, update their contact details, view their current room and roommates, request a move, view utility bills, and submit or edit eligible maintenance reports. Administrators sign in, update their contact details and student phone numbers, approve or reject moves, view occupancy and payment status, and process maintenance reports.

## Example Set

Use rooms 101–103. The seed script pre-creates the administrator and assigns 3, 3, and 4 background residents. Register the student in D01, then run the post-registration seed step to assign the student to room 101 and add bill B01. The bill covers October 2026, totals CNY 60 (CNY 20 water plus CNY 40 electricity), and starts unpaid. Keep the roles in separate sessions and reuse the actual request and report IDs returned by the portal. See [setup and execution steps](../README.md#example-set-for-functional-testing).

| Cases | Workflow and expected results |
| --- | --- |
| D01–D04 | Register and sign in as the student, save phone number `13800000001`, and view room 101 with building, roommates, and 4/4 occupancy. |
| D05–D06 | Request room 102. The pending application leaves the current room and occupancy unchanged. Find the original unpaid B01. |
| D07–D08 | Submit `Desk lamp does not work` for room 101. Update the original pending report to `Desk lamp beside the window does not work`. |
| D09–D11 | Sign in as administrator. Save the administrator's phone as `13900000002` and the student's phone as `13800000002`. The student's assignment and other fields stay the same. |
| D12–D14 | Approve the move to 102. Rooms 101–103 have occupancies of 3/4, 4/4, and 4/4 and vacancies of 1, 0, and 0. B01 is still unpaid and billed to 101. |
| D15–D18 | Start and complete the maintenance report. The student's single current assignment is 102. The completed report still refers to 101. |
| D19–D20 | Request a move back to 101 and reject it as the administrator. The student remains in 102 and occupancy stays the same. |
| D-E1 | Given a student in room 102, requesting room 102 returns an error and creates no actionable request. |
| D-E2 | Requesting full room 103 returns an error and preserves the assignment and occupancy. |
| D-E3 | Resubmitting `Tap is leaking` for room 102 returns the existing open report. A different issue or a new occurrence after completion can be filed. |
| D-E4 | Reapproving a processed request returns its existing decision and preserves the single current assignment and room counts. |

Run D-E1–D-E4 independently from their stated starting conditions. [Example Set, pages 1–3](../3170_ExampleSet.pdf)

## Test Set and Demo

The starting occupancies for rooms 201–203 are 4/4, 3/4, and 4/4. The student starts in 201 with no pending move. R501 is an open report for `Ceiling light does not work` in room 201.

| Cases | Actions in order |
| --- | --- |
| D-U1–D-U2 | Sign in as the student and check the current assignment. |
| D-U3 ★ | Request current room 201 and explain the current-assignment lookup. |
| D-U4 | Request full room 203. |
| D-U5 ★ | Request room 202. Show the SQL that inserts and reads the pending request. Keep the returned ID for both approvals. |
| D-U6–D-U7 | Repeat the ceiling-light report and open the returned R501. |
| D-A1 | Sign in as administrator. |
| D-A2 ★ | Approve the move. Explain the SQL, table relationships, and transaction boundary. |
| D-A3 | Repeat approval using the same request ID. |
| D-A4–D-A5 | Move R501 through In progress and Completed. |
| D-A6 | Show the final occupancies and vacancies for rooms 201–203. |

Show each case in order on the final system. Capture inputs and actual results. If a result differs from the expected workflow, explain the cause and its effect on later steps. Include English narration, independent client and server processes, one complete request trace, and a short reflection or additional demonstration. [Test Set, pages 1–3](<../3170_TestSet(2).pdf>) · [Recording guide](recording-guide.pdf)

## Verification Summary

| Check | Observed result |
| --- | --- |
| Test Set | All 13 cases passed in separate Chrome sessions. The student finished in 202, and R501 was completed for 201. |
| Example Set | D01–D20 and D-E1–D-E4 passed over HTTP with SQLite checks. Student registration and entering `B01` in the payment form also passed in Chrome. |
| Integrity and query boundaries | Duplicate keys, missing required values, invalid foreign keys, changes to referenced room keys, illegal status transitions, and capacity violations were rejected. Queries covered empty, one-row, and multi-row results, including a room with zero occupants. |
| Concurrent approval | Two approvals competed for the last available bed. One succeeded, the other stayed pending, and the target remained at capacity. |
| Reproducibility | The documented CLI initialized a fresh database and passed its homepage, login, and assignment checks from a clean copy. |
