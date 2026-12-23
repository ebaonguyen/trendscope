# TrendScope

**Spots emerging trends in consumer products, memes and video formats, food, hobbies, video games, and movies/TV/music/podcasts/anime/books (think Labubu, squishies, magnetic keyboard switches, Dubai chocolate, the Roblox "in this town" format, the next breakout indie game) before they peak.**

An end-to-end data engineering + ML project built only on free tools that are standard in industry:

| Layer | Tool |
|---|---|
| Orchestration | **Dagster** (software-defined assets, schedules, asset checks) |
| Transformation | **dbt-core** on **DuckDB** (staging → intermediate → marts, with data tests) |
| Storage | **Parquet** landing zone + DuckDB warehouse (optional: MotherDuck free tier) |
| ML | **scikit-learn** (TF-IDF + agglomerative clustering), tracked in **MLflow** |
| Dashboards | **Streamlit** (public, auto-updating) + **Apache Superset** (BI, local via Docker) |
| Scheduling / CI | **GitHub Actions** (daily cron, ruff, pytest, end-to-end test) |
| Packaging | **Docker** / Docker Compose |

```
 Reddit ─┐                                  dbt (DuckDB)                                    ML (Dagster assets)
 Bluesky ┤   Dagster ingest assets   ┌──────────────────────────────────────────────┐   ┌───────────────────────────┐
 YouTube ┤ ──► data/raw/<src>/*.parquet ─► stg_posts ─► int_post_terms (py) ─► int_term_daily ┐   │ trend_scores              │
 HN/Wiki ┤                           │  stg_wiki_pageviews ───────────────────────────┼─► fct_term_signals ─► leaderboard (+MLflow) │──► Streamlit
 GTrends ┤                           │  stg_gtrends, stg_gdelt_news ──────────────────┤   │ wiki_breakouts            │──► Superset
 Steam   ┤                           │  int_game_signals (Steam players + charts, ────┤   │ games_movers, top Shorts  │
 Twitch  ┤                           │     Twitch viewers, Roblox players)            │   │ memes_now, charts_now     │
 Roblox  ┤                           │  int_meme_signals (Imgflip templates, ─────────┤   └───────────────────────────┘
 Imgflip ┤                           │                    Mastodon hashtags)          │
 Mastodon┤                           │  int_chart_signals (TMDB, Trakt, Last.fm, ─────┘
 Charts  ┘                           │    Apple, AniList, Open Library, Google Trending now)
                                     └──────────────── dbt tests = Dagster asset checks ┘
```

---

## Quick start (VS Code terminal)

Open the repo in VS Code, then open a terminal with **Ctrl+`** (backtick). Run these from the repo root.

### 1. Clone and set up

macOS / Linux:
```bash
git clone https://github.com/ebaonguyen/trendscope.git
cd trendscope
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd dbt && dbt parse && cd ..
```

Windows (PowerShell):
```powershell
git clone https://github.com/ebaonguyen/trendscope.git
cd trendscope
py -m venv .venv
.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
cd dbt; dbt parse; cd ..
```

Then in VS Code: **Ctrl+Shift+P → "Python: Select Interpreter" → `.venv`**, so new terminals activate it automatically.

### 2. Add API keys (optional)

```bash
cp .env.example .env        # Windows: copy .env.example .env
```
Fill in whatever you have (steps in [Set up the API keys](#set-up-the-api-keys)). Hacker News, Wikipedia, Google Trends, GDELT, Steam, Roblox, Imgflip, Mastodon, Bluesky trending topics and Polymarket need no keys. To load `.env` into your shell:
```bash
set -a; source .env; set +a                                   # macOS / Linux
Get-Content .env | % { if ($_ -match '^(\w+)=(.+)$') { Set-Item "env:$($matches[1])" $matches[2] } }   # PowerShell
```

### 3. Run it

| What | Command | Opens |
|---|---|---|
| Dagster UI (lineage graph, run assets, schedules) | `dagster dev -m trendscope.definitions` | http://localhost:3000 |
| Run the whole pipeline from the terminal | `dagster job execute -m trendscope.definitions -j daily_refresh` | |
| Only ingest (call the APIs) | `dagster job execute -m trendscope.definitions -j ingest_only` | |
| dbt + ML on data you already have (no API calls) | `dagster job execute -m trendscope.definitions -j transform_and_score` | |
| Only dbt models + tests | `cd dbt && dbt build` | |
| Only the ML step | `dagster job execute -m trendscope.definitions -j score_only` | |
| One asset, e.g. one source | `dagster asset materialize -m trendscope.definitions --select raw/hn_posts` | |
| dbt docs + lineage | `cd dbt && dbt docs generate && dbt docs serve --port 8080` | http://localhost:8080 |
| MLflow experiment tracking | `mlflow ui --backend-store-uri sqlite:///data/mlflow.db --port 5000` | http://localhost:5000 |
| Streamlit dashboard | `streamlit run app/streamlit_app.py` | http://localhost:8501 |
| Tests | `pytest -q` | |
| Lint | `ruff check .` (auto-fix: `ruff check . --fix`) | |

