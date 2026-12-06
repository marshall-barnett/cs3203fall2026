"""Filter book listings using a course-related keyword."""


class BookKeywordFilter:
    """Store and retrieve book listings that match a course keyword.

    A keyword is matched case-insensitively against each listing's title,
    author, ISBN, and optional keywords field. Every word in a multi-word
    query must appear somewhere in the combined searchable text.
    """

    def __init__(self, courseKeyword="", bookList=None):
        self.courseKeyword = courseKeyword
        self.bookList = list(bookList) if bookList is not None else []
        self.matchingBooks = []

    def filterBooksByCourseKeyword(self, books, keyword):
        """Filter ``books`` and save the matches in ``matchingBooks``.

        Empty or whitespace-only keywords return no matches. A missing
        searchable field is treated as an empty string.
        """
        if not isinstance(keyword, str):
            raise TypeError("Course keyword must be a string.")

        self.courseKeyword = keyword.strip()
        self.bookList = list(books)

        if not self.courseKeyword:
            self.matchingBooks = []
            return []

        search_words = self.courseKeyword.casefold().split()
        matches = []

        for book in self.bookList:
            searchable_text = " ".join(
                str(book.get(field, "") or "")
                for field in ("title", "author", "isbn", "keywords")
            ).casefold()

            if all(word in searchable_text for word in search_words):
                matches.append(book)

        self.matchingBooks = matches
        return self.getMatchingBooks()

    def getMatchingBooks(self):
        """Return the most recent matching results."""
        return list(self.matchingBooks)
