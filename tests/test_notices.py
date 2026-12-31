from scripts.notices import source_notice


def test_keep_vendored_terms_from_both_comment_styles() -> None:
    block = "/**\n * Copyright A\n * Redistribution and use\n */\nexport default 1"
    lines = "// Copyright B\n// Permission to copy\nexport default 2"
    assert source_notice(block) == "Copyright A\nRedistribution and use"
    assert source_notice(lines) == "Copyright B\nPermission to copy"
    assert not source_notice("// Browser helpers\nexport default 3")
