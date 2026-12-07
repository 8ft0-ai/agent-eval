"""Deterministic, source-only proof of a candidate-induced collection failure.

Only a narrow, provable class is accepted. Reconstruct regular Python files
from the immutable runner's Git blobs and exact unified-diff hunks. Never
import, execute or write candidate source in the privileged controller.
The independent grader's original ungradeable result remains unchanged.
"""
import ast
from hashlib import sha1, sha256
import json
import re
import subprocess

from scripts.matrix110 import v11_registration as reg
from scripts.matrix110 import v10_reviewed_batch as v10
from scripts.matrix110 import v11_nochange as nc
from scripts.matrix110 import v11_patch_rejection as pr

PY_PATH = rb"src/(?:[A-Za-z_][A-Za-z0-9_]*/)*[A-Za-z_][A-Za-z0-9_]*\.py"
DIFF = re.compile(rb"diff --git a/(" + PY_PATH + rb") b/(" + PY_PATH + rb")\n")
INDEX = re.compile(rb"index ([0-9a-f]{7,40})\.\.([0-9a-f]{7,40})(?: 100644)?\n")
HUNK = re.compile(rb"@@ -([0-9]+)(?:,([0-9]+))? \+([0-9]+)(?:,([0-9]+))? @@(?: [^\n]*)?\n")
MAX_FIXTURE = 1024 * 1024


class Unproved(ValueError):
    """Evidence does not establish the supported deterministic failure class."""


def require(condition, reason):
    if not condition:
        raise Unproved(reason)


def digest(raw):
    return sha256(raw).hexdigest()


def blob(raw):
    return sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def frozen_fixture(m, task):
    """Read exact Git objects, not mutable working-tree fixture files."""
    require(task in m.TASKS, "unknown frozen task")
    base = "tasks/engineering/" + task.replace(".", "/") + "/"
    prefixes = (base + "repo_before/src", base + "repo_before/tests",
                base + "visible_tests")
    def git(*args):
        p = subprocess.run(["git", "--no-replace-objects", *args], cwd=m.ROOT,
                           capture_output=True, timeout=20)
        require(p.returncode == 0, "frozen fixture unavailable")
        return p.stdout
    listing = git("ls-tree", "-r", "-z", reg.RUNNER, "--", *prefixes)
    files, total = {}, 0
    entries = listing.rstrip(b"\0").split(b"\0")
    require(listing and len(entries) <= 100, "unexpected frozen fixture census")
    for entry in entries:
        metadata, path = entry.split(b"\t", 1)
        mode, kind, oid = metadata.decode("ascii").split()
        name = path.decode("ascii")
        require(mode in {"100644", "100755"} and kind == "blob"
                and name.startswith(base), "nonregular frozen fixture")
        relative = name[len(base):]
        if relative.startswith("repo_before/"):
            relative = relative[len("repo_before/"):]
        # No native/bytecode source loader can compete with a Python module.
        require(not relative.startswith("src/") or relative.endswith(".py"),
                "unsupported frozen source file")
        if not relative.endswith(".py"):
            continue
        require(relative not in files, "duplicate frozen fixture path")
        data = git("cat-file", "blob", oid)
        total += len(data)
        require(total <= MAX_FIXTURE and blob(data) == oid, "fixture blob mismatch or size")
        files[relative] = data
    return files


EOF_MARKER = b"\\ No newline at end of file\n"


def lines(raw):
    require(b"\r" not in raw and b"\0" not in raw, "unsupported line encoding")
    parts = raw.split(b"\n")
    return [line + b"\n" for line in parts[:-1]] + ([parts[-1]] if parts[-1] else [])


