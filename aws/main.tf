terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 6.0" }
  }
}
provider "aws" {
  region  = var.region
  profile = "mlops-activity"
}
variable "region" { default = "ap-southeast-2" }
variable "credits_verified" {
  type    = bool
  default = false
}
variable "ssh_cidr" {
  type        = string
  description = "Your current public IPv4 address with /32"
  validation {
    condition     = can(cidrnetmask(var.ssh_cidr)) && endswith(var.ssh_cidr, "/32")
    error_message = "Supply a single public IPv4 address with /32."
  }
}
variable "public_key_path" { type = string }
data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"]
  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }
  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}
data "aws_vpc" "default" { default = true }
resource "aws_key_pair" "activity" {
  key_name   = "mlops-activity"
  public_key = file(pathexpand(var.public_key_path))
}
resource "aws_security_group" "activity" {
  name   = "mlops-activity"
  vpc_id = data.aws_vpc.default.id
  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.ssh_cidr]
  }
  ingress {
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
resource "aws_instance" "activity" {
  ami                         = data.aws_ami.ubuntu.id
  instance_type               = "t3.small"
  key_name                    = aws_key_pair.activity.key_name
  vpc_security_group_ids      = [aws_security_group.activity.id]
  associate_public_ip_address = true
  user_data                   = file("${path.module}/bootstrap.sh")
  root_block_device {
    volume_size           = 20
    volume_type           = "gp3"
    encrypted             = true
    delete_on_termination = true
  }
  metadata_options { http_tokens = "required" }
  tags = { Name = "mlops-activity", Purpose = "temporary-course-activity" }
  lifecycle {
    precondition {
      condition     = var.credits_verified
      error_message = "Verify current credit eligibility and total cost before enabling this deployment."
    }
  }
}
output "public_ip" { value = aws_instance.activity.public_ip }
