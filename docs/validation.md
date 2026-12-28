# Validation

Run the serving checks against a running server. The examples in the
[README](../README.md#validation) use the default local address and model ID.
Record the image, exported core, request settings, and GPU when comparing runs.

## Scripts

| Script | Checks |
| --- | --- |
| [smoke.py](../scripts/smoke.py) | Seven checks for reasoning, thinking off, streaming, tool calls and results, vision, and concurrent requests. |
| [strict_tools.py](../scripts/strict_tools.py) | Six grammar checks covering automatic, typed, streamed, parallel, and no-tool replies. Run with `--effort xhigh` and `--effort off`. |
| [tool_code_eval.py](../scripts/tool_code_eval.py) | Ten fixed tool and code cases, including multi-turn calls, strict JSON, and static CUDA, Python, Rust, and VRAM checks. It only inspects generated code. |
| [needle.py](../scripts/needle.py) | Looks for a hidden code at a single depth in a synthetic prompt. Pass the base URL, model ID, and target token count. |
| [bench.py](../scripts/bench.py) | Use `branch` for verified host restores and GPU replays, `decode` for single-stream throughput, `prefill` for cold TTFT, and `depth_decode` for throughput as context grows. |
| [bench.py](../scripts/bench.py) | Use `needle` for retrieval at multiple lengths and depths, `stress` for distinct and cached long prompts, `concurrency` for parallel streams, and `gsm8k` for math accuracy and wall time. |
| [agentbench.py](../scripts/agentbench.py) | Replays Python coding histories with tool results from a local vLLM `v1` source tree and reports pooled decode and draft acceptance. It only inspects generated calls. |

## Patches

| Patch | Purpose |
| --- | --- |
| [nvfp4_kv_cache.py](../patches/nvfp4_kv_cache.py) | Adds the inline 144-byte QSA KV representation (128 bytes E2M1 and 16 bytes block-16 E4M3 scales per token-head). |
| [inference_pr736_merge.patch](../patches/inference_pr736_merge.patch) | Applies the snapshot KV page zeroing changes from Hyperflare PR #736 to the pinned exporter source. |
| [defer_ram_embeddings.patch](../patches/defer_ram_embeddings.patch) | Starts two RAM PLE readers after device weight reads on a single discrete GPU and overlaps table loading with kernel and graph setup. |
| [flare_response_metrics.py](../patches/flare_response_metrics.py) | Adds opt-in per-request TTFT and mean inter-token latency to the response `metrics` object. |
| [radixark_ple_scale.py](../patches/radixark_ple_scale.py) | Accepts the FP32 scalar scale used by RadixArk's FP8 PLE table. |
| [glp_residual_steering.py](../patches/glp_residual_steering.py) | Exports optional 8,192-dimensional Cyber GLP residual steering after layers 1–39 and binds the request scale. Prefix cache entries are isolated by scale. |

## Release notes and experiments

See [GitHub Releases](https://github.com/mxfp0/Qwen4-35B-A3B-NVFP4-RTX-5090/releases)
for release benchmark summaries and [GitHub Issues](https://github.com/mxfp0/Qwen4-35B-A3B-NVFP4-RTX-5090/issues)
for experiment logs and ablations.
