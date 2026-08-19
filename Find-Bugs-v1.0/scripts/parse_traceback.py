#!/usr/bin/env python3
"""
Parse Python tracebacks and Java stack traces into structured root-cause info.

Usage:
    python parse_traceback.py <error_file.txt>
    cat error.txt | python parse_traceback.py

Auto-detects the format. Prints the exception chain (outermost -> root cause),
the throwing location of each exception, and the full frame list so you can
jump straight to the buggy file:line.

Handles bare exception lines without a message (e.g. a lone "KeyboardInterrupt"
on Python 3.11+) as well as chained ("Caused by" / "During handling") blocks.

Exit codes: 0 = parsed OK, 2 = format not recognized.
"""
import re
import sys


def read_input(argv):
    if len(argv) > 1:
        with open(argv[1], encoding="utf-8", errors="replace") as f:
            return f.read()
    return sys.stdin.read()


def detect(text):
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
    if has_at_frame and (has_java_exc_line or has_caused):
        return "java"
    return None


# ---------------- Python ----------------

PY_TRACEBACK = re.compile(r"^Traceback \(most recent call last\):", re.M)
PY_FRAME = re.compile(r'^  File "([^"]+)", line (\d+), in (.+)$')
PY_EXC = re.compile(r"^([\w.]+(?:Error|Exception|Interrupt|Exit|Warning)[\w.]*)(?::\s?(.*))?$")
PY_NOTE = re.compile(r"^(During handling of the above exception|The above exception was the direct cause)")


def parse_python(text):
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
            if exc is None and PY_NOTE.match(line):
                continue
            if exc is None and PY_EXC.match(line):
                em = PY_EXC.match(line)
                exc = {"type": em.group(1), "message": em.group(2) or ""}
        if exc:
            blocks.append({"frames": frames, "exception": exc})

    out = ["==== Python Traceback ====", ""]
    if not blocks:
        out.append("(没有解析出异常块，可能只是普通文本)")
        return out
    out.append("异常链（外层 -> 根因）:")
    for i, blk in enumerate(blocks, 1):
        exc, frames = blk["exception"], blk["frames"]
        site = frames[-1] if frames else None
        site_str = f'{site["file"]}:{site["line"]} (in {site["func"]})' if site else "(无帧信息)"
        marker = "  <- 根因" if i == len(blocks) else ""
        exc_str = f'{exc["type"]}: {exc["message"]}' if exc["message"] else exc["type"]
        out.append(f"  {i}. {exc_str}")
        out.append(f"     抛出位置: {site_str}{marker}")
    out.append("")
    out.append("帧列表（最后一帧为抛出点）:")
    for i, blk in enumerate(blocks, 1):
        out.append(f"  -- 异常 {i}: {blk['exception']['type']} --")
        for f in blk["frames"]:
            out.append(f'    {f["file"]}:{f["line"]} in {f["func"]}')
    if len(blocks) > 1:
        out.append("")
        root = blocks[-1]
        rsite = root["frames"][-1] if root["frames"] else None
        rsite_str = f'{rsite["file"]}:{rsite["line"]}' if rsite else "(未知)"
        root_str = f'{root["exception"]["type"]}: {root["exception"]["message"]}' if root["exception"]["message"] else root["exception"]["type"]
        out.append(f">> 根因: {root_str} @ {rsite_str}")
    return out


# ---------------- Java ----------------

JAVA_EXC_LINE = re.compile(r'^(?:Exception in thread "[^"]*" )?([\w.$]+(?:Exception|Error))(?::\s?(.*))?$')
JAVA_AT = re.compile(r"^\s*at ([^\s(]+)\(([^)]*)\)")
JAVA_CAUSED = re.compile(r"^Caused by: ([\w.$]+)(?::\s?(.*))?$")


def _java_site(frames):
    """Prefer the first business-code frame; skip JVM/reflection internals."""
    if not frames:
        return None
    for f in frames:
        if "reflect" in f["method"] or "jdk.internal" in f["method"] or "Native Method" in f["loc"]:
            continue
        return f
    return frames[-1]


def parse_java(text):
    chain = []          # list of dicts: type, message, frames
    current = None
    for line in text.splitlines():
        stripped = line.strip()
        caused = JAVA_CAUSED.match(stripped)
        if caused:
            current = {"type": caused.group(1), "message": caused.group(2) or "", "frames": []}
            chain.append(current)
            continue
        if current is None:
            em = JAVA_EXC_LINE.match(stripped)
            if em:
                current = {"type": em.group(1), "message": em.group(2) or "", "frames": []}
                chain.append(current)
            continue
        am = JAVA_AT.match(line)
        if am:
            loc = am.group(2)
            current["frames"].append({"method": am.group(1), "loc": loc})
            continue
        if stripped.startswith("...") or not stripped:
            continue

    out = ["==== Java Stack Trace ====", ""]
    if not chain:
        out.append("(没有解析出异常链，可能只是普通文本)")
        return out
    out.append("异常链（顶层 -> 根因）:")
    for i, exc in enumerate(chain, 1):
        site = _java_site(exc["frames"])
        marker = "  <- 根因" if i == len(chain) else ""
        if site:
            site_str = f'{site["method"]} ({site["loc"]})'
        else:
            site_str = "(无帧信息)"
        exc_str = f'{exc["type"]}: {exc["message"]}' if exc["message"] else exc["type"]
        out.append(f"  {i}. {exc_str}")
        out.append(f'     抛出位置: {site_str}{marker}')
    out.append("")
    for i, exc in enumerate(chain, 1):
        out.append(f"  -- 异常 {i}: {exc['type']} --")
        for f in exc["frames"]:
            out.append(f'    at {f["method"]} ({f["loc"]})')
    if len(chain) > 1:
        root = chain[-1]
        rsite = _java_site(root["frames"])
        rsite_str = f'{rsite["method"]} ({rsite["loc"]})' if rsite else "(未知)"
        out.append("")
        root_str = f'{root["type"]}: {root["message"]}' if root["message"] else root["type"]
        out.append(f">> 根因: {root_str} @ {rsite_str}")
    return out


def main():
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
    lines = parse_python(text) if kind == "python" else parse_java(text)
    print("\n".join(lines))
    sys.exit(0)


if __name__ == "__main__":
    main()
