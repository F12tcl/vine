/**
 * The shipped Pi extension is the one asset no Python test can exercise, and its commit/review
 * commands used to only *notify* text (a notification never reaches the model, so `/vine-review`
 * looked like it did nothing). This drives it against a stubbed `pi` object instead of a real
 * runtime: no model, no network, no credentials.
 *
 * Run with: npm run test:pi   (or: node --test tests/pi-extension.test.mjs)
 */

import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';

import vineExtension from '../vine/assets/pi-extension.js';

const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

/** Load an extension against a fake Pi and collect what it registered and sent. */
function loadExtension({ withSend = true, busy = false, factory = vineExtension } = {}) {
  const commands = new Map();
  const handlers = new Map();
  const sent = [];
  const queued = [];
  const notices = [];
  const pi = {
    on: (name, handler) => {
      handlers.set(name, handler);
      return () => {};
    },
    registerCommand: (name, spec) => commands.set(name, spec),
  };
  if (withSend) {
    pi.sendUserMessage = (content, options) => {
      // Pi 1.5.1 maps deliverAs to prompt's streamingBehavior. A busy session
      // rejects missing delivery mode before a model request can be made.
      if (busy && !['steer', 'followUp'].includes(options?.deliverAs)) {
        throw new Error("Agent is already processing. Specify streamingBehavior ('steer' or 'followUp') to queue the message.");
      }
      sent.push({ content, options });
      if (busy) queued.push({ content, options });
    };
  }
  factory(pi);
  return {
    commands,
    handlers,
    sent,
    queued,
    notices,
    ctx: { ui: { notify: (text) => notices.push(text) } },
  };
}

/** A throwaway project directory, removed when the test ends. */
function tempProject(t, { config = {}, memory = null } = {}) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'vine-pi-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  fs.mkdirSync(path.join(root, '.vine'), { recursive: true });
  fs.writeFileSync(path.join(root, '.vine', 'config.json'), JSON.stringify(config));
  if (memory) {
    fs.mkdirSync(path.join(root, '.vine', '.mem'), { recursive: true });
    fs.writeFileSync(path.join(root, '.vine', '.mem', 'sessions.json'), JSON.stringify(memory));
  }
  const hooks = path.join(root, '.vine', 'hooks');
  fs.mkdirSync(hooks, { recursive: true });
  for (const name of ['runtime', 'records', 'context']) fs.copyFileSync(path.join(REPO_ROOT, 'vine', 'assets', 'hooks', `${name}.py`), path.join(hooks, `${name}.py`));
  return root;
}

/** The extension reads the project from the working directory, like the CLI does. */
async function inProject(root, fn) {
  const previous = process.cwd();
  process.chdir(root);
  try {
    return await fn();
  } finally {
    process.chdir(previous);
  }
}

const CACHED_SESSIONS = {
  '/fake/older.jsonl': {
    id: 'older',
    source: 'claude',
    name: 'Fix the parser',
    started: '2025-10-11T09:00:00Z',
    ended: '2025-10-11T10:00:00Z',
    last_user: 'why does it drop lines?',
    summary: 'root-caused a readline bug',
  },
  '/fake/newer.jsonl': {
    id: 'newer',
    source: 'pi',
    name: 'Ship memory',
    started: '2025-10-12T09:00:00Z',
    ended: '2025-10-12T10:00:00Z',
    last_user: 'add cross-session memory',
    summary: '',
  },
};

const memoryCache = (sessions) => ({
  __version: 1,
  refreshed_at: '2025-10-13T00:00:00Z',
  sessions,
});

test('the extension registers the three documented commands', () => {
  const { commands } = loadExtension();
  assert.deepEqual([...commands.keys()].sort(), ['grill', 'vine', 'vine-review']);
  for (const spec of commands.values()) {
    assert.equal(typeof spec.handler, 'function');
    assert.ok(spec.description, 'every command needs a description for discovery');
  }
});

