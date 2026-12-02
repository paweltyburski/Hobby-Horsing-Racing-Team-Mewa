import type { ReactNode } from 'react'
import Icon from './Icon'

export type MenuItem =
  | { kind: 'toggle'; label: string; hint?: string; on: boolean; onToggle: () => void }
  | { kind: 'link'; label: string; hint?: string; icon?: string; onClick: () => void }
  | { kind: 'info'; label: string; body: ReactNode }

/** Menu funkcji dodatkowych jak w Windy: okrągły przycisk otwiera panel z listą. */
export default function MenuDrawer({ open, onClose, items }: { open: boolean; onClose: () => void; items: MenuItem[] }) {
  if (!open) return null
  return (
    <div className="menu" role="dialog" aria-label="Menu" onClick={onClose}>
      <nav className="menu__panel" onClick={e => e.stopPropagation()}>
        <header className="menu__head">
          <b>Menu</b>
          <button className="iconbtn iconbtn--flat" onClick={onClose} aria-label="Zamknij menu"><Icon name="close" /></button>
        </header>
        <ul className="menu__list">
          {items.map(it => (
            <li key={it.label}>
              {it.kind === 'toggle' && (
                <button className="menu__item" role="switch" aria-checked={it.on} onClick={it.onToggle}>
                  <span><b>{it.label}</b>{it.hint && <small>{it.hint}</small>}</span>
                  <span className={`menu__sw${it.on ? ' is-on' : ''}`} aria-hidden />
                </button>
              )}
              {it.kind === 'link' && (
                <button className="menu__item" onClick={() => { it.onClick(); onClose() }}>
                  <span><b>{it.label}</b>{it.hint && <small>{it.hint}</small>}</span>
                  <Icon name={it.icon ?? 'right'} size={20} />
                </button>
              )}
              {it.kind === 'info' && (
                <div className="menu__info"><b>{it.label}</b><div>{it.body}</div></div>
              )}
            </li>
          ))}
        </ul>
      </nav>
    </div>
  )
}
