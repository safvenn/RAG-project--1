# AWS deployment preflight — 2026-11-25

Historical pre-approval review. Deployment was subsequently approved and created; see AWS_LIVE_OPERATIONS.md for current resources, URL, access instructions, and cleanup commands. The findings below describe the initial inspection, not current deployment status.

## Verified

- AWS MCP STS authentication succeeds, using the account root identity. Use a scoped deployment role for provisioning; application tasks must use their own least-privilege roles.
- Local region is ap-south-1. MCP inspection in that region found a default VPC, no ECR repositories, no ECS clusters, and no ACM certificates. This is not an all-region inventory.
- AWS CLI and Docker CLI were not found on PATH or at their standard Program Files locations. Local image existence, architecture, size, runtime health, and memory consumption remain unverified.
- Dockerfile runs Python 3.14, CPU PyTorch, SentenceTransformer and CrossEncoder, preloads models, serves FastAPI on 8000, and currently runs as root. Dependencies in requirements.txt are unpinned.
- Persistent paths are /app/uploads and /app/vectorstore. The application uses Chroma PersistentClient, not a remote database service.
- Upload, list, deletion, and chat APIs have no user authentication; CORS allows every origin. Public deployment needs access control and upload/request limits.
- The existing App Runner guide is not the requested ECS design and does not solve durable local database storage. Do not run deploy-to-aws.ps1 as this deployment procedure.

## Cost estimate, not spending approval

Assumptions: Mumbai, Linux x86, 730 hours/month, one on-demand task, low traffic. CPU and memory sizing must be confirmed by a local load test.

| Component | Monthly USD |
| --- | ---: |
| Fargate 1 vCPU at $0.04256/hour | 31.07 |
| Fargate 4 GB at $0.004655/GB-hour | 13.59 |
| ALB at $0.0239/hour | 17.45 |
| ALB usage allowance, average 0–1 LCU at $0.008/hour | 0–5.84 |
| Three public IPv4 addresses, planning allowance | 10.95 |
| EFS Standard, 10 GB at $0.33/GB-month | 3.30 |
| ECR, Secrets Manager, logs, backups, DNS planning allowance | 5–12 |
| Preliminary subtotal | 81–94 |

Fargate, ALB, and EFS rates were retrieved from AWS Pricing GetProducts through AWS MCP, effective November 2026. Other entries are planning allowances, not verified quotes. Excludes taxes, domain registration, Groq inference, internet/cross-AZ transfer, substantial EFS throughput, and any separate Chroma database host/service. This subtotal is NOT a complete reliable Chroma deployment quote. Final storage architecture may increase it.

References: https://aws.amazon.com/fargate/pricing/ ; https://aws.amazon.com/elasticloadbalancing/pricing/ ; https://aws.amazon.com/efs/pricing/ ; https://www.sqlite.org/wal.html

## Proposed controls and decisions still needed

- Start with one Fargate task, 1024 CPU units and 4096 MiB, port 8000. One task is not highly available; do not describe it as zero-downtime.
- ALB HTTPS 443 using an ACM certificate for a user-owned domain; redirect HTTP to HTTPS. Domain/DNS ownership is not yet known.
- To avoid NAT gateway expense, a task can use a public subnet/public IP with inbound 8000 allowed only from the ALB security group. No public rule for 8000. ALB spans two AZs.
- Encrypt persistent documents on EFS, use an access point and task-scoped NFS security-group ingress. Enable backups and test restores.
- Do not blindly place Chroma SQLite on EFS/NFS: SQLite documents network-filesystem WAL limitations. Validate the exact Chroma version/storage mode and durability behavior first, or use a separate Chroma server with durable block storage and change the app to HttpClient. Fargate task storage is not durable database storage.
- Use Secrets Manager references in the task definition for GROQ_API_KEY; never put values in source, task-definition plaintext environment, command output, or image layers. Scope execution-role secret reads to the selected secret ARN. Do not send keys in chat.
- Run the container as non-root, pin the tested image digest/dependencies, add a readiness endpoint that checks initialized services, and explicitly configure ECS container and ALB health checks. Dockerfile HEALTHCHECK alone is insufficient for ECS configuration.
- CloudWatch awslogs with 14-day retention; alarm on unhealthy tasks and memory pressure. Avoid logging documents, keys, or full chat prompts.
- Preserve existing uploads/vectorstore. Data migration needs a stopped-writer, consistent backup and a tested restore; no live SQLite file copy.

## Execution gates

1. Make Docker and AWS CLI available; verify Docker daemon and local image with sanitized inspection. Validate local AWS identity without printing credentials.
2. Confirm domain, region, access policy, and durable Chroma architecture. Switch AWS MCP to a deployment role.
3. Prepare and validate infrastructure templates, security changes, local tests, final estimate, and migration/restore plan.
4. Request explicit approval for the exact billable resources and final estimate before provisioning.
5. Create isolated, tagged resources; create private ECR with immutable tags, authenticate using password-stdin, push the tested image, and deploy by digest.
6. Verify HTTPS, authenticated upload/chat/delete with a disposable test document, health checks, logs, task replacement persistence, and restore behavior. Only then report a public URL as verified.

## Rollback and cleanup command patterns

These are unexecuted templates. Populate variables only from the new deployment's recorded outputs; never substitute existing unrelated resources.

```powershell
# Roll back application code only after confirming database-schema compatibility.
aws ecs update-service --region $Region --cluster $NewCluster --service $NewService --task-definition $PreviousTaskDefinitionArn
aws ecs wait services-stable --region $Region --cluster $NewCluster --services $NewService

# Stop new application compute; ALB/storage and other resources still incur charges.
aws ecs update-service --region $Region --cluster $NewCluster --service $NewService --desired-count 0

# Future cleanup only: inspect an exclusively new deployment stack first.
aws cloudformation describe-stack-resources --region $Region --stack-name $NewDeploymentStack
# After separate cleanup authorization and verified backups, delete that stack.
# The template must RETAIN persistent data, secrets, and ECR unless explicitly approved otherwise.
aws cloudformation delete-stack --region $Region --stack-name $NewDeploymentStack
aws cloudformation wait stack-delete-complete --region $Region --stack-name $NewDeploymentStack
```

Retained resources continue billing. A resource-specific cleanup inventory must be produced after provisioning. No deletion command has been executed.