def replay(files, raw):
    """Reconstruct only exact, ordinary source hunks; no filesystem writes.

    Full old/new blob prefixes, hunk coordinates, context, counts, mode and
    complete patch consumption must agree. Unsupported Git forms fail closed.
    """
    require(pr.prevalidation_reason(raw) is None, "frozen prevalidation rejected patch")
    require(raw.endswith(b"\n"), "unterminated patch transport")
    patch = lines(raw)
    after, changed, pos = dict(files), set(), 0
    while pos < len(patch):
        header = DIFF.fullmatch(patch[pos])
        require(header is not None and header[1] == header[2], "unsupported diff header")
        path = header[1].decode("ascii")
        require(path not in changed and len(changed) < 30, "duplicate or excessive source files")
        changed.add(path)
        pos += 1
        require(pos < len(patch), "missing diff metadata")
        new = patch[pos] == b"new file mode 100644\n"
        deleted = patch[pos] == b"deleted file mode 100644\n"
        if new or deleted:
            pos += 1
        require(pos + 2 < len(patch), "truncated diff metadata")
        index = INDEX.fullmatch(patch[pos])
        require(index is not None, "missing ordinary blob index")
        require((path not in files) == new, "unexpected old file presence")
        original = files.get(path, b"")
        require((index[1] == b"0" * len(index[1]) if new
                 else blob(original).startswith(index[1].decode("ascii"))),
                "old blob mismatch")
        require(patch[pos + 1] == (b"--- /dev/null\n" if new else b"--- a/" + header[1] + b"\n")
                and patch[pos + 2] == (b"+++ /dev/null\n" if deleted else b"+++ b/" + header[1] + b"\n"),
                "unsupported source path metadata")
        pos += 3
        old, out, cursor, count = lines(original), [], 0, 0
        new_eof = False
        while pos < len(patch) and not patch[pos].startswith(b"diff --git "):
            hunk = HUNK.fullmatch(patch[pos])
            require(hunk is not None, "unsupported hunk")
            count += 1
            old_start, old_count, new_start, new_count = (
                int(hunk[1]), int(hunk[2] or b"1"), int(hunk[3]), int(hunk[4] or b"1"))
            oi = old_start - 1 if old_count else old_start
            ni = new_start - 1 if new_count else new_start
            require(cursor <= oi <= len(old) and 0 <= old_count <= len(old) - oi,
                    "old hunk coordinates invalid")
            require(not new_eof or oi == cursor, "source after new EOF")
            out.extend(old[cursor:oi])
            cursor = oi
            require(ni == len(out), "new hunk coordinates invalid")
            pos += 1
            a = b = 0
            while a < old_count or b < new_count:
                require(pos < len(patch), "truncated hunk")
                line = patch[pos]
                prefix, content = line[:1], line[1:]
                require(prefix in (b" ", b"+", b"-"), "unsupported hunk line")
                pos += 1
                marker = pos < len(patch) and patch[pos] == EOF_MARKER
                if marker:
                    # A marker belongs to the immediately preceding hunk line
                    # and removes its synthetic transport newline.
                    require(content.endswith(b"\n") and len(content) > 1,
                            "invalid EOF marker payload")
                    content = content[:-1]
                    pos += 1
                if prefix in (b" ", b"-"):
                    require(a < old_count and cursor < len(old) and old[cursor] == content,
                            "old hunk content mismatch")
                    require(not marker or cursor == len(old) - 1, "old EOF marker before end")
                    a += 1
                    cursor += 1
                if prefix in (b" ", b"+"):
                    require(b < new_count and not new_eof, "new hunk count or EOF mismatch")
                    b += 1
                    out.append(content)
                    new_eof = marker
        require(count > 0, "empty patch section")
        require(not new_eof or cursor == len(old), "source after new EOF")
        out.extend(old[cursor:])
        require(all(line.endswith(b"\n") for line in out[:-1]), "source after unterminated line")
        result = b"".join(out)
        require(result != original, "no actual source change")
        if deleted:
            require(not result and index[2] == b"0" * len(index[2]), "invalid deletion")
            del after[path]
        else:
            require(blob(result).startswith(index[2].decode("ascii")), "new blob mismatch")
            after[path] = result
    require(changed, "no candidate changes")
    return after, changed


def tree(raw):
    # Avoid alternate codecs, and compile text without executing the code
    # object. Lexical errors below are stable across the frozen grader's
    # Python 3.13 and the controller's Python 3.12/3.13.
    require(len(raw) <= MAX_FIXTURE and not re.search(rb"coding[=:]", b"\n".join(raw.splitlines()[:2])),
            "unsupported source encoding or size")
    text = raw.decode("utf-8")
    compile(text, "<source>", "exec", dont_inherit=True)
    return ast.parse(text)


def module_name(path):
    require(re.fullmatch(PY_PATH, path.encode("ascii")) is not None, "unsupported module path")
    name = path[4:-3].replace("/", ".")
    return name[:-9] if name.endswith(".__init__") else name


def leading_imports(t):
    result = []
    for i, node in enumerate(t.body):
        if i == 0 and isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            continue
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            break
        result.append(node)
    return result


