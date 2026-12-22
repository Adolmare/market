import test from 'node:test';import assert from 'node:assert/strict';import {filterCatalog,cartTotals,restoreCart} from '../src/shopping.js';
const products=[{id:1,business:5,name:'Café',price:9000,availability:'available',delivery_fee:4000},{id:2,business:5,name:'Reparación',price:null,availability:'ask',delivery_fee:4000},{id:3,business:5,name:'Pan',price:2000,availability:'unavailable',delivery_fee:4000}];
test('search ignores accents and availability filter works',()=>{assert.deepEqual(filterCatalog(products,'cafe').map(p=>p.id),[1]);assert.deepEqual(filterCatalog(products,'','ask').map(p=>p.id),[2])});
test('sorting excludes unknown price from numeric comparisons',()=>{assert.deepEqual(filterCatalog(products,'','all','price-asc').map(p=>p.id),[3,1,2]);assert.deepEqual(filterCatalog(products,'','all','price-desc').map(p=>p.id),[1,3,2]);assert.equal(products[0].id,1)});
test('cart charges one delivery and zero for empty cart',()=>{assert.deepEqual(cartTotals([{product:products[0],quantity:2},{product:products[2],quantity:3}]),{subtotal:24000,fee:4000,total:28000,count:5});assert.equal(cartTotals([]).total,0)});
test('restore cart rejects mixed store, duplicate and invalid quantities',()=>{const good={product:products[0],quantity:2};const data=[good,good,{product:{...products[2],business:8},quantity:1},{product:products[2],quantity:0}];assert.deepEqual(restoreCart({getItem:()=>JSON.stringify(data)}),[good]);assert.deepEqual(restoreCart({getItem:()=>'{'}),[])});

import {checkoutPricing} from '../src/shopping.js';
test('zone fee replaces default and coupon subtracts from merchandise only',()=>{
 const config={zones_required:true,zones:[{id:2,fee:3500}],fee:4000};
 assert.deepEqual(checkoutPricing({subtotal:20000,baseFee:4000,config,zone:'2',applied:{signature:'a',discount:2000},signature:'a'}),{discount:2000,fee:3500,total:21500,needsZone:false});
});
test('invalid zone and stale coupon cannot be represented as confirmed',()=>{
 const r=checkoutPricing({subtotal:10000,baseFee:4000,config:{zones_required:true,zones:[]},zone:'2',applied:{signature:'old',discount:1000},signature:'new'});
 assert.equal(r.needsZone,true);assert.equal(r.discount,0);
});
test('default fee honors free delivery',()=>{
 assert.equal(checkoutPricing({subtotal:10000,baseFee:4000,config:{zones_required:false,fee:0},signature:'x'}).total,10000);
});

import {checkoutIdentity,clearCheckoutIdentity} from '../src/shopping.js';
import {webcrypto} from 'node:crypto';
test('reintento persiste por cuenta y cambia si cambia la compra',async()=>{
 const map=new Map(),storage={getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)};
 const payload={address:'private address',items:[1]};
 const k=await checkoutIdentity(storage,'a',payload,webcrypto);
 assert.equal(await checkoutIdentity(storage,'a',payload,webcrypto),k);
 assert.notEqual(await checkoutIdentity(storage,'b',payload,webcrypto),k);
 assert.ok(![...map.values()].join('').includes('private address'));
 assert.notEqual(await checkoutIdentity(storage,'a',{...payload,items:[2]},webcrypto),k);
 clearCheckoutIdentity(storage,'a');assert.equal(map.has('sahago_checkout_v083:a'),false);
});
test('checkout identity ignores the ordering of products and form keys',async()=>{
 const map=new Map(),storage={getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v)};
 const a={address:'Centro',items:[{product:2,quantity:1},{product:1,quantity:1}]};
 const b={items:[{product:1,quantity:1},{product:2,quantity:1}],address:'Centro'};
 assert.equal(await checkoutIdentity(storage,'buyer',a,webcrypto),await checkoutIdentity(storage,'buyer',b,webcrypto));
});
