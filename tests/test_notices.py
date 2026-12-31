from pathlib import Path

import pytest

from scripts.notices import notices, read_license, source_notice


def test_keep_vendored_terms_from_both_comment_styles() -> None:
    block = "/**\n * Copyright A\n * Redistribution and use\n */\nexport default 1"
    lines = "// Copyright B\n// Permission to copy\nexport default 2"
    assert source_notice(block) == "Copyright A\nRedistribution and use"
    assert source_notice(lines) == "Copyright B\nPermission to copy"
    assert not source_notice("// Browser helpers\nexport default 3")


def test_viewer_keeps_additional_notices() -> None:
    text = Path("THIRD_PARTY.md").read_text(encoding="utf-8")
    assert text in Path("src/planja/static/standalone.html").read_text(encoding="utf-8")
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


def test_review_missing_commonjs_credit(tmp_path: Path) -> None:
    vite = tmp_path / "vite"
    vite.mkdir()
    (vite / "package.json").write_text('{"version": "1"}')
    (vite / "LICENSE.md").write_text(
        "MIT\n# Licenses of bundled dependencies\n### @rollup/plugin-commonjs\n"
        "> Copyright A\n> Permission is hereby granted"
    )
    with pytest.raises(ValueError, match="CommonJS"):
        read_license(vite, "1")


def test_review_development_code_in_viewer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    Path("frontend").mkdir()
    Path("frontend/package-lock.json").write_text(
        '{"packages":{"node_modules/example":{"dev":true,"version":"1"}}}'
    )
    with pytest.raises(ValueError, match="example.*development dependency"):
        notices([str(tmp_path / "frontend/node_modules/example/index.js")])
    with pytest.raises(ValueError, match="no bundled"):
        notices([])
