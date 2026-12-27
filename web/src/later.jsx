import { lazy, useState } from 'react'

// a component whose code loads apart. Once loaded it renders directly: a lazy one suspends on its first render, and React
// throttles the reveal that follows by 300 ms
export default function later(load) {
  let loaded
  const fetched = () => load().then((view) => (loaded = view))
  const Lazy = lazy(() => fetched().then((view) => ({ default: view })))
  function Later(props) {
    const [View] = useState(() => loaded ?? Lazy)
    return <View {...props} />
  }
  Later.load = fetched
  return Later
}
