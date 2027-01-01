Notebooks, chapters and sections
================================

When you open a project, the panel on the left has two columns: **Notebooks** and **Chapters**. The button with the three lines at the top left hides or shows the panel.

Create notebooks and chapters
-----------------------------

* To create a notebook, click **+ Notebooks** at the top of the first column.
* To create a chapter, first click a notebook and then **+ Chapters** at the top of the second column.

Click a chapter to see its sections.

Notebooks and chapters are sorted by name. To control the order, start the names with numbers, for example ``01 Literature`` and ``02 Methods``.

.. tip::

    Keep the mouse over a notebook or chapter for a second to see its full name and its ID. IDs are useful in the :doc:`AI chat <ai_chat>`.

Create sections
---------------

Open a chapter and click the round **+** button at the bottom right. The new section appears at the end of the chapter. See :doc:`sections` for what you can do with it.

Rename notebooks and chapters
-----------------------------

Open a chapter. The names of the notebook and the chapter are shown at the top of the page. Click a name, change it and click the check mark.

Avoid slashes and dots in names, since they can cause problems when exporting to PDF.

Rearrange sections
------------------

Open a chapter, click the gear button at the top right of the page and choose **Rearrange sections**. You will see one line per section, such as:

.. code-block:: text

    12-Key findings
    15-Open questions

* **Change the order** by moving lines.
* **Remove a section from the chapter** by deleting its line. The section is not deleted from the project.
* **Add an existing section** by typing its ID on a new line. The same section can be part of several chapters.

IDs that do not exist are ignored without a message.

.. note::

    A section that belongs to several chapters is still one section. Editing or deleting it in one chapter affects all of them.

Delete notebooks and chapters
-----------------------------

Open a chapter and use the gear button at the top right of the page. You will be asked what to do with the sections:

* **Keep sections**: the sections stay in the project without belonging to a chapter. You can find them with the :doc:`search <search_notes>` and add them to another chapter with **Rearrange sections**.
* **Delete sections**: the sections are deleted, even if they are also used in other chapters. This cannot be undone.

.. warning::

    Deleting a notebook or chapter together with its sections does not delete the files of those sections. Their folders remain in ``sections``. A section created later may get the same ID and show these old files as its own. To avoid this, delete sections that have files one by one, or remove the leftover folders yourself.

Buttons at the top of the page
------------------------------

Some buttons appear only when they are needed.

* **Eye**: sections opened through a link or a citation
* **Pin**: pinned sections
* **Magnifying glass**: latest search results
* **Terminal**: scripts that are running, see :doc:`processes`
* **Speech bubbles**: :doc:`AI chat <ai_chat>`
* **Table**: :doc:`data layers viewer <data_layers>`
* **Clipboard**: :doc:`todos <todos>`
* **Book**: :doc:`citations manager <citations>`
* **Menu**: switch project, export project, view the error log
