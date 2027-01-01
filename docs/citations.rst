Citations
=========

The citations manager stores the publications you want to cite. Open it with the book button at the top of the page. Your citations are shared by all projects.

Add a publication
-----------------

1. Open **Add reference from DOI**.
2. Paste the DOI, for example ``10.1038/nature12373``, or its full link.
3. Optionally add keywords, a project and the IDs of related sections.
4. Click **Fetch BibTeX and add**.

The title, authors and year are downloaded automatically, so an internet connection is needed. Publications without a DOI cannot be added, and the downloaded details cannot be edited.

Cite a publication
------------------

Find the publication in the list and click the quote button to copy its citation. Then paste it in a section:

.. code-block:: text

    This was shown before \cite{Kucsko_2013}.
    Several studies agree \cite{Kucsko_2013,Smith_2020}.

The citation is displayed as a number, such as ``[3]``. Click the number to see the details of the publication, open it online or view its related sections.

The number is the ID of the publication in the citations manager. It does not follow the order in which publications appear in your text.

A red ``[?name]`` means that the publication is not in the citations manager. Check the spelling or add it.

Search publications
-------------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - You type
     - You find publications with
   * - ``deep learning``
     - both words in the title or keywords
   * - ``t: deep learning``
     - both words in the title
   * - ``k: genomics, imaging``
     - at least one of the keywords
   * - ``t: learning k: genomics``
     - a match in both the title and the keywords

``t:`` and ``k:`` can be combined with each other, but not with ``a:`` or with text that has no prefix.

Other actions
-------------

The buttons next to each publication let you open it online, view related sections, copy its BibTeX entry for use in LaTeX, edit keywords and related sections, or delete it.

* Each publication can be linked to sections of only one project, but it can be cited in any project.
* Deleting a publication does not delete any section, but texts that cite it will show a red ``[?name]``.
