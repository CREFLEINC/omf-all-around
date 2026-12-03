#!/usr/bin/env node
/**
 * 「생산 창고 → 실적 흐름」 직접 시험 — 데이터 준비 (016·017·018·019·020·021 묶음, 2026-12-02 main).
 *
 * 실행: omf-all-around 폴더에서 node scenarios/flow-1202/prep/prep.cjs  (다른 PC 준비는 scenarios/flow-1202/README.md)
 *
 * - DB 는 시험 전용 복사본(기본 omf_mes_flow, FLOW_DB 로 바꿈)만 쓴다. 원본 omf_mes 이름이면 멈춘다.
 *   서버(기본 http://localhost:3340/api, API_BASE 로 바꿈)가 그 DB 로 떠 있어야 한다.
 * - 서버 코드 위치: SRV(기본 omf-all-around/omf-mes-server, node_modules 설치돼 있어야 함). DB 접속 값·JWT_SECRET 은
 *   SRV_ENV(기본 omf-all-around/omf-mes-server/.env)에서 읽고 DB 이름만 바꾼다.
 * - 공장: PLANT_ID(기본 2).
 * - 한 번만 만드는 기준정보(이름 머리 「흐름시험」, 코드 머리 VFL-): 생산 창고(위치 2칸)·현장 창고·공정 2개(가공·조립)·
 *   라인·작업자·관리웹 계정 vflow·POP 단말 3대(시험에서 맡는 일: A 작업 시작 / B 자재 투입·반납 / C 실적·완료·마감 — #402 이후 기능은 모두 켬)·PDA 1대.
 * - 실행할 때마다 새 접미사로 품목(자재 A·B, 완제품)·BOM·Routing(10 가공 스캔 켬 → 20 조립 스캔 끔)·계획·
 *   자재 LOT 재고·W/O 2개를 만들고 W/O 를 앱 API(:release)로 배포한다(→ 출고 요청·피킹 지시서 생김).
 * - 결과: prep/last-run.md(볼 값) · prep/last-run.json(리허설용) · prep/login.local.md(로그인 값·단말 등록 코드, 600).
 *   비밀값은 화면·로그에 내지 않는다.
 */
const { randomBytes, scrypt } = require('node:crypto');
const { readFileSync, writeFileSync, existsSync, chmodSync } = require('node:fs');
const { join, resolve } = require('node:path');

const DIR = __dirname;
const ROOT = join(DIR, '..', '..', '..'); // omf-all-around
const BASE = process.env.API_BASE ?? 'http://localhost:3340/api';
const DB_NAME = process.env.FLOW_DB ?? 'omf_mes_flow';
if (DB_NAME === 'omf_mes') throw new Error('원본 DB(omf_mes)에는 쓰지 않는다. 복사본 이름을 FLOW_DB 로 준다');
// 상대경로로 줘도 require 가 이 파일 기준으로 풀지 않게 절대경로로 바꾼다. 저장소 옆 폴더(../omf-mes-server)도 찾는다.
const SRV = [process.env.SRV, join(ROOT, 'omf-mes-server'), join(ROOT, '..', 'omf-mes-server')]
  .filter(Boolean).map((d) => resolve(d)).find((d) => existsSync(join(d, 'node_modules/@prisma/client')));
if (!SRV) throw new Error('서버 코드를 못 찾았다. SRV=<omf-mes-server 경로> 로 주고, 그 폴더에서 pnpm install 을 먼저 한다');
const SRV_ENV = resolve(process.env.SRV_ENV ?? join(SRV, '.env'));

