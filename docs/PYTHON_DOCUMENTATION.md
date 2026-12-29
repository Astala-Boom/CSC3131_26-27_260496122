# Python Code Documentation

## Overview

Romeo is a Flask web application that combines Spotify music data, Discogs
physical-release searches, and local SQLite playlists. It runs on Python 3.13
and uses Jinja templates for server-rendered HTML.

The application has two Python modules:

- `app.py`: Flask configuration, Spotify and Discogs integrations, web routes,
  pagination, search, authentication sessions, and Jinja rendering.
- `database_manager.py`: SQLite connection management, table creation,
  migrations, and account/track database helpers.

## Runtime flow

1. `app.py` loads environment variables with `python-dotenv`.
2. `create_db()` creates the SQLite tables and runs `migrate_db()`.
3. Flask registers routes in `app.py`.
4. Routes read form or query parameters, call Spotify/Discogs or SQLite, and
   render a template or redirect the browser.
5. Account and Spotify authentication values are stored in the Flask session.

## Project structure

```text
app.py                 Flask application and HTTP routes
database_manager.py    SQLite setup and database helpers
templates/             Jinja HTML templates
static/styles/         CSS styles
static/images/         Logos and application icons
instance/              SQLite database directory
compose.yaml           Docker Compose service configuration
Dockerfile             Python application container
requirements.txt       Python dependencies
.env                   Private local environment variables
.env.exemple           Environment variable template
```

## Environment variables

| Variable | Purpose |
| --- | --- |
| `FLASK_SECRET_KEY` | Signs Flask session cookies and flash data. |
| `SPOTIFY_CLIENT_ID` | Spotify application client ID. |
| `SPOTIFY_CLIENT_SECRET` | Spotify application client secret. |
| `REDIRECT_URI` | Spotify OAuth callback URL. |
| `DISCOGS_CONSUMER_KEY` | Optional Discogs authenticated-search key. |
| `DISCOGS_CONSUMER_SECRET` | Optional Discogs authenticated-search secret. |
| `DISCOGS_TOKEN` | Optional personal Discogs access token. |

Create `.env` from `.env.exemple`. Never commit real credentials or use secrets
directly in Python source code.

## Database

The SQLite file is stored at `instance/database.sqlite`. A connection enables
foreign keys and returns `sqlite3.Row` objects, so columns can be accessed by
name.

### Tables

| Table | Purpose |
| --- | --- |
| `user` | Registered accounts, password hashes, names, email, and role. |
| `localPlaylist` | Playlists created by an application user. |
| `foreignPlaylist` | External playlist metadata. |
| `track` | Track metadata, image, Spotify ID, and external URL. |
| `linkPlaylistTrack` | Links local playlists to tracks and stores a position. |
| `linkForeignPlaylistUser` | Links external playlists to users. |

The `track` table may receive a `spotifyId` column through `migrate_db()`.
Database updates should use parameterized SQL values rather than string
formatting to prevent SQL injection.

## `database_manager.py`

### `db_connection()`

Creates the `instance` directory if needed, opens `database.sqlite`, enables
foreign-key constraints, and configures named row access.

### `create_db()`

Creates all required tables with `CREATE TABLE IF NOT EXISTS`, commits the
schema, closes the connection, and invokes `migrate_db()`.

### `migrate_db()`

Checks the `track` table and adds `spotifyId` when it is absent. This migration
preserves existing data.

### `add_user(username, email, password, first_name=None, last_name=None, role="client")`

Validates the role, hashes the password with Werkzeug, and inserts a user.
Returns `(True, None)` on success or `(False, message)` for an invalid role,
duplicate email, or database error.

### `add_track(title, artists, url, genres=None, image_url=None)`

Adds a track row. Artist and genre names are semicolon-separated by convention.

## `app.py`

### Configuration and clients

`load_dotenv()` reads `.env`. Spotify public catalog access uses
`SpotifyClientCredentials`, while account-specific access uses
`SpotifyOAuth` and a token stored in the Flask session.

The `MemoryCacheHandler` keeps OAuth tokens inside the session rather than on
disk. `PAGE_SIZE` controls the number of records displayed per page.

