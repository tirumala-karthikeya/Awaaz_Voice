import type { TemplateField } from './types'

/** Same rule as the server's flow_engine.is_active: a follow-up shows only once its trigger is answered. */
export function isActive(f: Pick<TemplateField, 'show_if'>, data: Record<string, unknown>): boolean {
  if (!f.show_if)
    return true
  const cur = data[f.show_if.field]
  if (cur === undefined || cur === null || cur === '')
    return false
  const v = f.show_if.value
  switch (f.show_if.op) {
    case '==': return cur === v
    case '!=': return cur !== v
    case '>': return Number(cur) > Number(v)
    case '>=': return Number(cur) >= Number(v)
    case '<': return Number(cur) < Number(v)
    case '<=': return Number(cur) <= Number(v)
    default: return true
  }
}
