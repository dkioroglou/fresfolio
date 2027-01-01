import os
import traceback
from flask import Blueprint, jsonify, request, send_from_directory, Response
from pathlib import Path
import re
from platform import system
import subprocess
import json
from datetime import datetime
from fresfolio.utils import tools
from fresfolio.utils.classes import ProjectsUtils, AiUtils, RefsUtils, InstructionsUtils
from fresfolio.utils.project_transfer import ProjectTransferUtils
from operator import itemgetter

extras_installed = tools.has_extras()
if extras_installed:
    import pyarrow as pa

apiroutes = Blueprint('apiroutes', __name__)
PUTL = ProjectsUtils()
AIUTL = AiUtils()
REFUTL = RefsUtils()
INSTUTL = InstructionsUtils()
TRANSFERUTL = ProjectTransferUtils()
OSname = system().lower()


def _parse_sections_order(sectionsOrderText:str) -> list:
    """Parses lines like 'ID-title' or 'ID' into a list of unique section IDs, keeping their order."""
    sectionsIDs = []
    for section in sectionsOrderText.splitlines():
        try:
            if section:
                if "-" in section:
                    sectionsIDs.append(int(section.split("-")[0].strip()))
                else:
                    sectionsIDs.append(int(section.strip()))
        except Exception:
            continue
    return list(dict.fromkeys(sectionsIDs)) # Remove duplicates and keep order


# APP RELATED ROUTES
#========================
@apiroutes.route('/api/make-init-checks', methods=['POST'])
def app_api_make_init_checks():
    checks = {}
    try:
        checks['ai_api_key_found'] = tools.get_app_setting("ai_api_key") is not None
        checks['extras_installed'] = extras_installed
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400
    return jsonify(checks)

@apiroutes.route('/api/check-app-setting-is-set', methods=['POST'])
def app_api_check_app_setting_is_set():
    try:
        data = request.get_json()
        setting = data['setting']
        if tools.get_app_setting(setting) is None:
            return jsonify({"is_setting_set": False})
        return jsonify({"is_setting_set": True})
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

# PROJECTS RELATED ROUTES
#========================
@apiroutes.route('/api/create-project', methods=['POST'])
def app_api_create_project():
    try:
        data = request.get_json()
        projectName = data['projectName']
        projectDescription = data['projectDescription']
        exists = PUTL.project_exists(projectName)
        if not exists.ok:
            return exists.message, 400
        if exists.data:
            return "Project exists.", 400
        created = PUTL.project_is_created(projectName, projectDescription)
        if not created.ok:
            return created.message, 400
        return "", 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/get-projects', methods=['POST'])
def app_api_fetch_projects():
    result = PUTL.get_projects()
    if not result.ok:
        return result.message, 400
    return jsonify(result.data)

@apiroutes.route('/api/get-notebooks', methods=['POST'])
def app_api_get_notebooks():
    data = request.get_json()
    projectID = data['projectID']
    try:
        result = PUTL.get_notebooks_and_chapters_for_project(projectID)
    except Exception:
        tools.log_traceback()
        return "", 400
    if not result.ok:
        return result.message, 400
    return jsonify(result.data)

@apiroutes.route('/api/create-notebook', methods=['POST'])
def app_api_create_notebook():
    try:
        data = request.get_json()
        projectID = data['projectID']
        notebookName = data['notebook']
        exists = PUTL.notebook_exists(projectID, notebookName)
        if not exists.ok:
            return exists.message, 400
        if exists.data:
            return "Notebook exists", 400
        created = PUTL.notebook_is_created(projectID, notebookName)
        if not created.ok:
            return created.message, 400
        return "", 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/create-chapter', methods=['POST'])
def app_api_create_chapter():
    try:
        data = request.get_json()
        projectID = data['projectID']
        notebookID = data['notebookID']
        chapterName = data['chapterName']
        exists = PUTL.chapter_exists(projectID, notebookID, chapterName)
        if not exists.ok:
            return exists.message, 400
        if exists.data:
            return "Chapter exists in notebook.", 400
        created = PUTL.chapter_is_created(projectID, notebookID, chapterName)
        if not created.ok:
            return created.message, 400
        return "", 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/set-notebook-name', methods=['POST'])
def app_api_set_notebook_name():
    try:
        data = request.get_json()
        projectID = data['projectID']
        notebookID = data['notebookID']
        newNotebookName = data['newNotebookName']
        exists = PUTL.notebook_exists(projectID, newNotebookName)
        if not exists.ok:
            return exists.message, 400
        if exists.data:
            return "Notebook name exists", 400
        result = PUTL.notebook_name_is_set(projectID, notebookID, newNotebookName)
        if not result.ok:
            return result.message, 400
        return "", 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/set-chapter-name', methods=['POST'])
def app_api_set_chapter_name():
    try:
        data = request.get_json()
        projectID = data['projectID']
        notebookID = data['notebookID']
        chapterID = data['chapterID']
        newChapterName = data['newChapterName']
        exists = PUTL.chapter_exists(projectID, notebookID, newChapterName)
        if not exists.ok:
            return exists.message, 400
        if exists.data:
            return "Chapter name exists.", 400
        result = PUTL.chapter_name_is_set(projectID, chapterID, newChapterName)
        if not result.ok:
            return result.message, 400
        return "", 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/get-chapter-sections', methods=['POST'])
