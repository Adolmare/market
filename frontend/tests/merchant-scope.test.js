import test from 'node:test';
import assert from 'node:assert/strict';
import {scopeRows,merchantMetrics} from '../src/merchant-scope.js';
const data=[{id:1,business:10,business_name:'Demo',status:'delivered',total:24000,delivery_fee:4000},{id:2,business:20,business_name:'Demo',status:'delivered',total:104000,delivery_fee:4000},{id:3,business:10,status:'pending'},{id:4,business:20,status:'preparing'},{id:5,business:10,status:'cancelled'},{id:6,status:'delivered',total:10000,delivery_fee:0}];
test('same business name cannot merge records',()=>assert.deepEqual(scopeRows(data,10).map(x=>x.id),[1,3,5]));
test('separate totals per business',()=>{assert.deepEqual(merchantMetrics(scopeRows(data,10)),{pending:1,processing:0,delivered:1,sales:20000});assert.deepEqual(merchantMetrics(scopeRows(data,'20')),{pending:0,processing:1,delivered:1,sales:100000});});
test('no selection or no data returns empty, not global totals',()=>{assert.deepEqual(scopeRows(data,null),[]);assert.deepEqual(scopeRows(undefined,10),[]);assert.deepEqual(merchantMetrics([]),{pending:0,processing:0,delivered:0,sales:0});});
