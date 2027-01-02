import base64
import hashlib
import html as _html
import json
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import unquote

# -- Path setup --------------------------------------------------------------
sys.path.insert(0, os.path.abspath("../../src"))

# -- Project information -----------------------------------------------------
project = "pytest-pep723"
copyright = "2026, Rohit Goswami"
author = "Rohit Goswami"

# -- General configuration ---------------------------------------------------
extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.viewcode",
    "sphinx.ext.intersphinx",
    "autoapi.extension",
    "sphinx_sitemap",
]

templates_path = ["_templates"]
exclude_patterns = []

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "pytest": ("https://docs.pytest.org/en/stable", None),
}

# -- Options for HTML output -------------------------------------------------
html_theme = "shibuya"
html_static_path = ["_static"]

html_context = {
    "source_type": "github",
    "source_user": "HaoZeke",
    "source_repo": "pytest-pep723",
    "source_version": "main",
    "source_docs_path": "/docs/orgmode/",
}

html_theme_options = {
    "github_url": "https://github.com/HaoZeke/pytest-pep723",
    "accent_color": "teal",
    "dark_code": True,
    "show_ai_links": False,
    "globaltoc_expand_depth": 1,
    "nav_links": [
        {
            "title": "Ecosystem",
            "children": [
                {
                    "title": "Research Portal",
                    "url": "https://research.rgoswami.me/software/",
                    "summary": "Software portfolio, adoption stats, and papers",
                    "external": True,
                },
                {
                    "title": "SciMap",
                    "url": "https://scimap.rgoswami.me/",
                    "summary": "Interactive research & software map",
                    "external": True,
                },
                {
                    "title": "eOn",
                    "url": "https://eondocs.org/",
                    "summary": "Long-timescale atomistic kinetics and saddle searches",
                    "external": True,
                },
                {
                    "title": "GPRidge",
                    "url": "https://gpridge.rgoswami.me/",
                    "summary": "Gaussian-process surrogate saddle-point acceleration",
                    "external": True,
                },
                {
                    "title": "rgpot",
                    "url": "https://rgpot.rgoswami.me/",
                    "summary": "Potential-energy library and Cap'n Proto RPC server",
                    "external": True,
                },
                {
                    "title": "rgconf",
                    "url": "https://rgconf.rgoswami.me/",
                    "summary": (
                        "Cap'n Proto configuration schema and deterministic resolver"
                    ),
                    "external": True,
                },
                {
                    "title": "rgdesc",
                    "url": "https://rgdesc.rgoswami.me/",
                    "summary": (
                        "Atomistic structural descriptors (SOAP, ACE, pair, Steinhardt)"
                    ),
                    "external": True,
                },
                {
                    "title": "rgmin",
                    "url": "https://rgmin.rgoswami.me/",
                    "summary": "Local first-order minimization",
                    "external": True,
                },
                {
                    "title": "rgsaddle",
                    "url": "https://rgsaddle.rgoswami.me/",
                    "summary": "Band, minimum-mode, and IRC saddle sessions",
                    "external": True,
                },
                {
                    "title": "cpmdc",
                    "url": "https://cpmdc.rgoswami.me/",
                    "summary": "Stable C ABI and Cap'n Proto interface for OpenCPMD",
                    "external": True,
                },
                {
                    "title": "rgsafemath",
                    "url": "https://rgsafemath.rgoswami.me/",
                    "summary": "Certified IEEE-754 kernels & Q16.112 Ozaki-II GEMM",
                    "external": True,
                },
                {
                    "title": "d-SEAMS",
                    "url": "https://docs.dseams.info/",
                    "summary": (
                        "Deferred structural elucidation for molecular trajectories"
                    ),
                    "external": True,
                },
                {
                    "title": "rgpycrumbs",
                    "url": "https://rgpycrumbs.rgoswami.me/",
                    "summary": "Reproducible scientific Python CLI & plotting helpers",
                    "external": True,
                },
                {
                    "title": "chemparseplot",
                    "url": "https://chemparseplot.rgoswami.me/",
                    "summary": "Publication plots for NEB, surfaces, and trajectories",
                    "external": True,
                },
                {
                    "title": "anneal",
                    "url": "https://anneal.rgoswami.me/",
                    "summary": "Simulated annealing, nested sampling & HMC in Rust",
                    "external": True,
                },
                {
                    "title": "rsx-rs",
                    "url": "https://rsx.rgoswami.me/",
                    "summary": "Exact Gram and certified statistical genetics kernels",
                    "external": True,
                },
            ],
        },
        {
            "title": "PyPI",
            "url": "https://pypi.org/project/pytest-pep723/",
            "external": True,
        },
    ],
}