def app_api_get_chapter_sections():
    try:
        data = request.get_json()
        projectID = data['projectID']
        chapterID = data['chapterID']
        result = PUTL.get_chapter_sections(projectID, chapterID)
        if not result.ok:
            return result.message, 400
        return jsonify(result.data)
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/get-chat-sections', methods=['POST'])
def app_api_get_chat_sections():
    try:
        data = request.get_json()
        projectID = data['projectID']
        result = AIUTL.get_chat_sections(projectID)
        if not result.ok:
            return result.message, 400
        return jsonify(result.data)
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/create-section', methods=['POST'])
def app_api_create_section():
    try:
        data = request.get_json()
        projectID = data['projectID']
        chapterID = data['chapterID']
        created = PUTL.create_section_in_db(projectID, chapterID)
        if not created.ok:
            return created.message, 400
        rendered = PUTL.get_section_content_rendered(projectID, created.data)
        if not rendered.ok:
            return rendered.message, 400
        return jsonify({"sectionData": rendered.data}), 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/set-section-title', methods=['POST'])
def app_api_set_section_title():
    try:
        data = request.get_json()
        projectID = data['projectID']
        sectionID = data['sectionID']
        newSectionTitle = data['newSectionTitle']
        result = PUTL.section_title_is_set(projectID, sectionID, newSectionTitle)
        if not result.ok:
            return result.message, 400
        return "", 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/get-section-raw-content', methods=['POST'])
def app_api_get_section_raw_content():
    try:
        data = request.get_json()
        projectID = data['projectID']
        sectionID = data['sectionID']
        result = PUTL.get_section_raw_content(projectID, sectionID)
        if not result.ok:
            return result.message, 400
        sectionRawContent = result.data
        if data.get('keepNewLine', False):
            if data['keepNewLine'] == 1:
                return jsonify({"sectionRawContent":sectionRawContent}), 200
        return jsonify({"sectionRawContent":sectionRawContent.replace("\n", "<br>")}), 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/set-section-content', methods=['POST'])
def app_api_set_section_content():
    try:
        data = request.get_json()
        projectID = data['projectID']
        sectionID = data['sectionID']
        newSectionContent = data['newSectionContent']
        # This is a fix for the extra newline Quasar editor sometimes adds.
        newSectionContent = re.sub(r'\n{3,}', '\n\n', newSectionContent)
        saved = PUTL.section_content_is_set(projectID, sectionID, newSectionContent)
        if not saved.ok:
            return saved.message, 400
        rendered = PUTL.get_section_content_rendered(projectID, sectionID)
        if not rendered.ok:
            return rendered.message, 400
        return jsonify({"sectionData": rendered.data}), 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/update-section-content', methods=['POST'])
def app_api_update_section_content():
    try:
        data = request.get_json()
        projectID = data['projectID']
        sectionID = data['sectionID']
        rendered = PUTL.get_section_content_rendered(projectID, sectionID)
        if not rendered.ok:
            return rendered.message, 400
        return jsonify({"sectionData": rendered.data}), 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/create-section-directory', methods=['POST'])
def app_api_create_section_directory():
    try:
        data = request.get_json()
        projectID = data['projectID']
        sectionID = data['sectionID']
        result = PUTL.section_directory_is_created(projectID, sectionID)
        if not result.ok:
            return result.message, 400
        return "", 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/get-sections-for-search', methods=['POST'])
def app_api_get_sections_for_search():
    try:
        data = request.get_json()
        projectID = data['projectID']
        query = data['query']

        searchResult = PUTL.get_sections_IDs_based_on_search_bar_query(projectID, query)
        if not searchResult.ok:
            return searchResult.message, 400
        sectionsIDsPerProject = searchResult.data
        if not sectionsIDsPerProject:
            return "Search query matched no sections.", 400
        sectionsRendered = []
        for projectID in sectionsIDsPerProject:
            sectionsIDs = sectionsIDsPerProject[projectID]
            for sectionID in sectionsIDs:
                rendered = PUTL.get_section_content_rendered(projectID, sectionID)
                if rendered.ok:
                    sectionsRendered.append(rendered.data)
        if sectionsRendered:
            return jsonify(sectionsRendered), 200
        return "Search query matched no sections.", 400
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/delete-section', methods=['POST'])
def app_api_delete_section():
    try:
        data = request.get_json()
        projectID = data['projectID']
        sectionID = data['sectionID']
        dirExists = PUTL.section_directory_exists(projectID, sectionID)
        if not dirExists.ok:
            return dirExists.message, 400
        sectionDirDeleted = True
        if dirExists.data:
            sectionDirDeleted = PUTL.section_directory_is_deleted(projectID, sectionID).ok

        dbExists = PUTL.section_in_db_exists(projectID, sectionID)
        if not dbExists.ok:
            return dbExists.message, 400
        sectionInDBDeleted = True
        if dbExists.data:
            sectionInDBDeleted = PUTL.section_in_db_is_deleted(projectID, sectionID).ok
        
        if sectionDirDeleted and sectionInDBDeleted:
            return "", 200
        return "Cannot delete section.", 400
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/delete-notebook', methods=['POST'])
def app_api_delete_notebook():
    try:
        data = request.get_json()
        projectID = data['projectID']
        notebookID = data['notebookID']
        sectionsFate = data['sections-fate']

        result = PUTL.notebook_is_deleted(projectID, notebookID, keep_sections=(sectionsFate=="keep-sections"))
        if not result.ok:
            return result.message, 400
        return "", 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/delete-chapter', methods=['POST'])
def app_api_delete_chapter():
    try:
        data = request.get_json()
        projectID = data['projectID']
        chapterID = data['chapterID']
        sectionsFate = data['sections-fate']

        result = PUTL.chapter_is_deleted(projectID, chapterID, keep_sections=(sectionsFate=="keep-sections"))
        if not result.ok:
            return result.message, 400
        return "", 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/set-project-description', methods=['POST'])
def app_api_set_project_description():
    try:
        data = request.get_json()
        projectID = data['projectID']
        newProjectDescription = data['newProjectDescription']
        result = PUTL.project_description_is_set(projectID, newProjectDescription)
        if not result.ok:
            return result.message, 400
        return "", 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/set-project-name', methods=['POST'])
