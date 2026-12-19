type HouseSet = 'coast' | 'alpine' | 'orbit'
type Pixel = readonly [x: number, y: number, width: number, height: number, color: number]
type Paint = (...pixel: Pixel) => void

const houseSetArt: Record<HouseSet, Record<PlanArt, string>> = {
  coast: { small: 'Beach hut on stilts', large: 'Beach lodge with an open lounge and pool', cluster: 'Seafront apartments with balconies', local: 'Surf van with a board on the roof' },
  alpine: { small: 'Snowy A-frame cabin', large: 'Ski lodge with a fireside lounge', cluster: 'Chalet apartments on a snowy slope', local: 'Tracked snow camper' },
  orbit: { small: 'Landing pod', large: 'Crew habitat with a shared greenhouse', cluster: 'Orbital apartments with a ring deck', local: 'Moon rover with its own antenna' },
}

const houseSetPalettes: Record<HouseSet, string[]> = {
  coast: [...COAST_PALETTE],
  alpine: ['#242b3d', '#465b78', '#86a2c0', '#c5d6e9', '#f0efea', '#ffba69', '#bb705b', '#718298'],
  orbit: ['#21243c', '#4a3978', '#846eca', '#b39bee', '#c6f4de', '#79dcd0', '#e9be75', '#5a6091'],
}

function isHouseSet(theme: string | null): theme is HouseSet {
  return theme === 'coast' || theme === 'alpine' || theme === 'orbit'
}

function paintAlpine(art: PlanArt, box: Paint) {
  box(3,25,34,2,2)
  box(4,24,33,1,3)
  if (art === 'small') {
    box(26,12,2,9,7)
    box(26,11,2,1,4)
    for (let row = 0; row < 17; row++) {
      const half = Math.floor(row * .62)
      box(20 - half, 7 + row, half * 2 + 1, 1, row < 6 ? 4 : 3)
      if (row > 4) box(22 - half, 7 + row, Math.max(1, half * 2 - 3), 1, 1)
    }
    box(18,17,5,3,5)
    box(19,20,3,4,6)
  } else if (art === 'large') {
    box(5,13,30,11,6)
    box(4,11,32,2,2)
    box(6,9,28,2,3)
    box(9,7,22,2,4)
    box(15,4,10,3,3)
    box(17,3,6,1,4)
    box(8,14,5,4,5)
    box(27,14,5,4,5)
    box(14,13,12,9,0)
    box(15,14,10,1,5)
    box(15,19,3,2,6)
    box(22,19,3,2,6)
    box(19,17,2,3,5)
    box(17,21,6,1,3)
    box(6,22,7,1,3)
    box(27,22,7,1,3)
  } else if (art === 'cluster') {
    box(7,14,26,10,6)
    box(8,12,24,2,2)
    box(11,8,19,14,6)
    box(10,7,22,2,3)
    box(13,5,16,2,4)
    box(16,3,10,2,3)
    for (const floor of [10, 14, 18]) {
      for (const x of [13, 18, 23, 28]) box(x, floor, 2, 2, 5)
      box(11, floor + 2, 21, 1, 1)
    }
    box(18,21,6,3,0)
    box(20,21,2,3,5)
  } else {
    box(7,10,20,10,6)
    box(10,8,15,2,4)
    box(27,13,5,7,3)
    box(32,16,4,4,6)
    box(9,12,6,5,0)
    box(10,13,4,3,5)
    box(19,12,4,4,5)
    box(28,13,4,4,0)
    box(7,20,28,4,0)
    box(9,21,24,2,7)
    for (const x of [11, 16, 21, 26, 31]) box(x,21,2,2,3)
    box(9,24,23,1,1)
  }
}

function paintOrbit(art: PlanArt, box: Paint) {
  box(4,7,1,1,5)
  box(34,5,1,1,3)
  box(30,2,1,1,4)
  box(6,16,1,1,3)
  box(5,25,30,1,7)
  if (art === 'small') {
    box(16,8,9,2,3)
    box(12,10,17,3,2)
    box(9,13,23,8,2)
    box(12,14,17,6,0)
    box(16,15,9,3,5)
    box(25,15,2,3,1)
    box(10,21,21,1,3)
    box(13,22,2,3,7)
    box(26,22,2,3,7)
    box(19,5,2,3,6)
  } else if (art === 'large') {
    box(5,16,31,7,2)
    box(7,13,13,8,1)
    box(9,10,9,3,3)
    box(8,14,11,4,4)
    box(10,14,1,4,1)
    box(16,14,1,4,1)
    box(12,16,2,2,5)
    box(23,9,9,4,3)
    box(20,12,15,9,2)
    box(22,13,11,6,0)
    box(24,15,7,2,5)
    box(7,23,28,1,7)
    box(10,24,3,1,3)
    box(29,24,3,1,3)
    box(25,5,1,4,7)
    box(24,5,3,1,6)
  } else if (art === 'cluster') {
    box(18,4,5,21,7)
    box(15,6,11,3,3)
    box(19,1,2,3,6)
    for (const y of [9, 13, 17, 21]) {
      box(12, y, 17, 3, 2)
      for (const x of [14, 18, 22, 26]) box(x, y + 1, 2, 1, 4)
    }
    box(7,17,7,2,3)
    box(28,16,7,2,3)
    box(9,19,6,1,7)
    box(27,18,6,1,7)
    box(16,24,9,1,1)
  } else {
    box(6,15,28,6,2)
    box(12,10,15,5,3)
    box(14,11,10,4,0)
    box(15,12,7,2,5)
    box(28,9,1,6,7)
    box(27,8,4,1,6)
    box(30,16,3,2,4)
    box(8,20,5,5,0)
    box(27,20,5,5,0)
    box(9,21,3,3,7)
    box(28,21,3,3,7)
    box(14,20,12,1,3)
  }
}

function paintHouseSet(theme: HouseSet, art: PlanArt, box: Paint) {
  if (theme === 'coast') paintCoast(art, box)
  else if (theme === 'alpine') paintAlpine(art, box)
  else paintOrbit(art, box)
}
