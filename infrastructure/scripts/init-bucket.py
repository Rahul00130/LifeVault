"""Create the private development bucket if it does not already exist."""

from os import environ

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError


def main() -> None:
    client = boto3.client(
        "s3",
        endpoint_url=environ["S3_ENDPOINT_URL"],
        aws_access_key_id=environ["S3_ACCESS_KEY_ID"],
        aws_secret_access_key=environ["S3_SECRET_ACCESS_KEY"],
        region_name="us-east-1",
        config=Config(s3={"addressing_style": "path"}, connect_timeout=3, read_timeout=3),
    )
    bucket = environ["S3_BUCKET"]
    try:
        try:
            client.head_bucket(Bucket=bucket)
        except ClientError as exc:
            if exc.response["Error"]["Code"] not in {"404", "NoSuchBucket", "NotFound"}:
                raise
            client.create_bucket(Bucket=bucket)
            client.head_bucket(Bucket=bucket)
    except Exception as exc:
        raise SystemExit(f"Storage initialization failed ({type(exc).__name__})") from None
    finally:
        client.close()


if __name__ == "__main__":
    main()
