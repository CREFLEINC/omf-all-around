#!/usr/bin/env node
/**
 * 실증 환경 — 처음 한 번(또는 단위를 다시 돌리기 전에) 필요한 계정·사번만 만든다.
 *
 * 실행: omf-all-around 폴더에서 node manual/verify/env/seed.cjs
 *
 * - DB 는 실증 전용 복사본 omf_mes_verify 만 쓴다(VERIFY_DB 로 바꿈). 원본·운영 DB 이름이면 멈춘다.
 * - 현장과 같게: 관리자 계정은 이 DB 에 원래 있는 「시스템 운영자」 역할을 그대로 쓴다(권한을 더 주지 않는다).
 *   자재 담당은 업무 영역 화면 + 공통 화면만 가진 역할을 만든다(config.json).
 * - 새 담당 계정은 「첫 로그인 때 비밀번호를 바꿔야 함」으로 둔다 — 「처음 사용하기」 실증이 그 화면을 거치게.
 *   실행할 때마다 임시 비밀번호를 새로 만들고 다시 「바꿔야 함」으로 돌린다(단위를 처음부터 다시 돌릴 수 있게).
 * - 단말은 만들지 않는다. 관리자 역할 에이전트가 관리웹 단말 관리에서 직접 등록한다(현장 순서 그대로).
 * - 비밀번호는 env/login.local.md(권한 600, git 제외)에만 쓴다. 화면·로그에 내지 않는다.
 */
const { randomBytes, scrypt } = require('node:crypto');
const { readFileSync, writeFileSync, existsSync, chmodSync } = require('node:fs');
const { join, resolve } = require('node:path');

const DIR = __dirname;
const ROOT = resolve(DIR, '..', '..', '..');
const cfg = JSON.parse(readFileSync(join(DIR, 'config.json'), 'utf8'));
const DB_NAME = process.env.VERIFY_DB ?? cfg.db;
if (!/^omf_mes_verify/.test(DB_NAME)) throw new Error(`실증 DB(omf_mes_verify…)가 아니다: ${DB_NAME}`);
const SRV = [process.env.SRV, join(ROOT, '..', 'omf-mes-server'), join(ROOT, 'omf-mes-server')]
  .filter(Boolean).map((d) => resolve(d)).find((d) => existsSync(join(d, 'node_modules/@prisma/client')));
if (!SRV) throw new Error('서버 코드를 못 찾았다. SRV=<omf-mes-server 경로>');

function loadEnv() {
  const env = {};
  for (const line of readFileSync(join(SRV, '.env'), 'utf8').split('\n')) {
    const m = line.match(/^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$/);
    if (!m) continue;
    let v = m[2];
    if ((v.startsWith('"') && v.endsWith('"')) || (v.startsWith("'") && v.endsWith("'"))) v = v.slice(1, -1);
    env[m[1]] = v;
  }
  const u = new URL(env.DATABASE_URL);
  u.pathname = `/${DB_NAME}`;
  process.env.DATABASE_URL = u.toString();
}
loadEnv();
const { PrismaClient } = require(join(SRV, 'node_modules/@prisma/client'));
const p = new PrismaClient();

function hashPassword(password) {
  const N = 2 ** 15, r = 8, pp = 1, salt = randomBytes(16);
  return new Promise((res, rej) => scrypt(password, salt, 64, { N, r, p: pp, maxmem: 128 * N * r * 2 }, (err, key) =>
    err ? rej(err) : res(['scrypt', N, r, pp, salt.toString('base64'), key.toString('base64')].join('$'))));
}
function tempPassword() {
  const A = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789';
  let s = ''; for (const b of randomBytes(32)) if (s.length < 12) s += A[b % A.length];
  return `${s}!7`;
}
// config 의 화면은 「코드(이름)」 꼴로 적는다. 권한 코드는 괄호 앞만 쓴다.
const code = (s) => s.split('(')[0].trim();

