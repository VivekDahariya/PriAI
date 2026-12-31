# PriAI desktop app

Electron, React, TypeScript, Vite and Tailwind CSS.

The app starts the Python backend from `../backend` by itself and stops it when it closes.

```bash
npm install      # once
npm run dev      # opens the app and reloads it while you edit
npm run build    # checks the types and builds into out/
npm start        # opens the built app
```

- `src/main` – the window and the backend process
- `src/preload` – the only functions the screens can call
- `src/renderer` – the screens
