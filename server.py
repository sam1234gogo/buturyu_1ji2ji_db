"""
物流モニター サーバー (PostgreSQL版)
  python3 server.py
"""
import os
import json
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler

import psycopg2
from db_config import DB_CONFIG

BASE_DIR            = os.path.dirname(os.path.abspath(__file__))
HTML_FILE           = os.path.join(BASE_DIR, "index.html")
ANN_FILE            = os.path.join(BASE_DIR, "announce.html")
STARTUP_CONFIG_FILE = os.path.join(BASE_DIR, "startup_config.json")
PORT = 8765

# HTML 側が期待するフィールド名（順序固定）
FIELDNAMES = [
    "No", "日付", "rot_No",
    "product_A_result", "product_B_result", "product_C_result",
    "BC連番A", "BC連番B", "BC連番C",
]
BC_COLS = ["BC連番A", "BC連番B", "BC連番C"]
SELECT_COLS = "no, hiduke, rot_no, product_a_result, product_b_result, product_c_result, bc_a, bc_b, bc_c"


# ── DB ヘルパー ───────────────────────────────────────────────
def get_conn():
    return psycopg2.connect(**DB_CONFIG)


def row_to_dict(row) -> dict:
    no, hiduke, rot_no, pa, pb, pc, bca, bcb, bcc = row
    return {
        "No":               str(no),
        "日付":              hiduke     or "",
        "rot_No":           str(rot_no),
        "product_A_result": pa         or "",
        "product_B_result": pb         or "",
        "product_C_result": pc         or "",
        "BC連番A":           bca        or "",
        "BC連番B":           bcb        or "",
        "BC連番C":           bcc        or "",
    }


def read_data(date=None):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if date:
                cur.execute(f"SELECT {SELECT_COLS} FROM buturyu_data WHERE hiduke=%s ORDER BY no", (date,))
            else:
                cur.execute(f"SELECT {SELECT_COLS} FROM buturyu_data ORDER BY no")
            rows = [row_to_dict(r) for r in cur.fetchall()]
    finally:
        conn.close()
    return rows, FIELDNAMES


def get_dates() -> list:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT hiduke FROM buturyu_data ORDER BY hiduke")
            return [r[0] for r in cur.fetchall()]
    finally:
        conn.close()


def write_bc(bc_values: dict, date: str = None) -> bool:
    """BC連番を日付グループ内の 0-origin 連番で buturyu_data に書き込む"""
    db_col_map = {"BC連番A": "bc_a", "BC連番B": "bc_b", "BC連番C": "bc_c"}
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if date:
                cur.execute("SELECT no FROM buturyu_data WHERE hiduke=%s ORDER BY no", (date,))
            else:
                cur.execute("SELECT no FROM buturyu_data ORDER BY no")
            nos = [r[0] for r in cur.fetchall()]

            for api_col, db_col in db_col_map.items():
                start = bc_values.get(api_col)
                if start is None:
                    continue
                for seq, no in enumerate(nos):
                    cur.execute(f"UPDATE buturyu_data SET {db_col}=%s WHERE no=%s",
                                (str(start + seq), no))
        conn.commit()
    finally:
        conn.close()
    return True


# ── BC マスター (bc_master テーブル) ─────────────────────────
def load_bc_store() -> dict:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT hiduke, bc_a, bc_b, bc_c FROM bc_master ORDER BY hiduke")
            rows = cur.fetchall()
    finally:
        conn.close()
    return {r[0]: {"BC連番A": r[1] or "", "BC連番B": r[2] or "", "BC連番C": r[3] or ""}
            for r in rows}


def save_bc_store(store: dict):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            for date, vals in store.items():
                cur.execute("""
                    INSERT INTO bc_master (hiduke, bc_a, bc_b, bc_c)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (hiduke) DO UPDATE SET
                        bc_a = EXCLUDED.bc_a,
                        bc_b = EXCLUDED.bc_b,
                        bc_c = EXCLUDED.bc_c
                """, (date,
                      vals.get("BC連番A", ""),
                      vals.get("BC連番B", ""),
                      vals.get("BC連番C", "")))
        conn.commit()
    finally:
        conn.close()


def get_bc_for_date(date: str) -> dict:
    default = {col: "" for col in BC_COLS}
    if not date:
        return default
    return {**default, **load_bc_store().get(date, {})}


