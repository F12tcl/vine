/**
 * Vine extension for the Pi coding agent.
 *
 * One file, used in two places:
 *  - shipped in the npm package and loaded from `package.json` -> `pi.extensions`
 *  - copied verbatim to `<project>/.pi/extensions/vine.js` by `vine init --pi`
 *
 * Provides:
 *  - shared project context via the installed standalone Python reader
 *  - session_start: bind host identity and notify
 *  - slash commands: /vine, /grill, /vine-review
 */

import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { execFile } from 'node:child_process';

const EXTENSION_DIR = path.dirname(fileURLToPath(import.meta.url));
const ROOT_SUBCOMMANDS = new Set(['context', 'platforms', 'spec', 'mem', 'update']);

function findVineRoot(startDir = process.cwd()) {
  let curr = path.resolve(startDir);
  while (true) {
    const state = path.join(curr, '.vine');
    try {
      const stat = fs.lstatSync(state);
      return stat.isDirectory() && !stat.isSymbolicLink() ? curr : null;
    } catch {}
    const parent = path.dirname(curr);
    if (parent === curr) return null;
    curr = parent;
  }
}

function bindSession(ctx) {
  const id = ctx?.sessionManager?.getSessionId?.();
  if (typeof id === 'string' && id.trim()) process.env.VINE_SESSION_ID = id.trim();
  return (
    (typeof id === 'string' && id.trim()) ||
    process.env.VINE_SESSION_ID ||
    process.env.CLAUDE_CODE_SESSION_ID ||
    process.env.CODEX_THREAD_ID ||
    ''
  ).trim();
}

function statToken(filePath) {
  try {
    const s = fs.lstatSync(filePath);
    return `${s.ino}:${s.mtimeMs}:${s.size}`;
  } catch {
    return '-';
  }
}

function readLocalPointer(pointer) {
  try {
    const s = fs.lstatSync(pointer);
    if (!s.isFile() || s.isSymbolicLink() || s.size > 256) return '';
    return fs.readFileSync(pointer, 'utf8').trim();
  } catch {
    return '';
  }
}

function contextFingerprint(root, identity) {
  const vine = path.join(root, '.vine');
  const pointer = identity
    ? path.join(vine, '.sessions', `${createHash('sha256').update(identity).digest('hex')}.task`)
    : path.join(vine, '.current-task');
  const tasksDir = path.join(vine, 'tasks');
  const watched = [
    path.join(vine, 'config.json'),
    path.join(vine, '.developer'),
    path.join(vine, 'spec', 'conventions.md'),
    path.join(vine, 'workspace', 'journal.md'),
    path.join(vine, 'hooks', 'context.py'),
    path.join(vine, '.mem', 'sessions.json'),
    tasksDir,
    pointer,
  ];
  const taskId = readLocalPointer(pointer);
  if (taskId && !/[/\\:]/.test(taskId) && taskId !== '.' && taskId !== '..') {
    const taskDir = path.join(tasksDir, taskId);
    watched.push(
      path.join(taskDir, 'task.json'),
      path.join(taskDir, 'spec.md'),
      path.join(taskDir, 'notes.md'),
    );
  }
  try {
    for (const entry of fs.readdirSync(tasksDir).sort()) {
      watched.push(path.join(tasksDir, entry, 'task.json'));
    }
  } catch {}
  return `${taskId}|${watched.map(statToken).join('|')}`;
}

