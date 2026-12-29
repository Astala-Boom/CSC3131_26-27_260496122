"""Flask web application for the Romeo music and playlist project.

This module connects the SQLite account and playlist data with Spotify and
Discogs APIs, exposes the public routes, and renders the Jinja templates.
"""

from flask import Flask, render_template, redirect, url_for, flash, request, session
from dotenv import load_dotenv
from spotipy.oauth2 import SpotifyClientCredentials, SpotifyOAuth
from spotipy.cache_handler import MemoryCacheHandler

# from pythonjsonlogger import jsonlogger
from database_manager import add_user, db_connection
from werkzeug.security import check_password_hash
import spotipy
import logging
import os
import re
import requests
import sqlite3
from urllib.parse import urlencode
from database_manager import create_db

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")

# Load external service credentials and application settings.
CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID")
CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET")
REDIRECT_URI = os.getenv("REDIRECT_URI")
SCOPE = "playlist-read-private playlist-read-collaborative"
PAGE_SIZE = 25

# Use client credentials for public Spotify catalog requests.
auth_manager = SpotifyClientCredentials(
    client_id=CLIENT_ID, client_secret=CLIENT_SECRET
)
sp = spotipy.Spotify(auth_manager=auth_manager)

create_db()


def spotify_oauth():
    """Create a new Spotify OAuth manager for a user-authorized session."""
    return SpotifyOAuth(
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        redirect_uri=REDIRECT_URI,
        scope=SCOPE,
        cache_handler=MemoryCacheHandler(),
        show_dialog=True,
    )


def user_spotify():
    """Return a user-authenticated Spotify client, refreshing its token if needed."""
    token_info = session.get("spotify_token")
    if not token_info:
        return None

    oauth = spotify_oauth()
    if oauth.is_token_expired(token_info):
        token_info = oauth.refresh_access_token(token_info["refresh_token"])
        session["spotify_token"] = token_info

    return spotipy.Spotify(auth=token_info["access_token"])


def discogs_releases(artist, title):
    """Search Discogs for physical releases matching an artist and track title."""
    token = os.getenv("DISCOGS_TOKEN")
    consumer_key = os.getenv("DISCOGS_CONSUMER_KEY")
    consumer_secret = os.getenv("DISCOGS_CONSUMER_SECRET")

    headers = {
        "User-Agent": "RomeoProject/1.0",
        "Accept": "application/json",
    }
    params = {
        "type": "release",
        "per_page": 50,
        "artist": artist,
        "track": title,
    }

    if token:
        params["token"] = token
    elif consumer_key and consumer_secret:
        params["key"] = consumer_key
        params["secret"] = consumer_secret

    response = requests.get(
        "https://api.discogs.com/database/search",
        headers=headers,
        params=params,
        timeout=10,
    )
    response.raise_for_status()
    results = response.json().get("results", [])

    releases = []
    for result in results:
        formats = result.get("format", [])
        if not isinstance(formats, list):
            continue
        physical_formats = [
            item for item in formats
            if any(
                physical_format in item.lower()
                for physical_format in (
                    "vinyl",
                    "cd",
                    "cassette",
                    "shellac",
                    "flexi-disc",
                    "dvd",
                    "blu-ray",
                    "sacd",
                    "minidisc",
                    "reel-to-reel",
                    "8-track",
                    "cartridge",
                    "vhs",
                    "laserdisc",
                    "betamax",
                )
            )
        ]
        if not physical_formats:
            continue
        releases.append({
            "title": result.get("title", "Unknown release"),
            "year": result.get("year"),
            "formats": physical_formats,
            "cover": result.get("cover_image"),
            "url": f"https://www.discogs.com/release/{result.get('id')}" if result.get("id") else None,
            "master_url": f"https://www.discogs.com/master/{result.get('master_id')}" if result.get("master_id") else None,
        })
    return releases


def discogs_web_search_url(artists, title):
    """Build a Discogs web-search URL for a general artist and track search."""
    query = " ".join(part for part in (artists, title) if part)
    return "https://www.discogs.com/search/?" + urlencode(
        {"q": query, "type": "release"}
    )


