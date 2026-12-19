// Coast choreography from arcforgelabs/agent-skills at ec25d275ef94c793e6be5d7a08ac43d8bbc8d7f2.
// The Platform card owns the clock. This module paints the original frames.
import {
  COAST_HEIGHT,
  COAST_PALETTE,
  COAST_WIDTH,
  paintCoast,
  type CoastOption,
} from './coast-plan-art'

export const COAST_CANVAS_WIDTH = 72
export const COAST_CANVAS_HEIGHT = 30
export const COAST_LOOP_MS = 14000
const duration = COAST_LOOP_MS
const artLeft = (COAST_CANVAS_WIDTH - COAST_WIDTH) / 2
const artTop = (COAST_CANVAS_HEIGHT - COAST_HEIGHT) / 2
const stageLeft = -artLeft
const stageRight = COAST_WIDTH + artLeft
const crabOffLeft = stageLeft - 8

type Context = CanvasRenderingContext2D
type Point = [number, number]
type Pixel = [number, number, number, number, number]
type Keyframe = [number, number, number]
type Scene = {
  context: Context
  lighting: ReturnType<typeof planLights>
  apartmentActivity: ReturnType<typeof planApartmentActivity>
}

function pixels(
  context: Context,
  x: number,
  y: number,
  width: number,
  height: number,
  ink: number,
  palette?: readonly string[]
): void
function pixels<P extends Record<string, string>>(
  context: Context,
  x: number,
  y: number,
  width: number,
  height: number,
  ink: keyof P,
  palette: P
): void
function pixels(
  context: Context,
  x: number,
  y: number,
  width: number,
  height: number,
  ink: PropertyKey,
  palette: object = COAST_PALETTE
) {
  context.fillStyle = (palette as Record<PropertyKey, string>)[ink]
  context.fillRect(x, y, width, height)
}

const crabPalette = {
  dark: '#427071',
  shell: '#84c5bb',
  shade: '#5d9693',
  claw: '#b6e2d4',
  eye: '#edf4e4',
}
const crabBody: readonly [
  number,
  number,
  number,
  number,
  keyof typeof crabPalette,
][] = [
  [0, 1, 2, 2, 'dark'],
  [6, 1, 2, 2, 'dark'],
  [1, 2, 6, 2, 'dark'],
  [2, 2, 4, 2, 'shell'],
  [2, 3, 4, 1, 'shade'],
  [2, 1, 1, 1, 'eye'],
  [5, 1, 1, 1, 'eye'],
  [2, 2, 1, 1, 'dark'],
  [5, 2, 1, 1, 'dark'],
]
const crabSteps = [
  [
    [0, 4],
    [2, 4],
    [5, 4],
    [7, 4],
  ],
  [
    [1, 4],
    [3, 4],
    [4, 4],
    [6, 4],
  ],
]

const crabClawOpen = [
  [0, 0, 'claw'],
  [0, 1, 'claw'],
  [1, 1, 'shell'],
] as const
const crabClawClosed = [
  [0, 1, 'shell'],
  [1, 0, 'claw'],
  [1, 1, 'claw'],
] as const
const crabPath: readonly {
  time: number
  x: number
  step?: number
  snap?: boolean
}[] = [
  { time: 550, x: crabOffLeft, step: 105 },
  { time: 3600, x: 18, snap: true },
  { time: 6400, x: 18, step: 110 },
  { time: 7550, x: 12 },
  { time: 8000, x: 12, step: 65 },
  { time: 10400, x: stageRight },
]

function drawCrabClaw(
  context: Context,
  left: number,
  top: number,
  side: 'left' | 'right',
  closed: boolean
) {
  const claw = closed ? crabClawClosed : crabClawOpen
  for (const [x, y, ink] of claw) {
    pixels(
      context,
      left + (side === 'left' ? x : 7 - x),
      top + y,
      1,
      1,
      ink,
      crabPalette
    )
  }
}

function paintCrab(
  context: Context,
  left: number,
  top: number,
  gait: number,
  leftSnaps: boolean,
  rightSnaps: boolean
) {
  for (const [x, y] of crabSteps[gait])
    pixels(context, left + x, top + y, 1, 1, 'dark', crabPalette)
  for (const [x, y, width, height, ink] of crabBody) {
    pixels(context, left + x, top + y, width, height, ink, crabPalette)
  }
  drawCrabClaw(context, left, top, 'left', leftSnaps)
  drawCrabClaw(context, left, top, 'right', rightSnaps)
}

