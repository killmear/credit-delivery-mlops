terraform {
  required_providers { yandex = { source = "yandex-cloud/yandex" } }
}
variable "zone" { type = string }
variable "network_id" { type = string }
variable "subnet_id" { type = string }
variable "security_group_id" { type = string }
variable "cluster_account_id" { type = string }
variable "node_account_id" { type = string }
variable "gpu_platform_id" { type = string }
variable "gpu_nodes" { type = number }

resource "yandex_kubernetes_cluster" "scoring" {
  name                    = "credit-delivery"
  network_id              = var.network_id
  service_account_id      = var.cluster_account_id
  node_service_account_id = var.node_account_id
  network_policy_provider = "CALICO"
  master {
    public_ip          = true
    security_group_ids = [var.security_group_id]
    zonal {
      zone      = var.zone
      subnet_id = var.subnet_id
    }
  }
}
resource "yandex_kubernetes_node_group" "cpu" {
  cluster_id  = yandex_kubernetes_cluster.scoring.id
  name        = "credit-cpu"
  node_labels = { accelerator = "cpu" }
  instance_template {
    platform_id = "standard-v3"
    network_interface {
      nat                = true
      subnet_ids         = [var.subnet_id]
      security_group_ids = [var.security_group_id]
    }
    resources {
      cores  = 4
      memory = 8
    }
    boot_disk { size = 64 }
  }
  scale_policy {
    fixed_scale { size = 2 }
  }
  allocation_policy {
    location { zone = var.zone }
  }
}
resource "yandex_kubernetes_node_group" "gpu" {
  count       = var.gpu_nodes
  cluster_id  = yandex_kubernetes_cluster.scoring.id
  name        = "credit-gpu"
  node_labels = { accelerator = "nvidia" }
  node_taints = ["nvidia.com/gpu=present:NoSchedule"]
  instance_template {
    platform_id = var.gpu_platform_id
    network_interface {
      nat                = true
      subnet_ids         = [var.subnet_id]
      security_group_ids = [var.security_group_id]
    }
    resources {
      cores  = 8
      memory = 32
      gpus   = 1
    }
    gpu_settings { gpu_environment = "runc_drivers_cuda" }
    boot_disk { size = 100 }
  }
  scale_policy {
    fixed_scale { size = 1 }
  }
  allocation_policy {
    location { zone = var.zone }
  }
}
output "id" { value = yandex_kubernetes_cluster.scoring.id }
