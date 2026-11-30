# RAG Application — Complete AWS Deployment and Usage Guide

**Last checked:** 25 November 2026  
**Application:** https://d3uqwe05ea1fiz.cloudfront.net  
**AWS account:** `651770526808`  
**Region:** Mumbai — `ap-south-1`  
**Project folder:** `C:\Desktop\RAG project -1`

This guide describes the deployed application and its operating procedures. Reading it does not create, stop, or delete any AWS resources. Commands marked as updates or cleanup change infrastructure when you run them.

## 1. Current deployment status

The latest read-only AWS check confirmed:

- CloudFormation stack: `CREATE_COMPLETE`.
- ECS service: one desired task and one running task.
- Deployment rollout: `COMPLETED`.
- Task definition: `rag-live-20261125:1`.
- EFS automatic backup policy: `ENABLED`.

Deployment verification previously confirmed HTTPS responses for the dashboard, JavaScript, and health endpoint; rejected anonymous dashboard access with HTTP 401; uploaded the existing local PDF; and received a nonempty AI response. After replacing the task in another availability zone, the uploaded document remained available and chat worked. A backup restore has **not** yet been tested.

## 2. Open and use your application

1. Open **https://d3uqwe05ea1fiz.cloudfront.net**.
2. Enter username **`admin`** in the browser login prompt.
3. Use the password saved in `.deployment/access.json` on your computer.
4. Upload a PDF through the dashboard and wait for ingestion to finish.
5. Ask a question about that document in the chat interface.
6. Use the document list to review uploads. Deleting a document through the application removes its stored file and corresponding indexed chunks; do this only when intended.

The deployed wrapper rejects requests whose declared `Content-Length` exceeds 20 MiB, including multipart overhead. Keep PDFs comfortably below that size. This is a basic size check, not a comprehensive streaming upload limit. Large or complex documents can also encounter request timeouts.

### Retrieve the password locally

Run this only in your own terminal:

```powershell
Set-Location 'C:\Desktop\RAG project -1'
$login = Get-Content -LiteralPath '.deployment/access.json' -Raw | ConvertFrom-Json
$login.username
$login.password
```

The file also contains an internal origin token. Do not share the whole file, commit it, or paste it into support messages. This guide intentionally contains no passwords or API keys. Secrets Manager is the runtime source of truth; the local copy can become stale after rotation.

### Login behavior

Authentication is HTTP Basic authentication over the public HTTPS connection. There is one shared admin account, not separate user accounts or per-user document isolation. Anyone with those credentials can access the shared documents and invoke the API. Browsers may cache Basic credentials; close the browser session or use a fresh private window when switching credentials. There is no application logout endpoint.

## 3. How requests flow through AWS

```mermaid
flowchart LR
    U[Browser] -->|HTTPS and Basic login| C[CloudFront]
    C -->|HTTP plus private origin header| L[Application Load Balancer]
    L -->|HTTP port 8000| A[ECS Fargate: FastAPI]
    A -->|Encrypted NFS| E[EFS: uploads and ChromaDB]
    S[Secrets Manager] -->|Injected at task startup| A
    A --> W[CloudWatch Logs]
    A -->|HTTPS inference request| G[Groq API]
    R[ECR image repository] -->|Image pulled at startup| A
```

CloudFront provides the public HTTPS hostname without a purchased domain. TLS terminates at CloudFront: CloudFront-to-ALB and ALB-to-container connections use HTTP. This is **not end-to-end TLS**. The ALB security group accepts traffic only from the CloudFront origin-facing prefix list, and the application checks a private origin token. Port 8000 is not open to the internet.

The task has a public IP for outbound access to ECR, logs, Secrets Manager, and Groq. Security groups restrict inbound traffic. There is no NAT gateway in this deployment, avoiding its standing cost. The existing default VPC and two of its subnets are reused.

## 4. Application architecture

The project contains a FastAPI backend, static frontend, local embedding and reranking models, a ChromaDB vector store, and Groq-powered response generation.

An uploaded PDF is saved, parsed, split into chunks, embedded, and added to ChromaDB. A chat query retrieves relevant chunks, reranks them, and sends the selected context to Groq to generate an answer. Document context therefore leaves AWS for the configured Groq service during inference.