test('/vine-review hands the review to the agent instead of printing it', async () => {
  const { commands, sent, notices, ctx } = loadExtension();
  await commands.get('vine-review').handler('', ctx);

  assert.equal(sent.length, 1, 'a turn must actually be started');
  assert.equal(sent[0].content, '/skill:review');
  assert.equal(sent[0].options.expandPromptTemplates, true, 'the skill must be expanded server-side');
  assert.deepEqual(notices, [], 'nothing should be merely notified');
});

test('/vine review is the same action as /vine-review', async () => {
  const { commands, sent, ctx } = loadExtension();
  await commands.get('vine').handler('review', ctx);

  assert.equal(sent.length, 1);
  assert.equal(sent[0].content, '/skill:review');
});

test('/grill hands the brainstorming round to the agent', async () => {
  const { commands, sent, ctx } = loadExtension();
  await commands.get('grill').handler('', ctx);

  assert.equal(sent.length, 1);
  assert.equal(sent[0].content, '/skill:grill');
  assert.equal(sent[0].options.expandPromptTemplates, true);
});

test('/vine new and done use the shared skill workflow', async () => {
  for (const args of ['new Fix cross-platform memory', 'done']) {
    const { commands, sent, ctx } = loadExtension();
    await commands.get('vine').handler(args, ctx);
    assert.equal(sent[0].content, `/skill:vine ${args}`);
    assert.equal(sent[0].options.expandPromptTemplates, true);
  }
});

test('all skill commands enter the native follow-up queue while Pi is busy', async () => {
  const { commands, sent, queued, notices, ctx } = loadExtension({ busy: true });
  for (const [command, args, expected] of [
    ['grill', 'billing retry design', '/skill:grill billing retry design'],
    ['vine-review', 'src/parser.py', '/skill:review src/parser.py'],
    ['vine', 'review src/parser.py', '/skill:review src/parser.py'],
    ['vine', 'new Fix parser', '/skill:vine new Fix parser'],
    ['vine', 'done', '/skill:vine done'],
  ]) {
    await commands.get(command).handler(args, ctx);
    assert.deepEqual(queued.at(-1), {
      content: expected,
      options: { expandPromptTemplates: true, deliverAs: 'followUp' },
    });
  }
  assert.equal(queued.length, 5);
  assert.deepEqual(sent, queued);
  assert.deepEqual(notices, []);
});

test('skill dispatch preserves raw scope, quotes, spacing and newlines', async () => {
  const { commands, sent, ctx } = loadExtension();
  for (const [command, args, expected] of [
    ['vine-review', '"src/parser file.py"  --focus="bad  input"\n边界', '/skill:review "src/parser file.py"  --focus="bad  input"\n边界'],
    ['grill', 'billing  retry design\nkeep "raw  quotes"  ', '/skill:grill billing  retry design\nkeep "raw  quotes"  '],
    ['vine', '  review\t"src/parser file.py"  --focus="bad  input"\n边界  ', '/skill:review "src/parser file.py"  --focus="bad  input"\n边界  '],
    ['vine', ' new "Keep  spacing"\nand details  ', '/skill:vine  new "Keep  spacing"\nand details  '],
    ['vine', 'done  task-id\nkeep notes  ', '/skill:vine done  task-id\nkeep notes  '],
    ['grill', undefined, '/skill:grill'],
    ['vine-review', undefined, '/skill:review'],
  ]) {
    await commands.get(command).handler(args, ctx);
    assert.equal(sent.at(-1).content, expected);
    assert.match(sent.at(-1).content, /^\/skill:(grill|review|vine)( |$)/, 'Pi expands skills using a literal space separator');
  }
});

test('context reading leaves the event loop responsive and requests lightweight recovery', async (t) => {
  const root = tempProject(t);
  fs.writeFileSync(path.join(root, '.vine', 'hooks', 'context.py'),
    'import sys, time\ntime.sleep(0.15)\nassert sys.argv[1:] == ["--lightweight"]\nprint("DELAYED_CONTEXT")\n');
  const { handlers } = loadExtension();
  await inProject(root, async () => {
    let timerFired = false;
    const timer = setTimeout(() => { timerFired = true; }, 0);
    try {
      const result = await handlers.get('before_agent_start')({ systemPrompt: 'BASE' });
      assert.equal(timerFired, true, 'the host must be able to process events while Python runs');
      assert.match(result.systemPrompt, /DELAYED_CONTEXT/);
    } finally {
      clearTimeout(timer);
    }
  });
});

