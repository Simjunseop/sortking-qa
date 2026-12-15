
import sqlite3
from contextlib import closing
from database import DB_PATH

with closing(sqlite3.connect(DB_PATH)) as conn:
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM users")

    users = cursor.fetchall()

    print("===== 회원 정보 =====")

    for user in users:
        print(user)

    cursor.execute("SELECT COUNT(*) FROM users")

    count = cursor.fetchone()[0]

    print("전체 회원 수:", count)
