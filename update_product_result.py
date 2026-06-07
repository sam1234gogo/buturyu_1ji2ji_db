"""
⚪︎ 書き込みプログラム (PostgreSQL版)
  python3 update_product_result.py
  各 (日付 × product列) を独立スレッドで並行処理する
"""
import time
import threading
import psycopg2
from db_config import DB_CONFIG

MARK = "⚪︎"

# ── 各 product カラムの設定 ────────────────────────────────────
#   interval_sec : 何秒おきに⚪︎をつけるか
#   rows_per_tick: 1回で何行につけるか
PRODUCT_SETTINGS = {
    "product_a_result": {"interval_sec":  5, "rows_per_tick": 1},
    "product_b_result": {"interval_sec":  8, "rows_per_tick": 1},
    "product_c_result": {"interval_sec": 10, "rows_per_tick": 1},
}


def get_conn():
    return psycopg2.connect(**DB_CONFIG)


def get_dates() -> list:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT hiduke FROM buturyu_data ORDER BY hiduke")
            return [r[0] for r in cur.fetchall()]
    finally:
        conn.close()


def worker(date: str, db_col: str, interval_sec: int, rows_per_tick: int):
    """
    指定日付・カラムの未処理行を rows_per_tick 行ずつ更新する。
    PostgreSQL の RETURNING で実際に更新された行を取得。
    """
    display_col = db_col.replace("_result", "").replace("product_", "product_") \
                        .replace("_a", "_A").replace("_b", "_B").replace("_c", "_C") + "_result"
    print(f"  [{date}][{display_col}] 開始 ({interval_sec}秒/{rows_per_tick}行)")

    while True:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                # 未処理行を rows_per_tick 行だけ原子的に更新
                cur.execute(f"""
                    UPDATE buturyu_data
                    SET    {db_col} = %s
                    WHERE  no IN (
                        SELECT no
                        FROM   buturyu_data
                        WHERE  hiduke = %s
                          AND  {db_col} = ''
                        ORDER  BY no
                        LIMIT  %s
                    )
                    RETURNING no
                """, (MARK, date, rows_per_tick))
                updated = cur.fetchall()

                if not updated:
                    # 残り件数を確認
                    cur.execute(
                        f"SELECT COUNT(*) FROM buturyu_data WHERE hiduke=%s",
                        (date,)
                    )
                    total = cur.fetchone()[0]
                    print(f"  [{date}][{display_col}] 全{total}行 完了")
                    conn.commit()
                    return

                conn.commit()

                # ログ
                cur.execute(
                    f"SELECT COUNT(*) FROM buturyu_data WHERE hiduke=%s AND {db_col}=%s",
                    (date, MARK)
                )
                done = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM buturyu_data WHERE hiduke=%s", (date,))
                total = cur.fetchone()[0]
                nos = [r[0] for r in updated]
                print(f"  [{date}][{display_col}] No {min(nos)}〜{max(nos)} → {MARK}  ({done}/{total})")

        finally:
            conn.close()

        time.sleep(interval_sec)


def main():
    try:
        dates = get_dates()
    except Exception as e:
        print(f"❌ DB接続エラー: {e}")
        return

    if not dates:
        print("エラー: buturyu_data が空です。generate_db.py を先に実行してください。")
        return

    print(f"\n対象日付 ({len(dates)}件): {', '.join(dates)}")
    print(f"対象カラム: {', '.join(PRODUCT_SETTINGS.keys())}")
    print(f"スレッド数: {len(dates) * len(PRODUCT_SETTINGS)}\n")

    threads = []
    for date in dates:
        for db_col, cfg in PRODUCT_SETTINGS.items():
            t = threading.Thread(
                target=worker,
                args=(date, db_col, cfg["interval_sec"], cfg["rows_per_tick"]),
                daemon=True,
            )
            threads.append(t)
            t.start()

    try:
        while any(t.is_alive() for t in threads):
            time.sleep(0.3)
    except KeyboardInterrupt:
        print("\n停止しました")
        return

    print("\n全日付・全カラムの処理が完了しました。")


if __name__ == "__main__":
    main()
