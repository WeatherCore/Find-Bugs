# Description

## 中文版

Find Bugs 是一个给项目系统化找 bug、审查代码、定位报错的 Agent 技能，输入本地项目、git 分支变更或粘贴的代码与报错文本，输出按严重度分级、带证据的问题清单，不修改任何代码。其含金量在证据三查验证流水线：每条发现须通过位置可定位、未被后续处理、未被测试覆盖三重校验才计入报告，宁可少报不可编造；内置 parse_traceback.py 自动识别 Python traceback 与 Java stack trace 双格式，解析异常链直达根因，Java 侧跳过反射内部帧锁定首个业务帧；并支持 Python 3.11+ ExceptionGroup 异常组扁平化与 Java try-with-resources 的 Suppressed 抑制异常块独立解析。知识层含 Python 6 类、Java 8 类高频 bug 模式与五类安全核查清单，附零依赖回归测试套件，适用于 code review、排障与上线前安全自查。

## English

Find Bugs is an Agent skill that finds real defects in Python and Java and issues a severity-ranked, evidence-backed report without touching code. Its value: a triple-check pipeline - findings must be locatable, unhandled, and untested; a bundled parser walks tracebacks to root cause, including Python 3.11+ ExceptionGroup and Java Suppressed exceptions. Six Python and eight Java pattern families plus a security checklist.
