/** 回答草稿自动保存：按用户与会话隔离，输入防抖落盘，提交后清空。 */
import { onScopeDispose, ref, shallowRef, watch, type Ref } from 'vue'

import { clearDraft, readDraft, writeDraft } from '@/utils/interviewTiming'

export interface InterviewDraftOptions {
  delayMs?: number
}

export function useInterviewDraft(key: Readonly<Ref<string>>, options: InterviewDraftOptions = {}) {
  const { delayMs = 300 } = options

  const draft = ref('')
  const savedAt = shallowRef<number | null>(null)
  let loadedContent = ''
  let pendingTimer: number | undefined

  function persist(targetKey: string, content: string) {
    savedAt.value = content ? writeDraft(targetKey, content) : null
  }

  function cancelPending() {
    if (pendingTimer === undefined) return
    window.clearTimeout(pendingTimer)
    pendingTimer = undefined
  }

  function load(currentKey: string) {
    const snapshot = readDraft(currentKey)
    loadedContent = snapshot?.content ?? ''
    draft.value = loadedContent
    savedAt.value = snapshot?.savedAt ?? null
  }

  watch(
    key,
    (nextKey, previousKey) => {
      if (previousKey && draft.value !== loadedContent) {
        persist(previousKey, draft.value)
      }
      cancelPending()
      // key 为空表示登录用户尚未就绪，先不读写草稿避免跨账号串写。
      if (!nextKey) {
        loadedContent = ''
        draft.value = ''
        savedAt.value = null
        return
      }
      load(nextKey)
    },
    { immediate: true },
  )

  watch(draft, (value) => {
    if (!key.value || value === loadedContent) return
    cancelPending()
    const currentKey = key.value
    pendingTimer = window.setTimeout(() => {
      pendingTimer = undefined
      loadedContent = value
      persist(currentKey, value)
    }, delayMs)
  })

  function flushNow() {
    if (pendingTimer === undefined || !key.value || draft.value === loadedContent) return
    cancelPending()
    loadedContent = draft.value
    persist(key.value, draft.value)
  }

  function clear() {
    cancelPending()
    if (key.value) clearDraft(key.value)
    loadedContent = ''
    draft.value = ''
    savedAt.value = null
  }

  // 刷新或关闭页面时同步落盘，避免防抖窗口内的输入丢失。
  window.addEventListener('beforeunload', flushNow)

  onScopeDispose(() => {
    flushNow()
    window.removeEventListener('beforeunload', flushNow)
  })

  return { draft, savedAt, clear }
}
