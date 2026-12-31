import type { ReactNode } from 'react'

/** Shows an answer: paragraphs, and lines starting with "- " as a list. */
export function AnswerText({ text }: { text: string }) {
  const blocks: ReactNode[] = []
  let points: string[] = []

  const endList = () => {
    if (points.length === 0) return
    blocks.push(
      <ul key={blocks.length} className="flex list-disc flex-col gap-1.5 pl-5.5">
        {points.map((point, i) => (
          <li key={i}>{point}</li>
        ))}
      </ul>
    )
    points = []
  }

  for (const line of plain(text).split('\n')) {
    const point = line.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)/)
    if (point) {
      points.push(point[1])
    } else if (line.trim()) {
      endList()
      blocks.push(<p key={blocks.length}>{line}</p>)
    }
  }
  endList()

  return <div className="flex flex-col gap-3.5 wrap-anywhere">{blocks}</div>
}

const SYMBOLS: Record<string, string> = {
  times: '×',
  cdot: '·',
  div: '÷',
  pm: '±',
  leq: '≤',
  geq: '≥',
  neq: '≠',
  approx: '≈',
  infty: '∞',
  rightarrow: '→',
  to: '→',
  alpha: 'α',
  beta: 'β',
  gamma: 'γ',
  delta: 'δ',
  Delta: 'Δ',
  epsilon: 'ε',
  varepsilon: 'ε',
  theta: 'θ',
  lambda: 'λ',
  mu: 'μ',
  pi: 'π',
  rho: 'ρ',
  sigma: 'σ',
  Sigma: 'Σ',
  phi: 'φ',
  Phi: 'Φ',
  omega: 'ω',
  Omega: 'Ω'
}

/**
 * The model is told to write plain text, but sometimes still writes bold
 * marks or formulas like \frac{Q}{V}.
 */
function plain(text: string): string {
  return text
    .replace(/\*\*(.+?)\*\*/g, '$1')
    .replace(/\\[()[\]]|\$\$?(?=\S)|(?<=\S)\$\$?/g, '')
    .replace(/\\(?:text|mathrm|vec|hat)\{([^{}]*)\}/g, '$1')
    .replace(/\\d?frac\{([^{}]*)\}\{([^{}]*)\}/g, '$1 / $2')
    .replace(/\\sqrt\{([^{}]*)\}/g, '√($1)')
    .replace(/\\([A-Za-z]+)/g, (whole, name: string) => SYMBOLS[name] ?? whole)
    .replace(/([_^])\{([^{}]*)\}/g, '$1$2')
}
