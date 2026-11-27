terraform {
  required_providers { yandex = { source = "yandex-cloud/yandex" } }
}
variable "zone" { type = string }
variable "admin_cidr" { type = string }

resource "yandex_vpc_network" "scoring" { name = "credit-delivery" }
resource "yandex_vpc_subnet" "nodes" {
  name           = "credit-nodes"
  network_id     = yandex_vpc_network.scoring.id
  zone           = var.zone
  v4_cidr_blocks = ["10.42.0.0/24"]
}
resource "yandex_vpc_security_group" "cluster" {
  name       = "credit-kubernetes"
  network_id = yandex_vpc_network.scoring.id
  ingress {
    protocol          = "ANY"
    predefined_target = "self_security_group"
    from_port         = 0
    to_port           = 65535
  }
  ingress {
    protocol          = "TCP"
    predefined_target = "loadbalancer_healthchecks"
    from_port         = 0
    to_port           = 65535
  }
  ingress {
    description    = "Kubernetes pod and service networks"
    protocol       = "ANY"
    v4_cidr_blocks = ["10.96.0.0/16", "10.112.0.0/16"]
    from_port      = 0
    to_port        = 65535
  }
  ingress {
    protocol       = "TCP"
    v4_cidr_blocks = [var.admin_cidr]
    port           = 443
  }
  ingress {
    protocol       = "TCP"
    v4_cidr_blocks = [var.admin_cidr]
    port           = 6443
  }
  egress {
    protocol       = "ANY"
    v4_cidr_blocks = ["0.0.0.0/0"]
    from_port      = 0
    to_port        = 65535
  }
}
output "network_id" { value = yandex_vpc_network.scoring.id }
output "subnet_id" { value = yandex_vpc_subnet.nodes.id }
output "security_group_id" { value = yandex_vpc_security_group.cluster.id }
