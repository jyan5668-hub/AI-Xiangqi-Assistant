# 实验 9 · Harness 可靠性与迭代优化

评测对象是棋盘「快捷操作 → 象棋知识问答 → 本地资料」实际调用的 `app.exp7_qa.ask()`。使用 Python 3.12.16、PySide6 6.12.0、pytest 9.1.1 在 Windows 验证。批量评测只需 Python 标准库，界面和截图需要 PySide6，回归需要 pytest。

| 阶段 | 代码 Commit | 全量结果 |
| --- | --- | --- |
| 实验 8 基线 | `8bca121` | 17/24 |
| 第一轮：检索主题约束 | `97f302f` | 21/24 |
| 第二轮：逐分句检查资料 | `28cfa74` | 24/24 |
| 最终验证版：修正 Qt 测试清理 | `691a92c` | 24/24，应用逻辑与 `28cfa74` 相同 |

## 运行、比较与定位

从仓库根目录在 Git Bash 运行下列命令。创建的快照位于项目的 `tmp` 目录。`--commit` 填入所执行快照的 Git Commit。

```bash
for entry in baseline:8bca121 round1:97f302f round2:691a92c; do
  stage=${entry%%:*}
  ref=${entry#*:}
  commit=$(git rev-parse "$ref^{commit}") || exit 1
  mkdir -p "tmp/exp9/$stage" || exit 1
  git archive "$commit" | tar -xf - -C "tmp/exp9/$stage" || exit 1
  python tools/exp9_eval.py run --project "tmp/exp9/$stage" --version "$stage" \
    --commit "$commit" --output "tmp/exp9/$stage.json" || exit $?
  if [ "$stage" = baseline ] || [ "$stage" = round2 ]; then
    python tools/exp9_eval.py run --project "tmp/exp9/$stage" --version "$stage" \
      --commit "$commit" --output "tmp/exp9/$stage-stability.json" --stability || exit $?
  fi
done
python tools/exp9_eval.py compare tmp/exp9/baseline.json tmp/exp9/round1.json \
  tmp/exp9/round2.json --output tmp/exp9/comparison.csv
```

用例在 `cases.json`，运行方式和复测清单在 `config.json`。结果保存在 `docs/evidence/exp9/`。按 `cases[].id` 和 `trial` 查询逐条记录，`task_id` 可区分相同问题的多次运行。`output.retrieved` 记录实际取得的片段和分数。第一轮和最终版另有 `output.retrieval_trace`，记录分句、候选分数、匹配词、主题资格及保留结果。`errors` 记录断言差异，`manual_review` 可补写人工核对意见。中断时将剩余用例标为 `not_run`。通过率分母包含所有计划用例，平均用时包含已执行的通过和失败用例。

每个版本使用独立进程和快照，按同一固定顺序运行。应用逐次读取同一份知识库，不复用会话、缓存或前一任务结果。评测是只读问答，Qt 回归涉及的写入使用临时目录。记录中的 SHA-256 以 UTF-8 文本计算，统一换行并忽略 BOM。所有样例本地完成，模型调用数和接口费用均为零，Token 数不适用。

## 界面与回归

```bash
python -m app.main
python -m pytest -q --basetemp=tmp/exp9-pytest
python tools/exp9_capture.py --project tmp/exp9/baseline --version baseline --output tmp/exp9/figures
python tools/exp9_capture.py --project tmp/exp9/round2 --version round2 --output tmp/exp9/figures
```

最终版全量回归 51 项，单独的问答界面测试 12 次启动，每次 13 项且退出码均为 0。修复后的夹具按「关闭窗口、确认任务结束、释放 Qt 实例」顺序清理。R20 检查两条答复和两处来源入同一笔记，R22 检查部分资料不足时保存按钮禁用。报告中的界面图使用 `QWidget.grab()` 在真实运算和界面更新完成后截取。

## 适用范围

本轮按顺序完成两轮修改与复测，所有记录均在实际执行日期生成。现有知识库只覆盖项目范围、兵卒移动、棋局保存和 RAG 流程。复合问题优先用问号或分号分隔，单纯关键词能否支持问法取决于主题规则与检索到的资料。对同义改写的普遍覆盖率、逐句语义蕴含和棋局战术建议需要额外数据及人工复核。
