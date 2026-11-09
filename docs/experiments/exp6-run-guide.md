# 实验六运行说明

项目：AI象棋对弈助手。实验模块提供可独立运行的单Agent样例统计功能，尚未接入主棋盘按钮。

## 1. 环境与启动

在项目根目录操作，Python 3.12及以上。核心Agent、工具、本机网页仅依赖标准库；测试需要pytest；可选桌面窗口需要PySide6。

~~~powershell
.\.venv\Scripts\python.exe -m app.exp6_web
~~~

打开 http://127.0.0.1:8766/ ，在密码框输入DeepSeek官方API密钥并点击开始验证。服务只监听127.0.0.1，密钥仅用于当前运行，不保存到文件。第一次导出请求选择同意，第二次选择拒绝。模型为deepseek-flash，接口为https://api.deepseek.com/v1/chat/completions。

若原解释器不能启动，可以在PyCharm中配置可用Python并安装pytest；不要删除原虚拟环境。本次自动化验证使用Python 3.12.14和项目现有site-packages，报告记录了实际运行环境。

## 2. 命令行模式

~~~powershell
.\.venv\Scripts\python.exe -m app.exp6_agent --ask-key
.\.venv\Scripts\python.exe -m app.exp6_agent --ask-key --export
~~~

密钥采用getpass隐藏输入，勿直接把密钥写入命令历史。导出前输入YES明确同意；其他输入拒绝。CLI默认20秒确认超时；网页模式60秒。网页模式不读取中转站配置；命令行支持LLM_ENDPOINT、LLM_MODEL、LLM_API_KEY环境变量。

## 3. 测试与证据

~~~powershell
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe -m app.exp6_evidence
~~~

测试文件tests/test_exp6_agent.py检查20项控制规则。app.exp6_evidence运行12个可重复边界场景，明确标记scripted-test-double，不代替真实模型测试。测试导出位于独立临时目录，结束后清理。真实导出保存在output/exp6/任务编号-summary.json。

证据文件：docs/evidence/exp6/direct-tools.json（工具直测）；boundary-suite.json（模拟边界汇总）；simulated/（边界原始日志）；cloud-suite.json（最近一次真实模型3组任务）；任务编号.json与.jsonl（完整上下文与逐事件日志）。运行编号用于对应请求和结果，不能把脚本替身输出称为模型推理证据。

## 4. 限制与排错

默认最多8次模型决策，模型30秒、读取工具3秒、总运行120秒；网页为180秒、确认60秒。失败累计允许2次修正，第三次失败结束；401/402立即停止，避免无效重复请求。只读工具在子进程执行，超时终止；HTTP线程只停止等待，服务端可能继续计费。导出状态不明返回WRITE_UNKNOWN并禁止自动重试，需要核对目标文件。

HTTP_401为鉴权未通过，不能仅凭状态码断定密钥无效；HTTP_402需核对余额；HTTP_429需稍后再试。不要把错误响应正文或密钥贴入仓库。样例仅4局，不代表真实战绩；不提供棋力评价、最佳着法或自动操作真实对局。

## 5. 文件索引

- app/exp6_tools.py：工具定义、约束、固定样例读取与统计。
- app/exp6_agent.py：模型适配器、Agent循环、Harness、独立复算与日志。
- app/exp6_web.py：本机网页输入、人工确认及3组真实测试。
- app/exp6_window.py：可选PySide6实验窗口。
- app/exp6_evidence.py：边界场景证据生成器。
- data/exp6/games_sample.json：人工构造的4条样例。
- tests/test_exp6_agent.py：自动化测试。

