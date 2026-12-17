#include "testlib.h"
#include <bits/stdc++.h>
using namespace std;

int main(int argc, char* argv[]) {
    registerTestlibCmd(argc, argv);

    const double expected = ans.readDouble();
    if (!isfinite(expected) || !ans.seekEof())
        quitf(_fail, "标准答案应为单个有限数");

    const double actual = ouf.readDouble();
    if (!ouf.seekEof())
        quitf(_wa, "输出含有多余内容");

    constexpr double ABS_EPS = 1e-9; // 与 problem.md 和工作规格保持一致。
    constexpr double REL_EPS = 1e-9;

    if (!isfinite(actual))
        quitf(_wa, "答案不是有限数");

    const double diff = fabs(actual - expected);
    const double scale = max(1.0, fabs(expected));
    if (diff > ABS_EPS && diff > REL_EPS * scale)
        quitf(_wa, "期望 %.17g，得到 %.17g", expected, actual);

    quitf(_ok, "通过：%.17g", actual);
}