def spotify_resource_id(value, resource_type):
    """Extract a Spotify track or playlist ID from a URL or Spotify URI."""
    match = re.search(
        rf"(?:open\.spotify\.com/(?:intl-[a-z]{{2}}/)?{resource_type}/|"
        rf"spotify:{resource_type}:)([a-zA-Z0-9]+)",
        value,
        re.IGNORECASE,
    )
    return match.group(1) if match else None


def spotify_playlist_track(playlist_item):
    """Convert a Spotify playlist item into a template-friendly track dictionary."""
    if not playlist_item:
        return None
    track = playlist_item.get("item") or playlist_item.get("track")
    if not track:
        return None

    album = track.get("album") or {}
    images = album.get("images") or []
    artists = ", ".join(
        artist.get("name", "Unknown") for artist in track.get("artists") or []
    )
    title = track.get("name", "Unknown")
    return {
        "id": track.get("id"),
        "title": title,
        "artists": artists,
        "album": album.get("name", "Unknown"),
        "url": (track.get("external_urls") or {}).get("spotify", ""),
        "image": images[0].get("url") if images else None,
        "discogs_search_url": discogs_web_search_url(artists, title),
    }


def load_spotify_playlist(playlist_id, page=1, query="", sort_by="added"):
    """Load a playlist and optionally filter or sort all of its tracks."""
    spotify = user_spotify() or sp
    results = spotify.playlist(playlist_id)
    item_collection = results.get("items")
    if not isinstance(item_collection, dict):
        item_collection = results.get("tracks")
    if not isinstance(item_collection, dict):
        item_collection = {}
    playlist_data = {
        "id": playlist_id,
        "name": results.get("name", "Unnamed playlist"),
        "owner": results.get("owner", {}).get("display_name", "Unknown"),
        "description": results.get("description", ""),
        "total_tracks": item_collection.get("total", 0),
    }

    page = max(1, page)
    if query or sort_by != "added":
        all_tracks = []
        track_page = spotify.playlist_items(
            playlist_id,
            limit=50,
            offset=0,
            additional_types=("track",),
        )
        while track_page:
            all_tracks.extend(
                track
                for track in (
                    spotify_playlist_track(item)
                    for item in track_page.get("items", [])
                )
                if track
            )
            track_page = spotify.next(track_page) if track_page.get("next") else None

        if query:
            needle = query.casefold()
            all_tracks = [
                track for track in all_tracks
                if needle in track["title"].casefold()
                or needle in track["artists"].casefold()
                or needle in track["album"].casefold()
            ]

        sort_keys = {
            "added": None,
            "title": lambda track: track["title"].casefold(),
            "artist": lambda track: track["artists"].casefold(),
            "album": lambda track: track["album"].casefold(),
        }
        sort_key = sort_keys.get(sort_by, sort_keys["added"])
        if sort_key:
            all_tracks.sort(key=sort_key)

        track_count = len(all_tracks)
        total_pages = max(1, (track_count + PAGE_SIZE - 1) // PAGE_SIZE)
        page = min(page, total_pages)
        start = (page - 1) * PAGE_SIZE
        tracks = all_tracks[start:start + PAGE_SIZE]
        return playlist_data, tracks, track_count, page, total_pages

    track_page = spotify.playlist_items(
        playlist_id,
        limit=PAGE_SIZE,
        offset=(page - 1) * PAGE_SIZE,
        additional_types=("track",),
    )
    track_count = track_page.get("total", playlist_data["total_tracks"])
    total_pages = max(1, (track_count + PAGE_SIZE - 1) // PAGE_SIZE)
    adjusted_page = min(page, total_pages)
    if adjusted_page != page:
        page = adjusted_page
        track_page = spotify.playlist_items(
            playlist_id,
            limit=PAGE_SIZE,
            offset=(page - 1) * PAGE_SIZE,
            additional_types=("track",),
        )

    tracks = [
        track
        for track in (
            spotify_playlist_track(item)
            for item in track_page.get("items", [])
        )
        if track
    ]
    return playlist_data, tracks, track_count, page, total_pages


def get_spotify_playlists(page=None):
    """Load the connected user's Spotify playlists, with optional pagination."""
    spotify = user_spotify()
    if not spotify:
        return ([], 0) if page is not None else []

    playlists = []
    limit = PAGE_SIZE if page is not None else 50
    offset = (max(1, page) - 1) * PAGE_SIZE if page is not None else 0
    playlist_page = spotify.current_user_playlists(limit=limit, offset=offset)
    total = playlist_page.get("total", 0)
    while playlist_page:
        for item in playlist_page.get("items", []):
            if not item:
                continue
            images = item.get("images") or []
            item_collection = item.get("items")
            if not isinstance(item_collection, dict):
                item_collection = item.get("tracks")
            if not isinstance(item_collection, dict):
                item_collection = {}
            playlists.append(
                {
                    "id": item.get("id"),
                    "name": item.get("name", "Unnamed playlist"),
                    "owner": item.get("owner", {}).get("display_name", "You"),
                    "track_count": item_collection.get("total", 0),
                    "image": images[0].get("url") if images else None,
                    "url": item.get("external_urls", {}).get("spotify", ""),
                }
            )
        if page is not None:
            break
        playlist_page = (
            spotify.next(playlist_page) if playlist_page.get("next") else None
        )
    return (playlists, total) if page is not None else playlists


def get_local_playlists(user_id, page=None):
    """Fetch a user's SQLite playlists and include each playlist's track count."""
    conn = db_connection()
    try:
        query = """
            SELECT p.*, COUNT(l.trackId) AS track_count
            FROM localPlaylist p
            LEFT JOIN linkPlaylistTrack l ON l.playlistId = p.id
            WHERE p.ownerId = ?
            GROUP BY p.id
            ORDER BY p.title
        """
        params = [user_id]
        if page is not None:
            query += " LIMIT ? OFFSET ?"
            params.extend([PAGE_SIZE, (max(1, page) - 1) * PAGE_SIZE])
        return conn.execute(query, params).fetchall()
    finally:
        conn.close()


def count_local_playlists(user_id):
    """Count the local playlists owned by one user."""
    conn = db_connection()
    try:
        return conn.execute(
            "SELECT COUNT(*) AS total FROM localPlaylist WHERE ownerId = ?",
            (user_id,),
        ).fetchone()["total"]
    finally:
        conn.close()


@app.route("/")
@app.route("/home")
def home():
    """Render the application landing page."""
    return render_template("home.html")


@app.route("/favicon.ico")
def favicon():
    """Redirect the browser favicon request to the local SVG image."""
    return redirect(url_for("static", filename="images/romeo-icon.svg"))


@app.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate a local account and store its user ID in the session."""
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = db_connection()
        try:
            user = conn.execute(
                "SELECT * FROM user WHERE email = ?", (email,)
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
    """Clear the current session and return to the landing page."""
    session.clear()
    return redirect(url_for("home"))


@app.route("/spotify/disconnect", methods=["POST"])
def spotify_disconnect():
    """Remove the Spotify OAuth token from the active local session."""
    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.pop("spotify_token", None):
        flash("Spotify has been disconnected from your Romeo account.", "success")
    else:
        flash("No Spotify account is currently connected.", "info")
    return redirect(url_for("account"))


@app.route("/spotify/connect")
def spotify_connect():
    """Start Spotify OAuth after checking that the required credentials exist."""
    if "user_id" not in session:
        return redirect(url_for("login"))
    if not CLIENT_ID or not CLIENT_SECRET or not REDIRECT_URI:
        flash("Spotify OAuth is not configured. Add the Spotify keys to your .env file.", "error")
        return redirect(url_for("account"))
    return redirect(spotify_oauth().get_authorize_url())


@app.route("/callback")
def spotify_callback():
    """Exchange Spotify's authorization code for a token and save it in the session."""
    code = request.args.get("code")
    error = request.args.get("error")
    if error:
        flash(f"Spotify connection cancelled: {error}", "error")
        return redirect(url_for("account"))
    if not code:
        flash("Spotify did not return an authorization code.", "error")
        return redirect(url_for("account"))

    try:
        session["spotify_token"] = spotify_oauth().get_access_token(code)
        flash("Your Spotify account is now connected.", "success")
    except Exception as e:
        flash(f"Could not connect Spotify: {str(e)}", "error")
    return redirect(url_for("account"))


@app.route("/register", methods=["POST", "GET"])
def register():
    """Validate and create a new local user account."""
    if request.method == "POST":
        userName = request.form.get("userName", "").strip()
        firstName = request.form.get("firstName", "").strip()
        lastName = request.form.get("lastName", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        # Validate required fields and basic account constraints.
        if not userName or not email or not password:
            return render_template(
                "register.html", error="Please fill in all required fields"
            )

        if "@" not in email:
            return render_template("register.html", error="Invalid email address")

        if len(password) < 8:
            return render_template(
                "register.html", error="Password must contain at least 8 characters"
            )

        success, error = add_user(
            username=userName,
            email=email,
            first_name=firstName,
            last_name=lastName,
            password=password,
        )

        if success:
            return redirect(url_for("login"))

        return render_template("register.html", error=error)

    return render_template("register.html")


@app.route("/account")
def account():
    """Render account details and paginated local and Spotify playlists."""
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = db_connection()
    try:
        user = conn.execute(
            "SELECT * FROM user WHERE id = ?", (session["user_id"],)
        ).fetchone()
    finally:
        conn.close()

    if user is None:
        session.clear()
        return redirect(url_for("login"))

    local_total = count_local_playlists(session["user_id"])
    local_total_pages = max(1, (local_total + PAGE_SIZE - 1) // PAGE_SIZE)
    local_page = min(
        max(1, request.args.get("local_page", 1, type=int) or 1),
        local_total_pages,
    )
    local_playlists = get_local_playlists(session["user_id"], page=local_page)

    spotify_playlists = []
    spotify_total = 0
    spotify_total_pages = 1
    spotify_page = max(1, request.args.get("spotify_page", 1, type=int) or 1)
    spotify_connected = bool(session.get("spotify_token"))
    if spotify_connected:
        try:
            spotify_playlists, spotify_total = get_spotify_playlists(
                page=spotify_page
            )
            spotify_total_pages = max(
                1, (spotify_total + PAGE_SIZE - 1) // PAGE_SIZE
            )
            adjusted_page = min(spotify_page, spotify_total_pages)
            if adjusted_page != spotify_page:
                spotify_page = adjusted_page
                spotify_playlists, spotify_total = get_spotify_playlists(
                    page=spotify_page
                )
        except Exception as e:
            flash(f"Could not load Spotify playlists: {str(e)}", "error")
            spotify_playlists = []
            spotify_total = 0

    return render_template(
        "account.html",
        user=user,
        spotify_connected=spotify_connected,
        local_playlists=local_playlists,
        local_total=local_total,
        local_page=local_page,
        local_total_pages=local_total_pages,
        spotify_playlists=spotify_playlists,
        spotify_total=spotify_total,
        spotify_page=spotify_page,
        spotify_total_pages=spotify_total_pages,
    )


@app.route("/track", methods=["POST"])
def search_track():
    """Validate a submitted Spotify track link and redirect to its detail page."""
    url = request.form.get("track_url", "")

    match = re.search(
        r"(?:open\.spotify\.com/(?:intl-[a-z]{2}/)?track/|spotify:track:)([a-zA-Z0-9]+)",
        url,
    )

    if not match:
        flash("Invalid Spotify track link", "error")
        return redirect(request.referrer or url_for("home"))

    track_id = match.group(1)

    return redirect(url_for("track", track_id=track_id))


@app.route("/track/<track_id>")
def track(track_id):
    """Display Spotify metadata and matching physical releases for one track."""
    try:
        results = sp.track(track_id, market="GB")

        images = results.get("album", {}).get("images", [])
        image_url = images[0]["url"] if images else None

        track_data = {
            "id": results["id"],
            "title": results["name"],
            "artists": ", ".join(artist["name"] for artist in results["artists"]),
            "artist_names": [artist["name"] for artist in results["artists"]],
            "album": results["album"]["name"],
            "release_date": results["album"]["release_date"],
            "duration": results["duration_ms"],
            "image_url": image_url,
            "url": results["external_urls"]["spotify"],
            "isrc": results.get("external_ids", {}).get("isrc"),
        }
        track_data["discogs_search_url"] = discogs_web_search_url(
            track_data["artists"], track_data["title"]
        )
        try:
            physical_editions = discogs_releases(
                track_data["artist_names"][0]
                if track_data["artist_names"]
                else track_data["artists"],
                track_data["title"],
            )
        except requests.RequestException as e:
            physical_editions = []
            flash(f"Discogs releases could not be loaded: {str(e)}", "error")

        local_playlists = (
            get_local_playlists(session["user_id"])
            if "user_id" in session
            else []
        )
        return render_template(
            "track.html",
            track=track_data,
            physical_editions=physical_editions,
            local_playlists=local_playlists,
        )

    except Exception as e:
        flash(f"Unable to retrieve track: {str(e)}", "error")
        return redirect(request.referrer or url_for("home"))


@app.route("/playlist", methods=["POST"])
def get_foreign_playlist():
    """Validate a submitted Spotify playlist link and redirect to its view."""
    url = request.form.get("playlist_url", "").strip()
    playlist_id = spotify_resource_id(url, "playlist")
    if not playlist_id:
        return render_template("home.html", error="Spotify link not valid")

    return redirect(url_for("spotify_playlist", playlist_id=playlist_id))


@app.route("/spotify/playlist/<playlist_id>")
def spotify_playlist(playlist_id):
    """Display and paginate a Spotify playlist with search and sorting controls."""
    query = request.args.get("q", "").strip()[:100]
    sort_by = request.args.get("sort", "added")
    if sort_by not in ("added", "title", "artist", "album"):
        sort_by = "added"
    page = max(1, request.args.get("page", 1, type=int) or 1)

    try:
        playlist_data, tracks, track_count, page, total_pages = load_spotify_playlist(
            playlist_id,
            page=page,
            query=query,
            sort_by=sort_by,
        )
        return render_template(
            "playlist.html",
            playlist_data=playlist_data,
            tracks=tracks,
            type="Spotify",
            track_count=track_count,
            page=page,
            total_pages=total_pages,
            query=query,
            sort_by=sort_by,
        )
    except Exception as e:
        return render_template(
            "home.html", error=f"Cannot load the playlist: {str(e)}"
        )


@app.route("/search", methods=["GET", "POST"])
def search_catalog():
    """Search Spotify tracks and playlists or resolve a pasted Spotify resource link."""
    query = (
        request.form.get("query", "").strip()
        if request.method == "POST"
        else request.args.get("query", "").strip()
    )
    if not query:
        flash("Enter a track or playlist name or paste a Spotify link.", "error")
        return redirect(url_for("home"))

    track_id = spotify_resource_id(query, "track")
    if track_id:
        return redirect(url_for("track", track_id=track_id))

    playlist_id = spotify_resource_id(query, "playlist")
    if playlist_id:
        return redirect(url_for("spotify_playlist", playlist_id=playlist_id))

    tracks = []
    playlists = []
    try:
        spotify = user_spotify() or sp
    except Exception as e:
        flash(f"Could not connect to Spotify for search: {str(e)}", "error")
        return render_template(
            "search_results.html", query=query, tracks=tracks, playlists=playlists
        )

    try:
        track_results = spotify.search(q=query, type="track", limit=10)
        track_items = track_results.get("tracks", {}).get("items", [])
    except Exception as e:
        track_items = []
        flash(f"Could not search tracks: {str(e)}", "error")

    for item in track_items:
        if not item:
            continue
        artists = item.get("artists", [])
        images = item.get("album", {}).get("images", [])
        tracks.append(
            {
                "id": item.get("id"),
                "title": item.get("name", "Unknown"),
                "artists": ", ".join(
                    artist.get("name", "Unknown") for artist in artists
                ),
                "album": item.get("album", {}).get("name", "Unknown"),
                "image": images[0].get("url") if images else None,
                "url": item.get("external_urls", {}).get("spotify", ""),
                "discogs_search_url": discogs_web_search_url(
                    ", ".join(
                        artist.get("name", "Unknown") for artist in artists
                    ),
                    item.get("name", "Unknown"),
                ),
            }
        )

    try:
        playlist_results = spotify.search(q=query, type="playlist", limit=10)
        playlist_items = playlist_results.get("playlists", {}).get("items", [])
    except Exception as e:
        playlist_items = []
        flash(f"Could not search playlists: {str(e)}", "error")

    for item in playlist_items:
        if not item:
            continue
        images = item.get("images", [])
        playlists.append(
            {
                "id": item.get("id"),
                "name": item.get("name", "Unnamed playlist"),
                "owner": item.get("owner", {}).get("display_name", "Unknown"),
                "image": images[0].get("url") if images else None,
                "url": item.get("external_urls", {}).get("spotify", ""),
            }
        )

    if session.get("spotify_token"):
        existing_ids = {playlist["id"] for playlist in playlists}
        try:
            for playlist in get_spotify_playlists():
                if (
                    query.casefold() in playlist["name"].casefold()
                    and playlist["id"] not in existing_ids
                ):
                    playlists.append(playlist)
        except Exception as e:
            flash(f"Could not search your Spotify playlists: {str(e)}", "error")

    return render_template(
        "search_results.html", query=query, tracks=tracks, playlists=playlists
    )


@app.route("/playlists/search", methods=["GET", "POST"])
def search_playlists():
    """Forward playlist searches to the shared catalog search route."""
    query = (
        request.form.get("query", "").strip()
        if request.method == "POST"
        else request.args.get("query", "").strip()
    )
    return redirect(url_for("search_catalog", query=query))


@app.route("/local-playlists/create", methods=["POST"])
def create_local_playlist():
    """Create a SQLite playlist owned by the authenticated user."""
    if "user_id" not in session:
        return redirect(url_for("login"))
    title = request.form.get("title", "").strip()
    if not title:
        flash("Playlist name is required.", "error")
        return redirect(url_for("account"))

    conn = db_connection()
    try:
        conn.execute(
            "INSERT INTO localPlaylist (ownerId, title) VALUES (?, ?)",
            (session["user_id"], title),
        )
        conn.commit()
        flash("Local playlist created.", "success")
    finally:
        conn.close()
    return redirect(url_for("account"))


@app.route("/local-playlists/<int:playlist_id>/delete", methods=["POST"])
def delete_local_playlist(playlist_id):
    """Delete a local playlist and its track links when owned by the user."""
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = db_connection()
    try:
        conn.execute(
            "DELETE FROM linkPlaylistTrack WHERE playlistId = ?",
            (playlist_id,),
        )
        conn.execute(
            "DELETE FROM localPlaylist WHERE id = ? AND ownerId = ?",
            (playlist_id, session["user_id"]),
        )
        conn.commit()
        flash("Local playlist deleted.", "success")
    finally:
        conn.close()
    return redirect(url_for("account"))


@app.route("/local-playlists/<int:playlist_id>")
def view_local_playlist(playlist_id):
    """Show one local playlist with filtering, sorting, and pagination."""
    if "user_id" not in session:
        return redirect(url_for("login"))

    query = request.args.get("q", "").strip()[:100]
    sort_by = request.args.get("sort", "position")
    sort_columns = {
        "position": "l.position, t.title COLLATE NOCASE",
        "title": "t.title COLLATE NOCASE",
        "artist": "t.artists COLLATE NOCASE",
    }
    if sort_by not in sort_columns:
        sort_by = "position"
    page = max(1, request.args.get("page", 1, type=int) or 1)

    conn = db_connection()
    try:
        playlist = conn.execute(
            "SELECT * FROM localPlaylist WHERE id = ? AND ownerId = ?",
            (playlist_id, session["user_id"]),
        ).fetchone()
        where = "l.playlistId = ?"
        params = [playlist_id]
        if query:
            where += (
                " AND (instr(lower(t.title), lower(?)) > 0"
                " OR instr(lower(t.artists), lower(?)) > 0)"
            )
            params.extend([query, query])
        track_count = conn.execute(
            f"""
            SELECT COUNT(*) AS total
            FROM track t
            JOIN linkPlaylistTrack l ON l.trackId = t.id
            WHERE {where}
            """,
            params,
        ).fetchone()["total"]
        total_pages = max(1, (track_count + PAGE_SIZE - 1) // PAGE_SIZE)
        page = min(page, total_pages)
        tracks = conn.execute(
            f"""
            SELECT t.*, l.position
            FROM track t
            JOIN linkPlaylistTrack l ON l.trackId = t.id
            WHERE {where}
            ORDER BY {sort_columns[sort_by]}
            LIMIT ? OFFSET ?
            """,
            params + [PAGE_SIZE, (page - 1) * PAGE_SIZE],
        ).fetchall()
    finally:
        conn.close()

    if playlist is None:
        flash("Local playlist not found.", "error")
        return redirect(url_for("account"))
    return render_template(
        "local_playlist.html",
        playlist=playlist,
        tracks=tracks,
        track_count=track_count,
        page=page,
        total_pages=total_pages,
        query=query,
        sort_by=sort_by,
    )


@app.route("/local-playlists/<int:playlist_id>/tracks", methods=["POST"])
def add_track_to_local_playlist(playlist_id):
    """Resolve and add a Spotify track to an owned local playlist."""
    if "user_id" not in session:
        return redirect(url_for("login"))

    track_id = request.form.get("track_id", "").strip()
    if not track_id:
        flash("No Spotify track was selected.", "error")
        return redirect(url_for("account"))

    try:
        results = sp.track(track_id, market="GB")
        title = results["name"]
        artists = ", ".join(artist["name"] for artist in results["artists"])
        url = results["external_urls"]["spotify"]
        images = results.get("album", {}).get("images", [])
        image_url = images[0]["url"] if images else None
    except Exception as e:
        flash(f"Unable to add track: {str(e)}", "error")
        return redirect(request.referrer or url_for("account"))

    conn = db_connection()
    try:
        playlist = conn.execute(
            "SELECT id FROM localPlaylist WHERE id = ? AND ownerId = ?",
            (playlist_id, session["user_id"]),
        ).fetchone()
        if playlist is None:
            flash("Local playlist not found.", "error")
            return redirect(url_for("account"))

        existing = conn.execute(
            "SELECT id FROM track WHERE spotifyId = ?",
            (track_id,),
        ).fetchone()
        if existing:
            database_track_id = existing["id"]
        else:
            cursor = conn.execute(
                """
                INSERT INTO track (title, artists, url, image_url, spotifyId)
                VALUES (?, ?, ?, ?, ?)
                """,
                (title, artists, url, image_url, track_id),
            )
            database_track_id = cursor.lastrowid

        position = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 AS next_position "
            "FROM linkPlaylistTrack WHERE playlistId = ?",
            (playlist_id,),
        ).fetchone()["next_position"]
        try:
            conn.execute(
                """
                INSERT INTO linkPlaylistTrack (playlistId, trackId, position)
                VALUES (?, ?, ?)
                """,
                (playlist_id, database_track_id, position),
            )
            conn.commit()
            flash("Track added to the local playlist.", "success")
        except sqlite3.IntegrityError:
            flash("This track is already in the playlist.", "error")
    finally:
        conn.close()
    return redirect(url_for("view_local_playlist", playlist_id=playlist_id))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
