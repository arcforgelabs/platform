"""One closed day on one dedicated OpenAI text key. Read only.

An installed service must inject a private reporting-only credential callback,
a complete key history and a trusted clock. No customer-selected URLs. No
inference API, redirects, retries or request/response logging.
"""
from collections import Counter
import http.client
import json
import re
from urllib.parse import urlencode

from openai_reconciliation import DAY, require, supplier


def _pairs(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def _bad_number(_):
    raise ValueError("invalid report number")


def _usage(raw, project, key, start, calls):
    page = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_bad_number)
    require(page["object"] == "page" and page["has_more"] is False and page.get("next_page") is None)
    bucket, = page["data"]
    require(bucket["object"] == "bucket" and type(bucket["start_time"]) is int
            and type(bucket["end_time"]) is int and bucket["start_time"] == start // 1000
            and bucket["end_time"] == (start + DAY) // 1000)
    counts = {}
    require(type(calls) is list and calls)
    for row in calls:
        require(row["project"] == project and row["keyRef"] == key and row["supplier"] == "openai"
                and type(row["at"]) is int and start <= row["at"] < start + DAY)
        require(type(row["model"]) is str and row["model"])
        require(all(type(row[k]) is int and row[k] >= 0 for k in ("input", "output", "cached")))
        require(row["cached"] <= row["input"])
        counts.setdefault(row["model"], Counter()).update(
            num_model_requests=1, input_tokens=row["input"],
            output_tokens=row["output"], input_cached_tokens=row["cached"])
    for item in bucket["results"]:
        require(item["object"] == "organization.usage.completions.result"
                and item["project_id"] == project and item["api_key_id"] == key
                and item["batch"] is False and item["model"] in counts)
        expected = counts.pop(item["model"])
        require(all(type(item[name]) is int and item[name] == n for name, n in expected.items()))
        cached_text = item.get("input_cached_text_tokens", item["input_cached_tokens"])
        require(type(cached_text) is int and cached_text == item["input_cached_tokens"])
        for field in ("input_audio_tokens", "output_audio_tokens", "input_image_tokens",
                      "input_cached_audio_tokens", "input_cached_image_tokens",
                      "output_image_tokens"):
            value = item.get(field, 0)
            require(type(value) is int and value == 0)
    require(not counts)


def _get(token, path):
    require(type(token) is str and re.fullmatch(r"sk-admin-[!-~]{12,500}", token))
    conn = http.client.HTTPSConnection("api.openai.com", timeout=15)
    try:
        conn.request("GET", path, headers={"Authorization": "Bearer " + token,
                     "Accept": "application/json", "Cache-Control": "no-store"})
        response = conn.getresponse()
        require(response.status == 200 and response.headers.get_content_type() == "application/json")
        data = response.read(2000001)
        require(0 < len(data) <= 2000000 and response.length in (None, 0))
        return data.decode("utf-8")
    finally:
        conn.close()


class Reports:
    """Require exact consumption of a freshly matched report, never a cached total."""

    def __init__(self, authority):
        self.authority = authority
        self.pending = None

    def complete_key_day(self, project, key, start, calls):
        self.pending = None
        try:
            a = self.authority
            now = a.now_ms()
            require(type(start) is int and start >= 0 and start % DAY == 0
                    and type(now) is int and start + DAY <= now < start + 34 * DAY)
            require(a.authoritative_time(now) is True)
            require(re.fullmatch("proj_[a-zA-Z0-9_-]{1,175}", project)
                    and re.fullmatch("(?!sk-)[a-zA-Z0-9_-]{1,180}", key))
            require(a.exclusive_text_key(project, key, start, start + DAY) is True)
            token = a.verified_reporting_token(project)
            query = urlencode(dict(start_time=start // 1000, end_time=(start + DAY) // 1000,
                                  bucket_width="1d", api_key_ids=key, project_ids=project,
                                  group_by=["project_id", "api_key_id", "model", "batch"]), doseq=True)
            raw = _get(token, "/v1/organization/usage/completions?" + query)
            _usage(raw, project, key, start, calls)
            # The shared supplier parser constructs the only permitted costs
            # request. Save its exact bytes for the immediately following compare.
            captured = []
            def read(path):
                data = _get(token, path)
                captured.append((path, data))
                return data
            supplier(read, project, key, start)
            pair, = captured
            end = a.now_ms()
            require(type(end) is int and now <= end < now + 60000 and a.authoritative_time(end) is True)
            require(a.exclusive_text_key(project, key, start, start + DAY) is True)
            self.pending = (*pair, now)
            return True
        except Exception:
            return False

    def read_costs(self, path):
        pending, self.pending = self.pending, None
        require(pending is not None and path == pending[0])
        now = self.authority.now_ms()
        require(type(now) is int and pending[2] <= now < pending[2] + 60000
                and self.authority.authoritative_time(now) is True)
        return pending[1]
