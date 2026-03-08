from airflow import DAG
from airflow.operators.python import PythonOperator
from datetime import datetime, timedelta
import requests
import psycopg2

def fetch_and_store_stocks():
    # 7 stocks requested by user
    teams = [
        ("Formula One Group", "FWONA"),
        ("Ferrari N.V.", "FERRARI80.BK"),
        ("Honda Motor Co., Ltd.", "HONDA19.BK"),
        ("General Motors Company", "GM"),
        ("Oracle Corporation", "ORCL"),
        ("Apple Inc.", "AAPL"),
        ("LVMH Moët Hennessy", "LVMH01.BK")
    ]
    
    conn = psycopg2.connect(
        host="db", port=5432, database="labdb",
        user="postgres", password="password123"
    )
    cur = conn.cursor()
    
    cur.execute('''
        CREATE TABLE IF NOT EXISTS team_stocks (
            id SERIAL PRIMARY KEY,
            team_name VARCHAR(255),
            stock_symbol VARCHAR(50),
            current_price NUMERIC,
            change_percent NUMERIC,
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    
    for team, symbol in teams:
        try:
            # Query Yahoo Finance Chart API v8 directly
            headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36'}
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&range=5d"
            
            resp = requests.get(url, headers=headers, timeout=10)
            if resp.status_code != 200:
                print(f"Skipping {symbol}, received status code {resp.status_code}")
                continue
                
            data = resp.json()
            result = data.get('chart', {}).get('result')
            
            if not result:
                print(f"Skipping {symbol}, no data returned from Yahoo Finance.")
                continue
                
            indicators = result[0].get('indicators', {}).get('quote', [{}])[0]
            closes = indicators.get('close', [])
            valid_closes = [c for c in closes if c is not None]
            
            if len(valid_closes) >= 2:
                previous_close = float(valid_closes[-2])
                current_price = float(valid_closes[-1])
                change_percent = ((current_price - previous_close) / previous_close) * 100
            elif len(valid_closes) == 1:
                current_price = float(valid_closes[0])
                change_percent = 0.0
            else:
                print(f"Skipping {symbol}, not enough valid close prices.")
                continue
                
            # Check if exists
            cur.execute("SELECT id FROM team_stocks WHERE stock_symbol = %s", (symbol,))
            row = cur.fetchone()
            
            if row:
                cur.execute("""
                    UPDATE team_stocks 
                    SET team_name = %s, current_price = %s, change_percent = %s, last_updated = CURRENT_TIMESTAMP
                    WHERE stock_symbol = %s
                """, (team, current_price, change_percent, symbol))
            else:
                cur.execute("""
                    INSERT INTO team_stocks (team_name, stock_symbol, current_price, change_percent)
                    VALUES (%s, %s, %s, %s)
                """, (team, symbol, current_price, change_percent))
                
            print(f"Successfully updated {symbol}: {current_price} ({change_percent:.2f}%)")
        except Exception as e:
            print(f"Failed to fetch {symbol}: {str(e)}")
            
    # Clean up old mock data
    old_symbols = ['RACE', 'MBG.DE', 'AML.L', 'RNO.PA', 'MCL.OTC', 'HMC', 'WLL.P', 'HAAS', 'AUDI', 'RB']
    for old_sym in old_symbols:
        cur.execute("DELETE FROM team_stocks WHERE stock_symbol = %s", (old_sym,))
            
    conn.commit()
    conn.close()

with DAG(
    'f1_stock_prices_real',
    default_args={'owner': 'airflow', 'retries': 2, 'retry_delay': timedelta(minutes=1)},
    description='Fetch Real F1 Stock Prices from Yahoo Finance',
    # Runs every 15 minutes from 13:00 to 20:59 UTC, which covers US Market Hours
    # Note: 13:30 UTC = 20:30 Bangkok Time, 20:30 UTC = 03:30 Bangkok Time
    schedule_interval='*/15 13-20 * * 1-5',
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=['f1lab', 'finance'],
) as dag:

    update_stocks_task = PythonOperator(
        task_id='fetch_yfinance_data',
        python_callable=fetch_and_store_stocks
    )
