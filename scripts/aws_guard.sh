#!/usr/bin/env bash
# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
# Guards for the hackathon team AWS account (organisers' participant guide, DECISIONS 51). Read-only: nothing here
# creates, changes or deletes anything.
#
#   scripts/aws_guard.sh preflight   SSO session on the team account, TeamDeveloper role, ap-south-1, no static keys
#   scripts/aws_guard.sh spend       actual and forecast spend against the team budget; exit 3 at or above FREEZE_USD
#   scripts/aws_guard.sh leftovers   anything still running or billable after `make aws-down` (cleanup checklist)
#   scripts/aws_guard.sh budget      ACCOUNT_MODE=own only: create the USD 100 budget if it is missing (the one write)
#
# Profile: AWS_PROFILE (from `aws configure sso`). Budget name: TEAM_BUDGET (default Team-Budget-100USD).
#
# ACCOUNT_MODE=own (DECISIONS 55): the owner's own AWS account under the team account's rules. The same region, budget,
# freeze, instance-type, tag and log-retention limits apply; the difference is the sign-in: an IAM user's keys are
# accepted, but only for the account in OWN_ACCOUNT_ID, never the root user. Budget: Tathya-Budget-100USD.
set -euo pipefail

REGION=ap-south-1
ACCOUNT_MODE=${ACCOUNT_MODE:-team}
if [ "$ACCOUNT_MODE" = own ]; then TEAM_BUDGET=${TEAM_BUDGET:-Tathya-Budget-100USD}; else TEAM_BUDGET=${TEAM_BUDGET:-Team-Budget-100USD}; fi
FREEZE_USD=${FREEZE_USD:-80}   # the guide: at 80% stop non-essential resources and freeze new experiments
export AWS_REGION=$REGION AWS_PAGER=""

die() { echo "aws_guard: $*" >&2; exit 2; }

preflight_own() {
  [ -n "${OWN_ACCOUNT_ID:-}" ] || die "ACCOUNT_MODE=own needs OWN_ACCOUNT_ID (the 12-digit account the deployment may use)."
  [ -n "${AWS_ACCESS_KEY_ID:-}" ] && die "AWS_ACCESS_KEY_ID is set: use a named AWS_PROFILE instead of keys in the environment."
  local id arn acct
  id=$(aws sts get-caller-identity --output json 2>/dev/null) || die "no valid credentials for profile '${AWS_PROFILE:-default}'."
  arn=$(printf '%s' "$id" | python3 -c 'import json,sys; print(json.load(sys.stdin)["Arn"])')
  acct=$(printf '%s' "$id" | python3 -c 'import json,sys; print(json.load(sys.stdin)["Account"])')
  [ "$acct" = "$OWN_ACCOUNT_ID" ] || die "credentials are for a different account than OWN_ACCOUNT_ID."
  case "$arn" in
    *:root) die "signed in as the root user. Use an IAM user or role.";;
  esac
  echo "aws_guard: own account (IAM identity $(printf '%s' "$arn" | sed -E 's/.*:(user|assumed-role)\//\1 /')), region $REGION, team-account rules"
}

budget() {
  [ "$ACCOUNT_MODE" = own ] || die "the team account's budget is set by the organisers; nothing to create."
  local acct
  acct=$(aws sts get-caller-identity --query Account --output text)
  if aws budgets describe-budget --account-id "$acct" --budget-name "$TEAM_BUDGET" >/dev/null 2>&1; then
    echo "aws_guard: budget $TEAM_BUDGET already exists"; return
  fi
  aws budgets create-budget --account-id "$acct" --budget "{\"BudgetName\":\"$TEAM_BUDGET\",\"BudgetLimit\":{\"Amount\":\"100\",\"Unit\":\"USD\"},\"TimeUnit\":\"MONTHLY\",\"BudgetType\":\"COST\"}"
  echo "aws_guard: created budget $TEAM_BUDGET (USD 100 a month). Email alerts are added only with the owner's address and consent."
}

preflight() {
  if [ "$ACCOUNT_MODE" = own ]; then preflight_own; return; fi
  [ -n "${AWS_ACCESS_KEY_ID:-}" ] && die "AWS_ACCESS_KEY_ID is set. The team account allows SSO sessions only: unset it and use AWS_PROFILE."
  [ -n "${AWS_PROFILE:-}" ] || die "set AWS_PROFILE to the profile made by 'aws configure sso' (see infra/README.md)."
  aws configure get sso_session >/dev/null 2>&1 || aws configure get sso_start_url >/dev/null 2>&1 \
    || die "profile '$AWS_PROFILE' is not an SSO profile. Run 'aws configure sso' (no access keys)."
  local id arn
  id=$(aws sts get-caller-identity --output json 2>/dev/null) \
    || die "no valid session. Run: aws sso login --profile $AWS_PROFILE"
  arn=$(printf '%s' "$id" | python3 -c 'import json,sys; print(json.load(sys.stdin)["Arn"])')
  case "$arn" in
    *assumed-role/AWSReservedSSO_TeamDeveloper_*) ;;
    *) die "signed in as a role other than TeamDeveloper ($(printf '%s' "$arn" | sed -E 's/[0-9]{12}/<account>/')).";;
  esac
  [ "$(aws configure get region || echo "$REGION")" = "$REGION" ] || die "profile region must be $REGION."
  echo "aws_guard: SSO TeamDeveloper session on the team account, region $REGION"
}

