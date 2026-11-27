variable "folder_id" { type = string }
variable "zone" { type = string }
variable "admin_cidr" { type = string }
variable "artifact_bucket" { type = string }
variable "cluster_account_id" { type = string }
variable "node_account_id" { type = string }
variable "gpu_platform_id" { type = string }
variable "create_cloud_log_group" {
  type    = bool
  default = true
}
variable "gpu_nodes" {
  type    = number
  default = 0
  validation {
    condition     = contains([0, 1], var.gpu_nodes)
    error_message = "Use 0 or 1 GPU nodes for this project."
  }
}
