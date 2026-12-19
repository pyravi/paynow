# Terraform (planned)

AWS infrastructure arrives in a later sprint (see `docs/IMPLEMENTATION_BACKLOG.md`).
Modules to build: VPC, ECS Fargate, ALB, RDS PostgreSQL, S3, SQS, IAM, KMS, Secrets Manager,
CloudWatch, AWS Backup, WAF and CloudFront. Separate dev, staging and production environments.
Never commit credentials or `*.tfvars` files.
