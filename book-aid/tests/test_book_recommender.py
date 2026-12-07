"""Unit tests for the book recommendation engine (the equivalence partitions from Activity 5 2 and 6 1)."""

import unittest

from book_recommender import (
    CATALOG,
    MAX_HISTORY_BOOKS,
    MAX_RECOMMENDATIONS,
    MAX_TITLE_LENGTH,
    Book,
    BookRecommender,
    UserProfile,
    generateRecommendations,
    hasMinimumHistory,
)

SCI_FI_HISTORY = ["Dune", "Neuromancer", "Foundation"]   # exactly MIN_HISTORY_THRESHOLD
SCI_FI = {"genre": "sci-fi"}


class TestGenerateRecommendations(unittest.TestCase):
    # Correct partition
    def test_best_sellers_with_no_history_and_no_preferences(self):
        result = generateRecommendations([], {})
        self.assertEqual(len(result), 5)
        self.assertEqual(result[0].title, "To Kill a Mockingbird")

    def test_results_are_best_seller_first(self):
        ranks = [book.sales_rank for book in generateRecommendations([], {})]
        self.assertEqual(ranks, sorted(ranks))

    def test_chosen_genre_narrows_the_list(self):
        result = generateRecommendations(SCI_FI_HISTORY, SCI_FI)
        self.assertTrue(len(result) > 0)
        self.assertTrue(all(book.genre == "sci-fi" for book in result))

    def test_never_recommends_a_book_already_read(self):
        titles = [book.title for book in generateRecommendations(SCI_FI_HISTORY, SCI_FI)]
        for read in SCI_FI_HISTORY:
            self.assertNotIn(read, titles)

    def test_enough_history_and_no_genre_uses_the_genres_already_read(self):
        result = generateRecommendations(SCI_FI_HISTORY, {})
        self.assertTrue(all(book.genre == "sci-fi" for book in result))

    def test_limit_of_five(self):
        self.assertLessEqual(len(generateRecommendations([], {}, limit=MAX_RECOMMENDATIONS)), 5)

    # Incorrect partition
    def test_invalid_null_history(self):
        with self.assertRaises(TypeError):
            generateRecommendations(None, SCI_FI)

    def test_invalid_history_item_type(self):
        with self.assertRaises(TypeError):
            generateRecommendations(["Dune", 42, "Foundation"], SCI_FI)

    def test_invalid_preferences_type(self):
        with self.assertRaises(TypeError):
            generateRecommendations(["Dune"], "sci-fi")

    # Boundary partition
    def test_boundary_exact_min_history_switches_on_history_genres(self):
        self.assertTrue(all(b.genre == "sci-fi" for b in generateRecommendations(SCI_FI_HISTORY, {})))

    def test_boundary_one_below_min_history_stays_general(self):
        genres = {book.genre for book in generateRecommendations(SCI_FI_HISTORY[:2], {})}
        self.assertTrue(len(genres) > 1)

    def test_boundary_exactly_one_genre(self):
        self.assertTrue(len(generateRecommendations([], {"genres": ["sci-fi"]})) > 0)

    # Edge partition
    def test_edge_no_matching_genre(self):
        self.assertEqual(generateRecommendations(SCI_FI_HISTORY, {"genre": "nonexistent"}), [])

    def test_edge_all_books_already_read(self):
        everything = [book.title for book in CATALOG if book.genre == "sci-fi"]
        self.assertEqual(generateRecommendations(everything, SCI_FI), [])

    def test_edge_duplicates_do_not_fake_a_long_history(self):
        genres = {book.genre for book in generateRecommendations(["Dune", "Dune", "Dune"], {})}
        self.assertTrue(len(genres) > 1)

    def test_edge_genre_spacing_and_capitals(self):
        messy = generateRecommendations([], {"genre": "  Sci-Fi "})
        self.assertEqual(messy, generateRecommendations([], SCI_FI))

    def test_edge_unranked_books_go_last(self):
        shelf = [Book("Unranked", "A", "sci-fi"), Book("Ranked", "B", "sci-fi", 1)]
        self.assertEqual([b.title for b in generateRecommendations([], {}, catalog=shelf)], ["Ranked", "Unranked"])


