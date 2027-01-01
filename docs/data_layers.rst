Data layers
===========

.. danger::

    This feature may be removed in the future.

Data layers are useful for tables that are too large to keep in your notes. They are stored in a database file, and each table in it is called a **layer**. This feature uses the Python package `omilayers <https://github.com/dkioroglou/omilayers>`_.

.. note::

    Data layers need the full version of *fresfolio*. See :doc:`getting_started`.

Show layers in a section
------------------------

Add the following block to a section:

.. code-block:: text

    \begin{omitable}
    file: data/measurements.duckdb
    \end{omitable}

The path starts from the project folder. Use the ending ``.duckdb``, since the layers viewer finds only such files.

If the file does not exist, *fresfolio* creates it, as long as its folder exists. "Syntax error" may be displayed the first time. Open the chapter again and it should disappear.

The table is empty at first. Click **Select layer**, find the layer and choose to show the first 5 rows or all of them. This is needed every time you open the chapter.

.. warning::

    Showing all rows of a very large layer can freeze the browser. Use the layers viewer and limit the rows instead.

Create a layer
--------------

1. Click the gear button of the table and choose **Create new layer**.
2. Type a name and a description.
3. Add the columns. Each one has a name and a type: ``TEXT``, ``INTEGER`` (whole numbers) or ``FLOAT`` (decimal numbers). **Add row** adds another column.
4. Click **Save**.

Names of layers and columns should have only letters, digits and underscores, and should start with a letter.

Add data to a layer
-------------------

Select a layer first, then click the gear button.

* **Insert data from form to layer** adds a single row. It works for layers with up to 10 columns. Columns with numbers cannot be left empty.
* **Insert data from file to layer** adds many rows from a ``.csv``, ``.tsv``, ``.txt``, ``.xls`` or ``.xlsx`` file. The first row of the file must have the same column names as the layer, and the values must match the types of the columns.

Select the layer again to see the new data.

The same menu lets you change the description of a layer or delete it. Deleting cannot be undone.

Explore layers in the viewer
----------------------------

The table button at the top of the page opens the layers viewer, where you can sort, filter, group and plot data. It needs an internet connection.

1. Click **Select database** and choose a file.
2. Click the table button next to a layer to load it.

To load only part of a layer, click the filter button before loading it:

* **Columns**: ``*`` for all columns, or names separated by commas, such as ``sample, value``.
* **Condition**: for example ``WHERE value > 10`` or ``LIMIT 1000``.

Good to know:

* Underscores in column names are displayed as ``*``.
* If a new database is not in the list, reload the page.
* Delete layers from the table in a section, not from the viewer.

If the data cannot be loaded
----------------------------

A database can usually be used by only one program at a time. If it is open elsewhere, for example in a Python session or a Jupyter notebook, close it there and try again.
