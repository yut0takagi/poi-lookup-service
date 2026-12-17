# このサービスの Cloud Run。アカウント・イメージの置き場・状態ファイルの置き場・LB は
# takachanman-platform が作る（services.yaml に登録したキー = var.service）。

terraform {
  required_version = ">= 1.9"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.0"
    }
  }

  # 状態ファイルは platform の置き場の services/<キー>/ に置く。このサービスのデプロイ用アカウントは
  # そこしか書けない。prefix は deploy.yml が -backend-config="prefix=services/<キー>" で渡す
  backend "gcs" {
    bucket = "takachanman-jp-platform-tfstate"
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}
