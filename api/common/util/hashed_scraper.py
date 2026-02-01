import requests


def get_scheduler_data(scheduler_id) -> dict:
    api_key = "eb451be4e1ba0cf99f875a267a42239a"

    url = "http://api.hashscraper.com/api/get_results"

    headers = {"Content-Type": "application/json; version=2"}

    data = {"api_key": api_key, "schedule_result_id": scheduler_id, "page": "1"}

    response = requests.post(url, headers=headers, json=data)
    r = response.json()

    return r
