<p align="center">
  <img src="assets/qwen4-35b-a3b-banner.png" alt="Zero Hops Qwen4 35B-A3B, with a pixel art rabbit forging gems on a GPU" width="100%">
</p>

# Qwen4 35B-A3B on a single RTX 5090

[mxfp0/Swift-Qwen4-35B-A3B-NVFP4-MXFP8](https://huggingface.co/mxfp0/Swift-Qwen4-35B-A3B-NVFP4-MXFP8)
combines untouched NVIDIA NVFP4 W4A4 routed experts with GPTQ-MXFP8/ExactLeftNull Swift attention.
On one 32 GB RTX 5090 it serves about 990K NVFP4 KV tokens with DFlash2 speculative decoding,
vision, and eight concurrent streams. The Docker image runs
[Hyperflare](https://github.com/NVIDIA/hyperflare-inference) with the native Rust
`flare` runtime, compiled Blackwell CUDA graphs, and zero Python at serve time.

**v2 is the default.** Reusing GPU KV pages and rendered chat prefixes cuts
time to first token (TTFT) by **78%** when branching a 74K-token chat
(**200.2 → 44.5 ms**) and cuts follow-up TTFT from **36.2 → 19.0 ms**.
The single-NVMe startup fix brings median startup to **25.4 s**.
See the [v2 measurements](validation/2026-12-26/README.md), [quality checks](validation/2026-12-26/QUALITY.md#startup-fix),
[upgrade steps](#upgrading), and [changelog](CHANGELOG.md).

## At a glance

| | Default (`v2`) |
| --- | --- |
| Engine | Hyperflare (`flare` Rust runtime, compiled Blackwell CUDA graphs, zero Python at serve time) |
| Checkpoint | `mxfp0/Swift-Qwen4-35B-A3B-NVFP4-MXFP8` + `RadixArk/Qwen4-35B-A3B-Dflash2` (~43 GB weights) |
| Context & KV cache | **990,272** GPU NVFP4 KV tokens (`15,473` pages, 144 bytes per QSA token-head, `77` snapshots) + **28 GiB** compressed host DRAM cache (`66,727` slots). Exact retrieval tested to **900K**. |
| Single-stream decode | **355** prose / **510** code / **855** reasoning tok/s (`C=1`, `T=1.0`, v1 core). Coding-agent decode pooled **449 tok/s** across 8K–100K. |
| Cold prefill | **33.2K tok/s** at 32K (`0.99 s`), **31.3K** at 131K (`4.18 s`), **28.6K** at 254K (`8.90 s`) |
| Concurrency | **8 streams** by default (**1,553 tok/s** aggregate, **211 tok/s** per stream, `0.11 s` TTFT p50) |
| Startup & VRAM | **25.4 s** median v2 cold start (zero runtime JIT), **32,002 / 32,607 MiB** flat VRAM in v1 stress tests, and **19.1 GiB** RAM PLE table (`PLE_STORAGE=ram`) |
| Features | Reasoning (`reasoning_effort`, recommend `xhigh`), strict tools (`6/6`), multi-image vision, GPU + DRAM prefix cache, optional Cyber GLP steering (`CYBER_GLP=1`) |

Throughput and quality figures use the [unchanged v1 core](validation/2026-12-17/README.md). Hyperflare clamps requested `T=0` to the core's [0.7 minimum](validation/2026-12-26/QUALITY.md#precision-controls).

## Requirements

- One dedicated 32 GB RTX 5090 (SM120), tested on driver `595.112.07` with v2. Startup requires `31,000 MiB` free VRAM.
- At least 64 GiB host RAM. 125 GiB is recommended for `PLE_STORAGE=ram` and `PREFIX_CACHE_MEM=32G`. On 64 GiB hosts, lower the prefix cache budget or use [disk-backed PLE](#ple-storage).
- Docker and NVIDIA Container Toolkit. The launchers pass `--security-opt seccomp=unconfined` and `--ulimit memlock=-1:-1` for `io_uring` and pinned host tables.
- About 110 GB free disk for weights (~43 GB), the exported core (~45 GB), and Docker and kernel caches.

## Quick start

```bash
./install.sh
./start.sh
curl http://127.0.0.1:8041/v1/chat/completions \
  -H 'Content-Type: application/json' -d '{
    "model": "swift-qwen4-35b-a3b-nvfp4-hybrid",
    "reasoning_effort": "xhigh",
    "messages": [{"role": "user", "content": "Explain B-trees in two sentences."}],
    "max_tokens": 4096
  }'
./stop.sh
```

- The one-time install fetches pinned weights into `~/models` and exports the reusable core to `~/.cache/flare-mxfp0-qwen4` (about 15–20 min on a cold cache). Set `HF_HUB_DISABLE_XET=1` if your network blocks Xet.
- Use `./serve.sh` for foreground operation under a supervisor such as systemd.
- At export, use `KV_FORMAT=fp8` for calibrated FP8 KV, `MAX_CONCURRENCY=16` for 16 streams, or `FORCE_MOE_A16=1` for W4A16 MoE decode and A4 prefill.

### Upgrading

v2 reuses your v1 exported core. If you set `IMAGE` manually, unset it to use
`qwen4-hyperflare-rtx5090:v2`. Set `MAX_CONCURRENCY` at startup to match your export.

```bash
git fetch origin tag v2
git switch --detach v2
./build.sh
./stop.sh
./start.sh
```

To roll back, stop the server, switch to the `v1` tag, and run `./start.sh` with the original image.

## API notes

- **Reasoning.** Read `message.reasoning_content` and `usage.completion_tokens_details.reasoning_tokens`. Send `"reasoning_effort": "xhigh"` for Swift's token-reduction protocol. The template defaults to `high`. To disable thinking, send `"chat_template_kwargs": {"enable_thinking": false}`.
- **Sampling.** Defaults are `temperature: 1.0`, `top_p: 0.95`, and `top_k: 20`. Temperature ranges from 0.7 to 1.0 and zero clamps to 0.7. Check `data[0].flare.sampling_ranges` in `GET /v1/models`.
- **Tools.** OpenAI `tool_calls` support `"strict": true`. The grammar probe passed 6/6 at both `xhigh` and `off`.
- **Vision.** Use `image_url` parts for one or more images. The server caches multimodal prefixes and reports `usage.prompt_tokens_details.multimodal_tokens`.
- **Prefix cache and metrics.** `usage.prompt_tokens_details.cached_tokens` counts GPU and DRAM hits. Send `"stream_options": {"include_usage": true}` when streaming. Check `GET /health` for readiness and `GET /metrics` for Prometheus counters.

## Configuration

| Stage | Variable | Default | Purpose |
| --- | --- | --- | --- |
| Both | `GPU_UUID` / `GPU` | `0` | Select one GPU by UUID or index. |
| Both | `MAX_CONCURRENCY` | `8` | Baked into the CUDA graphs. Use the same value at startup. |
| Export | `KV_FORMAT` | `nvfp4` | Inline QSA KV format. Use `fp8` for calibrated FP8. |
| Export | `SPEC` | `dflash2` | Speculative decoding method, `dflash2` or `mtp`. |
| Export | `DRAFT_HEAD_QUANT` | `mxfp8` | DFlash2 draft head precision. `nvfp4` saves about 238 MiB VRAM. |
| Export | `FORCE_MOE_A16` | `0` | Set `1` for W4A16 MoE decode with A4 prefill. |
| Export | `CYBER_GLP` / `STEERING_DEFAULT` | `0` / `0.5` | Enable the gated GLP sidecar and set its default scale. |
| Export | `STEERING_GGUF` / `STEERING_SIDECAR` | Empty | Supply a custom Qwen4 GLP v1 GGUF or converted safetensors sidecar. |
| Export | `PREFILL_CHUNK` | `4096` | Prefill chunk size in tokens, a multiple of 64. |
| Runtime | `PORT` / `BIND_ADDRESS` | `8041` / `127.0.0.1` | Host port and bind address. |
| Runtime | `SERVED_MODEL_ID` | `swift-qwen4-35b-a3b-nvfp4-hybrid` | Model ID in `/v1/models` and chat requests. |
| Runtime | `PLE_STORAGE` | `ram` | PLE table placement, `ram` or `disk`. |
| Runtime | `PREFIX_CACHE_MEM` | `32G` | Host prefix cache budget. Use `0` to disable. |
| Runtime | `KV_COMPRESSION` | `cpu` | KV checkpoint compression, `cpu`, `gpu`, or `off`. |
| Runtime | `SCHEDULER_POLICY` | `balanced` | Scheduler mode, `balanced` or `throughput`. |
| Runtime | `RESPONSE_METRICS` | `0` | Set `1` to add per-request timing `metrics`. |
| Runtime | `MIN_FREE_MIB` | `31000` | Free VRAM required at startup. |
| Runtime | `EXTRA_ARGS` | Empty | Extra `flare run` flags. Can override `--max-concurrency`, `--kv-cache-limit`, and `--kv-cache-extend`. |

See [config.sh](config.sh), [export.sh](export.sh), and [serve.sh](serve.sh)
for `MODEL_ROOT`, `FLARE_CACHE_DIR`, `AUTOTUNE_EFFORT`, `COMPILE_WORKERS`, and `AUTO_TRUST_LOCAL_DEV`.

### PLE storage

`PLE_STORAGE=ram` holds the 19.1 GiB FP8 table in host RAM. `PLE_STORAGE=disk` saves about 15.1 GiB by prefetching rows from NVMe into a 4 GiB host cache.
On December 13 (JMNI, one stream, Samsung 970 EVO), disk reduced prose decode from 372 to 351 tok/s (−5.8%) and raised step time from 5.29 to 5.63 ms (+6.4%).
TTFT rose from 832 to 1,069 ms for 26K–29K Python prompts (+28.5%) and from 981 to 1,004 ms at 32K synthetic (+2.3%).

### Optional Cyber GLP steering

Accept access to the gated [Cyber GLP sidecar](https://huggingface.co/msuiche/Qwen4-35B-A3B-msuiche-cyber-GLP-L39) and export a read-capable `HF_TOKEN` for Docker.

```bash
(
  IFS= read -rsp 'Hugging Face token: ' HF_TOKEN || exit 1
  printf '\n'
  export HF_TOKEN FLARE_CACHE_DIR="$HOME/.cache/flare-mxfp0-qwen4-glp"
  CYBER_GLP=1 ./install.sh
)
```

For an existing install, use `./export.sh` in the same block. Start the GLP core with that `FLARE_CACHE_DIR`.
Set `"core_parameters": {"steering_scale": 0.5}` per request in `[0.0, 1.0]` (`0.0` disables steering). The export default is `0.5`.

## Benchmarks

### v2 cache and startup

| Median | v1 | v2 fixed |
| --- | ---: | ---: |
| 74K chat branch TTFT | 200.2 ms | **44.5 ms** |
| Follow-up TTFT | 36.2 ms | **19.0 ms** |
| GPU replay TTFT | 24.5 ms | **5.0 ms** |
| Branch host restore | 566.24 MiB | **70.38 MiB** |
| Cold startup on one NVMe | 26.1 s | **25.4 s** |

The startup comparison used a separate signed core with 997,568 KV tokens.
See the [v2 run conditions](validation/2026-12-26/README.md) and [answer checks](validation/2026-12-26/QUALITY.md).

### v1 core throughput and quality

| Throughput test | Result |
| --- | --- |
| Cold prefill, 32K / 131K / 254K | 33.2K / 31.3K / 28.6K tok/s |
| Aggregate decode, 1 / 2 / 4 / 8 streams | 335 / 595 / 922 / 1,553 tok/s |
| Single-stream prose / code / reasoning (`T=1`) | 355 / 510 / 855 tok/s |
| Coding agent, 8K / 32K / 100K | 515 / 443 / 412 tok/s (449 pooled over 30 turns) |
| Decode at 1K / 8K / 32K / 131K / 246K / 500K, thinking off | 294 / 297 / 312 / 305 / 280 / 215 tok/s |

| Quality check | Result |
| --- | --- |
| GPQA Diamond, four seeds | **86.74%** (687/792), 5,178 mean completion tokens |
| IFBench, two seeds | **53.17%** loose / **44.33%** strict, 6,827 mean completion tokens |
| Exact-target full-vocabulary perplexity | **3.0257 (+2.11%)** vs local Swift on 7,680 positions, code `2.0465`, math `1.8538` |
| GSM8K-200 | **199/200** (99.5%) in 27.2 s |
| Tool/code, smoke, and strict tools | **9/10** tool/code, **7/7** smoke, **6/6** strict at `xhigh` and `off` |
| Needle retrieval, 32K / 131K / 254K | **9/9 exact**, mean 1.11 / **4.31** / 9.04 s |

See the [December 17 evaluation](validation/2026-12-17/README.md) and [v1 release measurements](CHANGELOG.md#v1--initial-tagged-release).

## How it fits in 32 GB

- **22.88 GiB** of GPU weights. The **19.1 GiB** FP8 PLE n-gram table stays in host RAM by default.
- **1.87 GiB** for kernels, static buffers, and 57 CUDA graphs (2,301 functions).
- **6.50 GiB** of inline NVFP4 KV cache (144 bytes per QSA token-head) for 990,272 tokens and 77 snapshots, backed by **28 GiB** of compressed host cache.
- **0.59 GiB** of VRAM headroom in the [recorded budget](validation/2026-12-08/bench/configs.json).

## Validation

```bash
python3 scripts/smoke.py http://127.0.0.1:8041 swift-qwen4-35b-a3b-nvfp4-hybrid
python3 scripts/strict_tools.py http://127.0.0.1:8041 swift-qwen4-35b-a3b-nvfp4-hybrid
```

See the [validation guide](docs/validation.md) for all suites, patches, and dated reports.

## Files and license

| Path | Purpose |
| --- | --- |
| [Dockerfile](Dockerfile), [config.sh](config.sh) | Pinned build and defaults |
| [build.sh](build.sh), [export.sh](export.sh), [install.sh](install.sh) | Build the image, fetch weights, and export the core |
| [serve.sh](serve.sh), [start.sh](start.sh), [stop.sh](stop.sh) | Run in the foreground or manage the background server |
| [patches/](patches), [scripts/](scripts) | Build patches and validation tools |
| [docs/validation.md](docs/validation.md), [validation/](validation) | Test guide and dated evidence |
| [EXPERIMENTS.md](EXPERIMENTS.md), [CHANGELOG.md](CHANGELOG.md), [WATCHLIST.md](WATCHLIST.md) | Ablations, release history, and upstream tracking |

Credit goes to [Qwen](https://huggingface.co/Qwen/Qwen4-35B-A3B), [NVIDIA](https://huggingface.co/nvidia/Qwen4-35B-NVFP4),
[UkisAI](https://huggingface.co/ukisai/Swift-Qwen4-35B-A3B), [Adrien Brault](https://huggingface.co/AdrienBrault/Swift-Qwen4-35B-A3B-NVFP4A16-4o6),
[JMNI-Labs](https://huggingface.co/JMNI-Labs/Qwen4-35B-A3B-NVFP4-Hybrid), [RadixArk](https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2),
[Matt Suiche](https://huggingface.co/msuiche/Qwen4-35B-A3B-msuiche-cyber-GLP-L39), and Local Inference Lab ([recipes](https://github.com/local-inference-lab/hyperflare-recipes) and [FlashInfer](https://github.com/local-inference-lab/flashinfer)).

The recipe code uses the [MIT License](LICENSE). Weights and exported cores remain subject to their upstream licenses, including Apache-2.0 for Qwen4, NVIDIA NVFP4, Swift, and the default mxfp0 checkpoint.
