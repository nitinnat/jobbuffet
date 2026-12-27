// what a person types for money: "200k", "$200,000", "1.2m" or "200"
export function amountOf(text) {
  const found = text.replace(/[\s,$]/g, '').match(/^(\d+(?:\.\d*)?)([km]?)/i)
  return found ? Math.round(Number(found[1]) * ({ k: 1e3, m: 1e6 }[found[2].toLowerCase()] ?? 1)) : null
}
