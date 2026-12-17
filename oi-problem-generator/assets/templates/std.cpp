#include <bits/stdc++.h>
using namespace std;
using i64 = long long;

inline int read()
{
    int x = 0, sign = 1, ch = getchar();
    while (ch != EOF && (ch < '0' || ch > '9'))
    {
        if (ch == '-') sign = -1;
        ch = getchar();
    }
    while (ch >= '0' && ch <= '9')
    {
        x = x * 10 + ch - '0';
        ch = getchar();
    }
    return x * sign;
}

void solve()
{
    // 待实现：严格按照 problem.md 描述读取输入。
    // 待实现：实现已验证的标准解法。
}

int main()
{
    int t = 1;
    while (t--) solve();
    return 0;
}
