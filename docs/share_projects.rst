Share and back up projects
==========================

Export a project
----------------

Use this to share a whole project or only a part of it.

1. Open the project, click **Menu** at the top right and choose **Export project**.
2. Select the notebooks, chapters or sections on the left and other files on the right. **Select all** selects everything.
3. Keep **Include the files of the selected sections** checked if the figures and documents of the sections should be included.
4. Click **Export** and choose a folder.

You get a folder that you can compress and send to others. If some citations could not be found in your citations manager, a message lists them.

.. tip::

    Tables and figures may use files outside the folders of the sections, for instance in ``data``. Select these files on the right, otherwise they will be missing from the exported project.

Import a project
----------------

1. Place the project folder where you want to keep it, for example in your projects folder. Unzip it first if needed.
2. On the page with the list of projects, click the button with the three dots and choose **Import project**.
3. Open the project folder. It is the one that contains ``project.db``.
4. Click **Import**.

You can also import from the terminal:

.. code-block:: bash

    fresfolio import-project path/to/project

Do not move or delete the folder after importing it. If you do move it, see :doc:`projects`.

.. warning::

    Imported projects may contain scripts. Read a script before running it, especially if you do not know the author.

Back up your work
-----------------

*fresfolio* does not create backups and deleted items cannot be recovered. Stop *fresfolio* and make regular copies of:

* the ``fresfolio`` folder in your home directory, which has your settings and citations,
* the folders of your projects, if they are stored elsewhere. ``fresfolio ls-projects`` shows where they are.

The ``fresfolio`` folder also contains your AI API key. Do not share it.
