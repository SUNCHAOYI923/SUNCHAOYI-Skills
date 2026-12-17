# 工作规格

JSON 规格是临时作者输入，不能复制到最终题目目录。可从 [示例规格](../assets/problem-spec.example.json) 起稿，按题意替换各字段并补齐待实现内容。

## 顶层字段

- `id`：题面一级标题中的题目标识。
- `language`：默认 `zh-CN`。
- `title`：题名和默认文件夹名。
- `folder_name`：可选文件夹名覆盖。
- `time_limit_ms`、`memory_limit_mb`、`cpp_standard`：基础限制与编译标准。
- `limit_rationale`：时空限制依据，说明标程最坏情况消耗和限制余量。
- `statement`：背景、描述、输入输出、说明、限制、样例和多组数据元信息。
- `solution`：算法概述、证明、复杂度、实现注意事项。
- `checker`：判题模式和接受规则。
- `validator_checks`：`val.cpp` 强制检查项。
- `data_plan`：随机种子、命名规则、测试点、边界情况和错误做法。
- `partial_scoring`：部分分配置。
- `assumptions`、`unresolved_issues`：假设与未决问题。
- `adaptation`：可选作者记录，字段见 [改编质量](adaptation-quality.md)。脚手架会将其写入 `info.md`。

`data_plan.wrong_solutions` 保持字符串列表，表示待验证的错误原理；实测结果另存作者目录的 `strength.json`，再把结论汇总到 `info.md`，不要将意图误写为通过证据。

## `statement`

- `multiple_test_cases`：是否多组数据，默认 `false`。
- `test_count_variable`：测试组数变量，默认 `t`。
- `case_input_format`：单组数据格式。启用多组数据时脚手架自动加入规范开头。此字段为空时沿用 `input_format`，已含多组说明的完整输入格式会原样保留。
- `samples[]`：`input`、`output` 始终存放实际样例内容，供流水线执行验证。附件样例还可设置 `input_ref`、`output_ref`（例如 `mirror/mirror2.in`、`mirror/mirror2.ans`），题面显示引用，验证器核对引用 ZIP 内文件与实际样例一致。
- 新题默认将样例解释与数据范围放在 `## 说明/提示`；`data_range_markdown` 填写实际公开范围：ICPC 用完整的“对于 $100\%$ 的数据，……”句子，OI 用测试点表及必要的共同条件。若未填写，脚手架从 `constraints` 生成全局范围；普通测试点部分分会留下待补充标记，须按实际编号手写分布表。只有明确捆绑计分时，脚手架才根据 `partial_scoring.subtasks` 生成带分值的子任务表。表格和实际数据仍需人工逐点核对。
- `layout: "legacy"` 仅供必须沿用旧稿 `## 限制条件` 排版时使用。`sample_fence` 可覆盖新题默认的 `text` 围栏标记。
- OI 的普通测试点题面列编号、范围和特殊性质，不列分值；共同下界写在范围列表头（如 `$1 \le n \le$`），各行填上界，较大的上界写成 `$10^5$`、`$2 \times 10^5$` 等。若表头只写变量，各行应写完整区间。只有捆绑子任务表才列分值。实际采用捆绑测试时设置 `partial_scoring.bundled: true`。ICPC 题保持 `partial_scoring.enabled: false`，题面只给 $100\%$ 范围。
- 已有题面的标题、背景位置、样例围栏和数据范围表格以用户当前版本为准；规格同步保存其语义与样例原文，不用脚手架重新覆盖用户排版。

## `data_plan.cases[]`

- `name`：唯一压缩包基名。
- `args`：传给 `gen.cpp` 的参数。
- `scale`：规模。
- `distribution`：结构或取值分布。
- `purpose`：测试点目的。
- `targets`：攻击的错误做法。
- `subtasks`：可选子任务编号列表。启用部分分时，省略该字段会按 `partial_scoring.subtasks[].tests` 推导归属。显式填写时两者须一致。

测试点名以英文字母或数字开头，其余字符可为英文字母、数字、点、下划线或连字符。禁止连续两个点及 Windows 设备名（如 `CON`）。忽略大小写后各名称仍须唯一。

## `partial_scoring.subtasks[]`

- `id`、`score`。
- 公开 `constraints`。
- 可选 `depends_on`。
- 精确 `tests`。

分值之和必须等于 `total_score`；依赖必须无环；启用部分分时，每个生成测试点都必须被分配。
