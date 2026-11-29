from information_sources import serpapi


NAME = "SerpApi · DuckDuckGo"
KEY_LABEL = "SerpApi API Key"
CONFIG_KEY = "serpapi"
configuration = serpapi.configuration


def search(home, query):
    return serpapi.search(home, "duckduckgo", query)
