#!/usr/bin/env python3
"""Anti-Slop gate: deterministic back pressure for agent-written code.

Exit codes: 0 PASS, 1 FAIL, 2 tool error, 3 nothing was checked (not a pass).
Needs only Python 3.9+ and git. Run it from any folder:
    python <SKILL_DIR>/scripts/anti_slop_gate.py --repo . --mode diff
"""
from __future__ import annotations

import argparse
import ast
import io
import json
import re
import subprocess
import sys
import tokenize
from dataclasses import asdict, dataclass, field
from pathlib import Path

EXIT_PASS, EXIT_FAIL, EXIT_ERROR, EXIT_EMPTY = 0, 1, 2, 3
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
MAX_BYTES = 2_000_000
DEFAULTS = {"max_func_lines": 60, "max_nesting": 4, "max_comment_ratio": 0.25}

DEFAULT_ALLOW_MD = frozenset(
    {
        "docs/agents/glossary.md",
        "docs/agents/current-spec.md",
        "docs/agents/lessons.md",
        "README.md",
        "SKILL.md",
    }
)
UNSUPPRESSIBLE = frozenset({"SECRET_LEAK", "ENV_FILE", "CONFIG_CHANGE", "TEST_DELETED", "BAD_SUPPRESSION"})

SECRET_PATTERNS = tuple(
    re.compile(p)
    for p in (
        r"AIza[0-9A-Za-z_\-]{35}",
        r"\bsk-(?:ant-|proj-|svcacct-)?[A-Za-z0-9_\-]{20,}",
        r"\bgh[pousr]_[A-Za-z0-9]{20,}",
        r"\bgithub_pat_[A-Za-z0-9_]{20,}",
        r"\bAKIA[0-9A-Z]{16}\b",
        r"\bhf_[A-Za-z0-9]{30,}",
        r"\bgsk_[A-Za-z0-9]{40,}",
        r"\bxox[abprs]-[A-Za-z0-9\-]{10,}",
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    )
)
GENERIC_SECRET = re.compile(
    r"""(?i)\b(?:api[_-]?key|secret[_-]?key|secret|access[_-]?token|auth[_-]?token|password|passwd)\b"""
    r"""['"]?\s*[:=]\s*['"]([^'"\s]{16,})['"]"""
)
PLACEHOLDER = re.compile(r"(?i)your|example|dummy|placeholder|changeme|xxxx|sample|fake|<|\$\{")
ENV_FILE = re.compile(r"(?:^|/)\.env(?:\.[\w-]+)?$")
ENV_TEMPLATE = re.compile(r"\.(?:example|sample|template|dist)$")

CONFIG_FILE = re.compile(
    r"(?:^|/)(?:anti_slop_gate\.py|\.pre-commit-config\.ya?ml|\.?ruff\.toml|\.?mypy\.ini|pyrightconfig\.json"
    r"|pytest\.ini|\.flake8|\.?pylintrc|\.eslintrc(?:\.\w+)?|eslint\.config\.\w+|biome\.jsonc?"
    r"|tsconfig(?:\.[\w-]+)?\.json|\.github/workflows/[^/]+\.ya?ml)$"
)
TOML_SECTION = re.compile(r"^\s*\[+([^\]]+)\]+")
PROTECTED_SECTION = re.compile(r"^(?:tool\.(?:ruff|mypy|pyright|pytest|pylint|coverage)|flake8|mypy|pytest|tool:pytest)")
PKG_SCRIPT = re.compile(r'"(?:lint|test|typecheck|type-check|check|eslintConfig)[\w:-]*"\s*:')

BINARY_EXTS = frozenset(
    {
        ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".tif", ".tiff", ".pdf", ".zip", ".gz",
        ".tar", ".7z", ".whl", ".exe", ".dll", ".so", ".dylib", ".pyc", ".parquet", ".feather", ".arrow",
        ".npy", ".npz", ".pt", ".pth", ".ckpt", ".safetensors", ".onnx", ".h5", ".pkl", ".joblib", ".bin",
        ".db", ".sqlite", ".mp3", ".mp4", ".wav", ".woff", ".woff2", ".ttf", ".otf", ".xlsx", ".docx",
    }
)
SKIP_DIRS = frozenset(
    {
        "node_modules", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache",
        ".ipynb_checkpoints", "site-packages", ".next", ".turbo", ".tox",
    }
)

PY_EXTS = frozenset({".py", ".pyi"})
TS_EXTS = frozenset({".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs"})
TYPED_TS = frozenset({".ts", ".tsx", ".mts", ".cts"})

ALLOW_RE = re.compile(r"anti-slop:\s*allow\s+([A-Z0-9_,\s]+?)\s*--\s*\S+(?:\s+\S+){2,}")
REASON_RE = re.compile(r"--\s*\S+(?:\s+\S+){2,}")
HACK_TAG = re.compile(r"\b(?:TODO|FIXME|XXX)\s*:?\s*(?:hack|workaround)\b", re.I)
SUPPRESS_PY = re.compile(
    r"noqa\b|type:\s*ignore\b|pyright:\s*ignore\b|pylint:\s*disable\b|nosec\b|pragma:\s*no\s*cover\b", re.I
)
SUPPRESS_TS = re.compile(
    r"@ts-(?:ignore|nocheck|expect-error)|eslint-disable(?:-next-line|-line)?|istanbul\s+ignore|c8\s+ignore"
    r"|biome-ignore"
)
TS_COMMENT = re.compile(r"(^|[^:\\])(//.*|/\*.*)$")
TS_ANY = re.compile(r":\s*any\b|\bas\s+any\b|<any>")
TS_SKIP = re.compile(r"\b(?:it|test|describe|suite)\.(?:skip|only)\s*\(|\b(?:xit|xdescribe|xtest|fit|fdescribe)\s*\(")
SET_TIMEOUT_0 = re.compile(r"setTimeout\s*\([^,]+,\s*0\s*\)")
_BODY = r"\{(?:\s|//[^\n]*|/\*.*?\*/)*\}"
EMPTY_CATCH = re.compile(
    r"\bcatch\s*(?:\([^)]*\))?\s*" + _BODY
    + r"|\.catch\(\s*(?:\(\s*\w*\s*\)|\w+)\s*=>\s*(?:" + _BODY + r"|null|undefined|\[\s*\])\s*\)",
    re.S,
)
IMPORT_SPEC = re.compile(r"""(?:\bfrom\s+|\bimport\s*\(\s*|\brequire\s*\(\s*|^\s*import\s+)['"]([^'"]+)['"]""")
CLIENT_DIR = re.compile(r"(?:^|/)(?:client|renderer)/")
SERVER_DIR = re.compile(r"(?:^|/)(?:server|main)/")
SKIP_NAME = re.compile(r"(?:^|\.)(?:skip|skipif|skipIf|skipUnless|xfail|expectedFailure|skipTest)$")
ASSERT_HINT = re.compile(r"assert|raises|expect|check|verify|fail", re.I)
NO_GRAD = re.compile(r"no_grad|inference_mode|set_grad_enabled\(\s*False")
CORRECTION = re.compile(r"multipletests|false_discovery_control|fdrcorrection|bonferroni|holm|fdr_bh|benjamini|sidak", re.I)
P_CONDITION = re.compile(r"pvalue|p_value|\bpval\b|\bp_val\b|\bp\s*[<>]")
BGR_FIX = re.compile(r"cvtColor|COLOR_BGR2RGB|\[\s*(?:\.\.\.|:\s*,\s*:)\s*,\s*::\s*-1\s*\]")
EMBED_CALL = re.compile(r"embed|sentencetransformer", re.I)

