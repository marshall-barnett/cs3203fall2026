"""Best selling book recommendations for Best Price Book Aid (Group G, Daouda Tandian).

Design:
  Feature name: BookRecommender    Classes: BookRecommender, UserProfile, Book
  Methods:      getReadingHistory(), getPreferences(), generateRecommendations(), hasMinimumHistory()
  Variables:    readingHistory, preferences, recommendedBooks, minHistoryThreshold

The home page shows the best selling books before the visitor uses the search bar, so
generateRecommendations works with an empty history and no preferences. Then:
  * books the reader already read are left out;
  * chosen genres narrow the list;
  * with no chosen genre, a reader who has finished at least MIN_HISTORY_THRESHOLD different
    books (hasMinimumHistory) gets the best sellers in the genres they already read;
  * results are ordered by sales rank, best seller first.

The ranks in CATALOG are sample data. Replace them with real sales figures (for example from
the Amount Sold component) when they are available.

Behaviour follows the test-driven development plan: a value of the wrong type raises
TypeError, and an unusable value (negative threshold, too many books) raises ValueError.
"""

from dataclasses import dataclass

MIN_HISTORY_THRESHOLD = 3
MAX_RECOMMENDATIONS = 5
MIN_USERNAME_LENGTH = 2
MAX_USERNAME_LENGTH = 30
MAX_HISTORY_BOOKS = 50
MAX_TITLE_LENGTH = 200
GENRE_KEY = "genre"
GENRES_KEY = "genres"
SEQUENCE_TYPES = (list, tuple, set)
TITLE_SEPARATORS = ("\n", ";")
UNRANKED = float("inf")


@dataclass(frozen=True)
class Book:
    """One catalog entry. sales_rank 1 is the best seller."""

    title: str
    author: str
    genre: str
    sales_rank: float = UNRANKED


CATALOG = [
    Book("To Kill a Mockingbird", "Harper Lee", "classic", 1),
    Book("1984", "George Orwell", "classic", 2),
    Book("The Hobbit", "J.R.R. Tolkien", "fantasy", 3),
    Book("Pride and Prejudice", "Jane Austen", "classic", 4),
    Book("Dune", "Frank Herbert", "sci-fi", 5),
    Book("And Then There Were None", "Agatha Christie", "mystery", 6),
    Book("Sapiens", "Yuval Noah Harari", "nonfiction", 7),
    Book("Atomic Habits", "James Clear", "nonfiction", 8),
    Book("Gone Girl", "Gillian Flynn", "mystery", 9),
    Book("Ender's Game", "Orson Scott Card", "sci-fi", 10),
    Book("Educated", "Tara Westover", "nonfiction", 11),
    Book("The Girl with the Dragon Tattoo", "Stieg Larsson", "mystery", 12),
    Book("The Name of the Wind", "Patrick Rothfuss", "fantasy", 13),
    Book("Foundation", "Isaac Asimov", "sci-fi", 14),
    Book("Mistborn", "Brandon Sanderson", "fantasy", 15),
    Book("Neuromancer", "William Gibson", "sci-fi", 16),
    Book("I, Robot", "Isaac Asimov", "sci-fi", 17),
    Book("A Wizard of Earthsea", "Ursula K. Le Guin", "fantasy", 18),
    Book("Snow Crash", "Neal Stephenson", "sci-fi", 19),
    Book("The Left Hand of Darkness", "Ursula K. Le Guin", "sci-fi", 20),
]
GENRES = sorted({book.genre for book in CATALOG})


def _normalize(text: str) -> str:
    """Trim and lowercase so ' Sci-Fi ' and 'sci-fi' count as the same thing."""
    return " ".join(text.split()).lower()


def _check_title(title) -> str:
    if not isinstance(title, str):
        raise TypeError("every book title must be a string")
    if len(title) > MAX_TITLE_LENGTH:
        raise ValueError(f"a book title is longer than {MAX_TITLE_LENGTH} characters")
    return _normalize(title)


def _check_history(reading_history) -> list[str]:
    """The history as normalized titles, or TypeError / ValueError."""
    if not isinstance(reading_history, list):
        raise TypeError("readingHistory must be a list of book titles")
    if len(reading_history) > MAX_HISTORY_BOOKS:
        raise ValueError(f"readingHistory has more than {MAX_HISTORY_BOOKS} books")
    return [_check_title(title) for title in reading_history]


def _raw_genres(preferences) -> list:
    """Every genre value in a preferences dictionary, before cleaning."""
    if not isinstance(preferences, dict):
        raise TypeError("preferences must be a dictionary")
    raw = [preferences[GENRE_KEY]] if GENRE_KEY in preferences else []
    extra = preferences.get(GENRES_KEY, [])
    if not isinstance(extra, SEQUENCE_TYPES):
        raise TypeError("preferences['genres'] must be a list of strings")
    return raw + list(extra)


