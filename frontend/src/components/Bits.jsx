export function Badge({ cls = '', children }) { return <span className={`badge ${cls}`}>{children}</span> }
export function Progress({ done, total }) {
  return <div className="progress" aria-label={`${done}/${total}`}>{Array.from({ length: total }, (_, i) => <i key={i} className={i < done ? 'on' : ''} />)}</div>
}
