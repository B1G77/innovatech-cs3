# Configuration management of the office VMs (P3-02, P3-03): State Manager runs the Ansible playbook in
# ansible/ on every office node, chosen by its Role tag, and on workstations also by its AppRole and
# Platform tags (the employee's role decides the applications; Windows desktops get a PowerShell
# baseline instead). A workstation's baseline runs when it registers and every 30 minutes after, so a
# removed or added application is put right again.
# The onboarding workflow waits until all associations of a new workstation report Success.

resource "aws_s3_bucket" "artifacts" {
  bucket = "innovatech-cs3-artifacts-${local.account}"
}

resource "aws_s3_bucket_public_access_block" "artifacts" {
  bucket                  = aws_s3_bucket.artifacts.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}

# The office roles may read the bundle and nothing else in this bucket.
resource "aws_s3_bucket_policy" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "OfficeNodesReadBundle"
        Effect    = "Allow"
        Principal = { AWS = [for r in ["firewall", "host", "mgmt"] : "arn:aws:iam::${local.account}:role/innovatech-onprem-${r}-role"] }
        Action    = "s3:GetObject"
        Resource  = "${aws_s3_bucket.artifacts.arn}/bundles/*"
      },
      {
        Sid       = "TlsOnly"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:*"
        Resource  = [aws_s3_bucket.artifacts.arn, "${aws_s3_bucket.artifacts.arn}/*"]
        Condition = { Bool = { "aws:SecureTransport" = "false" } }
      },
    ]
  })
  depends_on = [aws_iam_role.mgmt]
}

data "archive_file" "bundle" {
  type        = "zip"
  source_dir  = "${path.module}/../../ansible"
  output_path = "${path.module}/.build/ansible.zip"
}

# The object name holds the bundle's hash: a changed playbook is a new name, which runs the
# associations on every node again.
resource "aws_s3_object" "bundle" {
  bucket = aws_s3_bucket.artifacts.id
  key    = "bundles/ansible-${data.archive_file.bundle.output_md5}.zip"
  source = data.archive_file.bundle.output_path
}

resource "aws_ssm_document" "ansible" {
  name            = "innovatech-cs3-ApplyAnsible"
  document_type   = "Command"
  document_format = "YAML"
  content = yamlencode({
    schemaVersion = "2.2"
    description   = "Download the Innovatech office bundle and run its Ansible playbook locally."
    parameters = {
      NodeRole = { type = "String", allowedValues = ["firewall", "server", "mgmt", "workstation"] }
      AppRole  = { type = "String", default = "none", allowedValues = ["none", "hr", "developer", "finance", "it-admin"] }
      Bucket   = { type = "String", default = aws_s3_bucket.artifacts.id }
      Key      = { type = "String", allowedPattern = "^bundles/ansible-[0-9a-f]{32}\\.zip$" }
    }
    mainSteps = [{
      action = "aws:runShellScript"
      name   = "ansible"
      inputs = {
        timeoutSeconds = "3600"
        runCommand = [
          "set -eu # runs under /bin/sh (dash on Ubuntu): no pipefail",
          "export DEBIAN_FRONTEND=noninteractive",
          # State Manager can start two runs on a new node seconds apart; the second failed on the apt
          # lists lock held by the first and its Failed status held the baseline gate (defect D-19).
          "exec 9>/run/innovatech-ansible.lock && flock 9",
          # apt waits for the dpkg lock but not for the lists lock a first-boot apt job may hold.
          "command -v ansible-playbook >/dev/null || for i in 1 2 3 4 5 6 7 8 9 10; do { apt-get -o DPkg::Lock::Timeout=600 update -q && apt-get -o DPkg::Lock::Timeout=600 install -y -q ansible-core python3-boto3; } && break; [ $i -lt 10 ] && sleep 30; done",
          "command -v ansible-playbook >/dev/null",
          "work=$(mktemp -d) && cd \"$work\"",
          # Retry: an office node has no internet while fw01 restarts.
          "for i in 1 2 3 4 5 6 7 8 9 10; do python3 -c \"import boto3,sys; boto3.client('s3', region_name='${local.region}').download_file(sys.argv[1], sys.argv[2], 'bundle.zip')\" '{{ Bucket }}' '{{ Key }}' && break; sleep 30; done; test -s bundle.zip",
          "python3 -m zipfile -e bundle.zip .",
          "extra=''; [ '{{ AppRole }}' = none ] || extra='-e app_role={{ AppRole }}'",
          "ansible-playbook -c local -i localhost, site.yml -e node_role={{ NodeRole }} $extra -e aws_region=${local.region}",
          "cd / && rm -rf \"$work\"",
        ]
      }
    }]
  })
}