def _genres_from(preferences) -> set[str]:
    """Normalized genres from {"genre": "sci-fi"} or {"genres": ["sci-fi", "fantasy"]}."""
    raw = _raw_genres(preferences)
    if not all(isinstance(genre, str) for genre in raw):
        raise TypeError("genre names must be strings")
    return {_normalize(genre) for genre in raw if _normalize(genre)}


def parse_titles(text: str) -> list[str]:
    """Split text typed on the website into book titles (one per line, or separated by ';')."""
    if not isinstance(text, str):
        raise TypeError("the book list must be text")
    for separator in TITLE_SEPARATORS:
        text = text.replace(separator, TITLE_SEPARATORS[0])
    return [title.strip() for title in text.split(TITLE_SEPARATORS[0]) if title.strip()]


def has_minimum_history(reading_history, min_history_threshold=MIN_HISTORY_THRESHOLD) -> bool:
    """True when the reader finished at least min_history_threshold different books.

    Duplicate titles count once. A threshold of 0 is always met.
    """
    if isinstance(min_history_threshold, bool) or not isinstance(min_history_threshold, int):
        raise TypeError("minHistoryThreshold must be an integer")
    if min_history_threshold < 0:
        raise ValueError("minHistoryThreshold cannot be negative")
    return len(set(_check_history(reading_history))) >= min_history_threshold


def _target_genres(reading_history, preferences, min_history_threshold, books) -> set[str]:
    """The genres to show: the chosen ones, else (with enough history) the genres already read, else all."""
    chosen = _genres_from(preferences)
    if chosen or not has_minimum_history(reading_history, min_history_threshold):
        return chosen
    read = set(_check_history(reading_history))
    return {_normalize(book.genre) for book in books if _normalize(book.title) in read}


def generate_recommendations(
    reading_history,
    preferences,
    min_history_threshold=MIN_HISTORY_THRESHOLD,
    catalog=None,
    limit=MAX_RECOMMENDATIONS,
) -> list[Book]:
    """The best selling books for this reader, best seller first. [] when nothing matches."""
    books = CATALOG if catalog is None else catalog
    already_read = set(_check_history(reading_history))
    genres = _target_genres(reading_history, preferences, min_history_threshold, books)
    candidates = [
        book
        for book in books
        if _normalize(book.title) not in already_read and (not genres or _normalize(book.genre) in genres)
    ]
    return sorted(candidates, key=lambda book: (book.sales_rank, book.title))[:limit]


class UserProfile:
    """One reader's username, reading history and preferences."""

    def __init__(self, username, reading_history=None, preferences=None):
        self.username = self._validate_username(username)
        self._reading_history = []
        self._preferences = {GENRES_KEY: []}
        for title in reading_history or []:
            self.add_book(title)
        if preferences:
            self.set_genres(sorted(_genres_from(preferences)))

    @staticmethod
    def _validate_username(username) -> str:
        if not isinstance(username, str):
            raise TypeError("username must be a string")
        if not MIN_USERNAME_LENGTH <= len(username) <= MAX_USERNAME_LENGTH:
            raise ValueError(f"username must have {MIN_USERNAME_LENGTH} to {MAX_USERNAME_LENGTH} characters")
        if not username.replace("_", "").isalnum():
            raise ValueError("username may only contain letters, numbers and underscores")
        return username

    def add_book(self, title) -> None:
        """Record a finished book. Repeats are ignored."""
        clean = " ".join(title.split()) if isinstance(title, str) else title
        key = _check_title(clean)
        if not key:
            raise ValueError("title cannot be empty")
        if key not in {_normalize(known) for known in self._reading_history}:
            self._reading_history.append(clean)

    def set_genres(self, genres) -> None:
        if not isinstance(genres, SEQUENCE_TYPES):
            raise TypeError("genres must be a list of strings")
        self._preferences = {GENRES_KEY: sorted(_genres_from({GENRES_KEY: genres}))}

    def get_reading_history(self) -> list[str]:
        """A copy, so callers cannot change the stored list."""
        return list(self._reading_history)

    def get_preferences(self) -> dict:
        return {GENRES_KEY: list(self._preferences[GENRES_KEY])}


class BookRecommender:
    """Ties a UserProfile to the recommendation rules."""

    def __init__(self, profile, catalog=None, min_history_threshold=MIN_HISTORY_THRESHOLD):
        if not isinstance(profile, UserProfile):
            raise TypeError("profile must be a UserProfile")
        self.profile = profile
        self.catalog = CATALOG if catalog is None else catalog
        self.minHistoryThreshold = min_history_threshold

    def get_reading_history(self) -> list[str]:
        return self.profile.get_reading_history()

    def get_preferences(self) -> dict:
        return self.profile.get_preferences()

    def has_minimum_history(self) -> bool:
        return has_minimum_history(self.get_reading_history(), self.minHistoryThreshold)

    def generate_recommendations(self) -> list[Book]:
        return generate_recommendations(
            self.get_reading_history(), self.get_preferences(), self.minHistoryThreshold, self.catalog
        )


# Names used on the unit sheet (camelCase), kept as aliases of the PEP 8 functions.
hasMinimumHistory = has_minimum_history
generateRecommendations = generate_recommendations
