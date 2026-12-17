# {{ID}} {{TITLE}} - 出题信息

## 基本信息

- 题目目录：`{{FOLDER_NAME}}`
- 时间限制：{{TIME_LIMIT_MS}} ms
- 空间限制：{{MEMORY_LIMIT_MB}} MB
- C++ 标准：`{{CPP_STANDARD}}`
- 判题方式：{{CHECKER_MODE}}
- 部分分：{{PARTIAL_SCORING}}

{{ADAPTATION}}

## 标准解法

### 算法概述

{{SOLUTION_SUMMARY}}

### 正确性要点

{{SOLUTION_PROOF}}

### 复杂度

{{SOLUTION_COMPLEXITY}}

### 实现注意事项

{{IMPLEMENTATION_NOTES}}

## 时空限制依据

{{LIMIT_RATIONALE}}

## 数据生成总览

- 全局种子：`{{GLOBAL_SEED}}`
- 测试命名规则：{{TEST_NAMING}}
- `gen.cpp` 每次调用生成一个完整测试点。
- 若命令中未显式提供 `--seed`，流水线会使用“全局种子 + 测试序号”；实际完整参数见 ZIP manifest。

{{DATA_CASES_TABLE}}

## 数据梯度与结构分布

{{DATA_GRADIENT}}

## 边界情况

{{CORNER_CASES}}

## 重点针对的错误做法

{{WRONG_SOLUTIONS}}

## 校验器检查项

{{VALIDATOR_CHECKS}}

## 自定义判题说明

{{CHECKER_DESCRIPTION}}

## 部分分配置

{{SUBTASKS}}

## 假设

{{ASSUMPTIONS}}

## 尚未解决的规格问题

{{UNRESOLVED_ISSUES}}

## 数据复现方式

```bash
python /path/to/oi-problem-generator/scripts/run_pipeline.py \
  . \
  --spec /path/to/problem.json \
  --testlib /path/to/testlib.h
```

编译标准默认读取工作规格中的 `cpp_standard`。生成顺序为：编译 -> `gen.cpp` 生成输入 -> `val.cpp` 校验 -> `std.cpp` 生成答案 -> 可选自定义判题器自检 -> 写入 `data.zip`。

## 已生成数据包

<!-- DATA_PACKAGE_BEGIN -->
尚未生成。运行数据流水线后，本段会自动更新。
<!-- DATA_PACKAGE_END -->
