#!/usr/bin/env python3
"""The default Reddit lane uses third-party services before the official API (no network)."""

from __future__ import annotations

import argparse
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import collect
from collect import EVIDENCE_VALIDATOR

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "evidence_scout"
FAILED = {"ok": False, "status_code": 500, "body": None}


def load(name):
    return {"ok": True, "status_code": 200, "body": json.loads((FIXTURES / name).read_text(encoding="utf-8"))}


def make_args(**kw):
    base = dict(limit=3, days=36500, customer_segment="", hypothesis_id="H1", apify_item_cap=300, query_limit=12, geo="US",
                topic="unpaid invoices", problem_keywords="", workaround_keywords="", locale="", language="en",
                sampling_frame="topic_led_voc", reddit_comment_posts=2)
    return argparse.Namespace(**{**base, **kw})


def run(args=None, queries=("late invoice",), sc=True, apify=True, search=None, thread=None, actor=None, official=None, call=None):
    def secret(*names):
        if "APIFY_TOKEN" in names:
            return ("APIFY_TOKEN", "a") if apify else (None, None)
        return ("SCRAPECREATORS_API_KEY", "k") if sc else (None, None)

    def sc_get(url, **_kw):
        return (search or load("scrapecreators_reddit_search_sample.json")) if "/search?" in url \
            else (thread or load("scrapecreators_reddit_thread_sample.json"))
    actor = mock.Mock(return_value=actor or load("apify_reddit_sample.json"))
    official = official or mock.Mock(return_value=([], {"status": "missing_credentials", "query_ledger": []}))
    sc_get = mock.Mock(side_effect=sc_get)
    with mock.patch.object(collect, "get_secret", side_effect=secret), \
            mock.patch.object(collect, "collect_reddit_official", official), \
            mock.patch.object(collect, "reddit_token", return_value=(None, {"status": "missing_credentials"})), \
            mock.patch("providers.scrapecreators_reddit.http_get", sc_get), \
            mock.patch("providers.apify_reddit.http_post", actor), tempfile.TemporaryDirectory() as d:
        if call:
            return call(Path(d))
        records, summary = collect.collect_reddit(args or make_args(), list(queries), Path(d))
        raw = json.loads((Path(d) / "raw" / "reddit.json").read_text())
    return argparse.Namespace(records=records, summary=summary, raw=raw, sc=sc_get, actor=actor, official=official)


class RedditRouteTests(unittest.TestCase):
    def test_scrapecreators_answers_first_and_comments_are_added(self):
        out = run()
        self.assertEqual(out.summary["status"], "ok")
        out.actor.assert_not_called()
        out.official.assert_not_called()
        self.assertEqual({r["source"] for r in out.records}, {"reddit", "reddit_comment"})
        self.assertEqual({r["retrieval_backend"] for r in out.records}, {"scrapecreators_reddit"})
        self.assertTrue(out.raw["conversations"])
        self.assertLessEqual(len(out.raw["conversations"]), 2)
        ids = [r["source_record_id"] for r in out.records]
        self.assertEqual(len(ids), len(set(ids)))
        for r in out.records:
            self.assertEqual([e.message for e in EVIDENCE_VALIDATOR.iter_errors(r)], [])
            self.assertTrue(any(m.get("query_id") for m in r["discovery_memberships"]))

    def test_apify_takes_over_when_scrapecreators_fails(self):
        for failure in (FAILED, {"ok": False, "status_code": 402, "error": "insufficient_credits"}):
            out = run(search=failure, thread=FAILED)
            out.official.assert_not_called()
            self.assertEqual({r["retrieval_backend"] for r in out.records}, {"apify_reddit"})
            self.assertEqual(out.summary["query_ledger"][0]["status"], "ok")
            self.assertEqual(out.summary["status"], "partial")  # the full comment threads could not be read
            self.assertEqual(out.raw["skipped_backends"][0]["backend"], "scrapecreators_reddit")

    def test_apify_alone_works_without_a_scrapecreators_key(self):
        out = run(sc=False)
        self.assertTrue(out.records)
        self.assertEqual({row["status"] for row in out.summary["comment_request_ledger"]
                          if row["status"] != "not_selected_by_discussion_limit"}, {"missing_credentials"})

    def test_apify_item_cap_holds_across_queries(self):
        out = run(make_args(limit=2, apify_item_cap=10), queries=("one", "two"), sc=False)
        self.assertEqual(out.actor.call_count, 1)

    def test_official_api_is_the_last_resort(self):
        post = {"source": "reddit"}
        official = mock.Mock(return_value=([post], {"status": "ok", "query_ledger": [{"status": "ok"}]}))
        with mock.patch.object(collect, "reddit_api_sunset_reached", return_value=False):
            out = run(sc=False, apify=False, official=official)
        self.assertEqual(out.records, [post])
        self.assertEqual(out.summary["third_party_status"], "missing_credentials")
        with mock.patch.object(collect, "reddit_api_sunset_reached", return_value=True):
            out = run(sc=False, apify=False, official=mock.Mock())
        out.official.assert_not_called()
        self.assertEqual((out.records, out.summary["status"]), ([], "missing_credentials"))

    def test_failure_is_not_reported_as_an_empty_search(self):
        out = run(search=FAILED, actor=FAILED)
        self.assertEqual(out.records, [])
        self.assertNotEqual(out.summary["status"], "ok")
        self.assertIsNone(out.summary["query_ledger"][0]["returned_count"])

    def test_empty_answers_from_both_services_are_a_searched_empty_sample(self):
        out = run(search={"ok": True, "status_code": 200, "body": {"posts": []}}, actor={"ok": True, "status_code": 201, "body": []})
        self.assertEqual((out.summary["status"], out.summary["query_ledger"][0]["returned_count"]), ("ok", 0))
        out.official.assert_not_called()

    def test_posts_older_than_the_window_are_dropped(self):
        self.assertEqual(run(make_args(days=0)).records, [])

    def test_reviewed_discussion_uses_scrapecreators(self):
        thread = load("scrapecreators_reddit_thread_sample.json")
        url = "https://www.reddit.com" + thread["body"]["post"]["permalink"] if thread["body"]["post"].get("permalink", "").startswith("/") \
            else thread["body"]["post"].get("permalink") or thread["body"]["post"]["url"]
        binding = {"subject_entity_id": "e1", "collection_locator": url, "collection_source_lane": "external_forums_communities"}
        with mock.patch.object(collect, "generic_entity_binding", return_value=(binding, "authorized")):
            records, summary = run(call=lambda d: collect.collect_reviewed_reddit_target(make_args(), d))
        self.assertIn(summary["status"], {"ok", "partial"})
        self.assertEqual({r["source"] for r in records}, {"reddit", "reddit_comment"})
        self.assertEqual({r["retrieval_backend"] for r in records}, {"scrapecreators_reddit"})


if __name__ == "__main__":
    unittest.main()
