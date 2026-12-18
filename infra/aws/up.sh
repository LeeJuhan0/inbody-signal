#!/bin/bash
# 시연용 AWS 리소스를 한 번 만든다. 관리자 자격으로, 저장소 루트에서: AWS_PROFILE=<프로필> infra/aws/up.sh
# 다시 돌려도 이미 있는 것은 건너뛴다. EC2 는 Name 태그로 찾는다.
set -euo pipefail
export AWS_DEFAULT_REGION=ap-northeast-2 AWS_PAGER=""
NAME=inbody-signal
PARAMS=/inbody-signal/prod
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
REPO=$(gh repo view --json nameWithOwner -q .nameWithOwner)
BUCKET=$NAME-$ACCOUNT
HERE=$(dirname "$0")
quiet() { "$@" > /dev/null 2>&1 || true; }

# 이미지 저장소, 백업과 초기 덤프 버킷
quiet aws ecr create-repository --repository-name $NAME
quiet aws s3api create-bucket --bucket "$BUCKET" --create-bucket-configuration LocationConstraint=$AWS_DEFAULT_REGION
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true

# EC2 권한: SSM 접속, 비밀 값 읽기, Bedrock 호출, 이미지 받기, 버킷
quiet aws iam create-role --role-name $NAME-ec2 --assume-role-policy-document \
  '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":"sts:AssumeRole","Principal":{"Service":"ec2.amazonaws.com"}}]}'
