# 과제 시연용 구성: EC2 한 대에 nginx, API, PostgreSQL, cron 을 모두 둔다.
# 적재 람다, SQS, 프라이빗 서브넷, Bedrock 용 VPC 엔드포인트는 운영 규모에서 켠다(docs/코드 아키텍처.md).
terraform {
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 6.0" }
    random = { source = "hashicorp/random", version = "~> 3.0" }
    tls    = { source = "hashicorp/tls", version = "~> 4.0" }
  }
}

provider "aws" {
  region = "ap-northeast-2"
}

variable "github_repository" {
  description = "배포 권한을 줄 저장소 (소유자/이름)"
  type        = string
}
variable "allowed_cidrs" {
  description = "80, 443 을 열어 줄 대역. 초안: 시연 동안 전체 공개"
  type        = list(string)
  default     = ["0.0.0.0/0"]
}
variable "create_oidc_provider" {
  description = "계정에 GitHub OIDC 공급자가 이미 있으면 false"
  type        = bool
  default     = true
}
variable "naver_client_id" {
  type      = string
  sensitive = true
}
variable "naver_client_secret" {
  type      = string
  sensitive = true
}
variable "data_go_kr_key" {
  type      = string
  sensitive = true
}

locals {
  name   = "inbody-signal"
  params = "/inbody-signal/prod"
}

data "aws_caller_identity" "current" {}
data "aws_ssm_parameter" "ami" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

# 네트워크: 퍼블릭 서브넷 하나
resource "aws_vpc" "main" {
  cidr_block           = "10.213.0.0/26"
  enable_dns_hostnames = true
  tags                 = { Name = local.name }
}
resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id
}
resource "aws_subnet" "public" {
  vpc_id     = aws_vpc.main.id
  cidr_block = "10.213.0.0/28"
  tags       = { Name = "${local.name}-public" }
}
resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }
}
resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}
resource "aws_security_group" "ec2" {
  name   = "${local.name}-ec2"
  vpc_id = aws_vpc.main.id
  # 22 는 열지 않는다. 접속과 배포는 SSM 으로 한다.
  ingress {
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = var.allowed_cidrs
  }
  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = var.allowed_cidrs
  }
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# 이미지 저장소, 백업과 초기 덤프 버킷
resource "aws_ecr_repository" "main" {
  name         = local.name
  force_delete = true
}
resource "aws_s3_bucket" "main" {
  bucket = "${local.name}-${data.aws_caller_identity.current.account_id}"
}
resource "aws_s3_bucket_public_access_block" "main" {
  bucket                  = aws_s3_bucket.main.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# EC2 권한: SSM 접속, 비밀 값 읽기, Bedrock 호출, 이미지 받기, 버킷
resource "aws_iam_role" "ec2" {
  name = "${local.name}-ec2"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "ec2.amazonaws.com" } }]
  })
}
resource "aws_iam_role_policy_attachment" "ec2_ssm" {
  role       = aws_iam_role.ec2.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}
