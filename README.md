# POI Lookup Service 設計ドキュメント

キーワード（例: `カフェ`, `書店`, `コンビニエンスストア`）から、日本国内の店舗・施設について **店舗名 / 住所 / 座標(lat, lng) / 業態タグ** などを取得し、CSV / JSON で返すサービスの設計書。

> **実装ステータス**: 本リポジトリには設計書に加えて **動作する実装** が含まれています（FastAPI, Python 3.12, テスト 95 件パス）。
> 既定では **APIキー不要のモックプロバイダ** で完全にオフライン動作します。`POI_PROVIDER=google` に切り替えると実際の Google Places API を、`osm` で OpenStreetMap Overpass を使います。

---

## 0. Quick Start（実装を動かす）

### 0.1 セットアップ & 起動

```bash
# 依存インストール（uv 使用。https://docs.astral.sh/uv/）
make install            # = uv venv --python 3.12 && uv pip install -e ".[dev]"

# 起動（既定: モックプロバイダ、APIキー不要）
make run                # = uvicorn app.main:app --reload --port 8000
```

ブラウザで <http://localhost:8000> を開くと Web UI、<http://localhost:8000/docs> で OpenAPI ドキュメントが見られます。

### 0.2 使ってみる

```bash
# キーワード検索（JSON）
curl -s -X POST localhost:8000/v1/search \
  -H 'Content-Type: application/json' \
  -d '{"keyword":"カフェ","area":{"type":"prefecture","value":"神奈川県"}}' | jq

# CSV ダウンロード（UTF-8 BOM / CRLF / カテゴリは | 区切り）
curl -s -X POST localhost:8000/v1/search \
  -H 'Content-Type: application/json' \
  -d '{"keyword":"書店","format":"csv"}' -o bookstore.csv

# 非同期エクスポート（ジョブ作成 → ポーリング → ダウンロード）
JOB=$(curl -s -X POST localhost:8000/v1/export \
  -H 'Content-Type: application/json' \
  -d '{"keyword":"コンビニ","format":"jsonl"}' | jq -r .job_id)
curl -s localhost:8000/v1/jobs/$JOB | jq
curl -s localhost:8000/v1/jobs/$JOB/download -o convenience.jsonl

# 業態辞書
curl -s localhost:8000/v1/categories | jq
```

### 0.3 プロバイダの切り替え（`.env` または環境変数）

```bash
cp .env.example .env
# .env を編集:
#   POI_PROVIDER=google            # または "osm" / "google+osm"
#   POI_PLACES_API_KEY=xxxxx       # google 使用時は必須
#   POI_API_KEYS_RAW=key1,key2     # 設定すると X-API-Key 認証が有効化
```

### 0.4 テスト / Lint / Docker

```bash
make test          # pytest（95 件、外部通信なし・warnings-as-errors）
make lint          # ruff
make docker-build && make docker-run   # コンテナ起動（:8080）
```

### 0.5 エンドポイント一覧

| Method | Path | 用途 |
|---|---|---|
| POST | `/v1/search` | キーワード検索（`format` で JSON/CSV） |
| POST | `/v1/export` | 非同期 CSV/JSONL エクスポート（202 + `job_id`） |
| GET | `/v1/jobs/{job_id}` | ジョブ状態 |
| GET | `/v1/jobs/{job_id}/download` | 生成ファイル取得 |
| GET | `/v1/categories` | 業態辞書 |
| GET | `/healthz` | ヘルスチェック（有効プロバイダ表示） |
| GET | `/` , `/docs` | Web UI / OpenAPI |

### 0.6 コード構成

