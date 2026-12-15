import { describe, expect, it } from 'vitest'
import { defaults, filterChannels, tally, type Channel } from './model'

const channel: Channel = {
  id: 'sub-1', channel: 'channel-1', name: 'The Coding Station', description: 'Python tutorials',
  image: null, url: 'https://www.youtube.com/channel/channel-1', subscribers: 140, videos: 10,
  subscribed: '2025-03-01T00:00:00Z', uploaded: null, watched: null, category: 'Programming', override: null,
  suggestion: 'Programming', activity: 'Unknown', recommendation: 'Unclassified', reasons: [],
}

describe('channel filters', () => {
  it('combines search, activity, subscriber count and inclusive dates', () => {
    expect(filterChannels([channel], {
      ...defaults, search: '  python ', activity: 'Unknown', min: '140',
      subscribedAfter: '2025-03-01', subscribedBefore: '2025-03-01',
    }, 'name', false)).toEqual([channel])
    expect(filterChannels([channel], { ...defaults, uploadedBefore: '2025-03-01' }, 'name', false)).toEqual([])
  })

  it('sorts known counts ahead of unknown counts', () => {
    const hidden = { ...channel, id: 'sub-2', subscribers: null }
    expect(filterChannels([hidden, channel], defaults, 'subscribers', true)).toEqual([channel, hidden])
    expect(tally([hidden, channel], row => row.activity)).toEqual([['Unknown', 2]])
  })
})
