Projects
========

The first page of *fresfolio* lists your projects. Click a project to open it, or type in the search field to filter the list by name or description.

The sun/moon button at the top right switches between light and dark mode.

Create a project
----------------

1. Click **Create project**.
2. Give it a name and a short description.
3. Click **Create**.

Each project needs a unique name without spaces. It is best to use only letters, digits, ``-`` and ``_``, because the name is also used as the name of a folder.

What a project looks like on disk
---------------------------------

Every project is a normal folder on your computer:

.. code-block:: text

    my_project
    ├── project.db     your notebooks, chapters and sections
    └── sections       files that belong to sections

You can add your own folders and files next to these, for instance ``data`` or ``scripts``, and use them in your notes.

.. danger::

    Do not rename, edit or delete ``project.db``, and do not rename folders inside ``sections``. *fresfolio* depends on them.

Rename, describe or delete a project
------------------------------------

Click the gear button to the left of a project.

* **Rename project** also renames the folder of the project. Notes that mention the old project name, for example tables loaded from that project, must be updated by hand.
* **Change project description** changes only the description.
* **Delete project** deletes the whole folder, including all files you placed in it. This cannot be undone.

Move a project to another place
-------------------------------

If you move the folder of a project, *fresfolio* can no longer find it. After moving it, run:

.. code-block:: bash

    fresfolio set-project-path new/path/my_project

The folder must have exactly the same name as the project. To confirm that it worked, run ``fresfolio ls-projects`` and check that the project shows ``exists: True``.

Switch to another project
-------------------------

Inside a project, click **Menu** at the top right and then **Select project**.
