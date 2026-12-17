locals {
  env = {
    # OpenStreetMap（Overpass）だけを使う。Google Places は鍵と料金が要るので使わない
    POI_PROVIDER = "osm"
    # Overpass は混んでいると 1 分ほどかかる
    POI_REQUEST_TIMEOUT_S = "90"
  }
}

resource "google_cloud_run_v2_service" "app" {
  name     = var.service
  location = var.region

  # LB（サーバーレス NEG）経由のアクセスだけ受ける。platform の drift 検査がこの値を見ている
  ingress = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"

  # サービスを消すときは、先に false にして apply してから destroy する
  deletion_protection = true

  template {
    # platform が作った実行アカウント。既定の compute SA では動かさない
    service_account = "run-${var.service}@${var.project_id}.iam.gserviceaccount.com"

    scaling {
      min_instance_count = 0
      # 書き出しのジョブと検索結果のキャッシュをメモリに持つので、1 台で動かす
      max_instance_count = 1
    }

    containers {
      image = var.image

      ports {
        container_port = 8080
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
        # 書き出し（/v1/export）は応答を返したあとに裏で動くので、動いている間は CPU を止めない
        cpu_idle = false
      }

      dynamic "env" {
        for_each = local.env
        content {
          name  = env.key
          value = env.value
        }
      }
    }
  }
}

output "cloud_run_uri" {
  description = "Cloud Run の URL。ingress を絞っているので、外からは platform の LB（https://<キー>.takachanman.com）経由で開く"
  value       = google_cloud_run_v2_service.app.uri
}
