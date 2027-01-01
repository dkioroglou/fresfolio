from pathlib import Path
import contextlib
import sqlite3
from datetime import datetime
import json
import shutil
from collections import defaultdict
import re
import secrets
import threading
import unicodedata
from urllib.parse import quote
import requests
import pandas as pd
from fresfolio.utils import tools
from fresfolio.utils.tools import Success, Failure
from operator import itemgetter
import traceback

extras_installed = tools.has_extras()
if extras_installed:
    from omilayers import Omilayers
    import duckdb
    from docx import Document
    import pymupdf4llm
    pymupdf4llm.use_layout(False)

APPDIR = Path("~/fresfolio").expanduser()
APPDB = APPDIR.joinpath("fresfolio.db")
REFERENCESDB = APPDIR.joinpath("fresfolio_references.db")
INSTRUCTIONSDIR = tools.INSTRUCTIONSDIR
INSTRUCTIONS_SETTINGS = tools.INSTRUCTIONS_SETTINGS

# Instructions created by "fresfolio init". They reproduce the formatting rules
# that fresfolio's renderer expects from AI responses.
DEFAULT_AI_INSTRUCTIONS_NAME = "fresfolio_formatting"
DEFAULT_AI_INSTRUCTIONS_DESCRIPTION = "Formatting rules for AI responses rendered by fresfolio."
DEFAULT_AI_INSTRUCTIONS_CONTENT = r"""Instructions:
1. Include tables, equations, or code ONLY when directly requested or strictly necessary to answer the prompt.
2. IF you include a table, format it like this:
\begin{table}
[Column Header 1], [Column Header 2]
[Value 1], [Value 2]
\end{table}
- Separate all columns with a comma.
- Do not use commas inside column values.
3. IF you include programming code, use standard Markdown code blocks and write the language name right after the opening three backticks (for example: ```python).
4. IF you include mathematical equations, wrap them in double dollar signs on separate lines:
$$
[EQUATION]
$$
5. Do not use Markdown headers deeper than level 3 (###).
6. Format italic text using double underscores: __text__.
"""

# NOTE: "references" is a reserved SQLite keyword, thus the table name must always be quoted.
# The project column holds the project UUID (TEXT avoids numeric conversion of UUIDs).
REFERENCES_TABLE_SCHEMA = """
CREATE TABLE IF NOT EXISTS "references"(
id INTEGER PRIMARY KEY,
doi TEXT NOT NULL UNIQUE,
refname TEXT NOT NULL UNIQUE,
title TEXT NOT NULL,
authors TEXT,
year INTEGER,
keywords TEXT,
project TEXT,
sections TEXT,
bibtex TEXT NOT NULL
)
"""

if APPDIR.exists():
    from fresfolio.renderers.html_renderer import HtmlRenderer, PDFRenderer

AI_CHAT_TAG = "ai-chat"
AI_CHAT_TAG_PATTERN = '%"ai-chat"%'  # matches the tag as stored inside the JSON list

