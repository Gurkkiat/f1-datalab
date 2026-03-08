from flask import Flask, render_template, request
import psycopg2
from collections import Counter

app = Flask(__name__)

DB_CONFIG = {
    "host": "db",          # ชื่อ service ของ Postgres ใน docker-compose
    "port": 5432,
    "database": "labdb",
    "user": "postgres",
    "password": "password123"
}


def get_connection():
    return psycopg2.connect(**DB_CONFIG)

@app.route("/")
def dashboard():
    conn = get_connection()
    cur = conn.cursor()

    # --- [STEP 1] ดึงรายชื่อปีจาก races (ใช้ races เพราะคุณไม่มีตาราง seasons) ---
    cur.execute("SELECT DISTINCT year FROM races ORDER BY year DESC")
    all_years = [r[0] for r in cur.fetchall()]
    
    # --- [STEP 2] รับค่าปีจาก Dropdown ---
    selected_year = request.args.get('year')
    
    if selected_year:
        latest_year = int(selected_year) # ใช้ปีที่ User เลือก
    else:
        # ถ้าไม่เลือก ให้ใช้ปีล่าสุดที่มี
        cur.execute("SELECT MAX(year) FROM races")
        latest_year = cur.fetchone()[0]
    
    # -------------------------------------------------------------
    # [ลบโค้ดส่วนนี้ออก] เพราะมันไปทับค่า latest_year ที่รับมาจาก Dropdown
    # cur.execute("SELECT MAX(year) FROM seasons")
    # latest_year = cur.fetchone()[0]
    # -------------------------------------------------------------

    # --- [2. HERO STATS] ---
    
    # 2.1 Driver Standings (กรองตามปี latest_year)
    cur.execute("""
        SELECT d.forename || ' ' || d.surname, SUM(res.points) as total_points, c.name, d.driverId
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN drivers d ON res.driverId = d.driverId
        JOIN constructors c ON res.constructorId = c.constructorId
        WHERE r.year = %s
        GROUP BY d.driverId, d.forename, d.surname, c.name
        ORDER BY total_points DESC
        LIMIT 5
    """, (latest_year,))
    top_drivers_raw = cur.fetchall()
    top_drivers = [{"name": r[0], "points": int(r[1]), "team": r[2], "driverId": r[3]} for r in top_drivers_raw]

    # 2.2 Constructor Standings
    cur.execute("""
        SELECT c.name, SUM(res.points) as total_points
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN constructors c ON res.constructorId = c.constructorId
        WHERE r.year = %s
        GROUP BY c.constructorId, c.name
        ORDER BY total_points DESC
        LIMIT 3
    """, (latest_year,))
    top_teams = [{"name": r[0], "points": int(r[1])} for r in cur.fetchall()]

    # 2.3 Latest Race Winner
    cur.execute("""
        SELECT r.name, d.code, r.round
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN drivers d ON res.driverId = d.driverId
        WHERE r.year = %s AND res.positionOrder = 1
        ORDER BY r.date DESC LIMIT 1
    """, (latest_year,))
    latest_race = cur.fetchone()
    last_winner = {"gp": latest_race[0], "code": latest_race[1], "round": latest_race[2]} if latest_race else {"gp": "-", "code": "-", "round": 0}

    # --- [PERFORMANCE METRICS] ---
    
    # 1. Win Conversion Rate
    cur.execute("""
        SELECT d.forename || ' ' || d.surname as name,
               COUNT(*) FILTER (WHERE res.grid = 1) as total_poles,
               COUNT(*) FILTER (WHERE res.grid = 1 AND res.positionOrder = 1) as converted_wins
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN drivers d ON res.driverId = d.driverId
        WHERE r.year = %s
        GROUP BY d.driverId, name
        HAVING COUNT(*) FILTER (WHERE res.grid = 1) > 0
        ORDER BY converted_wins DESC, total_poles DESC
        LIMIT 3
    """, (latest_year,))
    conversion_data = []
    for r in cur.fetchall():
        poles = r[1]
        wins = r[2]
        rate = (wins / poles * 100) if poles > 0 else 0
        conversion_data.append({"name": r[0], "poles": poles, "wins": wins, "rate": round(rate, 1)})

    # 2. Fastest Laps Count (กรองตามปี latest_year)
    cur.execute("""
        SELECT 
            d.forename || ' ' || d.surname as name, 
            COUNT(*) as count
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN drivers d ON res.driverId = d.driverId
        WHERE r.year = %s AND res.rank = 1
        GROUP BY d.driverId, d.forename, d.surname
        ORDER BY count DESC
        LIMIT 13
    """, (latest_year,))
    fastest_laps = [{"name": r[0], "count": r[1]} for r in cur.fetchall()]

    # 3. Podium Finishes
    cur.execute("""
        SELECT d.forename || ' ' || d.surname as name, COUNT(*) as count
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN drivers d ON res.driverId = d.driverId
        WHERE r.year = %s AND res.positionOrder <= 3
        GROUP BY d.driverId, name
        ORDER BY count DESC
        LIMIT 3
    """, (latest_year,))
    podiums = [{"name": r[0], "count": r[1]} for r in cur.fetchall()]

    perf_metrics = {
        "conversion": conversion_data,
        "fastest_laps": fastest_laps,
        "podiums": podiums
    }

    # --- [TECHNICAL INSIGHTS] ---

    # 3.1 Best Pit Stop
    cur.execute("""
        SELECT c.name, ROUND(AVG(ps.milliseconds)/1000.0, 2) as avg_time
        FROM pit_stops ps
        JOIN races r ON ps.raceId = r.raceId
        JOIN results res ON ps.raceId = res.raceId AND ps.driverId = res.driverId
        JOIN constructors c ON res.constructorId = c.constructorId
        WHERE r.year = %s AND ps.milliseconds < 50000
        GROUP BY c.name
        ORDER BY avg_time ASC LIMIT 1
    """, (latest_year,))
    best_pit = cur.fetchone()
    best_pit_team = {"name": best_pit[0], "time": best_pit[1]} if best_pit else {"name": "-", "time": "-"}

    # 3.2 Overtake King
    cur.execute("""
        SELECT d.forename || ' ' || d.surname, SUM(res.grid - res.positionOrder) as positions_gained
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN drivers d ON res.driverId = d.driverId
        WHERE r.year = %s AND res.grid > 0 AND res.positionOrder > 0 AND res.statusId = 1
        GROUP BY d.driverId, d.forename, d.surname
        ORDER BY positions_gained DESC LIMIT 1
    """, (latest_year,))
    overtaker = cur.fetchone()
    overtake_king = {"name": overtaker[0], "count": overtaker[1]} if overtaker else {"name": "-", "count": 0}

    # 3.3 Reliability
    cur.execute("""
        SELECT c.name, COUNT(*) as dnf_count
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN constructors c ON res.constructorId = c.constructorId
        JOIN status s ON res.statusId = s.statusId
        WHERE r.year = %s AND s.statusId NOT IN (1, 11, 12, 13, 14)
        GROUP BY c.name
        ORDER BY dnf_count ASC LIMIT 1
    """, (latest_year,))
    reliable = cur.fetchone()
    reliable_team = {"name": reliable[0], "dnfs": reliable[1]} if reliable else {"name": "-", "dnfs": 0}

    # --- [OTHER DATA] ---

    # 4. Qualifying Demon
    cur.execute("""
        SELECT d.forename || ' ' || d.surname as name, 
               ROUND(AVG(res.grid), 1) as avg_grid
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN drivers d ON res.driverId = d.driverId
        WHERE r.year = %s AND res.grid > 0
        GROUP BY d.driverId, name
        ORDER BY avg_grid ASC
        LIMIT 3
    """, (latest_year,))
    quali_demons = [{"name": r[0], "avg": r[1]} for r in cur.fetchall()]

    # 5. Q3 Snipers
    cur.execute("""
        SELECT d.forename || ' ' || d.surname as name, 
               COUNT(*) as q3_count
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN drivers d ON res.driverId = d.driverId
        WHERE r.year = %s AND res.grid BETWEEN 1 AND 10
        GROUP BY d.driverId, name
        ORDER BY q3_count DESC
        LIMIT 3
    """, (latest_year,))
    q3_snipers = [{"name": r[0], "count": r[1]} for r in cur.fetchall()]

    # 6. Mechanical Failures
    cur.execute("""
        SELECT c.name, COUNT(*) as mech_fail
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN constructors c ON res.constructorId = c.constructorId
        WHERE r.year = %s AND res.statusId IN (5, 6, 7, 8, 9, 10, 21, 22, 23, 24) 
        GROUP BY c.name
        ORDER BY mech_fail DESC
        LIMIT 3
    """, (latest_year,))
    bad_luck = [{"name": r[0], "count": r[1]} for r in cur.fetchall()]

    tech_extras = {
        "quali_demons": quali_demons,
        "q3_snipers": q3_snipers,
        "bad_luck": bad_luck
    }
    
    # --- [FIXED RECENT RACES] แก้ไขให้กรองตามปี ---
    cur.execute("""
        SELECT r.year, r.name, d.code, c.name
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN drivers d ON res.driverId = d.driverId
        JOIN constructors c ON res.constructorId = c.constructorId
        WHERE res.positionOrder = 1 AND r.year = %s  -- เพิ่มเงื่อนไขปีตรงนี้
        ORDER BY r.date DESC LIMIT 5
    """, (latest_year,))
    recent_races = [{"year": r[0], "gp": r[1], "winner": r[2], "team": r[3]} for r in cur.fetchall()]

    # Drivers List (Full) - อันนี้ปล่อยไว้ ไม่ต้องกรองปีก็ได้ เพราะเอาไว้ดูรายชื่อรวม
    cur.execute("""
        SELECT DISTINCT ON (d.driverId) d.number, d.forename || ' ' || d.surname, c.name
        FROM drivers d
        LEFT JOIN results r ON d.driverId = r.driverId
        LEFT JOIN constructors c ON r.constructorId = c.constructorId
        ORDER BY d.driverId, r.raceId DESC
    """)
    drivers_list = [{"number": r[0], "name": r[1], "team": r[2] or "-"} for r in cur.fetchall()]

    # Mock H2H
    h2h_data = [
        {"name": "Max Verstappen", "main_points": 400, "sprint_points": 45},
        {"name": "Lando Norris", "main_points": 350, "sprint_points": 30}
    ]

    # Reliable Drivers (DNF Ranking) - คง Logic เดิมที่ > 50 races
    cur.execute("""
        SELECT 
            d.forename || ' ' || d.surname AS name,
            COUNT(*) AS total_races,
            SUM(CASE WHEN s.statusId NOT IN (1, 11, 12, 13, 14, 15, 16, 17, 18, 19) THEN 1 ELSE 0 END) AS dnf_count,
            ROUND(
                (SUM(CASE WHEN s.statusId NOT IN (1, 11, 12, 13, 14, 15, 16, 17, 18, 19) THEN 1 ELSE 0 END)::numeric / COUNT(*)) * 100
            , 2) AS dnf_rate
        FROM results r
        JOIN drivers d ON r.driverId = d.driverId
        JOIN status s ON r.statusId = s.statusId
        GROUP BY d.driverId, name
        HAVING COUNT(*) > 50 
        ORDER BY dnf_rate ASC
        LIMIT 50
    """)
    reliable_drivers = []
    for r in cur.fetchall():
        reliable_drivers.append({
            "name": r[0],
            "total": r[1],
            "dnf": r[2],
            "rate": float(r[3])
        })
    
    # Sprint Trend
    cur.execute("SELECT r.year, count(*) FROM races r WHERE r.sprint_date IS NOT NULL GROUP BY r.year ORDER BY r.year")
    sprint_trend = [{"year": r[0], "sprint_count": r[1]} for r in cur.fetchall()]

    # --- [HISTORY TAB DATA] ---

    # 1. Championship Progression
    cur.execute("""
        SELECT d.code, r.round, r.name,
               SUM(res.points) OVER (PARTITION BY d.driverId ORDER BY r.date) as cum_points
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN drivers d ON res.driverId = d.driverId
        WHERE r.year = %s AND d.driverId IN (
            SELECT driverId FROM results r2 JOIN races ra ON r2.raceId = ra.raceId 
            WHERE ra.year = %s GROUP BY driverId ORDER BY SUM(points) DESC LIMIT 5
        )
        ORDER BY d.driverId, r.round
    """, (latest_year, latest_year))
    
    progression_data = {}
    rounds_label = []
    
    for row in cur.fetchall():
        code, round_num, gp_name, points = row
        if code not in progression_data: progression_data[code] = []
        progression_data[code].append(points)
        if len(rounds_label) < round_num:
            rounds_label.append(gp_name)

    # 2. Season Results Matrix
    cur.execute("""
        SELECT d.code, r.round, res.positionOrder, s.status
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN drivers d ON res.driverId = d.driverId
        JOIN status s ON res.statusId = s.statusId
        WHERE r.year = %s
        ORDER BY d.code, r.round
    """, (latest_year,))
    
    results_matrix = {} 
    all_rounds_set = set()
    
    for row in cur.fetchall():
        code, rd, pos, status = row
        if code not in results_matrix: results_matrix[code] = {}
        val = pos if status in ('Finished', '+1 Lap', '+2 Laps', '+3 Laps', '+4 Laps') else 'RET'
        results_matrix[code][rd] = val
        all_rounds_set.add(rd)

    history_data = {
        "progression": progression_data,
        "labels": rounds_label,
        "matrix": results_matrix,
        "total_rounds": max(all_rounds_set) if all_rounds_set else 0
    }

    conn.close()

    summary_stats = {
        "season": latest_year,
        "all_years": all_years,
        "top_drivers": top_drivers,
        "top_teams": top_teams,
        "last_winner": last_winner,
        "best_pit_team": best_pit_team,
        "overtake_king": overtake_king,
        "reliable_team": reliable_team
    }

    return render_template('dashboard.html', 
                           stats=summary_stats, 
                           performance=perf_metrics,
                           tech_extras=tech_extras,
                           drivers_list=drivers_list,
                           h2h_data=h2h_data,
                           recent_races=recent_races,
                           sprint_trend=sprint_trend,
                           reliable_drivers=reliable_drivers,
                           history=history_data)

