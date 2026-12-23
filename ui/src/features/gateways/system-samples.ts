type Volume = { name: string; used: number; total: number }

// One sample per minute, only for the local example inventory.
function sampleMetrics(cpu: number, memory: number, volumes: Volume[]) {
  const history = (value: number, variation: number) =>
    Array.from({ length: 31 }, (_, i) => {
      const phase = i + value
      const change =
        Math.sin(phase * 0.52) +
        0.55 * Math.sin(phase * 2.2) +
        (phase % 13 === 0 ? 2.6 : 0)
      return i === 30
        ? value
        : Math.min(100, Math.max(1, value + variation * change))
    })
  return {
    cpuHistory: history(cpu, 5),
    memoryHistory: history(memory, 2),
    volumes,
  }
}

export const sampleNodes = [
  {
    id: 'studio',
    name: 'Studio Mac',
    host: 'bbc123',
    os: 'macOS',
    cpu: '8 cores',
    ram: 16,
    location: 'Apple silicon',
    ...sampleMetrics(23, 61, [{ name: 'Macintosh HD', used: 241, total: 512 }]),
  },
  {
    id: 'laptop',
    name: 'Work laptop',
    host: 'bbc123',
    os: 'Windows 11',
    cpu: '12 cores',
    ram: 32,
    location: 'Intel Core i7',
    ...sampleMetrics(9, 38, [
      { name: 'C:', used: 317, total: 512 },
      { name: 'D:', used: 125, total: 512 },
    ]),
  },
  {
    id: 'desktop',
    name: 'Office desktop',
    host: 'bef456',
    os: 'Ubuntu 24.04 LTS',
    cpu: '8 cores',
    ram: 32,
    location: 'AMD Ryzen 7',
    ...sampleMetrics(31, 49, [
      { name: '/', used: 138, total: 512 },
      { name: '/data', used: 362, total: 1024 },
    ]),
  },
]
export function sampleHost(id: string) {
  const scout = id === 'bbc123'
  return {
    os: 'Ubuntu 24.04 LTS',
    cpu: '2 vCPU',
    ram: 8,
    location: 'Vultr · Sydney',
    ...sampleMetrics(scout ? 18 : 7, scout ? 35 : 27, [
      { name: '/', used: scout ? 42 : 12, total: 100 },
    ]),
  }
}
