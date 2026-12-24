# Study web app

React, Vite, and TypeScript, with Monaco for the code editor and shadcn/ui for the controls. It is a static site with no server. It replays stored agent answers and keeps the log in the browser.

The study data in `public/data/` is written by `code/pipeline/export.py`. It holds the answers, the panels, and the two repository snapshots. Only the answers listed in `public/data/answers/index.json` are used.

Commands (run inside this folder)

    npm install        install the packages
    npm run dev        start the app at http://localhost:5173
    npm run build      build the static site into dist/

Link options

    ?pid=P01           participant ID, picks one of four orders and seeds the answer order
    &reset=1           start a new session for the same participant (the old log stays in the browser)
    ?theme=light       light look for presentations
    ?dev               run in dev mode

Main code

    src/session/       consent, ready, NASA-TLX, switch, feedback and thank-you screens, and the session flow
    src/study/         the study screen (file tree, search, editor, chat, Explored row, Not explored panel, assessment bar)
    src/lib/           log storage (studyLog.ts), orders (order.ts), theme, Monaco setup, data loading
    src/styles/        study colours for the dark and light looks
