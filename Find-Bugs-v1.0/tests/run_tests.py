#!/usr/bin/env python3
"""
Regression tests for scripts/parse_traceback.py (zero third-party deps).

Run from anywhere:
    python tests/run_tests.py
    python -m unittest tests.run_tests -v

Covers:
  - official sample files (Python / Java)
  - bare exception lines WITHOUT a message (KeyboardInterrupt / SystemExit, Python 3.11+)
  - single-line ValueError
  - 3-level Java "Caused by" chain
  - plain text rejection with exit code 2
  - business-frame-first selection over JVM/reflection frames
  - empty-message output has no trailing colon
  - custom exception names without the Error/Exception suffix (Python fallback
    column-0 line + Java loose "Exception in thread" prefix match)
  - SyntaxError frames whose File line has no ", in <func>"
  - sub-exception locations inside ExceptionGroups
  - plain traceback + ExceptionGroup mixed in one paste (both sections kept)
  - Java "... N more" backfill respects the enclosing-exception semantics
    (suppressed blocks attach to the primary exception, not chain[-2])
  - prose lines after a bare "Traceback" header are not parsed as exceptions
  - docs consistency: versions / test counts / README links / checklist categories
"""
import importlib.util
import re
import subprocess
import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SKILL_DIR = TESTS_DIR.parent
SCRIPT = SKILL_DIR / "scripts" / "parse_traceback.py"
SAMPLE_PY = (TESTS_DIR / "sample_python_traceback.txt").read_text(encoding="utf-8")
SAMPLE_JV = (TESTS_DIR / "sample_java_stacktrace.txt").read_text(encoding="utf-8")

# ---- load the script as a module (white-box) ----
spec = importlib.util.spec_from_file_location("parse_traceback", SCRIPT)
ptb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ptb)


def parse_text(text, kind=None):
    """Detect format (or force one) and run the matching parser; return output str + kind.

    与 main() 共用 parse_any，保证测试走的就是 CLI 同一条分发路径。
    """
    kind = kind or ptb.detect(text)
    return "\n".join(ptb.parse_any(text, kind)), kind


def run_script(text, extra_args=None):
    """Run the script as a subprocess (black-box): stdin -> stdout/stderr + exit code."""
    return subprocess.run(
        [sys.executable, str(SCRIPT)] + (extra_args or []),
        input=text, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )


class TestDetect(unittest.TestCase):
    def test_python(self):
        self.assertEqual(ptb.detect(SAMPLE_PY), "python")

    def test_java(self):
        self.assertEqual(ptb.detect(SAMPLE_JV), "java")

    def test_plain_text(self):
        self.assertIsNone(ptb.detect("hello world, nothing here"))

    def test_log_headline_not_java(self):
        """'Exception in thread' as prose (no at-frame) must not be mis-detected as Java."""
        text = (
            'Log entry: "Exception in thread" is a common phrase in the docs.\n'
            'Please read the troubleshooting section for details.\n'
        )
        self.assertIsNone(ptb.detect(text))

    def test_caused_fragment_detected(self):
        """A pasted 'Caused by' fragment (no outer Exception in thread line) is still Java."""
        text = (
            'Caused by: java.sql.SQLException: Connection is not available\n'
            '\tat com.example.OrderService.loadUser(OrderService.java:120)\n'
        )
        self.assertEqual(ptb.detect(text), "java")