> **Windows:** these commands work the same in PowerShell, cmd and bash. Avoid `*` in `--select` on Windows: Dagster's CLI expands it into file names even inside quotes, which gives "Got unexpected extra arguments". Use the named jobs above instead.

Shortcuts:
- **Makefile** (macOS/Linux, or Windows with Git Bash/WSL): `make setup`, `make dev`, `make run`, `make ml`, `make transform`, `make test`, `make lint`, `make mlflow`, `make dashboard`, `make dbt-docs`, `make demo`, `make up`.
- **VS Code tasks**: **Ctrl+Shift+P → "Tasks: Run Task"** lists the same commands (from `.vscode/tasks.json`).

### 4. Try it offline with synthetic data

Plants four fake trends so you can see the full pipeline without hitting any API. It writes to a scratch folder, never to `data/`.

macOS / Linux:
```bash
export TRENDSCOPE_ROOT=/tmp/trendscope-demo TRENDSCOPE_DATA=/tmp/trendscope-demo/data
python scripts/seed_demo.py
(cd dbt && dbt parse --quiet)                # dbt bakes the data path into its manifest
dagster job execute -m trendscope.definitions -j transform_and_score
streamlit run app/streamlit_app.py
unset TRENDSCOPE_ROOT TRENDSCOPE_DATA && (cd dbt && dbt parse --quiet)   # back to real data
```

Windows (PowerShell):
```powershell
$env:TRENDSCOPE_ROOT="$env:TEMP\trendscope-demo"; $env:TRENDSCOPE_DATA="$env:TEMP\trendscope-demo\data"
python scripts/seed_demo.py
cd dbt; dbt parse --quiet; cd ..             # dbt bakes the data path into its manifest
dagster job execute -m trendscope.definitions -j transform_and_score
streamlit run app/streamlit_app.py
Remove-Item env:TRENDSCOPE_ROOT, env:TRENDSCOPE_DATA; cd dbt; dbt parse --quiet; cd ..   # back to real data
```

### 5. Everything in Docker (Dagster + Streamlit + Superset)

Needs Docker Desktop.
```bash
docker compose up --build -d      # start
docker compose logs -f dagster    # follow logs
docker compose down               # stop
```
- Dagster: http://localhost:3000 (the daily schedule runs while it's up)
- Streamlit: http://localhost:8501
- Superset: http://localhost:8088, log in with `admin` / `admin`. A **TrendScope warehouse** connection is created for you; build charts on `fct_term_signals`, `int_term_daily` or `stg_posts` in **SQL Lab** or **Charts**. DuckDB allows one writer at a time, so Superset queries can fail for a few seconds while a pipeline run is writing.

---

## How it works

