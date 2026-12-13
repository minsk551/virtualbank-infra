# STATIC VIOLATION FIXTURE ONLY. Never initialize/plan/apply this directory.
resource "cloudstack_security_group_rule" "ssh_public_fixture" {
  security_group_id = "fixture-never-deploy"
  rule {
    traffic_type = "ingress"
    protocol     = "tcp"
    ports        = ["22"]
    cidr_list    = ["0.0.0.0/0"]
  }
}
resource "cloudstack_security_group_rule" "db_public_fixture" {
  security_group_id = "fixture-never-deploy"
  rule {
    traffic_type = "ingress"
    protocol     = "tcp"
    ports        = ["5432"]
    cidr_list    = ["0.0.0.0/0"]
  }
}