function drawHut(context: Context, time: number) {
  if (time > 1400 && time < 6100) {
    pixels(context, 14, 15, 2, 2, 4)
    pixels(context, 17, 18, 2, 1, 4)
  }
  const nextIndex = crabPath.findIndex((beat) => beat.time > time)
  if (nextIndex <= 0) return

  const start = crabPath[nextIndex - 1]
  const end = crabPath[nextIndex]
  const elapsed = time - start.time
  const left = Math.floor(
    start.x + ((end.x - start.x) * elapsed) / (end.time - start.time)
  )
  const gait = start.step
    ? Math.floor(elapsed / start.step) % crabSteps.length
    : 0
  const snap = start.snap ? Math.floor(elapsed / 175) % 8 : -1
  paintCrab(
    context,
    left,
    23,
    gait,
    snap === 1 || snap === 5,
    snap === 3 || snap === 5
  )
}

function drawLodge(context: Context, time: number, quietWater = false) {
  const phase = Math.floor(time / (quietWater ? 440 : 170))
  const upperRipple = 18 + Math.round(2 * Math.sin(phase * 0.35))
  const lowerRipple = 26 - Math.round(2 * Math.sin(phase * 0.35))
  pixels(context, 16, 23, 18, 1, 6)
  pixels(context, 22, 25, 12, 1, 6)
  if (quietWater) {
    pixels(context, 26 + (phase % 3), 25, 2, 1, 1)
    return
  }
  pixels(context, upperRipple, 23, 7, 1, 7)
  pixels(context, lowerRipple, 25, 7, 1, 2)
  pixels(context, 16 + (phase % 9), 24, 3, 1, 7)
  pixels(context, 28 + (phase % 4), 24, 2, 1, 3)
}

const apartmentWindows: Point[] = [
  [18, 8],
  [23, 8],
  [28, 8],
  [18, 12],
  [23, 12],
  [28, 12],
  [18, 16],
  [23, 16],
  [28, 16],
  [18, 20],
  [23, 20],
  [28, 20],
]

function shuffleWindows() {
  const order = apartmentWindows.slice()
  for (let index = order.length - 1; index > 0; index -= 1) {
    const swap = Math.floor(Math.random() * (index + 1))
    ;[order[index], order[swap]] = [order[swap], order[index]]
  }
  return order
}

function cascadeBeat([x, y]: Point) {
  const floor = (y - 8) / 4
  const room = (x - 18) / 5
  return floor * 240 + room * 140
}

const shutdownOrder = [...apartmentWindows].sort(
  (a, b) => cascadeBeat(a) - cascadeBeat(b)
)

function variedTimes(start: number, end: number, variation: number) {
  const gaps = Array.from(
    { length: apartmentWindows.length - 1 },
    () => 1 + (2 * Math.random() - 1) * variation
  )
  const total = gaps.reduce((sum, gap) => sum + gap, 0)
  let elapsed = 0
  return [
    start,
    ...gaps.map((gap, index) => {
      elapsed += gap
      return index === gaps.length - 1
        ? end
        : start + (elapsed / total) * (end - start)
    }),
  ]
}

function planLights() {
  const turnOn = variedTimes(1100, 9200, 0.4)
  const turnOff = variedTimes(10900, 12800, 0.16)
  return shuffleWindows().map((window, index) => ({
    window,
    on: turnOn[index],
    off: turnOff[shutdownOrder.indexOf(window)],
  }))
}

function drawApartments(
  context: Context,
  time: number,
  lighting: ReturnType<typeof planLights>
) {
  for (const {
    window: [x, y],
    on,
    off,
  } of lighting) {
    const lit = time >= on && time < off
    pixels(context, x, y, 3, 2, lit ? 4 : 0)
    pixels(context, x, y + 1, 3, 1, lit ? 3 : 1)
  }
}

const roadPalette = {
  shoulder: '#48434a',
  asphalt: '#302d33',
  grain: '#3d3840',
}
const vanBody: Pixel[] = []
paintCoast('local', (...rect) => {
  if (rect[1] !== 25) vanBody.push(rect)
})

