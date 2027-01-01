Run scripts
===========

.. danger::

    This feature is experimental, so its stability is not guaranteed.

You can run scripts from a section and keep a record of when they ran and what they printed. This keeps an analysis next to the notes that describe it.

Add a script to a section
-------------------------

.. code-block:: text

    \begin{process}
    title: Clean the data
    conda: my_environment
    workdir: scripts
    script: python clean.py --min 10
    \end{process}

* ``title``: optional name for the process.
* ``conda``: optional conda environment. Leave it out or write ``NA`` if you do not use conda.
* ``workdir``: the folder that contains the script, starting from the project folder.
* ``script``: the command to run. It must start with the program, followed by the name of the script.

A long command can continue on the next lines.

Run the script
--------------

* The **eye** button opens the script in the editor.
* The **play** button starts it.

If these buttons are missing, the folder in ``workdir`` does not exist.

While scripts are running, a terminal button at the top of the page lists them. You can keep working in the meantime. A message appears when all of them have finished.

Open the chapter again to see the result. The process is then marked as **success** or **failed**, and two buttons show the normal output and the error messages of the script.

Good to know
------------

* Scripts run on the computer that runs *fresfolio*, with the same permissions as you. Run only scripts you trust.
* Only the output of the last run is kept. It is stored in the ``processes_logs`` folder of the project.
* A running script cannot be stopped from *fresfolio*.
* Do not use additional colons in the block, for example in a title or a web address. They cause a "Syntax error".
* Do not stop *fresfolio* while a script is running. The script may be reported as running forever and you will not be able to start it again. If this happens, delete its file from ``processes_logs`` and reload the page.
