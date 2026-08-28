# Changelog

本文件记录 Find-Bugs 技能的关键演进。版本号遵循语义化版本（解析器/知识库的破坏性或重要新增升 minor，补丁修订升 patch）。

## [v1.5.0] — 2026-08-28

### 修复
- **Java `... N more` 共享帧回填语义修正**：原实现取链上紧邻上一节点（`chain[-2]`），但 Java `printStackTrace` 的语义是回填"所属外层异常"的帧——suppressed 附着主异常、Caused by 挂链上父异常。存在 Suppressed 块时（双 Suppressed、或 Suppressed 之后跟 Caused by），回填帧会取错来源。改为向前找最近一个非 suppressed 节点；孤立 `Caused by` 片段（粘贴里无外层）不再误回填。
- **v1.3.0 登记的已知边界修复**：`Traceback (most recent call last):` 头后跟普通文本段落时，列 0 兜底曾把正文行误当异常行并标 `<- 根因`。兜底规则收紧为"行含冒号且冒号前为标识符形态"（保留无后缀自定义异常名 `PaymentTimeout: msg` 的兼容），纯文本段落不再进异常块。

### 新增
- **文档一致性回归测试（4 项）**：版本号四方对齐（SKILL.md / CHANGELOG / openai.yaml / README 徽章）、用例数等于实际测试数（README 徽章 / SKILL.md / README 目录注释 / openai.yaml）、README 相对链接全部可达、安全清单实际小节数与 SKILL.md/README 表述同步。根治本仓库曾出现的"openai.yaml 停在 1.3.0、安全类目 5/6/7 三处打架、README 相对链接全断"类版本漂移。
- **`--json` root 字段统一**：`python_group` 格式补齐 `root`（= 顶层组 top + top_frames），三种格式的 JSON 消费方不再需要按 format 分支取根因。
- **知识库扩充 6 条高频模式**：Python 新增类级可变属性共享（`class Foo: items = []`）、事件循环内同步阻塞调用（`async def` 里跑 `requests.get` / `time.sleep`）；Java 新增 ThreadLocal 线程池不清理、volatile 忙等标志可见性、CompletableFuture 吞异常、`BigDecimal.divide` 无舍入模式抛 `ArithmeticException`。
- **GitHub Actions CI**（`.github/workflows/selftest.yml`）：ubuntu / windows / macOS 三矩阵跑 `tests/selftest.sh`，守住 Windows Git Bash 兼容与回归全绿。
- SKILL.md Validation 补三查成本控制指引：Critical / High 必须实际核实测试覆盖；Medium / Low 允许显式标注"未核实测试覆盖"，不许静默跳过。
- 技能目录 `Find-Bugs-v1.0` 更名 `find-bugs`（目录名去版本号、与技能 `name` 一致）；修复 README 全部相对链接（原 `./scripts/...`、`./tests/...`、`./SKILL.md` 均因缺目录前缀 404）、移除指向不存在文件的 ZHIDAO.md 链接。
- 测试 44 → 54：新增双 Suppressed / Suppressed 后 Caused by 的回填断言、孤立片段不回填、普通链回填行为不变、纯文本兜底收紧正反向、group JSON root、文档一致性 4 项。

## [v1.4.0] — 2026-08-26

### 新增
- **`--json` 结构化输出**：`python parse_traceback.py --json <file>` 输出 blocks / chain / root / root_index 结构，agent 与测试可做字段级消费；解析器内部重构为 struct + render 两层（`_py_struct` / `_java_struct` / `_eg_struct`），文本输出格式不变。
- **Java `... N more` 共享帧回填**：`Caused by` 节点的省略帧从外层异常末尾回填并标 `[共享帧]`，帧列表从此完整。
- **SyntaxError 列号**：解析 `^` 与 3.11+ `~~^~~` 指示行，顶层帧带 `col`，渲染为 `file:line:col`。
- **`references/generic-bug-patterns.md`**：语言无关通用模式独立成清单（空引用/资源泄漏/边界条件/并发共享状态/异常吞没/数值溢出与精度），SKILL.md Decision Tree 的"其他语言"分支改为引用该文件。
- 测试 34 → 44：新增共享帧回填（结构 + 渲染）、JSON 输出（三种格式 + CLI `--json`）、SyntaxError 列号（`^` 与 `~~^~~` 两种样式）、组类型判定收紧（含 Group 的普通异常名不标嵌套组）。

### 变更
- **`_is_group_type` 收紧**：只认 `ExceptionGroup` / `BaseExceptionGroup` 后缀；类名恰好含 "Group" 的普通异常（如 `MyGroupError`）不再误标 `[嵌套组]`。
- **selftest.sh 修复 Windows 必挂 bug**：原 `python3` 优先会命中 Microsoft Store 的别名 stub（exit 49）。改为对 python3/python/py 逐个探活（`-c "import sys"`）取第一个真正可跑的；同时测试只跑一遍（原来跑三遍），汇总行从同一次输出提取。

