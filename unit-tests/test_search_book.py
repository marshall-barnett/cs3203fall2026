import unittest

from book_search import search_books


class TestSearchBook(unittest.TestCase):
    def test_search_book_invalid_inputs(self):
        invalid_inputs = [123, 45.67, True, ["Gatsby"], {"title": "X"}, None]
        for invalid_input in invalid_inputs:
            with self.subTest(invalid_input=invalid_input), self.assertRaises(TypeError):
                search_books(invalid_input)


if __name__ == "__main__":
    unittest.main()