@app.route("/teams")
def teams():
    # ข้อมูลจำลองเพื่อให้ UI แสดงผลได้สวยงามเหมือนรูป
    # ในการใช้งานจริง คุณอาจดึง path รูปภาพมาจาก DB
    teams_data = [
        {"id": "alpine", "name": "Alpine", "color": "#0090ff", "engine": "Renault", "img": "alpine_car.avif", "logo": "alpine_logo.avif"},
        {"id": "aston_martin", "name": "Aston Martin", "color": "#006f62", "engine": "Mercedes", "img": "aston_car.avif", "logo": "aston_logo.avif"},
        {"id": "ferrari", "name": "Ferrari", "color": "#e8002d", "engine": "Ferrari", "img": "ferrari_car.avif", "logo": "ferrari_logo.avif"},
        {"id": "haas", "name": "Haas F1 Team", "color": "#b6babd", "engine": "Ferrari", "img": "haas_car.avif", "logo": "haas_logo.avif"},
        {"id": "sauber", "name": "Kick Sauber", "color": "#52e252", "engine": "Ferrari", "img": "sauber_car.avif", "logo": "sauber_logo.avif"},
        {"id": "mclaren", "name": "McLaren", "color": "#ff8000", "engine": "Mercedes", "img": "mclaren_car.avif", "logo": "mclaren_logo.avif"},
        {"id": "mercedes", "name": "Mercedes", "color": "#27f4d2", "engine": "Mercedes", "img": "mercedes_car.avif", "logo": "mercedes_logo.avif"},
        {"id": "rb", "name": "Racing Bulls", "color": "#6692ff", "engine": "Honda RBPT", "img": "rb_car.avif", "logo": "rb_logo.avif"},
        {"id": "redbull", "name": "Red Bull Racing", "color": "#3671c6", "engine": "Honda RBPT", "img": "redbull_car.avif", "logo": "redbull_logo.avif"},
        {"id": "williams", "name": "Williams", "color": "#64c4ff", "engine": "Mercedes", "img": "williams_car.avif", "logo": "williams_logo.avif"},
    ]
    
    # ส่ง list ของเครื่องยนต์ไปทำปุ่ม Filter
    engines = sorted(list(set(t['engine'] for t in teams_data)))
    
    return render_template("teams.html", teams=teams_data, engines=engines)