function loadEnv() {
  const env = {};
  for (const line of readFileSync(SRV_ENV, 'utf8').split('\n')) {
    const m = line.match(/^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$/);
    if (!m) continue;
    let v = m[2];
    if ((v.startsWith('"') && v.endsWith('"')) || (v.startsWith("'") && v.endsWith("'"))) v = v.slice(1, -1);
    env[m[1]] = v;
  }
  const u = new URL(env.DATABASE_URL);
  u.pathname = `/${DB_NAME}`;
  process.env.DATABASE_URL = u.toString();
  process.env.JWT_SECRET = env.JWT_SECRET;
  if (new URL(process.env.DATABASE_URL).pathname !== `/${DB_NAME}`) throw new Error(`${DB_NAME} 가 아니다`);
}
loadEnv();

const { PrismaClient } = require(join(SRV, 'node_modules/@prisma/client'));
const { JwtService } = require(join(SRV, 'node_modules/@nestjs/jwt'));
const p = new PrismaClient();
const jwt = new JwtService({ secret: process.env.JWT_SECRET });

const X = 'VFL';
const NAME = '흐름시험';
const PLANT = BigInt(process.env.PLANT_ID ?? 2);
const WORKER_NO = '940202';
const LOGIN_ID = 'vflow';
const pad = (n) => String(n).padStart(2, '0');
const vnToday = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Ho_Chi_Minh' }).format(new Date());
const ensure = async (find, create) => (await find()) ?? create();

function hashPassword(password) {
  const N = 2 ** 15, r = 8, pp = 1, salt = randomBytes(16);
  return new Promise((resolve, reject) => scrypt(password, salt, 64, { N, r, p: pp, maxmem: 128 * N * r * 2 }, (err, key) =>
    err ? reject(err) : resolve(['scrypt', N, r, pp, salt.toString('base64'), key.toString('base64')].join('$'))));
}
function tempPassword() {
  const A = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789';
  let s = ''; for (const b of randomBytes(32)) if (s.length < 14) s += A[b % A.length];
  return s;
}
async function api(method, path, { cookie, body, headers = {} } = {}) {
  const h = { 'Content-Type': 'application/json', Cookie: cookie, ...headers };
  if (method !== 'GET') h['Idempotency-Key'] = h['Idempotency-Key'] ?? crypto.randomUUID();
  const r = await fetch(BASE + path, { method, headers: h, body: body === undefined ? undefined : JSON.stringify(body) });
  const text = await r.text();
  let json; try { json = JSON.parse(text); } catch { json = text; }
  return { status: r.status, body: json, etag: r.headers.get('etag') };
}

