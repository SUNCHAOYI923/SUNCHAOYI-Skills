#include "testlib.h"
#include <bits/stdc++.h>
using namespace std;

// 将每个分支替换为题目专用的数据生成逻辑。
// 每次调用必须恰好输出一个完整合法输入。

int main(int argc, char* argv[]) {
    registerGen(argc, argv, 1);

    const string mode = opt<string>("mode");
    (void)opt<long long>("seed"); // registerGen 已将命令行参数用于随机种子；显式消费命名选项。

    if (mode == "min") {
        // 待实现：最小合法数据。
    } else if (mode == "tiny") {
        // 待实现：可暴力校验的极小数据。
    } else if (mode == "random") {
        // 待实现：受控随机分布数据。
    } else if (mode == "adversarial") {
        // 待实现：满规模结构化或对抗数据。
    } else {
        quitf(_fail, "未知生成模式：%s", mode.c_str());
    }

    return 0;
}