BROAD_EXC = frozenset({"Exception", "BaseException"})
EXIT_CALLS = frozenset({"exit", "_exit", "abort"})
LOG_CALLS = frozenset({"exception", "error", "critical", "warning", "warn"})
EMPTY_CTORS = frozenset({"list", "dict", "set", "tuple", "str", "DataFrame", "Series"})
SQL_CALLS = frozenset({"execute", "executemany", "executescript", "read_sql", "read_sql_query", "raw"})
SUBPROCESS_CALLS = frozenset({"run", "call", "Popen", "check_output", "check_call", "getoutput"})
FIT_NAMES = frozenset({"fit", "fit_transform", "fit_resample", "partial_fit"})
PREPROC_FITS = frozenset({"fit_transform", "fit_resample"})
PREPROCESSOR_WORDS = frozenset(
    {"scaler", "encoder", "imputer", "vectorizer", "pca", "selector", "normalizer", "tfidf", "preprocessor",
     "preproc", "transformer", "pipeline", "pipe", "ct", "discretizer"}
)
EVAL_TOKENS = frozenset({"test", "holdout"})
VAL_TOKENS = frozenset({"val", "valid", "validation", "dev", "eval"})
EVAL_NAME_TOKENS = EVAL_TOKENS | VAL_TOKENS | {"inference", "infer", "predict"}
SEED_ALWAYS = frozenset({"ShuffleSplit", "StratifiedShuffleSplit", "GroupShuffleSplit", "RepeatedKFold", "RepeatedStratifiedKFold"})
SEED_IF_SHUFFLE = frozenset({"KFold", "StratifiedKFold", "StratifiedGroupKFold"})
MODEL_WORDS = frozenset({"model", "net", "network", "encoder", "decoder", "backbone", "classifier", "head"})
NON_FORWARD = frozenset({"generate", "eval", "train", "to", "cpu", "cuda", "parameters", "state_dict", "save_pretrained"})
DECODER_TOKENS = frozenset({"decode", "decoder", "causal", "autoregressive", "gpt"})
RANDOM_AUG = frozenset(
    {"ColorJitter", "RandAugment", "AutoAugment", "TrivialAugmentWide", "AugMix", "HorizontalFlip", "VerticalFlip",
     "ShiftScaleRotate", "Affine", "ElasticTransform", "CoarseDropout", "GaussNoise"}
)
CTX_TOKENS = frozenset({"retrieved", "retrieval", "docs", "documents", "chunks", "context", "contexts", "passages", "snippets"})
MODEL_KWS = ("model", "model_name", "model_id", "deployment", "embedding_model")
STAT_TESTS = frozenset(
    {"ttest_ind", "ttest_rel", "ttest_1samp", "mannwhitneyu", "wilcoxon", "kruskal", "f_oneway", "chi2_contingency",
     "pearsonr", "spearmanr", "kendalltau", "fisher_exact", "ranksums", "ks_2samp", "linregress"}
)
UNPAIRED_TESTS = frozenset({"ttest_ind", "mannwhitneyu", "ranksums"})
PRE_TOKENS = frozenset({"before", "pre", "baseline"})
POST_TOKENS = frozenset({"after", "post", "followup", "endline"})
LOOP_NODES = (ast.For, ast.AsyncFor, ast.While, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
FUNC_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
NESTING_NODES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith)
if hasattr(ast, "Match"):
    NESTING_NODES = (*NESTING_NODES, ast.Match)


@dataclass(frozen=True)
class Finding:
    severity: str
    rule_id: str
    path: str
    line: int
    message: str


@dataclass
class Target:
    rel: str
    text: str
    added: set[int]
    is_new: bool
    base_text: str | None = None


@dataclass
class Ctx:
    target: Target
    ext: str
    code: str
    lines: list[str]
    added: set[int]
    opts: argparse.Namespace
    cell_map: list[tuple[int, int]] | None = None
    tree: ast.AST | None = None
    parse_error: str | None = None
    parse_line: int = 1
    base_code: str | None = None
    nodes: list[ast.AST] = field(default_factory=list)
    parents: dict[ast.AST, ast.AST] = field(default_factory=dict)
    comments: list[tuple[int, str]] = field(default_factory=list)

    def touched(self, node: ast.AST) -> bool:
        start = getattr(node, "lineno", 0)
        end = getattr(node, "end_lineno", None) or start
        return any(n in self.added for n in range(start, end + 1))

    def mentions(self, *words: str) -> bool:
        low = self.code.lower()
        return any(w in low for w in words)


class Git:
    def __init__(self, root: Path) -> None:
        self.root = root

    def run_bytes(self, *args: str) -> bytes:
        cmd = ["git", "-c", "core.quotepath=off", *args]
        proc = subprocess.run(cmd, cwd=self.root, capture_output=True, check=False)
        if proc.returncode != 0:
            message = proc.stderr.decode("utf-8", "replace").strip()
            raise RuntimeError(message or f"git {' '.join(args)} failed")
        return proc.stdout

    def run(self, *args: str) -> str:
        return self.run_bytes(*args).decode("utf-8", "replace")

    def try_bytes(self, *args: str) -> bytes | None:
        try:
            return self.run_bytes(*args)
        except RuntimeError:
            return None


# ---------------------------------------------------------------- collection


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Zero-dependency Anti-Slop verification gate.")
    parser.add_argument("--repo", default=".", help="Repository (or sub-folder) to check.")
    parser.add_argument("--mode", choices=("diff", "staged", "files", "all"), default="diff")
    parser.add_argument("--base", default=None, help="diff mode: compare with the merge-base of this ref (CI).")
    parser.add_argument("--files", nargs="*", default=[], help="Files to check in --mode files.")
    parser.add_argument("--profile", choices=("auto", "ts", "py", "ml"), default="auto", help="Ignored; checks follow each file's type.")
    parser.add_argument("--allow-md", action="append", default=[], help="Extra allowed new .md paths.")
    parser.add_argument("--allow-config-change", action="store_true")
    parser.add_argument("--allow-test-delete", action="store_true")
    parser.add_argument("--allow-empty", action="store_true", help="Treat 'nothing to check' as PASS.")
    parser.add_argument("--max-func-lines", type=int, default=DEFAULTS["max_func_lines"])
    parser.add_argument("--max-nesting", type=int, default=DEFAULTS["max_nesting"])
    parser.add_argument("--max-comment-ratio", type=float, default=DEFAULTS["max_comment_ratio"])
    parser.add_argument("--format", choices=("text", "json"), default="text")
    return parser.parse_args(argv)


def _norm_rel(path_str: str) -> str:
    path = path_str.replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    return path


def _all_lines(text: str) -> set[int]:
    return set(range(1, len(text.splitlines()) + 1))


def _read_bytes(path: Path) -> bytes | None:
    return path.read_bytes() if path.is_file() else None


def _decode_or_skip(rel: str, data: bytes | None) -> str | dict:
    if Path(rel).suffix.lower() in BINARY_EXTS:
        return {"path": rel, "reason": "binary file type"}
    if data is None:
        return {"path": rel, "reason": "missing"}
    if len(data) > MAX_BYTES:
        return {"path": rel, "reason": "larger than 2 MB"}
    if b"\0" in data[:8192]:
        return {"path": rel, "reason": "binary content"}
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return {"path": rel, "reason": "not UTF-8"}


def _skip_dir(rel: str) -> str | None:
    return next((part for part in rel.split("/")[:-1] if part in SKIP_DIRS), None)


def _filter_entries(entries: list[tuple[str, str, str | None]]) -> tuple[list, list[dict]]:
    kept, hidden = [], {}
    for entry in entries:
        folder = _skip_dir(entry[1])
        if folder:
            hidden[folder] = hidden.get(folder, 0) + 1
        else:
            kept.append(entry)
    skipped = [{"path": f"{k}/", "reason": f"generated or vendored folder ({v} files)"} for k, v in sorted(hidden.items())]
    return kept, skipped


def resolve_root(args: argparse.Namespace) -> tuple[Path, str]:
    given = Path(args.repo).resolve()
    if args.mode == "files":
        return given, ""
    root = Path(Git(given).run("rev-parse", "--show-toplevel").strip()).resolve()
    try:
        scope = given.relative_to(root).as_posix()
    except ValueError:
        scope = ""
    return root, "" if scope == "." else scope


def resolve_base(git: Git, base_ref: str | None) -> str:
    head = git.try_bytes("rev-parse", "--verify", "-q", "HEAD")
    if base_ref:
        if head is None:
            raise RuntimeError("--base needs a repository with at least one commit")
        return git.run("merge-base", base_ref, "HEAD").strip()
    return head.decode("utf-8").strip() if head else EMPTY_TREE


def _name_status(git: Git, base: str, cached: bool, scope: str) -> list[tuple[str, str, str | None]]:
    args = ["diff", "--name-status", "-z", "-M", "--no-ext-diff"] + (["--cached"] if cached else [])
    parts = git.run(*args, base, "--", scope or ".").split("\0")
    out, i = [], 0
    while i < len(parts) - 1:
        status = parts[i]
        if status[:1] in ("R", "C"):
            out.append((status[0], parts[i + 2], parts[i + 1]))
            i += 3
        else:
            out.append((status[0], parts[i + 1], None))
            i += 2
    return out


def _untracked(git: Git, scope: str) -> list[str]:
    out = git.run("ls-files", "--others", "--exclude-standard", "-z", "--", scope or ".")
    return [p for p in out.split("\0") if p]


