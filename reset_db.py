"""
リセットプログラム (PostgreSQL版)
  python3 reset_db.py
  product_*_result と bc_[abc] を全行空文字に戻す
"""
import psycopg2
from db_config import DB_CONFIG


def main():
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM buturyu_data")
            total = cur.fetchone()[0]
            print(f"対象: buturyu_data {total} 行")

            ans = input("product_*_result と BC連番 を全てリセットしますか？ [y/N]: ").strip().lower()
            if ans != "y":
                print("中断しました。")
                return

            cur.execute("""
                UPDATE buturyu_data SET
                    product_a_result = '',
                    product_b_result = '',
                    product_c_result = '',
                    bc_a = '',
                    bc_b = '',
                    bc_c = ''
            """)
            conn.commit()
            print(f"リセット完了: {cur.rowcount} 行を初期化しました。")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
