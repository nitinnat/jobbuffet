const edge = 72

function scroller(element) {
  for (let node = element.parentElement; node; node = node.parentElement)
    if (node.scrollHeight > node.clientHeight && /auto|scroll/.test(getComputedStyle(node).overflowY)) return node
  return document.scrollingElement
}

// Drags one unit of a column to another place in it. Each unit is the elements it is made of. Nothing moves in the document
// until the drop: a handle whose row moves under it would lose the pointer.
export function drag(event, units, from, drop) {
  if (event.button) return
  event.preventDefault()
  const handle = event.currentTarget
  const { pointerId, clientY: origin } = event
  const frame = units[0][0].parentElement
  const page = scroller(frame)
  const rects = units.map((unit) => {
    const boxes = unit.map((element) => element.getBoundingClientRect())
    return { top: Math.min(...boxes.map((box) => box.top)), bottom: Math.max(...boxes.map((box) => box.bottom)) }
  })
  const zero = frame.getBoundingClientRect().top
  const own = rects[from]
  const step = own.bottom - own.top + (units.length > 1 ? rects[1].top - rects[0].bottom : 0)
  // a line goes where the pointer is; something tall goes where its own edges are, which a pointer at its top is far from
  const tall = own.bottom - own.top > 160
  const near = ({ top, bottom }) => Math.min((bottom - top) / 2, 40)
  const lift = (unit, y) => unit.forEach((element) => (element.style.transform = y ? `translateY(${y}px)` : ''))
  let [pointer, to, frameId] = [origin, from, 0]

  function place() {
    const by = pointer - origin - (frame.getBoundingClientRect().top - zero)
    const [top, bottom] = tall ? [own.top + by, own.bottom + by] : [origin + by, origin + by]
    to = from
    while (to + 1 < rects.length && bottom > rects[to + 1].top + near(rects[to + 1])) to++
    while (to > 0 && to <= from && top < rects[to - 1].bottom - near(rects[to - 1])) to--
    units.forEach((unit, index) => lift(unit, index === from ? by : index > from && index <= to ? -step : index < from && index >= to ? step : 0))
  }
  function tick() {
    const past = pointer < edge ? pointer - edge : Math.max(0, pointer - innerHeight + edge)
    if (past) {
      page.scrollBy(0, past / 5)
      place()
    }
    frameId = requestAnimationFrame(tick)
  }
  const listening = new AbortController()
  function end(dropped) {
    if (listening.signal.aborted) return
    listening.abort()
    cancelAnimationFrame(frameId)
    units.forEach((unit) => lift(unit, ''))
    units[from].forEach((element) => delete element.dataset.dragging)
    if (dropped && to !== from) drop(to)
  }
  const on = (target, name, act) => target.addEventListener(name, act, { signal: listening.signal, capture: true })
  on(window, 'pointermove', (moved) => {
    if (moved.pointerId !== pointerId) return
    pointer = moved.clientY
    place()
  })
  on(window, 'pointerup', (moved) => moved.pointerId === pointerId && end(true))
  on(window, 'pointercancel', (moved) => moved.pointerId === pointerId && end(false))
  on(window, 'blur', (left) => left.target === window && end(false))
  on(window, 'keydown', (key) => {
    if (key.key !== 'Escape') return
    key.preventDefault()
    key.stopPropagation()
    end(false)
  })
  on(handle, 'lostpointercapture', () => end(false))
  handle.setPointerCapture(pointerId)
  units[from].forEach((element) => (element.dataset.dragging = ''))
  frameId = requestAnimationFrame(tick)
}
