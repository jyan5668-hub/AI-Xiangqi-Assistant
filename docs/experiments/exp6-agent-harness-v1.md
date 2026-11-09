# 实验6：工具调用、Agent与Harness实现

AI象棋对弈助手系统 · 样例对局统计单Agent

班级：24级软件工程1班    学号：24111302009    姓名：闫俊
实验日期：2026年11月9日    环境：Windows / Python 3.12.14

## 1. 实验目的与完成范围

在实验四本地象棋程序、实验五模型接口实践的基础上，构建可观察、有限步数、可检查结果的单Agent。模型负责提出下一步工具请求，运行时Harness负责参数与权限检查、实际执行、反馈、终止和日志记录。本实验是个人项目内可独立运行的统计模块，尚未接入主棋盘界面。

本次状态：真实模型正常流程已通过。20项实验六自动化检查通过，含实验四、五在内的全量回归为38项通过。模拟正常链路不作为真实模型成功的证据。

## 2.1 任务选择、数据与成功标准

任务输入：读取全部象棋样例对局，统计总局数、红胜、黑胜、和棋、总单步数与平均单步数；仅在用户明确要求时增加导出。数据来自data/exp6/games_sample.json，是为实验人工构造的4条样例，不代表个人真实战绩，也不涉及棋力评估。plies表示一方走一步，不等同于双方一个回合。

| 对局ID | 结果 | 单步数 |
|---|---|---|
| G001 | 红胜 | 40 |
| G002 | 黑胜 | 60 |
| G003 | 和棋 | 80 |
| G004 | 红胜 | 100 |

预期结果：total=4，red_win=2，black_win=1，draw=1，total_plies=280，average_plies=70。成功必须同时满足：本轮真实读取成功；统计覆盖全部读取ID；工具统计与独立复算一致；模型最终JSON字段和数值一致；若要求导出，须确认同意并完成写后核验。模型只说“完成”不能判为成功。

## 任务边界

允许自动执行：读取固定样例、统计、保存不含密钥的运行日志。必须确认：把已核验结果写入output/exp6/任务编号-summary.json。禁止：模型指定任意文件路径、执行Shell命令、调用未登记函数、修改原棋局、读取密钥文件、自动操作真实对局。拒绝、确认超时、总时限或步数超限时终止。


---

# 2.2 工具接口与参数约束

| 工具 / 输入Schema | 返回与错误 | 执行与重复调用 |
|---|---|---|
| read_games<br>必填sample:string，仅games_sample；禁止额外字段。 | 成功：games数组及source。失败：ACCESS_DENIED、DATA_ERROR、TOOL_EXCEPTION。 | 只读；固定文件≤64KiB，1至20局；默认3秒；重复读取不修改文件。 |
| summarize_games<br>必填game_ids:array[string]；1至20项、互异、每项1至16字符。 | 成功：6个统计字段。失败：INVALID_ARGUMENT、TOOL_EXCEPTION。 | 只读；必须先读取，且覆盖当前读取的全部ID；默认3秒；重复统计结果一致。 |
| export_summary<br>参数为空对象；额外字段拒绝；须显式导出任务。 | 成功：文件名和统计。拒绝：USER_DENIED；超时：CONFIRM_TIMEOUT；状态不明：WRITE_UNKNOWN。 | 写入固定任务文件；执行前确认；3秒等待；同任务重复调用核对内容，不重复创建，不覆盖其他文件。 |

## 程序执行的约束

SCHEMAS给模型提供字段说明，validate在执行前逐项检查实际类型、字段集合和范围。分发使用固定分支，不使用eval、exec或动态任意函数调用。read_sample解析文件真实路径，确认仍位于固定样例目录；工具进程校验样例ID、结果枚举及0至1000的整数单步数。summarize_games只能使用样例中存在的ID，Harness进一步要求完整覆盖。

## 记录1：接入Agent前的工具直测

| 编号 / 输入 | 实际结果 | 判断 |
|---|---|---|
| T01 read_games(sample=games_sample) | 返回G001至G004共4局 | 通过 |
| T02 read_games(sample=../games.json) | ACCESS_DENIED，未读取越界文件 | 通过 |
| T03 summarize_games(全部4个ID) | 4/2/1/1/280/70 | 通过 |
| T04 summarize_games(game_ids=[]) | INVALID_ARGUMENT | 通过 |

证据：docs/evidence/exp6/direct-tools.json；对应接口实现：app/exp6_tools.py。只读操作默认最长等待3秒；超时终止子进程，清理过程可能产生少量额外等待。写操作只允许Harness确认后执行，状态不明时不得直接重试。

