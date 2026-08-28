#!/usr/bin/env python3
"""
Parse Python tracebacks and Java stack traces into structured root-cause info.

Usage:
    python parse_traceback.py <error_file.txt>
    cat error.txt | python parse_traceback.py
    python parse_traceback.py --json <error_file.txt>     # structured JSON output

Auto-detects the format. Prints the exception chain (outermost -> root cause),
the throwing location of each exception, and the full frame list so you can
jump straight to the buggy file:line.

Handles bare exception lines without a message (e.g. a lone "KeyboardInterrupt"
on Python 3.11+) as well as chained ("Caused by" / "During handling") blocks.
Also handles: custom exception names without the Error/Exception suffix,
SyntaxError frames whose File line has no ", in <func>" part (plus the caret
column when present), sub-exception locations inside ExceptionGroups, plain
tracebacks mixed with an ExceptionGroup in the same paste, Java throwables
named without the Exception/Error suffix under an "Exception in thread"
prefix, and Java "... N more" shared-frame backfill from the enclosing
exception.

Exit codes: 0 = parsed OK, 2 = format not recognized.
"""
import json
import re
import sys


def read_input(argv):
    args = [a for a in argv[1:] if a != "--json"]
    if args and args[0] != "-":
        with open(args[0], encoding="utf-8", errors="replace") as f:
            return f.read()
    return sys.stdin.read()


def detect(text):
    # ExceptionGroup traceback 头是 "+ Exception Group Traceback ..."，优先于普通 python
    if "+ Exception Group Traceback" in text:
        return "python_group"
    if "Traceback (most recent call last):" in text:
        return "python"
    # Java 判定要求"异常行 + at 帧行"同时存在，避免日志里出现
    # "Exception in thread" 字样（如标题/说明）时误判
    has_java_exc_line = re.search(
        r'^\s*(?:Exception in thread "[^"]*" )?[\w.$]+(?:Exception|Error)(?::\s?.*)?$',
        text, re.M,
    )
    has_caused = "Caused by: " in text
    has_at_frame = re.search(r"^\s*at [\w.$]+\([^)]*\)", text, re.M)
    # "Exception in thread" 行首前缀 + at 帧：自定义异常类名（无 Exception/Error 后缀）也判 java
    has_thread_prefix = re.search(r'^\s*Exception in thread "', text, re.M)
    if has_at_frame and (has_java_exc_line or has_caused or has_thread_prefix):
        return "java"
    return None


# ---------------- Python ----------------

PY_TRACEBACK = re.compile(r"^Traceback \(most recent call last\):", re.M)
# 前缀允许任意空格/tab（兼容 pytest/IPython 的 4 空格或 tab 缩进变体）；
# ", in <func>" 可选——SyntaxError 的顶层 File 行没有这一段
PY_FRAME = re.compile(r'^[ \t]*File "([^"]+)", line (\d+)(?:, in (.+))?$')
# 后缀白名单加 Iteration(StopIteration/StopAsyncIteration) 与 Group(ExceptionGroup/BaseExceptionGroup)
PY_EXC = re.compile(r"^([\w.]+(?:Error|Exception|Interrupt|Exit|Warning|Iteration|Group)[\w.]*)(?::\s?(.*))?$")
PY_NOTE = re.compile(r"^(During handling of the above exception|The above exception was the direct cause)")
# SyntaxError 的 "^" / "~~^~~" 指示行：缩进宽度即列号
PY_CARET = re.compile(r"^[ \t]*(~*\^+~*)[ \t]*$")


def _py_struct(text):
    """Parse plain Python tracebacks into structured blocks (list of dicts)."""
    blocks = []
    for m in PY_TRACEBACK.finditer(text):
        start = m.end()
        nxt = PY_TRACEBACK.search(text, start)
        end = nxt.start() if nxt else len(text)
        body = text[start:end]

        frames, exc = [], None
        for line in body.splitlines():
            fm = PY_FRAME.match(line)
            if fm:
                frames.append({"file": fm.group(1), "line": int(fm.group(2)), "func": fm.group(3)})
                continue
            cm = PY_CARET.match(line)
            if cm and frames:
                # 指示行属于离它最近的帧（SyntaxError 的顶层帧）；
                # 缩进宽度 + 前置 ~ 数量（3.11+ 的 "~~^~~" 样式）即列号
                indent = len(line) - len(line.lstrip(" \t"))
                frames[-1]["col"] = indent + line.lstrip(" \t").count("~")
                continue
            if exc is None and PY_NOTE.match(line):
                continue
            if exc is None:
                em = PY_EXC.match(line)
                if em:
                    exc = {"type": em.group(1), "message": em.group(2) or ""}
                elif line and not line[0].isspace():
                    # 兜底：列 0 行必须"含冒号且冒号前为标识符形态"才算异常行
                    # （自定义异常名可无 Error/Exception 等后缀）；纯文本段落不算，
                    # 防止"Traceback 头 + 正文"被误解析出根因（v1.3.0 登记的已知边界）
                    etype, sep, msg = line.partition(":")
                    if sep and re.match(r"^[\w.]+$", etype):
                        exc = {"type": etype, "message": msg.lstrip()}
        if exc:
            blocks.append({"frames": frames, "exception": exc})
    return blocks


