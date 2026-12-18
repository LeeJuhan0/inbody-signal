#!/bin/bash
# 프라이빗 앱 서버와 적재 파이프라인(EventBridge, 람다, SQS)을 만든 기록이다. up.sh 뒤에 한 번 돌린다.
# AWS_PROFILE=inbody-admin infra/aws/pipeline.sh  (bash -x 로 돌리지 않는다: 비밀 값이 출력에 남는다)
# 람다 이미지가 ECR 에 있어야 한다: docker build --platform linux/amd64 --provenance=false -f lambdas/Dockerfile 로 lambda-bootstrap 태그를 먼저 올린다.
set -euo pipefail
export AWS_DEFAULT_REGION=ap-northeast-2 AWS_PAGER=""
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
REPO="${ACCOUNT}.dkr.ecr.ap-northeast-2.amazonaws.com/inbody-signal"
PARAMS=/inbody-signal/prod
CIDR=172.31.64.0/24
TAGS="{Key=Project,Value=inbody-signal}"
edge() { aws ec2 describe-instances --filters Name=tag:Name,Values=inbody-signal Name=instance-state-name,Values=running --query "Reservations[0].Instances[0].$1" --output text; }
SERVER_URL="https://$(aws ssm get-parameter --with-decryption --name "$PARAMS/DOMAINS" --query Parameter.Value --output text | cut -d" " -f1)"
EDGE=$(edge InstanceId) VPC=$(edge VpcId) EDGE_SG=$(edge 'SecurityGroups[0].GroupId') ENI=$(edge 'NetworkInterfaces[0].NetworkInterfaceId') AMI=$(edge ImageId) ZONE=$(edge Placement.AvailabilityZone)

# 1. 프라이빗 서브넷. 나가는 길은 nginx 서버(NAT 겸직)다.
SUBNET=$(aws ec2 create-subnet --vpc-id "$VPC" --cidr-block $CIDR --availability-zone "$ZONE" --tag-specifications "ResourceType=subnet,Tags=[{Key=Name,Value=inbody-signal-private},$TAGS]" --query Subnet.SubnetId --output text)
ROUTES=$(aws ec2 create-route-table --vpc-id "$VPC" --tag-specifications "ResourceType=route-table,Tags=[{Key=Name,Value=inbody-signal-private},$TAGS]" --query RouteTable.RouteTableId --output text)
aws ec2 modify-instance-attribute --instance-id "$EDGE" --no-source-dest-check
aws ec2 create-route --route-table-id "$ROUTES" --destination-cidr-block 0.0.0.0/0 --network-interface-id "$ENI" > /dev/null
aws ec2 associate-route-table --route-table-id "$ROUTES" --subnet-id "$SUBNET" > /dev/null
APP_SG=$(aws ec2 create-security-group --group-name inbody-signal-app --description "inbody-signal app server, reachable only from the nginx server" --vpc-id "$VPC" --query GroupId --output text)
aws ec2 authorize-security-group-ingress --group-id "$APP_SG" --protocol tcp --port 8000 --source-group "$EDGE_SG" > /dev/null
aws ec2 authorize-security-group-ingress --group-id "$EDGE_SG" --protocol -1 --source-group "$APP_SG" > /dev/null
aws ec2 create-tags --resources "$EDGE" --tags Key=Project,Value=inbody-signal Key=Role,Value=edge
aws ssm put-parameter --overwrite --type String --name $PARAMS/PRIVATE_CIDR --value $CIDR > /dev/null
echo "nginx 서버에서 infra/deploy/nat.sh $CIDR 를 한 번 돌린 뒤 계속한다(앱 서버가 처음 뜰 때 패키지를 받아야 한다). 끝났으면 Enter"
read -r _

# 2. 앱 서버: 공인 IP 없음. DB 는 덤프(s3 seed/signal.dump)에서 복원된다.
APP=$(aws ec2 run-instances --image-id "$AMI" --instance-type t3.micro --subnet-id "$SUBNET" --security-group-ids "$APP_SG" \
    --iam-instance-profile Name=inbody-signal-ec2 --no-associate-public-ip-address --user-data file://infra/aws/user-data.sh \
    --metadata-options HttpTokens=required,HttpPutResponseHopLimit=2 \
    --block-device-mappings 'DeviceName=/dev/xvda,Ebs={VolumeSize=20,VolumeType=gp3,Encrypted=true}' \
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=inbody-signal-app},{Key=Role,Value=app},$TAGS]" \
    --query 'Instances[0].InstanceId' --output text)
APP_HOST=$(aws ec2 describe-instances --instance-ids "$APP" --query 'Reservations[0].Instances[0].PrivateIpAddress' --output text)
aws ssm put-parameter --overwrite --type String --name $PARAMS/APP_HOST --value "$APP_HOST" > /dev/null
aws ssm put-parameter --type SecureString --name $PARAMS/INTERNAL_TOKEN --value "$(openssl rand -hex 32)" > /dev/null

