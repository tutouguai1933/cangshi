# 书签导入验证记录（2026-03-29）

## 目标

验证 Windows Phase 1 MVP 的真实书签导入链路是否可用，并记录 Chrome 与 Edge 默认书签文件的差异。

## 测试环境

- 项目目录：`D:\ProjectFile\codex_projects\cangshi`
- Python 环境：`conda` 环境 `cangshi`
- API：`FastAPI + SQLite + SQLite FTS5`

## 测试文件

### Chrome

- 路径：`C:\Users\19332\AppData\Local\Google\Chrome\User Data\Default\Bookmarks`
- 结果：`items_created = 0`

观察：

- 文件结构是合法的 Chrome Bookmarks JSON
- 但 `bookmark_bar`、`other`、`synced` 的 `children` 都为空
- 这意味着当前这个默认 Chrome 配置里本身没有可导入书签

### Edge

- 路径：`C:\Users\19332\AppData\Local\Microsoft\Edge\User Data\Default\Bookmarks`
- 结果：`items_created = 526`

观察：

- 同样可被当前 `chrome_bookmarks` 导入器读取
- 数据量充足，适合作为 Phase 1 的真实验证样本
- 导入后页面、任务记录、搜索接口都能继续工作

## 结论

1. 当前导入器链路本身可用。
2. Chrome 默认文件导入为 0，不是代码故障，而是该文件内容为空。
3. Edge 默认文件更适合作为后续 Windows Phase 1 的真实测试样本。
4. 后续若要验证中文搜索，建议优先围绕 Edge 导入内容准备专门的搜索样例。
