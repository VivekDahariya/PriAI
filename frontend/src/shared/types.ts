export type AIFile = {
  name: string
  /** In bytes. Null when the original file was moved or deleted. */
  size: number | null
}

/** A file that an AI learned from. */
export type KnownFile = AIFile & {
  id: string
  /** When it was added, if PriAI has its own copy. */
  added: string | null
  /** Where the user's own file was, if that is known. */
  original: string | null
  /** Empty when it has none, or when the AI was built by an older version. */
  chapters: Chapter[]
}

export type Chapter = {
  title: string
  /** Null in files without pages. */
  page: number | null
}

export type AI = {
  id: string
  name: string
  /** Older AIs do not have these two. */
  subject?: string
  description?: string
  created_at: string
  /** Null when the saved data of this AI cannot be read. */
  files: KnownFile[] | null
  /** Null when it was never asked anything. */
  last_asked: string | null
}

/** A part of a file that an answer came from. */
export type Source = {
  file: string
  /** Like "page 61" or "Marks, rows 4–5". */
  place: string
  /** Older answers do not have it. */
  chapter?: string | null
  text: string
  /** The sentence in the text that matters. */
  key: string
}

/** A figure of a file that belongs to an answer. */
export type Figure = {
  /** The ID of its file. */
  id: string
  file: string
  page: number
  /** What the file writes under it. */
  caption: string
  box: number[]
}

/** One question and its answer. */
export type Turn = {
  question: string
  /** Empty when the files do not have the answer. */
  answer: string
  /** 'talk' is a reply to something like "hello". */
  match: 'strong' | 'weak' | 'none' | 'talk'
  sources: Source[]
  /** Usually empty. Older answers do not have it. */
  figures?: Figure[]
  /** Sentences that were not shown because the files do not say them. Older answers do not have it. */
  left_out?: number
  /** What each file says, when they do not agree. Otherwise empty. */
  disagreement: (Source & { says: string })[]
  asked_at: string
  /** Stays when the chat is cleared. */
  saved?: boolean
}

export type AnswerEvent =
  /** The next piece of the answer. */
  | { type: 'text'; text: string }
  /** The answer is complete, and the files are still being compared. */
  | { type: 'answer'; turn: Turn }
  | { type: 'end'; turn: Turn }
  | { type: 'error'; problem: string }

/** Every call to the backend either works or says what went wrong. */
export type Result<T> = { ok: true; data: T } | { ok: false; problem: string }

export type NewAI = {
  name: string
  subject: string
  description: string
  /** Where the files are on this computer. */
  paths: string[]
}

export type Details = { name: string; subject: string; description: string }

export type BuildFile = AIFile & {
  /** From 0 to 1. */
  done: number
  /** Pages that show something but have no text, like scans. */
  picture_pages: number[]
}

export type Build = {
  /** A new AI, more files for an AI, or every file of an AI again. */
  kind: 'new' | 'add' | 'again'
  ai_id: string
  /** The AI that stays in use until this one is finished. */
  replaces: string | null
  name: string
  state: 'building' | 'done' | 'stopped' | 'failed'
  stage: 'starting' | 'reading' | 'learning' | 'saving'
  stopping: boolean
  percent: number
  seconds: number
  seconds_left: number | null
  /** Position in files of the one being worked on. */
  file: number | null
  action: 'linking' | 'learning' | null
  page: number | null
  files: BuildFile[]
  problem: string | null
}

/** The model that writes the answers. */
export type Model = {
  name: string
  title: string
  /** Null for a model that PriAI does not offer itself. */
  bytes: number | null
  /** Ollama is the app that runs the model. */
  has_ollama: boolean
  installed: boolean
  download: {
    name: string
    title: string
    done: number
    bytes: number
    seconds_left: number | null
  } | null
  /** Why the last download did not work. */
  problem: string | null
}

export type ModelChoice = {
  name: string
  title: string
  about: string
  bytes: number
  installed: boolean
  chosen: boolean
  warning: string | null
}

export type Storage = { folder: string; bytes: number; ais: number }

export type Look = 'system' | 'light' | 'dark'

export type PriAI = {
  getModel: () => Promise<Result<Model>>
  getModelChoices: () => Promise<Result<ModelChoice[]>>
  chooseModel: (name: string) => Promise<Result<Model>>
  /** The model is used as soon as it is complete. */
  downloadModel: (name: string) => Promise<Result<Model>>
  stopDownload: () => Promise<Result<Model>>
  getOllama: () => Promise<void>
  getStorage: () => Promise<Result<Storage>>
  showStorage: () => Promise<void>
  getLook: () => Promise<Look>
  setLook: (look: Look) => Promise<void>
  /** Opens the web page with the source code. */
  showSource: () => Promise<void>
  getVersion: () => Promise<string>
  listAIs: () => Promise<Result<AI[]>>
  getAI: (id: string) => Promise<Result<AI>>
  changeDetails: (id: string, details: Details) => Promise<Result<AI>>
  removeFile: (id: string, fileId: string) => Promise<Result<AI>>
  deleteAI: (id: string) => Promise<Result<unknown>>
  addFiles: (id: string, paths: string[]) => Promise<Result<Build>>
  buildAgain: (id: string) => Promise<Result<Build>>
  startBuild: (ai: NewAI) => Promise<Result<Build>>
  /** The build that is running, or the last one. Null if there was none. */
  getBuild: () => Promise<Result<Build | null>>
  stopBuild: () => Promise<Result<Build | null>>
  /** Loads the answer model, so the first question does not wait for it. */
  prepareChat: () => Promise<Result<{ problem: string | null }>>
  getChat: (aiId: string) => Promise<Result<Turn[]>>
  /** Returns the saved answers, which stay. */
  clearChat: (aiId: string) => Promise<Result<Turn[]>>
  saveAnswer: (aiId: string, askedAt: string, saved: boolean) => Promise<Result<Turn[]>>
  /** The picture itself, as a data URL. */
  getFigure: (aiId: string, figure: Figure) => Promise<Result<string>>
  /** Ends after the last event, or when the answer is stopped. */
  ask: (aiId: string, question: string, onEvent: (event: AnswerEvent) => void) => Promise<void>
  stopAnswer: () => Promise<void>
  /** Where a file that the user dropped or chose is on this computer. */
  pathOf: (file: File) => string
}
