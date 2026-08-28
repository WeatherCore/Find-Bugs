---
name: find-bugs
version: 1.5.0
description: 给 Python 代码和 Java 项目系统化找 bug、审查代码、排查报错。Use when asked to 找bug/找 bug/审查代码/review code/代码走查/排查问题/debug/分析 traceback 或 stack trace/报错定位/检查并发或安全漏洞。适用于本地项目文件、git 分支变更或粘贴的代码片段与报错文本，输出按严重度分级、带证据的问题清单，不修改代码。
---

# Find Bugs

## Goal
系统性找出代码中的真实缺陷，输出按严重度分级的问题清单（位置 + 证据 + 修复建议）。不编造问题，不修改代码，不报风格问题。

## Workflow
1. **确认输入**：审查对象是本地文件/项目、git 分支变更，还是粘贴的代码片段/报错文本？
   - **默认不打断**：上下文已含可审查对象（粘贴了代码/报错、指定了路径/分支、用户在 Find-Bugs 调用前给了文件）→ 直接进入第 2 步，不向用户复述"请确认输入"。
   - **仅歧义时发问**：上下文同时出现多种输入、或所指对象不明确（如"看看这个项目"但没给路径）→ 才发一次问澄清范围。
2. **分类路由**：按 Decision Tree 判定走 Python / Java / 安全 / 通用逻辑哪条路径。
3. **完整侦察**：读取每个涉及文件的完整内容（绝不只看片段下结论）；git 分支审查需拿到完整 diff 并逐个读变更文件。
4. **逐类排查**：按对应 references 的模式清单逐项核对，每条发现先打标记。
5. **验证**：对每个候选问题做"证据三查"（见 Validation），剔除假阳性。
6. **输出报告**：按 `references/report-format.md` 的格式分级输出，必须含**结论摘要**（发现问题 N 个 + 最严重风险一句话）。

## Decision Tree
- 输入含 **Python traceback / Java stack trace / 报错文本** → 先跑 `python scripts/parse_traceback.py <file>`（或粘贴进 stdin）提取根因链与抛出位置，再回到代码定位
- **Python 代码/项目** → 按 `references/python-bug-patterns.md` 逐类排查
- **Java 项目** → 按 `references/java-bug-patterns.md` 逐类排查
- 涉及认证、输入解析、数据库、网络、反序列化 → 追加 `references/security-checklist.md`
- 审查 **git 分支变更** → 用 `git diff <base>...HEAD`（base 默认链：`git merge-base origin/main HEAD` → 退回 `main`/`master` → 仍无则提示用户指定）获取变更集，再读每个变更文件的完整上下文
- **其他语言（Go/Rust/TS/C++ 等）/纯逻辑片段** → **不走 Python/Java 专属模式**（避免可变默认参数、Arrays.asList 等语言专属条目产生假阳性），按 `references/generic-bug-patterns.md` 逐类核对（空引用、资源泄漏、边界条件、并发共享状态、异常吞没、数值溢出与精度）。报告头部的"审查范围"必须声明"该语言未深度覆盖，仅做了通用逻辑核对"

## Constraints
- **不编造**：没有代码证据的怀疑不算发现；找不到真问题就明说"未发现显著问题"
- **不改代码**：只报告，修复决定权在用户
- **读完整**：未完整读取的文件必须在报告头部的"审查范围"中逐一声明"未完全审查"及原因
- **不重复报**：后续代码已补上处理、已有测试覆盖的场景不算发现
- **跳过风格**：命名、格式、注释、魔法值等纯风格问题一律不报，除非直接导致 bug
- **条数上限**：报告默认最多 10 条，按严重度降序取前 10；超出部分合并为一行"其余发现 N 条（略）"放在清单末尾，不展开
- **分片审查**：审查对象超过 20 个文件或 5000 行时，按模块/入口分片，每片独立走完整流程后汇总；报告须声明分片方式与未覆盖部分
- **待确认归位**：无法验证的怀疑不进正式发现，单独列"待确认"小节（注明位置、怀疑内容、缺什么证据），不计入发现数

## Validation
每个发现必过三查：
1. **位置可定位**：能给出 file:line 或精确代码上下文
2. **未被处理**：检查后续代码没有补上校验/释放/回滚/兜底
3. **未被覆盖**：检查现有测试没有覆盖该场景（有覆盖则降级为 Low 或剔除）

三查任一不过 → 剔除或降级；存疑但无法确认 → 进"待确认"，不进正式发现。
三查成本控制：Critical / High 必须实际核实第 3 查（找到并读相关测试）；Medium / Low 允许显式标注"未核实测试覆盖"（写进该条发现的证据里），但不许静默跳过。

## Output Discipline
- 每次报告必须有：**审查范围**（含未完全审查声明）→ **结论摘要** → **发现清单** → **待确认**（如有）
- 无发现问题时输出："未发现显著问题，已核对 XX 项"，禁止凑数
- 报告里的每个"证据"必须能指回代码（file:line 或精确代码上下文），说不出证据的发现删除

## Resources
- `scripts/parse_traceback.py`：解析 Python traceback / Java stack trace 为结构化根因信息（异常链、抛出位置），遇到报错文本先跑；支持裸异常（无冒号）、多层 Caused by 链、Python 3.11+ ExceptionGroup（扁平列出顶层组与全部子异常含嵌套组，子异常各带抛出位置）、Java `Suppressed:` 抑制异常块（独立成链节点不抢根因）、Java `... N more` 共享帧从外层异常回填（帧列表完整）、pytest/IPython 非标准缩进的 File 行、无 Error/Exception 后缀的自定义异常名（Python 列 0 兜底 / Java 线程前缀宽松匹配）、SyntaxError 无 `, in` 的 File 帧、同一粘贴混合普通 traceback 与异常组时两段都解析；`--json` 参数输出结构化 JSON（blocks/chain/root），供 agent 与测试做字段级消费
- `references/python-bug-patterns.md`：Python 高频 bug 模式清单 6 类（可变性/控制流/并发含 asyncio 陷阱/资源/数值/安全）
- `references/java-bug-patterns.md`：Java 高频 bug 模式清单 8 类（空值/集合/并发/资源含 try-with-resources 关闭顺序/数值时间/异常处理/Spring 框架/安全）
- `references/security-checklist.md`：安全检查项 7 类（注入/认证与会话含 CSRF/请求伪造与重放含 SSRF/反序列化与动态执行/数据泄露/可用性 DoS/业务逻辑安全）
- `references/generic-bug-patterns.md`：语言无关通用 bug 模式清单 6 类（空引用/资源泄漏/边界条件/并发共享状态/异常吞没/数值溢出与精度），Go/Rust/TS 等其他语言与纯逻辑片段的审查依据
- `references/report-format.md`：输出格式与严重度分级标准（含「无发现」最小化模板）
- `tests/run_tests.py`：解析器回归测试（54 用例，含正样本、误判防回归负样本与文档一致性检查），改脚本或改版本号后必须跑通
- `tests/selftest.sh`：一键自检入口，调用 run_tests.py 并提取 `Ran N tests ... OK` 汇总行；探活选择解释器（Windows Store 的 python3 stub 会被跳过），测试只跑一遍，兼容 Windows Git Bash / macOS / Linux
