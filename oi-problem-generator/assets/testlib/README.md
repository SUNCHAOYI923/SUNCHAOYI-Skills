# Testlib 依赖

本技能不内置 `testlib.h`。将 [官方头文件](https://github.com/MikeMirzayanov/testlib/blob/master/testlib.h) 存在题包外的共享工具目录，用 `--testlib` 传入文件或所在目录。生成器、校验器、checker 和错解评测使用同一版本。

运行技能回归测试时，将 `TESTLIB_H` 设为该头文件的绝对路径，在技能目录运行 `python -B -m unittest discover -s tests -v`。未设置该变量或找不到 `g++` 时会跳过实编测试。
