variable "project_id" {
  description = "GCP プロジェクト"
  type        = string
  default     = "takachanman-jp"
}

variable "service" {
  description = "platform の services.yaml のキー。Cloud Run の名前とサブドメインを兼ねる"
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{0,21}[a-z0-9]$", var.service))
    error_message = "英小文字・数字・ハイフンで 2〜23 文字（platform の services.yaml と同じ決まり）。"
  }
}

variable "region" {
  description = "platform の services.yaml の region と揃える"
  type        = string
  default     = "asia-northeast1"
}

variable "image" {
  description = "デプロイするイメージ（<region>-docker.pkg.dev/<project>/<キー>/app:<タグ>）"
  type        = string
}
