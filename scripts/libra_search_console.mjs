#!/usr/bin/env node
/**
 * Read-only Search Console collector for books.keenpeak.net (Libra).
 * Reuses the EngPeak collector's aggregation, atomic write and HTML render;
 * only the property and output paths differ. Never writes to Google.
 */
import { createSign } from 'node:crypto';
import * as fs from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { buildWindow, collectReport, safeReason } from '/root/scripts/search_console_aggregation.mjs';
import { writeAtomic, renderHTML } from '/root/scripts/engpeak_search_console.mjs';

export const SITE = 'https://books.keenpeak.net/';
export const DEFAULT_PATHS = Object.freeze({
  key: '/root/.config/duduang19/search-console.json',
  html: '/root/downloads/libra-search-queries.html',
  proof: '/root/libra/data/search_console.json',
  failure: '/root/libra/data/search_console_failed_run.json',
});
const SCOPE = 'https://www.googleapis.com/auth/webmasters.readonly';

function parseDays(argv) {
  if (!argv.length) return 28;
  if (argv.length !== 2 || argv[0] !== '--days' || !/^\d+$/.test(argv[1])) throw new Error('INVALID_ARGUMENTS');
  return Number(argv[1]);
}
async function jsonRequest(fetcher, url, options) {
  const response = await fetcher(url, { ...options, signal: AbortSignal.timeout(30000) });
  if (!response.ok) throw Object.assign(new Error('HTTP_FAILURE'), { status: response.status });
  return response.json();
}

export async function main(argv = [], deps = {}) {
  const paths = { ...DEFAULT_PATHS, ...deps.paths };
  const io = deps.fs ?? fs;
  const now = (deps.clock ?? (() => new Date()))();
  const log = deps.log ?? console.log;
  const atomic = (path, content) => writeAtomic(path, content, io);
  try {
    const days = parseDays(argv);
    buildWindow(days, now);
    const key = await (deps.readKey ?? (async () => JSON.parse(await io.readFile(paths.key, 'utf8'))))();
    const encode = value => Buffer.from(JSON.stringify(value)).toString('base64url');
    const issued = Math.floor(now.getTime() / 1000);
    const claim = `${encode({ alg: 'RS256', typ: 'JWT' })}.${encode({ iss: key.client_email, scope: SCOPE, aud: 'https://oauth2.googleapis.com/token', iat: issued, exp: issued + 3600 })}`;
    const signature = (deps.sign ?? ((v, k) => createSign('RSA-SHA256').update(v).sign(k, 'base64url')))(claim, key.private_key);
    const fetcher = deps.fetch ?? globalThis.fetch;
    const auth = await jsonRequest(fetcher, 'https://oauth2.googleapis.com/token', { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: new URLSearchParams({ grant_type: 'urn:ietf:params:oauth:grant-type:jwt-bearer', assertion: `${claim}.${signature}` }) });
    if (typeof auth?.access_token !== 'string' || !auth.access_token) throw new Error('AUTH_FAILED');
    const report = await collectReport({ days, now, property: SITE, transport: body => jsonRequest(fetcher, `https://www.googleapis.com/webmasters/v3/sites/${encodeURIComponent(SITE)}/searchAnalytics/query`, { method: 'POST', headers: { Authorization: `Bearer ${auth.access_token}`, 'Content-Type': 'application/json' }, body: JSON.stringify(body) }) });
    if (['property', 'query', 'page'].every(kind => report[kind].status === 'UNKNOWN')) throw new Error('NO_VALID_RESPONSES');
    await io.mkdir(dirname(paths.proof), { recursive: true, mode: 0o700 });
    await atomic(paths.proof, `${JSON.stringify(report, null, 2)}\n`);
    await atomic(paths.html, renderHTML(report).replace('<title>Search Console</title>', '<title>Search Console · books.keenpeak.net</title>'));
    try {
      const day = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Bangkok' }).format(now);
      const history = join(dirname(paths.proof), 'gsc_history');
      await io.mkdir(history, { recursive: true, mode: 0o700 });
      await atomic(join(history, `libra_search_console-${day}.json`), `${JSON.stringify(report, null, 2)}\n`);
    } catch { log('libra-search-console · history copy not written'); }
    const m = report.property.metrics;
    log(`libra-search-console · ${report.property.status}${m ? ` · clicks ${m.clicks} · impressions ${m.impressions}` : ''} · ${report.metadata.window.startDate}..${report.metadata.window.endDate}`);
    return { exitCode: 0, report };
  } catch (error) {
    const failure = { status: 'FAILED', fetched_at: now.toISOString(), reason: safeReason(error) };
    try { await io.mkdir(dirname(paths.failure), { recursive: true, mode: 0o700 }); await atomic(paths.failure, `${JSON.stringify(failure, null, 2)}\n`); } catch { /* exit code still signals failure */ }
    log(`libra-search-console · FAILED · ${failure.reason.type}${failure.reason.http_status ? ` HTTP ${failure.reason.http_status}` : ''}`);
    return { exitCode: 1, failure };
  }
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  process.exitCode = (await main(process.argv.slice(2))).exitCode;
}