def _py_site_str(site):
    if not site:
        return "(无帧信息)"
    loc = f'{site["file"]}:{site["line"]}'
    if site.get("col") is not None:
        loc += f':{site["col"]}'
    return loc + (f' (in {site["func"]})' if site["func"] else "")


def render_python(blocks):
    out = ["==== Python Traceback ====", ""]
    if not blocks:
        out.append("(没有解析出异常块，可能只是普通文本)")
        return out
    out.append("异常链（外层 -> 根因）:")
    for i, blk in enumerate(blocks, 1):
        exc, frames = blk["exception"], blk["frames"]
        site = frames[-1] if frames else None
        marker = "  <- 根因" if i == len(blocks) else ""
        exc_str = f'{exc["type"]}: {exc["message"]}' if exc["message"] else exc["type"]
        out.append(f"  {i}. {exc_str}")
        out.append(f"     抛出位置: {_py_site_str(site)}{marker}")
    out.append("")
    out.append("帧列表（最后一帧为抛出点）:")
    for i, blk in enumerate(blocks, 1):
        out.append(f"  -- 异常 {i}: {blk['exception']['type']} --")
        for f in blk["frames"]:
            out.append(f'    {_py_site_str(f)}')
    if len(blocks) > 1:
        out.append("")
        root = blocks[-1]
        rsite = root["frames"][-1] if root["frames"] else None
        rsite_str = _py_site_str(rsite).split(" (in ")[0] if rsite else "(未知)"
        root_str = f'{root["exception"]["type"]}: {root["exception"]["message"]}' if root["exception"]["message"] else root["exception"]["type"]
        out.append(f">> 根因: {root_str} @ {rsite_str}")
    return out


def parse_python(text):
    return render_python(_py_struct(text))


# ---------------- ExceptionGroup (Python 3.11+) ----------------
# ExceptionGroup traceback 头是 "  + Exception Group Traceback (most recent call last):"
# frame 行带 "| " 前缀："  |   File "...", line N, in func"
# 异常行带 "| " 前缀："  | ExceptionGroup: msg (N sub-exceptions)" / "    | ValueError: ..."

PY_GROUP_HEADER = re.compile(r'^\s*\+\s*Exception Group Traceback \(most recent call last\):')
PY_GROUP_FRAME = re.compile(r'^\s*\|\s+File "([^"]+)", line (\d+), in (.+)$')
PY_GROUP_EXC = re.compile(
    r'^\s*\|\s*([\w.]+(?:Error|Exception|Interrupt|Exit|Warning|Iteration|Group)[\w.]*)'
    r'(?::\s?(.*))?$'
)
PY_GROUP_SEP = re.compile(r'^\s*\+[-+\s]*-*$')   # 子异常分隔行 / 结尾行


def _is_group_type(t):
    # 只认真正的组类型后缀；类名恰好含 "Group" 的普通异常（如 MyGroupError）不算
    return t.endswith("ExceptionGroup") or t.endswith("BaseExceptionGroup")


def _eg_struct(text):
    """Parse Python 3.11+ ExceptionGroup tracebacks into a structured dict."""
    top_exc = None
    top_frames = []
    subs = []
    pending = []   # File 帧先积累，由紧随其后的第一个异常行认领（顶层或子异常）
    for line in text.splitlines():
        if PY_GROUP_HEADER.match(line) or PY_GROUP_SEP.match(line):
            continue
        fm = PY_GROUP_FRAME.match(line)
        if fm:
            pending.append({"file": fm.group(1), "line": int(fm.group(2)), "func": fm.group(3)})
            continue
        em = PY_GROUP_EXC.match(line)
        if em:
            etype, emsg = em.group(1), (em.group(2) or "")
            frames, pending = pending, []
            if top_exc is None:
                top_exc = {"type": etype, "message": emsg}
                top_frames = frames
            else:
                subs.append({"type": etype, "message": emsg,
                             "is_group": _is_group_type(etype), "frames": frames})
            continue
    return {"top": top_exc, "top_frames": top_frames, "subs": subs}


