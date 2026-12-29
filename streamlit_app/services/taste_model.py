"""Your taste, learned from your shelf. Same rules as the phone app
(flutter_app/lib/services/taste_model.dart), on top of book embeddings.

Four signals, all built from your ratings:

1. Rating model: Ridge regression, X = embedding (384 dims), y = your rating
   (0.5-5). Predicts how many stars you'd give a book. Only used with 8+ rated
   books, and only when it beats "always guess your average".
2. Taste vector: the average of your books' embeddings weighted by rating - 3,
   so 5★ pulls strongly towards a book, 1★ pushes away, 3★ is neutral.
3. Author score: how you rated other books by the same author.
4. Genre score: how you rated books in the same genres.

Notes you wrote give a book a small extra push in 2, 3 and 4. The rating model
only ever learns from real stars, so predicted stars stay honest.

Why Ridge and not LightGBM: you have tens of rated books and 384 features
(p >> n). Gradient-boosted trees need hundreds+ of rows to find splits
that generalise, and would mostly memorise here. Ridge is a linear model
with an L2 penalty that shrinks weights towards zero, which is the right
bias for small n, dense, already-meaningful embedding dimensions. Alpha is
picked by efficient leave-one-out CV (RidgeCV).
"""

from dataclasses import dataclass

import numpy as np
from sklearn.linear_model import RidgeCV

MIN_RATINGS = 8              # fewer rated books -> For you asks for more ratings
DISLIKE_RATING = 1.0         # "Not for me" without stars counts as 1★
UNRATED_READ_WEIGHT = 0.5    # finished or reading, but not rated
AUTHOR_WEIGHT = 0.4          # stars added for a loved author
GENRE_WEIGHT = 0.4           # stars added for a perfect genre match
MAX_NOTE_BONUS = 0.75        # the most that notes can add to a book
HALF_BONUS_NOTES = 3         # this many notes give half of that
ALPHAS = np.logspace(-3, 3, 25)

# Genres that say nothing about taste
SKIP_GENRES = {
    "fiction", "general", "nonfiction", "accessible book", "protected daisy",
    "in library", "large type books", "open library staff picks",
}


# ---------- Your books ----------
# A book here is a dict with olid, title, author, status and rating, plus
# "notes" (how many you wrote), "vector" and "genres" once it's embedded.

def labelled(books):
    """(book, rating) pairs used for training. Ratings may be halves."""
    out = []
    for b in books:
        rating = float(b.get("rating") or 0)
        if rating > 0:
            out.append((b, rating))
        elif b["status"] == "Not for me":
            out.append((b, DISLIKE_RATING))
    return out


def note_bonus(book):
    """Extra weight for a book you wrote notes in: a sign you cared about it,
    even at 3★. 1 note +0.19, 3 notes +0.38, 10 notes +0.58.

    None below 3★ or on "Not for me" (those notes may be complaints).
    """
    notes = book.get("notes") or 0
    rating = float(book.get("rating") or 0)
    if not notes or book["status"] not in ("Read", "Reading") or 0 < rating < 3:
        return 0.0
    return MAX_NOTE_BONUS * notes / (notes + HALF_BONUS_NOTES)


def taste_weights(books):
    """(book, weight) pairs from ratings alone, without the notes bonus."""
    pairs = [(b, r - 3.0) for b, r in labelled(books)]
    seen = {b["olid"] for b, _ in pairs}
    pairs += [
        (b, UNRATED_READ_WEIGHT) for b in books
        if b["olid"] not in seen and b["status"] in ("Read", "Reading")
    ]
    return [(b, w) for b, w in pairs if w != 0]


def search_weight(book):
    """How much a book counts when choosing which authors and genres to search."""
    rating = float(book.get("rating") or 0)
    if book["status"] == "Not for me":
        return rating - 3 if rating else -2.0
    if book["status"] not in ("Read", "Reading"):
        return 0.0
    return (rating - 3 if rating else UNRATED_READ_WEIGHT) + note_bonus(book)


def author_key(author):
    return (author or "").split(",")[0].strip().lower()


def genre_key(genre):
    return genre.strip().lower()


def usable_genre(genre):
    g = genre_key(genre)
    return bool(g) and g not in SKIP_GENRES and ":" not in g and '"' not in g and len(g) <= 40


# ---------- The model ----------

