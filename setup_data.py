"""Verify the reviewed archive, or explicitly download it without replacing files."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
from urllib.error import URLError
from urllib.request import urlopen


PROJECT = Path(__file__).resolve().parent
MANIFEST = PROJECT / "docs/HISTORICAL_DATA_MANIFEST.json"


def verify(path, manifest):
    """Require both the recorded length and SHA-256 before accepting data."""
    if path.stat().st_size != manifest["size_bytes"]:
        raise ValueError(f"Size mismatch: {path}. Existing file left unchanged.")
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if digest != manifest["sha256"]:
        raise ValueError(f"SHA-256 mismatch: {path}. Existing file left unchanged.")
    return digest


def prepare(path, manifest, *, download=False):
    # lexists also catches a broken symlink: never replace an existing entry.
    if os.path.lexists(path):
        verify(path, manifest)
        return "Verified existing archive (no download)"
    if not download:
        raise FileNotFoundError(
            f"Archive missing: {path}. Run setup_data.py --download to fetch it."
        )

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=path.parent, prefix=".archive-", suffix=".part", delete=False
        ) as handle:
            temporary = Path(handle.name)
            with urlopen(manifest["url"], timeout=30) as response:
                total = 0
                while chunk := response.read(1024 * 1024):
                    total += len(chunk)
                    if total > manifest["size_bytes"]:
                        raise ValueError("Download exceeds expected archive size.")
                    handle.write(chunk)
        verify(temporary, manifest)
        # Same-filesystem hard link publishes complete verified bytes atomically.
        # Unlike replace(), link() fails if another process created the target.
        os.link(temporary, path)
        return "Downloaded and verified archive"
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true",
                        help="Download only if the destination is absent")
    parser.add_argument("--output", type=Path,
                        help="Optional alternate archive destination")
    args = parser.parse_args()
    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        path = args.output if args.output is not None else PROJECT / manifest["local_path"]
        status = prepare(path, manifest, download=args.download)
    except (OSError, ValueError, URLError) as error:
        parser.exit(1, f"Data setup failed: {error}\n")
    print(status)
    print(f"Archive: {path.resolve()}")
    print(f"SHA-256: {manifest['sha256']}")
    print("No training, scoring, or result files changed.")


if __name__ == "__main__":
    main()