The original Docker image uses Python 3.14 and CPU PyTorch and includes the SentenceTransformer and CrossEncoder model cache. The cloud image adds `cloud_entry.py`, runs as UID/GID `1000:1000`, and starts Uvicorn on port 8000. Model downloads are disabled at runtime, using the baked cache instead.

### Container settings

| Setting | Deployed value |
| --- | --- |
| Compute | ECS Fargate, Linux x86-64 |
| CPU | 1 vCPU / 1024 ECS CPU units |
| Memory | 4096 MiB |
| Desired tasks | 1 |
| App port | 8000 |
| Startup command | `uvicorn cloud_entry:app --host 0.0.0.0 --port 8000 --no-access-log` |
| Health endpoint | `/healthz` |
| Health check interval | 30 seconds |
| Container startup allowance | 180 seconds |
| ECS health grace period | 300 seconds |
| Deployment behavior | Minimum healthy 0%, maximum 100%; stop before replacement |
| Logs | CloudWatch, retained for 14 days |
| Public caching | Disabled |

The health endpoint checks whether the application initialized its vector-store state. It does not perform a full Groq request or prove database integrity. Local idle memory was approximately 490 MiB; this was not a load test or peak ingestion measurement.

## 5. AWS resource inventory

| Resource | Identifier |
| --- | --- |
| CloudFormation stack | `rag-live-20261125` |
| ECS cluster | `rag-live-20261125` |
| ECS service | `rag-live-20261125-Service-VcPsqX4b8bK5` |
| Task definition | `rag-live-20261125:1` |
| ECR repository | `rag-live-20261125` |
| CloudFront distribution | `E2NG0GJ4I56AMY` |
| ALB name | `rag-li-LoadB-EJsH7L8RElLP` |
| EFS file system | `fs-077a41d4579eb99f3` |
| Upload access point | `fsap-08d9a95a8b967f20c` |
| Vector-store access point | `fsap-03d1b2d2a63bcab6f` |
| Secrets Manager secret | `rag-live-20261125` |
| Log group | `rag-live-20261125-Logs-5wwuUWdrywf0` |
| VPC, pre-existing | `vpc-06b2d80d2ae38ec4e` |
| Subnet, ap-south-1a | `subnet-04ae6ff5c83a002cd` |
| Subnet, ap-south-1b | `subnet-068765ceff71e36e2` |
| ALB security group | `sg-03df7fd939ad0b8a4` |
| App security group | `sg-0e592e6388f1f5425` |
| EFS security group | `sg-0867ff816e7b766fd` |
| Publisher role | `rag-live-20261125-publisher` |
| Task execution role | `rag-live-20261125-ExecutionRole-NN9AVOwiRjeh` |
| Application task role | `rag-live-20261125-TaskRole-YUeSbetXfGDA` |

The deployed image is pinned to this digest:

```text
651770526808.dkr.ecr.ap-south-1.amazonaws.com/rag-live-20261125@sha256:ffca5d841e89202e2c3ea24a89ce9774a7186c02747daafb5463df3100de799c
```

ECR tags are immutable, and scan-on-push is configured. Do not overwrite `release-1`; publish a new unique release tag. Scan-on-push configuration is not a claim that every finding has been reviewed or fixed.

## 6. Persistent data and backups

| Container path | Persistent location |
| --- | --- |
| `/app/uploads` | EFS access point rooted at `/uploads` |
| `/app/vectorstore` | EFS access point rooted at `/vectors` |
| `/app/model_cache` | Baked into the container image |

EFS is encrypted at rest and mounted with transit encryption and IAM authorization. Access points enforce UID/GID 1000. EFS ingress is limited to the application's security group on TCP 2049.

The existing PDF was migrated through the application's upload API, rebuilding its index in the cloud. The local database was not copied live, and local data was not deleted.