```
app/
  main.py              FastAPI アプリファクトリ（create_app）
  config.py            設定（POI_ 環境変数）
  container.py         DI ワイヤリング（プロバイダ/キャッシュ/サービス）
  models.py            Pydantic v2 モデル（POI, Area 判別ユニオン, DTO）
  categories.py        業態辞書 + キーワード正規化
  area.py              エリアフィルタ（都道府県/市区町村/bbox/円 + haversine）
  normalizer.py        プロバイダ生データ → POI（日本語住所パース含む）
  cache.py             クエリキャッシュ（30日 TTL, Places TOS 準拠）
  export.py            CSV(BOM/CRLF)/JSONL シリアライズ
  jobs.py              非同期エクスポートジョブ管理
  providers/           mock（既定）/ google_places / osm（Overpass）
  routers/             search / categories / export
  services/            search_service（検索オーケストレーション）
data/
  categories.yaml      業態辞書（12業態）
  fixtures/            モックプロバイダ用 POI データ
static/index.html      単一ファイル Web UI
deploy/                Dockerfile / Cloud Run / BigQuery DDL / スクリプト
tests/                 pytest（95 件）
```

**`https://poi-lookup.takachanman.com` へのデプロイ**: main に入ると `.github/workflows/deploy.yml` がイメージを作り、`infra/` の Terraform で Cloud Run を差し替えます。リポジトリ変数 `DEPLOY_READY` が `true` のときだけ動きます。データは OpenStreetMap だけを使い（鍵は不要）、許可した IP からだけ開けます。Overpass の公開サーバーが混んでいると、検索に 1 分ほどかかることがあります。

**自分の GCP プロジェクトに置く場合**: デプロイ手順は [`deploy/`](deploy/) 参照（`deploy/deploy.sh` で Cloud Build → Cloud Run、`deploy/bigquery_schema.sql` で DWH テーブル作成）。

### 0.7 Google Places を使う（実データ）

1. **GCP セットアップ**（一度だけ）
   ```bash
   # プロジェクト作成 + 請求先リンク（課金有効化が必須）
   gcloud projects create poi-lookup-svc --name="POI Lookup Service"
   gcloud config set project poi-lookup-svc
   gcloud billing projects link poi-lookup-svc --billing-account=<BILLING_ACCOUNT_ID>

   # Places API (New) を有効化（サービス名は places.googleapis.com）
   gcloud services enable places.googleapis.com

   # Places API 専用に制限した API キーを発行し、キー文字列を取得
   gcloud services api-keys create --display-name="poi-places" \
     --api-target=service=places.googleapis.com \
     --format="value(response.keyString)"
   ```
   コンソールなら「APIとサービス → 認証情報 → APIキー作成」→ **API制限で "Places API (New)" を選択**。
   （請求先アカウントには紐付け可能プロジェクト数の上限があり、超過時は別の請求先を使うか上限緩和申請が必要）

2. **キーを設定**
   ```bash
   export POI_PLACES_API_KEY=xxxxx
   export POI_PROVIDER=google        # または google+osm（OSMで補完）
   ```

3. **ワンショットで疎通確認**
   ```bash
   python scripts/try_google.py "カフェ" 東京都
   make try-google ARGS="書店 神奈川県"
   ```
   キー未設定や API 無効時は原因（Places API 有効化 / 課金 / キー制限）を案内します。

4. **サーバを実プロバイダで起動**
   ```bash
   make run-google      # POI_PROVIDER=google で uvicorn 起動
   ```
   `GET /healthz` の `providers` が `["google_places"]` になれば実データ経由です。

### 0.8 無料枠で使う / 課金を止める（コスト制御）

Google Places (New) は 2025-03 から **SKU 別の月次無料枠**（超過後に従量課金）。多層で守る。

**① 無料枠を最大化（Pro SKU に留める）**
Text Search は取得フィールドで課金 SKU が変わり、**最上位フィールドで課金**される。
- Pro（`location` / `formattedAddress` / `types`）: **月 5,000 回無料**
- Enterprise（`phone` / `website` 等の連絡先）: **月 1,000 回無料**（単価も高い）

→ 既定で連絡先フィールドを**取得しない**（`POI_PLACES_CONTACT_FIELDS=false`）。電話/URLが必要な時だけ `true`。

**② アプリ側の月次コール上限＋無料フォールバック**
```bash
POI_PLACES_MONTHLY_LIMIT=4500     # 5,000未満で自動停止（0=無制限）
POI_PROVIDER=google+osm           # 上限到達で無料の OSM に自動フォールバック
```
上限到達後は Google を呼ばず、`osm` があればそちらで結果を返す（`google` 単独なら空を返して**課金しない**）。
※ この上限はプロセス内メモリのため再起動でリセット。確実な保証は下記③。

