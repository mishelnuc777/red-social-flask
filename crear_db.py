import sqlite3

conn = sqlite3.connect("database.db")
c = conn.cursor()

# FOLLOWERS
c.execute("""
CREATE TABLE IF NOT EXISTS followers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    follower_id INTEGER,
    following_id INTEGER
)
""")

# NOTIFICATIONS
c.execute("""
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    message TEXT,
    seen INTEGER DEFAULT 0
)
""")

# SAVED POSTS
c.execute("""
CREATE TABLE IF NOT EXISTS saved_posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    post_id INTEGER,
    UNIQUE(user_id, post_id)
)
""")

# HASHTAGS
c.execute("""
CREATE TABLE IF NOT EXISTS hashtags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE
)
""")

# POST HASHTAGS
c.execute("""
CREATE TABLE IF NOT EXISTS post_hashtags (
    post_id INTEGER,
    hashtag_id INTEGER
)
""")

# MESSAGES
c.execute("""
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sender_id INTEGER,
    receiver_id INTEGER,
    content TEXT,
    fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# INDEXES (performance)
c.execute("CREATE INDEX IF NOT EXISTS idx_posts_user ON posts(user_id)")
c.execute("CREATE INDEX IF NOT EXISTS idx_comments_post ON comments(post_id)")
c.execute("CREATE INDEX IF NOT EXISTS idx_likes_post ON likes(post_id)")

# SECURITY LOGIN LOCK
try:
    c.execute("ALTER TABLE users ADD COLUMN login_attempts INTEGER DEFAULT 0")
except:
    pass

try:
    c.execute("ALTER TABLE users ADD COLUMN lock_until DATETIME")
except:
    pass

conn.commit()
conn.close()

print("Base de datos optimizada y profesional 🔥")