def app_api_set_project_name():
    try:
        data = request.get_json()
        projectID = data['projectID']
        newProjectName = data['newProjectName']
        exists = PUTL.project_exists(newProjectName)
        if not exists.ok:
            return exists.message, 400
        if exists.data:
            return "Project name exists.", 400
        result = PUTL.project_name_is_set(projectID, newProjectName)
        if not result.ok:
            return result.message, 400
        return "", 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/delete-project', methods=['POST'])
def app_api_delete_project():
    try:
        data = request.get_json()
        projectID = data['projectID']
        result = PUTL.project_is_deleted(projectID)
        if not result.ok:
            return result.message, 400
        return "", 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/set-sections-tags', methods=['POST'])
def app_api_set_section_tags():
    try:
        data = request.get_json()
        projectID = data['projectID']
        sectionID = data['sectionID']
        sectionTags = data['sectionTags']
        result = PUTL.section_tags_is_set(projectID, sectionID, sectionTags)
        if not result.ok:
            return result.message, 400
        return "", 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/set-chapter-sections-order', methods=['POST'])
def app_api_set_chapter_sections_order():
    try:
        data = request.get_json()
        projectID = data['projectID']
        chapterID = data['chapterID']
        sectionsIDs = _parse_sections_order(data['sectionsOrder'])
        existResult = PUTL.check_which_section_IDs_exist_in_db(projectID, sectionsIDs)
        if not existResult.ok:
            return existResult.message, 400
        sectionsIDs = [sID for sID in sectionsIDs if sID in existResult.data]
        unlinked = PUTL.chapter_links_are_deleted(projectID, chapterID)
        if not unlinked.ok:
            return unlinked.message, 400
        if sectionsIDs:
            linked = PUTL.chapter_sections_links_are_created(projectID, chapterID, sectionsIDs)
            if not linked.ok:
                return linked.message, 400
        return "", 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/set-chat-sections-order', methods=['POST'])
def app_api_set_chat_sections_order():
    try:
        data = request.get_json()
        projectID = data['projectID']
        sectionsIDs = _parse_sections_order(data['sectionsOrder'])
        ignored = []
        if sectionsIDs:
            existResult = PUTL.check_which_section_IDs_exist_in_db(projectID, sectionsIDs)
            if not existResult.ok:
                return existResult.message, 400
            existing = set(existResult.data)
            ignored = [sID for sID in sectionsIDs if sID not in existing]
            sectionsIDs = [sID for sID in sectionsIDs if sID in existing]
        result = AIUTL.chat_sections_order_is_set(projectID, sectionsIDs)
        if not result.ok:
            return result.message, 400
        return jsonify({"ignored": ignored}), 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/get-omilayers', methods=['POST'])
def app_api_get_omilayers():
    try:
        data = request.get_json()
        projectID = data['projectID']
        DBpath = data['DBpath']
        layers = tools.get_omilayers(projectID, DBpath)
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400
    return jsonify(layers)

@apiroutes.route('/api/get-data-for-omilayer', methods=['POST'])
def app_api_get_data_for_omilayer():
    try:
        data = request.get_json()
        projectID = data['projectID']
        DBpath = data['DBpath']
        layerName = data['layer']
        nrows = data['nrows']
        result = PUTL.get_data_for_omilayer(projectID, DBpath, layerName, nrows)
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400
    if not result.ok:
        # Same payload shape as before for a layer that cannot be loaded.
        return jsonify({"columns":[], "rows":[], "layerInfo":result.message})
    return jsonify(result.data)

@apiroutes.route('/api/get-section-directory-tree', methods=['POST'])
def app_api_get_section_directory_tree():
    try:
        data = request.get_json()
        projectID = data['projectID']
        sectionID = data['sectionID']
        result = PUTL.get_section_directory_tree(projectID, sectionID)
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400
    if not result.ok:
        return result.message, 400
    return jsonify(result.data)



# EXPORT / IMPORT RELATED ROUTES
# ==============================
@apiroutes.route('/api/list-directories', methods=['POST'])
def app_api_list_directories():
    try:
        data = request.get_json() or {}
        result = TRANSFERUTL.list_directories(data.get('path'))
        if not result.ok:
            return result.message, 400
        return jsonify(result.data), 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/get-project-export-tree', methods=['POST'])
def app_api_get_project_export_tree():
    try:
        data = request.get_json()
        result = TRANSFERUTL.get_export_tree(data['projectID'])
        if not result.ok:
            return result.message, 400
        return jsonify(result.data), 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/export-project', methods=['POST'])
def app_api_export_project():
    try:
        data = request.get_json()
        result = TRANSFERUTL.project_is_exported(
            projectID=data['projectID'],
            destination=data.get('destination'),
            selection=data.get('selection'),
            include_section_files=bool(data.get('includeSectionFiles', True))
        )
        if not result.ok:
            return result.message, 400
        return jsonify(result.data), 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/import-project', methods=['POST'])
def app_api_import_project():
    try:
        data = request.get_json() or {}
        result = TRANSFERUTL.project_directory_is_imported(data.get('path'))
        if not result.ok:
            return result.message, 400
        return jsonify({"projectName": result.data, "message": result.message}), 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400


# REFERENCES RELATED ROUTES
# =========================
@apiroutes.route('/api/add-reference', methods=['POST'])
def app_api_add_reference():
    try:
        data = request.get_json() or {}
        result = REFUTL.reference_is_added(
            doi=data.get('doi', ''),
            keywords=data.get('keywords', ''),
            projectID=data.get('projectID'),
            sections=data.get('sections', '')
        )
        if not result.ok:
            return result.message, 400
        return jsonify({"reference": result.data, "message": result.message or ""}), 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/search-references', methods=['POST'])
def app_api_search_references():
    try:
        data = request.get_json() or {}
        result = REFUTL.search_references(
            query=data.get('query') or "",
            order=data.get('order', 'desc')
        )
        if not result.ok:
            return result.message, 400
        return jsonify(result.data), 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/get-reference', methods=['POST'])
