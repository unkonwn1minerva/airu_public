"""Runtime/data path helpers for AIRU."""

from pathlib import Path
import os
import sys

APP_NAME = "AIRU"


def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def runtime_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return project_root()


def data_root() -> Path:
    env_dir = os.getenv("AIRU_DATA_DIR", "").strip()
    if env_dir:
        root = Path(env_dir).expanduser().resolve()
        root.mkdir(parents=True, exist_ok=True)
        return root

    # 개발 모드에서는 기존 프로젝트 경로를 유지한다.
    if not getattr(sys, "frozen", False):
        return project_root()

    local_appdata = os.getenv("LOCALAPPDATA", "").strip()
    if local_appdata:
        root = Path(local_appdata) / APP_NAME
    else:
        root = Path.home() / f".{APP_NAME.lower()}"
    root.mkdir(parents=True, exist_ok=True)
    return root


def logs_dir() -> Path:
    path = data_root() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def auth_data_dir() -> Path:
    path = data_root() / "auth"
    path.mkdir(parents=True, exist_ok=True)
    return path


def evals_data_dir() -> Path:
    path = data_root() / "evals"
    path.mkdir(parents=True, exist_ok=True)
    return path


def workspace_data_dir() -> Path:
    path = data_root() / "workspaces"
    path.mkdir(parents=True, exist_ok=True)
    return path


def guest_workspace_dir() -> Path:
    path = workspace_data_dir() / "guest"
    path.mkdir(parents=True, exist_ok=True)
    return path


def user_workspace_dir() -> Path:
    path = workspace_data_dir() / "user"
    path.mkdir(parents=True, exist_ok=True)
    return path


def chat_memory_path() -> Path:
    return logs_dir() / "chat_memory.jsonl"


def unified_log_path() -> Path:
    return logs_dir() / "unified_all_logs.jsonl"


def web_workspace_path() -> Path:
    return logs_dir() / "web_workspace.json"


def guest_workspace_path(client_id: str) -> Path:
    return guest_workspace_dir() / f"{client_id}.json"


def user_workspace_path(user_id: str) -> Path:
    return user_workspace_dir() / f"{user_id}.json"


def auth_users_path() -> Path:
    return auth_data_dir() / "users.json"


def auth_sessions_path() -> Path:
    return auth_data_dir() / "sessions.json"


def eval_survey_submissions_path() -> Path:
    return evals_data_dir() / "survey_submissions.jsonl"


def eval_survey_review_queue_path() -> Path:
    return evals_data_dir() / "survey_review_queue.jsonl"


def long_term_memory_path() -> Path:
    return logs_dir() / "long_term_memory.jsonl"


def vosk_model_dir() -> Path:
    candidates = [
        runtime_root() / "vosk_model_ko",
        project_root() / "vosk_model_ko",
    ]
    for path in candidates:
        if path.is_dir():
            return path
    return candidates[0]