| Stage | What happens | Code |
|---|---|---|
| **Ingest** | One Dagster asset per source: Reddit (subreddits per category), Bluesky and YouTube Shorts (search queries per category, plus YouTube's US trending chart), Steam (concurrent players for the top 100 games, top sellers, new releases, plus current players for popular new releases, top sellers and recently seen games), Twitch (top 50 games by live viewers), Roblox (live players, visits and creation date for the roblox.com charts, including up-and-coming, plus a 21-day watchlist), Imgflip (top ~100 meme templates), Mastodon (trending hashtags), daily charts (Apple Music/Podcasts/App Store, AniList anime, Open Library books, Google Trending now searches, TMDB movies/TV, Trakt watchers, Last.fm music; society/news: Bluesky trending topics, Mastodon news links, Polymarket, NYT most viewed), Hacker News (Algolia API), Wikipedia (watchlist pageviews + daily top 1000), Google Trends (`pytrends`), GDELT (news articles per day for watchlist terms, DOC 2.0 API). Each is best-effort: an outage logs a warning and lands 0 rows instead of failing the run. First run backfills ~45 days of HN, 90 days of Wikipedia and GDELT, and 7 days of Mastodon. | `trendscope/ingest/`, `trendscope/definitions.py` |
| **Land** | One small Parquet file per source per day under `data/raw/`, committed to git. | `trendscope/storage.py` |
| **Transform** | dbt de-duplicates posts, tokenizes them into unigrams + bigrams, plus 3-4 word phrases for the memes_formats category (a dbt **Python model**, see [Memes and formats](#memes-and-formats)), computes each term's daily mentions per 1,000 posts and how fast the YouTube Shorts mentioning it gain views (`int_youtube_term_velocity`, from daily view snapshots). Steam players, Twitch viewers, Steam chart positions and Roblox players become daily signals for the games category (`int_game_signals`); Imgflip template chart positions and Mastodon hashtag usage do the same for memes_formats (`int_meme_signals`); chart positions and metrics become signals for media, apps and trending searches (`int_chart_signals`). Everything is unioned into `fct_term_signals`. dbt tests (unique, not null, accepted values, grain, range) show up in Dagster as **asset checks**. | `dbt/models/` |
| **Score** | For each term and source: last 3 days vs the 28 before (only days the source actually collected). **velocity** (log2 growth), **z-score** against the term's own noise, **acceleration**, **novelty**, **cooling** (latest day gave back over half the rise). These blend into an `emergence_score`, boosted when several sources agree (spelling variants like "labubus" / "#labubu" count as one term). Post-based terms must also pass a **G2 log-likelihood** test on counts, so a few posts in a small sample can't make a trend, and fragments of one phrase are merged into one row. | `trendscope/ml/scoring.py` |
| **Rising games** | `games_rising` ranks smaller Steam games and Roblox experiences by player growth over the last week (score = log2(1 + growth) x log10(players)). Games that already had a big player base (20k Steam / 50k Roblox) are left out unless they're new (released within 60 days), so breakouts show and the giants don't. Thresholds are under `games.rising` in `config/sources.yaml`. | `trendscope/ml/games_rising.py` |
| **Label** | Each leaderboard term gets a **format** and an **evidence** type. Chain posts ("If you see this, drop a plushie", the same first line from 5+ Bluesky accounts) move to the memes_internet category with format `chain_post`, so a product word inside a viral chain never counts as product popularity. **evidence** is `demand` (people searching, reading, playing or listening: Google Trends, Wikipedia, Steam/Twitch/Roblox, charts), `buzz only` (social mentions) or `demand + buzz`. | `trendscope/features.py`, `trendscope/ml/scoring.py` |
| **Backtest** | `python -m trendscope.ml.backtest --days 21` replays past days with only the data known then and reports board size, how many flags held their rise a week later, and precision on terms you marked in the review log. Run it before and after changing scoring or filters. | `trendscope/ml/backtest.py` |
| **Confirm** | Top discovered terms are checked on Google Trends (`gt_confirmed`). | `trendscope/ml/score.py` |
| **Scope** | Separates Roblox-native trends (title formats like "Steal a ...", copycat waves, platform-only games) from broader trends Roblox adopted and cross-platform ones. Topics come from Roblox titles and the leaderboard; evidence is counted per independent platform family, with posts about Roblox, copy-pasted texts, everyday words and same-name-different-meaning matches left out. Three 0-100 scores: Roblox momentum, cultural momentum (never fed by Roblox) and Roblox adoption. Runs after the leaderboard and never changes it; shown on the *Roblox & scope* page. See [docs/trend-scope.md](docs/trend-scope.md). | `trendscope/ml/scope.py`, `app/scope_page.py` |
| **Meme candidates** | Phrases spreading across accounts and search categories, grouped into topics, each marked candidate, confirmed or rejected with the reason. Leads for a person to check, not verified memes. Separate from the leaderboard, never changes it, and not on the dashboard yet. See [docs/meme-candidates.md](docs/meme-candidates.md). | `trendscope/ml/memes.py` |
| **Cluster** | Related terms (e.g. "labubu", "pop mart", "blind box") are grouped into topics: TF-IDF of the posts that mention each term → agglomerative clustering on cosine distance. | `trendscope/ml/clustering.py` |
| **Track** | Each run logs parameters, metrics (series scored, top score, topics) and the leaderboard to MLflow (`data/mlflow.db`). | `trendscope/ml/score.py` |
| **Serve** | Marts exported to `data/marts/*.parquet` for Streamlit (filter by category and source, per-term charts, example posts from each source, games on the rise, fastest-growing Shorts); Superset queries the DuckDB warehouse directly. | `app/streamlit_app.py`, `docker-compose.yml` |

Change categories, subreddits, Bluesky queries, Wikipedia articles, Google Trends seeds, GDELT news terms or detection windows in **`config/sources.yaml`**.

### Memes and formats

The `memes_formats` category tracks catchphrases and video formats, such as the Roblox "in this town" format, which plain word counts miss because they're mostly stopwords.

* **Phrase mode:** the category has `phrases: true` in `config/sources.yaml`, so its YouTube Shorts titles and tags (and its Bluesky and Reddit posts) also count every 3-4 word phrase, stopwords included, plus short "quoted phrases". Phrases never cross a tag, hashtag or punctuation boundary. A phrase is flagged once the number of distinct channels using it jumps, like any other term, and the leaderboard prefers it over its parts ("in this town" over "town").
* **Allowlist:** `config/phrases.txt` lists catchphrases to always track, in every category (e.g. "6 7", "in this town"). They skip the blocklist, search-word and common-word filters, but still need real growth and enough distinct accounts.
* **Sources:** YouTube Shorts and Bluesky searches (`youtube_queries`, `bluesky_queries`), meme subreddits (only with Reddit credentials, see below), Imgflip's top templates (a template climbing or entering the chart), and Mastodon trending hashtags. Roblox experiences by live players feed the games category, since breakout Roblox games often start meme formats.
* **Dashboard:** rising phrases appear on the leaderboard under *Memes Formats* (same thresholds and 12-per-category cap as every category). The *Memes & formats* tab shows today's Imgflip and Mastodon lists from day one, and the *Games* tab shows Roblox, while those sources warm up.

### Shorts terms (titles, tags, hashtags, descriptions)

The *YouTube Shorts* tab opens with **Rising in Shorts titles, tags and descriptions**: words and phrases more creators are putting on their Shorts right now, per category (`trendscope/ml/shorts_terms.py`, mart `youtube_rising_terms`). It works from the first day of data, unlike the leaderboard.

* **Fields:** each Short's title, tags (one at a time), hashtags and cleaned description (links, emails, @handles, socials, music credits and sponsor lines removed) are kept apart in `raw/yt_video_meta`. A channel counts once per term: fully for a title, tag or hashtag, half if the term is only in its description, and at least 2 channels must use it outside descriptions. `#icecream` merges with "ice cream".
* **Filters:** the shared blocklist, search queries, everyday English words, hashtag boilerplate (`#shortsfeed`, `#viralvideo`), non-English Shorts (YouTube's language field, else a word-frequency vote), and terms not 2x more common in their category than overall. Terms found in almost the same Shorts collapse into one.
* **Rising:** once a category has a week of older uploads, a term's share of channels now (last 3 days) is compared with the 4 weeks before; under 1.5x it's steady and dropped. Until then the status is *warming up* and terms rank on channels and how fast their Shorts gain views. Settings are under `youtube_terms:` in `config/sources.yaml`.
* **Not covered:** what's said or shown inside the videos. The official API doesn't give captions or footage for other people's videos.

## Deploy (all free)

1. **Daily updates:** `.github/workflows/daily.yml` runs the `daily_refresh` job at 13:17 UTC every day and commits the new data. Run it any time from **Actions → daily-trend-run → Run workflow**.
2. **Secrets:** add each one under **Settings → Secrets and variables → Actions → New repository secret** (see [Set up the API keys](#set-up-the-api-keys) below). Every source is optional and skipped if its key is missing.
3. **Public dashboard:** at https://share.streamlit.io, deploy this repo with main file `app/streamlit_app.py`. It uses `app/requirements.txt` and re-reads the committed marts hourly.

## Set up the API keys

All free, no credit card. For local runs put them in `.env`; for the daily GitHub Action add them as repository secrets with the same names.

### Bluesky (`BSKY_HANDLE`, `BSKY_APP_PASSWORD`)
1. Create a free account at https://bsky.app (a throwaway account is fine).
2. In the app, go to **Settings → Privacy and security → App passwords → Add App Password**. Name it `trendscope` and copy the password (looks like `abcd-efgh-ijkl-mnop`). Don't use your real login password.
3. `BSKY_HANDLE` is your handle without the @, e.g. `yourname.bsky.social`.

### YouTube Shorts (`YOUTUBE_API_KEY`)
1. Go to https://console.cloud.google.com and create a project (e.g. `trendscope`). No billing account is needed.
2. **APIs & Services → Library**, search **YouTube Data API v3**, click **Enable**.
3. **APIs & Services → Credentials → Create credentials → API key**. Copy it.
4. Recommended: click the key → **API restrictions → Restrict key → YouTube Data API v3** → Save.

Each run uses about 2,100 of the 10,000 free daily quota units (19 Shorts searches at 100 units each, plus view-count lookups at 1 unit per 50 videos). Edit `youtube_queries` in `config/sources.yaml` to change the searches; the code caps a run at 40 searches. View growth per Short is in the dbt model `fct_youtube_view_growth`; titles, tags, hashtags and cleaned descriptions are in `stg_yt_video_meta`.

### Imgflip, Mastodon and Roblox (no key needed)
Work out of the box. Imgflip's `get_memes` API returns the ~100 templates captioned most in the last 30 days; Mastodon's `/api/v1/trends/tags` returns trending hashtags with a week of history (instances under `memes.mastodon` in `config/sources.yaml`, default mastodon.social); Roblox's explore API returns the roblox.com charts with live player counts (`games.roblox.sorts`). The Roblox endpoints are public but undocumented, so if Roblox changes them the source logs a warning and lands 0 rows until the parser is updated.

### Steam (no key needed)
Works out of the box. Each run records concurrent players for Steam's 100 most-played games plus the store's top sellers and new releases. Settings are under `games.steam` in `config/sources.yaml`.

### Twitch (`TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET`)
1. Log in at https://dev.twitch.tv/console (any Twitch account; turn on two-factor auth if it asks).
2. **Applications → Register Your Application**. Name: `trendscope`, OAuth Redirect URL: `http://localhost`, Category: **Analytics Tool**, Client Type: **Confidential**. Click **Create**.
3. Click **Manage** on the app: copy the **Client ID**, then **New Secret** and copy the **Client Secret**.

Each run makes 51 calls (top 50 games + their live streams); the limit is 800 per minute.

### Media, app and search charts (keyless + `TMDB_API_KEY`, `TRAKT_CLIENT_ID`, `LASTFM_API_KEY`)
Apple Music/Podcasts/App Store charts, AniList trending anime, Open Library trending books and Google "Trending now" searches (overall, plus per-category lists for entertainment, games, hobbies, food and beauty, mapped in `charts.google_categories`) work with no key. Three optional free keys add more:

**TMDB** (trending movies and TV, free for non-commercial use with attribution, which the dashboard shows)
1. Create an account at https://www.themoviedb.org/signup.
2. Avatar → **Settings → API → Create → Developer**, accept the terms, fill in the short form (type: personal/educational, URL can be your GitHub repo).
3. Copy the **API Key** (the short v3 key, not the long "Read Access Token") into `TMDB_API_KEY`.

**Trakt** (how many people are watching each movie/show right now)
1. Sign in at https://trakt.tv, then open https://trakt.tv/oauth/applications → **New Application** (a one-time GitHub verification may be asked).
2. Name: `trendscope`, Redirect URI: `urn:ietf:wg:oauth:2.0:oob`. Save.
3. Copy the **Client ID** into `TRAKT_CLIENT_ID` (the secret isn't needed).

**Last.fm** (top tracks in your country and top artists worldwide)
1. Sign in at https://www.last.fm, then go to https://www.last.fm/api/account/create.
2. Application name: `trendscope`, leave callback empty. Submit and copy the **API key** into `LASTFM_API_KEY`.

### Society and news charts (keyless + `NYT_API_KEY`)
A `society` category tracks what people are talking about, sharing and betting on beyond products and media:

* **Bluesky trending topics** (no key, no login): the app's Trending list, 25 topics with a category, a status (hot, saturating, cooling, stale) and a post count. Politics, business and culture topics go to `society`; entertainment, video games and science/tech topics go to `media_entertainment`, `games` and `tech_news` (`charts.bluesky_categories`). The endpoint is public but "unspecced", so Bluesky can change it.
* **Mastodon news links** (no key): the links shared most on mastodon.social, with how many accounts shared each over about two days (`charts.mastodon_instances`).
* **Polymarket** (no key): open prediction markets with the most money traded in the last 24 hours, for the `politics` and `pop-culture` tags (`charts.polymarket_tags`).
* **NYT most viewed** (`NYT_API_KEY`, free): the New York Times' most read articles over the last day.
  1. Create an account at https://developer.nytimes.com, then **Apps → + New App**.
  2. Name it `trendscope`, enable **Most Popular API**, and save. Copy the **API key** into `NYT_API_KEY`.

These lists turn over daily, so they mostly show *today's* picture in the Charts tab; a title only gets a growth score once it stays on a list for days. They count as buzz, not demand, in the evidence label (except NYT, which is people reading).

Each run makes about 20 chart calls in total. Chart size and country are under `charts` in `config/sources.yaml`.

### Add them to GitHub
Repo → **Settings → Secrets and variables → Actions → New repository secret**, once per name: `BSKY_HANDLE`, `BSKY_APP_PASSWORD`, `YOUTUBE_API_KEY`, `TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET`, `TMDB_API_KEY`, `TRAKT_CLIENT_ID`, `LASTFM_API_KEY`, `NYT_API_KEY`. Then **Actions → daily-trend-run → Run workflow** to pull data right away.

### Reddit (`REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`), optional
Reddit now requires approval for API access under its Responsible Builder Policy and blocks anonymous requests from GitHub's servers. Apply at https://www.reddit.com/prefs/apps only if you want to; everything works without it. Without credentials the meme subreddits (r/MemeTemplatesOfficial, r/MemeEconomy, r/RobloxMemes) are only collected on local runs, where the public JSON endpoints usually work.

## Project layout

```
config/sources.yaml          what to watch + detection settings
config/blocklist.txt         words that are never trends
config/phrases.txt           catchphrases that are always tracked
trendscope/definitions.py    Dagster assets, asset checks, job, schedule
trendscope/ingest/           one module per source
trendscope/features.py       tokenizer shared by dbt and ML
trendscope/ml/               scoring, clustering, MLflow logging
dbt/                         dbt project (models, tests, profiles.yml)
app/streamlit_app.py         dashboard
docker/, docker-compose.yml  Dagster + Streamlit + Superset containers
data/raw, data/marts         committed data (warehouse.duckdb is rebuilt, not committed)
```

## Notes and limits

* **Warm-up:** a source is only scored once it has 10 days of real data (see the *Data sources* panel in the dashboard). Hacker News, Wikipedia, GDELT, Bluesky and Mastodon backfill on their first run (45, 90, 90, 28 and 7 days); YouTube, Steam, Twitch, Roblox, Imgflip and the media/app/search charts can't look back, so they build history day by day and switch on after about 10 daily runs.
* **Missed days:** if a daily run is skipped, the next one fetches Hacker News, Wikipedia and Bluesky from the last saved day (up to their first-run limits), so there are no gaps. YouTube, Steam and Twitch can't look back.
* **Source health:** after each daily run, `python -m trendscope.health` checks every source landed rows today and at least a quarter of its usual count (median of the last 14 runs). Problems show in the run summary, in the dashboard's *Data sources* tab, and fail the GitHub Action, which emails you. Sources never set up (no API key) are listed as "not collected yet", not alerts.
* **Review log:** every term that reaches the leaderboard is logged once in `data/review/leaderboard_review.csv`. Once a week, edit it on GitHub and set `verdict` to `real`, `noise` or `too_late`. The dashboard's *Review* tab shows precision per week and lists noise terms to add to `config/blocklist.txt`.
* **Noise filtering** (one shared step for every source and category, `trendscope/ml/quality.py`): words in `config/blocklist.txt` (calendar words, everyday chatter, places, sports leagues; edit freely); each source's own search words; single everyday English words (`wordfreq` Zipf ≥ 4, e.g. "menu", "week"); words that aren't at least 2x more common in their category than on average; and terms with fewer than 12 distinct accounts in 3 days. Phrases in `config/phrases.txt` skip the word-level filters. A word counts once per account per day, so one bot repeating it doesn't make a trend.
* **Google Trends check:** top discovered terms are looked up on Google Trends only to set `gt_confirmed`; those lookups are stored in `data/raw/gtrends_confirm` and never count as a second source.
* Google Trends via `pytrends` is unofficial and often rate-limited from cloud IPs; failures are logged and skipped.
* Scores are relative signals for ranking, not forecasts.

## Ideas to extend

YouTube Data API (free 10k units/day) as another source · sentence-embedding clustering · forecasting peak timing · Dagster partitions per day for backfills · Discord webhook alert when a new term enters the top 10.
