import { useEffect, useState } from 'react'

const query = matchMedia('(min-width: 640px)')

// true from 640px, where pages that are sheets on a phone open in place
export default function useWide() {
  const [wide, setWide] = useState(query.matches)
  useEffect(() => {
    const change = () => setWide(query.matches)
    query.addEventListener('change', change)
    return () => query.removeEventListener('change', change)
  }, [])
  return wide
}
