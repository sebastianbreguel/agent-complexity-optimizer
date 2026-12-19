# General patterns

Well-known waste per language that our own PRs have not covered yet. Use this when a hot site matches nothing in patterns.md, or to seed the grep pass on a new repo. Each entry is a lead: confirm it in the profile of a realistic workload before treating it as a finding. When one turns into a sent PR, move it to patterns.md with the PR number.

## Any language

- **Per-row work**: a query, HTTP request or RPC per item in a loop, or a correlated subquery doing expensive work per row → once per set (`= ANY(:ids)` / `IN`, ids computed once, bulk endpoint, `addBulk`). In SQL, confirm the repeated work in the execution plan; `EXISTS`, `IN` and `JOIN` often reach the same semi-join, so swapping one for another proves nothing.
- **Sequential awaits on independent work**: `await` inside a `for` over independent items, or an async op launched and immediately waited on (`work = op(..., async_op=True); work.wait()` per item) → bounded concurrency (`asyncio.gather` with a semaphore, `Promise.all` in chunks), launching when inputs are ready and waiting just before results are consumed. Verify the overlap in a timeline trace (perfetto, `torch.profiler`). Example: modded-nanogpt `2025-10-31_AdamSyncGradientHook` (one reduce-scatter per parameter moved into a backward hook, stepped in a fixed reverse order; −0.7 s of 141.5 s). Trap: rate limits, and dependency, output and collective-call ordering.
- **Waiting on the next input**: the worker idles while the next file, shard or page is loaded or indexed → prefetch one input in the background while processing the current one. Example: modded-nanogpt `2025-09-15_AsyncDataLoadAttnFinalWindow` (−1.5 s). Trap: bound memory, propagate background errors, keep cancellation and timeouts.
- **Blocking call in an async path**: sync file, subprocess or CPU-heavy work in an `async def` or Node handler stalls every other request → thread offload or the async API.
- **Client or pool built per call**: a new DB client or thread pool per request → create once and reuse (HTTP without a session is PATTERNS J).
- **Unbuffered or repeated I/O**: write or flush per line; re-reading the same file per item → buffer, read once per call. Read-ahead on a handle: PATTERNS M.
- **Deep copy or serialize round trip in a hot path**: `copy.deepcopy`, `JSON.parse(JSON.stringify(x))` → copy only what changes.
- **Eager log formatting**: `log.debug(f"...{x}")` formats even when debug is off → `log.debug("%s", x)` defers the formatting (not the computation of `x`; guard with `isEnabledFor` when `x` is expensive).
- **Frequently raised exceptions** in a hot loop → a cheap check or a non-raising API. Rare exceptions are cheap; leave those.
- **Unbounded growth**: a module-level dict or list that only grows; `@cache` or `@lru_cache(maxsize=None)` on a method grows without bound and keeps `self` alive → a bound and a cache owner matching the needed lifetime.
- **Lock held across I/O** → shrink the critical section to the shared-state update.
- **Badly predicted branch in a hot loop**: a per-element `&&` whose first test flips unpredictably across elements (`x != 0` on a mostly-zero array) while a later, almost-always-false test rejects nearly everything → test the almost-always-false one first. Dropping the first test is a separate claim: prove the second implies it on every input, else keep it under a guard. Confirm: the time profile finds the loop; branch-misses per unit of work fall before vs after with identical results (`perf stat -e branches,branch-misses` needs PMU access, Docker Desktop on Mac may print `<not supported>`; macOS: Instruments → CPU Counters). Read the measured build's assembly: the compiler may put the compares back in the old order. Example: qdrant #11678 (a plain `&&` swap gained ~4% because LLVM restored the order; the rewritten condition gave 1.7–4.9x on MS MARCO, author-reported, one run per cell). Trap: a high miss rate alone is not a finding.

## Python

- pandas: `apply(axis=1)`, `pd.concat` or `df.loc[len(df)] =` inside a loop, `object` dtype for low-cardinality strings (→ `category`).
- numpy: `np.vectorize` (still a Python loop), unintended dtype promotion (`float32` → `float64` doubles storage; keep the precision the code needs).
- Builtins: `sum(list_of_lists, [])` copies the prefix each step (→ `itertools.chain.from_iterable`). `str +=` is often optimized in place by CPython, so profile before swapping to `"".join`.
- pydantic: a `TypeAdapter(...)` built per record → build once and reuse; benchmark `TypeAdapter(list[Model]).validate_python(batch)` against per-row calls.
- PyTorch device boundary: `.item()`, `.tolist()`, `.cpu()`, `.to(device)` inside a loop, or a Python `if` on a CUDA value, forces a sync or transfer per step → keep the work on the device and move results once.
- PyTorch input pipeline: `DataLoader(num_workers=0)` while training waits on data, or workers restarted every epoch → benchmark worker counts and `persistent_workers=True`; more workers also cost memory.
- PyTorch copies (PATTERNS B): tensors packed and unpacked every step (`torch.stack` then split), or an intermediate materialized only to be read once (`gather` over an `unfold` view) → reuse suitable storage or fuse the consumer when the profile shows copying dominates. `reshape` may copy; verify aliasing and numerics.
- PyTorch tiny ops: many small GPU kernels, one per parameter or layer → benchmark batching compatible work or the library's supported foreach/fused path. Batching tensors does not batch communication.
- `torch.compile` recompiles: a Python scalar that changes every step (learning rate) passed into a compiled function can recompile → confirm with `TORCH_LOGS=recompiles`, then test a tensor argument (modded-nanogpt `2025-12-31_GatesToCompiledAdam` uses 0-D CPU tensors).
- modded-nanogpt records (`records/track_1_short` in KellerJordan/modded-nanogpt) are a source of GPU leads, but their timings are author-reported whole-change results, not isolated speedups or proof of identical numerics.
## JavaScript / TypeScript (Node, Bun)

- `readFileSync` / `execSync` in a server or per-request path.
- `writable.write()` in a loop ignoring its `false` return → `pipeline`, or wait for `drain`; otherwise a slow consumer buffers everything.
- Repeated `new RegExp` or `JSON.parse` of invariant input → reuse after profiling; a hoisted global/sticky regex shares `lastIndex`, and a hoisted parsed object becomes shared mutable state.
- Repeated `delete` / re-add of properties on hot objects can slow V8 property access (Bun runs JavaScriptCore); measure, and only assign `undefined` where key presence does not matter.

## Shell

- `find ... -exec cmd {} \;` or `xargs -n 1` → `-exec cmd {} +` or `xargs -0` when the command takes many files.
- `find` or `du` over the same tree more than once → one pass, results kept.

## Rust

- Deep `.clone()` in a hot loop; filling and dropping a `Vec`/`String` per iteration → borrow, or allocate once outside the loop and `clear()` (empty `new()` does not allocate; `with_capacity` inside the loop still does). Drop an intermediate `collect()` only when ownership and side effects stay the same.
- `println!` in a loop locks stdout each call → `stdout().lock()` + `BufWriter`; unbuffered `File` writes → `BufWriter`.
- `Regex::new` inside a function called per item → compile once (`LazyLock`).
- Hashing dominates a hot `HashMap` with small keys → benchmark `FxHashMap` (unsafe for keys an attacker controls) or `ahash` (keyed, built for HashDoS resistance) against the default.