**Storage limitation:** ChromaDB uses SQLite. The inspected local database used rollback-journal format rather than WAL, but that observation alone does not establish production safety on EFS/NFS. SQLite documents network-filesystem locking and WAL constraints. The task-replacement test passed, but extended durability and failure testing remain outstanding. Do not enable multiple writers or scale this service beyond one task without redesigning the database architecture. See [SQLite WAL documentation](https://www.sqlite.org/wal.html).

### Backup and restore procedure

1. In the Mumbai AWS console, open AWS Backup and inspect backup jobs and recovery points for `fs-077a41d4579eb99f3`.
2. Confirm a completed recovery point exists before relying on automatic backups. An enabled backup policy alone does not prove a successful backup.
3. For a coordinated backup, stop application writes, wait for the task to stop, and create/confirm a backup. Do not copy a running SQLite database as an ordinary file.
4. Restore into a **new** EFS file system first; keep the original intact.
5. Recreate suitable mount targets, security groups, and access points; point an isolated test task at the restored storage.
6. Validate document listing, retrieval, chat, ownership, and permissions before switching production.

Restore testing, recovery-time targets, and recovery-point targets are not yet established. Backups can incur charges after application cleanup.

## 7. Secrets and AWS permissions

Secrets Manager stores one JSON secret containing:

- `GROQ_API_KEY`: external inference access.
- `APP_PASSWORD`: shared application login password.
- `ORIGIN_TOKEN`: CloudFront-to-application origin validation.

ECS injects these values when a task starts. A running task does not automatically reload a changed secret. The execution role reads the selected secret and pulls images/writes logs. The application task role grants EFS client access for its access points. The publisher role is limited to this project's image publication and secret creation/description operations; it is **not** an infrastructure administrator or secret-rotation role.

AWS MCP was authenticated as root during provisioning. Local stale environment credentials failed; the default local profile worked as `BedrockAPIKey-a9w6`, and a narrowly scoped role-assumption policy was added for publishing. Use a suitable non-root deployment role for ongoing infrastructure management. The local default profile alone does not have all permissions needed for the operational commands below.

### Rotate the application password or Groq key

1. Using an authorized identity, open Secrets Manager → `rag-live-20261125` → edit the secret value.
2. Change only the intended field and preserve the other JSON fields.
3. Restart the ECS service using the command in section 10. This causes brief downtime.
4. Verify login and chat. If changing the password, update your private local password record as well.

Do not use `deploy_live.py prepare` to rotate credentials: it does not update an existing secret. Do not delete `.deployment/access.json` and rerun it expecting the existing secret to synchronize.

Rotating `ORIGIN_TOKEN` requires coordinating **both** the CloudFront origin-header configuration and ECS task restart. Updating Secrets Manager alone leaves CloudFront using its previously resolved value and can produce HTTP 403. Plan a maintenance window and verify both sides; avoid printing the CloudFront configuration because it can include the resolved origin token.

## 8. Monthly cost estimate

Planning estimate for Mumbai, 730 hours/month, one task, low traffic, and 10 GB of EFS storage:

| Component | Approximate USD/month |
| --- | ---: |
| Fargate CPU: 1 × $0.04256/hour | $31.07 |
| Fargate memory: 4 × $0.004655/hour | $13.59 |
| ALB base: $0.0239/hour | $17.45 |
| ALB capacity: average 0–1 LCU | $0–5.84 |
| Three public IPv4 addresses, planning allowance | $10.95 |
| EFS Standard: 10 GB × $0.33 | $3.30 |
| ECR, logs, secret, backups and other small-service allowance | $5–12 |
| **Planning subtotal** | **About $81–94/month** |

This is **not a spending cap or measured bill**. CPU, memory, ALB, and EFS rates were retrieved from AWS Pricing during deployment. Other rows are allowances. CloudFront requests/data transfer, Groq usage, taxes, substantial storage/throughput, and other transfer charges are additional. Actual storage can be much smaller than the 10-GB assumption. No purchased custom domain was required.

Review Billing/Cost Explorer and create an AWS Budget appropriate to your spend. A billing alert/budget has not been configured by this deployment. Stopping the task saves compute cost but leaves ALB, storage, and other charges. Pricing references: [Fargate](https://aws.amazon.com/fargate/pricing/), [ALB](https://aws.amazon.com/elasticloadbalancing/pricing/), [EFS](https://aws.amazon.com/efs/pricing/), [CloudFront](https://aws.amazon.com/cloudfront/pricing/).

## 9. Local tools and project files

### CLI setup in this project

AWS CLI is installed under `.deployment-tools`, rather than necessarily on PATH. In PowerShell:

```powershell
Set-Location 'C:\Desktop\RAG project -1'
$env:PYTHONPATH = Join-Path (Get-Location) '.deployment-tools'
function aws { python -m awscli @args }
$Docker = 'C:\Users\rehan\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe'
& $Docker version
aws sts get-caller-identity --profile default --region ap-south-1
```

Use an authorized profile for infrastructure changes, for example by adding `--profile YOUR_DEPLOYMENT_PROFILE` to each AWS command. That placeholder is not a preconfigured profile. Stale `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, or `AWS_SESSION_TOKEN` environment variables can cause authentication failures; never print their values when diagnosing this.

| File | Purpose |
| --- | --- |
| `aws-live-template.json` | CloudFormation definition of the deployed stack |
| `Dockerfile` | Base application image build |
| `Dockerfile.cloud` | Adds cloud authentication/health wrapper to local `rag-project-1:latest` |
| `cloud_entry.py` | Basic authentication, origin-token check, health endpoint and basic upload-size check |
| `deploy_live.py` | Initial publishing helper; uses fixed names and release-1 |
| `verify_live.py` | HTTPS/auth checks; optional migration and persistence/chat checks |
| `.deployment/access.json` | Private local login/origin values; gitignored |
| `.deployment/secret-arn.txt` | Secret identifier, not secret contents |
| `AWS_LIVE_OPERATIONS.md` | Short operations and cleanup reference |
| `AWS_DEPLOYMENT_REVIEW.md` | Historical pre-approval findings |
| `AWS_DEPLOYMENT_GUIDE.md`, `deploy-to-aws.ps1` | Older App Runner approach; do not use for this ECS deployment |

The base image contains the application source as it existed at build time. `Dockerfile.cloud` only copies the cloud wrapper; changing a file under `app/` alone does not update that base image. The original requirements are unpinned, so rebuilding may resolve different dependencies. Test each rebuild before release.

## 10. Monitoring, health, stop and restart

Use an authorized AWS identity and the CLI setup above. These are examples for manual operation, not commands automatically executed by this guide.

### Inspect service and logs

```powershell
aws ecs describe-services --region ap-south-1 --cluster rag-live-20261125 --services rag-live-20261125-Service-VcPsqX4b8bK5 --query 'services[0].{Running:runningCount,Desired:desiredCount,Deployments:deployments,Events:events[0:5]}'
aws logs tail rag-live-20261125-Logs-5wwuUWdrywf0 --region ap-south-1 --since 30m
aws cloudformation describe-stacks --region ap-south-1 --stack-name rag-live-20261125 --query 'Stacks[0].Outputs'
Invoke-RestMethod 'https://d3uqwe05ea1fiz.cloudfront.net/healthz'
```

Expected health response: `{"ready":true}`. Review logs privately; application errors can contain document details. ECS restarts unhealthy tasks, but custom CloudWatch alarms have not been configured.

### Restart the application

```powershell
aws ecs update-service --region ap-south-1 --cluster rag-live-20261125 --service rag-live-20261125-Service-VcPsqX4b8bK5 --force-new-deployment
aws ecs wait services-stable --region ap-south-1 --cluster rag-live-20261125 --services rag-live-20261125-Service-VcPsqX4b8bK5
```

Expect temporary downtime while the old task stops and the replacement downloads the image and initializes the models. Persistent EFS data remains.

### Stop and resume compute

```powershell
# Stop application compute; other resources continue to bill.
aws ecs update-service --region ap-south-1 --cluster rag-live-20261125 --service rag-live-20261125-Service-VcPsqX4b8bK5 --desired-count 0

# Resume exactly one task.
aws ecs update-service --region ap-south-1 --cluster rag-live-20261125 --service rag-live-20261125-Service-VcPsqX4b8bK5 --desired-count 1
aws ecs wait services-stable --region ap-south-1 --cluster rag-live-20261125 --services rag-live-20261125-Service-VcPsqX4b8bK5
```

Do not increase the desired count above one. A later CloudFormation update can reapply the template's desired count of one.

### Run the supplied verification script

```powershell
# Read-only HTTP checks; uses your private local access file.
python verify_live.py https://d3uqwe05ea1fiz.cloudfront.net

# Also verifies original local PDF names remain present and invokes paid Groq chat.
python verify_live.py https://d3uqwe05ea1fiz.cloudfront.net --persist
```

`--migrate` uploads local PDFs that are not already listed and invokes chat. It changes cloud data. Neither script is a substitute for a full load, security, or backup-restore test.

## 11. Deploy an application update

1. Back up data and record the current task-definition ARN and image digest.
2. Make and test the source changes locally.
3. Rebuild the base image so application changes are included.
4. Authenticate Docker to ECR using the publisher role.
5. Build the cloud image with a **new unique tag**, push it, and obtain its digest.
6. Update CloudFormation with that digest and wait for completion.
7. Verify health, login, upload/list/retrieval, and chat; retain the prior image for rollback.

Example build commands:

```powershell
$Docker = 'C:\Users\rehan\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe'
$Repository = '651770526808.dkr.ecr.ap-south-1.amazonaws.com/rag-live-20261125'
$Release = 'release-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
& $Docker build -t rag-project-1:latest -f Dockerfile .
if ($LASTEXITCODE -ne 0) { throw 'Base build failed' }
python deploy_live.py prepare
if ($LASTEXITCODE -ne 0) { throw 'ECR authentication failed' }
& $Docker build -t "${Repository}:$Release" -f Dockerfile.cloud .
if ($LASTEXITCODE -ne 0) { throw 'Cloud build failed' }
& $Docker push "${Repository}:$Release"
if ($LASTEXITCODE -ne 0) { throw 'Image push failed' }
```

`prepare` expects the original default profile to be allowed to assume the publisher role, and expects the existing local environment/access files. It does not rotate an existing secret. Avoid `deploy_live.py image` for future releases because that helper hard-codes the immutable `release-1` tag.

With an infrastructure-authorized AWS profile, obtain the pushed digest and update the stack:

```powershell
$Digest = aws ecr describe-images --region ap-south-1 --repository-name rag-live-20261125 --image-ids "imageTag=$Release" --query 'imageDetails[0].imageDigest' --output text
if ($LASTEXITCODE -ne 0 -or -not $Digest.StartsWith('sha256:')) { throw 'Digest lookup failed' }
$ImageUri = "${Repository}@$Digest"
aws cloudformation update-stack --region ap-south-1 --stack-name rag-live-20261125 --template-body file://aws-live-template.json --parameters "ParameterKey=ImageUri,ParameterValue=$ImageUri" --capabilities CAPABILITY_IAM
if ($LASTEXITCODE -ne 0) { throw 'Stack update was not accepted' }
aws cloudformation wait stack-update-complete --region ap-south-1 --stack-name rag-live-20261125
```

These update commands are a documented workflow, not a claim that a second release has been tested. The template contains account-specific resource references and is not portable to another AWS account without edits. No automated CI/CD pipeline is configured.

## 12. Rollback

For a future incompatible application release, restore the known image through CloudFormation when its database schema is compatible:

```powershell
$KnownImage = '651770526808.dkr.ecr.ap-south-1.amazonaws.com/rag-live-20261125@sha256:ffca5d841e89202e2c3ea24a89ce9774a7186c02747daafb5463df3100de799c'
aws cloudformation update-stack --region ap-south-1 --stack-name rag-live-20261125 --use-previous-template --parameters "ParameterKey=ImageUri,ParameterValue=$KnownImage" --capabilities CAPABILITY_IAM
aws cloudformation wait stack-update-complete --region ap-south-1 --stack-name rag-live-20261125
```

If the stack is already using this image, AWS may report no updates. For an emergency service-only rollback, `aws ecs update-service ... --task-definition rag-live-20261125:1` restores the original task revision, but creates drift from the stack if its configured revision differs. Reconcile the stack afterward. Image rollback does not undo document deletion, data migrations, secret changes, or database-schema changes.

## 13. Troubleshooting

| Symptom | Check and action |
| --- | --- |
| Login prompt repeats / 401 | Use `admin`; verify the current password; compare private local record with Secrets Manager after rotation; use a fresh browser session. |
| 403 | Check CloudFront origin-token synchronization and origin routing. Do not expose the token in logs. Direct ALB access is intentionally restricted. |
| 502 or 503 | Inspect desired/running task counts, target health, ECS events, and logs. Brief downtime is expected during stop-before-start replacement. |
| 504 / upload timeout | Check document size and ingestion time. CloudFront origin read timeout is 60 seconds; ALB idle timeout is 120 seconds. An upload may finish after the client times out; check the file list before retrying. |
| Health ready, chat fails | Check Groq key validity, provider quota, model access and outbound networking. Health does not call Groq. |
| Data missing | Confirm the task uses the original EFS file system/access points and paths; do not initialize a replacement empty database over the old data. |
| Task cannot mount EFS | Check mount targets, TCP 2049 security-group rule, task-role permissions, access-point IDs and UID/GID. |
| Image pull fails | Check digest, ECR existence, execution role, public IP and subnet internet route. |
| AWS InvalidClientTokenId | Use the intended explicit profile; investigate stale environment credentials without printing them. |
| AWS AccessDenied | Use a role authorized for that operation. The publisher role cannot administer CloudFormation/ECS or rotate secrets. |
| Docker not found | Use the full `$Docker` path above and start Docker Desktop. |
| A source edit did not appear | Rebuild the base Dockerfile before Dockerfile.cloud; publish a new digest; verify ECS uses that digest. |

## 14. Cleanup and billing shutdown

**Destructive operations below are for a future intentional teardown. They were not run while creating this guide.** Back up data and confirm retention requirements first. Do not delete the pre-existing VPC, subnets, IAM user, or unrelated policies.

First inspect this project's stack and stop its compute if desired:

```powershell
aws cloudformation describe-stack-resources --region ap-south-1 --stack-name rag-live-20261125
aws ecs update-service --region ap-south-1 --cluster rag-live-20261125 --service rag-live-20261125-Service-VcPsqX4b8bK5 --desired-count 0
```

After approving teardown, remove the stack:

```powershell
aws cloudformation delete-stack --region ap-south-1 --stack-name rag-live-20261125
aws cloudformation wait stack-delete-complete --region ap-south-1 --stack-name rag-live-20261125
```

The stack retains EFS and the log group. ECR, the secret, the publisher role and its user-assumption policy were created separately and remain. Backup recovery points may also remain. Thus stack deletion alone does **not** guarantee a zero bill.

Only after the stack deletion succeeds, and you explicitly choose to remove retained data and images:

```powershell
# Irreversibly deletes the remaining file system after its mount targets are gone.
aws efs delete-file-system --region ap-south-1 --file-system-id fs-077a41d4579eb99f3
aws logs delete-log-group --region ap-south-1 --log-group-name rag-live-20261125-Logs-5wwuUWdrywf0
aws ecr delete-repository --region ap-south-1 --repository-name rag-live-20261125 --force
# Schedules secret deletion with a recovery window.
aws secretsmanager delete-secret --region ap-south-1 --secret-id rag-live-20261125 --recovery-window-in-days 30
# Removes only permissions introduced for this deployment.
aws iam delete-user-policy --user-name BedrockAPIKey-a9w6 --policy-name RagLivePublishRoleOnly
aws iam delete-role-policy --role-name rag-live-20261125-publisher --policy-name PublishApplication
aws iam delete-role-policy --role-name rag-live-20261125-publisher --policy-name VerifyPublishedImage
aws iam delete-role --role-name rag-live-20261125-publisher
```

Inventory and decide separately whether to retain AWS Backup recovery points. Recheck Billing afterward. Local source files, original uploads, local ChromaDB, and private access records are not removed by these commands.

## 15. Known limits and next improvements

- One task means maintenance downtime and no simultaneous redundant app instance.
- SQLite/Chroma on network storage needs additional durability validation or a storage redesign before increasing concurrency.
- Backup restore testing is outstanding.
- There is one shared login, no per-user isolation, no MFA, and no application rate limiting or WAF configuration.
- TLS covers the public browser-to-CloudFront hop, not every internal hop.
- Dependency pinning, a repeatable clean build, vulnerability review, load testing, and CI/CD remain future work.
- Budget alerts and custom operational alarms are not configured.
- The 20-MiB upload check relies on the declared content length; robust streaming limits and asynchronous ingestion would improve handling of large inputs.

Keep this guide with the project. Update it when resource IDs, secrets handling, image versions, storage layout, or operating procedures change.
