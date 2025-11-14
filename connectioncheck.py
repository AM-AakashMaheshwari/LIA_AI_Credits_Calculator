import psycopg2

# Connection parameters (adjust as needed)
DB_HOST = "localhost"
DB_NAME = "usa_city_population"
DB_USER = "postgres"
DB_PASS = "root"

try:
    conn = psycopg2.connect(host=DB_HOST, database=DB_NAME, user=DB_USER, password=DB_PASS)
    cur = conn.cursor()

    # Execute the query to get the data directory path
    cur.execute("SHOW data_directory;")
    data_path = cur.fetchone()[0]

    print(f"PostgreSQL data directory path: {data_path}")

    cur.close()
    conn.close()

except Exception as e:
    print(f"Error connecting to the database: {e}")