class TestPythonParsing(unittest.TestCase):
    def test_sample_chain(self):
        out, _ = parse_text(SAMPLE_PY)
        self.assertIn("TypeError", out)
        self.assertIn("sqlite3.IntegrityError", out)
        self.assertIn("db.py:9", out)              # root cause location
        self.assertIn("<- 根因", out)              # root marker on last block
        self.assertIn(">> 根因", out)

    def test_bare_keyboard_interrupt(self):
        """Regression: bare exception line with NO message/colon (Python 3.11+)."""
        text = (
            'Traceback (most recent call last):\n'
            '  File "main.py", line 3, in <module>\n'
            '    worker.run()\n'
            '  File "worker.py", line 10, in run\n'
            '    do_something()\n'
            'KeyboardInterrupt\n'
        )
        out, _ = parse_text(text)
        self.assertIn("KeyboardInterrupt", out)
        self.assertNotIn("没有解析出异常块", out)
        self.assertIn("worker.py:10", out)

    def test_bare_system_exit(self):
        text = (
            'Traceback (most recent call last):\n'
            '  File "cli.py", line 8, in main\n'
            '    sys.exit(1)\n'
            'SystemExit: 1\n'
        )
        out, _ = parse_text(text)
        self.assertIn("SystemExit", out)

    def test_empty_message_no_trailing_colon(self):
        """Bare exception must not render as 'KeyboardInterrupt: ' with trailing colon."""
        text = (
            'Traceback (most recent call last):\n'
            '  File "main.py", line 3, in <module>\n'
            '    f()\n'
            'KeyboardInterrupt\n'
        )
        out, _ = parse_text(text)
        self.assertIn("1. KeyboardInterrupt", out)   # no ": " suffix
        self.assertNotIn("KeyboardInterrupt: ", out)

    def test_single_line_value_error(self):
        text = (
            'Traceback (most recent call last):\n'
            '  File "app.py", line 5, in <module>\n'
            '    main()\n'
            "ValueError: invalid literal for int() with base 10: 'abc'\n"
        )
        out, _ = parse_text(text)
        self.assertIn("ValueError", out)
        self.assertIn("app.py:5", out)

    def test_plain_text_no_blocks(self):
        out, _ = parse_text("some random log line\nTraceback (most recent call last):\n")
        self.assertIn("没有解析出异常块", out)


class TestJavaParsing(unittest.TestCase):
    def test_sample_chain(self):
        out, _ = parse_text(SAMPLE_JV)
        self.assertIn("NullPointerException", out)
        self.assertIn("SQLException", out)
        self.assertIn("OrderService.loadUser", out)   # root cause frame
        self.assertIn(">> 根因", out)

    def test_three_level_caused_chain(self):
        text = (
            'Exception in thread "main" java.lang.IllegalStateException: outer failure\n'
            '\tat com.foo.Service.start(Service.java:20)\n'
            'Caused by: java.lang.RuntimeException: middle problem\n'
            '\tat com.foo.Service.start(Service.java:15)\n'
            'Caused by: java.io.IOException: root io error\n'
            '\tat com.foo.Storage.read(Storage.java:8)\n'
            '\tat java.base/jdk.internal.reflect.NativeMethodAccessorImpl.invoke0(Native Method)\n'
            '\tat com.foo.Service.start(Service.java:12)\n'
        )
        out, _ = parse_text(text)
        self.assertIn("3. java.io.IOException", out)
        self.assertIn("Storage.read (Storage.java:8)", out)   # root, reflection frame skipped
        self.assertIn(">> 根因", out)

    def test_business_frame_first_over_reflection(self):
        frames = [
            {"method": "java.lang.reflect.Method.invoke", "loc": "Method.java:498"},
            {"method": "com.example.OrderService.checkout", "loc": "OrderService.java:88"},
        ]
        self.assertEqual(ptb._java_site(frames)["method"], "com.example.OrderService.checkout")

    def test_sun_reflect_skipped(self):
        """Legacy sun.reflect frames also carry 'reflect' and must be skipped."""
        frames = [
            {"method": "sun.reflect.NativeMethodAccessorImpl.invoke0", "loc": "Native Method"},
            {"method": "com.example.App.main", "loc": "App.java:12"},
        ]
        self.assertEqual(ptb._java_site(frames)["method"], "com.example.App.main")


class TestExitCodes(unittest.TestCase):
    def test_python_sample_exit_0(self):
        r = run_script(SAMPLE_PY)
        self.assertEqual(r.returncode, 0)
        self.assertIn(">> 根因", r.stdout)

    def test_java_sample_exit_0(self):
        r = run_script(SAMPLE_JV)
        self.assertEqual(r.returncode, 0)

    def test_plain_text_exit_2(self):
        r = run_script("just some text, not an error\n")
        self.assertEqual(r.returncode, 2)
        self.assertIn("无法识别格式", r.stdout)