html_sidebars = {
    "**": [
        "sidebars/localtoc.html",
        "sidebars/repo-stats.html",
        "sidebars/edit-this-page.html",
    ],
}

autoapi_dirs = ["../../src/pytest_pep723"]
html_baseurl = "https://pytest-pep723.rgoswami.me/"

# -- Discoverability and SEO -------------------------------------------------
sitemap_url_scheme = "{link}"
html_extra_path = [
    "robots.txt",
    "llms.txt",
    "llms-full.txt",
    "_headers",
    "_routes.json",
    "404.html",
]


def _inline_org_to_markdown(line: str, base_url: str) -> str:
    def _replace_link(match: re.Match[str]) -> str:
        target = match.group(1).strip()
        label = (match.group(2) or target).strip()
        if target.startswith("file:"):
            rel = target[5:].removesuffix(".org") + ".html"
            target = f"{base_url}/{rel.lstrip('./')}"
        return f"[{label}]({target})"

    text = re.sub(r"\[\[([^\]]+)\](?:\[([^\]]+)\])?\]", _replace_link, line)
    text = re.sub(r"(?<!\w)[~=]([^~=\n]+)[~=](?!\w)", r"`\1`", text)
    return text


def _org_to_markdown(text: str, base_url: str) -> str:
    out: list[str] = []
    in_src = False
    in_example = False
    in_export = False
    in_quote = False
    skip_rst_block = False
    for raw in text.splitlines():
        low = raw.strip().lower()
        if not in_src and not in_example and not in_export:
            if low.startswith("#+title:"):
                out.append("# " + raw.split(":", 1)[1].strip())
                out.append("")
                continue
            if re.match(r"^#\+(options|author|date|startup|property|name|attr_):", low):
                continue
            if low.startswith("#+begin_src"):
                parts = raw.strip().split(None, 2)
                lang = parts[1] if len(parts) > 1 else ""
                out.append(f"```{lang}")
                in_src = True
                continue
            if low.startswith("#+begin_example"):
                out.append("```text")
                in_example = True
                continue
            if low.startswith("#+begin_export"):
                in_export = True
                skip_rst_block = False
                continue
            if low.startswith("#+begin_quote"):
                in_quote = True
                continue
            if low.startswith("#+end_quote"):
                in_quote = False
                continue
            if re.match(r"^#\+caption:", low):
                out.append("*" + raw.split(":", 1)[1].strip() + "*")
                continue
            heading = re.match(r"^(\*+)\s+(.*)$", raw)
            if heading:
                level = min(len(heading.group(1)) + 1, 6)
                out.append(
                    "#" * level
                    + " "
                    + _inline_org_to_markdown(heading.group(2).strip(), base_url)
                )
                continue
            if re.match(r"^\|[-+]+\|$", raw.strip()):
                out.append(raw.replace("+", "|"))
                continue
            converted = _inline_org_to_markdown(raw, base_url)
            if in_quote and converted.strip():
                out.append(f"> {converted}")
            else:
                out.append(converted)
        elif in_src:
            if low.startswith("#+end_src"):
                out.append("```")
                in_src = False
            else:
                out.append(raw)
        elif in_example:
            if low.startswith("#+end_example"):
                out.append("```")
                in_example = False
            else:
                out.append(raw)
        elif in_export:
            if low.startswith("#+end_export"):
                in_export = False
                skip_rst_block = False
                continue
            stripped = raw.strip()
            if stripped.startswith(".. "):
                skip_rst_block = True
                continue
            if skip_rst_block:
                if not stripped or raw.startswith((" ", "\t")):
                    continue
                skip_rst_block = False
            if re.match(r"^[=\-~^`:#\"'+*]+$", stripped):
                continue
            prose = re.sub(
                r":doc:`([^`<]+?)(?:\s*<([^>]+)>)?`",
                lambda m: (
                    f"[{m.group(1).strip()}]"
                    f"({base_url}/{(m.group(2) or m.group(1)).strip()}.html)"
                ),
                raw,
            )
            prose = re.sub(r"``([^`]+)``", r"`\1`", prose)
            out.append(prose)
    rendered = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
    return rendered + "\n"


