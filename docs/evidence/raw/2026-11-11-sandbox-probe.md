Sandbox probe, account 286439316079, region eu-central-1, 2026-11-11T19:41Z

| Check | Verdict | Response (first 160 characters) |
|---|---|---|
| EKS list clusters | DENIED | (AccessDeniedException) when calling the ListClusters operation: User: arn:aws:sts::286439316079:assumed-role/AWSReserv
| EKS create cluster | DENIED | (AccessDeniedException) when calling the CreateCluster operation: User: arn:aws:sts::286439316079:assumed-role/AWSRese
| EKS create node group | DENIED | (AccessDeniedException) when calling the CreateNodegroup operation: User: arn:aws:sts::286439316079:assumed-role/AW
| RDS describe instances | ALLOWED |   |
| RDS create, gp2, single AZ | ALLOWED | (DBSubnetGroupNotFoundFault) when calling the CreateDBInstance operation: DBSubnetGroup 'cs3-probe-does-not-e
| RDS create, gp3 | DENIED | (AccessDenied) when calling the CreateDBInstance operation: User: arn:aws:sts::286439316079:assumed-role/AWSReservedSSO_f
| RDS create, Multi-AZ | ALLOWED | (DBSubnetGroupNotFoundFault) when calling the CreateDBInstance operation: DBSubnetGroup 'cs3-probe-does-not-exist' 
| EBS create gp3 volume | ALLOWED | (DryRunOperation) when calling the CreateVolume operation: Request would have succeeded, but DryRun flag is set.  
| Budgets describe | ALLOWED | None  |
| Budgets create | ALLOWED | (ValidationException) when calling the CreateBudget operation: 1 validation error detected: Value at 'budget.budgetLimit.
| Cost Explorer query | ALLOWED | 0.0001156054  |
| CloudFront list | ALLOWED | None  |
| CloudFront create | ALLOWED | (NoSuchOrigin) when calling the CreateDistribution operation: One or more of your cache behavior target origins or ori