/** 한 번만 만드는 기준정보. */
async function masters() {
  const plant = await p.plant.findUniqueOrThrow({ where: { plant_id: PLANT } });
  const uom = (await p.uom.findUniqueOrThrow({ where: { uom_code: 'EA' } })).uom_id;
  const m = { plant, uom };
  m.wh = await ensure(() => p.warehouse.findFirst({ where: { warehouse_code: `${X}-P` } }),
    () => p.warehouse.create({ data: { plant_id: PLANT, business_unit_id: plant.business_unit_id, warehouse_code: `${X}-P`, warehouse_name: `${NAME} 생산창고`, warehouse_type_code: 'PRODUCTION', management_level_code: 'LOCATION' } }));
  const loc = (wh, code, name, type) => ensure(() => p.location.findFirst({ where: { location_code: code } }),
    () => p.location.create({ data: { warehouse_id: wh.warehouse_id, location_code: code, location_name: name, location_type_code: type } }));
  m.L1 = await loc(m.wh, `${X}-P-A01`, `${NAME} 선반 A01`, 'BIN');
  m.L2 = await loc(m.wh, `${X}-P-A02`, `${NAME} 선반 A02`, 'BIN');
  m.site = await ensure(() => p.warehouse.findFirst({ where: { warehouse_code: `${X}-WIP` } }),
    () => p.warehouse.create({ data: { plant_id: PLANT, business_unit_id: plant.business_unit_id, warehouse_code: `${X}-WIP`, warehouse_name: `${NAME} 현장`, warehouse_type_code: 'GENERAL', management_level_code: 'WAREHOUSE' } }));
  m.WIPL = await loc(m.site, `${X}-WIP-01`, `${NAME} 현장 자리`, 'DEFAULT');
  const proc = (code, name) => ensure(() => p.process.findFirst({ where: { process_code: `${X}-${code}` } }),
    () => p.process.create({ data: { process_code: `${X}-${code}`, process_name: name, process_type_code: 'MACHINING' } }));
  m.p10 = await proc('P10', `${NAME} 가공`);
  m.p20 = await proc('P20', `${NAME} 조립`);
  m.line = await ensure(() => p.production_line.findFirst({ where: { plant_id: PLANT, line_code: `${X}-LN` } }),
    () => p.production_line.create({ data: { plant_id: PLANT, line_code: `${X}-LN`, line_name: `${NAME} 라인`, default_wip_location_id: m.WIPL.location_id } }));
  m.worker = await ensure(() => p.worker.findUnique({ where: { worker_no: WORKER_NO } }),
    () => p.worker.create({ data: { worker_no: WORKER_NO, worker_name: `${NAME} 작업자`, business_unit_id: plant.business_unit_id, plant_id: PLANT, status_code: 'EMPLOYED' } }));

  // 관리웹 계정 — 시험 전용 역할에 앱의 모든 기능 권한(서버 permissions.ts 목록)을 준다. 복사 DB 의 시스템 관리자 역할에는
  // 최근 화면(W-02-14 등) 권한이 빠져 있을 수 있다.
  const permSrc = readFileSync(join(SRV, 'src/common/permissions/permissions.ts'), 'utf8');
  const codes = [...new Set([...permSrc.matchAll(/code: '([A-Z]-[0-9A-Z-]+)'/g)].map((x) => x[1]))];
  const admin = await ensure(() => p.role.findUnique({ where: { role_code: `${X}_ALL` } }), () => p.role.create({ data: { role_code: `${X}_ALL`, role_name: `${NAME} 전체 권한` } }));
  await p.role_permission.createMany({ data: codes.map((permission_code) => ({ role_id: admin.role_id, permission_code })), skipDuplicates: true });
  m.user = await ensure(() => p.app_user.findUnique({ where: { login_id: LOGIN_ID } }),
    () => p.app_user.create({ data: { login_id: LOGIN_ID, user_name: `${NAME} 관리자`, status_code: 'EMPLOYED' } }));
  await p.user_role.upsert({ where: { app_user_id_role_id: { app_user_id: m.user.app_user_id, role_id: admin.role_id } }, create: { app_user_id: m.user.app_user_id, role_id: admin.role_id }, update: {} });
  if (!(await p.user_data_scope.findFirst({ where: { app_user_id: m.user.app_user_id, plant_id: PLANT } }))) {
    await p.user_data_scope.create({ data: { app_user_id: m.user.app_user_id, business_unit_id: plant.business_unit_id, plant_id: PLANT } });
  }

  // 단말 — 두 공정 모두 배정. omf-all-around#402 1단계부터 단말은 공정만 고르고 배정한 공정에서는 모든 기능을 쓴다
  // (서버도 배정 줄의 기능을 늘 모두 켠다). A·B·C 는 시험에서 맡는 일만 나눈 이름이다 — 기능을 막지 않는다.
  const now = new Date();
  const ALL = { can_start_work: true, can_complete_work: true, can_close_work_order: true, can_input_material: true, can_input_result: true,
    can_input_inspection: true, can_print_label: true, can_cancel_input: true, can_return_material: true };
  const roles = {
    A: { label: '작업 시작', flags: ALL },
    B: { label: '자재 투입·반납', flags: ALL },
    C: { label: '실적·완료·마감', flags: ALL },
  };
  m.pops = {};
  for (const [k, role] of Object.entries(roles)) {
    const code = `${X}-POP-${k}`;
    const t = await ensure(() => p.terminal.findUnique({ where: { terminal_code: code } }),
      () => p.terminal.create({ data: { terminal_code: code, plant_id: PLANT, terminal_type_code: 'POP', status_code: 'RUNNING', token_issued_at: now, registered_token_version: 1, registration_confirmed_at: now } }));
    for (const proc of [m.p10, m.p20]) {
      await p.terminal_process.upsert({ where: { terminal_id_process_id: { terminal_id: t.terminal_id, process_id: proc.process_id } },
        create: { terminal_id: t.terminal_id, process_id: proc.process_id, ...role.flags }, update: { ...role.flags } });
    }
    m.pops[k] = { terminal: t, label: role.label };
  }
  m.pda = await ensure(() => p.terminal.findUnique({ where: { terminal_code: `${X}-PDA` } }),
    () => p.terminal.create({ data: { terminal_code: `${X}-PDA`, plant_id: PLANT, terminal_type_code: 'MOBILE', status_code: 'RUNNING', warehouse_id: m.wh.warehouse_id, token_issued_at: now } }));
  return m;
}