**③ GCP 側でハードキャップ（本命の保証）**
コンソール → 「API とサービス → Places API (New) → 割り当てと上限」→ **1 日あたりのリクエスト数**を上限設定（例: 150/日 ≈ 4,500/月）。超過分は Google が 429 で拒否し、**課金は発生しない**。
予算アラートも併用推奨: 「お支払い → 予算とアラート」で $1 等の予算を作成（アラートのみ・停止はしない）。

**④ 完全無料で運用**
```bash
POI_PROVIDER=osm     # Google を一切使わない（OpenStreetMap のみ・ODbL）
POI_OSM_USER_AGENT=poi-search-client/0.1   # 省略可。Overpass に名乗る名前（httpx の既定のままだと 406 で拒否される）
```

> 現在の `.env` は `POI_PLACES_MONTHLY_LIMIT=4500` / 連絡先フィールド off に設定済み。まず①②で無料枠内、③で万一の暴発も遮断できる。

---

## 1. サービス概要

### 1.1 何をするサービスか
- 入力: 業態キーワード（フリーテキスト） + 任意の地理条件（都道府県、緯度経度+半径、境界ボックスなど）
- 出力: 該当施設のリスト（`name`, `address`, `lat`, `lng`, `category`, `source`, `retrieved_at`）を CSV / JSON で返却
- 用途:
  - 商圏分析（例: ある地点の周辺にある特定業態の密度を調べる）
  - 出店・エリア戦略の検討インプット
  - 分析基盤連携（BigQuery へロードして SQL 分析）
  - 「業態別 POI カタログ」の作成

### 1.2 スコープ
| In Scope | Out of Scope |
|---|---|
| 日本国内の POI 検索 | 海外 POI |
| 業態キーワード → 店舗リスト変換 | ユーザーの現在地取得 UI |
| CSV / JSON エクスポート | 個別施設の売上・来客数推定 |
| BigQuery へのバッチロード | ナビゲーション / 経路案内 |
| API + シンプルな Web UI | 施設予約機能 |

---

## 2. ユースケース

### UC-1. アナリストが業態別 POI 一覧を落としたい
```
入力: keyword="カフェ", prefecture="東京都", format="csv"
出力: cafe_tokyo_20260719.csv (name, address, lat, lng, category, ...)
```

### UC-2. BigQuery に定期取り込み
```
Cloud Scheduler → Cloud Run → Places API → GCS(JSONL) → BigQuery Load
```
週次で更新。差分は `retrieved_at` で管理。

### UC-3. 他ツールから API 連携
レポート生成ツールやワークフローから REST 経由で呼び出し、商圏内 POI を成果物へ自動挿入。

---

## 3. データソース比較

日本国内で「業態キーワード → 店舗」を引ける主なソースを整理する。**まずは Google Places API を主軸に、必要に応じて OSM / e-Stat で補完** する構成を推奨。

| ソース | 業態カバレッジ | 座標精度 | 商用利用 | コスト | 備考 |
|---|---|---|---|---|---|
| **Google Places API (New)** | ◎ | ◎ | ○（TOS遵守） | 従量課金 | Text Search / Nearby Search。**キャッシュは 30日まで**（TOS 制約）。POI 名・住所・座標・カテゴリ・営業時間まで揃う |
| **OpenStreetMap (Overpass API)** | ○（地方は疎） | ○ | ◎（ODbL） | 無料 | 業態タグは `shop=*`, `amenity=*`, `leisure=*`。`brand=*` などのタグで絞れる場合あり |
| **国土地理院 地理院地図 / 基盤地図情報** | △（施設限定） | ◎ | ◎ | 無料 | 座標基準として補正用に有用 |
| **e-Stat / 経済センサス** | △（業種コード単位、店舗名なし） | ×（メッシュ集計） | ◎ | 無料 | 密度分布の把握用 |
| **iタウンページ等の民間 DB** | ◎ | ○ | 契約要 | 有償 | スクレイピングは規約違反リスク大。使うなら正規契約 |
| **ゼンリン住宅地図** | ◎ | ◎ | 契約要 | 高額 | 精度は最強だが、この用途にはオーバースペック |

