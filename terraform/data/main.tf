# PostgreSQL for the HR portal (database hr) and, later, Keycloak (database keycloak).
# Storage is gp2: the sandbox denies gp3 for RDS (probe of 11 November). The master password is
# created and rotated by RDS in Secrets Manager, so it never appears in code, state or a terminal.

resource "aws_db_subnet_group" "main" {
  name       = "innovatech-cs3"
  subnet_ids = local.network.data_subnet_ids
  tags       = { Name = "innovatech-cs3" }
}

resource "aws_db_instance" "main" {
  identifier     = "innovatech-cs3"
  engine         = "postgres"
  engine_version = "18.6" # newest for db.t3.micro on gp2 (describe-orderable-db-instance-options, 18 Nov)
  instance_class = "db.t3.micro"

  allocated_storage = 20
  storage_type      = "gp2"
  storage_encrypted = true

  db_name                     = "hr"
  username                    = "hradmin"
  manage_master_user_password = true

  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [local.network.db_sg_id]
  publicly_accessible    = false
  multi_az               = var.multi_az

  backup_retention_period   = 7
  deletion_protection       = true
  skip_final_snapshot       = false
  final_snapshot_identifier = "innovatech-cs3-final"
  copy_tags_to_snapshot     = true

  auto_minor_version_upgrade      = true
  enabled_cloudwatch_logs_exports = ["postgresql"]
  apply_immediately               = true

  tags = { Name = "innovatech-cs3" }
}
