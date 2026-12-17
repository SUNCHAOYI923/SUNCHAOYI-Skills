---
name: oi-problem-generator
description: 将单道算法竞赛题、思路或标程改编成可评测题包，也用于补强现有题包的数据、校验器、特殊判题或部分分；纯讲题、翻译和多题题册不使用。
---

# 信息学题目改编生成器

按用户指定范围交付：完整题包须有真实题面、程序和数据；局部维护只改受影响文件并重验。只有“改编这题”而无额外限制时，保留算法核心，设计有教学意义的单题变式。题名、背景等可自行决定；答案定义、合法输入或判题规则不明时先核对材料并澄清。

## 工作顺序

1. **定题**：读 [改编质量](references/adaptation-quality.md)，写清原题核心、变化、目标算法和约束依据。规则变化后重证正确性及答案上界。
2. **定规格**：读 [执行约定](references/execution-contract.md) 与 [工作规格](references/problem-spec.md)。新题将作者规格与交付目录分开；旧题沿用现有目录和用户排版。
3. **写题面与程序**：按实际评分方式选 OI 或 ICPC，读 [题面语言与格式](references/statement-format.md)。新写、翻译或统一排列、子串、子序列、MEX、字典序、路径及树等术语时，读 [中英专业术语表](references/terminology.md)，核对连续性、空对象与重复元素等边界。若可访问用户题库，选 2–3 道同类题核对具体措辞，不照搬旧题笔误。OI 再读 [部分分](references/partial-scoring.md)；普通测试点表没有分值列，引用的大样例须有真实附件。解法证明放作者材料，不放 `problem.md`。写标程时读 [C++ 写法](references/std-style.md)，用样例、边界和小规模独立暴力验证。
4. **造数据**：按 [数据设计](references/generator-design.md) 建立“错法 → 区分条件 → 测试点 → 实测结果”的对应关系。实现生成器、输入校验器或 checker 时读 [评测工具](references/judge-tools.md)。运行流水线，并按 [质量检查](references/qa-workflow.md) 实测典型错解，保留反例和仍存活的错解。
5. **核验交付**：运行题面 lint 和 `verify_package.py --strict`，核对规格、实际数据、样例附件及题面公开限制。分别报告结构检查、标程独立验证和错解区分的结果；缺少编译器或 Testlib 时说明未验证的阶段。

修改旧题包时只读相关参考、执行受影响步骤；规格或源码影响数据则重跑流水线，纯题面排版只需重验题面。交互评测与多题编排不套用单题流水线。

## 产物与命令

完整题包包含 `problem.md`、`std.cpp`、`gen.cpp`、`val.cpp`、`info.md`、`data.zip`；必要时加 `checker.cpp` 和样例 ZIP。规格、暴力、错解与报告放在 `<root>/.problem-package-work/<slug>/`，正式数据格式遵从现有仓库或用户要求。脚手架只生成待实现的骨架，不能代替完成题目。

将以下占位符换成实际绝对路径。脚本使用 Python 3.10+，编译需要 `g++`。按 [Testlib 说明](assets/testlib/README.md) 准备头文件。Windows 下先设 `$env:PYTHONUTF8='1'`。错解评测在转换为编号 ZIP 前执行，按标程实测调整 `--timeout`，特殊判题另加 `--testlib "<tools>/testlib.h"`。仅运行可信的作者程序。

```text
python "<skill>/scripts/scaffold_problem.py" --spec "<work>/problem.json" --out-root "<root>"
python "<skill>/scripts/run_pipeline.py" "<problem>" --spec "<work>/problem.json" --testlib "<tools>/testlib.h"
python "<skill>/scripts/assess_solutions.py" "<problem>" --candidate "<work>/wrong.cpp" --timeout 2 --report "<work>/strength.json"
python "<skill>/scripts/lint_statement.py" "<problem>/problem.md" --strict
python "<skill>/scripts/verify_package.py" "<problem>" --spec "<work>/problem.json" --strict
```
