"""Active arXiv search source."""
from information_sources.academic_providers import ArxivProvider
from information_sources.academic import public_configuration as configuration, search_existing

NAME = "arXiv"
KEY_LABEL = None


def search(home, query):
    return search_existing(home, ArxivProvider, "arxiv", NAME, query, native_expression=True)
