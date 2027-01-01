Search your notes
=================

Type in the search field at the top of the page and press ``Enter``. The results open in a panel on the right, where you can read, edit and pin the sections.

Close the panel to return to your chapter. The magnifying glass button opens the latest results again and **Clear** removes them. The **Sections** button lists the IDs and titles of the results, which is handy for adding them to a chapter.

Basic search
------------

.. list-table::
   :header-rows: 1
   :widths: 35 65

   * - You type
     - You find sections with
   * - ``mouse liver``
     - both words
   * - ``mouse, liver``
     - at least one of the words
   * - ``"mouse liver"``
     - the exact phrase
   * - ``id: 12``
     - the ID 12
   * - ``id: 12, 15``
     - the IDs 12 and 15

The search looks at titles, tags and text. It ignores capital letters and also finds parts of words, so ``micro`` finds ``microbiome``.

Search in specific places
-------------------------

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Prefix
     - Where it searches
   * - ``a:``
     - Everywhere (same as no prefix)
   * - ``s:``
     - Section titles
   * - ``t:``
     - Tags
   * - ``c:``
     - Section text
   * - ``p:``
     - Another project, or all projects with ``p: all``

Prefixes can be combined:

.. code-block:: text

    t: important c: mouse
    mouse liver p: all
    s: results p: my_other_project

Good to know
------------

* Always leave a space after a comma. ``mouse,liver`` is read as the single word ``mouseliver``.
* A comma anywhere changes the whole search to "at least one of". You cannot mix "all of" and "at least one of".
* Type at least two characters.
* ``p:`` needs something to search for. ``p: all`` alone gives an error.
* Searching by ID works only in the current project.
* The content of files is not searched, only the text of sections.