test('context reader failures produce a useful hint without rejecting the agent run', async (t) => {
  const root = tempProject(t);
  const { handlers } = loadExtension();
  fs.writeFileSync(path.join(root, '.vine', 'hooks', 'context.py'),
    'import sys\nprint("READER_FAILURE", file=sys.stderr)\nsys.exit(2)\n');
  const result = await inProject(root, () => handlers.get('before_agent_start')({ systemPrompt: 'BASE' }));
  assert.match(result.systemPrompt, /Vine context unavailable.*READER_FAILURE/);

  const previous = process.env.PYTHON;
  try {
    process.env.PYTHON = path.join(root, 'missing-python');
    const missing = await inProject(root, () => handlers.get('before_agent_start')({ systemPrompt: 'BASE' }));
    assert.match(missing.systemPrompt, /Vine context unavailable.*ENOENT/);
  } finally {
    if (previous === undefined) delete process.env.PYTHON;
    else process.env.PYTHON = previous;
  }
});

test('two Pi sessions select separate tasks and bind the same ID for shell tools', async (t) => {
  const previous = process.env.VINE_SESSION_ID;
  t.after(() => {
    if (previous === undefined) delete process.env.VINE_SESSION_ID;
    else process.env.VINE_SESSION_ID = previous;
  });
  const root = tempProject(t, { config: { mem_inject: false } });
  fs.mkdirSync(path.join(root, '.vine', '.sessions'), { recursive: true });
  for (const id of ['session-a', 'session-b']) {
    const task = path.join(root, '.vine', 'tasks', id);
    fs.mkdirSync(task, { recursive: true });
    fs.writeFileSync(path.join(task, 'task.json'), JSON.stringify({ id, title: id, status: 'active' }));
    fs.writeFileSync(path.join(task, 'notes.md'), `Validated ${id}; next step recorded`);
    const key = createHash('sha256').update(id).digest('hex');
    fs.writeFileSync(path.join(root, '.vine', '.sessions', `${key}.task`), id);
  }
  const { handlers } = loadExtension();
  await inProject(root, async () => {
    for (const id of ['session-a', 'session-b', 'session-a']) {
      const ctx = { sessionManager: { getSessionId: () => id } };
      const output = await handlers.get('before_agent_start')({ systemPrompt: 'BASE' }, ctx);
      assert.match(output.systemPrompt, new RegExp(`Validated ${id}`));
      const other = id === 'session-a' ? 'session-b' : 'session-a';
      assert.ok(!output.systemPrompt.includes(`Validated ${other}`));
      await handlers.get('tool_call')({ toolName: 'bash' }, ctx);
      assert.equal(process.env.VINE_SESSION_ID, id);
      const shell = spawnSync(process.execPath, ['-e', 'process.stdout.write(process.env.VINE_SESSION_ID)'], { encoding: 'utf8' });
      assert.equal(shell.stdout, id);
      await handlers.get('user_bash')({}, ctx);
      assert.equal(process.env.VINE_SESSION_ID, id);
    }
  });
});

test('Pi context includes outcomes and directs the reader to omitted rules', async (t) => {
  const root = tempProject(t, { config: { mem_inject: true }, memory: memoryCache({ x: { id: 'x', last_user: 'Continue', last_assistant: 'OUTCOME_SENTINEL' } }) });
  const specDir = path.join(root, '.vine', 'spec');
  fs.mkdirSync(specDir, { recursive: true });
  const conventions = path.join(specDir, 'conventions.md');
  fs.writeFileSync(conventions, 'old rule\n'.repeat(500) + 'new rule\n');
  const { handlers } = loadExtension();
  const output = await inProject(root, () => handlers.get('before_agent_start')({ systemPrompt: 'BASE' }));
  assert.match(output.systemPrompt, /last outcome: OUTCOME_SENTINEL/);
  assert.match(output.systemPrompt, /Omitted/);
  assert.ok(output.systemPrompt.includes(conventions));
});