def targets(node, module, package):
    if isinstance(node, ast.Import):
        return [(a.name, ()) for a in node.names]
    if not isinstance(node, ast.ImportFrom) or not node.module:
        return []
    name = node.module
    if node.level:
        parent = module.split(".") if package else module.split(".")[:-1]
        require(node.level <= len(parent), "relative import outside fixture")
        name = ".".join(parent[:len(parent) - node.level + 1] + [name])
    return [(name, tuple(a.name for a in node.names))]


def empty_module(t):
    return all(isinstance(n, ast.Pass) or
               (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)
                and isinstance(n.value.value, str)) for n in t.body)


def same_function_header(old, new):
    """Only dormant function bodies may differ; headers are unchanged."""
    if not isinstance(old, (ast.FunctionDef, ast.AsyncFunctionDef)) or type(old) is not type(new):
        return False
    fields = [f for f in old._fields if f != "body"]
    def signature(node):
        return tuple(ast.dump(value) if isinstance(value, ast.AST) else
                     tuple(ast.dump(x) if isinstance(x, ast.AST) else x for x in value)
                     if isinstance(value, list) else value
                     for value in (getattr(node, f) for f in fields))
    return signature(old) == signature(new)


def prove_misplaced_module(files, after, changed):
    """Prove an unconditional import of an absent sibling in a regular package.

    A new, inert module is one directory too deep, with no corresponding
    sibling file or package. Permit only docstring-only frozen initialisers
    with added leading relative imports, and original module headers/bodies
    with leading relative imports plus dormant function-body edits. Never
    execute the candidate or infer failure from an arbitrary missing import.
    """
    sources = {p: b for p, b in files.items() if p.startswith("src/")}
    new = changed - set(sources)
    require(len(new) == 1 and changed <= set(after), "not a single misplaced addition")
    misplaced = next(iter(new))
    parts = misplaced.split("/")
    require(len(parts) >= 4 and parts[-2] == parts[-3]
            and parts[-1] != "__init__.py", "not a duplicated package directory")
    package = "/".join(parts[:-2])
    initialiser = package + "/__init__.py"
    sibling = package + "/" + parts[-1]
    target = module_name(sibling)
    require(initialiser in sources and initialiser in changed
            and sibling not in after
            and not any(p.startswith(sibling[:-3] + "/") for p in after)
            and not any(p.startswith("/".join(parts[:-1]) + "/") for p in sources),
            "missing sibling not established")
    # Every ancestor is an original regular package with inert initialisation.
    for i in range(2, len(parts)-1):
        parent = "/".join(parts[:i]) + "/__init__.py"
        require(parent in sources and empty_module(tree(sources[parent]))
                and (parent == initialiser or parent not in changed),
                "non-inert package ancestor")
    new_tree = tree(after[misplaced])
    require(new_tree.body and all(
        (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)
         and isinstance(n.value.value, str))
        or (isinstance(n, ast.FunctionDef) and not n.decorator_list
            and not n.args.defaults and not any(x is not None for x in n.args.kw_defaults)
            and n.returns is None and not getattr(n, "type_params", [])
            and all(a.annotation is None for a in
                    n.args.posonlyargs+n.args.args+n.args.kwonlyargs
                    + [a for a in (n.args.vararg,n.args.kwarg) if a is not None]))
        for n in new_tree.body), "non-inert misplaced source")
    affected = changed - new
    # Only immediate sibling modules and the package initialiser may change.
    require(all(p.rsplit("/", 1)[0] == package for p in affected),
            "unrelated changed module")
    def missing_import(node, path):
        return (isinstance(node, ast.ImportFrom) and node.level == 1
                and node.module == parts[-1][:-3]
                and targets(node, module_name(path), path == initialiser)
                    and all(name == target for name, _ in
                            targets(node, module_name(path), path == initialiser)))
    proven = set()
    for path in sorted(affected - {initialiser}):
        old, current = tree(sources[path]), tree(after[path])
        remaining, inserted = 0, False
        leading = {id(n) for n in leading_imports(current)}
        for node in current.body:
            if remaining < len(old.body) and ast.dump(node) == ast.dump(old.body[remaining]):
                remaining += 1
            elif inserted and remaining < len(old.body) and same_function_header(old.body[remaining], node):
                remaining += 1
            else:
                require(id(node) in leading and missing_import(node, path),
                        "unproved changed sibling import")
                inserted = True
        require(inserted and remaining == len(old.body), "unproved sibling source")
        proven.add(module_name(path))
    old, current = tree(sources[initialiser]), tree(after[initialiser])
    # The original initialiser must consist solely of a docstring (or empty).
    require(len(old.body) <= 1 and all(isinstance(n, ast.Expr)
            and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)
            for n in old.body), "non-inert original initialiser")
    require([ast.dump(n) for n in current.body[:len(old.body)]]
            == [ast.dump(n) for n in old.body], "changed initialiser prefix")
    inserted = current.body[len(old.body):]
    require(inserted and all(isinstance(n, ast.ImportFrom) and n.level == 1
            and n.module and all(name in proven | {target} for name, _ in
                                  targets(n, module_name(initialiser), True))
            for n in inserted), "unproved initialiser imports")
    # First added import must already fail, before any binding or later import.
    first = inserted[0]
    require(missing_import(first, initialiser)
            or all(name in proven for name, _ in targets(first, module_name(initialiser), True)),
            "unproved first initialiser import")
    # A frozen test must import the regular package or a submodule
    # unconditionally at collection, which first executes its initialiser.
    package_name = module_name(initialiser)
    for path, data in sorted(files.items()):
        if path.startswith(("tests/", "visible_tests/")) and path.rsplit("/",1)[-1].startswith("test_"):
            for node in leading_imports(tree(data)):
                for name, _ in targets(node, "", False):
                    if name == package_name or name.startswith(package_name + "."):
                        return ("misplaced_module", sibling, 0)
    raise Unproved("no frozen collection import of package")