def _write_discovery_artifacts(app, exception):
    if exception is not None or app.builder.name != "html":
        return
    repo_root = Path(__file__).resolve().parents[2]
    org_root = repo_root / "docs" / "orgmode"
    out_dir = Path(app.outdir)
    base_url = (getattr(app.config, "html_baseurl", "") or "").rstrip("/")

    for filename in ("CITATION.cff", "codemeta.json"):
        src = repo_root / filename
        if src.is_file():
            shutil.copy2(src, out_dir / filename)

    guide_file = Path(__file__).resolve().parent / "llms.txt"
    guide_text = (
        guide_file.read_text(encoding="utf-8").strip() if guide_file.is_file() else ""
    )
    if guide_text:
        (out_dir / "index.md").write_text(guide_text + "\n", encoding="utf-8")

    sections: list[str] = []
    if guide_text:
        sections.append(f"<!-- source: docs/source/llms.txt -->\n\n{guide_text}")
    for page in sorted(org_root.rglob("*.org")):
        rel_org = page.relative_to(org_root)
        md_text = _org_to_markdown(page.read_text(encoding="utf-8"), base_url)
        if rel_org.as_posix() != "index.org":
            md_dest = out_dir / rel_org.with_suffix(".md")
            md_dest.parent.mkdir(parents=True, exist_ok=True)
            md_dest.write_text(md_text, encoding="utf-8")
        rel_repo = page.relative_to(repo_root).as_posix()
        sections.append(f"<!-- source: {rel_repo} -->\n\n{md_text.strip()}")

    (out_dir / "llms-full.txt").write_text(
        "\n\n---\n\n".join(sections) + "\n",
        encoding="utf-8",
    )

    skill_slug = "pytest-pep723"
    skill_desc = (
        "Look up pytest-pep723 installation, CLI flags, pyproject.toml configuration, "
        "and PEP 723 script testing workflows."
    )
    skill_md = "\n".join(
        [
            "---",
            f"name: {skill_slug}",
            f"description: {skill_desc}",
            "version: 1.0.0",
            "---",
            "",
            "# pytest-pep723 Guide",
            "",
            "Use this skill when running pytest suites against "
            "PEP 723 inline-metadata Python scripts.",
            "",
            "## Discovery endpoints",
            "",
            f"- Concise guide: `{base_url}/llms.txt`",
            f"- Full manual: `{base_url}/llms-full.txt`",
            f"- Security contact (RFC 9116): `{base_url}/.well-known/security.txt`",
            f"- Citation metadata: `{base_url}/CITATION.cff`",
            f"- CodeMeta JSON-LD: `{base_url}/codemeta.json`",
            "",
            "## Content negotiation",
            "",
            f"Request public pages on `{base_url}/` with `Accept: text/markdown` "
            "to receive Markdown with `x-markdown-tokens`, `Vary: Accept`, "
            "`Content-Signal`, and RFC 8288 `Link` headers.",
            "",
        ]
    )
    well_known = out_dir / ".well-known" / "agent-skills"
    skill_dir = well_known / skill_slug
    skill_dir.mkdir(parents=True, exist_ok=True)
    skill_path = skill_dir / "SKILL.md"
    skill_path.write_text(skill_md, encoding="utf-8")
    digest = hashlib.sha256(skill_path.read_bytes()).hexdigest()
    payload = {
        "$schema": "https://schemas.agentskills.io/discovery/0.2.0/schema.json",
        "skills": [
            {
                "name": skill_slug,
                "type": "skill-md",
                "description": skill_desc,
                "url": f"{base_url}/.well-known/agent-skills/{skill_slug}/SKILL.md",
                "digest": f"sha256:{digest}",
            }
        ],
    }
    (well_known / "index.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (out_dir / ".well-known" / "security.txt").write_text(
        """-----BEGIN PGP SIGNED MESSAGE-----
Hash: SHA512

Contact: mailto:rgoswami@ieee.org
Contact: https://github.com/HaoZeke/pytest-pep723/security/advisories/new
Expires: 2027-12-31T23:59:59.000Z
Encryption: openpgp4fpr:74b1f67d8e43a94a755407689ccce36402cb49a6
Preferred-Languages: en
Canonical: https://pytest-pep723.rgoswami.me/.well-known/security.txt

-----BEGIN PGP SIGNATURE-----

iHUEARYKAB0WIQTLWnIjE7Jxfx+YNxaG0nKo6W94UwUCazcQnwAKCRCG0nKo6W94
UyOSAP4kPLQdp1ASF7T41J72O6RM9JXAxzZaJDYpPKDOdQOlFgD/Q39j7RjaYzI7
WBmMi99tLPHE76xUVc1kYtfBh31ZDwY=
=jeGS
-----END PGP SIGNATURE-----
""",
        encoding="utf-8",
    )


