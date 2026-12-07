import unittest

from book_keyword_filter import BookKeywordFilter


class TestBookKeywordFilter(unittest.TestCase):
    def setUp(self):
        self.books = [
            {
                "title": "Introduction to Algorithms",
                "author": "Thomas Cormen",
                "isbn": "9780262046305",
                "price": 65.00,
            },
            {
                "title": "Software Engineering",
                "author": "Ian Sommerville",
                "isbn": "9780137035151",
                "price": 45.00,
            },
            {
                "title": "Calculus",
                "author": "James Stewart",
                "isbn": "9780357759232",
                "price": 80.00,
                "keywords": "MATH 2423",
            },
        ]
        self.filter = BookKeywordFilter()

    def test_filter_books_by_title_keyword(self):
        results = self.filter.filterBooksByCourseKeyword(self.books, "algorithms")
        self.assertEqual([book["title"] for book in results], ["Introduction to Algorithms"])

    def test_filter_books_by_author_keyword(self):
        results = self.filter.filterBooksByCourseKeyword(self.books, "SOMMERVILLE")
        self.assertEqual([book["title"] for book in results], ["Software Engineering"])

    def test_filter_books_by_isbn_keyword(self):
        results = self.filter.filterBooksByCourseKeyword(self.books, "9780262046305")
        self.assertEqual([book["title"] for book in results], ["Introduction to Algorithms"])

    def test_filter_books_by_optional_course_keywords_field(self):
        results = self.filter.filterBooksByCourseKeyword(self.books, "MATH 2423")
        self.assertEqual([book["title"] for book in results], ["Calculus"])

    def test_get_matching_books_returns_last_results(self):
        self.filter.filterBooksByCourseKeyword(self.books, "software")
        self.assertEqual(self.filter.getMatchingBooks()[0]["title"], "Software Engineering")

    def test_keyword_with_no_matching_books(self):
        results = self.filter.filterBooksByCourseKeyword(self.books, "biology 9999")
        self.assertEqual(results, [])
        self.assertEqual(self.filter.getMatchingBooks(), [])

    def test_empty_keyword_returns_no_matches(self):
        self.assertEqual(self.filter.filterBooksByCourseKeyword(self.books, "   "), [])

    def test_empty_book_list_returns_no_matches(self):
        self.assertEqual(self.filter.filterBooksByCourseKeyword([], "calculus"), [])

    def test_non_string_keyword_raises_type_error(self):
        with self.assertRaises(TypeError):
            self.filter.filterBooksByCourseKeyword(self.books, 3203)

    def test_matching_does_not_modify_original_book_list(self):
        original = list(self.books)
        self.filter.filterBooksByCourseKeyword(self.books, "calculus")
        self.assertEqual(self.books, original)


if __name__ == "__main__":
    unittest.main()