def prove_nested_missing_module(files, after, changed):
    """Unconditional import of an absent sibling, with an inert misplaced module.

    Here the frozen package initialiser is unchanged. A single added module
    lies beneath a duplicated package/source path; changed sibling modules
    only insert the missing import and alter dormant function bodies.
    """
    sources = {p: b for p, b in files.items() if p.startswith("src/")}
    new = changed - set(sources)
    require(len(new) == 1 and changed <= set(after), "not a single misplaced addition")
    misplaced = next(iter(new))
    parts = misplaced.split("/")
    require(len(parts) == 5 and parts[0] == "src" and parts[2] == "src"
            and parts[1] == parts[3] and parts[-1] != "__init__.py",
            "not a duplicated source/package path")
    package = "/".join(parts[:2])
    initialiser = package + "/__init__.py"
    sibling = package + "/" + parts[-1]
    target = module_name(sibling)
    require(initialiser in sources and initialiser not in changed
            and empty_module(tree(sources[initialiser]))
            and package + ".py" not in after
            and sibling not in after
            and not any(p.startswith(sibling[:-3] + "/") for p in after)
            and not any(p.startswith(package + "/src/") for p in sources),
            "missing sibling not established")
    added = tree(after[misplaced])
    require(added.body and all(
        (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)
         and isinstance(n.value.value, str))
        or (isinstance(n, ast.FunctionDef) and not n.decorator_list
            and not n.args.defaults and not any(x is not None for x in n.args.kw_defaults)
            and n.returns is None and not getattr(n, "type_params", [])
            and all(a.annotation is None for a in
                    n.args.posonlyargs+n.args.args+n.args.kwonlyargs
                    + [a for a in (n.args.vararg,n.args.kwarg) if a is not None]))
        for n in added.body), "non-inert misplaced source")
    affected = changed - new
    require(affected and all(p in sources and p.rsplit("/", 1)[0] == package for p in affected),
            "unrelated changed module")
    proven = set()
    for path in sorted(affected):
        old, current = tree(sources[path]), tree(after[path])
        remaining, inserted = 0, False
        leading = {id(n) for n in leading_imports(current)}
        for node in current.body:
            if remaining < len(old.body) and ast.dump(node) == ast.dump(old.body[remaining]):
                remaining += 1
            elif inserted and remaining < len(old.body) and same_function_header(old.body[remaining], node):
                remaining += 1
            else:
                require(id(node) in leading and isinstance(node, ast.ImportFrom)
                        and targets(node, module_name(path), False)
                        and all(name == target for name, _ in targets(node, module_name(path), False)),
                        "unproved changed sibling import")
                inserted = True
        require(inserted and remaining == len(old.body), "unproved sibling source")
        proven.add(module_name(path))
    for path, raw in sorted(files.items()):
        if path.startswith(("tests/", "visible_tests/")) and path.rsplit("/", 1)[-1].startswith("test_"):
            for node in leading_imports(tree(raw)):
                for name, _ in targets(node, "", False):
                    if name in proven:
                        return ("misplaced_module", sibling, 0)
    raise Unproved("no frozen collection import of changed sibling")


