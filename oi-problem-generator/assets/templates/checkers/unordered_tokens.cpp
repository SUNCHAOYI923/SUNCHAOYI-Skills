#include "testlib.h"
#include <bits/stdc++.h>
using namespace std;

static vector<string> readAllTokens(InStream& stream) {
    vector<string> tokens;
    while (!stream.seekEof()) tokens.push_back(stream.readToken());
    sort(tokens.begin(), tokens.end());
    return tokens;
}

int main(int argc, char* argv[]) {
    registerTestlibCmd(argc, argv);

    vector<string> expected = readAllTokens(ans);
    vector<string> actual = readAllTokens(ouf);

    if (actual != expected)
        quitf(_wa, "token 多重集不同：期望 %d 个，得到 %d 个",
              (int)expected.size(), (int)actual.size());

    quitf(_ok, "%d 个 token 的多重集匹配", (int)actual.size());
}
