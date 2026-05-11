output "api_endpoint" {
  description = "API Gateway endpoint URL (OpenAI-compatible)"
  value       = aws_apigatewayv2_api.yoi.api_endpoint
}

output "chat_completions_url" {
  description = "Full URL for POST /v1/chat/completions"
  value       = "${aws_apigatewayv2_api.yoi.api_endpoint}/v1/chat/completions"
}

output "dynamodb_table_name" {
  description = "DynamoDB table for conversation history"
  value       = aws_dynamodb_table.conversations.name
}

output "summaries_bucket" {
  description = "S3 bucket for daily summaries"
  value       = aws_s3_bucket.summaries.bucket
}

output "state_machine_arn" {
  description = "Step Functions state machine ARN"
  value       = aws_sfn_state_machine.daily_observer.arn
}

output "chat_lambda_name" {
  description = "Chat Lambda function name"
  value       = aws_lambda_function.chat.function_name
}