# ---- v1.2 新增回归：ExceptionGroup / 裸异常后缀 / 缩进容错 / Java Suppressed ----

# ExceptionGroup 样本（基于 Python 3.11+ 真实 traceback 格式）
EG_SIMPLE = (
    '  + Exception Group Traceback (most recent call last):\n'
    '  |   File "<eg.py>", line 11, in gen\n'
    '  | ExceptionGroup: group with 2 sub (2 sub-exceptions)\n'
    '  +-+---------------- 1 ----------------\n'
    '    | Traceback (most recent call last):\n'
    '    |   File "<eg.py>", line 9, in gen\n'
    '    | ValueError: inner v\n'
    '    +---------------- 2 ----------------\n'
    '    | TypeError: t-err\n'
    '    +------------------------------------\n'
)

EG_NESTED = (
    '  + Exception Group Traceback (most recent call last):\n'
    '  |   File "<eg.py>", line 17, in gen_nested\n'
    '  | ExceptionGroup: outer group (2 sub-exceptions)\n'
    '  +-+---------------- 1 ----------------\n'
    '    | ValueError: v1\n'
    '    +---------------- 2 ----------------\n'
    '    | ExceptionGroup: inner group (2 sub-exceptions)\n'
    '    +-+---------------- 1 ----------------\n'
    "      | KeyError: 'k1'\n"
    '      +---------------- 2 ----------------\n'
    '      | IndexError: i1\n'
    '      +------------------------------------\n'
)


class TestExceptionGroup(unittest.TestCase):
    def test_detected_as_group(self):
        self.assertEqual(ptb.detect(EG_SIMPLE), "python_group")
        self.assertEqual(ptb.detect(EG_NESTED), "python_group")

    def test_simple_group_flat_subs(self):
        out, kind = parse_text(EG_SIMPLE)
        self.assertEqual(kind, "python_group")
        self.assertIn("ExceptionGroup", out)
        self.assertIn("group with 2 sub", out)
        self.assertIn("<eg.py>:11", out)
        self.assertIn("ValueError: inner v", out)
        self.assertIn("TypeError: t-err", out)
        self.assertIn("子异常（共 2 个", out)

    def test_nested_group_marks_inner(self):
        out, _ = parse_text(EG_NESTED)
        self.assertIn("outer group", out)
        self.assertIn("inner group", out)
        self.assertIn("[嵌套组]", out)
        self.assertIn("KeyError", out)
        self.assertIn("IndexError", out)
        self.assertIn("子异常（共 4 个", out)


class TestPythonEdgeCases(unittest.TestCase):
    def test_stop_iteration_recognized(self):
        """StopIteration 无 Error/Exception 后缀，PY_EXC 靠新增的 'Iteration' 后缀识别。"""
        text = (
            'Traceback (most recent call last):\n'
            '  File "gen.py", line 4, in <module>\n'
            '    next(iter([]))\n'
            'StopIteration\n'
        )
        out, _ = parse_text(text)
        self.assertIn("StopIteration", out)
        self.assertNotIn("没有解析出异常块", out)
        self.assertIn("gen.py:4", out)

    def test_indent_tolerant_frames(self):
        """pytest/IPython 风格的 4 空格缩进 File 行也能解析出帧。"""
        text = (
            'Traceback (most recent call last):\n'
            '    File "test_app.py", line 12, in test_main\n'
            '        main()\n'
            '    File "app.py", line 5, in main\n'
            '        return 1/0\n'
            'ZeroDivisionError: division by zero\n'
        )
        out, _ = parse_text(text)
        self.assertIn("test_app.py:12", out)
        self.assertIn("app.py:5", out)