const regCode = (t) => jwt.sign({ sub: Number(t.terminal_id), typ: 'terminal', tv: t.token_version, terminalCode: t.terminal_code, plantId: Number(PLANT) }, { expiresIn: 30 * 24 * 3600 });

async function main() {
  const m = await masters();
  const UOM = m.uom;
  // 예전 준비에서 남은 W/O 는 POP 목록을 어지럽히지 않게 취소로 돌린다(마감된 것은 그대로).
  // 복사해 온 예전 시험 W/O(다른 머리)도 열린 것은 취소로 돌린다 — 이 DB 는 흐름 시험 전용이라 관리웹 마감 목록을 깨끗하게 둔다.
  const old = await p.work_order.updateMany({ where: { status_code: { in: ['PLANNED', 'RELEASED', 'IN_PROGRESS', 'SUSPENDED'] } }, data: { status_code: 'CANCELLED' } });
  if (old.count) console.log(`예전 W/O ${old.count}개를 취소로 돌렸다.`);
  const sessions = await p.work_session.updateMany({ where: { status_code: { not: 'ENDED' } }, data: { status_code: 'ENDED', ended_at: new Date() } });
  if (sessions.count) console.log(`열린 작업 세션 ${sessions.count}개를 닫았다.`);
  // 취소된 W/O 의 아직 손대지 않은 출고 요청·피킹 지시서도 취소 — PDA 「생산창고 출고」 목록에 남지 않게.
  const pk = await p.$executeRawUnsafe(`
    update logistics.picking_order po set status_code = 'CANCELLED'
      from logistics.material_issue_request mir join production.work_order w on w.work_order_id = mir.work_order_id
     where po.source_document_type_code = 'MATERIAL_ISSUE_REQUEST' and po.source_document_id = mir.material_issue_request_id
       and w.status_code = 'CANCELLED' and po.status_code = 'REGISTERED'`);
  await p.$executeRawUnsafe(`
    update logistics.material_issue_request mir set status_code = 'CANCELLED'
      from production.work_order w
     where w.work_order_id = mir.work_order_id and w.status_code = 'CANCELLED' and mir.status_code = 'REGISTERED'`);
  if (pk) console.log(`남은 피킹 지시서 ${pk}개를 취소했다.`);
  const d = new Date();
  let sfx = `F${pad(d.getMonth() + 1)}${pad(d.getDate())}${pad(d.getHours())}${pad(d.getMinutes())}`;
  for (let i = 0; await p.item.findFirst({ where: { item_code: `${X}-${sfx}-A` } }); i++) sfx += 'abcdefghij'[i];
  const P = `${X}-${sfx}`;

  // ---- 품목·Routing·BOM·계획
  const item = (code, name, type) => p.item.create({ data: { item_code: code, item_name: name, item_type_code: type, base_uom_id: UOM, fifo_policy_code: 'FIFO', lot_controlled: true } });
  const A = await item(`${P}-A`, `${NAME} 자재 A 원판 ${sfx}`, 'RAW_MATERIAL');
  const B = await item(`${P}-B`, `${NAME} 자재 B 볼트 ${sfx}`, 'RAW_MATERIAL');
  const FG = await item(`${P}-FG`, `${NAME} 완제품 ${sfx}`, 'FINISHED');
  const routing = await p.routing.create({ data: { item_id: FG.item_id, routing_code: `${P}-RT`, routing_version: 1, status_code: 'CONFIRMED' } });
  const op10 = await p.routing_operation.create({ data: { routing_id: routing.routing_id, operation_seq: 10, process_id: m.p10.process_id, operation_name: '가공(자재 스캔 켬)', material_input_managed: true } });
  const op20 = await p.routing_operation.create({ data: { routing_id: routing.routing_id, operation_seq: 20, process_id: m.p20.process_id, operation_name: '조립(자재 스캔 끔)', material_input_managed: false } });
  const bom = await p.bom.create({ data: { parent_item_id: FG.item_id, bom_code: `${P}-BOM`, bom_version: 1, status_code: 'CONFIRMED', effective_from: new Date('2026-01-01T00:00:00Z'), base_qty: 1, base_uom_id: UOM } });
  await p.bom_component.create({ data: { bom_id: bom.bom_id, component_item_id: A.item_id, required_qty: 2, routing_operation_id: op10.routing_operation_id, uom_id: UOM, sequence_no: 1 } });
  await p.bom_component.create({ data: { bom_id: bom.bom_id, component_item_id: B.item_id, required_qty: 1, routing_operation_id: op20.routing_operation_id, uom_id: UOM, sequence_no: 2 } });
  const QTY = 50;
  const order = await p.production_order.create({ data: { production_order_no: `${P}-PO`, business_unit_id: m.plant.business_unit_id, plant_id: PLANT, item_id: FG.item_id, order_qty: QTY, uom_id: UOM, status_code: 'RECEIVED' } });
  const plan = await p.production_plan.create({ data: { production_order_id: order.production_order_id, plan_no: `${P}-PP`, plan_date: new Date(`${vnToday()}T00:00:00Z`), planned_qty: QTY, uom_id: UOM, bom_id: bom.bom_id, routing_id: routing.routing_id, status_code: 'CONFIRMED' } });

  // ---- 시작 재고: 생산창고에 자재 LOT(생성일 = 선출 순서)
  let seq = 0;
  const lots = {};
  async function stock(key, it, qty, loc, created) {
    const lotNo = `${it.item_code}|${qty}|${created.slice(2).replace(/-/g, '')}|SUPFL|${String(++seq).padStart(4, '0')}`;
    const lot = await p.lot.create({ data: { lot_no: lotNo, item_id: it.item_id, lot_type_code: 'MATERIAL', plant_id: PLANT, initial_qty: qty, uom_id: UOM, source_type_code: 'GOODS_RECEIPT', source_id: 0, status_code: 'NORMAL', created_at: new Date(`${created}T00:00:00Z`) } });
    await p.inventory_balance.create({ data: { legal_entity_id: m.plant.legal_entity_id, business_unit_id: m.plant.business_unit_id, plant_id: PLANT, warehouse_id: m.wh.warehouse_id, location_id: loc.location_id, item_id: it.item_id, lot_id: lot.lot_id,
      quality_status_code: 'NORMAL', inventory_status_code: 'AVAILABLE', ownership_type_code: 'OWNED', on_hand_qty: qty, uom_id: UOM } });
    lots[key] = { lotId: Number(lot.lot_id), lotNo, qty, location: loc.location_code };
  }
  await stock('A1', A, 60, m.L1, '2026-10-01');
  await stock('A2', A, 60, m.L2, '2026-10-02');
  await stock('A3', A, 40, m.L1, '2026-10-09'); // 부족분 추가 출고용(추천 밖)
  await stock('B1', B, 30, m.L1, '2026-10-01');
  await stock('B2', B, 30, m.L2, '2026-10-02');

  // ---- W/O 2개: 10 가공(자재 A 100, LOT 25씩 2개) · 20 조립(자재 B 50, LOT 50 하나)
  const wos = {};
  for (const [k, op, lotSize] of [['W10', op10, 25], ['W20', op20, 50]]) {
    const wo = await p.work_order.create({ data: { work_order_no: `${P}-${k}`, production_plan_id: plan.production_plan_id, routing_operation_id: op.routing_operation_id, item_id: FG.item_id, order_qty: QTY, uom_id: UOM,
      status_code: 'PLANNED', production_line_id: m.line.production_line_id, planned_start_at: new Date(`${vnToday()}T01:00:00Z`), default_wip_location_id: m.WIPL.location_id, default_fg_location_id: m.WIPL.location_id, default_scrap_location_id: m.WIPL.location_id } });
    wos[k] = { id: Number(wo.work_order_id), no: wo.work_order_no, lotSize };
  }
  const cookie = `omf_session=${jwt.sign({ sub: Number(m.user.app_user_id), typ: 'session' }, { expiresIn: 3600 })}`;
  for (const k of Object.keys(wos)) {
    const g = await api('GET', `/production/work-orders/${wos[k].id}`, { cookie });
    if (g.status !== 200) throw new Error(`W/O 조회 실패 ${k} ${g.status} ${JSON.stringify(g.body).slice(0, 300)}`);
    const r = await api('POST', `/production/work-orders/${wos[k].id}:release`, { cookie, body: { lotSize: wos[k].lotSize }, headers: { 'If-Match': g.etag ?? String(g.body.versionNo) } });
    if (r.status !== 200) throw new Error(`W/O 배포 실패 ${k} ${r.status} ${JSON.stringify(r.body).slice(0, 400)}`);
  }
  for (const k of Object.keys(wos)) {
    const rows = await p.$queryRawUnsafe(`
      select mir.issue_request_no, po.picking_order_no, l.lot_no, pl.planned_qty::float as planned, pl.recommended
        from logistics.material_issue_request mir
        join logistics.picking_order po on po.source_document_type_code = 'MATERIAL_ISSUE_REQUEST' and po.source_document_id = mir.material_issue_request_id
        join logistics.picking_line pl on pl.picking_order_id = po.picking_order_id
        left join trace.lot l on l.lot_id = pl.lot_id
       where mir.work_order_id = $1 order by pl.line_no`, BigInt(wos[k].id));
    const slots = await p.lot.findMany({ where: { source_type_code: 'WORK_ORDER', source_id: BigInt(wos[k].id) }, orderBy: { work_order_lot_seq: 'asc' }, select: { lot_no: true } });
    Object.assign(wos[k], { mir: rows[0]?.issue_request_no ?? null, order: rows[0]?.picking_order_no ?? null,
      recommended: rows.filter((r) => r.recommended).map((r) => `${r.lot_no} (${r.planned})`), slots: slots.map((s) => s.lot_no) });
  }

  // ---- 로그인 값(로컬 파일만)
  const loginFile = join(DIR, 'login.local.md');
  let password = existsSync(loginFile) ? (readFileSync(loginFile, 'utf8').match(/비밀번호: `([^`]+)`/) ?? [])[1] : undefined;
  const cred = await p.user_credential.findUnique({ where: { app_user_id: m.user.app_user_id } });
  if (!password || !cred) {
    password = tempPassword();
    const data = { password_hash: await hashPassword(password), must_change_password: false, failed_attempt_count: 0, locked_until: null };
    if (cred) await p.user_credential.update({ where: { app_user_id: m.user.app_user_id }, data });
    else await p.user_credential.create({ data: { app_user_id: m.user.app_user_id, ...data } });
  }
  const code = (t) => ['```', regCode(t), '```'].join('\n');
  writeFileSync(loginFile, [
    '# 생산 창고 → 실적 흐름 시험 로그인 값 (로컬 전용 · 공유 금지)',
    '',
    `- 관리웹 http://localhost:5380 — 아이디: \`${LOGIN_ID}\` · 비밀번호: \`${password}\``,
    `- POP·PDA 작업자 사번: \`${WORKER_NO}\``,
    '',
    '단말 등록 코드(30일 유효, prep 을 돌릴 때마다 새로 냄 — 예전 코드도 그대로 쓸 수 있음). 처음 열면 나오는 등록 화면에 붙여 넣는다.',
    '',
    `## POP A — ${m.pops.A.label} · http://127.0.0.1:5381`, '', code(m.pops.A.terminal), '',
    `## POP B — ${m.pops.B.label} · http://127.0.0.1:5382`, '', code(m.pops.B.terminal), '',
    `## POP C — ${m.pops.C.label} · http://localhost:5382 (B 와 같은 서버, 주소만 다름 → 따로 등록됨)`, '', code(m.pops.C.terminal), '',
    `## PDA — ${NAME} 생산창고 연결 · http://127.0.0.1:5384`, '', code(m.pda), '',
  ].join('\n'), { mode: 0o600 });
  chmodSync(loginFile, 0o600);

  const out = { at: new Date().toISOString(), suffix: sfx, items: { A: A.item_code, B: B.item_code, FG: FG.item_code }, lots, wos, workerNo: WORKER_NO,
    terminals: { A: `${X}-POP-A`, B: `${X}-POP-B`, C: `${X}-POP-C`, PDA: `${X}-PDA` }, warehouse: m.wh.warehouse_code };
  writeFileSync(join(DIR, 'last-run.json'), JSON.stringify(out, null, 1));
  const md = [
    `# 흐름 시험 — 이번 준비 값 (${new Date().toLocaleString('ko-KR')}, 접미사 \`${sfx}\`)`,
    '',
    `| 무엇 | 값 |`, `|---|---|`,
    `| 완제품 | ${FG.item_code} — 2공정(10 가공 스캔 켬 → 20 조립 스캔 끔), 계획 ${QTY} |`,
    `| 자재 A (공정 10, 1개당 2) | ${A.item_code} — 필요 100 |`,
    `| 자재 B (공정 20, 1개당 1) | ${B.item_code} — 필요 50 |`,
    `| 공정 10 W/O | **${wos.W10.no}** · 출고 요청 ${wos.W10.mir} · 지시서 **${wos.W10.order}** |`,
    `| 공정 10 추천 LOT | ${wos.W10.recommended.join(' · ')} |`,
    `| 공정 10 반제품 LOT 자리 | ${wos.W10.slots.join(' · ')} |`,
    `| 공정 20 W/O | **${wos.W20.no}** · 출고 요청 ${wos.W20.mir} · 지시서 **${wos.W20.order}** |`,
    `| 공정 20 추천 LOT | ${wos.W20.recommended.join(' · ')} |`,
    `| 공정 20 완제품 LOT 자리 | ${wos.W20.slots.join(' · ')} |`,
    '',
    '## 자재 LOT (생산창고 VFL-P)',
    '',
    '| 키 | LOT 번호(스캔 값) | 수량 | 위치 |', '|---|---|---|---|',
    ...Object.entries(lots).map(([k, l]) => `| ${k} | \`${l.lotNo}\` | ${l.qty} | ${l.location} |`),
    '',
    'LOT 번호는 SCAN 칸에 그대로 붙여 넣고 Enter (| 포함).',
    '',
  ].join('\n');
  writeFileSync(join(DIR, 'last-run.md'), md);
  console.log(md);
  console.log('로그인 값: scenarios/flow-1202/prep/login.local.md');
}

main().then(() => p.$disconnect(), async (e) => { console.error(e); await p.$disconnect(); process.exit(1); });
