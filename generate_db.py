"""
テーブル作成 & 初期データ投入
  python3 generate_db.py
"""
import psycopg2
from db_config import DB_CONFIG

# ── ロットサイズ範囲（24〜27 の間でサイクル）──────────────────
ROT_CYCLE_MIN = 24   # ロット最小行数
ROT_CYCLE_MAX = 27   # ロット最大行数
# 例: ロット1=24行, ロット2=25行, ロット3=26行, ロット4=27行, ロット5=24行 …

# ── 生成する日付と行数 ────────────────────────────────────────
DATES = [
    {"date": "20260607", "rows": 250},
    {"date": "20260608", "rows": 250},
    {"date": "20260609", "rows": 250},
]


DB_CONFIG = {
      "host":     "localhost",
      "port":     5432,
      "database": "buturyu",   # ← 作成したDB名
      "user":     "postgres",
      "password": "postgres",  # ← 実際のパスワード
  }


# ── DDL ──────────────────────────────────────────────────────
DDL_BUTURYU = """
CREATE TABLE IF NOT EXISTS buturyu_data (
    no               INTEGER     PRIMARY KEY,
    hiduke           VARCHAR(8)  NOT NULL,
    rot_no           INTEGER     NOT NULL,
    product_a_result VARCHAR(10) NOT NULL DEFAULT '',
    product_b_result VARCHAR(10) NOT NULL DEFAULT '',
    product_c_result VARCHAR(10) NOT NULL DEFAULT '',
    bc_a             VARCHAR(20) NOT NULL DEFAULT '',
    bc_b             VARCHAR(20) NOT NULL DEFAULT '',
    bc_c             VARCHAR(20) NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_buturyu_hiduke ON buturyu_data (hiduke);
"""

DDL_BC_MASTER = """
CREATE TABLE IF NOT EXISTS bc_master (
    hiduke  VARCHAR(8)  PRIMARY KEY,
    bc_a    VARCHAR(20) NOT NULL DEFAULT '',
    bc_b    VARCHAR(20) NOT NULL DEFAULT '',
    bc_c    VARCHAR(20) NOT NULL DEFAULT ''
);
"""


def main():
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn.cursor() as cur:
            # テーブル作成
            cur.execute(DDL_BUTURYU)
            cur.execute(DDL_BC_MASTER)
            conn.commit()
            print("テーブル作成 / 確認 OK")

            # 既存データ確認
            cur.execute("SELECT COUNT(*) FROM buturyu_data")
            count = cur.fetchone()[0]
            if count > 0:
                ans = input(f"buturyu_data に {count} 行あります。全削除して再作成しますか？ [y/N]: ").strip().lower()
                if ans != "y":
                    print("中断しました。")
                    return

            # データ投入
            cur.execute("TRUNCATE TABLE buturyu_data")
            rows = []
            no = 1
            cycle_len = ROT_CYCLE_MAX - ROT_CYCLE_MIN + 1   # = 4 (24,25,26,27)

            for entry in DATES:
                date      = entry["date"]
                row_count = entry["rows"]
                rot_no       = 1
                rows_in_lot  = 0
                lot_size     = ROT_CYCLE_MIN   # ロット1は最小値から開始

                for _ in range(row_count):
                    rows.append((no, date, rot_no))
                    no += 1
                    rows_in_lot += 1
                    if rows_in_lot >= lot_size:
                        rot_no += 1
                        rows_in_lot = 0
                        lot_size = ROT_CYCLE_MIN + ((rot_no - 1) % cycle_len)

            cur.executemany(
                "INSERT INTO buturyu_data (no, hiduke, rot_no) VALUES (%s, %s, %s)",
                rows
            )

            # bc_master に日付を登録（既存値は保持）
            for entry in DATES:
                cur.execute("""
                    INSERT INTO bc_master (hiduke) VALUES (%s)
                    ON CONFLICT (hiduke) DO NOTHING
                """, (entry["date"],))

            conn.commit()

        summary = ", ".join(f"{e['date']}({e['rows']}行)" for e in DATES)
        print(f"投入完了 — 合計 {len(rows)} 行 [{summary}]")
        print(f"bc_master に {len(DATES)} 件の日付を登録しました")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