function paintVanFrame(
  context: Context,
  drift = 0,
  wheelPhase: number | null = null,
  roadPhase = 0
) {
  const width = stageRight - stageLeft
  pixels(context, stageLeft, 24, width, 1, 'shoulder', roadPalette)
  pixels(
    context,
    stageLeft,
    25,
    width,
    context.canvas.height - artTop - 25,
    'asphalt',
    roadPalette
  )
  for (let x = stageLeft - (roadPhase % 12); x < stageRight; x += 12) {
    pixels(context, x, 27, 2, 1, 'grain', roadPalette)
    pixels(context, x + 7, 28, 1, 1, 'grain', roadPalette)
  }
  for (const [x, y, width, height, ink] of vanBody) {
    if (wheelPhase !== null && y === 22 && width === 2 && height === 2) {
      const horizontal = wheelPhase % 2 === 0
      pixels(context, x + drift, y, horizontal ? 2 : 1, horizontal ? 1 : 2, ink)
      pixels(
        context,
        x + drift + (horizontal ? 0 : 1),
        y + (horizontal ? 1 : 0),
        horizontal ? 2 : 1,
        horizontal ? 1 : 2,
        6
      )
    } else {
      pixels(context, x + drift, y, width, height, ink)
    }
  }
}

function drawVan(scene: Scene, time: number) {
  const { context } = scene
  const phase = Math.floor(time / 115)
  const drift = Math.round(Math.sin((2 * Math.PI * time) / duration))
  paintVanFrame(context, drift, phase, phase)
  return drift
}

// Keyframes use whole pixels on the same 40 × 28 grid as the Coast artwork.
function pointAt(path: Keyframe[], time: number): Point | null {
  const next = path.findIndex(([at]) => at > time)
  if (next <= 0) return null
  const [start, x, y] = path[next - 1]
  const [end, nextX, nextY] = path[next]
  const fraction = (time - start) / (end - start)
  return [
    Math.round(x + (nextX - x) * fraction),
    Math.round(y + (nextY - y) * fraction),
  ]
}

const relaxedArms: Pixel[] = [
  [0, 3, 1, 2, 7],
  [4, 3, 1, 2, 7],
]
const reachingArms: Pixel[] = [
  [0, 3, 1, 2, 7],
  [4, 3, 2, 1, 7],
]
const standingLegs: Pixel[] = [
  [1, 4, 1, 2, 6],
  [3, 4, 1, 2, 6],
  [1, 6, 2, 1, 1],
  [3, 6, 2, 1, 1],
]
type Pose = 'rest' | 'sit' | 'tuck' | 'reach'
const personPoses: Record<Pose, { arms: Pixel[]; legs: Pixel[] }> = {
  rest: { arms: relaxedArms, legs: standingLegs },
  sit: {
    arms: relaxedArms,
    legs: [
      [1, 4, 1, 2, 6],
      [2, 5, 1, 1, 6],
      [2, 6, 2, 1, 1],
      [3, 4, 1, 2, 0],
      [4, 5, 1, 1, 0],
      [4, 6, 1, 1, 0],
    ],
  },
  tuck: {
    arms: [
      [0, 4, 2, 1, 7],
      [3, 4, 2, 1, 7],
    ],
    legs: [
      [1, 4, 3, 2, 6],
      [0, 5, 1, 1, 1],
      [3, 6, 2, 1, 1],
    ],
  },
  reach: { arms: reachingArms, legs: standingLegs },
}
const leadStep: { arms: Pixel[]; legs: Pixel[] } = {
  arms: [
    [0, 3, 1, 2, 7],
    [4, 3, 1, 1, 7],
    [5, 4, 1, 1, 7],
  ],
  legs: [
    [1, 4, 1, 3, 1],
    [1, 6, 2, 1, 1],
    [3, 4, 1, 2, 6],
    [4, 6, 2, 1, 6],
  ],
}
const followStep: { arms: Pixel[]; legs: Pixel[] } = {
  arms: [
    [0, 3, 1, 1, 7],
    [4, 3, 1, 2, 7],
  ],
  legs: [
    [2, 4, 1, 2, 1],
    [2, 5, 2, 1, 1],
    [3, 4, 1, 3, 6],
    [3, 6, 2, 1, 6],
  ],
}

// Cooler clothing and dark limbs separate people from the warm Coast scenery.
const figurePalette = [
  '#222632',
  '#393343',
  '#5a9c99',
  '#b3b6d3',
  '#f1c397',
  '#799ec0',
  '#43546b',
  '#dba779',
]

function figurePixel(
  context: Context,
  x: number,
  y: number,
  width: number,
  height: number,
  ink: number
) {
  context.fillStyle = figurePalette[ink]
  context.fillRect(x, y, width, height)
}

function paintFigure(
  context: Context,
  x: number,
  y: number,
  shape: Pixel[],
  width: number,
  mirror = false
) {
  for (const [dx, dy, w, h, ink] of shape) {
    figurePixel(context, x + (mirror ? width - dx - w : dx), y + dy, w, h, ink)
  }
}

