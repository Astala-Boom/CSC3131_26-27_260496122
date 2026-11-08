from flask import Flask, render_template, request, session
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
def home():
    #app.logger.info("Loading home page", extra={"user_ip": request.remote_addr})             ###if connected, show user id. Currently always show the IP adress
    return render_template('home.html')

from flask import request, redirect, url_for, render_template
from werkzeug.security import check_password_hash

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = db_connection()
        try:
            user = conn.execute(
                "SELECT * FROM user WHERE email = ?",
                (email,)
            ).fetchone()
        except Exception as e:
            print(f"Could not log in: {e}")
        finally:
            conn.close()

        if user and check_password_hash(user["hashedPwd"], password):
            session["user_id"] = user["id"]
            return redirect(url_for("account"))

        return render_template("login.html", error="Invalid credentials")

    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/register", methods=["POST", "GET"])
def register():
    if request.method == "POST":
        userName = request.form.get("userName", "").strip()
        firstName = request.form.get("firstName", "").strip()
        lastName = request.form.get("lastName", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        # Vérification des champs
        if not userName or not email or not password:
            return render_template(
                "register.html",
                error="Please fill in all required fields"
            )

        if "@" not in email:
            return render_template(
                "register.html",
                error="Invalid email address"
            )

        if len(password) < 8:
            return render_template(
                "register.html",
                error="Password must contain at least 8 characters"
            )

        success, error = add_user(
            username=userName,
            email=email,
            first_name=firstName,
            last_name=lastName,
            password=password
        )

        if success:
            return redirect(url_for("login"))

        return render_template("register.html", error=error)

    return render_template("register.html")

@app.route("/account")
def account():
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = db_connection()
    try:
        user = conn.execute(
            "SELECT * FROM user WHERE id = ?",
            (session["user_id"],)
        ).fetchone()
    finally:
        conn.close()

    if user is None:
        session.clear()
        return redirect(url_for("login"))

    return render_template("account.html", user=user)

@app.route('/track')
def allTracks():
    try:
        conn = db_connection()
        values = conn.execute("SELECT * FROM track;").fetchall()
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
        return render_template("home.html", error="Spotify link not valid")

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
        return render_template("home.html", playlist_data=playlist_data)
    except Exception as e:
        return render_template("home.html", error=f"Cannot load the playlist. Error: {str(e)}")




if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)