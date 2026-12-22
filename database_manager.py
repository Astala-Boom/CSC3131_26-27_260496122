import sqlite3
import os
from typing import Literal
from werkzeug.security import generate_password_hash


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_DIR = os.path.join(BASE_DIR, "instance")
DB_PATH = os.path.join(DB_DIR, "database.sqlite")


def db_connection():
    os.makedirs(DB_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


#Creates the SQLite database.
def create_db():
    creation_querries = ["""
        CREATE TABLE IF NOT EXISTS user (
        id INTEGER PRIMARY KEY,
        userName VARCHAR(255) NOT NULL,
        firstName VARCHAR(255),
        lastName VARCHAR(255),
        email VARCHAR(255) NOT NULL UNIQUE,
        hashedPwd VARCHAR(255) NOT NULL,
        role VARCHAR(255) NOT NULL DEFAULT 'client',
        CHECK (role IN ('client', 'admin')));""",
        """
        CREATE TABLE IF NOT EXISTS localPlaylist (
        id INTEGER PRIMARY KEY,
        ownerId INTEGER,
        title VARCHAR(255) NOT NULL,
        url VARCHAR(255),
        FOREIGN KEY (ownerId) REFERENCES user(id));""",
        """
        CREATE TABLE IF NOT EXISTS foreignPlaylist (
        id INTEGER PRIMARY KEY,
        title VARCHAR(255),
        owner VARCHAR(255),
        url VARCHAR(255) NOT NULL);""",
        """
        CREATE TABLE IF NOT EXISTS track (
        id INTEGER PRIMARY KEY,
        title VARCHAR(255) NOT NULL,
        artists TEXT NOT NULL,
        genres VARCHAR(255),
        url VARCHAR(255) NOT NULL,
        image_url VARCHAR(255));""",

        """
        CREATE TABLE IF NOT EXISTS linkPlaylistTrack (
        playlistId INTEGER NOT NULL,
        trackId INTEGER NOT NULL,
        position INTEGER,
        PRIMARY KEY (playlistId, trackId),
        FOREIGN KEY (playlistId) REFERENCES localPlaylist(id),
        FOREIGN KEY (trackId) REFERENCES track(id));""",
        """
        CREATE TABLE IF NOT EXISTS linkForeignPlaylistUser (
        playlistId INTEGER NOT NULL,
        userId INTEGER NOT NULL,
        PRIMARY KEY (playlistId, userId),
        FOREIGN KEY (playlistId) REFERENCES foreignPlaylist(id),
        FOREIGN KEY (userId) REFERENCES user(id));"""
    ]
    conn = db_connection()
    for querry in creation_querries:
        try:
            conn.execute(querry)
        except Exception as e:
            print(f"Could not create table: {e}")
    conn.commit()
    conn.close()

    migrate_db()


def migrate_db():
    conn = db_connection()
    try:
        columns = conn.execute("PRAGMA table_info(track)").fetchall()
        if "spotifyId" not in {column["name"] for column in columns}:
            conn.execute("ALTER TABLE track ADD COLUMN spotifyId VARCHAR(255)")
        conn.commit()
    finally:
        conn.close()

def add_user(
    username: str,
    email: str,
    password: str,
    first_name: str | None = None,
    last_name: str | None = None,
    role: Literal["client", "admin"] = "client"
):
    if role not in ("client", "admin"):
        return False, "Invalid role"
    conn = None
    try:
        conn = db_connection()
        conn.execute("""
            INSERT INTO user (userName, firstName, lastName, email, hashedPwd, role)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            username,
            first_name,
            last_name,
            email,
            generate_password_hash(password),
            role
        ))
        conn.commit()
        return True, None

    except sqlite3.IntegrityError:
        return False, "This email is already registered"

    except sqlite3.Error as e:
        print(f"Database error: {e}")
        return False, "A database error occurred"

    finally:
        if conn is not None:
            conn.close()

#Artists and Genres must be seperated by semicolumns:  <artist1>;<artist2>;<...>;<artistN>
def add_track(
    title: str,
    artists: str,
    url: str,
    genres: str | None = None,
    image_url: str | None = None):
    try:
        conn = db_connection()
        conn.execute("""
        INSERT INTO track (title, artists, genres, url, image_url)
        VALUES (?, ?, ?, ?, ?);""",
        (title, artists, genres, url, image_url))
        conn.commit()
    except Exception as e:
        print(f"Could not add track: {e}")
    finally:
        conn.close()

#Testing the BD
#create_db()
#add_user(username="Owner_260496122", first_name="Basile", last_name="Guémené", email="B.Guemene2@newcastle.ac.uk", password="azerty123", role='admin')
#add_track(title="Move as One (Official Thunderdome 2025 Anthem)", artists="Nosferatu;The Playah", genres="Hardcore;Hardstyle", url="https://open.spotify.com/track/3uljsRfJgrU0WnAbKXOQdZ?si=1bff751f158c449e")
#add_track(title="Loverdose", artists="Wanbs", url="https://open.spotify.com/track/6gb9RppaNsLof48ZTSYxhv?si=68c68cf416d6477e")
#add_track(title="I Could Be The One (Avicii Vs. Nicky Romero - Radio Edit)", artists="Avicii;Nicky Romero", genres="progressive-house;electro-house;dance-pop",url="https://open.spotify.com/track/1sh6lL6cmlcwhqZKGiKBua?si=25d3453b37e64e59")
#add_track(title="Liquor and Cigarettes (feat. ArrDee)", artists="Chase & Status;Hedex;ArrDee", genres="Drum&Bass;JumpUp", url="https://open.spotify.com/track/5etN0BsaiQlp0D6ltU4BX7?si=aad1597e82be41fa")