function paintPerson(
  context: Context,
  x: number,
  y: number,
  shirt: number,
  arms: Pixel[],
  legs: Pixel[],
  facingLeft = false,
  look = 0
) {
  const head = 1 + look
  const shape: Pixel[] = [
    [head, 0, 3, 1, 0],
    [head, 1, 3, 1, 4],
    [1, 2, 3, 2, shirt],
    ...legs,
    ...arms,
  ]
  if (look) shape.push([head + (look > 0 ? 2 : 0), 1, 1, 1, 1])
  paintFigure(context, x, y, shape, 5, facingLeft)
}

function person(
  context: Context,
  x: number,
  y: number,
  pose: Pose = 'rest',
  shirt = 2,
  look = 0
) {
  const { arms, legs } = personPoses[pose]
  const glancedArms: Pixel[] =
    pose === 'sit' && look
      ? arms.map(([dx, dy, w, h, ink]) => [
          dx,
          dy - Number((look > 0 && dx > 0) || (look < 0 && dx === 0)),
          w,
          h,
          ink,
        ])
      : arms
  paintPerson(context, x, y, shirt, glancedArms, legs, false, look)
}

function walkingPerson(
  context: Context,
  point: Point,
  path: Keyframe[],
  time: number,
  shirt: number,
  holding = false
) {
  const next = path.findIndex(([at]) => at > time)
  const [, x, y] = path[next - 1]
  const [, endX, endY] = path[next]
  if (x === endX && y === endY) {
    person(context, ...point, holding ? 'reach' : 'rest', shirt)
    return
  }
  // Change the stance with distance travelled, so limbs hold when the figure holds.
  const distance = Math.abs(point[0] - x) + Math.abs(point[1] - y)
  const phase = distance % 6
  const stride =
    phase === 1
      ? leadStep
      : phase === 4 || phase === 5
        ? followStep
        : personPoses.rest
  paintPerson(
    context,
    ...point,
    shirt,
    holding ? reachingArms : stride.arms,
    stride.legs,
    endX < x && !holding,
    1
  )
}

function drawSurfer(
  context: Context,
  x: number,
  y: number,
  look: number,
  climbBeat: number | null
) {
  const shape: Pixel[] = [
    [2 + look, 0, 3, 1, 1],
    [2 + look, 1, 3, 2, 4],
    [2, 3, 3, 2, 5],
  ]
  if (look) shape.push([2 + look + (look > 0 ? 2 : 0), 1, 1, 1, 1])
  if (climbBeat !== null) {
    const high = climbBeat % 3
    shape.push([1, high === 0 ? 1 : 3, 1, high === 0 ? 3 : 2, 7])
    shape.push([5, high === 2 ? 1 : 3, 1, high === 2 ? 3 : 2, 7])
    shape.push(
      [2, 5, 1, high === 2 ? 1 : 2, 6],
      [4, 5, 1, high === 0 ? 1 : 2, 6]
    )
    shape.push(
      [1, high === 2 ? 5 : 6, 2, 1, 1],
      [4, high === 0 ? 5 : 6, 2, 1, 1]
    )
  } else {
    shape.push(
      [0, 3, 2, 1, 7],
      [5, look > 0 ? 3 : 4, 2, 1, 7],
      [2, 5, 1, 2, 6],
      [4, 5, 1, 2, 6]
    )
    shape.push([1, 6, 2, 1, 1], [4, 6, 2, 1, 1])
  }
  paintFigure(context, x, y, shape, 7)
}

const dancePath: Keyframe[] = [
  [600, crabOffLeft, 23],
  [2800, 15, 23],
  [3900, 19, 22],
  [5000, 15, 23],
  [6100, 19, 22],
  [7200, 15, 23],
  [8300, 18, 22],
  [9600, 18, 23],
  [12000, stageRight, 23],
]
const chaseCrabPath: Keyframe[] = [
  [700, crabOffLeft, 23],
  [4350, 19, 23],
  [5050, 19, 23],
  [5600, 13, 23],
  [7900, crabOffLeft, 23],
]
const chaseBirdPath: Keyframe[] = [
  [2700, stageRight, 3],
  [4400, 30, 10],
  [5550, 21, 19],
  [6450, 10, 13],
  [8700, stageLeft - 7, 2],
]
const castleCrabPath: Keyframe[] = [
  [850, crabOffLeft, 23],
  [3900, 18, 23],
  [9400, 18, 23],
  [10600, 14, 23],
  [13300, crabOffLeft, 23],
]

