terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0, < 7.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

data "aws_caller_identity" "current" {}

locals {
  bucket_name = "${var.name_prefix}-${data.aws_caller_identity.current.account_id}-${var.aws_region}"
}

resource "aws_s3_bucket" "lab_data" {
  bucket = local.bucket_name

  tags = {
    Name = "${var.name_prefix}-data"
    Lab  = "Experiment-04"
  }
}

resource "aws_s3_bucket_public_access_block" "lab_data" {
  bucket                  = aws_s3_bucket.lab_data.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "lab_data" {
  bucket = aws_s3_bucket.lab_data.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_object" "raw_dataset" {
  bucket       = aws_s3_bucket.lab_data.id
  key          = var.input_key
  source       = "${path.module}/${var.dataset_file}"
  etag         = filemd5("${path.module}/${var.dataset_file}")
  content_type = "text/csv"
}

resource "aws_s3_object" "preprocessing_script" {
  bucket       = aws_s3_bucket.lab_data.id
  key          = "scripts/preprocess.py"
  source       = "${path.module}/preprocess.py"
  etag         = filemd5("${path.module}/preprocess.py")
  content_type = "text/x-python"
}

resource "aws_s3_object" "preprocessing_notebook" {
  bucket       = aws_s3_bucket.lab_data.id
  key          = "notebooks/Experiment_4_Data_Preprocessing.ipynb"
  source       = "${path.module}/Experiment_4_Data_Preprocessing.ipynb"
  etag         = filemd5("${path.module}/Experiment_4_Data_Preprocessing.ipynb")
  content_type = "application/x-ipynb+json"
}

resource "aws_s3_object" "requirements" {
  bucket       = aws_s3_bucket.lab_data.id
  key          = "scripts/requirements.txt"
  source       = "${path.module}/requirements.txt"
  etag         = filemd5("${path.module}/requirements.txt")
  content_type = "text/plain"
}

resource "aws_iam_role" "sagemaker_execution" {
  name = "${var.name_prefix}-sagemaker-execution"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = {
        Service = "sagemaker.amazonaws.com"
      }
      Action = "sts:AssumeRole"
    }]
  })

  tags = {
    Lab = "Experiment-04"
  }
}

resource "aws_iam_role_policy" "s3_data_access" {
  name = "${var.name_prefix}-s3-data-access"
  role = aws_iam_role.sagemaker_execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:GetBucketLocation",
          "s3:ListBucket"
        ]
        Resource = aws_s3_bucket.lab_data.arn
      },
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject"
        ]
        Resource = "${aws_s3_bucket.lab_data.arn}/*"
      }
    ]
  })
}

resource "aws_sagemaker_notebook_instance" "lab4" {
  name                   = var.notebook_instance_name
  instance_type          = var.notebook_instance_type
  role_arn               = aws_iam_role.sagemaker_execution.arn
  volume_size            = var.notebook_volume_size_gb
  direct_internet_access = "Enabled"

  depends_on = [aws_iam_role_policy.s3_data_access]

  tags = {
    Name = var.notebook_instance_name
    Lab  = "Experiment-04"
  }
}

output "sagemaker_notebook_instance_name" {
  value = aws_sagemaker_notebook_instance.lab4.name
}

output "sagemaker_notebook_instance_url" {
  value = aws_sagemaker_notebook_instance.lab4.url
}

output "sagemaker_execution_role_arn" {
  value = aws_iam_role.sagemaker_execution.arn
}

output "s3_bucket_name" {
  value = aws_s3_bucket.lab_data.bucket
}

output "s3_raw_input_uri" {
  value = "s3://${aws_s3_bucket.lab_data.bucket}/${var.input_key}"
}

output "s3_processed_prefix_uri" {
  value = "s3://${aws_s3_bucket.lab_data.bucket}/${var.output_prefix}"
}

output "preprocessing_script_s3_uri" {
  value = "s3://${aws_s3_object.preprocessing_script.bucket}/${aws_s3_object.preprocessing_script.key}"
}

output "preprocessing_notebook_s3_uri" {
  value = "s3://${aws_s3_object.preprocessing_notebook.bucket}/${aws_s3_object.preprocessing_notebook.key}"
}

output "requirements_s3_uri" {
  value = "s3://${aws_s3_object.requirements.bucket}/${aws_s3_object.requirements.key}"
}

output "target_column" {
  value = var.target_column
}
