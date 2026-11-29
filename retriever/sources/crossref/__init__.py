"""Active Crossref search source."""
from retriever.doi_providers import CrossrefProvider
from retriever.academic import public_configuration as configuration, search_existing

NAME = "Crossref"
KEY_LABEL = None


def search(home, query):
    return search_existing(home, CrossrefProvider, "crossref", NAME, query)
