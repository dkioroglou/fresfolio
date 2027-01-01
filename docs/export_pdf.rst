Export to PDF
=============

*fresfolio* creates PDF files with `Typst <https://typst.app>`_, a free program that you need to install separately. After installing it, restart *fresfolio*.

Export
------

* **One section**: open the **Menu** of the section and choose **Export section to PDF**.
* **A whole chapter**: click the gear button at the top right of the page and choose **Export chapter to PDF**.

The PDF is not downloaded by the browser. You will find it in the project folder:

* Sections: ``sections/[ID]/typst_output_s[ID].pdf``
* Chapters: ``typst_pdf_renderings/[project]_[notebook]_[chapter].pdf``

A chapter with only one section is saved as a section. Exporting again replaces the previous file.

The first export needs an internet connection, because Typst downloads a small addition for equations.

What is different in the PDF
----------------------------

* Lists of files and data layers are left out.
* Figures that do not exist are left out.
* Buttons and links to other sections are not converted and appear as you typed them.
* Process blocks appear as "Syntax error".

If the export fails
-------------------

The message **Error creating PDF** usually has one of these causes:

* **Special characters in normal text.** ``#``, ``@``, ``$``, ``*``, ``_`` and ``<`` have a special meaning in Typst. An email address or something like ``#1`` may be enough to stop the export. Put such text in inline code or in a code block.
* **Figures from the web.** Download the figure and use the file instead.
* **Projects outside your home directory.** Their figures cannot be exported.

The terminal where *fresfolio* runs often shows the exact reason.

Edit before creating the PDF
----------------------------

**Export to .typ** creates a Typst file instead of a PDF, in the same folder. You can edit it and create the PDF yourself. Since the paths of the figures start from your home directory, copy the file there first and then run:

.. code-block:: bash

    typst compile my_file.typ

Change the appearance
---------------------

If you know Typst, create a file named ``typst.preamble`` in the project folder with your own page settings. It replaces all default settings, including the ones for icons and equations. The easiest way to start is to export a ``.typ`` file and copy its first lines, up to and including the line that starts with ``#import``.
