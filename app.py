from flask import Flask, render_template, request, redirect, url_for, jsonify, session
import os
import sqlite3
from datetime import datetime
app = Flask(__name__)
app.secret_key = 'your_secret_key_for_date_planner_2024'
# ─── Database Setup (SQLite — works out of the box, no config needed) ──────────
DB_PATH = os.path.join(os.path.dirname(__file__), 'date_planner.db')
# ── If you have MySQL, set USE_MYSQL = True and fill in your credentials ────────
USE_MYSQL = True
MYSQL_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': 'root',   # ← change this
    'database': 'date_planner'
}
# ─── DB Helpers ────────────────────────────────────────────────────────────────
def get_sqlite_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn
def get_mysql_conn():
    try:
        import mysql.connector
        conn = mysql.connector.connect(**MYSQL_CONFIG)
        return conn
    except Exception as e:
        print(f"MySQL error: {e}")
        return None
def get_db():
    """Return (conn, 'mysql'|'sqlite')"""
    if USE_MYSQL:
        c = get_mysql_conn()
        if c:
            return c, 'mysql'
    return get_sqlite_conn(), 'sqlite'
def init_db():
    """Create tables if they don't exist."""
    if USE_MYSQL:
        try:
            import mysql.connector
            # Create DB first
            base = mysql.connector.connect(
                host=MYSQL_CONFIG['host'],
                user=MYSQL_CONFIG['user'],
                password=MYSQL_CONFIG['password']
            )
            cur = base.cursor()
            cur.execute(f"CREATE DATABASE IF NOT EXISTS {MYSQL_CONFIG['database']}")
            cur.close(); base.close()
            conn, _ = get_db()
            cur = conn.cursor()
            cur.execute('''
                CREATE TABLE IF NOT EXISTS date_plans (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    date_day VARCHAR(30) NOT NULL,
                    time_slot VARCHAR(100) NOT NULL,
                    venue_type VARCHAR(100) NOT NULL,
                    custom_venue VARCHAR(255),
                    cute_note TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.commit(); cur.close(); conn.close()
            print("[OK] MySQL database initialised!")
        except Exception as e:
            print(f"[WARN] MySQL init failed ({e}) - falling back to SQLite.")
    
    # Always initialise SQLite as fallback
    conn = get_sqlite_conn()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS date_plans (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            date_day  TEXT NOT NULL,
            time_slot TEXT NOT NULL,
            venue_type TEXT NOT NULL,
            custom_venue TEXT,
            cute_note TEXT,
            created_at TEXT DEFAULT (datetime('now','localtime'))
        )
    ''')
    conn.commit()
    conn.close()
    print("[OK] SQLite database ready!")
def db_fetchone(query, params=()):
    conn, kind = get_db()
    if kind == 'mysql':
        cur = conn.cursor(dictionary=True)
        cur.execute(query.replace('?', '%s'), params)
        row = cur.fetchone()
        cur.close(); conn.close()
        return dict(row) if row else None
    else:
        cur = conn.execute(query, params)
        row = cur.fetchone()
        conn.close()
        return dict(row) if row else None
def db_execute(query, params=()):
    conn, kind = get_db()
    if kind == 'mysql':
        cur = conn.cursor()
        cur.execute(query.replace('?', '%s'), params)
        conn.commit()
        last_id = cur.lastrowid
        cur.close(); conn.close()
        return last_id
    else:
        cur = conn.execute(query, params)
        conn.commit()
        last_id = cur.lastrowid
        conn.close()
        return last_id
def db_fetchall(query, params=()):
    conn, kind = get_db()
    if kind == 'mysql':
        cur = conn.cursor(dictionary=True)
        cur.execute(query.replace('?', '%s'), params)
        rows = cur.fetchall()
        cur.close(); conn.close()
        return [dict(r) for r in rows]
    else:
        cur = conn.execute(query, params)
        rows = cur.fetchall()
        conn.close()
        return [dict(r) for r in rows]
