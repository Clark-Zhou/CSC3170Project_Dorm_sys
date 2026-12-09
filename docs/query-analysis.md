# Pending Room-Change Queue Query Plan

The administrator's overview loads pending requests ordered by request ID. The query joins the student, source room, target room, and their buildings, then uses a correlated subquery to calculate target vacancies. The server and the comparison script share `PENDING_ROOM_CHANGES_SQL`. See [the query definition](../backend/dormitory.py#L25).

## Reproduce the Comparison

From the project root, run:

```powershell
python -B -m scripts.query_analysis
```

The [script](../scripts/query_analysis.py) creates a temporary database with 256 rooms, 512 synthetic students, 8,192 decided requests, and 32 pending requests. It runs `ANALYZE`, `EXPLAIN QUERY PLAN`, and the business query before and after adding this candidate index:

```sql
CREATE INDEX pending_room_changes_by_id
ON room_change_requests (id)
WHERE status = 'pending';
```

The script compares every returned row and its position, then removes the temporary database. The candidate index is created in that database for the comparison.

## Observed Results

The experiment ran on SQLite 3.49.1. Both plans returned the same 32 pending requests in the same order.

| Stage | Relevant plan steps |
| --- | --- |
| Before adding the candidate index | `SCAN c USING INDEX one_pending_room_change_per_student`, followed by `USE TEMP B-TREE FOR ORDER BY`. |
| After adding the candidate index | `SCAN c USING INDEX pending_room_changes_by_id`, with no temporary sort step. |

The existing partial unique index groups pending requests by student ID and enforces one pending request per student. The query needs request ID order, so the baseline plan uses a temporary B-tree. The candidate index keeps pending requests in request ID order. Both plans use `current_assignments_by_room` to count current occupants of the target room.

The observed result is the removal of a sort step. Query timing depends on data size, caching, and environment. The additional index has storage and maintenance costs when requests are created or leave the pending state.
