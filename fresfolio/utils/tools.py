from pathlib import Path
import contextlib
import sqlite3
from typing import Union, Generic, Literal, TypeVar
from dataclasses import dataclass
import traceback
import importlib.util
import shutil
import uuid
import subprocess
import threading
import requests
from datetime import datetime
import json
import mimetypes
import os
import time

_ai_requests_lock = threading.Lock()
_active_ai_cancel_events = set()

AI_API_URL = "https://router.requesty.ai/v1/chat/completions"
AI_CONNECT_TIMEOUT = 30   # seconds allowed to establish the connection
AI_READ_TIMEOUT = 600     # max seconds of silence between two chunks of the stream
AI_MAX_ATTEMPTS = 3       # total attempts when a failure looks transient
AI_MODELS_URL = "https://router.requesty.ai/v1/models"  # Requesty "Model Library"
AI_MODELS_CACHE_SECONDS = 600  # the library is cached to avoid a request per search
AI_PRICE_TOKENS = 1_000_000    # library prices are per token, they are shown per 1M tokens

_ai_models_cache_lock = threading.Lock()
_ai_models_cache = {"time": 0.0, "models": None}

T = TypeVar("T")

@dataclass
class Success(Generic[T]):
    data: T
    message: str | None = None
    ok: Literal[True] = True

@dataclass
class Failure:
    message: str
    data: None = None
    ok: Literal[False] = False

if importlib.util.find_spec("omilayers") is not None:
    from omilayers import Omilayers
    import duckdb

APPDIR = Path("~/fresfolio").expanduser()
APPDB = APPDIR.joinpath("fresfolio.db")
REFERENCESDB = APPDIR.joinpath("fresfolio_references.db")
INSTRUCTIONSDIR = APPDIR.joinpath("ai_instructions")
INSTRUCTIONS_SETTINGS = INSTRUCTIONSDIR.joinpath("ai_instructions_settings.json")

def log_traceback():
    with open(APPDIR.joinpath("fresfolio.log"), 'w') as outf:
        traceback.print_exc(file=outf)

def empty_log_traceback():
    with open(APPDIR.joinpath("fresfolio.log"), 'w') as outf:
        pass

def is_module_installed(module_name):
    return importlib.util.find_spec(module_name) is not None

def generate_uuid() -> str:
    return uuid.uuid4().hex

def has_extras():
    extra_modules = [
            "pyarrow",
            "omilayers",
            "docx",
            "pymupdf4llm",
    ]
    modules_installed = [is_module_installed(name) for name in extra_modules]
    if sum(modules_installed) != len(extra_modules):
        return False
    return True

def table_has_column(db:str, table:str, colname:str) -> bool:
    with contextlib.closing(sqlite3.connect(db)) as conn:
        with contextlib.closing(conn.cursor()) as c:
            c.execute(f'PRAGMA table_info({table})')
            columns = [row[1] for row in c.fetchall()]
    if colname not in columns:
        return False
    return True

def uuid_column_added_to_table(db:str, table:str) -> bool:
    try:
        with contextlib.closing(sqlite3.connect(db)) as conn:
            with contextlib.closing(conn.cursor()) as c:
                c.execute(f"ALTER TABLE {table} ADD COLUMN uuid TEXT")
                c.execute(f"SELECT id FROM {table} WHERE uuid IS NULL")
                rows = c.fetchall()
                for row in rows:
                    row_id = row[0]
                    c.execute(
                        f"UPDATE {table} SET uuid = ? WHERE id = ?", 
                        (uuid.uuid4().hex, row_id)
                    )
                conn.commit()
    except Exception:
        log_traceback()
        return False
    return True

def is_typst_installed() -> bool:
    """Check if typst is installed in the system."""
    if shutil.which("typst") is None:
        return False
    return True

def get_typst_path():
    """Returns typst path."""
    return shutil.which("typst")

