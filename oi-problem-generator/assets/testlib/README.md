# testlib 依赖

本技能不内置第三方 `testlib.h`。请在共享工具目录保存官方版本，并把路径传给数据流水线：

```bash
python scripts/run_pipeline.py \
  <problem-dir> \
  --spec /path/to/problem.json \
  --testlib /path/to/testlib.h
```

编译 `gen.cpp`、`val.cpp` 和可选 `checker.cpp` 时使用同一个 `testlib.h` 版本。不要把 `testlib.h` 复制进最终题目目录。