test('mem_recent zero disables individual session recall on Pi too', async (t) => {
  const root = tempProject(t, { config: { mem_inject: true, mem_recent: 0 }, memory: memoryCache(CACHED_SESSIONS) });
  const { handlers } = loadExtension();
  const output = await inProject(root, () => handlers.get('before_agent_start')({ systemPrompt: 'BASE' }));
  assert.ok(!output.systemPrompt.includes('add cross-session memory'));
});

test('Pi default context ignores cached discovery state', async (t) => {
  const root = tempProject(t, { memory: { ...memoryCache({}), discovery_capped: true } });
  const { handlers } = loadExtension();
  const output = await inProject(root, () => handlers.get('before_agent_start')({ systemPrompt: 'BASE' }));
  assert.ok(!output.systemPrompt.includes('Memory discovery was capped'));
  assert.ok(!output.systemPrompt.includes('vine mem refresh --full'));
});

test('Pi rejects malformed legacy task references', async (t) => {
  const keys = ['VINE_SESSION_ID', 'CLAUDE_CODE_SESSION_ID', 'CODEX_THREAD_ID'];
  const previous = Object.fromEntries(keys.map((key) => [key, process.env[key]]));
  for (const key of keys) delete process.env[key];
  t.after(() => {
    for (const key of keys) {
      if (previous[key] === undefined) delete process.env[key];
      else process.env[key] = previous[key];
    }
  });
  const root = tempProject(t);
  const { handlers } = loadExtension();
  for (const active_task of ['../outside', '/absolute', ['bad'], '..']) {
    fs.writeFileSync(path.join(root, '.vine', 'config.json'), JSON.stringify({ active_task }));
    const output = await inProject(root, () => handlers.get('before_agent_start')({ systemPrompt: 'BASE' }));
    assert.match(output.systemPrompt, /No bound task/);
  }
  const outside = path.join(root, 'outside');
  fs.mkdirSync(outside);
  fs.writeFileSync(path.join(outside, 'task.json'), JSON.stringify({ id: 'link', title: 'OUTSIDE_SENTINEL' }));
  fs.mkdirSync(path.join(root, '.vine', 'tasks'));
  fs.symlinkSync(outside, path.join(root, '.vine', 'tasks', 'link'), process.platform === 'win32' ? 'junction' : 'dir');
  fs.writeFileSync(path.join(root, '.vine', 'config.json'), JSON.stringify({ active_task: 'link' }));
  const output = await inProject(root, () => handlers.get('before_agent_start')({ systemPrompt: 'BASE' }));
  assert.ok(!output.systemPrompt.includes('OUTSIDE_SENTINEL'));
});

test('without sendUserMessage the commands degrade to a hint', async () => {
  for (const [command, args] of [
    ['vine-review', ''],
    ['grill', ''],
    ['vine', 'review'],
  ]) {
    const { commands, notices, ctx } = loadExtension({ withSend: false });
    await commands.get(command).handler(args, ctx);
    assert.equal(notices.length, 1, `${command} must still say something`);
    assert.ok(notices[0].length > 0);
  }
});

test('before_agent_start recalls this project’s previous sessions', async (t) => {
  const { handlers } = loadExtension();
  const root = tempProject(t, { config: { mem_inject: true }, memory: memoryCache(CACHED_SESSIONS) });

  const result = await inProject(root, () =>
    handlers.get('before_agent_start')({ systemPrompt: 'BASE' }),
  );

  assert.match(result.systemPrompt, /Optional cached discussion/);
  assert.ok(result.systemPrompt.includes('add cross-session memory'));
  assert.ok(result.systemPrompt.includes('root-caused a readline bug'));
  assert.ok(
    result.systemPrompt.indexOf('add cross-session memory') <
      result.systemPrompt.indexOf('why does it drop lines?'),
    'the newest session must come first',
  );
});

