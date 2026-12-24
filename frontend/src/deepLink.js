import { OBJECTIVE_MODULE, OBJECTIVES, validObjective } from './syllabus'

// Study pages link to /?objective=3.1 or /?module=module3. Anything else in the
// address is ignored, so a bad link opens the normal setup screen.
export function setupFromSearch(search = window.location.search) {
  const params = new URLSearchParams(search)
  const objective = params.get('objective')
  if (validObjective(objective)) return { module: OBJECTIVE_MODULE[objective], objective }
  const module = params.get('module')
  return OBJECTIVES.some((item) => item.module === module) ? { module } : null
}
