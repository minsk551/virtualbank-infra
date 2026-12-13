# T00 READ-ONLY probe. No infrastructure resource blocks and no apply required.
data "cloudstack_template" "ubuntu" {
  template_filter = "executable"
  filter {
    name  = "name"
    value = "^Ubuntu_24.04$"
  }
}