def _added_lines(diff_text: str) -> set[int]:
    added: set[int] = set()
    cur, in_hunk = 0, False
    for raw in diff_text.splitlines():
        match = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", raw)
        if match:
            cur, in_hunk = int(match.group(1)), True
        elif in_hunk and raw.startswith("+"):
            added.add(cur)
            cur += 1
        elif in_hunk and raw.startswith(" "):
            cur += 1
    return added


def _git_text(git: Git, spec: str) -> str | None:
    data = git.try_bytes("show", spec)
    return None if data is None else data.decode("utf-8", "replace")


def _load_change(git: Git, root: Path, base: str, cached: bool, entry: tuple) -> Target | dict:
    status, rel, old = entry
    data = git.try_bytes("show", ":" + rel) if cached else _read_bytes(root / rel)
    text = _decode_or_skip(rel, data)
    if isinstance(text, dict):
        return text
    base_text = None if base == EMPTY_TREE or status == "?" else _git_text(git, f"{base}:{old or rel}")
    if status in ("M", "T") and base_text is not None:
        diff_args = ["diff", "-U0", "--no-color", "--no-ext-diff", "--no-textconv"] + (["--cached"] if cached else [])
        added = _added_lines(git.run(*diff_args, base, "--", rel))
    else:
        added = _all_lines(text)
    return Target(rel, text, added, status in ("A", "?", "R", "C"), base_text)


def collect_changes(git: Git, root: Path, scope: str, args: argparse.Namespace) -> tuple[list, list, list]:
    cached = args.mode == "staged"
    base = resolve_base(git, args.base)
    entries = _name_status(git, base, cached, scope)
    if not cached:
        entries += [("?", p, None) for p in _untracked(git, scope)]
    entries, skipped = _filter_entries(entries)
    deleted = [rel for status, rel, _ in entries if status == "D"]
    targets = []
    for entry in (e for e in entries if e[0] != "D"):
        item = _load_change(git, root, base, cached, entry)
        (skipped if isinstance(item, dict) else targets).append(item)
    return targets, skipped, deleted


def collect_all(git: Git, root: Path, scope: str) -> tuple[list, list, list]:
    tracked = [p for p in git.run("ls-files", "-z", "--", scope or ".").split("\0") if p]
    entries, skipped = _filter_entries([("=", p, None) for p in tracked + _untracked(git, scope)])
    targets = []
    for _, rel, _ in entries:
        text = _decode_or_skip(rel, _read_bytes(root / rel))
        if isinstance(text, dict):
            skipped.append(text)
        else:
            targets.append(Target(rel, text, _all_lines(text), False))
    return targets, skipped, []


def collect_files(root: Path, file_args: list[str]) -> tuple[list, list, list]:
    if not file_args:
        raise ValueError("--mode files needs at least one path after --files")
    targets, skipped = [], []
    for raw in file_args:
        abs_path = Path(raw) if Path(raw).is_absolute() else root / raw
        if not abs_path.is_file():
            raise FileNotFoundError(f"Target file not found: {raw}")
        try:
            rel = _norm_rel(abs_path.resolve().relative_to(root.resolve()).as_posix())
        except ValueError:
            rel = _norm_rel(raw)
        text = _decode_or_skip(rel, abs_path.read_bytes())
        if isinstance(text, dict):
            skipped.append(text)
        else:
            targets.append(Target(rel, text, _all_lines(text), True))
    return targets, skipped, []


def collect(args: argparse.Namespace, root: Path, scope: str) -> tuple[list, list, list]:
    if args.base and args.mode != "diff":
        raise ValueError("--base only works with --mode diff")
    if args.mode == "files":
        return collect_files(root, args.files)
    if args.mode == "all":
        return collect_all(Git(root), root, scope)
    return collect_changes(Git(root), root, scope, args)


# ---------------------------------------------------------------- context


def notebook_code(text: str) -> tuple[str, list[tuple[int, int]], list[str]]:
    nb = json.loads(text)
    out: list[str] = []
    cmap: list[tuple[int, int]] = []
    sources: list[str] = []
    cells = [c for c in nb.get("cells", []) if c.get("cell_type") == "code"]
    for index, cell in enumerate(cells, start=1):
        src = cell.get("source", "")
        sources.append("".join(src) if isinstance(src, list) else src)
        lines = sources[-1].splitlines()
        whole_magic = bool(lines) and lines[0].lstrip().startswith("%%")
        for number, line in enumerate(lines, start=1):
            magic = re.match(r"^(\s*)[%!]", line)
            out.append("" if whole_magic else (magic.group(1) + "pass" if magic else line))
            cmap.append((index, number))
        out.append("")
        cmap.append((index, len(lines) + 1))
    return "\n".join(out), cmap, sources


def _base_notebook(base_text: str | None) -> tuple[str | None, set[str]]:
    if base_text is None:
        return None, set()
    try:
        code, _, sources = notebook_code(base_text)
    except ValueError:
        return None, set()
    return code, set(sources)


def _py_comments(code: str) -> list[tuple[int, str]]:
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(code).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return []
    return [(t.start[0], t.string) for t in tokens if t.type == tokenize.COMMENT]


def _attach_python(ctx: Ctx) -> None:
    flags = ast.PyCF_ONLY_AST | getattr(ast, "PyCF_ALLOW_TOP_LEVEL_AWAIT", 0)
    try:
        ctx.tree = compile(ctx.code, ctx.target.rel, "exec", flags=flags, dont_inherit=True)
    except SyntaxError as exc:
        ctx.parse_error, ctx.parse_line = f"line {exc.lineno}: {exc.msg}", exc.lineno or 1
        return
    ctx.nodes = list(ast.walk(ctx.tree))
    ctx.parents = {child: node for node in ctx.nodes for child in ast.iter_child_nodes(node)}
    ctx.comments = _py_comments(ctx.code)


def build_ctx(target: Target, opts: argparse.Namespace) -> Ctx:
    ext = Path(target.rel).suffix.lower()
    if ext != ".ipynb":
        lines = target.text.splitlines()
        ctx = Ctx(target, ext, target.text, lines, set(target.added), opts)
        ctx.base_code = target.base_text
        if ext in PY_EXTS:
            _attach_python(ctx)
        return ctx
    try:
        code, cmap, sources = notebook_code(target.text)
    except ValueError as exc:
        ctx = Ctx(target, ext, "", [], set(), opts)
        ctx.parse_error = f"invalid notebook JSON: {exc}"
        return ctx
    base_code, base_sources = _base_notebook(target.base_text)
    changed = {i for i, src in enumerate(sources, start=1) if src not in base_sources}
    added = {n for n, (cell, _) in enumerate(cmap, start=1) if cell in changed}
    ctx = Ctx(target, ext, code, code.splitlines(), added, opts, cmap)
    ctx.base_code = base_code
    _attach_python(ctx)
    return ctx


# ---------------------------------------------------------------- helpers


def _tokens(text: str) -> set[str]:
    return {t.lower() for t in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", text)}


def _last_name(node: ast.AST) -> str:
    func = node.func if isinstance(node, ast.Call) else node
    if isinstance(func, ast.Attribute):
        return func.attr
    return func.id if isinstance(func, ast.Name) else ""


def _src(node: ast.AST | None) -> str:
    return ast.unparse(node) if node is not None else ""


def _kw(call: ast.Call, name: str) -> ast.AST | None:
    return next((k.value for k in call.keywords if k.arg == name), None)


def _const(node: ast.AST | None, value: object) -> bool:
    return isinstance(node, ast.Constant) and type(node.value) is type(value) and node.value == value


def _calls(ctx: Ctx, touched_only: bool = True) -> list[ast.Call]:
    return [n for n in ctx.nodes if isinstance(n, ast.Call) and (not touched_only or ctx.touched(n))]


def _ancestors(ctx: Ctx, node: ast.AST):
    cur = ctx.parents.get(node)
    while cur is not None:
        yield cur
        cur = ctx.parents.get(cur)


def _scope_id(ctx: Ctx, node: ast.AST) -> int:
    return next((id(a) for a in _ancestors(ctx, node) if isinstance(a, FUNC_NODES)), 0)


def _names_in(node: ast.AST) -> set[str]:
    words = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
    words |= {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}
    return _tokens(" ".join(words))


def _is_test_path(rel: str) -> bool:
    name = rel.rsplit("/", 1)[-1].lower()
    norm = "/" + rel.lower()
    by_name = name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py"
    by_name = by_name or ".test." in name or ".spec." in name
    return by_name or any(seg in norm for seg in ("/tests/", "/test/", "/__tests__/"))


def _allowed(lines: list[str], rule: str, line: int) -> bool:
    for idx in (line - 1, line - 2):
        match = ALLOW_RE.search(lines[idx]) if 0 <= idx < len(lines) else None
        if match and rule in {r.strip() for r in match.group(1).split(",")}:
            return True
    return False


def _max_nesting_depth(node: ast.AST, depth: int = 0) -> int:
    best = depth
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (*FUNC_NODES, ast.ClassDef)):
            continue
        next_depth = depth + 1 if isinstance(child, NESTING_NODES) else depth
        best = max(best, _max_nesting_depth(child, next_depth))
    return best


