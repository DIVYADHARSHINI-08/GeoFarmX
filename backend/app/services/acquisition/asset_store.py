import hashlib
import json
import os
import tempfile

from dataclasses import dataclass
from pathlib import Path
from pydantic import BaseModel


@dataclass(frozen=True)
class StoredAsset:

    reference: str
    sha256: str


class AcquisitionAssetStore:

    def __init__(self, root: Path):

        self.root = Path(root)

    def save(self, batch: BaseModel) -> StoredAsset:

        content = json.dumps(
            batch.model_dump(mode="json"),
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8")

        digest = hashlib.sha256(content).hexdigest()

        directory = self.root / "sha256"

        directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        destination = directory / f"{digest}.json"

        if destination.exists():

            if destination.read_bytes() != content:

                raise RuntimeError(
                    "Existing asset failed integrity verification."
                )

        else:

            temporary_path = None

            try:

                with tempfile.NamedTemporaryFile(
                    dir=directory,
                    delete=False,
                ) as temporary:

                    temporary_path = Path(temporary.name)

                    temporary.write(content)
                    temporary.flush()
                    os.fsync(temporary.fileno())

                os.replace(
                    temporary_path,
                    destination,
                )

            finally:

                if (
                    temporary_path is not None
                    and temporary_path.exists()
                ):

                    temporary_path.unlink()

        return StoredAsset(
            reference=f"sha256/{digest}.json",
            sha256=digest,
        )
