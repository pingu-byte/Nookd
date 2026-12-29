"""The rules the website shares with the phone app's taste_model.dart."""

import numpy as np
import pytest

from services.recommend import build_sections, drop_other_editions
from services.taste_model import TasteModel, labelled, note_bonus, taste_weights


def vec(*numbers):
    v = np.zeros(8, dtype=np.float32)
    v[:len(numbers)] = numbers
    return v / np.linalg.norm(v)


def book(olid, rating=0, status="Read", author="A", genres=(), vector=None, notes=0):
    return {"olid": olid, "title": olid, "author": author, "status": status, "rating": rating,
            "genres": genres, "vector": vec(1) if vector is None else vector, "notes": notes}


def test_not_for_me_counts_as_one_star_and_wishlist_does_not_count():
    books = [book("a", status="Not for me"), book("b", status="Want to read"), book("c", 4.5)]
    assert [(b["olid"], r) for b, r in labelled(books)] == [("a", 1.0), ("c", 4.5)]


def test_unrated_finished_books_are_a_mild_positive():
    assert [w for _, w in taste_weights([book("a"), book("b", 5), book("c", 3)])] == [2.0, 0.5]


@pytest.mark.parametrize("notes, bonus", [(1, 0.19), (3, 0.38), (10, 0.58)])
def test_note_bonus_grows_and_levels_off(notes, bonus):
    assert note_bonus(book("a", 3, notes=notes)) == pytest.approx(bonus, abs=0.01)


def test_no_note_bonus_for_low_ratings_or_not_for_me():
    assert note_bonus(book("a", 2.5, notes=5)) == 0
    assert note_bonus(book("a", 5, status="Not for me", notes=5)) == 0


def test_nothing_to_learn_without_a_liked_book():
    assert TasteModel.learn([book("a", 1), book("b", 3)]) is None
    assert TasteModel.learn([book("a", 1), book("b", 3, notes=2)]) is not None


def test_similar_book_by_loved_author_in_loved_genre_wins():
    model = TasteModel.learn([
        book("good", 5, author="Loved", genres=("Thrillers",), vector=vec(1)),
        book("bad", 1, author="Disliked", genres=("Romance",), vector=vec(0, 1)),
    ])
    ranked = model.rank([
        book("x", author="Disliked", genres=("Romance",), vector=vec(0, 1, 1)),
        book("y", author="Loved", genres=("Thrillers",), vector=vec(1, 0, 1)),
    ])
    assert [c["olid"] for c in ranked] == ["y", "x"]
    assert ranked[0]["because"] == "good"
    assert ranked[0]["predicted"] is None  # too few ratings for a model


def test_rating_model_is_used_when_ratings_follow_the_text():
    rng = np.random.default_rng(0)
    books = []
    for i in range(12):
        liked = i % 2 == 0
        noise = rng.normal(0, 0.05, 6)
        books.append(book(str(i), 5 if liked else 1, vector=vec(*( (1, 0) if liked else (0, 1)), *noise)))
    model = TasteModel.learn(books)
    assert model.useful_model
    best = model.rank([book("hit", vector=vec(1)), book("miss", vector=vec(0, 1))])[0]
    assert best["olid"] == "hit" and best["predicted"] > 4


def test_other_editions_are_dropped():
    mine = [book("mine", 5, vector=vec(1))]
    ranked = [book("edition", vector=vec(1, 0.1)), book("different", vector=vec(0, 1))]
    assert [b["olid"] for b in drop_other_editions(ranked, mine)] == ["different"]


def test_each_book_is_in_one_section_only():
    ranked = [{**book(str(i), author=f"New {i}"), "because": "mine", "source": ("subject", "Thrillers")}
              for i in range(20)]
    sections = build_sections(ranked, [book("mine", 5)], [book("mine", 5)])
    shown = [b["olid"] for _, _, books in sections for b in books]
    assert len(shown) == len(set(shown))
    assert sections[0][0] == "top"
    assert {kind for kind, _, _ in sections} == {"top", "because", "subject", "discover"}