def set_app_setting(setting:str, value:str) -> None:
    with contextlib.closing(sqlite3.connect(APPDB)) as conn:
        with contextlib.closing(conn.cursor()) as c:
            query = "SELECT 1 FROM settings WHERE key=(?)"
            c.execute(query, (setting, ))
            settingExists = c.fetchone()

            if settingExists:
                query = "UPDATE settings SET value=(?) WHERE key=(?)"
                c.execute(query, (value, setting))
                conn.commit()
            else:
                query = "INSERT INTO settings (key,value) VALUES (?,?)"
                c.execute(query, (setting, value))
                conn.commit()

def get_all_app_settings() -> Union[None, tuple]:
    with contextlib.closing(sqlite3.connect(APPDB)) as conn:
        with contextlib.closing(conn.cursor()) as c:
            query = "SELECT key,value FROM settings"
            c.execute(query)
            rows = c.fetchall()
    if not rows:
        return None
    return rows

def get_app_setting(setting:str) -> Union[str, None]:
    with contextlib.closing(sqlite3.connect(APPDB)) as conn:
        with contextlib.closing(conn.cursor()) as c:
            query = """
            SELECT value FROM settings 
            WHERE key=(?)
            """
            c.execute(query, (setting,))
            row = c.fetchone()
    if not row:
        return None
    return row[0]

def get_paths_for_project_dir_and_db(projectID:str) -> tuple:
    with contextlib.closing(sqlite3.connect(APPDB)) as conn:
        with contextlib.closing(conn.cursor()) as c:
            query = "SELECT path FROM projects WHERE uuid=(?)"
            c.execute(query, (projectID,))
            row = c.fetchone()
    if row:
        projectDirectory = row[0]
        projectDB = Path(projectDirectory).joinpath("project.db")
    else:
        projectDirectory = None
        projectDB = None
    return (projectDirectory, projectDB)

def get_project_name_based_on_id(projectID:str) -> str:
    with contextlib.closing(sqlite3.connect(APPDB)) as conn:
        with contextlib.closing(conn.cursor()) as c:
            query = "SELECT name FROM projects WHERE uuid=(?)"
            c.execute(query, (projectID,))
            row = c.fetchone()
    if row:
        return row[0]
    return None

def get_project_ID_based_on_name(projectName:str) -> int:
    with contextlib.closing(sqlite3.connect(APPDB)) as conn:
        with contextlib.closing(conn.cursor()) as c:
            query = "SELECT uuid FROM projects WHERE name=(?)"
            c.execute(query, (projectName,))
            row = c.fetchone()
    if row:
        return row[0]
    return None

def get_project_ID_based_on_uuid(projectUUID:str) -> int:
    with contextlib.closing(sqlite3.connect(APPDB)) as conn:
        with contextlib.closing(conn.cursor()) as c:
            query = "SELECT id FROM projects WHERE uuid=(?)"
            c.execute(query, (projectUUID,))
            row = c.fetchone()
    if row:
        return row[0]
    return None

def get_references_by_refnames(refnames:list) -> dict:
    """
    Returns {refname: {"id", "doi", "refname", "title", "authors", "year"}} for the
    refnames found in REFERENCESDB. Missing refnames are simply absent from the result.
    Never raises, so that a broken/missing references database cannot break rendering.
    """
    refnames = [str(r) for r in dict.fromkeys(refnames or []) if r]
    if not refnames or not REFERENCESDB.exists():
        return {}
    refs = {}
    try:
        with contextlib.closing(sqlite3.connect(REFERENCESDB)) as conn:
            with contextlib.closing(conn.cursor()) as c:
                # Chunk to stay below SQLite's limit of host parameters.
                for start in range(0, len(refnames), 500):
                    chunk = refnames[start:start + 500]
                    placeholders = ','.join('?' for _ in chunk)
                    # NOTE: "references" is a reserved SQLite keyword and must be quoted.
                    query = f'SELECT id, doi, refname, title, authors, year FROM "references" WHERE refname IN ({placeholders})'
                    c.execute(query, chunk)
                    for refID, doi, refname, title, authors, year in c.fetchall():
                        refs[refname] = {
                            "id": refID,
                            "doi": doi,
                            "refname": refname,
                            "title": title,
                            "authors": authors,
                            "year": year
                        }
    except Exception:
        log_traceback()
        return {}
    return refs

