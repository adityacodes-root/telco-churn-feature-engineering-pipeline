variable "aws_region" {
  description = "AWS region used for the lab resources."
  type        = string
  default     = "ap-south-1"
}

variable "name_prefix" {
  description = "Prefix used for names of lab resources."
  type        = string
  default     = "ceis-lab4"
}

variable "notebook_instance_name" {
  description = "Name of the SageMaker notebook instance."
  type        = string
  default     = "ceis-lab4-notebook"
}

variable "notebook_instance_type" {
  description = "SageMaker notebook instance type."
  type        = string
  default     = "ml.t3.medium"
}

variable "notebook_volume_size_gb" {
  description = "Notebook EBS storage size in GiB."
  type        = number
  default     = 5

  validation {
    condition     = var.notebook_volume_size_gb >= 5 && var.notebook_volume_size_gb <= 16384
    error_message = "Notebook volume size must be between 5 and 16384 GiB."
  }
}

variable "input_key" {
  description = "S3 key where the raw CSV dataset will be uploaded."
  type        = string
  default     = "raw/my.csv"
}

variable "dataset_file" {
  description = "CSV filename relative to this Terraform module directory."
  type        = string
  default     = "Telco-Customer-Churn.csv"
}

variable "output_prefix" {
  description = "S3 prefix for processed datasets and preprocessing artifacts."
  type        = string
  default     = "processed/customer-churn/"
}

variable "target_column" {
  description = "Target column in the raw dataset."
  type        = string
  default     = "Churn"
}