def app_api_get_reference():
    try:
        data = request.get_json() or {}
        result = REFUTL.get_reference(refname=data.get('refname'), refID=data.get('id'))
        if not result.ok:
            return result.message, 400
        return jsonify(result.data), 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/update-reference', methods=['POST'])
def app_api_update_reference():
    try:
        data = request.get_json() or {}
        result = REFUTL.reference_is_updated(
            refID=data.get('id'),
            keywords=data.get('keywords', ''),
            projectID=data.get('projectID'),
            sections=data.get('sections', '')
        )
        if not result.ok:
            return result.message, 400
        return jsonify(result.data), 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400

@apiroutes.route('/api/delete-reference', methods=['POST'])
def app_api_delete_reference():
    try:
        data = request.get_json() or {}
        result = REFUTL.reference_is_deleted(data.get('id'))
        if not result.ok:
            return result.message, 400
        return "", 200
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400


# FILES RELATED ROUTES
# ====================
@apiroutes.route('/api/files/<projectid>/<path:filename>', methods=['GET'])
def get_filepath(projectid, filename):
    projectDir, projectDB = tools.get_paths_for_project_dir_and_db(projectid)
    filePath = Path(projectDir).joinpath(filename)


    fileExtention = Path(filePath).suffix
    docExtensions = ['.docx', 
                     '.doc', 
                     '.xls', 
                     '.xlsx',
                     '.ppt',
                     '.pptx'
                     ]

    flatExtensions = [
                     '.csv',
                     '.tsv',
                     '.txt',
                     '.md',
                     '.py',
                     '.sh',
                     '.R',
                     '.Rscript',
                     '.json',
                     '.tex'
                    ]

    if not filePath.exists() and fileExtention not in flatExtensions:
        return f"File {filePath} does not exist.", 400

    if fileExtention in docExtensions:
        if OSname == "windows":
            # "start" is a cmd.exe builtin and not a program, thus it cannot be run directly.
            try:
                os.startfile(filePath)
            except OSError:
                tools.log_traceback()
                return f"Cannot open file {filePath}.", 400
        else:
            fileViewer = {
                    "linux"  : "xdg-open",
                    "osx"    : "open",
                    "darwin" : "open"
                    }
            subprocess.run([fileViewer[OSname], filePath], capture_output=True, check=False, text=True)
        return '', 204 
    elif fileExtention in flatExtensions:
        if Path(filePath).exists():
            with open(filePath, 'r') as inf:
                fileContents = inf.read()
        else:
            fileContents = ""
        return jsonify({"fileContents":fileContents})
    dirPath = filePath.parent
    filename = filePath.name
    return send_from_directory(dirPath, filename)

@apiroutes.route('/api/upload-files-to-section', methods=['POST'])
def upload_files_to_section():
    projectID = request.form.get('projectID')
    sectionID = request.form.get('sectionID')
    projectDir, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
    sectionDir = Path(projectDir).joinpath(f"sections/{sectionID}")
    try:
        if not sectionDir.exists():
            sectionDir.mkdir(exist_ok=False)
        for k in request.files.keys():
            f = request.files[k]
            f.save(sectionDir.joinpath(f.filename))
    except Exception:
        tools.log_traceback()
        return '', 400
    return "", 200

@apiroutes.route('/api/create-new-omilayer', methods=['POST'])
def api_create_new_omilayer():
    try:
        data = request.get_json()
        projectID = data['projectID']
        dbPath = data['dbPath']
        layerName = data['layerName']
        layerDescription = data['layerDescription']
        columns = data['columns']

        exists = PUTL.omilayer_exists(projectID, dbPath, layerName)
        if not exists.ok:
            return exists.message, 400
        if exists.data:
            return "Omilayer already exists", 400

        created = PUTL.new_omilayer_is_created(projectID, dbPath, layerName, layerDescription, columns)
        if not created.ok:
            return created.message, 400
    except Exception:
        tools.log_traceback()
        return "Cannot create omilayer.", 400
    return "", 200

@apiroutes.route('/api/get-column-names-and-dtypes-for-omilayer', methods=['POST'])
def api_get_omilayer_column_names_and_dtypes():
    try:
        data = request.get_json()
        projectID = data['projectID']
        dbPath = data['dbPath']
        layerName = data['layerName']
        result = PUTL.get_column_names_and_dtypes_for_omilayer(projectID, dbPath, layerName)
        if not result.ok:
            return result.message, 400
        layerColumns = result.data
        if len(layerColumns) > 10:
            return "Layer has more than 10 columns", 400
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400
    return jsonify(layerColumns)

@apiroutes.route('/api/insert-data-to-omilayer', methods=['POST'])
def api_insert_data_to_omilayer():
    try:
        data = request.get_json()
        projectID = data['projectID']
        dbPath = data['dbPath']
        layerName = data['layerName']
        layerData = data['layerData']
        result = PUTL.data_are_inserted_to_omilayer(projectID, dbPath, layerName, layerData)
        if not result.ok:
            return result.message, 400
    except Exception:
        tools.log_traceback()
        return "Something went wrong", 400
    return "", 200

@apiroutes.route('/api/upload-file-to-omilayer', methods=['POST'])
def upload_file_to_omilayer():
    try:
        projectID = request.form.get('projectID')
        dbPath = request.form.get('dbPath')
        layerName = request.form.get('layerName')
        projectDir, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        uploaded_file = request.files['omilayerData']
        file_extension = Path(uploaded_file.filename).suffix

        if file_extension == '.xls' and not tools.is_module_installed("xlrd"):
            return "Python package 'xlrd' is not installed"

        if file_extension == '.xlsx' and not tools.is_module_installed("openpyxl"):
            return "Python package 'openpyxl' is not installed", 400

        result = PUTL.file_is_inserted_to_omilayer(projectID, dbPath, layerName, uploaded_file, file_extension)
        if not result.ok:
            return result.message, 400
    except Exception:
        tools.log_traceback()
        return 'Cannot insert file to omilayer.', 400
    return "", 200

