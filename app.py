from flask import Flask, render_template, request
from dotenv import load_dotenv
from spotipy.oauth2 import SpotifyClientCredentials
from pythonjsonlogger import jsonlogger
from database_manager import add_user, add_track, db_connection
import spotipy
import sqlite3
import logging
import os
import re


load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")

#Loading .env data
CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID")
CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET")
REDIRECT_URI = os.getenv("REDIRECT_URI")
SCOPE = "playlist-read-private"

#Spotipy management
auth_manager = SpotifyClientCredentials(
    client_id=CLIENT_ID,
    client_secret=CLIENT_SECRET
)
sp = spotipy.Spotify(auth_manager=auth_manager)


#Logging to json managmenent
#for handler in app.logger.handlers[:]:
#    app.logger.removeHandler(handler)
#logHandler = logging.StreamHandler()
#formatter = jsonlogger.JsonFormatter('%(asctime)s %(name)s %(levelname)s %(message)s')
#logHandler.setFormatter(formatter)
#
#app.logger.addHandler(logHandler)
#app.logger.setLevel(logging.INFO)

@app.route('/')
@app.route('/home')
def index():
    #app.logger.info("Loading home page", extra={"user_ip": request.remote_addr})             ###if connected, show user id. Currently always show the IP adress
    return render_template('index.html')

@app.route('/track')
def allTracks():
    try:
        conn = db_connection()
        values = conn.execute("SELECT title, artists, genres, url FROM track;").fetchall()
        return render_template('allTracks.html', allTracksData=values)
    except Exception as e:
        print(f"Error while loading the tracks: {e}")
    finally:
        conn.close()


@app.route('/track/<int:track_id>')
def trackSearch(track_id):
    conn = db_connection()
    values = conn.execute("SELECT * FROM track WHERE id= ? ;", (track_id,)).fetchone()
    conn.close()
    return render_template('trackSearch.html', track_data=values)


@app.route('/playlist', methods=['POST'])
def get_playlist():
    url = request.form.get('playlist_url', '')
    match = re.search(r"playlist/([a-zA-Z0-9]+)", url)

    if not match:
        return render_template("index.html", error="Spotify link not valid")

    playlist_id = match.group(1)

    try:
        results = sp.playlist(playlist_id)

        track_info = results.get('tracks', {})
        total_tracks = track_info.get('total', 0) if isinstance(track_info, dict) else 0
        
        playlist_data = {
            "name": results.get('name', 'Unnamed playlist'),
            "owner": results.get('owner', {}).get('display_name', 'Unknown') if results.get('owner') else 'Unknown',
            "total_tracks": total_tracks,
            "description": results.get('description', 'No description')
        }
        return render_template("index.html", playlist_data=playlist_data)
    except Exception as e:
        return render_template("index.html", error=f"Cannot load the playlist. Error: {str(e)}")




if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)