def get_projects_names_and_paths() -> list:
    with contextlib.closing(sqlite3.connect(APPDB)) as conn:
        with contextlib.closing(conn.cursor()) as c:
            query = "SELECT name,path FROM projects"
            c.execute(query)
            results = c.fetchall()
    return results

def get_project_info(projectAttribute:str, input_is_uuid:bool=False) -> dict:
    """
    If projectAttribute is string, it expects project name to be passed. 
    If projectAttribute is integer, it expectes project ID to be passed.
    """
    if input_is_uuid:
        projectID = projectAttribute
        projectName = get_project_name_based_on_id(projectID)
    else:
        projectName = projectAttribute
        projectID = get_project_ID_based_on_name(projectName) 
    projectDir, projectDB = get_paths_for_project_dir_and_db(projectID)
    return {"name":projectName, "ID":projectID, "dirFullPath":projectDir, "DB":projectDB}

def get_chapter_ID_based_on_name(projectID:str, notebookID:int, chapterName:str) -> int:
    projectDir, projectDB = get_paths_for_project_dir_and_db(projectID)
    with contextlib.closing(sqlite3.connect(projectDB)) as conn:
        with contextlib.closing(conn.cursor()) as c:
            query = "SELECT id FROM chapters WHERE notebookID=(?) AND chapter=(?)"
            c.execute(query, (notebookID, chapterName))
            result = c.fetchone()
    if result:
        return result[0]
    return None

def get_notebook_ID_based_on_name(projectID:str, notebookName:str) -> int:
    projectDir, projectDB = get_paths_for_project_dir_and_db(projectID)
    with contextlib.closing(sqlite3.connect(projectDB)) as conn:
        with contextlib.closing(conn.cursor()) as c:
            query = "SELECT id FROM notebooks WHERE notebook=(?)"
            c.execute(query, (notebookName, ))
            result = c.fetchone()
    if result:
        return result[0]
    return None

def filename_exists(projectName:str, filename:str) -> bool:
    projectsDir = get_app_setting("projectsDir")
    projectName = projectName
    filePath = Path(projectsDir).joinpath(f"{projectName}/{filename}")
    if filePath.exists():
        return True
    return False
    return (None, None)

def get_filepaths_from_wildcard_filename(projectInfo:dict, filename:str) -> list:
    wildcardPath = Path(projectInfo['dirFullPath']).joinpath(filename)
    files = list(wildcardPath.parent.glob(wildcardPath.name))
    filesJSON = []
    for fullFilePath in files:
        fullFilePathParts = fullFilePath.parts
        projectIDXinPath = fullFilePathParts.index(projectInfo['name'])
        filename = Path(*fullFilePathParts[projectIDXinPath+1:])
        fileURL = f"/api/files/{projectInfo['ID']}/{filename}"
        filePath = Path(projectInfo['dirFullPath']).joinpath(filename)
        filesJSON.append({"fileURL":fileURL, "filePath":filePath})
    return filesJSON

def convert_section_tags_to_list(tags:str) -> list:
    if "," in tags:
        return [tag.strip() for tag in tags.split(",") if tag]
    return [tags.strip()]

def convert_tag_args_to_json(tag_args:str) -> dict:
    if not tag_args:
        return {}
    try:
        args = [arg.strip() for arg in tag_args.split(",")]
        JSON = {}
        for arg in args:
            key,value = arg.split(":")
            JSON[key.strip()] = value.strip()
    except Exception:
        log_traceback()
        return {}
    return JSON

def get_omilayers(projectID:str, DBpath:str) -> list:
    try:
        projectDirectory, projectDB = get_paths_for_project_dir_and_db(projectID)
        omi = Omilayers(str(Path(projectDirectory).joinpath(DBpath)))
        df = omi._dbutils._get_tables_info()
    except Exception:
        log_traceback()
        return []
    if df.shape[0] != 0:
        return df[['name', 'info', 'shape']].to_dict(orient='records')
    return []

