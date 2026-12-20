# AI象棋对弈助手

面向象棋入门学习者的 Windows 桌面练习软件。项目把本地棋盘操作、象棋知识检索和一个受限统计 Agent 放在同一项目中。当前版本是学习原型，不包含完整象棋规则裁判或可对弈的棋力引擎。

## 功能

- 10×9 象棋棋盘，支持点击选子、走子、回合切换、保存和读取本地棋局，以及生成简单复盘提示。
- 象棋知识问答默认使用本地知识库。回答附来源编号，资料不足时提示用户补充或拆分问题。
- 可选的 OpenAI 兼容问答端点。发送前显示确认框，只发送脱敏的问题和检索片段。
- 独立的实验六 Agent 页面读取固定的四局测试数据，调用允许列表中的统计工具，程序再独立复算。导出摘要前询问用户。
- 实验9、实验10记录固定问答、输入与输出检查、语料完整性和写入保护验证。

## 环境

- Windows 10 或 Windows 11
- Python 3.12，其他新版本需自行验证
- Python 包版本见 `requirements.txt` 和 `requirements-dev.txt`

## 安装和启动

在项目根目录打开 PowerShell：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app.main
```

首次打开后，点击棋子再点击目标位置走子。右侧可保存棋局、读取最近棋局、结束并查看简单复盘提示，或打开「象棋知识问答」。问答样例为「红兵过河前后分别怎么走？」。预期本地模式显示 K-002 来源和规则摘录。输入「天气如何？」时，因本地知识库没有天气内容，会提示资料不足。

测试命令：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

## 可选云端问答

本地资料模式不要求 API 密钥。若要使用可选的问答模型，在**本机 PowerShell 当前会话**设置兼容接口地址、模型名和密钥，再启动应用。请勿把密钥提交到 Git、截图或聊天中。

```powershell
$env:LLM_ENDPOINT = "https://api.deepseek.com/v1"
$env:LLM_MODEL = "deepseek-chat"
$env:LLM_API_KEY = "在本机粘贴自己的密钥"
.\.venv\Scripts\python.exe -m app.main
```

进入问答框后选择云端模式。确认框会说明目标主机及发送内容。拒绝后不会创建本次请求。测试和报告中的云端防护用例使用模拟服务，只有实验六证据记录的 Agent 运行是真实 DeepSeek 模型调用。API 计费取决于账户和模型，项目没有记录上述 Agent 运行的 Token 用量或价格。

要单独运行实验六 Agent 页面：

```powershell
.\.venv\Scripts\python.exe -m app.exp6_window
```

页面用密码输入框接收临时密钥，不把密钥写入文件。固定四局数据的统计摘要应为总数 4，红胜 2，黑胜 1，和棋 1，总着数 280，平均 70 着。该 Agent 访问固定样例，不是主界面棋局的自动棋手。

## 项目结构

```text
app/                 桌面界面、棋局逻辑、RAG、Agent、Harness 与安全检查
data/                固定测试数据
design/              架构与流程图、界面原型
docs/experiments/    需求、运行说明与安全用例
docs/evidence/       实际界面截图和测试记录
tests/               Pytest 自动化测试
tools/               测试、审计和证据生成工具
```

完整设计和实现说明见最终交付 PDF。课程答辩材料中的演示视频由学生本人录制并补入 ZIP。

## 主要实现位置

- 棋盘界面与本地持久化：`app/main.py`
- RAG 问答与返回结果检查：`app/exp7_qa.py`
- 问答对话框与保存动作：`app/exp8_qa.py`
- 输入、端点、摘要、脱敏和笔记写入保护：`app/exp10_security.py`
- 实验六工具及参数校验：`app/exp6_tools.py`
- Agent 决策、Harness 限额与确认导出：`app/exp6_agent.py`

## 版本与仓库

仓库：https://github.com/jyan5668-hub/AI-Xiangqi-Assistant

主要迭代记录：

- 实验6 Agent 和 Harness：[`a9555ed`](https://github.com/jyan5668-hub/AI-Xiangqi-Assistant/commit/a9555ed5a4f3d6178c4fba3ca22bb0fad1cb273d)
- 实验9固定问题集回归：[`3a62b54`](https://github.com/jyan5668-hub/AI-Xiangqi-Assistant/commit/3a62b54c4e37109711627a66c7c392122ee0582c)
- 实验10安全实现：[`98f5229`](https://github.com/jyan5668-hub/AI-Xiangqi-Assistant/commit/98f5229ad961d76f6262bdd339804c49f7cdaa3e)
- 实验10测试和截图记录：[`ad2f166`](https://github.com/jyan5668-hub/AI-Xiangqi-Assistant/commit/ad2f1665688c4ea3c85f29bdc99084067c662dd3)

最终课程交付源代码与该仓库版本一致。模型密钥、本机虚拟环境、日志和缓存不属于提交内容。