def _link_org_chapter(app, pagename, templatename, context, doctree):
    """Point the edit link at the chapter, omitting generated reference pages."""
    chapter = Path(app.srcdir).parent / "orgmode" / f"{pagename}.org"
    if context.get("page_source_suffix"):
        context["page_source_suffix"] = ".org" if chapter.is_file() else None


def _drop_foreign_fonts(app, exception):
    """Take the font rules that name another host out of the style sheets.

    The policy of this site allows its own fonts alone. A browser reports a
    refused font rule on every page, also for a font that no text uses.
    """
    if exception is not None or app.builder.format != "html":
        return
    foreign = re.compile(r"@font-face\s*\{[^{}]*url\(\s*[\"']?https?://[^{}]*\}")
    for sheet in (Path(app.outdir) / "_static").rglob("*.css"):
        styles = sheet.read_text(encoding="utf-8")
        own = foreign.sub("", styles)
        if own != styles:
            sheet.write_text(own, encoding="utf-8")


_SCRIPT_TAG_RE = re.compile(
    r"<script\b([^>]*)>(.*?)</script>", re.IGNORECASE | re.DOTALL
)
_SCRIPT_ATTR_RE = re.compile(
    r"""([a-zA-Z_:][-a-zA-Z0-9_:.]*)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?"""
)
_EXECUTABLE_SCRIPT_TYPES = frozenset(
    {
        "",
        "text/javascript",
        "application/javascript",
        "text/ecmascript",
        "application/ecmascript",
        "module",
    }
)
_FINGERPRINTED_ASSET_RE = re.compile(r"\.[0-9a-f]{8,}\.(?:css|js)$", re.IGNORECASE)
_CSP_HEADER_RE = re.compile(
    r"^([ \t]*Content-Security-Policy:[ \t]*)(.+)$", re.IGNORECASE | re.MULTILINE
)


def _parse_script_attrs(attr_text):
    attrs = {}
    for m in _SCRIPT_ATTR_RE.finditer(attr_text):
        key = m.group(1).lower()
        val = (
            m.group(2)
            if m.group(2) is not None
            else (m.group(3) if m.group(3) is not None else (m.group(4) or ""))
        )
        attrs[key] = _html.unescape(val)
    return attrs