### 3.1 推奨構成
- **Primary**: Google Places API (New) — Text Search (`searchText`) + Place Details
- **Fallback / 補完**: OSM Overpass — Places に無い / 座標がズレるケースの二次照合
- **メタ**: e-Stat 業種コード表 — キーワードを業種コードにマッピングする辞書として

### 3.2 Google Places API を主軸にする理由
- カフェ、書店、コンビニ、ドラッグストア等の商業 POI カバレッジが日本で最も高い
- `types` + `textQuery` の組み合わせで業態絞り込みが正確
- Field Mask で必要フィールドだけ引けるため、コスト最適化しやすい

### 3.3 法務・利用規約チェックリスト
- Google Places データを **30日超キャッシュしない**（TOS）
- BigQuery に保存する場合、`retrieved_at` を必ず入れて 30日で expire する `PARTITION EXPIRE` を設定
- 「Google マップに戻せる状態」を担保（`place_id` を保持）
- CSV エクスポート時にライセンス注記を含める

---

## 4. アーキテクチャ

### 4.1 全体構成（GCP ベース）

```
[ Client / Slack Bot / Internal Skills ]
              │ HTTPS
              ▼
      ┌───────────────────┐
      │  Cloud Run (API)  │  ← FastAPI
      │   /search         │
      │   /export         │
      └────────┬──────────┘
               │
     ┌─────────┼─────────┐
     ▼         ▼         ▼
  Places   Overpass   Firestore
  API      API        (query cache <30d)
     │         │         ▲
     └────┬────┘         │
          ▼              │
      Normalize ─────────┘
          │
          ▼
   ┌─────────────┐    ┌──────────────┐
   │  GCS bucket │───▶│  BigQuery    │
   │  (JSONL)    │    │  poi_catalog │
   └─────────────┘    └──────────────┘
                            │
                            ▼
                     [ Analyst / Looker Studio ]
```

### 4.2 主要コンポーネント

| コンポーネント | 役割 | 技術 |
|---|---|---|
| API Gateway | 認証・レート制限 | Cloud Run + IAP or API Key |
| Search Service | キーワード → Places API 呼び出し | FastAPI (Python 3.12) |
| Enricher | Overpass 補完・住所正規化 | 同上 |
| Normalizer | ソース混在データの統一スキーマ変換 | Pydantic v2 |
| Cache | 直近クエリの再利用（TTL: 30日） | Firestore or Redis (Memorystore) |
| Storage | 生データ保存 | GCS (JSONL, gzip) |
| DWH | 分析用 | BigQuery `poi_catalog.pois` |
| Scheduler | 定期バッチ実行 | Cloud Scheduler |

### 4.3 リクエスト → レスポンス フロー
1. クライアントが `POST /search` に `{keyword, area, format}` を投げる
2. `keyword` を **業態辞書** で正規化（`カフェ` → query=`カフェ`, types=`cafe`/`coffee_shop`）
3. Firestore キャッシュヒット判定（同一クエリ + 30日以内なら即返却）
4. Miss なら Google Places `searchText` を呼ぶ（ページング対応、最大 60件/クエリ）
5. 地域指定がある場合は `locationBias` / `locationRestriction` で絞る
6. 各 `place_id` の Place Details を並列取得（必要フィールドのみ）
7. Normalizer で統一スキーマに整形
8. Firestore に書き込み + GCS へ append（オプション）
9. `format` に応じて JSON / CSV を返す

---

## 5. API 仕様

### 5.1 `POST /v1/search`
キーワード検索。同期呼び出し。少量取得向け（〜200件）。

**Request**
```json
{
  "keyword": "カフェ",
  "area": {
    "type": "prefecture",
    "value": "東京都"
  },
  "max_results": 100,
  "format": "json"
}
```

`area.type` は `prefecture` / `city` / `bbox` / `circle` を受け付ける。

- `bbox`: `{ "min_lat": ..., "min_lng": ..., "max_lat": ..., "max_lng": ... }`
- `circle`: `{ "lat": ..., "lng": ..., "radius_m": 3000 }`

