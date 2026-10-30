"""
OpenAI-Compatible LLM Client for Open Source Models on RunPod, GCP (vLLM/TGI), or Ollama.
Implemented with zero external dependencies (standard library urllib.request + json).
"""
import json
import time
import urllib.request
import urllib.error
from typing import List, Dict, Optional, Tuple
from config import FactoryConfig
from llm.tracker import UsageTracker


class LLMClient:
    def __init__(self, config: FactoryConfig, tracker: Optional[UsageTracker] = None):
        self.config = config
        self.tracker = tracker or UsageTracker(
            price_input_per_1m=config.price_input_per_1m,
            price_output_per_1m=config.price_output_per_1m,
        )

    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        stage: str = "General",
        temperature: Optional[float] = None,
        max_tokens: int = 4096,
    ) -> Tuple[str, Dict[str, int]]:
        """
        Calls an OpenAI-compatible /v1/chat/completions endpoint.
        Returns: (assistant_message_content, token_usage_dict)
        """
        temp = temperature if temperature is not None else self.config.temperature

        # Handle Mock Mode for local testing/prototyping without live GPU
        if self.config.mock_mode:
            return self._mock_completion(messages, stage)

        endpoint = f"{self.config.base_url}/chat/completions"
        payload = {
            "model": self.config.model,
            "messages": messages,
            "temperature": temp,
            "max_tokens": max_tokens,
        }
        data_bytes = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.config.api_key}",
        }

        req = urllib.request.Request(endpoint, data=data_bytes, headers=headers, method="POST")

        start_time = time.time()
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                resp_bytes = resp.read()
                data = json.loads(resp_bytes.decode("utf-8"))
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"HTTP {e.code} from LLM endpoint ({endpoint}): {error_body}")
        except urllib.error.URLError as e:
            raise RuntimeError(
                f"Failed to connect to LLM endpoint at {endpoint}: {e.reason}. "
                "Check if your RunPod/GCP vLLM server is running or enable mock mode with --mock."
            )
        duration = time.time() - start_time

        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        prompt_tokens = usage.get("prompt_tokens", len(str(messages)) // 4)
        completion_tokens = usage.get("completion_tokens", len(content) // 4)

        self.tracker.record_call(
            stage=stage,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            duration_seconds=duration,
        )

        return content, {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens}

    def _mock_completion(self, messages: List[Dict[str, str]], stage: str) -> Tuple[str, Dict[str, int]]:
        """Mock synthesis for instant offline dry-run and pipeline verification."""
        time.sleep(0.3)  # simulate brief network roundtrip
        user_prompt = ""
        for m in reversed(messages):
            if m["role"] == "user":
                user_prompt = m["content"]
                break

        if stage == "Architect":
            content = json.dumps({
                "app_name": "task-flow-app",
                "app_title": "TaskFlow - Modern Task & Project Hub",
                "description": "Full-stack Kanban & task manager with FastAPI backend, SQLite database, and reactive web UI.",
                "features": [
                    "CRUD tasks with status columns (Backlog, In Progress, Done)",
                    "Priority badges (Low, Medium, High)",
                    "Instant search and filter by status and priority",
                    "Persistent SQLite storage with REST API",
                    "Health check & API documentation"
                ],
                "backend_stack": "FastAPI + Uvicorn + SQLite",
                "frontend_stack": "HTML5 + TailwindCSS + Vanilla JS (Reactive)",
                "data_models": [
                    {"name": "Task", "fields": ["id", "title", "description", "status", "priority", "created_at"]}
                ],
                "endpoints": [
                    {"method": "GET", "path": "/api/tasks", "description": "List all tasks"},
                    {"method": "POST", "path": "/api/tasks", "description": "Create a new task"},
                    {"method": "PUT", "path": "/api/tasks/{task_id}", "description": "Update task status or content"},
                    {"method": "DELETE", "path": "/api/tasks/{task_id}", "description": "Delete a task"},
                    {"method": "GET", "path": "/healthz", "description": "Health check"}
                ],
                "hosting": {
                    "container_port": 8000,
                    "target": "GCP Cloud Run / Docker Compose"
                }
            }, indent=2)
        elif stage in ("Developer", "Fullstack Developer"):
            content = json.dumps({
                "files": {
                    "pyproject.toml": (
                        "[project]\n"
                        "name = \"task-flow-app\"\n"
                        "version = \"0.1.0\"\n"
                        "description = \"TaskFlow - Full-stack Kanban with FastAPI & uv\"\n"
                        "readme = \"README.md\"\n"
                        "requires-python = \">=3.10\"\n"
                        "dependencies = [\n"
                        "    \"fastapi>=0.110.0\",\n"
                        "    \"uvicorn[standard]>=0.28.0\",\n"
                        "    \"pydantic>=2.0.0\",\n"
                        "]\n"
                    ),
                    "main.py": (
                        "from fastapi import FastAPI, HTTPException\n"
                        "from fastapi.staticfiles import StaticFiles\n"
                        "from fastapi.responses import FileResponse\n"
                        "from pydantic import BaseModel\n"
                        "from typing import List, Optional\n"
                        "import sqlite3, os, datetime\n\n"
                        "app = FastAPI(title='TaskFlow API', version='1.0.0')\n\n"
                        "DB_PATH = os.getenv('DB_PATH', 'tasks.db')\n\n"
                        "def init_db():\n"
                        "    conn = sqlite3.connect(DB_PATH)\n"
                        "    c = conn.cursor()\n"
                        "    c.execute('''CREATE TABLE IF NOT EXISTS tasks (\n"
                        "        id INTEGER PRIMARY KEY AUTOINCREMENT,\n"
                        "        title TEXT NOT NULL,\n"
                        "        description TEXT,\n"
                        "        status TEXT DEFAULT 'todo',\n"
                        "        priority TEXT DEFAULT 'medium',\n"
                        "        created_at TEXT\n"
                        "    )''')\n"
                        "    conn.commit()\n"
                        "    conn.close()\n\n"
                        "init_db()\n\n"
                        "class TaskCreate(BaseModel):\n"
                        "    title: str\n"
                        "    description: Optional[str] = ''\n"
                        "    priority: Optional[str] = 'medium'\n\n"
                        "class TaskUpdate(BaseModel):\n"
                        "    title: Optional[str] = None\n"
                        "    description: Optional[str] = None\n"
                        "    status: Optional[str] = None\n"
                        "    priority: Optional[str] = None\n\n"
                        "@app.get('/healthz')\n"
                        "def health():\n"
                        "    return {'status': 'healthy', 'timestamp': datetime.datetime.utcnow().isoformat()}\n\n"
                        "@app.get('/api/tasks')\n"
                        "def list_tasks():\n"
                        "    conn = sqlite3.connect(DB_PATH)\n"
                        "    c = conn.cursor()\n"
                        "    c.execute('SELECT id, title, description, status, priority, created_at FROM tasks ORDER BY id DESC')\n"
                        "    rows = c.fetchall()\n"
                        "    conn.close()\n"
                        "    return [{'id': r[0], 'title': r[1], 'description': r[2], 'status': r[3], 'priority': r[4], 'created_at': r[5]} for r in rows]\n\n"
                        "@app.post('/api/tasks')\n"
                        "def create_task(t: TaskCreate):\n"
                        "    conn = sqlite3.connect(DB_PATH)\n"
                        "    c = conn.cursor()\n"
                        "    now = datetime.datetime.utcnow().isoformat()\n"
                        "    c.execute('INSERT INTO tasks (title, description, status, priority, created_at) VALUES (?, ?, ?, ?, ?)',\n"
                        "              (t.title, t.description, 'todo', t.priority, now))\n"
                        "    task_id = c.lastrowid\n"
                        "    conn.commit()\n"
                        "    conn.close()\n"
                        "    return {'id': task_id, 'title': t.title, 'description': t.description, 'status': 'todo', 'priority': t.priority, 'created_at': now}\n\n"
                        "@app.put('/api/tasks/{task_id}')\n"
                        "def update_task(task_id: int, t: TaskUpdate):\n"
                        "    conn = sqlite3.connect(DB_PATH)\n"
                        "    c = conn.cursor()\n"
                        "    fields, vals = [], []\n"
                        "    if t.title is not None:\n"
                        "        fields.append('title = ?'); vals.append(t.title)\n"
                        "    if t.description is not None:\n"
                        "        fields.append('description = ?'); vals.append(t.description)\n"
                        "    if t.status is not None:\n"
                        "        fields.append('status = ?'); vals.append(t.status)\n"
                        "    if t.priority is not None:\n"
                        "        fields.append('priority = ?'); vals.append(t.priority)\n"
                        "    if not fields:\n"
                        "        conn.close()\n"
                        "        return {'updated': False}\n"
                        "    vals.append(task_id)\n"
                        "    c.execute(f'UPDATE tasks SET {\", \".join(fields)} WHERE id = ?', vals)\n"
                        "    conn.commit()\n"
                        "    conn.close()\n"
                        "    return {'updated': True}\n\n"
                        "@app.delete('/api/tasks/{task_id}')\n"
                        "def delete_task(task_id: int):\n"
                        "    conn = sqlite3.connect(DB_PATH)\n"
                        "    c = conn.cursor()\n"
                        "    c.execute('DELETE FROM tasks WHERE id = ?', (task_id,))\n"
                        "    conn.commit()\n"
                        "    conn.close()\n"
                        "    return {'deleted': True}\n\n"
                        "if os.path.exists('static'):\n"
                        "    app.mount('/static', StaticFiles(directory='static'), name='static')\n\n"
                        "@app.get('/')\n"
                        "def index():\n"
                        "    if os.path.exists('static/index.html'):\n"
                        "        return FileResponse('static/index.html')\n"
                        "    return {'message': 'TaskFlow API is running. Open /docs for Swagger UI'}\n"
                    ),
                    "static/index.html": (
                        "<!DOCTYPE html>\n"
                        "<html lang='en'>\n"
                        "<head>\n"
                        "  <meta charset='UTF-8'>\n"
                        "  <meta name='viewport' content='width=device-width, initial-scale=1.0'>\n"
                        "  <title>TaskFlow Hub</title>\n"
                        "  <script src='https://cdn.tailwindcss.com'></script>\n"
                        "</head>\n"
                        "<body class='bg-slate-900 text-slate-100 min-h-screen flex flex-col font-sans'>\n"
                        "  <header class='border-b border-slate-800 bg-slate-900/80 backdrop-blur sticky top-0 px-6 py-4 flex justify-between items-center'>\n"
                        "    <div class='flex items-center gap-3'>\n"
                        "      <div class='w-8 h-8 rounded-lg bg-indigo-500 flex items-center justify-center font-bold text-white shadow-lg shadow-indigo-500/30'>TF</div>\n"
                        "      <h1 class='text-xl font-bold tracking-tight'>TaskFlow</h1>\n"
                        "    </div>\n"
                        "    <span class='text-xs px-2.5 py-1 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'>Live API Connected</span>\n"
                        "  </header>\n"
                        "  <main class='flex-1 max-w-6xl w-full mx-auto p-6 flex flex-col gap-6'>\n"
                        "    <div class='bg-slate-800/50 p-4 rounded-xl border border-slate-700/60 flex flex-wrap gap-3 items-center'>\n"
                        "      <input id='taskTitle' placeholder='New task title...' class='flex-1 min-w-[200px] bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-indigo-500'>\n"
                        "      <select id='taskPriority' class='bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none'>\n"
                        "        <option value='low'>Low Priority</option>\n"
                        "        <option value='medium' selected>Medium Priority</option>\n"
                        "        <option value='high'>High Priority</option>\n"
                        "      </select>\n"
                        "      <button onclick='createTask()' class='bg-indigo-600 hover:bg-indigo-500 text-white font-medium text-sm px-4 py-2 rounded-lg transition-all shadow-md shadow-indigo-600/30'>+ Add Task</button>\n"
                        "    </div>\n"
                        "    <div class='grid grid-cols-1 md:grid-cols-3 gap-6 flex-1'>\n"
                        "      <div class='bg-slate-800/30 rounded-xl p-4 border border-slate-800 flex flex-col'>\n"
                        "        <h2 class='font-semibold text-sm text-slate-400 uppercase tracking-wider mb-4 flex items-center justify-between'><span>To Do</span><span id='todo-count' class='text-xs bg-slate-800 px-2 py-0.5 rounded-full'>0</span></h2>\n"
                        "        <div id='col-todo' class='flex flex-col gap-3 flex-1 overflow-y-auto'></div>\n"
                        "      </div>\n"
                        "      <div class='bg-slate-800/30 rounded-xl p-4 border border-slate-800 flex flex-col'>\n"
                        "        <h2 class='font-semibold text-sm text-indigo-400 uppercase tracking-wider mb-4 flex items-center justify-between'><span>In Progress</span><span id='prog-count' class='text-xs bg-slate-800 px-2 py-0.5 rounded-full'>0</span></h2>\n"
                        "        <div id='col-in_progress' class='flex flex-col gap-3 flex-1 overflow-y-auto'></div>\n"
                        "      </div>\n"
                        "      <div class='bg-slate-800/30 rounded-xl p-4 border border-slate-800 flex flex-col'>\n"
                        "        <h2 class='font-semibold text-sm text-emerald-400 uppercase tracking-wider mb-4 flex items-center justify-between'><span>Done</span><span id='done-count' class='text-xs bg-slate-800 px-2 py-0.5 rounded-full'>0</span></h2>\n"
                        "        <div id='col-done' class='flex flex-col gap-3 flex-1 overflow-y-auto'></div>\n"
                        "      </div>\n"
                        "    </div>\n"
                        "  </main>\n"
                        "  <script>\n"
                        "    async function loadTasks() {\n"
                        "      const res = await fetch('/api/tasks');\n"
                        "      const tasks = await res.json();\n"
                        "      ['todo', 'in_progress', 'done'].forEach(s => document.getElementById('col-' + s).innerHTML = '');\n"
                        "      let counts = { todo: 0, in_progress: 0, done: 0 };\n"
                        "      tasks.forEach(t => {\n"
                        "        counts[t.status] = (counts[t.status] || 0) + 1;\n"
                        "        const el = document.createElement('div');\n"
                        "        el.className = 'bg-slate-800 p-3 rounded-lg border border-slate-700/80 shadow-sm flex flex-col gap-2';\n"
                        "        el.innerHTML = `\n"
                        "          <div class='flex justify-between items-start gap-2'>\n"
                        "            <p class='text-sm font-medium text-slate-100'>${t.title}</p>\n"
                        "            <button onclick='deleteTask(${t.id})' class='text-slate-500 hover:text-rose-400 text-xs'>&times;</button>\n"
                        "          </div>\n"
                        "          <div class='flex justify-between items-center text-xs text-slate-400 mt-1'>\n"
                        "            <span class='px-1.5 py-0.5 rounded bg-slate-900 border border-slate-700'>${t.priority}</span>\n"
                        "            <div class='flex gap-1'>\n"
                        "              ${t.status !== 'todo' ? `<button onclick=\"moveTask(${t.id}, 'todo')\" class='hover:text-indigo-400'>&larr;</button>` : ''}\n"
                        "              ${t.status === 'todo' ? `<button onclick=\"moveTask(${t.id}, 'in_progress')\" class='hover:text-indigo-400'>&rarr;</button>` : ''}\n"
                        "              ${t.status === 'in_progress' ? `<button onclick=\"moveTask(${t.id}, 'done')\" class='hover:text-emerald-400'>&rarr;</button>` : ''}\n"
                        "            </div>\n"
                        "          </div>\n"
                        "        `;\n"
                        "        const container = document.getElementById('col-' + (t.status || 'todo'));\n"
                        "        if (container) container.appendChild(el);\n"
                        "      });\n"
                        "      document.getElementById('todo-count').innerText = counts.todo || 0;\n"
                        "      document.getElementById('prog-count').innerText = counts.in_progress || 0;\n"
                        "      document.getElementById('done-count').innerText = counts.done || 0;\n"
                        "    }\n"
                        "    async function createTask() {\n"
                        "      const title = document.getElementById('taskTitle').value.trim();\n"
                        "      if (!title) return;\n"
                        "      const priority = document.getElementById('taskPriority').value;\n"
                        "      await fetch('/api/tasks', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ title, priority }) });\n"
                        "      document.getElementById('taskTitle').value = '';\n"
                        "      loadTasks();\n"
                        "    }\n"
                        "    async function moveTask(id, status) {\n"
                        "      await fetch('/api/tasks/' + id, { method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ status }) });\n"
                        "      loadTasks();\n"
                        "    }\n"
                        "    async function deleteTask(id) {\n"
                        "      await fetch('/api/tasks/' + id, { method: 'DELETE' });\n"
                        "      loadTasks();\n"
                        "    }\n"
                        "    loadTasks();\n"
                        "  </script>\n"
                        "</body>\n"
                        "</html>\n"
                    )
                }
            }, indent=2)
        elif stage in ("DevOps", "DevOps Engineer"):
            content = json.dumps({
                "files": {
                    "Dockerfile": (
                        "# Fast, multi-stage container build powered by uv\n"
                        "FROM python:3.11-slim\n\n"
                        "ENV PYTHONDONTWRITEBYTECODE=1 \\\n"
                        "    PYTHONUNBUFFERED=1 \\\n"
                        "    PORT=8000\n\n"
                        "# Install uv\n"
                        "COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/\n\n"
                        "WORKDIR /app\n"
                        "RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*\n\n"
                        "# Install dependencies using uv sync for rapid installation\n"
                        "COPY pyproject.toml .\n"
                        "RUN uv pip install --system --no-cache -r pyproject.toml\n\n"
                        "COPY . .\n\n"
                        "EXPOSE 8000\n\n"
                        "HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \\\n"
                        "  CMD curl -f http://localhost:8000/healthz || exit 1\n\n"
                        "CMD [\"uvicorn\", \"main:app\", \"--host\", \"0.0.0.0\", \"--port\", \"8000\"]\n"
                    ),
                    "docker-compose.yml": (
                        "version: '3.8'\n"
                        "services:\n"
                        "  app:\n"
                        "    build: .\n"
                        "    container_name: taskflow_app\n"
                        "    ports:\n"
                        "      - \"8000:8000\"\n"
                        "    volumes:\n"
                        "      - ./data:/app/data\n"
                        "    environment:\n"
                        "      - DB_PATH=/app/data/tasks.db\n"
                        "      - PORT=8000\n"
                        "    restart: unless-stopped\n"
                    ),
                    ".dockerignore": (
                        "__pycache__\n"
                        "*.pyc\n"
                        "*.pyo\n"
                        ".git\n"
                        ".env\n"
                        ".venv\n"
                        ".uv\n"
                        "data/\n"
                    ),
                    "deploy-cloud-run.sh": (
                        "#!/usr/bin/env bash\n"
                        "set -euo pipefail\n\n"
                        "# Deploy to Google Cloud Run\n"
                        "SERVICE_NAME=\"taskflow-app\"\n"
                        "REGION=\"us-central1\"\n"
                        "PROJECT_ID=\"$(gcloud config get-value project)\"\n"
                        "IMAGE=\"gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest\"\n\n"
                        "echo \"Building container image: ${IMAGE}...\"\n"
                        "gcloud builds submit --tag \"${IMAGE}\"\n\n"
                        "echo \"Deploying to Cloud Run...\"\n"
                        "gcloud run deploy \"${SERVICE_NAME}\" \\\n"
                        "  --image \"${IMAGE}\" \\\n"
                        "  --platform managed \\\n"
                        "  --region \"${REGION}\" \\\n"
                        "  --allow-unauthenticated \\\n"
                        "  --port 8000\n\n"
                        "echo \"Deployment completed successfully!\"\n"
                    ),
                    "README.md": (
                        "# TaskFlow Hub\n\n"
                        "Fullstack web application powered by FastAPI, SQLite, and TailwindCSS.\n\n"
                        "## Local Development with uv\n\n"
                        "```bash\n"
                        "# Install dependencies\n"
                        "uv pip install -r pyproject.toml\n\n"
                        "# Run application\n"
                        "uv run uvicorn main:app --reload --port 8000\n"
                        "```\n\n"
                        "## Run with Docker Compose\n\n"
                        "```bash\n"
                        "docker compose up --build\n"
                        "```\n\n"
                        "## Deploy to Google Cloud Run\n\n"
                        "```bash\n"
                        "./deploy-cloud-run.sh\n"
                        "```\n"
                    )
                }
            }, indent=2)
        else:
            content = json.dumps({"status": "verified", "passed": True, "notes": "Syntax & configuration checks passed."})

        prompt_tokens = len(user_prompt) // 4 + 150
        completion_tokens = len(content) // 4
        self.tracker.record_call(
            stage=stage,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            duration_seconds=0.3,
        )
        return content, {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens}
