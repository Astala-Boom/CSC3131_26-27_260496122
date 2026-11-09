from flask import Flask, render_template, redirect, url_for, flash, request, session
from dotenv import load_dotenv
from spotipy.oauth2 import SpotifyClientCredentials
#from pythonjsonlogger import jsonlogger
from database_manager import add_user, db_connection
from werkzeug.security import check_password_hash
import spotipy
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


@app.route('/track', methods=['POST'])
def search_track():
    url = request.form.get('track_url', '')

    match = re.search(
        r"(?:open\.spotify\.com/track/|spotify:track:)([a-zA-Z0-9]+)",
        url
    )

    if not match:
        flash("Invalid Spotify track link", "error")
        return redirect(request.referrer or url_for('home'))
    
    track_id = match.group(1)

    return redirect(url_for('track', track_id=track_id))


@app.route('/track/<track_id>')
def track(track_id):
    try:
        results = sp.track(track_id, market="GB")

        images = results.get("album", {}).get("images", [])
        image_url = images[0]["url"] if images else None

        track_data = {
            "id": results["id"],
            "title": results["name"],
            "artists": ", ".join(
                artist["name"] for artist in results["artists"]
            ),
            "album": results["album"]["name"],
            "release_date": results["album"]["release_date"],
            "duration": results["duration_ms"],
            "image_url": image_url,
            "url": results["external_urls"]["spotify"],
            "isrc": results.get("external_ids", {}).get("isrc")
        }

        return render_template("track.html", track=track_data)

    except Exception as e:
        flash(f"Unable to retrieve track: {str(e)}", "error")
        return redirect(request.referrer or url_for('home'))


@app.route('/playlist', methods=['POST'])
def get_foreign_playlist():
    url = request.form.get('playlist_url', '').strip()
    match = re.search(r"playlist/([a-zA-Z0-9]+)", url)

    if not match:
        return render_template("home.html", error="Spotify link not valid")

    playlist_id = match.group(1)

    try:
        # Get general data
        results = sp.playlist(playlist_id)

        playlist_data = {
            "id": playlist_id,
            "name": results.get('name', 'Unnamed playlist'),
            "owner": results.get('owner', {}).get('display_name', 'Unknown'),
            "description": results.get('description', ''),
            "total_tracks": results.get('tracks', {}).get('total', 0)
        }

        # Get tracks
        tracks = []
        track_page = sp.playlist_tracks(playlist_id)

        while track_page:
            for item in track_page.get('items', []):
                track = item.get('track')

                # if available
                if not track:
                    continue

                tracks.append({
                    "title": track.get('name', 'Unknown'),
                    "artists": ", ".join(
                        artist['name'] for artist in track.get('artists', [])
                    ),
                    "album": track.get('album', {}).get('name', 'Unknown'),
                    "url": track.get('external_urls', {}).get('spotify', ''),
                    "image": (
                        track.get('album', {}).get('images', [{}])[0].get('url')
                        if track.get('album', {}).get('images')
                        else None
                    )
                })

            # get the other pages if there are any
            track_page = sp.next(track_page) if track_page.get('next') else None

        return render_template(
            "playlist.html",
            playlist_data=playlist_data,
            tracks=tracks,
            type='Spotify'
        )

    except Exception as e:
        return render_template(
            "home.html",
            error=f"Cannot load the playlist. Error: {str(e)}"
        )



if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)