**Response (JSON)**
```json
{
  "query": {
    "keyword": "カフェ",
    "normalized_keyword": "カフェ",
    "area": { "type": "prefecture", "value": "東京都" },
    "retrieved_at": "2026-07-19T10:30:00+09:00"
  },
  "count": 87,
  "results": [
    {
      "place_id": "ChIJ...",
      "name": "カフェ 渋谷スクランブル店",
      "address": "東京都渋谷区渋谷1-2-3",
      "prefecture": "東京都",
      "city": "渋谷区",
      "postal_code": "150-0002",
      "lat": 35.6598,
      "lng": 139.7024,
      "category": ["school", "primary_school"],
      "phone": "+81 3-1234-5678",
      "website": "https://...",
      "source": "google_places",
      "source_confidence": 0.95,
      "retrieved_at": "2026-07-19T10:30:00+09:00"
    }
  ]
}
```

### 5.2 `POST /v1/export`
CSV / JSONL 非同期エクスポート。大量取得向け。GCS の署名付き URL を返す。

**Request**
```json
{
  "keyword": "書店",
  "area": { "type": "prefecture", "value": "神奈川県" },
  "format": "csv",
  "delivery": "signed_url"
}
```

**Response**
```json
{
  "job_id": "job_01HXYZ...",
  "status": "queued",
  "poll_url": "/v1/jobs/job_01HXYZ..."
}
```

### 5.3 `GET /v1/jobs/{job_id}`
```json
{
  "job_id": "...",
  "status": "succeeded",
  "signed_url": "https://storage.googleapis.com/.../bookstore_kanagawa_20260719.csv?...",
  "expires_at": "2026-07-19T11:30:00+09:00",
  "row_count": 512
}
```

### 5.4 `GET /v1/categories`
サポートされている業態キーワード辞書を返す。

```json
{
  "categories": [
    { "key": "cafe", "aliases": ["カフェ", "喫茶店", "コーヒーショップ"], "google_types": ["cafe", "coffee_shop"] },
    { "key": "bookstore", "aliases": ["書店", "本屋"], "google_types": ["book_store"] },
    { "key": "convenience_store", "aliases": ["コンビニ", "コンビニエンスストア"], "google_types": ["convenience_store"] }
  ]
}
```

### 5.5 認証
- 内部利用: Cloud Run + IAP（Google アカウント認証）
- 外部連携: API Key（`X-API-Key` ヘッダ） + Cloud Armor でレート制限

---

## 6. データスキーマ

### 6.1 統一 POI スキーマ（Pydantic）

```python
from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional

class POI(BaseModel):
    place_id: str                              # 一意 ID（Google なら place_id、OSM なら osm_id）
    name: str                                  # 店舗名
    address: str                               # フォーマット済み住所
    prefecture: Optional[str] = None           # 都道府県
    city: Optional[str] = None                 # 市区町村
    postal_code: Optional[str] = None
    lat: float = Field(..., ge=20.0, le=46.0)  # 日本の緯度レンジ
    lng: float = Field(..., ge=122.0, le=154.0)
    category: list[str] = []                   # 業態タグ（複数可）
    phone: Optional[str] = None
    website: Optional[str] = None
    source: str                                # "google_places" | "osm" | ...
    source_confidence: float = 1.0
    retrieved_at: datetime                     # 30日 TTL 判定用
```

### 6.2 BigQuery テーブル定義

```sql
CREATE TABLE `poi_catalog.pois` (
  place_id STRING NOT NULL,
  name STRING NOT NULL,
  address STRING,
  prefecture STRING,
  city STRING,
  postal_code STRING,
  location GEOGRAPHY,             -- ST_GEOGPOINT(lng, lat)
  lat FLOAT64,
  lng FLOAT64,
  category ARRAY<STRING>,
  phone STRING,
  website STRING,
  source STRING,
  source_confidence FLOAT64,
  retrieved_at TIMESTAMP NOT NULL,
  query_keyword STRING            -- どのキーワードで引いたか
)
PARTITION BY DATE(retrieved_at)
CLUSTER BY source, prefecture
OPTIONS (
  partition_expiration_days = 30  -- Google Places TOS 遵守
);
```

