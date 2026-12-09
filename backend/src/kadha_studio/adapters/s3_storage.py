"""S3-compatible storage: Cloudflare R2 in production, MinIO locally (via S3_ENDPOINT_URL)."""

from typing import TYPE_CHECKING, Any

import aioboto3
from aiobotocore.config import AioConfig
from botocore.exceptions import BotoCoreError, ClientError

from kadha_studio.adapters.fakes.storage import validate_key
from kadha_studio.core.errors import ErrorCode, KadhaError

if TYPE_CHECKING:
    from types_aiobotocore_s3.client import S3Client

_NOT_FOUND = {"404", "NoSuchKey", "NotFound"}


def _code(exc: ClientError) -> str:
    error: dict[str, Any] = exc.response.get("Error", {})  # type: ignore[assignment]
    return str(error.get("Code", ""))


class S3Storage:
    def __init__(
        self,
        *,
        endpoint_url: str,
        bucket: str,
        access_key_id: str | None,
        secret_access_key: str | None,
        region: str = "auto",
        timeout_s: float = 10.0,
    ) -> None:
        self._bucket = bucket
        self._endpoint_url = endpoint_url
        self._session = aioboto3.Session(
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name=region,
        )
        self._config = AioConfig(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=timeout_s,
            read_timeout=timeout_s,
            retries={"max_attempts": 2, "mode": "standard"},
        )

    def _client(self) -> "Any":
        return self._session.client("s3", endpoint_url=self._endpoint_url, config=self._config)

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        async with self._client() as s3:
            client: S3Client = s3
            try:
                await client.put_object(
                    Bucket=self._bucket, Key=validate_key(key), Body=data, ContentType=content_type
                )
            except (ClientError, BotoCoreError) as exc:
                raise KadhaError(ErrorCode.PROVIDER_UNAVAILABLE, "Storage put failed") from exc

    async def get(self, key: str) -> bytes:
        async with self._client() as s3:
            client: S3Client = s3
            try:
                response = await client.get_object(Bucket=self._bucket, Key=validate_key(key))
                async with response["Body"] as body:
                    data: bytes = await body.read()
                    return data
            except ClientError as exc:
                if _code(exc) in _NOT_FOUND:
                    raise KadhaError(ErrorCode.NOT_FOUND, f"No object at key {key!r}") from exc
                raise KadhaError(ErrorCode.PROVIDER_UNAVAILABLE, "Storage get failed") from exc
            except BotoCoreError as exc:
                raise KadhaError(ErrorCode.PROVIDER_UNAVAILABLE, "Storage get failed") from exc

    async def exists(self, key: str) -> bool:
        async with self._client() as s3:
            client: S3Client = s3
            try:
                await client.head_object(Bucket=self._bucket, Key=validate_key(key))
            except ClientError as exc:
                if _code(exc) in _NOT_FOUND:
                    return False
                raise KadhaError(ErrorCode.PROVIDER_UNAVAILABLE, "Storage head failed") from exc
            except BotoCoreError as exc:
                raise KadhaError(ErrorCode.PROVIDER_UNAVAILABLE, "Storage head failed") from exc
            return True

    async def signed_url(self, key: str, expires_s: int = 3600) -> str:
        async with self._client() as s3:
            client: S3Client = s3
            url: str = await client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": validate_key(key)},
                ExpiresIn=expires_s,
            )
            return url

    async def delete(self, key: str) -> None:
        async with self._client() as s3:
            client: S3Client = s3
            try:
                await client.delete_object(Bucket=self._bucket, Key=validate_key(key))
            except (ClientError, BotoCoreError) as exc:
                raise KadhaError(ErrorCode.PROVIDER_UNAVAILABLE, "Storage delete failed") from exc

    async def ensure_bucket(self) -> bool:
        """Create the bucket if it is missing. Returns True if it was created. Local dev only."""
        async with self._client() as s3:
            client: S3Client = s3
            try:
                await client.head_bucket(Bucket=self._bucket)
            except ClientError as exc:
                if _code(exc) not in _NOT_FOUND | {"NoSuchBucket"}:
                    raise
                await client.create_bucket(Bucket=self._bucket)
                return True
            return False