def _iter_funcs(node: ast.AST, prefix: str = ""):
    for child in ast.iter_child_nodes(node):
        is_def = isinstance(child, (*FUNC_NODES, ast.ClassDef))
        name = (f"{prefix}.{child.name}" if prefix else child.name) if is_def else prefix
        if isinstance(child, FUNC_NODES):
            yield name, child
        yield from _iter_funcs(child, name)


def _func_metrics(tree: ast.AST | None) -> dict[str, tuple[int, int]]:
    if tree is None:
        return {}
    return {n: ((f.end_lineno or f.lineno) - f.lineno + 1, _max_nesting_depth(f)) for n, f in _iter_funcs(tree)}


def _parse_quiet(text: str | None) -> ast.AST | None:
    if text is None:
        return None
    try:
        return ast.parse(text)
    except (SyntaxError, ValueError):
        return None


# ---------------------------------------------------------------- raw checks


def _generic_secret(text: str) -> bool:
    match = GENERIC_SECRET.search(text)
    if not match:
        return False
    value = match.group(1)
    return bool(re.search(r"\d", value) and re.search(r"[A-Za-z]", value) and not PLACEHOLDER.search(value))


def _secret_findings(target: Target) -> list[Finding]:
    lines = target.text.splitlines()
    out = []
    for n in sorted(x for x in target.added if 0 < x <= len(lines)):
        text = lines[n - 1]
        if any(p.search(text) for p in SECRET_PATTERNS):
            out.append(Finding("FAIL", "SECRET_LEAK", target.rel, n, "Secret/token in source [REDACTED]."))
        elif _generic_secret(text):
            sev = "ALLOWED" if _allowed(lines, "POSSIBLE_SECRET", n) else "FAIL"
            out.append(Finding(sev, "POSSIBLE_SECRET", target.rel, n, "Hard-coded credential-like value [REDACTED]."))
    return out


def _protected_config_line(target: Target) -> int | None:
    name = target.rel.rsplit("/", 1)[-1]
    lines = target.text.splitlines()
    if name == "package.json":
        return next((n for n in sorted(target.added) if n <= len(lines) and PKG_SCRIPT.search(lines[n - 1])), None)
    if name not in ("pyproject.toml", "setup.cfg", "tox.ini"):
        return None
    section = ""
    for n, line in enumerate(lines, start=1):
        header = TOML_SECTION.match(line)
        section = header.group(1).strip() if header else section
        if n in target.added and PROTECTED_SECTION.match(section):
            return n
    return None


def _config_findings(target: Target) -> list[Finding]:
    msg = "Lint/test/CI/gate configuration changed; only with --allow-config-change when that is the task."
    if CONFIG_FILE.search(target.rel):
        return [Finding("FAIL", "CONFIG_CHANGE", target.rel, 1, msg)]
    line = _protected_config_line(target)
    return [Finding("FAIL", "CONFIG_CHANGE", target.rel, line, msg)] if line else []


def raw_checks(ctx: Ctx, allow_md: set[str]) -> list[Finding]:
    t, out = ctx.target, []
    if t.is_new and t.rel.lower().endswith(".md") and t.rel not in allow_md:
        msg = "Unsolicited Markdown file; write to docs/agents/*.md or pass --allow-md when the user asked for it."
        out.append(Finding("FAIL", "UNSOLICITED_MARKDOWN", t.rel, 1, msg))
    if ENV_FILE.search(t.rel) and not ENV_TEMPLATE.search(t.rel):
        msg = ".env file is not git-ignored; ignore it and commit a .env.example without values."
        out.append(Finding("FAIL", "ENV_FILE", t.rel, 1, msg))
    out.extend(_secret_findings(t))
    if not ctx.opts.allow_config_change and ctx.opts.mode != "all":
        out.extend(_config_findings(t))
    return out


def check_deleted(deleted: list[str], opts: argparse.Namespace) -> list[Finding]:
    out = []
    for rel in deleted:
        if _is_test_path(rel) and not opts.allow_test_delete:
            out.append(Finding("FAIL", "TEST_DELETED", rel, 1, "Test file deleted; use --allow-test-delete only if asked."))
        if CONFIG_FILE.search(rel) and not opts.allow_config_change:
            out.append(Finding("FAIL", "CONFIG_CHANGE", rel, 1, "Lint/test/CI/gate configuration deleted."))
    return out


# ---------------------------------------------------------------- comments and shape


def _suppression_problem(kind: str, rest: str) -> str | None:
    k = re.sub(r"\s+", " ", kind.lower())
    if k == "biome-ignore":
        return None if re.search(r":\s*\S+(?:\s+\S+){2,}", rest) else "biome-ignore needs ': <reason, 3+ words>'."
    blanket = (k == "noqa" and not rest.lstrip().startswith(":")) or (
        k.startswith("type") and not rest.lstrip().startswith("[")
    )
    blanket = blanket or (k.startswith("eslint-disable") and not re.match(r"\s+[A-Za-z@][\w@/-]*", rest))
    if blanket:
        return f"Blanket '{kind}' silences every rule; name the rule and add '-- <reason>'."
    if not REASON_RE.search(rest):
        return f"'{kind}' without a reason; add '-- <why, 3+ words>'."
    return None


def _comment_hits(comment: str, n: int, pattern: re.Pattern) -> list[tuple]:
    hits = []
    if "anti-slop:" in comment and not ALLOW_RE.search(comment):
        hits.append(("FAIL", "BAD_SUPPRESSION", n, "anti-slop allow needs RULE_ID -- reason (3+ words)."))
    if HACK_TAG.search(comment):
        hits.append(("FAIL", "WORKAROUND_HACK", n, "Explicit hack/workaround tag; fix the cause instead."))
    match = pattern.search(comment)
    problem = _suppression_problem(match.group(0), comment[match.end():]) if match else None
    if problem:
        hits.append(("FAIL", "SUPPRESSION_WITHOUT_REASON", n, problem))
    return hits


def _comment_bloat(ctx: Ctx, prefixes: tuple[str, ...]) -> list[tuple]:
    rows = [ctx.lines[n - 1].strip() for n in sorted(ctx.added) if 0 < n <= len(ctx.lines)]
    rows = [r for r in rows if r]
    if len(rows) < 12:
        return []
    ratio = sum(r.startswith(prefixes) for r in rows) / len(rows)
    if ratio > 0.45:
        return [("FAIL", "COMMENT_BLOAT", 1, f"Comment ratio {ratio:.0%} > 45%.")]
    if ratio > ctx.opts.max_comment_ratio:
        return [("WARN", "COMMENT_BLOAT", 1, f"Comment ratio {ratio:.0%} > {ctx.opts.max_comment_ratio:.0%}.")]
    return []


def check_py_comments(ctx: Ctx) -> list[tuple]:
    hits = []
    for line, text in ctx.comments:
        if line in ctx.added:
            hits.extend(_comment_hits(text, line, SUPPRESS_PY))
    return hits + _comment_bloat(ctx, ("#",))


def _shape_hit(rule: str, node: ast.AST, msg: str, grew: bool) -> tuple:
    if grew:
        return ("FAIL", rule, node.lineno, msg + ".")
    return ("WARN", rule, node.lineno, msg + "; it was already like this, refactor it in its own task.")


def check_function_shape(ctx: Ctx) -> list[tuple]:
    base = _func_metrics(_parse_quiet(ctx.base_code))
    max_lines, max_depth = ctx.opts.max_func_lines, ctx.opts.max_nesting
    hits = []
    for name, node in _iter_funcs(ctx.tree):
        if not ctx.touched(node):
            continue
        span, depth = (node.end_lineno or node.lineno) - node.lineno + 1, _max_nesting_depth(node)
        old_span, old_depth = base.get(name, (0, 0))
        if span > max_lines:
            hits.append(_shape_hit("FUNCTION_TOO_LONG", node, f"{name} is {span} lines (max {max_lines})", span > old_span))
        if depth > max_depth:
            hits.append(_shape_hit("DEEP_NESTING", node, f"{name} nesting {depth} (max {max_depth})", depth > old_depth))
    return hits


# ---------------------------------------------------------------- python: errors, io, injection


