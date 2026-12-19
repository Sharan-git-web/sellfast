export function LeafIcon({ size = 20, color = '#ffffff' }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M19.5 4.5C13.5 4.5 7 7.5 5.2 13.5c-.5 1.7-.4 3.3.1 4.6 1.3.5 2.9.6 4.6.1 6-1.8 9-8.3 9.6-13.7Z"
        fill={color}
      />
      <path
        d="M5 19c2.8-2.8 6.4-5.7 10.5-8"
        stroke="#245b3e"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
    </svg>
  )
}

export function PinIcon({ size = 14, color = '#1c8a56' }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M12 2.25c-4.14 0-7.5 3.3-7.5 7.36 0 5.13 6.53 11.4 6.81 11.67.39.37.99.37 1.38 0 .28-.27 6.81-6.54 6.81-11.67 0-4.06-3.36-7.36-7.5-7.36Zm0 10.1a2.75 2.75 0 1 1 0-5.5 2.75 2.75 0 0 1 0 5.5Z"
        fill={color}
      />
    </svg>
  )
}

export function MicIcon({ size = 40, color = '#ffffff' }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="9" y="2.5" width="6" height="11" rx="3" fill={color} />
      <path
        d="M5.5 11a6.5 6.5 0 0 0 13 0"
        stroke={color}
        strokeWidth="2.1"
        strokeLinecap="round"
      />
      <path d="M12 17.5V21" stroke={color} strokeWidth="2.1" strokeLinecap="round" />
      <path d="M8.5 21h7" stroke={color} strokeWidth="2.1" strokeLinecap="round" />
    </svg>
  )
}

export function KeyboardIcon({ size = 19, color = '#1a5a38' }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="2.5" y="5.5" width="19" height="13" rx="2.5" stroke={color} strokeWidth="1.9" />
      <circle cx="6.5" cy="9.5" r="1" fill={color} />
      <circle cx="10.2" cy="9.5" r="1" fill={color} />
      <circle cx="13.8" cy="9.5" r="1" fill={color} />
      <circle cx="17.5" cy="9.5" r="1" fill={color} />
      <circle cx="6.5" cy="13" r="1" fill={color} />
      <circle cx="10.2" cy="13" r="1" fill={color} />
      <circle cx="13.8" cy="13" r="1" fill={color} />
      <circle cx="17.5" cy="13" r="1" fill={color} />
      <path d="M8.5 16h7" stroke={color} strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  )
}

export function CloseIcon({ size = 18, color = 'currentColor' }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M6 6l12 12M18 6L6 18" stroke={color} strokeWidth="2.2" strokeLinecap="round" />
    </svg>
  )
}

export function SendIcon({ size = 18, color = 'currentColor' }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M3.5 11.2 20.1 4.1c.6-.25 1.2.35.95.95l-7.1 16.6c-.28.66-1.24.6-1.44-.08l-1.9-6.2-6.2-1.9c-.68-.2-.74-1.16-.08-1.44Z"
        fill={color}
      />
    </svg>
  )
}

export function StopIcon({ size = 18, color = '#ffffff' }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="6" y="6" width="12" height="12" rx="2.5" fill={color} />
    </svg>
  )
}