def render_exception_group(struct):
    top_exc, top_frames, subs = struct["top"], struct["top_frames"], struct["subs"]
    out = ["==== Python ExceptionGroup ====", ""]
    if not top_exc:
        out.append("(未识别出异常组，可能只是普通文本)")
        return out
    tmsg = f'{top_exc["type"]}: {top_exc["message"]}' if top_exc["message"] else top_exc["type"]
    site = top_frames[-1] if top_frames else None
    site_str = f'{site["file"]}:{site["line"]} (in {site["func"]})' if site else "(无帧信息)"
    out.append("顶层异常组:")
    out.append(f'  {tmsg}')
    out.append(f'     抛出位置: {site_str}')
    if subs:
        out.append("")
        out.append(f'子异常（共 {len(subs)} 个，扁平列出含嵌套组的子异常）:')
        for i, s in enumerate(subs, 1):
            smsg = f'{s["type"]}: {s["message"]}' if s["message"] else s["type"]
            tag = "  [嵌套组]" if s["is_group"] else ""
            out.append(f'  {i}. {smsg}{tag}')
            sf = s["frames"][-1] if s["frames"] else None
            if sf:
                loc = f'{sf["file"]}:{sf["line"]}' + (
                    f' (in {sf["func"]})' if sf["func"] else "")
                out.append(f'     位置: {loc}')
    return out


def parse_exception_group(text):
    return render_exception_group(_eg_struct(text))


# ---------------- Java ----------------

JAVA_EXC_LINE = re.compile(r'^(?:Exception in thread "[^"]*" )?([\w.$]+(?:Exception|Error))(?::\s?(.*))?$')
# 带 "Exception in thread" 前缀时类名不限后缀（自定义异常如 com.foo.PaymentTimeout）；
# 前缀本身足够独特，不会误吞普通文本
JAVA_EXC_LINE_LOOSE = re.compile(r'^(Exception in thread "[^"]*" )([\w.$]+)(?::\s?(.*))?$')
JAVA_AT = re.compile(r"^\s*at ([^\s(]+)\(([^)]*)\)")
JAVA_CAUSED = re.compile(r"^Caused by: ([\w.$]+)(?::\s?(.*))?$")
JAVA_SUPPRESSED = re.compile(r"^Suppressed: ([\w.$]+)(?::\s?(.*))?$")
JAVA_MORE = re.compile(r"^\.\.\. (\d+) more")


def _java_site(frames):
    """Prefer the first business-code frame; skip JVM/reflection internals."""
    if not frames:
        return None
    for f in frames:
        if "reflect" in f["method"] or "jdk.internal" in f["method"] or "Native Method" in f["loc"]:
            continue
        return f
    return frames[-1]


def _java_struct(text):
    """Parse a Java stack trace into the exception chain (list of dicts)."""
    chain = []          # list of dicts: type, message, frames, suppressed
    current = None
    for line in text.splitlines():
        stripped = line.strip()
        mm = JAVA_MORE.match(stripped)
        if mm and chain:
            # "... N more"：本节与其"所属外层异常"共享末尾 N 帧。按 Java printStackTrace
            # 语义：suppressed 的外层是它附着的主异常，Caused by 的外层是链上父异常——
            # 都是"向前最近一个非 suppressed 节点"。不能取 chain[-2]，否则第二个
            # suppressed、或跟在 suppressed 之后的 Caused by 会回填到错误的帧。
            enclosing = next((e for e in reversed(chain[:-1]) if not e.get("suppressed")), None)
            if enclosing is not None:
                n = int(mm.group(1))
                eframes = enclosing["frames"]
                shared = eframes[-n:] if n <= len(eframes) else eframes
                current["frames"].extend(
                    {"method": f["method"], "loc": f["loc"], "shared": True} for f in shared
                )
            continue
        caused = JAVA_CAUSED.match(stripped)
        if caused:
            current = {"type": caused.group(1), "message": caused.group(2) or "", "frames": [], "suppressed": False}
            chain.append(current)
            continue
        suppressed = JAVA_SUPPRESSED.match(stripped)
        if suppressed:
            current = {"type": suppressed.group(1), "message": suppressed.group(2) or "", "frames": [], "suppressed": True}
            chain.append(current)
            continue
        if current is None:
            em = JAVA_EXC_LINE.match(stripped)
            if em:
                current = {"type": em.group(1), "message": em.group(2) or "", "frames": [], "suppressed": False}
                chain.append(current)
                continue
            lm = JAVA_EXC_LINE_LOOSE.match(stripped)
            if lm:
                current = {"type": lm.group(2), "message": lm.group(3) or "", "frames": [], "suppressed": False}
                chain.append(current)
            continue
        am = JAVA_AT.match(line)
        if am:
            current["frames"].append({"method": am.group(1), "loc": am.group(2)})
            continue
        if stripped.startswith("...") or not stripped:
            continue
    return chain


