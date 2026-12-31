import maintenance,{exclusive} from './public/index.mjs'
import {updateCommand} from './public/command.mjs'
import {updates} from './public/updates.mjs'
import {execFile} from 'node:child_process'
import {promisify} from 'node:util'

import { managed } from './policy.mjs'

// Compatibility entry for gateways below the public plugin API floor.
const blocked = () => {throw Error('Maintenance unavailable')}
async function cli(args) {
  let stdout
  try { ({stdout} = await promisify(execFile)('openclaw',args,{
    timeout:120000,maxBuffer:32*1024*1024,
    env:{...process.env,NO_COLOR:'1',npm_config_registry:'https://registry.npmjs.org/',OPENCLAW_CLAWHUB_URL:'https://clawhub.ai',CLAWHUB_URL:'https://clawhub.ai'}
  })) } catch (e) {
    if(args[2]!=='plugins.install') blocked()
    for(const stream of [e.stdout,e.stderr]) {
      try {
        const response=JSON.parse(stream)
        if(response.ok===false && response.error?.details) return response
      } catch { /* Never relay CLI errors to the model. */ }
    }
    blocked()
  }
  return args.includes('--json') ? JSON.parse(stdout) : stdout
}
const legacy = {
  ...maintenance,
  register(api) {
    // Older hosts lack openclaw/cli-entry. Reuse the release's tool contract
    // and supply the system CLI only for this compatibility adapter.
    maintenance.register({
      ...api,
      registerCommand() {
        api.registerCommand(updateCommand({run:cli,exclusive,log:message=>api.logger.info(message)}))
      },
      registerTool(tool) {
        api.registerTool({
          ...tool,
          async execute(_id,input) {
            let details
            try {
              if (input?.action !== 'check_updates' || Object.keys(input).length !== 1) blocked()
              details={packages:await updates(cli,undefined,api.config?.update?.channel)}
            } catch {
              details={ok:false,message:'Could not verify maintenance. Check status before retrying.'}
            }
            return {details,content:[{type:'text',text:JSON.stringify(details)}]}
          }
        })
      }
    })
  }
}

const {plugin,maintain}=managed({default:legacy,cli,exclusive})
export {maintain}
export default plugin
