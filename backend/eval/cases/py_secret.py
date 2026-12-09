import requests

API_TOKEN = "ghp_9f8e7d6c5b4a3f2e1d0c"


def fetch_repos(user):
    headers = {"Authorization": f"token {API_TOKEN}"}
    return requests.get(f"https://api.github.com/users/{user}/repos", headers=headers)
