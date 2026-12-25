# AI象棋对弈助手

面向象棋入门学习者的 Windows 桌面练习软件。项目包含本地棋盘操作、确定性走子校验、基础终局判断、象棋知识检索和一个受限统计 Agent。当前版本仍然不是完整棋力引擎。

## 功能

- 10×9 象棋棋盘，红方棋子显示为红色、蓝方棋子显示为蓝色。支持点击选子、走子、回合切换、保存和读取本地棋局，以及生成简单复盘提示。
- 走子会校验棋子几何规则、行棋方、路径阻挡、己方棋子占位和将帅安全。程序会识别将军、吃掉将帅、将死和无合法走法的和棋，并在棋局结束后锁定继续走子。
- 象棋知识问答默认使用本地知识库。回答附来源编号，资料不足时提示用户补充或拆分问题。
- 可选的 OpenAI 兼容问答端点。发送前显示确认框，只发送脱敏的问题和检索片段。
- 独立的实验六 Agent 页面读取固定的四局测试数据，调用允许列表中的统计工具，程序再独立复算。导出摘要前询问用户。
- 实验九、实验十记录固定问答、输入与输出检查、语料完整性和写入保护验证。

## 课程实验覆盖

最终版本保留并整合实验5至实验10的实现与证据。实验5对应 LLM、Context 和 RAG 问答链路，实验6对应工具调用、Agent 和 Harness 约束，实验7对应核心 AI 能力原型，实验8对应 AI 能力与软件系统集成，实验9对应 Harness 可靠性与迭代优化，实验10对应 AI 软件安全风险分析与防护。每项实验的运行说明、测试记录和证据均保存在 `docs/experiments/`、`docs/evidence/` 与 `app/` 目录中。

课程页面中实验5至实验10均显示为已完成，截图证据位于 `docs/evidence/final/03-course-experiments-5-10.png`。

## 环境

- Windows 10 或 Windows 11
- Python 3.12，其他新版本需自行验证
- Python 包版本见 requirements.txt 和 requirements-dev.txt

## 安装和启动

在项目根目录打开 PowerShell，执行：

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install --upgrade pip
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m app.main

首次打开后，点击棋子再点击目标位置走子。右侧可保存棋局、读取最近棋局、结束并查看简单复盘提示，或打开「象棋知识问答」。问答样例为「红兵过河前后分别怎么走？」。预期本地模式显示 K-002 来源和规则摘录。输入「天气如何？」时，因本地知识库没有天气内容，会提示资料不足。

测试命令：

    .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
    .\.venv\Scripts\python.exe -m pytest -q

## 可选云端问答

本地资料模式不要求 API 密钥。若要使用可选的兼容接口，在本机 PowerShell 当前会话设置地址、模型名和密钥，再启动应用。请勿把密钥提交到 Git、截图或聊天中。

也可以在“象棋知识问答”窗口的云端配置栏中输入接口地址、模型名和 API Key。密钥只在当前进程内存中使用，不会写入项目文件。

    $env:LLM_ENDPOINT = "https://api.deepseek.com/v1"
    $env:LLM_MODEL = "deepseek-chat"
    $env:LLM_API_KEY = "在本机粘贴自己的密钥"
    .\.venv\Scripts\python.exe -m app.main

进入问答框后选择云端模式。确认框会说明目标主机及发送内容。拒绝后不会创建本次请求。仓库中的云端防护用例使用模拟服务，本机没有提交任何 API 密钥或云端成功结果。是否能调用云端模型取决于用户自行配置的有效密钥、接口地址和模型名。API 计费取决于账户和模型，项目不会记录密钥、Token 用量或价格。

单独启动实验六 Agent 页面：

    .\.venv\Scripts\python.exe -m app.exp6_window

页面用密码输入框接收临时密钥，不把密钥写入文件。固定四局数据的统计摘要应为总数 4，红胜 2，黑胜 1，和棋 1，总着数 280，平均 70 着。该 Agent 访问固定样例，不是主界面棋局的自动棋手。

## 项目结构

    app/                 桌面界面、棋局逻辑、RAG、Agent、Harness 与安全检查
    data/                固定测试数据
    design/              架构与流程图、界面原型
    docs/experiments/    需求、运行说明与安全用例
    docs/evidence/       实际界面截图和测试记录
    tests/               Pytest 自动化测试
    tools/               测试、审计和证据生成工具

完整设计和实现说明见最终交付 PDF。课程答辩材料中的演示视频由学生本人录制并补入 ZIP。

## 主要实现位置

- 棋盘界面与本地持久化：app/main.py
- RAG 问答与返回结果检查：app/exp7_qa.py
- 问答对话框与保存动作：app/exp8_qa.py
- 输入、资料摘要、脱敏和笔记写入保护：app/exp10_security.py
- 实验六工具及参数校验：app/exp6_tools.py
- Agent 决策、Harness 限额与确认导出：app/exp6_agent.py

## 版本与仓库

仓库：https://github.com/jyan5668-hub/AI-Xiangqi-Assistant

最终版本源码与证据：https://github.com/jyan5668-hub/AI-Xiangqi-Assistant/tree/main
