# Perf patterns

Each pattern: the **signature** to grep or spot in a profile, how to **confirm** it, the usual **fix**, real **examples** (merged unless marked), and its **trap**. Letters are referenced from workflow.md.

## A. Python loop where a vectorized or native op exists

- Signature: `for` over rows, pairs or queries with `.append`, `heapq` per item, `sorted(..., key=lambda)` over tuples, `iterrows()`, one Python object per row then `np.array(list)`, per-query torch ops (`isin`, `repeat`, `cat`) in a loop.
- Confirm: the loop's frame dominates cProfile; Scalene shows Python time, not native.
- Fix: numpy fancy indexing, `bincount`, `cumsum`, `searchsorted`, grouped matmul, `topk`; or move the loop into numba / Cython when it cannot vectorize.
- Examples: hdbscan #715 (`iterrows` → numpy, ~800x), umap #1260 (Delaunay adjacency, ~2700x), umap #1263 #1268 #1270 #1274, fastcan #243 #244, sentence-transformers #4290 (10x on MPS), #4297 and #4298 (closed: implementation and readability cost over the gain), clickhouse-connect #1127 #1138, numba #10969.
- Trap: vectorizing can raise peak memory through temporaries; report RSS both ways (fastcan #244 said so).

## B. Copies and allocations nobody needs

- Signature: `to_numpy(dtype=np.float32)` on data the native side already reads, `list(range(n))` used as an index (fancy indexing copies), `np.vstack` / `np.append` / list-of-tuples growing in a loop, copying a structure before searching it, `[x, ...arr]` or `{...acc}` per step (JS), a per-call closure used only to supply a replacement value (`() => v`, `(old) => old + x`), `.clone()` / `Vec::new()` in a loop (Rust), n×n temporaries that could be in place, a refcount increment and decrement per cell while walking a shared structure that is only read.
- Confirm: memray or tracemalloc peak; allocation count in the profile; for refcount work, a CPU profile or a counter of those operations during the walk.
- Fix: pass through without conversion; a basic slice (a view) instead of integer indexing when view semantics are safe (`np.arange` as an index still copies, it only skips rebuilding the list); preallocate and fill with a cursor; `out=` / in-place ops on owned buffers; push instead of accumulating spread; when replacement values can be computed safely at the call site, replace the callback contract with one value-taking helper and migrate the matching callers; `with_capacity`.
- Examples: xgboost #12762 (−37%) #12775 (38 MB → 0), hdbscan #711 (−51% peak) #713 #717, umap #1261 #1271 #1275, fastcan #242, Bend #1965 #1967 #2098, Bend #2127 (borrowing the shared list during native conversion skips the per-cell refcount operations; macOS median 0.434 → 0.223 s writing an 8 MiB String eight times).
- Trap: in-place ops on a caller's array change their data; only mutate buffers the function owns. Computing callback results at the call site requires stable reads and preserved evaluation order; evaluate effectful operands once before reusing them.

## C. Data structure that makes it O(n²)

- Signature: `list.pop(0)`, `Array.shift()`, `x in list` or `x in ndarray` inside a loop, `array.includes` in a loop, a boolean mask over the whole tree per item (`tree['child'] == n`), `findIndex` on a sorted list, a prefix sum recomputed per step (`arr[:k].sum()`).
- Confirm: three or more input sizes plus the responsible operation in the code; ~4x time at 2x input is the clue.
- Fix: `deque`, a head index, `set` / `dict` / prebuilt lookup array, `bisect` / binary search, one `cumsum` up front, one grouped reduction.
- Examples: umap #1264 #1265, Bend #1859 #1872 (merged) #1916 (closed), fastcan #239, hdbscan #708 #710 #714 #716 #719 #720 #723.
- Trap: the quadratic cost may only exist on one runtime (Bun's `shift` is O(1)); measure on each one the project supports.

## D. Full sort when only the top k is needed

- Signature: `np.argsort(x)[:, :k]`, `sorted(...)[:k]`.
- Fix: `np.argpartition` then sort only the k selected, when the selection contract allows it.
- Examples: umap #1262 #1266 #1267 #1273.
- Trap: argpartition can pick different equal-valued items at the kth boundary than the original sort, and sorting the k afterwards cannot recover the excluded ties (umap #1273 changed embeddings on duplicates, reverted in #1292). Test duplicates at the boundary and the downstream output; keep the original when equivalence cannot be shown.

## E. The same expensive call repeated

- Signature: a native call, JSON round trip, file parse, subprocess or config read inside a per-iteration or per-call path whose result does not change within that scope; a loop-invariant computed inside the loop.
- Confirm: call counts in the profile (`ncalls` far above the logical count).
- Fix: compute once per iteration, call or process; hoist out of the loop.
- Examples: xgboost #12760 (feature info read 6x per iteration, −27%) #12761 (config round trip on a no-op), sqlalchemy #13337 (merged via Gerrit), hdbscan #723.
- Trap: a per-process cache must give the same result as the uncached path (Bend #1920 closed: the cached loader no longer matched the CLI).

## F. Waiting instead of working

- Signature: wall time much larger than CPU; `sleep` in a poll loop, a timeout that always expires, a lock another process holds, a slow scan that starts only when its section is reached, one thread-pool hop per row.
- Confirm: wall vs `user+sys`; timer per function shows time inside waits.
- Fix: block on the event instead of polling: a queue, `Event`, or `threading.Condition` whose predicate is checked under the same lock (`wait_for`) and notified after the state change, keeping existing timeout and shutdown behavior; a child-exit wakeup inside the code's existing process handling (Mole's Perl `SIGCHLD`). Also: skip work that will block, start the slow scan earlier, batch per block.
- Examples: Mole #1893 (54.8 s → 43.6 s) #1879 (20 s lock wait) #1880, clickhouse-connect #1129.
- Trap: starting work earlier adds concurrency; tw93 rejected it when the saving was 1.3 s (Mole #1881). Moving work off the caller's path needs the lifecycle check in workflow.md step 4.1.

## G. Import or startup cost

- Signature: JIT compilation, eager signature lists, or heavy imports at module import time; a numba `@njit` without `cache=True` on a hot kernel, so every new process recompiles it on its first call.
- Confirm: `python -X importtime`, time to first call; for numba, first-call time in a fresh process with a warm on-disk cache vs without.
- Fix: compile or import on first use; `cache=True` on numba kernels (Leland's own suggestion in pynndescent #266); reuse one compiled dispatcher instead of building it on every call; drop unused module-level objects that force compilation at import.
- Examples: pynndescent #266; on-disk cache: pynndescent #291, toponymy #237, vectorizers #169; dispatcher reused within the process: umap #1331; unused import-time object: vectorizers #166. The four recompilation PRs (#291, #237, #169, #1331) merged the same day, 2026-11-12.
- Trap: two different misses. A kernel whose compiled tree reads dynamic globals cannot be cached: move `get_num_threads()` out of it (pynndescent #291). A kernel that receives a dispatcher as an argument writes a cache but never reuses it across processes, because the key changes each run: leave it uncached with a comment (vectorizers #169 `column_weights`).

## H. A fork or match per item

- Signature (shell): `$(...)`, `grep`, `basename`, `sed` inside `while read`; `for pattern in list` with one match per pattern.
- Fix: bash builtins (`${p##*/}`, `[[ =~ ]]`, `case` globs), in-memory strings, one combined glob.
- Examples: Mole #986 #1891.
- Trap: tw93 requires bash 3.2 compatibility; test on `/bin/bash` on macOS.

## I. Work that runs on a no-op

- Signature: a full scan whose result is empty when the input is empty (no updated rows, no new items).
- Fix: guard with the cheap emptiness check.
- Example: pynndescent #284.

## J. An extra round trip

- Signature: a client fetches the next item in a separate request right after reporting the previous one; one new HTTP/TLS connection per request to the same host (`requests.get` in a loop).
- Fix: piggyback the fetch on the existing call when the protocol supports it; one `requests.Session` per batch, closed when the batch ends and passed down as an optional argument so single calls keep working. This reuses connections; the request count stays the same.
- Examples: bullmq #5050, datamapplot #227 (download per font ~0.4 s, mostly connection setup; `setup_fonts("Roboto")` 2.49-2.95 → 1.25-1.47 s, network-dependent).

## K. A library calls user code per pair

- Signature: passing a numba or Python callable to a library function that loops in Python (`sklearn.pairwise_distances(metric=callable)`).
- Fix: run the loop inside the compiled code.
- Example: umap #1291.

## L. Parallelism mismatched to the work

- Signature: four shapes. Threads with no task (an OpenMP loop or pool over fewer items than threads); tasks too small to pay for the thread start (12 threads for 16 scores); an existing `n_jobs` or thread setting that never reaches the hot path, which runs serial; a BLAS/OpenMP call right before a numba `prange` region, whose idle threads keep spinning and steal cores from it.
- Confirm: time a few items with the default thread count and with 1 thread; for the serial shape, CPU stays at one core during the hot site; for the BLAS shape, time the numba region alone after the BLAS call, with and without `threadpoolctl` limiting BLAS.
- Fix: cap threads at the block or work count, sized by the real work unit (scores, not rows, in xgboost #12821); or split the serial work across the existing setting, reusing the repo's own limits and kernels; for the BLAS shape, `threadpool_limits` around the BLAS call only.
- Examples: xgboost #12792 #12803 #12816 #12819 #12821, hdbscan #755, umap #1343 (BLAS limit in the projection, Linux fit −27%; Leland: "really good catch").
- Trap: check small and large inputs, thread safety and peak RSS; glibc arenas raised Linux peak ~50 MB in hdbscan #755, and its BallTree path had to stay serial.

## M. Read-ahead that gives bytes back

- Signature: a reader fetches a big block to find a line or record, then returns the extra bytes with a backward `lseek`, gated on `fstat` (`S_ISREG`, `st_size > 0`).
- Confirm: the hot site is one `read` syscall per line or record; strace or a syscall counter shows it. `semgrep.yml` rule `M-lseek-give-back` flags the seek-back for review; it does not prove data loss.
- Fix: keep the extra bytes in a buffer owned by the handle and serve the next read from it, whenever the reader can receive streams without guaranteed seek (pipes, stdin, pseudo-files). Pipes and stdin get faster too.
- Examples: bend #2157 (closed: seek-back lost data when `lseek` failed on a regular-looking pseudo-file, and ran 0.91x on pipes), replaced by the maintainer's #2178 (per-handle buffer, ~46x on pipes per his comment).
- Trap: before measuring, add a regression test that reads several times in a row from a file, a pipe and stdin and proves no byte is lost, including when seek fails; it goes red on the seek-back version.

## Numeric settings

- `fastmath=True` and `prange` can change results or threading: send them with broad benchmarks on several machines and identical results (Leland asked for both before merging umap #1255). Our own default is an issue first; umap #1256 (`prange`) was withdrawn by us, without a maintainer verdict.
- `cache=True` must keep results identical: verify equivalence and that a fresh process reuses the cache (pattern G). Send it for kernels on a measured first-call path, with per-process numbers (pynndescent #291, toponymy #237, vectorizers #169 merged).
