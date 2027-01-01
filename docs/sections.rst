Working with sections
=====================

A section is a single note. Click its title to open or close it.

The left side of an open section shows the project, the ID, the creation date and the tags. The right side has the buttons for working with the section.

Edit the content
----------------

1. Click the last button on the right (**Edit section content**).
2. Write your text. See :doc:`writing_content` for what you can use.
3. Click the **save** button, or press ``Ctrl+S`` (``Cmd+S`` on Mac).

Saving also closes the editor. The **X** button closes it without saving.

.. warning::

    * There is no automatic saving. The **X** button discards your changes without asking.
    * If an error appears while saving, the editor closes and the changes are lost. For long texts, copy your text before saving.
    * If the same section is open in two windows, the last one saved replaces the other.

Several empty lines in a row are reduced to one when saving.

I cannot type in the editor
---------------------------

The editor starts with **Vim** keys, a way of typing used by programmers. If you do not know Vim, switch off the **Vim** toggle at the top right of the editor and type normally. The choice is forgotten when the page is reloaded, so you may need to switch it off again.

If you do use Vim, ``jk`` leaves insert mode, ``:w`` and ``:wq`` save, ``:q`` closes without saving.

Write faster with shortcuts
---------------------------

Type one of the following words in the editor and press ``Tab`` to insert a ready-made block. ``Ctrl+L`` shows suggestions.

``link``, ``files``, ``table``, ``figures``, ``process``, ``noteblue``, ``notered``, ``notegreen``, ``fold``, ``aifold``, ``code``, ``math``, ``leftarrow``

With Vim you can also use ``:snip table``.

Change the title
----------------

Click the pencil button, type the new title and press ``Enter``.

Add tags
--------

Click **+ Tags**, type the tags separated by commas and press ``Enter``. To remove a tag, delete it from the list. Tags help you find related sections with the :doc:`search <search_notes>`.

The tag ``ai-chat`` is used by the :doc:`AI chat <ai_chat>`. Adding it to a section places the section in the chat.

Pin a section
-------------

Click the pin button to keep a section within reach while you work elsewhere. Pinned sections open with the pin button at the top of the page. Click the pin of the section again to unpin it.

You can pin sections from a chapter or from search results. Pins are temporary and disappear when you reload the page.

Add files to a section
----------------------

1. Click the folder button to create a folder for the section.
2. Open the **Menu** of the section and choose **Upload files**.

The files are copied to ``sections/[ID]`` in the project folder. For example, a file uploaded to section 12 can be used in your notes as ``sections/12/plot.png``. **View section directory tree** shows the files in the folder.

.. warning::

    Uploading a file with the same name as an existing one replaces it without asking.

Uploading a file does not show it in the section. To show it, add a figures, files or table block. See :doc:`writing_content`.

Other options in the section menu
---------------------------------

* **Copy to clipboard** copies the text of the section as you wrote it.
* **Export section to PDF** and **Export section to .typ**: see :doc:`export_pdf`.
* **Delete section** deletes the section and its folder with all files. This cannot be undone.
