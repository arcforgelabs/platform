// Complement data.test.ts's binding guard. A prepare reference in production
// must resolve to ConsoleDb, even if an untyped binding is passed via a helper.
import path from 'node:path'
import ts from 'typescript'
import { expect, it } from 'vitest'

const root = path.resolve(import.meta.dirname, '..')
const exceptions = new Set([
  'db.ts', // checked adapter
  'pg/setup.ts', // privileged D1 copy and rollback
  'pg/d1-migrated.ts', // Miniflare test setup
  'pg/d1-on-postgres.ts', // Postgres test setup
])

it('uses only checked ConsoleDb prepare references outside database setup', () => {
  const files = ts.sys.readDirectory(root, ['.ts'], ['**/*.test.ts'])
  const program = ts.createProgram(files, {
    target: ts.ScriptTarget.ES2022,
    module: ts.ModuleKind.ESNext,
    moduleResolution: ts.ModuleResolutionKind.Bundler,
    types: ['@cloudflare/workers-types'],
  })
  const checker = program.getTypeChecker()
  const failures: string[] = []
  let checked = 0
  for (const name of files) {
    const relative = path.relative(root, name).split(path.sep).join('/')
    if (exceptions.has(relative)) continue
    const file = program.getSourceFile(name)!
    function visit(node: ts.Node) {
      const receiver =
        (ts.isPropertyAccessExpression(node) && node.name.text === 'prepare') ||
        (ts.isElementAccessExpression(node) &&
          ts.isStringLiteralLike(node.argumentExpression) &&
          node.argumentExpression.text === 'prepare')
          ? node.expression
          : undefined
      if (receiver) {
        checked++
        const declarations = checker
          .getTypeAtLocation(receiver)
          .getProperty('prepare')?.declarations
        if (
          !declarations?.length ||
          declarations.some(
            (d) =>
              path.relative(root, d.getSourceFile().fileName) !== 'db.ts' ||
              !ts.isInterfaceDeclaration(d.parent) ||
              d.parent.name.text !== 'ConsoleDb'
          )
        )
          failures.push(
            relative +
              ':' +
              (file.getLineAndCharacterOfPosition(node.getStart(file)).line + 1)
          )
      }
      ts.forEachChild(node, visit)
    }
    visit(file)
  }
  expect(checked).toBeGreaterThan(100)
  expect(failures).toEqual([])
}, 30000)
