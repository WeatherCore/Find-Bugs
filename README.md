<div align="center">

# 🐛 Find Bugs

**给 Python 代码与 Java 项目系统化找 bug、审查代码、排查报错的 Agent 技能**

*Evidence-first Code Review · Traceback to Root Cause · Zero Code Changes*

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Zero Deps](https://img.shields.io/badge/依赖-仅标准库-2E8B57?style=flat-square)](./find-bugs/scripts/parse_traceback.py)
[![Tests](https://img.shields.io/badge/tests-54%20passed-2E8B57?style=flat-square)](./find-bugs/tests/run_tests.py)
[![Version](https://img.shields.io/badge/版本-v1.5.0-4B0082?style=flat-square)](./find-bugs/SKILL.md)
[![Skill](https://img.shields.io/badge/类型-Agent%20Skill-4B0082?style=flat-square)](./find-bugs/SKILL.md)

[快速开始](#-快速开始) · [架构总览](#-架构总览) · [核心技术亮点](#-核心技术亮点) · [项目结构](#-项目结构)

</div>

---

> ### 🎯 它不替你改代码，只告诉你 bug 在哪、为什么是 bug
>
> Find Bugs 是一个给 **Python 代码** 和 **Java 项目** 做系统化缺陷审查的 Agent 技能（Skill）。
> 输入本地项目、git 分支变更，或一段粘贴的代码与报错文本，输出**按严重度分级、带证据**的问题清单——
> 不编造问题、不修改代码、不报风格问题。**找不到真问题，它就明说"未发现显著问题"。**

---

## ✨ 三大设计支柱

|                                                                      🕵️ 证据三查（防假阳性）                                                                      |                                                                                       🔍 双格式根因解析                                                                                        |                                                                  🚫 零侵入承诺                                                                  |
| :--------------------------------------------------------------------------------------------------------------------------------------------------------------: | :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------: | :--------------------------------------------------------------------------------------------------------------------------------------------: |
| 每个候选发现必过三查：**位置可定位**（file:line 可指认）、**未被后续处理**（无补上校验/释放/回滚）、**未被测试覆盖**（有覆盖则降级或剔除）。宁可少报，不可编造。 | `parse_traceback.py` 自动识别 **Python traceback** 与 **Java stack trace**，从报错文本直达异常链根因与抛出位置；Java 侧自动跳过 `reflect` / `jdk.internal` 反射内部帧，锁定第一个业务代码帧。 | 只报告、不改代码，修复决定权在用户；命名、格式、注释等**纯风格问题一律不报**，除非直接导致 bug。遇到读不懂的逻辑会如实标注"待确认"，绝不臆测。 |

## 🚀 功能全景

- 🐍 **Python 模式清单** — 可变性 / 控制流 / 并发（含 asyncio 陷阱）/ 资源 / 数值 / 安全 6 类高频 bug 模式，每条均含"症状 → 根因 → 示例 → 验证 → 修复"五段式
- ☕ **Java 模式清单** — 空值 / 集合 / 并发 / 资源（含 try-with-resources 关闭顺序）/ 数值时间 / 异常处理 / Spring 框架 / 安全 8 类，覆盖 `userMap.get(id).getName()` 这类经典翻车点
- 🔍 **报错根因解析** — 粘贴报错文本先跑 `parse_traceback.py`，输出异常链（外层 → 根因）、抛出位置与完整帧列表，直接跳到 buggy file:line
- 🧩 **ExceptionGroup 解析** — Python 3.11+ 异常组 traceback 自动识别（`+ Exception Group` 头 / `| ` 帧前缀），扁平列出顶层组与全部子异常含嵌套组
- 🛡️ **Java 抑制异常** — try-with-resources 的 `Suppressed:` 块独立成链节点并标记，根因仍归最后一个 Caused by 而非抑制异常
- 🔒 **安全核查清单** — 注入（SQL / 命令 / 路径穿越 / XXE）、认证与会话（IDOR / 慢哈希 / CSRF / 会话固定）、请求伪造与重放（SSRF / 重放 / 开放重定向 / HTTP 拆分）、反序列化与动态执行、数据泄露脱敏、DoS 可用性、业务逻辑安全（金额竞态 / 状态机非法跳转），逐项确认"已检查且干净"或"发现问题"，不允许跳过
- 📋 **分级报告** — Critical / High / Medium / Low 按严重度降序输出，每条含"问题 + 证据 + 修复 + 参考"，可追溯到具体模式条目；无发现时用最小化模板明说"已核对 XX 项，未发现显著问题"
- 🔄 **git 分支变更审查** — `git merge-base` 求基线（默认链 origin/main → main/master → 提示用户），拿完整 diff，逐个读变更文件的完整上下文再下结论
- 🧪 **selftest.sh 自检** — 一键验证技能加载后解析器与回归测试全绿，输出 `Ran N tests ... OK` 汇总行；探活选择解释器（自动跳过 Windows Store 的 python3 stub），兼容 Windows Git Bash / macOS / Linux
- 🌐 **语言无关通用模式** — Go / Rust / TS / C++ 等其他语言与纯逻辑片段不走 Py/Java 专属模式，按通用清单（空引用/资源泄漏/边界条件/并发共享状态/异常吞没/数值溢出与精度）兜底，报告显式声明"该语言未深度覆盖"
- 📦 **`--json` 结构化输出** — 解析器支持 JSON 输出（blocks / chain / root / root_index），agent 与测试可做字段级消费而非字符串匹配

## 🏗️ 架构总览

```mermaid
flowchart TB
    IN["📥 输入<br/>本地项目 / git 分支变更<br/>粘贴代码片段 / 报错文本"] --> CTRL

    subgraph CTRL ["🎛️ 控制层 · SKILL.md"]
        ROUTE["🧭 决策路由<br/>按输入类型判定<br/>Python / Java / 安全 / 通用逻辑"]
    end

    CTRL -->|"遇到报错文本先跑"| PARSE
    subgraph PARSE ["🔍 解析层 · scripts/"]
        P1["parse_traceback.py<br/>Python traceback /<br/>Java stack trace 根因解析"]
    end
    PARSE --> KB

    CTRL --> KB
    subgraph KB ["📚 知识层 · references/"]
        PY["🐍 python-bug-patterns.md<br/>Python 6 类高频模式"]
        JV["☕ java-bug-patterns.md<br/>Java 8 类高频模式"]
        SEC["🔒 security-checklist.md<br/>7 类安全核查项"]
        GEN["🌐 generic-bug-patterns.md<br/>语言无关通用模式 6 类"]
        FMT["📋 report-format.md<br/>分级标准与报告格式"]
    end

    KB --> VER["✅ 证据三查<br/>位置可定位 · 未被处理 · 未被测试覆盖"]
    VER --> OUT["📄 分级问题报告<br/>Critical / High / Medium / Low<br/>问题 + 证据 + 修复建议"]
```

## 💡 核心技术亮点

| 亮点               | 机制                                                                                                          | 落点                                                         |
| ------------------ | ------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------ |
| **双格式自动检测** | 正则识别 `Traceback (most recent call last):` 与 `Exception in thread / Caused by:`，一次判断路由到对应解析器 | `scripts/parse_traceback.py` 的 `detect()`                   |
| **异常链根因归位** | 多个 traceback 块按出现顺序输出"外层 → 根因"，末块自动打 `<- 根因` 标记并单独汇总 `>> 根因` 行                | `parse_python()` / `parse_java()`                            |
| **业务帧优先定位** | Java 帧列表跳过 `reflect` / `jdk.internal` / `Native Method`，返回第一个业务代码帧而非 JVM 内部帧             | `_java_site()`                                               |
| **证据三查验证**   | 位置可定位 / 未被后续处理 / 未被测试覆盖，三重过滤假阳性后才计入报告                                          | `SKILL.md` Validation 章节                                   |
| **双语言模式清单**   | 每条模式按"症状 → 根因 → 示例 → 验证 → 修复"五段式组织，可直接对照代码逐项核对                                | `references/python-bug-patterns.md` / `java-bug-patterns.md` |
| **asyncio 陷阱覆盖** | `gather(return_exceptions=True)` 静默吞异常 / `wait_for` 超时取消的 CancelledError 边界 / `TaskGroup`(3.11+) 取消与异常组交织 | `references/python-bug-patterns.md` 并发类                   |
| **try-with-resources 关闭顺序** | 声明逆序关闭 + 资源依赖（ResultSet→Statement→Connection）+ 关闭异常进 suppressed 的边界核对                    | `references/java-bug-patterns.md` 资源类                     |
| **安全项不可跳过** | 安全检查清单 7 类逐项确认"已检查且干净"或"发现问题"，新增 CSRF / SSRF / 重放 / 开放重定向，杜绝漏项          | `references/security-checklist.md`                           |
| **无发现最小模板** | 无问题时用最小化模板明说"已核对 XX 项，未发现显著问题"，禁止凑数把"待确认"或风格建议升格为发现              | `references/report-format.md`                                |
| **误判防回归负样本** | 54 用例含正样本 + 负样本（普通文本含 `Caused by:` / `at com.foo(...)` / 纯段落 → detect 必须返回 None；Traceback 头 + 正文段落 → 不误解析出根因）+ 文档一致性检查 | `tests/run_tests.py` |
| **selftest.sh 自检** | 一键调用回归测试并提取 `Ran N tests ... OK` 汇总行，兼容 Windows Git Bash / macOS / Linux                    | `tests/selftest.sh`                                          |

## 🛠️ 技术栈

| 类别     | 内容                                                                |
| -------- | ------------------------------------------------------------------- |
| 语言     | Python 3.10+（解析脚本，仅标准库 `re` / `sys`）、Markdown（知识库） |
| 运行环境 | WorkBuddy 等 Agent 技能运行时（`~/.workbuddy/skills/`）             |
| 外部依赖 | 零第三方依赖，开箱即用                                              |
| 覆盖语言 | Python · Java（模式清单与解析器）                                   |

## 📁 项目结构

```
find-bugs/
├── SKILL.md                      # 🎛️ 控制层：输入确认 → 决策路由 → 三查验证 → 分级输出
├── CHANGELOG.md                  # 📝 版本演进记录（v1.0 → v1.5.0）
├── references/                   # 📚 知识库（bug 模式清单）
│   ├── python-bug-patterns.md    # 🐍 Python 6 类高频 bug 模式（含 asyncio 陷阱）
│   ├── java-bug-patterns.md      # ☕ Java 8 类高频 bug 模式（含 try-with-resources 关闭顺序）
│   ├── security-checklist.md     # 🔒 7 类安全核查项（含 CSRF / SSRF / 重放 / 业务逻辑安全）
│   ├── generic-bug-patterns.md  # 🌐 语言无关通用模式（Go/Rust/TS 等其他语言兜底）
│   └── report-format.md          # 📋 报告格式与严重度分级标准（含无发现模板）
├── scripts/
│   └── parse_traceback.py        # 🔍 traceback / stack trace 根因解析器
├── agents/
│   └── openai.yaml               # 🤖 Agent 接口定义（display_name / 触发说明 / tools 声明）
└── tests/
    ├── sample_python_traceback.txt  # 🧪 Python 报错样本
    ├── sample_java_stacktrace.txt   # 🧪 Java 报错样本
    ├── run_tests.py                 # 🧪 回归测试套件（54 用例，零依赖，含负样本与文档一致性检查）
    └── selftest.sh                  # 🧪 一键自检入口（输出 Ran N tests ... OK）
```

## 🚀 快速开始

### 0️⃣ 环境要求

| 组件         | 版本         | 说明                                 |
| ------------ | ------------ | ------------------------------------ |
| Python       | 3.10+        | 解析脚本仅用标准库，无需安装任何依赖 |
| Agent 运行时 | WorkBuddy 等 | 提供技能加载与对话触发               |

### 1️⃣ 安装技能

将 `find-bugs` 目录放入技能目录（以 WorkBuddy 为例）：

```bash
# 用户级技能（跨项目可用）—— bash / macOS / Linux
cp -r find-bugs ~/.workbuddy/skills/find-bugs

# 项目级技能（仅当前项目）
cp -r find-bugs <项目>/.workbuddy/skills/find-bugs
```

Windows PowerShell：

```powershell
# 用户级技能
Copy-Item -Recurse .\find-bugs $HOME\.workbuddy\skills\find-bugs

# 项目级技能
Copy-Item -Recurse .\find-bugs <项目>\.workbuddy\skills\find-bugs
```

> 目标目录名用 `find-bugs` 与 SKILL.md 的 `name` 保持一致，WorkBuddy 才能按名字触发。

### 2️⃣ 触发审查

在对话中直接描述即可，例如：

```
帮我审查一下这个 Python 项目的并发问题
看看这段 Java 代码有没有 NPE 风险
这个 traceback 的根因是什么？
```

### 3️⃣ 解析报错文本（CLI 独立使用）

解析脚本可脱离技能单独运行（以下命令均在仓库根执行）：

```bash
# 方式一：文件输入
python find-bugs/scripts/parse_traceback.py error.txt

# 方式二：管道输入
cat error.txt | python find-bugs/scripts/parse_traceback.py

# 方式三：结构化 JSON 输出（agent / 程序消费）
python find-bugs/scripts/parse_traceback.py --json error.txt
```

> 输出：异常链（外层 → 根因）、每个异常的抛出位置、完整帧列表；无法识别格式时退出码为 2，解析成功为 0。

### 4️⃣ 用测试样本体验

```bash
python find-bugs/scripts/parse_traceback.py find-bugs/tests/sample_python_traceback.txt
python find-bugs/scripts/parse_traceback.py find-bugs/tests/sample_java_stacktrace.txt
```

### 5️⃣ 运行回归测试

```bash
# 方式一：selftest.sh 一键自检（推荐，输出 Ran N tests ... OK 汇总行）
bash find-bugs/tests/selftest.sh

# 方式二：直接跑 unittest
python find-bugs/tests/run_tests.py
```

54 个用例覆盖：双格式官方样本、裸异常（KeyboardInterrupt / SystemExit 无冒号）、单行异常、Java 多层 Caused by 链、反射帧跳过、日志文本防误判、普通文本拒绝（exit=2）、ExceptionGroup（含嵌套组与子异常抛出位置）、Java Suppressed 抑制块、缩进容错、自定义异常名（Python 无后缀兜底 / Java 线程前缀）、SyntaxError 无 `, in` 帧、普通 traceback 与异常组混合粘贴双段解析、**误判防回归负样本**（普通文本含 `Caused by:` / `at com.foo(...)` / 纯段落 → detect 必须返回 None；Traceback 头 + 正文段落 → 不误解析出根因）、Java `... N more` 共享帧按所属外层异常回填（含双 Suppressed 与孤立片段）、SyntaxError `^`/`~~^~~` 列号、组类型判定收紧（类名含 Group ≠ 嵌套组）、`--json` 结构化输出（三种格式统一含 root）、**文档一致性检查**（版本号四方对齐 / 用例数=实际测试数 / README 链接可达 / 安全类目数同步）。**改解析器或改版本号后必须跑一遍，防止回归与文档漂移**。

## 🗺️ Roadmap

- [x] Python / Java 双语言 bug 模式清单（Python 6 类 / Java 8 类）
- [x] traceback / stack trace 双格式根因解析器
- [x] 安全核查清单 7 类（注入 / 认证与会话 / 请求伪造与重放 / 反序列化 / 泄露 / DoS / 业务逻辑安全）
- [x] 证据三查验证流水线
- [x] 零依赖回归测试套件（v1.3.0 34 用例 → v1.4.0 44 → v1.5.0 54）
- [x] Python 3.11+ ExceptionGroup 与 Java Suppressed 抑制异常块解析
- [x] pytest/IPython 非标准缩进 File 行与 StopIteration 等无后缀异常兼容
- [x] 自定义异常名（无标准后缀）、SyntaxError 帧位置、混合粘贴双段解析与子异常抛出位置（v1.2.1）
- [x] asyncio 高频陷阱（gather 静默吞异常 / wait_for 取消边界 / TaskGroup 与异常组交织）（v1.3.0）
- [x] try-with-resources 关闭顺序与依赖陷阱（v1.3.0）
- [x] 安全核查扩充 CSRF / SSRF / 重放 / 开放重定向 / HTTP 拆分（v1.3.0）
- [x] 误判防回归负样本 + selftest.sh 一键自检入口（v1.3.0）
- [x] 「无发现」最小化报告模板 + 非 Py/Java 兜底显式分流（v1.3.0）
- [x] `--json` 结构化输出、Java `... N more` 共享帧回填、SyntaxError 列号、selftest 解释器探活、通用模式独立成清单（v1.4.0）
- [x] 纯文本边界收紧（Traceback 头 + 正文不误判）、suppressed 共享帧回填语义修正、文档一致性回归测试、GitHub Actions 三平台 CI、知识库扩充 6 条高频模式（v1.5.0）
- [ ] JS/TS stack trace 解析器（Node `at file:line:col` 格式，成本低、优先做）
- [ ] 支持更多语言模式清单（Go / TypeScript）
- [ ] 扩充测试样本库（并发、资源泄漏、安全场景）

---

<div align="center">

**参与贡献** — Fork 本仓库 → 创建特性分支 → 提交 PR

如果这个技能帮你省下了半天 debug 时间，欢迎 ⭐ Star

</div>
