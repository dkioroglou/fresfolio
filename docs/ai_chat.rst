Chat with AI
============

You can ask questions to AI models and include your own notes and files in the questions. The answers are saved as sections, so you can edit them and add them to your chapters.

.. warning::

    Your questions, and all notes and files you include in them, are sent over the internet to Requesty and to the provider of the model. Do not include confidential data unless you are allowed to share it.

Set up the chat
---------------

1. Create an account at `Requesty <https://www.requesty.ai>`_ and get an API key. Using AI models costs money, which is charged to this account.
2. Run the following command and paste your key:

   .. code-block:: bash

       fresfolio set-ai-api-key

3. Reload the page. A button with speech bubbles appears at the top. It opens the chat, as does ``Alt+H``.
4. In the chat, click **Manage models** and open the **Model library** tab. Search for a model, select it, type a provider and a name of your choice, and click **Add selected models**.

The key is stored on your computer without encryption.

Manage models
-------------

Your models appear as buttons above the question field. Click one to use it. Keep the mouse over it to see its cost.

In **Manage models**:

* **My models**: click the star to choose the model that is selected by default.
* **Model library**: find and add models.
* **Update costs**: compare your saved costs with the current ones and update them.

Costs refer to one million tokens. A token is roughly a short word or a part of a longer one. The saved costs are only for your information.

To remove a model, edit the file ``ai_models.json`` in the ``fresfolio`` folder of your home directory. Models added by hand in older versions may appear as buttons without text. Add a ``"name"`` to them in the same file.

Ask a question
--------------

Type your question and press ``Enter``. Use ``Shift+Enter`` for a new line. The stop button cancels the request.

One-shot prompts or conversations
---------------------------------

The **One-shot prompts** option decides what the model remembers:

* **Checked** (default): each question is independent. The model does not see previous questions, and each new answer replaces the previous one in the chat.
* **Unchecked**: the whole conversation is sent with every question. Use this for follow-up questions. Long conversations cost more.

.. warning::

    Asking a question with **One-shot prompts** checked removes the existing conversation from the chat. The option is checked again every time the page is reloaded.

Nothing is deleted when answers leave the chat. They remain in your project as sections and you can find them with the search, for example with ``s: response``.

Include notes and files in a question
-------------------------------------

Write one of the following at the beginning of a line, one per line:

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - You write
     - What is included
   * - ``@section: 12``
     - A section
   * - ``@chapter: 3``
     - All sections of a chapter
   * - ``@notebook: 2``
     - All sections of a notebook
   * - ``@file: data/results.csv``
     - A file
   * - ``@instructions: name``
     - Saved instructions, see below

For example:

.. code-block:: text

    Summarize the main findings of these notes.
    @section: 12
    @section: 15
    @file: sections/12/report.pdf

The ID of a section is shown at its top. For the ID of a notebook or chapter, keep the mouse over its name.

File paths start from the project folder. You can also use the full path of a file. Text files, PDF and ``.docx`` files are supported. The last two need the full version of *fresfolio*. If a text file is rejected, save a copy of it as ``.txt``.

.. warning::

    When you include sections, everything inside blocks is left out. This covers tables, figures and files, but also **colored notes and folds**. If the model needs this text, paste it in your question.

To keep other parts of a section private, place them between these two lines:

.. code-block:: text

    \ais
    This text is not sent when the section is included in a question.
    \aie

Save the answer to a file
-------------------------

.. code-block:: text

    Write a short introduction about gut bacteria.
    @stdout: texts/introduction.txt

The answer is written to the file instead of the chat. The folder must exist. If the file already exists, its content is replaced without asking.

If the answer is incomplete or cannot be written, it appears in the chat with a warning and the file is not changed.

Saved instructions
------------------

Instructions tell the model how to answer, for example "Answer in simple English". Click the button with the sliders in the chat to manage them.

* **Default** instructions are sent with every question.
* Other instructions are sent only when you add them with ``@instructions: name``. The arrow button next to them adds this line for you.

*fresfolio* comes with the instructions ``fresfolio_formatting``, which are on by default. They ask the model to write tables, code and equations in a way that *fresfolio* can display. Keep them on, unless you replace them with similar ones.

Organize the chat
-----------------

The newest answer is at the top. With the buttons of the chat you can:

* **Copy section IDs** to use them elsewhere.
* **Rearrange sections** to change their order, remove some, or add earlier ones by typing their IDs.
* **Clear chat** to empty the chat. The sections are not deleted.
* **Refresh chat** to load it again.

To keep an answer in a chapter, note its ID and add it through **Rearrange sections** of the chapter. See :doc:`organize_notes`.

Good to know
------------

* Do not remove the line ``## Response`` from answers in the chat. It separates your question from the answer, and conversations do not work without it. For the same reason, add only sections that contain this line to a conversation.
* Spaces at the beginning of lines are removed from your question. This breaks pasted Python code, so include code with ``@file`` instead.
* AI models make mistakes. Check important answers, especially facts and citations.