def _is_noop(stmt: ast.stmt) -> bool:
    if isinstance(stmt, ast.Pass):
        return True
    return isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and stmt.value.value is Ellipsis


def _is_neutral(value: ast.AST | None) -> bool:
    if value is None:
        return True
    if isinstance(value, ast.Constant):
        return value.value in (None, False, 0, "") or value.value != value.value
    if isinstance(value, (ast.List, ast.Tuple, ast.Set)):
        return not value.elts
    if isinstance(value, ast.Dict):
        return not value.keys
    if isinstance(value, ast.Attribute):
        return value.attr == "nan"
    if isinstance(value, ast.Call):
        nan = _last_name(value) == "float" and any(_const(a, "nan") for a in value.args)
        return nan or (not value.args and not value.keywords and _last_name(value) in EMPTY_CTORS)
    return False


def _stops(handler: ast.ExceptHandler) -> bool:
    for node in ast.walk(handler):
        if isinstance(node, ast.Raise) or (isinstance(node, ast.Call) and _last_name(node) in EXIT_CALLS):
            return True
    return False


def _silent_exit(body: list[ast.stmt]) -> bool:
    last = body[-1]
    if isinstance(last, (ast.Pass, ast.Continue, ast.Break)) or _is_noop(last):
        return True
    if isinstance(last, ast.Return):
        return _is_neutral(last.value)
    nodes = [n for stmt in body for n in ast.walk(stmt)]
    logs = any(isinstance(n, ast.Call) and _last_name(n) in LOG_CALLS for n in nodes)
    return not logs and not any(isinstance(n, ast.Return) for n in nodes)


def _handler_problem(node: ast.ExceptHandler) -> str | None:
    if node.type is None:
        return "Bare except catches everything, including KeyboardInterrupt."
    if len(node.body) == 1 and _is_noop(node.body[0]):
        return "Handler swallows the error (pass / ...)."
    types = node.type.elts if isinstance(node.type, ast.Tuple) else [node.type]
    if not {_last_name(t) for t in types} & BROAD_EXC or _stops(node) or not _silent_exit(node.body):
        return None
    return "Broad except hides the failure behind an empty/neutral value; re-raise, narrow it, or return an explicit error."


def check_handlers(ctx: Ctx) -> list[tuple]:
    hits = []
    for node in ctx.nodes:
        problem = _handler_problem(node) if isinstance(node, ast.ExceptHandler) and ctx.touched(node) else None
        if problem:
            hits.append(("FAIL", "ERROR_MASKING", node.lineno, problem))
    return hits


def _text_io_without_encoding(call: ast.Call) -> bool:
    if _kw(call, "encoding") is not None:
        return False
    if isinstance(call.func, ast.Name) and call.func.id == "open":
        mode = call.args[1] if len(call.args) >= 2 else _kw(call, "mode")
        return not (isinstance(mode, ast.Constant) and isinstance(mode.value, str) and "b" in mode.value)
    if isinstance(call.func, ast.Attribute) and call.func.attr == "read_text":
        return not call.args
    return isinstance(call.func, ast.Attribute) and call.func.attr == "write_text" and len(call.args) < 2


def _dynamic_str(node: ast.AST) -> bool:
    if isinstance(node, ast.JoinedStr):
        return any(isinstance(v, ast.FormattedValue) for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        sides = (node.left, node.right)
        return any(isinstance(s, (ast.JoinedStr, ast.Constant)) and not _const(s, 0) for s in sides)
    return isinstance(node, ast.Call) and _last_name(node) == "format"


def _call_hazards(call: ast.Call) -> list[tuple]:
    name, src, line = _last_name(call), _src(call.func), call.lineno
    out = []
    ignore = (call.args and _const(call.args[0], "ignore")) or _const(_kw(call, "action"), "ignore")
    if src in ("warnings.filterwarnings", "warnings.simplefilter") and ignore:
        out.append(("FAIL", "ERROR_MASKING", line, "Global warning suppression hides real problems."))
    if _text_io_without_encoding(call):
        out.append(("FAIL", "PYTHON_MISSING_UTF8_ENCODING", line, "Text I/O without encoding= (breaks Bangla text on Windows)."))
    if name in SQL_CALLS and call.args and _dynamic_str(call.args[0]):
        out.append(("FAIL", "SQL_INJECTION", line, "SQL built from strings; use a parameterised query."))
    shell = src in ("os.system", "os.popen") or (src.startswith("subprocess.") and name in SUBPROCESS_CALLS and _const(_kw(call, "shell"), True))
    if shell and call.args and _dynamic_str(call.args[0]):
        out.append(("FAIL", "SHELL_INJECTION", line, "Shell command built from strings; pass an argument list without shell=True."))
    return out


def check_calls(ctx: Ctx) -> list[tuple]:
    return [hit for call in _calls(ctx) for hit in _call_hazards(call)]


# ---------------------------------------------------------------- python: tests


def _has_assertion(func: ast.AST) -> bool:
    for node in ast.walk(func):
        if isinstance(node, ast.Assert) or (isinstance(node, ast.Call) and ASSERT_HINT.search(_last_name(node))):
            return True
    return False


def _test_node_hits(ctx: Ctx, node: ast.AST) -> list[tuple]:
    line = getattr(node, "lineno", 0)
    if isinstance(node, ast.Assert) and ctx.touched(node) and isinstance(node.test, ast.Constant) and node.test.value:
        return [("FAIL", "TEST_WEAKENING", line, "Assertion that can never fail.")]
    if isinstance(node, ast.Call) and ctx.touched(node) and SKIP_NAME.search(_src(node.func)):
        return [("FAIL", "TEST_WEAKENING", line, f"Skipped/xfail test ({_src(node.func)}).")]
    if not isinstance(node, (*FUNC_NODES, ast.ClassDef)):
        return []
    hits = [
        ("FAIL", "TEST_WEAKENING", d.lineno, f"Skipped/xfail test ({_src(d)}).")
        for d in node.decorator_list
        if not isinstance(d, ast.Call) and d.lineno in ctx.added and SKIP_NAME.search(_src(d))
    ]
    if isinstance(node, FUNC_NODES) and node.name.startswith("test") and ctx.touched(node) and not _has_assertion(node):
        hits.append(("FAIL", "TEST_NO_ASSERTION", line, f"{node.name} checks nothing (no assert/expect)."))
    return hits


def _count_py_asserts(text: str) -> int | None:
    tree = _parse_quiet(text)
    if tree is None:
        return None
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and re.match(r"assert|raises$|fail$", _last_name(n))]
    return sum(isinstance(n, ast.Assert) for n in ast.walk(tree)) + len(calls)


def _count_ts_asserts(text: str) -> int | None:
    return len(re.findall(r"\bexpect\s*\(|\bassert[\w.]*\s*\(", text))


def _assertion_drop(ctx: Ctx, counter) -> list[tuple]:
    if ctx.target.base_text is None:
        return []
    old, new = counter(ctx.target.base_text), counter(ctx.target.text)
    if old is None or new is None or new >= old:
        return []
    return [("FAIL", "TEST_WEAKENING", 1, f"Assertions dropped from {old} to {new} in this test file.")]


def check_py_tests(ctx: Ctx) -> list[tuple]:
    if not _is_test_path(ctx.target.rel):
        return []
    hits = [hit for node in ctx.nodes for hit in _test_node_hits(ctx, node)]
    return hits + _assertion_drop(ctx, _count_py_asserts)


# ---------------------------------------------------------------- python: ML


def _is_preprocessor(call: ast.Call) -> bool:
    return isinstance(call.func, ast.Attribute) and bool(_tokens(_src(call.func.value)) & PREPROCESSOR_WORDS)


def _fit_eval_hits(call: ast.Call) -> list[tuple]:
    name = _last_name(call)
    if name not in FIT_NAMES or not call.args:
        return []
    toks = _tokens(_src(call.args[0]))
    preprocessing = name in PREPROC_FITS or _is_preprocessor(call)
    if "train" in toks or not (toks & EVAL_TOKENS or (toks & VAL_TOKENS and preprocessing)):
        return []
    msg = f"{name}() on evaluation data ({_src(call.args[0])}); fit on the training split only, then transform."
    return [("FAIL", "ML_POTENTIAL_LEAKAGE", call.lineno, msg)]


def _seed_hits(call: ast.Call) -> list[tuple]:
    name = _last_name(call)
    needs = name == "train_test_split" and not _const(_kw(call, "shuffle"), False)
    needs = needs or name in SEED_ALWAYS or (name in SEED_IF_SHUFFLE and _const(_kw(call, "shuffle"), True))
    seed = _kw(call, "random_state")
    if needs and (seed is None or _const(seed, None)):
        return [("FAIL", "ML_MISSING_SEED", call.lineno, f"{name}() without a fixed random_state; results will not reproduce.")]
    return []


