# 管理员待审换宿队列的查询计划

管理员打开待审队列时，应用读取待审申请并按申请编号排序。SQL 联查学生、原房、目标房和楼栋，再用关联子查询计算目标房的空床数。实验脚本和服务端共用 `PENDING_ROOM_CHANGES_SQL`。[业务查询](../backend/dormitory.py)

## 复现方法

在项目根目录运行：

```powershell
python -B -m scripts.query_analysis
```

[脚本](../scripts/query_analysis.py)使用项目表结构，在临时数据库中生成 256 个房间、512 名模拟学生、8,192 条已处理申请和 32 条待审申请。它在同一份数据上分别执行两次 `ANALYZE`、`EXPLAIN QUERY PLAN` 和实际查询，第二次运行前加入以下部分索引：

```sql
CREATE INDEX pending_room_changes_by_id
ON room_change_requests (id)
WHERE status = 'pending';
```

脚本逐行比较两次查询的完整结果与顺序，退出时清理实验数据库。候选索引只用于这份临时数据库。

## 实测结果

下表摘录了 SQLite 3.49.1 本地运行所得的关键步骤。加入索引后仍返回相同的 **32 条待审记录**，且顺序相同。

| 阶段 | 待审队列的查询计划 |
| --- | --- |
| 加入前 | `SCAN c USING INDEX one_pending_room_change_per_student`，随后 `USE TEMP B-TREE FOR ORDER BY` |
| 加入后 | `SCAN c USING INDEX pending_room_changes_by_id`，查询计划没有临时排序步骤 |

现有部分唯一索引按学生编号排列，用于保证每名学生最多一条待审申请。它也让 SQLite 只扫描待审记录，但应用需要按申请编号排序，因此基线计划还要建立临时 B 树。候选索引同样只收录待审申请，并按申请编号排列，因此查询可以按所需顺序读取。两种计划都使用 `current_assignments_by_room` 计算目标房的入住人数。

本实验验证的是**省去一次临时排序**。查询耗时取决于数据规模、缓存和环境。额外索引也有存储及维护成本，例如申请提交或离开待审状态时需要更新索引。

## Demo 讲解

先显示总记录数 8,224 和待审记录数 32。再指出基线计划的 `USE TEMP B-TREE FOR ORDER BY`，说明它来自按申请编号排序的要求。接着展示加入候选索引后的扫描步骤，最后显示两次返回的 32 条完整记录一致。
