# What mgmt01 may do in AWS, and nothing more: read the vCenter login, register the workstations it
# builds as managed nodes (with the host role only), keep each workstation's login in Secrets Manager
# and read the Ansible bundle. The firewall and host roles live in terraform/network/vpn.tf.

resource "aws_iam_role" "mgmt" {
  name = "innovatech-onprem-mgmt-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ssm.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = { StringEquals = { "aws:SourceAccount" = local.account } }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "mgmt_ssm" {
  role       = aws_iam_role.mgmt.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

# The vCenter login: Terraform creates the empty secret; the value is put in once from vsphere.env
# (scripts/office/put-vsphere-secret.sh), so it never enters Git or the Terraform state.
resource "aws_secretsmanager_secret" "vsphere" {
  name                    = "innovatech-cs3/vsphere"
  description             = "vCenter login for mgmt01 (GOVC_URL, GOVC_USERNAME, GOVC_PASSWORD)"
  recovery_window_in_days = 0
}

resource "aws_iam_role_policy" "mgmt" {
  name = "build-workstations"
  role = aws_iam_role.mgmt.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "VcenterLogin"
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = aws_secretsmanager_secret.vsphere.arn
      },
      {
        Sid    = "WorkstationLogins"
        Effect = "Allow"
        Action = ["secretsmanager:CreateSecret", "secretsmanager:PutSecretValue", "secretsmanager:DeleteSecret",
        "secretsmanager:DescribeSecret", "secretsmanager:TagResource"]
        Resource = "arn:aws:secretsmanager:${local.region}:${local.account}:secret:innovatech-cs3/workstation/*"
      },
      {
        Sid      = "RegisterWorkstations"
        Effect   = "Allow"
        Action   = ["ssm:CreateActivation", "ssm:DeleteActivation", "ssm:DescribeInstanceInformation", "ssm:AddTagsToResource", "ssm:DeregisterManagedInstance"]
        Resource = "*"
      },
      {
        Sid       = "OnlyTheHostRole"
        Effect    = "Allow"
        Action    = "iam:PassRole"
        Resource  = "arn:aws:iam::${local.account}:role/innovatech-onprem-host-role"
        Condition = { StringEquals = { "iam:PassedToService" = "ssm.amazonaws.com" } }
      },
      {
        Sid      = "WorkstationIds"
        Effect   = "Allow"
        Action   = ["ssm:PutParameter", "ssm:DeleteParameter"]
        Resource = "arn:aws:ssm:${local.region}:${local.account}:parameter/innovatech/onprem/ws-*"
      },
      # Offboarding: sign in to the leaving employee's VM to pack their files (workstation login),
      # and hand the encrypted archive to srv01 (upload key). Never the archive decryption key.
      {
        Sid    = "ArchiveFiles"
        Effect = "Allow"
        Action = ["secretsmanager:GetSecretValue"]
        Resource = [
          "arn:aws:secretsmanager:${local.region}:${local.account}:secret:innovatech-cs3/workstation/*",
          aws_secretsmanager_secret.archive_upload.arn,
        ]
      },
    ]
  })
}

# Work files of offboarded employees (Architecture Design §8). Terraform creates the empty secrets;
# scripts/office/put-archive-keys.sh puts in the values once, so no key enters Git or the state.
# The upload key lets mgmt01 add files to srv01's drop folder and nothing else. The decryption key
# is read only by an admin who restores files (scripts/archive-files.sh); no office node may read it.
resource "aws_secretsmanager_secret" "archive_upload" {
  name                    = "innovatech-cs3/archive-upload-key"
  description             = "SSH key with which mgmt01 hands encrypted archives to srv01 (write-only)"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret" "archive_decrypt" {
  name                    = "innovatech-cs3/archive-decrypt-key"
  description             = "age identity that decrypts the archived work files; admins only"
  recovery_window_in_days = 7 # losing it makes every archive unreadable
}