class TestJavaSuppressed(unittest.TestCase):
    SUPPRESSED_SAMPLE = (
        'Exception in thread "main" java.lang.RuntimeException: main op failed\n'
        '\tat com.example.Service.doWork(Service.java:20)\n'
        '\tat com.example.App.main(App.java:8)\n'
        '\tSuppressed: java.lang.IllegalStateException: close failed\n'
        '\t\tat com.example.Resource.close(Resource.java:50)\n'
        '\t\tat com.example.Service.doWork(Service.java:23)\n'
        'Caused by: java.io.IOException: root io\n'
        '\tat com.example.Connector.fetch(Connector.java:11)\n'
        '\t... 2 more\n'
    )

    def test_suppressed_block_isolated_and_not_stealing_root(self):
        out, _ = parse_text(self.SUPPRESSED_SAMPLE)
        self.assertIn("[suppressed]", out)
        self.assertIn("IllegalStateException: close failed", out)
        # 根因是 Caused by 的 IOException，不是 suppressed
        self.assertIn(">> 根因: java.io.IOException", out)
        # suppressed 的帧出现在输出里（挂在 suppressed 节点下）
        self.assertIn("Resource.close (Resource.java:50)", out)
        # 主异常帧也还在
        self.assertIn("App.main (App.java:8)", out)

    def test_caused_fragment_parse_output(self):
        """test_caused_fragment_detected 只测 detect；这里补 parse 输出断言。"""
        text = (
            'Caused by: java.sql.SQLException: Connection is not available\n'
            '\tat com.example.OrderService.loadUser(OrderService.java:120)\n'
        )
        out, kind = parse_text(text)
        self.assertEqual(kind, "java")
        self.assertIn("SQLException", out)
        self.assertIn("OrderService.loadUser", out)
        self.assertIn("<- 根因", out)   # 单节点标根因 marker


# ---- v1.2.1 新增回归：自定义异常名 / SyntaxError 帧 / 子异常位置 / 混合粘贴 / Java 自定义类名 ----

class TestPythonCustomExceptionName(unittest.TestCase):
    def test_no_suffix_exception_name(self):
        """自定义异常名无 Error/Exception 等后缀时，整块不能当'无异常'丢弃。"""
        text = (
            'Traceback (most recent call last):\n'
            '  File "pay.py", line 8, in charge\n'
            '    gateway.submit(order)\n'
            'PaymentTimeout: gateway did not respond within 5s\n'
        )
        out, _ = parse_text(text)
        self.assertIn("PaymentTimeout", out)
        self.assertIn("gateway did not respond", out)
        self.assertIn("pay.py:8", out)
        self.assertNotIn("没有解析出异常块", out)

    def test_syntax_error_frame_without_in(self):
        """SyntaxError 顶层 File 行没有 ', in xxx'，帧与位置不能丢。"""
        text = (
            'Traceback (most recent call last):\n'
            '  File "t.py", line 1\n'
            '    print("hi"\n'
            '          ^\n'
            'SyntaxError: unterminated string literal\n'
        )
        out, _ = parse_text(text)
        self.assertIn("SyntaxError", out)
        self.assertIn("t.py:1", out)
        self.assertNotIn("无帧信息", out)
        self.assertNotIn("in None", out)


class TestMixedGroupAndPlain(unittest.TestCase):
    MIXED = (
        'Traceback (most recent call last):\n'
        '  File "a.py", line 2, in <module>\n'
        '    f()\n'
        'ZeroDivisionError: division by zero\n'
        '\n'
        '  + Exception Group Traceback (most recent call last):\n'
        '  |   File "g.py", line 5, in gen\n'
        '  | ExceptionGroup: grp (1 sub-exception)\n'
        '  +-+---------------- 1 ----------------\n'
        '    | ValueError: inner\n'
        '    +------------------------------------\n'
    )

    def test_mixed_detected_as_group(self):
        self.assertEqual(ptb.detect(self.MIXED), "python_group")

    def test_both_sections_parsed(self):
        """普通 traceback 与异常组混在同一段粘贴里时，两段都要输出。"""
        out, _ = parse_text(self.MIXED)
        self.assertIn("==== Python ExceptionGroup ====", out)
        self.assertIn("==== Python Traceback ====", out)
        self.assertIn("ZeroDivisionError", out)
        self.assertIn("ValueError: inner", out)


