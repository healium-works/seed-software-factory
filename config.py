"""
Configuration management for the Agent Factory.
Loads settings from environment variables or .env file with zero external dependencies.
"""
import os
from pathlib import Path


def load_dotenv(dotenv_path: str = ".env"):
    """Simple .env loader avoiding external dependencies."""
    p = Path(dotenv_path)
    if not p.is_file():
        return
    try:
        with open(p, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip("'\"")
                if k not in os.environ:
                    os.environ[k] = v
    except Exception:
        pass


# Automatically load .env if present
load_dotenv()


class FactoryConfig:
    def __init__(
        self,
        base_url: str = None,
        api_key: str = None,
        model: str = None,
        temperature: float = 0.2,
        output_dir: str = "generated_apps",
        mock_mode: bool = False,
        price_input_per_1m: float = 0.20,
        price_output_per_1m: float = 0.60,
    ):
        self.base_url = (base_url or os.getenv("LLM_BASE_URL", "http://localhost:8000/v1")).rstrip("/")
        self.api_key = api_key or os.getenv("LLM_API_KEY", "EMPTY")
        self.model = model or os.getenv("LLM_MODEL", "Qwen/Qwen2.5-Coder-32B-Instruct")
        self.temperature = float(os.getenv("LLM_TEMPERATURE", str(temperature)))
        self.output_dir = output_dir or os.getenv("OUTPUT_DIR", "generated_apps")
        self.mock_mode = mock_mode or os.getenv("MOCK_MODE", "false").lower() in ("true", "1", "yes")
        self.price_input_per_1m = float(os.getenv("PRICE_INPUT_PER_1M", str(price_input_per_1m)))
        self.price_output_per_1m = float(os.getenv("PRICE_OUTPUT_PER_1M", str(price_output_per_1m)))

    def to_dict(self):
        return {
            "base_url": self.base_url,
            "api_key": "***" if self.api_key and self.api_key != "EMPTY" else "EMPTY",
            "model": self.model,
            "temperature": self.temperature,
            "output_dir": self.output_dir,
            "mock_mode": self.mock_mode,
            "price_input_per_1m": self.price_input_per_1m,
            "price_output_per_1m": self.price_output_per_1m,
        }
