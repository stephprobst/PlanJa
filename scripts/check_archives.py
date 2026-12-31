"""Check the files built for publication, including the offline viewer."""

import tarfile
import tomllib
from email.parser import BytesHeaderParser
from pathlib import Path
from zipfile import ZipFile


def check_archives(dist: Path) -> None:
    with Path("pyproject.toml").open("rb") as config:
        project = tomllib.load(config)["project"]
    release = f"planja-{project['version']}"
    viewer = "planja/static/standalone.html"
    html = Path("src", viewer).read_bytes()
    notices = {name: Path(name).read_bytes() for name in ("LICENSE", "THIRD_PARTY.md")}
    for name, text in notices.items():
        if not text.strip() or text not in html:
            raise ValueError(f"The offline viewer needs the full text of {name}.")

    with (
        tarfile.open(dist / f"{release}.tar.gz") as source,
        ZipFile(dist / f"{release}-py3-none-any.whl") as wheel,
    ):

        def read_source(name: str) -> bytes:
            file = source.extractfile(f"{release}/{name}")
            if file is None:
                raise ValueError(f"Missing {name} in the source archive.")
            return file.read()

        info = f"{release}.dist-info"
        for metadata in (read_source("PKG-INFO"), wheel.read(f"{info}/METADATA")):
            fields = BytesHeaderParser().parsebytes(metadata)
            if (
                fields["License-Expression"] != project["license"]
                or set(fields.get_all("License-File", [])) != notices.keys()
            ):
                raise ValueError(
                    "Check the licence declaration and files in both archives."
                )
        for name, text in notices.items():
            if (
                read_source(name) != text
                or wheel.read(f"{info}/licenses/{name}") != text
            ):
                raise ValueError(f"The archives must include the current {name}.")
        if read_source(f"src/{viewer}") != html or wheel.read(viewer) != html:
            raise ValueError("The archives must include the current offline viewer.")


if __name__ == "__main__":
    check_archives(Path("dist"))