aws iam attach-role-policy --role-name $NAME-ec2 --policy-arn arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore
aws iam attach-role-policy --role-name $NAME-ec2 --policy-arn arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly
aws iam put-role-policy --role-name $NAME-ec2 --policy-name app --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[
  {\"Effect\":\"Allow\",\"Action\":[\"ssm:GetParameter\",\"ssm:GetParametersByPath\"],\"Resource\":\"arn:aws:ssm:$AWS_DEFAULT_REGION:$ACCOUNT:parameter$PARAMS*\"},
  {\"Effect\":\"Allow\",\"Action\":\"bedrock:InvokeModel\",\"Resource\":\"*\"},
  {\"Effect\":\"Allow\",\"Action\":[\"s3:GetObject\",\"s3:PutObject\"],\"Resource\":\"arn:aws:s3:::$BUCKET/*\"}]}"
if ! aws iam get-instance-profile --instance-profile-name $NAME-ec2 > /dev/null 2>&1; then
  aws iam create-instance-profile --instance-profile-name $NAME-ec2 > /dev/null
  aws iam add-role-to-instance-profile --instance-profile-name $NAME-ec2 --role-name $NAME-ec2
  sleep 15
fi

# 기본 VPC 에 보안그룹. 22 는 열지 않는다(접속과 배포는 SSM). 초안: 80, 443 전체 공개
VPC=$(aws ec2 describe-vpcs --filters Name=is-default,Values=true --query 'Vpcs[0].VpcId' --output text)
SG=$(aws ec2 describe-security-groups --filters Name=group-name,Values=$NAME-ec2 Name=vpc-id,Values="$VPC" --query 'SecurityGroups[0].GroupId' --output text)
if [ "$SG" = None ]; then
  SG=$(aws ec2 create-security-group --group-name $NAME-ec2 --description "$NAME web" --vpc-id "$VPC" --query GroupId --output text)
  for port in 80 443; do aws ec2 authorize-security-group-ingress --group-id "$SG" --protocol tcp --port $port --cidr 0.0.0.0/0 > /dev/null; done
fi

# EC2 t3.micro 와 고정 IP
INSTANCE=$(aws ec2 describe-instances --filters Name=tag:Name,Values=$NAME Name=instance-state-name,Values=pending,running,stopped \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)
if [ "$INSTANCE" = None ]; then
  AMI=$(aws ssm get-parameter --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 --query Parameter.Value --output text)
  INSTANCE=$(aws ec2 run-instances --image-id "$AMI" --instance-type t3.micro --security-group-ids "$SG" \
    --iam-instance-profile Name=$NAME-ec2 --user-data "file://$HERE/user-data.sh" \
    --block-device-mappings 'DeviceName=/dev/xvda,Ebs={VolumeSize=20,VolumeType=gp3,Encrypted=true}' \
    --metadata-options HttpTokens=required,HttpPutResponseHopLimit=2 \
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$NAME}]" --query 'Instances[0].InstanceId' --output text)
  aws ec2 wait instance-running --instance-ids "$INSTANCE"
fi
IP=$(aws ec2 describe-addresses --filters Name=instance-id,Values="$INSTANCE" --query 'Addresses[0].PublicIp' --output text)
if [ "$IP" = None ]; then
  ALLOCATION=$(aws ec2 allocate-address --domain vpc --query AllocationId --output text)
  aws ec2 associate-address --instance-id "$INSTANCE" --allocation-id "$ALLOCATION" > /dev/null
  IP=$(aws ec2 describe-addresses --allocation-ids "$ALLOCATION" --query 'Addresses[0].PublicIp' --output text)
fi

# 비밀 값은 SSM 에만 둔다. 운영 DB 비밀번호와 JWT 키는 처음 한 번 새로 만든다. 값은 화면에 찍지 않는다.
put() { aws ssm put-parameter --cli-input-json "$(jq -n --arg n "$PARAMS/$1" --arg v "$2" '{Name:$n,Value:$v,Type:"SecureString",Overwrite:true}')" > /dev/null; }
if ! aws ssm get-parameter --name $PARAMS/JWT_PRIVATE_KEY > /dev/null 2>&1; then
  PASSWORD=$(openssl rand -hex 16)
  KEY=$(openssl genrsa 2048 2> /dev/null)
  put POSTGRES_PASSWORD "$PASSWORD"
  put DATABASE_URL "postgresql+psycopg://signal:$PASSWORD@postgres:5432/signal"
  put JWT_PRIVATE_KEY "$KEY"
  put JWT_PUBLIC_KEY "$(openssl rsa -pubout 2> /dev/null <<< "$KEY")"
  put JWT_KEY_ID "$(openssl rand -hex 8)"
fi
set -a; . ./.env; set +a
put NAVER_CLIENT_ID "$NAVER_CLIENT_ID"
put NAVER_CLIENT_SECRET "$NAVER_CLIENT_SECRET"
put DATA_GO_KR_KEY "$DATA_GO_KR_KEY"
put ALLOWED_ORIGINS "https://$IP"
put BACKUP_BUCKET "$BUCKET"

# GitHub Actions 배포 권한: main 브랜치만, 키 없이 OIDC 로
OIDC=arn:aws:iam::$ACCOUNT:oidc-provider/token.actions.githubusercontent.com
quiet aws iam create-open-id-connect-provider --url https://token.actions.githubusercontent.com --client-id-list sts.amazonaws.com
quiet aws iam create-role --role-name $NAME-deploy --assume-role-policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[{
  \"Effect\":\"Allow\",\"Action\":\"sts:AssumeRoleWithWebIdentity\",\"Principal\":{\"Federated\":\"$OIDC\"},
  \"Condition\":{\"StringEquals\":{\"token.actions.githubusercontent.com:aud\":\"sts.amazonaws.com\",
  \"token.actions.githubusercontent.com:sub\":\"repo:$REPO:ref:refs/heads/main\"}}}]}"
ECR_ARN=arn:aws:ecr:$AWS_DEFAULT_REGION:$ACCOUNT:repository/$NAME
aws iam put-role-policy --role-name $NAME-deploy --policy-name deploy --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[
  {\"Effect\":\"Allow\",\"Action\":\"ecr:GetAuthorizationToken\",\"Resource\":\"*\"},
  {\"Effect\":\"Allow\",\"Action\":[\"ecr:BatchCheckLayerAvailability\",\"ecr:InitiateLayerUpload\",\"ecr:UploadLayerPart\",\"ecr:CompleteLayerUpload\",\"ecr:PutImage\",\"ecr:BatchGetImage\",\"ecr:GetDownloadUrlForLayer\"],\"Resource\":\"$ECR_ARN\"},
  {\"Effect\":\"Allow\",\"Action\":\"ssm:SendCommand\",\"Resource\":[\"arn:aws:ec2:$AWS_DEFAULT_REGION:$ACCOUNT:instance/$INSTANCE\",\"arn:aws:ssm:$AWS_DEFAULT_REGION::document/AWS-RunShellScript\"]},
  {\"Effect\":\"Allow\",\"Action\":\"ssm:GetCommandInvocation\",\"Resource\":\"*\"}]}"
gh variable set ECR_REPOSITORY_URL --body "$ACCOUNT.dkr.ecr.$AWS_DEFAULT_REGION.amazonaws.com/$NAME"
gh variable set EC2_INSTANCE_ID --body "$INSTANCE"
gh variable set AWS_DEPLOY_ROLE_ARN --body "arn:aws:iam::$ACCOUNT:role/$NAME-deploy"

# 로컬에 쌓은 기사: 첫 배포가 빈 DB 에 복원한다(분석을 다시 돌리지 않는다)
docker exec inbody-signal-postgres-1 pg_dump -U signal -Fc signal | aws s3 cp - "s3://$BUCKET/seed/signal.dump"
echo "완료: https://$IP (main 에 머지하면 배포된다)"