## 代码1：模型请求格式

~~~text
{"type":"tool","name":"read_games",
 "arguments":{"sample":"games_sample"}}

{"type":"tool","name":"summarize_games",
 "arguments":{"game_ids":["G001","G002","G003","G004"]}}
~~~


---

# 2.3 单Agent循环与运行状态

![图1 Agent循环图](../../design/exp6-agent-loop.png)

图1：单Agent与Harness控制流程。左侧回路表示工具结果和错误反馈进入下一次模型上下文；人工确认只用于写操作。详细可编辑流程图保存在design/exp6-agent-loop.mmd。

## 模型与程序各自负责什么

程序预设：固定任务范围、工具Schema、所有限制、日志格式、结果核验公式和用户确认入口。模型决定：每轮是否请求工具、选择哪个工具、提供哪些参数、看到返回结果后修正还是给出最终JSON。正常循环不存在由程序伪装模型输出的固定决策序列；仅异常测试使用显式ScriptedModel替身。

采用可解析JSON调用约定，不依赖原生function calling。assistant消息保留模型原始请求；user消息回传含tool_result、call_id及name的JSON。后续请求发送完整messages，不只打印工具结果。一次模型决策计为一步，最终回答、无效JSON和失败请求也计步，最多8步。


---

# 2.4 运行时Harness设计

| 职责 | 实际函数或模块 | 执行保障 |
|---|---|---|
| 输入与界面 | exp6_web.Handler / exp6_agent.main | 本机密钥输入；显式导出意图 |
| 模型适配 | CloudModel.__call__ | HTTPS、JSON输出约定、响应长度限制 |
| 上下文管理 | Harness.run / feedback | 保留目标、调用请求、结果与错误 |
| 工具执行 | validate / execute_read_tool | 固定允许列表；只读工具独立进程 |
| 人工确认与导出 | confirm / write_once | 先展示再确认；固定路径；写后读取核对 |
| 成功判定 | independently_check / same_summary | 重新计数；字段类型与值一致，拒绝布尔值冒充数值 |
| 日志与停止 | log / remaining / finish | 任务ID、时间、步数、耗时、错误及最终状态 |

## 预算与停止规则

| 控制项 | CLI默认 | 本机网页实测配置 |
|---|---|---|
| 最大模型决策数 | 8步 | 8步 |
| 单次模型等待 | 30秒 | 30秒 |
| 单次工具等待 | 3秒 | 3秒 |
| 总运行时限 | 120秒 | 180秒 |
| 人工确认等待 | 20秒 | 60秒 |
| 累计可修正错误 | 2次；第3次失败终止 | 相同 |

时间预算使用monotonic时钟，单次等待取“该操作上限”和“总剩余时间”的较小值，操作返回后再次检查总时限。工具错误、参数错误和错误最终结果回传给模型，有限次修正；模型超时、总时限、HTTP_401与HTTP_402直接停止，不继续发起下一次请求。命令行支持Ctrl+C中断并记录CANCELLED。

## 结果核验示例

Harness从本次读取快照独立累计红胜、黑胜和和棋数量，并累加单步数；要求工具结果及模型最终结果同时匹配。未调用读取和统计工具而直接返回正确数字仍被拒绝。导出任务还要求确认后的文件内容经写后核验，确保“模型声称完成”和“实际完成”分开判断。


---

# 2.5 失败处理与可观测性

| 情况 | 处理方式与最终状态 |
|---|---|
| 非法参数 / 未登记工具 | 记录INVALID_ARGUMENT或UNKNOWN_TOOL；错误回传模型，累计第3次失败为ERROR_LIMIT。 |
| 文件缺失 / 工具异常 | TOOL_EXCEPTION进入上下文；允许有限次修正；持续失败停止。 |
| 只读工具超时 | 终止工具子进程；记录TOOL_TIMEOUT；可有限次修正。 |
| 模型超时 | MODEL_TIMEOUT停止等待；后台HTTP可能仍在执行，不保证服务端取消或免计费。 |
| 步数 / 总时限 | STEP_LIMIT / TOTAL_TIMEOUT；不再执行新的工具请求。 |
| 导出拒绝 / 确认超时 | USER_DENIED / CONFIRM_TIMEOUT；不创建导出文件。 |
| 写入状态不明 | WRITE_UNKNOWN；不自动重试，需核对指定目标文件。 |

## 记录2：日志结构与隐私处理