@apiroutes.route('/api/set-omilayer-description', methods=['POST'])
def api_set_omilayer_description():
    try:
        data = request.get_json()
        projectID = data['projectID']
        dbPath = data['dbPath']
        layerName = data['layerName']
        layerInfo = data['layerInfo']
        result = PUTL.omilayer_description_is_set(projectID, dbPath, layerName, layerInfo)
        if not result.ok:
            return result.message, 400
    except Exception:
        tools.log_traceback()
        return 'Cannot set omilayer description.', 400
    return "", 200

@apiroutes.route('/api/delete-omilayer', methods=['POST'])
def api_delete_omilayer():
    try:
        data = request.get_json()
        projectID = data['projectID']
        dbPath = data['dbPath']
        layerName = data['layerName']
        result = PUTL.omilayer_is_deleted(projectID, dbPath, layerName)
        if not result.ok:
            return result.message, 400
    except Exception:
        tools.log_traceback()
        return 'Cannot delete layer', 400
    return "", 200

@apiroutes.route('/api/get-view-sections', methods=['POST'])
def app_api_get_view_sections():
    # try:
    data = request.get_json()['parsedArgs']
    projectName, *sectionsIDs = data
    try:
        projectID = tools.get_project_ID_based_on_name(projectName.strip())
    except Exception:
        tools.log_traceback()
        return 'Project does not exist', 400

    try:
        sectionsIDs = [int(x.strip()) for x in sectionsIDs]
    except Exception:
        tools.log_traceback()
        return 'Section IDs are not integers', 400

    try:
        renderedSections = []
        for sectionID in sectionsIDs:
            rendered = PUTL.get_section_content_rendered(projectID, sectionID)
            if not rendered.ok:
                return 'One or more section IDs not found.', 400
            renderedSections.append(rendered.data)
    except Exception:
        tools.log_traceback()
        return 'One or more section IDs not found.', 400
    
    return jsonify(renderedSections), 200

@apiroutes.route('/api/sections-to-pdf', methods=['POST'])
def app_api_sections_to_pdf():
    if not tools.is_typst_installed():
        return "Typst not installed", 400
    typstExecutable = tools.get_typst_path()
    try:
        data = request.get_json()
        projectID = data['projectID']
        sectionsIDs = data['sectionsIDs']
        notebookName = data['notebookName']
        chapterName = data['chapterName']
        renderPDFFlag = data['renderPDFFlag'] # 1 = render PDF or 0 = write .typ file

        projectInfo = tools.get_project_info(projectID, input_is_uuid=True)
        typst_preamble = Path(projectInfo['dirFullPath']).joinpath("typst.preamble")
        if typst_preamble.exists():
            with open(typst_preamble, 'r') as inf:
                pdfOptions = inf.read()
        else:
            pdfOptions = """
#set page(paper: "a4")
#set par(justify: true)
#show link: set text(fill: blue)
#set heading(numbering: "1.")
#show table.cell.where(y: 0): set text(weight: "bold")
#set table( 
    fill: (_, y) => if calc.odd(y) { rgb("#EAF2F5") }, 
    stroke: 1pt + rgb("#21222C")
)
#let tickedIcon = text(fill:rgb("#178236"), font: "DejaVu Sans", "\\u{2611}")
#let untickedIcon = text(font: "DejaVu Sans", "\\u{2610}")
#let errorIcon = text(fill:red, font: "DejaVu Sans", "\\u{2612}")
#let infoIcon = text(
  fill: blue,
  font: "DejaVu Sans", 
  size: 1.2em,
  baseline: 0.1em,
  "\\u{24d8}"
)
#set list(marker: ([•], [], []))
#import "@preview/mitex:0.2.4": *

"""
        pdf_content = [pdfOptions]
        for sectionID in sectionsIDs:
            renderedResult = PUTL.get_section_content_rendered(projectID, sectionID, render_type='pdf')
            if not renderedResult.ok:
                return 'Error creating PDF', 400
            sectionRenderedContainers = renderedResult.data
            pdf_content.append(f'= {sectionRenderedContainers["title"]}')
            for containerJSON in sectionRenderedContainers['content']:
                for contentJSON in containerJSON['content']:
                    if not contentJSON['text']:
                        continue
                    if contentJSON['type'] == "table":
                        tableJSON = contentJSON['text'][0]
                        contentText = f"""
                                        #figure(
                                            table(
                                                columns: {len(tableJSON['columns'])},
                                                stroke: none,
                                                table.hline(),
                                                table.header{''.join([f'[{col}]' for col in tableJSON['columns']])},
                                                table.hline(stroke: .5pt),
                                                {"\n  ".join([f"[{item}]," for row in tableJSON['rows'] for item in row])}
                                                table.hline(),
                                            ),
                                            caption: [{tableJSON['title']}]
                                        )
                                        """
                    elif contentJSON['type'] == 'figures':
                        for figJSON in contentJSON['text']:
                            if figJSON.get('url'):
                                # Typst cannot load images from the web, so a link is shown instead.
                                figURL = figJSON['url'].replace('\\', '\\\\').replace('"', '\\"')
                                contentText = f"""
                                                #figure(
                                                    link("{figURL}"),
                                                    kind: image,
                                                    caption: [{figJSON['caption']}],
                                                )
                                                """
                                pdf_content.append(contentText)
                            elif figJSON['file_exists'] == 1:
                                contentText = f"""
                                                #figure(
                                                    image("{figJSON['figure_path']}", width: 100%),
                                                    caption: [{figJSON['caption']}],
                                                )
                                                """
                                pdf_content.append(contentText)
                        continue
                    elif contentJSON['type'] == "files":
                        continue
                    elif contentJSON['type'] == "omitable":
                        continue
                    else:
                        contentText = contentJSON['text'][0] + "\n"
                    pdf_content.append(contentText)
        pdf_content = "\n".join(pdf_content)

        # Specify PDF output
        if len(sectionsIDs) == 1:
            sectionID = sectionsIDs[0]
            sectionFullPath = Path(projectInfo['dirFullPath']).joinpath(f"sections/{str(sectionID)}")
            sectionFullPath.mkdir(exist_ok=True)
            typst_out_filename = sectionFullPath.joinpath(f"typst_output_s{sectionID}")
        else:
            outDirFullPath = Path(projectInfo['dirFullPath']).joinpath("typst_pdf_renderings")
            outDirFullPath.mkdir(exist_ok=True)
            outfilename = f"{projectInfo['name']}_{notebookName.replace(' ', '_').lower()}_{chapterName.replace(' ', '_').lower()}"
            typst_out_filename = outDirFullPath.joinpath(outfilename)

        if renderPDFFlag == 1:
            typst_out_filename = typst_out_filename.with_suffix(".pdf")
            result = subprocess.run(
                                    [typstExecutable, "compile", "-", typst_out_filename, "--root", str(Path.home())],
                                    input=pdf_content,
                                    text=True,
                                    capture_output=True
            )

            if result.returncode == 0:
                return "", 200
            else:
                print(result.stderr)
                return 'Error creating PDF', 400
        else:
            typst_out_filename = typst_out_filename.with_suffix(".typ")
            with open(typst_out_filename, 'w') as outf:
                print(pdf_content, file=outf)

    except Exception:
        tools.log_traceback()
        return 'Error creating PDF', 400
    return "", 200

