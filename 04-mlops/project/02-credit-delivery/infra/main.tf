terraform {
  required_version = ">= 1.6"
  required_providers {
    yandex = { source = "yandex-cloud/yandex", version = "~> 0.140" }
  }
  backend "s3" {}
}

provider "yandex" {
  folder_id = var.folder_id
  zone      = var.zone
}

module "vpc" {
  source     = "./modules/vpc"
  zone       = var.zone
  admin_cidr = var.admin_cidr
}

module "storage" {
  source    = "./modules/storage"
  bucket    = var.artifact_bucket
  folder_id = var.folder_id
}

module "kubernetes" {
  source             = "./modules/kubernetes"
  zone               = var.zone
  network_id         = module.vpc.network_id
  subnet_id          = module.vpc.subnet_id
  security_group_id  = module.vpc.security_group_id
  cluster_account_id = var.cluster_account_id
  node_account_id    = var.node_account_id
  gpu_platform_id    = var.gpu_platform_id
  gpu_nodes          = var.gpu_nodes
}

module "monitoring" {
  count     = var.create_cloud_log_group ? 1 : 0
  source    = "./modules/monitoring"
  folder_id = var.folder_id
}

moved {
  from = module.monitoring
  to   = module.monitoring[0]
}

output "cluster_id" { value = module.kubernetes.id }
output "artifact_bucket" { value = module.storage.bucket }
output "log_group_id" { value = one(module.monitoring[*].log_group_id) }
