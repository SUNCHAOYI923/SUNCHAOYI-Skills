# 质量检查流程

## 端到端流程

```mermaid
flowchart TD
    A["收到单题材料"] --> B{"明确只要文本？"}
    B -->|是| C["只起草或修改文本"]
    B -->|否| D["创建工作规格和最终目录"]
    D --> E["写题面、std.cpp、gen.cpp、val.cpp、可选 checker.cpp"]
    E --> F["设计边界、随机、满规模和对抗数据"]
    F --> G["必要时写暴力或差分测试"]
    G --> H["编译源码"]
    H --> I{"编译通过？"}
    I -->|否| J["修源码或报告依赖阻塞"]
    J --> H
    I -->|是| K["逐点生成、校验输入、生成答案"]
    K --> L["创建 data.zip"]
    L --> M["检查题面和最终目录"]
    M --> N{"严格验证通过？"}
    N -->|否| O["修复后重验"]
    O --> M
    N -->|是| P["交付路径和验证摘要"]
```

## 必跑命令

题面检查：

```bash
python scripts/lint_statement.py <problem-dir>/problem.md --strict
```

数据流水线：

```bash
python scripts/run_pipeline.py \
  <problem-dir> \
  --spec /work/problem.json \
  --testlib /path/to/testlib.h
```

最终验证：

```bash
python scripts/verify_package.py \
  <problem-dir> \
  --spec /work/problem.json \
  --strict
```

## 人工复核

- `std.cpp`：复杂度、整数宽度、本地文件 I/O、调试输出、无关模板。
- `gen.cpp`：一次调用一个测试点，参数可读，覆盖错误做法。
- `val.cpp`：范围、形状、总量、图/字符串语义和 EOF。
- `checker.cpp`：只检查输出，不校验输入；选手输出和标准输出规则一致。
- `problem.md`：题意不依赖样例，输出形式完整，数据范围无矛盾。
- `info.md`：生成命令、数据目的、哈希、测试点数量与 `data.zip` 一致。旧包若缺少流水线标记，在生成数据包的摘要前后各放一个 `<!-- DATA_PACKAGE_BEGIN -->` 和 `<!-- DATA_PACKAGE_END -->`。流水线仅替换两个标记之间的内容，保留其他作者记录。
- 流水线默认 ZIP 含 manifest。用 `verify_package.py --spec /work/problem.json --strict` 核对源码与规格哈希，并在转换格式前完成错解评测。
- 若按仓库格式交付编号的 `1.in/1.out` 数据 ZIP，先将已验证的流水线 ZIP 保存在作者工作目录。按 `data_plan.cases` 顺序从 1 开始编号，更新 `info.md` 后再次运行严格验证并加 `--pipeline-zip /work/original.zip`，逐点对照原输入和答案的字节哈希并编译当前标程复算。若旧包没有原 ZIP，省略该参数可检查数量和标程输出，但无法据此核实原始点序、输入来源和子任务归属。

## 可执行语义检查

- 流水线将规格中的实际样例输入送入 `val.cpp` 和 `std.cpp`，按实际判题规则检查样例输出；特殊判题允许与标程不同但合法的输出。题面引用附件样例时，规格仍保留实际输入输出，并另记 `input_ref`、`output_ref`。严格包检查核对题面引用、附件 ZIP 内容和规格。样例解释的逻辑仍需人工检查。
- 为 validator 提供越界、缺项、额外 token 及本题关键语义违法输入，确认会拒绝；正常边界也要通过，防止校验器过严。
- checker 先接受标准答案和其他合法答案，再验证格式错误及语义错误。流水线的“附加 token”测试只是基础检查，不能代替这些语义测试；checker 崩溃或 `_fail` 是评测错误。
- `run_pipeline.py --timeout` 是单次工具执行的超时保护，不代表竞赛时间限制。生成或标程较慢时按实测调整；编译单次上限为 120 秒。

## 解法复核

- 标程最坏情况应有明确时空估计，并写入 `limit_rationale`。
- 暴力或独立正确程序只留在临时工作目录，用于小随机对拍。
- 慢解、错解和溢出版本只作为测试设计依据，不进入最终目录。
- 按 [数据设计](generator-design.md) 的实测流程运行代表性错解，保存报告和存活列表。已卡掉、仅设计覆盖、尚未验证分别记录。

```text
python "<skill>/scripts/assess_solutions.py" "<problem>" --candidate "<work>/wrong_greedy.cpp" --candidate "<work>/wrong_overflow.cpp" --timeout 2 --report "<work>/strength.json"
```

特殊判题增加 `--testlib "<tools>/testlib.h"` 并使用流水线同版本的头文件。C++ 标准默认从 manifest 读取。该工具不提供独立正确性证明，小范围暴力对拍仍需单独执行。

## 临时文件

暴力、压力测试、原始数据、构建产物和规格文件只能留在工作目录，不得进入最终题目目录。
