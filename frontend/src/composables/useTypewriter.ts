/** 打字机呈现：仅作用于新增的面试官消息，支持跳过与减少动画偏好。 */
import { onScopeDispose, shallowRef } from 'vue'

export interface TypewriterOptions {
  charIntervalMs?: number
  chunkSize?: number
  maxTicks?: number
}

export function useTypewriter(options: TypewriterOptions = {}) {
  const { charIntervalMs = 20, chunkSize = 2, maxTicks = 120 } = options

  const displayed = shallowRef('')
  const playing = shallowRef(false)
  let characters: string[] = []
  let cursor = 0
  let timerId: number | undefined

  function stopTimer() {
    if (timerId === undefined) return
    window.clearInterval(timerId)
    timerId = undefined
  }

  function play(text: string) {
    stopTimer()
    characters = Array.from(text)
    if (
      characters.length === 0 ||
      window.matchMedia('(prefers-reduced-motion: reduce)').matches
    ) {
      displayed.value = text
      playing.value = false
      return
    }

    const step = Math.max(chunkSize, Math.ceil(characters.length / maxTicks))
    cursor = 0
    displayed.value = ''
    playing.value = true
    timerId = window.setInterval(() => {
      const next = Math.min(characters.length, cursor + step)
      displayed.value += characters.slice(cursor, next).join('')
      cursor = next
      if (cursor >= characters.length) {
        stopTimer()
        playing.value = false
      }
    }, charIntervalMs)
  }

  function skip() {
    if (!playing.value) return
    stopTimer()
    displayed.value = characters.join('')
    playing.value = false
  }

  function reset() {
    stopTimer()
    characters = []
    cursor = 0
    displayed.value = ''
    playing.value = false
  }

  onScopeDispose(stopTimer)

  return { displayed, playing, play, skip, reset }
}