def get_sections_IDs_for_chapter(projectID:str, chapterID:int) -> list:
    projectDirectory, projectDB = get_paths_for_project_dir_and_db(projectID)
    try:
        with contextlib.closing(sqlite3.connect(projectDB)) as conn:
            with contextlib.closing(conn.cursor()) as c:
                query = "SELECT sectionID FROM chapters_sections_links WHERE chapterID=(?)"
                c.execute(query, (chapterID,))
                sectionsIDs = c.fetchall()
        if sectionsIDs:
            return [s[0] for s in sectionsIDs]
        return []
    except Exception:
        log_traceback()
        return []

def run_and_log(
    script_cmd: str,
    conda_env: str,
    workdir: str,
    log_file: str,
    process_name: str
):
    if conda_env != "NA":
        full_cmd = f"conda run -n {conda_env} --no-capture-output {script_cmd}"
    else:
        full_cmd = script_cmd

    proc = subprocess.Popen(
        full_cmd,
        shell=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=workdir,
        text=True,
    )

    initial_payload = {
        "status":     "running",
        "pid":        proc.pid,
        "script":     script_cmd,
        "conda":      conda_env,
        "workdir":    workdir,
        "date_start": datetime.now().isoformat(),  # ← renamed
        "processName": process_name,
        "date_end":   "NA",                        # ← placeholder
        "stdout":     "NA",
        "stderr":     "NA",
        "returncode": "NA",
    }
    with open(log_file, "w") as f:
        json.dump(initial_payload, f, indent=2)

    def _collect_and_log():
        stdout, stderr = proc.communicate()
        final_payload = {
            **initial_payload,
            "status":     "finished",
            "date_end":   datetime.now().isoformat(),  # ← filled on completion
            "stdout":     stdout,
            "stderr":     stderr,
            "returncode": proc.returncode,
        }
        with open(log_file, "w") as f:
            json.dump(final_payload, f, indent=2)

    t = threading.Thread(target=_collect_and_log, daemon=True)
    t.start()
    return proc, t

