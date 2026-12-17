# 评测工具

本文件合并输入校验器、自定义判题器和 Testlib 使用规则。

## `val.cpp`

- 只负责输入合法性，不检查输出。
- 使用 `testlib.h` 和 `registerValidation(argc, argv)`。
- 读取变量名尽量与题面一致。
- 每个整数有上下界；字符串检查长度和字符集；实数检查精度或格式。
- 图、树、排列、互异、连通、无重边、无自环等题意条件必须显式检查。
- 多组数据检查总量限制。
- 精确格式时显式读取空格和换行，最后调用 `inf.readEof()`。
- 不对输入做先验假设；后续会作为下标、长度或端点的值，必须先限定范围再使用。
- 报错应指向真实问题，例如端点越界优先于泛泛地说不是树。

## `checker.cpp`

- 能用标准比较器时不要生成 `checker.cpp`。
- 只检查输出合法性和接受规则，不校验输入文件。
- 使用 `testlib.h` 和 `registerTestlibCmd(argc, argv)`。
- 选手输出和标准输出使用同一套读取逻辑，优先写成 `readAns(InStream& stream)`。
- 读选手输出时必须限制范围；非法长度、下标、数值范围应判 WA，而不是让 checker RE。
- 除非题面要求按行输出，否则不要检查无关空白，优先用 `readToken()`。允许末尾空白时用 `seekEof()` 判断是否还有多余 token。此时直接调用 `readEof()` 会拒绝正常的行尾换行。
- 同时验证选手输出和标准输出；若选手输出比标准输出更优，返回 `_fail` 暴露数据或标程问题。
- `readAns` 内使用 `stream.ensuref()`，不要调用全局 `ensure/ensuref()`。
- 提示信息可能被选手看到，不要泄露解法、构造或隐藏数据特征。

## 常见 checker 模式

- 浮点输出：使用 `assets/templates/checkers/float.cpp`。
- token 顺序无关：使用 `assets/templates/checkers/unordered_tokens.cpp`。
- 构造题输出：使用 `assets/templates/checkers/constructive.cpp`。

自检至少覆盖：标准输出被接受、允许的空白变体被接受、格式错误被拒绝、越界下标被拒绝、重复元素被拒绝、违反不变量的构造被拒绝。

按题目输出结构选择适用检查。自动脚本按 Testlib 默认退出码区分接受、拒绝和评测故障；若编译时自定义退出码，需相应调整脚本映射。`_fail`、崩溃和超时不可算作成功拒绝选手答案。命名参数及退出码依据 [Testlib 官方源码](https://github.com/MikeMirzayanov/testlib/blob/master/testlib.h)。

## 交互题

本技能默认不处理交互题。若用户明确要求交互题，只生成设计草案和风险说明，除非评测平台、调用方式、checker 配合和本地交互测试流程都明确。
