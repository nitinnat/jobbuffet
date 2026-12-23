// Bento building blocks. A tone names what a surface means: decide (ink, the thing being decided on), progress (lime, your
// progress and the primary action, always with ink text), urgent (orange, interviews and anything due), people (blue,
// people and replies), neutral (white, plain data). Segmented takes { value, label, href? } options and renders links when they
// have hrefs; Sheet is a bottom sheet on phones and a centred panel from 640px.
export { Tile, Label, BigNumber, Chip } from './Tile'
export { default as Button, button } from './Button'
export { default as Segmented } from './Segmented'
export { default as Sheet } from './Sheet'
