"""Bounded JPEG normalization for the catalogue photo subprocess."""

import os
import sys
import warnings
from pathlib import Path

from PIL import Image, ImageOps

MAX_IMAGE_BYTES = 5 * 1024 * 1024
FORMATS = ("JPEG", "PNG", "WEBP")


def decode(source: Path, destination: Path) -> None:
    if source.stat().st_size > MAX_IMAGE_BYTES:
        raise ValueError("image size")
    Image.MAX_IMAGE_PIXELS = 20_000_000
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(source, formats=FORMATS) as probe:
            probe.verify()
        with Image.open(source, formats=FORMATS) as original:
            image = ImageOps.exif_transpose(original).convert("RGB")
            image.thumbnail((2000, 2000))
            with destination.open("xb") as result:
                image.save(result, format="JPEG", quality=88)


def main() -> None:
    if os.name == "posix":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (400 * 1024 ** 2,) * 2)
        resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_IMAGE_BYTES,) * 2)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    decode(Path(sys.argv[1]), Path(sys.argv[2]))


if __name__ == "__main__":
    main()