# 3. 큐: 3번 실패하면 실패 보관 큐로. 재전달 대기는 람다 제한 시간(120초)의 6배.
DLQ=$(aws sqs create-queue --queue-name inbody-signal-articles-dlq --attributes MessageRetentionPeriod=1209600 --query QueueUrl --output text)
DLQ_ARN=$(aws sqs get-queue-attributes --queue-url "$DLQ" --attribute-names QueueArn --query Attributes.QueueArn --output text)
QUEUE=$(aws sqs create-queue --queue-name inbody-signal-articles --query QueueUrl --output text --attributes \
    "$(jq -cn --arg d "$DLQ_ARN" '{VisibilityTimeout: "720", MessageRetentionPeriod: "345600", RedrivePolicy: ({deadLetterTargetArn: $d, maxReceiveCount: 3} | tojson)}')")
QUEUE_ARN=$(aws sqs get-queue-attributes --queue-url "$QUEUE" --attribute-names QueueArn --query Attributes.QueueArn --output text)

# 4. 람다 역할: 로그, 이 큐, Bedrock, 필요한 SSM 값 3개만. DB 비밀번호와 JWT 키는 읽지 못한다.
aws iam create-role --role-name inbody-signal-lambda > /dev/null --assume-role-policy-document \
    '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}'
aws iam attach-role-policy --role-name inbody-signal-lambda --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
PARAM_ARN="arn:aws:ssm:ap-northeast-2:${ACCOUNT}:parameter$PARAMS"
aws iam put-role-policy --role-name inbody-signal-lambda --policy-name ingest --policy-document "$(jq -cn --arg q "$QUEUE_ARN" --arg p "$PARAM_ARN" '{Version: "2012-10-17", Statement: [
    {Effect: "Allow", Action: ["sqs:SendMessage", "sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"], Resource: $q},
    {Effect: "Allow", Action: "bedrock:InvokeModel", Resource: "*"},
    {Effect: "Allow", Action: "ssm:GetParameters", Resource: [$p + "/NAVER_CLIENT_ID", $p + "/NAVER_CLIENT_SECRET", $p + "/INTERNAL_TOKEN"]}]}')"
sleep 10

# 5. 람다 둘. 정식 인증서를 받기 전에는 nginx 서버의 자체 서명 인증서(공개 값)를 EDGE_CERT 로 넘겨 믿게 한다.
EDGE_CERT=$(openssl s_client -connect "${SERVER_URL#https://}:443" -servername "${SERVER_URL#https://}" < /dev/null 2> /dev/null | openssl x509)
ENVIRONMENT=$(jq -cn --arg q "$QUEUE" --arg u "$SERVER_URL" --arg c "$EDGE_CERT" '{Variables: {QUEUE_URL: $q, SERVER_URL: $u, EDGE_CERT: $c}}')
for name in collect load; do
    aws lambda create-function --function-name "inbody-signal-$name" --package-type Image --code "ImageUri=${REPO}:lambda-bootstrap" \
        --role "arn:aws:iam::${ACCOUNT}:role/inbody-signal-lambda" --timeout 120 --memory-size 512 \
        --image-config "Command=lambdas.$name.handler" --environment "$ENVIRONMENT" > /dev/null
    aws lambda wait function-active --function-name "inbody-signal-$name"
done

# 6. 큐가 적재 람다를 한 건씩, 동시에 2개까지 부른다. EventBridge 가 수집 람다를 30분마다 부른다.
aws lambda create-event-source-mapping --function-name inbody-signal-load --event-source-arn "$QUEUE_ARN" --batch-size 1 --scaling-config MaximumConcurrency=2 > /dev/null
RULE_ARN=$(aws events put-rule --name inbody-signal-collect --schedule-expression "rate(30 minutes)" --query RuleArn --output text)
aws lambda add-permission --function-name inbody-signal-collect --statement-id eventbridge --action lambda:InvokeFunction --principal events.amazonaws.com --source-arn "$RULE_ARN" > /dev/null
aws events put-targets --rule inbody-signal-collect --targets "Id=collect,Arn=arn:aws:lambda:ap-northeast-2:${ACCOUNT}:function:inbody-signal-collect" > /dev/null

# 7. 배포 전용 사용자: 앱 서버 배포 명령과 람다 코드 갱신을 더한다.
aws iam put-user-policy --user-name inbody-signal-deploy --policy-name deploy --policy-document "$(jq -cn --arg a "$ACCOUNT" --arg edge "$EDGE" --arg app "$APP" '{Version: "2012-10-17", Statement: [
    {Effect: "Allow", Action: ["ecr:GetAuthorizationToken", "ec2:DescribeInstances", "ssm:GetCommandInvocation"], Resource: "*"},
    {Effect: "Allow", Action: ["ecr:BatchCheckLayerAvailability", "ecr:InitiateLayerUpload", "ecr:UploadLayerPart", "ecr:CompleteLayerUpload", "ecr:PutImage", "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"], Resource: ("arn:aws:ecr:ap-northeast-2:" + $a + ":repository/inbody-signal")},
    {Effect: "Allow", Action: "ssm:SendCommand", Resource: [("arn:aws:ec2:ap-northeast-2:" + $a + ":instance/" + $edge), ("arn:aws:ec2:ap-northeast-2:" + $a + ":instance/" + $app), "arn:aws:ssm:ap-northeast-2::document/AWS-RunShellScript"]},
    {Effect: "Allow", Action: "lambda:UpdateFunctionCode", Resource: ("arn:aws:lambda:ap-northeast-2:" + $a + ":function:inbody-signal-*")}]}')"
echo "끝. main 에 머지하면 CD 가 앱 서버, nginx 서버, 람다 순으로 배포한다."
