import type { UserRole } from '../../lib/api/auth'
import type {
  IncidentRecord,
  InvestigationRecord,
  NotificationRecord,
} from '../../lib/api/responseWorkflows'

export type InvestigationDisplayState =
  | { kind: 'processing' }
  | { kind: 'failed'; message: string }
  | { kind: 'unavailable' }
  | { kind: 'report'; record: InvestigationRecord }

export function getInvestigationDisplayState(
  record: InvestigationRecord,
): InvestigationDisplayState {
  if (record.status === 'pending' || record.status === 'running') {
    return { kind: 'processing' }
  }
  if (record.status === 'failed') {
    return { kind: 'failed', message: record.failure?.message ?? 'The investigation did not complete.' }
  }
  return record.response
    ? { kind: 'report', record }
    : { kind: 'unavailable' }
}

export function canStartInvestigation(
  role: UserRole | null | undefined,
  runStatus: string | null,
  submitting: boolean,
): boolean {
  return !submitting
    && runStatus === 'completed'
    && (role === 'farm_admin' || role === 'farm_operator')
}

export function incidentNextStatuses(
  status: IncidentRecord['status'],
): IncidentRecord['status'][] {
  if (status === 'open') return ['acknowledged', 'resolved']
  if (status === 'acknowledged') return ['resolved']
  return []
}

export function countUnreadNotifications(
  notifications: NotificationRecord[],
): number {
  return notifications.filter((notification) => notification.read_at === null).length
}
