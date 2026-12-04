"""Start the generated agent with the OpenAI key taken from the environment
or from a local `.env` file (OPENAI_API_KEY=...), so the key is never written
into a generated or committed file.

Run from the repository root:  .venv-agent/bin/python app/run_agent.py
"""
import os
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENT_DIR = ROOT / "out" / "app" / "agents" / "species_assistant"


def read_key() -> str:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    env_file = ROOT / ".env"
    if not key and env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "OPENAI_API_KEY":
                key = value.strip().strip('"').strip("'")
    return key


if __name__ == "__main__":
    key = read_key()
    if not key:
        sys.exit("No OpenAI key found. Put a line OPENAI_API_KEY=... in the file .env at the repository root "
                 "(it is ignored by git), or set the OPENAI_API_KEY environment variable, then start again.")
    from baf.core.agent import Agent

    load_properties = Agent.load_properties

    def load_with_key(self, path):
        load_properties(self, path)
        self._config["nlp.openai.api_key"] = key      # in memory only

    Agent.load_properties = load_with_key
    os.chdir(AGENT_DIR)
    sys.path.insert(0, str(AGENT_DIR))
    runpy.run_path(str(AGENT_DIR / "species_assistant.py"), run_name="__main__")