每次任务生成12位随机task_id；JSONL逐事件追加，JSON保存最终状态及上下文。字段包括UTC时间、工具名与参数、工具返回值、错误类型、步数和耗时。样例数据无个人信息；API密钥不写日志，clean额外替换模型对象中的密钥值及项目绝对路径。报告展示北京时间日期，原始日志明确使用UTC。

~~~text
事件顺序：started → model_response → tool_request
→ tool_result → model_response → … → finished
结果反馈：{"tool_result":{"ok":false,
"error":"INVALID_ARGUMENT"},"call_id":1,"name":null}
~~~

## 记录3：本次真实接口失败与排查

首次真实请求返回HTTP错误，最初日志仅记录HTTPError，无法区分原因。随后在CloudModel中补充HTTP状态码，实际重测记录HTTP_401，并在3次失败后停止。该现象发生在模型接口鉴权阶段，不能据此推断模型已经作出工具决策，也不代表统计工具失败。401不能单独证明密钥本身无效；当前日志不足以进一步确定根因。本次按实际情况停止API排查。随后修正为401/402立即停止，并补充请求地址、Authorization头及密钥格式测试。日志没有保存密钥或原始错误正文。

证据：docs/evidence/exp6/635702810409.jsonl（HTTP_401，3步，ERROR_LIMIT）；早期运行ccbac4a8f4d7仅能证明HTTP异常及错误次数控制。此处保留失败事实，不删除失败后只展示成功记录。


---

# 2.6 测试结果与分析

测试分层：真实模型调用验证正常闭环与人工交互；脚本替身精确触发异常边界。自动化结果：实验六20项通过；实验四12项、实验五6项加实验六共38项通过，最终回归耗时以pytest-console.txt为准。

| 场景 / 输入 | 预期与实际 | 依据 / 判断 |
|---|---|---|
| 脚本正常链路 | SUCCESS → SUCCESS | 9070c4aa6fff<br>3步；219.0ms；通过 |
| 错误参数后修正 | SUCCESS → SUCCESS | cd90b1b38c02<br>4步；219.0ms；通过 |
| 样例不存在 | ERROR_LIMIT → ERROR_LIMIT | 39512955c0f2<br>3步；312.0ms；通过 |
| 最大两步 | STEP_LIMIT → STEP_LIMIT | b6c08937cb96<br>2步；203.0ms；通过 |
| 模拟确认同意 | SUCCESS → SUCCESS | b56cba7f5330<br>4步；219.0ms；通过 |
| 模拟确认拒绝 | USER_DENIED → USER_DENIED | 7bc77a8dfee8<br>3步；219.0ms；通过 |
| 模型超时 | MODEL_TIMEOUT → MODEL_TIMEOUT | a358880978e0<br>1步；31.0ms；通过 |
| 总时限 | TOTAL_TIMEOUT → TOTAL_TIMEOUT | be1afba6660a<br>1步；31.0ms；通过 |
| 工具超时 | ERROR_LIMIT → ERROR_LIMIT | be719342ed6e<br>1步；47.0ms；通过 |
| 虚构完成 | ERROR_LIMIT → ERROR_LIMIT | 1ca001fa1747<br>1步；0.0ms；通过 |
| 越权工具 | ERROR_LIMIT → ERROR_LIMIT | 64c33ab4e82c<br>1步；0.0ms；通过 |
| 确认等待超时 | CONFIRM_TIMEOUT → CONFIRM_TIMEOUT | 7f0e512e4553<br>3步；250.0ms；通过 |

表中12组均为scripted-test-double，模拟确认同意/拒绝不等于人工实点。工具直测、接口错误、正常模型调用等另列记录。判断依据除最终状态外，还包括工具结果是否进入下一次上下文、拒绝后文件数为0、重复导出仅1个文件、虚构完成被拒绝等断言。

异常根因定位：空ID属于参数层；缺失样例属于工具层；超时与步数属于Harness控制层；未读取就结束属于模型决策/核验层；HTTP_401属于服务鉴权层。当前测试验证了控制规则，不能推导大规模复杂任务的可靠性。


---

# 3. 操作记录与真实模型证据

记录4：真实模型接口采用DeepSeek官方HTTPS地址，模型deepseek-flash，temperature=0，max_tokens=1500，响应格式json_object。输入密钥后只发送工具Schema、统计目标、4条样例及当前任务反馈。