test('mem_recent bounds recall and mem_inject: false turns memory off', async (t) => {
  const { handlers } = loadExtension();
  const limited = tempProject(t, {
    config: { mem_inject: true, mem_recent: 1 },
    memory: memoryCache(CACHED_SESSIONS),
  });

  const result = await inProject(limited, () =>
    handlers.get('before_agent_start')({ systemPrompt: 'BASE' }),
  );

  assert.equal(result.systemPrompt.match(/^last request:/gm).length, 1);
  assert.ok(result.systemPrompt.includes('add cross-session memory'));
  assert.ok(!result.systemPrompt.includes('why does it drop lines?'));

  const { handlers: offHandlers } = loadExtension();
  const off = tempProject(t, {
    config: { mem_inject: false },
    memory: memoryCache(CACHED_SESSIONS),
  });

  const offResult = await inProject(off, () =>
    offHandlers.get('before_agent_start')({ systemPrompt: 'BASE' }),
  );

  assert.ok(!offResult.systemPrompt.includes('Previous Sessions'));
});

test('a project without a memory cache is unaffected', async (t) => {
  const { handlers } = loadExtension();
  const root = tempProject(t);

  const result = await inProject(root, () =>
    handlers.get('before_agent_start')({ systemPrompt: 'BASE' }),
  );

  assert.ok(!result.systemPrompt.includes('Previous Sessions'));
  assert.ok(result.systemPrompt.includes('No bound task'));
  assert.match(result.systemPrompt, /Code state: unknown/);
  assert.match(result.systemPrompt, /Lightweight recovery:.*UNVERIFIED for current code/);
});

test('ponytail_mode lite and ultra reach the model; full is not noise', async (t) => {
  const contextFor = async (config) => {
    const { handlers } = loadExtension();
    const root = tempProject(t, { config });
    const result = await inProject(root, () =>
      handlers.get('before_agent_start')({ systemPrompt: 'BASE' }),
    );
    return result.systemPrompt;
  };

  assert.match(await contextFor({ ponytail_mode: 'lite' }), /Ponytail level: `lite`/);
  assert.match(
    await contextFor({ ponytail_mode: 'ultra' }),
    /push back on any part the need does not justify/,
  );

  // `full` is the behaviour AGENTS.md already states, and an unknown level is not ours
  // to interpret, so neither may add a line the model has to read.
  assert.ok(!(await contextFor({ ponytail_mode: 'full' })).includes('Ponytail level'));
  assert.ok(!(await contextFor({ ponytail_mode: 'sideways' })).includes('Ponytail level'));
});

function pythonInterpreter() {
  const py = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
  return spawnSync(py, ['-c', 'pass'], { encoding: 'utf8' }).status === 0 ? py : null;
}

const STALE = '1999-01-01T00:00:00+00:00';

/** A cache whose `refreshed_at` only moves if the CLI really ran in this project. */
function staleCachePath(root) {
  const cachePath = path.join(root, '.vine', '.mem', 'sessions.json');
  fs.mkdirSync(path.dirname(cachePath), { recursive: true });
  fs.writeFileSync(
    cachePath,
    JSON.stringify({ __version: 1, refreshed_at: STALE, sessions: {} }),
  );
  return cachePath;
}

const refreshedAt = (cachePath) => JSON.parse(fs.readFileSync(cachePath, 'utf8')).refreshed_at;

/** Point the CLI at an empty host directory: never read the developer's real history. */
function isolatedHostDir(t, source) {
  const key = `VINE_MEM_${source.toUpperCase()}_DIR`;
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), `vine-pi-${source}-`));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  process.env[key] = dir;
  t.after(() => delete process.env[key]);
  return dir;
}

