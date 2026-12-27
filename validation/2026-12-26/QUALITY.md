# Quality checks for Qwen4 v2

The [cache study](README.md) compares v1 with v2 on the same core.
“Stock” refers to v1 and “trial” to v2 before the startup fix. Each
isolated merge also has its own parent control. All scores include
incorrect answers and cutoffs. The experiments use no best-of selection.

## Startup fix

The [startup comparison](README.md#server-startup-on-one-nvme-drive)
used two fresh launches per build. We repeated the same scripted chat
on all six launches, including the actual replies in the scores. Each
branch restored exactly 73,859 tokens in one host hit with no failed
transfers. All builds answered nine distinct code requests, three
replays and the return to the latest turn correctly on each launch.

| 96-turn chat | v1 | v2 before fix | v2 fixed |
| --- | ---: | ---: | ---: |
| Exact acknowledgments | 192/192 | 192/192 | 191/192 |
| Branch TTFT, ms | 200.2 | 39.6 | 44.5 |
| Host restore, MiB | 566.24 | 70.38 | 70.38 |
| Follow-up TTFT, ms | 36.2 | 19.1 | 19.0 |
| Replay TTFT, ms | 24.5 | 5.9 | 5.0 |
| Return to latest turn, ms | 34.3 | 14.8 | 13.1 |

Timings are medians across launches, using each launch's median of 95
follow-ups and three replays. On the second v2 launch, the uncached
opening reply began with `I'm not able to acknowledge this with just "OK"`
and hit the 16-token cap. All 190 follow-up acknowledgments passed.
The scripted history used `OK` for every assistant turn on both versions.
The return reused 76,454 and 76,510 tokens
on v1, and 76,510 on both fixed launches. The individual branch times
were 203.1 and 197.3 ms on v1, 40.2 and 39.1 ms before the fix, and
47.8 and 41.3 ms after it.

### Next-token check on the startup builds

We scored every fifth position in the nine passages described below
after each chat. Fixed v2 had 5.6% higher perplexity than v1 in this
sample, so we checked all 1,080 remaining positions on one fresh launch
per build. These positions come from the same passages. All requests
used identical token prefixes and target IDs, zero cached tokens,
temperature 0.7, seed 137 and one generated token.

| Exact-target perplexity, lower is better | v1 | v2 before fix | v2 fixed |
| --- | ---: | ---: | ---: |
| Every fifth position (270), two passes | 2.7371 | 2.7862 | 2.8914 |
| Remaining 1,080 positions, one pass | 2.5558 | 2.5584 | 2.5716 |
| All 1,350 distinct positions | 2.5911 | 2.6024 | 2.6326 |

We averaged the two log probabilities for each repeated position before
weighting all positions equally. Fixed v2 measured **+1.16%** relative to
unpatched v2 (95% interval −0.50% to +2.79%) and **+1.60%** relative to v1
(−0.18% to +3.50%). We resampled nine paired passages 10,000 times.
These exploratory intervals do not capture all launch-to-launch variation.
The check leaves a small quality loss possible.

## December 27 packaged image check

This earlier comparison predates the startup patch. Both servers
retrieved all nine codes from the same 73,859-token document, answered
three replays correctly, and returned to the latest descendant. One
stock acknowledgment hit the 16-token limit before any host lookup.

| One fresh launch per image, CPU compression | Stock | Trial |
| --- | ---: | ---: |
| Exact acknowledgments | 95/96 | 96/96 |
| Median append TTFT | 35.1 ms | 19.1 ms |
| First branch TTFT | 182.8 ms | 39.9 ms |
| Host restore | 566.24 MiB | 70.38 MiB |
| Median GPU replay TTFT | 18.5 ms | 6.4 ms |
| Return to latest descendant | 38.7 ms | 49.6 ms |

This diagnostic used the same scripted assistant history on both servers
and scored each actual reply separately. Both recorded one host hit for
73,859 tokens, with zero failed transfers. The return to the descendant
reused 76,483 tokens on stock and 76,426 on the trial. This single pair
is separate from the [strict benchmark](README.md#restoring-a-branch-with-1482).

For a quick precision check, take every fifth position from the 1,350
below. Each of three fresh launches scored all 270 identical prefixes
with zero cached tokens. Run order was stock, trial, stock. The branch
exercise preceded scoring on the first two. Each scoring pass took under
five seconds once the server was ready.

| Pair | Mean Jensen-Shannon divergence in nats | Best of 20 agreed |
| --- | ---: | ---: |
| Stock vs stock repeat | 0.0154 | 249/270 |
| Stock vs trial | 0.0170 | 248/270 |
| Stock repeat vs trial | 0.0126 | 249/270 |

Use the target ID and the 19 highest-ranked other IDs from the December 26
stock run. Request those IDs explicitly with `logprob_token_ids`, one
generated token, temperature 0.7 and seed 137. They covered 96.7–96.8%
of the mass on average. Pool the remaining vocabulary into one bucket
for divergence. Exact-target perplexity was 2.8450 and 2.7633 on stock
and 2.7358 on the trial. The sample is too small to claim a quality gain.

All 42 weight files matched December 26 byte for byte. The fresh export
had different compiled graphs and kernels. Both servers used the same
read-only core (`e322e751`), eight streams, 997,568 KV tokens and 77
snapshots. The trial image (`3fd54571`) had the same executable
(`e62a5612`) and filesystem layers as the first packaged trial.

## Client compatibility

| Build | Smoke | Strict tools off / xhigh | Tool and code | Tool-use probes |
| --- | ---: | ---: | ---: | ---: |
| Stock | 6/7 | 6/6, 6/6 | 10/10 | 30/30, 29/30 |
| #1482 parent | 7/7 | 5/6, 6/6 | 8/10 | 29/30 |
| #1482 merge | 7/7 | 6/6, 6/6 | 8/10 | 30/30 |
| Trial binary | 7/7 | 6/6, 6/6 | 10/10 | 30/30, 30/30 |
| Trial image via `serve.sh` | 7/7 | 6/6, 6/6 | 8/10 | |

The last column is a local BFCL-style suite. The two entries indicate
separate launches. The [smoke check](../../scripts/smoke.py) includes an
image and parallel arithmetic. Stock once answered 8 for 3 + 3. In a
follow-up both stock and trial answered 52/52 additions correctly at
concurrency one and four. At concurrency one and eight, both returned
the correct eight-digit record on all 160 requests. With exact formatting
the totals were 151/160 and 153/160. We saw no responses with another
request's record in this sample.

The packaged image missed two [code cases](../../scripts/tool_code_eval.py).
One answer correctly identified the division by zero on line 5 but used
`ZeroDivisionError` as the symbol, outside the grader's allowlist. The
memory calculation returned no visible answer. The original script did
not save its finish reason. Both count as failures.

With `RESPONSE_METRICS=1`, streaming and non-streaming text and chat
requests each returned one timing object and one usage report. Both timing
fields were positive. In seven additional checks on a 4,132-token prompt,
[cache salt](https://github.com/NVIDIA/hyperflare-inference/pull/1141)
separated two namespaces. [No-store](https://github.com/NVIDIA/hyperflare-inference/pull/1198)
suppressed new snapshots and host writes but still read the matching
cached entry. All seven answers were exact.

## Precision controls

Each launch used the same exported weights and tokenizer. The manifest
and `/v1/models` give a minimum temperature of 0.7. On the stock server,
eight requests at zero sampled below the reported argmax 39 times in the
first probe. The trial's temperature clamp counter rose by eight for eight
requests at zero. Stock lacks that counter. Repeated launches varied even
at the same seed.

For an uncached control, score 150 positions in each of nine code, math and
prose passages at concurrency one, in descending prefix order. Disable the
host tier for this diagnostic. For each of the 1,350 positions, request the
top 20, then request the actual next token and the best token explicitly
with `logprob_token_ids` on a full cache hit. The latter uses the full
vocabulary normalizer, including when the target is outside the top 20.
All first calls reported zero reused tokens and all second calls reported
full reuse. The best-token log probability matched exactly within each pair.

| Comparison | Top token agreement | Correct top predictions out of 1,350 | Exact-target perplexity | Relative change (95% interval) |
| --- | ---: | ---: | ---: | ---: |
| Stock vs stock repeat | 92.30% | 1,028 to 1,036 | 2.6165 to 2.6311 | +0.56% [−1.13, +2.42] |
| Stock vs trial binary | 93.11% | 1,028 to 1,027 | 2.6165 to 2.5816 | −1.33% [−3.60, +0.43] |
| #1482 parent vs merge | 92.74% | 1,024 to 1,042 | 2.6527 to 2.6226 | −1.13% [−4.11, +1.14] |

Lower perplexity is better. The intervals resample paired **passages**
20,000 times and are exploratory with only nine passages. The trial's
changes by domain were −1.56% code, +0.53% math and −2.94% prose.
The merge alone measured +0.23%, +1.95% and −5.43% respectively. The
intervals include regressions. These are local controls on a different
corpus from the December 17 evaluation.

The serial incremental-prefix diagnostic gave 92.30% top-token agreement
stock to trial and 92.30% stock to itself. For the direct merge comparison
it gave 91.11%. Only 252/1,350 positions in that last comparison had the
same cached length. The uncached control above removes that difference.

### Does the restore itself change predictions?

On the [73,859-token branch](README.md#restoring-a-branch-with-1482),
each server scored the same 72 follow-ups twice before eviction and twice
after a verified restore. The change across the restore fell within the
variation between repeated reads on each server.

| Mean Jensen-Shannon divergence in nats | Two reads before | Across restore | Two reads after |
| --- | ---: | ---: | ---: |
| #1482 parent | 0.1148 | 0.1078 | 0.1022 |
| #1482 merge | 0.1477 | 0.1347 | 0.1338 |

For each question, keep the token identities present in every top-20
list on that server. Combine the rest into one bucket. The retained tokens
covered about 92% of the probability mass. This understates full-vocabulary
divergence. Compare columns within a row because the token sets can differ
between rows. The merged server also varied more between repeated reads.

## Paired reasoning and retrieval checks

Both servers received the same requests, with eight workers, `xhigh`, seed
137 and requested temperature zero. Count every length exit as a miss.
Wins and losses count questions the trial alone or stock alone answered
correctly. The intervals resample paired questions 20,000 times.

| Fixed sample | Stock | Trial image | Wins / losses | Cutoffs, stock / trial | Change in points, 95% interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| CRUXEval-O, 2,048 tokens | 90/100 | 90/100 | 7 / 7 | 1 / 3 | 0 [−7, +7] |
| MATH-500, 50 each at levels 4 and 5, 8,192 tokens | 78/100 | 79/100 | 5 / 4 | 0 / 1 | +1 [−5, +7] |
| AIME 2024, 16,384 tokens | 25/30 | 24/30 | 2 / 3 | 5 / 5 | −3.3 [−16.7, +10] |

The automatic math grader rejected equivalent expressions such as
`c = 33` for `33`. After inspecting some stock errors, we mixed both
servers' rejected answers and reviewed 32 distinct completed forms with
server labels hidden. Accepting equivalent values, notation and units
gave 99/100 for stock and 97/100 for the trial. This secondary check
illustrates grader sensitivity. It does not replace the original scores.

Both servers retrieved the exact hidden code and stopped naturally at
32,782, 131,136, 500,013, 750,134 and 900,319 prompt tokens. Each
[needle](../../scripts/needle.py) was at 37% depth, with temperature 1
and `xhigh`. Five successful lookups cannot establish long-context parity.

## Scope

The [December 17 scorecard](../2026-12-17/README.md) compares different
checkpoints. Its GPQA Diamond and IFBench scores are historical. The
cache study uses matched next-token probabilities and branch retrieval.
Five of six selected Selene tests ran successfully on the #1482 merge.
The disk routing test could not initialize `io_uring` in the build
container. The remaining upstream test groups are unverified.
