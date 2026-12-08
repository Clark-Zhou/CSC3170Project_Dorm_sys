# Campus Housing Demo Recording Script

按 Test Set 的顺序录制两种角色的操作，用英文讲解。目标时长为 **5 分 40 秒**，视频上限为 **6 分钟**。可以先录操作和切换代码的画面，再配英文旁白。[Test Set，第 1–3 页](<../3170_TestSet(2).pdf>)

## 录制前准备

1. 用一个新文件名启动 Test Set 数据库。

   ```powershell
   python -m scripts.demo --database demo-data/demo-recording.sqlite3
   ```

2. 普通窗口和无痕窗口分别用于学生和管理员。录制前都停在登录页。
3. 提前打开提交换宿、审批事务和审批路由的代码。另开一个终端，准备在最后运行查询计划分析。
4. 让登录、房号、提示和 SQL 都能看清。提交换宿后，记住实际返回的申请编号，后续两次审批都使用它。

## 时间分配

| 时间 | 环节 | 录制内容 |
| --- | --- | --- |
| 0:00–0:10 | 简介 | 登录页、项目名称和两个角色 |
| 0:10–2:15 | 学生 D-U1–D-U7 | 当前住宿、依次申请 201 / 203 / 202、重复报修和查看 R501 |
| 2:15–4:00 | 管理员 D-A1–D-A6 | 批准和重复批准同一申请、处理 R501、查看入住和空床 |
| 4:00–5:00 | 系统设计 | 浏览器和 Python 服务进程、一次审批请求的处理链路 |
| 5:00–5:40 | 查询分析 | 候选索引前后的查询计划、结果一致性和维护成本 |

## 0:00–0:10 · Introduction

**画面**　门户登录页。

> This is Campus Housing. I’ll show how students request room changes and how administrators approve moves and handle maintenance.

## 0:10–2:15 · Student Workflow

### D-U1–D-U2 · Sign In and View Assignment

**画面**　用 `zhen001` 登录，展示 Overview 的房间、室友和房间入住表。

> I’m signing in as the student. The overview shows that I live in room 201 and lists my roommates. Room 201 is full, and the room availability table shows that room 202 has one free bed.

### D-U3 ★ and D-U4 · Request the Current Room and a Full Room

**画面**　依次申请 201 和 203。D-U3 切到读取当前分配的 SQL，指出它使用登录学生的 ID，并将查出的房间与目标房间比较。[当前分配检查](../backend/dormitory.py#L260)

> First, I request room 201. The server reads my current room from `current_assignments` using the student ID from my session. The selected room matches my current room, so the request is rejected. Next, I request room 203. It is full, so the system rejects that request as well.

### D-U5 ★ · Request Room 202

**画面**　申请 202，停留在成功提示上显示实际编号。切到 `INSERT` 和紧接着按新 ID 读回记录的 SQL，再返回网页显示待审状态。[写入与读回申请](../backend/dormitory.py#L278)

> Room 202 has a free bed, so I can submit the request. The INSERT records the student, the source room, and the target room. The request starts as pending. The server uses the generated ID to read back the new record, and I’ll use that same ID for both approval steps. My current room is still 201.

### D-U6–D-U7 · Submit a Duplicate and Open R501

**画面**　在 Maintenance 再次提交 `Ceiling light does not work`，显示原单提示，然后打开 R501。

> I report “Ceiling light does not work” again. The system tells me this issue is already open as R501. I can open that request and confirm it is still pending for room 201.

## 2:15–4:00 · Administrator Workflow

### D-A1–D-A2 ★ · Sign In and Approve the Request

**画面**　用 `jia001` 登录，在 Room changes 找到刚才的编号并批准。切到审批代码，先展示 `BEGIN IMMEDIATE`，再展示两个表的更新语句。[审批事务](../backend/dormitory.py#L290)

> I’m now signed in as the administrator. I approve the same request that the student just submitted.
>
> The transaction starts with `BEGIN IMMEDIATE`. The server checks that the request is pending, the student still occupies the source room, and the target room still has a free bed. It updates the student’s current assignment and records the approval in `room_change_requests`. The two records refer to the same student account, and the source and target room IDs refer to the `rooms` table. The two updates commit together. If either update fails, the transaction rolls back.

### D-A3–D-A6 · Repeat Approval and Complete Maintenance

**画面**　在 Decision history 对同一编号再点 **Approve**，显示已批准提示。对 R501 点 **Start work** 再点 **Complete**，最后打开 Room status，展示 201、202、203 的入住数和空床数。

> In Decision history, I click Approve again for the same request. The system reports that it was already approved, and the assignment stays the same. Next, I start work on R501 and mark it completed. The report still belongs to room 201. Finally, room 201 has three of four beds occupied, while rooms 202 and 203 are full.

## 4:00–5:00 · Backend and System Design

**画面**　同屏展示浏览器和 Python 服务终端，指出审批的 HTTP POST 日志，然后展示审批接口的管理员权限检查。[审批路由](../backend/server.py#L223)

> The browser and the Python server run as separate processes. When I click Approve, the browser sends an HTTP POST with the request ID and the decision. The server checks the administrator session, then starts the database operation we just saw. After SQLite commits the updates, the server returns the result as JSON, and the browser refreshes the queue. Room occupancy is calculated from the current assignment records, so moving one student changes the counts for both rooms.

## 5:00–5:40 · Query Plan and Reflection

**画面**　运行下面的命令。先停在 `8,224 requests | 32 pending`，再指向加入索引前的 `USE TEMP B-TREE FOR ORDER BY`。最后展示添加索引后的计划和 `Verified 32 identical rows in the same order.`。[查询计划分析](query-analysis.md)

```powershell
python -B -m scripts.query_analysis
```

> This experiment uses the same SQL as the administrator’s pending queue. The test database has 8,224 requests, and 32 are pending. The existing index finds the pending records, but SQLite still sorts them by request ID. The candidate partial index puts those records in request ID order, so the temporary sort disappears. Both runs return the same 32 rows in the same order. If we added the index to the application schema, SQLite would have one more index to maintain.