/** What `vine init --pi` produces: the extension living inside the project, not the package. */
async function installCopiedExtension(root) {
  const copy = path.join(root, '.pi', 'extensions', 'vine.js');
  fs.mkdirSync(path.dirname(copy), { recursive: true });
  fs.copyFileSync(path.join(REPO_ROOT, 'vine', 'assets', 'pi-extension.js'), copy);
  const loaded = await import(pathToFileURL(copy).href);
  return loaded.default;
}

test('session_start leaves transcript cache unchanged', async (t) => {
  if (!pythonInterpreter()) return t.skip('no python interpreter to run the CLI with');

  const root = tempProject(t, { config: { platforms: ['claude'] } });
  const cachePath = staleCachePath(root);
  isolatedHostDir(t, 'claude');

  const { handlers, notices, ctx } = loadExtension();
  await inProject(root, () => handlers.get('session_start')({}, ctx));

  assert.equal(refreshedAt(cachePath), STALE, 'session_start must not refresh chats');
  assert.equal(notices.length, 1, 'and still greet the session');
});

test('a copied extension reads context without the original source directory', async (t) => {
  if (!pythonInterpreter()) return t.skip('no python interpreter to run the CLI with');

  const root = tempProject(t, { config: { platforms: ['claude'] } });
  fs.writeFileSync(path.join(root, '.vine', '.package-path'), path.join(root, 'missing-source'));
  const cachePath = staleCachePath(root);
  isolatedHostDir(t, 'claude');

  const copied = await installCopiedExtension(root);
  const { handlers, ctx } = loadExtension({ factory: copied });
  await inProject(root, () => handlers.get('session_start')({}, ctx));

  assert.equal(refreshedAt(cachePath), STALE);
  const output = await inProject(root, () => handlers.get('before_agent_start')({ systemPrompt: 'BASE' }, ctx));
  assert.match(output.systemPrompt, /Vine Project Context/);
  assert.ok(!output.systemPrompt.includes('unavailable'));
});

test('a pointer to something that is not vine is ignored', async (t) => {
  const root = tempProject(t, { config: { platforms: ['claude'] } });
  fs.writeFileSync(path.join(root, '.vine', '.package-path'), path.join(root, 'moved-away'));
  const cachePath = staleCachePath(root);

  const copied = await installCopiedExtension(root);
  const { handlers, notices, ctx } = loadExtension({ factory: copied });
  await inProject(root, () => handlers.get('session_start')({}, ctx));

  assert.equal(refreshedAt(cachePath), STALE, 'no CLI on this machine means no refresh');
  assert.equal(notices.length, 1, 'and the session still starts');
});

test('/vine status runs CLI asynchronously and symlinked .vine is ignored', async (t) => {
  if (!pythonInterpreter()) return t.skip('no python interpreter to run the CLI with');

  const root = tempProject(t);
  const { commands, notices, ctx } = loadExtension();

  // Verify symlinked/junctioned .vine is rejected by findVineRoot.
  const outside = fs.mkdtempSync(path.join(os.tmpdir(), 'vine-pi-outside-'));
  const linkedProject = fs.mkdtempSync(path.join(os.tmpdir(), 'vine-pi-linked-'));
  t.after(() => fs.rmSync(outside, { recursive: true, force: true }));
  t.after(() => fs.rmSync(linkedProject, { recursive: true, force: true }));
  fs.mkdirSync(path.join(outside, '.vine'), { recursive: true });
  fs.symlinkSync(
    path.join(outside, '.vine'),
    path.join(linkedProject, '.vine'),
    process.platform === 'win32' ? 'junction' : 'dir',
  );
  const { handlers } = loadExtension();
  const linkedResult = await inProject(linkedProject, () =>
    handlers.get('before_agent_start')({ systemPrompt: 'BASE' }),
  );
  assert.equal(linkedResult, undefined, 'symlinked .vine must not be treated as a project root');

  // Verify /vine status does not block the Node event loop while waiting on Python.
  await inProject(root, async () => {
    let timerFired = false;
    const timer = setTimeout(() => { timerFired = true; }, 0);
    try {
      await commands.get('vine').handler('status', ctx);
      assert.equal(timerFired, true, '/vine CLI execution must keep the event loop responsive');
      assert.equal(notices.length, 1);
    } finally {
      clearTimeout(timer);
    }
  });
});