@apiroutes.route('/api/store-ace-editor-content', methods=['POST'])
def api_store_ace_editor_content():
    try:
        data = request.get_json()
        file_path = data['file_path']
        file_content = data['file_content']
        projectid, *rest = file_path.split("/")
        file_rel_path = "/".join(rest)
        projectDir, projectDB = tools.get_paths_for_project_dir_and_db(projectid)
        filePath = Path(projectDir).joinpath(file_rel_path)
        with open(filePath, 'w') as outf:
            print(file_content, file=outf)
    except Exception:
        tools.log_traceback()
        return 'Cannot store file content.', 400
    return "", 200

@apiroutes.route('/api/start-process', methods=['POST'])
def api_start_process():
    try:
        data = request.get_json()
        projectID = data['projectID']
        condaEnv = data['conda']
        workdir = data['workdir']
        command = data['script']

        executable, scriptName, *_ = command.split(" ")

        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        workdir_fullpath = Path(projectDirectory).joinpath(workdir)
        script_fullpath = workdir_fullpath.joinpath(scriptName)
        if not script_fullpath.exists():
            return 'Script does not exist', 400
        logDir = Path(projectDirectory).joinpath("processes_logs")
        logDir.mkdir(exist_ok=True)
        logFilename = f"{workdir.replace('/', '_')}_{scriptName}"
        logFilename_fullpath = logDir.joinpath(logFilename).with_suffix(".json")
        tools.run_and_log(
                script_cmd=command,
                conda_env=condaEnv,
                workdir=str(workdir_fullpath),
                log_file=str(logFilename_fullpath),
                process_name=logFilename
                )

    except Exception:
        tools.log_traceback()
        return 'Cannot start process', 400
    return "", 200

@apiroutes.route('/api/get-processes', methods=['POST'])
def api_get_processes():
    processesLogs = []
    try:
        data = request.get_json()
        projectID = data['projectID']
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        logDir = Path(projectDirectory).joinpath("processes_logs")
        if not logDir.exists():
            return [], 200
        for log_file in logDir.glob("*.json"):
            with open(log_file) as f:
                pJSON = json.load(f)
            if pJSON['status'] == 'running':
                processesLogs.append(pJSON['processName'])
    except Exception:
        tools.log_traceback()
        return 'Cannot load processes logs', 400
    return jsonify(processesLogs), 200

@apiroutes.route('/api/get-process-output', methods=['POST'])
def api_get_process_output():
    try:
        data = request.get_json()
        logFile = Path(data['logFile'])
        stdType = data["stdType"]
        if not logFile.exists():
            return "Log file does not exist", 400
        with open(logFile, 'r') as inf:
            logJSON = json.load(inf)
        if stdType not in logJSON:
            return "Output type not found in log file", 400
    except Exception:
        tools.log_traceback()
        return 'Cannot read log file', 400
    return jsonify({"log":logJSON[stdType]}), 200

@apiroutes.route('/api/get-project-duckdbs', methods=['POST'])
def api_get_project_duckdkb():
    try:
        data = request.get_json()
        projectID = data['projectID']
        projectDirectory, projectDB = tools.get_paths_for_project_dir_and_db(projectID)
        dbs = []
        for pathdb in Path(projectDirectory).rglob("*.duckdb"):
            pathdbRelPath = str(pathdb.relative_to(projectDirectory))
            dbs.append({"label":pathdbRelPath})
    except Exception:
        tools.log_traceback()
        return 'Cannot load project databases', 400
    return jsonify(dbs), 200