EG_WITH_SUB_FRAMES = (
    '  + Exception Group Traceback (most recent call last):\n'
    '  |   File "g.py", line 5, in gen\n'
    '  | ExceptionGroup: grp (2 sub-exceptions)\n'
    '  +-+---------------- 1 ----------------\n'
    '    | Traceback (most recent call last):\n'
    '    |   File "inner1.py", line 9, in step\n'
    '    | ValueError: inner one\n'
    '    +---------------- 2 ----------------\n'
    '    | Traceback (most recent call last):\n'
    '    |   File "inner2.py", line 4, in step\n'
    '    | TypeError: inner two\n'
    '    +------------------------------------\n'
)


class TestGroupSubLocations(unittest.TestCase):
    def test_sub_exception_own_location(self):
        """子异常自己 traceback 里的 File 帧要变成各自的抛出位置，而不是丢弃。"""
        out, _ = parse_text(EG_WITH_SUB_FRAMES)
        self.assertIn("inner1.py:9", out)
        self.assertIn("inner2.py:4", out)
        self.assertIn("ValueError: inner one", out)
        self.assertIn("TypeError: inner two", out)


class TestJavaCustomException(unittest.TestCase):
    def test_custom_class_name_with_thread_prefix(self):
        """自定义异常类名（无 Exception/Error 后缀）+ 线程前缀 + at 帧应判 java 并解析。"""
        text = (
            'Exception in thread "main" com.foo.PaymentTimeout: gateway timeout\n'
            '\tat com.foo.CheckoutService.pay(CheckoutService.java:42)\n'
            '\tat com.foo.App.main(App.java:7)\n'
        )
        self.assertEqual(ptb.detect(text), "java")
        out, _ = parse_text(text)
        self.assertIn("com.foo.PaymentTimeout", out)
        self.assertIn("CheckoutService.pay (CheckoutService.java:42)", out)
        self.assertIn("<- 根因", out)


# ---- v1.3.0 新增回归：误判防回归负样本（detect 必须返回 None，避免把普通文本误判为 trace） ----

class TestNegativeDetection(unittest.TestCase):
    """正样本全绿只能证明该识别的都识别了；负样本证明不该识别的没被误吞。
    这类用例专门防御"日志/文档里恰好出现 traceback 片段字样"的假阳性。
    """

    def test_caused_by_in_prose_not_java(self):
        """普通文本含 'Caused by:' 字样但无 at 帧 → 不应判 java。"""
        text = (
            'Something broke yesterday.\n'
            'Caused by: bad weather actually.\n'
            'We fixed it today.\n'
        )
        self.assertIsNone(ptb.detect(text))

    def test_at_frame_in_prose_not_java(self):
        """普通文本含 'at com.foo.Bar(File.java:1)' 字样但无 Exception 行/Caused by/线程前缀 → 不应判 java。"""
        text = (
            'See the call at com.foo.Bar(File.java:1) for context.\n'
            'It is just a reference in our docs.\n'
        )
        self.assertIsNone(ptb.detect(text))

    def test_plain_paragraph_with_no_traceback_markers(self):
        """纯英文段落，无任何 traceback/stack trace 标志 → None。"""
        text = (
            'The user reported an issue with the login page.\n'
            'We checked the logs and found nothing unusual.\n'
            'Closing as not reproducible.\n'
        )
        self.assertIsNone(ptb.detect(text))


# ---- v1.4.0 新增回归：JSON 输出 / Java 共享帧回填 / SyntaxError 列号 / 组类型判定收紧 ----

