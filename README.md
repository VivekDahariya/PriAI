<div align="center">

<img src="assets/icon.svg" width="112" alt="">

# PriAI

**Teach once. Ask forever.**

Turn your books, notes and sheets into a private AI that answers only from them, on your own Mac and without internet.

[**Download for Mac**](https://github.com/VivekDahariya/PriAI/releases/latest) · [How it works](#how-it-works) · [Run it from source](#run-it-from-source)

</div>

![A bookcase with one AI on each shelf](assets/screenshots/home.png)

## Why

A general chatbot answers everything, also what your textbook never says. PriAI does the opposite. You give it a few
files, and it becomes an expert on exactly those. Every answer names the page it came from, and if your files don't have
the answer, it says so.

## What it does

**Explains in its own words, with the diagram from your file.** A sentence that your files don't support is left out.

![An explanation of how a convex lens forms an image, with the figure from the PDF](assets/screenshots/answer.png)

**Shows where it got that from.** One click opens the passage, with the sentence marked.

![The passage behind an answer, opened next to the chat](assets/screenshots/source.png)

**Admits what it doesn't know.**

<img src="assets/screenshots/no-match.png" width="600" alt="A question that the files do not answer">

And also:

- Add "for 5 marks" to a question and the answer comes in that many points.
- When two of your files disagree, it shows what each one says.
- Books are split into their chapters, and Excel sheets are read row by row.
- Save the answers you need again. They stay when you clear the chat.
- Nothing leaves your computer. The only download is the answer model, once.

## Install

You need a Mac with Apple Silicon, macOS 14 or newer, 8 GB of memory and about 5 GB of free space.

1. Download `PriAI.dmg` from the [latest release](https://github.com/VivekDahariya/PriAI/releases/latest), open it, and drag PriAI onto Applications.
2. Open PriAI. macOS stops it the first time, because it isn't signed with a paid Apple developer account. Go to
   **System Settings → Privacy & Security**, scroll down, and choose **Open Anyway**.
3. Press **Download** on the first screen to get the answer model (1.9 GB).

To try it right away, build an AI from [`examples/Light and Lenses.pdf`](examples) and ask one of the questions there.

## How it works

```mermaid
flowchart TB
    subgraph Build["Once, when you add files"]
        A[PDF, text or Excel] --> B[Chapters, pages and figures]
        B --> C[Short passages]
        C --> D[(Search index)]
        C --> E[(Concept graph)]
        C --> F[(Compressed text)]
        B --> G[(Metadata tree)]
    end
    Q[Your question] --> S[Find the best passages]
    S --> M[Local model writes the answer]
    M --> X[Check every sentence against the passages]
    X --> Y[Answer with sources and figures]
    D --> S
    E --> S
    F --> M
    G --> M
```

Some decisions behind it:

- **Every sentence is checked.** A small model likes to add things from its own memory, and it can't check itself. So code
  compares the words of each sentence with the passages, and leaves out what isn't there.
- **The bar for a good match moves.** The more text an AI has, the easier something unrelated looks similar by chance. So
  the needed score rises with the size of the library.
- **Metadata is inherited.** Facts about a book are stored once, on the book. Its chapters, pages and passages inherit
  them, like files in folders.
- **Text is stored as numbers.** Each AI has its own dictionary, in which a common word becomes a short number. The file is
  read back and compared before it replaces the old one.
- **The concept graph only helps to search.** It connects ideas across files, but never writes an answer itself.

## How well it works

Measured during development with Qwen 2.5 3B, the default model:

| Test | Result |
|---|---|
| Questions about 7 everyday documents, answer in the file | 62 of 67 right |
| Same documents, answer not in the file | 24 of 25 refused |
| Captioned figures found in 5 real textbooks | 588 of 644 |

What it can't do yet:

- Read scanned pages, Word files or handwriting.
- Show figures that have no caption, like "Fig. 2".
- Summarize a whole chapter well, or remember the question before.
- Add up a column in Excel. It looks things up, it doesn't calculate.
- Notice a wrong sentence that is made only of words from your file. When it matters, open the source.

## Run it from source

You need [Node.js](https://nodejs.org) 22.12 or newer, Python 3.13 and [Ollama](https://ollama.com/download).

```bash
git clone https://github.com/VivekDahariya/PriAI.git
cd PriAI/backend
python3.13 -m venv venv
venv/bin/pip install -r requirements.txt

cd ../frontend
npm install
npm run dev
```

Run the tests with `cd backend && venv/bin/python -m pytest tests`. How to build the Mac app is in
[scripts](scripts/README.md).

| Part | Made with |
|---|---|
| App | Electron, React, TypeScript, Tailwind CSS |
| Backend | Python, FastAPI |
| Search | ChromaDB, bge-small-en-v1.5, spaCy |
| Files | PyMuPDF, openpyxl |
| Answers | Ollama, Qwen 2.5 |

## License

Copyright (C) 2026 Vivek Dahariya

PriAI is free software under the [GNU Affero General Public License, version 3](LICENSE) (AGPL-3.0). It reads PDFs with
[PyMuPDF](https://pymupdf.readthedocs.io), which is under the same license.

The Mac app also contains other open source software, such as Python, Electron and Ollama. Their licenses are inside of
the app. The answer model is not part of it: PriAI downloads Qwen 2.5 3B on request, and that model has its own license,
which allows only non-commercial use.