async function main() {
  const plant = await p.plant.findFirst({ where: { plant_code: cfg.plant_code } });
  if (!plant) throw new Error(`공장 ${cfg.plant_code} 가 없다`);
  const allCodes = [...new Set([...readFileSync(join(SRV, 'src/common/permissions/permissions.ts'), 'utf8')
    .matchAll(/code: '([A-Z]-[0-9A-Z-]+)'/g)].map((x) => x[1]))];
  const out = { db: DB_NAME, plant: cfg.plant_code, accounts: [], workers: [] };
  const secrets = [];

  for (const a of cfg.accounts) {
    let role = await p.role.findUnique({ where: { role_code: a.role_code } });
    if (!role && a.role) {
      role = await p.role.create({ data: { role_code: a.role_code, role_name: a.role.name } });
    }
    if (!role) throw new Error(`역할 ${a.role_code} 가 없다`);
    if (a.role) { // 실증이 만든 역할만 권한을 맞춘다. DB 에 원래 있던 역할은 건드리지 않는다.
      const want = [...a.role.screens.map(code),
        ...allCodes.filter((c) => (a.role.prefixes ?? []).some((pf) => c.startsWith(pf)))];
      await p.role_permission.deleteMany({ where: { role_id: role.role_id } });
      await p.role_permission.createMany({ data: [...new Set(want)].map((permission_code) => ({ role_id: role.role_id, permission_code })) });
    }
    let user = await p.app_user.findUnique({ where: { login_id: a.login_id } });
    if (!user) user = await p.app_user.create({ data: { login_id: a.login_id, user_name: a.user_name, status_code: 'EMPLOYED' } });
    await p.user_role.upsert({ where: { app_user_id_role_id: { app_user_id: user.app_user_id, role_id: role.role_id } },
      create: { app_user_id: user.app_user_id, role_id: role.role_id }, update: {} });
    if (!(await p.user_data_scope.findFirst({ where: { app_user_id: user.app_user_id, plant_id: plant.plant_id } }))) {
      await p.user_data_scope.create({ data: { app_user_id: user.app_user_id, business_unit_id: plant.business_unit_id, plant_id: plant.plant_id } });
    }
    const pw = tempPassword();
    const cred = { password_hash: await hashPassword(pw), password_algo: 'scrypt', password_changed_at: new Date(),
      must_change_password: !!a.must_change_password, failed_attempt_count: 0, locked_until: null };
    await p.user_credential.upsert({ where: { app_user_id: user.app_user_id }, create: { app_user_id: user.app_user_id, ...cred }, update: cred });
    out.accounts.push({ key: a.key, login_id: a.login_id, user_name: a.user_name, role: role.role_name, must_change_password: !!a.must_change_password });
    secrets.push(`| ${a.key} | ${a.login_id} | ${pw} |`);
  }

  for (const w of cfg.workers) {
    const found = await p.worker.findUnique({ where: { worker_no: w.worker_no } });
    if (!found) await p.worker.create({ data: { worker_no: w.worker_no, worker_name: w.worker_name,
      business_unit_id: plant.business_unit_id, plant_id: plant.plant_id, status_code: 'EMPLOYED' } });
    out.workers.push(w);
  }

  if (cfg.deactivate_logins?.length) {
    const r = await p.app_user.updateMany({ where: { login_id: { in: cfg.deactivate_logins } }, data: { is_active: false } });
    out.deactivated = r.count;
  }
  writeFileSync(join(DIR, 'seed.json'), JSON.stringify(out, null, 2) + '\n');
  const sec = join(DIR, 'login.local.md');
  writeFileSync(sec, ['# 실증 로그인 값 (git 제외 · 화면·로그·보고에 옮기지 않는다)', '',
    '| 키 | 아이디 | 임시 비밀번호 |', '|---|---|---|', ...secrets, '',
    '첫 로그인에서 비밀번호를 바꾸는 계정은, 바꾼 새 비밀번호를 이 표 아래에 `| 키 | 새 비밀번호 |` 로 덧붙여 다음 역할이 쓰게 한다.', ''].join('\n'));
  chmodSync(sec, 0o600);
  console.log(`계정 ${out.accounts.length}개 · 사번 ${out.workers.length}개 준비 → manual/verify/env/seed.json (비밀번호는 login.local.md)`);
}
main().catch((e) => { console.error(e.message); process.exitCode = 1; }).finally(() => p.$disconnect());
