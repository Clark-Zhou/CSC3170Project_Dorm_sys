# CSC3170 Campus Housing

CSC3170 课程项目，提供学生和宿舍管理员使用的英文网页。学生可以注册、查看住宿与室友、申请换宿、查询水电账单和提交报修。管理员可以管理学生联系方式、审批换宿、查看房间余位与缴费状态，并处理报修。

## 本地启动

建议使用 Python 3.13。项目已在 Python 3.13.4 和 SQLite 3.49.1 上验证。服务端使用 Python 标准库，网页使用原生 HTML、CSS 和 JavaScript。无需安装 Python 第三方依赖、构建前端或单独启动数据库服务。

在项目根目录打开 PowerShell，创建 Demo 数据库并启动服务：

```powershell
New-Item -ItemType Directory -Force demo-data
python seed.py demo demo-data/demo.sqlite3
python server.py demo-data/demo.sqlite3
```

打开 [本地门户](http://127.0.0.1:8000)。可用普通窗口和无痕窗口分别登录两个角色，保持会话独立。

| 角色 | 用户名 | 演示密码 |
| --- | --- | --- |
| 学生 Xuesheng Zhen | `zhen001` | `Zhen12345` |
| 管理员 Laoshi Jia | `jia001` | `Jia12345` |

关闭服务时，在运行 `server.py` 的终端按 `Ctrl+C`。再次使用同一数据库时只需执行启动命令。若 8000 端口已被占用，可用 `python server.py demo-data/demo.sqlite3 --port 8001`，然后打开 [8001 端口的门户](http://127.0.0.1:8001)。

## 复现课程用例

### Test Set 录屏

Demo 数据把学生放在满员的 201，202 剩一个空床，203 满员，且已有属于 201 的待处理报修 R501。录屏时按 [Test Set 第 3 页](<3170_TestSet(2).pdf>) 的顺序操作。

1. 学生登录并查看当前住宿，依次申请 201、203 和 202。前两次分别显示已住当前房间和目标房间已满。申请 202 后记下编号，待审期间仍住 201。
2. 学生在 **Maintenance** 再次提交 `Ceiling light does not work`，然后打开返回的 R501。
3. 管理员登录，在 **Room changes** 批准该申请，再在 **Decision history** 点击 **Repeat approval**。
4. 管理员在 **Maintenance** 对 R501 依次点击 **Start work** 和 **Complete**，然后到 **Room status** 确认三个房间的入住数为 **3/4、4/4、4/4**。R501 仍关联 201。

视频最长 6 分钟，使用英文口头讲解。D-U3 说明如何读取当前分配，D-U5 展示申请 SQL，D-A2 展示审批 SQL 和事务边界。[Test Set 第 1–3 页](<3170_TestSet(2).pdf>)

### Example Set 自测

用单独的数据库文件准备 101–103 和管理员账号：

```powershell
New-Item -ItemType Directory -Force demo-data
python seed.py example demo-data/example.sqlite3
python server.py demo-data/example.sqlite3
```

在网页点 **Create a student account**，按 D01 注册 `zhen001`。注册完成后，在另一个位于项目根目录的终端执行：

```powershell
python seed.py example-after-registration demo-data/example.sqlite3
```

继续按顺序运行 D02–D20。学生应能看到 101 的入住数为 4/4，账期 `2026-10` 的 B01 合计 ¥60、状态未缴。跑完标准流程后，为四个边界用例分别准备各自的起始状态。[Example Set 第 1–3 页](3170_ExampleSet.pdf)

### 重置与文件位置

`seed.py` 和 `server.py` 都使用命令中指定的数据库路径。新一轮演示可将两条命令中的路径一起改成 `demo-data/demo-retake.sqlite3`。新建模式会拒绝覆盖已有文件，Example Set 注册后的导入命令可以重复执行。若只需要空表，运行 `python database.py demo-data/empty.sqlite3`。本地数据库和 `demo-data/` 目录由 Git 忽略。

## 架构与项目文件

浏览器通过本机 HTTP 访问 Python 服务端，由服务端检查会话和角色权限、执行 SQLite 查询并返回 JSON。网页和 API 使用同一个地址。

| 文件 | 用途 |
| --- | --- |
| [server.py](server.py) | 本地 HTTP 服务、页面资源、API 路由与登录会话 |
| [dormitory.py](dormitory.py) | 业务规则、SQL 和事务 |
| [schema.sql](schema.sql) 与 [database.py](database.py) | 表结构、外键与数据库初始化 |
| [seed.py](seed.py) | Test Set 与 Example Set 种子数据 |
| [web/](web/) | 学生与管理员的浏览器界面 |

数据库把账号、楼栋、房间、当前分配、换宿申请、账单和报修存为七张表。每个学生最多一条当前分配，入住人数由分配记录查询得出。换宿审批在同一个事务中更新决定和分配。账单与报修各自保存原房间，换宿不会改写这些历史记录。

运行 `python -B query_analysis.py` 可复现管理员待审队列在添加索引前后的查询计划。脚本会在临时目录生成并自动清理实验数据库。实测输出和讲解要点见 [查询计划分析](docs/query-analysis.md)。

课程原文对应关系见 [需求与限制](docs/requirements.md)，实施安排见 [项目计划](docs/project-plan.md)。