### 6.3 CSV フォーマット

```csv
place_id,name,address,prefecture,city,lat,lng,category,phone,website,source,retrieved_at
ChIJ...,カフェ 渋谷スクランブル店,東京都渋谷区渋谷1-2-3,東京都,渋谷区,35.6598,139.7024,school|primary_school,+81 3-1234-5678,https://...,google_places,2026-07-19T10:30:00+09:00
```

- カテゴリは `|` 区切り
- 文字コード: UTF-8 with BOM（Excel 直開き対応）
- 改行: `\r\n`

---

## 7. 実装ステップ

### Phase 1: MVP（1〜2週間）
- [ ] GCP プロジェクト作成、Places API 有効化、API キー発行 + Restriction 設定
- [ ] 業態辞書 (`categories.yaml`) を 10業態程度で用意（カフェ、書店、コンビニ、ドラッグストア、家電量販店、スーパー、カフェチェーン、ファストフード、書店、学習塾）
- [ ] FastAPI で `POST /v1/search` (JSON only) を実装
- [ ] Cloud Run にデプロイ
- [ ] シンプルな Streamlit UI（キーワード入力 → 結果ダウンロード）

### Phase 2: バッチ & 永続化（+1週間）
- [ ] Firestore キャッシュ層
- [ ] GCS へ JSONL 出力
- [ ] BigQuery 定期ロード（Cloud Scheduler → Cloud Run Job）
- [ ] `POST /v1/export` (非同期 CSV)

### Phase 3: 補完・品質向上（+1〜2週間）
- [ ] OSM Overpass 補完
- [ ] 住所正規化（`jageocoder` や `Yahoo! ジオコーダ API`）
- [ ] 重複排除（`place_id` + 座標近傍 + 名寄せ）
- [ ] 業態辞書の拡充（50業態程度）

### Phase 4: 分析連携
- [ ] Looker Studio ダッシュボード（都道府県別 POI 密度）
- [ ] BigQuery ML で商圏スコアリング
- [ ] 自社データ（購買ログ等）との突合分析

---

## 8. コスト試算

### 8.1 Google Places API (New) の主要単価
- Text Search (Essentials): $5 / 1000 req
- Place Details (Essentials): $5 / 1000 req
- Advanced フィールドはさらに加算

### 8.2 想定コスト
- 1キーワードあたり平均 5リクエスト（ページング）+ Details 60件 = 約 $0.325
- 週次バッチで 50業態 × 47都道府県 = 2,350 クエリ = **約 $764 / 週**
- キャッシュ活用で 50% 削減目安 → **約 $380 / 週 ≒ 月 $1,500〜1,600**

初期は都道府県フル走査ではなく **必要な業態 × 対象商圏だけ** に絞ることで、月 $200 以下に抑える構成が現実的。

### 8.3 GCP 側コスト
- Cloud Run: ほぼ無料枠内（低 QPS 想定）
- Firestore: 数十 GB までなら数ドル
- BigQuery: ストレージ 30日 TTL のためほぼ無料、クエリは on-demand で数ドル

---

## 9. 運用・拡張

### 9.1 監視
- Cloud Logging + Log-based Metrics で API エラー率、Places API 呼び出し数を可視化
- Places API の月次コスト予算アラート

### 9.2 データ品質
- **重複**: `place_id` は Google 側で一意なので基本大丈夫。マルチソース時のみ座標 + 名寄せで dedup。
- **住所ゆらぎ**: 郵便番号を軸に正規化。`都` `都道府県` `丁目` 表記の統一。
- **業態誤検出**: 検索語によっては意図しない `types` の施設が混じるため、辞書の `google_types` でホワイトリスト運用。

### 9.3 拡張候補
- 業態ごとの **時系列変化**（新規出店、閉店）を BigQuery で追える設計にする（`retrieved_at` パーティション + append-only）
- Slack コマンド化（`/poi カフェ 渋谷区` で即結果）
- 他ツールから呼び出せる CLI / Skill 化

---

## 10. リスクと制約

