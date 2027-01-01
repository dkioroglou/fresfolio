Getting started
===============

Install fresfolio
-----------------

*fresfolio* needs Python 3.10 or newer. There are two versions to choose from.

**Basic version.** Enough for writing notes, citations, todos and AI chat:

.. code-block:: bash

    pip install fresfolio

**Full version.** Adds data layers (see :doc:`data_layers`) and lets the AI chat read PDF and Word files:

.. code-block:: bash

    pip install "fresfolio[full]"

If you already have the basic version, you can add the extra features later:

.. code-block:: bash

    pip install "fresfolio[extra]"

To export your notes to PDF you also need to install `Typst <https://typst.app>`_ separately. See :doc:`export_pdf`.

.. _Initialize fresfolio:

Initialize fresfolio
--------------------

Before the first use, run:

.. code-block:: bash

    fresfolio init

This creates a folder named ``fresfolio`` in your home directory. It holds the settings, your citations, the AI instructions and, unless you choose another place, your projects.

Running this command again is safe. It only adds what is missing and does not touch your notes.

Start fresfolio
---------------

.. code-block:: bash

    fresfolio start

Then open ``http://127.0.0.1:5000`` in your browser. Keep the terminal open while you work. To stop *fresfolio*, press ``Ctrl+C`` in the terminal.

If port 5000 is used by another program, choose a different one and open that address instead:

.. code-block:: bash

    fresfolio start -p 5001

.. note::

    *fresfolio* is developed and tested with Google Chrome. Other modern browsers should work but are not tested as thoroughly.

.. note::

    Your notes stay on your computer, but some parts of the interface are loaded from the internet: the icons, the coloring of code and the data layers viewer. Without a connection, icons may appear as words.

Use fresfolio from other devices
--------------------------------

To open *fresfolio* from other devices of your local network:

.. code-block:: bash

    fresfolio start --broadcast

On the other device, open ``http://[IP of your computer]:5000``.

.. danger::

    Use this only in networks you trust. Assume that anyone who can open the address can read, change and delete your projects, and run scripts on your computer.

Keep in mind when working from another device:

* Word, Excel and PowerPoint files open on the computer that runs *fresfolio*, not on your device.
* Folders you choose when exporting or importing are also folders of that computer.
* **Copy to clipboard** may not work, because browsers block it on addresses that are not secure.

Choose where projects are stored
--------------------------------

New projects are stored in ``fresfolio/projects`` in your home directory. To use another folder, create it first and then run:

.. code-block:: bash

    fresfolio set-projects-dir path/to/folder

You can also move into the folder and use a dot:

.. code-block:: bash

    fresfolio set-projects-dir .

Restart *fresfolio* afterwards. Only new projects go to the new folder. Existing projects stay where they are.

Update fresfolio
----------------

Back up your projects, then run:

.. code-block:: bash

    pip install --upgrade fresfolio
    fresfolio init

Run ``init`` after every update, since new versions may need additional files. When coming from an old version, the first start may ask for permission to update your list of projects. Answer ``y`` to continue.

Useful commands
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Command
     - What it does
   * - ``fresfolio --help``
     - Lists all commands
   * - ``fresfolio settings``
     - Shows folders and settings
   * - ``fresfolio ls-projects``
     - Lists projects and where they are stored
   * - ``fresfolio set-projects-dir [FOLDER]``
     - Changes where new projects are stored
   * - ``fresfolio set-project-path [FOLDER]``
     - Tells *fresfolio* that a project was moved
   * - ``fresfolio import-project [FOLDER]``
     - Adds an existing project folder
   * - ``fresfolio set-ai-api-key``
     - Stores the key for the AI chat

.. warning::

    ``fresfolio settings`` also prints your AI API key. Remove it before sharing the output with anyone.
