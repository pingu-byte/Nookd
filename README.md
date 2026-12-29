# 📚 Nookd

*Your reading journey, at your own pace. No pressure. Just stories.*

Nookd is a personal reading tracker.
Find books, put them on your shelves, track your progress, rate what you read,
and see your reading stats, in English or Korean, in light or dark mode.

Built with [Streamlit](https://streamlit.io), [Flutter](https://flutter.dev/), and [Supabase](https://supabase.com/) (login, database, Edge Functions).

Nookd comes as a **phone app** (Flutter, in `flutter_app/`) and a **website** (Streamlit, in
`streamlit_app/`). Both use the same account, so your shelves, ratings, progress and notes match.

## Running the app

(For the website, see [Getting started](#-getting-started).)

```
flutter run --dart-define-from-file=supabase.env.json
```

`supabase.env.json` holds the Supabase URL/key, the Google Books key and the
Google sign-in client IDs. It's private: never commit it.

Tests: `flutter test`

### Extra setup for the Flutter app (maps, bookstores, Hardcover)

**Google Cloud** (project "Talenook"): enable **Maps SDK for iOS**, **Maps SDK for Android**
and **Places API (New)**, then make two API keys:
- an **app key** (Maps SDK for iOS + Android only), which goes into the app, and
- a **server key** (Places API (New) only), which never goes into the app.

**Maps key in the app** (use your own app key, never commit a real one to a public repo):
- iOS, `ios/Runner/AppDelegate.swift`: `import GoogleMaps`, then
  `GMSServices.provideAPIKey("YOUR_MAPS_APP_KEY")` above `return super.application(...)`.
  `ios/Runner/Info.plist` needs `NSLocationWhenInUseUsageDescription`.
- Android, `android/app/src/main/AndroidManifest.xml`: the location permissions and
  `<meta-data android:name="com.google.android.geo.API_KEY" android:value="YOUR_MAPS_APP_KEY"/>`
  inside `<application>`.

**Supabase Edge Function secrets** (Edge Functions → Secrets):

| Secret | Used by | What it is |
| --- | --- | --- |
| `GOOGLE_PLACES_KEY` | `nearby-bookstores` | The Places server key |
| `HARDCOVER_TOKEN` | `embed-books` | A Hardcover API token (hardcover.app → Settings → Hardcover API) |

**Edge Functions:** `embed-books` (embeddings + Hardcover genres) and `nearby-bookstores`
(bookstores near you). Paste each `index.ts` in the dashboard and deploy.

**SQL to run once** (Supabase → SQL Editor), in this order:

| File | What it adds |
| --- | --- |
| `book_hardcover.sql` | `book_hardcover` cache table (genres, moods, rating, series) |
| `community.sql` | Readers' notes and Share your thoughts: `share_notes`, `book_comments`, reports, spoiler marks and their functions |
| `tab_labels.sql` | `profiles.tab_labels` for the "Show tab names" setting |

Packages: `flutter pub add url_launcher google_maps_flutter geolocator`. Stop the app and run
it again after adding them (they're native plugins).

Before the store release: restrict the app key to the iOS bundle ID and the Android package +
SHA-1, and set a budget alert in Google Cloud Billing (Places searches are billed per call
after the free monthly amount).

---

## ✨ Features

### 📚 Bookshelf
- **Four shelves:** 🔖 Want to read · 📖 Reading · ✅ Read · 🚫 Not for me.
  "Not for me" is a gentle place for books you put down, so nobody feels discouraged.
- **Currently reading** cards with a progress bar and an *Update progress / shelf* shortcut.
- **Search your shelves:** a live dropdown that finds books you've already added and shows
  which shelf each one is on.
- **Add books from any shelf:** every shelf has its own search bar. Pick a book from the
  dropdown and it goes straight onto that shelf.
- **Update / rate / notes** panel on each book: move it between shelves, update pages,
  rate it and write notes.
- **Swipe to remove** (app): swipe a card left to show a red Remove button.
- **Swipe back** (app): swipe right anywhere on a page to go back.

### 🔎 Search books
- **Live dropdown search:** results appear as you type (2+ letters), each with a small cover,
  title, author and year.
- **Google Books first, Open Library as a fallback.** Results are saved to a local catalog,
  so repeat searches are instant.
- **Book preview** with a description, and buttons to add the book to a shelf.

### 📖 Book page
Click any book on your shelves to open its page:
- A large cover, the title, "by Author", year and page count.
- **Public rating** (stars, average and number of ratings) from Google Books or Open Library.
- **Shelf status button.** Click it to open a pop-up and move the book to another shelf.
- **Your rating:** hover over the stars and click. The left half of a star gives a half star (4.5 ★).
  Click your rating again to clear it.
- **About this book:** the description, fetched once and cached.
- **Reading progress**: on books you're reading, update your page in one line.
- **My notes**: notes are sorted by page, and the ⋮ menu has **Copy**.
- **Get this book**: on Want to read and books not on a shelf. Amazon, Kindle,
  Barnes & Noble and Bookshop.org in the US, Amazon.ca and Indigo in Canada,
  plus **Find it in a store nearby**.
- **Community**: on Reading, Read and Not for me, at the bottom of the page.
  It's quiet on purpose: no names, no likes, no replies.
  - **Readers' notes:** turn on sharing for a book and your notes for it are shared
    without your name. If you're still reading, you only see notes up to your page.
  - **Share your thoughts:** one comment per book. Spoilers are blurred until you tap
    them (the writer ticks the box, or two readers mark it). Report or hide anything
    you don't want to see; three reports hide it for everyone.

### 🗺 Nearby
A map of bookstores near you (Google Maps, with places from the Google Places API
through the `nearby-bookstores` Edge Function), with a list showing each store's distance
and address. **Directions** opens Apple Maps on iPhone and Google Maps on Android. Opened from a
book, chains like Barnes & Noble and Indigo get a **Check stock** link.

### ✨ For you
A personal ML recommender. It embeds book descriptions with a sentence-transformer, ranks
candidates by similarity to your rating-weighted taste vector, and once you've rated enough
books, predicts **how many stars you'd give each pick** with a Ridge regression trained on your
own ratings.

## Recommendations (ML) — how the For you tab works

### The big idea

The app reads what each book is about, learns what *you* like from your
ratings, and ranks new books by how much it thinks you'll like them.
Every time the app opens you get a fresh mix.

### Step by step

**1. Turn each book into numbers (embeddings)**

- Each book becomes one piece of text: `Title. by Author. Genres. Description`.
- A small AI model, **gte-small**, turns that text into **384 numbers**
  (an "embedding"). Books about similar things get similar numbers: two dark
  psychological thrillers end up close together, a cookbook ends up far away.
- gte-small is built into Supabase Edge Functions (no API key, no cost per
  call). It's the same size as the `all-MiniLM-L6-v2` model the Streamlit
  version uses. It only understands **English**, so Korean books match less well.
- Before embedding, the function looks each book up on **Hardcover** and adds
  its community genres and moods (Fantasy, Thriller… dark, funny…) to the text and
  the genre list, so your books and the picks use the same genre names. Lookups are
  cached in `book_hardcover`; the `HARDCOVER_TOKEN` stays in Supabase, never in the app.
- Embeddings are saved in the `book_embeddings` table, together with each
  book's genres, so every book is only processed once.
- "How similar are two books?" = **cosine similarity** = multiply their
  numbers pairwise and add up (from -1 to 1, higher = more alike).

**2. Learn your taste (four signals, all from your ratings)**

| Signal | What it is | Range |
| --- | --- | --- |
| **Predicted stars** | A **Ridge regression** model learns "embedding → your rating" from your rated books | 0.5–5 ★ |
| **Taste vector** | The average of your books' embeddings, weighted by *rating − 3*: 5★ pulls strongly toward a book, 1★ pushes away, 3★ is neutral | similarity −1 to 1 |
| **Author score** | How you rated other books by the same author | −1 (disliked) to +1 (loved) |
| **Genre score** | How you rated books in the same genres (thriller, sci-fi…) | −1 to +1 |

What counts as a rating:
- a star rating (halves allowed) → that rating
- **Not for me** without stars → counts as **1★**
- on Read/Reading but not rated → a small plus (+0.5) for the taste vector,
  author and genre scores, but not used to train Ridge

**Why Ridge regression?** You have tens of ratings but 384 numbers per book
(more features than examples). Ridge is a straight-line model with a penalty
(*alpha*) that keeps every weight small, so it doesn't just memorise your
books. Fancier models (random forests, LightGBM, neural nets) need hundreds
or thousands of examples and would overfit here.

**Choosing alpha:** 25 values from 0.001 to 1000 are tried. For each one,
the model is tested with **leave-one-out**: hide one book, train on the rest,
guess the hidden book's rating, repeat for every book. The alpha with the
smallest error wins (same as scikit-learn's `RidgeCV`).

**Before 8 ratings:** the For you tab shows only a **Rate more books** card
with a progress bar (e.g. 3 / 8) and a button to My Bookshelf. No picks yet,
because the model has too little to learn from. "Rated" = stars, or
"Not for me".

**From 8 ratings:** picks appear. The predicted stars (★ under each cover)
are only shown when the Ridge model's leave-one-out error is **smaller than
"always guess your average"**. Otherwise the picks are ranked by the taste
vector + author + genre scores, without stars.

**3. Find candidate books**

- The app picks **3 authors** at random from your top 6 and **3 genres** at
  random from your top 8. Better-liked ones are more likely to be picked.
- It searches Google Books for each one (genre searches look at a random
  page of results), then drops books already on your shelves and books with
  no cover. That gives up to about 150 candidates.
- Candidates get embeddings too (step 1).

**4. Rank them**

```
score = predicted stars          (or similarity turned into stars, without a model)
      + 0.4 × author score
      + 0.4 × genre score
      + a little randomness       (about ±0.35★, so the order is fresh every launch)
```

- Other editions/translations of the same book are removed: same author
  and similarity of 0.8 or more.
- Under each cover: **★ 4.3** = the stars the model thinks you'd give it.
- The text at the top shows the model's typical error, e.g. "±0.6★".

**5. Show them in rows** (each book appears in only one row)

| Row | What's in it |
| --- | --- |
| **Top picks for you** | The 12 best scores overall (always first) |
| **Because you liked {book}** | Picks closest to one of your 4★+ books (a random one each launch) |
| **More by {author}** | One row per author searched |
| **More in {genre}** | One row per genre searched |
| **New authors for you** | Good picks by authors not on any of your shelves |

After Top picks, the other rows come in random order. A row needs at least
3 books to show.

### Where things live

| File | What it does |
| --- | --- |
| `supabase/functions/embed-books/index.ts` | Edge Function: text → 384 numbers with gte-small; caches in `book_embeddings` |
| `lib/services/embedding_service.dart` | Calls that function from the app; builds each book's text |
| `lib/services/taste_model.dart` | The brain: Ridge model + leave-one-out, taste vector, author and genre scores, ranking |
| `lib/services/recommend_service.dart` | Puts it together: your shelf → model → candidates → ranked rows (+ randomness) |
| `lib/screens/for_you_tab.dart` | The For you screen |
| `test/taste_model_test.dart` | Checks the model learns from fake ratings (`flutter test`) |

Supabase table: `book_embeddings` (`book_id`, `text_hash`, `embedding vector(384)`,
`genres`, `created_at`). Only the Edge Function can read/write it.

### Knobs you can turn

| Setting | File | Default |
| --- | --- | --- |
| Rated books needed before Ridge is used | `taste_model.dart` → `minRatings` | 8 |
| Author / genre bonus (in stars) | `taste_model.dart` → `authorWeight`, `genreWeight` | 0.4 / 0.4 |
| Randomness each launch | `recommend_service.dart` → `_shake` | 0.35 |
| Shelf books used for learning | `recommend_service.dart` → `_maxShelfBooks` | 80 |


### 📊 Dashboard
Books and pages read, average rating, current streak, a reading-activity heatmap,
books finished per month, your rating spread, and your most-read authors.

### ⚙ Settings
The gear icon in the top-left opens:
- **Language:** English / 한국어. The whole interface switches to Korean (hidden for the first release).
- **Dark mode:** a warm dark theme.
- **Show tab names** (app, Profile → Settings): turn it off for icons only.

The Flutter app's first release is **English only (US and Canada)**. Korean is still in
`lib/l10n/tr.dart`, just hidden: set `AppSettings.koreanEnabled = true` to bring it back.
On the website, set `KOREAN_ENABLED = True` in `services/i18n.py`.

### 🔐 Accounts
Sign in with email and password or with Google, in the app and on the website. Each reader only
sees their own shelves. On the website, **Coming soon** badges for the App Store and Google Play
turn into links once `APP_STORE_URL` and `GOOGLE_PLAY_URL` are filled in in `config.py`.

### 🤖 How "For you" works (machine learning)

> **Since the website update, "For you" on the website works like the app:** gte-small embeddings
> from the `embed-books` Edge Function, with ratings, notes, authors and genres in the ranking.
> See [Recommendations (ML)](#recommendations-ml--how-the-for-you-tab-works).
> The rest of this section describes the first Streamlit version (v5.0), which ran a local model.

"For you" is a small personal recommender. It learns your taste from your own
shelf and ratings, without any other users' data. Everything runs locally on CPU.

#### Pipeline

```
your shelf ──► text per book ──► sentence embeddings ──► taste vector ─┐
                                        │                              ├─► rank ─► dedupe ─► cards
candidates (Google Books, English) ─────┘──► Ridge rating model ───────┘
```

**1. Text → embeddings.** Each book becomes one text string: title, author, subjects/categories
and description. The text goes through
[`all-MiniLM-L6-v2`](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)
(sentence-transformers), which turns it into a **384-dimensional, L2-normalised vector**.
Because the vectors are normalised, cosine similarity is just a dot product.
Embeddings are **cached in SQLite** (`book_embedding` table, keyed by book id and a hash of
model + text). A book is re-embedded only when its text or the model changes.

**2. Taste vector + cosine similarity.** Your taste is a rating-weighted sum of the embeddings
of books you've read:

$$\mathbf{t} = \frac{\sum_i w_i \mathbf{e}_i}{\lVert \sum_i w_i \mathbf{e}_i \rVert}, \qquad w_i = r_i - 3$$

A 5★ book pulls the vector towards it, a 1★ book pushes it away, and 3★ is neutral.
Finished books without a rating count as a mild positive (+0.5), and "Not for me" books without
stars count as 1★. Each candidate gets a score of cos(**e**, **t**). Each card also shows the
liked book the candidate is closest to ("Similar to: …").

**3. Personal rating model.** A regression from embedding to your star rating:
`X` = 384-dim embeddings of your rated books, `y` = your ratings (0.5–5, half stars allowed).
The model predicts how many stars you'd give each candidate, and the card shows
"You'd rate it: ★ 4.2".

- **Model:** `RidgeCV` (scikit-learn), with α searched over `logspace(-3, 3)` using efficient
  leave-one-out CV.
- **Evaluation:** an outer leave-one-out loop, with α re-tuned in every fold, gives an honest
  **LOO MAE in stars**. That is compared with a baseline that always predicts your mean rating
  (also leave-one-out).
- **Only shipped if it helps:** predictions are used for ranking only when the model's LOO MAE
  beats the baseline. Otherwise "For you" ranks by cosine similarity. The *Model details*
  expander in the tab shows α, the model's LOO MAE and the baseline MAE.

**4. Ranking.** Picks are sorted by predicted rating, with cosine similarity breaking ties.
When there is no model, they are sorted by cosine similarity.

### Why Ridge, not LightGBM?

A personal rating model has **tens of labelled rows and 384 features (p ≫ n)**.

| | Ridge | LightGBM |
|---|---|---|
| Data it needs | Works with n < p thanks to L2 shrinkage | Needs hundreds or thousands of rows to find splits that generalise |
| Feature type | Dense, continuous embedding dims are a good match for a linear model | Trees split one dimension at a time, which suits embedding axes poorly |
| Overfitting risk at n ≈ 20 | Low: α is tuned by LOO CV | High: it memorises the training ratings |
| Training cost | Closed form, milliseconds, so it retrains on every rating change | Fast, but needs tuning of many hyperparameters |

The embeddings already put meaning into a linear space, so a regularised linear model on top
is the right bias-variance trade-off. LightGBM would be worth revisiting with hundreds of
ratings and extra tabular features (page count, year, genre, public rating).

#### Cold start

With **fewer than 8 ratings** (`MIN_RATINGS` in `services/taste_model.py`), or when all your
ratings are identical, no model is trained. "For you" ranks by cosine similarity to the taste
vector, and the caption tells you how many more books to rate.

#### Candidates and deduplication

- **Candidate generation:** Google Books searches on your top subjects (weighted by how much
  you liked each book) and your favourite authors (4★+). Open Library is the fallback.
- **English only:** `langRestrict=en`, plus a check of each volume's `language` field.
- **No duplicate editions:** Google often lists the same book several times, under different
  publishers, subtitles or translated titles. A candidate is dropped if it matches a book on
  your shelf, or a better-ranked candidate, by:
  - **normalised title**: lower-cased; subtitles after ":", anything in brackets, edition and
    language words ("Deluxe Edition", "A Novel", "Spanish Edition"), punctuation and leading
    articles stripped; bilingual titles like "El cuento número trece / The Thirteenth Tale"
    checked part by part.
  - **first author's last name**, so "Bessel A. van der Kolk M.D." matches "Bessel van der Kolk".
    Titles of two or more words also match without the author.
  - **embedding similarity**: same author and cosine ≥ 0.8 (`DUPLICATE_SIM`).

#### ML files

| File | What it does |
|---|---|
| `services/embeddings.py` | Builds book text and gets embeddings and genres from `embed-books` |
| `services/taste_model.py` | Ridge model with LOO evaluation, taste vector, author, genre and note signals |
| `services/recommend.py` | Candidate search, English filter, scoring, ranking, edition dedupe |
| `components/feed.py` | The For you tab: rows of picks with predicted ratings |

#### Ideas for next steps
- Add simple features next to the embeddings (log page count, publication year, public rating).
- Use an MMR-style diversity re-rank so picks don't cluster around one liked book.
- Log which recommendations you add or skip, and use them as implicit feedback.

---

## 🚀 Getting started

These steps are for the **website**.

### 1. Install
```bash
cd streamlit_app
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

`requirements.txt`:
```
streamlit==1.69.0
supabase
Authlib>=1.3.2
requests
scikit-learn
numpy
streamlit-keyup
pillow
```
Nookd needs a recent Streamlit release that includes **Components v2**
(`st.components.v2`). The live search bars (`streamlit-keyup`) and the hover star
rating rely on it. If something doesn't show up, run `pip install -U streamlit`.

**Machine learning:** the embedding model runs in Supabase (`embed-books`), so there is nothing
extra to install or download.

### 2. Add your keys
Without a key, Google Books shares a tiny public quota that's often used up. Nookd
then falls back to Open Library, which works but has fewer covers and descriptions.

1. Go to [Google Cloud Console](https://console.cloud.google.com/), create a project,
   enable **Books API**, and create an **API key** under *APIs & Services → Credentials*.
2. Create `.streamlit/secrets.toml`:
   ```toml
   GOOGLE_BOOKS_API_KEY = "your-key-here"

   # Same values as in flutter_app/supabase.env.json
   SUPABASE_URL = "your-supabase-url"
   SUPABASE_PUBLISHABLE_KEY = "your-publishable-key"

   # Optional: shows the "Continue with Google" button
   [auth]
   redirect_uri = "http://localhost:8501/oauth2callback"
   cookie_secret = "a long random text"
   client_id = "your-google-web-client-id"
   client_secret = "your-google-client-secret"
   server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"
   expose_tokens = ["id"]
   ```
   For Google sign-in, add the same `redirect_uri` to the web client in Google Cloud. To make a
   `cookie_secret`, run `openssl rand -hex 32`.
3. Keep this file private. It's listed in `.gitignore`, so it never goes to GitHub.

You can also set the Google Books key as an environment variable named `GOOGLE_BOOKS_API_KEY`.

### 3. Run
```bash
streamlit run app.py
```

### 4. Put it online
The website runs on [Streamlit Community Cloud](https://share.streamlit.io) from the `main` branch,
with `streamlit_app/app.py` as the main file and Python 3.12. Paste your `secrets.toml` into the
app's **Secrets**, and change `redirect_uri` to `https://<your-site>.streamlit.app/oauth2callback`
(add that address in Google Cloud too). Every push to `main` updates the site.

### Optional: pre-fill the catalog
```bash
python3 import_catalog.py
```
This imports popular books from Open Library across about 20 genres, so search feels
instant from the start.

---

## 🗂 Project structure

```
streamlit_app/
├── app.py                  # Main page: header, settings, tabs, shelves, search
├── config.py               # App name, taglines and store links
├── import_catalog.py       # One-time catalog import from Open Library
├── requirements.txt
├── .streamlit/
│   ├── config.toml         # Light theme colors
│   └── secrets.toml        # Google Books, Supabase and Google sign-in keys (not committed)
├── assets/
│   ├── styles.css          # Main styles
│   ├── dark.css            # Dark mode overrides
│   └── images/             # Logos and icons
├── components/
│   ├── book_card.py        # Shelf card + update / rate / notes panel
│   ├── book_page.py        # Book page with shelf pop-up and rating
│   ├── star_input.py       # Hover-and-click half-star rating
│   ├── search_dropdown.py  # Dropdown list of search results
│   ├── auth_page.py        # Sign in / create account
│   ├── session_cookie.py   # Keeps you signed in after a refresh
│   ├── feed.py             # "For you" tab
│   ├── notes.py            # My notes
│   ├── progress.py         # Reading progress
│   ├── community.py        # Readers' notes and Share your thoughts
│   ├── buy_card.py         # Get this book
│   ├── nearby.py           # Nearby bookstores and libraries
│   ├── location_button.py  # Asks the browser for your location
│   ├── profile.py          # Profile tab
│   ├── store_links.py      # App Store / Google Play badges
│   ├── dashboard.py        # Stats, heatmap and charts
│   ├── common.py           # Cover, stars and rating helpers
│   ├── splash.py           # Welcome screen with a reading quote
│   └── favicon.py
├── services/
│   ├── db.py               # Supabase: shelves, notes, community; SQLite: search cache
│   ├── book_search.py      # Local catalog → Google Books → Open Library
│   ├── google_books.py     # Google Books API
│   ├── book_details.py     # Descriptions (cached)
│   ├── ratings.py          # Public ratings
│   ├── recommend.py        # "For you": candidates, scoring, ranking, dedupe
│   ├── embeddings.py       # Embeddings and genres from the embed-books function
│   ├── taste_model.py      # Taste vector, Ridge model, author/genre/note signals
│   ├── auth.py             # Email and Google sign-in
│   ├── supa.py             # Supabase connection
│   ├── places.py           # Bookstores and libraries near you
│   ├── stats.py            # Dashboard numbers
│   └── i18n.py             # Translations (English / Korean)
├── data/bookshelf.db       # Search cache (SQLite)
└── tests/                  # test_stats, test_site, test_taste_model
```

---

## 🌏 Adding or changing translations

All interface text goes through `t()` in `services/i18n.py`. The English text is the key:

```python
st.caption(t("No books found. Try another title or author."))
```

To translate something, add it to the `KO` dictionary:

```python
KO = {
    "Not for me": "취향 아님",
    ...
}
```

Text without a translation simply stays in English. Shelf names are stored in English
in the database and only translated on screen, so switching languages never changes
your data.

---

## 🧪 Tests

```bash
python -m pytest tests
```

---

## 📌 Data sources
- [Google Books API](https://developers.google.com/books): search, covers, descriptions, ratings
- [Open Library](https://openlibrary.org/developers/api): fallback search, covers, descriptions,
  ratings and subjects for recommendations
- [gte-small](https://huggingface.co/Supabase/gte-small), run in Supabase: book embeddings for "For you"
- [Hardcover](https://hardcover.app): genres and moods for "For you"
- [Google Places](https://developers.google.com/maps/documentation/places/web-service): bookstores and
  libraries near you
