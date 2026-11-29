"""Thin adapters of the YouTube Analytics API (``reports.query``) and the YouTube Reporting API (bulk reports), with
the channel owner's OAuth token (``ytauth``), urllib, no logic.

As in ``youtube``, every function charges ``quota`` (bucket ``analytics``) *before* the call and returns the raw
payload; ``transport`` ``(method, params) -> payload`` replaces HTTP in tests. Methods: ``yta.query`` (the
``reports.query`` parameters), ``ytr.jobs.list``, ``ytr.jobs.create`` (``reportTypeId``, ``name``),
``ytr.reports.list`` (``jobId``, ``pageToken``), ``ytr.download`` (``url``: a report's ``downloadUrl``; the CSV
text). The bearer token is only ever sent to a ``*.googleapis.com`` host.

Names checked against Google's docs (2026-11-29): retention is ``dimensions=elapsedVideoTimeRatio`` with
``audienceWatchRatio`` and ``relativeRetentionPerformance`` (0-1) and a filter on exactly one video; totals are
``views``, ``averageViewDuration`` (seconds), ``averageViewPercentage``; thumbnail impressions and their CTR exist
only in the Reporting API report ``channel_reach_basic_a1`` (columns ``date,channel_id,video_id,
video_thumbnail_impressions,video_thumbnail_impressions_ctr``, one report a day; a new job also generates the 30
days before it, the first within 48 hours; reports stay 60 days, backfills 30).
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from cf.research import quota, ytauth
from cf.research.store import Store

ANALYTICS_URL = "https://youtubeanalytics.googleapis.com/v2/reports"
REPORTING_URL = "https://youtubereporting.googleapis.com/v1/"
REACH_REPORT = "channel_reach_basic_a1"
REACH_JOB_NAME = "cf-research reach"
TIMEOUT_S = 60

Transport = Callable[[str, dict], Any]


class AnalyticsError(Exception):
    """The Analytics or Reporting API answered with an error, or could not be reached."""


def _open(method: str, req: urllib.request.Request) -> bytes:
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            raw = resp.read()
            return gzip.decompress(raw) if resp.headers.get("Content-Encoding") == "gzip" else raw
    except urllib.error.HTTPError as exc:
        try:
            err = json.loads(exc.read().decode("utf-8")).get("error", {})
            msg = err.get("message", exc.reason) if isinstance(err, dict) else str(err)
        except (ValueError, AttributeError):
            msg = str(exc.reason)
        raise AnalyticsError(f"{method}: HTTP {exc.code}: {msg}") from None
    except urllib.error.URLError as exc:
        raise AnalyticsError(f"{method}: cannot reach the YouTube Analytics API: {exc.reason}") from None


def http_transport(method: str, params: dict) -> Any:
    """The real call of ``method`` (module docstring) with a fresh access token."""
    auth = {"Authorization": f"Bearer {ytauth.access_token()}"}
    params = {k: v for k, v in (params or {}).items() if v is not None}
    if method == "yta.query":
        req = urllib.request.Request(f"{ANALYTICS_URL}?{urllib.parse.urlencode(params)}", headers=auth)
    elif method == "ytr.jobs.list":
        req = urllib.request.Request(f"{REPORTING_URL}jobs?{urllib.parse.urlencode(params)}", headers=auth)
    elif method == "ytr.jobs.create":
        req = urllib.request.Request(f"{REPORTING_URL}jobs", data=json.dumps(params).encode(), method="POST",
                                     headers={**auth, "Content-Type": "application/json"})
    elif method == "ytr.reports.list":
        job = urllib.parse.quote(params.pop("jobId"), safe="")
        req = urllib.request.Request(f"{REPORTING_URL}jobs/{job}/reports?{urllib.parse.urlencode(params)}",
                                     headers=auth)
    elif method == "ytr.download":
        url = params["url"]
        host = urllib.parse.urlsplit(url).hostname or ""
        if urllib.parse.urlsplit(url).scheme != "https" or not host.endswith(".googleapis.com"):
            raise AnalyticsError(f"ytr.download: refusing a download URL outside googleapis.com: {host!r}")
        return _open(method, urllib.request.Request(url, headers={**auth, "Accept-Encoding": "gzip"})).decode("utf-8")
    else:
        raise ValueError(f"unknown method {method!r}")
    return json.loads(_open(method, req).decode("utf-8") or "{}")


def _call(store: Store, method: str, params: dict, transport: Transport | None) -> Any:
    if transport is None:
        ytauth.access_token()  # no token: fail before charging a unit
        transport = http_transport
    quota.charge(store, method)
    return transport(method, params)


def query(store: Store, *, start: str, end: str, metrics: str, dimensions: str | None = None,
          filters: str | None = None, transport: Transport | None = None) -> dict:
    """``reports.query`` of the owner's channel (``ids=channel==MINE``) from ``start`` to ``end`` (YYYY-MM-DD)."""
    params = {"ids": "channel==MINE", "startDate": start, "endDate": end, "metrics": metrics}
    if dimensions:
        params["dimensions"] = dimensions
    if filters:
        params["filters"] = filters
    return _call(store, "yta.query", params, transport)


