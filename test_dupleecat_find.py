# SPDX-License-Identifier: GPL-3.0-or-later
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

import dupleecat_find as d
import dupleecat_i18n as i18n

# Pin the language so output assertions do not depend on the host locale.
os.environ["DUPLEECAT_LANG"] = "en"


class DupleecatFindTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, data: bytes):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
        return p

    def run_json(self, *extra, rc=0):
        buf = io.StringIO()
        with redirect_stdout(buf):
            got = d.main([self.root, "--json", "-q", *extra])
        self.assertEqual(got, rc)
        return [sorted(g["files"]) for g in json.loads(buf.getvalue())]

    def test_basic_duplicates(self):
        a = self.write("a.txt", b"hello")
        b = self.write("sub/b.txt", b"hello")
        self.write("c.txt", b"world")          # same size, different content
        self.assertEqual(self.run_json(), [sorted([a, b])])

    def test_same_prefix_and_suffix_different_middle(self):
        size = 3 * d.PARTIAL
        x = bytearray(b"x" * size)
        y = bytearray(x)
        y[size // 2] = ord("y")
        self.write("x", bytes(x))
        self.write("y", bytes(y))
        self.assertEqual(self.run_json(), [])
        self.assertEqual(self.run_json("--verify"), [])

    def test_large_duplicates(self):
        data = os.urandom(2 * d.CHUNK + 123)
        a = self.write("big1", data)
        b = self.write("deep/er/big2", data)
        self.assertEqual(self.run_json("--verify"), [sorted([a, b])])

    def test_empty_files_skipped_by_default(self):
        e1 = self.write("e1", b"")
        e2 = self.write("e2", b"")
        self.assertEqual(self.run_json(), [])
        self.assertEqual(self.run_json("--include-empty"), [sorted([e1, e2])])

    def test_hardlinks_and_symlinks_not_duplicates(self):
        a = self.write("a", b"data")
        os.link(a, os.path.join(self.root, "hard"))
        os.symlink(a, os.path.join(self.root, "sym"))
        self.assertEqual(self.run_json(), [])

    def test_symlinked_dir_not_followed(self):
        a = self.write("dir/a", b"data")
        os.symlink(os.path.join(self.root, "dir"), os.path.join(self.root, "loop"))
        os.symlink(self.root, os.path.join(self.root, "dir", "up"))
        self.assertEqual(self.run_json(), [])
        b = self.write("b", b"data")
        self.assertEqual(self.run_json(), [sorted([a, b])])

    def test_hidden_and_exclude(self):
        a = self.write("a", b"same")
        self.write(".hidden/b", b"same")
        self.write("node_modules/c", b"same")
        self.assertEqual(len(self.run_json()[0]), 3)
        self.assertEqual(self.run_json("--no-hidden", "-x", "node_modules"), [])
        self.assertEqual(self.run_json("-x", ".hidden", "-x", "node_modules"), [])
        self.assertEqual(len(self.run_json("-x", "*/node_modules")[0]), 2)
        _ = a

    def test_size_filters(self):
        self.write("s1", b"ab")
        self.write("s2", b"ab")
        l1 = self.write("l1", b"z" * 2048)
        l2 = self.write("l2", b"z" * 2048)
        self.assertEqual(self.run_json("--min-size", "1K"), [sorted([l1, l2])])
        self.assertEqual(len(self.run_json("--max-size", "100")), 1)

    def test_unreadable_file_reported_not_fatal(self):
        if os.geteuid() == 0:
            self.skipTest("root can read every file")
        a = self.write("a", b"same")
        b = self.write("b", b"same")
        c = self.write("c", b"same")
        os.chmod(c, 0)
        try:
            self.assertEqual(self.run_json(rc=1), [sorted([a, b])])
        finally:
            os.chmod(c, 0o644)

    def test_overlapping_roots(self):
        a = self.write("a", b"q")
        b = self.write("sub/b", b"q")
        buf = io.StringIO()
        with redirect_stdout(buf):
            d.main([self.root, os.path.join(self.root, "sub"), "--json", "-q"])
        groups = json.loads(buf.getvalue())
        self.assertEqual([sorted(g["files"]) for g in groups], [sorted([a, b])])

    def test_text_output_and_order(self):
        self.write("s1", b"a")
        self.write("s2", b"a")
        self.write("b1", b"b" * 100)
        self.write("b2", b"b" * 100)
        buf = io.StringIO()
        with redirect_stdout(buf):
            d.main([self.root, "-q"])
        out = buf.getvalue()
        self.assertLess(out.index("b1"), out.index("s1"))   # largest reclaimable space first
        self.assertIn("Total — groups: 2, files: 4", out)

    def test_non_utf8_names(self):
        root = os.fsencode(self.root)
        for n in (b"a\xff", b"b\xfe"):
            with open(os.path.join(root, n), "wb") as f:
                f.write(b"same")
        files = self.run_json()[0]
        self.assertEqual(sorted(os.path.basename(f) for f in files), ["a\\xff", "b\\xfe"])
        buf = io.StringIO()
        with redirect_stdout(buf):
            d.main([self.root, "-q"])
        self.assertIn("a\\xff", buf.getvalue())

    def test_null_output_raw_bytes(self):
        import subprocess, sys
        root = os.fsencode(self.root)
        for n in (b"a\xff", b"b"):
            with open(os.path.join(root, n), "wb") as f:
                f.write(b"same")
        out = subprocess.run([sys.executable, d.__file__, "-0", "-q", self.root],
                             capture_output=True, check=True).stdout
        paths = [p for p in out.split(b"\0") if p]
        self.assertEqual(sorted(paths), sorted(os.path.join(root, n) for n in (b"a\xff", b"b")))
        self.assertTrue(out.endswith(b"\0\0"))

    def test_exclude_trailing_slash_and_relative(self):
        self.write("sub/a", b"same")
        self.write("sub/b", b"same")
        self.assertEqual(self.run_json("-x", os.path.join(self.root, "sub") + "/"), [])
        cwd = os.getcwd()
        os.chdir(self.root)
        try:
            self.assertEqual(self.run_json("-x", "./sub"), [])
            self.assertEqual(self.run_json("-x", "sub/"), [])
        finally:
            os.chdir(cwd)

    def test_include_empty_respects_min_size(self):
        self.write("e1", b"")
        self.write("e2", b"")
        self.write("s1", b"abc")
        self.write("s2", b"abc")
        self.assertEqual(len(self.run_json("--include-empty")), 2)
        self.assertEqual(self.run_json("--include-empty", "--min-size", "10"), [])

    def test_exit_codes(self):
        import subprocess, sys
        self.write("a", b"x")
        run = lambda *a: subprocess.run([sys.executable, d.__file__, "-q", *a],
                                        capture_output=True)
        self.assertEqual(run(self.root).returncode, 0)
        r = run(os.path.join(self.root, "missing"))
        self.assertEqual(r.returncode, 1)
        self.assertIn(b"missing", r.stderr)
        r = subprocess.run(f"{sys.executable} {d.__file__} -q {self.root} | true",
                           shell=True, capture_output=True)
        self.assertNotIn(b"Exception ignored", r.stderr)
        self.assertEqual(run("--max-size", "infK").returncode, 2)

    def test_version(self):
        import subprocess, sys
        for flag in ("-v", "--version"):
            r = subprocess.run([sys.executable, d.__file__, flag],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0)
            self.assertEqual(r.stdout.strip(), f"dupleecat-find {d.__version__}")

    def test_parse_size(self):
        self.assertEqual(d.parse_size("10"), 10)
        self.assertEqual(d.parse_size("1k"), 1024)
        self.assertEqual(d.parse_size("1KB"), 1024)
        self.assertEqual(d.parse_size("2MiB"), 2 * 1024**2)
        self.assertEqual(d.parse_size("1.5G"), int(1.5 * 1024**3))


class I18nTest(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("en")

    def test_detect_language(self):
        det = i18n.detect_language
        self.assertEqual(det({"LANG": "tr_TR.UTF-8"}), "tr")
        self.assertEqual(det({"LC_ALL": "de_DE.UTF-8", "LANG": "tr_TR.UTF-8"}), "de")
        self.assertEqual(det({"LANG": "fr_FR@euro"}), "fr")
        self.assertEqual(det({"LANG": "en_US.UTF-8", "LANGUAGE": "es:de"}), "es")
        self.assertEqual(det({"LANG": "C", "LANGUAGE": "de"}), "en")
        self.assertEqual(det({"LANG": "ja_JP.UTF-8"}), "en")      # unsupported -> English
        self.assertEqual(det({}), "en")
        self.assertEqual(det({}, extra=["de-DE"]), "de")          # e.g. Qt UI languages
        self.assertEqual(det({"LANG": "tr_TR", "DUPLEECAT_LANG": "es"}), "es")

    def test_catalog_complete_and_consistent(self):
        import string
        fields = lambda t: {f for _, f, _, _ in string.Formatter().parse(t) if f}
        for en, tr in i18n.MESSAGES.items():
            self.assertEqual(set(tr), set(i18n.LANGUAGES) - {"en"}, en)
            for lang, text in tr.items():
                self.assertTrue(text.strip(), (lang, en))
                self.assertEqual(fields(text), fields(en), (lang, en))

    def test_every_gui_and_cli_string_is_in_catalog(self):
        import ast
        here = os.path.dirname(os.path.abspath(d.__file__))
        for name in ("dupleecat_find.py", "gui.py"):
            with open(os.path.join(here, name), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id == "_" and node.args
                        and isinstance(node.args[0], ast.Constant)):
                    self.assertIn(node.args[0].value, i18n.MESSAGES, name)

    def test_translation_and_fallback(self):
        i18n.set_language("tr")
        self.assertEqual(i18n._("Stop"), "Durdur")
        self.assertEqual(i18n._("not in the catalog"), "not in the catalog")
        i18n.set_language("xx")
        self.assertEqual(i18n._("Stop"), "Stop")

    def test_cli_follows_environment(self):
        import subprocess, sys
        with tempfile.TemporaryDirectory() as t:
            env = {**os.environ, "DUPLEECAT_LANG": "tr"}
            r = subprocess.run([sys.executable, d.__file__, t], capture_output=True,
                               text=True, env=env)
            self.assertIn("Toplam: 0 grup", r.stdout)
            env = {k: v for k, v in os.environ.items() if k != "DUPLEECAT_LANG"}
            env.update(LANG="de_DE.UTF-8", LC_ALL="", LANGUAGE="")
            r = subprocess.run([sys.executable, d.__file__, "--help"], capture_output=True,
                               text=True, env=env)
            self.assertIn("Verwendung:", r.stdout)


if __name__ == "__main__":
    unittest.main()
