# 信息学竞赛题目改编

[SUNCHAOYI Skills](https://github.com/SUNCHAOYI923/SUNCHAOYI-Skills/tree/note-review#readme) / `oi-problem-generator`

给出一道原题、一个算法思路或一份标程，`oi-problem-generator` 会围绕算法核心设计变式，生成可评测的中文题包。已有题包也可以只补强数据、校验器、特殊判题或部分分。

## 在 Codex 中使用

先发送安装请求。

```text
$skill-installer 从 SUNCHAOYI923/SUNCHAOYI-Skills 的 oi-problem-generator 分支安装同名技能。
```

完整生成和评测需要 Python 3.10+、`g++` 和 Testlib。将 `testlib.h` 放在题包外，并在请求中给出路径。评测会在本机编译和运行 C++ 程序，请只使用可信源码。

### 改编一道新题

```text
$oi-problem-generator 把「原题.md」改编成一道 OI 题。
保留折半枚举的核心，为小规模暴力设计部分分。
生成完整题包，用独立暴力对拍，并验证数据能否卡掉 32 位溢出错解。
Testlib 在 tools/testlib.h。
```

### 补强已有题包

```text
$oi-problem-generator 检查「区间求和」题包能否卡掉 wrong.cpp。
如果错解通过全部测试点，找一个最小反例加入生成器，再重新造数据并验包。
保留原题面和标程，列出新增测试点及实测结果。
```

## 题包里有什么

| 文件 | 内容 |
| --- | --- |
| `problem.md` | 题面、输入输出格式、样例和公开限制 |
| `std.cpp` | 用于生成答案的标准程序 |
| `gen.cpp`、`val.cpp` | 数据生成器和输入校验器 |
| `data.zip` | 正式测试输入与答案 |
| `info.md` | 改编说明、正确性证明、复杂度、数据设计和文件哈希 |

特殊判题另附 `checker.cpp`，大样例按需提供 ZIP。工作规格、暴力程序、错解和评测报告单独保存在 `.problem-package-work/<slug>/`。

## 用测试点识别整数溢出

在「字符串染色」中，每个位置染成红色或蓝色，要求从左到右读出的红串等于从右到左读出的蓝串。

当 36 个字符全部相同时，只要两种颜色各占 18 个位置，方案就合法。因此答案为 $\binom{36}{18}=9{,}075{,}135{,}300$，超出了 32 位有符号整数的范围。

把答案转成 32 位整数再输出的错解通过了前三个测试点，在 `50-max-adversarial` 上首次答错。评测报告 `strength.json` 会在每份错解的 `killed_by` 字段中列出卡掉它的测试点。
