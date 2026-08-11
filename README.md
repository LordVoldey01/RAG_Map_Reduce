# Scalable RAG with MapReduce

Two Retrieval-Augmented Generation ingestion pipelines — one sequential, one distributed across Ray workers — benchmarked head-to-head to find out **when parallelism actually starts paying for itself.**

> HKUST COMP4651 (Cloud Computing) final project · December 2025

---

## The finding

Distributing RAG ingestion is not a free win. Below ~15 MB the coordination overhead costs more than the parallelism saves — on the smallest corpus, MapReduce was **5.8× slower** than a plain single process. The two curves cross at roughly 15 MB, after which the distributed pipeline pulls steadily ahead, reaching a **1.38× speedup** at 85.8 MB and still widening.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/benchmark-dark.png">
  <img alt="Two panels. Left: ingestion time versus corpus size on a log axis, MapReduce and sequential curves crossing near 15 MB. Right: MapReduce speedup rising from 0.17x at 179 KB through break-even at 15.5 MB to 1.38x at 85.8 MB." src="docs/benchmark-light.png">
</picture>

| Corpus | MapReduce (8 workers) | Sequential | Speedup |
|---|---:|---:|---:|
| 8 files · 179 KB | 10.14 s | **1.76 s** | 0.17× |
| 16 files · 8.9 MB | 146.95 s | **106.82 s** | 0.73× |
| 24 files · 15.5 MB | **190.38 s** | 193.06 s | 1.01× ← crossover |
| 48 files · 33.6 MB | **379.07 s** | 411.56 s | 1.09× |
| 72 files · 42.4 MB | **454.01 s** | 514.41 s | 1.13× |
| 144 files · 85.8 MB | **742.88 s** | 1023.02 s | 1.38× |

Speedup = sequential ÷ MapReduce. Bold marks the faster pipeline. All runs on a single machine with Ray pinned to 8 workers; end-to-end ingestion time (load → chunk → embed → index), which is the number that matters since it captures both the parallel speedup *and* the scheduling, serialization, and index-merge overhead that distribution adds.

**Why the crossover exists.** The Map phase splits documents across workers that chunk and embed independently; the Reduce phase then merges the partial FAISS indices into one. That merge, plus task scheduling and data serialization, is a fixed cost paid regardless of corpus size. On small corpora it dominates. As the corpus grows, embedding generation — the genuinely expensive, parallelizable part — grows with it while the overhead stays roughly flat.

---

## Architecture

```mermaid
flowchart TB
    CLI["Typer CLI<br/>ingest · query · benchmark"] --> CFG["config.py<br/>YAML-driven"]
    CFG --> LOAD["data_loader.py<br/>txt · md · json · csv · pdf<br/>recursive directory walk"]

    LOAD --> CHOICE{"pipeline_type"}

    CHOICE -->|sequential| SEQ["sequential.py<br/>single process"]
    CHOICE -->|mapreduce| MAP

    subgraph MR ["MapReduce path — Ray"]
        MAP["MAP<br/>documents sharded across 8 workers"]
        MAP --> W1["worker 1..8<br/>chunk + embed"]
        W1 --> RED["REDUCE<br/>merge partial FAISS indices"]
    end

    SEQ --> STORE
    RED --> STORE["vector_store.py<br/>FAISS index, persisted"]

    STORE --> RETR["rag_chain.py<br/>LangChain RetrievalQA"]
    RETR --> LLM["Ollama<br/>llama3 / mistral"]
    LLM --> ANS["Answer"]
```

**Stack** — LangChain (loaders, `RecursiveCharacterTextSplitter`, RetrievalQA) · Ray (distributed map) · FAISS (vector store) · Sentence Transformers `all-MiniLM-L6-v2` (embeddings) · Ollama (local LLM) · Typer (CLI)

### A note on worker count

Ray defaults to spawning only one or two workers when you don't pin the count, which quietly makes the "distributed" pipeline barely distributed at all. That mistake is preserved in the repo rather than hidden:

- `pipelines/mapreduce.py` — worker count left to Ray's default
- `pipelines/mapreduce2.py` — worker count pinned to 8

**The benchmarks above use `mapreduce2.py`.** Dataset tiers were deliberately sized in multiples of 8 so each worker received a balanced share during the Map phase.

