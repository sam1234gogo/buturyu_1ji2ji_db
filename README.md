# 物流ピッキング モニタリングシステム（PostgreSQLバージョン）

PostgreSQLをデータストアとして使用する物流ピッキング作業のリアルタイム監視システムです。
CSVバージョンと同一のブラウザUI・APIを保ちつつ、データをDBで管理します。

---

## 機能一覧

| 機能 | 説明 |
|---|---|
| リアルタイム進捗表示 | product_A/B/C_result の⚪︎付け状況を1秒ポーリングで表示 |
| 日付フィルター | DB内の複数日付を切り替えて表示 |
| BC連番自動入力 | 1行目の開始値を入力すると後続行に+1ずつ自動反映・DB保存 |
| BC連番共有 | `bc_master` テーブルを介して複数ユーザー間で値を共有 |
| アナウンス画面 | ロット残数が閾値を下回ったら「準備開始」「発車」の2段階でアナウンス |
| 複数日・複数列の並行更新 | 日付×productカラムごとに独立スレッドで同時処理（原子的UPDATE）|
| リセット | product列・BC連番を全行クリアして再検証可能 |

---

## ファイル構成

```
buturyu_db/
├── db_config.py             # DB接続設定（要編集）
├── generate_db.py           # テーブル作成 & 初期データ投入
├── server.py                # HTTPサーバー（ポート 8765）
├── update_product_result.py # ⚪︎書き込みプログラム（並行処理）
├── reset_db.py              # product列・BC連番をリセット
├── index.html               # DBモニター画面
└── announce.html            # アナウンス画面
```

---

## DBテーブル構成

### `buturyu_data`

| カラム | 型 | 説明 |
|---|---|---|
| no | INTEGER PK | 行番号 |
| hiduke | VARCHAR(8) | 日付（例: 20260607）|
| rot_no | INTEGER | ロット番号 |
| product_a_result | VARCHAR(10) | A列の⚪︎ |
| product_b_result | VARCHAR(10) | B列の⚪︎ |
| product_c_result | VARCHAR(10) | C列の⚪︎ |
| bc_a | VARCHAR(20) | BC連番A |
| bc_b | VARCHAR(20) | BC連番B |
| bc_c | VARCHAR(20) | BC連番C |

### `bc_master`

| カラム | 型 | 説明 |
|---|---|---|
| hiduke | VARCHAR(8) PK | 日付 |
| bc_a | VARCHAR(20) | BC連番A 開始値 |
| bc_b | VARCHAR(20) | BC連番B 開始値 |
| bc_c | VARCHAR(20) | BC連番C 開始値 |

---

## 必要環境

- Python 3.8 以上
- PostgreSQL 12 以上
- pgAdmin4（推奨）
- psycopg2

```bash
pip install psycopg2-binary
```

---

## セットアップ

### 1. pgAdmin4 でデータベースを作成

pgAdmin4 を開き、`Databases` を右クリック → `Create > Database`

| 項目 | 値 |
|---|---|
| Database name | `buturyu`（任意）|
| Owner | `postgres` |

### 2. `db_config.py` を編集

```python
DB_CONFIG = {
    "host":     "localhost",
    "port":     5432,
    "database": "buturyu",   # 作成したDB名
    "user":     "postgres",
    "password": "your_password",
}
```

### 3. テーブル作成 & データ投入

```bash
cd buturyu_db
python3 generate_db.py
```

`generate_db.py` の上部で日付・行数・ロットサイズ範囲を設定できます。

```python
DATES = [
    {"date": "20260607", "rows": 250},
    {"date": "20260608", "rows": 250},
    {"date": "20260609", "rows": 250},
]
ROT_CYCLE_MIN = 24   # ロット最小行数
ROT_CYCLE_MAX = 27   # ロット最大行数
```

### 4. サーバー起動

```bash
python3 server.py
```

起動時に以下の設定を対話入力します（Enter で前回値を継承）。

```
DB: buturyu@localhost:5432
利用可能な日付: 20260607, 20260608, 20260609

表示する日付 [20260607]:
BC連番A 開始値 [未設定]: 100
BC連番B 開始値 [未設定]: 200
BC連番C 開始値 [未設定]:
```

ブラウザで `http://localhost:8765` を開きます。

### 5. ⚪︎書き込み（別ターミナル）

```bash
python3 update_product_result.py
```

`update_product_result.py` の上部でカラムごとの更新間隔を設定できます。

```python
PRODUCT_SETTINGS = {
    "product_a_result": {"interval_sec":  5, "rows_per_tick": 1},
    "product_b_result": {"interval_sec":  8, "rows_per_tick": 1},
    "product_c_result": {"interval_sec": 10, "rows_per_tick": 1},
}
```

### 6. リセット

```bash
python3 reset_db.py
```

---

## 画面説明

### DBモニター（`http://localhost:8765`）

- 日付選択バーで表示日付を切り替え
- ヘッダーに product_A/B/C それぞれの完了数・進捗バーを表示
- BC連番入力欄に開始値を入力 → テーブルにプレビュー表示 → 「DBに保存」で確定
- 複数ユーザーが同じページを開いても BC値は3秒ポーリングで同期される

### アナウンス画面（`http://localhost:8765/announce`）

- 日付・監視カラム・2つの閾値を設定
- ロット別の「完了数 / 合計数」を一覧表示
- 残数が**準備開始閾値**以下になると黄色で「準備開始してください」を表示
- 残数が**発車閾値**以下になると赤点滅で「発車してください」を表示

---

## 運用フロー

```
1. python3 generate_db.py          # テーブル作成 & データ投入（初回 or 再作成時）
2. python3 server.py               # サーバー起動・ブラウザで確認
3. python3 update_product_result.py  # ⚪︎を自動書き込み開始
4. python3 reset_db.py             # 検証終了後にリセット → 2に戻る
```

---

## CSVバージョンとの違い

| 項目 | CSVバージョン | PostgreSQLバージョン |
|---|---|---|
| データストア | buturyu_data.csv | buturyu_data テーブル |
| BC連番マスター | bc_master.csv | bc_master テーブル |
| 追加依存 | なし | psycopg2 |
| 並行書き込み安全性 | threading.Lock | PostgreSQL 行ロック（RETURNING句）|
| 複数PC共有 | ファイル共有が必要 | DB接続情報を共有するだけ |

---

## ロットサイズについて

ロットの行数は `ROT_CYCLE_MIN` ～ `ROT_CYCLE_MAX` の範囲でサイクルします。

| ロット | 行数 |
|---|---|
| 1 | 24 |
| 2 | 25 |
| 3 | 26 |
| 4 | 27 |
| 5 | 24（繰り返し）|
| 最終ロット | 端数（合計行数による）|
