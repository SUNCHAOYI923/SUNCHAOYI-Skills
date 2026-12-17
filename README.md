# SUNCHAOYI Skills

个人使用的 Codex 技能集。每个技能在同名分支中独立维护，可以单独安装。

| 分支 | 用途 |
| --- | --- |
| `note-review`（当前） | 检查课程或科研笔记，在离线面板中逐条复核修改建议 |
| [`oi-problem-generator`](https://github.com/SUNCHAOYI923/SUNCHAOYI-Skills/tree/oi-problem-generator#readme) | 改编单道算法题，生成可评测题包，用错解检验数据强度 |

## 笔记审查

`note-review` 会对照上下文检查定义、证明、符号和引用。每条建议都列出原文位置、修改理由和建议写法。**默认保留源文件**，你可以先在面板中复核，再导出修订版。

![数学分析笔记审查面板，展示区间端点和极值定理的修改建议](docs/note-review.png)

图中的「连连续」是明确的笔误，会自动修正。把开区间改成闭区间则会改变命题的含义，面板会给出反例，留给你判断。想亲自试用，打开本地的 `note-review/assets/dashboard.html`，点击「查看示例」即可。

### 在 Codex 中使用

生成面板需要 Node.js。面板是一个内嵌 KaTeX 的 HTML 文件，可以离线打开。

在 Codex 中发送安装请求。

```text
$skill-installer 从 SUNCHAOYI923/SUNCHAOYI-Skills 的 note-review 分支安装同名技能。
```

在笔记所在的工作区指定审查范围和重点。

```text
$note-review 审查「数学分析.md」中连续函数这一节。
重点检查定理的适用条件和证明中省略的步骤，保留我的记号。
生成离线审查面板，不改原文件。
```

只想核对一个结论时，可以直接粘贴原文并说明「只给文字反馈」。

### 复核与导出

- **逐条复核** 用 `J` / `K` 切换建议，`A` 采纳，`R` 保留原文，`Ctrl + Z` 撤销。
- **导出决定** 保存审查进度。换设备后，导入这份 JSON 即可继续。
- **导出笔记** 只应用自动修正和已采纳项。单份笔记保留原扩展名，多份笔记汇总为 JSON。

面板和决定 JSON 都包含笔记全文，分享前请检查内容。