function crabDance({ context }: Scene, time: number) {
  const point = pointAt(dancePath, time)
  if (!point) return
  const beat = Math.floor(time / 245)
  const dancing = time >= 2800 && time < 9600
  const [x, y] = point
  paintCrab(
    context,
    x,
    y,
    beat % 2,
    dancing && beat % 4 < 2,
    dancing && beat % 4 >= 2
  )
}

function birdChase({ context }: Scene, time: number) {
  const crab = pointAt(chaseCrabPath, time)
  if (crab)
    paintCrab(
      context,
      ...crab,
      Math.floor(time / 90) % 2,
      time > 4800 && time < 6000,
      false
    )
  const bird = pointAt(chaseBirdPath, time)
  if (!bird) return
  const [x, y] = bird
  const wingY = y + (Math.floor(time / 145) % 2 ? 1 : -2)
  pixels(context, x + 2, y, 5, 2, 7)
  pixels(context, x, y + 1, 3, 1, 4)
  pixels(context, x + 3, wingY, 3, 2, 6)
  pixels(context, x + 1, y, 1, 1, 0)
  pixels(context, x + 3, y + 2, 1, 1, 3)
}

function sandcastle({ context }: Scene, time: number) {
  const point = pointAt(castleCrabPath, time)
  if (time >= 4900 && time < 12900) {
    pixels(context, 28, 26, 7, 1, 1)
    pixels(context, 29, 25, 5, 1, 3)
    if (time >= 5850 && time < 9200) {
      pixels(context, 29, 23, 5, 2, 4)
      pixels(context, 29, 22, 1, 1, 4)
      pixels(context, 33, 22, 1, 1, 4)
      pixels(context, 31, 24, 1, 2, 1)
    }
    if (time >= 6950 && time < 9200) {
      pixels(context, 31, 21, 1, 2, 7)
      pixels(context, 32, 21, 2, 1, 2)
    }
    if (time >= 9200 && time < 9750) pixels(context, 34, 24, 1, 1, 4)
  }
  if (point) {
    const digging =
      time >= 3900 && time < 9000 && Math.floor(time / 220) % 2 === 0
    paintCrab(context, ...point, Math.floor(time / 120) % 2, false, digging)
  }
}

const partyGuests: { path: Keyframe[]; shirt: number }[] = [
  {
    path: [
      [450, stageLeft - 6, 21],
      [3300, 15, 17],
      [10500, 15, 17],
      [13400, stageLeft - 6, 21],
    ],
    shirt: 5,
  },
  {
    path: [
      [1250, stageLeft - 6, 21],
      [4700, 22, 16],
      [9650, 22, 16],
      [13550, stageLeft - 6, 21],
    ],
    shirt: 2,
  },
  {
    path: [
      [2100, stageRight, 21],
      [5700, 30, 17],
      [9600, 30, 17],
      [12800, stageRight, 21],
    ],
    shirt: 3,
  },
]
const jumpPath: Keyframe[] = [
  [650, stageLeft - 6, 21],
  [3300, 14, 17],
  [4650, 20, 13],
  [5650, 24, 20],
]
const floatPath: Keyframe[] = [
  [600, stageLeft - 8, 21],
  [2700, 16, 21],
  [4300, 25, 21],
  [6200, 32, 22],
  [7350, 32, 22],
  [9450, 25, 21],
  [13600, stageLeft - 8, 21],
]
const floatChase: Keyframe[] = [
  [1350, stageLeft - 6, 21],
  [3500, 21, 15],
  [5300, 28, 17],
  [6800, 33, 19],
  [7500, 32, 19],
  [9450, 25, 17],
  [11000, 17, 15],
  [13600, stageLeft - 6, 21],
]

function poolParty({ context }: Scene, time: number) {
  drawLodge(context, time, true)
  for (const [index, guest] of partyGuests.entries()) {
    const point = pointAt(guest.path, time)
    if (!point) continue
    const seated = time >= guest.path[1][0] && time < guest.path[2][0]
    if (seated) {
      const glanceAt = 5300 + index * 930
      const looking =
        time >= glanceAt && time < glanceAt + 850 ? (index === 1 ? -1 : 1) : 0
      person(context, ...point, 'sit', guest.shirt, looking)
      if (time > glanceAt + 900 && time < glanceAt + 1120)
        pixels(context, point[0] + 2, point[1] + 7, 1, 1, 7)
    } else {
      walkingPerson(context, point, guest.path, time, guest.shirt)
    }
  }
  if (time > 5700 && time < 9600 && Math.floor(time / 250) % 3 === 0)
    pixels(context, 26, 23, 1, 1, 4)
}

