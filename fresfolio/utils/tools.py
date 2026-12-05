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

_cancel_event = threading.Event()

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

if importlib.util.find_spec("fastembed") is not None:
    from fastembed import TextEmbedding

APPDIR = Path("~/fresfolio").expanduser()
APPDB = APPDIR.joinpath("fresfolio.db")
VECTORDB = APPDIR.joinpath("fresfolio_vector.duckdb")
APPTASKS = APPDIR.joinpath("fresfolio_tasks.json")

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
            "fastembed"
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

def cancel_current_ai_response():
    _cancel_event.set()

def get_ai_response(ai_model: str, conversation_history: list) -> dict:
    _cancel_event.clear()

    api_key = get_app_setting('ai_api_key')
    url = "https://router.requesty.ai/v1/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}"
    }
    modelInstructions = r"""
    Instructions:
    1. Include tables, equations, or code ONLY when directly requested or strictly necessary to answer the prompt.
    2. IF you include a table, format it like this:
    \begin{table}
    [Column Header 1], [Column Header 2]
    [Value 1], [Value 2]
    \end{table}
    - Separate all columns with a comma.
    - Do not use commas inside column values.
    3. IF you include programming code, use standard Markdown code blocks without specifying the language name.
    4. IF you include mathematical equations, wrap them in double dollar signs on separate lines:
    $$
    [EQUATION]
    $$
    5. Do not use Markdown headers deeper than level 3 (###).
    6. Format italic text using double underscores: __text__.
    """

    messages = [{"role": "system", "content": modelInstructions}] + conversation_history

    payload = {
        "model": ai_model,
        "messages": messages,
        "stream": True,
    }

    text_parts = []
    response = None
    try:
        response = requests.post(url, headers=headers, json=payload, stream=True)

        if response.status_code != 200:
            print(response.text)
            return {'status_code': response.status_code, 'text': ""}

        for line in response.iter_lines(decode_unicode=True):
            if _cancel_event.is_set():
                response.close()
                return {'status_code': 499, 'text': ""}

            if not line or not line.startswith("data: "):
                continue

            chunk = line[len("data: "):]
            if chunk.strip() == "[DONE]":
                break

            try:
                event = json.loads(chunk)
                delta = event['choices'][0]['delta'].get('content')
                if delta:
                    text_parts.append(delta)
            except (json.JSONDecodeError, KeyError, IndexError):
                continue

        return {'status_code': 200, 'text': ''.join(text_parts)}

    except requests.exceptions.RequestException as e:
        log_traceback()
        print(f"\nAn error occurred: {e}")
        return {'status_code': 400, 'text': ""}
    finally:
        if response is not None:
            response.close()

def is_flat_file(file_full_path:Path) -> bool:
    mime_type, _ = mimetypes.guess_type(str(file_full_path))
    if mime_type:
        return mime_type.startswith("text/") or mime_type in {
            "application/json", "application/xml", "application/javascript",
        }
    return False

def create_section_embedding(section: str) -> list:
    try:
        # NOTE: fastembed_cache is where fastembed will download the model.
        embedding_model = TextEmbedding(cache_dir=APPDIR.joinpath("fastembed_cache"))
        section_embedding = next(embedding_model.embed(section))
    except Exception:
        log_traceback()
        return []
    return section_embedding.tolist()

def fetch_query_neighbors(query: str, similarity_threshold: float = 0.7) -> dict: 
    query_embedding = create_section_embedding(query)
    try:
        with duckdb.connect(VECTORDB) as con:
            con.execute("LOAD vss")
            query = """
                SELECT
                    project_id,
                    section_id,
                    array_cosine_similarity(embedding, ?::FLOAT[384]) AS similarity
                FROM sections
                WHERE array_cosine_similarity(embedding, ?::FLOAT[384]) >= ?
                ORDER BY similarity DESC
            """
            rows = con.execute(
                query,
                [query_embedding, query_embedding, similarity_threshold]
            ).fetchall()

    except Exception:
        log_traceback()
        return {}
    projects: dict[str, list[int]] = {}
    if rows:
        for row in rows:
            project_id, section_id, similarity = row
            projects.setdefault(project_id, []).append(section_id)
    return projects

def read_tasks():
    if not APPTASKS.exists():
        return {}
    try:
        content = APPTASKS.read_text().strip()
        return json.loads(content) if content else {}
    except json.JSONDecodeError:
        return {}

def write_tasks(tasks):
    # write to a temp file then replace, to avoid leaving a corrupt/partial file
    tmp_path = APPTASKS.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(tasks))
    tmp_path.replace(APPTASKS)