class TestJavaSharedFrames(unittest.TestCase):
    SHARED_SAMPLE = (
        'Exception in thread "main" java.lang.RuntimeException: outer\n'
        '\tat com.foo.Service.start(Service.java:20)\n'
        '\tat com.foo.App.main(App.java:8)\n'
        'Caused by: java.io.IOException: root io\n'
        '\tat com.foo.Storage.read(Storage.java:8)\n'
        '\t... 2 more\n'
    )

    def test_more_frames_backfilled_to_caused_by(self):
        """'... N more' 的共享帧要从外层异常回填，Caused by 节点的帧列表才完整。"""
        chain = ptb._java_struct(self.SHARED_SAMPLE)
        self.assertEqual(len(chain), 2)
        io_frames = chain[1]["frames"]
        self.assertEqual(io_frames[0]["method"], "com.foo.Storage.read")
        # 回填的 2 帧来自外层 RuntimeException 的末尾
        self.assertEqual(io_frames[1]["method"], "com.foo.Service.start")
        self.assertEqual(io_frames[2]["method"], "com.foo.App.main")
        self.assertTrue(all(f.get("shared") for f in io_frames[1:]))

    def test_more_frames_rendered(self):
        out, _ = parse_text(self.SHARED_SAMPLE)
        self.assertIn("[共享帧]", out)
        self.assertIn(">> 根因: java.io.IOException", out)


class TestJsonOutput(unittest.TestCase):
    def test_python_json(self):
        data = ptb.parse_any_json(SAMPLE_PY, "python")
        self.assertEqual(data["format"], "python")
        self.assertGreaterEqual(len(data["blocks"]), 1)
        self.assertEqual(data["root"], data["blocks"][-1])
        self.assertIn("type", data["root"]["exception"])
        self.assertTrue(all("file" in f for b in data["blocks"] for f in b["frames"]))

    def test_java_json(self):
        chain_len = len(ptb._java_struct(SAMPLE_JV))
        data = ptb.parse_any_json(SAMPLE_JV, "java")
        self.assertEqual(data["format"], "java")
        self.assertEqual(len(data["chain"]), chain_len)
        self.assertEqual(data["root"], data["chain"][data["root_index"]])

    def test_group_json(self):
        data = ptb.parse_any_json(EG_NESTED, "python_group")
        self.assertEqual(data["format"], "python_group")
        self.assertIsNotNone(data["top"])
        self.assertEqual(len(data["subs"]), 4)

    def test_group_json_has_root(self):
        """python_group 的 JSON 与 python/java 对齐，root = 顶层组（top + top_frames）。"""
        data = ptb.parse_any_json(EG_SIMPLE, "python_group")
        self.assertEqual(data["root"]["exception"]["type"], "ExceptionGroup")
        self.assertEqual(data["root"]["frames"], data["top_frames"])

    def test_json_flag_cli(self):
        import json as _json
        r = run_script(SAMPLE_PY, ["--json"])
        self.assertEqual(r.returncode, 0)
        data = _json.loads(r.stdout)
        self.assertEqual(data["format"], "python")
        self.assertIn("root", data)


class TestSyntaxErrorColumn(unittest.TestCase):
    def test_caret_column_parsed(self):
        """SyntaxError 的 '^' 指示行要解析出列号并渲染为 file:line:col。"""
        text = (
            'Traceback (most recent call last):\n'
            '  File "t.py", line 1\n'
            '    print("hi"\n'
            '          ^\n'
            'SyntaxError: unterminated string literal\n'
        )
        out, _ = parse_text(text)
        self.assertIn("t.py:1:10", out)
        data = ptb.parse_any_json(text, "python")
        self.assertEqual(data["root"]["frames"][-1]["col"], 10)

    def test_tilde_caret_column_parsed(self):
        """3.11+ 的 '~~^~~' 样式：前置 ~ 也计入列号。"""
        text = (
            'Traceback (most recent call last):\n'
            '  File "t.py", line 2\n'
            '    x = 1 +\n'
            '        ~~^\n'
            'SyntaxError: invalid syntax\n'
        )
        data = ptb.parse_any_json(text, "python")
        self.assertEqual(data["root"]["frames"][-1]["col"], 10)


