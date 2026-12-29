"""Handle short file locks and write replacements in the same folder."""

import os
import secrets
import time
from collections.abc import Callable
from pathlib import Path


def retry_locked[T](operation: Callable[[], T]) -> T:
    for delay in (0.05, 0.1, 0.2):
        try:
            return operation()
        except PermissionError:
            time.sleep(delay)
    return operation()


def replace_file(
    path: Path, data: bytes, check: Callable[[], None] | None = None
) -> None:
    # New files follow the normal creation mask. Keep existing access bits
    # when replacing a shared or private file.
    temp = path.with_name(f".{secrets.token_hex(12)}.tmp")
    target = temp.open("xb")
    try:
        with target:
            if os.name == "posix":
                try:
                    mode = path.lstat().st_mode
                except FileNotFoundError:
                    pass
                else:
                    os.fchmod(target.fileno(), mode & 0o777)
            target.write(data)

        def replace() -> None:
            if check:
                check()
            temp.replace(path)

        retry_locked(replace)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
