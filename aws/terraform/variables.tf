variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "ap-northeast-1"
}

variable "project" {
  description = "Project name prefix for all resources"
  type        = string
  default     = "yoi"
}

variable "environment" {
  description = "Deployment environment"
  type        = string
  default     = "prod"
}

variable "bedrock_model_id" {
  description = "Bedrock model ID for chat completions"
  type        = string
  default     = "anthropic.claude-sonnet-4-6-v1:0"
}

variable "bedrock_summary_model_id" {
  description = "Bedrock model ID for daily summary (cheaper model)"
  type        = string
  default     = "anthropic.claude-haiku-4-5-20251001-v1:0"
}

variable "dynamodb_ttl_days" {
  description = "DynamoDB item TTL in days"
  type        = number
  default     = 90
}

variable "monthly_budget_usd" {
  description = "Monthly AWS budget alert threshold in USD"
  type        = number
  default     = 15
}

variable "budget_alert_email" {
  description = "Email address for budget alerts"
  type        = string
  sensitive   = true
}

variable "lambda_log_retention_days" {
  description = "CloudWatch log retention for Lambda functions"
  type        = number
  default     = 30
}
