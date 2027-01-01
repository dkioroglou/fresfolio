Writing content
===============

You write plain text and add simple symbols for formatting. Many of them are the same as in Markdown.

Each line is shown on its own line. Leave an empty line to start a new paragraph.

Text formatting
---------------

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - You write
     - You get
   * - ``# Title``
     - Large title. Use ``##``, ``###`` or ``####`` for smaller ones
   * - ``**text**``
     - Bold text
   * - ``__text__``
     - Italic text (two underscores on each side)
   * - ``++text++``
     - Underlined text
   * - ```text```
     - Short piece of code
   * - ``[name](https://example.com)``
     - Link
   * - ``$x^2$``
     - Equation inside the text
   * - ``\text-red{text}``
     - Red text
   * - ``\text-green{text}``
     - Green text
   * - ``> text``
     - Quote
   * - ``== text``
     - Indented line
   * - ``---``
     - Horizontal line
   * - ``\br``
     - Extra line break
   * - ``\button{Label, https://example.com}``
     - Button that opens a link
   * - ``\todo`` ``\done`` ``\info`` ``\error``
     - Small icons
   * - ``\cite{name}``
     - Citation, see :doc:`citations`

Symbols such as ``#``, ``>``, ``==`` and ``---`` work only at the beginning of a line.

.. note::

    Single asterisks or single underscores do not make text italic.

Lists
-----

Use ``*`` or ``-`` for bullets and ``+`` for numbers. Use ``--`` for a second level:

.. code-block:: text

    + First item
    -- Detail of the first item
    + Second item

Leave an empty line after the list, otherwise the next text becomes part of it. Only two levels are available, and spaces at the beginning of a line have no effect.

Code
----

Put the code between two lines of three backticks. Add the name of the language to color the code:

.. code-block:: text

    ```python
    def add(x, y):
        return x + y
    ```

A button for copying the code is shown in the block.

Equations
---------

Put larger equations between two lines of ``$$``. The equations use LaTeX:

.. code-block:: text

    $$
    E = mc^2
    $$

If an equation is not displayed properly, check its LaTeX for mistakes.

Blocks
------

Tables, figures, files, notes and folds are written as blocks. A block starts with ``\begin{...}`` and ends with the matching ``\end{...}``, each on its own line. Some blocks accept options in square brackets.

Three rules apply to all blocks:

* **File paths start from the project folder**, for instance ``sections/12/plot.png`` or ``data/results.csv``.
* **Titles and other options must not contain commas or colons**, otherwise all options of the block are ignored.
* **Blocks cannot be placed inside each other.** The only exception is the fold, which can contain other blocks.

Colored notes
~~~~~~~~~~~~~

.. code-block:: text

    \begin{note}[blue]
    **Remember**
    Repeat the analysis with the new samples.
    \end{note}

The color can be ``blue``, ``red`` or ``green``. Notes can contain only text, not lists, code blocks or other blocks. Empty lines in notes are ignored. Use ``\br`` instead.

Folds
~~~~~

A fold hides its content until you click it:

.. code-block:: text

    \begin{fold}[Details of the method]
    Text, tables, figures and so on.
    \end{fold}

Do not place a fold inside another fold.

Tables
~~~~~~

Type the table yourself. The first line has the column names and commas separate the columns:

.. code-block:: text

    \begin{table}[title: Samples per group]
    Group, Samples
    Control, 20
    Treated, 22
    \end{table}

If your values contain commas, use another separator:

.. code-block:: text

    \begin{table}[title: Cities, sep: |]
    City | Notes
    Barcelona | warm, sunny
    \end{table}

Or load the table from a comma or tab separated file:

.. code-block:: text

    \begin{table}[file: data/results.csv, title: Results]
    \end{table}

* Tables are numbered automatically within each section. The title is optional.
* Use ``*`` to load several files at once, for example ``file: data/*.csv``.
* Add ``project: other_project`` to load a file from another project.
* Files where values contain commas inside quotes are not read correctly. Save them as tab separated files instead.
* Excel files cannot be shown as tables. Save them as ``.csv`` or ``.tsv`` first.
* Very large files make the page slow. Consider :doc:`data_layers` for those.

Figures
~~~~~~~

.. code-block:: text

    \begin{figures}[title: Quality control]
    figure: sections/12/before.png
    caption: Before filtering.

    figure: sections/12/after.png
    caption: After filtering.
    \end{figures}

Figures are shown as small images. Click one to enlarge it, browse the rest or download it. A black box with a path means that the file was not found.

* The caption is optional and can contain formatting and citations.
* A figure can also be a web address that starts with ``http``, but such figures prevent exporting to PDF.
* To show a figure of another project, write ``project: other_project`` on the line above ``figure:``.

To show many figures at once, without captions:

.. code-block:: text

    \begin{figures}[file: sections/12/*.png, title: All plots]
    \end{figures}

Files
~~~~~

Creates a list of files that open with a click:

.. code-block:: text

    \begin{files}[title: Documents]
    file: sections/12/report.pdf
    caption: Final report.

    file: scripts/clean.py
    caption: Script for cleaning the data.
    \end{files}

What happens when you click a file depends on its type:

* **Text files** (``.txt``, ``.md``, ``.csv``, ``.tsv``, ``.json``, ``.tex``, ``.py``, ``.R``, ``.sh``) open in the built-in editor, where you can change them.
* **Word, Excel and PowerPoint files** open with the default program of the computer that runs *fresfolio*. This does not currently work on Windows. Open such files from the file manager instead.
* **Other files**, such as PDFs, open in the browser.

Files that do not exist are shown in red. Clicking a missing text file opens an empty editor, and saving creates the file. Its folder must already exist.

Other blocks
~~~~~~~~~~~~

* ``omitable`` shows data from a database, see :doc:`data_layers`.
* ``process`` runs scripts, see :doc:`processes`.

Link to other sections
----------------------

Create a link that opens other sections next to your current text:

.. code-block:: text

    \view{project: "my_project", sections: [12, 15]}

Or open a whole chapter:

.. code-block:: text

    \view{project: "my_project", notebook: "Analysis", chapter: "Statistics"}

Names must be inside double quotes and written exactly as they appear in *fresfolio*. If you rename the project, notebook or chapter, update the link as well.

Reuse text and values
---------------------

**Insert a text file.** Write the following on its own line, with an empty line before and after it. The content of the file is displayed as if it were part of the section:

.. code-block:: text

    \render{texts/introduction.txt}

**Reuse a value in many places.** Create a file named ``crossrefs.json`` in the project folder:

.. code-block:: json

    {
        "n_samples": 42,
        "main_figure": "Figure 3"
    }

Then write ``\ref{n_samples}`` in any section to show ``42``. When you change the value in the file, all sections show the new value. If a name is not in the file, ``None`` is shown.

When something looks wrong
--------------------------

**"Syntax error" is displayed.** Usually one of these is the cause:

* A block was not closed, or ``\begin`` and ``\end`` have different names.
* There is a block, list, code or equation inside a note, table, figures or files block.
* A line in a block starts with ``-``, ``*`` or ``+`` followed by a space.

**Part of the text disappeared.** Text between ``<`` and ``>`` is treated as HTML. Put it in a code block.

**Names with double underscores look wrong.** Something like ``__init__`` turns into italics, even in short inline code. Put it in a code block.