spend() {
  local acct out
  acct=$(aws sts get-caller-identity --query Account --output text)
  out=$(aws budgets describe-budget --account-id "$acct" --budget-name "$TEAM_BUDGET" --output json) \
    || die "cannot read budget '$TEAM_BUDGET' (set TEAM_BUDGET if the organisers named it differently)."
  printf '%s' "$out" | FREEZE_USD=$FREEZE_USD python3 -c '
import json, os, sys
b = json.load(sys.stdin)["Budget"]
lim = float(b["BudgetLimit"]["Amount"]); spent = b.get("CalculatedSpend", {})
act = float(spent.get("ActualSpend", {}).get("Amount", 0)); fc = spent.get("ForecastedSpend", {}).get("Amount")
name, freeze = b["BudgetName"], float(os.environ["FREEZE_USD"])
print(f"budget {name}: spent USD {act:.2f} of {lim:.0f} ({act / lim:.0%})"
      + (f", forecast USD {float(fc):.2f}" if fc else ""))
print("note: AWS billing lags usage by several hours; the real figure can be higher.")
if act >= freeze:
    print(f"at or above USD {freeze:.0f}: no new resources (guide: freeze new experiments at 80%).")
    sys.exit(3)'
}

leftovers() {
  local n=0 out
  check() {  # label, command printing one line per billable thing
    out=$("${@:2}" 2>/dev/null || true)
    if [ -n "$out" ] && [ "$out" != "None" ]; then echo "LEFT: $1"; printf '%s\n' "$out" | sed 's/^/    /'; n=$((n + 1)); fi
  }
  check "EC2 instances (running or stopped)" aws ec2 describe-instances \
    --filters Name=instance-state-name,Values=pending,running,stopping,stopped \
    --query 'Reservations[].Instances[].[InstanceId,InstanceType,State.Name]' --output text
  check "unattached EBS volumes" aws ec2 describe-volumes --filters Name=status,Values=available \
    --query 'Volumes[].[VolumeId,Size]' --output text
  check "EBS snapshots owned by the account" aws ec2 describe-snapshots --owner-ids self \
    --query 'Snapshots[].[SnapshotId,VolumeSize]' --output text
  check "Elastic IPs" aws ec2 describe-addresses --query 'Addresses[].[PublicIp,AllocationId]' --output text
  check "NAT gateways" aws ec2 describe-nat-gateways --filter Name=state,Values=pending,available \
    --query 'NatGateways[].NatGatewayId' --output text
  check "load balancers" aws elbv2 describe-load-balancers --query 'LoadBalancers[].LoadBalancerName' --output text
  check "RDS instances" aws rds describe-db-instances --query 'DBInstances[].DBInstanceIdentifier' --output text
  check "SageMaker endpoints" aws sagemaker list-endpoints --query 'Endpoints[].EndpointName' --output text
  check "S3 buckets named tathya-*" sh -c "aws s3api list-buckets --query 'Buckets[].Name' --output text | tr '\t' '\n' | grep '^tathya-' || true"
  check "Parameter Store entries under /tathya/" aws ssm get-parameters-by-path --path /tathya/ --recursive \
    --query 'Parameters[].Name' --output text
  check "CloudWatch log groups /tathya/*" aws logs describe-log-groups --log-group-name-prefix /tathya/ \
    --query 'logGroups[].logGroupName' --output text
  if [ "$n" -eq 0 ]; then
    echo "aws_guard: nothing billable left in $REGION. Check Billing the next day: spend should have stopped growing."
  else
    echo "aws_guard: $n kind(s) of resource still present (above). Delete them, or run 'make aws-down' again."
    exit 4
  fi
}

case "${1:-}" in
  preflight) preflight ;;
  spend) preflight >/dev/null; spend ;;
  leftovers) preflight >/dev/null; leftovers ;;
  budget) preflight >/dev/null; budget ;;
  *) echo "usage: $0 preflight|spend|leftovers|budget" >&2; exit 64 ;;
esac
