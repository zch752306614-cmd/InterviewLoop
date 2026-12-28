/** 面试计时：以服务端 started_at 为基准，刷新或断线重连后继续累计。 */
import { computed, onScopeDispose, shallowRef, watch, type Ref } from 'vue'

import type { SessionRead } from '@/api/session'
import { formatDuration, parseUtcTimestamp } from '@/utils/interviewTiming'

export function useInterviewTimer(session: Readonly<Ref<SessionRead | null>>) {
  const elapsedSeconds = shallowRef(0)
  const running = shallowRef(false)
  let timerId: number | undefined

  function stopTimer() {
    if (timerId === undefined) return
    window.clearInterval(timerId)
    timerId = undefined
  }

  function sync() {
    const current = session.value
    const start = parseUtcTimestamp(current?.started_at)
    if (!current || current.status === 'created' || start === null) {
      elapsedSeconds.value = 0
      running.value = false
      return
    }

    const frozen = parseUtcTimestamp(current.ended_at) ?? parseUtcTimestamp(current.paused_at)
    const isFinished = current.status === 'completed' || current.status === 'cancelled'
    const end = isFinished ? (frozen ?? start) : (frozen ?? Date.now())
    running.value = !isFinished && frozen === null
    elapsedSeconds.value = Math.max(0, Math.floor((end - start) / 1000))
  }

  watch(
    () => [
      session.value?.status,
      session.value?.started_at,
      session.value?.paused_at,
      session.value?.ended_at,
    ],
    () => {
      sync()
      stopTimer()
      if (running.value) timerId = window.setInterval(sync, 1000)
    },
    { immediate: true },
  )

  onScopeDispose(stopTimer)

  return {
    elapsedSeconds: elapsedSeconds as Readonly<typeof elapsedSeconds>,
    elapsedLabel: computed(() => formatDuration(elapsedSeconds.value)),
    running: running as Readonly<typeof running>,
  }
}
