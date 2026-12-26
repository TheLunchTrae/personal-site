import { readdir, readFile } from 'node:fs/promises';
import path from 'node:path';
import { cwd, exit, stderr } from 'node:process';

import { createSourceFile, isJSDoc, ScriptTarget, SyntaxKind } from 'typescript';

const root = cwd();
const sourceExtensions = new Set(['.cjs', '.cts', '.js', '.jsx', '.mjs', '.mts', '.ts', '.tsx']);
const ignoredDirectories = new Set(['.git', 'node_modules']);
// Generated output sits at the project root; the same name deeper is source.
const generatedDirectories = new Set(['.next', '.scratch', 'artifacts', 'out']);

async function sourceFiles(target) {
  const entries = await readdir(target, { withFileTypes: true });
  const files = [];

  for (const entry of entries) {
    const entryPath = path.join(target, entry.name);
    if (entry.isDirectory()) {
      if (!ignoredDirectories.has(entry.name) && !(target === root && generatedDirectories.has(entry.name))) {
        files.push(...(await sourceFiles(entryPath)));
      }
    } else if (entry.isFile() && sourceExtensions.has(path.extname(entry.name))) {
      files.push(entryPath);
    }
  }

  return files;
}

function directiveViolation({ type, value }) {
  const isLineComment = type === 'Line';
  const body = value.trim();
  const isOxlintDirective = /^oxlint-(?:disable(?:-line|-next-line)?|enable)(?=\s|$)/u.test(body);
  const isEslintDirective = isLineComment
    ? /^eslint-(?:disable(?:-line|-next-line)?|enable)(?=\s|$)/u.test(body)
    : /^(?:eslint-(?:disable(?:-line|-next-line)?|enable|env)|exported|globals?)(?=\s|$)/u.test(body) ||
      /^eslint\s+[^\s,:]+(?:\s*,\s*[^\s,:]+)*\s*:/u.test(body);

  if (isOxlintDirective) {
    return 'use the shared // eslint-disable-next-line <rule>[, <rule>] -- <reason> form';
  }

  if (isEslintDirective) {
    const match = isLineComment
      ? /^eslint-disable-next-line\s+([^\s,]+(?:\s*,\s*[^\s,]+)*)\s+--\s+(\S.*)$/u.exec(body)
      : null;
    if (match === null) {
      return 'use only // eslint-disable-next-line <rule>[, <rule>] -- <reason>';
    }

    return undefined;
  }

  // TypeScript also honors `/// @ts-…` and a block comment whose last line
  // opens with `@ts-…` after any `/` or `*`.
  const typeDirective = isLineComment
    ? body.replace(/^\/\s*/u, '')
    : value.slice(value.lastIndexOf('\n') + 1).replace(/^[\s/*]*/u, '');
  if (typeDirective.startsWith('@ts-')) {
    return isLineComment && /^@ts-expect-error\s+--\s+\S.*$/u.test(body)
      ? undefined
      : 'use only // @ts-expect-error -- <reason>';
  }

  return undefined;
}

/**
 * Every comment in the file, found as the trivia before each token of the
 * compiler's syntax tree, so comment-like text inside strings, templates,
 * regular expressions, and JSX text is never mistaken for one.
 */
function commentsIn(source, fileName) {
  const sourceFile = createSourceFile(fileName, source, ScriptTarget.Latest, true);
  const comments = [];
  const visit = (node) => {
    // JSX text holds no comments, even where its text looks like one.
    if (node.kind === SyntaxKind.JsxText) {
      return;
    }
    // A JSDoc node restates a comment that is already the trivia of the token it documents.
    const children = node.getChildren(sourceFile).filter((child) => !isJSDoc(child));
    if (children.length > 0) {
      for (const child of children) {
        visit(child);
      }
      return;
    }

    const trivia = source.slice(node.pos, node.getStart(sourceFile));
    for (const { 0: text, index } of trivia.matchAll(/\/\/[^\n\r\u{2028}\u{2029}]*|\/\*[\s\S]*?\*\//gu)) {
      comments.push({
        line: sourceFile.getLineAndCharacterOfPosition(node.pos + index).line + 1,
        type: text.startsWith('//') ? 'Line' : 'Block',
        value: text.startsWith('//') ? text.slice(2) : text.slice(2, -2),
      });
    }
  };
  visit(sourceFile);

  return comments;
}

function violationsFor(source, fileName) {
  return commentsIn(source, fileName).flatMap((comment) => {
    const violation = directiveViolation(comment);
    return violation === undefined ? [] : [`${fileName}:${String(comment.line)}: ${violation}`];
  });
}

const violations = [];
for (const file of (await sourceFiles(root)).toSorted()) {
  violations.push(...violationsFor(await readFile(file, 'utf8'), path.relative(root, file)));
}

if (violations.length > 0) {
  stderr.write(`${violations.join('\n')}\n`);
  exit(1);
}