# --- ROUTE ใหม่สำหรับหน้า Drivers ---
@app.route("/drivers")
def drivers():
    conn = get_connection()
    cur = conn.cursor()
    
    # ดึงปีล่าสุด
    cur.execute("SELECT MAX(year) FROM seasons")
    latest_year = cur.fetchone()[0]

    # Query ข้อมูล Drivers (เหมือนที่เคยทำ แต่เอามาใส่หน้านี้)
    cur.execute("""
        SELECT 
            DENSE_RANK() OVER (ORDER BY SUM(res.points) DESC) as rank,
            d.forename || ' ' || d.surname as name,
            c.name as team,
            SUM(res.points) as points,
            COUNT(*) FILTER (WHERE res.positionOrder = 1) as wins,
            d.code,
            d.number,
            d.nationality
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN drivers d ON res.driverId = d.driverId
        JOIN constructors c ON res.constructorId = c.constructorId
        WHERE r.year = %s
        GROUP BY d.driverId, d.forename, d.surname, c.name, d.code, d.number, d.nationality
        ORDER BY points DESC
    """, (latest_year,))
    
    drivers_data = []
    
    driver_image_map = {
        'VER': '2026redbullracingmaxver01right.webp.avif',
        'NOR': '2026mclarenlannor01right.webp.avif',
        'LEC': '2026ferrarichalec01right.webp.avif',
        'PIA': '2026mclarenoscpia01right.webp.avif',
        'SAI': '2026williamscarsai01right.webp.avif', 
        'HAM': '2026ferrarilewham01right.webp.avif', 
        'RUS': '2026mercedesgeorus01right.webp.avif',
        'PER': '2026cadillacserper01right.webp.avif',
        'ALO': '2026astonmartinferalo01right.webp.avif',
        'STR': '2026astonmartinlanstr01right.webp.avif',
        'HUL': '2026audinichul01right.webp.avif',
        'GAS': '2026alpinepiegas01right.webp.avif',
        'OCO': '2026haasf1teamestoco01right.webp.avif',
        'ALB': '2026williamsalealb01right.webp.avif',
        'BOT': '2026cadillacvalbot01right.webp.avif',
        'BEA': '2026haasf1teamolibea01right.webp.avif',
        'LAW': '2026racingbullslialaw01right.webp.avif',
        'COL': '2026alpinefracol01right.webp.avif'
    }

    for r in cur.fetchall():
        code = r[5]
        # Use mapped image or default fallback
        img = driver_image_map.get(code, "default.png") # We will handle fallback in UI if default.png isn't there
        
        drivers_data.append({
            "rank": r[0], "name": r[1], "team": r[2], "points": int(r[3]), 
            "wins": r[4], "code": code, "number": r[6], "nation": r[7],
            "image": img
        })
        
    conn.close()
    
    return render_template("drivers.html", drivers=drivers_data, season=latest_year)