| リスク | 対策 |
|---|---|
| Google Places TOS の 30日キャッシュ制限 | BigQuery パーティション expiration で自動削除 |
| 従量課金の暴発 | API Key に Quota 設定 + Cloud Armor でレート制限 + Budget Alert |
| 業態辞書のメンテコスト | YAML で管理、Pull Request ベースで更新 |
| OSM データの日本国内偏り | Primary は Places、OSM は補完のみ |
| 個人経営店の情報鮮度 | `retrieved_at` を必ずレスポンスに含めて呼び出し側で判断 |

---

## 11. 未決事項 / 今後決めること

- [ ] 認証方式（IAP か API Key か、両方か）
- [ ] SLO（可用性・レイテンシ）
- [ ] 業態辞書の初期 50業態を誰が定義するか
- [ ] 自社データとの突合ロジックを本サービスに含めるか、下流の分析側に持たせるか
- [ ] 外部提供の可能性（社外パートナーに API を開くか）

---

## Appendix A. サンプルコード（`POST /v1/search` の最小実装）

```python
# main.py
from fastapi import FastAPI
from pydantic import BaseModel
import httpx
import os
from datetime import datetime, timezone

app = FastAPI()

PLACES_API_KEY = os.environ["PLACES_API_KEY"]
PLACES_URL = "https://places.googleapis.com/v1/places:searchText"

CATEGORY_DICT = {
    "カフェ":   {"query": "カフェ",   "types": ["cafe", "coffee_shop"]},
    "書店":     {"query": "書店",     "types": ["book_store"]},
    "コンビニ": {"query": "コンビニ", "types": ["convenience_store"]},
}

class SearchRequest(BaseModel):
    keyword: str
    area: dict | None = None
    max_results: int = 60

@app.post("/v1/search")
async def search(req: SearchRequest):
    cat = CATEGORY_DICT.get(req.keyword, {"query": req.keyword, "types": []})
    text_query = cat["query"]
    if req.area and req.area.get("type") == "prefecture":
        text_query += f" {req.area['value']}"

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": PLACES_API_KEY,
        "X-Goog-FieldMask": (
            "places.id,places.displayName,places.formattedAddress,"
            "places.location,places.types,places.nationalPhoneNumber,"
            "places.websiteUri"
        ),
    }
    body = {"textQuery": text_query, "languageCode": "ja", "regionCode": "JP"}

    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(PLACES_URL, headers=headers, json=body)
        r.raise_for_status()
        data = r.json()

    now = datetime.now(timezone.utc).isoformat()
    results = [
        {
            "place_id": p["id"],
            "name": p["displayName"]["text"],
            "address": p.get("formattedAddress"),
            "lat": p["location"]["latitude"],
            "lng": p["location"]["longitude"],
            "category": p.get("types", []),
            "phone": p.get("nationalPhoneNumber"),
            "website": p.get("websiteUri"),
            "source": "google_places",
            "retrieved_at": now,
        }
        for p in data.get("places", [])
    ]
    return {"query": req.model_dump(), "count": len(results), "results": results}
```

## Appendix B. 業態辞書 (`categories.yaml`) 初期案

実際に同梱している辞書は [`data/categories.yaml`](data/categories.yaml)（12業態）。
一般的な業態名のみを収録し、特定の企業名・ブランド名は含めない方針
（ブランド名で引きたい場合はフリーテキストのままパススルー検索できる）。

```yaml
categories:
  - key: convenience_store
    aliases: [コンビニ, コンビニエンスストア]
    google_query: "コンビニ"
    google_types: [convenience_store]

  - key: cafe
    aliases: [カフェ, 喫茶店, コーヒーショップ]
    google_query: "カフェ"
    google_types: [cafe, coffee_shop]

  - key: drugstore
    aliases: [ドラッグストア, 薬局, 薬店]
    google_query: "ドラッグストア"
    google_types: [drugstore, pharmacy]

  - key: bookstore
    aliases: [書店, 本屋]
    google_query: "書店"
    google_types: [book_store]

  - key: home_center
    aliases: [ホームセンター, ホムセン, DIY店]
    google_query: "ホームセンター"
    google_types: [home_goods_store, hardware_store]
```
