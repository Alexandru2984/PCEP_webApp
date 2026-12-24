import { describe, expect, it } from 'vitest'
import { setupFromSearch } from './deepLink'

describe('setupFromSearch', () => {
  it('selects an objective together with its module', () => {
    expect(setupFromSearch('?objective=3.1')).toEqual({
      module: 'module3',
      objective: '3.1',
    })
  })

  it('selects a module', () => {
    expect(setupFromSearch('?module=module2')).toEqual({ module: 'module2' })
  })

  it.each(['', '?objective=9.9', '?module=module9', '?objective=__proto__', '?x=1'])(
    'ignores %j',
    (search) => expect(setupFromSearch(search)).toBeNull()
  )
})