# ── 起動設定 (startup_config.json) ───────────────────────────
def load_startup_config() -> dict:
    if not os.path.exists(STARTUP_CONFIG_FILE):
        return {"default_date": "", "bc": {col: "" for col in BC_COLS}}
    with open(STARTUP_CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_startup_config(config: dict):
    with open(STARTUP_CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


# ── 起動時プロンプト ──────────────────────────────────────────
def prompt_int_or_empty(label: str, existing: str) -> str:
    hint = f"[{existing}]" if existing else "[未設定]"
    while True:
        val = input(f"  {label} {hint}: ").strip()
        if val == "":
            return existing
        try:
            return str(int(val))
        except ValueError:
            print("    ※ 整数を入力してください")


def run_startup_prompt():
    try:
        dates = get_dates()
    except Exception as e:
        print(f"\n❌ DB接続エラー: {e}")
        print("   db_config.py の接続情報を確認し、pgAdmin4 でDBを作成してから再実行してください。")
        raise SystemExit(1)

    prev    = load_startup_config()
    prev_bc = prev.get("bc", {})

    print()
    print("=" * 46)
    print("    物流モニター 起動設定 (PostgreSQL版)")
    print("=" * 46)
    print(f"  DB: {DB_CONFIG['database']}@{DB_CONFIG['host']}:{DB_CONFIG['port']}")
    if dates:
        print(f"  利用可能な日付: {', '.join(dates)}")
    else:
        print("  ※ buturyu_data が空です。generate_db.py を先に実行してください。")

    # 日付入力
    prev_date  = prev.get("default_date", dates[0] if dates else "")
    hint_date  = f"[{prev_date}]" if prev_date else ""
    date_input = input(f"\n  表示する日付 {hint_date}: ").strip()
    default_date = date_input if date_input else prev_date

    if dates and default_date not in dates:
        print(f"  ⚠ '{default_date}' はDBに存在しません")

    # BC入力
    existing_bc = get_bc_for_date(default_date)
    for col in BC_COLS:
        if not existing_bc[col] and prev_bc.get(col):
            existing_bc[col] = prev_bc[col]

    print(f"\n  BC連番 開始値（{default_date}）")
    bc = {col: prompt_int_or_empty(col, existing_bc.get(col, "")) for col in BC_COLS}

    # bc_master テーブルに保存
    store = load_bc_store()
    if default_date not in store:
        store[default_date] = {}
    store[default_date].update(bc)
    save_bc_store(store)

    # buturyu_data に BC連番を書き込み
    csv_bc = {col: int(v) for col, v in bc.items() if v}
    if csv_bc:
        write_bc(csv_bc, default_date)

    # startup_config.json に保存
    config = {"default_date": default_date, "bc": bc}
    save_startup_config(config)

    print()
    print("-" * 46)
    print(f"  日付    : {default_date}")
    for col in BC_COLS:
        print(f"  {col} : {bc[col] if bc[col] else '(未設定)'}")
    print("-" * 46)
    print()
    return config


# ── HTTP ハンドラ ─────────────────────────────────────────────
class Handler(BaseHTTPRequestHandler):

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path   = parsed.path
        query  = urllib.parse.parse_qs(parsed.query)

        if path == "/":
            self._serve_file(HTML_FILE, "text/html; charset=utf-8")

        elif path == "/announce":
            self._serve_file(ANN_FILE, "text/html; charset=utf-8")

        elif path == "/api/config":
            self._json(load_startup_config())

        elif path == "/api/dates":
            self._json({"dates": get_dates()})

        elif path == "/api/bc":
            date = query.get("date", [None])[0]
            self._json(get_bc_for_date(date))

        elif path == "/api/csv":
            date = query.get("date", [None])[0]
            rows, fieldnames = read_data(date)
            done = sum(1 for r in rows if r.get("product_A_result") == "⚪︎")
            self._json({"fieldnames": fieldnames, "rows": rows, "total": len(rows), "done": done})

        else:
            self._respond(404, "text/plain", b"Not Found")

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path

        if path == "/api/bc":
            length = int(self.headers.get("Content-Length", 0))
            body   = self.rfile.read(length)
            try:
                data = json.loads(body.decode("utf-8"))
                date = data.get("date") or None

                # 1) bc_master テーブルに保存
                store = load_bc_store()
                if date:
                    if date not in store:
                        store[date] = {}
                    for col in BC_COLS:
                        if col in data:
                            v = data[col]
                            store[date][col] = str(v) if v not in (None, "") else ""
                    save_bc_store(store)
                    saved = {col: store[date].get(col, "") for col in BC_COLS}
                    print(f"[bc_master] {date} → {saved}")

                # 2) buturyu_data に BC連番を書き込み
                bc_values = {col: int(data[col]) for col in BC_COLS
                             if data.get(col) not in (None, "")}
                ok = write_bc(bc_values, date)
                self._json({"ok": ok})

            except Exception as e:
                self._respond(400, "text/plain", str(e).encode("utf-8"))
        else:
            self._respond(404, "text/plain", b"Not Found")

    def _json(self, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._respond(200, "application/json; charset=utf-8", body)

    def _serve_file(self, filepath, content_type):
        if not os.path.exists(filepath):
            self._respond(404, "text/plain", b"File not found")
            return
        with open(filepath, "rb") as f:
            data = f.read()
        self._respond(200, content_type, data)

    def _respond(self, status, content_type, body: bytes):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


# ── エントリーポイント ────────────────────────────────────────
if __name__ == "__main__":
    run_startup_prompt()
    server = HTTPServer(("localhost", PORT), Handler)
    print(f"サーバー起動: http://localhost:{PORT}")
    print("Ctrl+C で停止\n")
    server.serve_forever()