### Helper functions

| Function | Responsibility |
| --- | --- |
| `spotify_oauth()` | Builds a Spotify OAuth manager. |
| `user_spotify()` | Returns a user-authenticated client and refreshes expired tokens. |
| `discogs_releases(artist, title)` | Searches Discogs for physical release formats. |
| `discogs_web_search_url(artists, title)` | Builds a general Discogs web-search URL. |
| `spotify_resource_id(value, resource_type)` | Extracts a track or playlist ID from a URL or URI. |
| `spotify_playlist_track(playlist_item)` | Converts Spotify API data into a template dictionary. |
| `load_spotify_playlist(...)` | Loads, filters, sorts, and paginates Spotify tracks. |
| `get_spotify_playlists(page=None)` | Loads the user's Spotify playlists. |
| `get_local_playlists(user_id, page=None)` | Loads local playlists and track counts. |
| `count_local_playlists(user_id)` | Counts playlists owned by one user. |

### HTTP routes

| Method(s) | Route | Purpose |
| --- | --- | --- |
| GET | `/`, `/home` | Render the home page. |
| GET | `/favicon.ico` | Redirect to the application icon. |
| GET, POST | `/login` | Authenticate a local account. |
| GET | `/logout` | Clear the Flask session. |
| POST | `/spotify/disconnect` | Remove the Spotify token from the session. |
| GET | `/spotify/connect` | Start Spotify OAuth. |
| GET | `/callback` | Receive the Spotify OAuth callback. |
| GET, POST | `/register` | Create a local account. |
| GET | `/account` | Display account and playlist information. |
| POST | `/track` | Resolve a Spotify track link. |
| GET | `/track/<track_id>` | Display track details and Discogs editions. |
| POST | `/playlist` | Resolve a Spotify playlist link. |
| GET | `/spotify/playlist/<playlist_id>` | Display a Spotify playlist. |
| GET, POST | `/search` | Search Spotify tracks and playlists. |
| GET, POST | `/playlists/search` | Forward playlist search input. |
| POST | `/local-playlists/create` | Create a local playlist. |
| POST | `/local-playlists/<playlist_id>/delete` | Delete an owned local playlist. |
| GET | `/local-playlists/<playlist_id>` | Display an owned local playlist. |
| POST | `/local-playlists/<playlist_id>/tracks` | Add a Spotify track to a local playlist. |

## Request and session data

- Form values are read with `request.form`.
- URL query values are read with `request.args`.
- The current local account is identified by `session["user_id"]`.
- The connected Spotify token is stored in `session["spotify_token"]`.
- Routes that change data or require authentication should use a session check
  and verify ownership before modifying a playlist.
- User-facing messages use `flash()` and are rendered by the base template.

## Adding or changing a route

1. Define a function in `app.py`.
2. Add `@app.route(...)` with the allowed HTTP methods.
3. Validate form, query, and session input.
4. Use `db_connection()` for SQLite operations and always close connections.
5. Use parameterized SQL placeholders for dynamic values.
6. Render a template or use `redirect(url_for(...))`.
7. Add the route description and method to this document.

Example:

```python
@app.route("/example", methods=["GET", "POST"])
def example():
    """Describe one action briefly."""
    if "user_id" not in session:
        return redirect(url_for("login"))
    return render_template("example.html")
```

## Local development

Using a virtual environment:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
flask --app app run --host=0.0.0.0 --port=8000 --debug
```

Before running, copy `.env.exemple` to `.env` and replace the placeholder values.
Open `http://localhost:8000`.

Using Docker:

```powershell
docker compose up --build
```

## Syntax and maintenance checks

Compile Python files without generating bytecode:

```powershell
python -B -m py_compile app.py database_manager.py
```

Flask route inventory:

```powershell
flask --app app routes
```

SQLite database inspection:

```powershell
sqlite3 instance/database.sqlite ".tables"
```

The repository currently has no dedicated Python test suite. Before delivering
changes, at minimum test login, registration, track search, Spotify OAuth,
playlist creation, track insertion, deletion, pagination, and API error cases.
