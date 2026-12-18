# dn42-geoip

從 dn42 registry 產生 GeoFeed 資料。除了 inetnum / inet6num 的 `country:`，也會抓取各網段 `geofeed:` 指向的 CSV，取得 region、city 和更細的子網段。

## 輸出

| 檔案 | 規範 | 欄位 |
|---|---|---|
| `geofeed.csv` | [RFC 8805](https://www.rfc-editor.org/rfc/rfc8805) | `ip_prefix, alpha2code, region, city, postal_code` |
| `geofeed_nt.csv` | [NextTrace](https://github.com/nxtrace/NTrace-core) DN42 模式 | `ip_prefix, alpha2code, region, city, asn, mnt_by` |

- v4 和 v6 寫在同一個檔案，依網段排序，換行用 CRLF。
- 開頭兩行註解記錄產生時間，以及 registry 的 commit 和同步時間。
- `postal_code` 一律留空（RFC 8805 已將它列為 deprecated）。
- `geofeed_nt.csv` 的每一行對應 `geofeed.csv` 的一行。開頭兩行註解跟 `geofeed.csv` 相同，但在後面補逗號湊滿 6 欄，因為 NextTrace 的解析器不會忽略註解。`asn` 是涵蓋該網段最具體的 route 物件的 origin，只寫數字（NextTrace 顯示時會自己加上 `AS`），有多個時用 `;` 分隔；沒有 route 涵蓋時留空。`mnt_by` 是涵蓋該網段最具體的 inetnum 的 `mnt-by`，多個時用 `;` 分隔。

## 流程

```mermaid
flowchart TD
    DB["<b>registry</b><br/>dn42-autopeer 同步的 PostgreSQL<br/>inetnum / inet6num"]
    URL["<b>geofeed URL</b><br/>geofeed: 或 remarks: Geofeed"]
    FETCH["<b>抓取</b><br/>.dn42 只信任 dn42 root CA<br/>每個 URL 只抓一次"]
    PARSE["<b>解析</b><br/>RFC 8805<br/>丟棄格式錯誤與重複的行"]
    FILTER["<b>過濾</b><br/>RFC 9632<br/>丟棄 inetnum 範圍外的行<br/>更具體的 inetnum 優先"]
    PREV["<b>上次的 feeds.json</b><br/>抓不到時沿用<br/>最多 7 天"]
    COUNTRY["<b>country:</b><br/>沒有 geofeed 或抓不到<br/>只有一個值才使用"]
    MERGE["<b>合併</b><br/>同網段以 country: 為準<br/>沒有位置的網段輸出空白行"]
    MANUAL["<b>overrides.csv</b><br/>手動修正<br/>整段取代"]
    OUT["<b>geofeed.csv</b>"]
    NT["<b>geofeed_nt.csv</b><br/>加上 route 的 origin<br/>和 inetnum 的 mnt-by"]

    DB --> URL --> FETCH --> PARSE --> FILTER --> MERGE
    PREV --> PARSE
    DB --> COUNTRY --> MERGE
    MERGE --> MANUAL
    MANUAL --> OUT
    MANUAL --> NT
```

## 規則

每個網段依序使用：

0. **手動修正**：`overrides.csv` 裡的行優先於下面所有來源，而且整段以它為準，範圍內原本更小的網段也一併移除。格式同 RFC 8805，可以寫空白行清掉位置。格式錯誤或網段重複時，回傳錯誤碼 1。
1. **geofeed**：`geofeed:` 屬性；沒有的話，取 `remarks:` 裡開頭是 `Geofeed` 那一行的第一個 URL。
2. **上次抓到的 geofeed**：這次抓不到時，沿用上次成功抓到的內容，最多 7 天。仍然會依目前的 inetnum 重新過濾。
3. **`country:`**：沒有 geofeed，或抓不到也沒有可用的舊資料時使用。只有一個值時才使用；有多個值的網段多半是 anycast，挑任何一個都不對。
4. **空白**：以上都沒有時，輸出只有網段的一行（例如 `172.20.51.96/27,,,,`），表示沒有位置資訊；NextTrace 格式仍然會有 ASN 和 mnt-by。以下情況不輸出：DN42-MNT 維護的分配區塊（例如 `172.20.0.0/14`、`0.0.0.0/0`），以及上層已經有位置資料的網段（查詢時會套用上層的位置）。

依 [RFC 9632](https://www.rfc-editor.org/rfc/rfc9632)：

- geofeed 裡不在引用它的 inetnum 範圍內的行一律丟棄，避免有人替別人的網段宣告位置。
- 落在另一個更具體、而且有自己 geofeed 的 inetnum 裡的行，以那個 inetnum 為準。

依 RFC 8805 解析：

- 少於 5 欄時，缺的當作空白；多於 5 欄時，只讀前 5 欄。`#` 到行尾是註解。
- 網段格式錯誤（包括帶主機位元）、國家不是兩個英文字母、region 不是 ISO 3166-2 格式的行，都會丟棄。
- 同一份 geofeed 裡重複出現的網段，所有重複的行都丟棄。

## 抓取

- `.dn42` 主機只信任 [dn42 root CA](https://dn42.eu/services/ca/Certificate-Authority)（`dn42_geoip/dn42-root-ca.crt`，SHA-256 `7C:16:2C:DA:…:62:D3:E7`，由測試檢查），其他主機用系統 CA。不跳過憑證驗證。
- 轉址最多 3 次，每次依新的主機重新選擇 CA。
- 連線逾時 10 秒，每個 URL 最多 30 秒，上限 1 MiB，必須是 UTF-8。
- 這次實際抓到的 geofeed 不到一半時，回傳錯誤碼 1，不輸出檔案。沿用的舊資料不算在內。
- `--feeds-out` 會把抓到的原始內容和抓取時間存成 JSON，下次用 `--previous-feeds` 讀回來。

## 執行

```sh
uv sync
uv run python -m dn42_geoip -o geofeed.csv --nt-output geofeed_nt.csv --overrides overrides.csv   # -v 逐行列出格式錯誤
```

資料庫連線用 `DATABASE_URL`（環境變數或 `.env`）；留空時使用 libpq 的 `PGHOST`、`PGUSER`、`PGPASSWORD` 等環境變數。只需要 `registry` schema 的唯讀權限，程式會檢查 `registry.meta.schema_version`。表結構見 [dn42-autopeer](https://github.com/redbean0721/dn42-autopeer) 的 `registry-sync/README.md`。

## CI

| job | 內容 | 觸發 |
|---|---|---|
| `test` | ruff、mypy、pytest | 每次 push |
| `generate` | 產生 `geofeed.csv`、`geofeed_nt.csv` 和 `feeds.json`，存成 artifact（保留 30 天）；兩個 CSV 和 `pages/index.html` 部署到 GitLab Pages | 每日 03:00（Asia/Taipei）排程，或在 `main` 上手動 Run pipeline |

`generate` 開始時會用 `CI_JOB_TOKEN` 下載上一次成功的 `feeds.json`（`ci/download_previous.py`），下載失敗就當作沒有舊資料。它需要能連到資料庫和 dn42 的 runner，以及 protected + masked 的 CI 變數 `PGPASSWORD`。

## 開發

```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy . && uv run pytest
```

測試不需要資料庫或網路。
