"""Dependency probes used by the optional container deployment profile."""

from app.core.settings import Settings


def check_redis(settings: Settings) -> None:
    if settings.redis_url is None:
        raise ValueError("Deployment Redis URL is required")
    from redis import Redis
    with Redis.from_url(
        settings.redis_url.get_secret_value(), socket_connect_timeout=2, socket_timeout=2,
    ) as client:
        if not client.ping():
            raise RuntimeError("Redis did not acknowledge PING")


def check_s3(settings: Settings) -> None:
    key, secret = settings.s3_access_key_id, settings.s3_secret_access_key
    if not (settings.s3_endpoint_url and key and secret and settings.s3_bucket):
        raise ValueError("Incomplete object storage configuration")
    import boto3
    from botocore.config import Config

    client = boto3.client(
        "s3", endpoint_url=settings.s3_endpoint_url,
        aws_access_key_id=key.get_secret_value(),
        aws_secret_access_key=secret.get_secret_value(), region_name=settings.s3_region,
        config=Config(
            connect_timeout=2, read_timeout=2, retries={"total_max_attempts": 1},
            s3={"addressing_style": "path"},
        ),
    )
    try:
        client.head_bucket(Bucket=settings.s3_bucket)
    finally:
        client.close()