# A narrow, version-stable witness for a shell test command accidentally
# replacing a required top-level package initialiser.
SHELL_TEST_COMMAND = re.compile(
    rb"PYTHONPATH=src[ ]+python3[ ]+-m[ ]+unittest[ ]+discover[ ]+-s[ ]+tests[ ]+-v\n?")


def prove_invalid_initialiser(files, after, changed, initialiser):
    """The package cannot load before any changed descendant can execute."""
    parts = initialiser.split("/")
    require(len(parts) == 3 and initialiser in files and initialiser in after,
            "not an existing top-level package")
    package = parts[1]
    prefix = "src/" + package + "/"
    require("src/" + package + ".py" not in files
            and "src/" + package + ".py" not in after
            and all(p.startswith(prefix) and p in files and p in after for p in changed),
            "competing module or unrelated source change")
    require(SHELL_TEST_COMMAND.fullmatch(after[initialiser]) is not None,
            "unsupported initialiser syntax witness")
    for p, raw in files.items():
        if p.startswith("src/"):
            tree(raw)
    try:
        tree(after[initialiser])
    except SyntaxError as exc:
        require(exc.msg == "invalid syntax" and exc.lineno == 1,
                "unsupported initialiser compiler error")
    else:
        raise Unproved("initialiser compiles")
    for p, raw in sorted(files.items()):
        if p.startswith(("tests/", "visible_tests/")) and p.rsplit("/", 1)[-1].startswith("test_"):
            for node in leading_imports(tree(raw)):
                for name, _ in targets(node, "", False):
                    if name == package or name.startswith(package + "."):
                        return ("invalid_package_initialiser", initialiser, 1)
    raise Unproved("no frozen collection import of invalid package")