def _ensure_chat_order_table(cursor) -> None:
    """Creates the table that stores the user defined order of the chat sections."""
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS ai_chat_order(
    sectionID INTEGER PRIMARY KEY,
    position INTEGER
    )
    """)

class AppINIT:

    def __init__(self) -> None:
        print(">>> Initializing fresfolio app...")
        if not self.__check_init_conditions_passed:
            exit(">>> Fresfolio was not initialized successfully.")
        print(">>> fresfolio initialized successfully.")
        self.projectsDir = Path(tools.get_app_setting("projectsDir")).expanduser()

    @property
    def __check_init_conditions_passed(self) -> bool:
        core_conds = [
            self.__app_dir_initialized,
            self.__app_db_initialized,
            self.__projects_dir_initialized,
            self.__references_db_initialized,
            self.__instructions_dir_initialized
        ]
        return all(core_conds)

    @property
    def __app_dir_initialized(self) -> bool:
        if not APPDIR.exists():
            try:
                APPDIR.mkdir(exist_ok=False)
            except Exception:
                print("[ERROR] Cannot initialize Fresfolio app directory.")
                tools.log_traceback()
                return False
            print("[OK] app directory created.")
            return True
        else:
            print("[OK] app directory exists.")
            return True

    @property
    def __app_db_initialized(self) -> bool:
        if not APPDB.exists():
            try:
                with contextlib.closing(sqlite3.connect(APPDB)) as conn:
                    with contextlib.closing(conn.cursor()) as c:
                        query = """
                        CREATE TABLE settings(
                        key TEXT,
                        value TEXT
                        )
                        """
                        c.execute(query)

                        query = """
                        CREATE TABLE projects(
                        id INTEGER PRIMARY KEY,
                        uuid TEXT,
                        name TEXT,
                        path TEXT,
                        description TEXT,
                        started TEXT,
                        finished TEXT
                        )
                        """
                        c.execute(query)
                        conn.commit()

                        query = """
                        INSERT INTO settings 
                        (key,value) 
                        VALUES (?,?)
                        """
                        c.execute(query, ("projectsDir", str(APPDIR.joinpath("projects"))))
                        c.execute(query, ("secret_key", secrets.token_urlsafe(32)))
                        c.execute(query, ("has_set_uuids", 1))

                        conn.commit()
            except Exception:
                print("[ERROR] Cannot initialize app database.")
                tools.log_traceback()
                return False
            print("[OK] app database created.")
            return True
        else:
            print("[OK] app database exists.")
            return True

    @property
    def __projects_dir_initialized(self) -> bool:
        try:
            projectsDir = tools.get_app_setting("projectsDir")
        except Exception:
            print("[ERROR] Cannot get setting for projects directory.")
            tools.log_traceback()
            return False

        if projectsDir is None:
            print("[ERROR] projects directory is None.")
            return False

        projectsDir = Path(projectsDir).expanduser()
        if not projectsDir.exists():
            try:
                projectsDir.mkdir(exist_ok=False)
            except Exception:
                print("[ERROR] Cannot create projects directory.")
                tools.log_traceback()
                return False
            print("[OK] projects directory created.")
            return True
        else:
            print("[OK] projects directory exists.")
            return True

    @property
    def __references_db_initialized(self) -> bool:
        existed = REFERENCESDB.exists()
        try:
            with contextlib.closing(sqlite3.connect(REFERENCESDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    c.execute(REFERENCES_TABLE_SCHEMA)
                    conn.commit()
        except Exception:
            print("[ERROR] Cannot initialize references database.")
            tools.log_traceback()
            return False
        if existed:
            print("[OK] references database exists.")
        else:
            print("[OK] references database created.")
        return True

    @property
    def __instructions_dir_initialized(self) -> bool:
        try:
            existed = INSTRUCTIONSDIR.exists()
            INSTRUCTIONSDIR.mkdir(exist_ok=True)
        except Exception:
            print("[ERROR] Cannot create AI instructions directory.")
            tools.log_traceback()
            return False
        if existed:
            print("[OK] AI instructions directory exists.")
        else:
            print("[OK] AI instructions directory created.")

        if INSTRUCTIONS_SETTINGS.exists():
            print("[OK] AI instructions settings exist.")
            return True
        try:
            defaultPath = INSTRUCTIONSDIR.joinpath(f"{DEFAULT_AI_INSTRUCTIONS_NAME}.md")
            if not defaultPath.exists():
                tools.write_text_file_atomically(defaultPath, DEFAULT_AI_INSTRUCTIONS_CONTENT)
            entries = [{
                "name": DEFAULT_AI_INSTRUCTIONS_NAME,
                "description": DEFAULT_AI_INSTRUCTIONS_DESCRIPTION,
                "default": "yes"
            }]
            tools.write_text_file_atomically(INSTRUCTIONS_SETTINGS, json.dumps(entries, indent=4) + "\n")
        except Exception:
            print("[ERROR] Cannot create AI instructions settings.")
            tools.log_traceback()
            return False
        print("[OK] AI instructions settings created.")
        return True


class InstructionsUtils:
    """
    Manages the AI instructions. Every entry is listed in INSTRUCTIONS_SETTINGS
    (name, description, default) and its content is stored in INSTRUCTIONSDIR/[name].md.
    """

    NAME_REGEX = re.compile(r'[A-Za-z0-9][A-Za-z0-9_\-]{0,63}')
    MAX_DESCRIPTION_LENGTH = 300
    STORAGE_MISSING_MESSAGE = "AI instructions directory not found. Run: fresfolio init"
    INVALID_NAME_MESSAGE = "Instructions name must start with a letter or digit and contain only letters, digits, '_' or '-' (max 64 characters)."
    # Read-modify-write cycles of the settings file must not interleave between requests.
    _lock = threading.Lock()

    @classmethod
    def is_valid_name(cls, name) -> bool:
        return isinstance(name, str) and cls.NAME_REGEX.fullmatch(name) is not None

    @staticmethod
    def instruction_path(name:str) -> Path:
        return INSTRUCTIONSDIR.joinpath(f"{name}.md")

    @staticmethod
    def _find(entries:list, name:str) -> int | None:
        """Names are compared case-insensitively since file systems may be case-insensitive."""
        key = name.lower()
        for idx, entry in enumerate(entries):
            if entry["name"].lower() == key:
                return idx
        return None

    @staticmethod
    def _read_content(path:Path) -> str | None:
        """Returns the file content or None if the file does not exist."""
        if not path.is_file():
            return None
        return path.read_text(encoding="utf-8")

    @staticmethod
    def _save_settings(entries:list) -> None:
        tools.write_text_file_atomically(INSTRUCTIONS_SETTINGS, json.dumps(entries, indent=4) + "\n")

    def _load_settings(self) -> Success[list] | Failure:
        if not INSTRUCTIONSDIR.is_dir() or not INSTRUCTIONS_SETTINGS.is_file():
            return Failure(message=self.STORAGE_MISSING_MESSAGE)
        try:
            text = INSTRUCTIONS_SETTINGS.read_text(encoding="utf-8")
            entries = json.loads(text) if text.strip() else []
        except Exception:
            tools.log_traceback()
            return Failure(message=f"Cannot read {INSTRUCTIONS_SETTINGS.name}.")
        if not isinstance(entries, list):
            return Failure(message=f"{INSTRUCTIONS_SETTINGS.name} must contain a list.")
        cleaned = []
        for entry in entries:
            if not isinstance(entry, dict) or not self.is_valid_name(entry.get("name")):
                return Failure(message=f"{INSTRUCTIONS_SETTINGS.name} contains an entry with a missing or invalid name.")
            if self._find(cleaned, entry["name"]) is not None:
                return Failure(message=f"Instructions name '{entry['name']}' appears more than once in {INSTRUCTIONS_SETTINGS.name}.")
            cleaned.append({
                "name": entry["name"],
                "description": str(entry.get("description") or ""),
                "default": "yes" if str(entry.get("default", "no")).strip().lower() == "yes" else "no"
            })
        return Success(data=cleaned)

    def _validate_fields(self, name, description, content) -> Success[str] | Failure:
        """Returns the normalized description."""
        if not self.is_valid_name(name):
            return Failure(message=self.INVALID_NAME_MESSAGE)
        if not isinstance(description, str) or not description.strip():
            return Failure(message="A short description is required.")
        description = " ".join(description.split())
        if len(description) > self.MAX_DESCRIPTION_LENGTH:
            return Failure(message=f"Description must not exceed {self.MAX_DESCRIPTION_LENGTH} characters.")
        if not isinstance(content, str) or not content.strip():
            return Failure(message="Instructions content is empty.")
        return Success(data=description)

    def get_instructions(self) -> Success[list] | Failure:
        loaded = self._load_settings()
        if not loaded.ok:
            return loaded
        return Success(data=[
            {**entry, "file_exists": self.instruction_path(entry["name"]).is_file()}
            for entry in loaded.data
        ])

    def get_instruction(self, name) -> Success[dict] | Failure:
        """Returns the entry along with 'content' (None if the file is missing) and 'file_exists'."""
        if not self.is_valid_name(name):
            return Failure(message=f"'{name}' is not a valid instructions name.")
        loaded = self._load_settings()
        if not loaded.ok:
            return loaded
        idx = self._find(loaded.data, name)
        if idx is None:
            return Failure(message=f"Instructions '{name}' not found.")
        entry = dict(loaded.data[idx])
        path = self.instruction_path(entry["name"])
        try:
            content = self._read_content(path)
        except Exception:
            tools.log_traceback()
            return Failure(message=f"Cannot read file '{path.name}'.")
        entry.update({"content": content, "file_exists": content is not None})
        return Success(data=entry)

    def get_default_instructions(self) -> Success[str] | Failure:
        """Joins the content of all default instructions, following their order in the settings file."""
        loaded = self._load_settings()
        if not loaded.ok:
            return loaded
        parts = []
        for entry in loaded.data:
            if entry["default"] != "yes":
                continue
            path = self.instruction_path(entry["name"])
            try:
                content = self._read_content(path)
            except Exception:
                tools.log_traceback()
                return Failure(message=f"Cannot read file '{path.name}' of default instructions '{entry['name']}'.")
            if content is None:
                return Failure(message=f"File '{path.name}' of default instructions '{entry['name']}' is missing. Edit or disable it in chat settings.")
            if content.strip():
                parts.append(content.strip())
        return Success(data="\n\n".join(parts))

    def instruction_is_created(self, name, description, content, is_default:bool=False) -> Success[None] | Failure:
        validated = self._validate_fields(name, description, content)
        if not validated.ok:
            return validated
        description = validated.data
        with self._lock:
            loaded = self._load_settings()
            if not loaded.ok:
                return loaded
            entries = loaded.data
            if self._find(entries, name) is not None:
                return Failure(message=f"Instructions '{name}' already exist.")
            path = self.instruction_path(name)
            if path.exists():
                return Failure(message=f"File '{path.name}' already exists in {INSTRUCTIONSDIR}. Choose another name.")
            try:
                tools.write_text_file_atomically(path, content)
            except Exception:
                tools.log_traceback()
                return Failure(message="Cannot save instructions content.")
            entries.append({"name": name, "description": description, "default": "yes" if is_default else "no"})
            try:
                self._save_settings(entries)
            except Exception:
                tools.log_traceback()
                with contextlib.suppress(OSError):
                    path.unlink()
                return Failure(message="Cannot save instructions settings.")
        return Success(data=None)

    def instruction_is_updated(self, old_name, name, description, content) -> Success[None] | Failure:
        """Updates content and description and renames the entry (and its file) if name changed."""
        if not self.is_valid_name(old_name):
            return Failure(message=f"Instructions '{old_name}' not found.")
        validated = self._validate_fields(name, description, content)
        if not validated.ok:
            return validated
        description = validated.data
        with self._lock:
            loaded = self._load_settings()
            if not loaded.ok:
                return loaded
            entries = loaded.data
            idx = self._find(entries, old_name)
            if idx is None:
                return Failure(message=f"Instructions '{old_name}' not found.")
            other = self._find(entries, name)
            if other is not None and other != idx:
                return Failure(message=f"Instructions '{name}' already exist.")

            oldPath = self.instruction_path(entries[idx]["name"])
            newPath = self.instruction_path(name)
            renamed = entries[idx]["name"] != name
            # On case-insensitive file systems a case-only rename points to the same file.
            samePath = oldPath.exists() and newPath.exists() and oldPath.samefile(newPath)
            if renamed and newPath.exists() and not samePath:
                return Failure(message=f"File '{newPath.name}' already exists in {INSTRUCTIONSDIR}. Choose another name.")

            try:
                tools.write_text_file_atomically(newPath, content)
            except Exception:
                tools.log_traceback()
                return Failure(message="Cannot save instructions content.")

            entries[idx] = {"name": name, "description": description, "default": entries[idx]["default"]}
            try:
                self._save_settings(entries)
            except Exception:
                tools.log_traceback()
                if renamed and not samePath:
                    with contextlib.suppress(OSError):
                        newPath.unlink()
                return Failure(message="Cannot save instructions settings.")

            if renamed and not samePath:
                try:
                    oldPath.unlink(missing_ok=True)
                except Exception:
                    tools.log_traceback()
        return Success(data=None)

    def instruction_default_is_set(self, name, is_default:bool) -> Success[None] | Failure:
        if not self.is_valid_name(name):
            return Failure(message=self.INVALID_NAME_MESSAGE)
        with self._lock:
            loaded = self._load_settings()
            if not loaded.ok:
                return loaded
            entries = loaded.data
            idx = self._find(entries, name)
            if idx is None:
                return Failure(message=f"Instructions '{name}' not found.")
            if is_default:
                path = self.instruction_path(entries[idx]["name"])
                try:
                    content = self._read_content(path)
                except Exception:
                    tools.log_traceback()
                    return Failure(message=f"Cannot read file '{path.name}'.")
                if content is None:
                    return Failure(message=f"File '{path.name}' is missing. Edit the instructions to recreate it first.")
                if not content.strip():
                    return Failure(message=f"Instructions '{name}' are empty.")
            entries[idx]["default"] = "yes" if is_default else "no"
            try:
                self._save_settings(entries)
            except Exception:
                tools.log_traceback()
                return Failure(message="Cannot save instructions settings.")
        return Success(data=None)

    def instruction_is_deleted(self, name) -> Success[None] | Failure:
        if not self.is_valid_name(name):
            return Failure(message=self.INVALID_NAME_MESSAGE)
        with self._lock:
            loaded = self._load_settings()
            if not loaded.ok:
                return loaded
            entries = loaded.data
            idx = self._find(entries, name)
            if idx is None:
                return Failure(message=f"Instructions '{name}' not found.")
            removed = entries.pop(idx)
            try:
                self._save_settings(entries)
            except Exception:
                tools.log_traceback()
                return Failure(message="Cannot delete instructions.")
            path = self.instruction_path(removed["name"])
            try:
                path.unlink(missing_ok=True)
            except Exception:
                tools.log_traceback()
                return Success(data=None, message=f"Instructions removed from the list, but file '{path.name}' could not be deleted.")
        return Success(data=None)


class ProjectsUtils:

    def __init__(self):
        self.projectsDir = tools.get_app_setting("projectsDir")

    def get_projects(self) -> Success[list] | Failure:
        try:
            with contextlib.closing(sqlite3.connect(APPDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = "SELECT uuid,name,description,started FROM projects"
                    c.execute(query)
                    rows = c.fetchall()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot load projects.")
        return Success(data=[{"id":row[0], "name": row[1], "description":row[2], "started":row[3]} for row in rows])

    def project_exists(self, projectName:str) -> Success[bool] | Failure:
        try:
            with contextlib.closing(sqlite3.connect(APPDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = "SELECT 1 FROM projects WHERE name=(?) LIMIT 1"
                    c.execute(query, (projectName,))
                    row = c.fetchone()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot check if project exists.")
        return Success(data=row is not None)

    def project_is_created(self, projectName:str, projectDescription:str) -> Success[None] | Failure:
        today = datetime.today().strftime('%Y-%m-%d')
        projectDirectory = Path(self.projectsDir).joinpath(projectName)
        try:
            projectDirectory.mkdir(exist_ok=False)
            projectDirectory.joinpath("sections").mkdir(exist_ok=False)
        except Exception:
            tools.log_traceback()
            return Failure(message="Error creating project.")

        projectDB = str(projectDirectory.joinpath("project.db"))
        try:
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = """
                    CREATE TABLE notebooks(
                    id INTEGER PRIMARY KEY,
                    notebook TEXT,
                    date TEXT
                    )
                    """
                    c.execute(query)

                    query = """
                    CREATE TABLE chapters(
                    id INTEGER PRIMARY KEY,
                    chapter TEXT,
                    notebookID INTEGER,
                    date TEXT
                    )
                    """
                    c.execute(query)

                    query = """
                    CREATE TABLE sections(
                    id INTEGER PRIMARY KEY,
                    section TEXT,
                    tags TEXT,
                    content TEXT,
                    date TEXT
                    )
                    """
                    c.execute(query)

                    query = """
                    CREATE TABLE chapters_sections_links(
                    id INTEGER PRIMARY KEY,
                    chapterID INTEGER,
                    sectionID INTEGER
                    )
                    """
                    c.execute(query)
                    conn.commit()
        except Exception:
            tools.log_traceback()
            if projectDirectory.exists():
                shutil.rmtree(projectDirectory)
            return Failure(message="Error creating project.")

        try:
            with contextlib.closing(sqlite3.connect(APPDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = """
                    INSERT INTO projects (uuid,name,path,description,started) 
                    VALUES (?,?,?,?,?)
                    """
                    c.execute(query, (tools.generate_uuid(), projectName, str(projectDirectory), projectDescription, today))
                    conn.commit()
        except Exception:
            tools.log_traceback()
            if projectDirectory.exists():
                shutil.rmtree(projectDirectory)
            return Failure(message="Error creating project.")
        return Success(data=None)

    def project_is_imported(self, projectName:str, projectPath:str, projectID:str | None = None) -> Success[None] | Failure:
        today = datetime.today().strftime('%Y-%m-%d')
        projectDescription = "Imported project. No available description."
        try:
            with contextlib.closing(sqlite3.connect(APPDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = """
                    INSERT INTO projects (uuid,name,path,description,started) 
                    VALUES (?,?,?,?,?)
                    """
                    c.execute(query, (projectID or tools.generate_uuid(), projectName, projectPath, projectDescription, today))
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot import project.")
        return Success(data=None)

    def project_path_is_set(self, projectName:str, projectPath:str) -> Success[None] | Failure:
        try:
            with contextlib.closing(sqlite3.connect(APPDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = "UPDATE projects SET path=(?) WHERE name=(?)"
                    c.execute(query, (str(projectPath), projectName))
                    conn.commit()
        except Exception: 
            tools.log_traceback()
            return Failure(message="Cannot set project path.")
        return Success(data=None)

    def get_notebooks_for_project(self, projectID:str) -> Success[list] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = "SELECT id, notebook, date from notebooks"
                    c.execute(query)
                    notebooks = c.fetchall()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot load notebooks.")
        return Success(data=notebooks)

    @staticmethod
    def get_chapters_for_notebook_of_project(projectID:str, notebookID:int) -> Success[list] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = "SELECT id,chapter,date FROM chapters WHERE notebookID=(?)"
                    c.execute(query, (notebookID,))
                    chapters = c.fetchall()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot load chapters.")
        return Success(data=chapters)

    @staticmethod
    def get_chapters_ids_for_notebook(projectID:str, notebookID:int) -> Success[list] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = "SELECT id FROM chapters WHERE notebookID=(?)"
                    c.execute(query, (notebookID,))
                    chapters = c.fetchall()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot load chapters.")
        return Success(data=[chapter[0] for chapter in chapters])

    def get_notebooks_and_chapters_for_project(self, projectID:str) -> Success[list] | Failure:
        notebooksResult = self.get_notebooks_for_project(projectID)
        if not notebooksResult.ok:
            return notebooksResult
        notebooks = notebooksResult.data
        sidebarDataList = []
        if notebooks:
            # sort notebooks by name
            notebooks = sorted(notebooks, key=lambda field: field[1])
            for notebook in notebooks:
                notebookID, notebookName, notebookDate = notebook
                JSON = {"notebookID":notebookID, "notebookName":notebookName, "notebookDate":notebookDate, "chapters":[]}
                chaptersResult = self.get_chapters_for_notebook_of_project(projectID, notebookID)
                if not chaptersResult.ok:
                    return chaptersResult
                chapters = chaptersResult.data
                if chapters:
                    # sort chapters by name
                    chapters = sorted(chapters, key=lambda field: field[1])
                    for chapter in chapters:
                        chapterID, chapterName, chapterDate = chapter 
                        JSON['chapters'].append({
                            "chapterID": chapterID,
                            "chapterName": chapterName,
                            "chapterDate": chapterDate
                            })
                sidebarDataList.append(JSON)
        return Success(data=sidebarDataList)

    def notebook_exists(self, projectID:str, notebookName:str) -> Success[bool] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = 'SELECT EXISTS(SELECT 1 FROM notebooks WHERE notebook=(?))'
                    c.execute(query, (notebookName, ))
                    result = c.fetchone()[0]
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot check if notebook exists.")
        return Success(data=result == 1)

    def notebook_is_created(self, projectID:str, notebookName:str) -> Success[None] | Failure:
        today = datetime.today().strftime('%Y-%m-%d')
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        try:
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = """
                    INSERT INTO notebooks (notebook,date) 
                    VALUES (?,?)
                    """
                    c.execute(query, (notebookName, today))
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot create notebook")
        return Success(data=None)

    def notebook_name_is_set(self, projectID:str, notebookID:int, newNotebookName:str) -> Success[None] | Failure:
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        try:
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = """
                    UPDATE notebooks 
                    SET notebook=(?) 
                    WHERE id=(?)
                    """
                    c.execute(query, (newNotebookName,notebookID))
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot change notebook name")
        return Success(data=None)

    def project_description_is_set(self, projectID:str, newProjectDescription:str) -> Success[None] | Failure:
        try:
            with contextlib.closing(sqlite3.connect(APPDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = """
                    UPDATE projects 
                    SET description=(?) 
                    WHERE uuid=(?)
                    """
                    c.execute(query, (newProjectDescription, projectID))
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot change project description.")
        return Success(data=None)

    def project_name_is_set(self, projectID:str, newProjectName:str) -> Success[None] | Failure:
        try:
            oldProjectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            if not Path(oldProjectDirectory).exists():
                return Failure(message="Cannot change project name.")
            newProjectName = newProjectName
            newProjectDirectory = Path(oldProjectDirectory).parent.joinpath(newProjectName)
            Path(oldProjectDirectory).rename(newProjectDirectory)

            if not newProjectDirectory.exists():
                return Failure(message="Cannot change project name.")
        
            with contextlib.closing(sqlite3.connect(APPDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = """
                    UPDATE projects 
                    SET name=(?), path=(?)
                    WHERE uuid=(?)
                    """
                    c.execute(query, (newProjectName, str(newProjectDirectory), projectID))
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot change project name.")
        return Success(data=None)

    def new_section_directory_created(self, projectID:str, sectionID:str) -> Success[None] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            Path(projectDirectory).joinpath(f"sections/{sectionID}").mkdir(exist_ok=False)
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot create section directory")
        return Success(data=None)

    def section_in_db_exists(self, projectID:str, sectionID:int) -> Success[bool] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = 'SELECT EXISTS(SELECT 1 FROM sections WHERE id=(?))'
                    c.execute(query, (sectionID,))
                    result = c.fetchone()[0]
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot check if section exists.")
        return Success(data=result == 1)

    def section_directory_exists(self, projectID:str, sectionID:int) -> Success[bool] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            sectionDirPath = Path(projectDirectory).joinpath(f"sections/{sectionID}")
            return Success(data=sectionDirPath.exists())
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot check if section directory exists.")

    def section_directory_is_deleted(self, projectID:str, sectionID:int) -> Success[None] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            sectionDirPath = Path(projectDirectory).joinpath(f"sections/{sectionID}")
            shutil.rmtree(str(sectionDirPath))
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot delete section directory.")
        return Success(data=None)

    def section_in_db_is_deleted(self, projectID:str, sectionID:int) -> Success[None] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = "DELETE FROM sections WHERE id=(?)"
                    c.execute(query, (sectionID,))

                    query = "DELETE FROM chapters_sections_links WHERE sectionID=(?)"
                    c.execute(query, (sectionID,))
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot delete section.")
        return Success(data=None)

    def chapter_exists(self, projectID:str, notebookID:int, chapterName:str) -> Success[bool] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = 'SELECT EXISTS(SELECT 1 FROM chapters WHERE notebookID=(?) AND chapter=(?))'
                    c.execute(query, (notebookID, chapterName))
                    result = c.fetchone()[0]
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot check if chapter exists.")
        return Success(data=result == 1)

    def chapter_is_created(self, projectID:str, notebookID:int, chapterName:str) -> Success[None] | Failure:
        today = datetime.today().strftime('%Y-%m-%d')
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        try:
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = """
                    INSERT INTO chapters (chapter,notebookID,date) 
                    VALUES (?,?,?)
                    """
                    c.execute(query, (chapterName, notebookID, today))
                    # A reused chapter ID must not inherit the section links of a deleted chapter.
                    c.execute("DELETE FROM chapters_sections_links WHERE chapterID=(?)", (c.lastrowid,))
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot create chapter")
        return Success(data=None)

    def chapter_name_is_set(self, projectID:str, chapterID:int, newChapterName:str) -> Success[None] | Failure:
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        try:
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = """
                    UPDATE chapters
                    SET chapter=(?) 
                    WHERE id=(?)
                    """
                    c.execute(query, (newChapterName, chapterID))
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot change chapter name")
        return Success(data=None)

    def get_sections_for_project(self, project_id:str) -> Success[list[dict]] | Failure:
        project_dir, project_db = tools.get_paths_for_project_dir_and_db(project_id)
        try:
            with contextlib.closing(sqlite3.connect(project_db)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = "SELECT id, section, content, tags FROM sections"
                    c.execute(query)
                    sections = c.fetchall()
            return Success(data=[{"project_id":project_id, "section_id":s[0], 'title':s[1], 'content':s[2], 'tags':s[3]} for s in sections])
        except Exception:
            tools.log_traceback()
            return Failure(message="Failed to get project sections")

    def get_sections_IDs_for_chapter(self, projectID:str, chapterID:int) -> Success[list] | Failure:
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        try:
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = "SELECT sectionID FROM chapters_sections_links WHERE chapterID=(?)"
                    c.execute(query, (chapterID,))
                    sectionsIDs = c.fetchall()
            return Success(data=[s[0] for s in sectionsIDs])
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot load sections of chapter.")

    def get_chapter_sections(self, projectID:str, chapterID:int) -> Success[list] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            sectionsIDsResult = self.get_sections_IDs_for_chapter(projectID, chapterID)
            if not sectionsIDsResult.ok:
                return sectionsIDsResult
            sectionsIDs = sectionsIDsResult.data
            sectionsResults = [] 
            if sectionsIDs:
                cols = ['id', 'section', 'tags', 'content', 'date']
                with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                    with contextlib.closing(conn.cursor()) as c:
                        query = """
                        SELECT {0} FROM sections 
                        WHERE id IN ({1})
                        """.format(','.join(cols), ', '.join('?' for _ in sectionsIDs))
                        c.execute(query, sectionsIDs)
                        sectionsResults = c.fetchall()
            sections = []
            if sectionsResults:
                colsMapper = {
                            "id":"ID",
                            "section":"title",
                            "tags":"tags",
                            "content":"content",
                            "date":"sectionDate"
                                }
                sectionsJSON = {} # A way to retain the order of sections in sectionsIDs.
                for result in sectionsResults:
                    kwargs = {colsMapper[col]:value for col,value in zip(cols,result)}
                    if not kwargs['content'].strip("\n"):
                        kwargs['content'] = "Section content is emtpy."
                    kwargs['projectID'] = projectID
                    kwargs['projectName'] = tools.get_project_name_based_on_id(projectID)
                    kwargs['section_dir_exists'] = int(Path(projectDirectory).joinpath(f"sections/{kwargs['ID']}").exists())
                    section = SectionUtils(**kwargs)
                    sectionsJSON[kwargs['ID']] = section.render_content_to_html()
                sections = [sectionsJSON[ID] for ID in sectionsIDs]
            return Success(data=sections)
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot load chapter sections.")

    def get_sections_based_on_tag(self, projectID:str, tag:str, descending=False) -> Success[list] | Failure:
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        sections = [] 
        try:
            cols = ['id', 'section', 'tags', 'content', 'date']
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    if descending:
                        query = """
                        SELECT {0} FROM sections 
                        WHERE tags LIKE "%{1}%" 
                        ORDER BY id DESC
                        """.format(','.join(cols), tag)
                    else:
                        query = """
                        SELECT {0} FROM sections 
                        WHERE tags LIKE "%{1}%" 
                        ORDER BY id
                        """.format(','.join(cols), tag)
                    c.execute(query)
                    sections = c.fetchall()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot load sections for tag.")
        return Success(data=sections)

    def get_chat_sections_content(self, projectID:str) -> Success[list] | Failure:
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        sections = [] 
        try:
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = """
                    SELECT content FROM sections 
                    WHERE tags LIKE "%ai-chat%" 
                    ORDER BY id
                    """
                    c.execute(query)
                    sections = c.fetchall()
        except Exception:
            tools.log_traceback()
            return Failure(message="Failed to get chat sections")
        return Success(data=[s[0] for s in sections])


    def get_section_content_rendered(self, projectID:str, sectionID:int, render_type:str='html') -> Success[dict] | Failure:
        """Render section content to HTML (default) or to Typst markup (render_type='pdf')."""
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            cols = ['id', 'section', 'tags', 'content', 'date']
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = f"""
                    SELECT {','.join(cols)} FROM sections
                    WHERE id=(?)
                    """
                    c.execute(query, (sectionID,))
                    result = c.fetchone()
            if not result:
                return Failure(message="Section not found.")
            colsMapper = {
                        "id":"ID",
                        "section":"title",
                        "tags":"tags",
                        "content":"content",
                        "date":"sectionDate"
                            }
            kwargs = {colsMapper[col]:value for col,value in zip(cols,result)}
            if not kwargs['content'].strip("\n"):
                kwargs['content'] = "Section content is emtpy."
            kwargs['projectID'] = projectID
            kwargs['projectName'] = tools.get_project_name_based_on_id(projectID)
            kwargs['section_dir_exists'] = int(Path(projectDirectory).joinpath(f"sections/{kwargs['ID']}").exists())
            section = SectionUtils(**kwargs)
            if render_type == "html":
                return Success(data=section.render_content_to_html())
            if render_type == "pdf":
                return Success(data=section.render_content_to_pdf())
            return Failure(message=f"Unknown render type '{render_type}'.")
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot render section.")

    def get_section_raw_content(self, projectID:str, sectionID:int) -> Success[str] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = """
                    SELECT content FROM sections
                    WHERE id=(?)
                    """
                    c.execute(query, (sectionID,))
                    result = c.fetchone()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot load section content.")
        return Success(data=result[0] if result else "")

    def get_section_title(self, projectID:str, sectionID:int) -> Success[str] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = """
                    SELECT section FROM sections
                    WHERE id=(?)
                    """
                    c.execute(query, (sectionID,))
                    result = c.fetchone()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot load section title.")
        return Success(data=result[0] if result else "")

    def create_section_in_db(self, projectID:str, chapterID:int) -> Success[int] | Failure:
        today = datetime.today().strftime('%Y-%m-%d')
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = """
                    INSERT INTO sections
                    (section, tags, content, date)
                    VALUES (?,?,?,?)
                    """
                    c.execute(query, ('New section', json.dumps([]), '', today))
                    sectionID = c.lastrowid
                    conn.commit()

                    query = """
                    INSERT INTO chapters_sections_links
                    (chapterID,sectionID)
                    VALUES (?,?)
                    """
                    c.execute(query, (chapterID, sectionID))
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot create section")
        return Success(data=sectionID)

    def insert_section_in_db(self, projectID:str, title:str, content:str, tags:list) -> Success[int] | Failure:
        today = datetime.today().strftime('%Y-%m-%d')
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        sectionID = None
        try:
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = """
                    INSERT INTO sections 
                    (section, tags, content, date)
                    VALUES (?,?,?,?)
                    """
                    c.execute(query, (title, json.dumps(tags), content, today))
                    sectionID = c.lastrowid
                    # A reused section ID must not inherit the chat position of a deleted section.
                    _ensure_chat_order_table(c)
                    c.execute("DELETE FROM ai_chat_order WHERE sectionID=(?)", (sectionID,))
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Failed to store model response")
        return Success(data=sectionID)

    def section_title_is_set(self, projectID:str, sectionID:int, newSectionTitle:str) -> Success[None] | Failure:
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        try:
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = "UPDATE sections SET section=(?) WHERE id=(?)"
                    c.execute(query, (newSectionTitle, sectionID))
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot change section title")
        return Success(data=None)

    def section_content_is_set(self, projectID:str, sectionID:int, newSectionContent:str) -> Success[None] | Failure:
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        try:
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = "UPDATE sections SET content=(?) WHERE id=(?)"
                    c.execute(query, (newSectionContent, sectionID))
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Error setting section content")
        return Success(data=None)

    def section_tags_is_set(self, projectID:str, sectionID:int, sectionTags:list) -> Success[None] | Failure:
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        try:
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = "UPDATE sections SET tags=(?) WHERE id=(?)"
                    c.execute(query, (json.dumps(sectionTags), sectionID))
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot change section tags.")
        return Success(data=None)

    def get_section_tags(self, projectID:str, sectionID:int) -> Success[list] | Failure:
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        try:
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = "SELECT tags FROM sections WHERE id=(?)"
                    c.execute(query, (sectionID, ))
                    result = c.fetchone()
            tags = []
            if result:
                tags = json.loads(result[0])
            return Success(data=tags)
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot load section tags.")

    def check_which_section_IDs_exist_in_db(self, projectID:str, sectionsIDs:list) -> Success[list] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            placeholders = ','.join('?' for _ in sectionsIDs)
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = f"SELECT id FROM sections WHERE id IN ({placeholders})"
                    c.execute(query, sectionsIDs)
                    results = c.fetchall()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot check which sections exist.")
        return Success(data=[res[0] for res in results])

    def section_directory_is_created(self, projectID:str, sectionID:int) -> Success[None] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            sectionDirectoryPath = Path(projectDirectory).joinpath(f"sections/{sectionID}")
            if sectionDirectoryPath.exists():
                return Failure(message="Section directory exists")
            sectionDirectoryPath.mkdir(exist_ok=False)
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot create section directory")
        return Success(data=None)

    def get_sections_IDs_based_on_search_bar_query(self, projectID:str, queryTerms:str) -> Success[dict] | Failure:
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        projects = {}
        query = "SELECT id FROM sections WHERE"
        if queryTerms.startswith("id:"):
            try:
                IDs = queryTerms.split(":")[-1]
                if "," in IDs:
                    IDs = [int(x.strip(" ")) for x in IDs.split(",") if x]
                else:
                    IDs = [int(IDs.strip(" "))]
            except Exception:
                tools.log_traceback()
                IDs = []
            projects[projectID] = IDs
        else:
            if "," in queryTerms:
                connector = "OR"
                queryTerms = queryTerms.replace(",", "")
            else:
                connector = "AND"

            if queryTerms.strip(" ")[1] != ":":
                queryTerms = "a:" + queryTerms

            pattern = r'([a-z]):\s*(.*?)(?=(?: [a-z]:|$))'
            queryTags = defaultdict(list)
            for key, value_str in re.findall(pattern, queryTerms):
                # Extract words or quoted phrases
                words = re.findall(r'"[^"]+"|\S+', value_str)
                # Clean quotes and trailing punctuation like commas
                cleaned_words = [w.strip('"').strip(',') for w in words]
                queryTags[key].extend(cleaned_words)

            allTerms  = list()
            sectionTerms =  list()
            tagsTerms = list()
            contentTerms = list()
            _projects = list()

            if queryTags['p']:
                if "all" in queryTags['p']:
                    allProjects = tools.get_projects_names_and_paths()
                    for item in allProjects:
                        projectName, projectPath = item
                        _projectID = tools.get_project_ID_based_on_name(projectName)
                        _projectDirectory, _projectDB = tools.get_paths_for_project_dir_and_db(_projectID)
                        _projects.append((_projectID, _projectDB))
                else:
                    try:
                        for projectName in queryTags['p']:
                            _projectID = tools.get_project_ID_based_on_name(projectName)
                            if _projectID is None:
                                return Failure(message=f"Project '{projectName}' does not exist.")
                            _projectDirectory, _projectDB = tools.get_paths_for_project_dir_and_db(_projectID)
                            _projects.append((_projectID, _projectDB))
                    except Exception:
                        tools.log_traceback()
                        return Failure(message="Cannot resolve projects in search query.")
            else:
                _projects.append((projectID, projectDB))

            if queryTags['a']:
                for term in queryTags['a']:
                    allTerms.append('(tags LIKE "%{0}%" OR section LIKE "%{0}%" OR content LIKE "%{0}%")'.format(term))

            if queryTags['s']:
                for term in queryTags['s']:
                    sectionTerms.append('section LIKE "%{0}%"'.format(term))

            if queryTags['t']:
                for term in queryTags['t']:
                    tagsTerms.append('tags LIKE "%{0}%"'.format(term))

            if queryTags['c']:
                for term in queryTags['c']:
                    contentTerms.append('content LIKE "%{0}%"'.format(term))

            if allTerms:
                if query.endswith("WHERE"):
                    query += " "
                else:
                    query += f" {connector} "
                query += f" {connector} ".join(allTerms)
            if sectionTerms:
                if query.endswith("WHERE"):
                    query += " "
                else:
                    query += f" {connector} "
                query += f" {connector} ".join(sectionTerms)
            if tagsTerms:
                if query.endswith("WHERE"):
                    query += " "
                else:
                    query += f" {connector} "
                query += f" {connector} ".join(tagsTerms)
            if contentTerms:
                if query.endswith("WHERE"):
                    query += " "
                else:
                    query += f" {connector} "
                query += f" {connector} ".join(contentTerms)

            try:
                for item in _projects:
                    _projectID, _projectDB = item
                    with contextlib.closing(sqlite3.connect(_projectDB)) as conn:
                        with contextlib.closing(conn.cursor()) as c:
                            c.execute(query)
                            IDs = c.fetchall()
                    if IDs:
                        IDs = [res[0] for res in IDs]
                    projects[_projectID] = IDs
            except Exception:
                tools.log_traceback()
                return Failure(message="Cannot run search query.")
        return Success(data=projects)

    def get_section_ids_for_notebook(self, projectID:str, notebookID:int) -> Success[list] | Failure:
        chaptersResult = ProjectsUtils.get_chapters_for_notebook_of_project(projectID, notebookID)
        if not chaptersResult.ok:
            return chaptersResult
        sectionsIDs = []
        for chapter in chaptersResult.data:
            sectionsIDsResult = self.get_sections_IDs_for_chapter(projectID, chapter[0])
            if not sectionsIDsResult.ok:
                return sectionsIDsResult
            sectionsIDs.extend(sectionsIDsResult.data)
        return Success(data=list(set(sectionsIDs)))

    @staticmethod
    def _delete_sections_directories(projectDirectory:str, sectionsIDs:list) -> None:
        """Deletes the directories of the given sections. Sections without a directory are skipped."""
        for sectionID in sectionsIDs:
            sectionDirPath = Path(projectDirectory).joinpath(f"sections/{sectionID}")
            if sectionDirPath.exists():
                shutil.rmtree(sectionDirPath)

    def notebook_is_deleted(self, projectID:str, notebookID:int, keep_sections:bool) -> Success[None] | Failure:
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        try:
            sectionsIDs = []
            if not keep_sections:
                sectionsIDsResult = self.get_section_ids_for_notebook(projectID, notebookID)
                if not sectionsIDsResult.ok:
                    return Failure(message="Cannot delete notebook.")
                sectionsIDs = sectionsIDsResult.data

            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    if sectionsIDs:
                        placeholders = ','.join('?' for _ in sectionsIDs)
                        query = f"DELETE FROM sections WHERE id IN ({placeholders})"
                        c.execute(query, sectionsIDs)

                        query = f"DELETE FROM chapters_sections_links WHERE sectionID IN ({placeholders})"
                        c.execute(query, sectionsIDs)

                    # Must run before the chapters are deleted, since it looks up their IDs.
                    query = """
                    DELETE FROM chapters_sections_links
                    WHERE chapterID IN (SELECT id FROM chapters WHERE notebookID=(?))
                    """
                    c.execute(query, (notebookID,))

                    query = "DELETE FROM chapters WHERE notebookID=(?)"
                    c.execute(query, (notebookID,))

                    query = "DELETE FROM notebooks WHERE id=(?)"
                    c.execute(query, (notebookID,))
                    # Before the commit, so that the database is unchanged if files cannot be deleted.
                    self._delete_sections_directories(projectDirectory, sectionsIDs)
                    conn.commit()
            return Success(data=None)
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot delete notebook.")

    def chapter_is_deleted(self, projectID:str, chapterID:int, keep_sections:bool) -> Success[None] | Failure:
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        try:
            sectionsIDs = []
            if not keep_sections:
                sectionsIDsResult = self.get_sections_IDs_for_chapter(projectID, chapterID)
                if not sectionsIDsResult.ok:
                    return Failure(message="Cannot delete chapter.")
                sectionsIDs = sectionsIDsResult.data
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    if sectionsIDs:
                        placeholders = ','.join('?' for _ in sectionsIDs)
                        query = f"DELETE FROM sections WHERE id IN ({placeholders})"
                        c.execute(query, sectionsIDs)

                        query = f"DELETE FROM chapters_sections_links WHERE sectionID IN ({placeholders})"
                        c.execute(query, sectionsIDs)

                    query = "DELETE FROM chapters_sections_links WHERE chapterID=(?)"
                    c.execute(query, (chapterID,))

                    query = "DELETE FROM chapters WHERE id=(?)"
                    c.execute(query, (chapterID,))
                    # Before the commit, so that the database is unchanged if files cannot be deleted.
                    self._delete_sections_directories(projectDirectory, sectionsIDs)
                    conn.commit()
            return Success(data=None)
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot delete chapter.")

    def chapter_links_are_deleted(self, projectID:str, chapterID:int) -> Success[None] | Failure:
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        try:
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = "DELETE FROM chapters_sections_links WHERE chapterID=(?)"
                    c.execute(query, (chapterID,))
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot rearrange sections")
        return Success(data=None)

    def project_is_deleted(self, projectID:str) -> Success[None] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            if not Path(projectDirectory).exists():
                raise FileNotFoundError(f'Path {projectDirectory} does not exist.')
            shutil.rmtree(projectDirectory)
            with contextlib.closing(sqlite3.connect(APPDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = "DELETE FROM projects where uuid=(?)"
                    c.execute(query, (projectID, ))
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot delete project.")
        return Success(data=None)

    def chapter_sections_links_are_created(self, projectID:str, chapterID:int, sectionsIDs:list) -> Success[None] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            entries = [(chapterID, sID) for sID in sectionsIDs]
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = "INSERT INTO chapters_sections_links (chapterID,sectionID) VALUES (?,?)"
                    c.executemany(query, entries)
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot rearrange sections")
        return Success(data=None)

    def get_data_for_omilayer(self, projectID:str, DBpath:str, layerName:str, nrows:str) -> Success[dict] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            omi = Omilayers(str(Path(projectDirectory).joinpath(DBpath)))
            if nrows == "all":
                df = omi.run(f"SELECT * FROM {layerName}", fetchdf=True)
            else:
                df = omi.run(f"SELECT * FROM {layerName} LIMIT {int(nrows)}", fetchdf=True)
            tablesInfo = omi.run(f"SELECT * FROM tables_info WHERE name='{layerName}'", fetchdf=True)

            layerInfo = tablesInfo['info'].values[0]

            jsonCols = []
            for idx,col in enumerate(df.columns, start=1):
                jsonCols.append({"name":f"col{idx}", "field":f"col{idx}", "align":"left", "label":col, "sortable": True})
            jsonRows = []
            for row in df.values.tolist():
                jsonRows.append({f"col{idx}":val for idx,val in enumerate(row, start=1)})
            return Success(data={"columns":jsonCols, "rows":jsonRows, "layerInfo":layerInfo})
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot load layer data.")

    def get_data_from_omilayer_for_plotting(self, projectID:str, DBpath:str, query:str) -> Success[pd.DataFrame] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            omi = Omilayers(str(Path(projectDirectory).joinpath(DBpath)))
            df = omi.run(query, fetchdf=True)
        except Exception:
            tools.log_traceback()
            return Failure(message="Error executing query")
        return Success(data=df)

    def get_section_directory_tree(self, projectID:str, sectionID:int) -> Success[list] | Failure:
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        def build_tree(_path):
            tree = []
            for entry in sorted(_path.iterdir()):
                node = {'label': entry.name}
                if entry.is_dir():
                    node['children'] = build_tree(entry)
                tree.append(node)
            return tree
        try:
            sectionPath = Path(projectDirectory).joinpath(f"sections/{sectionID}")
            if sectionPath.exists():
                sectionPathTree = build_tree(sectionPath)
            else:
                sectionPathTree = []
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot load section directory tree.")
        return Success(data=sectionPathTree)

    def omilayer_exists(self, projectID:str, dbPath:str, layerName:str) -> Success[bool] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            dbFullPath = Path(projectDirectory).joinpath(dbPath)
            omi = Omilayers(str(dbFullPath))
            return Success(data=bool(omi._dbutils._table_exists(layerName)))
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot check if omilayer exists.")

    def new_omilayer_is_created(self, projectID:str, dbPath:str, layerName:str, layerDescription:str, columns:list) -> Success[None] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            dbFullPath = Path(projectDirectory).joinpath(dbPath)

            dtypesMapper = {"TEXT":"VARCHAR", "FLOAT":"DOUBLE", "INTEGER":"BIGINT"}
            queryCols = [f"{col['name']} {dtypesMapper[col['datatype']]}" for col in columns]
            with duckdb.connect(str(dbFullPath)) as con:
                query = f"CREATE TABLE {layerName} ({','.join(queryCols)})"
                con.execute(query)

                query = "INSERT INTO tables_info (name) VALUES (?)"
                con.execute(query, [layerName])

                query = "UPDATE tables_info SET info = (?) WHERE name = (?)"
                if layerDescription:
                    con.execute(query, [layerDescription, layerName])
                else:
                    con.execute(query, ["No available description.", layerName])
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot create omilayer.")
        return Success(data=None)

    def get_column_names_and_dtypes_for_omilayer(self, projectID:str, dbRelativePath:str, layerName:str) -> Success[list] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            dbFullPath = Path(projectDirectory).joinpath(dbRelativePath)
            dtypesMapper = {"VARCHAR":"TEXT", "DOUBLE":"FLOAT", "BIGINT":"INTEGER"}
            with duckdb.connect(str(dbFullPath), read_only=True) as con:
                query = f"DESCRIBE {layerName}"
                cols = con.execute(query).fetchdf()
            columns = [{"name":record['column_name'], "dtype":dtypesMapper[record['column_type']], "value":""} for record in cols.to_dict(orient='records')]
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot load layer columns.")
        return Success(data=columns)

    def data_are_inserted_to_omilayer(self, projectID:str, dbRelativePath:str, layerName:str, layerData:list) -> Success[None] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            dbFullPath = Path(projectDirectory).joinpath(dbRelativePath)
            data = {}
            for item in layerData:
                if item['dtype'] == 'TEXT':
                    data[item['name']] = [item["value"]]
                else:
                    data[item['name']] = [float(item["value"])]
            df = pd.DataFrame(data)
            omi = Omilayers(str(dbFullPath))
            omi.layers[layerName].insert(df)
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot insert data to omilayer")
        return Success(data=None)

    def file_is_inserted_to_omilayer(self, projectID:str, dbRelativePath:str, layerName:str, uploaded_file, file_extension:str) -> Success[None] | Failure:
        try:
            if file_extension == '.xls':
                df = pd.read_excel(uploaded_file, engine='xlrd')
            elif file_extension == '.xlsx':
                df = pd.read_excel(uploaded_file, engine='openpyxl')
            else:
                # sep=None makes pandas to infer the delimiter
                df = pd.read_csv(uploaded_file, sep=None, engine='python')
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            dbFullPath = Path(projectDirectory).joinpath(dbRelativePath)
            omi = Omilayers(str(dbFullPath))
            omi.layers[layerName].insert(df)
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot insert file to omilayer")
        return Success(data=None)

    def omilayer_description_is_set(self, projectID:str, dbRelativePath:str, layerName:str, layerInfo:str) -> Success[None] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            dbFullPath = Path(projectDirectory).joinpath(dbRelativePath)
            omi = Omilayers(str(dbFullPath))
            omi.layers[layerName].set_info(layerInfo)
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot set omilayer description.")
        return Success(data=None)

    def omilayer_is_deleted(self, projectID:str, dbRelativePath:str, layerName:str) -> Success[None] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            dbFullPath = Path(projectDirectory).joinpath(dbRelativePath)
            omi = Omilayers(str(dbFullPath))
            omi.layers.drop([layerName])
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot delete layer")
        return Success(data=None)

    def remove_tag_from_sections_ok(self, projectID:str, tag:str) -> Success[None] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            def strip_tag(tags):
                try:
                    lst = json.loads(tags)
                except (TypeError, ValueError):
                    return tags  # leave malformed/NULL rows untouched
                return json.dumps([t for t in lst if t != tag])

            needle = json.dumps(tag)[1:-1]  # tag as it appears inside the stored JSON

            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                conn.create_function("strip_tag", 1, strip_tag, deterministic=True)
                with contextlib.closing(conn.cursor()) as c:
                    c.execute(
                        "UPDATE sections SET tags = strip_tag(tags) WHERE instr(tags, ?) > 0",
                        (needle,),
                    )
                conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Error removing tag from sections")
        return Success(data=None)


class SectionUtils:

    def __init__(self, ID:int, title:str, tags:str, content:str, sectionDate:str, projectID:str, projectName:str, section_dir_exists:int):
        self.ID = ID
        self.title = title
        self.tags = json.loads(tags)
        self.content = content
        self.sectionDate = sectionDate
        self.projectID = projectID
        self.projectName = projectName
        self.section_dir_exists = section_dir_exists
        tags = tags.strip()

    def render_content_to_html(self):
        renderer = HtmlRenderer(self.projectID, self.projectName, self.content)
        renderedContent = renderer.render_section_content()
        return {
                "projectID"         : self.projectID,
                "projectName"       : tools.get_project_name_based_on_id(self.projectID),
                "ID"                : self.ID,
                "title"             : self.title,
                "tags"              : self.tags,
                "content"           : renderedContent,
                "date"              : self.sectionDate,
                "section_dir_exists": self.section_dir_exists
                }

    def render_content_to_pdf(self):
        renderer = PDFRenderer(self.projectID, self.projectName, self.content)
        renderedContent = renderer.render_section_content()
        return {
                "projectID"         : self.projectID,
                "projectName"       : tools.get_project_name_based_on_id(self.projectID),
                "ID"                : self.ID,
                "title"             : self.title,
                "tags"              : self.tags,
                "content"           : renderedContent,
                "date"              : self.sectionDate,
                "section_dir_exists": self.section_dir_exists
                }


class AiUtils(ProjectsUtils):

    ai_models_fpath = APPDIR.joinpath("ai_models.json")
    # Read-modify-write cycles of ai_models.json must not interleave between requests.
    _models_lock = threading.Lock()

    # ---------- ai_models.json / model library ----------

    @staticmethod
    def _clean_text(value) -> str:
        return "" if value is None else str(value).strip()

    @staticmethod
    def _price_value(value) -> float | None:
        """Extracts the number of a cost, e.g. '$2.5 / 1M' -> 2.5."""
        match = re.search(r'\d+(?:\.\d+)?(?:[eE][-+]?\d+)?', str(value or ""))
        return float(match.group(0)) if match else None

    def _cost_differs(self, current:str, library:str) -> bool:
        if not library:
            return False
        a, b = self._price_value(current), self._price_value(library)
        if a is None or b is None:
            return current != library
        return abs(a - b) > 1e-9 * max(1.0, abs(b))

    def load_ai_models(self) -> Success[list] | Failure:
        if not self.ai_models_fpath.exists():
            return Success(data=[])
        try:
            text = self.ai_models_fpath.read_text(encoding="utf-8")
            vendors = json.loads(text) if text.strip() else []
        except Exception:
            tools.log_traceback()
            return Failure(message=f"Cannot read {self.ai_models_fpath.name}.")
        if not isinstance(vendors, list):
            return Failure(message=f"{self.ai_models_fpath.name} must contain a list.")
        for vendor in vendors:
            if not isinstance(vendor, dict):
                return Failure(message=f"{self.ai_models_fpath.name} has an unexpected format.")
            vendor.setdefault("models", [])
            if not isinstance(vendor["models"], list) or not all(isinstance(m, dict) for m in vendor["models"]):
                return Failure(message=f"{self.ai_models_fpath.name} has an unexpected format.")
        return Success(data=vendors)

    def _save_ai_models(self, vendors:list) -> None:
        tools.write_text_file_atomically(self.ai_models_fpath, json.dumps(vendors, indent=4) + "\n")

    @staticmethod
    def _model_ids(vendors:list) -> set:
        return {str(m.get("model", "")).lower() for v in vendors for m in v["models"]}

    def search_library_models(self, query:str, refresh:bool=False, limit:int=200) -> Success[dict] | Failure:
        """Space separated terms must all appear in the model ID, provider or description."""
        fetched = tools.get_requesty_models(force_refresh=refresh)
        if not fetched.ok:
            return fetched
        loaded = self.load_ai_models()
        owned = self._model_ids(loaded.data) if loaded.ok else set()
        terms = [t.lower() for t in str(query or "").split() if t]
        results = []
        for model in fetched.data:
            haystack = f"{model['model']} {model['provider']} {model['description']}".lower()
            if all(term in haystack for term in terms):
                results.append({**model, "already_added": model["model"].lower() in owned})
        return Success(data={"models": results[:limit], "total": len(results)})

    def get_ai_models_cost_updates(self, refresh:bool=False) -> Success[list] | Failure:
        loaded = self.load_ai_models()
        if not loaded.ok:
            return loaded
        fetched = tools.get_requesty_models(force_refresh=refresh)
        if not fetched.ok:
            return fetched
        library = {m["model"].lower(): m for m in fetched.data}
        rows = []
        for vendor in loaded.data:
            for model in vendor["models"]:
                modelID = self._clean_text(model.get("model"))
                if not modelID:
                    continue
                current_in = self._clean_text(model.get("input"))
                current_out = self._clean_text(model.get("output"))
                lib = library.get(modelID.lower())
                row = {
                    "vendor": self._clean_text(vendor.get("vendor")),
                    "model": modelID,
                    "name": self._clean_text(model.get("name")),
                    "input": current_in,
                    "output": current_out,
                    "found": lib is not None,
                    "library_input": "",
                    "library_output": "",
                    "changed": False
                }
                if lib is not None:
                    row.update({
                        "library_input": lib["input"],
                        "library_output": lib["output"],
                        "changed": self._cost_differs(current_in, lib["input"]) or self._cost_differs(current_out, lib["output"])
                    })
                rows.append(row)
        return Success(data=rows)

    def ai_models_are_added(self, models) -> Success[list] | Failure:
        """models: list of {model, provider, name, input, output}. Returns the updated ai_models.json content."""
        if not isinstance(models, list) or not models:
            return Failure(message="No models selected.")
        cleaned, seen = [], set()
        for item in models:
            if not isinstance(item, dict):
                return Failure(message="Invalid model entry.")
            modelID = self._clean_text(item.get("model"))
            provider = self._clean_text(item.get("provider"))
            name = self._clean_text(item.get("name"))
            if not modelID:
                return Failure(message="A selected model has no ID.")
            if not provider:
                return Failure(message=f"Provider name is required for '{modelID}'.")
            if not name:
                return Failure(message=f"Model name is required for '{modelID}'.")
            if modelID.lower() in seen:
                return Failure(message=f"Model '{modelID}' is selected more than once.")
            seen.add(modelID.lower())
            cleaned.append({
                "provider": provider,
                "model": modelID,
                "name": name,
                "input": self._clean_text(item.get("input")),
                "output": self._clean_text(item.get("output"))
            })

        with self._models_lock:
            loaded = self.load_ai_models()
            if not loaded.ok:
                return loaded
            vendors = loaded.data
            owned = self._model_ids(vendors)
            for item in cleaned:
                if item["model"].lower() in owned:
                    return Failure(message=f"Model '{item['model']}' is already in {self.ai_models_fpath.name}.")
            has_default = any(m.get("default") == "yes" for v in vendors for m in v["models"])
            for item in cleaned:
                vendor = next((v for v in vendors if self._clean_text(v.get("vendor")).lower() == item["provider"].lower()), None)
                if vendor is None:
                    vendor = {"vendor": item["provider"], "models": []}
                    vendors.append(vendor)
                vendor["models"].append({
                    "model": item["model"],
                    "name": item["name"],
                    "input": item["input"],
                    "output": item["output"],
                    "default": "no" if has_default else "yes"
                })
                has_default = True
            try:
                self._save_ai_models(vendors)
            except Exception:
                tools.log_traceback()
                return Failure(message=f"Cannot save {self.ai_models_fpath.name}.")
        return Success(data=vendors)

    def ai_model_is_deleted(self, vendorName, modelID) -> Success[list] | Failure:
        """
        Deletes the model from the given vendor. A vendor left without models is also removed.
        Returns the updated ai_models.json content.
        """
        vendorName = self._clean_text(vendorName)
        modelID = self._clean_text(modelID)
        if not modelID:
            return Failure(message="No model selected.")

        with self._models_lock:
            loaded = self.load_ai_models()
            if not loaded.ok:
                return loaded
            vendors = loaded.data
            deleted = False
            remaining = []
            for vendor in vendors:
                if self._clean_text(vendor.get("vendor")) == vendorName:
                    kept = [m for m in vendor["models"] if self._clean_text(m.get("model")) != modelID]
                    if len(kept) != len(vendor["models"]):
                        deleted = True
                        vendor["models"] = kept
                        if not kept:
                            continue
                remaining.append(vendor)
            if not deleted:
                return Failure(message=f"Model '{modelID}' not found in {self.ai_models_fpath.name}.")
            try:
                self._save_ai_models(remaining)
            except Exception:
                tools.log_traceback()
                return Failure(message=f"Cannot save {self.ai_models_fpath.name}.")
        return Success(data=remaining)

    def ai_models_costs_are_updated(self, costs) -> Success[list] | Failure:
        """costs: list of {model, input, output}. Returns the updated ai_models.json content."""
        if not isinstance(costs, list) or not costs:
            return Failure(message="No models selected.")
        updates = {}
        for item in costs:
            if not isinstance(item, dict):
                return Failure(message="Invalid cost entry.")
            modelID = self._clean_text(item.get("model"))
            newInput = self._clean_text(item.get("input"))
            newOutput = self._clean_text(item.get("output"))
            if not modelID:
                return Failure(message="A cost entry has no model ID.")
            if not newInput or not newOutput:
                return Failure(message=f"Input and output costs are required for '{modelID}'.")
            updates[modelID.lower()] = (newInput, newOutput)

        with self._models_lock:
            loaded = self.load_ai_models()
            if not loaded.ok:
                return loaded
            vendors = loaded.data
            found = set()
            for vendor in vendors:
                for model in vendor["models"]:
                    key = self._clean_text(model.get("model")).lower()
                    if key in updates:
                        model["input"], model["output"] = updates[key]
                        found.add(key)
            missing = [m for m in updates if m not in found]
            if missing:
                return Failure(message=f"Models not found in {self.ai_models_fpath.name}: " + ", ".join(missing))
            try:
                self._save_ai_models(vendors)
            except Exception:
                tools.log_traceback()
                return Failure(message=f"Cannot save {self.ai_models_fpath.name}.")
        return Success(data=vendors)

    def get_chat_sections(self, projectID:str) -> Success[list] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            sectionsResults = self._get_chat_rows(projectID, ['id', 'section', 'tags', 'content', 'date'], newest_first=True)
            sections = []
            if sectionsResults:
                colsMapper = {
                            "id":"ID",
                            "section":"title",
                            "tags":"tags",
                            "content":"content",
                            "date":"sectionDate"
                                }
                cols = ['id', 'section', 'tags', 'content', 'date']
                for result in sectionsResults:
                    kwargs = {colsMapper[col]:value for col,value in zip(cols,result)}
                    if not kwargs['content'].strip("\n"):
                        kwargs['content'] = "Section content is emtpy."
                    kwargs['projectID'] = projectID
                    kwargs['projectName'] = tools.get_project_name_based_on_id(projectID)
                    kwargs['section_dir_exists'] = int(Path(projectDirectory).joinpath(f"sections/{kwargs['ID']}").exists())
                    section = SectionUtils(**kwargs)
                    sections.append(section.render_content_to_html())
            return Success(data=sections)
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot load chat sections.")

    def _get_chat_rows(self, projectID:str, cols:list, newest_first:bool) -> list:
        """
        Returns the requested columns of the chat sections in conversation order
        (oldest first) or in display order (newest first).
        Sections placed by the user come first by position, the rest follow by ID.
        """
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        direction = "DESC" if newest_first else "ASC"
        selectCols = ','.join(f"s.{col}" for col in cols)
        with contextlib.closing(sqlite3.connect(projectDB)) as conn:
            with contextlib.closing(conn.cursor()) as c:
                _ensure_chat_order_table(c)
                conn.commit()
                query = f"""
                SELECT {selectCols} FROM sections s
                LEFT JOIN ai_chat_order o ON o.sectionID = s.id
                WHERE s.tags LIKE (?)
                ORDER BY (o.position IS NULL) {direction}, o.position {direction}, s.id {direction}
                """
                c.execute(query, (AI_CHAT_TAG_PATTERN,))
                return c.fetchall()

    def get_chat_sections_content(self, projectID:str) -> Success[list] | Failure:
        try:
            rows = self._get_chat_rows(projectID, ['content'], newest_first=False)
        except Exception:
            tools.log_traceback()
            return Failure(message="Failed to get chat sections")
        return Success(data=[row[0] for row in rows])

    def chat_sections_order_is_set(self, projectID:str, sectionsIDs:list) -> Success[None] | Failure:
        """
        sectionsIDs follows the order shown in the chat drawer (newest first).
        Listed sections get the 'ai-chat' tag if they do not have it.
        Chat sections that are not listed lose the 'ai-chat' tag.
        """
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    _ensure_chat_order_table(c)
                    keep = set(sectionsIDs)

                    c.execute("SELECT id, tags FROM sections WHERE tags LIKE (?)", (AI_CHAT_TAG_PATTERN,))
                    for sectionID, tags in c.fetchall():
                        if sectionID in keep:
                            continue
                        tagsList = [t for t in json.loads(tags) if t != AI_CHAT_TAG]
                        c.execute("UPDATE sections SET tags=(?) WHERE id=(?)", (json.dumps(tagsList), sectionID))

                    if sectionsIDs:
                        placeholders = ','.join('?' for _ in sectionsIDs)
                        c.execute(f"SELECT id, tags FROM sections WHERE id IN ({placeholders})", sectionsIDs)
                        for sectionID, tags in c.fetchall():
                            tagsList = json.loads(tags) if tags else []
                            if AI_CHAT_TAG not in tagsList:
                                tagsList.append(AI_CHAT_TAG)
                                c.execute("UPDATE sections SET tags=(?) WHERE id=(?)", (json.dumps(tagsList), sectionID))

                    c.execute("DELETE FROM ai_chat_order")
                    total = len(sectionsIDs)
                    c.executemany(
                        "INSERT INTO ai_chat_order (sectionID, position) VALUES (?,?)",
                        [(sID, total - idx) for idx, sID in enumerate(sectionsIDs)]
                    )
                conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot rearrange chat sections")
        return Success(data=None)

    def chat_is_cleared(self, projectID:str) -> Success[None] | Failure:
        removed = self.remove_tag_from_sections_ok(projectID, AI_CHAT_TAG)
        if not removed.ok:
            return removed
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            with contextlib.closing(sqlite3.connect(projectDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    _ensure_chat_order_table(c)
                    c.execute("DELETE FROM ai_chat_order")
                conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Error clearing chat order")
        return Success(data=None)

    def _clean_section_content(self, text):
        # Remove \begin and \end blocks along with any curly bracket tags
        text = re.sub(r'\\begin(?:\{[^}]*\})?.*?\\end(?:\{[^}]*\})?', '', text, flags=re.DOTALL)
        # Remove \ais and \aie blocks
        text = re.sub(r'\\ais.*?\\aie', '', text, flags=re.DOTALL)
        # Replace 3 or more consecutive newlines with exactly 2 newlines
        text = re.sub(r'\n{3,}', '\n\n', text)
        # Optional: strip leading and trailing whitespace from the whole text
        return text.strip()

    def _append_section_content(self, projectID:str, section_id:int, expanded_prompt:list) -> Success[None] | Failure:
        contentResult = self.get_section_raw_content(projectID, section_id)
        if not contentResult.ok:
            return contentResult
        titleResult = self.get_section_title(projectID, section_id)
        if not titleResult.ok:
            return titleResult
        try:
            section_content = self._clean_section_content(contentResult.data)
        except Exception:
            tools.log_traceback()
            return Failure(message="A section content is missing ais or aie")
        expanded_prompt.append(f"# {titleResult.data}")
        expanded_prompt.append(section_content)
        return Success(data=None)

    def _get_file_content(self, file_path:Path) -> Success[str] | Failure:
        file_extension = file_path.suffix
        try:
            if file_extension == '.pdf':
                if not extras_installed:
                    return Failure(message="Extras are not installed")
                return Success(data=pymupdf4llm.to_markdown(file_path))
            if file_extension == '.docx' or file_extension == '.doc':
                if not extras_installed:
                    return Failure(message="Extras are not installed")
                doc = Document(file_path)
                return Success(data="\n".join(para.text for para in doc.paragraphs))
            if tools.is_flat_file(file_path):
                with open(file_path, 'r') as inf:
                    return Success(data=inf.read())
        except Exception:
            tools.log_traceback()
            return Failure(message=f"Cannot read file '{file_path.name}' in prompt")
        return Failure(message=f"Unsupported file type '{file_extension}' in prompt")

    def _resolve_prompt_instructions(self, line:str, included:set) -> Success[str] | Failure:
        """
        Resolves a '@instructions: name' line to the instructions content.
        Returns an empty string if the instructions must not be appended
        (already included in this prompt, or default and thus already in the system message).
        """
        if ":" not in line:
            return Failure(message="Use '@instructions: name' to add instructions to the prompt")
        name = line.split(":", 1)[1].strip()
        # The name is also accepted inside brackets, e.g. "@instructions: [name]".
        if name.startswith("[") and name.endswith("]"):
            name = name[1:-1].strip()
        if not name:
            return Failure(message="No name given for @instructions")
        if name.lower() in included:
            return Success(data="")
        instructionResult = InstructionsUtils().get_instruction(name)
        if not instructionResult.ok:
            return instructionResult
        instruction = instructionResult.data
        included.add(name.lower())
        if instruction["default"] == "yes":
            return Success(data="")
        if instruction["content"] is None:
            return Failure(message=f"File '{instruction['name']}.md' of instructions '{instruction['name']}' is missing")
        content = instruction["content"].strip()
        if not content:
            return Failure(message=f"Instructions '{instruction['name']}' are empty")
        return Success(data=content)

    def expand_user_prompt(self, projectID:str, user_prompt:str, resolve_stdout:bool=True, strict_instructions:bool=True) -> Success[dict] | Failure:
        """
        strict_instructions=False is used for prompts of previous chat sections: instructions
        that no longer exist are skipped so that old conversations can still be sent.
        """
        prompt_lines = user_prompt.split("\n")
        expanded_prompt = []
        to_stdout = None
        included_instructions = set()
        try:
            for line in prompt_lines:
                line = line.strip()
                if line.startswith("@section"):
                    section_id = int(line.split(":", 1)[1].strip())
                    appended = self._append_section_content(projectID, section_id, expanded_prompt)
                    if not appended.ok:
                        return appended
                elif line.startswith("@chapter"):
                    chapter_id = int(line.split(":", 1)[1].strip())
                    sectionsResult = self.get_sections_IDs_for_chapter(projectID, chapter_id)
                    if not sectionsResult.ok:
                        return sectionsResult
                    for section_id in sectionsResult.data:
                        appended = self._append_section_content(projectID, section_id, expanded_prompt)
                        if not appended.ok:
                            return appended
                elif line.startswith("@notebook"):
                    notebook_id = int(line.split(":", 1)[1].strip())
                    chaptersResult = self.get_chapters_ids_for_notebook(projectID, notebook_id)
                    if not chaptersResult.ok:
                        return chaptersResult
                    for chapter_id in chaptersResult.data:
                        sectionsResult = self.get_sections_IDs_for_chapter(projectID, chapter_id)
                        if not sectionsResult.ok:
                            return sectionsResult
                        for section_id in sectionsResult.data:
                            appended = self._append_section_content(projectID, section_id, expanded_prompt)
                            if not appended.ok:
                                return appended
                elif line.startswith("@stdout"):
                    if not resolve_stdout:
                        # Prompts of previous chat sections must not redirect the new response.
                        continue
                    stdout_raw_path = line.split(":", 1)[1].strip()
                    if not stdout_raw_path:
                        return Failure(message="No path given for @stdout")

                    # Same rule as @file: a path that is not absolute is relative to the project.
                    stdout_full_path = Path(stdout_raw_path).expanduser()
                    if not stdout_full_path.is_absolute():
                        projectDir, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
                        stdout_full_path = Path(projectDir).joinpath(stdout_full_path)

                    # Note: the stdout file could not exist, thus test the parent path for existence.
                    if not stdout_full_path.parent.is_dir():
                        return Failure(message="The directory of the @stdout file does not exist")
                    if stdout_full_path.is_dir():
                        return Failure(message="The @stdout path is a directory, not a file")
                    to_stdout = str(stdout_full_path)
                elif line.startswith("@file"):
                    file_raw_path = line.split(":", 1)[1].strip()

                    # Check if user provided full path, otherwise treat path as relative to the project.
                    file_full_path = Path(file_raw_path)
                    if not file_full_path.is_absolute():
                        projectDir, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
                        file_full_path = Path(projectDir).joinpath(file_raw_path)

                    if not file_full_path.exists():
                        return Failure(message="Wrong ID or path in prompt")

                    fileResult = self._get_file_content(file_full_path)
                    if not fileResult.ok:
                        return fileResult

                    expanded_prompt.append(fileResult.data)
                elif line.startswith("@instructions"):
                    instructionResult = self._resolve_prompt_instructions(line, included_instructions)
                    if not instructionResult.ok:
                        if strict_instructions:
                            return instructionResult
                        continue
                    if instructionResult.data:
                        expanded_prompt.append(instructionResult.data)
                else:
                    expanded_prompt.append(line)
        except ValueError:
            tools.log_traceback()
            return Failure(message="Wrong ID or path in prompt")
        except Exception:
            tools.log_traceback()
            return Failure(message="Failed to parse user prompt")
        return Success(data={"to_stdout":to_stdout, "expanded_prompt":"\n".join(expanded_prompt)})

    def create_chat_history(self, projectID:str, new_prompt:str, chatSections:list) -> Success[dict] | Failure:
        chat_history = []
        to_stdout = None
        if chatSections:
            for section in chatSections:
                try:
                    previous_user_prompt, ai_response = section.split("## Response", 1)
                except ValueError:
                    tools.log_traceback()
                    return Failure(message="Cannot parse a previous chat section")

                expandedResult = self.expand_user_prompt(projectID, previous_user_prompt, resolve_stdout=False, strict_instructions=False)
                if not expandedResult.ok:
                    return expandedResult
                user_prompt = expandedResult.data["expanded_prompt"]

                chat_history.extend([
                    {
                        "role": "user",
                        "content": user_prompt
                    },
                    {
                        "role": "assistant",
                        "content": ai_response
                    },

                ])
        expandedResult = self.expand_user_prompt(projectID, new_prompt)
        if not expandedResult.ok:
            return expandedResult
        to_stdout = expandedResult.data["to_stdout"]
        new_prompt = expandedResult.data["expanded_prompt"]
        chat_history.append(
            {
                "role": "user",
                "content": new_prompt
            }
        )
        return Success(data={"to_stdout":to_stdout, "chat_history": chat_history})


class RefsUtils(ProjectsUtils):
    """Citation management system. References are stored in REFERENCESDB and shared by all projects."""

    DOI_RESOLVER = "https://doi.org/"
    COLS = ['id', 'doi', 'refname', 'title', 'authors', 'year', 'keywords', 'project', 'sections', 'bibtex']
    DB_MISSING_MESSAGE = "References database not found. Run: fresfolio init"

    _DOI_REGEX = re.compile(r'10\.\d{4,9}/\S+')
    _BIBTEX_HEADER = re.compile(r'@\s*(\w+)\s*\{\s*([^,\s{}]*)\s*,')
    _BIBTEX_FIELD = re.compile(r'([A-Za-z][\w\-:.]*)\s*=\s*')
    _AUTHOR_SEPARATOR = re.compile(r'\s+and\s+', re.IGNORECASE)
    _NAME_SEPARATOR = re.compile(r'\s*,\s*')
    # Search operators: a: (title + keywords), t: (title), k: (keywords).
    # Only recognized at the start of the query or after whitespace.
    _SEARCH_OPERATOR = re.compile(r'(?<!\S)([atkATK]):')
    _SEARCH_TERM = re.compile(r'"([^"]*)"|([^\s"]+)')
    _TITLE_CONDITION = "title LIKE ? ESCAPE '\\'"
    _KEYWORDS_CONDITION = "(keywords <> 'NA' AND keywords LIKE ? ESCAPE '\\')"
    _ACCENT_SYMBOL_REGEX = re.compile(r"""\\(['`^"~=.])\s*\{?\s*([A-Za-z])\s*\}?""")
    _ACCENT_LETTER_REGEX = re.compile(r"\\([cvuHkr])\s*\{\s*([A-Za-z])\s*\}")
    _LATEX_SYMBOL_REGEX = re.compile(r"\\(ss|aa|AA|ae|AE|oe|OE|o|O|l|L|i)(?![A-Za-z])\s*")
    _LATEX_ACCENTS = {
        "'": "\u0301", "`": "\u0300", "^": "\u0302", '"': "\u0308", "~": "\u0303",
        "=": "\u0304", ".": "\u0307", "c": "\u0327", "v": "\u030c", "u": "\u0306",
        "H": "\u030b", "k": "\u0328", "r": "\u030a"
    }
    _LATEX_SYMBOLS = {
        "ss": "ß", "aa": "å", "AA": "Å", "ae": "æ", "AE": "Æ", "oe": "œ", "OE": "Œ",
        "o": "ø", "O": "Ø", "l": "ł", "L": "Ł", "i": "ı"
    }

    # ---------- helpers ----------

    @staticmethod
    def normalize_doi(doi:str) -> str:
        """DOIs are case insensitive. Remove resolver prefixes and store them in lower case."""
        doi = (doi or "").strip()
        doi = re.sub(r'^(https?://)?(dx\.)?doi\.org/', '', doi, flags=re.IGNORECASE)
        doi = re.sub(r'^doi:\s*', '', doi, flags=re.IGNORECASE)
        return doi.strip().lower()

    @classmethod
    def doi_url(cls, doi:str) -> str:
        return cls.DOI_RESOLVER + quote(doi, safe="/")

    @staticmethod
    def _strip_outer_delimiters(value:str) -> str:
        """Removes enclosing quotes or braces only if they enclose the whole value."""
        value = value.strip()
        if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
            return value[1:-1]
        if len(value) >= 2 and value[0] == "{" and value[-1] == "}":
            depth = 0
            for idx, ch in enumerate(value):
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        return value[1:-1] if idx == len(value) - 1 else value
        return value

    @staticmethod
    def _split_top_level(text:str, separator:re.Pattern) -> list:
        """Splits text on separator, ignoring separators inside braces."""
        depths = []
        depth = 0
        for ch in text:
            depths.append(depth)
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth = max(0, depth - 1)
        parts, start = [], 0
        for match in separator.finditer(text):
            if depths[match.start()] == 0:
                parts.append(text[start:match.start()])
                start = match.end()
        parts.append(text[start:])
        return parts

    @classmethod
    def _clean_bibtex_value(cls, value:str) -> str:
        """Converts a raw BibTeX value to plain text for display."""
        value = cls._strip_outer_delimiters(value or "")

        def accent(match):
            return unicodedata.normalize("NFC", match.group(2) + cls._LATEX_ACCENTS[match.group(1)])

        value = cls._ACCENT_SYMBOL_REGEX.sub(accent, value)
        value = cls._ACCENT_LETTER_REGEX.sub(accent, value)
        value = cls._LATEX_SYMBOL_REGEX.sub(lambda m: cls._LATEX_SYMBOLS[m.group(1)], value)
        value = re.sub(r"\\([&%$#_{}])", r"\1", value)
        value = re.sub(r"\\[A-Za-z]+\*?\s*", "", value)
        value = value.replace("{", "").replace("}", "").replace("~", " ")
        return re.sub(r"\s+", " ", value).strip()

    @classmethod
    def _parse_bibtex(cls, bibtex:str) -> tuple:
        """Returns the header match (type, key) and a dict with the raw field values."""
        header = cls._BIBTEX_HEADER.search(bibtex)
        if header is None:
            raise ValueError("Not a BibTeX entry")
        fields = {}
        i, n = header.end(), len(bibtex)
        while i < n:
            while i < n and bibtex[i] in " \t\r\n,":
                i += 1
            if i >= n or bibtex[i] == "}":
                break
            match = cls._BIBTEX_FIELD.match(bibtex, i)
            if match is None:
                break
            name = match.group(1).lower()
            i = start = match.end()
            depth, in_quotes = 0, False
            while i < n:
                ch = bibtex[i]
                if ch == "\\":
                    i += 2
                    continue
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    if depth == 0:
                        break
                    depth -= 1
                elif ch == '"' and depth == 0:
                    in_quotes = not in_quotes
                elif ch == "," and depth == 0 and not in_quotes:
                    break
                i += 1
            fields[name] = bibtex[start:i].strip()
        return header, fields

    @classmethod
    def _format_authors(cls, raw:str) -> str | None:
        """Up to three authors as 'First Last'. If there are more, 'et al' is appended."""
        raw = cls._strip_outer_delimiters(raw or "")
        names = []
        has_others = False
        for name in cls._split_top_level(raw, cls._AUTHOR_SEPARATOR):
            name = name.strip()
            if not name:
                continue
            if name.lower() == "others":
                has_others = True
                continue
            parts = [p.strip() for p in cls._split_top_level(name, cls._NAME_SEPARATOR)]
            if len(parts) == 2:
                name = f"{parts[1]} {parts[0]}"
            elif len(parts) >= 3:
                name = f"{parts[2]} {parts[0]} {parts[1]}"
            name = cls._clean_bibtex_value(name)
            if name:
                names.append(name)
        if not names:
            return None
        authors = ", ".join(names[:3])
        if len(names) > 3 or has_others:
            authors += " et al"
        return authors

    @classmethod
    def _extract_year(cls, fields:dict) -> int | None:
        for key in ("year", "date", "issued"):
            match = re.search(r'\d{4}', cls._clean_bibtex_value(fields.get(key, "")))
            if match:
                return int(match.group(0))
        return None

    @staticmethod
    def _fallback_refname(authors:str | None, year:int | None) -> str:
        firstAuthor = (authors or "").split(",")[0].replace(" et al", "").split()
        lastName = firstAuthor[-1] if firstAuthor else "ref"
        lastName = unicodedata.normalize("NFKD", lastName).encode("ascii", "ignore").decode()
        lastName = re.sub(r'[^A-Za-z0-9]', '', lastName) or "ref"
        return f"{lastName}{year or ''}"

    @staticmethod
    def _unique_refname(cursor, refname:str) -> str:
        suffixes = "abcdefghijklmnopqrstuvwxyz"
        candidate, attempt = refname, 0
        while True:
            cursor.execute('SELECT 1 FROM "references" WHERE refname=(?)', (candidate,))
            if cursor.fetchone() is None:
                return candidate
            candidate = refname + (suffixes[attempt] if attempt < len(suffixes) else f"_{attempt}")
            attempt += 1

    @staticmethod
    def _normalize_keywords(keywords) -> str:
        if isinstance(keywords, (list, tuple)):
            items = [str(k) for k in keywords]
        else:
            items = str(keywords or "").split(",")
        items = list(dict.fromkeys(k.strip() for k in items if k and k.strip()))
        return ", ".join(items) if items else "NA"

    @staticmethod
    def _parse_section_ids(sections) -> list:
        if sections is None:
            return []
        if isinstance(sections, (list, tuple)):
            tokens = [str(s) for s in sections]
        else:
            tokens = re.split(r'[\s,;]+', str(sections))
        sectionsIDs = []
        for token in tokens:
            token = token.strip()
            if not token:
                continue
            if not token.isdigit():
                raise ValueError(token)
            sectionsIDs.append(int(token))
        return list(dict.fromkeys(sectionsIDs))

    @staticmethod
    def _split_on_commas(text:str) -> list:
        """Splits text on commas that are not inside double quotes."""
        parts, current, in_quotes = [], [], False
        for ch in text:
            if ch == '"':
                in_quotes = not in_quotes
            if ch == "," and not in_quotes:
                parts.append("".join(current))
                current = []
            else:
                current.append(ch)
        parts.append("".join(current))
        return parts

    @staticmethod
    def _like_pattern(term:str) -> str:
        return "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"

    @classmethod
    def _parse_search_query(cls, query:str) -> list:
        """
        Parses the search query into a list of (operator, groups).
        groups is a list of OR alternatives (comma separated) and each alternative
        is a list of terms (space separated) that must all match.
        Text without an operator is treated as 'a:'.
        Raises ValueError if 'a:' is combined with 't:' or 'k:'.
        """
        matches = list(cls._SEARCH_OPERATOR.finditer(query))
        segments = []
        leading = query[:matches[0].start()] if matches else query
        if leading.strip():
            segments.append(("a", leading))
        for idx, match in enumerate(matches):
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(query)
            segments.append((match.group(1).lower(), query[match.end():end]))

        operators = {op for op, _ in segments}
        if "a" in operators and operators & {"t", "k"}:
            raise ValueError("'a:' (or text without operator) cannot be combined with 't:' or 'k:'. Use 't:' and 'k:' together instead.")

        clauses = []
        for op, text in segments:
            groups = []
            for part in cls._split_on_commas(text):
                terms = [(quoted or word).strip() for quoted, word in cls._SEARCH_TERM.findall(part)]
                terms = [term for term in terms if term]
                if terms:
                    groups.append(terms)
            if groups:
                clauses.append((op, groups))
        return clauses

    def _resolve_project_and_sections(self, projectID, sections) -> Success[tuple] | Failure:
        try:
            sectionsIDs = self._parse_section_ids(sections)
        except ValueError as error:
            return Failure(message=f"'{error}' is not a valid section ID.")
        if not projectID:
            if sectionsIDs:
                return Failure(message="Select a project before adding sections.")
            return Success(data=(None, []))
        if tools.get_project_name_based_on_id(projectID) is None:
            return Failure(message="Project does not exist.")
        if sectionsIDs:
            existResult = self.check_which_section_IDs_exist_in_db(projectID, sectionsIDs)
            if not existResult.ok:
                return existResult
            existing = set(existResult.data)
            missing = [sID for sID in sectionsIDs if sID not in existing]
            if missing:
                return Failure(message="Sections not found in project: " + ", ".join(map(str, missing)))
        return Success(data=(projectID, sectionsIDs))

    def _fetch_row(self, column:str, value):
        if column not in ("id", "doi", "refname"):
            raise ValueError(f"Invalid column '{column}'")
        with contextlib.closing(sqlite3.connect(REFERENCESDB)) as conn:
            with contextlib.closing(conn.cursor()) as c:
                c.execute(f'SELECT {",".join(self.COLS)} FROM "references" WHERE {column}=(?)', (value,))
                return c.fetchone()

    def _row_to_dict(self, row) -> dict:
        ref = dict(zip(self.COLS, row))
        projectID = ref.pop("project")
        projectName = tools.get_project_name_based_on_id(projectID) if projectID else None
        try:
            sections = json.loads(ref["sections"]) if ref["sections"] else []
        except (TypeError, ValueError):
            sections = []
        if projectName and sections:
            # Sections deleted after they were linked are skipped, so viewing them never fails.
            existResult = self.check_which_section_IDs_exist_in_db(projectID, sections)
            existing = set(existResult.data) if existResult.ok else set()
            sections = [sID for sID in sections if sID in existing]
        elif not projectName:
            sections = []
        ref.update({
            "projectID": projectID,
            "projectName": projectName,
            "sections": sections,
            "url": self.doi_url(ref["doi"])
        })
        return ref

    def fetch_bibtex(self, doi:str) -> Success[str] | Failure:
        try:
            response = requests.get(
                self.doi_url(doi),
                headers={"Accept": "application/x-bibtex; charset=utf-8"},
                timeout=(10, 30)
            )
        except requests.exceptions.RequestException:
            tools.log_traceback()
            return Failure(message="Cannot reach doi.org.")
        if response.status_code == 404:
            return Failure(message=f"DOI '{doi}' was not found on doi.org.")
        if response.status_code != 200:
            return Failure(message=f"doi.org responded with status {response.status_code}.")
        bibtex = response.content.decode("utf-8", errors="replace").strip()
        if not bibtex.startswith("@"):
            return Failure(message="doi.org did not return a BibTeX entry for this DOI.")
        return Success(data=bibtex)

    # ---------- public API ----------

    def reference_is_added(self, doi:str, keywords, projectID, sections) -> Success[dict] | Failure:
        if not REFERENCESDB.exists():
            return Failure(message=self.DB_MISSING_MESSAGE)
        doi = self.normalize_doi(doi)
        if not self._DOI_REGEX.fullmatch(doi):
            return Failure(message=f"'{doi}' is not a valid DOI.")

        resolved = self._resolve_project_and_sections(projectID, sections)
        if not resolved.ok:
            return resolved
        projectID, sectionsIDs = resolved.data

        try:
            existing = self._fetch_row("doi", doi)
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot check if DOI exists.")
        if existing is not None:
            return Failure(message=f"DOI already stored as [{existing[0]}] {existing[2]}.")

        fetched = self.fetch_bibtex(doi)
        if not fetched.ok:
            return fetched
        bibtex = fetched.data

        try:
            header, fields = self._parse_bibtex(bibtex)
            title = self._clean_bibtex_value(fields.get("title", "")) or "No available title."
            authors = self._format_authors(fields.get("author") or fields.get("editor") or "")
            year = self._extract_year(fields)
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot parse the BibTeX entry returned by doi.org.")

        originalKey = header.group(2)
        message = None
        try:
            with contextlib.closing(sqlite3.connect(REFERENCESDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    refname = self._unique_refname(c, originalKey or self._fallback_refname(authors, year))
                    if refname != originalKey:
                        # The key of the entry must match refname, otherwise \cite fails in LaTeX.
                        bibtex = bibtex[:header.start(2)] + refname + bibtex[header.end(2):]
                        if originalKey:
                            message = f"Reference name '{originalKey}' already exists. Stored as '{refname}'."
                        else:
                            message = f"BibTeX entry had no reference name. Stored as '{refname}'."
                    query = """
                    INSERT INTO "references"
                    (doi, refname, title, authors, year, keywords, project, sections, bibtex)
                    VALUES (?,?,?,?,?,?,?,?,?)
                    """
                    c.execute(query, (
                        doi, refname, title, authors, year,
                        self._normalize_keywords(keywords),
                        projectID, json.dumps(sectionsIDs), bibtex
                    ))
                    refID = c.lastrowid
                    conn.commit()
        except sqlite3.IntegrityError:
            tools.log_traceback()
            return Failure(message="DOI or reference name already exists.")
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot store reference.")

        stored = self.get_reference(refID=refID)
        if not stored.ok:
            return stored
        return Success(data=stored.data, message=message)

    def get_reference(self, refname:str | None = None, refID:int | None = None) -> Success[dict] | Failure:
        if not REFERENCESDB.exists():
            return Failure(message=self.DB_MISSING_MESSAGE)
        try:
            if refname:
                row = self._fetch_row("refname", refname)
            else:
                row = self._fetch_row("id", int(refID))
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot load reference.")
        if row is None:
            return Failure(message="Reference not found.")
        try:
            return Success(data=self._row_to_dict(row))
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot load reference.")

    def search_references(self, query:str = "", order:str = "desc") -> Success[list] | Failure:
        """
        Query syntax:
            a: terms  -> title and keywords combined (default when no operator is given)
            t: terms  -> title only
            k: terms  -> keywords only
        Space separated terms are matched with AND, comma separated terms with OR.
        't:' and 'k:' can be combined (both must match). 'a:' cannot be combined with them.
        """
        if not REFERENCESDB.exists():
            return Failure(message=self.DB_MISSING_MESSAGE)
        direction = "ASC" if str(order).lower() == "asc" else "DESC"
        try:
            clauses = self._parse_search_query((query or "").strip())
        except ValueError as error:
            return Failure(message=str(error))

        sql = f'SELECT {",".join(self.COLS)} FROM "references"'
        params = []
        conditions = []
        for op, groups in clauses:
            groupConds = []
            for terms in groups:
                termConds = []
                for term in terms:
                    pattern = self._like_pattern(term)
                    if op == "t":
                        termConds.append(self._TITLE_CONDITION)
                        params.append(pattern)
                    elif op == "k":
                        termConds.append(self._KEYWORDS_CONDITION)
                        params.append(pattern)
                    else:
                        termConds.append(f"({self._TITLE_CONDITION} OR {self._KEYWORDS_CONDITION})")
                        params.extend([pattern, pattern])
                groupConds.append("(" + " AND ".join(termConds) + ")")
            conditions.append("(" + " OR ".join(groupConds) + ")")
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += f" ORDER BY (year IS NULL), year {direction}, id {direction}"
        try:
            with contextlib.closing(sqlite3.connect(REFERENCESDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    c.execute(sql, params)
                    rows = c.fetchall()
            return Success(data=[self._row_to_dict(row) for row in rows])
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot search references.")

    def reference_is_updated(self, refID, keywords, projectID, sections) -> Success[dict] | Failure:
        if not REFERENCESDB.exists():
            return Failure(message=self.DB_MISSING_MESSAGE)
        try:
            refID = int(refID)
        except (TypeError, ValueError):
            return Failure(message="Invalid reference ID.")
        resolved = self._resolve_project_and_sections(projectID, sections)
        if not resolved.ok:
            return resolved
        projectID, sectionsIDs = resolved.data
        try:
            with contextlib.closing(sqlite3.connect(REFERENCESDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    query = 'UPDATE "references" SET keywords=(?), project=(?), sections=(?) WHERE id=(?)'
                    c.execute(query, (self._normalize_keywords(keywords), projectID, json.dumps(sectionsIDs), refID))
                    updated = c.rowcount
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot update reference.")
        if not updated:
            return Failure(message="Reference not found.")
        return self.get_reference(refID=refID)

    def reference_is_deleted(self, refID) -> Success[None] | Failure:
        """Deletes only the reference. Associated sections are left untouched."""
        if not REFERENCESDB.exists():
            return Failure(message=self.DB_MISSING_MESSAGE)
        try:
            refID = int(refID)
            with contextlib.closing(sqlite3.connect(REFERENCESDB)) as conn:
                with contextlib.closing(conn.cursor()) as c:
                    c.execute('DELETE FROM "references" WHERE id=(?)', (refID,))
                    deleted = c.rowcount
                    conn.commit()
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot delete reference.")
        if not deleted:
            return Failure(message="Reference not found.")
        return Success(data=None)
