# Guacamole credentials, generated here so no value is ever typed or stored in Git.
# Two secrets, not one: the lifecycle Lambdas may read the admin login (they manage connections
# through the REST API) but have no reason to see the database password.

resource "random_password" "guacamole_admin" {
  length  = 32
  special = false # passed through JSON, SQL variables and HTTP forms; length gives the strength
}

resource "random_password" "guacamole_db" {
  length  = 32
  special = false
}

resource "aws_secretsmanager_secret" "guacamole" {
  name        = "innovatech-cs3/guacamole"
  description = "Guacamole administrator (database authentication) used by the lifecycle Lambdas"
}

resource "aws_secretsmanager_secret_version" "guacamole" {
  secret_id = aws_secretsmanager_secret.guacamole.id
  secret_string = jsonencode({
    "username" = "lifecycle-admin"
    "password" = random_password.guacamole_admin.result
  })
}

resource "aws_secretsmanager_secret" "guacamole_db" {
  name        = "innovatech-cs3/guacamole-db"
  description = "PostgreSQL role guacamole on the RDS instance"
}

resource "aws_secretsmanager_secret_version" "guacamole_db" {
  secret_id = aws_secretsmanager_secret.guacamole_db.id
  secret_string = jsonencode({
    "username" = "guacamole"
    "password" = random_password.guacamole_db.result
  })
}