class TestGroupSuffixStrictness(unittest.TestCase):
    def test_group_in_name_alone_not_nested(self):
        """类名恰好含 'Group' 的普通异常（如 MyGroupError）不应标 [嵌套组]。"""
        text = (
            '  + Exception Group Traceback (most recent call last):\n'
            '  |   File "g.py", line 5, in gen\n'
            '  | ExceptionGroup: grp (1 sub-exception)\n'
            '  +-+---------------- 1 ----------------\n'
            '    | MyGroupError: name collision\n'
            '    +------------------------------------\n'
        )
        out, _ = parse_text(text)
        self.assertIn("MyGroupError: name collision", out)
        self.assertNotIn("[嵌套组]", out)

    def test_real_nested_group_still_marked(self):
        self.assertTrue(ptb._is_group_type("ExceptionGroup"))
        self.assertTrue(ptb._is_group_type("BaseExceptionGroup"))
        self.assertFalse(ptb._is_group_type("MyGroupError"))
        self.assertFalse(ptb._is_group_type("PaymentGroupTimeout"))


# ---- v1.5.0 新增回归：suppressed 回填语义 / 纯文本兜底收紧 / group JSON root / 文档一致性 ----

class TestJavaSuppressedBackfill(unittest.TestCase):
    """v1.4.0 的回填取 chain[-2]（链上紧邻节点），但 Java printStackTrace 语义是
    回填"所属外层异常"：suppressed 附着主异常、Caused by 挂链上父异常——即
    "向前最近一个非 suppressed 节点"。存在 Suppressed 块时 chain[-2] 会取错。"""

    DOUBLE_SUPPRESSED = (
        'Exception in thread "main" java.lang.RuntimeException: main op failed\n'
        '\tat com.example.Service.doWork(Service.java:20)\n'
        '\tat com.example.App.main(App.java:8)\n'
        '\tSuppressed: java.lang.IllegalStateException: close1 failed\n'
        '\t\tat com.example.Resource.close(Resource.java:50)\n'
        '\t\tat com.example.Service.doWork(Service.java:23)\n'
        '\tSuppressed: java.lang.IllegalStateException: close2 failed\n'
        '\t\tat com.example.Resource.close(Resource.java:60)\n'
        '\t\t... 2 more\n'
        'Caused by: java.io.IOException: root io\n'
        '\tat com.example.Connector.fetch(Connector.java:11)\n'
        '\t... 2 more\n'
    )

    def test_second_suppressed_backfills_from_primary(self):
        """第二个 Suppressed 的 '... N more' 回填主异常的帧，不是链上紧邻的 suppressed 的。"""
        chain = ptb._java_struct(self.DOUBLE_SUPPRESSED)
        self.assertEqual(len(chain), 4)
        sup2 = chain[2]
        shared = [f["loc"] for f in sup2["frames"] if f.get("shared")]
        self.assertEqual(shared, ["Service.java:20", "App.java:8"])

    def test_caused_by_after_suppressed_backfills_from_primary(self):
        """Suppressed 之后 Caused by 的 '... N more' 同样回填主异常的帧。"""
        chain = ptb._java_struct(self.DOUBLE_SUPPRESSED)
        io = chain[3]
        self.assertEqual(io["frames"][0]["loc"], "Connector.java:11")
        shared = [f["loc"] for f in io["frames"] if f.get("shared")]
        self.assertEqual(shared, ["Service.java:20", "App.java:8"])

    def test_lone_caused_fragment_not_backfilled(self):
        """孤立 Caused by 片段没有可回填的外层，帧列表保持原样（不许误回填自己）。"""
        text = (
            'Caused by: java.sql.SQLException: bad\n'
            '\tat com.example.Repo.q(Repo.java:9)\n'
            '\t... 3 more\n'
        )
        chain = ptb._java_struct(text)
        self.assertEqual(len(chain), 1)
        self.assertEqual([f["loc"] for f in chain[0]["frames"]], ["Repo.java:9"])

    def test_plain_caused_chain_backfill_unchanged(self):
        """无 suppressed 的普通 Caused by 链行为不变（v1.4.0 用例语义保持）。"""
        chain = ptb._java_struct(TestJavaSharedFrames.SHARED_SAMPLE)
        shared = [f["loc"] for f in chain[1]["frames"] if f.get("shared")]
        self.assertEqual(shared, ["Service.java:20", "App.java:8"])


