import mariadb
from contextlib import contextmanager
import os
from threading import Lock
from dotenv import load_dotenv
load_dotenv()

pool = mariadb.ConnectionPool(
    pool_name="whamageddon",
    pool_size=5,
    pool_validation_interval=0,
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST"),
    port=int(os.getenv("DB_PORT")),
    database=os.getenv("DB")
)
_pool_lock = Lock()

class DatabaseUnavailableError(Exception):
    pass

@contextmanager
def _cursor():
    try:
        with _pool_lock:
            try:
                conn = pool.get_connection()
            except mariadb.PoolError:
                if pool.connection_count >= pool.pool_size:
                    raise
                pool.add_connection()
                conn = pool.get_connection()
    except mariadb.Error as exc:
        raise DatabaseUnavailableError("The database connection is unavailable.") from exc
    try:
        try:
            with conn.cursor() as cur:
                yield cur
        finally:
            conn.close()
    except mariadb.InterfaceError as exc:
        raise DatabaseUnavailableError("The database connection is unavailable.") from exc

def test(): # Select all from guilds to test db connection
    with _cursor() as cur:
        cur.execute("SELECT * FROM guilds WHERE GuildID>0")
        for row in cur:
            print(row)

def getToggle(GuildID): # Get state of whitelist for guild
    with _cursor() as cur:
        cur.execute("SELECT WhitelistEnabled FROM guilds WHERE GuildID=?", (GuildID,))
        row = cur.fetchone()
        return row is not None and row[0] == 1
    
def toggleWhitelist(GuildID):
    with _cursor() as cur:
        cur.execute(
            """
            INSERT INTO guilds (GuildID, WhitelistEnabled)
            VALUES (?, 1)
            ON DUPLICATE KEY UPDATE
                WhitelistEnabled = 1 - WhitelistEnabled
            """,
            (GuildID,)
        )
        cur.execute(
            "SELECT WhitelistEnabled FROM guilds WHERE GuildID = ?",
            (GuildID,)
        )
        enabled = bool(cur.fetchone()[0])
        cur.connection.commit()
        return enabled

def getLosses(GuildID):
    with _cursor() as cur:
        cur.execute(
            """
            SELECT a.UserID, a.LossDate, a.LossReason
            FROM guild_users AS gu
            JOIN attempts AS a ON a.UserID = gu.UserID
            JOIN years AS y ON y.YearID = a.YearID
            WHERE gu.GuildID = ?
                AND a.Lost = TRUE
                AND y.Active = TRUE
                ORDER BY a.LossDate ASC;
            """,
            (GuildID,)
        )
        return cur.fetchall()

def getWins(GuildID):
    with _cursor() as cur:
        cur.execute(
            """
            SELECT a.UserID
            FROM guild_users AS gu
            JOIN attempts AS a ON a.UserID = gu.UserID
            JOIN years AS y ON y.YearID = a.YearID
            WHERE gu.GuildID = ?
                AND a.Lost = FALSE
                AND y.Active = TRUE;
            """,
            (GuildID,)
        )
        return cur.fetchall()

def getChannels(GuildID): # Return all channels whitelisted in the handed guild
    with _cursor() as cur:
        cur.execute("SELECT WhitelistedChannels FROM guilds WHERE GuildID=?", (GuildID,))
        return cur.fetchone()

def setChannels(GuildID, Channels): # Set the channel whitelist in the guild to the handed jsonified list
    with _cursor() as cur:
        cur.execute(
                "UPDATE guilds SET WhitelistedChannels = ? WHERE GuildID = ?", 
                (Channels, GuildID)
            )
        cur.connection.commit()

def getYears(YearID): # If a year is handed with the function call select that year otherwise select all
    if YearID:
        with _cursor() as cur:
            cur.execute("SELECT * FROM years WHERE YearID=?", (YearID,))
            return cur.fetchone()
    else:
        with _cursor() as cur:
            cur.execute("SELECT * FROM years")
            cur.connection.commit()
            return cur.fetchall()
    

def insertYear(YearID): # Add new year entry into years
    with _cursor() as cur:
        cur.execute(
                "INSERT INTO years (YearID) VALUES (?)", 
                (YearID,)
            )
        cur.connection.commit()

def setYears(ActiveYear, state): # Set year active state
    for year in getYears(False):
        if year[0] == ActiveYear:
            with _cursor() as cur:
                cur.execute("UPDATE years SET Active = ? WHERE YearID=?", (state, year[0]))
                cur.connection.commit()
        else:
            with _cursor() as cur:
                cur.execute("UPDATE years SET Active = FALSE WHERE YearID=?", (year[0],))
                cur.connection.commit()

def checkGuild(GuildID): # Check guild exist
    with _cursor() as cur:
        cur.execute("SELECT GuildID FROM guilds WHERE GuildID=?", (GuildID,))
        return cur.fetchone() is not None

def insertGuild(GuildID): # Add a guild
    with _cursor() as cur:
        cur.execute("INSERT INTO guilds (GuildID) VALUES (?)", (GuildID,))
        cur.connection.commit()

def getGuildIDs():
    with _cursor() as cur:
        cur.execute("SELECT GuildID FROM guilds")
        return [row[0] for row in cur.fetchall()]

def getUserIDs():
    with _cursor() as cur:
        cur.execute("SELECT UserID FROM users")
        return {row[0] for row in cur.fetchall()}

def insertGuildUsers(GuildID, UserIDs):
    if not UserIDs:
        return
    with _cursor() as cur:
        cur.executemany(
            """
            INSERT INTO guild_users (GuildID, UserID) VALUES (?, ?)
            ON DUPLICATE KEY UPDATE UserID = VALUES(UserID)
            """,
            [(GuildID, UserID) for UserID in UserIDs]
        )
        cur.connection.commit()

def checkUser(UserID): # Check user entry exists
    with _cursor() as cur:
        cur.execute("SELECT UserID FROM users WHERE UserID=?", (UserID,))
        return cur.fetchone() is not None

def insertUser(UserID): # Add user entry
    with _cursor() as cur:
        cur.execute(
            "INSERT INTO users (UserId) VALUES (?)",
            (UserID,)
        )
        cur.connection.commit()

def checkAttempt(Year, UserID): # Check attempt exists
    with _cursor() as cur:
        cur.execute(
            "SELECT * FROM attempts WHERE YearID=? AND UserID=?",
            (Year, UserID)
        )
        return cur.fetchone() is not None

def insertAttempt(Year, UserID): # Add user attempt
    with _cursor() as cur:
        cur.execute(
            "INSERT INTO attempts (YearID, UserID) VALUES (?, ?)",
            (Year, UserID)
        )
        cur.connection.commit()

def addLoss(Year, LossDate, LossReason, UserID): # Add loss to user attempt
    with _cursor() as cur:
        cur.execute(
            "UPDATE attempts SET Lost = TRUE, LossDate = ?, LossReason = ? WHERE UserID = ? AND YearID = ?", 
            (LossDate, LossReason, UserID, Year)
        )
        cur.connection.commit()

def getLoss(userID): # Get loss from user ID
    with _cursor() as cur:
        cur.execute(
            "SELECT Lost, LossDate, LossReason FROM attempts WHERE UserID = ?", 
            (userID,)
        )
        return cur.fetchone()
        
def closeConnection(): # Close connection
    pool.close()
