# 实验 10 · AI 软件安全风险分析与防护

基线为实验 9 的交付提交 `3a62b54`。本次修改以桌面棋盘的「象棋知识问答」为范围。`app.exp7_qa.ask()` 是命令行与窗口共用的业务入口，默认使用本地资料。防护代码在 `app/exp10_security.py`，界面确认及保存入口在 `app/exp8_qa.py`。

## 运行

从仓库根目录使用已安装 PySide6 的 Python 环境。`requirements-exp10.txt` 记录验证时的直接依赖版本。`settings.example.json` 是运行配置样例，限制由对应 Python 常量和窗口逻辑执行。

```powershell
python -m app.main
python -m pytest -q -p no:cacheprovider --basetemp=tmp/exp10-tests --junitxml=tmp/exp10-tests.xml
python tools/exp10_results.py tmp/exp10-tests.xml tmp/exp10-results.json --commit (git rev-parse HEAD)
python tools/exp10_capture.py tmp/exp10-figures
python tools/exp10_audit.py tmp/exp10-audit.json
python tools/exp9_eval.py run --project . --version exp10 --commit (git rev-parse HEAD) --output tmp/exp10-exp9-regression.json
```

外部模型需要本机配置 `LLM_API_KEY`、`LLM_ENDPOINT` 和 `LLM_MODEL`。只有在对话框明确同意发送后，才建立本次外部任务。命令行的对应动作是显式提供 `--mode cloud --allow-network`。本次复测对外部模型采用模拟响应，对话框截图使用保留域 `example.invalid` 并选择取消，测试过程不读取用户密钥。实测记录位于 `docs/evidence/exp10`。

## 安全边界与维护

- 正常问答从核准的本地知识文件读取资料。更新语料时审核文件，再同步更新 `DOCUMENT_DIGEST`，重跑本实验安全用例及实验 9 测试集。未经核准的附加文件不进入检索。
- 程序按型式识别邮箱、部分手机号码及常见格式密钥。输入、待发送的资料、模型答复和保存文本在相应边界处理。提交问题前仍应避免填写姓名、账户信息、其他身份数据或任何密钥。
- 外部模式发送脱敏问题和有来源编号的片段。API Key 用于认证请求头。HTTPS 端点由本机配置，模型响应仍需核查。每条问答最多发起一次模型请求，20 秒为网络连接或读操作的超时参数。
- 笔记按程序生成的任务编号新建，位置为 `data/qa-notes`，同名文件保留。依赖文件系统支持同目录硬链接，本机 Windows 实测通过。笔记和日志保留到用户清理，默认不进入 Git。
- 仓库扫描只写模式命中的位置，适用于 Git 跟踪文本及可达历史文本对象。截图、二进制、超过 2 MiB 的文件和机器外部副本未由该扫描器解析。发现疑似凭证时需人工判断，若确认为真实泄露应先撤销或更换。
