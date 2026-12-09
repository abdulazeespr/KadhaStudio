"""Create the S3 bucket for local development: `python -m kadha_studio.adapters.ensure_bucket`.

Docker Compose runs this once before the api and worker start. R2 buckets are created by hand.
"""

import asyncio
import sys

from kadha_studio.adapters.factory import build_storage
from kadha_studio.adapters.s3_storage import S3Storage
from kadha_studio.config.settings import get_settings


async def main() -> int:
    settings = get_settings()
    storage = build_storage(settings)
    if not isinstance(storage, S3Storage):
        sys.stdout.write("S3_ENDPOINT_URL is not set; nothing to do.\n")
        return 0
    for attempt in range(1, 31):
        try:
            created = await storage.ensure_bucket()
        except Exception as exc:  # storage still starting
            sys.stdout.write(f"Waiting for storage ({attempt}/30): {type(exc).__name__}\n")
            await asyncio.sleep(1)
            continue
        state = "created" if created else "already exists"
        sys.stdout.write(f"Bucket {settings.s3_bucket!r} {state}.\n")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
