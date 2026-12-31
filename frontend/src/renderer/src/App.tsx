import { useCallback, useEffect, useState } from 'react'
import type { AI, Build, Result } from '../../shared/types'
import { Building } from './Building'
import { Chat } from './Chat'
import { Files } from './Files'
import { Home } from './Home'
import { EMPTY_DRAFT, NewAIForm, type Draft } from './NewAIForm'
import { Overview, type ChatStart } from './Overview'
import type { PickedFile } from './picked'
import { Settings } from './Settings'
import { Sidebar } from './Sidebar'
import { useModel } from './useModel'

type Screen = 'home' | 'new' | 'build' | 'overview' | 'chat' | 'files' | 'settings'

const ASK_EVERY = 500

export function App() {
  const [screen, setScreen] = useState<Screen>('home')
  // The next three are kept here, so a stopped or failed build does not lose
  // what was entered.
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT)
  const [picked, setPicked] = useState<PickedFile[]>([])
  const [problem, setProblem] = useState<string | null>(null)

  const [build, setBuild] = useState<Build | null>(null)
  /** The AI of the overview, chat and files screens. */
  const [ai, setAI] = useState<AI | null>(null)
  const [chatStart, setChatStart] = useState<ChatStart>(null)
  /** Where the files screen leads back to. */
  const [filesFrom, setFilesFrom] = useState<'overview' | 'chat'>('overview')
  const [all, setAll] = useState<Result<AI[]> | null>(null)

  const model = useModel()

  const running = build?.state === 'building'

  // Finds a running build again if the screens were reloaded.
  useEffect(() => {
    window.priai.getBuild().then((result) => {
      if (result.ok && result.data?.state === 'building') setBuild(result.data)
    })
  }, [])

  useEffect(() => {
    if (!running) return
    let active = true
    let timer: number

    const ask = async () => {
      const result = await window.priai.getBuild()
      if (!active) return
      if (result.ok && result.data) {
        setBuild(result.data)
      } else {
        // The backend stopped, and the build with it.
        const text = result.ok ? 'PriAI restarted while it was building.' : result.problem
        setBuild((last) => last && { ...last, state: 'failed', problem: text })
      }
      timer = window.setTimeout(ask, ASK_EVERY)
    }

    timer = window.setTimeout(ask, ASK_EVERY)
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [running])

  const loadAll = useCallback(() => {
    window.priai.listAIs().then(setAll)
  }, [])

  // Home, and the list beside the screens of one AI.
  const showsAll = ['home', 'overview', 'chat', 'files'].includes(screen)

  // Also when a build ends, because then there is a new AI.
  useEffect(() => {
    if (showsAll) loadAll()
  }, [showsAll, loadAll, build?.state])

  // Newest first, where a finished build already is.
  const ais = all?.ok
    ? all.data
        .filter(({ id }) => id !== build?.ai_id && id !== build?.replaces)
        .sort((a, b) => b.created_at.localeCompare(a.created_at))
    : []

  /** Opens a screen of an AI, in its newest state. */
  const openAI = useCallback(async (id: string, on: 'overview' | 'chat' | 'files', start: ChatStart = null) => {
    const result = await window.priai.getAI(id)
    if (result.ok) {
      setAI(result.data)
      setChatStart(start)
      // An AI that can't be read has no chat, but it can be deleted.
      setScreen(result.data.files ? on : 'files')
    } else {
      setScreen('home')
    }
  }, [])

  // On the build screen, a build that did not work leads back to where it was
  // started.
  useEffect(() => {
    if (build?.state !== 'stopped' && build?.state !== 'failed') return
    if (screen === 'build') {
      setProblem(build.problem)
      setBuild(null)
      if (build.kind === 'new') setScreen('new')
      else openAI(build.replaces ?? build.ai_id, 'files')
    } else if (build.state === 'stopped') {
      setBuild(null)
    }
  }, [build, screen, openAI])

  useEffect(() => {
    window.scrollTo(0, 0)
  }, [screen])

  const started = (started: Build) => {
    setProblem(null)
    setBuild(started)
    setScreen('build')
  }

  /** The user has seen that the build is finished. */
  const endBuild = (done: Build) => {
    setBuild(null)
    if (done.kind === 'new') setDraft(EMPTY_DRAFT)
    if (done.kind === 'add') setPicked([])
  }

  const goHome = () => {
    setProblem(null)
    setScreen('home')
  }

  const openNew = () => {
    setProblem(null)
    setScreen('new')
  }

  const openOther = (id: string) => {
    setPicked([])
    setProblem(null)
    openAI(id, 'overview')
  }

  const sidebar = ai && (
    <Sidebar
      ais={ais}
      build={build}
      current={ai.id}
      onOpen={(chosen) => openOther(chosen.id)}
      onOpenBuild={() => setScreen('build')}
      onNew={openNew}
      onSettings={() => setScreen('settings')}
    />
  )

  const openFiles = (id: string, from: 'overview' | 'chat') => {
    setProblem(null)
    setFilesFrom(from)
    openAI(id, 'files')
  }

  if (screen === 'overview' && ai) {
    return (
      <Overview
        key={ai.id}
        ai={ai}
        sidebar={sidebar}
        onBack={goHome}
        onFiles={() => openFiles(ai.id, 'overview')}
        onChat={(start) => openAI(ai.id, 'chat', start)}
      />
    )
  }

  if (screen === 'chat' && ai) {
    return (
      <Chat
        key={ai.id}
        ai={ai}
        start={chatStart}
        sidebar={sidebar}
        onBack={goHome}
        onFiles={() => openFiles(ai.id, 'chat')}
      />
    )
  }

  if (screen === 'files' && ai) {
    return (
      <Files
        key={ai.id}
        ai={ai}
        picked={picked}
        onPicked={(files) => {
          setPicked(files)
          setProblem(null)
        }}
        problem={problem}
        sidebar={sidebar}
        back={!ai.files ? 'All AIs' : filesFrom === 'chat' ? 'Back to chat' : 'Back'}
        onBack={() => {
          setPicked([])
          setProblem(null)
          setChatStart(null)
          setScreen(ai.files ? filesFrom : 'home')
        }}
        onChanged={(changed) => {
          setAI(changed)
          setProblem(null)
          loadAll()
        }}
        onDeleted={() => {
          setPicked([])
          goHome()
        }}
        onStarted={started}
      />
    )
  }

  if (screen === 'settings') {
    return <Settings state={model} onBack={goHome} />
  }

  if (screen === 'new') {
    return (
      <NewAIForm
        draft={draft}
        onChange={(changed) => {
          setDraft(changed)
          setProblem(null)
        }}
        problem={problem}
        onCancel={() => {
          setDraft(EMPTY_DRAFT)
          goHome()
        }}
        onStarted={started}
      />
    )
  }

  if (screen === 'build' && build) {
    return (
      <Building
        build={build}
        onStop={async () => {
          const result = await window.priai.stopBuild()
          if (result.ok && result.data) setBuild(result.data)
        }}
        onHome={() => {
          if (build.state === 'done') endBuild(build)
          setScreen('home')
        }}
        onOpen={() => {
          endBuild(build)
          openAI(build.ai_id, 'chat')
        }}
      />
    )
  }

  return (
    <Home
      result={all}
      ais={ais}
      build={build}
      model={model}
      onRetry={() => {
        setAll(null)
        loadAll()
      }}
      onSettings={() => setScreen('settings')}
      onOpenBuild={() => setScreen('build')}
      onOpen={(chosen) => openOther(chosen.id)}
      onAsk={(chosen) => {
        setPicked([])
        openAI(chosen.id, 'chat')
      }}
      onNew={openNew}
    />
  )
}
