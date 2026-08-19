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
"""
import importlib.util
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
    """Detect format (or force one) and run the matching parser; return output str + kind."""
    kind = kind or ptb.detect(text)
    if kind == "python":
        return "\n".join(ptb.parse_python(text)), kind
    return "\n".join(ptb.parse_java(text)), kind


def run_script(text):
    """Run the script as a subprocess (black-box): stdin -> stdout/stderr + exit code."""
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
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


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    unittest.main(verbosity=2)
