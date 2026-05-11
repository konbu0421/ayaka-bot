terraform {
  required_version = ">= 1.7"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.50"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.4"
    }
  }
}

provider "aws" {
  region = var.aws_region
  default_tags {
    tags = {
      Project     = var.project
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}

locals {
  name_prefix    = "${var.project}-${var.environment}"
  lambda_runtime = "python3.11"
  lambda_dir     = "${path.module}/../lambda"
}

# ─── S3 — Summary storage ─────────────────────────────────────────────────────

resource "aws_s3_bucket" "summaries" {
  bucket = "${local.name_prefix}-summaries"
}

resource "aws_s3_bucket_versioning" "summaries" {
  bucket = aws_s3_bucket.summaries.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "summaries" {
  bucket = aws_s3_bucket.summaries.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "summaries" {
  bucket                  = aws_s3_bucket.summaries.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# ─── DynamoDB — Conversation history ──────────────────────────────────────────

resource "aws_dynamodb_table" "conversations" {
  name         = "${local.name_prefix}-conversations"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "conversation_id"
  range_key    = "timestamp"

  attribute {
    name = "conversation_id"
    type = "S"
  }

  attribute {
    name = "timestamp"
    type = "S"
  }

  ttl {
    attribute_name = "ttl"
    enabled        = true
  }

  point_in_time_recovery {
    enabled = true
  }
}

# ─── IAM — Lambda execution role ──────────────────────────────────────────────

resource "aws_iam_role" "lambda_exec" {
  name = "${local.name_prefix}-lambda-exec"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_basic" {
  role       = aws_iam_role.lambda_exec.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "lambda_permissions" {
  name = "${local.name_prefix}-lambda-permissions"
  role = aws_iam_role.lambda_exec.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "bedrock:InvokeModel",
          "bedrock:InvokeModelWithResponseStream"
        ]
        Resource = [
          "arn:aws:bedrock:${var.aws_region}::foundation-model/${var.bedrock_model_id}",
          "arn:aws:bedrock:${var.aws_region}::foundation-model/${var.bedrock_summary_model_id}"
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "dynamodb:PutItem",
          "dynamodb:GetItem",
          "dynamodb:Query",
          "dynamodb:Scan"
        ]
        Resource = aws_dynamodb_table.conversations.arn
      },
      {
        Effect   = "Allow"
        Action   = ["s3:PutObject", "s3:GetObject"]
        Resource = "${aws_s3_bucket.summaries.arn}/*"
      }
    ]
  })
}

# ─── Lambda — Chat completions ────────────────────────────────────────────────

data "archive_file" "chat_lambda" {
  type        = "zip"
  source_file = "${local.lambda_dir}/handler.py"
  output_path = "${path.module}/.build/chat_lambda.zip"
}

resource "aws_lambda_function" "chat" {
  function_name    = "${local.name_prefix}-chat"
  role             = aws_iam_role.lambda_exec.arn
  filename         = data.archive_file.chat_lambda.output_path
  source_code_hash = data.archive_file.chat_lambda.output_base64sha256
  handler          = "handler.handler"
  runtime          = local.lambda_runtime
  timeout          = 120
  memory_size      = 256

  environment {
    variables = {
      DYNAMODB_TABLE    = aws_dynamodb_table.conversations.name
      BEDROCK_MODEL_ID  = var.bedrock_model_id
      AWS_REGION_NAME   = var.aws_region
      LOG_LEVEL         = "INFO"
    }
  }
}

resource "aws_cloudwatch_log_group" "chat_lambda" {
  name              = "/aws/lambda/${aws_lambda_function.chat.function_name}"
  retention_in_days = var.lambda_log_retention_days
}

# ─── Lambda — Summarize ───────────────────────────────────────────────────────

data "archive_file" "summarize_lambda" {
  type        = "zip"
  source_file = "${local.lambda_dir}/summarize.py"
  output_path = "${path.module}/.build/summarize_lambda.zip"
}

resource "aws_lambda_function" "summarize" {
  function_name    = "${local.name_prefix}-summarize"
  role             = aws_iam_role.lambda_exec.arn
  filename         = data.archive_file.summarize_lambda.output_path
  source_code_hash = data.archive_file.summarize_lambda.output_base64sha256
  handler          = "summarize.handler"
  runtime          = local.lambda_runtime
  timeout          = 120
  memory_size      = 256

  environment {
    variables = {
      BEDROCK_MODEL_ID = var.bedrock_summary_model_id
      AWS_REGION_NAME  = var.aws_region
      LOG_LEVEL        = "INFO"
    }
  }
}

resource "aws_cloudwatch_log_group" "summarize_lambda" {
  name              = "/aws/lambda/${aws_lambda_function.summarize.function_name}"
  retention_in_days = var.lambda_log_retention_days
}

# ─── Lambda — Compute date range ──────────────────────────────────────────────

data "archive_file" "date_range_lambda" {
  type        = "zip"
  source_file = "${local.lambda_dir}/compute_date_range.py"
  output_path = "${path.module}/.build/date_range_lambda.zip"
}

resource "aws_lambda_function" "compute_date_range" {
  function_name    = "${local.name_prefix}-compute-date-range"
  role             = aws_iam_role.lambda_exec.arn
  filename         = data.archive_file.date_range_lambda.output_path
  source_code_hash = data.archive_file.date_range_lambda.output_base64sha256
  handler          = "compute_date_range.handler"
  runtime          = local.lambda_runtime
  timeout          = 10
  memory_size      = 128
}

resource "aws_cloudwatch_log_group" "date_range_lambda" {
  name              = "/aws/lambda/${aws_lambda_function.compute_date_range.function_name}"
  retention_in_days = var.lambda_log_retention_days
}

# ─── API Gateway — HTTP API ────────────────────────────────────────────────────

resource "aws_apigatewayv2_api" "yoi" {
  name          = "${local.name_prefix}-api"
  protocol_type = "HTTP"
}

resource "aws_apigatewayv2_integration" "chat" {
  api_id                 = aws_apigatewayv2_api.yoi.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.chat.invoke_arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 29000
}

resource "aws_apigatewayv2_route" "chat" {
  api_id    = aws_apigatewayv2_api.yoi.id
  route_key = "POST /v1/chat/completions"
  target    = "integrations/${aws_apigatewayv2_integration.chat.id}"
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.yoi.id
  name        = "$default"
  auto_deploy = true

  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.api_gateway.arn
    format = jsonencode({
      requestId      = "$context.requestId"
      routeKey       = "$context.routeKey"
      status         = "$context.status"
      responseLength = "$context.responseLength"
      integrationError = "$context.integrationErrorMessage"
    })
  }
}