@apiroutes.route("/api/fetch-layer-data", methods=["POST"])
def api_fetch_layer_data():
    if not tools.is_module_installed('pyarrow'):
        return "pyarrow is not installed", 400
    try:
        data = request.get_json()
        projectID = data['projectID']
        DBpath = data['DBpath']
        layer = data['selectedLayer']
        query = data['sqlQuery']

        layerCols = query['cols'].strip()
        queryCondition = query['condition'].strip()

        exists = PUTL.omilayer_exists(projectID, DBpath, layer)
        if not exists.ok:
            return exists.message, 400
        if not exists.data:
            return "Layer does not exist.", 400

        sqlQuery = f"SELECT {layerCols} FROM {layer}"
        if queryCondition:
            sqlQuery += f" {queryCondition}"

        dataResult = PUTL.get_data_from_omilayer_for_plotting(projectID, DBpath, sqlQuery)
        if not dataResult.ok:
            return dataResult.message, 400
        df = dataResult.data
    except Exception as e:
        return "Error executing query", 400

    # Perspective does not like "_" in column names.
    df.columns = [x.replace("_", "*") for x in df.columns]

    table = pa.Table.from_pandas(df, preserve_index=False)
    sink = pa.BufferOutputStream()
    writer = pa.ipc.new_stream(sink, table.schema)
    writer.write_table(table)
    writer.close()
    arrow_bytes = sink.getvalue().to_pybytes()

    return Response(
        arrow_bytes,
        mimetype="application/vnd.apache.arrow.stream",
        headers={"Content-Type": "application/vnd.apache.arrow.stream"}
    )

@apiroutes.route('/api/cancel-prompt-to-ai', methods=['POST'])
def api_cancel_prompt_to_ai():
    tools.cancel_current_ai_response()
    return '', 200

@apiroutes.route('/api/submit-prompt-to-ai', methods=['POST'])
def api_submit_prompt_to_ai():
    to_stdout = None
    try:
        data = request.get_json()
        projectID = data['projectID']
        new_user_prompt = data['prompt']
        ai_model = data['model']
        oneShotPromptsFlag = data['oneShotPrompts']
    except Exception:
        return "Failed to parse request data", 400

    if not isinstance(new_user_prompt, str) or not new_user_prompt.strip():
        return "Prompt is empty", 400
    if not ai_model:
        return "No AI model selected", 400

    # Default instructions are checked before anything is sent to the provider.
    try:
        defaultsResult = INSTUTL.get_default_instructions()
    except Exception:
        tools.log_traceback()
        return "Failed to load default AI instructions", 400
    if not defaultsResult.ok:
        return defaultsResult.message, 400
    system_instructions = defaultsResult.data

    try:
        chatSections = []
        if not oneShotPromptsFlag:
            sectionsResult = AIUTL.get_chat_sections_content(projectID)
            if not sectionsResult.ok:
                return sectionsResult.message, 400
            chatSections = sectionsResult.data

        historyResult = AIUTL.create_chat_history(projectID, new_user_prompt, chatSections)
        if not historyResult.ok:
            return historyResult.message, 400
        to_stdout = historyResult.data["to_stdout"]
        chat_history = historyResult.data["chat_history"]
    except Exception:
        tools.log_traceback()
        return 'Failed to parse user prompt', 400

    try:
        response = tools.get_ai_response(ai_model, chat_history, system_instructions)
    except Exception:
        tools.log_traceback()
        return 'Failed to get ai response', 400

    if response['status_code'] == 499:
        print("AI response got cancelled")
        return "", 200

    if response['status_code'] != 200:
        return response.get('error') or "Model could not respond", 400

    # The stdout file only ever receives a complete response. An incomplete response, or one
    # that cannot be written to the file, is stored as a chat section with a warning instead,
    # so that it is neither lost nor mistaken for a complete one.
    response_text = response['text']
    response_note = ""
    if to_stdout is not None:
        if response.get('truncated'):
            response_note = f"WARNING: the model reached its output limit, so this response is incomplete and was not written to '{to_stdout}'."
        else:
            try:
                tools.write_text_file_atomically(to_stdout, response_text + "\n")
            except Exception:
                tools.log_traceback()
                response_note = f"WARNING: this response could not be written to '{to_stdout}', so it was stored here instead."
            else:
                return jsonify({"to_stdout":True, "sectionData": ""}), 200
    elif response.get('truncated'):
        response_note = "WARNING: the model reached its output limit, so this response is incomplete."
    if response_note:
        response_text = f"{response_note}\n\n{response_text}"

    if oneShotPromptsFlag:
        _ = AIUTL.chat_is_cleared(projectID)

    today = datetime.today().strftime('%Y-%m-%d')
    new_section_title = f"{ai_model} response on {today}"
    new_section_content = f"{new_user_prompt}\n\n## Response\n\n{response_text}"
    tags = ['ai-chat']

    try:
        inserted = PUTL.insert_section_in_db(projectID, new_section_title, new_section_content, tags)
    except Exception:
        tools.log_traceback()
        return "Failed to store model response", 400
    if not inserted.ok:
        return inserted.message, 400

    try:
        rendered = PUTL.get_section_content_rendered(projectID, inserted.data)
    except Exception:
        tools.log_traceback()
        return "Failed to render model response", 400
    if not rendered.ok:
        return "Failed to render model response", 400
    return jsonify({"to_stdout":False, "sectionData": rendered.data}), 200

@apiroutes.route('/api/get-ai-models', methods=['POST'])
def api_get_ai_models():
    ai_models = []
    if AIUTL.ai_models_fpath.exists():
        with open(AIUTL.ai_models_fpath, 'r') as inf:
            ai_models = json.load(inf)
    return jsonify({"ai_models":ai_models}), 200

@apiroutes.route('/api/check-extras-installed', methods=['POST'])
def api_check_extras_installed():
    return jsonify({'extras_installed': tools.has_extras()}), 200

@apiroutes.route('/api/get-fresfolio-log', methods=['POST'])
def api_get_frefolio_log():
    logFile = tools.APPDIR.joinpath("fresfolio.log")
    logContent = ""
    if logFile.exists():
        with open(logFile, 'r') as inf:
            logContent = inf.read() 
    return jsonify({"log":logContent}), 200

