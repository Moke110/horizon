"""Active Crossref search source."""
from information_sources.doi_providers import CrossrefProvider
from information_sources.academic import public_configuration as configuration, search_existing

NAME = "Crossref"
KEY_LABEL = None


def search(home, query):
    return search_existing(home, CrossrefProvider, "crossref", NAME, query)
