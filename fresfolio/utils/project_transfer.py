import contextlib
import json
import os
import re
import shutil
import sqlite3
import uuid
from pathlib import Path, PurePosixPath

from fresfolio.utils import tools
from fresfolio.utils.tools import Success, Failure
from fresfolio.utils.classes import RefsUtils, APPDB, REFERENCESDB, REFERENCES_TABLE_SCHEMA

PROJECT_DB_NAME = "project.db"
REFERENCES_DB_NAME = "fresfolio_references.db"
SECTIONS_DIR_NAME = "sections"

# Entries of the project directory that are handled by the export itself.
RESERVED_NAMES = {
    SECTIONS_DIR_NAME,
    PROJECT_DB_NAME,
    f"{PROJECT_DB_NAME}-journal",
    f"{PROJECT_DB_NAME}-wal",
    f"{PROJECT_DB_NAME}-shm",
    REFERENCES_DB_NAME,
}
REQUIRED_TABLES = {"notebooks", "chapters", "sections", "chapters_sections_links"}


def _connect_read_only(path:Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)


class ProjectTransferUtils(RefsUtils):
    """Exports selected parts of a project and imports exported projects."""

    _CITE_REGEX = re.compile(r'\\cite\{([^{}]*)\}')
    _INLINE_CODE_SPLIT = re.compile(r'(`[^`]*`)')

    # ---------- directory browser ----------

    def list_directories(self, path) -> Success[dict] | Failure:
        """Returns the subdirectories of path (home directory if path is empty)."""
        raw = str(path or "").strip()
        try:
            directory = Path(raw).expanduser() if raw else Path.home()
            if not directory.is_absolute():
                return Failure(message="Enter a full path.")
            directory = directory.resolve()
            if not directory.is_dir():
                return Failure(message=f"'{directory}' is not a directory.")
            directories = []
            with os.scandir(directory) as entries:
                for entry in entries:
                    if entry.name.startswith("."):
                        continue
                    try:
                        if not entry.is_dir():
                            continue
                        is_project = Path(entry.path).joinpath(PROJECT_DB_NAME).is_file()
                    except OSError:
                        continue
                    directories.append({
                        "name": entry.name,
                        "path": str(directory.joinpath(entry.name)),
                        "is_project": is_project
                    })
            directories.sort(key=lambda d: d["name"].lower())
            return Success(data={
                "path": str(directory),
                "parent": str(directory.parent) if directory.parent != directory else None,
                "is_project": directory.joinpath(PROJECT_DB_NAME).is_file(),
                "directories": directories
            })
        except PermissionError:
            return Failure(message="You do not have permission to open this directory.")
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot open directory.")

    # ---------- export ----------

    def _build_notebooks_tree(self, projectDB:Path) -> list:
        with contextlib.closing(_connect_read_only(projectDB)) as conn:
            notebooks = conn.execute("SELECT id, notebook FROM notebooks").fetchall()
            chapters = conn.execute("SELECT id, chapter, notebookID FROM chapters").fetchall()
            links = conn.execute("""
                SELECT l.chapterID, s.id, s.section
                FROM chapters_sections_links l
                JOIN sections s ON s.id = l.sectionID
                ORDER BY l.id
            """).fetchall()

        sectionsPerChapter = {}
        for chapterID, sectionID, title in links:
            # Keyed by section ID, so that a section linked twice to a chapter appears once.
            sectionsPerChapter.setdefault(chapterID, {}).setdefault(sectionID, {
                "key": f"section:{chapterID}:{sectionID}",
                "label": title or "Untitled section",
                "type": "section",
                "refID": sectionID
            })

        chaptersPerNotebook = {}
        for chapterID, name, notebookID in sorted(chapters, key=lambda row: row[1] or ""):
            chaptersPerNotebook.setdefault(notebookID, []).append({
                "key": f"chapter:{chapterID}",
                "label": name or "Untitled chapter",
                "type": "chapter",
                "refID": chapterID,
                "children": list(sectionsPerChapter.get(chapterID, {}).values())
            })

        return [{
            "key": f"notebook:{notebookID}",
            "label": name or "Untitled notebook",
            "type": "notebook",
            "refID": notebookID,
            "children": chaptersPerNotebook.get(notebookID, [])
        } for notebookID, name in sorted(notebooks, key=lambda row: row[1] or "")]

    def _build_files_tree(self, directory:Path, root:Path) -> list:
        with os.scandir(directory) as scanned:
            entries = sorted(scanned, key=lambda e: (not e.is_dir(follow_symlinks=False), e.name.lower()))
        nodes = []
        for entry in entries:
            if directory == root and entry.name in RESERVED_NAMES:
                continue
            entryPath = Path(entry.path)
            node = {
                "key": f"path:{entryPath.relative_to(root).as_posix()}",
                "label": entry.name
            }
            # Symbolic links to directories are left out, since they can create endless loops.
            if entry.is_dir(follow_symlinks=False):
                node["type"] = "directory"
                try:
                    node["children"] = self._build_files_tree(entryPath, root)
                except PermissionError:
                    node["label"] += " (not readable)"
                    node["disabled"] = True
            elif entry.is_file():
                node["type"] = "file"
            else:
                continue
            nodes.append(node)
        return nodes

    def get_export_tree(self, projectID:str) -> Success[dict] | Failure:
        try:
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            if projectDirectory is None or not Path(projectDirectory).is_dir():
                return Failure(message="Project directory does not exist.")
            root = Path(projectDirectory)
            return Success(data={
                "notebooks": self._build_notebooks_tree(projectDB),
                "files": self._build_files_tree(root, root)
            })
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot load project contents.")

    @staticmethod
    def _parse_selection(keys:list) -> tuple:
        """Parses the keys of the selected tree leaves. Raises ValueError for an invalid key."""
        notebooks, chapters, links, paths = set(), set(), set(), []
        for key in keys:
            kind, _, value = str(key).partition(":")
            if kind == "notebook":
                notebooks.add(int(value))
            elif kind == "chapter":
                chapters.add(int(value))
            elif kind == "section":
                chapterID, sectionID = value.split(":")
                links.add((int(chapterID), int(sectionID)))
            elif kind == "path":
                parts = PurePosixPath(value).parts
                if not parts or value.startswith("/") or ".." in parts or parts[0] in RESERVED_NAMES:
                    raise ValueError(f"Invalid path '{value}'")
                paths.append(parts)
            else:
                raise ValueError(f"Invalid selection '{key}'")
        return notebooks, chapters, links, paths

    @staticmethod
    def _export_project_db(sourceDB:Path, targetDB:Path, notebooks:set, chapters:set, links:set) -> list:
        """Creates a copy of the project database with the selection only. Returns the exported contents."""
        with contextlib.closing(_connect_read_only(sourceDB)) as source:
            with contextlib.closing(sqlite3.connect(targetDB)) as target:
                source.backup(target)

        with contextlib.closing(sqlite3.connect(targetDB)) as conn:
            with contextlib.closing(conn.cursor()) as c:
                c.execute("CREATE TEMP TABLE keep_notebooks(id INTEGER)")
                c.execute("CREATE TEMP TABLE keep_chapters(id INTEGER)")
                c.execute("CREATE TEMP TABLE keep_links(chapterID INTEGER, sectionID INTEGER)")
                c.executemany("INSERT INTO keep_notebooks VALUES (?)", [(i,) for i in notebooks])
                c.executemany("INSERT INTO keep_chapters VALUES (?)", [(i,) for i in chapters])
                c.executemany("INSERT INTO keep_links VALUES (?,?)", list(links))

                # The parents of every selected item are always exported.
                c.execute("INSERT INTO keep_chapters SELECT chapterID FROM keep_links")
                c.execute("""
                    INSERT INTO keep_notebooks
                    SELECT notebookID FROM chapters
                    WHERE notebookID IS NOT NULL AND id IN (SELECT id FROM keep_chapters)
                """)

                c.execute("DELETE FROM notebooks WHERE id NOT IN (SELECT id FROM keep_notebooks)")
                c.execute("DELETE FROM chapters WHERE id NOT IN (SELECT id FROM keep_chapters)")
                c.execute("DELETE FROM sections WHERE id NOT IN (SELECT sectionID FROM keep_links)")
                c.execute("""
                    DELETE FROM chapters_sections_links
                    WHERE NOT EXISTS (
                        SELECT 1 FROM keep_links k
                        WHERE k.chapterID = chapters_sections_links.chapterID
                        AND k.sectionID = chapters_sections_links.sectionID
                    )
                """)
                c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ai_chat_order'")
                if c.fetchone():
                    c.execute("DELETE FROM ai_chat_order WHERE sectionID NOT IN (SELECT id FROM sections)")
                conn.commit()
                # Without VACUUM the content of the deleted sections would remain in the file.
                c.execute("VACUUM")
                c.execute("SELECT content FROM sections")
                return [row[0] or "" for row in c.fetchall()]

    def _export_references(self, contents:list, targetDB:Path, projectID:str, sectionsIDs:set) -> list:
        """Exports the references cited in contents. Returns the cited names that were not found."""
        refnames = set()
        for content in contents:
            for match in self._CITE_REGEX.finditer(content):
                refnames.update(key.strip() for key in match.group(1).split(",") if key.strip())
        if not refnames:
            return []
        refnames = sorted(refnames)
        if not REFERENCESDB.exists():
            return refnames

        cols = ",".join(self.COLS)
        rows = []
        with contextlib.closing(_connect_read_only(REFERENCESDB)) as conn:
            # Chunk to stay below SQLite's limit of host parameters.
            for start in range(0, len(refnames), 500):
                chunk = refnames[start:start + 500]
                placeholders = ",".join("?" for _ in chunk)
                rows.extend(conn.execute(
                    f'SELECT {cols} FROM "references" WHERE refname IN ({placeholders})', chunk
                ).fetchall())
        if not rows:
            return refnames

        refs = [dict(zip(self.COLS, row)) for row in rows]
        for ref in refs:
            # Links to other projects or to sections that are not exported are meaningless elsewhere.
            linked = []
            if ref["project"] == projectID:
                linked = [sID for sID in json.loads(ref["sections"] or "[]") if sID in sectionsIDs]
            else:
                ref["project"] = None
            ref["sections"] = json.dumps(linked)

        with contextlib.closing(sqlite3.connect(targetDB)) as conn:
            conn.execute(REFERENCES_TABLE_SCHEMA)
            placeholders = ",".join("?" for _ in self.COLS)
            conn.executemany(
                f'INSERT INTO "references" ({cols}) VALUES ({placeholders})',
                [tuple(ref[col] for col in self.COLS) for ref in refs]
            )
            conn.commit()
        found = {ref["refname"] for ref in refs}
        return [name for name in refnames if name not in found]

    def project_is_exported(self, projectID:str, destination, selection, include_section_files:bool=True) -> Success[dict] | Failure:
        """
        Exports the selected tree leaves to destination/[project name].
        The export is prepared in a temporary directory, so a failed export leaves nothing behind.
        """
        if not isinstance(selection, list) or not selection:
            return Failure(message="Nothing has been selected for export.")
        try:
            notebooks, chapters, links, paths = self._parse_selection(selection)
        except ValueError:
            tools.log_traceback()
            return Failure(message="Invalid selection.")

        destination = str(destination or "").strip()
        if not destination:
            return Failure(message="Select a directory for the export.")

        tmpDir = None
        try:
            projectName = tools.get_project_name_based_on_id(projectID)
            projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
            if not projectName or not Path(projectDirectory).is_dir():
                return Failure(message="Project directory does not exist.")
            projectDirectory = Path(projectDirectory).resolve()

            destination = Path(destination).expanduser().resolve()
            if not destination.is_dir():
                return Failure(message=f"'{destination}' is not a directory.")
            if destination.is_relative_to(projectDirectory):
                return Failure(message="Cannot export a project inside its own directory.")
            targetDir = destination.joinpath(projectName)
            if targetDir.exists():
                return Failure(message=f"'{targetDir}' already exists. Project was not exported.")

            newTmpDir = destination.joinpath(f".{projectName}.{uuid.uuid4().hex}.tmp")
            newTmpDir.mkdir()
            tmpDir = newTmpDir
            tmpSections = tmpDir.joinpath(SECTIONS_DIR_NAME)
            tmpSections.mkdir()

            sectionsIDs = {sectionID for _, sectionID in links}
            contents = self._export_project_db(projectDB, tmpDir.joinpath(PROJECT_DB_NAME), notebooks, chapters, links)
            missing = self._export_references(contents, tmpDir.joinpath(REFERENCES_DB_NAME), projectID, sectionsIDs)

            if include_section_files:
                for sectionID in sectionsIDs:
                    sectionDir = projectDirectory.joinpath(SECTIONS_DIR_NAME, str(sectionID))
                    if sectionDir.is_dir():
                        shutil.copytree(sectionDir, tmpSections.joinpath(str(sectionID)), ignore_dangling_symlinks=True)

            for parts in paths:
                source = projectDirectory.joinpath(*parts)
                target = tmpDir.joinpath(*parts)
                if source.is_dir():
                    # Only empty directories are leaves of the tree.
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, target)

            tmpDir.rename(targetDir)
            tmpDir = None
            return Success(data={"path": str(targetDir), "missing_references": missing})
        except Exception as error:
            tools.log_traceback()
            return Failure(message=f"Cannot export project: {error}")
        finally:
            if tmpDir is not None:
                shutil.rmtree(tmpDir, ignore_errors=True)

    # ---------- import ----------

    def _merge_references(self, cursor, sourceDB:Path, projectID:str) -> tuple:
        """
        Adds the references of sourceDB whose DOI is not stored yet.
        Returns (added, skipped, renames). renames maps exported names to the names used
        in the local database, for references stored under a different name.
        """
        with contextlib.closing(_connect_read_only(sourceDB)) as source:
            rows = source.execute(f'SELECT {",".join(self.COLS)} FROM "references" ORDER BY id').fetchall()
        added, skipped, renames = 0, 0, {}
        for row in rows:
            ref = dict(zip(self.COLS, row))
            doi = self.normalize_doi(ref["doi"])
            cursor.execute('SELECT refname FROM "references" WHERE doi=(?)', (doi,))
            existing = cursor.fetchone()
            if existing is not None:
                refname = existing[0]
                skipped += 1
            else:
                refname = self._unique_refname(cursor, ref["refname"])
                bibtex = ref["bibtex"]
                if refname != ref["refname"]:
                    # The key of the BibTeX entry must match refname.
                    header = self._BIBTEX_HEADER.search(bibtex)
                    if header is not None:
                        bibtex = bibtex[:header.start(2)] + refname + bibtex[header.end(2):]
                linked = bool(ref["project"])
                cursor.execute("""
                    INSERT INTO "references"
                    (doi, refname, title, authors, year, keywords, project, sections, bibtex)
                    VALUES (?,?,?,?,?,?,?,?,?)
                """, (
                    doi, refname, ref["title"], ref["authors"], ref["year"], ref["keywords"],
                    projectID if linked else None,
                    ref["sections"] if linked else json.dumps([]),
                    bibtex
                ))
                added += 1
            if refname != ref["refname"]:
                renames[ref["refname"]] = refname
        return added, skipped, renames

    def _rename_citations_in_line(self, line:str, renames:dict) -> str:
        if "\\cite" not in line:
            return line

        def rename_key(match):
            text = match.group(0)
            key = text.strip()
            return text.replace(key, renames[key]) if key in renames else text

        def rename_markup(match):
            return "\\cite{" + re.sub(r'[^,]+', rename_key, match.group(1)) + "}"

        parts = self._INLINE_CODE_SPLIT.split(line)  # odd indexes hold inline code
        return "".join(
            part if idx % 2 else self._CITE_REGEX.sub(rename_markup, part)
            for idx, part in enumerate(parts)
        )

    def _rename_citations(self, conn, renames:dict) -> None:
        rows = conn.execute("SELECT id, content FROM sections WHERE content LIKE (?)", ("%\\cite{%",)).fetchall()
        for sectionID, content in rows:
            renamed = "\n".join(self._rename_citations_in_line(line, renames) for line in content.split("\n"))
            if renamed != content:
                conn.execute("UPDATE sections SET content=(?) WHERE id=(?)", (renamed, sectionID))

    @staticmethod
    def _unregister_project(projectID:str) -> None:
        with contextlib.closing(sqlite3.connect(APPDB)) as conn:
            conn.execute("DELETE FROM projects WHERE uuid=(?)", (projectID,))
            conn.commit()

    def project_directory_is_imported(self, directory) -> Success[str] | Failure:
        """
        Registers directory as a project, without moving it, and integrates its exported
        references if there are any. Returns the project name.
        """
        raw = str(directory or "").strip()
        if not raw:
            return Failure(message="Select the directory of the project.")
        try:
            projectPath = Path(raw).expanduser().resolve()
            if not projectPath.is_dir():
                return Failure(message=f"'{raw}' is not a directory.")
            projectName = projectPath.name
            if not projectName:
                return Failure(message="This directory cannot be imported as a project.")
            if " " in projectName:
                return Failure(message=f"Whitespaces are not allowed in project names. Cannot import directory '{projectName}'.")
            projectDB = projectPath.joinpath(PROJECT_DB_NAME)
            if not projectDB.is_file():
                return Failure(message=f"Project database '{PROJECT_DB_NAME}' not found in directory '{projectName}'.")
            with contextlib.closing(_connect_read_only(projectDB)) as conn:
                tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not REQUIRED_TABLES <= tables:
                return Failure(message=f"'{PROJECT_DB_NAME}' is not a valid fresfolio project database.")

            exists = self.project_exists(projectName)
            if not exists.ok:
                return exists
            if exists.data:
                return Failure(message=f"Project name '{projectName}' already exists. Rename directory and try again.")

            projectID = tools.generate_uuid()
            message = "Project has been imported."
            exportedRefs = projectPath.joinpath(REFERENCES_DB_NAME)
            # Nothing is committed until every step has succeeded.
            with contextlib.closing(sqlite3.connect(REFERENCESDB)) as refsConn:
                with contextlib.closing(sqlite3.connect(projectDB)) as projectConn:
                    refsConn.execute(REFERENCES_TABLE_SCHEMA)
                    if exportedRefs.is_file():
                        with contextlib.closing(refsConn.cursor()) as c:
                            added, skipped, renames = self._merge_references(c, exportedRefs, projectID)
                        if renames:
                            self._rename_citations(projectConn, renames)
                        message += f" References added: {added}, already stored: {skipped}."

                    registered = self.project_is_imported(projectName, str(projectPath), projectID)
                    if not registered.ok:
                        return registered
                    try:
                        projectConn.commit()
                        refsConn.commit()
                    except Exception:
                        self._unregister_project(projectID)
                        raise
            return Success(data=projectName, message=message)
        except Exception:
            tools.log_traceback()
            return Failure(message="Cannot import project.")