resource "aws_cloudwatch_log_group" "api_gateway" {
  name              = "/aws/apigateway/${local.name_prefix}"
  retention_in_days = var.lambda_log_retention_days
}

resource "aws_lambda_permission" "api_gateway" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.chat.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.yoi.execution_arn}/*/*"
}

# ─── Step Functions — Daily observer ─────────────────────────────────────────

resource "aws_iam_role" "sfn_exec" {
  name = "${local.name_prefix}-sfn-exec"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "states.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "sfn_permissions" {
  name = "${local.name_prefix}-sfn-permissions"
  role = aws_iam_role.sfn_exec.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["lambda:InvokeFunction"]
        Resource = [
          aws_lambda_function.compute_date_range.arn,
          aws_lambda_function.summarize.arn
        ]
      },
      {
        Effect   = "Allow"
        Action   = ["dynamodb:Scan"]
        Resource = aws_dynamodb_table.conversations.arn
      },
      {
        Effect   = "Allow"
        Action   = ["s3:PutObject"]
        Resource = "${aws_s3_bucket.summaries.arn}/*"
      }
    ]
  })
}

resource "aws_sfn_state_machine" "daily_observer" {
  name     = "${local.name_prefix}-daily-observer"
  role_arn = aws_iam_role.sfn_exec.arn

  definition = templatefile(
    "${path.module}/../stepfunctions/daily_observer.asl.json",
    {
      ComputeDateRangeFunctionArn = aws_lambda_function.compute_date_range.arn
      SummarizeFunctionArn        = aws_lambda_function.summarize.arn
      DynamoDBTable               = aws_dynamodb_table.conversations.name
      SummaryBucket               = aws_s3_bucket.summaries.bucket
    }
  )
}

resource "aws_cloudwatch_log_group" "sfn" {
  name              = "/aws/states/${local.name_prefix}-daily-observer"
  retention_in_days = var.lambda_log_retention_days
}

# ─── EventBridge — Daily trigger at 03:00 JST ─────────────────────────────────

resource "aws_scheduler_schedule" "daily_observer" {
  name = "${local.name_prefix}-daily-observer"

  flexible_time_window {
    mode = "OFF"
  }

  schedule_expression          = "cron(0 18 * * ? *)"  # 18:00 UTC = 03:00 JST
  schedule_expression_timezone = "UTC"

  target {
    arn      = aws_sfn_state_machine.daily_observer.arn
    role_arn = aws_iam_role.scheduler_exec.arn
    input    = "{}"
  }
}

resource "aws_iam_role" "scheduler_exec" {
  name = "${local.name_prefix}-scheduler-exec"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "scheduler.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "scheduler_permissions" {
  name = "${local.name_prefix}-scheduler-permissions"
  role = aws_iam_role.scheduler_exec.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["states:StartExecution"]
      Resource = aws_sfn_state_machine.daily_observer.arn
    }]
  })
}

# ─── AWS Budgets — Cost alert ─────────────────────────────────────────────────

resource "aws_budgets_budget" "monthly" {
  name         = "${local.name_prefix}-monthly-budget"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.budget_alert_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.budget_alert_email]
  }
}