@apiroutes.route('/api/clear-log-traceback', methods=['POST'])
def api_clear_log_traceback():
    try:
        tools.empty_log_traceback()
    except Exception:
        tools.log_traceback()
        return "Failed to emtpy log", 400
    return "", 200

@apiroutes.route('/api/store-ai-models', methods=['POST'])
def api_store_ai_models():
    data = request.get_json()
    ai_models = data['ai_models']
    JSONfile = tools.APPDIR.joinpath("ai_models.json")
    try:
        with open(JSONfile, 'w') as outf:
            json.dump(ai_models, outf, indent=4)
    except Exception:
        tools.log_traceback()
        return "", 400
    return "", 200

# MODEL LIBRARY RELATED ROUTES
# ============================
@apiroutes.route('/api/search-library-models', methods=['POST'])
def api_search_library_models():
    try:
        data = request.get_json() or {}
        result = AIUTL.search_library_models(
            query=data.get('query') or "",
            refresh=_flag_is_true(data.get('refresh', False))
        )
    except Exception:
        tools.log_traceback()
        return "Cannot search the model library", 400
    if not result.ok:
        return result.message, 400
    return jsonify(result.data), 200

@apiroutes.route('/api/get-ai-models-cost-updates', methods=['POST'])
def api_get_ai_models_cost_updates():
    try:
        data = request.get_json() or {}
        result = AIUTL.get_ai_models_cost_updates(refresh=_flag_is_true(data.get('refresh', False)))
    except Exception:
        tools.log_traceback()
        return "Cannot load the costs of the models", 400
    if not result.ok:
        return result.message, 400
    return jsonify({"models": result.data}), 200

@apiroutes.route('/api/add-ai-models', methods=['POST'])
def api_add_ai_models():
    try:
        data = request.get_json() or {}
        result = AIUTL.ai_models_are_added(data.get('models'))
    except Exception:
        tools.log_traceback()
        return "Cannot add AI models", 400
    if not result.ok:
        return result.message, 400
    return jsonify({"ai_models": result.data, "message": result.message or ""}), 200

@apiroutes.route('/api/delete-ai-model', methods=['POST'])
def api_delete_ai_model():
    try:
        data = request.get_json() or {}
        result = AIUTL.ai_model_is_deleted(data.get('vendor'), data.get('model'))
    except Exception:
        tools.log_traceback()
        return "Cannot delete AI model", 400
    if not result.ok:
        return result.message, 400
    return jsonify({"ai_models": result.data}), 200

@apiroutes.route('/api/update-ai-models-costs', methods=['POST'])
def api_update_ai_models_costs():
    try:
        data = request.get_json() or {}
        result = AIUTL.ai_models_costs_are_updated(data.get('costs'))
    except Exception:
        tools.log_traceback()
        return "Cannot update the costs of the models", 400
    if not result.ok:
        return result.message, 400
    return jsonify({"ai_models": result.data}), 200

@apiroutes.route('/api/clear-ai-chat-sections', methods=['POST'])
def api_clear_ai_chat_sections():
    data = request.get_json()
    projectID = data['projectID']
    try:
        cleared = AIUTL.chat_is_cleared(projectID)
        if not cleared.ok:
            return cleared.message, 400
    except Exception:
        tools.log_traceback()
        return "Error clearing chat sections", 400
    return "", 200


# AI INSTRUCTIONS RELATED ROUTES
# ==============================
def _flag_is_true(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("yes", "true", "1")

@apiroutes.route('/api/get-ai-instructions', methods=['POST'])
def api_get_ai_instructions():
    try:
        result = INSTUTL.get_instructions()
    except Exception:
        tools.log_traceback()
        return "Cannot load AI instructions", 400
    if not result.ok:
        return result.message, 400
    return jsonify({"instructions": result.data}), 200

@apiroutes.route('/api/get-ai-instruction', methods=['POST'])
def api_get_ai_instruction():
    try:
        data = request.get_json() or {}
        result = INSTUTL.get_instruction(data.get('name'))
    except Exception:
        tools.log_traceback()
        return "Cannot load AI instructions", 400
    if not result.ok:
        return result.message, 400
    return jsonify(result.data), 200

@apiroutes.route('/api/create-ai-instruction', methods=['POST'])
def api_create_ai_instruction():
    try:
        data = request.get_json() or {}
        result = INSTUTL.instruction_is_created(
            name=data.get('name'),
            description=data.get('description'),
            content=data.get('content'),
            is_default=_flag_is_true(data.get('default', False))
        )
    except Exception:
        tools.log_traceback()
        return "Cannot create AI instructions", 400
    if not result.ok:
        return result.message, 400
    return "", 200

@apiroutes.route('/api/update-ai-instruction', methods=['POST'])
def api_update_ai_instruction():
    try:
        data = request.get_json() or {}
        result = INSTUTL.instruction_is_updated(
            old_name=data.get('oldName'),
            name=data.get('name'),
            description=data.get('description'),
            content=data.get('content')
        )
    except Exception:
        tools.log_traceback()
        return "Cannot update AI instructions", 400
    if not result.ok:
        return result.message, 400
    return "", 200

@apiroutes.route('/api/set-ai-instruction-default', methods=['POST'])
def api_set_ai_instruction_default():
    try:
        data = request.get_json() or {}
        result = INSTUTL.instruction_default_is_set(data.get('name'), _flag_is_true(data.get('default', False)))
    except Exception:
        tools.log_traceback()
        return "Cannot change default AI instructions", 400
    if not result.ok:
        return result.message, 400
    return "", 200

@apiroutes.route('/api/delete-ai-instruction', methods=['POST'])
def api_delete_ai_instruction():
    try:
        data = request.get_json() or {}
        result = INSTUTL.instruction_is_deleted(data.get('name'))
    except Exception:
        tools.log_traceback()
        return "Cannot delete AI instructions", 400
    if not result.ok:
        return result.message, 400
    return jsonify({"message": result.message or ""}), 200

