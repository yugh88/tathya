#!/usr/bin/env bash
# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
# Replace only the web app on the running demo host, keeping its address: upload build/aws/web.tar.gz (from
# `make aws-bundle`) to the deployment bucket, then reinstall it on the instance through Session Manager.
# The API, data and certificates are untouched. A full `make aws-up` replaces the host and changes its address.
#   AWS_PROFILE=default scripts/aws_web_update.sh
set -euo pipefail
REGION=ap-south-1
BUCKET=$(terraform -chdir=infra output -raw bucket)
INSTANCE=$(terraform -chdir=infra output -raw instance_id)
URL=$(terraform -chdir=infra output -raw url)
aws s3 cp build/aws/web.tar.gz "s3://$BUCKET/bundle/web.tar.gz" --region "$REGION" --only-show-errors
CMDS=$(printf '"%s",' "set -e" "systemctl stop tathya-web" "rm -rf /opt/tathya/web" "mkdir -p /opt/tathya/web" \
  "aws s3 cp s3://$BUCKET/bundle/web.tar.gz /tmp/web.tar.gz --region $REGION --only-show-errors" \
  "tar -xzf /tmp/web.tar.gz -C /opt/tathya/web" "chown -R tathya:tathya /opt/tathya/web" \
  "systemctl start tathya-web" "sleep 4" "systemctl is-active tathya-web")
ID=$(aws ssm send-command --region "$REGION" --instance-ids "$INSTANCE" --document-name AWS-RunShellScript \
  --comment "TATHYA web-only update" --parameters "commands=[${CMDS%,}]" --query Command.CommandId --output text)
while :; do
  S=$(aws ssm get-command-invocation --region "$REGION" --command-id "$ID" --instance-id "$INSTANCE" --query Status --output text 2>/dev/null || echo Pending)
  case "$S" in Pending|InProgress|Delayed) sleep 3 ;; *) break ;; esac
done
echo "update: $S"
[ "$S" = Success ] && curl -s -o /dev/null -w "web $URL/login %{http_code}\n" "$URL/login"
