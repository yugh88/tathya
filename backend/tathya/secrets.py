# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Secrets come from the environment or AWS Systems Manager Parameter Store, never from code or files in the repo.

Set TATHYA_SSM_PREFIX (for example /tathya/prod/) on the server: each secret named below that is not already in the
environment is read once at start-up as a SecureString (decrypted with the instance role's KMS grant) into this
process's environment. Values are never logged.
"""
from __future__ import annotations

import os

NAMES = ("TATHYA_JWT_SECRET", "TATHYA_JWT_SECRET_PREVIOUS", "TATHYA_DEMO_PASSWORD", "GEMINI_API_KEY", "OPENAI_API_KEY")


def load_secrets(names: tuple[str, ...] = NAMES) -> list[str]:
    """Fill missing secrets from Parameter Store; returns the names loaded (never the values)."""
    prefix = os.environ.get("TATHYA_SSM_PREFIX")
    missing = [n for n in names if not os.environ.get(n)]
    if not prefix or not missing:
        return []
    try:
        import boto3  # only needed on AWS
    except ImportError as e:
        raise RuntimeError("TATHYA_SSM_PREFIX is set but boto3 is not installed") from e
    ssm = boto3.client("ssm", region_name=os.environ.get("AWS_REGION", "ap-south-1"))
    loaded = []
    for n in missing:
        try:
            v = ssm.get_parameter(Name=prefix.rstrip("/") + "/" + n, WithDecryption=True)["Parameter"]["Value"]
        except ssm.exceptions.ParameterNotFound:
            continue
        os.environ[n] = v
        loaded.append(n)
    return loaded


def get_secret(name: str) -> str | None:
    return os.environ.get(name) or None
