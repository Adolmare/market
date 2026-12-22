import test from 'node:test';
import assert from 'node:assert/strict';
import {periodRows} from '../src/customer-data.js';
const orders=[{created_at:'2026-08-01T03:00:00Z',total:2000,status:'delivered'},{created_at:'2026-08-01T06:00:00Z',total:3000,status:'pending'},{created_at:'2026-08-03T18:00:00Z',total:4000,status:'cancelled'}];
test('July and August use Colombian calendar boundaries',()=>{let july=periodRows(orders,'month','2026-07'),august=periodRows(orders,'month','2026-08');assert.equal(july[30].count,1);assert.equal(august[0].count,1);assert.equal(august[2].count,1);assert.equal(august.reduce((n,r)=>n+r.total,0),3000)});
test('day shows 24 local hours',()=>{let rows=periodRows(orders,'day','2026-08-01');assert.equal(rows.length,24);assert.equal(rows[1].count,1)});
test('week begins Monday and spans months',()=>{let rows=periodRows(orders,'week','2026-08-01');assert.equal(rows[0].key,'2026-07-27');assert.equal(rows[6].key,'2026-08-02');assert.equal(rows.reduce((n,r)=>n+r.count,0),2)});
test('year includes all twelve months; February leap year',()=>{let rows=periodRows(orders,'year','2026-01-01');assert.equal(rows.length,12);assert.equal(rows[6].count,1);assert.equal(rows[7].count,2);assert.equal(periodRows([],'month','2028-02').length,29)});