def _whole_data_fit(call: ast.Call) -> bool:
    name = _last_name(call)
    fits = name in PREPROC_FITS or (name == "fit" and _is_preprocessor(call))
    return fits and bool(call.args) and "train" not in _tokens(_src(call.args[0]))


def _module_level(ctx: Ctx, node: ast.AST) -> bool:
    return not any(isinstance(a, FUNC_NODES) for a in _ancestors(ctx, node))


def _fit_before_split(ctx: Ctx) -> list[tuple]:
    calls = [n for n in ctx.nodes if isinstance(n, ast.Call) and _module_level(ctx, n)]
    splits = [c for c in calls if _last_name(c) == "train_test_split"]
    if not splits:
        return []
    first = min(splits, key=lambda c: c.lineno)
    msg = "{}() runs before train_test_split; test rows leak into the fitted statistics. Split first, fit on train."
    return [
        ("FAIL", "ML_FIT_BEFORE_SPLIT", c.lineno, msg.format(_last_name(c)))
        for c in calls
        if c.lineno < first.lineno and _whole_data_fit(c) and (ctx.touched(c) or ctx.touched(first))
    ]


def check_ml(ctx: Ctx) -> list[tuple]:
    hits = [hit for call in _calls(ctx) for hit in _fit_eval_hits(call) + _seed_hits(call)]
    return hits + _fit_before_split(ctx)


# ---------------------------------------------------------------- python: deep learning


def _is_softmax(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call):
        return False
    return _last_name(node) == "softmax" or (isinstance(node.func, ast.Call) and _last_name(node.func) == "Softmax")


def check_dl_loss(ctx: Ctx) -> list[tuple]:
    if not ctx.mentions("torch"):
        return []
    ce_names = {
        _src(t) for n in ctx.nodes
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and _last_name(n.value) == "CrossEntropyLoss"
        for t in n.targets
    }
    hits = []
    for call in _calls(ctx):
        src = _src(call.func)
        is_ce = src.endswith("cross_entropy") or src in ce_names
        is_ce = is_ce or (isinstance(call.func, ast.Call) and _last_name(call.func) == "CrossEntropyLoss")
        if is_ce and call.args and _is_softmax(call.args[0]):
            hits.append(("FAIL", "DL_SOFTMAX_BEFORE_CE", call.lineno, "CrossEntropyLoss takes raw logits; remove the softmax."))
        if _last_name(call) == "BCELoss":
            hits.append(("WARN", "DL_BCELOSS", call.lineno, "BCELoss needs probabilities; on logits use BCEWithLogitsLoss."))
    return hits


def _clears_grad(loop: ast.AST) -> bool:
    return any(
        isinstance(n, ast.Assign) and any(isinstance(t, ast.Attribute) and t.attr == "grad" for t in n.targets)
        for n in ast.walk(loop)
    )


def _train_loop_hits(loop: ast.AST) -> list[tuple]:
    names = {_last_name(n) for n in ast.walk(loop) if isinstance(n, ast.Call)}
    if "backward" in names and "step" in names and "zero_grad" not in names and not _clears_grad(loop):
        return [("FAIL", "DL_MISSING_ZERO_GRAD", loop.lineno, "Loop calls backward() and step() but never zero_grad(); gradients pile up.")]
    return []


def _grad_off(node: ast.AST) -> bool:
    if isinstance(node, (ast.With, ast.AsyncWith)):
        return any(NO_GRAD.search(_src(item.context_expr)) for item in node.items)
    if isinstance(node, FUNC_NODES):
        return any(NO_GRAD.search(_src(d)) for d in node.decorator_list)
    return False


def _calls_model(loop: ast.AST) -> bool:
    return any(
        isinstance(n, ast.Call) and _tokens(_src(n.func)) & MODEL_WORDS and _last_name(n) not in NON_FORWARD
        for n in ast.walk(loop)
    )


def _eval_loop_hits(ctx: Ctx, loop: ast.AST) -> list[tuple]:
    if not isinstance(loop, (ast.For, ast.AsyncFor)) or not _tokens(_src(loop.iter)) & (EVAL_TOKENS | VAL_TOKENS):
        return []
    if not _calls_model(loop):
        return []
    hits = []
    if not any(_grad_off(a) for a in _ancestors(ctx, loop)):
        hits.append(("FAIL", "DL_EVAL_GRAD", loop.lineno, "Evaluation loop runs with autograd on; wrap it in torch.no_grad()/inference_mode()."))
    if not any(isinstance(n, ast.Call) and _last_name(n) == "eval" and not n.args and isinstance(n.func, ast.Attribute) for n in ctx.nodes):
        hits.append(("FAIL", "DL_EVAL_MODE", loop.lineno, "model.eval() is never called; dropout/batch-norm stay in training mode."))
    return hits


def check_dl_loops(ctx: Ctx) -> list[tuple]:
    if not ctx.mentions("torch"):
        return []
    loops = [n for n in ctx.nodes if isinstance(n, (ast.For, ast.AsyncFor, ast.While)) and ctx.touched(n)]
    hits = [hit for loop in loops for hit in _train_loop_hits(loop) + _eval_loop_hits(ctx, loop)]
    trains = any(_last_name(c) == "backward" for c in _calls(ctx))
    if trains and not re.search(r"manual_seed|seed_everything|set_seed", ctx.code):
        hits.append(("WARN", "DL_MISSING_SEED", 1, "Training code without torch.manual_seed/seed_everything."))
    return hits


def _is_transposed(node: ast.AST) -> bool:
    if isinstance(node, ast.Attribute):
        return node.attr in ("T", "mT", "mH")
    return isinstance(node, ast.Call) and _last_name(node) in ("transpose", "permute", "swapaxes", "swapdims", "t")


def _qk_left(node: ast.AST | None) -> ast.AST | None:
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.MatMult) and _is_transposed(node.right):
        return node.left
    is_mm = isinstance(node, ast.Call) and _last_name(node) in ("matmul", "bmm") and len(node.args) == 2
    return node.args[0] if is_mm and _is_transposed(node.args[1]) else None


def _left_scaled(ctx: Ctx, left: ast.AST, scope: int, state: dict) -> bool:
    if isinstance(left, ast.BinOp) and isinstance(left.op, (ast.Div, ast.Mult)):
        return True
    return isinstance(left, ast.Name) and state.get((scope, left.id)) == "scaled"


def _assign_pairs(node: ast.Assign) -> list[tuple[str, ast.AST]]:
    target, value = node.targets[0], node.value
    if isinstance(target, ast.Name):
        return [(target.id, value)]
    if isinstance(value, ast.Tuple) and len(target.elts) == len(value.elts):
        return [(t.id, v) for t, v in zip(target.elts, value.elts) if isinstance(t, ast.Name)]
    return []


def _record_one(ctx: Ctx, scope: int, name: str, value: ast.AST, state: dict) -> None:
    key, left = (scope, name), _qk_left(value)
    if isinstance(value, ast.BinOp) and isinstance(value.op, (ast.Div, ast.Mult)):
        state[key] = "scaled"
    elif left is not None:
        state[key] = "scaled" if _left_scaled(ctx, left, scope, state) else "qk"
    else:
        inherited = {state.get((scope, n.id)) for n in ast.walk(value) if isinstance(n, ast.Name)} - {None}
        if inherited:
            state[key] = "qk" if "qk" in inherited else "scaled"
        else:
            state.pop(key, None)


def _record_scale(ctx: Ctx, node: ast.AST, state: dict) -> None:
    scope = _scope_id(ctx, node)
    if isinstance(node, ast.AugAssign):
        state[(scope, node.target.id)] = "scaled"
        return
    for name, value in _assign_pairs(node):
        _record_one(ctx, scope, name, value, state)


def _softmax_input(call: ast.Call) -> ast.AST | None:
    module_fn = isinstance(call.func, ast.Attribute) and _src(call.func.value) in (
        "torch", "F", "nn.functional", "torch.nn.functional", "jax.nn", "tf.nn", "special", "scipy.special", "np"
    )
    if isinstance(call.func, (ast.Name, ast.Call)) or module_fn:
        return call.args[0] if call.args else _kw(call, "input")
    return call.func.value if isinstance(call.func, ast.Attribute) else None


