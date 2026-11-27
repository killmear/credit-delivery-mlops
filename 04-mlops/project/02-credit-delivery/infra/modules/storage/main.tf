terraform {
  required_providers { yandex = { source = "yandex-cloud/yandex" } }
}
variable "bucket" { type = string }
variable "folder_id" { type = string }
resource "yandex_storage_bucket" "artifacts" {
  bucket    = var.bucket
  folder_id = var.folder_id
  versioning { enabled = true }
  anonymous_access_flags {
    read        = false
    list        = false
    config_read = false
  }
}
output "bucket" { value = yandex_storage_bucket.artifacts.bucket }
