#!/usr/bin/env bash
set -euo pipefail
umask 077
export PATH="$HOME/.local/bin:$PATH"
region=ap-southeast-2
state="$HOME/.local/share/nvda-ec2"
mkdir -p "$state"
cloud() { aws --profile mlops-activity --region "$region" --no-cli-pager "$@"; }

plan=$(cloud freetier get-account-plan-state)
jq -e '.accountPlanType == "FREE" and .accountPlanStatus == "ACTIVE" and .accountPlanRemainingCredits.amount >= 35' <<< "$plan" >/dev/null
identity=$(cloud sts get-caller-identity --query Account --output text)
[[ "$identity" == "736855756079" ]]
if [[ -s "$state/instance-id" ]]; then
    echo "Existing course host: $(cat "$state/instance-id")"
    exit 0
fi

[[ -f "$state/id_ed25519" ]] || ssh-keygen -q -t ed25519 -N '' -f "$state/id_ed25519"
ssh_ip=$(curl -4fsS --noproxy '*' --max-time 10 https://checkip.amazonaws.com)
[[ "$ssh_ip" =~ ^([0-9]{1,3}[.]){3}[0-9]{1,3}$ ]]
key=nvda-23i0630-week
group_name=nvda-23i0630-week
cloud ec2 import-key-pair --key-name "$key" --public-key-material "fileb://$state/id_ed25519.pub" >/dev/null
group=$(cloud ec2 create-security-group --vpc-id vpc-0bc22bf3db6bd38da --group-name "$group_name" \
  --description 'Temporary NVDA assessment service' --query GroupId --output text)
printf '%s\n' "$group" > "$state/group-id"
permissions=$(jq -cn --arg ip "$ssh_ip/32" '[
  {IpProtocol:"tcp",FromPort:22,ToPort:22,IpRanges:[{CidrIp:$ip,Description:"Course administration"}]},
  {IpProtocol:"tcp",FromPort:80,ToPort:80,IpRanges:[{CidrIp:"0.0.0.0/0",Description:"Certificate validation and HTTPS redirect"}]},
  {IpProtocol:"tcp",FromPort:443,ToPort:443,IpRanges:[{CidrIp:"0.0.0.0/0",Description:"Authenticated assessment API"}]}]')
cloud ec2 authorize-security-group-ingress --group-id "$group" --ip-permissions "$permissions" >/dev/null
instance=$(cloud ec2 run-instances --count 1 --client-token nvda-23i0630-course-week-1 \
  --image-id ami-06f2a517161a81b87 --instance-type c7i-flex.large --key-name "$key" \
  --network-interfaces "DeviceIndex=0,SubnetId=subnet-031ebf6cb720e48a1,Groups=$group,AssociatePublicIpAddress=true" \
  --block-device-mappings 'DeviceName=/dev/sda1,Ebs={VolumeSize=24,VolumeType=gp3,Encrypted=true,DeleteOnTermination=true}' \
  --metadata-options HttpTokens=required,HttpEndpoint=enabled,HttpPutResponseHopLimit=1 \
  --instance-initiated-shutdown-behavior terminate --user-data file://aws/course-bootstrap.sh \
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=nvda-23i0630-week},{Key=Purpose,Value=course-assessment}]' \
  --query 'Instances[0].InstanceId' --output text)
printf '%s\n' "$instance" > "$state/instance-id"
cloud ec2 describe-instances --instance-ids "$instance" --query 'Reservations[0].Instances[0].{Id:InstanceId,IP:PublicIpAddress,State:State.Name}'