class TestHasMinimumHistory(unittest.TestCase):
    def test_correct_meets_threshold(self):
        self.assertTrue(hasMinimumHistory(SCI_FI_HISTORY, 3))

    def test_boundary_threshold_minus_one(self):
        self.assertFalse(hasMinimumHistory(SCI_FI_HISTORY[:2], 3))

    def test_boundary_threshold_plus_one(self):
        self.assertTrue(hasMinimumHistory(SCI_FI_HISTORY + ["Snow Crash"], 3))

    def test_edge_empty_history_threshold_zero(self):
        self.assertTrue(hasMinimumHistory([], 0))

    def test_edge_duplicates_counted_once(self):
        self.assertFalse(hasMinimumHistory(["Dune", "dune ", "DUNE"], 2))

    def test_edge_largest_allowed_history(self):
        self.assertTrue(hasMinimumHistory(["book %d" % n for n in range(MAX_HISTORY_BOOKS)], 3))

    def test_edge_history_over_the_limit(self):
        with self.assertRaises(ValueError):
            hasMinimumHistory(["book %d" % n for n in range(MAX_HISTORY_BOOKS + 1)], 3)

    def test_edge_title_over_the_limit(self):
        with self.assertRaises(ValueError):
            hasMinimumHistory(["a" * (MAX_TITLE_LENGTH + 1)], 1)

    def test_incorrect_history_type(self):
        with self.assertRaises(TypeError):
            hasMinimumHistory(None, 3)

    def test_incorrect_threshold(self):
        with self.assertRaises(ValueError):
            hasMinimumHistory(SCI_FI_HISTORY, -1)
        for bad in (2.5, "3", True):
            with self.assertRaises(TypeError):
                hasMinimumHistory(SCI_FI_HISTORY, bad)


class TestUserProfile(unittest.TestCase):
    def setUp(self):
        self.profile = UserProfile("daouda_t", SCI_FI_HISTORY, SCI_FI)

    def test_get_reading_history(self):
        self.assertEqual(self.profile.get_reading_history(), SCI_FI_HISTORY)

    def test_history_is_a_copy(self):
        self.profile.get_reading_history().append("Hacked")
        self.assertEqual(self.profile.get_reading_history(), SCI_FI_HISTORY)

    def test_get_preferences(self):
        self.assertEqual(self.profile.get_preferences(), {"genres": ["sci-fi"]})

    def test_empty_profile_data(self):
        blank = UserProfile("new_user")
        self.assertEqual(blank.get_reading_history(), [])
        self.assertEqual(blank.get_preferences(), {"genres": []})

    def test_add_book_ignores_repeats(self):
        self.profile.add_book("dune")
        self.assertEqual(len(self.profile.get_reading_history()), 3)

    def test_username_rules(self):
        with self.assertRaises(TypeError):
            UserProfile(123)
        for bad in ("a", "", "x" * 31, "bad name!", "<script>"):
            with self.assertRaises(ValueError):
                UserProfile(bad)

    def test_add_book_rejects_bad_titles(self):
        with self.assertRaises(TypeError):
            self.profile.add_book(None)
        with self.assertRaises(ValueError):
            self.profile.add_book("   ")


class TestBookRecommenderClass(unittest.TestCase):
    def test_end_to_end(self):
        engine = BookRecommender(UserProfile("daouda_t", SCI_FI_HISTORY, SCI_FI))
        self.assertTrue(engine.has_minimum_history())
        self.assertTrue(len(engine.generate_recommendations()) > 0)

    def test_new_reader_still_gets_best_sellers(self):
        engine = BookRecommender(UserProfile("new_user"))
        self.assertFalse(engine.has_minimum_history())
        self.assertEqual(engine.generate_recommendations()[0].title, "To Kill a Mockingbird")

    def test_profile_type_checked(self):
        with self.assertRaises(TypeError):
            BookRecommender("not a profile")

    def test_custom_catalog_is_used(self):
        shelf = [Book("Tiny Book", "Some Author", "sci-fi")]
        engine = BookRecommender(UserProfile("daouda_t", SCI_FI_HISTORY, SCI_FI), catalog=shelf)
        self.assertEqual([b.title for b in engine.generate_recommendations()], ["Tiny Book"])


if __name__ == "__main__":
    unittest.main()
