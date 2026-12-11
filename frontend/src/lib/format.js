// Отображение статусов и дат в едином стиле панели.
export const INCIDENT_STATUSES = {
  new: 'Новое',
  review: 'На рассмотрении',
  in_work: 'Принято в работу',
  confirmed: 'Подтверждено',
  rejected: 'Отклонено',
  closed: 'Закрыто',
}

export const LIGHT_STATUS = {
  OK: { title: 'Норма', kind: 'success' },
  WARNING: { title: 'Проверить', kind: 'warning' },
  ALERT: { title: 'Тревога', kind: 'danger' },
  NOT_FOUND: { title: 'Не виден', kind: 'muted' },
  DETECTED: { title: 'Обнаружен', kind: 'info' },
}

export const CATALOG_STATUS = {
  ok: { title: 'Норма', kind: 'success' },
  warning: { title: 'Проверить', kind: 'warning' },
  alert: { title: 'Тревога', kind: 'danger' },
  not_found: { title: 'Не виден', kind: 'muted' },
}

export function formatDateTime(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('ru-RU', {
    day: '2-digit', month: '2-digit', year: 'numeric',
    hour: '2-digit', minute: '2-digit',
  })
}

export function formatTime(value) {
  if (!value) return '—'
  return new Date(value).toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' })
}

export function severityTitle(severity) {
  return severity === 'alert' ? 'Тревога' : 'Предупреждение'
}

export function kindTitle(kind) {
  if (kind === 'car') return 'Транспортный'
  if (kind === 'pedestrian') return 'Пешеходный'
  return kind || '—'
}

export function mountTitle(mount) {
  return { pole: 'Столб', hanging: 'Подвесной', unknown: 'Не определено' }[mount] || mount || '—'
}

const ANALYSIS_STATUS_TITLES = {
  done: 'Готово',
  processing: 'Обрабатывается',
  pending: 'В очереди',
  error: 'Ошибка',
}

export function formatAnalysisStatus(status) {
  return ANALYSIS_STATUS_TITLES[status] || '—'
}
