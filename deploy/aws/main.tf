terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 6.0" }
  }
}

variable "region" {
  type    = string
  default = "ap-southeast-1"
}
variable "ssh_public_key" { type = string }
variable "ssh_cidr" {
  type        = string
  description = "Your current public IP with /32; required, no globally open SSH"
  validation {
    condition     = can(cidrnetmask(var.ssh_cidr)) && endswith(var.ssh_cidr, "/32")
    error_message = "Use a single IPv4 address with /32."
  }
}

provider "aws" { region = var.region }

data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"]
  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-arm64-server-*"]
  }
  filter {
    name   = "architecture"
    values = ["arm64"]
  }
}

resource "aws_vpc" "coco" {
  cidr_block           = "10.42.0.0/16"
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags                 = { Name = "coco-simulation" }
}
resource "aws_subnet" "coco" {
  vpc_id                  = aws_vpc.coco.id
  cidr_block              = "10.42.1.0/24"
  map_public_ip_on_launch = true
}
resource "aws_internet_gateway" "coco" { vpc_id = aws_vpc.coco.id }
resource "aws_route_table" "coco" {
  vpc_id = aws_vpc.coco.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.coco.id
  }
}
resource "aws_route_table_association" "coco" {
  subnet_id      = aws_subnet.coco.id
  route_table_id = aws_route_table.coco.id
}
resource "aws_security_group" "coco" {
  name   = "coco-simulation-ssh"
  vpc_id = aws_vpc.coco.id
  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.ssh_cidr]
  }
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
resource "aws_key_pair" "coco" {
  key_name_prefix = "coco-simulation-"
  public_key      = var.ssh_public_key
}
resource "aws_instance" "coco" {
  ami                    = data.aws_ami.ubuntu.id
  instance_type          = "c7g.xlarge"
  subnet_id              = aws_subnet.coco.id
  vpc_security_group_ids = [aws_security_group.coco.id]
  key_name               = aws_key_pair.coco.key_name
  user_data              = file("${path.module}/../cloud-init.yaml")
  root_block_device {
    volume_type           = "gp3"
    volume_size           = 40
    encrypted             = true
    delete_on_termination = true
  }
  metadata_options { http_tokens = "required" }
  tags = { Name = "coco-simulation" }
}
output "ssh_target" { value = "ubuntu@${aws_instance.coco.public_ip}" }
