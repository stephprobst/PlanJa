from pathlib import Path

import pytest

from scripts.notices import (
    check_assets,
    check_licences,
    notices,
    read_license,
    source_notice,
)


def test_keep_vendored_terms_from_both_comment_styles() -> None:
    block = "/**\n * Copyright A\n * Redistribution and use\n */\nexport default 1"
    lines = "// Copyright B\n// Permission to copy\nexport default 2"
    assert source_notice(block) == "Copyright A\nRedistribution and use"
    assert source_notice(lines) == "Copyright B\nPermission to copy"
    assert not source_notice("// Browser helpers\nexport default 3")


def test_viewer_keeps_additional_notices() -> None:
    text = Path("THIRD_PARTY.md").read_text(encoding="utf-8")
    viewer = Path("src/planja/static/standalone.html").read_text(encoding="utf-8")
    assert text in viewer
    assert Path("LICENSE").read_text(encoding="utf-8") in viewer
    for name in ("jquery", "dom-to-image", "markdown-rs"):
        terms = Path(f"scripts/licenses/{name}.txt").read_text(encoding="utf-8").strip()
        assert terms and terms in text
    assert "John Resig" in text
    assert "Anatolii Saienko" in text
    assert "Paul Bakaus" in text
    assert text.count("Copyright (c) 2022 Titus Wormer") == 1
    assert "micromark-util-edit-map " in text
    assert "micromark-extension-gfm-table " in text
    assert "@types/" not in text
    assert "tailwindcss " in text
    graphlib = text.split("## @dagrejs/graphlib ")[1].split("\n## ")[0]
    assert "Permission is hereby granted" in graphlib
    assert "Copyright (c) 2014, Chris Pettitt" in graphlib
    assert "3. Neither the name of the copyright holder" in graphlib
    assert "Copyright (c) 2013 James Halliday" in text
    assert "Copyright Joyent, Inc. and other Node contributors" in text
    assert "The MIT License (MIT) (for portions derived from Feather)" in text
    assert "Copyright (c) 2013-2023 Cole Bemis" in text
    assert "@rollup/plugin-commonjs" in text
    assert "RollupJS Plugin Contributors" in text
    font = Path("frontend/src/excalifont/LICENSE").read_text(encoding="utf-8").strip()
    assert "SIL OPEN FONT LICENSE Version 1.1" in font
    assert font.endswith("OTHER DEALINGS IN THE FONT SOFTWARE.")
    assert font in text
    css = viewer.split("<style>", 1)[1].split("</style>", 1)[0]
    check_assets(css)


@pytest.mark.parametrize(
    "asset",
    [
        'url("data:image/svg+xml,%3Csvg%3E")',
        "url(data:font/woff2;base64,AAAA)",
        "url(/assets/font.woff2)",
        'image-set("icon.png" 1x)',
        '@import "other.css"',
    ],
)
def test_css_needs_review_for_other_assets(asset: str) -> None:
    with pytest.raises(ValueError, match="Review"):
        check_assets(asset)


def test_review_licences_when_code_enters_or_leaves_the_bundle() -> None:
    approved = "MIT AND OFL-1.1"
    package = {"name": "example", "version": "1", "license": "Apache-2.0"}
    with pytest.raises(ValueError, match="Apache-2.0.*npm/example@1"):
        check_licences([package], approved)
    updated = approved + " AND Apache-2.0"
    check_licences([package], updated)
    with pytest.raises(ValueError, match="project.license"):
        check_licences([], updated)


def test_graphlib_has_additional_terms_beyond_its_npm_declaration() -> None:
    graphlib = {"name": "@dagrejs/graphlib", "version": "1", "license": "MIT"}
    with pytest.raises(ValueError, match="BSD-3-Clause"):
        check_licences([graphlib], "MIT AND OFL-1.1")


def test_review_missing_commonjs_credit(tmp_path: Path) -> None:
    vite = tmp_path / "vite"
    vite.mkdir()
    (vite / "package.json").write_text('{"version": "1"}')
    (vite / "LICENSE.md").write_text(
        "MIT\n# Licenses of bundled dependencies\n### @rollup/plugin-commonjs\n"
        "> Copyright A\n> Permission is hereby granted"
    )
    with pytest.raises(ValueError, match="CommonJS"):
        read_license(vite, {"version": "1"})


def test_installed_licence_must_match_the_lockfile(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text('{"version":"1","license":"ISC"}')
    with pytest.raises(ValueError, match="lockfile"):
        read_license(tmp_path, {"version": "1", "license": "MIT"})


def test_review_development_code_in_viewer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    Path("frontend").mkdir()
    Path("frontend/package-lock.json").write_text(
        '{"packages":{"node_modules/example":{"dev":true,"version":"1"}}}'
    )
    for name in ("index.js", "style.css"):
        with pytest.raises(ValueError, match="example.*development dependency"):
            notices([str(tmp_path / "frontend/node_modules/example" / name)], "")
    with pytest.raises(ValueError, match="no bundled"):
        notices([], "")