locals {
  # The desktop platform per employee role, as PLATFORM in ansible/roles/mgmt/files/workstation.py:
  # Windows 10 for the office roles, Ubuntu for Developer (Docker) and IT Admin (Linux tools).
  role_platform = { hr = "windows", developer = "linux", finance = "windows", it-admin = "linux" }
  # association => target tags and parameters
  associations = merge(
    { for r in ["firewall", "server", "mgmt"] : r => { tags = { Role = r }, node_role = r, app_role = "none", schedule = "cron(0 3 ? * SUN *)" } },
    { for a, p in local.role_platform : "ws-${a}" => { tags = { Role = "workstation", AppRole = a, Platform = "linux" }, node_role = "workstation", app_role = a, schedule = "rate(30 minutes)" } if p == "linux" },
  )
  windows_roles = [for a, p in local.role_platform : a if p == "windows"]
}

resource "aws_ssm_association" "ansible" {
  for_each = local.associations

  name                = aws_ssm_document.ansible.name
  association_name    = "innovatech-cs3-ansible-${each.key}"
  schedule_expression = each.value.schedule # also runs when a node first matches the targets
  max_concurrency     = "50%"
  max_errors          = "100%" # one broken workstation must not stop the others
  compliance_severity = "HIGH"

  parameters = {
    NodeRole = each.value.node_role
    AppRole  = each.value.app_role
    Key      = aws_s3_object.bundle.key
  }

  dynamic "targets" {
    for_each = each.value.tags
    content {
      key    = "tag:${targets.key}"
      values = [targets.value]
    }
  }
}

# Windows desktops: the same gate with a PowerShell baseline (files/windows-baseline.ps1), run as SYSTEM.
resource "aws_ssm_document" "windows" {
  name            = "innovatech-cs3-WindowsBaseline"
  document_type   = "Command"
  document_format = "YAML"
  content = yamlencode({
    schemaVersion = "2.2"
    description   = "Innovatech Windows workstation baseline and the applications of the employee's role."
    parameters = {
      AppRole = { type = "String", allowedValues = local.windows_roles }
    }
    mainSteps = [{
      action       = "aws:runPowerShellScript"
      name         = "baseline"
      precondition = { StringEquals = ["platformType", "Windows"] }
      inputs = {
        timeoutSeconds = "3600"
        runCommand     = concat(["$AppRole = '{{ AppRole }}'"], split("\n", file("${path.module}/files/windows-baseline.ps1")))
      }
    }]
  })
}

resource "aws_ssm_association" "windows" {
  for_each = toset(local.windows_roles)

  name                = aws_ssm_document.windows.name
  association_name    = "innovatech-cs3-windows-ws-${each.key}"
  schedule_expression = "rate(30 minutes)"
  max_concurrency     = "50%"
  max_errors          = "100%"
  compliance_severity = "HIGH"
  parameters          = { AppRole = each.key }

  targets {
    key    = "tag:Role"
    values = ["workstation"]
  }
  targets {
    key    = "tag:AppRole"
    values = [each.key]
  }
  targets {
    key    = "tag:Platform"
    values = ["windows"]
  }
}

output "artifacts_bucket" {
  value = aws_s3_bucket.artifacts.id
}