# ─── Routes ───────────────────────────────────────────────────────────────────
@app.route('/')
def index():
    session.clear()
    return render_template('index.html')
@app.route('/accepted')
def accepted():
    return render_template('accepted.html')
@app.route('/pick-date')
def pick_date():
    return render_template('pick_date.html')
@app.route('/pick-time')
def pick_time():
    if 'date' not in session:
        return redirect(url_for('pick_date'))
    return render_template('pick_time.html')
@app.route('/pick-venue')
def pick_venue():
    if 'date' not in session or 'time' not in session:
        return redirect(url_for('pick_date'))
    return render_template('pick_venue.html')
@app.route('/summary')
def summary():
    if 'date' not in session or 'time' not in session or 'venue' not in session:
        return redirect(url_for('pick_date'))
    
    # If we already saved this plan in this session, fetch it; otherwise pass nothing (JS will save it)
    plan_id = session.get('current_plan_id')
    plan = None
    if plan_id:
        plan = db_fetchone('SELECT * FROM date_plans WHERE id = ?', (plan_id,))
    
    cute_note = plan.get('cute_note', '') if plan else ''
    return render_template('summary.html',
                           date=session.get('date'),
                           time=session.get('time'),
                           venue=session.get('venue'),
                           custom_venue=session.get('custom_venue', ''),
                           cute_note=cute_note,
                           plan=plan)
@app.route('/admin')
def admin():
    return render_template('admin.html')
 
@app.route('/api/all-plans', methods=['GET'])
def all_plans():
    plans = db_fetchall('SELECT * FROM date_plans ORDER BY id DESC')
    return jsonify(plans)


# API Endpoints ─────────────────────────────────────────────────────────────
@app.route('/api/save-date', methods=['POST'])
def save_date():
    data = request.get_json()
    session['date'] = data.get('date')
    return jsonify({'status': 'ok'})
@app.route('/api/save-time', methods=['POST'])
def save_time():
    data = request.get_json()
    session['time'] = data.get('time')
    return jsonify({'status': 'ok'})
@app.route('/api/save-venue', methods=['POST'])
def save_venue():
    data = request.get_json()
    session['venue'] = data.get('venue')
    session['custom_venue'] = data.get('custom_venue', '')
    return jsonify({'status': 'ok'})
@app.route('/api/save-plan', methods=['POST'])
def save_plan():
    # If we already saved this plan in this session, don't duplicate it
    if 'current_plan_id' in session:
        return jsonify({'status': 'ok', 'plan_id': session['current_plan_id']})

    data      = request.get_json()
    date_str  = session.get('date', '')
    time_str  = session.get('time', '')
    venue     = session.get('venue', '')
    custom    = session.get('custom_venue', '')
    cute_note = data.get('cute_note', '')

    plan_id = db_execute(
        'INSERT INTO date_plans (date_day, time_slot, venue_type, custom_venue, cute_note) VALUES (?, ?, ?, ?, ?)',
        (date_str, time_str, venue, custom, cute_note)
    )
    # Remember this plan ID for the rest of this session so we don't duplicate
    session['current_plan_id'] = plan_id
    return jsonify({'status': 'ok', 'plan_id': plan_id})
@app.route('/api/update-note', methods=['POST'])
def update_note():
    data      = request.get_json()
    plan_id   = data.get('plan_id')
    cute_note = data.get('cute_note', '')
    if plan_id:
        db_execute('UPDATE date_plans SET cute_note = ? WHERE id = ?', (cute_note, plan_id))
    else:
        # update most recent
        latest = db_fetchone('SELECT id FROM date_plans ORDER BY id DESC LIMIT 1')
        if latest:
            db_execute('UPDATE date_plans SET cute_note = ? WHERE id = ?', (cute_note, latest['id']))
    return jsonify({'status': 'ok'})
@app.route('/api/get-latest-plan', methods=['GET'])
def get_latest_plan():
    plan = db_fetchone('SELECT * FROM date_plans ORDER BY id DESC LIMIT 1')
    return jsonify(plan or {})

if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5050)