def _java_frame_str(f):
    return f'at {f["method"]} ({f["loc"]})' + ("  [共享帧]" if f.get("shared") else "")


def render_java(chain):
    out = ["==== Java Stack Trace ====", ""]
    if not chain:
        out.append("(没有解析出异常链，可能只是普通文本)")
        return out
    # 根因 = 最后一个非 suppressed 节点；全是 suppressed 时退回最后一个
    nonsupp = [i for i, e in enumerate(chain) if not e.get("suppressed")]
    root_idx = nonsupp[-1] if nonsupp else len(chain) - 1
    out.append("异常链（顶层 -> 根因）:")
    for i, exc in enumerate(chain, 1):
        idx = i - 1
        site = _java_site(exc["frames"])
        is_root = (idx == root_idx) and not exc.get("suppressed")
        marker = "  <- 根因" if is_root else ""
        supp_tag = "  [suppressed]" if exc.get("suppressed") else ""
        if site:
            site_str = f'{site["method"]} ({site["loc"]})'
        else:
            site_str = "(无帧信息)"
        exc_str = f'{exc["type"]}: {exc["message"]}' if exc["message"] else exc["type"]
        out.append(f"  {i}. {exc_str}{supp_tag}")
        out.append(f'     抛出位置: {site_str}{marker}')
    out.append("")
    for i, exc in enumerate(chain, 1):
        out.append(f"  -- 异常 {i}: {exc['type']} --")
        for f in exc["frames"]:
            out.append(f'    {_java_frame_str(f)}')
    if len(chain) > 1:
        root = chain[root_idx]
        rsite = _java_site(root["frames"])
        rsite_str = f'{rsite["method"]} ({rsite["loc"]})' if rsite else "(未知)"
        out.append("")
        root_str = f'{root["type"]}: {root["message"]}' if root["message"] else root["type"]
        out.append(f">> 根因: {root_str} @ {rsite_str}")
    return out


def parse_java(text):
    return render_java(_java_struct(text))


# ---------------- dispatch ----------------

def parse_any(text, kind):
    """按 detect 结果分发到对应解析器（main 与测试共用，避免入口逻辑分叉）。"""
    if kind == "python_group":
        lines = render_exception_group(_eg_struct(text))
        # 同一粘贴里混有普通 traceback（列 0 头）时，两段都要解析，不能只留组段
        plain_blocks = _py_struct(text)
        if plain_blocks:
            lines += [""] + render_python(plain_blocks)
        return lines
    if kind == "python":
        return parse_python(text)
    return parse_java(text)


def parse_any_json(text, kind):
    """与 parse_any 同一条分发路径，但输出结构化 dict（供 --json / 测试字段级断言用）。"""
    if kind == "python_group":
        struct = _eg_struct(text)
        data = {"format": "python_group", **struct}
        # root 与 python/java 两种格式对齐（顶层组即根因），消费方无需按 format 分支
        data["root"] = {"exception": struct["top"], "frames": struct["top_frames"]} if struct["top"] else None
        plain_blocks = _py_struct(text)
        if plain_blocks:
            data["plain_blocks"] = plain_blocks
        return data
    if kind == "python":
        blocks = _py_struct(text)
        return {"format": "python", "blocks": blocks,
                "root": blocks[-1] if blocks else None}
    chain = _java_struct(text)
    nonsupp = [i for i, e in enumerate(chain) if not e.get("suppressed")]
    root_idx = nonsupp[-1] if nonsupp else (len(chain) - 1 if chain else None)
    return {"format": "java", "chain": chain, "root_index": root_idx,
            "root": chain[root_idx] if root_idx is not None else None}


def main():
    as_json = "--json" in sys.argv[1:]
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    text = read_input(sys.argv)
    kind = detect(text)
    if kind is None:
        print("无法识别格式：既不是 Python traceback 也不是 Java stack trace。")
        print("用法: python parse_traceback.py <error_file.txt>   或   cat err.txt | python parse_traceback.py")
        sys.exit(2)
    if as_json:
        print(json.dumps(parse_any_json(text, kind), ensure_ascii=False, indent=2))
    else:
        print("\n".join(parse_any(text, kind)))
    sys.exit(0)


if __name__ == "__main__":
    main()
