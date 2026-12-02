"""Active PubMed collection."""
from information_sources import ncbi
from information_sources.ncbi import configuration

NAME = "PubMed"
CONFIG_KEY = "ncbi"
KEY_LABEL = "NCBI API Key（可选）"


def search(home, query):
    return ncbi.search(home, "pubmed", query)
