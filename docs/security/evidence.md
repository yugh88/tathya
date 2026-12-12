# Security evidence: requests against a local stack

Captured 2026-12-12T20:33Z against a scratch copy of the reference run (API on :8000 with default rate limits, web on :3000). Tokens and secrets are not shown.

## Response headers on every page (web)
```
Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: http://localhost:8000; connect-src 'self' http://localhost:8000; frame-ancestors 'none'; base-uri 'self'; form-action 'self'
X-Content-Type-Options: nosniff
Referrer-Policy: no-referrer
X-Frame-Options: DENY
Permissions-Policy: camera=(), microphone=(), geolocation=()
```

## The analyst calls the approve endpoint directly (maker-checker and roles are enforced in the API)
```
POST /api/approve?run=RUN-20261212T195918Z  (analyst token)
{"detail":"role 'analyst' may not 'approve'"}
HTTP 403
```

## No token, a malformed run ID, a path traversal: safe errors, no internals
```
GET /api/run (no token)
{"detail":"login required"}
HTTP 401
GET /api/run?run=../../etc/passwd
{"detail":"malformed run id"}
HTTP 422
GET /api/outputs/..%2F..%2Fetc%2Fpasswd
{"detail":"Not Found"}
HTTP 404
POST /api/facts/lot_size/correct with a malformed body
{"detail":"invalid request: reason, value"}
HTTP 422
```

## Upload validation
```
POST /api/analyses  file=not_a_pdf.pdf (text renamed .pdf)
{"detail":"PDF only: the file does not start with a PDF signature"}
HTTP 415
```

## Terraform plan (read-only, not applied): resources it would create
```
aws_cloudwatch_log_group.app
aws_default_security_group.default
aws_iam_instance_profile.instance
aws_iam_role.instance
aws_iam_role_policy.app
aws_iam_role_policy_attachment.ssm_core
aws_instance.app
aws_internet_gateway.this
aws_route_table.public
aws_route_table_association.public
aws_s3_bucket.this
aws_s3_bucket_lifecycle_configuration.this
aws_s3_bucket_ownership_controls.this
aws_s3_bucket_policy.tls_only
aws_s3_bucket_public_access_block.this
aws_s3_bucket_server_side_encryption_configuration.this
aws_s3_object.source
aws_s3_object.web
aws_security_group.web
aws_ssm_parameter.jwt
aws_subnet.public
aws_vpc.this
aws_vpc_endpoint.s3
aws_vpc_security_group_egress_rule.all
aws_vpc_security_group_ingress_rule.http
aws_vpc_security_group_ingress_rule.https

Plan: 26 to add, 0 to change, 0 to destroy.
```

Tags, from `terraform show -json` of the same plan: all taggable resources carry `Owner` and `Project=tathya`; the other 9 cannot carry tags (policies, associations, bucket settings). The instance has IMDSv2 only (`http_tokens = required`, hop limit 1) and an encrypted 20 GB gp3 root volume with the same tags.

Note: the Content-Security-Policy above is from the development server, which adds `'unsafe-eval'` for hot reload; the production build omits it, and with the same-origin API behind Caddy the API host drops out of `img-src` and `connect-src`.
