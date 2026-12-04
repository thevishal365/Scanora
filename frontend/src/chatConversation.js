export const CHAT_SAFETY_NOTE = 'Educational information only. Discuss medical decisions with a qualified healthcare professional.'

export function measurementReference(finding) {
  if (!/^source-[1-9]\d*$/.test(finding?.sourceId) || !Number.isSafeInteger(finding?.ordinal)) return null
  return finding.sourceId + ':' + finding.ordinal
}

export function readChatReply(data, analysisId, generationId, resolveCitation) {
  if (data?.version !== 2 || data.analysis_version !== analysisId || data.generation_id !== generationId ||
      typeof data.answer !== 'string' || !data.answer.trim() || data.answer.length > 3600 ||
      !['report', 'education', 'insufficient', 'safety', 'urgent'].includes(data.kind) ||
      !['en', 'hi', 'hi-Latn'].includes(data.language) || !Array.isArray(data.citations) ||
      data.citations.length > 6 || (data.kind === 'report' && !data.citations.length) ||
      data.citations.some((citation) => !resolveCitation?.(citation))) return null
  return { ...data, answer: data.answer.trim() }
}

export function historyBefore(messages, userId) {
  const index = messages.findIndex((message) => message.id === userId)
  return (index === -1 ? messages : messages.slice(0, index))
    .filter((item) => item.state === 'completed' && item.role === 'user')
    .slice(-8).map((item) => ({ role: item.role, content: item.text.slice(0, 1600) }))
}