def _softmax_hit(ctx: Ctx, call: ast.Call, state: dict) -> list[tuple]:
    if not _is_softmax(call) or not ctx.touched(call):
        return []
    inp = _softmax_input(call)
    left = _qk_left(inp)
    unscaled = left is not None and not _left_scaled(ctx, left, _scope_id(ctx, call), state)
    if isinstance(inp, ast.Name):
        unscaled = state.get((_scope_id(ctx, call), inp.id)) == "qk"
    if not unscaled:
        return []
    return [("FAIL", "DL_UNSCALED_ATTENTION", call.lineno, "Attention scores reach softmax without 1/sqrt(d_k) scaling.")]


def check_attention(ctx: Ctx) -> list[tuple]:
    def relevant(n: ast.AST) -> bool:
        named = isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], (ast.Name, ast.Tuple))
        scaled = isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name) and isinstance(n.op, (ast.Div, ast.Mult))
        return named or scaled or _is_softmax(n)

    state: dict = {}
    hits = []
    for node in sorted((n for n in ctx.nodes if relevant(n)), key=lambda n: (n.lineno, n.col_offset)):
        if isinstance(node, ast.Call):
            hits.extend(_softmax_hit(ctx, node, state))
        else:
            _record_scale(ctx, node, state)
    return hits


def _missing_causal_mask(call: ast.Call) -> bool:
    mask = _kw(call, "attn_mask") or _kw(call, "mask")
    if _const(_kw(call, "is_causal"), True) or (mask is not None and not _const(mask, None)):
        return False
    if _last_name(call) == "scaled_dot_product_attention":
        return True
    args = [_src(a) for a in call.args]
    return len(args) == 3 and args[0] == args[1] == args[2]


def _autoregressive_context(ctx: Ctx, call: ast.Call) -> bool:
    names = _tokens(" ".join(a.name for a in _ancestors(ctx, call) if isinstance(a, (*FUNC_NODES, ast.ClassDef))))
    if names & {"causal", "autoregressive", "gpt"}:
        return True
    return bool(names & {"decode", "decoder"}) and ctx.mentions("causal", "lm_head", "next_token", "autoregressive")


def check_causal_mask(ctx: Ctx) -> list[tuple]:
    if not ctx.mentions("torch"):
        return []
    hits = []
    for call in _calls(ctx):
        if _missing_causal_mask(call) and _autoregressive_context(ctx, call):
            hits.append(("FAIL", "DL_NO_CAUSAL_MASK", call.lineno, "Decoder self-attention without a causal mask lets tokens see the future."))
    return hits


# ---------------------------------------------------------------- python: vision


def _has_random_aug(node: ast.AST) -> bool:
    return any(
        isinstance(n, ast.Call)
        and (_last_name(n) in RANDOM_AUG or (_last_name(n).startswith("Random") and _last_name(n) != "RandomState"))
        for n in ast.walk(node)
    )


def _eval_aug_hit(name_src: str, value: ast.AST, line: int) -> list[tuple]:
    names = _tokens(name_src)
    if not names & EVAL_NAME_TOKENS or names & {"train", "tta"} or not _has_random_aug(value):
        return []
    return [("FAIL", "VISION_RANDOM_AUG_IN_EVAL", line, "Random augmentation in an evaluation transform; keep eval deterministic.")]


def _bgr_hits(ctx: Ctx) -> list[tuple]:
    reads = [
        c for c in _calls(ctx)
        if _src(c.func) == "cv2.imread" and not re.search(r"GRAYSCALE|UNCHANGED", _src(c)) and not any(_const(a, 0) for a in c.args[1:])
    ]
    if not reads or BGR_FIX.search(ctx.code):
        return []
    sev = "FAIL" if ctx.mentions("torch", "tensorflow", "keras", "timm", "onnx") else "WARN"
    return [(sev, "VISION_BGR_ORDER", reads[0].lineno, "cv2.imread gives BGR; models expect RGB. Use cv2.cvtColor(img, cv2.COLOR_BGR2RGB).")]


def check_vision(ctx: Ctx) -> list[tuple]:
    hits = []
    for node in (n for n in ctx.nodes if ctx.touched(n)):
        if isinstance(node, ast.Assign):
            hits.extend(_eval_aug_hit(" ".join(_src(t) for t in node.targets), node.value, node.lineno))
        elif isinstance(node, ast.Dict):
            pairs = [(k, v) for k, v in zip(node.keys, node.values) if isinstance(k, ast.Constant) and isinstance(k.value, str)]
            hits.extend(h for k, v in pairs for h in _eval_aug_hit(k.value, v, k.lineno))
        elif isinstance(node, ast.Call) and _last_name(node) == "random_split":
            hits.append(("WARN", "DATA_RANDOM_SPLIT", node.lineno, "Random split; if samples share a subject/field/video, split by group."))
    return hits + _bgr_hits(ctx)


# ---------------------------------------------------------------- python: RAG


def _model_constants(call: ast.Call) -> list[str]:
    values = [_kw(call, k) for k in MODEL_KWS]
    if EMBED_CALL.search(_last_name(call)) and call.args:
        values.append(call.args[0])
    return [v.value for v in values if isinstance(v, ast.Constant) and isinstance(v.value, str)]


def _system_message(node: ast.Dict) -> ast.AST | None:
    pairs = {k.value: v for k, v in zip(node.keys, node.values) if isinstance(k, ast.Constant)}
    return pairs.get("content") if _const(pairs.get("role"), "system") else None


def _context_in_system(ctx: Ctx, node: ast.AST) -> bool:
    if isinstance(node, ast.Assign):
        is_system = "system" in _tokens(" ".join(_src(t) for t in node.targets))
        return is_system and bool(_names_in(node.value) & CTX_TOKENS)
    content = _system_message(node) if isinstance(node, ast.Dict) else None
    return content is not None and bool(_names_in(content) & CTX_TOKENS)


def check_rag(ctx: Ctx) -> list[tuple]:
    calls = [n for n in ctx.nodes if isinstance(n, ast.Call)]
    models = [(c, m) for c in calls for m in _model_constants(c) if EMBED_CALL.search(_last_name(c)) or "embed" in m.lower()]
    hits = []
    if len({m for _, m in models}) > 1 and any(ctx.touched(c) for c, _ in models):
        names = ", ".join(sorted({m for _, m in models}))
        hits.append(("FAIL", "RAG_EMBEDDING_MISMATCH", models[-1][0].lineno, f"Several embedding models ({names}); index and query must use one."))
    for node in (n for n in ctx.nodes if isinstance(n, (ast.Assign, ast.Dict)) and ctx.touched(n)):
        if _context_in_system(ctx, node):
            hits.append(("FAIL", "RAG_CONTEXT_IN_SYSTEM", node.lineno, "Retrieved text placed in the system prompt; pass it as quoted data."))
    return hits


# ---------------------------------------------------------------- python: data and statistics


def _data_call_hits(ctx: Ctx, call: ast.Call) -> list[tuple]:
    name, line = _last_name(call), call.lineno
    zero = (call.args and isinstance(call.args[0], ast.Constant) and call.args[0].value == 0 and not isinstance(call.args[0].value, bool))
    if name == "fillna" and zero:
        coerced = any(isinstance(n, ast.Call) and _last_name(n) == "to_numeric" and _const(_kw(n, "errors"), "coerce") for n in ast.walk(call.func))
        if coerced:
            return [("FAIL", "DATA_COERCE_TO_ZERO", line, "Unparseable values become 0; missing is not zero. Keep NaN and count it.")]
        return [("WARN", "DATA_FILL_ZERO", line, "fillna(0) treats missing as zero; confirm that is true here.")]
    frame_kw = any(k.arg in ("on", "left_on", "right_on", "how", "left_index", "right_index") for k in call.keywords)
    is_merge = name == "merge" and isinstance(call.func, ast.Attribute) and (frame_kw or ctx.mentions("pandas", "polars"))
    if is_merge and _kw(call, "validate") is None:
        return [("FAIL", "DATA_MERGE_UNVALIDATED", line, "merge() without validate=; duplicate keys silently multiply rows.")]
    if name == "dropna" and not call.args and not call.keywords:
        return [("WARN", "DATA_DROPNA_ALL", line, "dropna() on every column; log how many rows go and why.")]
    return []


def check_data(ctx: Ctx) -> list[tuple]:
    return [hit for call in _calls(ctx) for hit in _data_call_hits(ctx, call)]


