# Deploying to AWS (free tier)

This runs the same `docker compose up --build` stack from a single EC2
instance, swapping MinIO for a real S3 bucket. It's meant to stay inside the
AWS free tier for a 12-month-old account — the guardrails to keep it there
are in [Staying in the free tier](#staying-in-the-free-tier) below.

**Be honest about what free tier can run.** YOLO inference (`inference-worker`)
needs more than a free-tier `t2.micro`/`t3.micro` (1 GiB RAM) comfortably
gives you — it will swap heavily or get OOM-killed under real camera load.
Two honest options:

- Deploy everything on a `t3.medium` or larger (2 vCPU / 4 GiB) for a real
  demo, and stop the instance when you're not using it — free tier doesn't
  cover the on-demand cost of that instance type, but a few hours of demo
  time is a small, known charge, not a surprise one.
- Deploy on free-tier-eligible `t3.micro` with `inference-worker` scaled to
  0 (`docker compose up -d --scale inference-worker=0`) to showcase the
  dashboard, REST API and WebSocket against seeded data, without live
  inference.

Either way, know which one you're doing before you launch anything.

## 1. Create the S3 bucket

1. AWS Console → S3 → **Create bucket**.
   - Name: something unique, e.g. `drishti-guard-snapshots-<your-id>`.
   - Region: pick one close to your EC2 instance (same region, to avoid
     cross-region data transfer charges).
   - Keep "Block all public access" **on** — events-service reaches the
     bucket with signed requests and hands out short-lived presigned URLs
     for snapshots, so the bucket itself never needs to be public.
2. IAM → **Users** → create a user for this service (e.g. `drishti-guard-s3`)
   with **programmatic access only** (no console password).
3. Attach an inline policy scoped to just this bucket instead of the broad
   `AmazonS3FullAccess` managed policy:
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": ["s3:PutObject", "s3:GetObject"],
         "Resource": "arn:aws:s3:::drishti-guard-snapshots-<your-id>/*"
       }
     ]
   }
   ```
4. Create an access key for that user (IAM → Users → Security credentials →
   Create access key). Save the access key ID and secret — you'll put them
   in environment variables on the EC2 instance, never in the repo.

## 2. Launch the EC2 instance

1. EC2 → **Launch instance**.
   - AMI: Ubuntu Server 24.04 LTS.
   - Instance type: see the honest trade-off above.
   - Key pair: create or reuse one for SSH.
   - Storage: 20 GiB gp3 is enough for the Docker images and Postgres data
     this stack needs (default free-tier EBS allowance is 30 GiB).
2. Security group — only open what's actually needed, and only to your own
   IP where it's sensitive:

   | Port | Purpose | Source |
   |---|---|---|
   | 22 | SSH | Your IP only (`x.x.x.x/32`), not `0.0.0.0/0` |
   | 5173 | Dashboard | Your IP, or `0.0.0.0/0` if you want to share the demo link |
   | 8081 | events-service REST/WebSocket API | Same as dashboard |
   | 8000 | upload-api (Phase 0 upload/analyze) | Same as dashboard |

   Do **not** open 5432 (Postgres), 6379 (Redis), 9000/9001 (MinIO/S3 console)
   to the internet — those only need to be reachable *between containers* on
   the instance, not from outside it. The quickest way to get that on a
   single-host deploy: in `docker-compose.yml`, delete the `ports:` block for
   `postgres`, `redis` and `minio` (keep their `depends_on`/env wiring —
   containers on the same compose network still reach each other by service
   name without a published host port).

## 3. Install Docker on the instance

SSH in (`ssh -i your-key.pem ubuntu@<ec2-public-ip>`), then:

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo usermod -aG docker "$USER"
# log out and back in for the group change to take effect
```

## 4. Deploy the stack

```bash
git clone https://github.com/adisingh592/Drishti-gaurd.git
cd Drishti-gaurd
```

Point both services that write snapshots at the real S3 bucket instead of
MinIO, by overriding their environment in `docker-compose.yml` (or a
`docker-compose.override.yml` you keep out of git). Use the **real regional
S3 endpoint**, not a blank one — events-service's `S3Config` does fall back
to AWS's own default endpoint/credential resolution when `MINIO_ENDPOINT` is
left blank, but inference-worker's `SnapshotStore` always passes boto3 an
explicit `endpoint_url` and explicit static keys, so it needs an endpoint
and keys here no matter what:

```yaml
events-service:
  environment:
    - MINIO_ENDPOINT=https://s3.<your-bucket's-region>.amazonaws.com
    - MINIO_ACCESS_KEY=<the IAM access key from step 1>
    - MINIO_SECRET_KEY=<the IAM secret key from step 1>
    - MINIO_BUCKET=drishti-guard-snapshots-<your-id>
    - AWS_REGION=<your bucket's region>

inference-worker:
  environment:
    - MINIO_ENDPOINT=https://s3.<your-bucket's-region>.amazonaws.com
    - MINIO_ACCESS_KEY=<the IAM access key from step 1>
    - MINIO_SECRET_KEY=<the IAM secret key from step 1>
    - MINIO_BUCKET=drishti-guard-snapshots-<your-id>
```

Giving events-service a real endpoint (rather than leaving it blank) means
its S3 client also forces path-style addressing
(`http://s3.region.amazonaws.com/bucket/key` instead of
`http://bucket.s3.region.amazonaws.com/key`) — AWS still supports this for
existing buckets in most regions, but it's worth knowing that's happening,
and it's a simplification made to keep one set of credentials working for
both services as the code stands today. A cleaner production setup would
attach an IAM **role** to the EC2 instance instead of static keys, and change
`SnapshotStore` to omit explicit credentials so boto3's default credential
chain picks up the instance role — that's a real code change, not a deploy
config one, so it's out of scope here.

Then:

```bash
docker compose up --build -d
docker compose ps   # wait for everything to report "healthy"
```

Open `http://<ec2-public-ip>:5173` for the dashboard and
`http://<ec2-public-ip>:8081/swagger-ui` for the events-service API docs.

## Staying in the free tier

- **EC2**: the free tier covers 750 hours/month of a `t2.micro` or
  `t3.micro` — enough for one instance running continuously, but only one.
  Stop (don't just leave running) the instance when you're not demoing it:
  `aws ec2 stop-instances --instance-ids <id>`, or from the console.
- **S3**: 5 GB storage, 20,000 GET and 2,000 PUT requests/month free. A few
  hundred snapshot JPEGs is nowhere near that; just don't leave a long-running
  camera feed uploading unattended for days.
- **Data transfer**: 100 GB/month free egress. Fine for personal demo
  traffic; don't put this behind a public load test.
- Set a **AWS Budget** alert (Billing → Budgets → create a $1 threshold
  budget) so you get emailed before anything free-tier-adjacent turns into a
  real charge.

## Tearing down

When you're done:

```bash
docker compose down -v   # on the instance, if you want to wipe its local state too
```

Then in the AWS console: terminate the EC2 instance, empty the S3 bucket
(S3 → bucket → Empty), delete the bucket, and delete the IAM user's access
key. Terminated/deleted resources don't bill; stopped EC2 instances still
bill for their attached EBS storage, so terminate rather than just stop if
you're done for good.
