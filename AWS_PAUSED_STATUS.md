# AWS application paused — 25 November 2026

This was the paused status before teardown. The owner later requested deletion of all AWS deployments. CloudFormation teardown is in progress; check the AWS console for `rag-live-20261125` for the latest completion status.

Documents, ChromaDB, images, secrets and infrastructure were not deleted. The application URL will not serve the application while tasks are stopped.

Stopping compute does not eliminate the AWS bill. The ALB and its public IPv4 addresses, EFS, ECR, Secrets Manager, retained logs/backups and any CloudFront traffic can still incur charges. Removing the remaining infrastructure requires a separate teardown decision; preserve data before any destructive cleanup.

To resume later, use an authorized AWS identity:

```powershell
aws ecs update-service --region ap-south-1 --cluster rag-live-20261125 --service rag-live-20261125-Service-VcPsqX4b8bK5 --desired-count 1
aws ecs wait services-stable --region ap-south-1 --cluster rag-live-20261125 --services rag-live-20261125-Service-VcPsqX4b8bK5
```

Resuming restarts compute charges. Also update the local template's DesiredCount to one when intentionally returning to normal operation.