def _stat_call_hits(ctx: Ctx, call: ast.Call, corrected: bool) -> list[tuple]:
    name, hits = _last_name(call), []
    in_loop = any(isinstance(a, LOOP_NODES) for a in _ancestors(ctx, call))
    if in_loop and not corrected:
        hits.append(("FAIL", "STATS_NO_MULTIPLE_TEST_CORRECTION", call.lineno, f"{name}() repeated in a loop without Holm/BH correction."))
    if name in UNPAIRED_TESTS and len(call.args) >= 2:
        a, b = _tokens(_src(call.args[0])), _tokens(_src(call.args[1]))
        if (a & PRE_TOKENS and b & POST_TOKENS) or (a & POST_TOKENS and b & PRE_TOKENS):
            hits.append(("FAIL", "STATS_UNPAIRED_TEST", call.lineno, "Before/after data are paired; use ttest_rel or wilcoxon."))
    return hits


def check_stats(ctx: Ctx) -> list[tuple]:
    corrected, hits = bool(CORRECTION.search(ctx.code)), []
    for node in (n for n in ctx.nodes if ctx.touched(n)):
        if isinstance(node, ast.While) and P_CONDITION.search(_src(node.test)):
            hits.append(("FAIL", "STATS_P_HACKING", node.lineno, "Loop repeats until the p-value crosses a threshold (p-hacking)."))
        if isinstance(node, ast.Call) and _last_name(node) in STAT_TESTS:
            hits.extend(_stat_call_hits(ctx, node, corrected))
    return hits


PY_CHECKS = (
    check_py_comments, check_function_shape, check_handlers, check_calls, check_py_tests, check_ml,
    check_dl_loss, check_dl_loops, check_attention, check_causal_mask, check_vision, check_rag, check_data,
    check_stats,
)


# ---------------------------------------------------------------- TypeScript / JavaScript


def _split_ts(line: str) -> tuple[str, str]:
    match = TS_COMMENT.search(line)
    return (line[: match.start(2)], match.group(2)) if match else (line, "")


def _layer_violation(rel: str, code: str) -> str | None:
    match = IMPORT_SPEC.search(code)
    if not match:
        return None
    spec = match.group(1) + "/"
    if CLIENT_DIR.search(rel) and SERVER_DIR.search(spec):
        return "Client code imports server code; share types through shared/."
    if SERVER_DIR.search(rel) and CLIENT_DIR.search(spec):
        return "Server code imports client code; share types through shared/."
    return None


def _ts_line_hits(ctx: Ctx, line: str, n: int) -> list[tuple]:
    code, comment = _split_ts(line)
    rel, hits = ctx.target.rel, []
    if ctx.ext in TYPED_TS and TS_ANY.search(code):
        hits.append(("FAIL", "TS_EXPLICIT_ANY", n, "Explicit 'any'; use unknown plus a type guard or schema."))
    if "useEffect(" in code and not any(k in rel.lower() for k in ("hook", "framework", "primitive")):
        hits.append(("WARN", "TS_RAW_USE_EFFECT", n, "useEffect in product code; wrap it in a named hook."))
    if SET_TIMEOUT_0.search(code):
        hits.append(("FAIL", "WORKAROUND_HACK", n, "Zero-delay setTimeout hack."))
    if _is_test_path(rel) and TS_SKIP.search(code):
        hits.append(("FAIL", "TEST_WEAKENING", n, "Skipped or focused (.only) test."))
    layer = _layer_violation(rel, code)
    if layer:
        hits.append(("FAIL", "LAYER_BOUNDARY", n, layer))
    return hits + (_comment_hits(comment, n, SUPPRESS_TS) if comment else [])


def _ts_empty_catch(ctx: Ctx) -> list[tuple]:
    text, hits = "\n".join(ctx.lines), []
    for match in EMPTY_CATCH.finditer(text):
        start = text.count("\n", 0, match.start()) + 1
        end = text.count("\n", 0, match.end()) + 1
        if any(n in ctx.added for n in range(start, end + 1)):
            hits.append(("FAIL", "ERROR_MASKING", start, "Empty catch swallows the error."))
    return hits


def ts_checks(ctx: Ctx) -> list[tuple]:
    hits = [h for n in sorted(ctx.added) if 0 < n <= len(ctx.lines) for h in _ts_line_hits(ctx, ctx.lines[n - 1], n)]
    hits += _ts_empty_catch(ctx) + _comment_bloat(ctx, ("//", "/*", "*"))
    if _is_test_path(ctx.target.rel):
        hits += _assertion_drop(ctx, _count_ts_asserts)
    return hits


# ---------------------------------------------------------------- run


def _location(ctx: Ctx, line: int) -> tuple[str, int]:
    if ctx.cell_map and 1 <= line <= len(ctx.cell_map):
        cell, cline = ctx.cell_map[line - 1]
        return f"{ctx.target.rel}#cell{cell}", cline
    return ctx.target.rel, line


def finalize(ctx: Ctx, hits: list[tuple]) -> list[Finding]:
    out = []
    for sev, rule, line, msg in dict.fromkeys(hits):
        if sev != "WARN" and rule not in UNSUPPRESSIBLE and _allowed(ctx.lines, rule, line):
            sev = "ALLOWED"
        path, loc = _location(ctx, line)
        out.append(Finding(sev, rule, path, loc, msg))
    return out


def code_checks(ctx: Ctx) -> list[tuple]:
    if ctx.ext in TS_EXTS:
        return ts_checks(ctx)
    if ctx.ext not in PY_EXTS and ctx.ext != ".ipynb":
        return []
    if ctx.parse_error:
        return [("FAIL", "PYTHON_SYNTAX_ERROR", ctx.parse_line, ctx.parse_error)]
    return [hit for check in PY_CHECKS for hit in check(ctx)]


def _relaxed_options(opts: argparse.Namespace) -> list[Finding]:
    relaxed = [f"--{k.replace('_', '-')}={getattr(opts, k)}" for k, v in DEFAULTS.items() if getattr(opts, k) > v]
    relaxed += [f"--{k.replace('_', '-')}" for k in ("allow_config_change", "allow_test_delete") if getattr(opts, k)]
    relaxed += [f"--allow-md {p}" for p in opts.allow_md]
    out = []
    if opts.profile != "auto":
        out.append(Finding("WARN", "PROFILE_IGNORED", "<gate>", 0, "--profile has no effect; checks follow each file's type."))
    if relaxed:
        out.append(Finding("WARN", "GATE_OPTIONS_RELAXED", "<gate>", 0, "Relaxed options: " + ", ".join(relaxed) + ". Report why."))
    return out


def run_gate(args: argparse.Namespace) -> tuple[dict, int]:
    root, scope = resolve_root(args)
    targets, skipped, deleted = collect(args, root, scope)
    allow_md = {_norm_rel(p) for p in (*DEFAULT_ALLOW_MD, *args.allow_md)}
    findings = _relaxed_options(args) + check_deleted(deleted, args)
    for target in targets:
        ctx = build_ctx(target, args)
        findings += raw_checks(ctx, allow_md) + finalize(ctx, code_checks(ctx))
    if any(f.severity == "FAIL" for f in findings):
        status, code = "FAIL", EXIT_FAIL
    elif not targets and not deleted and not args.allow_empty:
        status, code = "NOTHING_CHECKED", EXIT_EMPTY
    else:
        status, code = "PASS", EXIT_PASS
    if status == "PASS" and not targets and not deleted:
        findings.append(Finding("WARN", "NOTHING_CHECKED", "<gate>", 0, "--allow-empty turned an empty check into PASS."))
    payload = {
        "status": status,
        "exit_code": code,
        "mode": args.mode,
        "profile": args.profile,
        "base": args.base,
        "files_checked": [t.rel for t in targets],
        "deleted": deleted,
        "skipped": skipped,
        "findings": [asdict(f) for f in findings],
    }
    return payload, code


def _emit(payload: dict, fmt: str) -> None:
    if fmt == "json":
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    sev = [f["severity"] for f in payload["findings"]]
    print(
        f"STATUS: {payload['status']} | mode={payload['mode']} | files={len(payload['files_checked'])} | "
        f"fail={sev.count('FAIL')} warn={sev.count('WARN')} allowed={sev.count('ALLOWED')} skipped={len(payload['skipped'])}"
    )
    order = {"FAIL": 0, "WARN": 1, "ALLOWED": 2}
    for item in sorted(payload["findings"], key=lambda f: (order.get(f["severity"], 3), f["path"], f["line"])):
        print(f"[{item['severity']}] {item['rule_id']} {item['path']}:{item['line']} - {item['message']}")
    for item in payload["skipped"]:
        print(f"[SKIPPED] {item['path']} - {item['reason']}")
    if payload["status"] == "NOTHING_CHECKED":
        print("Nothing was checked. This is NOT a pass: check --repo/--mode/--base, or use --allow-empty.")


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()
    args = parse_args(argv)
    try:
        payload, code = run_gate(args)
    except Exception as exc:
        print(f"anti_slop_gate error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    _emit(payload, args.format)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
