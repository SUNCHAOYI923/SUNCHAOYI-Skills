---
name: oi-problem-generator
description: 将单道算法竞赛题、思路或标程改编成可评测题包，也用于补强现有题包的数据、校验器、特殊判题或部分分；纯讲题、翻译和多题题册不使用。
---

# 信息学题目改编生成器

按用户的交付范围工作。只要草案时直接给文本。维护旧题包时保留目录、题面风格和未涉及的文件，只读对应参考并复验受影响的部分。纯排版改动只检查题面，规格或源码影响数据时重跑流水线。交互题和多题编排不套用此流程。

## 改编单题

1. 按 [改编质量](references/adaptation-quality.md) 提炼算法核心。未指定变式时围绕一个教学目标设计变化，自定背景和题名。规则变化后重证正确性、复杂度与答案上界。答案定义、合法输入或判题规则仍不清楚时先核对材料，再澄清。
2. 按 [执行约定](references/execution-contract.md) 分开作者材料与交付目录，从 [工作规格](references/problem-spec.md) 建立 `problem.json`。脚手架只生成骨架，交付前补齐程序和实际数据。
3. 按实际计分方式选择 [题面格式](references/statement-format.md)。涉及专业概念时用 [中英术语表](references/terminology.md) 核对边界。有可用的用户题库时参考 2–3 道同类题的措辞。OI 另核对 [部分分](references/partial-scoring.md)。
4. 按 [C++ 写法](references/std-style.md) 实现标程，用样例、边界和独立暴力验证。证明放在作者材料中。根据 [数据设计](references/generator-design.md) 和 [评测工具](references/judge-tools.md) 实现生成器、校验器与必要的 checker。
5. 按 [质量检查](references/qa-workflow.md) 实测典型错解并严格验包。分别报告题包结构、标程独立验证、错解区分结果及未验证的部分。

## 命令

以下占位符换成绝对路径。脚本使用 Python 3.10+。编译需要 `g++` 和 [Testlib](assets/testlib/README.md)。Windows 下先设 `$env:PYTHONUTF8='1'`。仅运行可信的作者程序。

```text
python "<skill>/scripts/scaffold_problem.py" --spec "<work>/problem.json" --out-root "<root>"
python "<skill>/scripts/run_pipeline.py" "<problem>" --spec "<work>/problem.json" --testlib "<tools>/testlib.h"
python "<skill>/scripts/assess_solutions.py" "<problem>" --candidate "<work>/wrong.cpp" --timeout 2 --report "<work>/strength.json"
python "<skill>/scripts/verify_package.py" "<problem>" --spec "<work>/problem.json" --strict
```

严格验包已包含题面检查。仅改题面时可单独执行 `python "<skill>/scripts/lint_statement.py" "<problem>/problem.md" --strict`，多组数据加 `--multiple-test-cases --test-count-variable t` 并替换变量名。