resource "aws_iam_role_policy_attachment" "ec2_ecr" {
  role       = aws_iam_role.ec2.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly"
}
resource "aws_iam_role_policy" "ec2" {
  role = aws_iam_role.ec2.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["ssm:GetParameter", "ssm:GetParametersByPath"]
        Resource = "arn:aws:ssm:ap-northeast-2:${data.aws_caller_identity.current.account_id}:parameter${local.params}*"
      },
      { Effect = "Allow", Action = "bedrock:InvokeModel", Resource = "*" },
      { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject"], Resource = "${aws_s3_bucket.main.arn}/*" },
    ]
  })
}
resource "aws_iam_instance_profile" "ec2" {
  name = "${local.name}-ec2"
  role = aws_iam_role.ec2.name
}

resource "aws_instance" "main" {
  ami                    = data.aws_ssm_parameter.ami.value
  instance_type          = "t3.micro"
  subnet_id              = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.ec2.id]
  iam_instance_profile   = aws_iam_instance_profile.ec2.name
  root_block_device {
    volume_type = "gp3"
    volume_size = 20
    encrypted   = true
  }
  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 2
  }
  # 메모리가 1GB 라 스왑을 둔다. docker compose 는 공식 배포 파일을 받는다.
  user_data = <<-SCRIPT
    #!/bin/bash
    set -eux
    fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
    echo '/swapfile none swap sw 0 0' >> /etc/fstab
    dnf install -y docker cronie
    systemctl enable --now docker crond
    mkdir -p /usr/local/lib/docker/cli-plugins
    curl -fsSL https://github.com/docker/compose/releases/latest/download/docker-compose-linux-x86_64 \
      -o /usr/local/lib/docker/cli-plugins/docker-compose
    chmod +x /usr/local/lib/docker/cli-plugins/docker-compose
  SCRIPT
  lifecycle {
    ignore_changes = [ami, user_data]
  }
  tags = { Name = local.name }
}
resource "aws_eip" "main" {
  instance = aws_instance.main.id
  domain   = "vpc"
}

# 비밀 값: 운영 값은 여기서 새로 만들어 SSM 에만 둔다. 상태 파일에도 남으므로 상태 파일은 커밋하지 않는다.
resource "random_password" "postgres" {
  length  = 32
  special = false
}
resource "tls_private_key" "jwt" {
  algorithm = "RSA"
  rsa_bits  = 2048
}
resource "random_id" "jwt_key" {
  byte_length = 8
}
resource "aws_ssm_parameter" "main" {
  for_each = toset([
    "ALLOWED_ORIGINS", "BACKUP_BUCKET", "DATABASE_URL", "DATA_GO_KR_KEY", "JWT_KEY_ID", "JWT_PRIVATE_KEY",
    "JWT_PUBLIC_KEY", "NAVER_CLIENT_ID", "NAVER_CLIENT_SECRET", "POSTGRES_PASSWORD",
  ])
  name = "${local.params}/${each.key}"
  type = "SecureString"
  value = {
    ALLOWED_ORIGINS     = "https://${aws_eip.main.public_ip}"
    BACKUP_BUCKET       = aws_s3_bucket.main.bucket
    DATABASE_URL        = "postgresql+psycopg://signal:${random_password.postgres.result}@postgres:5432/signal"
    DATA_GO_KR_KEY      = var.data_go_kr_key
    JWT_KEY_ID          = random_id.jwt_key.hex
    JWT_PRIVATE_KEY     = tls_private_key.jwt.private_key_pem
    JWT_PUBLIC_KEY      = tls_private_key.jwt.public_key_pem
    NAVER_CLIENT_ID     = var.naver_client_id
    NAVER_CLIENT_SECRET = var.naver_client_secret
    POSTGRES_PASSWORD   = random_password.postgres.result
  }[each.key]
}

# GitHub Actions 배포 권한: main 브랜치만, 키 없이 OIDC 로
resource "aws_iam_openid_connect_provider" "github" {
  count          = var.create_oidc_provider ? 1 : 0
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}
locals {
  oidc_arn = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:oidc-provider/token.actions.githubusercontent.com"
}
resource "aws_iam_role" "deploy" {
  name       = "${local.name}-deploy"
  depends_on = [aws_iam_openid_connect_provider.github]
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = local.oidc_arn }
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          "token.actions.githubusercontent.com:sub" = "repo:${var.github_repository}:ref:refs/heads/main"
        }
      }
    }]
  })
}
resource "aws_iam_role_policy" "deploy" {
  role = aws_iam_role.deploy.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = "ecr:GetAuthorizationToken", Resource = "*" },
      {
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability", "ecr:InitiateLayerUpload", "ecr:UploadLayerPart",
          "ecr:CompleteLayerUpload", "ecr:PutImage", "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer",
        ]
        Resource = aws_ecr_repository.main.arn
      },
      {
        Effect   = "Allow"
        Action   = "ssm:SendCommand"
        Resource = [aws_instance.main.arn, "arn:aws:ssm:ap-northeast-2::document/AWS-RunShellScript"]
      },
      { Effect = "Allow", Action = "ssm:GetCommandInvocation", Resource = "*" },
    ]
  })
}

output "site_url" {
  value = "https://${aws_eip.main.public_ip}"
}
output "ECR_REPOSITORY_URL" {
  value = aws_ecr_repository.main.repository_url
}
output "EC2_INSTANCE_ID" {
  value = aws_instance.main.id
}
output "AWS_DEPLOY_ROLE_ARN" {
  value = aws_iam_role.deploy.arn
}
output "bucket" {
  value = aws_s3_bucket.main.bucket
}