class TasteModel:
    """What learn() found out about your taste. rank() scores new books."""

    def __init__(self, taste, liked, author_scores, genre_scores, rating_model):
        self.taste = taste
        self.liked = liked
        self.author_scores = author_scores
        self.genre_scores = genre_scores
        self.rating_model = rating_model

    @property
    def useful_model(self):
        """The rating model, only when it's better than guessing your average."""
        return self.rating_model if self.rating_model and self.rating_model.useful else None

    @classmethod
    def learn(cls, books):
        """None when there's nothing to go on (no book you liked or noted)."""
        weighted = taste_weights(books)
        noted = [(b, note_bonus(b)) for b in books if note_bonus(b) > 0]
        liked = [b for b, w in weighted if w > 0] or [b for b, _ in noted]
        if not liked:
            return None

        taste = sum(w * b["vector"] for b, w in weighted + noted)
        norm = np.linalg.norm(taste)
        taste = taste / norm if norm else taste

        rated = labelled(books)
        model = fit_rating_model(
            np.array([b["vector"] for b, _ in rated]), [r for _, r in rated]
        ) if rated else None

        return cls(
            taste, liked,
            _scores(weighted, noted, lambda b: [author_key(b["author"])]),
            _scores(weighted, noted, lambda b: [genre_key(g) for g in b["genres"] if usable_genre(g)]),
            model,
        )

    def rank(self, candidates):
        """Best first. Adds to each candidate: score, predicted (stars, or None
        without a useful model) and because (your liked book it's closest to)."""
        if not candidates:
            return []
        vectors = np.array([c["vector"] for c in candidates])
        similarity = vectors @ self.taste
        model = self.useful_model
        if model:
            predicted = model.predict(vectors)
            stars = predicted
        else:
            # Turn similarity into a star-like number around 3
            predicted = None
            spread = similarity.std()
            z = (similarity - similarity.mean()) / spread if spread else 0 * similarity
            stars = 3 + np.clip(z, -2, 2)
        closest = (vectors @ np.array([b["vector"] for b in self.liked]).T).argmax(axis=1)

        out = []
        for i, c in enumerate(candidates):
            known = [self.genre_scores[g] for g in {genre_key(g) for g in c["genres"]}
                     if g in self.genre_scores]
            genre = sum(known) / len(known) if known else 0.0
            author = self.author_scores.get(author_key(c["author"]), 0.0)
            out.append({
                **c,
                "score": float(stars[i] + 0.01 * similarity[i]
                               + AUTHOR_WEIGHT * author + GENRE_WEIGHT * genre),
                "predicted": float(predicted[i]) if model else None,
                "because": self.liked[closest[i]]["title"],
            })
        return sorted(out, key=lambda c: -c["score"])


def _scores(weighted, noted, keys):
    """-1 (disliked) to 1 (loved) per author or genre. Notes can only raise
    a score, by at most MAX_NOTE_BONUS."""
    total, size, notes = {}, {}, {}
    for book, w in weighted:
        for k in set(keys(book)) - {""}:
            total[k] = total.get(k, 0) + w
            size[k] = size.get(k, 0) + abs(w)
    for book, bonus in noted:
        for k in set(keys(book)) - {""}:
            notes[k] = min(MAX_NOTE_BONUS, notes.get(k, 0) + bonus)
    return {
        k: min(1.0, (total[k] / size[k] if k in total else 0.0) + notes.get(k, 0.0))
        for k in {**total, **notes}
    }


# ---------- Rating model ----------

@dataclass
class RatingModel:
    model: RidgeCV
    n: int
    alpha: float
    loo_mae: float        # leave-one-out mean absolute error, in stars
    baseline_mae: float   # same, for "always predict the mean rating"

    @property
    def useful(self):
        return self.loo_mae < self.baseline_mae

    def predict(self, emb):
        return np.clip(self.model.predict(emb), 0.5, 5.0)


def _loo_mae(X, y):
    """Leave-one-out MAE of RidgeCV (alpha re-chosen in every fold)."""
    errs = []
    for i in range(len(y)):
        mask = np.arange(len(y)) != i
        m = RidgeCV(alphas=ALPHAS).fit(X[mask], y[mask])
        pred = np.clip(m.predict(X[i:i + 1])[0], 0.5, 5.0)
        errs.append(abs(pred - y[i]))
    return float(np.mean(errs))


def _baseline_mae(y):
    n = len(y)
    loo_means = (y.sum() - y) / (n - 1)
    return float(np.mean(np.abs(y - loo_means)))


def fit_rating_model(emb, ratings):
    """RatingModel, or None when there are too few (or too uniform) ratings."""
    y = np.asarray(ratings, dtype=float)
    if len(y) < MIN_RATINGS or y.std() == 0:
        return None
    model = RidgeCV(alphas=ALPHAS).fit(emb, y)
    return RatingModel(
        model=model,
        n=len(y),
        alpha=float(model.alpha_),
        loo_mae=_loo_mae(emb, y),
        baseline_mae=_baseline_mae(y),
    )
