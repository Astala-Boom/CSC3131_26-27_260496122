from flask import Flask, render_template, request
from dotenv import load_dotenv
from spotipy.oauth2 import SpotifyClientCredentials
import spotipy
import os
import re


load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")

#Loading .env data
CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID")
CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET")
REDIRECT_URI = os.getenv("REDIRECT_URL")
SCOPE = "playlist-read-private"

auth_manager = SpotifyClientCredentials(
    client_id=CLIENT_ID,
    client_secret=CLIENT_SECRET
)
sp = spotipy.Spotify(auth_manager=auth_manager)


@app.route('/')
def index():
    return render_template('index.html')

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