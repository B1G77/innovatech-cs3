Sandbox probe, account 286439316079, region eu-central-1, 2026-11-16T11:21Z

| Check | Verdict | Response (first 160 characters) |
|---|---|---|
| EKS list clusters | DENIED | (AccessDeniedException) when calling the ListClusters operation: User: arn:aws:sts::286439316079:assumed-role/AWSReservedSSO_fh |
| EKS create cluster | DENIED | (AccessDeniedException) when calling the CreateCluster operation: User: arn:aws:sts::286439316079:assumed-role/AWSReservedSSO_f |
| EKS create node group | DENIED | (AccessDeniedException) when calling the CreateNodegroup operation: User: arn:aws:sts::286439316079:assumed-role/AWSReservedSSO |
| RDS describe instances | ALLOWED |   |
| RDS create, gp2, single AZ | ALLOWED | (DBSubnetGroupNotFoundFault) when calling the CreateDBInstance operation: DBSubnetGroup 'cs3-probe-does-not-exist' not found.  |
| RDS create, gp3 | DENIED | (AccessDenied) when calling the CreateDBInstance operation: User: arn:aws:sts::286439316079:assumed-role/AWSReservedSSO_fhictis |
| RDS create, Multi-AZ | ALLOWED | (DBSubnetGroupNotFoundFault) when calling the CreateDBInstance operation: DBSubnetGroup 'cs3-probe-does-not-exist' not found.  |
| EBS create gp3 volume | ALLOWED | (DryRunOperation) when calling the CreateVolume operation: Request would have succeeded, but DryRun flag is set.  |
| Budgets describe | ALLOWED | None  |
| Budgets create | ALLOWED | (ValidationException) when calling the CreateBudget operation: 1 validation error detected: Value at 'budget.budgetLimit.amount |
| Cost Explorer query | ALLOWED | 0.0001468722  |
| ALB create | ALLOWED | (SubnetNotFound) when calling the CreateLoadBalancer operation: InvalidSubnetID.NotFound  |
| NAT gateway create | ALLOWED | (InvalidSubnet) when calling the CreateNatGateway operation: The subnet ID 'subnet-00000000000000000' is malformed  |
| IAM list roles | ALLOWED | AWSReservedSSO_fhictisb_IsbAdminsPS_054a128729ffd266 None  |
| IAM create role | ALLOWED | (MalformedPolicyDocument) when calling the CreateRole operation: Unknown field not  |
| IAM create instance profile (list) | ALLOWED | None  |
| IAM create OIDC provider | ALLOWED | (InvalidInput) when calling the CreateOpenIDConnectProvider operation: Unknown  |
| SSM create activation | ALLOWED | (ValidationException) when calling the CreateActivation operation: Nonexistent role or missing ssm service principal in trust p |
| Secrets Manager list | ALLOWED | None  |
| Step Functions list | ALLOWED | None  |
| CloudTrail describe | ALLOWED | fhict-security-trail  |
| CloudFront list | ALLOWED | None  |
| CloudFront create | ALLOWED | (NoSuchOrigin) when calling the CreateDistribution operation: One or more of your cache behavior target origins or origin group |
