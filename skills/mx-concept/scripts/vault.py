# /// script
# requires-python = ">=3.13"
# dependencies = ["pyyaml"]
# ///
"""Look up, archive into, and check an Obsidian vault kept in the work_sheet format.

The vault path comes from MX_VAULT_DIR. Run with uv so PyYAML is available:
    uv run vault.py names [--hook]       # known concept/entity names and aliases
    uv run vault.py find TERM...         # which pages a term matches (exit 1 if none)
    uv run vault.py archive --title T --source URL --markdown FILE [--original FILE] [--author A] [--doc-date D]
    uv run vault.py check [PATH...]      # mechanical checks on changed pages (default: git changes)
The check mirrors the starred rules in work_sheet's vault-conventions skill and its engine lint;
the rules themselves live there.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from datetime import datetime
from pathlib import Path, PurePosixPath

import yaml

EXEMPT = {"index.md", "_index.md", "log.md", "topics.md"}
GENERATED = {"wiki/index.md", "wiki/log.md", "projects/_index.md"}
PAGE_TYPES = {"source", "concept", "entity"}
NAMED = ("wiki/sources/*.md", "wiki/concepts/*.md", "wiki/entities/*.md")
ENTITY = NAMED[1:]
DESCRIBED = (*NAMED, "practice/*.md")
MAX_DESCRIPTION = 200
BAD_NAME_CHARS = set('"\\:*?<>|')
MIN_KEPT = 0.7
WIKILINK = re.compile(r"\[\[([^\]]+?)\]\]")
TOPIC_LINE = re.compile(r"^-\s+(.+?)(?:\s+—\s+(.*))?$")


class Dumper(yaml.SafeDumper):
    pass


Dumper.add_representer(type(None), lambda d, _: d.represent_scalar("tag:yaml.org,2002:null", ""))


def vault() -> Path:
    path = os.environ.get("MX_VAULT_DIR")
    if not path or not Path(path).expanduser().is_dir():
        sys.exit("MX_VAULT_DIR is not set or not a directory")
    return Path(path).expanduser()


def split(text: str) -> tuple[str | None, str]:
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---", 4)
    if end < 0:
        return None, text
    return text[4:end], text[end + 4:].lstrip("\n")


def meta_of(text: str) -> dict | None:
    raw, _ = split(text)
    try:
        meta = yaml.safe_load(raw) if raw else {}
    except yaml.YAMLError:
        return None
    return meta if isinstance(meta, dict) else ({} if meta is None else None)


def as_list(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    return [str(v) for v in value] if isinstance(value, list) else []


def link_target(link: str) -> str:
    return link.strip().removeprefix("[[").removesuffix("]]").split("|")[0].split("#")[0].strip()


def name_key(name: str) -> str:
    text = unicodedata.normalize("NFKC", name).casefold()
    text = re.sub(r"\s*\([^()]*\)\s*$", "", text)
    words = re.sub(r"[\W_]+", " ", text).split()
    return " ".join(w[:-1] if re.fullmatch(r"[a-z]{4,}", w) and w.endswith("s") else w for w in words)


def is_page(path: str, patterns: tuple[str, ...]) -> bool:
    p = PurePosixPath(path)
    return p.name not in EXEMPT and any(p.full_match(pattern) for pattern in patterns)


def tree(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*")
            if p.is_file() and not any(part.startswith(".") for part in p.relative_to(root).parts)}


def pages(root: Path, patterns: tuple[str, ...]) -> list[tuple[str, dict]]:
    out = []
    for rel in sorted(p for p in tree(root) if is_page(p, patterns)):
        out.append((rel, meta_of((root / rel).read_text()) or {}))
    return out


CJK = re.compile(r"[㐀-鿿]")


def cmd_names(args) -> None:
    if args.hook:
        # A global SessionStart hook: stay silent where the vault is not set up.
        path = Path(os.environ.get("MX_VAULT_DIR", "")).expanduser()
        if not os.environ.get("MX_VAULT_DIR") or not (path / "wiki").is_dir():
            return
        rows = [(PurePosixPath(rel).stem, [a for a in as_list(meta.get("aliases")) if CJK.search(a)][:2])
                for rel, meta in pages(path, ENTITY)]
        listing = "；".join(f"{stem}（{'、'.join(aliases)}）" if aliases else stem for stem, aliases in rows)
        print("知识库（Obsidian vault）已收录的概念和实体，括号里是部分中文别名：" + (listing or "（暂无）"))
        print("回答里第一次用到不在这份清单里、用户可能不熟的术语时，就地用一两句白话解释，并标注「未收录」；"
              "用户要展开某个概念或把它写进知识库时用 mx-concept skill。已收录的不重复解释，用户追问时再展开。")
        return
    rows = [(PurePosixPath(rel).stem, as_list(meta.get("aliases"))) for rel, meta in pages(vault(), ENTITY)]
    for stem, aliases in rows:
        print(stem + (f"\t{', '.join(aliases)}" if aliases else ""))


def cmd_find(args) -> None:
    root = vault()
    found = False
    for term in args.term:
        key = name_key(term)
        hits = [rel for rel, meta in pages(root, NAMED)
                if key in {name_key(n) for n in [PurePosixPath(rel).stem, *as_list(meta.get("aliases"))]}]
        found |= bool(hits)
        print(f"{term}\t{', '.join(hits) if hits else '未收录'}")
    sys.exit(0 if found else 1)


def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9぀-ヿ㐀-鿿가-힯]+", "-", title.lower()).strip("-")
    return slug[:60].strip("-") or "untitled"


def cmd_archive(args) -> None:
    root = vault()
    content = Path(args.markdown).read_text()
    data = Path(args.original).read_bytes() if args.original else content.encode()
    sha = hashlib.sha256(data).hexdigest()
    for source in sorted((root / "raw").glob("**/source.md")):
        if (meta_of(source.read_text()) or {}).get("sha256") == sha:
            print(source.parent.relative_to(root).as_posix())
            return
    today = datetime.now()
    base = f"raw/{today:%Y/%m}/{today:%Y-%m-%d}-{slugify(args.title)}"
    entry, n = base, 1
    while (root / entry).exists():
        n += 1
        entry = f"{base}-{n}"
    (root / entry).mkdir(parents=True)
    meta = {"title": args.title, "source": args.source}
    if args.author:
        meta["author"] = args.author
    if args.doc_date:
        meta["doc_date"] = args.doc_date
    meta |= {"captured": f"{today:%Y-%m-%dT%H:%M}", "sha256": sha}
    head = yaml.dump(meta, Dumper=Dumper, sort_keys=False, allow_unicode=True)
    # Converted web pages carry literal "[[...]]" (citation marks, [edit] links); escape them so they are not wikilinks.
    body = content.replace("[[", "[\\[")
    (root / entry / "source.md").write_text(f"---\n{head}---\n{body}")
    if args.original:
        shutil.copyfile(args.original, root / entry / f"original{Path(args.original).suffix.lower()}")
    print(entry)


def git_changes(root: Path) -> tuple[list[str], list[str]]:
    out = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "-uall", "-z"],
                         capture_output=True, text=True, check=True).stdout
    created, modified = [], []
    for item in filter(None, out.split("\0")):
        code, path = item[:2], item[3:]
        (created if code.strip() in {"??", "A"} else modified).append(path)
    return created, modified


def head_text(root: Path, path: str) -> str:
    r = subprocess.run(["git", "-C", str(root), "show", f"HEAD:{path}"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def cmd_check(args) -> None:
    root = vault()
    created, modified = git_changes(root)
    if args.path:
        wanted = {Path(p).resolve().relative_to(root.resolve()).as_posix() if Path(p).is_absolute() else p
                  for p in args.path}
        created, modified = [p for p in created if p in wanted], [p for p in modified if p in wanted]
    files = tree(root)
    stems = {PurePosixPath(p).stem for p in files}
    names = {PurePosixPath(p).name for p in files}
    topics_file = root / "wiki/topics.md"
    topics = {m.group(1).strip() for line in topics_file.read_text().splitlines()
              if (m := TOPIC_LINE.match(line.strip()))} if topics_file.exists() else set()
    problems = []
    for path in created + modified:
        if path in GENERATED or PurePosixPath(path).name == "_index.md":
            problems.append(f"{path}：由引擎生成，不能改")
            continue
        name = PurePosixPath(path).name
        if path in created and (set(name) & BAD_NAME_CHARS or name != name.strip(" ")):
            problems.append(f"{path}：文件名含有不能使用的字符")
        if not path.endswith(".md") or not (root / path).exists():
            continue
        text = (root / path).read_text()
        meta = meta_of(text)
        if path.startswith("wiki/") and PurePosixPath(path).name not in EXEMPT:
            if meta is None:
                problems.append(f"{path}：frontmatter 无法解析")
            elif meta.get("type") not in PAGE_TYPES:
                problems.append(f"{path}：type 缺失或不是 source/concept/entity")
            elif meta["type"] != "source" and not (isinstance(meta.get("sources"), list) and meta["sources"]):
                problems.append(f"{path}：concept/entity 页缺少 sources")
        meta = meta or {}
        if is_page(path, DESCRIBED):
            d = meta.get("description")
            if not (isinstance(d, str) and d.strip()) or len(d) > MAX_DESCRIPTION:
                problems.append(f"{path}：缺少 description，或超过 200 字")
            problems += [f"{path}：主题未登记：{t}" for t in as_list(meta.get("topics")) if t not in topics]
        if is_page(path, ("wiki/sources/*.md",)):
            entry = link_target(str(meta.get("raw") or "")).removesuffix(".md").rstrip("/").removesuffix("/source")
            if not (entry.startswith("raw/") and f"{entry}/source.md" in files):
                problems.append(f"{path}：raw 未指向已存档的原文")
        if PurePosixPath(path).full_match("practice/*.md") and (
                meta.get("type") != "practice" or meta.get("owner") != "human"):
            problems.append(f"{path}：frontmatter 不合规（type: practice, owner: human）")
        if path in modified and is_page(path, ENTITY):
            new_body, old_body = split(text)[1].strip(), split(head_text(root, path))[1].strip()
            if len(new_body) < MIN_KEPT * len(old_body):
                problems.append(f"{path}：内容缩减超过 30%，疑似丢失已有内容")
        for link in WIKILINK.findall(text):
            t = link_target(link.replace("\\|", "|"))
            if t and not (t in files or f"{t}.md" in files or t in stems or t in names):
                problems.append(f"{path}：链接 [[{link}]] 找不到目标")
        if path in created and is_page(path, NAMED):
            stem = PurePosixPath(path).stem
            for other, other_meta in pages(root, NAMED):
                if other == path:
                    continue
                other_stem = PurePosixPath(other).stem
                near = is_page(path, ENTITY) and is_page(other, ENTITY) and name_key(stem) in {
                    name_key(n) for n in [other_stem, *as_list(other_meta.get("aliases"))]}
                if stem.casefold() == other_stem.casefold() or near:
                    problems.append(f"{path}：与已有页面 {other} 重名或近似，请并入已有页面")
    for p in problems:
        print(p)
    print(f"checked {len(created)} new, {len(modified)} modified; {len(problems)} problem(s)")
    sys.exit(1 if problems else 0)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("names")
    p.add_argument("--hook", action="store_true", help="print the session-start context")
    p.set_defaults(func=cmd_names)
    p = sub.add_parser("find")
    p.add_argument("term", nargs="+")
    p.set_defaults(func=cmd_find)
    p = sub.add_parser("archive")
    p.add_argument("--title", required=True)
    p.add_argument("--source", required=True, help="URL or other origin of the material")
    p.add_argument("--markdown", required=True, help="file holding the Markdown text to archive")
    p.add_argument("--original", help="original file (html/pdf) to keep beside it")
    p.add_argument("--author")
    p.add_argument("--doc-date")
    p.set_defaults(func=cmd_archive)
    p = sub.add_parser("check")
    p.add_argument("path", nargs="*")
    p.set_defaults(func=cmd_check)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