# --- ROUTE ใหม่สำหรับหน้า Seasons ---
@app.route("/seasons")
def seasons():
    from flask import request
    conn = get_connection()
    cur = conn.cursor()
    
    # Get all available years
    cur.execute("SELECT DISTINCT year FROM seasons ORDER BY year DESC")
    all_years = [r[0] for r in cur.fetchall()]

    cur.execute("SELECT MAX(year) FROM seasons")
    latest_year = cur.fetchone()[0]
    
    selected_year = request.args.get('year', latest_year)
    try:
        selected_year = int(selected_year)
    except:
        selected_year = latest_year

    # Query ปฏิทินการแข่ง
    cur.execute("""
        SELECT 
            r.raceId, r.round, r.name, c.location, r.date,
            w_d.code, w_c.name
        FROM races r
        JOIN circuits c ON r.circuitId = c.circuitId
        LEFT JOIN results res ON r.raceId = res.raceId AND res.positionOrder = 1
        LEFT JOIN drivers w_d ON res.driverId = w_d.driverId
        LEFT JOIN constructors w_c ON res.constructorId = w_c.constructorId
        WHERE r.year = %s
        ORDER BY r.round
    """, (selected_year,))
    from datetime import date
    import re
    calendar = []
    
    # Simple mapping for locations to flag paths
    loc_to_flag = {
        "sakhir": "Flag_of_Bahrain.svg", "jeddah": "Flag_of_Saudi_Arabia.svg", "melbourne": "Flag_of_Australia_(converted).svg.png", 
        "suzuka": "Flag_of_Japan.svg.png", "shanghai": "Flag_of_the_People's_Republic_of_China.svg.png", "miami": "Flag_of_the_United_States_(Pantone).svg.png", 
        "imola": "Flag_of_Italy.svg.png", "monaco": "Flag_of_Monaco.svg.png", "montréal": "Flag_of_Canada.svg", 
        "barcelona": "Flag_of_Spain.svg.png", "spielberg": "Flag_of_Austria.svg.png", "silverstone": "Flag_of_the_United_Kingdom.svg", 
        "budapest": "Flag_of_Hungary.svg.png", "spa": "Flag_of_Belgium.svg.png", "zandvoort": "Flag_of_the_Netherlands.svg.png", 
        "monza": "Flag_of_Italy.svg.png", "baku": "Flag_of_Azerbaijan.svg.png", "marina bay": "Flag_of_Singapore.svg.png", 
        "austin": "Flag_of_the_United_States_(Pantone).svg.png", "mexico city": "Flag_of_Mexico.svg.png", "são paulo": "Flag_of_Brazil.svg.png", 
        "las vegas": "Flag_of_the_United_States_(Pantone).svg.png", "lusail": "Flag_of_Qatar.svg.png", "yas island": "Flag_of_the_United_Arab_Emirates.svg",
        "montreal": "Flag_of_Canada.svg", "al daayen": "Flag_of_Qatar.svg.png", "abu dhabi": "Flag_of_the_United_Arab_Emirates.svg"
    }

    for r in cur.fetchall():
        is_done = r[4] < date.today()
        # Remove any emoji or special chars from the start
        raw_loc = r[3]
        clean_loc = re.sub(r'^[^\w\s]+', '', raw_loc).strip()
        
        # Determine flag file
        flag_file = "default.png"
        for key, fname in loc_to_flag.items():
            if key.lower() in clean_loc.lower():
                flag_file = fname
                break
                
        # Use fallback searching by gp name also if not found by location
        if flag_file == "default.png":
            raw_gp = r[2]
            for key, fname in loc_to_flag.items():
                if key.lower() in raw_gp.lower():
                    flag_file = fname
                    break

        calendar.append({
            "race_id": r[0], "round": r[1], "gp": r[2], "location": clean_loc, 
            "date": r[4].strftime('%d %b %Y'),
            "winner": r[5] if r[5] else "-",
            "team": r[6] if r[6] else "-",
            "is_done": is_done,
            "flag": flag_file
        })
    conn.close()
    
    return render_template("seasons.html", calendar=calendar, season=selected_year, all_years=all_years)

