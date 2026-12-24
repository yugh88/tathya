# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Generated outputs in a private S3 bucket, downloaded through short-lived pre-signed URLs.

Off unless TATHYA_S3_BUCKET is set (the AWS deployment sets it; local runs serve files from var/outputs). The bucket
blocks all public access; the instance role may put and get objects under outputs/ only. A pre-signed URL is valid for
PRESIGN_SECONDS and names the file as an attachment, so the browser downloads it instead of opening it.
"""
from __future__ import annotations

import os
import pathlib

PRESIGN_SECONDS = int(os.environ.get("TATHYA_PRESIGN_SECONDS", "300"))
_client = None


def bucket() -> str | None:
    return os.environ.get("TATHYA_S3_BUCKET") or None


def _s3():
    global _client
    if _client is None:
        import boto3  # only needed on AWS

        _client = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "ap-south-1"))
    return _client


def key(run_id: str, version: int, name: str) -> str:
    return f"outputs/{run_id}/v{version}/{name}"


def upload_outputs(run_id: str, version: int, files: list[pathlib.Path]) -> int:
    """Copy one build's files to the bucket; returns how many were uploaded (0 when S3 is off)."""
    b = bucket()
    if not b:
        return 0
    for f in files:
        _s3().upload_file(str(f), b, key(run_id, version, f.name), ExtraArgs={"ServerSideEncryption": "AES256"})
    return len(files)


def presigned(run_id: str, version: int, name: str) -> str | None:
    b = bucket()
    if not b:
        return None
    return _s3().generate_presigned_url("get_object", ExpiresIn=PRESIGN_SECONDS, Params={
        "Bucket": b, "Key": key(run_id, version, name),
        "ResponseContentDisposition": f'attachment; filename="{name.replace("_", " ")}"'})