## [v1.3.0] — 2026-08-26

### 新增
- **`tests/selftest.sh`**：统一自检入口，调用 `run_tests.py` 并提取 `Ran N tests ... OK` 汇总行作为可视信号；兼容 Windows Git Bash / macOS / Linux（自动用 cygpath 转换路径）。
- **CHANGELOG.md**：本文件，补齐版本演进记录。
- Python 并发模式新增 3 条 asyncio 高频陷阱：`gather(return_exceptions=True)` 静默吞异常、`wait_for` 超时取消的 `CancelledError` 边界、`TaskGroup`（3.11+）取消与异常组交织。
- Java 资源类新增 `try-with-resources` 关闭顺序与依赖陷阱（声明逆序关闭、依赖资源提前关闭报错、关闭异常进 suppressed）。
- 安全核查清单新增「请求伪造与重放」小节：SSRF（webhook/URL 抓取白名单 + 内网拦截 + 重定向二次校验）、重放攻击（nonce+timestamp+签名）、开放重定向、HTTP 请求拆分；认证与会话补 CSRF（SameSite + token）与会话固定。
- 报告格式新增「无发现」最小化模板，禁止为凑数把"待确认"或风格建议升格为发现。
- 测试新增 3 个误判防回归负样本（普通文本含 `Caused by:` / `at com.foo(...)` / 纯段落 → detect 必须返回 None）。

### 变更
- SKILL.md Workflow 第 1 步「确认输入」语义收紧：默认不打断，仅在歧义时发问。
- Decision Tree 非 Python/Java 兜底显式分流：禁止走 Py/Java 专属模式（避免可变默认参数、Arrays.asList 等产生假阳性），仅用通用语言无关模式 + 报告头部声明"该语言未深度覆盖"。
- git 分支审查补 base 默认链：`git merge-base origin/main HEAD` → 退回 `main`/`master` → 仍无则提示用户指定。

### 已知边界（不在本版修复范围，登记待后续）
- 纯文本段落若恰好以 `Traceback (most recent call last):` 开头但无实际 File 帧，detect 会返回 `python`，parse 的列 0 兜底逻辑可能把后续普通文本行误当异常行输出（不报"没有解析出异常块"）。现有 `test_plain_text_no_blocks` 覆盖的是尾部空场景；该边界需后续收紧 PY_EXC 后缀白名单或要求异常行必须含冒号。

## [v1.2.1] — 2026-08-22

### 新增
- 自定义异常名（无 Error/Exception 后缀）：Python 列 0 兜底 + Java `Exception in thread` 前缀宽松匹配。
- SyntaxError 顶层 File 行无 `, in <func>` 的帧解析。
- ExceptionGroup 子异常抛出位置解析（子异常自己 traceback 的 File 帧）。
- 普通 traceback 与 ExceptionGroup 混合粘贴双段解析。
- 测试 25 → 31 用例。

### 变更
- README 升级 v1.2.1，徽章与 Roadmap 同步。

## [v1.2.0] — 2026-08-19

### 新增
- Python 3.11+ ExceptionGroup traceback 解析（扁平化输出顶层组 + 全部子异常含嵌套组）。
- Java try-with-resources 的 `Suppressed:` 抑制异常块独立成链节点，根因仍归最后一个 Caused by。
- pytest/IPython 非标准缩进（4 空格/tab）File 行容错。
- StopIteration/StopAsyncIteration 无后缀异常识别（PY_EXC 新增 `Iteration` 后缀）。
- 测试用例扩充至 25。

### 变更
- 知识库修正：`except Exception` 表述——它捕获不到 KeyboardInterrupt/SystemExit，能吞两者的是裸 `except:`。
- README 七类数字勘误，功能全景/Roadmap/亮点表补新能力。

## [v1.0] — 2026-08-19

### 初始版本
- Python 6 类高频 bug 模式（可变性 / 控制流 / 并发 / 资源 / 数值 / 安全）。
- Java 8 类高频 bug 模式（空值 / 集合 / 并发 / 资源 / 数值时间 / 异常处理 / Spring / 安全）。
- 安全核查清单 5 类（注入 / 认证 / 反序列化 / 泄露 / DoS）。
- `parse_traceback.py` 双格式根因解析器：Python traceback + Java stack trace，业务帧优先（跳过 reflect/jdk.internal）。
- 证据三查验证流水线（位置可定位 / 未被处理 / 未被测试覆盖）。
- 零依赖回归测试套件。
