"""Google Scholar search results supplied by SerpApi."""
from information_sources import serpapi
from information_sources.serpapi import configuration


NAME = "SerpApi · Google Scholar"
CONFIG_KEY = "serpapi"
KEY_LABEL = "SerpApi API Key"


def search(home, query):
    return serpapi.search(home, "google_scholar", query)
