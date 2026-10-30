# Agent Factory: App & Cloud Infrastructure Generator

A lightweight, modular **Agent Factory** that transforms natural-language product ideas into **production-ready full-stack applications** alongside their **hosting infrastructure** (Docker containers, Compose, and Google Cloud Run deployment scripts).

It supports **open-source LLMs** (e.g., `Qwen/Qwen2.5-Coder-32B`, `meta-llama/Llama-3.1-70B`) hosted on **RunPod**, **GCP**, or **local vLLM/Ollama**, with built-in **token and usage analytics**.

---

## 🏗️ Architecture: Hybrid State Loop & Declarative YAML Pipelines

All stages in the Agent Factory can be defined entirely as **declarative YAML specifications** (in [`pipeline.yaml`](file:///Users/anupmanekar/DevWorkspace/agent-factory/pipeline.yaml)) without touching Python code!

```mermaid
flowchart LR
    YAML[pipeline.yaml] --> Loader[Pipeline Loader]
    Loader --> Stage1[1. Architect: llm_json]
    Stage1 --> Stage2[2. Developer: llm_files]
    Stage2 --> Stage3[3. DevOps: llm_files]
    Stage3 --> Stage4[4. Verifier: validator]
    Stage4 --> App[Production App + Infra Bundle]
```

### Why define stages in YAML?
1. **Zero-Code Workflows**: Add, remove, re-order, or customize stages simply by editing a YAML file.
2. **Version Control & GitOps**: Stage prompts, temperatures, and validation rules can be branched, reviewed, and versioned in Git.
3. **Pluggable Stage Types**:
   - `llm_json`: Calls LLM expecting a structured JSON object (e.g. specifications, data models).
   - `llm_files`: Calls LLM expecting a dictionary of generated source and infrastructure files.
   - `validator`: Runs deterministic rules (AST syntax parsing, dependency checks, Docker linting) with automatic self-repair.
4. **Dynamic Templating**: Pass context between stages using `{{ user_prompt }}`, `{{ specs }}`, `{{ code_files_keys }}`.

---

## 🚀 Quick Start with uv

The factory is configured with `pyproject.toml` and runs with the **uv runner**:

### 1. Test Drive with Instant Mock Mode (No GPU needed)
Verify the complete declarative pipeline and output bundle in 1 second:
```bash
uv run agent-factory build "A real-time Kanban task management app with SQLite persistence" --mock
```

### 2. View Current Configuration
```bash
uv run agent-factory info
```

---

## 📡 Connecting Open-Source LLMs (RunPod / GCP / Local)

The factory communicates with any **OpenAI-compatible `/v1/chat/completions` API** (standard with vLLM, TGI, and Ollama).

### Option A: RunPod (vLLM Pod)
1. Deploy a GPU Pod on RunPod (e.g., 1x RTX 4090 or A40) using the official `RunPod vLLM` template.
2. Start vLLM with your desired open-source model:
   ```bash
   python3 -m vllm.entrypoints.openai.api_server \
       --model Qwen/Qwen2.5-Coder-32B-Instruct \
       --port 8000
   ```
3. Copy your RunPod HTTP proxy URL (e.g. `https://<pod-id>-8000.proxy.runpod.net/v1`).
4. Run the factory:
   ```bash
   python3 cli.py build "A developer notes app with markdown preview and tagging" \
       --endpoint "https://<pod-id>-8000.proxy.runpod.net/v1" \
       --model "Qwen/Qwen2.5-Coder-32B-Instruct"
   ```

### Option B: Google Cloud Platform (Compute Engine VM with GPU)
1. Provision a GCE VM with an NVIDIA L4 or A100 GPU running Container-Optimized OS or Ubuntu.
2. Run vLLM in Docker:
   ```bash
   docker run --gpus all -d -p 8000:8000 --ipc=host \
       vllm/vllm-openai:latest \
       --model meta-llama/Meta-Llama-3.1-70B-Instruct
   ```
3. Run the factory pointing to your GCP VM external IP:
   ```bash
   python3 cli.py build "Real estate listing directory with SQLite and search filter" \
       --endpoint "http://<gcp-vm-ip>:8000/v1" \
       --model "meta-llama/Meta-Llama-3.1-70B-Instruct"
   ```

### Option C: Local (Ollama or Local vLLM on Mac/Linux)
```bash
# With Ollama running locally:
python3 cli.py build "Expense tracker with monthly breakdown and charts" \
    --endpoint "http://localhost:11434/v1" \
    --model "qwen2.5-coder:32b"
```

---

## 📊 Token Usage & Cost Tracking

Every run automatically instruments each stage and prints a granular analytics report:

```
---------------------------------------------------------------------------------
STAGE            | CALLS | PROMPT   | COMPL    | TOTAL    | TIME (s) | EST. COST 
---------------------------------------------------------------------------------
Architect        | 1     | 182      | 362      | 544      | 0.30     | $0.00025  
Developer        | 1     | 554      | 2383     | 2937     | 0.30     | $0.00154  
DevOps           | 1     | 488      | 389      | 877      | 0.30     | $0.00033  
---------------------------------------------------------------------------------
TOTAL            | 3     | 1224     | 3134     | 4358     | 0.90     | $0.00213  
---------------------------------------------------------------------------------
```

Custom token pricing can be specified in `.env` or via CLI flags:
```bash
python3 cli.py build "..." --price-in 0.15 --price-out 0.50
```

---

## 🚢 Running & Hosting Generated Applications

Once generated in `generated_apps/<app-name>/`:

### 1. Local Python Run
```bash
cd generated_apps/task-flow-app
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```
Open [http://localhost:8000](http://localhost:8000) in your browser.

### 2. Local Docker Compose
```bash
cd generated_apps/task-flow-app
docker compose up --build
```

### 3. Deploy to Google Cloud Run
Each generated app includes a production deployment script:
```bash
cd generated_apps/task-flow-app
./deploy-cloud-run.sh
```
This builds the container image via Google Cloud Build and deploys to Cloud Run with automatic SSL and scaling.
