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
    strict: true,
    module: ts.ModuleKind.ESNext,
    moduleResolution: ts.ModuleResolutionKind.Bundler,
    types: ['@cloudflare/workers-types'],
  })
  const checker = program.getTypeChecker()
  function checkedMethod(d: ts.Declaration) {
    const source = path.relative(root, d.getSourceFile().fileName)
    if (
      source === 'reef-rpc.ts' &&
      ts.isTypeLiteralNode(d.parent) &&
      ts.isTypeAliasDeclaration(d.parent.parent) &&
      d.parent.parent.name.text === 'Db'
    )
      return true
    return (
      source === 'db.ts' &&
      ts.isInterfaceDeclaration(d.parent) &&
      d.parent.name.text === 'ConsoleDb'
    )
  }
  const failures: string[] = []
  let checked = 0
  for (const name of files) {
    const relative = path.relative(root, name).split(path.sep).join('/')
    if (exceptions.has(relative)) continue
    const file = program.getSourceFile(name)!
    function visit(node: ts.Node) {
      // Structural typing also accepts any or a raw handle passed to a
      // helper that expects ConsoleDb (or the narrower Reef interface).
      if (ts.isCallExpression(node)) {
        const params = checker.getResolvedSignature(node)?.getParameters()
        let index = 0
        for (const arg of node.arguments) {
          const input = checker.getTypeAtLocation(
            ts.isSpreadElement(arg) ? arg.expression : arg
          )
          const argumentsAtCall =
            ts.isSpreadElement(arg) && checker.isTupleType(input)
              ? checker.getTypeArguments(input as ts.TypeReference)
              : [input]
          argumentsAtCall.forEach((type) => {
            const i = index++
            const param = params?.[i]
            if (!param) return
            const expected = checker
              .getTypeOfSymbolAtLocation(param, node)
              .getNonNullableType()
            if (
              !expected
                .getProperty('prepare')
                ?.declarations?.some(checkedMethod)
            )
              return
            const supplied = type
              .getNonNullableType()
              .getProperty('prepare')?.declarations
            if (!supplied?.length || supplied.some((d) => !checkedMethod(d)))
              failures.push(
                relative +
                  ': unchecked argument at line ' +
                  (file.getLineAndCharacterOfPosition(arg.getStart(file)).line +
                    1)
              )
          })
        }
      }
      function literal(expression: ts.Expression) {
        const type = checker.getTypeAtLocation(expression)
        return type.isStringLiteral() && type.value === 'prepare'
      }
      const key = ts.isBindingElement(node)
        ? (node.propertyName ?? node.name)
        : ts.isPropertyAssignment(node) ||
            ts.isShorthandPropertyAssignment(node)
          ? node.name
          : undefined
      // Do not extract an unbound prepare or copy it onto another object.
      if (
        key &&
        (ts.isComputedPropertyName(key)
          ? literal(key.expression)
          : (ts.isIdentifier(key) || ts.isStringLiteralLike(key)) &&
            key.text === 'prepare')
      )
        failures.push(
          relative +
            ': unbound prepare at line ' +
            (file.getLineAndCharacterOfPosition(node.getStart(file)).line + 1)
        )
      const receiver =
        (ts.isPropertyAccessExpression(node) && node.name.text === 'prepare') ||
        (ts.isElementAccessExpression(node) && literal(node.argumentExpression))
          ? node.expression
          : undefined
      if (receiver) {
        checked++
        const declarations = checker
          .getTypeAtLocation(receiver)
          .getNonNullableType()
          .getProperty('prepare')?.declarations
        if (
          !declarations?.length ||
          declarations.some((d) => !checkedMethod(d))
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
  expect(checked).toBeGreaterThan(0)
  expect(failures).toEqual([])
}, 30000)
