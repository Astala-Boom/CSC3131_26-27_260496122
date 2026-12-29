# Project Romeo (CSC3131 Newcastle University)

**The goal:**
This app will connect a Spotify playlist or song to existing physical editions of this track (CD, vinyl...)

**You should be able to:**
- Create and register into your account
- See details of each song in the playlist
- Play a selected song
- See the available physical editions of the songs in the playlist
- Go to the specified song / physical edition on Spotify or Discogs websites by clicking a link in the details of the song
- Connect your Spotify account to your Romeo account (to see your hidden playlists)

**Tools :**
- Flask (python) , because it's the only one I know how to use
- plain HTLM with Jinja , because it's the only one I know
- SQlite 
- Spotify API
- Discogs API

## Run locally with Docker

Docker builds an image from the `Dockerfile` and runs it as a container. Docker Compose starts the app, maps its port to your computer, passes in environment variables, and
keeps the SQLite database in a persistent volume.

1. Install and start Docker Desktop.
2. Create a `.env` file in the project root if you do not already have one:

   ```env
   FLASK_SECRET_KEY=replace-with-a-private-random-value
   SPOTIFY_CLIENT_ID=your-spotify-client-id
   SPOTIFY_CLIENT_SECRET=your-spotify-client-secret
   REDIRECT_URI=http://localhost:8000/callback
   DISCOGS_CONSUMER_KEY=discogs consumer_key
   DISCOGS_CONSUMER_SECRET= discogs consumer_secret
   ```

   For Spotify OAuth, add `http://localhost:8000/callback` as a redirect URI in the
   Spotify Developer Dashboard. Discogs authentication is optional for basic public
   searches, but a personal access token is recommended to raise the API rate limit.

   Keep this file private; it is excluded from the Docker image and Git.
3. From the project root, run `docker compose up --build`.
4. Open [http://localhost:8000](http://localhost:8000).
5. Press `Ctrl+C` to stop the app. Run `docker compose down` to remove its container;
   the database volume remains. `docker compose down --volumes` also deletes that data.

## Developer documentation

The Python modules, database schema, routes, configuration, and maintenance
instructions are described in [Python code documentation](docs/PYTHON_DOCUMENTATION.md).