class TestProseAfterTracebackHeader(unittest.TestCase):
    def test_prose_lines_not_parsed_as_exception(self):
        """v1.3.0 登记的已知边界：Traceback 头后跟普通文本段落，
        正文行不能被列 0 兜底当异常行、更不能标根因。"""
        text = (
            'Traceback (most recent call last):\n'
            'This is a plain sentence about the error.\n'
            'Another line here.\n'
        )
        out, _ = parse_text(text)
        self.assertIn("没有解析出异常块", out)
        self.assertNotIn("plain sentence", out)
        self.assertNotIn("根因", out)


REPO_DIR = TESTS_DIR.parent.parent
README_MD = REPO_DIR / "README.md"
HAS_README = README_MD.exists()


@unittest.skipUnless(HAS_README, "README.md 不在仓库根（技能目录被单独复制时跳过）")
class TestDocConsistency(unittest.TestCase):
    """文档一致性防回归：v1.4.0 曾出现 openai.yaml 停在 1.3.0/34 用例、
    安全类目数 5/6/7 三处打架、README 相对链接全断。这组用例把
    "文档与实现同步"变成可执行约束，改版本/加测试/动结构时必须同步。"""

    def _skill(self):
        return (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")

    def _readme(self):
        return README_MD.read_text(encoding="utf-8")

    def test_versions_consistent(self):
        """SKILL.md / CHANGELOG / openai.yaml / README 徽章 四方版本号必须一致。"""
        v = re.search(r"^version:\s*(\S+)", self._skill(), re.M).group(1)
        self.assertIn(f"## [v{v}]", (SKILL_DIR / "CHANGELOG.md").read_text(encoding="utf-8"))
        self.assertIn(f'version: "{v}"', (SKILL_DIR / "agents" / "openai.yaml").read_text(encoding="utf-8"))
        self.assertIn(f"版本-v{v}", self._readme())

    def test_test_count_consistent(self):
        """README 徽章 / SKILL.md / README 目录注释 / openai.yaml 的用例数 = 实际测试数。"""
        n = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]).countTestCases()
        readme = self._readme()
        self.assertEqual(int(re.search(r"tests-(\d+)%20passed", readme).group(1)), n)
        self.assertEqual(int(re.search(r"回归测试（(\d+) 用例", self._skill()).group(1)), n)
        self.assertEqual(int(re.search(r"回归测试套件（(\d+) 用例", readme).group(1)), n)
        self.assertEqual(int(re.search(r"(\d+) 用例回归测试", (SKILL_DIR / "agents" / "openai.yaml").read_text(encoding="utf-8")).group(1)), n)

    def test_security_category_count_consistent(self):
        """安全清单实际核查类目数（含 - [ ] 勾选项的小节）必须与 SKILL.md / README 表述一致。"""
        sec = (SKILL_DIR / "references" / "security-checklist.md").read_text(encoding="utf-8")
        sections = re.split(r"^## ", sec, flags=re.M)[1:]
        n = sum(1 for s in sections if "- [ ]" in s)
        self.assertGreaterEqual(n, 6)
        self.assertIn(f"安全检查项 {n} 类", self._skill())
        self.assertIn(f"{n} 类安全核查项", self._readme())

    def test_readme_relative_links_exist(self):
        """README 里所有 ./ 开头的相对链接目标必须真实存在。"""
        targets = re.findall(r"\]\((\./[^)#]+)\)", self._readme())
        self.assertGreaterEqual(len(targets), 3)
        for t in targets:
            self.assertTrue((REPO_DIR / t).exists(), f"README 链接目标不存在: {t}")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    unittest.main(verbosity=2)
