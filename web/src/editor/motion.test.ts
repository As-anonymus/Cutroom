import { expect, test } from 'vitest'
import { flicker, punchZoom } from '../../../shared/compositor'

test('grain changes evenly at every frame rate', () => {
  for (const [fps, every] of [[24, 1], [25, 1], [30, 1], [50, 2], [60, 2]])
    for (let i = 0; i < 2000; i++) expect(flicker(i / fps, fps)).toBe(Math.floor(i / every))
})
test('a punch-in keeps moving on both sides of its jump', () => {
  const step = 0.01, a = 0.1
  for (let i = 0; i < 100; i++) expect(punchZoom((i + 1) * step, a) - punchZoom(i * step, a)).toBeGreaterThan(a * step * 0.99)
})
