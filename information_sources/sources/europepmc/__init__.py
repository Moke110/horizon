"""Active Europe PMC search source."""
from information_sources.academic_providers import EuropePMCProvider
from information_sources.academic import public_configuration as configuration, search_existing

NAME = "Europe PMC"
KEY_LABEL = None


def search(home, query):
    return search_existing(home, EuropePMCProvider, "europepmc", NAME, query, native_expression=True)