@app.route("/race/<int:race_id>")
def race_details(race_id):
    conn = get_connection()
    cur = conn.cursor()
    
    # Get race info
    cur.execute("""
        SELECT r.name, r.year, r.date, c.location, c.country, c.circuitRef
        FROM races r
        JOIN circuits c ON r.circuitId = c.circuitId
        WHERE r.raceId = %s
    """, (race_id,))
    race_info = cur.fetchone()
    if not race_info:
        conn.close()
        return "Race not found", 404
        
    # Get qualifying results
    cur.execute("""
        SELECT q.position, d.number, d.forename || ' ' || d.surname, c.name, q.q1, q.q2, q.q3
        FROM qualifying q
        JOIN drivers d ON q.driverId = d.driverId
        JOIN constructors c ON q.constructorId = c.constructorId
        WHERE q.raceId = %s
        ORDER BY q.position
    """, (race_id,))
    quali_results = [{"pos": r[0], "number": r[1], "driver": r[2], "team": r[3], "q1": r[4] if r[4] else "-", "q2": r[5] if r[5] else "-", "q3": r[6] if r[6] else "-"} for r in cur.fetchall()]
    
    # Get race results
    cur.execute("""
        SELECT res.positionOrder, d.number, d.forename || ' ' || d.surname, c.name, res.points, res.time, res.grid, s.status
        FROM results res
        JOIN drivers d ON res.driverId = d.driverId
        JOIN constructors c ON res.constructorId = c.constructorId
        LEFT JOIN status s ON res.statusId = s.statusId
        WHERE res.raceId = %s
        ORDER BY res.positionOrder
    """, (race_id,))
    race_results = [{"pos": r[0], "number": r[1], "driver": r[2], "team": r[3], "points": int(r[4]) if r[4] else 0, "time": r[5] if r[5] else "-", "grid": r[6], "status": r[7]} for r in cur.fetchall()]
    
    conn.close()
    
    return render_template("race_details.html", 
                           race={"id": race_id, "name": race_info[0], "year": race_info[1], "date": race_info[2].strftime('%d %b %Y'), "location": race_info[3], "country": race_info[4], "circuit_ref": race_info[5]},
                           quali=quali_results,
                           results=race_results)