function cannonball({ context }: Scene, time: number) {
  drawLodge(context, time)
  const jumper = pointAt(jumpPath, time)
  if (jumper) {
    if (time >= 3300) person(context, ...jumper, 'tuck', 5)
    else walkingPerson(context, jumper, jumpPath, time, 5)
  }
  if (time >= 5650 && time < 6550) {
    const phase = Math.floor((time - 5650) / 140)
    pixels(context, 24, 23, 4, 1, 7)
    pixels(context, 26, 22 - (phase % 3), 1, 1, 4)
    pixels(context, 22 - (phase % 4), 22, 1, 1, 7)
    pixels(context, 28 + (phase % 4), 23, 1, 1, 7)
  }
  if (time >= 6550 && time < 12300) {
    const swimmer = 24 + Math.round(5 * Math.sin((time - 6550) / 1000))
    const depth = time >= 12000 ? 1 : 0
    figurePixel(context, swimmer, 22 + depth, 2, 2 - depth, 4)
    pixels(context, swimmer - 2, 24, 3, 1, 7)
  }
}

function drawPoolRing(context: Context, x: number, y: number) {
  // Paint the rim only, so the pool or guest remains visible through the opening.
  pixels(context, x + 1, y, 6, 1, 0)
  pixels(context, x + 1, y + 5, 6, 1, 0)
  pixels(context, x, y + 1, 1, 4, 0)
  pixels(context, x + 7, y + 1, 1, 4, 0)
  pixels(context, x + 1, y + 1, 1, 4, 3)
  pixels(context, x + 6, y + 1, 1, 4, 3)
  pixels(context, x + 2, y + 1, 4, 1, 4)
  pixels(context, x + 2, y + 4, 4, 1, 5)
}

function runawayFloat({ context }: Scene, time: number) {
  drawLodge(context, time)
  const ring = pointAt(floatPath, time)
  const guest = pointAt(floatChase, time)
  if (guest) {
    const catching = time >= 6200 && time < 9450
    walkingPerson(context, guest, floatChase, time, 2, catching)
  }
  if (ring) drawPoolRing(context, ...ring)
}

function paintWindow(context: Context, x: number, y: number, lit: boolean) {
  pixels(context, x, y, 3, 2, lit ? 4 : 0)
  pixels(context, x, y + 1, 3, 1, lit ? 3 : 1)
}

function planApartmentActivity(): {
  walks: { path: Keyframe[]; shirt: number }[]
  peek: number
  windowTop: number
} {
  const offscreen = () => (Math.random() < 0.5 ? stageLeft - 3 : stageRight)
  const enter = 900 + Math.random() * 900
  const leave = 7200 + Math.random() * 850
  const peek = 4400 + Math.random() * 1650
  return {
    walks: [
      {
        path: [
          [enter, offscreen(), 22],
          [enter + 3100, 23, 22],
        ],
        shirt: 2,
      },
      {
        path: [
          [leave, 23, 22],
          [leave + 4100, offscreen(), 22],
        ],
        shirt: 5,
      },
    ],
    peek,
    windowTop: Math.random() < 0.5 ? 17 : 21,
  }
}

function drawApartmentLife(
  context: Context,
  time: number,
  apartmentActivity: ReturnType<typeof planApartmentActivity>
) {
  const { walks, peek, windowTop } = apartmentActivity
  if (time >= peek && time < peek + 1000) {
    const x = time < peek + 225 || time >= peek + 775 ? 10 : 11
    figurePixel(context, x, windowTop + 1, 1, 1, 1)
  }

  // The front doorway hides the residents as they pass through it.
  context.save()
  context.beginPath()
  context.rect(stageLeft, 21, stageRight - stageLeft, 5)
  context.rect(22, 21, 5, 5)
  context.clip('evenodd')
  for (const { path, shirt } of walks) {
    const point = pointAt(path, time)
    if (!point) continue
    const [x, y] = point
    figurePixel(context, x + 1, y, 1, 1, 4)
    figurePixel(context, x, y + 1, 2, 2, shirt)
    figurePixel(context, x + Math.abs(x % 2), y + 3, 1, 1, 6)
  }
  context.restore()
}

const winkWindows = ['101', '000', '101', '010']