function tokenizeArgs(input) {
  const tokens = [];
  const regex = /"([^"\\]*(?:\\.[^"\\]*)*)"|'([^']*)'|(\S+)/g;
  let match;
  while ((match = regex.exec(input || '')) !== null) {
    tokens.push(match[1] !== undefined ? match[1].replace(/\\(["\\])/g, '$1') : (match[2] ?? match[3]));
  }
  return tokens;
}

function pythonBin() {
  return process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
}

function getVineContext(root) {
  const reader = path.join(root, '.vine', 'hooks', 'context.py');
  return new Promise((resolve) => {
    execFile(pythonBin(), [reader, '--lightweight'], { cwd: root, encoding: 'utf8', timeout: 10000, windowsHide: true, env: process.env },
      (error, stdout, stderr) => resolve(error
        ? { ok: false, text: `[Vine context unavailable] ${stderr || error.message}` }
        : { ok: true, text: stdout }));
  });
}

/**
 * Locate the Vine package root so `python -m vine` can be spawned.
 *
 * The shipped extension sits inside the package and walks up to it. The copy `vine init --pi`
 * drops into a project cannot, and that is what `.vine/.package-path` (written by
 * `vine init`/`update`) is for. Returns null when neither works, in which case the
 * CLI-backed features degrade to a hint.
 */
function resolvePackageRoot(root) {
  let dir = EXTENSION_DIR;
  for (let i = 0; i < 6; i++) {
    if (fs.existsSync(path.join(dir, 'vine', '__main__.py'))) return dir;
    const parent = path.dirname(dir);
    if (parent === dir) break;
    dir = parent;
  }
  const pointer = root && path.join(root, '.vine', '.package-path');
  if (pointer && fs.existsSync(pointer)) {
    const recorded = fs.readFileSync(pointer, 'utf8').trim();
    if (recorded && fs.existsSync(path.join(recorded, 'vine', '__main__.py'))) return recorded;
  }
  return null;
}

function runVineCLI(args, packageRoot, cwd = process.cwd()) {
  if (!packageRoot) return Promise.resolve(null);
  const env = {
    ...process.env,
    PYTHONPATH: [packageRoot, process.env.PYTHONPATH].filter(Boolean).join(path.delimiter),
  };
  return new Promise((resolve) => {
    execFile(pythonBin(), ['-m', 'vine', ...args], { cwd, encoding: 'utf8', timeout: 15000, windowsHide: true, env },
      (error, stdout, stderr) => {
        if (error && !stdout && !stderr) resolve(`[!] ${error.message}`);
        else resolve((stdout || '') + (stderr || ''));
      });
  });
}

async function readCachedContext(cache, root, identity) {
  const key = `${root}\0${identity}\0${pythonBin()}`;
  const fingerprint = contextFingerprint(root, identity);
  const cached = cache.get(key);
  if (cached && cached.fingerprint === fingerprint) return cached.text;
  const fresh = await getVineContext(root);
  if (fresh.ok && fresh.text) cache.set(key, { fingerprint, text: fresh.text });
  else cache.delete(key);
  return fresh.text;
}

export default function vineExtension(pi) {
  const contextCache = new Map();
  const show = (ctx, text) => {
    if (ctx?.ui?.notify) ctx.ui.notify(text, 'info');
    else console.log(text);
  };

  // Session start only binds host identity; context reading never indexes chat logs.
  pi.on('session_start', async (_event, ctx) => {
    bindSession(ctx);
    const root = findVineRoot(ctx?.cwd || process.cwd());
    if (!root) return;
    show(ctx, 'Vine Harness active (Ponytail + Socratic Frontier + Specs)');
  });

  // Invalidate cached context on compaction so post-compaction runs recover fresh state.
  pi.on('session_compact', async () => { contextCache.clear(); });

  // 2. Context injection before each run; reuse cached lightweight context while key records
  // are unchanged so systemPrompt stays byte-stable for prompt caching without spawning Python.
  pi.on('before_agent_start', async (event, ctx) => {
    const identity = bindSession(ctx);
    const root = findVineRoot(ctx?.cwd || process.cwd());
    if (!root) return;
    const vineCtx = await readCachedContext(contextCache, root, identity);
    if (!vineCtx) return;
    return {
      systemPrompt:
        (event.systemPrompt || '') +
        `\n\n<!-- VINE_HARNESS_CONTEXT -->\n# Vine Project Guidelines & Active Task\n${vineCtx}\n<!-- END_VINE_HARNESS_CONTEXT -->\n`,
    };
  });

  // Shell tools and user-entered shell commands inherit this process's session identity.
  pi.on('tool_call', async (_event, ctx) => { bindSession(ctx); });
  pi.on('user_bash', async (_event, ctx) => { bindSession(ctx); });

  /**
   * Hand a skill to the agent as a user turn. Notifying the protocol text was a dead end:
   * a notification never reaches the model, so `/vine-review` looked like it did nothing.
   * Expansion turns `/skill:name` into that skill's own instructions.
   */
  const dispatchSkill = (skill, ctx, fallback) => {
    if (typeof pi.sendUserMessage === 'function') {
      return pi.sendUserMessage(`/skill:${skill}`, { expandPromptTemplates: true, deliverAs: 'followUp' });
    }
    show(ctx, fallback);
  };

  // 3. Slash commands
  pi.registerCommand('vine', {
    description: 'Vine lifecycle: /vine [status | list | start <id> | new <title> | done | review | context | platforms]',
    handler: async (args, ctx) => {
      bindSession(ctx);
      const cwd = ctx?.cwd || process.cwd();
      const tokens = tokenizeArgs(args);
      const sub = tokens[0] || 'status';
      if (sub === 'review') {
        // Pi separates the skill name with a literal space; retain the argument text after it.
        return dispatchSkill(`review${args.trimStart().slice(sub.length).replace(/^\s/, ' ')}`, ctx, 'Run in your terminal: vine review');
      }
      if (sub === 'done' || sub === 'new') {
        return dispatchSkill(`vine ${args}`, ctx, 'Read the vine skill to plan or finish this task, then run the lifecycle command.');
      }
      const cliArgs = ROOT_SUBCOMMANDS.has(sub) ? [sub, ...tokens.slice(1)] : ['task', sub, ...tokens.slice(1)];
      const out = await runVineCLI(cliArgs, resolvePackageRoot(findVineRoot(cwd)), cwd);
      show(ctx, out ?? `Run in your terminal: vine ${cliArgs.join(' ')}`);
    },
  });

  pi.registerCommand('grill', {
    description: 'Socratic Frontier brainstorming round for the current requirements',
    handler: async (args, ctx) => {
      return dispatchSkill(
        `grill${args ? ` ${args}` : ''}`,
        ctx,
        'Entering Socratic Frontier Brainstorming (/grill). Inspect codebase facts first, then present unresolved decisions in rounds with recommended choices.',
      );
    },
  });

  pi.registerCommand('vine-review', {
    description: 'Review the current change with the senior developer protocol',
    handler: async (args, ctx) => {
      return dispatchSkill(`review${args ? ` ${args}` : ''}`, ctx, 'Run in your terminal: vine review');
    },
  });
}
