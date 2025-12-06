from flask import Flask, render_template
import psycopg2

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

    # -----------------------------
    # 1) SUMMARY METRICS (ภาพรวม F1)
    # -----------------------------
    cur.execute("SELECT COUNT(*) FROM drivers;")
    total_drivers = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM constructors;")
    total_constructors = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM races;")
    total_races = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM seasons;")
    total_seasons = cur.fetchone()[0]

    cur.execute("SELECT COUNT(DISTINCT raceid) FROM sprint_results;")
    total_sprint_races = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM results;")
    total_results = cur.fetchone()[0]

    summary = {
        "total_drivers": total_drivers,
        "total_constructors": total_constructors,
        "total_races": total_races,
        "total_seasons": total_seasons,
        "total_sprint_races": total_sprint_races,
        "total_results": total_results,
    }

    # -----------------------------------
    # 2) SPRINT STATS: TOP DRIVERS / YEAR / OUTCOMES
    # -----------------------------------

    # 2.1 Top drivers ใน sprint (คะแนนรวมสูงสุด)
    cur.execute("""
        SELECT
            d.driverid,
            d.forename || ' ' || d.surname AS driver_name,
            SUM(sr.points) AS total_points
        FROM sprint_results sr
        JOIN drivers d ON sr.driverid = d.driverid
        GROUP BY d.driverid, d.forename, d.surname
        HAVING SUM(sr.points) > 0
        ORDER BY total_points DESC
        LIMIT 10;
    """)
    top_sprint_drivers = cur.fetchall()

    # 2.2 Sprint races per year
    cur.execute("""
        SELECT
            r.year,
            COUNT(DISTINCT sr.raceid) AS sprint_count
        FROM sprint_results sr
        JOIN races r ON sr.raceid = r.raceid
        GROUP BY r.year
        ORDER BY r.year;
    """)
    sprint_per_year = cur.fetchall()

    # 2.3 Sprint outcomes (Finished / DNF / Disqualified)
    cur.execute("""
        SELECT
            CASE
                WHEN s.status = 'Finished' THEN 'Finished'
                WHEN s.status IN ('Disqualified', 'Excluded') THEN 'Disqualified'
                ELSE 'DNF'
            END AS outcome,
            COUNT(*) AS cnt
        FROM sprint_results sr
        JOIN status s ON sr.statusid = s.statusid
        GROUP BY outcome
        ORDER BY outcome;
    """)
    sprint_outcomes = cur.fetchall()

    drivers_data = [
        {
            "driver_id": row[0],
            "name": row[1],
            "points": float(row[2]) if row[2] is not None else 0.0
        }
        for row in top_sprint_drivers
    ]

    sprint_year_data = [
        {
            "year": int(row[0]),
            "sprint_count": int(row[1])
        }
        for row in sprint_per_year
    ]

    sprint_outcome_data = [
        {
            "label": row[0],
            "count": int(row[1])
        }
        for row in sprint_outcomes
    ]

    # --------------------------------------------------------
    # 3) HEAD-TO-HEAD: Max Verstappen vs Lando Norris
    # --------------------------------------------------------

    # 3.1 MAIN RACE (results)
    cur.execute("""
        SELECT
            d.forename || ' ' || d.surname AS name,
            COALESCE(SUM(r.points), 0) AS main_points,
            COUNT(*) AS main_races,
            SUM(CASE WHEN r.position = '1' THEN 1 ELSE 0 END) AS main_wins,
            SUM(CASE WHEN r.position IN ('1','2','3') THEN 1 ELSE 0 END) AS main_podiums,
            SUM(CASE WHEN s.status <> 'Finished' THEN 1 ELSE 0 END) AS main_dnfs
        FROM results r
        JOIN drivers d ON r.driverid = d.driverid
        JOIN status s ON r.statusid = s.statusid
        WHERE
            (d.forename = 'Max' AND d.surname = 'Verstappen')
         OR (d.forename = 'Lando' AND d.surname = 'Norris')
        GROUP BY d.forename, d.surname
        ORDER BY name;
    """)
    main_rows = cur.fetchall()

    main_stats = {}
    for row in main_rows:
        name = row[0]
        main_stats[name] = {
            "main_points": float(row[1] or 0),
            "main_races": int(row[2] or 0),
            "main_wins": int(row[3] or 0),
            "main_podiums": int(row[4] or 0),
            "main_dnfs": int(row[5] or 0),
        }

    # 3.2 SPRINT RACE (sprint_results)
    cur.execute("""
        SELECT
            d.forename || ' ' || d.surname AS name,
            COALESCE(SUM(sr.points), 0) AS sprint_points,
            COUNT(*) AS sprint_races,
            SUM(CASE WHEN sr.position = '1' THEN 1 ELSE 0 END) AS sprint_wins,
            SUM(CASE WHEN sr.position IN ('1','2','3') THEN 1 ELSE 0 END) AS sprint_podiums
        FROM sprint_results sr
        JOIN drivers d ON sr.driverid = d.driverid
        WHERE
            (d.forename = 'Max' AND d.surname = 'Verstappen')
         OR (d.forename = 'Lando' AND d.surname = 'Norris')
        GROUP BY d.forename, d.surname
        ORDER BY name;
    """)
    sprint_rows = cur.fetchall()

    sprint_stats = {}
    for row in sprint_rows:
        name = row[0]
        sprint_stats[name] = {
            "sprint_points": float(row[1] or 0),
            "sprint_races": int(row[2] or 0),
            "sprint_wins": int(row[3] or 0),
            "sprint_podiums": int(row[4] or 0),
        }

    # 3.3 รวม main + sprint เป็น head-to-head
    names = set(list(main_stats.keys()) + list(sprint_stats.keys()))
    driver_comparison = []

    for name in sorted(names):
        m = main_stats.get(name, {
            "main_points": 0.0,
            "main_races": 0,
            "main_wins": 0,
            "main_podiums": 0,
            "main_dnfs": 0,
        })
        s = sprint_stats.get(name, {
            "sprint_points": 0.0,
            "sprint_races": 0,
            "sprint_wins": 0,
            "sprint_podiums": 0,
        })

        total_points = m["main_points"] + s["sprint_points"]
        total_wins = m["main_wins"] + s["sprint_wins"]
        total_races = m["main_races"] + s["sprint_races"]
        win_rate = (total_wins / total_races * 100) if total_races > 0 else 0.0

        driver_comparison.append({
            "name": name,
            "main_points": m["main_points"],
            "sprint_points": s["sprint_points"],
            "total_points": total_points,
            "main_wins": m["main_wins"],
            "sprint_wins": s["sprint_wins"],
            "total_wins": total_wins,
            "main_podiums": m["main_podiums"],
            "main_dnfs": m["main_dnfs"],
            "main_races": m["main_races"],
            "sprint_races": s["sprint_races"],
            "total_races": total_races,
            "win_rate": win_rate,
        })

    # --------------------------------------------------------
    # 4) YEAR-BY-YEAR POINTS: MAIN vs SPRINT (Max vs Lando)
    # --------------------------------------------------------
    cur.execute("""
        SELECT
            ra.year,
            d.forename || ' ' || d.surname AS name,
            COALESCE(SUM(r.points), 0) AS main_points
        FROM results r
        JOIN races ra ON r.raceid = ra.raceid
        JOIN drivers d ON r.driverid = d.driverid
        WHERE
            (d.forename = 'Max' AND d.surname = 'Verstappen')
         OR (d.forename = 'Lando' AND d.surname = 'Norris')
        GROUP BY ra.year, d.forename, d.surname
        ORDER BY ra.year, name;
    """)
    main_year_rows = cur.fetchall()

    cur.execute("""
        SELECT
            ra.year,
            d.forename || ' ' || d.surname AS name,
            COALESCE(SUM(sr.points), 0) AS sprint_points
        FROM sprint_results sr
        JOIN races ra ON sr.raceid = ra.raceid
        JOIN drivers d ON sr.driverid = d.driverid
        WHERE
            (d.forename = 'Max' AND d.surname = 'Verstappen')
         OR (d.forename = 'Lando' AND d.surname = 'Norris')
        GROUP BY ra.year, d.forename, d.surname
        ORDER BY ra.year, name;
    """)
    sprint_year_rows = cur.fetchall()

    year_map = {}

    for row in main_year_rows:
        year, name, main_points = row
        key = (int(year), name)
        if key not in year_map:
            year_map[key] = {
                "year": int(year),
                "name": name,
                "main_points": 0.0,
                "sprint_points": 0.0,
            }
        year_map[key]["main_points"] = float(main_points or 0)

    for row in sprint_year_rows:
        year, name, sprint_points = row
        key = (int(year), name)
        if key not in year_map:
            year_map[key] = {
                "year": int(year),
                "name": name,
                "main_points": 0.0,
                "sprint_points": 0.0,
            }
        year_map[key]["sprint_points"] = float(sprint_points or 0)

    year_points = []
    for (year, name), d in year_map.items():
        total = d["main_points"] + d["sprint_points"]
        year_points.append({
            "year": d["year"],
            "name": d["name"],
            "main_points": d["main_points"],
            "sprint_points": d["sprint_points"],
            "total_points": total,
        })

    year_points.sort(key=lambda x: (x["year"], x["name"]))

    # --------------------------------------------------------
    # 5) Race Winners Summary (Main race winners)
    # --------------------------------------------------------
    cur.execute("""
        SELECT 
            c.name AS grand_prix,
            TO_CHAR(r.date, 'DD Mon') AS race_date,
            d.forename || ' ' || d.surname AS winner,
            cons.name AS team,
            res.laps,
            res.time,
            r.year
        FROM races r
        JOIN circuits c   ON r.circuitid = c.circuitid
        JOIN results res  ON r.raceid   = res.raceid
        JOIN drivers d    ON res.driverid = d.driverid
        JOIN constructors cons ON res.constructorid = cons.constructorid
        WHERE res.positionorder = 1
        ORDER BY r.year DESC, r.round ASC;
    """)
    race_summary = cur.fetchall()

    # --------------------------------------------------------
    # 6) DNF Rate per Driver (แข่งมากกว่า 10 ครั้ง)
    # --------------------------------------------------------
    cur.execute("""
        SELECT 
            d.driverid,
            d.forename || ' ' || d.surname AS driver_name,
            COUNT(*) AS total_races,
            SUM(CASE WHEN s.status <> 'Finished' THEN 1 ELSE 0 END) AS dnf_count,
            ROUND(
              100.0 * SUM(CASE WHEN s.status <> 'Finished' THEN 1 ELSE 0 END) 
              / COUNT(*)
            , 1) AS dnf_rate_percent
        FROM results r
        JOIN drivers d ON r.driverid = d.driverid
        JOIN status s ON r.statusid = s.statusid
        GROUP BY d.driverid, driver_name
        HAVING COUNT(*) > 10
        ORDER BY dnf_rate_percent ASC;
    """)
    dnf_rates = cur.fetchall()

    # --------------------------------------------------------
    # 7) BASIC INFO: TEAMS / CIRCUITS / FASTEST LAP
    # --------------------------------------------------------

    # 7.1 รายชื่อทีมทั้งหมด
    cur.execute("""
        SELECT name, nationality
        FROM constructors
        ORDER BY name;
    """)
    teams_basic = cur.fetchall()

    # 7.2 รายชื่อสนามทั้งหมด
    cur.execute("""
        SELECT name, location, country
        FROM circuits
        ORDER BY country, name;
    """)
    circuits_basic = cur.fetchall()

    # 7.3 เวลาต่อรอบที่เร็วที่สุดของแต่ละสนาม
    cur.execute("""
        WITH best_lap AS (
            SELECT
                r.circuitid,
                MIN(lt.milliseconds) AS best_ms
            FROM lap_times lt
            JOIN races r ON lt.raceid = r.raceid
            WHERE lt.milliseconds IS NOT NULL
            GROUP BY r.circuitid
        )
        SELECT
            c.name AS circuit_name,
            c.location,
            c.country,
            d.forename || ' ' || d.surname AS driver_name,
            r.year,
            lt.time AS lap_time,
            bl.best_ms
        FROM best_lap bl
        JOIN races r ON r.circuitid = bl.circuitid
        JOIN lap_times lt
          ON lt.raceid = r.raceid
         AND lt.milliseconds = bl.best_ms
        JOIN drivers d ON d.driverid = lt.driverid
        JOIN circuits c ON c.circuitid = bl.circuitid
        ORDER BY bl.best_ms ASC;
    """)
    circuit_fastest_laps = cur.fetchall()

    # 7) Basic driver list: ชื่อ, หมายเลข, ทีม (ดึงจาก results ถ้ามี)
    cur.execute("""
        SELECT
            d.driverId,
            d.number,
            d.forename || ' ' || d.surname AS name,
            COALESCE(MAX(c.name), '–') AS team_name
        FROM drivers d
        LEFT JOIN results r
            ON d.driverId = r.driverId
        LEFT JOIN constructors c
            ON r.constructorId = c.constructorId
        GROUP BY d.driverId, d.number, d.forename, d.surname
        ORDER BY name;
    """)
    driver_basic_rows = cur.fetchall()

    driver_basic_list = [
        {
            "driver_id": row[0],
            "number": row[1],
            "name": row[2],
            "team": row[3],
        }
        for row in driver_basic_rows
    ]

    # --------------------------------------------------------
    # 8) SEASONS ANALYSIS
    # --------------------------------------------------------

    # 8.1 รายชื่อฤดูกาล + จำนวนสนามในปีนั้น
    cur.execute("""
        SELECT 
            s.year,
            COUNT(r.raceId) AS total_races
        FROM seasons s
        LEFT JOIN races r ON s.year = r.year
        GROUP BY s.year
        ORDER BY s.year;
    """)
    seasons_overview = cur.fetchall()

    # 8.2 จำนวนผู้ชนะที่แตกต่างกัน (ความสูสีในฤดูกาล)
    cur.execute("""
        SELECT 
            r.year,
            COUNT(DISTINCT d.driverId) AS unique_winners
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN drivers d ON res.driverId = d.driverId
        WHERE res.positionOrder = 1
        GROUP BY r.year
        ORDER BY r.year;
    """)
    season_unique_winners = cur.fetchall()

    # 8.3 ทีมที่ได้คะแนนรวมสูงสุดในแต่ละปี
    cur.execute("""
        SELECT 
            r.year,
            cons.name AS constructor,
            SUM(res.points) AS total_points
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN constructors cons ON res.constructorId = cons.constructorId
        GROUP BY r.year, cons.name
        HAVING SUM(res.points) > 0
        ORDER BY r.year, total_points DESC;
    """)
    season_constructor_points = cur.fetchall()

    # 8.4 นักขับที่ได้คะแนนสูงสุดในแต่ละปี
    cur.execute("""
        SELECT 
            r.year,
            d.forename || ' ' || d.surname AS driver,
            SUM(res.points) AS total_points
        FROM results res
        JOIN races r ON res.raceId = r.raceId
        JOIN drivers d ON res.driverId = d.driverId
        GROUP BY r.year, driver
        HAVING SUM(res.points) > 0
        ORDER BY r.year, total_points DESC;
    """)
    season_driver_points = cur.fetchall()

    cur.close()
    conn.close()

    return render_template(
        "dashboard.html",
        summary=summary,
        drivers_data=drivers_data,
        sprint_year_data=sprint_year_data,
        sprint_outcome_data=sprint_outcome_data,
        driver_comparison=driver_comparison,
        year_points=year_points,
        race_summary=race_summary,
        dnf_rates=dnf_rates,
        teams_basic=teams_basic,
        circuits_basic=circuits_basic,
        circuit_fastest_laps=circuit_fastest_laps,
        seasons_overview=seasons_overview,
        season_unique_winners=season_unique_winners,
        season_constructor_points=season_constructor_points,
        season_driver_points=season_driver_points,
        driver_basic_list=driver_basic_list,
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)