---

## Quickstart

**Prerequisites:** Python 3.10+, and [Ollama](https://ollama.ai) with at least one model pulled (`ollama pull llama3`).

```bash
git clone https://github.com/pagarwalad/RAG_Map_Reduce.git
cd RAG_Map_Reduce
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Make sure Ollama is running (`ollama serve`), then ingest and query the bundled sample corpus:

```bash
PYTHONPATH=src python -m rag_mapreduce.cli ingest --config configs/basic_sequential.yaml
PYTHONPATH=src python -m rag_mapreduce.cli query "What is retrieval-augmented generation?"
```

Swap in `configs/mapreduce_parallel.yaml` to run the same thing through Ray.

### Reproducing the benchmark

```bash
PYTHONPATH=src python -m rag_mapreduce.cli benchmark configs/basic_sequential.yaml configs/mapreduce_parallel.yaml
```

Point `dataset_path` at progressively larger corpora and give each run a distinct `index_name` so artifacts don't collide. Add `--measure` to any `ingest` or `query` command for a per-stage timing breakdown (chunking / embedding / indexing, or retrieval / generation).

---

## CLI

| Command | What it does |
|---|---|
| `ingest` | Load the dataset, build a FAISS index via the configured `pipeline_type`, persist to `artifacts/vectorstores/<index_name>` |
| `query` | Run RetrievalQA against the existing index — no re-ingestion |
| `benchmark CONFIG...` | Ingest under each config in turn and print a comparison table |

## Configuration

Everything is driven by YAML in `configs/`. Two presets ship ready to use — `basic_sequential.yaml` and `mapreduce_parallel.yaml` — differing only in `pipeline_type`.

| Key | Purpose |
|---|---|
| `pipeline_type` | `sequential` or `mapreduce` |
| `dataset_path` | File or directory; directories are walked recursively |
| `chunk` | Size, overlap, and separators for the text splitter |
| `embedding` | Provider and model (default `all-MiniLM-L6-v2`) |
| `vector_store` | FAISS persistence directory and distance metric |
| `mapreduce` | Worker count, batch size, optional `ray_address` for a remote cluster |
| `ollama` | Model name, base URL, temperature |
| `retrieval` | Top-k neighbours at query time |

## Layout

```
src/rag_mapreduce/
├── cli.py               # Typer entrypoint
├── config.py            # YAML → typed config
├── data_loader.py       # Multi-format recursive loader
├── chunking.py          # RecursiveCharacterTextSplitter wrapper
├── embeddings.py        # HuggingFace sentence-transformers backend
├── vector_store.py      # FAISS persistence helpers
├── rag_chain.py         # RetrievalQA construction
├── evaluation.py        # Benchmark helpers → tidy DataFrames
└── pipelines/
    ├── sequential.py    # Baseline single-process ingestion
    ├── mapreduce.py     # Ray, default worker count
    └── mapreduce2.py    # Ray, pinned at 8 workers  ← used for benchmarks
```

Run `pytest` from the repo root for the unit tests under `tests/`.

---

## Limitations

- **Single machine.** Every benchmark ran on one host with 8 Ray workers, so this measures multi-core parallelism, not a true multi-node cluster. Network transfer costs are absent.
- **Corpus ceiling.** We planned 1 GB and 10 GB tiers; embedding generation at that scale was impractical locally, so the largest corpus tested is 85.8 MB.
- **Plain text only.** Benchmark corpora were `.txt`. The loader handles PDF/CSV/JSON, but those paths aren't represented in the timings.
- **Single run per configuration.** No repeated trials, so the numbers carry no variance estimate.

## Possible extensions

Automatic pipeline selection based on corpus size · GPU-accelerated embeddings · a real multi-node Ray cluster on AWS/GCP · applying MapReduce to the *retrieval* stage rather than just ingestion · Grafana or Ray Dashboard instrumentation.

---

## Credits

Built by **Daniel Gavra**, **Fetullakh Sam**, and **Pranav Agarwal** for COMP4651 at HKUST.

Original team repository: [FetBoba/MapReduce-RAG](https://github.com/FetBoba/MapReduce-RAG)
