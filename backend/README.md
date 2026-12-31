# PriAI backend

Python and FastAPI. The desktop app starts it by itself on a free port, and only this computer can reach it.

- `app/ingestion` – reads PDF, text and Excel files, and finds chapters and figures
- `app/processing` – splits the text into passages
- `app/compiler` – concepts, the concept graph and the word dictionary
- `app/hkr` – the metadata tree
- `app/retrieval` – ranking and confidence
- `app/generation` – the prompt and the local model
- `app/services` – building an AI, answering, and checking the answer
- `app/storage` – what is saved, in `database/`

```bash
python3.13 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python -m pytest tests
```