function windowWink({ context }: Scene, time: number) {
  const leftWink = time >= 4650 && time < 5350
  const rightWink = time >= 8100 && time < 8850
  for (const [index, [x, y]] of apartmentWindows.entries()) {
    const row = Math.floor(index / 3)
    const column = index % 3
    const faceVisible = time >= (row === 0 ? 1800 : 3400) && time < 11900
    const eyeClosed =
      row === 0 && ((column === 0 && leftWink) || (column === 2 && rightWink))
    paintWindow(
      context,
      x,
      y,
      faceVisible && winkWindows[row][column] === '1' && !eyeClosed
    )
  }
}

function liftRide({ context }: Scene, time: number) {
  const floor = Math.min(3, Math.floor(Math.abs(6700 - time) / 1350))
  for (const [index, [x, y]] of apartmentWindows.entries()) {
    paintWindow(
      context,
      x,
      y,
      index % 3 === 1 && Math.floor(index / 3) === floor
    )
  }
  if (time >= 2300 && time < 11200) {
    const y = 8 + 4 * floor
    pixels(context, 24, y + 1, 1, 1, 2)
    pixels(context, 21, y + 1, 1, 1, 4)
  }
}

const rooftopGuests: Keyframe[][] = [
  [
    [1000, 18, 10],
    [3250, 10, 10],
    [9800, 10, 10],
    [12400, 18, 10],
  ],
  [
    [2100, 18, 10],
    [4000, 14, 10],
    [9600, 14, 10],
    [11750, 18, 10],
  ],
]
const partyWindowColours = ['#c4b6ce', '#aebfbd', '#d1adba']
const partyWindows = [
  [18, 8],
  [28, 8],
  [28, 12],
]

function rooftopParty({ context }: Scene, time: number) {
  const party = time >= 4100 && time < 9650
  if (party) {
    for (const [index, [x, y]] of apartmentWindows.entries()) {
      paintWindow(context, x, y, index % 3 !== 1)
    }
    const beat = Math.floor((time - 4100) / 1500)
    const [x, y] = partyWindows[beat % partyWindows.length]
    pixels(
      context,
      x,
      y,
      3,
      1,
      beat % partyWindowColours.length,
      partyWindowColours
    )
  }

  // The stairwell is behind the tower edge. The roof clips people as they walk out and back.
  context.save()
  context.beginPath()
  context.rect(8, 7, 8, 6)
  context.clip()
  if (time >= 3300 && time < 10200) {
    const opening = Math.min(6, 2 + Math.floor((time - 3300) / 185))
    const width =
      time >= 9650 ? Math.max(2, 6 - Math.floor((time - 9650) / 140)) : opening
    pixels(context, 10, 11, width, 2, 4)
    pixels(context, 11, 11, width - 2, 1, 6)
  }
  for (const [index, path] of rooftopGuests.entries()) {
    const guest = pointAt(path, time)
    if (!guest) continue
    const [x, y] = guest
    const beat = Math.floor((time - 4100) / 240 + index)
    const hop = party && beat % 4 === 1 ? 1 : 0
    figurePixel(context, x, y - hop, 1, 1, 4)
    figurePixel(context, x, y + 1 - hop, 1, 1, index ? 3 : 2)
    figurePixel(context, x, y + 2 - hop, 1, 1, 0)
    if (party) {
      figurePixel(context, x + (beat % 2 ? -1 : 1), y + 1 - hop, 1, 1, 7)
      if (beat % 4 === 2) pixels(context, x + (index ? -1 : 1), 10, 1, 1, 4)
    }
  }
  context.restore()
}

const surferPath: Keyframe[] = [
  [1350, 20, 17],
  [2000, 20, 12],
  [3050, 24, 9],
  [4650, 20, 1],
  [5600, 15, 0],
  [9400, 15, 0],
  [10400, 21, 3],
  [11750, 24, 9],
  [12450, 20, 12],
  [13100, 20, 17],
]
const mechanicPath: Keyframe[] = [
  [3100, stageLeft - 6, 20],
  [5000, 5, 20],
  [8900, 5, 20],
  [10750, stageLeft - 6, 20],
]
function roofSurf(scene: Scene, time: number) {
  const drift = drawVan(scene, time)
  const surfer = pointAt(surferPath, time)
  if (!surfer) return
  const [x, y] = surfer
  const standing = time >= 5000 && time < 9700
  const look = standing && time >= 6400 && time < 8050 ? 1 : 0
  const riderX = x + drift
  const climbBeat = standing ? null : Math.floor(Math.max(0, 12 - y) / 2)
  const { context } = scene
  if (time >= 3050 && time < 11750) {
    drawSurfer(context, riderX, y, look, climbBeat)
    return
  }
  // The van hides the rider as they pass through its window.
  context.save()
  context.beginPath()
  context.rect(stageLeft, 0, stageRight - stageLeft, 12)
  context.rect(17 + drift, 14, 8, 3)
  context.clip()
  drawSurfer(context, riderX, y, look, climbBeat)
  context.restore()
}

