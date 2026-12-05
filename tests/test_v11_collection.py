"""Offline static proof challenges; no candidate module is imported."""
import difflib
from unittest import TestCase

from scripts.matrix110 import v11_collection as c


def diff(path, old, new):
    before = old or b""
    after = new or b""
    old_oid = c.blob(before) if old is not None else "0" * 40
    new_oid = c.blob(after) if new is not None else "0" * 40
    prefix = f"diff --git a/{path} b/{path}\n"
    mode = ""
    if old is None:
        prefix += "new file mode 100644\n"
    elif new is None:
        prefix += "deleted file mode 100644\n"
    else:
        mode = " 100644"
    prefix += f"index {old_oid[:7]}..{new_oid[:7]}{mode}\n"
    hunks = difflib.diff_bytes(
        difflib.unified_diff, before.splitlines(keepends=True),
        after.splitlines(keepends=True),
        fromfile=b"/dev/null" if old is None else ("a/" + path).encode(),
        tofile=b"/dev/null" if new is None else ("b/" + path).encode())
    return prefix.encode() + b"".join(
        line if line.endswith(b"\n") else line + b"\n" + c.EOF_MARKER
        for line in hunks)


class StaticCollectionTests(TestCase):
    def setUp(self):
        self.path = "src/pkg/service.py"
        self.old = b"def run():\n    if True:\n        return 1\n    return 0\n"
        self.bad = b"def run():\n    if True:\n       return 1\n      return 0\n"
        self.files = {
            "src/pkg/__init__.py": b"",
            self.path: self.old,
            "src/pkg/unused.py": b"def unused():\n    return 2\n",
            "tests/test_service.py": b"from pkg.service import run\n\ndef test_run():\n    assert run() == 1\n",
        }

    def test_required_indentation_error(self):
        self.assertEqual(c.prove(self.files, diff(self.path, self.old, self.bad)),
                         ("lexical_error", self.path, 4))

    def test_required_deleted_or_emptied_module(self):
        self.assertEqual(c.prove(self.files, diff(self.path, self.old, None)),
                         ("deleted_module", self.path, 0))
        self.assertEqual(c.prove(self.files, diff(self.path, self.old, b"")),
                         ("empty_module", self.path, 0))

    def test_invalid_new_module_reached_through_leading_import(self):
        activity = "src/pkg/activity.py"
        patch = diff(self.path, self.old, b"from .activity import action\n\n" + self.old)
        patch += diff(activity, None, b"def action():\n    \\\"\\\"\\\"broken\\\"\\\"\\\"\n")
        witness = c.prove(self.files, patch)
        self.assertEqual(witness, ("lexical_error", activity, 2))

    def test_valid_logic_failure_is_not_collection_proof(self):
        with self.assertRaises(c.Unproved):
            c.prove(self.files, diff(self.path, self.old, self.old.replace(b"return 1", b"return 2")))

    def test_unused_invalid_module_not_proved(self):
        other = "src/pkg/unused.py"
        with self.assertRaisesRegex(c.Unproved, "no broken module required"):
            c.prove(self.files, diff(other, self.files[other], self.bad))

    def test_empty_module_plain_import_not_proved(self):
        self.files["tests/test_service.py"] = b"import pkg.service\n"
        with self.assertRaisesRegex(c.Unproved, "no broken module required"):
            c.prove(self.files, diff(self.path, self.old, b""))

    def test_conditional_import_not_proved(self):
        self.files["tests/test_service.py"] = b"if False:\n    from pkg.service import run\n"
        with self.assertRaisesRegex(c.Unproved, "no broken module required"):
            c.prove(self.files, diff(self.path, self.old, self.bad))

    def test_competing_executable_change_fails_closed(self):
        other = "src/pkg/unused.py"
        patch = diff(self.path, self.old, self.bad)
        patch += diff(other, self.files[other], b"raise RuntimeError('not executed')\n")
        with self.assertRaisesRegex(c.Unproved, "changed executable source"):
            c.prove(self.files, patch)

    def test_package_init_change_fails_closed(self):
        path = "src/pkg/__init__.py"
        patch = diff(self.path, self.old, self.bad)
        patch += diff(path, b"", b"pass\n")
        with self.assertRaises(c.Unproved):
            c.prove(self.files, patch)

    def test_untrusted_or_unbound_patch_rejected(self):
        patch = diff(self.path, self.old, self.bad)
        candidates = (
            patch.replace(b"index " + c.blob(self.old)[:7].encode(), b"index fffffff", 1),
            patch.replace(c.blob(self.bad)[:7].encode(), b"fffffff", 1),
            patch.replace(b"src/pkg/service.py", b"src/../pkg/service.py"),
            patch.replace(b"@@ -1,4 +1,4 @@", b"@@ -2,4 +1,4 @@"),
            patch + patch,
            patch + b"unexpected trailing content\n",
        )
        for bad in candidates:
            with self.subTest(patch=bad), self.assertRaises(c.Unproved):
                c.prove(self.files, bad)

    def test_nonleading_import_not_proved(self):
        self.files["tests/test_service.py"] = b"value = 1\nfrom pkg.service import run\n"
        with self.assertRaisesRegex(c.Unproved, "no broken module required"):
            c.prove(self.files, diff(self.path, self.old, self.bad))

    def test_new_top_level_shadow_module_rejected(self):
        patch = diff(self.path, self.old, self.bad)
        patch += diff("src/unittest.py", None, self.bad)
        with self.assertRaisesRegex(c.Unproved, "new top-level"):
            c.prove(self.files, patch)

    def test_eof_marker_exact_reconstruction(self):
        for old, new in (
            (self.old, self.bad.rstrip(b"\n")),
            (self.old.rstrip(b"\n"), self.bad),
            (self.old.rstrip(b"\n"), self.bad.rstrip(b"\n")),
            (self.old.rstrip(b"\n"), self.old.replace(b"return 1", b"return 2").rstrip(b"\n")),
            (self.old, self.old.rstrip(b"\n")),
            (None, self.bad.rstrip(b"\n")),
            (self.old.rstrip(b"\n"), None),
        ):
            files = dict(self.files)
            if old is None:
                del files[self.path]
            else:
                files[self.path] = old
            patch = diff(self.path, old, new)
            with self.subTest(old=old, new=new):
                self.assertIn(c.EOF_MARKER, patch)
                after, changed = c.replay(files, patch)
                self.assertEqual(changed, {self.path})
                self.assertEqual(after.get(self.path), new)

    def test_eof_marker_misplacement_fails_closed(self):
        patch = diff(self.path, self.old, self.bad.rstrip(b"\n"))
        for invalid in (
            patch.replace(c.EOF_MARKER, b""),
            patch.replace(c.EOF_MARKER, c.EOF_MARKER * 2),
            patch.replace(c.EOF_MARKER, b"").replace(
                b"+       return 1\n", b"+       return 1\n" + c.EOF_MARKER),
            patch.replace(c.EOF_MARKER, b"") + c.EOF_MARKER + b"trailing\n",
            patch.rstrip(b"\n"),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(c.Unproved):
                c.replay(self.files, invalid)

    def test_dormant_function_body_after_broken_import(self):
        activity = "src/pkg/activity.py"
        bad = b"def action():\n    \\\"\\\"\\\"broken\\\"\\\"\\\""
        changed = b"from .activity import action\n\n" + self.old.replace(
            b"return 1", b"return action()")
        patch = diff(self.path, self.old, changed) + diff(activity, None, bad)
        self.assertEqual(c.prove(self.files, patch), ("lexical_error", activity, 2))

    def test_body_change_without_own_broken_import_stays_hold(self):
        unused = "src/pkg/unused.py"
        patch = diff(self.path, self.old, self.bad)
        patch += diff(unused, self.files[unused], b"def unused():\n    return 5\n")
        with self.assertRaisesRegex(c.Unproved, "changed executable source"):
            c.prove(self.files, patch)

    def test_changed_header_or_module_statement_stays_hold(self):
        activity = "src/pkg/activity.py"
        bad = b"def action():\n    \\\"\\\"\\\"broken\\\"\\\"\\\""
        for changed in (
            b"from .activity import action\n\n" + self.old.replace(b"def run():", b"def run(x=1):"),
            b"from .activity import action\n\n@action()\n" + self.old,
            b"from .activity import action\n\nvalue = 1\n" + self.old,
            b"value = 1\nfrom .activity import action\n\n" + self.old,
        ):
            patch = diff(self.path, self.old, changed) + diff(activity, None, bad)
            with self.subTest(changed=changed), self.assertRaises(c.Unproved):
                c.prove(self.files, patch)


    def misplaced_patch(self, *, new_path="src/pkg/pkg/activity.py",
                        init=b"from .service import run\n",
                        sibling=None, addition=b"def action():\n    return 1\n"):
        if sibling is None:
            sibling = b"from .activity import action\n\n" + self.old.replace(
                b"return 1", b"return action()")
        return (diff("src/pkg/__init__.py", self.files["src/pkg/__init__.py"], init)
                + diff(self.path, self.old, sibling)
                + diff(new_path, None, addition))

    def test_misplaced_module_proven(self):
        self.assertEqual(c.prove(self.files, self.misplaced_patch()),
                         ("misplaced_module", "src/pkg/activity.py", 0))

    def test_misplaced_module_ambiguity_rejected(self):
        for patch in (
            self.misplaced_patch(new_path="src/pkg/activity.py"),
            self.misplaced_patch(init=b"from .unused import unused\n"),
            self.misplaced_patch(init=b"from .service import run\nx = 1\n"),
            self.misplaced_patch(sibling=b"x = 1\nfrom .activity import action\n" + self.old),
            self.misplaced_patch(sibling=b"from .activity import action\n" +
                                 self.old.replace(b"def run():", b"def run(x=1):")),
            self.misplaced_patch(addition=b"def action(x=print('not executed')):\n    return 1\n"),
            self.misplaced_patch() + diff("src/pkg/unused.py", self.files["src/pkg/unused.py"],
                                          b"def unused():\n    return 3\n"),
            self.misplaced_patch() + diff("src/pkg/activity.py", None, b"def action():\n    return 1\n"),
        ):
            with self.subTest(patch=patch), self.assertRaises(c.Unproved):
                c.prove(self.files, patch)
        for extra in ("src/pkg/activity/__init__.py", "src/pkg/pkg/__init__.py"):
            files = {**self.files, extra: b""}
            with self.assertRaises(c.Unproved):
                c.prove(files, self.misplaced_patch())
        files = {**self.files, "tests/test_service.py": b"if False:\n    import pkg.service\n"}
        with self.assertRaises(c.Unproved):
            c.prove(files, self.misplaced_patch())

    def test_invalid_package_initialiser_precedes_changed_descendants(self):
        init = "src/pkg/__init__.py"
        command = b"PYTHONPATH=src python3 -m unittest discover -s tests -v\n"
        patch = diff(init, self.files[init], command)
        patch += diff(self.path, self.old, b"raise RuntimeError('not executed')\n")
        self.assertEqual(c.prove(self.files, patch),
                         ("invalid_package_initialiser", init, 1))
        for files, candidate in (
            ({**self.files, "tests/test_service.py": b"if False:\n    import pkg.service\n"}, patch),
            (self.files, patch + diff("src/pkg.py", None, b"pass\n")),
            (self.files, patch + diff("src/other.py", None, b"pass\n")),
            (self.files, patch + diff("src/pkg/new.py", None, b"pass\n")),
            (self.files, diff(init, self.files[init], b"invalid python\n")),
            (self.files, diff(init, self.files[init], b"pass\n")),
        ):
            with self.subTest(candidate=candidate), self.assertRaises(c.Unproved):
                c.prove(files, candidate)

    def test_nested_missing_module_direct_import(self):
        path = "src/pkg/src/pkg/activity.py"
        changed = b"from pkg.activity import action\n" + self.old.replace(
            b"return 1", b"return action()")
        new = b"def action():\n    return 1\n"
        patch = diff(self.path, self.old, changed) + diff(path, None, new)
        self.assertEqual(c.prove(self.files, patch),
                         ("misplaced_module", "src/pkg/activity.py", 0))
        for files, candidate in (
            ({**self.files, "tests/test_service.py": b"if False:\n    import pkg.service\n"}, patch),
            ({**self.files, "src/pkg/activity.py": new}, patch),
            ({**self.files, "src/pkg/activity/__init__.py": b""}, patch),
            ({**self.files, "src/pkg.py": b""}, patch),
            (self.files, patch + diff("src/pkg/unused.py", self.files["src/pkg/unused.py"], b"raise RuntimeError()\n")),
            (self.files, diff(self.path, self.old, b"x = 1\n" + changed) + diff(path, None, new)),
            (self.files, diff(self.path, self.old, changed) + diff(path, None, b"print('not inert')\n")),
        ):
            with self.subTest(candidate=candidate), self.assertRaises(c.Unproved):
                c.prove(files, candidate)