def _harden_scripts_and_headers(app, exception):
    if exception is not None or app.builder.name not in ("html", "dirhtml"):
        return
    root = Path(app.outdir).resolve()
    sri_cache = {}
    inline_hashes = set()
    for page in sorted(root.rglob("*.html")):
        rel = page.relative_to(root)
        if rel.parts and rel.parts[0] in ("_static", "_sources"):
            continue
        original = page.read_text(encoding="utf-8")
        page_dir = page.parent.resolve()

        def replace(match, _page_dir=page_dir):
            attrs_text, body = match.group(1), match.group(2)
            attrs = _parse_script_attrs(attrs_text)
            if "src" not in attrs:
                stype = attrs.get("type", "").split(";", 1)[0].strip().lower()
                if stype in _EXECUTABLE_SCRIPT_TYPES and body:
                    digest = base64.b64encode(
                        hashlib.sha256(body.encode("utf-8")).digest()
                    ).decode("ascii")
                    inline_hashes.add(f"'sha256-{digest}'")
                return match.group(0)
            src = attrs.get("src", "").strip()
            if not src or src.startswith(
                ("http://", "https://", "//", "data:", "blob:")
            ):
                return match.group(0)
            clean_src = unquote(src.split("?", 1)[0].split("#", 1)[0])
            if not clean_src:
                return match.group(0)
            target = (
                root / clean_src.lstrip("/")
                if clean_src.startswith("/")
                else _page_dir / clean_src
            )
            try:
                resolved = target.resolve()
            except OSError:
                return match.group(0)
            if not resolved.is_relative_to(root) or not resolved.is_file():
                return match.group(0)
            integrity = sri_cache.get(resolved)
            if integrity is None:
                integrity = "sha384-" + base64.b64encode(
                    hashlib.sha384(resolved.read_bytes()).digest()
                ).decode("ascii")
                sri_cache[resolved] = integrity
            if "integrity" in attrs:
                if attrs["integrity"] == integrity:
                    return match.group(0)
                updated_attrs = re.sub(
                    r"""\bintegrity\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'=<>`]+)""",
                    f'integrity="{integrity}"',
                    attrs_text,
                    count=1,
                    flags=re.IGNORECASE,
                )
                return f"<script{updated_attrs}>{body}</script>"
            return f'<script{attrs_text} integrity="{integrity}">{body}</script>'

        updated = _SCRIPT_TAG_RE.sub(replace, original)
        if updated != original:
            page.write_text(updated, encoding="utf-8")

    headers_path = root / "_headers"
    if not headers_path.is_file():
        return
    sorted_hashes = sorted(inline_hashes)

    def rewrite_policy(match):
        prefix, policy = match.group(1), match.group(2)
        out_directives = []
        for directive in (d.strip() for d in policy.split(";") if d.strip()):
            parts = directive.split()
            if parts and parts[0].lower() == "script-src":
                filtered = [
                    tok for tok in parts[1:] if tok.lower() != "'unsafe-inline'"
                ]
                new_tokens = []
                inserted = False
                for tok in filtered:
                    new_tokens.append(tok)
                    if not inserted and tok.lower() == "'self'":
                        for h in sorted_hashes:
                            if h not in filtered:
                                new_tokens.append(h)
                        inserted = True
                if not inserted:
                    for h in sorted_hashes:
                        if h not in new_tokens:
                            new_tokens.append(h)
                out_directives.append("script-src " + " ".join(new_tokens))
            else:
                out_directives.append(directive)
        return prefix + "; ".join(out_directives)

    text = headers_path.read_text(encoding="utf-8")
    rewritten = _CSP_HEADER_RE.sub(rewrite_policy, text)
    existing_headings = {
        line.strip()
        for line in rewritten.splitlines()
        if line and not line[0].isspace()
    }
    static_dir = root / "_static"
    additions = []
    if static_dir.is_dir():
        for asset in sorted(static_dir.rglob("*")):
            if asset.is_file() and _FINGERPRINTED_ASSET_RE.search(asset.name):
                rel_path = "/" + asset.relative_to(root).as_posix()
                if rel_path not in existing_headings:
                    additions.append(
                        f"{rel_path}\n"
                        "  ! Cache-Control\n"
                        "  Cache-Control: public, max-age=31536000, immutable"
                    )
    if additions:
        rewritten = rewritten.rstrip("\n") + "\n\n" + "\n\n".join(additions) + "\n"
    if rewritten != text:
        headers_path.write_text(rewritten, encoding="utf-8")


def setup(app):
    app.connect("html-page-context", _link_org_chapter)
    app.connect("build-finished", _write_discovery_artifacts)
    app.connect("build-finished", _drop_foreign_fonts)
    app.connect("build-finished", _harden_scripts_and_headers, priority=950)
