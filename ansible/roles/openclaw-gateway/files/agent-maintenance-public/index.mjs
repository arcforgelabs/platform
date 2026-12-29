import * as release from './public/index.mjs'
import { managed } from './policy.mjs'

export default managed(release).plugin
