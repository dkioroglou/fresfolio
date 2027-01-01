Problems and solutions
======================

See what went wrong
-------------------

Inside a project, click **Menu** at the top right and choose **View log**. It shows the details of the most recent error only, and it is emptied when *fresfolio* starts. Copy it before restarting if you want to report a problem.

Starting fresfolio
------------------

**"Fresfolio has not been initialized yet", or a similar message about references or AI instructions**
    Run ``fresfolio init``. This is also needed after updating from an older version.

**The page does not open**
    Check that the terminal is still open and that the address has the correct port. If the port is used by another program, try ``fresfolio start -p 5001``.

**Icons appear as words**
    There is no internet connection.

Projects
--------

**A project does not open or its notebooks are missing**
    Its folder may have been moved or renamed. Run ``fresfolio ls-projects`` to check, then see :doc:`projects`.

**A project cannot be deleted**
    Its folder no longer exists at the expected place. Put it back, or set its new location, and try again.

Sections
--------

**I cannot type in the editor**
    Switch off the **Vim** toggle at the top right of the editor.

**"Syntax error" is displayed in a section**
    Usually a block is not closed properly. See :doc:`writing_content`.

**A table or figure is missing**
    Check the path. It must start from the project folder, and capital letters matter on many systems. Also check that the title has no commas or colons.

**I removed a section from a chapter and want it back**
    Search for it, note its ID and add it through **Rearrange sections** of the chapter.

**A new section already has files**
    They belong to an older section that was deleted together with its chapter or notebook. See :doc:`organize_notes`.

Other features
--------------

**The search gives unexpected results**
    Leave a space after commas and type at least two characters. See :doc:`search_notes`.

**The chat button is missing**
    Store your API key with ``fresfolio set-ai-api-key`` and reload the page.

**The layers viewer button is missing**
    Install the full version. See :doc:`getting_started`.

**A PDF cannot be created**
    See :doc:`export_pdf`.

**A script is always reported as running**
    See :doc:`processes`.

Actions that cannot be undone
-----------------------------

* Deleting a project deletes its whole folder, including your own files.
* Deleting a section deletes its files as well.
* Deleting a chapter or notebook with its sections also removes these sections from other chapters.
* Uploading a file replaces an existing file with the same name.
* Saving an AI answer to a file replaces the content of the file.
* Closing the section editor with the **X** button discards your changes.

Regular backups are the only protection. See :doc:`share_projects`.
