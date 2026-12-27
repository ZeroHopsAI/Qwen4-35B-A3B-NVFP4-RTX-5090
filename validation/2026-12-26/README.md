# Restoring a chat branch on one RTX 5090

**v2 reuses GPU cache pages when branching a long chat.** A fork benefits
when the original recurrent state has moved to host memory while a later
turn on the GPU still holds the same KV pages.
[Hyperflare #1482](https://github.com/NVIDIA/hyperflare-inference/pull/1482)
lets the scheduler reuse those pages and fetch just the continuation state.
The model still needs that state to resume correctly.

With the [startup fix](#server-startup-on-one-nvme-drive), v2
started in **25.3–25.6 s** on one RTX 5090. Branch TTFT fell from **200.2 ms
on v1 to 44.5 ms** on v2. Both retrieved all nine codes on each
launch. See the [answer checks](QUALITY.md#startup-fix) for the missed
acknowledgment and precision results.

## Restoring a branch with #1482

The fork reused 73,822 of 73,854 prompt tokens on every completed run.
It reached the first token **4.59× faster** with CPU compression enabled.
All five pairs improved. Ordinary appends and GPU replays barely changed.

| Median across five fresh launch pairs | Parent `3b27f0db` | Merge `6b10da9d` |
| --- | ---: | ---: |
| Branch TTFT, ms [min, max] | 186.1 [159.9, 197.2] | 40.5 [38.0, 41.6] |
| Host bytes in, MiB | 565.81 | 70.38 |
| Net increase in cached GPU pages | 1,154 | 1 |
| Append TTFT, ms | 18.97 | 18.79 |
| GPU replay TTFT, ms | 6.97 | 6.91 |
| Uncached 73,827-token TTFT, ms | 2,264 | 2,260 |

The difference is exactly 1,153 complete 64-token KV pages. Host bytes
come from `flare_host_cache_bytes_in_total`. They measure restore work.
The page count is a gauge delta. Neither measures peak VRAM or bus traffic.
Five pairs ran parent first. In pair four the merge reached the length
limit instead of acknowledging the **first uncached prompt**. That is a
failed attempt with no branch measurement. A sixth pair ran in reverse
order. The table uses complete pairs 1, 2, 3, 5 and 6. All 11 launches
that reached the fork returned the exact code on the fork and all replays.

In a second document with nine named vaults at different depths, five
launches (stock, trial, parent twice and merge) each returned all nine
codes. On 72 open-ended follow-ups the parent and merge agreed on 41
first-token argmaxes. The two parent runs agreed on 45. Across processes,
the same input and seed do not guarantee the same distribution.

We also repeated 72 probes within a process. Each probe reused the same
73,859 tokens, with `Cache-Control: no-store`, zero new snapshots and zero
inbound bytes. The intervening restore returned the right code and all
96 acknowledgments passed on each build. First-token argmax agreement
before vs after restore was 34/72 on the parent and 29/72 on the merge.
Even two passes **before** restore agreed only 38/72 and 30/72 respectively.
The first version of this diagnostic had a one-token mismatch in cached
length. The comparison above changes the synthetic assistant turn on the
fork from `OK` to `Noted.` to put both reads at the same boundary.

## Ordinary chat turns

[Hyperflare #1242](https://github.com/NVIDIA/hyperflare-inference/pull/1242)
reuses rendered chat prefixes over HTTP and changes which checkpoints
the server keeps. All five completed pairs improved on both appends and
replays. The cost of the host restore varied in both directions.

| Median time to first token | Parent `aba27e1c` | Merge `d1f710ec` |
| --- | ---: | ---: |
| Append | 34.12 ms | 19.28 ms |
| GPU replay | 17.35 ms | 7.73 ms |
| Branch | 172.01 ms | 178.43 ms |
| Uncached opening | 2,245 ms | 2,259 ms |

Both builds restored 565.81 MiB and added 1,154 cached pages at the fork.
They had 997,568 GPU KV tokens and 77 snapshots, with the same core and
server flags. Pair five failed on the parent's first follow-up before
host reuse. Pairs 1–4 and the reverse-order sixth pair completed. These
are separate comparisons with each merge's own parent. The percentages
cannot be added.

## Server comparison before the startup fix

In these earlier runs, stock means v1 and trial means v2 before the startup fix.

The full server upgrade also changes chat processing and scheduling.
With the default CPU codec, only **two of seven** fresh launch pairs
finished the fixed ledger correctly on both servers. In those two pairs,
median fork TTFT fell from 205.6 to 39.4 ms, append TTFT from 33.7 to
19.5 ms and replay TTFT from 19.5 to 5.2 ms.

Stock finished 5/7. It missed one opening and one first follow-up. The
trial finished 2/7 and missed five first follow-ups. All seven misses
occurred before the first host hit. The timings above are conditional on
success. Use the isolated merge comparison to assess #1482 itself.

### A setting that needs no rebuild

`KV_COMPRESSION=off ./serve.sh` stores raw checkpoints in the existing
host cache. It leaves the model, quantization and 32 GiB host budget
unchanged. Larger records can evict other conversations sooner.

| Same server with CPU codec vs off | Matched rounds | Fork TTFT | Host records before fork |
| --- | --- | ---: | ---: |
| Stock | 1, 2, 4 | 219.4 to 92.4 ms | 4.35 to 7.18 GiB |
| Trial | 1, 6 | 39.4 to 20.0 ms | 3.72 to 7.25 GiB |

These are medians of rounds where both codec settings passed on the same
server. With compression off, stock finished 4/7 and the trial finished
5/7. In the two rounds where both servers finished uncompressed (1 and 7),
median fork TTFT was 91.2 vs 19.6 ms. All other failures preceded host
reuse. The host figures are occupied record bytes, separate from the
reserved host budget. Keep compression on when retaining more histories
matters.

### Throughput and startup

Five alternating pairs, one run of each prompt per launch. The speed tests
ran even if the ledger failed. Medians in tokens/s at the usual temperature
of 1.0, with `xhigh` enabled for generation.

| Workload | Stock | Trial | Change | Faster trials |
| --- | ---: | ---: | ---: | ---: |
| Prefill, 32,797 tokens | 33,269 | 33,695 | +1.3% | 4/5 |
| Prefill, 131,346 tokens | 31,470 | 31,464 | −0.02% | 2/5 |
| One stream, prose | 357.7 | 359.0 | +0.4% | 2/5 |
| One stream, code | 468.0 | 453.2 | −3.2% | 2/5 |
| One stream, reasoning | 847.4 | 871.6 | +2.9% | 4/5 |
| Eight streams, code | 1,808.9 | 1,845.0 | +2.0% | 4/5 |

Prefill requested one token at 0.7 with thinking off. Divide uncached
tokens by TTFT, excluding the 0 or 13 shared template tokens. For decode,
use the three [fixed prompts](../../scripts/bench.py), seed 1091, warm
prefixes and a 768-token cap including reasoning. One stream measures
tokens after the first per second of decode. Eight streams use distinct
numbered code requests, seeds 194–201 and total tokens over wall time.
The cap truncated most answers, so these runs measure speed only.

On single-stream code the trial produced 2.59 vs 2.84 tokens per
verification round despite quicker rounds (5.59 vs 6.04 ms). At requested
zero, code throughput changed by −8.4% for one stream and +11.4% for eight.
The eight-stream zero run used uncached prompts and preceded the warm
1.0 run on both servers. Compare servers within a setting.

Before the [startup fix](#server-startup-on-one-nvme-drive), median startup
rose from **26.2 to 32.8 s** with the core already on local disk. Weight
loading took 12.9 vs 24.8 s. The separate embedding step took 6.2 vs 0.0 s
because the trial had already read the table in the background. Shutdown
fell from 4.0 to 1.6 s in that comparison.

### Server startup on one NVMe drive

[Hyperflare #929](https://github.com/NVIDIA/hyperflare-inference/pull/929)
started reading the 19.1 GiB RAM embedding table alongside 23.1 GiB of GPU
weights. On one Samsung 970 EVO, the GPU loaded just 5.8 GiB in the first
10 seconds, down from 17.7 GiB on v1. The #1482 parent and merge both
started in 32.9 s (median of six launches each).

Waiting for device reads to finish restored GPU loading to 13.2 s, but
startup still took 31.0 s. The table loader also changed from four 4 MiB
reads to as many as sixteen 8 MiB reads at once. Reading the same 2 GiB
of the table with direct I/O reached 1.71–1.79 GiB/s with sixteen readers
and 2.98 GiB/s with two, keeping the 8 MiB read size.

The [loader patch](../../patches/defer_ram_embeddings.patch) starts two
readers after the GPU weight transfers and lets the table load while
Hyperflare prepares kernels and graphs. This keeps at most 16 MiB of
table reads in flight. It applies to private RAM tables on a single
discrete GPU. Disk-backed and shared tables keep upstream behavior.

| Two fresh launches per build | v1 | v2 before fix | v2 fixed |
| --- | ---: | ---: | ---: |
| Server startup, s | 26.2, 26.1 | 32.7, 32.5 | **25.4, 25.3** |
| Docker launch to HTTP ready, s | 26.60, 26.45 | 33.13, 32.78 | 25.73, 25.60 |
| Docker launch to first correct answer, s | 26.82, 26.67 | 33.35, 33.01 | 25.95, 25.83 |

We ran unpatched v2, v1 and fixed v2, then reversed the order. The
delay-only test ran separately between v1 and fixed v2 in the first
round. Every launch used the same read-only core (`3f4744ea`), steering
off, eight streams, 77 snapshots, 997,568 KV tokens and a 32 GiB host
cache with CPU compression. The SSD read about 42.5 GiB through readiness
each time. We polled `/health` every 100 ms, checked the model and metrics,
then verified that a fresh request for 17 × 23 returned 391.

A third launch per build for a separate token check took 26.1 s on v1,
32.4 s on unpatched v2 and 25.6 s on fixed v2. Across all three launches,
the fix reduced median startup from **32.5 to 25.4 s**. The first correct
answer arrived after 33.01 vs 25.95 s, including Docker and the client.

The startup fix changed the `flare` binary from `e62a5612` to `2de9dbee`.
To reproduce the earlier build, omit the `git apply` step for
`defer_ram_embeddings.patch` in `flare-builder`. Use a separate image tag
and keep all server options identical.

## Reproduce the comparison

Use separate v1 and v2 checkouts and the same signed core. In each checkout,
build the image with `./build.sh` and start an isolated server with
`./serve.sh`. Run one server at a time with an empty cache on each launch.
The v2 launcher sets `--max-concurrency 8 --kv-cache-limit memory
--kv-cache-extend off` by default. Both versions use the same exporter.

Check `GET /v1/models` and the cache allocation log before timing. On the
December 26 export, both servers exposed vision, eight streams, 990,272
GPU KV tokens and 77 shared snapshots. The startup check used a different
signed core with 997,568 GPU KV tokens on every build.
With the newer [automatic sizing policy](https://github.com/NVIDIA/hyperflare-inference/pull/1359),
omitting the flags yielded two streams and a 1,048,576-token limit after
four weight loads. Disabling VMM extension alone still yielded two streams.
The 32 GiB host prefix cache stays enabled with the flags above.

Run the strict single-code benchmark from the **v2 checkout** against each
server in turn. Set `version` to match the server. This benchmark stops at
the first incorrect reply. The [nine-code comparison](QUALITY.md#startup-fix)
kept a fixed history and scored replies separately.

```bash
version=v2
python3 scripts/bench.py branch --label "$version" --output "/tmp/qwen4-branch-$version.json"
```

The benchmark uses a fixed synthetic ledger, 96 chat turns and three GPU
replays. It requires exact answers, completed streams, an uncached first
request, snapshot eviction, one host restore with matching reused tokens,
and full hits on the replays. Use `--turns` above your snapshot capacity.
`--prefix-tokens` controls approximate filler length. Time to first token
(TTFT) starts after JSON serialization and ends at the first nonempty text
delta. Timings include local HTTP and template processing.

## What changed

- The reference is the [December 17 recipe](../2026-12-17/README.md) at
  `ef77afa6` plus [#736](https://github.com/NVIDIA/hyperflare-inference/pull/736)
  and [#982](https://github.com/NVIDIA/hyperflare-inference/pull/982).
  A direct #1482 patch failed on ten files and a three-way application
  conflicted in eight. The scheduler and cache have changed substantially,
  including [#979](https://github.com/NVIDIA/hyperflare-inference/pull/979).
- v2 uses [682c0947](https://github.com/NVIDIA/hyperflare-inference/commit/682c094734b3d4df6addc0208d918a8b268be00c).
  It includes #982 and the updated optional response timing patch. The
  separate [#1486](https://github.com/NVIDIA/hyperflare-inference/pull/1486)
  VMM fix concerns host-backed GPU mappings. These tests disabled that
  extension and used Selene's in-memory host tier.
- For causal comparisons, each merge was built separately from its direct
  parent without local patches. The broader trial includes other changes,
  so its combined speedup cannot be attributed entirely to #1482.

## Run conditions

One RTX 5090 (32,607 MiB, driver 595.112.07), Ryzen 9 5900X, 125 GiB RAM.
The stock image was `sha256:f830296d72466a02fdf0f0cf0f353f0ef0ffa80c4b79f5e610c010304723d64e`.
A fresh export used the pinned Swift/NVIDIA hybrid (`0dc46632`) and DFlash2
(`cb9d9b21`), seven draft tokens, MXFP8 draft head, BF16 target head, W4A4
experts, inline NVFP4 KV, RAM-backed PLE, 4,096-token chunks, and no steering.
Direct runtime comparisons mounted one signed core read-only. The launcher
check used its normal writable cache mount in an isolated directory.
Its manifest SHA-256 was
`e5b893bd48f669338fccfccd101791aa5de5f6dcc5f1bb771ccf0e63158510a3`.
The scheduler used `balanced`. With CPU compression the host tier budgets
28 GiB for checkpoints and 4 GiB for prepared inputs.

Before the startup fix, the throughput tests used a binary built separately
from the same source and patch as the trial image. The two builds have
different executable digests (`080935db` and `e62a5612`). The packaged
image (`8d16608c`) reproduced the fork in 39.5 ms, with 73,801,728 bytes
restored and one extra cached page. It passed smoke and strict tool checks
but scored 8/10 on the separate tool and code suite.

## Other upstream candidates

- [Recipes #643](https://github.com/local-inference-lab/hyperflare-recipes/pull/643)
  combines GDN commit launches. A captured-kernel test matched all **70/70**
  state buffers across batches 1, 2, 4, 6 and 8, including masked slots and
  accepted counts 0 through 8. At batch 8 with four accepted positions the
  median rose from **634.9 to 679.9 µs** (60 timings per variant, alternating
  order, cold L2). At batch 1 both measured 86.0 µs. Keep the existing kernel.
- [Recipes #355](https://github.com/local-inference-lab/hyperflare-recipes/pull/355)
  makes the rounding of the recurrent update explicit. Across five seeds at
  batches 1 and 8, the one-step FP32 replay differed from direct verification
  at 7,827,512 of 23,592,960 elements (maximum absolute difference
  `2.98e-8`). The isolated change reduced that count to zero. The immediate
  BF16 outputs matched in both implementations. This is a separate export
  experiment and supplies no evidence of an end-to-end accuracy gain.
- [#736](https://github.com/NVIDIA/hyperflare-inference/pull/736) closed
  unmerged. [#965](https://github.com/NVIDIA/hyperflare-inference/pull/965)
  documents the masking contract and references
  [FlashInfer #444](https://github.com/local-inference-lab/flashinfer/pull/444).
  The pinned inline NVFP4 reader passed a GPU test with poisoned unused
  bytes at 19 lengths plus null and fully masked rows, three patterns and
  four decode variants. A change to a valid token affected output. This
  covers the exercised paths only. v2 keeps the original inline KV layout. The
  v1 server zeroing backport is absent from the v2 server.
