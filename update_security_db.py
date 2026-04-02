import sqlite3

conn = sqlite3.connect("database.db")
c = conn.cursor()

# agregar columnas si no existen
try:
    c.execute("ALTER TABLE users ADD COLUMN login_attempts INTEGER DEFAULT 0")
except:
    pass

try:
    c.execute("ALTER TABLE users ADD COLUMN lock_until TEXT")
except:
    pass

conn.commit()
conn.close()

print("Seguridad DB actualizada")