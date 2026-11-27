terraform {
  required_providers { yandex = { source = "yandex-cloud/yandex" } }
}
variable "folder_id" { type = string }
resource "yandex_logging_group" "operations" {
  folder_id        = var.folder_id
  name             = "credit-operations"
  retention_period = "168h"
}
output "log_group_id" { value = yandex_logging_group.operations.id }