@app.route("/live")
def live_tracker():
    return render_template("live_tracker.html")

@app.route("/api/live-sectors")
def api_live_sectors():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT sector_id, driver_code, team_color, best_time, track_progress, last_updated FROM f1lab_live_sectors ORDER BY track_progress DESC")
    
    data = []
    for r in cur.fetchall():
        data.append({
            "sector_id": r[0],
            "driver_code": r[1],
            "team_color": r[2],
            "best_time": r[3],
            "track_progress": r[4],
            "last_updated": r[5].isoformat() if r[5] else None
        })
    conn.close()
    return data

@app.route("/api/historical-race")
def api_historical_race():
    from flask import request
    year = request.args.get('year', '2024')
    track_id = request.args.get('track', 'australia')
    
    # Map frontend track IDs to Ergast circuitrefs
    TRACK_TO_CIRCUITREF = {
        "abu-dabi": "yas_marina", "arabia-saudita": "jeddah", "australia": "albert_park",
        "austria": "red_bull_ring", "azerbayan": "baku", "baherin": "bahrain",
        "belgica": "spa", "canada": "villeneuve", "china": "shanghai",
        "eeuu-austin": "americas", "eeuu-las-vegas": "vegas", "espana-montmelo": "catalunya",
        "gran-bretana": "silverstone", "hungria": "hungaroring", "italia-monza": "monza",
        "japon": "suzuka", "mexico": "rodriguez", "miami": "miami", "monaco": "monaco",
        "paises-bajos": "zandvoort", "qatar": "losail", "sao-paulo": "interlagos", "singapur": "marina_bay"
    }
    
    circuit_ref = TRACK_TO_CIRCUITREF.get(track_id, track_id)
    
    conn = get_connection()
    cur = conn.cursor()
    # 1. Find raceid
    cur.execute("""
        SELECT r.raceid 
        FROM races r 
        JOIN circuits c ON r.circuitid = c.circuitid 
        WHERE r.year = %s AND c.circuitref = %s
    """, (year, circuit_ref))
    
    race_row = cur.fetchone()
    if not race_row:
        conn.close()
        return {"error": "Race not found"}, 404
        
    race_id = race_row[0]
    
    # 2. Get lap times grouped by driver with constructor info
    # We join with results to get the constructor id for that race
    cur.execute("""
        SELECT d.code, l.lap, l.milliseconds, c.constructorref, s.status
        FROM lap_times l
        JOIN drivers d ON d.driverid = l.driverid
        LEFT JOIN results res ON res.raceid = l.raceid AND res.driverid = l.driverid
        LEFT JOIN constructors c ON c.constructorid = res.constructorid
        LEFT JOIN status s ON res.statusid = s.statusid
        WHERE l.raceid = %s
        ORDER BY d.code, l.lap
    """, (race_id,))
    
    # Process into cumulative times
    drivers_data = {}
    max_race_time = 0
    
    TEAM_COLORS = {
        "red_bull": "#3671C6", "ferrari": "#E8002D", "mercedes": "#27F4D2",
        "mclaren": "#FF8000", "aston_martin": "#229971", "alpine": "#0093CC",
        "williams": "#229971", "rb": "#6692FF", "visa_cash_app_rb": "#6692FF",
        "sauber": "#52E252", "haas": "#B6BABD", "alphatauri": "#4E7C9B",
        "racing_point": "#F596C8", "force_india": "#F596C8", "renault": "#FFF500",
        "toro_rosso": "#0000FF", "williams": "#005AFF", "alfa": "#900000"
    }
    
    for code, lap, ms, constructor_ref, status_text in cur.fetchall():
        if not code:
            continue
            
        if code not in drivers_data:
            if constructor_ref and constructor_ref in TEAM_COLORS:
                c_str = TEAM_COLORS[constructor_ref]
            else:
                from hashlib import md5
                color_int = int(md5(code.encode()).hexdigest()[:6], 16)
                c_str = f"#{color_int:06x}"
                
            is_dnf = False
            if status_text and status_text != 'Finished' and not str(status_text).startswith('+'):
                is_dnf = True
                
            drivers_data[code] = {
                "color": c_str,
                "laps": [0], # start at 0
                "current_cumulative": 0,
                "is_dnf": is_dnf,
                "status": status_text
            }
            
        drivers_data[code]["current_cumulative"] += ms
        drivers_data[code]["laps"].append(drivers_data[code]["current_cumulative"])
        
        if drivers_data[code]["current_cumulative"] > max_race_time:
            max_race_time = drivers_data[code]["current_cumulative"]
            
    conn.close()
    
    # Remove temporary tracking keys
    for code in drivers_data:
        del drivers_data[code]["current_cumulative"]
        
    return {
        "race_id": race_id,
        "max_time_ms": max_race_time,
        "drivers": drivers_data
    }

@app.route("/stocks")
def stocks():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT team_name, stock_symbol, current_price, change_percent, last_updated
        FROM team_stocks
        ORDER BY current_price DESC
    """)
    rows = cur.fetchall()
    conn.close()
    
    stock_data = []
    for r in rows:
        stock_data.append({
            "name": r[0],
            "symbol": r[1],
            "price": float(r[2]) if r[2] else 0.0,
            "change": float(r[3]) if r[3] else 0.0,
            "updated": r[4].strftime('%H:%M:%S') if r[4] else "-"
        })
        
    return render_template("stocks.html", stocks=stock_data)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)