def table(payload: dict) -> list[dict]:
    """The rows of a ``reports.query`` result as dicts keyed by column name."""
    names = [h["name"] for h in payload.get("columnHeaders") or []]
    return [dict(zip(names, row)) for row in payload.get("rows") or []]


def jobs_list(store: Store, *, page_token: str | None = None, transport: Transport | None = None) -> dict:
    return _call(store, "ytr.jobs.list", {"pageToken": page_token}, transport)


def job_create(store: Store, report_type: str = REACH_REPORT, name: str = REACH_JOB_NAME, *,
               transport: Transport | None = None) -> dict:
    """Create a reporting job (YouTube then generates one report a day, plus the 30 days before)."""
    return _call(store, "ytr.jobs.create", {"reportTypeId": report_type, "name": name}, transport)


def reports_list(store: Store, job_id: str, *, page_token: str | None = None,
                 transport: Transport | None = None) -> dict:
    return _call(store, "ytr.reports.list", {"jobId": job_id, "pageToken": page_token}, transport)


def download(store: Store, url: str, *, transport: Transport | None = None) -> str:
    return _call(store, "ytr.download", {"url": url}, transport)


def _int(v) -> int | None:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _float(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def parse_reach_csv(text: str) -> list[dict]:
    """``[{"day": "YYYY-MM-DD", "video_id", "impressions", "ctr", "ctr_raw", "ctr_scale"}]`` of a
    ``channel_reach_basic_a1`` CSV. Google calls the CTR a percentage computed as clicks over impressions and does
    not say which scale the CSV uses, so the scale is decided once per file: any value above 1 makes the whole file
    ``percent`` (``ctr`` = raw / 100), else ``ratio``. A percent file whose every CTR is at most 1 % reads as a
    ratio; ``ctr_raw`` keeps the value as given."""
    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        d, vid = (r.get("date") or "").strip(), (r.get("video_id") or "").strip()
        if not vid or len(d) != 8 or not d.isdigit():
            continue
        rows.append({"day": f"{d[:4]}-{d[4:6]}-{d[6:]}", "video_id": vid,
                     "impressions": _int(r.get("video_thumbnail_impressions")),
                     "ctr_raw": _float(r.get("video_thumbnail_impressions_ctr"))})
    scale = "percent" if any((x["ctr_raw"] or 0) > 1 for x in rows) else "ratio"
    return [{**x, "ctr": None if x["ctr_raw"] is None else
             (round(x["ctr_raw"] / 100, 6) if scale == "percent" else x["ctr_raw"]), "ctr_scale": scale}
            for x in rows]
