# Live AWS deployment

URL: https://d3uqwe05ea1fiz.cloudfront.net

Region: ap-south-1. Stack: rag-live-20261125.
Verified: HTTPS health, dashboard and frontend assets return 200; unauthenticated dashboard access returns 401. The existing PDF was uploaded through the authenticated API. After replacing the task in a different availability zone, the PDF remained listed and the RAG chat endpoint returned a nonempty AI response. ALB reports the replacement target healthy. Backup restore testing remains outstanding.
Sign-in: see the ignored local file `.deployment/access.json`; do not commit or share that file.
The API key, application password, and CloudFront origin token are stored in Secrets Manager secret `rag-live-20261125`.

Image: `651770526808.dkr.ecr.ap-south-1.amazonaws.com/rag-live-20261125@sha256:ffca5d841e89202e2c3ea24a89ce9774a7186c02747daafb5463df3100de799c`

The service uses one 1-vCPU/4-GB Fargate task, an ALB, CloudFront HTTPS, non-root execution, encrypted EFS access points for uploads and ChromaDB, automatic EFS backup policy, and CloudWatch logs with 14-day retention. Port 8000 accepts connections only from the ALB security group. The ALB accepts origin traffic only from CloudFront's managed prefix list; the application also validates a private origin header. CloudFront caching is disabled.

Availability/storage limits: this is a single-writer deployment, with stop-before-start updates and brief update downtime. Do not scale beyond one task or add multiple application workers. The inspected local SQLite database uses rollback-journal format, not WAL. EFS network-filesystem behavior still needs longer-term durability and restore testing; a successful deployment is not proof against all SQLite/NFS failure modes. A dedicated Chroma host with block storage is the next step for stronger database isolation. Original local data is never removed.

TLS terminates at CloudFront. CloudFront-to-ALB and ALB-to-task traffic uses HTTP within the AWS path, protected by origin restrictions. This is not end-to-end TLS. CloudFront request/transfer charges are usage-dependent and additional to the earlier planning estimate.

## Rollback

There is no previous cloud release yet. After a future release, restore this task definition only if its database schema remains compatible:

```powershell
aws ecs update-service --region ap-south-1 --cluster rag-live-20261125 --service rag-live-20261125-Service-VcPsqX4b8bK5 --task-definition rag-live-20261125:1
aws ecs wait services-stable --region ap-south-1 --cluster rag-live-20261125 --services rag-live-20261125-Service-VcPsqX4b8bK5
```

## Stop compute and future cleanup

Commands below are provided for future intentional cleanup; they have NOT been executed. Use a deployment-authorized AWS profile. Stopping compute does not stop ALB, IPv4, storage, secret, or other charges.

```powershell
aws ecs update-service --region ap-south-1 --cluster rag-live-20261125 --service rag-live-20261125-Service-VcPsqX4b8bK5 --desired-count 0
aws cloudformation describe-stack-resources --region ap-south-1 --stack-name rag-live-20261125
# After checking backups and approving removal of this new deployment:
aws cloudformation delete-stack --region ap-south-1 --stack-name rag-live-20261125
aws cloudformation wait stack-delete-complete --region ap-south-1 --stack-name rag-live-20261125
```

The template RETAINS EFS `fs-077a41d4579eb99f3` and CloudWatch log group `rag-live-20261125-Logs-5wwuUWdrywf0`. ECR and Secrets Manager were created separately and remain after stack deletion. Backups may also continue to incur charges. Deliberate final cleanup, after backup/data-retention approval:

```powershell
# These delete this deployment's data/images/logs; do not run as routine rollback.
aws efs delete-file-system --region ap-south-1 --file-system-id fs-077a41d4579eb99f3
aws logs delete-log-group --region ap-south-1 --log-group-name rag-live-20261125-Logs-5wwuUWdrywf0
aws ecr delete-repository --region ap-south-1 --repository-name rag-live-20261125 --force
aws secretsmanager delete-secret --region ap-south-1 --secret-id rag-live-20261125 --recovery-window-in-days 30
aws iam delete-user-policy --user-name BedrockAPIKey-a9w6 --policy-name RagLivePublishRoleOnly
aws iam delete-role-policy --role-name rag-live-20261125-publisher --policy-name PublishApplication
aws iam delete-role-policy --role-name rag-live-20261125-publisher --policy-name VerifyPublishedImage
aws iam delete-role --role-name rag-live-20261125-publisher
```

Do not delete the pre-existing default VPC, subnets, IAM user, or its other policies. Inventory AWS Backup recovery points separately before deciding whether to retain or remove them.
