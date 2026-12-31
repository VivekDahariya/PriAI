# Scripts

## The Mac app

`build_mac_app.py` builds `release/PriAI.dmg` for Macs with Apple Silicon. The app brings its own Python, search model and
Ollama, so nothing else has to be installed. The answer model (1.9 GB) is downloaded inside the app.

The app needs macOS 14 or newer. If one of the installed packages needs a later macOS, the script names it.

```
cd frontend && npm install && cd ..
backend/venv/bin/python scripts/build_mac_app.py
```

Before it is packed, `check_mac_app.py` builds a small AI and asks it a question, using only the files that go into the
app.

The app keeps its AIs in `~/Library/Application Support/PriAI/data`, apart from those in the project folder.

It is not signed with an Apple developer account. On another Mac, the first start needs one more step: open PriAI once,
then choose **Open Anyway** in System Settings, Privacy & Security.
