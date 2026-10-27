import sqlite3
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_DIR = os.path.join(BASE_DIR, "instance")
DB_TRACK_PATH = os.path.join(DB_DIR, "Track.sqlite")


conn = sqlite3.connect(DB_TRACK_PATH)

cursor = conn.cursor()

query = """ CREATE TABLE track (
    id integer PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    artists TEXT NOT NULL,
    genre VARCHAR(255),
    spotify_url VARCHAR(255) NOT NULL
)"""

cursor.execute(query)