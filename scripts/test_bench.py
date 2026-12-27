"""Offline checks for the cache benchmark. Run with python3 scripts/test_bench.py."""
import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import bench


class BenchTest(unittest.TestCase):
    def test_stream_requires_text_usage_finish_and_done(self):
        events = [
            {"choices": [{"delta": {"content": "OK"}}]},
            {"choices": [{"delta": {}, "finish_reason": "stop"}]},
            {"usage": {"completion_tokens": 2}, "choices": []},
        ]
        frames = [f"data: {json.dumps(event)}\n\n" for event in events] + ["data: [DONE]\n\n"]

        def read(lines):
            stream = io.BytesIO("".join(lines).encode())
            with patch("urllib.request.urlopen", return_value=stream):
                return bench.Client("http://localhost", "test").chat([], 16)

        self.assertEqual(read(frames)["content"], "OK")
        for i in range(len(frames)):
            with self.subTest(missing=i), self.assertRaises(RuntimeError):
                read(frames[:i] + frames[i + 1:])
        with self.assertRaises(RuntimeError):
            read(['data: {"error":"failed"}\n\n'] + frames)

    def test_snapshot_waits_for_writes_and_restores(self):
        def metrics(outbound, inbound):
            return io.BytesIO((f"flare_host_cache_outbound_in_flight {outbound}\n"
                               f"flare_host_cache_inbound_in_flight {inbound}\n"
                               "flare_active_requests 0\n").encode())

        client = bench.Client("http://localhost", "test")
        timeline = [metrics(1, 0), metrics(0, 1), metrics(0, 0)]
        with patch("urllib.request.urlopen", side_effect=timeline), patch("time.sleep") as wait:
            snapshot = bench.cache_snapshot(client)
        self.assertEqual(wait.call_count, 2)
        self.assertEqual(snapshot["host_cache_inbound_in_flight"], 0)
        with patch("urllib.request.urlopen", return_value=metrics(0, 1)), self.assertRaises(TimeoutError):
            bench.cache_snapshot(client, timeout=0)

    def run_branch(self, *, hit=1, reused=98, replay=123, answer="27481359", completed=4):
        def reply(content, prompt, cached):
            usage = {"prompt_tokens": prompt, "prompt_tokens_details": {"cached_tokens": cached},
                     "completion_tokens": 2}
            return {"content": content, "usage": usage, "ttft_s": 0.02, "finish_reason": "stop"}

        def snapshot(count, hits=0, tokens=0):
            return dict(requests_completed_total=count, requests_failed_total=0, requests_cancelled_total=0,
                        host_cache_fetch_failed_total=0, host_cache_store_failed_total=0,
                        host_cache_hits_total=hits, host_cache_reused_tokens_total=tokens,
                        host_cache_bytes_in_total=77 * hits, cached_kv_pages=5 + hits,
                        host_cache_memory_bytes=1000, snapshot_evictions_total=int(count > 0))

        client = Mock()
        client.chat.side_effect = [reply("OK", 100, 0), reply("OK", 125, 100),
                                   reply(answer, 123, 98), reply("27481359", 123, replay)]
        counters = [snapshot(0), snapshot(2), snapshot(3, hit, reused), snapshot(completed, hit, reused)]
        with patch.object(bench, "cache_snapshot", side_effect=counters), patch("builtins.print"):
            return bench.suite_branch(client, SimpleNamespace(prefix_tokens=128, turns=2, runs=1))

    def test_verified_restore(self):
        result = self.run_branch()
        self.assertEqual(result["cached_page_delta"], 1)
        self.assertEqual(result["host_bytes_in"], 77)

    def test_rejects_misses_wrong_answers_and_interference(self):
        for change in (dict(hit=0), dict(reused=4), dict(replay=98), dict(answer="wrong"), dict(completed=5)):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                self.run_branch(**change)


if __name__ == "__main__":
    unittest.main()