def prove(files, raw):
    """Return a deterministic witness, or raise Unproved.

    Admissible changes are lexical failures, complete deletion/emptying of a
    non-package module, and otherwise identical modules with leading imports
    of a broken module inserted. Function-body edits are permitted only after
    a directly inserted, provably failing leading import. No new executable
    module-level statements or altered function headers are admitted.
    """
    after, changed = replay(files, raw)
    # Narrow alternate witness for a misplaced module and inert initialiser
    # changes. The existing lexical/deletion proof remains unchanged.
    initialisers = sorted(p for p in changed if p.endswith("/__init__.py"))
    if initialisers:
        if (len(initialisers) == 1 and initialisers[0] in after
                and SHELL_TEST_COMMAND.fullmatch(after[initialisers[0]]) is not None):
            return prove_invalid_initialiser(files, after, changed, initialisers[0])
        return prove_misplaced_module(files, after, changed)
    if any(re.fullmatch(r"src/([A-Za-z_][A-Za-z0-9_]*)/src/\1/[A-Za-z_][A-Za-z0-9_]*\.py", p)
           for p in changed - set(files)):
        return prove_nested_missing_module(files, after, changed)
    sources = {p: b for p, b in files.items() if p.startswith("src/")}
    old_trees = {p: tree(b) for p, b in sources.items()}
    modules = {}
    for p in sorted(set(sources) | changed):
        name = module_name(p)
        require(name not in modules, "ambiguous module resolution")
        modules[name] = p
    for name, path in modules.items():
        for i in range(1, len(name.split("."))):
            parent = ".".join(name.split(".")[:i])
            require(modules.get(parent, "").endswith("/__init__.py")
                    and modules[parent] in sources, "non-frozen package hierarchy")
        if path not in sources:
            require("." in name and not path.endswith("/__init__.py"), "new top-level module or package")
    bad, trees = {}, dict(old_trees)
    for p in sorted(changed):
        require(not p.endswith("/__init__.py"), "changed package initialisation")
        if p not in after:
            bad[module_name(p)] = ("deleted_module", p, 0)
            continue
        try:
            t = tree(after[p])
        except SyntaxError as exc:
            require(isinstance(exc, IndentationError) or
                    exc.msg == "unexpected character after line continuation character",
                    "compiler error not in stable lexical class")
            bad[module_name(p)] = ("lexical_error", p, exc.lineno or 0)
            continue
        trees[p] = t
        if p in sources and empty_module(t) and not empty_module(old_trees[p]):
            bad[module_name(p)] = ("empty_module", p, 0)
        else:
            require(p in sources, "new valid source module")
    require(bad, "no deterministic broken module")
    for p in sorted(changed):
        name = module_name(p)
        if name in bad:
            continue
        before = old_trees[p].body
        leading = {id(n) for n in leading_imports(trees[p])}
        remaining, extra = 0, 0
        for node in trees[p].body:
            if remaining < len(before) and ast.dump(node) == ast.dump(before[remaining]):
                remaining += 1
                continue
            # The inserted unconditional import has already been reached
            # lexically; a function body cannot run before that import.
            if extra and remaining < len(before) and same_function_header(before[remaining], node):
                remaining += 1
                continue
            require(id(node) in leading, "changed executable source")
            imports = targets(node, name, False)
            require(imports and all(target in bad and bad[target][0] != "empty_module"
                                    for target, _ in imports), "unproved inserted import")
            extra += 1
        require(remaining == len(before) and extra > 0, "non-import source changes")
    visited = set()
    def visit(name, imported=()):
        # Loading a submodule loads its frozen parent package first.
        for i in range(1, len(name.split("."))):
            parent = ".".join(name.split(".")[:i])
            witness = visit(parent)
            if witness:
                return witness
        if name not in modules:
            return None
        if name in bad:
            kind, path, line = bad[name]
            if kind != "empty_module":
                return bad[name]
            exported = {n.name for n in old_trees[path].body
                        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
            if exported.intersection(imported):
                return bad[name]
            return None
        if name in visited:
            return None
        visited.add(name)
        path = modules[name]
        for node in leading_imports(trees[path]):
            for target, names in targets(node, name, path.endswith("/__init__.py")):
                witness = visit(target, names)
                if witness:
                    return witness
        return None
    for path, data in sorted(files.items()):
        if not (path.startswith(("tests/", "visible_tests/"))
                and path.rsplit("/", 1)[-1].startswith("test_")):
            continue
        visited.clear()
        for node in leading_imports(tree(data)):
            for target, names in targets(node, "", False):
                witness = visit(target, names)
                if witness:
                    return witness
    raise Unproved("no broken module required by frozen collection imports")


def verify(m, ident, config, record, *, cohort=reg):
    """Validate original publication, independent grader and candidate evidence."""
    def check(condition, reason):
        if not condition:
            raise RuntimeError("HOLD: v11 deterministic collection " + reason + ": " + ident)
    nc.verify_publication(m, ident, config, record)
    model = v10.STANDING_MODELS[config["model"]]
    requests, run, baseline = (record.get(k) for k in ("requests", "run_id", "dispatch_baseline"))
    code, clean = record.get("agent_exit"), record.get("clean_exit")
    grade = record.get("grade")
    check(record.get("attempt_id") == ident
          and all(record.get(k) == v for k, v in config.items())
          and config.get("configuration") == cohort.CONFIGURATION
          and config.get("runner_revision") == cohort.RUNNER
          and record.get("repository") == "8ft0-ai/agent-eval"
          and record.get("protocol") == m.PROTOCOL
          and record.get("relay_pacing_policy") == "scored_nvidia_paced_v2"
          and record.get("status") == "ungradeable"
          and record.get("reason") == "test_integrity_failure"
          and type(code) is int and -128 <= code <= 255
          and type(clean) is bool and clean == (code == 0)
          and record.get("failure_categories") == ([] if clean else ["agent_nonzero_exit"])
          and record.get("workflow_conclusion") == "failure"
          and record.get("termination_reason") is None
          and type(run) is int and type(baseline) is int and 0 <= baseline < run
          and record.get("requested_model") == model
          and nc.identity_fields(record, cohort=cohort) is not None
          and m.provider_hold_reason(record) is None
          and nc.exact_statuses(record.get("provider_statuses"), requests)
          and all(record.get(k) is None for k in (
              "score", "score_percent", "visible_passed", "visible_total", "test_outcomes",
              "non_source_change_count", "non_source_paths", "non_source_paths_omitted", nc.FIELD))
          and isinstance(grade, dict)
          and set(grade) == {"protocol", "status", "task", "reason", "grader_started_at", "grader_elapsed_ms"}
          and grade.get("reason") == "test_integrity_failure"
          and grade.get("status") == "ungradeable"
          and pr.valid_utc_timestamp(grade.get("grader_started_at"))
          and type(grade.get("grader_elapsed_ms")) is int and grade["grader_elapsed_ms"] >= 0,
          "invalid collection receipt")
    m.execution_metadata(record)
    check(m.verified_public_grade(grade, config["task"], record.get("patch_sha256")) == "ungradeable"
          and digest((json.dumps(grade, indent=2, sort_keys=True) + "\n").encode()) == record.get("grade_sha256"),
          "independent grade mismatch")
    patch = m.ROOT / "results/patches" / (ident + ".patch")
    telemetry = m.ROOT / "results/telemetry" / (ident + ".jsonl")
    check(patch.is_file() and not patch.is_symlink() and patch.stat().st_size <= pr.MAX_PATCH
          and telemetry.is_file() and not telemetry.is_symlink()
          and record.get("telemetry_schema_version") == "agent_eval_v2"
          and type(record.get("telemetry_event_count")) is int, "missing or unsafe evidence")
    raw, ledger = patch.read_bytes(), telemetry.read_bytes()
    check(digest(raw) == record.get("patch_sha256")
          and digest(ledger) == record.get("telemetry_sha256"), "evidence digest mismatch")
    events = m.validate_telemetry(ledger, {
        "hash": digest(ledger), "events": record["telemetry_event_count"],
        "llm_attempts": requests, "run_id": str(run), "source_revision": cohort.RUNNER,
        "provider": "NVIDIA", "requested_model": model})
    source = [e for e in events if e["event_type"] not in {"code_change", "grader"}]
    agent = [e["data"] for e in source if e["event_type"] == "agent"]
    llm = [e["data"] for e in source if e["event_type"] == "llm"]
    validation = [e["data"] for e in source if e["event_type"] == "validation"]
    changes = [e["data"] for e in events if e["event_type"] == "code_change"]
    graders = [e for e in events if e["event_type"] == "grader"]
    outcome = "ok" if clean else "failed"
    expected_grade = {"protocol": m.PROTOCOL, "status": "ungradeable",
                      "receipt_sha256": record["grade_sha256"], "revision": cohort.RUNNER,
                      "visible_passed": None, "visible_total": None}
    check(digest(m.telemetry_encode(source)) == record.get("candidate_telemetry_sha256")
          and all(e["event_type"] in {"agent", "llm", "validation", "tool"} for e in source)
          and [e.get("phase") for e in agent] == ["setup", "execution", "completion" if clean else "termination"]
          and [e.get("outcome") for e in agent] == ["ok", outcome, outcome]
          and type(agent[1].get("exit_code")) is int and agent[1]["exit_code"] == code
          and type(agent[1].get("interventions")) is int and agent[1]["interventions"] == 0
          and agent[2].get("termination") is None
          and validation == [{"phase": "public_checks", "outcome": "failed"}]
          and len(llm) == requests
          and all(type(e["status"]) is int and e["status"] == 200 and e["error"] is None
                  and e["served_model"] == record["reported_models"][0] and type(e["logical_request"]) is int
                  and e["logical_request"] == i and type(e["retry_ordinal"]) is int
                  and e["retry_ordinal"] == 0 and e["backoff_ms"] is None for i, e in enumerate(llm, 1))
          and changes == [m.patch_stats(raw)] and len(graders) == 1
          and graders[0]["data"] == expected_grade
          and graders[0]["started_at"] == grade["grader_started_at"]
          and graders[0]["duration_ms"] == grade["grader_elapsed_ms"]
          and events[-2]["event_type"] == "code_change" and events[-1]["event_type"] == "grader",
          "lifecycle or independent grader evidence mismatch")
    try:
        witness = prove(frozen_fixture(m, config["task"]), raw)
    except (ValueError, SyntaxError, UnicodeError, subprocess.TimeoutExpired, OSError, RecursionError) as exc:
        # Never log candidate source or arbitrary parser exception bodies.
        reason = str(exc) if isinstance(exc, Unproved) else type(exc).__name__
        raise RuntimeError("HOLD: v11 deterministic collection attribution unproved (" + reason + "): " + ident) from None
    return record, witness