function flatTyre(scene: Scene, time: number) {
  if (time < 2500 || time > 10800) {
    drawVan(scene, time)
    return
  }
  const { context } = scene
  paintVanFrame(context, 0, null, Math.floor(2500 / 115))
  if (time < 8700) {
    pixels(context, 9, 23, 6, 2, 0)
    pixels(context, 10, 24, 4, 1, 6)
  }
  const mechanic = pointAt(mechanicPath, time)
  if (mechanic)
    walkingPerson(
      context,
      mechanic,
      mechanicPath,
      time,
      5,
      time >= 5100 && time < 8650
    )
  if (time >= 5100 && time < 8650) {
    const down = Math.floor(time / 185) % 2
    pixels(context, 7, 24, 3, 1, 4)
    pixels(context, 8, 21 + down, 1, 3 - down, 3)
    pixels(context, 7, 21 + down, 3, 1, 7)
  }
}

const parkingPath: Keyframe[] = [
  [700, 0, 0],
  [3950, 1, 0],
  [4900, 1, 0],
  [7400, -5, 0],
  [8500, -5, 0],
  [11600, 0, 0],
]
function parkingPractice({ context }: Scene, time: number) {
  const van = pointAt(parkingPath, time)
  if (!van) {
    paintVanFrame(context)
    return
  }
  const [x] = van
  paintVanFrame(context, x, Math.abs(x))
  pixels(context, 36, 23, 2, 1, 3)
  pixels(context, 35, 24, 4, 1, 2)
  if (time >= 3900 && time < 8600 && Math.floor(time / 240) % 2 === 0) {
    pixels(context, x + 32, 17, 1, 1, 4)
    pixels(context, x + 6, 16, 1, 1, 4)
  }
}

const variations: Record<
  CoastOption,
  readonly [string, (scene: Scene, time: number) => void][]
> = {
  small: [
    ['Claw snap', ({ context }, time) => drawHut(context, time)],
    ['Crab dance', crabDance],
    ['Bird chase', birdChase],
    ['Sandcastle', sandcastle],
  ],
  large: [
    ['Pool ripples', ({ context }, time) => drawLodge(context, time)],
    ['Pool party', poolParty],
    ['Cannonball', cannonball],
    ['Runaway floaty', runawayFloat],
  ],
  cluster: [
    [
      'Light cascade',
      ({ context, lighting }, time) => drawApartments(context, time, lighting),
    ],
    ['Window wink', windowWink],
    ['Lift ride', liftRide],
    ['Rooftop pool party', rooftopParty],
  ],
  local: [
    ['Coastal drive', drawVan],
    ['Roof surf', roofSurf],
    ['Flat tyre', flatTyre],
    ['Parking practice', parkingPractice],
  ],
}

export function createCoastMotion(
  canvas: HTMLCanvasElement,
  option: CoastOption
) {
  const context = canvas.getContext('2d')
  if (!context) return
  context.setTransform(1, 0, 0, 1, artLeft, artTop)
  const scene: Scene = {
    context,
    lighting: planLights(),
    apartmentActivity: planApartmentActivity(),
  }
  const takes = variations[option]
  const still: Pixel[] = []
  if (option !== 'local') paintCoast(option, (...rect) => still.push(rect))

  function draw(time: number, take: number) {
    const active = time >= 300 && time < duration - 300
    scene.context.clearRect(stageLeft, -artTop, canvas.width, canvas.height)
    if (option !== 'local') {
      for (const rect of still) pixels(scene.context, ...rect)
    } else if (!active) {
      paintVanFrame(scene.context)
    }
    if (!active) return
    takes[take][1](scene, time)
    if (option === 'cluster')
      drawApartmentLife(scene.context, time, scene.apartmentActivity)
  }

  function remix(take: number) {
    scene.lighting = planLights()
    scene.apartmentActivity = planApartmentActivity()
    return (
      (take + 1 + Math.floor(Math.random() * (takes.length - 1))) % takes.length
    )
  }

  return { draw, remix }
}