def write_text_file_atomically(file_path, content: str) -> None:
    """
    Writes content to a temporary file next to file_path and then swaps it in,
    so file_path holds either its previous content or the complete new content.
    """
    file_path = Path(file_path)
    tmp_path = file_path.with_name(f".{file_path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with open(tmp_path, 'w', encoding='utf-8') as outf:
            outf.write(content)
            outf.flush()
            os.fsync(outf.fileno())
        os.replace(tmp_path, file_path)
    except Exception:
        with contextlib.suppress(OSError):
            tmp_path.unlink()
        raise

def _ai_result(status_code: int, text: str = "", error: str | None = None, retryable: bool = False,
               truncated: bool = False, retry_after: float | None = None) -> dict:
    return {
        'status_code': status_code,
        'text': text,
        'error': error,
        'retryable': retryable,
        'truncated': truncated,
        'retry_after': retry_after,
    }

def _ai_status_is_retryable(status) -> bool:
    try:
        status = int(status)
    except (TypeError, ValueError):
        return True  # unknown error code (e.g. "overloaded"): assume it is transient
    return status in (408, 409, 425, 429) or status >= 500

def _parse_retry_after(value) -> float | None:
    try:
        return max(0.0, min(float(value), 60.0))
    except (TypeError, ValueError):
        return None

def _extract_ai_error(response) -> str:
    """Best effort extraction of a short error message from a non-200 provider response."""
    message = ""
    try:
        body = response.json()
        error = body.get("error") if isinstance(body, dict) else None
        if isinstance(error, dict):
            message = str(error.get("message") or "")
        elif error:
            message = str(error)
    except Exception:
        message = ""
    if not message:
        try:
            message = (response.text or "").strip()
        except Exception:
            message = ""
    if message:
        return f"AI provider error {response.status_code}: {message[:300]}"
    return f"AI provider error {response.status_code}"

def _stream_ai_completion(headers: dict, payload: dict, cancel_event: threading.Event) -> dict:
    """
    Makes one attempt to get a complete response from the AI provider.
    Status 200 is returned only if the provider signalled that the model finished.
    """
    text_parts = []
    finish_reason = None
    done_seen = False
    response = None
    try:
        response = requests.post(
            AI_API_URL,
            headers=headers,
            json=payload,
            stream=True,
            timeout=(AI_CONNECT_TIMEOUT, AI_READ_TIMEOUT)
        )

        if response.status_code != 200:
            return _ai_result(
                response.status_code,
                error=_extract_ai_error(response),
                retryable=_ai_status_is_retryable(response.status_code),
                retry_after=_parse_retry_after(response.headers.get("Retry-After"))
            )

        # NOTE: lines are read as bytes and decoded here as UTF-8. Letting requests decode them
        # can pick the wrong charset, which garbles text and can break chunks apart.
        for raw_line in response.iter_lines():
            if cancel_event.is_set():
                return _ai_result(499)

            if not raw_line:
                continue

            line = raw_line.decode("utf-8", errors="replace")
            if not line.startswith("data:"):
                continue  # SSE comments / keep-alive lines

            chunk = line[len("data:"):].strip()
            if not chunk:
                continue
            if chunk == "[DONE]":
                done_seen = True
                break

            try:
                event = json.loads(chunk)
            except json.JSONDecodeError:
                return _ai_result(502, error="Received a corrupted chunk from the AI provider", retryable=True)

            if not isinstance(event, dict):
                continue

            error = event.get("error")
            if error:
                if isinstance(error, dict):
                    message = str(error.get("message") or error)
                    code = error.get("code")
                else:
                    message, code = str(error), None
                return _ai_result(
                    502,
                    error=f"AI provider error: {message[:300]}",
                    retryable=_ai_status_is_retryable(code)
                )

            choices = event.get("choices")
            if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
                continue  # e.g. the trailing usage-only chunk
            choice = choices[0]
            delta = choice.get("delta")
            content = delta.get("content") if isinstance(delta, dict) else None
            if isinstance(content, str) and content:
                text_parts.append(content)
            if choice.get("finish_reason"):
                finish_reason = choice["finish_reason"]

    except requests.exceptions.RequestException:
        if cancel_event.is_set():
            return _ai_result(499)
        if finish_reason is None:
            log_traceback()
            return _ai_result(504, error="Connection to the AI provider was lost or timed out", retryable=True)
        # The model had already finished: losing the connection while waiting
        # for the trailing [DONE] marker does not affect the response.
    finally:
        if response is not None:
            response.close()

    text = "".join(text_parts)
    if finish_reason is None and not done_seen:
        return _ai_result(502, error="AI response stream ended before the model finished", retryable=True)
    if finish_reason == "error":
        return _ai_result(502, error="AI provider reported an error while generating the response", retryable=True)
    if finish_reason == "content_filter":
        return _ai_result(400, error="AI response was blocked by the provider's content filter")
    if not text.strip():
        return _ai_result(502, error="Model returned an empty response", retryable=(finish_reason != "length"))
    return _ai_result(200, text=text, truncated=(finish_reason == "length"))

def cancel_current_ai_response():
    with _ai_requests_lock:
        for cancel_event in _active_ai_cancel_events:
            cancel_event.set()

def get_ai_response(ai_model: str, conversation_history: list, system_instructions: str = "") -> dict:
    """
    system_instructions holds the default AI instructions (empty string = no system message).
    Returns a dict with the keys 'status_code', 'text', 'error' and 'truncated'.
    - status_code 200: 'text' holds the response. 'truncated' is True if the model
      stopped because it reached its output limit.
    - status_code 499: the request was cancelled by the user.
    - any other status_code: the request failed and 'error' describes why.
    """

    api_key = get_app_setting('ai_api_key')
    if not api_key:
        return _ai_result(401, error="AI API key is not set")
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}"
    }
    messages = list(conversation_history)
    if system_instructions and system_instructions.strip():
        messages = [{"role": "system", "content": system_instructions}] + messages

    payload = {
        "model": ai_model,
        "messages": messages,
        "stream": True,
    }

    cancel_event = threading.Event()
    with _ai_requests_lock:
        _active_ai_cancel_events.add(cancel_event)
    try:
        result = _ai_result(502, error="Model could not respond")
        for attempt in range(1, AI_MAX_ATTEMPTS + 1):
            result = _stream_ai_completion(headers, payload, cancel_event)
            if result['status_code'] in (200, 499) or not result['retryable']:
                break
            print(f"AI request attempt {attempt}/{AI_MAX_ATTEMPTS} failed: {result['error']}")
            if attempt == AI_MAX_ATTEMPTS:
                break
            delay = result['retry_after'] or min(2 ** attempt, 30)
            # Wait before the next attempt, but stop waiting at once if the user cancels.
            if cancel_event.wait(delay):
                return _ai_result(499)
        return result
    finally:
        with _ai_requests_lock:
            _active_ai_cancel_events.discard(cancel_event)

