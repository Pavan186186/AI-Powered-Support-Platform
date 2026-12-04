# S3 Access Denied & IAM Permission Failure Runbook

**Category:** runbook
**Service:** export-service
**Error Codes:** ERR_S3_ACCESS_DENIED, AccessDenied
**Tags:** aws, s3, iam, kms, permissions, storage

## Overview
`export-service` reads customer templates and writes generated report archives to encrypted Amazon S3 buckets using IRSA (IAM Roles for Service Accounts) or ECS task roles. When AWS returns HTTP 403 `AccessDenied` (`ERR_S3_ACCESS_DENIED`), report uploads, presigned download URL generation, and artifact reads fail immediately. Note that S3 `AccessDenied` can be triggered not only by missing `s3:GetObject` / `s3:PutObject` IAM permissions, but also by KMS key policies, bucket policies, VPC endpoint policies, or expired STS credentials.

## Symptoms & Log Signatures
Customers see "Failed to download or export report" errors with HTTP 500 or 403 responses. `export-service` logs capture `ERROR` JSON entries with `error_code: "ERR_S3_ACCESS_DENIED"` or `"AccessDenied"` and messages such as `botocore.exceptions.ClientError: An error occurred (AccessDenied) when calling the PutObject operation: Access Denied` or `AccessDeniedException: User is not authorized to perform: kms:GenerateDataKey`. Often the failure starts immediately after an IAM Terraform apply, a bucket migration, or enabling SSE-KMS default encryption on a bucket.

## Root Causes
1. **Missing KMS Key Permissions (`kms:GenerateDataKey` / `kms:Decrypt`):** When an S3 bucket uses a customer-managed KMS key (SSE-KMS), having `s3:PutObject` and `s3:GetObject` is insufficient; the caller's IAM role and the KMS key policy must both grant `kms:GenerateDataKey*` and `kms:Decrypt`.
2. **Bucket Policy Denying Non-TLS or Missing Encryption Headers:** Bucket policies enforcing `aws:SecureTransport: true` or `s3:x-amz-server-side-encryption: aws:kms` reject SDK calls that omit expected encryption headers or use plaintext HTTP.
3. **Missing `s3:ListBucket` vs. Object-Level Permissions:** S3 returns `AccessDenied` instead of `NoSuchKey` when reading a non-existent object if the IAM role lacks `s3:ListBucket` on the bucket ARN (`arn:aws:s3:::bucket-name`).
4. **Broken IRSA / ServiceAccount Annotation or Cross-Account ACL Ownership:** A Kubernetes deployment referencing the wrong `serviceAccountName`, or cross-account writes without `bucket-owner-full-control` / BucketOwnerEnforced ownership, blocks object access.

## Diagnostic Commands
Inspect the exact IAM role assumed by `export-service` pods and test S3/KMS authorization using the AWS CLI or IAM Policy Simulator:

```bash
kubectl describe sa export-service-sa -n production
aws sts get-caller-identity
aws s3api get-bucket-policy --bucket prod-support-exports
aws kms describe-key --key-id alias/support-exports-kms
```

Check CloudTrail `s3.amazonaws.com` and `kms.amazonaws.com` events filtered by `errorCode=AccessDenied` to see the exact `eventName`, `principalId`, and whether an explicit `Deny` or missing `Allow` caused the rejection.

## Step-by-Step Remediation
1. **Grant Missing S3 & KMS Actions:** Update the IAM role policy in Terraform to allow `s3:GetObject`, `s3:PutObject`, `s3:DeleteObject` on `arn:aws:s3:::<bucket>/*`, `s3:ListBucket` on `arn:aws:s3:::<bucket>`, and `kms:Decrypt` + `kms:GenerateDataKey` on the bucket's KMS key ARN.
2. **Verify KMS Key Policy Trust:** Ensure the KMS key policy allows the account root or explicitly includes the `export-service` IAM role ARN.
3. **Fix IRSA ServiceAccount Binding:** Confirm `eks.amazonaws.com/role-arn` on the Kubernetes ServiceAccount matches the intended role and restart pods so projected OIDC token volumes refresh.
4. **Verify Presigned URL Credentials:** Ensure presigned URLs are generated with a role/session whose TTL covers the requested `ExpiresIn` duration (STS temporary credentials cannot generate presigned URLs valid longer than the remaining session lifetime).

## Prevention
Validate IAM and KMS policies in CI using `terraform plan` + IAM Access Analyzer checks, include an integration smoke test uploading and reading a canary object via SSE-KMS in staging after every infra change, and enforce `BucketOwnerEnforced` object ownership on all S3 buckets.