| 任务 | 状态 / 步数 | 耗时 / 编号 |
|---|---|---|
| 正常统计 | SUCCESS / 3步 | 3141.0ms<br>103373281b49 |
| 导出确认测试：本次请点同意 | SUCCESS / 4步 | 7344.0ms<br>02842b081ed3 |
| 导出确认测试：本次请点拒绝 | USER_DENIED / 3步 | 7953.0ms<br>e0945235dbb4 |

真实正常任务已满足成功标准。以下事件来自原始日志，不是脚本模拟：

日志1：{"step": 1, "event": "tool_request", "elapsed_ms": 1203.0, "call_id": 1, "name": "read_games", "arguments": {"sample": "games_sample"}}

日志2：{"step": 1, "event": "tool_result", "elapsed_ms": 1344.0, "call_id": 1, "name": "read_games", "ok": true, "result": {"games": [{"id": "G001", "result": "red_win", "plies": 40}, {"id": "G002", "result": "black_win", "plies": 60}, {"id": "G003", "result": "draw", "plies": 80}, {"id": "G004", "result": "red_win", "plies": 100}], "source": "data/exp6/games_sample.json"}}

日志3：{"step": 2, "event": "tool_request", "elapsed_ms": 2188.0, "call_id": 2, "name": "summarize_games", "arguments": {"game_ids": ["G001", "G002", "G003", "G004"]}}

日志4：{"step": 2, "event": "tool_result", "elapsed_ms": 2313.0, "call_id": 2, "name": "summarize_games", "ok": true, "result": {"total": 4, "red_win": 2, "black_win": 1, "draw": 1, "total_plies": 280, "average_plies": 70.0}}

日志5：{"step": 3, "event": "finished", "elapsed_ms": 3141.0, "status": "SUCCESS", "reason": "模型最终结果通过程序独立复算", "summary": {"total": 4, "red_win": 2, "black_win": 1, "draw": 1, "total_plies": 280, "average_plies": 70.0}}

## 记录5：证据文件说明

cloud-suite.json保存最近一次真实运行；各task_id.json和.jsonl保留历次独立记录。boundary-suite.json与simulated/保存12组模拟场景；pytest-results.xml和pytest-console.txt保存38项回归结果；direct-tools.json保存工具直测。流程图为设计图，日志表为真实文件节录，不把排版后的记录冒充终端截图。

图2：本机验证页面实际运行结果截图。完整调用详情见对应任务JSON日志。


---

# 4. 实验小结与仓库提交

本实验把“模型建议做什么”和“程序允许并实际执行什么”分开实现。单Agent可通过JSON协议请求读取、统计和导出；Harness把参数边界、人工确认、预算、独立复算及日志落实在代码中。错误反馈进入后续上下文，使模型有机会修正；无法确认完成的任务返回明确状态，避免仅凭自然语言宣称成功。

当前局限：仅支持4条人工样例的统计任务；未接入真实历史棋局和主棋盘界面；不是象棋引擎；使用自定义JSON协议而非原生工具调用；没有token成本统计、完整审计签名或复杂并发任务隔离。HTTP取消仅停止本地等待；文件写入超时存在状态不明的可能。

改进计划：先取得真实模型正常循环及人工同意/拒绝记录，再连接实际棋局存储；增加输入数据版本或哈希核对，完善损坏数据和并发写入测试；把状态和停止按钮集成到PySide6主界面；在后续发布阶段统一打包桌面应用。本次不宣称已完成最终App打包。

## 仓库与文件路径

仓库：https://github.com/jyan5668-hub/AI-Xiangqi-Assistant

| 文件路径（仓库相对路径） | 用途 |
|---|---|
| app/exp6_tools.py | 工具Schema、参数校验与执行 |
| app/exp6_agent.py | 模型适配、Agent循环、Harness |
| app/exp6_web.py | 密钥本机输入、人工确认、真实验证 |
| app/exp6_evidence.py | 模拟边界证据生成 |
| data/exp6/games_sample.json | 4条人工样例 |
| tests/test_exp6_agent.py | 20项控制规则检查 |
| design/exp6-agent-loop.mmd | 可编辑循环图 |
| docs/experiments/exp6-run-guide.md | 运行与排错说明 |
| docs/evidence/exp6/ | 直测、回归、真实与模拟日志 |
| docs/experiments/exp6-agent-harness-v1.md | 本报告Markdown版本 |

本实验代码对应Commit：39117db7ba4155685022153066e9b4dae8cc6272

## 提交前核对

学习通只上传一份PDF。本报告按现有证据整理；真实模型正常闭环仍未验证，不满足该项实验要求。文件命名已按“班级-学号-姓名-实验6-工具调用、Agent与Harness实现.pdf”设置。