def _first_number(*values) -> float | None:
    for value in values:
        if value is None or isinstance(value, bool):
            continue
        try:
            return float(value)
        except (TypeError, ValueError):
            continue
    return None

def format_price_per_million(price_per_token: float | None) -> str:
    if price_per_token is None:
        return ""
    return f"{round(price_per_token * AI_PRICE_TOKENS, 4):g}"

def _normalize_library_model(item) -> dict | None:
    """Converts one entry of the model library to {model, provider, input, output, description, context_window}."""
    if not isinstance(item, dict):
        return None
    model_id = str(item.get("id") or item.get("model") or "").strip()
    if not model_id:
        return None
    pricing = item.get("pricing") if isinstance(item.get("pricing"), dict) else {}
    input_price = _first_number(item.get("input_price"), pricing.get("prompt"), pricing.get("input"))
    output_price = _first_number(item.get("output_price"), pricing.get("completion"), pricing.get("output"))
    # Only an explicit provider is used ("owned_by" is usually a placeholder such as "system").
    provider = ""
    for key in ("provider", "provider_name", "vendor"):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            provider = value.strip()
            break
    description = item.get("description")
    description = " ".join(description.split())[:300] if isinstance(description, str) else ""
    context = _first_number(item.get("context_window"), item.get("context_length"))
    return {
        "model": model_id,
        "provider": provider,
        "input": format_price_per_million(input_price),
        "output": format_price_per_million(output_price),
        "description": description,
        "context_window": int(context) if context else None,
    }

def get_requesty_models(force_refresh: bool = False):
    """Returns Success with the normalized models of the Requesty Model Library, or Failure."""
    with _ai_models_cache_lock:
        cached = _ai_models_cache["models"]
        if (cached is not None and not force_refresh
                and time.monotonic() - _ai_models_cache["time"] < AI_MODELS_CACHE_SECONDS):
            return Success(data=cached)

    api_key = get_app_setting('ai_api_key')
    if not api_key:
        return Failure(message="AI API key is not set")
    try:
        response = requests.get(
            AI_MODELS_URL,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=(AI_CONNECT_TIMEOUT, 60)
        )
    except requests.exceptions.RequestException:
        log_traceback()
        return Failure(message="Cannot reach the Requesty model library.")
    if response.status_code != 200:
        return Failure(message=_extract_ai_error(response))
    try:
        body = response.json()
    except ValueError:
        log_traceback()
        return Failure(message="The model library returned an invalid response.")
    items = body.get("data") if isinstance(body, dict) else body
    if not isinstance(items, list):
        return Failure(message="The model library returned an unexpected format.")

    models, seen = [], set()
    for item in items:
        model = _normalize_library_model(item)
        if model is None or model["model"].lower() in seen:
            continue
        seen.add(model["model"].lower())
        models.append(model)
    models.sort(key=lambda m: m["model"].lower())

    with _ai_models_cache_lock:
        _ai_models_cache["models"] = models
        _ai_models_cache["time"] = time.monotonic()
    return Success(data=models)

def is_flat_file(file_full_path:Path) -> bool:
    mime_type, _ = mimetypes.guess_type(str(file_full_path))
    if mime_type:
        return mime_type.startswith("text/") or mime_type in {
            "application/json", "application/xml", "application/javascript", "application/yaml"
        }
    return False