test('before_agent_start caches unchanged context, refreshes on change/compaction, and respects ctx.cwd', async (t) => {
  const root = tempProject(t);
  const counterFile = path.join(root, '.vine', 'calls.txt');
  fs.writeFileSync(
    path.join(root, '.vine', 'hooks', 'context.py'),
    `import pathlib\np = pathlib.Path(${JSON.stringify(counterFile)})\nn = int(p.read_text()) + 1 if p.exists() else 1\np.write_text(str(n))\nprint(f"CALL_{n}")\n`,
  );
  const { handlers } = loadExtension();
  const ctx = { cwd: root, sessionManager: { getSessionId: () => 'cache-session' } };

  // Calling from outside root still resolves via ctx.cwd, and identical turns hit cache without spawning Python.
  const first = await handlers.get('before_agent_start')({ systemPrompt: 'BASE' }, ctx);
  const second = await handlers.get('before_agent_start')({ systemPrompt: 'BASE' }, ctx);
  assert.match(first.systemPrompt, /CALL_1/);
  assert.equal(second.systemPrompt, first.systemPrompt);
  assert.equal(fs.readFileSync(counterFile, 'utf8'), '1');

  // Mutating a watched record invalidates the fingerprint and refreshes context.
  fs.writeFileSync(path.join(root, '.vine', 'config.json'), JSON.stringify({ ponytail_mode: 'ultra' }));
  const third = await handlers.get('before_agent_start')({ systemPrompt: 'BASE' }, ctx);
  assert.match(third.systemPrompt, /CALL_2/);
  assert.equal(fs.readFileSync(counterFile, 'utf8'), '2');

  // Compaction explicitly clears the cache so the next turn recovers fresh state.
  await handlers.get('session_compact')({}, ctx);
  const fourth = await handlers.get('before_agent_start')({ systemPrompt: 'BASE' }, ctx);
  assert.match(fourth.systemPrompt, /CALL_3/);
  assert.equal(fs.readFileSync(counterFile, 'utf8'), '3');

  // Updating another task's task.json invalidates the fingerprint without touching .vine/tasks dir mtime.
  const otherTaskDir = path.join(root, '.vine', 'tasks', 'other-task');
  fs.mkdirSync(otherTaskDir, { recursive: true });
  fs.writeFileSync(path.join(otherTaskDir, 'task.json'), JSON.stringify({ id: 'other-task', title: 'B', status: 'planning' }));
  await handlers.get('before_agent_start')({ systemPrompt: 'BASE' }, ctx);
  const callsAfterCreate = fs.readFileSync(counterFile, 'utf8');
  fs.writeFileSync(path.join(otherTaskDir, 'task.json'), JSON.stringify({ id: 'other-task', title: 'B', status: 'active' }));
  await handlers.get('before_agent_start')({ systemPrompt: 'BASE' }, ctx);
  assert.equal(Number(fs.readFileSync(counterFile, 'utf8')), Number(callsAfterCreate) + 1);
});

test('/vine forwards root CLI subcommands including quoted arguments', async (t) => {
  if (!pythonInterpreter()) return t.skip('no python interpreter to run the CLI with');
  const root = tempProject(t, { config: { platforms: ['pi'] } });
  const { commands, notices } = loadExtension();
  const ctx = { cwd: root, ui: { notify: (text) => notices.push(text) } };
  await commands.get('vine').handler('platforms --json', ctx);
  assert.equal(notices.length, 1);
  const parsed = JSON.parse(notices[0]);
  assert.equal(parsed.platforms[0].id, 'pi');

  await commands.get('vine').handler('context --lightweight --query "foo bar" --json', ctx);
  assert.equal(notices.length, 2);
  const ctxOut = JSON.parse(notices[1]);
  assert.equal(ctxOut.code_state, 'unknown');
});
